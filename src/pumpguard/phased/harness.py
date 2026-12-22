"""Runs PHDE and the advisor with an optional Phase D option (PD-G0a v3.1 §1).

This is the PHDE half of :func:`pumpguard.phasec.harness.run_engines`, step for step: the
Kalman benchmark is not evaluated in Phase D. With ``option=None`` every PHDE field
(daily wear, wear SD, alert, flag, bearing; every advisor output) is byte-identical to
``run_engines``'s (tested), which in turn equals the frozen Phase C baseline.

* ``option="D1"`` (arm D1-C): the advisor's bearing failure day comes from the D1 growth-form
  mixture where D1 is eligible (:mod:`.d1`). Daily wear, SD, alerts and flags are unchanged
  (identity test).
* ``option="D2"`` (arm D2-C): the wear estimate and SD come from the D2 layer (:mod:`.d2`),
  and the frozen :class:`WearAlertRule` uses them. The advisor is unchanged (identity test).
* ``option="D2A"`` (D2-a, development only): on days where the curve-space estimator
  (:mod:`.d2a`) identifies wear, its estimate and SD replace the engine's level and SD for
  the frozen alert rule; on every other day (commissioning, IC-1 to IC-5 failures) BASE's
  level and SD are used unchanged (exact fallback, tested). ``speeds`` gives the commanded
  drive speed per day (default: the site speed every day, so a constant-speed stream falls
  back on every day by IC-1).

Reference-speed preprocessing (P-2(a), owner item 3): when ``speeds`` is given, every arm's
PHDE receives :func:`reference_speed_measurement` of each day's reading (affinity
normalisation to the site speed; the identity on days at the site speed, so a constant-speed
stream is unchanged byte for byte). The D2-a layer receives the original reading and the
commanded speed, so nothing is normalised twice.

Nothing here reads synthetic truth: the input is the measurement sequence only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any, Literal

import numpy as np

from ..phasec.harness import NOMINAL_SITE, _f, _origins
from ..twin.advisor import AdvisorConfig, DegradationBelief, WorkoverAdvisor
from ..twin.economics import Economics
from ..twin.phde import PhdeConfig, PhdeEngine
from ..twin.plant import EspSite, FleetPrior, Measurement, production_table, vibration_calibration
from ..twin.validation import WearAlertRule
from .d1 import FROZEN_VARIANT, D1Advisor, D1Recorder, D1Variant
from .d2 import D2Layer
from .d2a import D2aLayer

__all__ = ["NUMERICAL_ERRORS", "OPTIONS", "Option", "reference_speed_measurement", "run_phase_d"]

#: A candidate-specific numerical failure (registration §8.1): the option's outputs are
#: missing from that day on; BASE is unaffected.
NUMERICAL_ERRORS = (
    ValueError,
    FloatingPointError,
    OverflowError,
    ZeroDivisionError,
    np.linalg.LinAlgError,
)

Option = Literal["D1", "D2", "D2A"]
OPTIONS = ("D1", "D2", "D2A")


def reference_speed_measurement(m: Measurement, speed_rpm: float, n_ref: float) -> Measurement:
    """Affinity-normalise one reading taken at commanded speed ``speed_rpm`` to ``n_ref``:
    flow x (n_ref / N), pump differential pressure x (n_ref / N)^2 (discharge rebuilt from
    the unchanged intake reading). Vibration is passed through unchanged. Returns ``m``
    itself when the speed equals ``n_ref`` or the pump is not running."""
    if speed_rpm == n_ref or not m.running:
        return m
    k = n_ref / speed_rpm
    return replace(
        m,
        flow_bpd=m.flow_bpd * k,
        discharge_bar=m.intake_bar + (m.discharge_bar - m.intake_bar) * k * k,
    )


def run_phase_d(
    measurements: Sequence[Measurement],
    prior: FleetPrior,
    site: EspSite = NOMINAL_SITE,
    *,
    option: Option | None = None,
    first_origin: int = 28,
    assess_every: int = 14,
    last_day: int | None = None,
    n_particles: int = 300,
    export_draws: bool = False,
    particles: bool = False,
    d1_variant: D1Variant = FROZEN_VARIANT,
    speeds: Sequence[float] | None = None,
) -> dict[str, Any]:
    """PHDE and the advisor on one well's measurements, with an optional Phase D option.

    Returns ``days`` and ``assessments`` in the PHDE fields of ``run_engines`` plus a
    ``phase_d`` block of per-day / per-assessment diagnostics of the option. With
    ``export_draws`` the D1 stream-29 draws of every eligible assessment are included.
    With ``particles`` a separate ``particles`` block holds each assessment's particle
    fail days and modes (read-only capture, as Phase C's instrumentation); the rest is
    byte-identical. ``d1_variant`` selects a D1 redesign candidate (development only);
    the default is the frozen D1.
    """
    if option is not None and option not in OPTIONS:
        raise ValueError(f"unknown Phase D option {option!r}")
    cal = vibration_calibration(site.speed_rpm, site.n_vanes)
    table = production_table(site)
    ph = PhdeEngine(site, prior, cal, trip_wear=table.trip_wear, config=PhdeConfig())
    adv_cls = D1Advisor if option == "D1" else WorkoverAdvisor
    advisor = adv_cls(table, Economics(), prior, AdvisorConfig(n_particles=n_particles))
    if isinstance(advisor, D1Advisor):
        advisor.variant = d1_variant
    captured: list[tuple[list[int], list[int]]] = []
    if particles:
        original = advisor.sample_futures_with_modes

        def recording(est: Any, rng: Any) -> Any:
            lost, first, mode = original(est, rng)
            captured.append(([int(v) for v in first], [int(v) for v in mode]))
            return lost, first, mode

        advisor.sample_futures_with_modes = recording  # type: ignore[method-assign]
    particle_rows: list[list[Any]] = []
    credible_days: list[bool] = []
    rule = WearAlertRule()
    d2 = D2Layer() if option == "D2" else None
    d2a = D2aLayer() if option == "D2A" else None
    if speeds is not None and len(speeds) < len(measurements):
        raise ValueError("speeds must give one commanded speed per measurement day")
    rec = D1Recorder(d1_variant) if option == "D1" else None
    last = measurements[-1].day if measurements and last_day is None else (last_day or 0)
    origins = set(_origins(first_origin, assess_every, last))
    days: list[dict[str, Any]] = []
    assessments: list[dict[str, Any]] = []
    diag_days: list[list[Any]] = []
    diag_assess: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    for expected, m in enumerate(measurements, start=1):
        if m.day != expected:
            raise ValueError("measurements must be consecutive days from 1")
        speed = float(speeds[m.day - 1]) if speeds is not None else float(site.speed_rpm)
        a = ph.step(reference_speed_measurement(m, speed, float(site.speed_rpm)))
        h = a.hydraulic
        level, sd = h.trend_deficit, h.trend_deficit_sd
        if d2 is not None and failure is None:
            try:
                est = d2.update(ph, a, m.day)
            except NUMERICAL_ERRORS as exc:
                failure, est = {"day": m.day, "error": repr(exc)}, None
            if est is not None:
                level, sd = est.wear, est.sd
                diag_days.append([m.day, est.applied, _f(est.pi), _f(est.v0), _f(est.v1)])
        if d2 is not None and failure is not None:
            level = sd = None  # missing from the failure day on: no estimate, no alert
        if d2a is not None and failure is None:
            try:
                res = d2a.update(
                    m.day, m.flow_bpd, m.intake_bar, m.discharge_bar,
                    bool(m.running and h.valid_today), speed,
                )  # fmt: skip
            except NUMERICAL_ERRORS as exc:
                failure, res = {"day": m.day, "error": repr(exc)}, None
            if res is not None:
                if res.identified:
                    level, sd = res.w, res.sd
                diag_days.append([m.day, res.identified, res.reason, _f(res.w), _f(res.sd)])
        if d2a is not None and failure is not None:
            level = sd = None  # missing from the failure day on, as D2
        if rec is not None and failure is None:
            rec.update(ph, m.day)
        credible = not a.flagged and a.check.in_band
        alert = rule.update(level, sd, credible)
        credible_days.append(bool(credible))
        bel = a.belief
        bear = None if bel is None or a.bearing.status == "insufficient_history" else bel.bearing
        days.append(
            {
                "day": m.day,
                "phde_wear": _f(level),
                "phde_wear_sd": _f(sd),
                "phde_bearing": _f(bear),
                "alert_phde": alert,
                "flag_phde": bool(a.flagged),
            }
        )
        if m.day not in origins:
            continue
        belief: DegradationBelief | None = bel
        row: dict[str, Any] = {"day": m.day, "engine": "phde", "available": belief is not None}
        if belief is not None and rec is not None and failure is not None:
            row["available"] = False  # D1 failed earlier: missing from the failure day on
            belief = None
        if belief is not None:
            d1_reason = None
            n_before = len(captured)
            if rec is not None:
                assert isinstance(advisor, D1Advisor)
                try:
                    mix, d1_reason = rec.mixture(ph, a, m.day, n_particles)
                    advisor.mixture = mix
                    adv = advisor.advise(m.day, m.day, 0.0, belief)
                except NUMERICAL_ERRORS as exc:
                    failure = {"day": m.day, "error": repr(exc)}
                    advisor.mixture = None
                    del captured[n_before:]
                    row["available"] = False
                    assessments.append(row)
                    diag_assess.append({"day": m.day, "reason": "numerical_failure"})
                    continue
            else:
                adv = advisor.advise(m.day, m.day, 0.0, belief)
            if particles:
                particle_rows.append([m.day, *captured[n_before]])
            row.update(
                rul_low=_f(adv.rul_low_days),
                rul_high=_f(adv.rul_high_days),
                median=_f(adv.median_days_to_failure),
                p_horizon=_f(adv.failure_prob_horizon),
                p30=_f(adv.failure_prob_30d),
                limiting_mode=adv.limiting_mode,
                mode_shares=[[s, _f(v)] for s, v in adv.mode_shares],
            )
            if rec is not None:
                assert isinstance(advisor, D1Advisor)
                entry: dict[str, Any] = {"day": m.day, "reason": d1_reason}
                mix = advisor.mixture
                if mix is not None and advisor.last_draws is not None:
                    dr = advisor.last_draws
                    entry.update(
                        n_obs=mix.n_obs,
                        weights=mix.weights,
                        weight_source=mix.weight_source,
                        counts=mix.counts,
                        dropped={f.form: f.reason for f in mix.fits if not f.ok},
                        redraws=int(sum(dr.redraws)),
                        clipped=int(sum(dr.clipped)),
                        invalid_after_clip=int(sum(dr.invalid_after_clip)),
                        rss_floored=[f.form for f in mix.fits if f.ok and f.rss_floored],
                    )
                    if export_draws:
                        entry["export"] = {
                            "onset_day": mix.onset_day,
                            "tau_d": mix.tau_d,
                            "tau1": mix.tau1,
                            "log_fail": mix.log_fail,
                            "obs": [list(o) for o in rec.obs if mix.onset_day <= o[0] <= m.day],
                            "fits": {
                                f.form: {
                                    "theta": [float(v) for v in f.theta],
                                    "cov": [[float(v) for v in r] for r in f.cov],
                                }
                                for f in mix.fits
                                if f.ok
                            },
                            "draw_form": dr.form,
                            "draw_theta": dr.theta,
                            "draw_invalid": dr.invalid_after_clip,
                            "bearing_day": dr.bearing_day,
                            "trip_day": [int(v) for v in advisor.last_trip]
                            if advisor.last_trip is not None
                            else None,
                        }
                diag_assess.append(entry)
                advisor.mixture = None
        assessments.append(row)
    out: dict[str, Any] = {"days": days, "assessments": assessments, "credible": credible_days}
    if particles:
        out["particles"] = particle_rows
    if option is not None:
        out["phase_d"] = {
            "option": option,
            "days": diag_days,
            "assessments": diag_assess,
            "failure": failure,
        }
    return out
