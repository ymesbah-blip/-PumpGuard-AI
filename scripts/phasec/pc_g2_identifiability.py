#!/usr/bin/env python
"""PC-G2 development freeze, part 3: CW3 observability and identifiability (registration 4).

1. Analysis points: w in {0, 0.05, 0.15} at the M0 site and 20 M3 points (seed 20261217).
2. I-A (package, ``pumpguard.phasec.identifiability``): Jacobians at N_ref, 0.95 N_ref,
   1.05 N_ref and the S3 commissioning epoch; local rank, singular values, null-space bases
   and weak directions per set (S0-S3); Fisher information over the registered readings,
   with the CRLB rule; registered parameter blocks.
3. I-B (``scripts/phasec/verify_identifiability.py``, no pumpguard import): entry-by-entry
   agreement and the 50-digit structural ranks.
4. Profile likelihoods on 3 development wells per set (cell C2 development seed IDs 0-2,
   their accepted mismatch draws; expected readings), every parameter with the others
   profiled out, plus the P3.2 pairwise profiles.
5. Predictions P3.1-P3.3, each recorded as confirmed or refuted under the operational
   definitions fixed in the I-A module docstring.

Usage: python scripts/phasec/pc_g2_identifiability.py --t-mon 548 --out docs/results/phase-c/pc-g2
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

from pumpguard.phasec import identifiability as ia
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_identifiability.py"
CONDS = {"nref": (1.0, False), "lo": (0.95, False), "hi": (1.05, False), "comm": (1.0, True)}
BLOCKS = {
    "S0": [("a_h", "w"), ("a_h", "a_q"), ("w", "kappa")],
    "S1": [("a_h", "w"), ("a_h", "a_q")],
    "S2": [("w", "kappa"), ("a_h", "w")],
    "S3": [("a_h", "w"), ("w", "g_rho")],
}


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def dev_wells(t_mon: int) -> list[dict[str, Any]]:
    """C2 development wells 0-2: mismatch draws; static offsets at day 90; w 0.05, kappa 0,
    biases 0 (no sensor drift is simulated in Phase C cells)."""
    out = []
    for s in range(3):
        r = generate_well(
            development_streams(s), "C2", GenerationConfig(t_mon=t_mon), measure_until=0
        )
        p = r.params
        assert p is not None
        th = dict.fromkeys(ia.PARAMS, 0.0)
        th.update(
            a_h=p.a_h,
            a_q=p.a_q,
            e_p=p.e_p,
            u_pi=p.u_pi,
            u_f=p.u_f,
            dp_r=-p.r_d_bar_per_30d * 90 / 30,
            g_rho=p.g_rho * min(90, t_mon) / t_mon,
            w=0.05,
        )
        out.append({"label": f"C2 dev {s}", "theta": th})
    return out


def point_analysis(pt: dict[str, Any]) -> dict[str, Any]:
    c = ia.OperatingCondition(pt["theta"])
    rec: dict[str, Any] = {"label": pt["label"], "theta": pt["theta"], "conditions": {}}
    for k, (sp, w0) in CONDS.items():
        jr = ia.jacobian_rows(c, sp, epoch_w0=w0)
        if jr["feasible"]:
            rec["conditions"][k] = {
                "jac": jr["jac"].tolist(),
                "y": jr["y"].tolist(),
                "q_bpd": jr["q_bpd"],
                "singular": bool(jr["singular"]),
            }
    sets = {}
    for s in ia.SETS:
        sj = ia.set_jacobian(c, s)
        if not sj["feasible"]:
            sets[s] = {"feasible": False}
            continue
        lr = ia.local_rank(sj["stacked"])
        names = sj["names"]
        sets[s] = {
            "feasible": True,
            "singular": sj["singular"],
            "parameters": list(names),
            "local": lr,
            "blocks": {str(b): ia.block_rank(sj["stacked"], names, b) for b in BLOCKS[s]},
            "fisher": ia.fisher(sj),
        }
        if s == "S3":
            sets[s]["pairwise_w"] = {x: ia.fisher(sj, only=("w", x)) for x in ("a_h", "g_rho")}
    rec["sets"] = sets
    return rec


def profile_job(
    job: tuple[str, dict[str, Any], str, str, tuple[str, ...] | None],
) -> dict[str, Any]:
    label, theta, s, param, others = job
    t = time.perf_counter()
    r = ia.profile_likelihood(ia.OperatingCondition(theta), s, param, others)
    r.update(well=label, set=s, seconds=round(time.perf_counter() - t, 2))
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--t-mon", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)
    t0 = time.time()
    pts = ia.analysis_points()
    wells = dev_wells(args.t_mon)
    with Pool(args.workers) as pool:
        recs = pool.map(point_analysis, pts + wells)
        # pairwise P3.2 profiles at the analysis points; full profiles on the 3 wells
        jobs = [(p["label"], p["theta"], "S3", "w", (x,)) for p in pts for x in ("a_h", "g_rho")]
        jobs += [
            (w["label"], w["theta"], s, prm, None)
            for w in wells
            for s in ia.SETS
            for prm in ia.set_params(s)
        ]
        jobs += [(w["label"], w["theta"], "S3", "w", (x,)) for w in wells for x in ("a_h", "g_rho")]
        profs = pool.map(profile_job, jobs, chunksize=1)
    t_ia = time.time() - t0
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        inp = Path(d) / "ia.json"
        inp.write_text(json.dumps({"scales": ia.SCALES, "points": recs[: len(pts)]}))
        vout = args.out / "identifiability_verifier.json"
        t = time.time()
        proc = subprocess.run(
            [sys.executable, "-I", str(VERIFIER), str(inp), "--out", str(vout)],
            capture_output=True,
            text=True,
        )
        t_ib = time.time() - t
    ver = json.loads(vout.read_text())
    print("verifier", proc.returncode, proc.stdout.strip(), proc.stderr[-500:], flush=True)

    # ---------------------------------------------------------------- predictions
    pt_recs = recs[: len(pts)]

    def ok_points(s: str) -> list[dict[str, Any]]:
        return [r for r in pt_recs if r["sets"][s].get("feasible") and not r["sets"][s]["singular"]]

    def block_all(s: str, blk: tuple[str, str], want: int) -> dict[str, Any]:
        local = [r["sets"][s]["blocks"][str(blk)] for r in ok_points(s)]
        st = ver["structural"][s]["blocks"][str(blk)]["structural_rank"]
        return {
            "set": s,
            "block": list(blk),
            "local_ranks": sorted(set(local)),
            "points": len(local),
            "structural_rank": st,
            "holds": bool(local) and all(v == want for v in local) and st == want,
        }

    p31 = block_all("S0", ("a_h", "w"), 1)
    p33a = block_all("S1", ("a_h", "a_q"), 2)
    p33b = block_all("S2", ("w", "kappa"), 2)
    prof_pair = {
        (p["well"], p["profiled"][0]): p
        for p in profs
        if p["set"] == "S3" and p["param"] == "w" and len(p["profiled"]) == 1
    }
    p32_rows = []
    for r in ok_points("S3"):
        row = {"point": r["label"]}
        for x in ("a_h", "g_rho"):
            f = r["sets"]["S3"]["pairwise_w"][x]
            pr = prof_pair.get((r["label"], x))
            ident = (
                f["full_rank"]
                and f.get("cond", np.inf) < 1e8
                and f["crlb_sd"]["w"] <= 0.5
                and pr is not None
                and not pr["flat"]
            )
            row[x] = {
                "fisher_full_rank": f["full_rank"],
                "cond": f.get("cond"),
                "crlb_sd_w": None if f["crlb_sd"] is None else f["crlb_sd"]["w"],
                "profile_max_delta": None if pr is None else pr["max_delta"],
                "identifiable": bool(ident),
            }
        p32_rows.append(row)
    p32 = all(r["a_h"]["identifiable"] and not r["g_rho"]["identifiable"] for r in p32_rows)
    preds = {
        "P3.1": {
            "statement": "Under S0 at fixed speed, a_H and D-H1 wear are locally "
            "confounded: the {a_H, w} block has rank 1.",
            "evidence": p31,
            "result": "confirmed" if p31["holds"] else "refuted",
        },
        "P3.2": {
            "statement": "S3 makes w practically identifiable with respect to a_H, but not "
            "with respect to a static density offset.",
            "per_point": p32_rows,
            "w_identifiable_wrt_a_h_at": sum(r["a_h"]["identifiable"] for r in p32_rows),
            "w_identifiable_wrt_g_rho_at": sum(r["g_rho"]["identifiable"] for r in p32_rows),
            "points": len(p32_rows),
            "result": "confirmed" if p32 else "refuted",
        },
        "P3.3": {
            "statement": "S1 separates a_H from a_Q. S2 separates D-H2 from D-H1.",
            "a_h_vs_a_q_under_S1": p33a,
            "w_vs_kappa_under_S2": p33b,
            "s0_reference": {
                "a_h_vs_a_q": block_all("S0", ("a_h", "a_q"), 2),
                "w_vs_kappa": block_all("S0", ("w", "kappa"), 2),
            },
            "result": "confirmed" if p33a["holds"] and p33b["holds"] else "refuted",
        },
    }

    # ---------------------------------------------------------------- set summaries
    sets_summary = {}
    for s in ia.SETS:
        rs = ok_points(s)
        ranks = [r["sets"][s]["local"]["rank"] for r in rs]
        fr = [r["sets"][s]["fisher"] for r in rs]
        sets_summary[s] = {
            "parameters": rs[0]["sets"][s]["parameters"] if rs else None,
            "non_singular_points": len(rs),
            "excluded_points": [r["label"] for r in pt_recs if r not in rs],
            "local_rank_range": [min(ranks), max(ranks)] if ranks else None,
            "structural_rank": ver["structural"][s]["structural_rank"],
            "fisher_full_rank_points": sum(f["full_rank"] for f in fr),
            "not_identifiable_union": sorted(
                {n for f in fr for n in f.get("not_identifiable", [])}
            ),
            "practically_identifiable_points": {
                n: sum(n in f.get("practically_identifiable", []) for f in fr)
                for n in (rs[0]["sets"][s]["parameters"] if rs else [])
            },
        }
    well_profiles = [p for p in profs if p["profiled"] and len(p["profiled"]) > 1]
    flat = {}
    for p in well_profiles:
        flat.setdefault(p["set"], {}).setdefault(p["param"], []).append(p["flat"])
    summary = {
        "title": "PC-G2 CW3 identifiability (synthetic E1; development seeds only)",
        "environment": {
            "commit": git("rev-parse", "HEAD"),
            "working_tree_clean": git("status", "--porcelain", "--untracked-files=no") == "",
            "python": sys.version.split()[0],
            "numpy": np.__version__,
        },
        "scales": ia.SCALES,
        "points": [{"label": p["label"], "theta": p["theta"]} for p in pts],
        "dev_wells": wells,
        "sets": sets_summary,
        "predictions": preds,
        "profiles_flat_by_set_param": flat,
        "verifier": {k: ver[k] for k in ("result", "agreement", "richardson", "mpmath", "dps")},
        "limitation": "Structural rank is the maximum numerical rank over 20 random points in "
        "50-digit arithmetic; it is not a differential-algebra proof. Static measurement map "
        "with constant parameters inside each window.",
        "seconds": {"I-A_and_profiles": round(t_ia, 1), "I-B": round(t_ib, 1)},
    }
    (args.out / "identifiability_summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True, default=float) + "\n", encoding="utf-8"
    )
    (args.out / "identifiability_detail.json").write_text(
        json.dumps({"points": recs, "profiles": profs}, sort_keys=True, default=float) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({k: v["result"] for k, v in preds.items()}), ver["result"])
    return 0 if ver["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
