#!/usr/bin/env python
"""Independent recomputation of a PC-G4 archive (registration sections 10 and 12).

Does **not** import ``pumpguard``. From the archive files alone, with its own code, it checks:

1. **Integrity:** the SHA-256 of every file listed in ``manifest.json``, and that every
   archive file is listed.
2. **Inventory:** the cell order and seed IDs against its own copy of the registration 6.2
   table (registered run) or the manifest's contiguous development block (dry run); one
   record per seed ID, the right cell; every valid well carries exactly the manifest's arms,
   which must be the frozen arms; every other well none.
   **Registered structure** of every valid well in every arm: daily records on days
   1..n with n <= T_mon = 548, PHDE prediction origins on days 28, 42, ... <= n (identical
   across arms), 300 particles in every available forecast, truth records covering the
   monitoring period, event days within T_truth = 2000; the manifest's t_mon and t_truth.
3. **Counts and failure rules:** registered, generated, generation failures, numerical
   failures N and valid wells per cell; the 1 % rules for R0 and each target cell.
4. **The frozen addendum** (typed here independently) against the manifest and the
   decisions file.
5. **Every PC-G4 decision end to end**, for the primary analysis and the section 10.6
   missing-prediction sensitivity: per-well quantities re-derived from the raw arms (PHDE
   wear-MAE contrast vs w_ref on days >= 30 where both arms estimate wear, equal well
   weight, with the 10.6 baseline-error imputation on candidate-missing days; false wear
   alerts at alert start with w_ref < 0.05; sensor flags; per-assessment intervals q10/q90
   from the particle histograms by the order-statistic rule; scores by the A4 6.2 rule;
   p_365; lower-quantile exceedance; interval scores), joint availability, the seeded
   well-level bootstrap (one matrix per cell in cell-table order from one generator),
   one-sided percentile bounds, Monte Carlo SE (improvement and guards), undefined-resample
   counts, fragility, estimability (empty well sets and zero denominators are undefined,
   never errors), the Newcombe (1998) method 10 paired interval (own implementation), the
   width-guard applicability rule, the improvement and guard statuses, the final decision
   with the sensitivity rule, and the counts.

Exit 0 only if every value agrees (floats to a relative 1e-9). Descriptive tables
(``analysis.json``) are not recomputed.

Usage: python -I scripts/phasec/pc_g4_recompute.py ARCHIVE_DIR --out SUMMARY.json
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import norm

TOL = 1e-9
T_TRUTH = 2000  # registration: truth horizon (days)
T_MON = 548  # D-45: monitoring duration (days)
N_PARTICLES = 300  # registration 6: advisor particles per assessment
FIRST_ORIGIN, ORIGIN_EVERY = 28, 14  # prediction origins: days 28, 42, ...
#: Registration 6.2, typed here independently.
REGISTERED_SEEDS: dict[str, tuple[int, int]] = {
    "R0": (35000, 35099),
    "P2": (35100, 35199),
    "W2": (35200, 35299),
    "F2": (35300, 35399),
    "N2": (35400, 35499),
    "H3": (35500, 35599),
    "B2": (35600, 35699),
}
REGISTERED_ARMS = ["A-def", "A-match", "A-def+CAND-2", "A-def+CAND-5", "A-orc"]
BOOT_SEED = 20261219
#: Frozen addendum: candidate, base arm, target cell, metric, direction, margin.
ADDENDUM = [
    ["CAND-2", "A-def", "P2", "wear_mae_wref", "decrease", 0.01],
    ["CAND-5", "A-def", "B2", "finite_coverage", "increase", 0.03],
]
#: Registration 10.5 guards on R0: name -> (kind, margin).
GUARDS = {
    "wear_mae_wref": ("le", 0.001),
    "false_alert_wells": ("le", 0.03),
    "brier_365": ("le", 0.01),
    "lower_quantile_abs_dev": ("le", 0.03),
    "false_flag_wells": ("le", 0.03),
    "availability": ("ge", -0.01),
    "finite_coverage": ("ge", -0.03),
    "open_coverage": ("ge", -0.03),
    "finite_coverage_candidate": ("abs_le", 0.90),
    "finite_width_rel": ("le", 0.10),
    "open_share": ("le", 0.05),
    "interval_score_rel": ("le", 0.05),
}


def load(d: Path, cell: str) -> list[dict[str, Any]]:
    with gzip.open(d / f"wells_{cell}.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(x) for x in fh]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- per-well quantities


def mae_diff(rec: dict[str, Any], cand: str, base: str) -> dict[str, Any]:
    """Wear-MAE contrast on the days >= 30 where both arms estimate wear (primary), and with
    the candidate-missing / baseline-available days taking the baseline's error (10.6)."""
    a, b = rec["arms"][cand]["days"], rec["arms"][base]["days"]
    wr = rec["truth_days"]["w_ref"]
    j_c, j_b, s_c, s_b = 0.0, 0.0, 0.0, 0.0
    nj = nm = 0
    for i, d in enumerate(b["day"]):
        wb = b["phde_wear"][i]
        if d < 30 or wr[d] is None or wb is None:
            continue
        eb = abs(wb - wr[d])
        wc = a["phde_wear"][i] if a["day"][i] == d else None
        if wc is None:
            nm += 1
            s_c += eb
            s_b += eb
            continue
        ec = abs(wc - wr[d])
        nj += 1
        j_c, j_b, s_c, s_b = j_c + ec, j_b + eb, s_c + ec, s_b + eb
    ns = nj + nm
    return {
        "primary": (j_c - j_b) / nj if nj else None,
        "sensitivity": (s_c - s_b) / ns if ns else None,
        "joint_days": nj,
        "missing_days": nm,
    }


def false_alert(rec: dict[str, Any], arm: str) -> bool:
    a = rec["arms"][arm]["days"]
    wr = rec["truth_days"]["w_ref"]
    prev = False
    for d, f in zip(a["day"], a["alert_phde"], strict=True):
        if f and not prev and wr[d] is not None and wr[d] < 0.05:
            return True
        prev = bool(f)
    return False


def flagged(rec: dict[str, Any], arm: str) -> bool:
    return any(bool(x) for x in rec["arms"][arm]["days"]["flag_phde"])


def rows(rec: dict[str, Any], arm: str) -> list[tuple[int, dict[str, Any] | None]]:
    """One (origin, entry) per PHDE origin: entry None if unavailable, else the scored
    quantities."""
    ev = rec["event"]
    out: list[tuple[int, dict[str, Any] | None]] = []
    for a in rec["arms"][arm]["assessments"]:
        if a["engine"] != "phde":
            continue
        if not a["available"] or "particles" not in a:
            out.append((int(a["day"]), None))
            continue
        s = int(a["day"])
        days = sorted(d for d, _, k in a["particles"] for _ in range(k))
        n = len(days)
        q10 = days[max(math.ceil(0.1 * n) - 1, 0)]
        q90 = days[max(math.ceil(0.9 * n) - 1, 0)]
        is_open = q90 > 365
        t = None if ev is None else int(ev["day"]) - s
        c = T_TRUTH - s
        low = float(min(q10, 366)) if q10 <= 365 else 365.0
        if t is not None:
            score = "miss" if t < low else "covered" if is_open or t <= q90 else "miss"
        elif not is_open:
            score = "miss" if q90 <= c else "unscorable"
        else:
            score = "covered" if low <= c else "unscorable"
        p365 = sum(d <= 365 for d in days) / n
        y365 = int(t is not None and t <= 365)
        r = {
            "day": s,
            "open": is_open,
            "score": score,
            "sq": (p365 - y365) ** 2,
            "lq": t is not None or c >= 365,
            "below": bool(t is not None and t < q10),
            "width": q90 - q10,
        }
        if not is_open and t is not None:
            r["is"] = (q90 - q10) + 10.0 * (max(q10 - t, 0) + max(t - q90, 0))
        out.append((s, r))
    return out


def structure_problems(rec: dict[str, Any], arms: list[str]) -> list[str]:
    """Registered structure of one valid well: monitoring days, prediction origins and
    particle counts in every arm, truth horizon. Returns the problems found."""
    out: list[str] = []
    n = int(rec["n_measurements"])
    if not 1 <= n <= T_MON:
        out.append(f"n_measurements {n} outside 1..{T_MON}")
    want_days = list(range(1, n + 1))
    want_origins = list(range(FIRST_ORIGIN, n + 1, ORIGIN_EVERY))
    for k, v in rec["truth_days"].items():
        if len(v) != n + 2:
            out.append(f"truth_days[{k}] has {len(v)} days, not {n + 2}")
    ev = rec["event"]
    if ev is not None and not 0 < int(ev["day"]) <= T_TRUTH:
        out.append(f"event day {ev['day']} outside 1..{T_TRUTH}")
    for arm in arms:
        a = rec["arms"][arm]
        if a["days"]["day"] != want_days:
            out.append(f"{arm}: daily records are not days 1..{n}")
        og = [int(x["day"]) for x in a["assessments"] if x["engine"] == "phde"]
        if og != want_origins:
            out.append(f"{arm}: PHDE origins are not {FIRST_ORIGIN}, +{ORIGIN_EVERY} .. {n}")
        for x in a["assessments"]:
            if x["engine"] == "phde" and x["available"] and "particles" in x:
                tot = sum(int(c) for _, _, c in x["particles"])
                if tot != N_PARTICLES:
                    out.append(f"{arm} day {x['day']}: {tot} particles, not {N_PARTICLES}")
    return out


def unit(rec: dict[str, Any], cand: str, base: str) -> dict[str, Any]:
    rc, rb = rows(rec, cand), rows(rec, base)
    if [x[0] for x in rc] != [x[0] for x in rb]:
        raise SystemExit("arms have different prediction origins")
    rc, rb = [x[1] for x in rc], [x[1] for x in rb]
    joint = [(x, y) for x, y in zip(rc, rb, strict=True) if x is not None and y is not None]
    base_only = [y for x, y in zip(rc, rb, strict=True) if x is None and y is not None]
    u: dict[str, Any] = {
        "mae": mae_diff(rec, cand, base),
        "fa": (false_alert(rec, cand), false_alert(rec, base)),
        "flag": (flagged(rec, cand), flagged(rec, base)),
        "elig": (len(rc), len(rb)),
        "avail": (sum(x is not None for x in rc), sum(x is not None for x in rb)),
        "joint": len(joint),
        "miss": len(base_only),
    }
    for kind, op in (("fin", False), ("opn", True)):
        sc = [y for y in base_only if y["open"] == op and y["score"] != "unscorable"]
        u[f"bo_cov_{kind}"] = sum(y["score"] == "covered" for y in sc)
        u[f"bo_n_{kind}"] = len(sc)
    for i in (0, 1):
        rs = [p[i] for p in joint]
        d: dict[str, float] = {"n": len(rs), "sq": sum(r["sq"] for r in rs)}
        lq = [r for r in rs if r["lq"]]
        d["lq_b"], d["lq_n"] = sum(r["below"] for r in lq), len(lq)
        for kind, op in (("fin", False), ("opn", True)):
            sc = [r for r in rs if r["open"] == op and r["score"] != "unscorable"]
            d[f"{kind}_c"], d[f"{kind}_n"] = sum(r["score"] == "covered" for r in sc), len(sc)
        fin = [r for r in rs if not r["open"]]
        d["open"] = len(rs) - len(fin)
        d["w_s"], d["w_n"] = sum(r["width"] for r in fin), len(fin)
        iss = [r["is"] for r in rs if "is" in r]
        d["is_s"], d["is_n"] = sum(iss), len(iss)
        u[i] = d
    t = {"finite_both": 0, "open_both": 0, "finite_to_open": 0, "open_to_finite": 0}
    for x, y in joint:
        if x["open"] and y["open"]:
            t["open_both"] += 1
        elif x["open"]:
            t["finite_to_open"] += 1
        elif y["open"]:
            t["open_to_finite"] += 1
        else:
            t["finite_both"] += 1
    u["transitions"] = t
    return u


# ---------------------------------------------------------------- statistics


def ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray | None) -> Any:
    if idx is None:
        return float(num.sum() / den.sum()) if den.sum() > 0 else math.nan
    out = np.full(idx.shape[0], np.nan)
    for i, row in enumerate(idx):
        dd = den[row].sum()
        if dd > 0:
            out[i] = num[row].sum() / dd
    return out


def col(units: list[dict[str, Any]], i: int, k: str) -> np.ndarray:
    return np.array([u[i][k] for u in units], dtype=float).reshape(-1)


def stat(name: str, units: list[dict[str, Any]], idx: np.ndarray | None, sens: bool) -> Any:
    if name == "wear_mae_wref":
        v = [u["mae"]["sensitivity" if sens else "primary"] for u in units]
        a = np.array([math.nan if x is None else x for x in v], dtype=float)
        if idx is None:
            f = a[np.isfinite(a)]
            return float(f.mean()) if f.size else math.nan
        out = np.full(idx.shape[0], np.nan)
        for i, row in enumerate(idx):
            f = a[row]
            f = f[np.isfinite(f)]
            if f.size:
                out[i] = f.mean()
        return out
    if name in ("finite_coverage", "open_coverage", "finite_coverage_candidate"):
        k = "opn" if name == "open_coverage" else "fin"
        miss = np.array([u["miss"] for u in units], dtype=float)
        cn, cd = col(units, 0, f"{k}_c"), col(units, 0, f"{k}_n") + (miss if sens else 0)
        c = ratio(cn, cd, idx)
        if name == "finite_coverage_candidate":
            return c
        bn, bd = col(units, 1, f"{k}_c"), col(units, 1, f"{k}_n")
        if sens:
            bn = bn + np.array([u[f"bo_cov_{k}"] for u in units], dtype=float)
            bd = bd + np.array([u[f"bo_n_{k}"] for u in units], dtype=float)
        return c - ratio(bn, bd, idx)
    if name == "brier_365":
        return ratio(col(units, 0, "sq"), col(units, 0, "n"), idx) - ratio(
            col(units, 1, "sq"), col(units, 1, "n"), idx
        )
    if name == "lower_quantile_abs_dev":
        ea = ratio(col(units, 0, "lq_b"), col(units, 0, "lq_n"), idx)
        eb = ratio(col(units, 1, "lq_b"), col(units, 1, "lq_n"), idx)
        return np.abs(ea - 0.1) - np.abs(eb - 0.1)
    if name == "availability":
        av = np.array([u["avail"] for u in units], dtype=float).reshape(-1, 2)
        el = np.array([u["elig"] for u in units], dtype=float).reshape(-1, 2)
        return ratio(av[:, 0], el[:, 0], idx) - ratio(av[:, 1], el[:, 1], idx)
    if name == "open_share":
        n = col(units, 0, "n")
        return ratio(col(units, 0, "open"), n, idx) - ratio(col(units, 1, "open"), n, idx)
    s, k = ("w_s", "w_n") if name == "finite_width_rel" else ("is_s", "is_n")
    a = np.asarray(ratio(col(units, 0, s), col(units, 0, k), idx), dtype=float)
    b = np.asarray(ratio(col(units, 1, s), col(units, 1, k), idx), dtype=float)
    out = np.full(a.shape, np.nan)
    ok = np.isfinite(a) & np.isfinite(b) & (b != 0)
    out[ok] = a[ok] / b[ok] - 1.0
    return float(out) if idx is None else out


def mc_se(sorted_vals: np.ndarray, p: float) -> float:
    b = sorted_vals.size
    if b < 10:
        return math.inf
    half = 1.96 * math.sqrt(b * p * (1 - p))
    lo = sorted_vals[max(int(math.floor(b * p - half)), 0)]
    hi = sorted_vals[min(int(math.ceil(b * p + half)), b - 1)]
    return float((hi - lo) / (2 * 1.96))


def bounds(boot: np.ndarray, level: float) -> dict[str, Any]:
    fin = np.sort(boot[np.isfinite(boot)])
    und = boot.size - fin.size
    if fin.size == 0 or und > 0.01 * boot.size:
        return {"estimable": False, "undefined": int(und)}
    hi = float(np.percentile(fin, 100 * level))
    lo = float(np.percentile(fin, 100 * (1 - level)))
    return {
        "estimable": True,
        "undefined": int(und),
        "upper": hi,
        "lower": lo,
        "upper_se": mc_se(fin, level),
        "lower_se": mc_se(fin, 1 - level),
    }


def judge(b: dict[str, Any], kind: str, margin: float) -> str:
    if not b["estimable"]:
        return "not_estimable"
    if kind == "ge":
        good, gse, bad, bse = b["lower"], b["lower_se"], b["upper"], b["upper_se"]
        ok, ko = good >= margin, bad < margin
    else:
        good, gse, bad, bse = b["upper"], b["upper_se"], b["lower"], b["lower_se"]
        ok, ko = good <= margin, bad > margin
    if ok:
        return "fragile" if abs(good - margin) <= 2 * gse else "pass"
    if ko:
        return "fragile" if abs(bad - margin) <= 2 * bse else "fail"
    return "undetermined"


def wilson(x: int, n: int, z: float) -> tuple[float, float]:
    p = x / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return mid - hw, mid + hw


def newcombe10(e: int, f: int, g: int, h: int, level: float) -> tuple[float, float]:
    """Newcombe (1998) method 10, paired difference (e + f)/n - (e + g)/n."""
    n = e + f + g + h
    z = float(norm.ppf(1 - (1 - level) / 2))
    p1, p2 = (e + f) / n, (e + g) / n
    l1, u1 = wilson(e + f, n, z)
    l2, u2 = wilson(e + g, n, z)
    den = (e + f) * (g + h) * (e + g) * (f + h)
    num = float(e * h - f * g)
    if e * h > f * g:
        num = max(e * h - f * g - n / 2, 0.0)
    phi = 0.0 if den == 0 else num / math.sqrt(den)
    d = math.sqrt(max((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2, 0.0))
    u = math.sqrt(max((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2, 0.0))
    return (f - g) / n - d, (f - g) / n + u


# ---------------------------------------------------------------- checks


class Checks:
    def __init__(self) -> None:
        self.items: list[tuple[str, Any, Any, bool]] = []

    def close(self, name: str, mine: Any, theirs: Any) -> None:
        if isinstance(mine, float) and math.isnan(mine):
            mine = None  # the package records an undefined point as null
        if mine is None or theirs is None:
            ok = mine is None and theirs is None
        elif isinstance(mine, bool | str | int | list | dict) and not isinstance(mine, float):
            ok = mine == theirs
        else:
            m, t = float(mine), float(theirs)
            ok = (math.isnan(m) and math.isnan(t)) or math.isclose(m, t, rel_tol=TOL, abs_tol=1e-12)
        self.items.append((name, mine, theirs, ok))


def candidate_checks(
    ck: Checks,
    cname: str,
    entry: list[Any],
    valid: dict[str, list[dict[str, Any]]],
    idx: dict[str, np.ndarray],
    level: float,
    bad: str | None,
    theirs: dict[str, Any],
) -> None:
    _, base, cell, metric, direction, margin = entry
    arm = f"{base}+{cname}"
    tgt = [unit(r, arm, base) for r in valid[cell]]
    r0 = [unit(r, arm, base) for r in valid["R0"]]
    decided = {}
    for sens, key in ((False, "primary"), (True, "sensitivity_10_6")):
        th = theirs[key]
        tag = f"{cname}:{key}"
        # improvement
        pt = float(stat(metric, tgt, None, sens))
        b = bounds(stat(metric, tgt, idx[cell], sens), level)
        ti = th["improvement"]
        ck.close(f"{tag}:improvement:point", pt, ti["point"])
        ck.close(f"{tag}:improvement:estimable", b["estimable"], ti["estimable"])
        ck.close(f"{tag}:improvement:undefined", b["undefined"], ti.get("undefined"))
        if b["estimable"]:
            for k, t in (
                ("upper", "upper"),
                ("lower", "lower"),
                ("upper_se", "upper_mc_se"),
                ("lower_se", "lower_mc_se"),
            ):
                ck.close(f"{tag}:improvement:{k}", b[k], ti[t])
        st = judge(b, "le", -margin) if direction == "decrease" else judge(b, "ge", margin)
        st = {"pass": "beyond_margin", "fail": "short_of_margin"}.get(st, st)
        ck.close(f"{tag}:improvement:status", st, ti["status"])
        # guards on R0
        base_cov = float(stat("finite_coverage_candidate", [_swap(u) for u in r0], None, False))
        gs = {}
        for g, (kind, m) in GUARDS.items():
            tg = th["guards"][g]
            if g in ("false_alert_wells", "false_flag_wells"):
                key2 = "fa" if g == "false_alert_wells" else "flag"
                pairs = [u[key2] for u in r0]
                e = sum(a and c for a, c in pairs)
                f = sum(a and not c for a, c in pairs)
                gg = sum(c and not a for a, c in pairs)
                h = len(pairs) - e - f - gg
                ck.close(f"{tag}:{g}:table", [e, f, gg, h], tg["table_e_f_g_h"])
                if not pairs:
                    s2 = "not_estimable"
                else:
                    lo, hi = newcombe10(e, f, gg, h, 0.90)
                    s2 = "pass" if hi <= m else "fail" if lo > m else "undetermined"
                    ck.close(f"{tag}:{g}:lower", lo, tg["lower"])
                    ck.close(f"{tag}:{g}:upper", hi, tg["upper"])
            elif g == "finite_width_rel" and math.isfinite(base_cov) and base_cov < 0.75:
                s2 = "pass"
                ck.close(f"{tag}:{g}:not_applicable", True, "note" in tg)
            else:
                p2 = float(stat(g, r0, None, sens))
                bb = bounds(stat(g, r0, idx["R0"], sens), 0.95)
                ck.close(f"{tag}:{g}:point", p2, tg["point"])
                ck.close(f"{tag}:{g}:estimable", bb["estimable"], tg["estimable"])
                ck.close(f"{tag}:{g}:undefined", bb["undefined"], tg.get("undefined"))
                if bb["estimable"]:
                    ck.close(f"{tag}:{g}:upper", bb["upper"], tg["upper"])
                    ck.close(f"{tag}:{g}:lower", bb["lower"], tg["lower"])
                    ck.close(f"{tag}:{g}:upper_se", bb["upper_se"], tg.get("upper_mc_se"))
                    ck.close(f"{tag}:{g}:lower_se", bb["lower_se"], tg.get("lower_mc_se"))
                s2 = judge(bb, "ge" if kind == "ge" else "le", m)
            ck.close(f"{tag}:{g}:status", s2, tg["status"])
            gs[g] = s2
        if st == "short_of_margin" or "fail" in gs.values():
            d = "rejected"
        elif st == "beyond_margin" and all(v == "pass" for v in gs.values()):
            d = "accepted"
        else:
            d = "inconclusive"
        if bad is not None:
            d = "inconclusive"
        ck.close(f"{tag}:decision", d, th["decision"])
        decided[key] = d
    final = decided["primary"]
    if final != decided["sensitivity_10_6"] and final != "inconclusive":
        final = "inconclusive"
    ck.close(f"{cname}:final_decision", final, theirs["decision"])
    tr = {"finite_both": 0, "open_both": 0, "finite_to_open": 0, "open_to_finite": 0}
    for u in tgt:
        for k, v in u["transitions"].items():
            tr[k] += v
    cnt = theirs["counts"]
    ck.close(f"{cname}:transitions", tr, cnt["target_transitions"])
    ck.close(f"{cname}:joint", sum(u["joint"] for u in tgt), cnt["target_joint_assessments"])
    ck.close(
        f"{cname}:target_missing",
        sum(u["miss"] for u in tgt),
        cnt["target_cand_missing_base_available"],
    )
    ck.close(
        f"{cname}:r0_missing", sum(u["miss"] for u in r0), cnt["r0_cand_missing_base_available"]
    )
    ck.close(
        f"{cname}:mae_defined",
        sum(u["mae"]["primary"] is not None for u in tgt),
        cnt["target_mae_defined_both"],
    )
    for key, units, field in (
        ("target_wear_joint_days", tgt, "joint_days"),
        ("target_wear_cand_missing_days", tgt, "missing_days"),
        ("r0_wear_cand_missing_days", r0, "missing_days"),
    ):
        ck.close(f"{cname}:{key}", sum(u["mae"][field] for u in units), cnt.get(key))


def _swap(u: dict[str, Any]) -> dict[str, Any]:
    """The baseline seen as arm 0 (to read its own finite coverage)."""
    return {**u, 0: u[1], "miss": 0}


def recompute(archive: Path, own_outputs: tuple[str, ...] = ()) -> dict[str, Any]:
    ck = Checks()
    man = json.loads((archive / "manifest.json").read_text())
    dec = json.loads((archive / "decisions.json").read_text())
    listed = man["files"]
    present = sorted(
        p.name
        for p in archive.iterdir()
        if p.is_file() and p.name != "manifest.json" and p.name not in own_outputs
    )
    ck.close("files: listed == present", sorted(listed), present)
    for name, digest in sorted(listed.items()):
        p = archive / name
        ck.close(f"sha256:{name}", sha256(p) if p.exists() else None, digest)
    cfg = man["config"]
    cells = list(cfg["cell_order"])
    if cells != list(REGISTERED_SEEDS):
        raise SystemExit(f"manifest cell order {cells} is not the registered cell-table order")
    ck.close("arms", cfg["arms"], REGISTERED_ARMS)
    ck.close("addendum (manifest)", cfg["addendum"], ADDENDUM)
    ck.close(
        "addendum (decisions)",
        [
            [
                a["candidate"],
                a["base_arm"],
                a["target_cell"],
                a["metric"],
                a["direction"],
                a["margin"],
            ]  # fmt: skip
            for a in dec["addendum"]
        ],
        ADDENDUM,
    )
    ck.close("boot seed", [cfg["boot_seed"], dec["boot_seed"]], [BOOT_SEED, BOOT_SEED])
    ck.close("t_mon", cfg.get("t_mon"), T_MON)
    ck.close("t_truth", cfg.get("t_truth"), T_TRUTH)
    n_boot = int(cfg["n_boot"])
    ck.close("resamples", dec["resamples"], n_boot)
    if man["mode"] == "registered":
        plan = {c: list(range(lo, hi + 1)) for c, (lo, hi) in REGISTERED_SEEDS.items()}
        ck.close("registered n_boot", n_boot, 20000)
    else:
        first = {row[0]: (row[1], row[3]) for row in cfg["cells"]}
        plan = {c: list(range(first[c][0], first[c][0] + first[c][1])) for c in cells}
        if any(s > 999 for v in plan.values() for s in v):
            raise SystemExit("development dry run with non-development seed IDs")
    ck.close("manifest cells", cfg["cells"], [[c, v[0], v[-1], len(v)] for c, v in plan.items()])
    recs = {c: load(archive, c) for c in cells}
    valid, status = {}, {}
    for c in cells:
        rs = recs[c]
        ck.close(f"{c}:seed ids", [r["well_seed_id"] for r in rs], plan[c])
        ck.close(f"{c}:cell labels", all(r["cell"] == c for r in rs), True)
        valid[c] = [r for r in rs if r["status"] == "valid"]
        for r in rs:
            want = sorted(cfg["arms"]) if r["status"] == "valid" else []
            if sorted(r["arms"]) != want:
                ck.close(f"{c}/{r['well_seed_id']}:arms", sorted(r["arms"]), want)
        probs = [
            f"{r['well_seed_id']}: {p}"
            for r in valid[c]
            for p in structure_problems(r, list(cfg["arms"]))
        ]
        ck.close(f"{c}:registered structure (days, origins, particles, horizon)", probs[:20], [])
        gf = sum(r["status"] == "generation_failure" for r in rs)
        nf = sum(r["status"] == "numerical_failure" for r in rs)
        status[c] = {
            "registered": len(plan[c]),
            "generated": len(rs),
            "generation_failures": gf,
            "numerical_failures": nf,
            "valid": len(valid[c]),
            "generation_failure_over_1pct": gf > 0.01 * len(plan[c]),
            "numerical_failure_over_1pct": nf > 0.01 * (len(rs) - gf),
        }
        ck.close(f"{c}:status", status[c], dec["status"][c])
    rng = np.random.default_rng(BOOT_SEED)
    idx = {c: rng.integers(0, max(len(valid[c]), 1), size=(n_boot, len(valid[c]))) for c in cells}
    level = 1 - 0.05 / len(ADDENDUM)
    ck.close("improvement level", level, dec["improvement_level"])
    decisions = {}
    for entry in ADDENDUM:
        cname, cell = entry[0], entry[2]
        bad = None
        for c in dict.fromkeys(("R0", cell)):
            if (
                status[c]["generation_failure_over_1pct"]
                or status[c]["numerical_failure_over_1pct"]
            ):
                bad = c
        candidate_checks(ck, cname, entry, valid, idx, level, bad, dec["candidates"][cname])
        decisions[cname] = dec["candidates"][cname]["decision"]
    fails = [c for c in ck.items if not c[3]]
    return {
        "recompute": "scripts/phasec/pc_g4_recompute.py (no pumpguard import)",
        "scope": "integrity, inventory, counts and failure rules, the frozen addendum, every "
        "PC-G4 improvement and guard statistic and status, primary and 10.6 sensitivity "
        "decisions, transitions and missing-prediction counts; descriptive tables are not "
        "recomputed",
        "archive_commit": man["commit"],
        "mode": man["mode"],
        "decisions": decisions,
        "checks": len(ck.items),
        "failures": len(fails),
        "first_failures": [[n, str(m)[:200], str(t)[:200]] for n, m, t, _ in fails[:30]],
        "result": "PASS" if not fails else "FAIL",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("archive", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("the recomputation must not import pumpguard")
    summary = recompute(args.archive, (args.out.name,))
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("pumpguard was imported during recomputation")
    args.out.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("result", "checks", "failures")}))
    return 0 if summary["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
