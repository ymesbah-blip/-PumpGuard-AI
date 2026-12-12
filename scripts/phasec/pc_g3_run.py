#!/usr/bin/env python
"""Phase C PC-G3 evaluation runner (registration sections 5, 6.1, 7-9 and 12).

Two modes:

* ``--dev-dry-run``: the complete pipeline on **development** seed IDs (public development
  entropy), every cell of section 6.1, ``--per-cell`` wells each. Readiness evidence only.
* ``--registered``: the single PC-G3 evaluation. Needs ALL of: the owner's separate written
  execution approval (``--approval`` names its decision-register entry), KEY-G3 in the file
  named by ``PUMPGUARD_EVAL_KEY_FILE`` (SHA-256 checked against the registered commitment
  before anything is generated), a clean working tree and an empty output directory. Run
  once; never rerun.

Outputs: the archive (``wells_<cell>.jsonl.gz``, ``f3_verification.json``), ``analysis.json``
and ``manifest.json`` (commit, command, configuration, key-hash check result, platform,
versions, times, SHA-256 of every file). The key, its hex form and the entropy integer are
never written or printed.

Usage:
    python scripts/phasec/pc_g3_run.py --dev-dry-run --per-cell 10 --out OUT
    python scripts/phasec/pc_g3_run.py --registered --approval D-NN --out OUT   # approval only
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from pumpguard.phasec.analysis import analyse
from pumpguard.phasec.evaluation import (
    PC_G3_ARMS,
    dev_seed_plan,
    load_archive,
    pc_g3_seed_plan,
    run_batch,
    sha256_file,
)
from pumpguard.phasec.freeze import T_MON_FROZEN
from pumpguard.phasec.streams import (
    EvaluationKeyError,
    development_streams,
    evaluation_streams,
    load_evaluation_entropy,
)

ROOT = Path(__file__).resolve().parents[2]


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dev-dry-run", action="store_true")
    mode.add_argument("--registered", action="store_true")
    ap.add_argument("--per-cell", type=int, default=10)
    ap.add_argument("--approval", default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--n-boot", type=int, default=20000)
    args = ap.parse_args(argv)
    clean = git("status", "--porcelain", "--untracked-files=no") == ""
    key_check = "not used (development dry run)"
    if args.registered:
        if not args.approval:
            raise SystemExit("--registered needs --approval naming the owner's execution approval")
        if not clean:
            raise SystemExit("--registered needs a clean working tree")
        if args.out.exists() and any(args.out.iterdir()):
            raise SystemExit("--registered needs an empty output directory")
        try:
            entropy = load_evaluation_entropy("KEY-G3")
        except EvaluationKeyError as exc:
            raise SystemExit(f"KEY-G3: {exc}") from None
        key_check = "KEY-G3 hash check: PASS"
        print(key_check, flush=True)
        plan = pc_g3_seed_plan()
        registered_counts = {c: len(v) for c, v in plan.items()}

        def streams_for(s: int) -> Any:
            return evaluation_streams("KEY-G3", s, entropy)
    else:
        plan = dev_seed_plan(args.per_cell)
        registered_counts = {c: len(v) for c, v in plan.items()}
        streams_for = development_streams
    t0 = time.time()
    timing = run_batch(
        plan, streams_for, args.out, arms=PC_G3_ARMS, t_mon=T_MON_FROZEN, workers=args.workers
    )
    t1 = time.time()
    recs = load_archive(args.out, list(plan))
    result = analyse(recs, PC_G3_ARMS, registered_counts=registered_counts, n_boot=args.n_boot)
    timing["seconds_analysis"] = time.time() - t1
    (args.out / "analysis.json").write_text(
        json.dumps(result, indent=1, sort_keys=True, default=float) + "\n", encoding="utf-8"
    )
    files = sorted(p for p in args.out.iterdir() if p.name != "manifest.json")
    manifest = {
        "title": "PC-G3 evaluation" if args.registered else "PC-G3 development dry run",
        "mode": "registered" if args.registered else "development dry run",
        "approval": args.approval,
        "commit": git("rev-parse", "HEAD"),
        "working_tree_clean": clean,
        "command": " ".join(["python", "scripts/phasec/pc_g3_run.py", *(argv or sys.argv[1:])]),
        "key_check": key_check,
        "config": {
            "t_mon": T_MON_FROZEN,
            "t_truth": 2000,
            "arms": list(PC_G3_ARMS),
            "n_boot": args.n_boot,
            "boot_seed": 20261218,
            "dcal_seed": 20261220,
            # a list keeps the cell-table order (the bootstrap matrices are drawn in this
            # order); a dict would be re-sorted by json.dumps(sort_keys=True)
            "cell_order": list(plan),
            "cells": [[c, v[0], v[-1], len(v)] for c, v in plan.items()],
        },
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "workers": args.workers,
        "seconds": {**timing, "total": time.time() - t0},
        "files": {p.name: sha256_file(p) for p in files},
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: v.get("decision") for k, v in result["primary"].items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
