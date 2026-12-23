"""Readiness checks for Phase D style runs (roadmap R-2; lessons L1-L5 and L7b).

Diagnostic helpers only. Nothing here changes an engine, an option, a decision rule, a guard
outcome or a default, and nothing reads synthetic truth except :func:`dh1_wear_path`, which
builds E1 fixtures. Every function works on outputs of :func:`.harness.run_phase_d` or on
plain arrays, so it can be applied to already-used fixture wells without generating new ones.

* :func:`dry_run_summary` (L3): what the evaluator would see on one well: sensor-flag days,
  the first flag day, credible days (also after the first flag), alerts, assessments, and the
  option's identified, fallback and failure counts.
* :func:`compare_consumers` (L1): two runs of the same well compared consumer by consumer
  (wear level, wear SD, sensor flags, credibility, alerts, bearing, advisor outputs), each
  with an identity flag, the number of differing days and the first one.
* :func:`base_invariance` (L2): BASE (``option=None``) on a well with an input
  transformation against BASE on the reference input. Arms compared under the same
  transformation cannot reveal a common-mode change; this check can.
* :func:`guard_informativeness` (L4): a descriptive label for a paired binary guard. It never
  changes the registered guard outcome, and zero discordance alone does not make a
  non-inferiority result invalid.
* :func:`dh1_wear_path` and :func:`path_window` (L5): E1 fixture wear that follows the
  generator's D-H1 law, so every fixture state lies on a path the generator can produce.
* :func:`threshold_stability` (L7b): how much a numerical acceptance statistic moves under
  input perturbations at rounding level, and whether its threshold sits inside that range.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from ..twin.plant import FleetPrior, Measurement
from .harness import run_phase_d

__all__ = [
    "ADVISOR_FIELDS",
    "DAY_CONSUMERS",
    "base_invariance",
    "compare_consumers",
    "dh1_wear_path",
    "dry_run_summary",
    "guard_informativeness",
    "path_window",
    "threshold_stability",
]

#: Per-day consumers of one PHDE step, as ``run_phase_d`` reports them.
DAY_CONSUMERS = ("phde_wear", "phde_wear_sd", "flag_phde", "alert_phde", "phde_bearing")
#: Advisor outputs per assessment.
ADVISOR_FIELDS = ("available", "rul_low", "rul_high", "median", "p_horizon", "p30", "limiting_mode")


def dry_run_summary(out: Mapping[str, Any]) -> dict[str, Any]:
    """Summarise one ``run_phase_d`` output the way an evaluator would consume it (L3)."""
    days = out["days"]
    credible = list(out["credible"])
    flag_days = [d["day"] for d in days if d["flag_phde"]]
    alert_days = [d["day"] for d in days if d["alert_phde"]]
    first_flag = flag_days[0] if flag_days else None
    after = [
        c for d, c in zip(days, credible, strict=True) if first_flag and d["day"] >= first_flag
    ]
    missing = sum(d["phde_wear"] is None for d in days)
    summary: dict[str, Any] = {
        "days": len(days),
        "flag_days": len(flag_days),
        "first_flag_day": first_flag,
        "credible_days": sum(credible),
        "credible_share": sum(credible) / len(days) if days else None,
        "credible_days_from_first_flag": sum(after) if first_flag else None,
        "alert_days": len(alert_days),
        "first_alert_day": alert_days[0] if alert_days else None,
        "missing_wear_days": missing,
        "assessments": len(out["assessments"]),
        "assessments_available": sum(bool(a["available"]) for a in out["assessments"]),
    }
    pd = out.get("phase_d")
    if pd is not None:
        summary["option"] = pd["option"]
        summary["option_failure"] = pd["failure"]
        if pd["option"] == "D2A":
            rows = pd["days"]
            summary["identified_days"] = sum(bool(r[1]) for r in rows)
            summary["fallback_reasons"] = dict(
                sorted(Counter(str(r[2]) for r in rows if not r[1]).items())
            )
    return summary


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return bool(a == b)


def _num_diff(a: Any, b: Any) -> float | None:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b))
    return None


def compare_consumers(out_a: Mapping[str, Any], out_b: Mapping[str, Any]) -> dict[str, Any]:
    """Compare two runs of the same well consumer by consumer (L1).

    Returns, for each per-day consumer, for credibility and for each advisor output:
    ``identical``, ``n_diff`` (days or assessments that differ), ``first_diff_day`` and, for
    numeric fields, ``max_abs_diff`` over days where both are numbers. ``all_identical`` is
    true only if every consumer is identical.
    """
    da, db = out_a["days"], out_b["days"]
    if [d["day"] for d in da] != [d["day"] for d in db]:
        raise ValueError("the two runs must cover the same days")
    res: dict[str, Any] = {}

    def entry(pairs: list[tuple[int, Any, Any]]) -> dict[str, Any]:
        diff = [day for day, x, y in pairs if not _same(x, y)]
        nums = [v for _, x, y in pairs if (v := _num_diff(x, y)) is not None]
        e: dict[str, Any] = {
            "identical": not diff,
            "n_diff": len(diff),
            "first_diff_day": diff[0] if diff else None,
        }
        if nums:
            e["max_abs_diff"] = max(nums)
        return e

    for f in DAY_CONSUMERS:
        res[f] = entry([(x["day"], x[f], y[f]) for x, y in zip(da, db, strict=True)])
    res["credible"] = entry(
        [
            (x["day"], ca, cb)
            for x, ca, cb in zip(da, out_a["credible"], out_b["credible"], strict=True)
        ]
    )
    aa, ab = out_a["assessments"], out_b["assessments"]
    if [a["day"] for a in aa] != [a["day"] for a in ab]:
        raise ValueError("the two runs must have the same assessment days")
    for f in ADVISOR_FIELDS:
        res[f"advisor.{f}"] = entry(
            [(x["day"], x.get(f), y.get(f)) for x, y in zip(aa, ab, strict=True)]
        )
    res["all_identical"] = all(v["identical"] for v in res.values() if isinstance(v, dict))
    return res


def base_invariance(
    measurements: Sequence[Measurement],
    prior: FleetPrior,
    *,
    speeds: Sequence[float] | None,
    reference: Sequence[Measurement] | None = None,
    **run_kwargs: Any,
) -> dict[str, Any]:
    """BASE with the input path a run would use, against BASE on a reference input (L2).

    The transformed arm is ``run_phase_d(measurements, prior, speeds=speeds)`` with no option,
    i.e. BASE as an option run would see it (P-2(a) preprocessing whenever ``speeds`` is
    given). The reference arm is BASE on ``reference`` (default: the same measurements without
    ``speeds``). A constant-speed stream must give ``all_identical``; anything else must be
    quantified and accepted before a freeze. Returns both dry-run summaries and the
    consumer comparison. Only BASE is run: passing ``option`` (any value, including
    ``None``) or ``d1_variant`` raises ``ValueError``.
    """
    if "option" in run_kwargs or "d1_variant" in run_kwargs:
        raise ValueError("base_invariance checks BASE only: option and d1_variant are not accepted")
    transformed = run_phase_d(measurements, prior, speeds=speeds, **run_kwargs)
    ref = run_phase_d(reference if reference is not None else measurements, prior, **run_kwargs)
    cmp = compare_consumers(transformed, ref)
    return {
        "all_identical": cmp["all_identical"],
        "consumers": cmp,
        "transformed": dry_run_summary(transformed),
        "reference": dry_run_summary(ref),
    }


def guard_informativeness(arm_a: Sequence[bool], arm_b: Sequence[bool]) -> dict[str, Any]:
    """Descriptive informativeness label for a paired binary guard (L4).

    ``arm_a`` and ``arm_b`` are the per-well event indicators (for example "alert raised" or
    "detected") of the two arms on the same wells. The label is reported next to the
    registered guard outcome and never replaces it:

    * ``"no_events"``: no event in either arm;
    * ``"no_discordance"``: events, but every well agrees between the arms;
    * ``"discordant"``: at least one well differs.

    Zero discordance alone does not invalidate a non-inferiority result: identical behaviour
    in both arms can be a legitimate finding. Whether a guard was informative for a run is
    judged together with the other diagnostics (credible days, flags, event counts).
    """
    if len(arm_a) != len(arm_b):
        raise ValueError("the two arms must cover the same wells")
    a = [bool(v) for v in arm_a]
    b = [bool(v) for v in arm_b]
    both = sum(x and y for x, y in zip(a, b, strict=True))
    only_a = sum(x and not y for x, y in zip(a, b, strict=True))
    only_b = sum(y and not x for x, y in zip(a, b, strict=True))
    neither = len(a) - both - only_a - only_b
    if both + only_a + only_b == 0:
        label = "no_events"
    elif only_a + only_b == 0:
        label = "no_discordance"
    else:
        label = "discordant"
    return {
        "label": label,
        "wells": len(a),
        "both": both,
        "only_a": only_a,
        "only_b": only_b,
        "neither": neither,
        "note": "descriptive; the registered guard outcome is unchanged",
    }


def dh1_wear_path(
    z: Sequence[float] | np.ndarray,
    rate: float,
    *,
    noise: float = 0.0001,
    cap: float = 0.59,
) -> np.ndarray:
    """Wear on days 0..len(z) under the generator's D-H1 law (L5).

    ``w_0 = 0`` and ``w_d = min(w_(d-1) + max(rate + noise * z_d, 0), cap)``, exactly as
    :func:`pumpguard.phasec.truthgen.generate_well` (``z`` is its standard-normal degradation
    draw for days 1..T). Fixture states taken from this path are reachable by construction.
    """
    w = np.empty(len(z) + 1)
    w[0] = 0.0
    cur = 0.0
    for d, zd in enumerate(z, start=1):
        cur = min(cur + max(rate + noise * float(zd), 0.0), cap)
        w[d] = cur
    return w


def path_window(path: np.ndarray, end_day: int, length: int) -> np.ndarray:
    """The path's own wear on days ``end_day - length + 1 .. end_day`` (no shift, no clip)."""
    if not 1 <= length <= end_day < len(path):
        raise ValueError("window must lie within days 1..len(path)-1")
    return np.asarray(path[end_day - length + 1 : end_day + 1], dtype=float)


def threshold_stability(
    statistic: Callable[[np.ndarray], float],
    x: np.ndarray,
    threshold: float,
    *,
    rel: float = 1e-13,
    trials: int = 30,
    seed: int = 0,
    passes: Callable[[float, float], bool] = lambda s, t: s <= t,
) -> dict[str, Any]:
    """How a numerical acceptance statistic moves under rounding-level input noise (L7b).

    Evaluates ``statistic(x * (1 + rel * z))`` for ``trials`` standard-normal ``z`` (plus the
    unperturbed ``x``) and reports min, median and max, the pass count under ``passes`` and
    ``knife_edge``: true when some perturbed inputs pass and others fail, i.e. the threshold
    lies inside the statistic's numerical spread and the check is platform-dependent. A
    statistic that raises counts as a failed evaluation.
    """
    rng = np.random.default_rng(seed)
    x = np.asarray(x, dtype=float)
    vals: list[float] = []
    errors = 0
    unperturbed: float | None = None
    for k in range(trials + 1):
        xp = x if k == 0 else x * (1.0 + rel * rng.standard_normal(x.shape))
        try:
            v = float(statistic(xp))
        except (ValueError, FloatingPointError, ZeroDivisionError, np.linalg.LinAlgError):
            errors += 1
            continue
        vals.append(v)
        if k == 0:
            unperturbed = v
    ok = [passes(v, threshold) for v in vals]
    return {
        "threshold": threshold,
        "rel": rel,
        "evaluations": len(vals),
        "errors": errors,
        "min": min(vals) if vals else None,
        "median": float(np.median(vals)) if vals else None,
        "max": max(vals) if vals else None,
        "unperturbed": unperturbed,
        "n_pass": sum(ok),
        "knife_edge": 0 < sum(ok) < len(ok) or (errors > 0 and any(ok)),
    }
