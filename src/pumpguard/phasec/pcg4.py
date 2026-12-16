"""Phase C PC-G4 decisions for the selected candidates (registration section 10).

The frozen addendum (``docs/research/v06-phase-c-pc-g4-addendum.md``) fixes, for each
candidate, its configuration, base arm, target cell, target metric, direction and margin.
This module turns an evaluation archive into the section 10.4 decisions:

* **Improvement** on the target cell: candidate minus base, paired by well, jointly
  available; one-sided percentile bound at level 1 - 0.05/k_c from the cell's well-level
  bootstrap matrix (20,000 resamples, seed 20261219, one matrix per cell drawn in cell-table
  order from one generator).
* **Guards on R0** (section 10.5), each at one-sided 95 %: continuous and pooled guards from
  the R0 matrix, false-alert and false-flag wells from the Newcombe paired interval.
  Intersection-union: no multiplicity adjustment.
* **Accepted** if the improvement bound lies beyond the margin and every guard passes;
  **rejected** if the improvement's opposite bound lies short of the margin or any guard's
  opposite bound lies beyond its margin; **inconclusive** otherwise.
* **Missing-prediction sensitivity** (10.6): a candidate-missing / baseline-available
  assessment counts as a miss for coverage, and a well whose candidate MAE is undefined
  while the baseline's is defined takes the baseline's MAE. A decision that changes under
  the sensitivity is inconclusive.
* Registration 8.2: a bound within 2 Monte Carlo SE of its margin is fragile (inconclusive);
  more than 1 % undefined resamples makes a statistic not estimable (inconclusive).
* Registration 3.5/3.6: more than 1 % generation failures, or more than 1 % numerical
  failures, in R0 or the target cell makes the candidate's decision inconclusive.

Definitions (per PHDE assessment s of a valid well): *available* = the arm produced a
forecast; *jointly available* = available in both arms; *finite* = q90 <= 365, *open*
otherwise; *scored* = outcome not "unscorable". An arm's finite (open) coverage on the joint
set = covered / scored among its own finite (open) intervals on that set. Open/finite
transitions between arms are counted and reported.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .scoring import interval_summary, mc_se_percentile, well_metrics
from .stats import newcombe_paired

__all__ = [
    "ADDENDUM",
    "GUARDS",
    "PC_G4_ARMS",
    "PC_G4_SEED_IDS",
    "PC_G4_BOOT_SEED",
    "AddendumEntry",
    "decide_pc_g4",
    "pc_g4_seed_plan",
]

#: Registration 6.2, cell-table order -> inclusive seed-ID range.
PC_G4_SEED_IDS: dict[str, tuple[int, int]] = {
    "R0": (35000, 35099),
    "P2": (35100, 35199),
    "W2": (35200, 35299),
    "F2": (35300, 35399),
    "N2": (35400, 35499),
    "H3": (35500, 35599),
    "B2": (35600, 35699),
}
PC_G4_BOOT_SEED = 20261219
PC_G4_N_BOOT = 20000
N_DESCRIPTIVE = 2000
GUARD_LEVEL = 0.95
ENGINE = "phde"


@dataclass(frozen=True)
class AddendumEntry:
    """One frozen candidate (registration 10.3)."""

    candidate: str
    base_arm: str
    target_cell: str
    metric: str  # "wear_mae_wref" | "finite_coverage"
    direction: str  # "decrease" | "increase"
    margin: float  # in the metric's own units (fraction)

    @property
    def arm(self) -> str:
        return f"{self.base_arm}+{self.candidate}"


#: The selected candidates and the owner-confirmed margins (2026-12-15).
ADDENDUM: tuple[AddendumEntry, ...] = (
    AddendumEntry("CAND-2", "A-def", "P2", "wear_mae_wref", "decrease", 0.01),
    AddendumEntry("CAND-5", "A-def", "B2", "finite_coverage", "increase", 0.03),
)
#: Arms on identical measurements (registration 6.2): frozen baselines, candidates, A-orc.
PC_G4_ARMS: tuple[str, ...] = ("A-def", "A-match", *(e.arm for e in ADDENDUM), "A-orc")

#: Registration 10.5: (name, kind, margin, direction). ``le``: candidate - baseline must be
#: <= margin; ``ge``: >= margin; ``abs_le``: the candidate's own value <= margin.
GUARDS: tuple[tuple[str, str, float], ...] = (
    ("wear_mae_wref", "le", 0.001),
    ("false_alert_wells", "le", 0.03),
    ("brier_365", "le", 0.01),
    ("lower_quantile_abs_dev", "le", 0.03),
    ("false_flag_wells", "le", 0.03),
    ("availability", "ge", -0.01),
    ("finite_coverage", "ge", -0.03),
    ("open_coverage", "ge", -0.03),
    ("finite_coverage_candidate", "abs_le", 0.90),
    ("finite_width_rel", "le", 0.10),
    ("open_share", "le", 0.05),
    ("interval_score_rel", "le", 0.05),
)
WIDTH_GUARD_MIN_BASE_COVERAGE = 0.75


def pc_g4_seed_plan() -> dict[str, list[int]]:
    plan = {c: list(range(lo, hi + 1)) for c, (lo, hi) in PC_G4_SEED_IDS.items()}
    if sum(len(v) for v in plan.values()) != 700:
        raise RuntimeError("PC-G4 seed plan does not match registration 6.2")  # pragma: no cover
    return plan


# ------------------------------------------------------------------ per-well data


def _joint_rows(
    ra: list[dict[str, Any]], rb: list[dict[str, Any]]
) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[dict[str, Any]]]:
    """Assessment pairs available in both arms, and the baseline rows of the
    candidate-missing / baseline-available assessments."""
    if [x["day"] for x in ra] != [x["day"] for x in rb]:
        raise ValueError("arms have different prediction origins")
    joint, base_only = [], []
    for xa, xb in zip(ra, rb, strict=True):
        a_ok = xa["available"] and "interval" in xa
        b_ok = xb["available"] and "interval" in xb
        if a_ok and b_ok:
            joint.append((xa, xb))
        elif b_ok and not a_ok:
            base_only.append(xb)
    return joint, base_only


def wear_mae_pair(
    rec: dict[str, Any], cand_arm: str, base_arm: str
) -> dict[str, float | int | None]:
    """Per-well wear-MAE contrast (candidate - baseline) of PHDE vs w_ref on days >= 30.

    *Primary:* over the days on which **both** arms have a wear estimate (joint
    availability), mean |cand - w_ref| - mean |base - w_ref|; None without such a day.
    *Sensitivity (10.6):* the joint days plus the candidate-missing / baseline-available
    days, on which the candidate takes the baseline's error; None without such a day.
    Wells are then weighted equally in the contrast.
    """
    a, b = rec["arms"][cand_arm]["days"], rec["arms"][base_arm]["days"]
    if a["day"] != b["day"]:
        raise ValueError("arms have different daily records")
    wr = rec["truth_days"]["w_ref"]
    joint: list[float] = []
    sens: list[float] = []
    n_miss = 0
    for d, wc, wb in zip(a["day"], a[f"{ENGINE}_wear"], b[f"{ENGINE}_wear"], strict=True):
        if d < 30 or wr[d] is None or wb is None:
            continue
        eb = abs(wb - wr[d])
        if wc is None:
            n_miss += 1
            sens.append(0.0)  # the candidate takes the baseline's error
            continue
        diff = abs(wc - wr[d]) - eb
        joint.append(diff)
        sens.append(diff)
    return {
        "primary": float(np.mean(joint)) if joint else None,
        "sensitivity": float(np.mean(sens)) if sens else None,
        "joint_days": len(joint),
        "cand_missing_days": n_miss,
    }


def well_pair(rec: dict[str, Any], cand_arm: str, base_arm: str) -> dict[str, Any]:
    """Every per-well quantity a PC-G4 contrast needs (index 0 = candidate, 1 = baseline)."""
    mc = well_metrics(rec, cand_arm)[ENGINE]
    mb = well_metrics(rec, base_arm)[ENGINE]
    joint, base_only = _joint_rows(mc["assessments"], mb["assessments"])
    u: dict[str, Any] = {
        "mae": (mc["mae_wref"], mb["mae_wref"]),
        "mae_diff": wear_mae_pair(rec, cand_arm, base_arm),
        "false_alert": (bool(mc["false_alert"]), bool(mb["false_alert"])),
        "false_flag": (bool(mc["sensor_flag"]), bool(mb["sensor_flag"])),
        "eligible": (len(mc["assessments"]), len(mb["assessments"])),
        "available": tuple(
            sum(bool(r["available"] and "interval" in r) for r in m["assessments"])
            for m in (mc, mb)
        ),
        "joint": len(joint),
        "cand_missing_base_available": len(base_only),
    }
    # 10.6 sensitivity: the baseline's own scored forecasts at candidate-missing origins
    for kind, is_open in (("fin", False), ("opn", True)):
        rows = [
            r for r in base_only if r["interval"]["open"] == is_open and r["score"] != "unscorable"
        ]
        u[f"base_only_cov_{kind}"] = int(sum(r["score"] == "covered" for r in rows))
        u[f"base_only_n_{kind}"] = len(rows)
    for i in (0, 1):
        rows = [p[i] for p in joint]
        fin = [r for r in rows if not r["interval"]["open"]]
        opn = [r for r in rows if r["interval"]["open"]]
        fin_s = [r for r in fin if r["score"] != "unscorable"]
        opn_s = [r for r in opn if r["score"] != "unscorable"]
        lq = [r for r in rows if r["t_obs"] is not None or r["censor_c"] >= 365]
        iss = [r["interval_score"] for r in rows if "interval_score" in r]
        u[f"arm{i}"] = {
            "brier_sum": float(sum((r["p"][365] - r["y"][365]) ** 2 for r in rows)),
            "n": len(rows),
            "lq_below": int(sum(bool(r["below_q10"]) for r in lq)),
            "lq_n": len(lq),
            "fin_cov": int(sum(r["score"] == "covered" for r in fin_s)),
            "fin_n": len(fin_s),
            "opn_cov": int(sum(r["score"] == "covered" for r in opn_s)),
            "opn_n": len(opn_s),
            "open": len(opn),
            "width_sum": float(sum(r["interval"]["q90"] - r["interval"]["q10"] for r in fin)),
            "width_n": len(fin),
            "is_sum": float(sum(iss)),
            "is_n": len(iss),
        }
    t = {"finite_both": 0, "open_both": 0, "finite_to_open": 0, "open_to_finite": 0}
    for xa, xb in joint:
        oa, ob = xa["interval"]["open"], xb["interval"]["open"]
        t[
            "open_both"
            if oa and ob
            else "finite_to_open"
            if oa
            else "open_to_finite"
            if ob
            else ("finite_both")
        ] += 1
    u["transitions"] = t
    return u


# ------------------------------------------------------------------ statistics


def _cols(units: Sequence[dict[str, Any]], arm: int, key: str) -> np.ndarray:
    return np.array([u[f"arm{arm}"][key] for u in units], dtype=float)


def _ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray | None) -> np.ndarray | float:
    if idx is None:
        d = den.sum()
        return float(num.sum() / d) if d > 0 else math.nan
    n_, d_ = num[idx].sum(axis=1), den[idx].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(d_ > 0, n_ / np.where(d_ > 0, d_, 1), np.nan)


def _statistic(
    name: str, units: Sequence[dict[str, Any]], idx: np.ndarray | None, sensitivity: bool
) -> Any:
    """Candidate - baseline (or the candidate's own value for ``*_candidate``) for the whole
    sample (idx None) or each resample row. NaN = undefined."""
    if name == "wear_mae_wref":
        key = "sensitivity" if sensitivity else "primary"
        d = [u["mae_diff"][key] for u in units]
        v = np.array([math.nan if x is None else x for x in d], dtype=float)
        if idx is None:
            f = v[np.isfinite(v)]
            return float(f.mean()) if f.size else math.nan
        x = v[idx]
        ok = np.isfinite(x)
        cnt = ok.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(cnt > 0, np.where(ok, x, 0).sum(axis=1) / np.maximum(cnt, 1), np.nan)
    if name in ("finite_coverage", "open_coverage", "finite_coverage_candidate"):
        kind = "opn" if name == "open_coverage" else "fin"
        miss = np.array([u["cand_missing_base_available"] for u in units], dtype=float)
        c_num, c_den = _cols(units, 0, f"{kind}_cov"), _cols(units, 0, f"{kind}_n")
        if sensitivity:
            c_den = c_den + miss
        cand = _ratio(c_num, c_den, idx)
        if name == "finite_coverage_candidate":
            return cand
        b_num, b_den = _cols(units, 1, f"{kind}_cov"), _cols(units, 1, f"{kind}_n")
        if sensitivity:
            # the baseline keeps its own forecasts at those origins: they enter its
            # denominators through the baseline-available rows
            b_num = b_num + np.array([u.get("base_only_cov_" + kind, 0) for u in units])
            b_den = b_den + np.array([u.get("base_only_n_" + kind, 0) for u in units])
        return cand - _ratio(b_num, b_den, idx)
    if name == "brier_365":
        return _ratio(_cols(units, 0, "brier_sum"), _cols(units, 0, "n"), idx) - _ratio(
            _cols(units, 1, "brier_sum"), _cols(units, 1, "n"), idx
        )
    if name == "lower_quantile_abs_dev":
        ea = _ratio(_cols(units, 0, "lq_below"), _cols(units, 0, "lq_n"), idx)
        eb = _ratio(_cols(units, 1, "lq_below"), _cols(units, 1, "lq_n"), idx)
        return np.abs(ea - 0.10) - np.abs(eb - 0.10)
    if name == "availability":
        av = np.array([u["available"] for u in units], dtype=float).reshape(-1, 2)
        el = np.array([u["eligible"] for u in units], dtype=float).reshape(-1, 2)
        return _ratio(av[:, 0], el[:, 0], idx) - _ratio(av[:, 1], el[:, 1], idx)
    if name == "open_share":
        n = _cols(units, 0, "n")
        return _ratio(_cols(units, 0, "open"), n, idx) - _ratio(_cols(units, 1, "open"), n, idx)
    if name in ("finite_width_rel", "interval_score_rel"):
        s, k = ("width_sum", "width_n") if name == "finite_width_rel" else ("is_sum", "is_n")
        a = np.asarray(_ratio(_cols(units, 0, s), _cols(units, 0, k), idx), dtype=float)
        b = np.asarray(_ratio(_cols(units, 1, s), _cols(units, 1, k), idx), dtype=float)
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.where(b != 0, a / np.where(b != 0, b, 1.0), np.nan) - 1.0
        return float(r) if idx is None else r
    raise KeyError(name)


def _one_sided(vals: np.ndarray, point: float, level: float) -> dict[str, Any]:
    """Upper and lower one-sided ``level`` percentile bounds with Monte Carlo SE."""
    s = interval_summary(vals, None if not math.isfinite(point) else point, ())
    if not s["estimable"]:
        return {**s, "upper": None, "lower": None}
    f = vals[np.isfinite(vals)]
    hi_p, lo_p = 100 * level, 100 * (1 - level)
    hi, lo = np.percentile(f, [hi_p, lo_p])
    return {
        **s,
        "upper": float(hi),
        "upper_mc_se": mc_se_percentile(f, hi_p / 100),
        "lower": float(lo),
        "lower_mc_se": mc_se_percentile(f, lo_p / 100),
    }


def _judge(b: dict[str, Any], kind: str, margin: float) -> str:
    """pass / fail / undetermined / fragile / not_estimable for an ``le`` / ``ge`` bound.
    ``le``: pass if upper <= margin, fail if lower > margin. ``ge``: mirrored."""
    if b.get("upper") is None:
        return "not_estimable"
    if kind == "ge":
        good, good_se, bad, bad_se = b["lower"], b["lower_mc_se"], b["upper"], b["upper_mc_se"]
        passed, failed = good >= margin, bad < margin
    else:
        good, good_se, bad, bad_se = b["upper"], b["upper_mc_se"], b["lower"], b["lower_mc_se"]
        passed, failed = good <= margin, bad > margin
    if passed:
        return "fragile" if abs(good - margin) <= 2 * good_se else "pass"
    if failed:
        return "fragile" if abs(bad - margin) <= 2 * bad_se else "fail"
    return "undetermined"


def _binary_guard(units: Sequence[dict[str, Any]], key: str, margin: float) -> dict[str, Any]:
    pairs = [u[key] for u in units]
    e = sum(a and b for a, b in pairs)
    f = sum(a and not b for a, b in pairs)
    g = sum(b and not a for a, b in pairs)
    h = len(pairs) - e - f - g
    if not pairs:
        return {"status": "not_estimable", "table_e_f_g_h": [0, 0, 0, 0]}
    # one-sided 95 % bounds = the two-sided 90 % Newcombe interval's ends
    lo, hi = newcombe_paired(e, f, g, h, 2 * GUARD_LEVEL - 1)
    status = "pass" if hi <= margin else "fail" if lo > margin else "undetermined"
    return {
        "table_e_f_g_h": [e, f, g, h],
        "point": (f - g) / len(pairs),
        "lower": lo,
        "upper": hi,
        "status": status,
    }


def _guards(
    units: Sequence[dict[str, Any]], idx: np.ndarray, sensitivity: bool
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    base_cov = _ratio(_cols(units, 1, "fin_cov"), _cols(units, 1, "fin_n"), None)
    for name, kind, margin in GUARDS:
        if name == "false_alert_wells":
            out[name] = _binary_guard(units, "false_alert", margin)
            continue
        if name == "false_flag_wells":
            out[name] = _binary_guard(units, "false_flag", margin)
            continue
        if (
            name == "finite_width_rel"
            and math.isfinite(base_cov)
            and base_cov < WIDTH_GUARD_MIN_BASE_COVERAGE
        ):  # an undefined baseline coverage leaves the guard to its own (undefined) bound
            out[name] = {
                "status": "pass",
                "note": f"not applicable: baseline finite coverage {base_cov:.4f} < 0.75",
            }
            continue
        point = float(_statistic(name, units, None, sensitivity))
        b = _one_sided(_statistic(name, units, idx, sensitivity), point, GUARD_LEVEL)
        out[name] = {
            **b,
            "margin": margin,
            "kind": kind,
            "status": _judge(b, "ge" if kind == "ge" else "le", margin),
        }
    return out


def _improvement(
    e: AddendumEntry,
    units: Sequence[dict[str, Any]],
    idx: np.ndarray,
    level: float,
    sensitivity: bool,
) -> dict[str, Any]:
    point = float(_statistic(e.metric, units, None, sensitivity))
    b = _one_sided(_statistic(e.metric, units, idx, sensitivity), point, level)
    # favourable direction: decrease -> contrast <= -margin; increase -> >= +margin
    status = _judge(b, "le", -e.margin) if e.direction == "decrease" else _judge(b, "ge", e.margin)
    m = {"pass": "beyond_margin", "fail": "short_of_margin"}
    return {
        **b,
        "margin": e.margin,
        "direction": e.direction,
        "level": level,
        "status": m.get(status, status),
    }


def _combine(
    imp: dict[str, Any], guards: dict[str, dict[str, Any]], bad: str | None
) -> dict[str, Any]:
    g = {k: v["status"] for k, v in guards.items()}
    if imp["status"] == "short_of_margin" or "fail" in g.values():
        decision = "rejected"
    elif imp["status"] == "beyond_margin" and all(s == "pass" for s in g.values()):
        decision = "accepted"
    else:
        decision = "inconclusive"
    out = {"decision": decision, "improvement_status": imp["status"], "guard_status": g}
    if bad is not None and decision != "inconclusive":
        out = {**out, "would_be": decision, "decision": "inconclusive", "reason": bad}
    return out


def decide_pc_g4(
    records: dict[str, list[dict[str, Any]]],
    *,
    registered_counts: dict[str, int],
    n_boot: int = PC_G4_N_BOOT,
    boot_seed: int = PC_G4_BOOT_SEED,
    addendum: Sequence[AddendumEntry] = ADDENDUM,
) -> dict[str, Any]:
    """Registration 10.4-10.6 decisions for every addendum candidate. ``records`` maps cell
    (cell-table order) -> every generated record of that cell."""
    rng = np.random.default_rng(boot_seed)
    cells = list(records)
    valid = {c: [r for r in records[c] if r["status"] == "valid"] for c in cells}
    idx = {c: rng.integers(0, max(len(valid[c]), 1), size=(n_boot, len(valid[c]))) for c in cells}
    status = {}
    for c in cells:
        rs = records[c]
        gf = sum(r["status"] == "generation_failure" for r in rs)
        nf = sum(r["status"] == "numerical_failure" for r in rs)
        status[c] = {
            "registered": registered_counts[c],
            "generated": len(rs),
            "generation_failures": gf,
            "numerical_failures": nf,
            "valid": len(valid[c]),
            "generation_failure_over_1pct": gf > 0.01 * registered_counts[c],
            "numerical_failure_over_1pct": nf > 0.01 * (len(rs) - gf),
        }
    k_c = len(addendum)
    level = 1 - 0.05 / k_c
    out: dict[str, Any] = {
        "k_c": k_c,
        "improvement_level": level,
        "guard_level": GUARD_LEVEL,
        "resamples": n_boot,
        "boot_seed": boot_seed,
        "cell_order": cells,
        "status": status,
        "addendum": [asdict(e) for e in addendum],
        "candidates": {},
    }
    for e in addendum:
        if "R0" not in cells or e.target_cell not in cells:
            raise ValueError("archive lacks R0 or the target cell")
        bad = None
        for c in dict.fromkeys(("R0", e.target_cell)):
            if status[c]["generation_failure_over_1pct"]:
                bad = f"generation failures over 1 % in {c}"
            elif status[c]["numerical_failure_over_1pct"]:
                bad = f"numerical failures over 1 % in {c}"
        tgt = [well_pair(r, e.arm, e.base_arm) for r in valid[e.target_cell]]
        r0 = [well_pair(r, e.arm, e.base_arm) for r in valid["R0"]]
        res: dict[str, Any] = {}
        for sens in (False, True):
            imp = _improvement(e, tgt, idx[e.target_cell], level, sens)
            guards = _guards(r0, idx["R0"], sens)
            res["sensitivity_10_6" if sens else "primary"] = {
                "improvement": imp,
                "guards": guards,
                **_combine(imp, guards, bad),
            }
        prim, sens_d = res["primary"]["decision"], res["sensitivity_10_6"]["decision"]
        final = prim
        reason = res["primary"].get("reason")
        if prim != sens_d and prim != "inconclusive":
            final, reason = "inconclusive", "missing-prediction sensitivity changes the decision"
        tot = dict.fromkeys(("finite_both", "open_both", "finite_to_open", "open_to_finite"), 0)
        for u in tgt:
            for k, v in u["transitions"].items():
                tot[k] += v
        res["decision"] = final
        if reason:
            res["reason"] = reason
        res["counts"] = {
            "target_cell": e.target_cell,
            "target_valid_wells": len(tgt),
            "r0_valid_wells": len(r0),
            "target_joint_assessments": sum(u["joint"] for u in tgt),
            "target_cand_missing_base_available": sum(
                u["cand_missing_base_available"] for u in tgt
            ),
            "r0_cand_missing_base_available": sum(u["cand_missing_base_available"] for u in r0),
            "target_transitions": tot,
            "target_mae_defined_both": sum(u["mae_diff"]["primary"] is not None for u in tgt),
            "target_wear_joint_days": sum(u["mae_diff"]["joint_days"] for u in tgt),
            "target_wear_cand_missing_days": sum(u["mae_diff"]["cand_missing_days"] for u in tgt),
            "r0_wear_cand_missing_days": sum(u["mae_diff"]["cand_missing_days"] for u in r0),
        }
        out["candidates"][e.candidate] = res
    return out
