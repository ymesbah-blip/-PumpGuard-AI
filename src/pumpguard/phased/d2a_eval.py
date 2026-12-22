"""Development-only evaluation of the D2-a run on P2/R0 wells 200-399 (owner items 5-7,
2026-12-22 18:37Z). Truth-side (reads ``w_ref`` through :mod:`.scoring`); never imported by
an engine, the options or :mod:`.harness`.

Nothing here is new statistics: every guard uses the existing D2 unit (:func:`.scoring.d2_unit`),
aggregation (:func:`.decision.d2_agg`, :func:`.decision.d2_stat`), bounds, judging and the
paired Newcombe interval with the unchanged margins of :data:`.decision.D2_GUARDS` and
:data:`.decision.D2_BINARY`.

* Cells: P2 and R0 only. Every guard entry for N2 is reported as ``not_evaluated``.
* Outcome per guard: ``pass``, ``fail`` or ``inconclusive``; ``inconclusive`` covers the
  decision code's ``undetermined`` (including fragile) and ``not_estimable``.
* Stop rules (plan v1 §5, unchanged): S-2 P2 wear-SD coverage point estimate < 0.85;
  S-3 fallback rate > 20 % of operational well-days in P2, or in R0 (each separately);
  S-4 any guard ``fail``.
* Bootstrap: B = 2000 well-cluster resamples per guard, weights
  ``default_rng([20261227, cell_index, stat_index])`` with cell_index P2 0, R0 1 and
  stat_index the guard's position in :data:`.decision.D2_GUARDS` (continuous guards only).

Denominators (item 7). Operational well-days of a well are the days 30 .. E (E = last
measured day) with a defined w_ref, the ``days_n`` of the D2 unit. Each such day of the
D2A arm is exactly one of: identified (D2-a level and SD used), fallback (BASE's level and
SD used; by reason) or missing after a D2-a numerical failure. Missing estimates (level
None in either arm) are counted separately from these, as are wells that are not valid
(generation or numerical failure of the generator), which have no unit.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from .decision import (
    D2_BINARY,
    D2_GUARDS,
    GUARD_LEVEL,
    _paired,
    _vals,
    boot_weights,
    bounds,
    d2_agg,
    d2_stat,
    judge,
    newcombe_guard,
)
from .scoring import WEAR_FIRST_DAY, Z_SD, alert_starts, d2_unit

__all__ = [
    "BOOT_B",
    "BOOT_SEED",
    "CELLS",
    "S2_MIN",
    "S3_MAX",
    "evaluate",
    "well_counts",
]

CELLS = ("P2", "R0")
BOOT_SEED = 20261227
BOOT_B = 2000
S2_MIN = 0.85
S3_MAX = 0.20


def _outcome(status: str) -> str:
    return status if status in ("pass", "fail") else "inconclusive"


def well_counts(rec: Mapping[str, Any]) -> dict[str, Any]:
    """Per-well day counts (item 7) and alert-history comparison (item 5)."""
    c, b = rec["arms"]["D2A"], rec["arms"]["BASE"]
    wr = rec["w_ref"]
    e_last = int(rec["n_days"])
    diag = {int(x[0]): x for x in c["d2a_days"]}
    fail = c.get("failure")
    fail_day = None if fail is None else int(fail["day"])
    out: dict[str, Any] = {
        "op_days": 0,
        "identified": 0,
        "fallback": 0,
        "missing_numerical": 0,
        "fallback_reasons": Counter(),
        "missing_c": 0,
        "missing_b": 0,
        "covered_identified": 0,
        "alert_diff_identified": 0,
        "alert_diff_fallback": 0,
        "alert_diff_missing": 0,
        "fallback_days_level_sd_equal": 0,
        "fallback_days_level_sd_differ": 0,
    }
    for d in range(WEAR_FIRST_DAY, e_last + 1):
        if wr[d] is None:
            continue
        out["op_days"] += 1
        wc, sc, wb, sb = c["wear"][d - 1], c["sd"][d - 1], b["wear"][d - 1], b["sd"][d - 1]
        out["missing_c"] += wc is None
        out["missing_b"] += wb is None
        diff = c["alert"][d - 1] != b["alert"][d - 1]
        if fail_day is not None and d >= fail_day:
            out["missing_numerical"] += 1
            out["alert_diff_missing"] += diff
            continue
        row = diag[d]
        if row[1]:
            out["identified"] += 1
            out["alert_diff_identified"] += diff
            out["covered_identified"] += abs(wc - wr[d]) <= Z_SD * sc
        else:
            out["fallback"] += 1
            out["fallback_reasons"][str(row[2])] += 1
            out["alert_diff_fallback"] += diff
            same = wc == wb and sc == sb
            out["fallback_days_level_sd_equal"] += same
            out["fallback_days_level_sd_differ"] += not same
    sa, sb_ = alert_starts(c["alert"]), alert_starts(b["alert"])
    out["alert_starts_equal"] = sa == sb_
    out["numerical_failure_day"] = fail_day
    out["fallback_reasons"] = dict(sorted(out["fallback_reasons"].items()))
    return out


def _sum_counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    keys = [k for k, v in rows[0].items() if type(v) is int] if rows else []
    tot: dict[str, Any] = {k: int(sum(int(r[k]) for r in rows)) for k in keys}
    reasons: Counter[str] = Counter()
    for r in rows:
        reasons.update(r["fallback_reasons"])
    tot["fallback_reasons"] = dict(sorted(reasons.items()))
    tot["wells_any_fallback"] = int(sum(r["fallback"] > 0 for r in rows))
    tot["wells_numerical_failure"] = int(sum(r["numerical_failure_day"] is not None for r in rows))
    tot["wells_alert_starts_differ"] = int(sum(not r["alert_starts_equal"] for r in rows))
    tot["wells"] = len(rows)
    return tot


def evaluate(records: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """Development-only guard evaluation and stop rules on the run's records (all wells of
    each cell, valid or not, in well-ID order)."""
    res: dict[str, Any] = {"cells": {}, "guards": [], "stop_rules": {}}
    units: dict[str, np.ndarray] = {}
    for cell in CELLS:
        recs = list(records[cell])
        valid = [r for r in recs if r["status"] == "valid"]
        counts = [well_counts(r) for r in valid]
        tot = _sum_counts(counts)
        op = tot.get("op_days", 0)
        u = np.vstack([d2_unit(dict(r), cand="D2A", base="BASE") for r in valid])
        units[cell] = u
        tot["not_valid_wells"] = {
            s: n for s, n in sorted(Counter(r["status"] for r in recs).items()) if s != "valid"
        }
        tot["rates"] = {
            "identified": tot["identified"] / op if op else math.nan,
            "fallback": tot["fallback"] / op if op else math.nan,
            "missing_numerical": tot["missing_numerical"] / op if op else math.nan,
            "missing_c": tot["missing_c"] / op if op else math.nan,
            "missing_b": tot["missing_b"] / op if op else math.nan,
            "coverage_identified_days": (
                tot["covered_identified"] / tot["identified"] if tot["identified"] else math.nan
            ),
        }
        res["cells"][cell] = tot
    for si, (name, cells, kind, margin) in enumerate(D2_GUARDS):
        for cell in cells:
            if cell not in CELLS:
                res["guards"].append({"guard": name, "cell": cell, "kind": kind,
                                      "margin": margin, "outcome": "not_evaluated"})  # fmt: skip
                continue
            ci = CELLS.index(cell)
            w = boot_weights(len(units[cell]), BOOT_B, np.random.default_rng([BOOT_SEED, ci, si]))
            pt, vals = _vals(d2_stat(name, d2_agg(units[cell], w)))
            bd = bounds(pt, vals, GUARD_LEVEL)
            j = judge(bd, kind, margin)
            res["guards"].append({"guard": name, "cell": cell, "kind": kind, "margin": margin,
                                  **j, "outcome": _outcome(j["status"]), "point": pt,
                                  "lower": bd.lower, "upper": bd.upper,
                                  "undefined": bd.undefined})  # fmt: skip
    for name, cells, kind, margin in D2_BINARY:
        for cell in cells:
            if cell not in CELLS:
                res["guards"].append({"guard": name, "cell": cell, "kind": kind,
                                      "margin": margin, "outcome": "not_evaluated"})  # fmt: skip
                continue
            e, f, g, h = _paired(units[cell], name)
            j = newcombe_guard(e, f, g, h, kind, margin)
            res["guards"].append({"guard": name, "cell": cell, "kind": kind, "margin": margin,
                                  **j, "outcome": _outcome(j["status"])})  # fmt: skip
    sdc = next(g for g in res["guards"] if g["guard"] == "sd_cov" and g["cell"] == "P2")
    s2 = bool(sdc["point"] < S2_MIN)
    s3 = {c: bool(res["cells"][c]["rates"]["fallback"] > S3_MAX) for c in CELLS}
    s4 = [f"{g['guard']}:{g['cell']}" for g in res["guards"] if g["outcome"] == "fail"]
    res["stop_rules"] = {
        "S-2": {"triggered": s2, "p2_sd_cov_point": sdc["point"],
                "p2_sd_cov_lower_95": sdc["lower"]},
        "S-3": {"triggered": any(s3.values()), "by_cell": s3,
                "fallback_rate": {c: res["cells"][c]["rates"]["fallback"] for c in CELLS}},
        "S-4": {"triggered": bool(s4), "failed_guards": s4},
    }  # fmt: skip
    res["stop"] = s2 or any(s3.values()) or bool(s4)
    # Descriptive only (no decision): the D2 primary statistic on P2, wear MAE difference.
    w = boot_weights(len(units["P2"]), BOOT_B, np.random.default_rng([BOOT_SEED, 0, 99]))
    pt, vals = _vals(d2_stat("mae", d2_agg(units["P2"], w)))
    bd = bounds(pt, vals, GUARD_LEVEL)
    res["descriptive"] = {
        "p2_mae_difference": {"point": pt, "lower_95": bd.lower, "upper_95": bd.upper,
                              "note": "descriptive only; not a decision"},
    }  # fmt: skip
    return res
