"""Development-only Phase D planning study (PD-G0a v3.1 §10.4-§10.7).

Runs only on the planning records (seed IDs 2000-2999) and only after Freeze 1, the
registered E1 tests and the benchmark projection (§10.1). For every grid pair
(n_D1, n_D2) and every scenario, R replicates of the complete §7-§9 decision (B = 2,000)
give P(accepted), P(rejected), P(inconclusive) with binomial MC-SE; then the §10.6
allocation. Solved constants and their target checks are written first.

BH numbers come from the B2 proxy and are labelled *unverified proxy*; B2's acceptance is
*conditional* on the BH-specific guards passing (§10.7).

Freeze 1b (owner decision 2026-12-19): only D1 is planned (``planning.WORK_PACKAGES``):
grid n_D1 in {100, ..., 800} with n_D2 = 0 (RNG key; R0 size = n_D1), the D1 scenarios and
the D1 allocation (``planning.allocate_d1``).

Usage: python scripts/phased/planning_study.py RECORDS_DIR OUT_DIR [--reps 1000] [--workers N]
"""

from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import gzip  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from multiprocessing import Pool  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

from pumpguard.phased import planning as pl  # noqa: E402
from pumpguard.phased.decision import ALPHA_D2, HOLM_FIRST  # noqa: E402
from pumpguard.phased.streams import PLANNING_CELL_IDS  # noqa: E402

B_PLAN = 2000
_STATE: dict[str, Any] = {}


def _load(d: Path) -> dict[str, pl.Block]:
    recs = []
    for cell in PLANNING_CELL_IDS:
        if not (d / f"records_{cell}.json.gz").exists():
            continue
        with gzip.open(d / f"records_{cell}.json.gz", "rt", encoding="utf-8") as f:
            recs += json.load(f)
    return pl.build_blocks(recs)


def _init(rec_dir: str) -> None:
    blocks = _load(Path(rec_dir))
    _STATE["blocks"] = blocks
    _STATE["edits"] = pl.solve_scenarios(blocks, pl.WORK_PACKAGES)


def _task(job: tuple[int, int, str, str, int]) -> tuple[tuple[int, int, str, str], dict, float]:
    n1, n2, scen, wp, reps = job
    t0 = time.process_time()
    res = pl.simulate(_STATE["blocks"], _STATE["edits"], n1, n2, scen, wp, reps, B_PLAN)
    return (n1, n2, scen, wp), res, time.process_time() - t0


def _p(counts: dict[str, int], outcome: str, reps: int) -> list[float]:
    p = counts.get(outcome, 0) / reps
    return [p, math.sqrt(p * (1 - p) / reps)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("records", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--reps", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    if (args.out / "operating_characteristics.json").exists():
        print("refusing to overwrite existing results", file=sys.stderr)
        return 2
    t0 = time.time()
    _init(str(args.records))
    blocks, edits = _STATE["blocks"], _STATE["edits"]
    constants = [e.summary() for e in edits.values()]
    excluded = {c: b.excluded for c, b in blocks.items()}
    (args.out / "scenario_constants.json").write_text(
        json.dumps({"constants": constants, "excluded_wells": excluded}, indent=1) + "\n",
        encoding="utf-8",
    )
    d1_only = pl.WORK_PACKAGES == ("D1",)
    jobs = [
        (n1, n2, scen, wp, args.reps)
        for n1 in pl.GRID
        for n2 in ((0,) if d1_only else pl.GRID)
        for wp, scens in (("D1", pl.D1_SCEN), ("D2", pl.D2_SCEN))
        if wp in pl.WORK_PACKAGES
        for scen in scens
    ]
    with Pool(args.workers, initializer=_init, initargs=(str(args.records),)) as pool:
        out = pool.map(_task, jobs, chunksize=1)
    results: dict[str, Any] = {}
    cpu = 0.0
    nested: dict[tuple[int, int], dict[str, dict[str, Any]]] = {}
    for (n1, n2, scen, wp), res, c in out:
        cpu += c
        key = f"{n1},{n2}"
        results.setdefault(key, {}).setdefault(wp, {})[scen] = res
        if not res.get("infeasible"):
            nested.setdefault((n1, n2), {})[scen] = res
    oc: dict[str, Any] = {}
    for key, by_wp in results.items():
        for wp, by_s in by_wp.items():
            for scen, res in by_s.items():
                row: dict[str, Any] = {"infeasible": res.get("infeasible", False)}
                if not row["infeasible"]:
                    reps = res["reps"]
                    for k, cnt in res["counts"].items():
                        if k == "any_accepted_proxy":
                            row[k] = _p({"True": cnt.get("True", 0)}, "True", reps)
                            continue
                        row[k] = {
                            o: _p(cnt, o, reps) for o in ("accepted", "rejected", "inconclusive")
                        }
                oc.setdefault(key, {}).setdefault(wp, {})[scen] = row
    type1 = []
    for key, by_wp in oc.items():
        for scen, wp, k, alpha in (("T1-D1", "D1", "B2_conditional", HOLM_FIRST),
                                   ("T1-D2", "D2", "D2", ALPHA_D2)):  # fmt: skip
            row = by_wp.get(wp, {}).get(scen, {})
            if row and not row["infeasible"]:
                p, se = row[k]["accepted"]
                type1.append({"pair": key, "scenario": scen, "p_accepted": p, "mc_se": se,
                              "alpha": alpha, "ok": p <= alpha + 2 * se})  # fmt: skip
    if d1_only:
        alloc = pl.allocate_d1({n1: v for (n1, _n2), v in nested.items()})
    else:
        alloc = pl.allocate(nested)
    doc = {
        "schema": "pumpguard.phased.planning_study/1",
        "reps": args.reps,
        "work_packages": list(pl.WORK_PACKAGES),
        "bootstrap": B_PLAN,
        "labels": {
            "B2_conditional": (
                "B2 at Holm level 0.00625, conditional on the BH-specific guards passing"
            ),
            "B2_proxy": "B2 in the Holm decision with the BH proxy (unverified proxy)",
            "BH_proxy": "BH proxy = B2 planning records (unverified proxy, not evidence of power)",
        },
        "operating_characteristics": oc,
        "type1_check": type1,
        "allocation": alloc,
        "cpu_s": cpu,
        "wall_s": time.time() - t0,
    }
    (args.out / "operating_characteristics.json").write_text(
        json.dumps(doc, indent=1) + "\n", encoding="utf-8"
    )
    print("cpu h", round(cpu / 3600, 2), "wall h", round(doc["wall_s"] / 3600, 2))
    print("chosen", alloc["chosen"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
