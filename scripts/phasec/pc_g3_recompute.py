#!/usr/bin/env python
"""Independent recomputation of a PC-G3 archive (registration section 12).

Does **not** import ``pumpguard`` (neither the harness nor the scoring code). From the
archive files alone it recomputes, with its own code:

* per-cell counts (generated, generation failures, numerical failures N, valid);
* the per-well quantities behind the primary hypotheses (H1.1 per-well mean of
  w_hat - d_tot on days >= 120 with the d_tot >= 0.005 eligibility rule; per-well PHDE MAE
  of w_hat - w_ref on days >= 30; well-level false wear alerts, alert start with
  w_ref < 0.05);
* the four primary decisions: Clopper-Pearson bounds (beta quantiles) and the registered
  well-level bootstrap (one matrix per cell in cell-table order from
  ``default_rng(20261218)``, percentile intervals);
* the assessment-pooled Brier score of p_365 for every cell, arm and engine, from the
  archived particle histograms;

and compares every value with ``analysis.json``. Exit 0 only if all agree.

Usage: python -I scripts/phasec/pc_g3_recompute.py ARCHIVE_DIR --out SUMMARY.json
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import beta

TOL = 1e-9
# Registration section 6.1 cell table, in table order: the bootstrap matrices are drawn
# from one generator in this order. Typed here independently of the package.
REGISTERED_CELL_ORDER = (
    "R0", "P2", "W2", "F2", "N2", "H3", "B2", "P1", "P3",
    "W1", "W3", "F1", "F3", "H2", "B3", "C2", "N0",
)  # fmt: skip


def load(d: Path, cell: str) -> list[dict[str, Any]]:
    with gzip.open(d / f"wells_{cell}.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(x) for x in fh]


def h11(rec: dict[str, Any]) -> tuple[bool, float | None]:
    a = rec["arms"]["A-def"]["days"]
    dt = rec["truth_days"]["d_tot"]
    vals, ok = [], True
    for d, w in zip(a["day"], a["phde_wear"], strict=True):
        if w is None or d < 120:
            continue
        if dt[d] is None or dt[d] < 0.005:
            ok = False
        else:
            vals.append(w - dt[d])
    return ok and bool(vals), (sum(vals) / len(vals)) if vals else None


def mae(rec: dict[str, Any], arm: str = "A-def", eng: str = "phde") -> float | None:
    a = rec["arms"][arm]["days"]
    wr = rec["truth_days"]["w_ref"]
    v = [
        abs(w - wr[d])
        for d, w in zip(a["day"], a[f"{eng}_wear"], strict=True)
        if w is not None and d >= 30 and wr[d] is not None
    ]
    return sum(v) / len(v) if v else None


def false_alert(rec: dict[str, Any], eng: str) -> bool:
    a = rec["arms"]["A-def"]["days"]
    wr = rec["truth_days"]["w_ref"]
    prev = False
    for d, f in zip(a["day"], a[f"alert_{eng}"], strict=True):
        if f and not prev and wr[d] is not None and wr[d] < 0.05:
            return True
        prev = bool(f)
    return False


def cp_one_sided(x: int, n: int, level: float) -> tuple[float, float]:
    a = 1 - level
    lo = 0.0 if x == 0 else float(beta.ppf(a, x, n - x + 1))
    hi = 1.0 if x == n else float(beta.ppf(1 - a, x + 1, n - x))
    return lo, hi


def boot_mean(vals: np.ndarray, idx: np.ndarray) -> np.ndarray:
    out = np.empty(idx.shape[0])
    for i, row in enumerate(idx):
        v = vals[row]
        v = v[np.isfinite(v)]
        out[i] = v.mean() if v.size else np.nan
    return out


def brier365(recs: list[dict[str, Any]], arm: str, eng: str) -> float | None:
    se = []
    for r in recs:
        ev = r["event"]
        for a in r["arms"][arm]["assessments"]:
            if a["engine"] != eng or not a["available"] or "particles" not in a:
                continue
            n = sum(h[2] for h in a["particles"])
            p = sum(h[2] for h in a["particles"] if h[0] <= 365) / n
            y = int(ev is not None and ev["day"] - a["day"] <= 365)
            se.append((p - y) ** 2)
    return sum(se) / len(se) if se else None


def archived_forecast_mismatches(recs: list[dict[str, Any]]) -> tuple[int, int]:
    """Re-derive every archived per-assessment p_hat(365) and q10/q90 from the particle
    histogram with this script's own order-statistic rule; return (checked, mismatches)."""
    n = bad = 0
    for r in recs:
        for arm in r["arms"].values():
            for a in arm["assessments"]:
                if "forecast" not in a:
                    continue
                days = sorted(d for d, _m, k in a["particles"] for _ in range(k))
                tot = len(days)
                q10 = days[max(math.ceil(0.10 * tot) - 1, 0)]
                q90 = days[max(math.ceil(0.90 * tot) - 1, 0)]
                p365 = sum(d <= 365 for d in days) / tot
                f = a["forecast"]
                ok = (
                    f["quantiles"]["q10"] == q10
                    and f["quantiles"]["q90"] == q90
                    and math.isclose(f["p_hat"]["365"], p365, rel_tol=TOL, abs_tol=1e-12)
                    and f["interval_type"] == ("open" if q90 > 365 else "finite")
                )
                n += 1
                bad += not ok
    return n, bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("archive", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("the recomputation must not import pumpguard")
    man = json.loads((args.archive / "manifest.json").read_text())
    ana = json.loads((args.archive / "analysis.json").read_text())
    cells = list(man["config"]["cell_order"])
    if cells != [c for c in REGISTERED_CELL_ORDER if c in cells] or len(cells) != len(set(cells)):
        raise SystemExit(f"manifest cell order {cells} is not the registered cell-table order")
    B = man["config"]["n_boot"]
    recs = {c: load(args.archive, c) for c in cells}
    valid = {c: [r for r in recs[c] if r["status"] == "valid"] for c in cells}
    rng = np.random.default_rng(man["config"]["boot_seed"])
    idx = {c: rng.integers(0, max(len(valid[c]), 1), size=(B, len(valid[c]))) for c in cells}
    checks: list[tuple[str, Any, Any, bool]] = []

    def close(name: str, mine: Any, theirs: Any) -> None:
        if mine is None or theirs is None:
            ok = mine is None and theirs is None
        elif isinstance(mine, bool | str | int) and not isinstance(mine, float):
            ok = mine == theirs
        else:
            ok = math.isclose(float(mine), float(theirs), rel_tol=TOL, abs_tol=1e-12)
        checks.append((name, mine, theirs, ok))

    for c in cells:
        st = ana["status"][c]
        close(f"{c}:valid", len(valid[c]), st["valid"])
        close(
            f"{c}:N",
            sum(r["status"] == "numerical_failure" for r in recs[c]),
            st["numerical_failures"],
        )
        close(
            f"{c}:generation_failures",
            sum(r["status"] == "generation_failure" for r in recs[c]),
            st["generation_failures"],
        )
        n_fc, bad_fc = archived_forecast_mismatches(valid[c])
        close(f"{c}:archived_forecast_mismatches(of {n_fc})", bad_fc, 0)
        for arm in man["config"]["arms"]:
            for eng in ("phde", "kalman"):
                theirs = ana["descriptive"][c][arm][eng]["rul"]["brier"]["365"]["decomposition"]
                close(
                    f"{c}:{arm}:{eng}:brier365", brier365(valid[c], arm, eng), theirs.get("brier")
                )
    prim = ana["primary"]
    # H1.1
    e_v = [h11(r) for r in valid["P2"]]
    vals = np.array([v if ok and v is not None else np.nan for ok, v in e_v])
    close("H1.1:eligible", int(np.isfinite(vals).sum()), prim["H1.1-PHDE"]["eligible"])
    pt = float(np.nanmean(vals)) if np.isfinite(vals).any() else None
    close("H1.1:point", pt, prim["H1.1-PHDE"]["interval"]["point"])
    bm = boot_mean(vals, idx["P2"])
    fin = bm[np.isfinite(bm)]
    if prim["H1.1-PHDE"]["interval"]["estimable"]:
        lo, hi = np.percentile(fin, [0.5, 99.5])
        close("H1.1:99lo", lo, prim["H1.1-PHDE"]["interval"]["99"]["lo"])
        close("H1.1:99hi", hi, prim["H1.1-PHDE"]["interval"]["99"]["hi"])
    # H1.3
    for eng, key in (("phde", "H1.3-PHDE"), ("kalman", "H1.3-Kalman")):
        x = sum(false_alert(r, eng) for r in valid["N2"])
        n = len(valid["N2"])
        lo, hi = cp_one_sided(x, n, 0.995)
        close(f"{key}:x", x, prim[key]["x"])
        close(f"{key}:n", n, prim[key]["n"])
        close(f"{key}:lower", lo, prim[key]["lower_99_5"])
        close(f"{key}:upper", hi, prim[key]["upper_99_5"])
        d = "supported" if lo > 0.05 else "not supported" if hi < 0.05 else "inconclusive"
        if prim[key].get("reason") is None:
            close(f"{key}:decision", d, prim[key]["decision"])
    # H4.1
    a = np.array([np.nan if (m := mae(r)) is None else m for r in valid["P2"]])
    b = np.array([np.nan if (m := mae(r)) is None else m for r in valid["R0"]])
    close(
        "H4.1:point", float(np.nanmean(a) - np.nanmean(b)), prim["H4.1-PHDE"]["interval"]["point"]
    )
    diff = boot_mean(a, idx["P2"]) - boot_mean(b, idx["R0"])
    lo, hi = np.percentile(diff[np.isfinite(diff)], [0.5, 99.5])
    close("H4.1:99lo", lo, prim["H4.1-PHDE"]["interval"]["99"]["lo"])
    close("H4.1:99hi", hi, prim["H4.1-PHDE"]["interval"]["99"]["hi"])
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("pumpguard was imported during recomputation")
    fails = [c for c in checks if not c[3]]
    summary = {
        "recompute": "scripts/phasec/pc_g3_recompute.py (no pumpguard import)",
        "archive_commit": man["commit"],
        "checks": len(checks),
        "failures": len(fails),
        "first_failures": [[n, str(m), str(t)] for n, m, t, _ in fails[:30]],
        "result": "PASS" if not fails else "FAIL",
    }
    args.out.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("result", "checks", "failures")}))
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
