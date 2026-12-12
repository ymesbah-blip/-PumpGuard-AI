#!/usr/bin/env python
"""PC-G2 development freeze, part 1: monitoring duration, generation acceptance and N rates.

Development seeds only (public development entropy, seed IDs 0-999). No evaluation seed ID
is generated and no evaluation key is read.

1. T_mon rule (registration 3.5): R0 development wells 0-99; the smallest T in
   {365, 548, 730, 1095} for which at least 50 % of them have an event before T (day < T).
2. Every cell of section 6.1 at its registered well count, on development seed IDs
   0..n-1 (the same layout as PC-G1, so a seed ID gives common random numbers across
   cells), generated with the selected T_mon. Reported per cell: wells generated,
   generation failures (20 rejected attempts), numerical failures N, attempt-level and
   well-level acceptance, rejection reasons, events by cause, censoring, events before
   T_mon, wall time.
3. Every F3 event is passed to the independent verifier (scripts/phasec/verify_truthgen.py,
   no pumpguard import); an unconfirmed F3 becomes N (``apply_f3_verification``).

Usage: python scripts/phasec/pc_g2_generation.py --out docs/results/phase-c/pc-g2
"""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import platform
import subprocess
import sys
import tempfile
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from pumpguard.phasec.streams import DEV_SEED_RANGE, development_streams
from pumpguard.phasec.truthgen import (
    CELLS,
    GenerationConfig,
    WellRealisation,
    apply_f3_verification,
    export_document,
    generate_well,
)

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_truthgen.py"
T_MON_CANDIDATES = (365, 548, 730, 1095)
#: Registered well counts (section 6.1); applied here to development seed IDs 0..n-1.
WELLS = {
    "R0": 100,
    "P2": 100,
    "W2": 100,
    "F2": 100,
    "N2": 200,
    "H3": 100,
    "B2": 100,
    "P1": 50,
    "P3": 50,
    "W1": 50,
    "W3": 50,
    "F1": 50,
    "F3": 50,
    "H2": 50,
    "B3": 50,
    "C2": 50,
    "N0": 50,
}


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def _gen(job: tuple[str, int, int]) -> tuple[WellRealisation, float]:
    cell, seed, t_mon = job
    t = time.perf_counter()
    r = generate_well(development_streams(seed), cell, GenerationConfig(t_mon=t_mon))
    return r, time.perf_counter() - t


def t_mon_rule(pool: Any) -> dict[str, Any]:
    res = pool.map(_gen, [("R0", s, 730) for s in range(100)])
    valid = [r for r, _ in res if r.status == "valid"]
    days = sorted(r.event.day for r in valid if r.event is not None)
    table = []
    chosen = None
    for t in T_MON_CANDIDATES:
        k = sum(d < t for d in days)
        ok = 2 * k >= len(valid)
        table.append({"t_mon": t, "events_before": k, "valid_wells": len(valid), "meets_50pct": ok})
        if ok and chosen is None:
            chosen = t
    return {
        "rule": "smallest T in {365, 548, 730, 1095} with >= 50 % of R0 development wells "
        "having an event before T (event day < T)",
        "seed_ids": [0, 99],
        "table": table,
        "selected_t_mon": chosen,
        "sorted_event_days_around_median": days[44:56],
        "wells_with_event_by_t_truth": len(days),
        "note": "Generation with the provisional T_mon = 730; R0 (M0, no density ramp) event "
        "days do not depend on T_mon.",
    }


def verify_f3(wells: list[WellRealisation]) -> dict[str, bool]:
    """Runs the independent verifier on the F3 wells; returns tag -> confirmed."""
    if not wells:
        return {}
    with tempfile.TemporaryDirectory() as d:
        exp = Path(d) / "f3.json.gz"
        with gzip.open(exp, "wt", encoding="utf-8") as fh:
            json.dump(export_document(wells), fh)
        out = Path(d) / "v.json"
        subprocess.run(
            [sys.executable, "-I", str(VERIFIER), str(exp), "--out", str(out)],
            capture_output=True,
            text=True,
        )
        summ = json.loads(out.read_text())
    bad = set(summ["f3_unconfirmed_to_be_classed_N"])
    return {
        f"{r.cell}/{r.well_seed_id}": f"{r.cell}/{r.well_seed_id}" not in bad
        and summ["failures"] == 0
        for r in wells
    }


def cell_report(rs: list[WellRealisation], times: list[float], t_mon: int) -> dict[str, Any]:
    n = len(rs)
    gen_fail = [r for r in rs if r.status == "generation_failure"]
    numf = [r for r in rs if r.status == "numerical_failure"]
    attempts = sum(r.attempts_used for r in rs)
    accepted = n - len(gen_fail)
    rej = collections.Counter((code, why) for r in rs for _a, code, why in r.rejections)
    valid = [r for r in rs if r.status == "valid"]
    ev = [r for r in valid if r.event is not None]
    primary = collections.Counter(r.event.primary for r in ev)  # type: ignore[union-attr]
    multi = sum(len(r.event.causes) > 1 for r in ev)  # type: ignore[union-attr]
    return {
        "wells": n,
        "seed_ids": [rs[0].well_seed_id, rs[-1].well_seed_id],
        "attempts": attempts,
        "accepted_wells": accepted,
        "acceptance_attempt_level": accepted / attempts,
        "acceptance_first_attempt": sum(not r.rejections for r in rs) / n,
        "below_90pct": accepted / attempts < 0.90,
        "generation_failures": len(gen_fail),
        "generation_failure_rate": len(gen_fail) / n,
        "numerical_failures": len(numf),
        "numerical_failure_rate": len(numf) / n,
        "numerical_failure_diagnostics": [r.numerical_failure for r in numf],
        "rejections": [{"code": c, "reason": w, "count": k} for (c, w), k in sorted(rej.items())],
        "valid": len(valid),
        "events": len(ev),
        "events_by_primary_cause": dict(sorted(primary.items())),
        "events_with_several_causes": multi,
        "censored_at_t_truth": sum(r.event is None for r in valid),
        "events_before_t_mon": sum(r.event.day < t_mon for r in ev),  # type: ignore[union-attr]
        "median_event_day": float(np.median([r.event.day for r in ev])) if ev else None,  # type: ignore[union-attr]
        "generation_seconds_total": round(sum(times), 2),
        "generation_seconds_per_well": round(sum(times) / n, 4),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)
    if max(WELLS.values()) - 1 > DEV_SEED_RANGE[1]:
        raise SystemExit("development seed IDs 0-999 only")
    t0 = time.time()
    with Pool(args.workers) as pool:
        tm = t_mon_rule(pool)
        t_mon = tm["selected_t_mon"]
        print("T_mon", t_mon, flush=True)
        jobs = [(c, s, t_mon) for c in CELLS for s in range(WELLS[c])]
        res = pool.map(_gen, jobs, chunksize=4)
    by_cell: dict[str, list[tuple[WellRealisation, float]]] = collections.defaultdict(list)
    for r, dt in res:
        by_cell[r.cell].append((r, dt))
    f3_wells = [r for r, _ in res if r.event is not None and "F3" in r.event.causes]
    confirmed = verify_f3(f3_wells)
    cells = {}
    for c in CELLS:
        rs = [
            apply_f3_verification(r, confirmed.get(f"{r.cell}/{r.well_seed_id}"))
            if r.event is not None and "F3" in r.event.causes
            else r
            for r, _ in by_cell[c]
        ]
        cells[c] = cell_report(rs, [dt for _, dt in by_cell[c]], t_mon)
        print(
            c,
            {
                k: cells[c][k]
                for k in (
                    "acceptance_attempt_level",
                    "generation_failures",
                    "numerical_failures",
                    "events",
                )
            },
            flush=True,
        )
    summary = {
        "title": "PC-G2 generation assessment (development seeds only; synthetic E1/E2)",
        "environment": {
            "commit": git("rev-parse", "HEAD"),
            "working_tree_clean": git("status", "--porcelain", "--untracked-files=no") == "",
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "platform": platform.platform(),
            "workers": args.workers,
        },
        "seeds": {"entropy": "development (public)", "seed_ids": "0..n-1 per cell"},
        "t_mon_rule": tm,
        "config": export_document([])["config"] | {"t_mon": t_mon},
        "f3": {
            "events": len(f3_wells),
            "confirmed": sum(confirmed.values()),
            "unconfirmed_to_N": [k for k, v in confirmed.items() if not v],
        },
        "thresholds": {
            "acceptance_owner_decision_below": 0.90,
            "generation_failure_max": 0.01,
            "numerical_failure_max": 0.01,
        },
        "cells": cells,
        "cells_below_90pct_acceptance": [c for c, v in cells.items() if v["below_90pct"]],
        "cells_over_1pct_generation_failure": [
            c for c, v in cells.items() if v["generation_failure_rate"] > 0.01
        ],
        "cells_over_1pct_numerical_failure": [
            c for c, v in cells.items() if v["numerical_failure_rate"] > 0.01
        ],
        "runtime_s": round(time.time() - t0, 1),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "generation_summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "cells_below_90pct_acceptance",
                    "cells_over_1pct_generation_failure",
                    "cells_over_1pct_numerical_failure",
                    "runtime_s",
                )
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
