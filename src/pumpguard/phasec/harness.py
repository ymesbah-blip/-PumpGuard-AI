"""Runs the frozen engines on measurements only (registration sections 6, 7.4 and 11).

Nothing in this module can see synthetic truth: every entry point takes a sequence of
:class:`~pumpguard.twin.plant.Measurement` and an engine site and prior. It never imports
:mod:`.truthgen`, :mod:`.oracle` or :mod:`.controls` (``tests/test_phasec_isolation.py``).

* The arms' priors (A-def, A-match, A-0.5, A-2; A-orc uses A-def's prior with a site built
  elsewhere, by :mod:`.oracle`).
* :func:`run_engines`: PHDE, the Kalman benchmark and the advisor, as frozen, day by day.
* Read-only instrumentation (section 7.4): the :class:`DegradationBelief` handed to the
  advisor, PHDE's bearing-growth source, and the advisor's particle outcomes as returned
  to :meth:`WorkoverAdvisor.advise`. Byte identity with and without it is a PC-G1 test.
* :func:`commissioning_baseline`: the S3 baseline from the routine readings of days 2-15.

No engine or advisor code is changed, and no default is changed.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import asdict, replace
from typing import Any

import numpy as np

from ..twin.a4_prior import A4_INDEPENDENT_PRIOR
from ..twin.advisor import AdvisorConfig, DegradationBelief, WorkoverAdvisor
from ..twin.economics import Economics
from ..twin.estimator import TwinEstimator
from ..twin.phde import PhdeConfig, PhdeEngine
from ..twin.plant import EspSite, FleetPrior, Measurement, production_table, vibration_calibration
from ..twin.validation import WearAlertRule
from ..units import bpd_to_m3s
from .candidates import CandidateConfig, CandidateLayer

__all__ = [
    "ARM_NAMES",
    "NOMINAL_SITE",
    "PHDE_GROWTH_CLIP",
    "arm_prior",
    "canonical_bytes",
    "commissioning_baseline",
    "run_engines",
]

ARM_NAMES = ("A-def", "A-match", "A-0.5", "A-2", "A-orc")
#: The engines' assumed site: the nominal model (registration section 2).
NOMINAL_SITE = EspSite()
#: PHDE clips its bearing-growth trend slope to these hard-coded bounds (phde.py,
#: ``_bearing_trend``: ``lo_g, hi_g = 1e-4, 0.2``). Recorded in PC-G1: they are not the
#: prior's growth range.
PHDE_GROWTH_CLIP = (1e-4, 0.2)
ENGINES = ("phde", "kalman")


def arm_prior(arm: str) -> FleetPrior:
    """Section 6.1. A-0.5 and A-2 scale A-match's wear-rate and growth ranges (both ends)
    by f and divide the onset mean by f; noise, b0 and failure severity are unchanged."""
    match = FleetPrior()
    if arm in ("A-def", "A-orc"):
        return A4_INDEPENDENT_PRIOR
    if arm == "A-match":
        return match
    if arm in ("A-0.5", "A-2"):
        f = 0.5 if arm == "A-0.5" else 2.0
        return replace(
            match,
            wear_rate_range=(match.wear_rate_range[0] * f, match.wear_rate_range[1] * f),
            growth_range=(match.growth_range[0] * f, match.growth_range[1] * f),
            onset_mean_days=match.onset_mean_days / f,
        )
    raise ValueError(f"unknown arm {arm!r}; choose from {ARM_NAMES}")


def _f(x: Any) -> Any:
    if x is None:
        return None
    x = float(x)
    return x if math.isfinite(x) else repr(x)


def canonical_bytes(obj: Any) -> bytes:
    """Deterministic serialisation (exact float repr, sorted keys) for identity tests."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _origins(first: int, every: int, last: int) -> range:
    return range(first, last + 1, every)


def run_engines(
    measurements: Sequence[Measurement],
    prior: FleetPrior,
    site: EspSite = NOMINAL_SITE,
    *,
    first_origin: int = 28,
    assess_every: int = 14,
    last_day: int | None = None,
    n_particles: int = 300,
    instrument: bool = False,
    bearing_status: bool = False,
    candidate: CandidateConfig | None = None,
) -> dict[str, Any]:
    """PHDE, the Kalman benchmark and the advisor on one well's measurements.

    The measurement sequence must be consecutive days from 1. Prediction origins are
    days 28, 42, ... up to ``last_day`` (default: the last measured day). Returns plain
    JSON values. With ``instrument=True`` an extra ``instrumentation`` block is added; the
    rest is byte-identical (PC-G1 test). With ``bearing_status=True`` a separate
    ``bearing_status`` block records PHDE's daily bearing status (read-only; used for the
    detection day and the stage strata of registration 7.2 and 7.5); the rest is again
    byte-identical. ``candidate`` applies an opt-in PC-G4 candidate layer to PHDE's
    outputs (:mod:`.candidates`); with None (the default) the output is the frozen
    baseline's, byte for byte.
    """
    cal = vibration_calibration(site.speed_rpm, site.n_vanes)
    table = production_table(site)
    trip = table.trip_wear
    ph = PhdeEngine(site, prior, cal, trip_wear=trip, config=PhdeConfig())
    kf = TwinEstimator(site, prior, cal, trip_wear=trip)
    advisor = WorkoverAdvisor(table, Economics(), prior, AdvisorConfig(n_particles=n_particles))
    captured: list[tuple[np.ndarray, np.ndarray]] = []
    if instrument:
        original = advisor.sample_futures_with_modes

        def recording(est: Any, rng: np.random.Generator) -> Any:
            lost, first, mode = original(est, rng)
            captured.append((first.copy(), mode.copy()))
            return lost, first, mode

        advisor.sample_futures_with_modes = recording  # type: ignore[method-assign]

    rules = {e: WearAlertRule() for e in ENGINES}
    layer = None if candidate is None else CandidateLayer(candidate, prior)
    last = measurements[-1].day if measurements and last_day is None else (last_day or 0)
    origins = set(_origins(first_origin, assess_every, last))
    days: list[dict[str, Any]] = []
    assessments: list[dict[str, Any]] = []
    instr: list[dict[str, Any]] = []
    status_days: list[list[Any]] = []
    for expected, m in enumerate(measurements, start=1):
        if m.day != expected:
            raise ValueError("measurements must be consecutive days from 1")
        a = ph.step(m)
        k = kf.step(m)
        h = a.hydraulic
        cand_wear = cand_bear = None
        if layer is not None:
            cand_wear = layer.wear(ph, a, m.day)
            cand_bear = layer.bearing(ph, a, m.day)
        phde_level = h.trend_deficit if cand_wear is None else cand_wear
        credible_k = not k.flagged and max(abs(k.ewma_intake), abs(k.ewma_discharge)) <= (
            kf.monitors["intake"].threshold
        )
        credible_p = not a.flagged and a.check.in_band
        alerts = {}
        for name, level, sd, cred in (
            ("phde", phde_level, h.trend_deficit_sd, credible_p),
            ("kalman", k.wear, k.wear_sd, credible_k),
        ):
            alerts[name] = rules[name].update(level, sd, cred)
        bel_p = a.belief
        if layer is not None and bel_p is not None:
            bel_p = layer.belief(bel_p, cand_bear)
        if bearing_status:
            status_days.append([m.day, a.bearing.status])
        b_phde = (
            None if bel_p is None or a.bearing.status == "insufficient_history" else bel_p.bearing
        )
        days.append(
            {
                "day": m.day,
                "phde_wear": _f(phde_level),
                "phde_wear_sd": _f(h.trend_deficit_sd),
                "kalman_wear": _f(k.wear),
                "kalman_wear_sd": _f(k.wear_sd),
                "phde_bearing": _f(b_phde),
                "kalman_bearing": _f(k.bearing),
                "alert_phde": alerts["phde"],
                "alert_kalman": alerts["kalman"],
                "flag_phde": bool(a.flagged),
                "flag_kalman": bool(k.flagged),
            }
        )
        if m.day not in origins:
            continue
        beliefs: dict[str, DegradationBelief | None] = {
            "phde": bel_p,
            "kalman": DegradationBelief.from_estimate(k),
        }
        for name in ENGINES:
            belief = beliefs[name]
            row: dict[str, Any] = {"day": m.day, "engine": name, "available": belief is not None}
            if belief is not None:
                n_before = len(captured)
                adv = advisor.advise(m.day, m.day, 0.0, belief)
                row.update(
                    rul_low=_f(adv.rul_low_days),
                    rul_high=_f(adv.rul_high_days),
                    median=_f(adv.median_days_to_failure),
                    p_horizon=_f(adv.failure_prob_horizon),
                    p30=_f(adv.failure_prob_30d),
                    limiting_mode=adv.limiting_mode,
                    mode_shares=[[s, _f(v)] for s, v in adv.mode_shares],
                )
                if instrument:
                    first, mode = captured[n_before]
                    src = a.bearing.growth_source if name == "phde" else None
                    g = belief.bearing_growth_per_day
                    instr.append(
                        {
                            "day": m.day,
                            "engine": name,
                            "belief": {k2: _f(v) for k2, v in asdict(belief).items()},
                            "growth_source": src,
                            "growth_clipped_derived": bool(
                                name == "phde" and src == "trend" and g in PHDE_GROWTH_CLIP
                            ),
                            "particle_fail_days": [int(v) for v in first],
                            "particle_modes": [int(v) for v in mode],
                        }
                    )
            assessments.append(row)
    out: dict[str, Any] = {"days": days, "assessments": assessments}
    if instrument:
        out["instrumentation"] = instr
    if bearing_status:
        out["bearing_status"] = status_days
    return out


def commissioning_baseline(
    measurements: Sequence[Measurement], site: EspSite = NOMINAL_SITE
) -> dict[str, Any]:
    """S3 commissioning baseline (registration section 4.1).

    Uses only the routine noisy readings of days 2-15: their means, and the mean apparent
    head deficit 1 - H_meas / H_nom(Q_meas) against the nominal curve (H_meas from the
    gauges at the nominal density). Never the truth curve or the hidden state. Predictions
    that use it start on day 16.
    """
    rows = [m for m in measurements if 2 <= m.day <= 15]
    if not rows:
        return {"n": 0}
    lo, hi = site.catalog_flow_range_bpd()
    deficits = []
    for m in rows:
        q = min(max(m.flow_bpd, lo), hi)
        h_meas = site.head_from_pressures_m(m.intake_bar, m.discharge_bar)
        h_nom = site.new_head_m(bpd_to_m3s(q))
        deficits.append(1.0 - h_meas / h_nom)
    return {
        "n": len(rows),
        "days": [m.day for m in rows],
        "flow_bpd": float(np.mean([m.flow_bpd for m in rows])),
        "intake_bar": float(np.mean([m.intake_bar for m in rows])),
        "discharge_bar": float(np.mean([m.discharge_bar for m in rows])),
        "head_deficit": float(np.mean(deficits)),
    }
