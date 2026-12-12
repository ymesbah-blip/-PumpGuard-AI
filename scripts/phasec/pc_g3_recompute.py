#!/usr/bin/env python
"""Independent recomputation of a PC-G3 archive (registration section 12).

Does **not** import ``pumpguard``. From the archive files alone, with its own code, it checks:

1. **Integrity:** the SHA-256 of every file listed in ``manifest.json``, and that every
   archive file is listed.
2. **Inventory:** the cell order against its own copy of the registration 6.1 table; for a
   registered run the exact seed IDs of every cell (typed here independently), for a
   development dry run seed IDs 0..n-1; one record per seed ID, no duplicate, the right cell;
   every valid well carries exactly the manifest's arms and every other well none.
3. **Counts and failure rules:** registered, generated, generation failures, successfully
   generated, numerical failures N and valid wells per cell; the 1 % rules (generation
   failures over registered wells, N over successfully generated wells).
4. **Forecast archive:** for every archived assessment, p_hat and cause-specific p_hat at 90,
   180 and 365 days, q05..q95 by the order-statistic rule and the interval type, re-derived
   from the particle histogram.
5. **Brier scores** at 90, 180 and 365 days for every cell, arm and engine.
6. **The four primary decisions end to end:** per-well quantities (H1.1 eligibility and
   per-well mean of w_hat - d_tot on days >= 120; PHDE MAE of w_hat - w_ref on days >= 30;
   false wear alerts), the seeded well-level bootstrap (one matrix per cell in cell-table
   order from one generator), percentile bounds, Monte Carlo SE, fragility, estimability,
   Clopper-Pearson bounds, the 7.5 event / no-event sensitivity for H1.3, the failure-rate
   rules, the counts, and the final decision with its reason.

Exit 0 only if every value agrees (floats to a relative 1e-9). The scope is exactly the
list above; descriptive and secondary statistics are not recomputed here.

Usage: python -I scripts/phasec/pc_g3_recompute.py ARCHIVE_DIR --out SUMMARY.json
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
from scipy.stats import beta

TOL = 1e-9
HORIZONS = (90, 180, 365)
QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
CAUSE_MODE = {"F1": 1, "F2": 0}
# Registration section 6.1 cell table, in table order, with its seed IDs. Typed here
# independently of the package.
REGISTERED_SEEDS: dict[str, tuple[tuple[int, int], ...]] = {
    "R0": ((30000, 30099),),
    "P2": ((30100, 30199),),
    "W2": ((30200, 30299),),
    "F2": ((30300, 30399),),
    "N2": ((30400, 30499), (31200, 31299)),
    "H3": ((30500, 30599),),
    "B2": ((30600, 30699),),
    "P1": ((30700, 30749),),
    "P3": ((30750, 30799),),
    "W1": ((30800, 30849),),
    "W3": ((30850, 30899),),
    "F1": ((30900, 30949),),
    "F3": ((30950, 30999),),
    "H2": ((31000, 31049),),
    "B3": ((31050, 31099),),
    "C2": ((31100, 31149),),
    "N0": ((31150, 31199),),
}
REGISTERED_CELL_ORDER = tuple(REGISTERED_SEEDS)
REGISTERED_ARMS = ["A-def", "A-match", "A-0.5", "A-2", "A-orc"]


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


# ---------------------------------------------------------------- statistics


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


def mc_se(sorted_vals: np.ndarray, p: float) -> float:
    """Owner-accepted choice 4: order-statistic interval B p +- 1.96 sqrt(B p (1 - p)) of
    the bootstrap percentile, half-width / 1.96."""
    b = sorted_vals.size
    if b < 10:
        return math.inf
    half = 1.96 * math.sqrt(b * p * (1 - p))
    lo = sorted_vals[max(int(math.floor(b * p - half)), 0)]
    hi = sorted_vals[min(int(math.ceil(b * p + half)), b - 1)]
    return float((hi - lo) / (2 * 1.96))


def interval99(boot: np.ndarray) -> dict[str, Any]:
    fin = np.sort(boot[np.isfinite(boot)])
    undefined = boot.size - fin.size
    if fin.size == 0 or undefined > 0.01 * boot.size:
        return {"estimable": False, "undefined": int(undefined)}
    lo, hi = np.percentile(fin, [0.5, 99.5])
    return {
        "estimable": True,
        "undefined": int(undefined),
        "lo": float(lo),
        "hi": float(hi),
        "se_lo": mc_se(fin, 0.005),
        "se_hi": mc_se(fin, 0.995),
    }


def fragile(bound: float, se: float, margin: float) -> bool:
    return abs(bound - margin) <= 2 * se


def decide_band(iv: dict[str, Any], band: float = 0.005) -> tuple[str, str | None]:
    """H1.1: 99 % interval inside [-band, band] / disjoint / else."""
    if not iv["estimable"]:
        return "inconclusive", "not_estimable"
    lo, hi = iv["lo"], iv["hi"]
    d = (
        "supported"
        if -band <= lo and hi <= band
        else "not supported"
        if hi < -band or lo > band
        else "inconclusive"
    )
    frag = any(
        fragile(x, s, m) for x, s in ((lo, iv["se_lo"]), (hi, iv["se_hi"])) for m in (-band, band)
    )
    return ("inconclusive", "fragile") if frag and d != "inconclusive" else (d, None)


def decide_margin(iv: dict[str, Any], margin: float = 0.005) -> tuple[str, str | None]:
    """H4.1: lower 99.5 % bound > margin / upper < margin / else."""
    if not iv["estimable"]:
        return "inconclusive", "not_estimable"
    lo, hi = iv["lo"], iv["hi"]
    d = "supported" if lo > margin else "not supported" if hi < margin else "inconclusive"
    frag = fragile(lo, iv["se_lo"], margin) or fragile(hi, iv["se_hi"], margin)
    return ("inconclusive", "fragile") if frag and d != "inconclusive" else (d, None)


def decide_cp(x: int, n: int) -> str:
    if n == 0:
        return "inconclusive"
    lo, hi = cp_one_sided(x, n, 0.995)
    return "supported" if lo > 0.05 else "not supported" if hi < 0.05 else "inconclusive"


def reason_code(d: dict[str, Any]) -> str | None:
    """The package's reason text, reduced to a code (its labels are free text)."""
    r = d.get("reason")
    if r is None:
        return None
    for key, code in (
        ("generation failures", "generation_failures"),
        ("numerical failures", "numerical_failures"),
        ("sensitivity", "sensitivity"),
        ("fragile", "fragile"),
        ("not estimable", "not_estimable"),
        ("no valid wells", "no_valid_wells"),
    ):
        if key in r:
            return code
    return f"unknown: {r}"


# ---------------------------------------------------------------- checks


class Checks:
    def __init__(self) -> None:
        self.items: list[tuple[str, Any, Any, bool]] = []

    def close(self, name: str, mine: Any, theirs: Any) -> None:
        if mine is None or theirs is None:
            ok = mine is None and theirs is None
        elif isinstance(mine, bool | str | int | list | dict) and not isinstance(mine, float):
            ok = mine == theirs
        else:
            ok = math.isclose(float(mine), float(theirs), rel_tol=TOL, abs_tol=1e-12)
        self.items.append((name, mine, theirs, ok))


def forecast_checks(recs: list[dict[str, Any]], ck: Checks, cell: str) -> None:
    n = bad = 0
    for r in recs:
        for arm in r["arms"].values():
            for a in arm["assessments"]:
                if "forecast" not in a:
                    continue
                pairs = sorted((d, m) for d, m, k in a["particles"] for _ in range(k))
                days = [d for d, _ in pairs]
                tot = len(days)
                f = a["forecast"]
                ok = f["interval_type"] == (
                    "open" if days[math.ceil(0.9 * tot) - 1] > 365 else "finite"
                )
                for q in QUANTILES:
                    ok &= (
                        f["quantiles"][f"q{round(q * 100):02d}"]
                        == days[max(math.ceil(q * tot) - 1, 0)]
                    )
                for h in HORIZONS:
                    ok &= math.isclose(
                        f["p_hat"][str(h)],
                        sum(d <= h for d in days) / tot,
                        rel_tol=TOL,
                        abs_tol=1e-12,
                    )
                    for c, code in CAUSE_MODE.items():
                        pc = sum(d <= h and m == code for d, m in pairs) / tot
                        ok &= math.isclose(
                            f["p_hat_cause"][c][str(h)], pc, rel_tol=TOL, abs_tol=1e-12
                        )
                n += 1
                bad += not ok
    ck.close(f"{cell}:forecast_mismatches(of {n})", bad, 0)


def brier(recs: list[dict[str, Any]], arm: str, eng: str, h: int) -> float | None:
    se = []
    for r in recs:
        ev = r["event"]
        for a in r["arms"][arm]["assessments"]:
            if a["engine"] != eng or not a["available"] or "particles" not in a:
                continue
            n = sum(x[2] for x in a["particles"])
            p = sum(x[2] for x in a["particles"] if x[0] <= h) / n
            y = int(ev is not None and ev["day"] - a["day"] <= h)
            se.append((p - y) ** 2)
    return sum(se) / len(se) if se else None


def recompute(archive: Path, own_outputs: tuple[str, ...] = ()) -> dict[str, Any]:
    ck = Checks()
    man = json.loads((archive / "manifest.json").read_text())
    ana = json.loads((archive / "analysis.json").read_text())
    # 1. integrity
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
    # 2. inventory
    cfg = man["config"]
    cells = list(cfg["cell_order"])
    if cells != list(REGISTERED_CELL_ORDER):
        raise SystemExit(f"manifest cell order {cells} is not the registered cell-table order")
    ck.close("arms", cfg["arms"], REGISTERED_ARMS)
    registered = man["mode"] == "registered"
    if registered:
        plan = {
            c: [s for lo, hi in r for s in range(lo, hi + 1)] for c, r in REGISTERED_SEEDS.items()
        }
        ck.close("registered n_boot", cfg["n_boot"], 20000)
    else:
        n_dev = {row[0]: row[3] for row in cfg["cells"]}
        plan = {c: list(range(n_dev[c])) for c in cells}
    ck.close("manifest cells", cfg["cells"], [[c, v[0], v[-1], len(v)] for c, v in plan.items()])
    recs = {c: load(archive, c) for c in cells}
    for c in cells:
        ids = [r["well_seed_id"] for r in recs[c]]
        ck.close(f"{c}:seed IDs", ids, plan[c])
        ck.close(f"{c}:cell labels", sorted({r["cell"] for r in recs[c]}), [c] if ids else [])
        arm_ok = all(
            sorted(r["arms"]) == sorted(cfg["arms"]) if r["status"] == "valid" else r["arms"] == {}
            for r in recs[c]
        )
        ck.close(f"{c}:arms per well", arm_ok, True)
    # 3. counts and failure rules
    valid = {c: [r for r in recs[c] if r["status"] == "valid"] for c in cells}
    status: dict[str, dict[str, Any]] = {}
    for c in cells:
        n_reg = len(plan[c])
        gf = sum(r["status"] == "generation_failure" for r in recs[c])
        nf = sum(r["status"] == "numerical_failure" for r in recs[c])
        ok_gen = len(recs[c]) - gf
        status[c] = {
            "registered": n_reg,
            "generated": len(recs[c]),
            "generation_failures": gf,
            "successfully_generated": ok_gen,
            "numerical_failures": nf,
            "valid": len(valid[c]),
            "generation_failure_over_1pct": gf > 0.01 * n_reg,
            "numerical_failure_over_1pct": nf > 0.01 * ok_gen,
        }
        for k, v in status[c].items():
            ck.close(f"{c}:status:{k}", v, ana["status"][c][k])
        forecast_checks(valid[c], ck, c)
        for arm in cfg["arms"]:
            for eng in ("phde", "kalman"):
                for h in HORIZONS:
                    theirs = ana["descriptive"][c][arm][eng]["rul"]["brier"][str(h)]
                    ck.close(
                        f"{c}:{arm}:{eng}:brier{h}",
                        brier(valid[c], arm, eng, h),
                        theirs["decomposition"].get("brier"),
                    )
    rng = np.random.default_rng(cfg["boot_seed"])
    idx = {
        c: rng.integers(0, max(len(valid[c]), 1), size=(cfg["n_boot"], len(valid[c])))
        for c in cells
    }
    prim = ana["primary"]

    def counts(c: str, vals: np.ndarray | None = None) -> dict[str, Any]:
        st = status[c]
        out = {
            k: st[k]
            for k in (
                "registered",
                "generated",
                "generation_failures",
                "successfully_generated",
                "numerical_failures",
                "valid",
            )
        }
        if vals is not None:
            out["scored"] = int(np.isfinite(vals).sum())
            out["valid_but_undefined"] = st["valid"] - out["scored"]
        return out

    def final(
        d: str, reason: str | None, cs: list[str], continuous: bool
    ) -> tuple[str, str | None]:
        if any(status[c]["generation_failure_over_1pct"] for c in cs):
            return "inconclusive", "generation_failures"
        if continuous and any(status[c]["numerical_failure_over_1pct"] for c in cs):
            return "inconclusive", "numerical_failures"
        return d, reason

    decisions: dict[str, Any] = {}
    # 6a. H1.1
    e_v = [h11(r) for r in valid["P2"]]
    vals = np.array([v if ok and v is not None else np.nan for ok, v in e_v])
    iv = interval99(boot_mean(vals, idx["P2"]))
    d, why = final(*decide_band(iv), ["P2"], continuous=True)
    p = prim["H1.1-PHDE"]
    ck.close(
        "H1.1:counts",
        {
            **counts("P2", vals),
            "eligible": int(np.isfinite(vals).sum()),
            "ineligible": sum(not ok for ok, _ in e_v),
            "ineligible_with_values": sum((not ok) and v is not None for ok, v in e_v),
        },
        p["counts"],
    )
    fin = vals[np.isfinite(vals)]
    ck.close("H1.1:point", float(fin.mean()) if fin.size else None, p["interval"]["point"])
    ck.close("H1.1:estimable", iv["estimable"], p["interval"]["estimable"])
    if iv["estimable"]:
        for k, t in (("lo", "lo"), ("hi", "hi"), ("se_lo", "mc_se_lo"), ("se_hi", "mc_se_hi")):
            ck.close(f"H1.1:99{k}", iv[k], p["interval"]["99"][t])
    ck.close("H1.1:decision", [d, why], [p["decision"], reason_code(p)])
    decisions["H1.1-PHDE"] = [d, why]
    # 6b. H1.3 with the 7.5 sensitivity
    n_missing = status["N2"]["numerical_failures"]
    for eng, key in (("phde", "H1.3-PHDE"), ("kalman", "H1.3-Kalman")):
        x = sum(false_alert(r, eng) for r in valid["N2"])
        n = len(valid["N2"])
        cc = decide_cp(x, n)
        ev_imp = decide_cp(x + n_missing, n + n_missing)
        no_imp = decide_cp(x, n + n_missing)
        d, why = (cc, None) if ev_imp == no_imp == cc else ("inconclusive", "sensitivity")
        if n == 0:
            d, why = "inconclusive", "no_valid_wells"
        d, why = final(d, why, ["N2"], continuous=False)
        p = prim[key]
        ck.close(f"{key}:counts", counts("N2"), p["counts"])
        ck.close(
            f"{key}:x,n",
            [x, n],
            [p["complete_case"].get("x"), p["complete_case"].get("n")] if n else [x, n],
        )
        if n:
            lo, hi = cp_one_sided(x, n, 0.995)
            ck.close(f"{key}:lower", lo, p["complete_case"]["lower_99_5"])
            ck.close(f"{key}:upper", hi, p["complete_case"]["upper_99_5"])
        ck.close(f"{key}:complete_case", cc, p["complete_case"]["decision"])
        ck.close(
            f"{key}:event_imputation", ev_imp, p["sensitivity_7_5"]["event_imputation"]["decision"]
        )
        ck.close(
            f"{key}:no_event_imputation",
            no_imp,
            p["sensitivity_7_5"]["no_event_imputation"]["decision"],
        )
        ck.close(f"{key}:decision", [d, why], [p["decision"], reason_code(p)])
        decisions[key] = [d, why]
    # 6c. H4.1
    a = np.array([np.nan if (m := mae(r)) is None else m for r in valid["P2"]])
    b = np.array([np.nan if (m := mae(r)) is None else m for r in valid["R0"]])
    fa, fb = a[np.isfinite(a)], b[np.isfinite(b)]
    iv = interval99(boot_mean(a, idx["P2"]) - boot_mean(b, idx["R0"]))
    d, why = final(*decide_margin(iv), ["P2", "R0"], continuous=True)
    p = prim["H4.1-PHDE"]
    ck.close("H4.1:counts", {"P2": counts("P2", a), "R0": counts("R0", b)}, p["counts"])
    ck.close(
        "H4.1:point",
        float(fa.mean() - fb.mean()) if fa.size and fb.size else None,
        p["interval"]["point"],
    )
    ck.close("H4.1:estimable", iv["estimable"], p["interval"]["estimable"])
    if iv["estimable"]:
        for k, t in (("lo", "lo"), ("hi", "hi"), ("se_lo", "mc_se_lo"), ("se_hi", "mc_se_hi")):
            ck.close(f"H4.1:99{k}", iv[k], p["interval"]["99"][t])
    ck.close("H4.1:decision", [d, why], [p["decision"], reason_code(p)])
    decisions["H4.1-PHDE"] = [d, why]
    fails = [c for c in ck.items if not c[3]]
    return {
        "recompute": "scripts/phasec/pc_g3_recompute.py (no pumpguard import)",
        "scope": "integrity, inventory, counts and failure rules, forecast archive (all "
        "horizons and quantiles), Brier at 90/180/365, the four primary decisions end to "
        "end; descriptive and secondary statistics are not recomputed",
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
