#!/usr/bin/env python
"""PC-G2 development freeze, part 2: development precision of the primary statistics.

Registration 8.1: from development wells only (R0 and P2 with 100 wells each, N2 with 200),
report the expected 95 % and 99 % half-widths and the false-alert rates of every primary
statistic (section 9.1) and every paired contrast, plus measured compute times (6.3).

Development seeds only: R0, P2 seed IDs 0-99, N2 0-199 (public development entropy; the
same layout as PC-G1 and the generation assessment). The frozen engines run unchanged
through ``pumpguard.phasec.harness.run_engines``; scoring here reads truth, the engines
never do. No evaluation seed ID is generated and no evaluation key is read.

Runs (cell, arm): R0 A-def, R0 A-match, P2 A-def, N2 A-def.

Usage: python scripts/phasec/pc_g2_precision.py --t-mon 548 --out docs/results/phase-c/pc-g2
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from pumpguard.phasec.harness import arm_prior, run_engines
from pumpguard.phasec.stats import (
    bootstrap_indices,
    clopper_pearson,
    cluster_bootstrap,
    newcombe_paired,
)
from pumpguard.phasec.streams import DEV_ENTROPY, development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well

ROOT = Path(__file__).resolve().parents[2]
RUNS = (("R0", "A-def"), ("R0", "A-match"), ("P2", "A-def"), ("N2", "A-def"))
WELLS = {"R0": 100, "P2": 100, "N2": 200}
ENGINES = ("phde", "kalman")
#: Development bootstrap generator (not a registered evaluation seed).
BOOT_SPAWN_KEY = (0xB0075,)
N_BOOT = 2000
BINS = (0.0, 0.05, 0.15, 0.30, 0.50, 0.70, 0.90, 1.0000001)


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def _num(x: Any) -> float | None:
    return x if isinstance(x, float) and math.isfinite(x) else None


def score_well(job: tuple[str, str, int, int]) -> dict[str, Any]:
    """One (cell, arm, seed): generate, run the frozen engines, score against truth."""
    cell, arm, seed, t_mon = job
    r = generate_well(development_streams(seed), cell, GenerationConfig(t_mon=t_mon))
    out: dict[str, Any] = {"cell": cell, "arm": arm, "seed": seed, "status": r.status}
    if r.status != "valid":
        return out
    t = time.perf_counter()
    eng = run_engines(r.measurements, arm_prior(arm))
    out["engine_seconds"] = time.perf_counter() - t
    n_days = len(r.measurements)
    out["exposure_days"] = n_days
    out["event_day"] = None if r.event is None else r.event.day
    w_ref, d_tot = r.truth["w_ref"], r.truth["d_tot"]
    for e in ENGINES:
        err_ref, err_tot, raises = [], [], []
        h11_ok = True
        prev = False
        for row in eng["days"]:
            d = row["day"]
            west = _num(row[f"{e}_wear"])
            al = bool(row[f"alert_{e}"])
            if al and not prev:
                raises.append(d)
            prev = al
            if west is None:
                continue
            if d >= 30 and math.isfinite(w_ref[d]):
                err_ref.append(west - w_ref[d])
            if d >= 120:
                if not (math.isfinite(d_tot[d]) and d_tot[d] >= 0.005):
                    h11_ok = False
                else:
                    err_tot.append(west - d_tot[d])
        out[e] = {
            "mae_wref_pp": 100 * float(np.mean(np.abs(err_ref))) if err_ref else None,
            "n_wref_days": len(err_ref),
            "h11_eligible": h11_ok and bool(err_tot),
            "h11_mean_pp": 100 * float(np.mean(err_tot)) if err_tot else None,
            "n_h11_days": len(err_tot),
            "alert_raise_days": raises,
            "false_alert": any(w_ref[d] < 0.05 for d in raises),
            "false_alert_sens04": any(w_ref[d] < 0.04 for d in raises),
        }
        ass = []
        for a in eng["assessments"]:
            if a["engine"] != e:
                continue
            s = a["day"]
            ev = r.event.day if r.event is not None else None
            outcome = int(ev is not None and ev - s <= 365)
            ass.append(
                {
                    "day": s,
                    "available": a["available"],
                    "p365": a.get("p_horizon"),
                    "outcome": outcome,
                }
            )
        out[e]["assessments"] = ass
    out["n_days"] = n_days
    return out


# ------------------------------------------------------------------ statistics


def mean_of(field: str, engine: str, eligible: str | None = None) -> Any:
    def stat(units: list[dict[str, Any]]) -> float | None:
        v = [
            u[engine][field]
            for u in units
            if u[engine][field] is not None and (eligible is None or u[engine][eligible])
        ]
        return float(np.mean(v)) if v else None

    return stat


def calib_stats(units: list[dict[str, Any]]) -> dict[str, Any]:
    """Assessment-pooled p_365 calibration (H5.2 components)."""
    rows = [
        (i, a["p365"], a["outcome"])
        for i, u in enumerate(units)
        for a in u["phde"]["assessments"]
        if a["available"] and a["p365"] is not None
    ]
    p = np.array([r[1] for r in rows])
    y = np.array([r[2] for r in rows])
    well = np.array([r[0] for r in rows])
    bins = []
    for lo, hi in zip(BINS[:-1], BINS[1:], strict=True):
        m = (p >= lo) & (p < hi)
        bins.append(
            {
                "bin": [lo, min(hi, 1.0)],
                "n": int(m.sum()),
                "wells": int(len(set(well[m]))),
                "supported": bool(m.sum() >= 30 and len(set(well[m])) >= 10),
                "obs_minus_pred": float(y[m].mean() - p[m].mean()) if m.any() else None,
            }
        )
    return {
        "n": len(rows),
        "citl": float(y.mean() - p.mean()) if len(rows) else None,
        "brier": float(np.mean((p - y) ** 2)) if len(rows) else None,
        "bins": bins,
    }


def citl_stat(units: list[dict[str, Any]]) -> float | None:
    return calib_stats(units)["citl"]


def bin_stat(k: int) -> Any:
    def stat(units: list[dict[str, Any]]) -> float | None:
        return calib_stats(units)["bins"][k]["obs_minus_pred"]

    return stat


def summarise(res: list[dict[str, Any]], t_mon: int) -> dict[str, Any]:
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in res:
        by.setdefault((r["cell"], r["arm"]), []).append(r)
    for v in by.values():
        v.sort(key=lambda u: u["seed"])
    valid = {k: [u for u in v if u["status"] == "valid"] for k, v in by.items()}
    ss = np.random.SeedSequence(DEV_ENTROPY, spawn_key=BOOT_SPAWN_KEY)
    rng = np.random.default_rng(ss)
    # one resample matrix per cell, shared across arms and metrics (cell-table order)
    idx = {c: bootstrap_indices(len(valid[(c, "A-def")]), N_BOOT, rng) for c in ("R0", "P2", "N2")}
    out: dict[str, Any] = {}

    # --- H1.1-PHDE: P2, A-def
    p2 = valid[("P2", "A-def")]
    out["H1.1-PHDE"] = {
        "cell_arm": "P2 A-def",
        "eligible_wells": sum(u["phde"]["h11_eligible"] for u in p2),
        "valid_wells": len(p2),
        "bootstrap": cluster_bootstrap(
            p2, mean_of("h11_mean_pp", "phde", "h11_eligible"), idx["P2"]
        ),
        "ineligible_mean_pp": mean_of("h11_mean_pp", "phde")(
            [u for u in p2 if not u["phde"]["h11_eligible"]]
        ),
        "band_pp": [-0.5, 0.5],
        "note": "Supported needs the 99 % interval inside a 1.0 pp wide band.",
    }

    # --- H1.3: N2, A-def, PHDE and Kalman
    n2 = valid[("N2", "A-def")]
    h13 = {}
    for e in ENGINES:
        x = sum(u[e]["false_alert"] for u in n2)
        n = len(n2)
        h13[e] = {
            "false_alert_wells": x,
            "valid_wells": n,
            "proportion": x / n,
            "cp95": clopper_pearson(x, n, 0.95),
            "cp99": clopper_pearson(x, n, 0.99),
            "half_width_95": (lambda b: (b[1] - b[0]) / 2)(clopper_pearson(x, n, 0.95)),
            "half_width_99": (lambda b: (b[1] - b[0]) / 2)(clopper_pearson(x, n, 0.99)),
            "one_sided_99_5": clopper_pearson(x, n, 0.995, sided="one"),
            "exposure_lt_90_days": sum(u["exposure_days"] < 90 for u in n2),
            "wells_with_event_before_t_mon": sum(
                u["event_day"] is not None and u["event_day"] <= t_mon for u in n2
            ),
        }
    out["H1.3-PHDE"], out["H1.3-Kalman"] = h13["phde"], h13["kalman"]

    # --- H4.1-PHDE: MAE(P2) - MAE(R0), A-def, independent cells
    r0 = valid[("R0", "A-def")]
    f = mean_of("mae_wref_pp", "phde")
    a = np.array([f([p2[i] for i in row]) for row in idx["P2"]], dtype=float)
    b = np.array([f([r0[i] for i in row]) for row in idx["R0"]], dtype=float)
    d = a - b
    h41 = {
        "cell_arm": "P2 vs R0, A-def",
        "mae_p2_pp": f(p2),
        "mae_r0_pp": f(r0),
        "point_pp": (f(p2) or 0) - (f(r0) or 0),
        "margin_pp": 0.5,
    }
    for lv in (0.95, 0.99):
        lo, hi = np.percentile(d, [50 * (1 - lv), 50 * (1 + lv)])
        h41[str(round(lv * 100))] = {
            "lo": float(lo),
            "hi": float(hi),
            "half_width": float((hi - lo) / 2),
        }
    out["H4.1-PHDE"] = h41

    # --- H5.2-PHDE: R0, A-match, p_365 calibration
    r0m = valid[("R0", "A-match")]
    cs = calib_stats(r0m)
    supported = [k for k, bn in enumerate(cs["bins"]) if bn["supported"]]
    regions = {
        0 if bn["bin"][0] < 0.15 else (1 if bn["bin"][0] < 0.5 else 2)
        for k, bn in enumerate(cs["bins"])
        if k in supported
    }
    level_outside = 1 - 0.01 / (1 + len(supported))
    h52 = {
        "cell_arm": "R0 A-match",
        "assessments": cs["n"],
        "brier": cs["brier"],
        "bins": cs["bins"],
        "supported_bins": len(supported),
        "regions_spanned": len(regions),
        "support_condition_met": len(supported) >= 3 and len(regions) >= 2,
        "citl": cluster_bootstrap(r0m, citl_stat, idx["R0"]),
        "per_bin": {},
        "bonferroni_level_for_outside_claims": level_outside,
    }
    for k in supported:
        h52["per_bin"][str(cs["bins"][k]["bin"])] = cluster_bootstrap(
            r0m, bin_stat(k), idx["R0"], levels=(0.95, 0.99, level_outside)
        )
    out["H5.2-PHDE"] = h52

    # --- false-alert rates of every run (7.2), both engines, threshold 0.05 and 0.04
    fa = {}
    for (c, arm), us in valid.items():
        for e in ENGINES:
            x = sum(u[e]["false_alert"] for u in us)
            x4 = sum(u[e]["false_alert_sens04"] for u in us)
            fa[f"{c} {arm} {e}"] = {
                "wells": len(us),
                "false_alert_wells": x,
                "rate": x / len(us),
                "cp95": clopper_pearson(x, len(us), 0.95),
                "false_alert_wells_sens04": x4,
                "any_alert_wells": sum(bool(u[e]["alert_raise_days"]) for u in us),
                "exposure_lt_90_days": sum(u["exposure_days"] < 90 for u in us),
            }
    out["false_alert_rates"] = fa

    # --- paired contrasts available before PC-G4 (within-well, same measurements)
    pairs: dict[str, Any] = {}
    r0d = {u["seed"]: u for u in valid[("R0", "A-def")]}
    r0m_d = {u["seed"]: u for u in valid[("R0", "A-match")]}
    paired = [(r0m_d[s], r0d[s]) for s in sorted(r0d) if s in r0m_d]

    def paired_mae(units: list[Any]) -> float | None:
        v = [
            m["phde"]["mae_wref_pp"] - dd["phde"]["mae_wref_pp"]
            for m, dd in units
            if m["phde"]["mae_wref_pp"] is not None and dd["phde"]["mae_wref_pp"] is not None
        ]
        return float(np.mean(v)) if v else None

    def paired_brier(units: list[Any]) -> float | None:
        bm = calib_stats([m for m, _ in units])["brier"]
        bd = calib_stats([dd for _, dd in units])["brier"]
        return None if bm is None or bd is None else bm - bd

    pairs["R0 PHDE MAE(w_ref): A-match - A-def (pp)"] = cluster_bootstrap(
        paired, paired_mae, idx["R0"]
    )
    pairs["R0 PHDE Brier(p365): A-match - A-def"] = cluster_bootstrap(
        paired, paired_brier, idx["R0"]
    )
    e_ = sum(u["phde"]["false_alert"] and u["kalman"]["false_alert"] for u in n2)
    f_ = sum(u["phde"]["false_alert"] and not u["kalman"]["false_alert"] for u in n2)
    g_ = sum(u["kalman"]["false_alert"] and not u["phde"]["false_alert"] for u in n2)
    h_ = len(n2) - e_ - f_ - g_
    nc95 = newcombe_paired(e_, f_, g_, h_, 0.95)
    nc99 = newcombe_paired(e_, f_, g_, h_, 0.99)
    pairs["N2 false-alert proportion: PHDE - Kalman (Newcombe method 10)"] = {
        "table_e_f_g_h": [e_, f_, g_, h_],
        "point": (f_ - g_) / len(n2),
        "95": {"lo": nc95[0], "hi": nc95[1], "half_width": (nc95[1] - nc95[0]) / 2},
        "99": {"lo": nc99[0], "hi": nc99[1], "half_width": (nc99[1] - nc99[0]) / 2},
    }
    pairs["candidate - baseline (PC-G4)"] = (
        "NOT VERIFIED: no candidate exists before the PC-G4 addendum"
    )
    out["paired_contrasts"] = pairs

    # --- compute time (6.3)
    secs = [u["engine_seconds"] for u in res if "engine_seconds" in u]
    years = [u["n_days"] / 365.0 for u in res if "engine_seconds" in u]
    out["compute"] = {
        "well_arm_runs": len(secs),
        "engine_seconds_total": round(sum(secs), 1),
        "seconds_per_well_arm_year": sum(secs) / sum(years),
        "registration_assumed": 0.44,
    }
    out["status_counts"] = {
        f"{c} {a}": {
            s: sum(u["status"] == s for u in v)
            for s in ("valid", "generation_failure", "numerical_failure")
        }
        for (c, a), v in by.items()
    }
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--t-mon", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)
    t0 = time.time()
    jobs = [(c, arm, s, args.t_mon) for c, arm in RUNS for s in range(WELLS[c])]
    with Pool(args.workers) as pool:
        res = pool.map(score_well, jobs, chunksize=2)
    summary = {
        "title": "PC-G2 development precision (development seeds only; synthetic E2)",
        "environment": {
            "commit": git("rev-parse", "HEAD"),
            "working_tree_clean": git("status", "--porcelain", "--untracked-files=no") == "",
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "platform": platform.platform(),
            "workers": args.workers,
        },
        "t_mon": args.t_mon,
        "runs": [f"{c} {a}" for c, a in RUNS],
        "seeds": {"entropy": "development (public)", "R0": [0, 99], "P2": [0, 99], "N2": [0, 199]},
        "bootstrap": {
            "resamples": N_BOOT,
            "generator": "SeedSequence(DEV_ENTROPY, spawn_key="
            f"{BOOT_SPAWN_KEY}) (development only)",
            "per_cell_matrix": True,
        },
        "results": summarise(res, args.t_mon),
        "runtime_s": round(time.time() - t0, 1),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "precision_summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True, default=float) + "\n", encoding="utf-8"
    )
    print("runtime", summary["runtime_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
