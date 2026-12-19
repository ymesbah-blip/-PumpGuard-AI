"""Generate Phase D planning-well records (PD-G0a v3.1 §10.2-§10.3, §10.8).

Development entropy, seed IDs 2000-2999 only (no key). ``--benchmark`` generates only the
first 10 IDs of each planned cell's block and prints CPU times, never a metric (§10.8); those
records are reused as ordinary planning wells of their own cell.

Writes ``OUT/records_<cell>.json.gz`` (one list per cell, sorted by seed ID) and
``OUT/manifest.json`` (commit, IDs, per-well CPU seconds, sha256 of each file). Refuses to
overwrite an existing record file.

Freeze 1b (owner decision 2026-12-19): only the D1 work package is planned, so only the
cells R0, B2 and B3 are generated, with the arms BASE and D1-C. The P2 and N2 blocks
(2650-2999) are not generated.

Usage: python scripts/phased/planning_records.py OUT [--benchmark] [--workers 4]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

from pumpguard.phased.planning import WORK_PACKAGES
from pumpguard.phased.records import CELL_ARMS, planning_record
from pumpguard.phased.streams import BENCHMARK_IDS, PLANNING_CELL_IDS

ROOT = Path(__file__).resolve().parents[2]


def _arms(cell: str) -> tuple[str, ...]:
    """BASE plus the planned work packages' arms (Freeze 1b: D1 only)."""
    return tuple(a for a in CELL_ARMS[cell] if a == "BASE" or a in WORK_PACKAGES)


def _one(job: tuple[str, int]) -> dict:
    cell, seed = job
    return planning_record(seed, cell, arms=_arms(cell))


def _commit() -> str:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    cmd = ["git", "-C", str(ROOT), "status", "--porcelain", "--", "src", "scripts"]
    dirty = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
    return out.stdout.strip() + ("-dirty" if dirty else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--benchmark", action="store_true")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--skip-existing", action="store_true", help="reuse benchmark records")
    args = ap.parse_args(argv)
    ranges = {
        c: r
        for c, r in (BENCHMARK_IDS if args.benchmark else PLANNING_CELL_IDS).items()
        if len(_arms(c)) > 1
    }
    args.out.mkdir(parents=True, exist_ok=True)
    existing: dict[str, list[dict]] = {}
    if args.skip_existing and not args.benchmark:
        bench = args.out.parent / "benchmark"
        for cell in ranges:
            p = bench / f"records_{cell}.json.gz"
            if p.exists():
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    existing[cell] = json.load(f)
    have = {(r["cell"], r["well_seed_id"]) for v in existing.values() for r in v}
    jobs = [
        (c, s) for c, (lo, hi) in ranges.items() for s in range(lo, hi + 1) if (c, s) not in have
    ]
    for cell in ranges:
        if (args.out / f"records_{cell}.json.gz").exists():
            print(f"refusing to overwrite {args.out}/records_{cell}.json.gz", file=sys.stderr)
            return 2
    commit = _commit()
    t0, c0 = time.time(), time.process_time()
    with Pool(args.workers) as pool:
        recs = pool.map(_one, jobs, chunksize=1)
    wall = time.time() - t0
    manifest = {"schema": "pumpguard.phased.planning_records/1", "commit": commit,
                "benchmark": args.benchmark, "wall_s": wall, "workers": args.workers,
                "parent_cpu_s": time.process_time() - c0, "cells": {}}  # fmt: skip
    for cell, (lo, hi) in ranges.items():
        rows = sorted(existing.get(cell, []) + [r for r in recs if r["cell"] == cell],
                      key=lambda r: r["well_seed_id"])  # fmt: skip
        assert [r["well_seed_id"] for r in rows] == list(range(lo, hi + 1))
        path = args.out / f"records_{cell}.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump(rows, f, separators=(",", ":"), allow_nan=False)
        manifest["cells"][cell] = {
            "ids": [lo, hi],
            "reused_from_benchmark": len(existing.get(cell, [])),
            "status": {
                s: sum(r["status"] == s for r in rows) for s in sorted({r["status"] for r in rows})
            },
            "cpu_s": [r["cpu_s"] for r in rows],
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    for cell, m in manifest["cells"].items():
        cpu = m["cpu_s"]
        arms = sorted({k for c in cpu for k in c})
        means = {k: round(sum(c.get(k, 0.0) for c in cpu) / len(cpu), 3) for k in arms}
        print(cell, "wells", len(cpu), "mean CPU s per well:", means)
    print("wall s", round(wall, 1), "commit", commit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
