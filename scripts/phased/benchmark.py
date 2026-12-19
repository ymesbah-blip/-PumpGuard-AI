"""Phase D timing benchmark and planning-cost projection (PD-G0a v3.1 §10.8).

Input: the benchmark records (first 10 IDs of each cell's block, from
``planning_records.py --benchmark``). Timing only: no metric is printed or stored.

1. Per-well simulation CPU per arm and cell (from the records).
2. CPU of one complete §7-§9 decision per work package with B = 2,000 at every
   (n, n_R0) combination of the grid, on units resampled from the benchmark wells
   (planning shapes). D1 includes the conditional B2 decision and, for the scenarios that
   carry the BH proxy, the Holm decision with the proxy.
3. CPU of one registered-run decision with B = 20,000 at n = 400.
4. CPU of solving the scenario constants, scaled from the benchmark blocks to the full
   blocks (linear in wells).

Projected planning CPU = generation + arms on the planned wells + solving
+ sum over the grid points of sum over scenarios of R x (decision CPU at the pair's sizes).

CPU is measured single-threaded (BLAS/OpenMP threads pinned to 1 before NumPy loads), as
the planning study runs: one process per core.

Freeze 1b (owner decision 2026-12-19): only D1 is planned, so only R0, B2 and B3 are
benchmarked and the projection covers the 6 D1 grid sizes (n_R0 = n_D1).

Usage: python scripts/phased/benchmark.py BENCH_DIR OUT.json [--reps 3]
"""

from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import gzip  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from pumpguard.phased import planning as pl  # noqa: E402
from pumpguard.phased.decision import boot_weights, decide_d1, decide_d2  # noqa: E402
from pumpguard.phased.streams import PLANNING_CELL_IDS  # noqa: E402

R = 1000
B_PLAN = 2000
B_REG = 20000
CEILING_CPU_H = 24.0


def _load(d: Path) -> dict[str, pl.Block]:
    recs = []
    for cell in PLANNING_CELL_IDS:
        if not (d / f"records_{cell}.json.gz").exists():
            continue
        with gzip.open(d / f"records_{cell}.json.gz", "rt", encoding="utf-8") as f:
            recs += json.load(f)
    return pl.build_blocks(recs)


def _units(
    blocks: dict[str, pl.Block], cell: str, wp: str, n: int, rng: np.random.Generator
) -> np.ndarray:
    src = "B2" if cell == "BH" else cell
    u = blocks[src].d1 if wp == "D1" else blocks[src].d2
    assert u is not None
    return u[rng.integers(0, u.shape[0], size=n)]


def time_decision(blocks, wp: str, n: int, n_r0: int, b: int, with_bh: bool, reps: int) -> float:
    rng = np.random.default_rng(12345)  # timing only
    cells = (["R0", "B2", "B3"] + (["BH"] if with_bh else [])) if wp == "D1" else ["R0", "P2", "N2"]
    times = []
    for _ in range(reps):
        sizes = {c: (n_r0 if c == "R0" else n) for c in cells}
        units = {c: _units(blocks, c, wp, sizes[c], rng) for c in cells}
        t0 = time.process_time()
        weights = {c: boot_weights(sizes[c], b, rng) for c in cells}
        if wp == "D2":
            decide_d2(units, weights)
        else:
            decide_d1(units, weights)
        times.append(time.process_time() - t0)
    return float(np.median(times))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bench", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--reps", type=int, default=3)
    args = ap.parse_args(argv)
    man = json.loads((args.bench / "manifest.json").read_text(encoding="utf-8"))
    blocks = _load(args.bench)

    sim = {}
    for cell, m in man["cells"].items():
        arms = sorted({k for c in m["cpu_s"] for k in c})
        sim[cell] = {k: float(np.mean([c.get(k, 0.0) for c in m["cpu_s"]])) for k in arms}
    n_full = {c: hi - lo + 1 for c, (lo, hi) in PLANNING_CELL_IDS.items() if c in sim}
    sim_cpu = sum(sum(v.values()) * n_full[c] for c, v in sim.items())

    t0 = time.process_time()
    pl.solve_scenarios(blocks, pl.WORK_PACKAGES)
    solve_bench = time.process_time() - t0
    solve_cpu = solve_bench * max(n_full[c] / 10 for c in n_full)

    grid = pl.GRID
    d1_only = pl.WORK_PACKAGES == ("D1",)
    dec: dict[str, dict[str, float]] = {"D1": {}, "D1+BH": {}, "D2": {}}
    for n in grid:
        for n_r0 in [n] if d1_only else [g for g in grid if g >= n]:
            key = f"{n},{n_r0}"
            dec["D1"][key] = time_decision(blocks, "D1", n, n_r0, B_PLAN, False, args.reps)
            dec["D1+BH"][key] = time_decision(blocks, "D1", n, n_r0, B_PLAN, True, args.reps)
            if not d1_only:
                dec["D2"][key] = time_decision(blocks, "D2", n, n_r0, B_PLAN, False, args.reps)
    reg = {"D1+BH": time_decision(blocks, "D1", 400, 400, B_REG, True, 1)}
    if not d1_only:
        reg["D2"] = time_decision(blocks, "D2", 400, 400, B_REG, False, 1)
    with_bh = {"A0", "A1-D1", "T1-D1", "T2"}
    plan_cpu = 0.0
    for n1 in grid:
        for n2 in (0,) if d1_only else grid:
            r0 = max(n1, n2)
            for scen in pl.D1_SCEN:
                plan_cpu += R * dec["D1+BH" if scen in with_bh else "D1"][f"{n1},{r0}"]
            for _scen in () if d1_only else pl.D2_SCEN:
                plan_cpu += R * dec["D2"][f"{n2},{r0}"]
    total = sim_cpu + solve_cpu + plan_cpu
    doc = {
        "schema": "pumpguard.phased.benchmark/1",
        "records_commit": man["commit"],
        "simulation_cpu_s_per_well": sim,
        "simulation_cpu_s_planned_wells": sim_cpu,
        "solve_cpu_s_benchmark_blocks": solve_bench,
        "solve_cpu_s_projected": solve_cpu,
        "decision_cpu_s_B2000": dec,
        "registered_decision_cpu_s_B20000_n400": reg,
        "planning_decisions_cpu_s": plan_cpu,
        "projected_planning_cpu_h": total / 3600,
        "ceiling_cpu_h": CEILING_CPU_H,
        "within_ceiling": total / 3600 <= CEILING_CPU_H,
        "work_packages": list(pl.WORK_PACKAGES),
        "grid_points": len(grid) if d1_only else len(grid) ** 2,
        "scenarios": {"D1": list(pl.D1_SCEN)} | ({} if d1_only else {"D2": list(pl.D2_SCEN)}),
        "replicates": R,
        "bootstrap": B_PLAN,
    }
    args.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    keys = (
        "simulation_cpu_s_planned_wells",
        "solve_cpu_s_projected",
        "planning_decisions_cpu_s",
        "projected_planning_cpu_h",
        "within_ceiling",
        "registered_decision_cpu_s_B20000_n400",
    )
    print(json.dumps({k: doc[k] for k in keys}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
