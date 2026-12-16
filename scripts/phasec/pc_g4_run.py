#!/usr/bin/env python
"""Phase C PC-G4 evaluation runner (registration sections 5, 6.2, 10 and 12; frozen addendum).

Two modes:

* ``--dev-dry-run``: the complete pipeline on **development** seed IDs (public development
  entropy), the seven PC-G4 cells, ``--per-cell`` wells each from ``--dev-offset``.
  Readiness evidence only.
* ``--registered``: the single PC-G4 evaluation (700 wells, seed IDs 35000-35699). Every
  check below runs **before** the key is touched (``registered_preflight``):

  - ``--approval D-NN`` names the owner's execution approval; the approval record
    ``docs/research/v06-phase-c-pc-g4-execution-approval.json`` is tracked at HEAD, names the
    same decision, gate PC-G4 and the frozen code commit, and the decision register at HEAD
    has that row marked Decided and naming the commit;
  - HEAD is the frozen code commit, or a descendant that changes only that record, the
    decision register and the readiness record;
  - every registered setting (700-well plan, arms, T_mon, 20,000 resamples, seeds, the
    frozen addendum, the default generation configuration) and the output, ledger and key
    paths named in the approval record;
  - every git command succeeds and the checkout is clean, untracked files included;
  - the key file, the output directory and the run ledger lie outside the repository; the
    output directory is empty;
  - the run ledger has no initiation record: one is created exclusively (O_EXCL) before the
    key is read, so a second execution is refused even with another output directory.

  Then KEY-G4 is read from ``PUMPGUARD_EVAL_KEY_FILE`` and its SHA-256 checked. Run once;
  never rerun. An interruption leaves every finished file and ``run_status.json``.

Outputs: the archive (``wells_<cell>.jsonl.gz``, ``f3_verification.json``),
``decisions.json`` (section 10.4-10.6 decisions of the addendum candidates),
``analysis.json`` (descriptive tables, 95 %, first 2,000 rows of the same matrices) and
``manifest.json`` (commit, command, configuration, key-hash check result, platform,
versions, times, SHA-256 of every file). The key, its hex form and the entropy integer are
never written or printed.

Usage:
    python scripts/phasec/pc_g4_run.py --dev-dry-run --per-cell 20 --dev-offset 700 --out OUT
    python scripts/phasec/pc_g4_run.py --registered --approval D-NN --out OUT   # approval only
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from pumpguard.phasec.analysis import analyse
from pumpguard.phasec.evaluation import (
    dev_seed_plan,
    load_archive,
    run_batch,
    sha256_file,
)
from pumpguard.phasec.freeze import T_MON_FROZEN
from pumpguard.phasec.pcg4 import (
    ADDENDUM,
    PC_G4_ARMS,
    PC_G4_BOOT_SEED,
    PC_G4_SEED_IDS,
    decide_pc_g4,
    pc_g4_seed_plan,
)
from pumpguard.phasec.streams import (
    EvaluationKeyError,
    development_streams,
    evaluation_streams,
    load_evaluation_entropy,
)

ROOT = Path(__file__).resolve().parents[2]
APPROVAL_RECORD = "docs/research/v06-phase-c-pc-g4-execution-approval.json"
REGISTER = "docs/research/decision-register.md"
#: Files a descendant of the frozen code commit may change before the run.
APPROVAL_PATHS = {APPROVAL_RECORD, REGISTER, "docs/research/v06-phase-c-pc-g4-readiness.md"}
REGISTERED_N_BOOT = 20000
REGISTERED_SETTINGS = {
    "t_mon": T_MON_FROZEN,
    "t_truth": 2000,
    "arms": list(PC_G4_ARMS),
    "n_boot": REGISTERED_N_BOOT,
    "boot_seed": PC_G4_BOOT_SEED,
    "dcal_seed": 20261220,
    "addendum": [
        [e.candidate, e.base_arm, e.target_cell, e.metric, e.direction, e.margin] for e in ADDENDUM
    ],
}


class PreflightError(SystemExit):
    pass


def git(*a: str) -> str:
    """Run git in the repository; any failure stops the run (never an empty answer)."""
    p = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise PreflightError(f"git {' '.join(a[:2])} failed: {p.stderr.strip()[:200]}")
    return p.stdout.strip()


def _outside_repo(p: Path) -> bool:
    try:
        p.resolve().relative_to(ROOT.resolve())
    except ValueError:
        return True
    return False


def environment() -> dict[str, Any]:
    import pumpguard

    dists = sorted(f"{d.metadata['Name']}=={d.version}" for d in importlib.metadata.distributions())
    return {
        "platform": platform.platform(),
        "python": sys.version,
        "executable": sys.executable,
        "pumpguard_module": str(Path(pumpguard.__file__).resolve()),
        "pumpguard_version": getattr(pumpguard, "__version__", None),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "distributions": dists,
        "cpu_count": os.cpu_count(),
    }


def registered_preflight(args: argparse.Namespace) -> dict[str, Any]:
    """Every check of the registered run that can be made without the key."""
    if not args.approval:
        raise PreflightError("--registered needs --approval naming the owner's execution approval")
    if args.n_boot != REGISTERED_N_BOOT:
        raise PreflightError(f"--registered uses the registered {REGISTERED_N_BOOT} resamples")
    if args.ledger is None:
        raise PreflightError("--registered needs --ledger (the private run ledger directory)")
    head = git("rev-parse", "HEAD")
    if git("status", "--porcelain", "--untracked-files=all", "--ignored=no") != "":
        raise PreflightError("--registered needs a clean checkout (untracked files included)")
    tracked = git("ls-files", "--", APPROVAL_RECORD)
    if tracked != APPROVAL_RECORD:
        raise PreflightError(f"no tracked approval record {APPROVAL_RECORD} at HEAD")
    rec = json.loads((ROOT / APPROVAL_RECORD).read_text(encoding="utf-8"))
    need = {
        "decision",
        "gate",
        "frozen_code_commit",
        "approved_by",
        "approved_at",
        "output",
        "ledger",
        "workers",
        "settings",
    }
    if not isinstance(rec, dict) or not need <= set(rec):
        raise PreflightError("approval record is missing fields")
    if rec["decision"] != args.approval or rec["gate"] != "PC-G4" or rec["approved_by"] != "owner":
        raise PreflightError("approval record does not approve this gate and decision")
    frozen = str(rec["frozen_code_commit"])
    if len(frozen) != 40 or git("rev-parse", f"{frozen}^{{commit}}") != frozen:
        raise PreflightError("approval record does not name a full frozen commit")
    if head != frozen:
        git("merge-base", "--is-ancestor", frozen, head)  # raises if not an ancestor
        changed = set(git("diff", "--name-only", frozen, head).splitlines())
        if not changed <= APPROVAL_PATHS:
            raise PreflightError(f"HEAD changes more than the approval files: {sorted(changed)}")
    rows = [
        ln
        for ln in (ROOT / REGISTER).read_text("utf-8").splitlines()
        if ln.startswith(f"| {args.approval} |")
    ]
    if len(rows) != 1 or "**Decided" not in rows[0] or frozen[:7] not in rows[0]:
        raise PreflightError("decision register has no Decided row naming the frozen commit")
    if rec["settings"] != REGISTERED_SETTINGS:
        raise PreflightError("approval record settings differ from the registered settings")
    out, ledger = args.out.resolve(), args.ledger.resolve()
    if str(out) != rec["output"] or str(ledger) != rec["ledger"] or args.workers != rec["workers"]:
        raise PreflightError("output, ledger or workers differ from the approval record")
    key = os.environ.get("PUMPGUARD_EVAL_KEY_FILE")
    if not key or not _outside_repo(Path(key)):
        raise PreflightError("PUMPGUARD_EVAL_KEY_FILE must name a file outside the repository")
    if not _outside_repo(out) or not _outside_repo(ledger):
        raise PreflightError("output and ledger must lie outside the repository")
    if out.exists() and any(out.iterdir()):
        raise PreflightError("--registered needs an empty output directory")
    return {"head": head, "frozen_code_commit": frozen, "approval_record": rec}


def initiate(ledger: Path, payload: dict[str, Any]) -> Path:
    """Create the single-run initiation record exclusively; refuse if one exists."""
    ledger.mkdir(parents=True, exist_ok=True)
    path = ledger / "PC-G4.initiated.json"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    except FileExistsError:
        raise PreflightError(f"PC-G4 was already initiated ({path}); never rerun") from None
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, sort_keys=True)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dev-dry-run", action="store_true")
    mode.add_argument("--registered", action="store_true")
    ap.add_argument("--per-cell", type=int, default=20)
    ap.add_argument("--dev-offset", type=int, default=700)
    ap.add_argument("--approval", default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--n-boot", type=int, default=20000)
    ap.add_argument("--ledger", type=Path, default=None)
    args = ap.parse_args(argv)
    key_check = "not used (development dry run)"
    preflight: dict[str, Any] = {}
    if args.registered:
        preflight = registered_preflight(args)
        initiate(
            args.ledger,
            {
                "gate": "PC-G4",
                "decision": args.approval,
                "head": preflight["head"],
                "output": str(args.out.resolve()),
                "host": socket.gethostname(),
                "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
        )
        try:
            entropy = load_evaluation_entropy("KEY-G4")
        except EvaluationKeyError as exc:
            raise SystemExit(f"KEY-G4: {exc}") from None
        key_check = "KEY-G4 hash check: PASS"
        print(key_check, flush=True)
        plan = pc_g4_seed_plan()
        registered_counts = {c: len(v) for c, v in plan.items()}

        def streams_for(s: int) -> Any:
            return evaluation_streams("KEY-G4", s, entropy)
    else:
        dev = dev_seed_plan(args.per_cell, args.dev_offset)
        plan = {c: dev[c] for c in PC_G4_SEED_IDS}
        registered_counts = {c: len(v) for c, v in plan.items()}
        streams_for = development_streams
    args.out.mkdir(parents=True, exist_ok=True)
    env_info = environment()
    (args.out / "environment.json").write_text(
        json.dumps(env_info, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    t0 = time.time()
    status_path = args.out / "run_status.json"
    status_path.write_text(json.dumps({"state": "running"}) + "\n", encoding="utf-8")
    try:
        timing = run_batch(
            plan, streams_for, args.out, arms=PC_G4_ARMS, t_mon=T_MON_FROZEN, workers=args.workers
        )
        t1 = time.time()
        recs = load_archive(args.out, list(plan))
        decisions = decide_pc_g4(
            recs, registered_counts=registered_counts, n_boot=args.n_boot, boot_seed=PC_G4_BOOT_SEED
        )
        full = analyse(
            recs,
            PC_G4_ARMS,
            registered_counts=registered_counts,
            n_boot=args.n_boot,
            boot_seed=PC_G4_BOOT_SEED,
        )
        # the PC-G3 primary hypotheses are not PC-G4 decisions: keep the descriptive and
        # secondary tables only
        result = {k: v for k, v in full.items() if k != "primary"}
        result["note"] = "descriptive (95 %, first 2,000 rows); PC-G4 decisions in decisions.json"
        timing["seconds_analysis"] = time.time() - t1
    except BaseException as exc:  # keep every partial artefact and say why it stopped
        status_path.write_text(
            json.dumps(
                {
                    "state": "interrupted",
                    "error": type(exc).__name__,
                    "detail": "".join(traceback.format_exception_only(type(exc), exc))[-2000:],
                    "files": sorted(p.name for p in args.out.iterdir()),
                },
                indent=1,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        raise
    (args.out / "decisions.json").write_text(
        json.dumps(decisions, indent=1, sort_keys=True, default=float) + "\n", encoding="utf-8"
    )
    (args.out / "analysis.json").write_text(
        json.dumps(result, indent=1, sort_keys=True, default=float) + "\n", encoding="utf-8"
    )
    status_path.write_text(json.dumps({"state": "complete"}) + "\n", encoding="utf-8")
    files = sorted(p for p in args.out.iterdir() if p.name != "manifest.json")
    manifest = {
        "title": "PC-G4 evaluation" if args.registered else "PC-G4 development dry run",
        "mode": "registered" if args.registered else "development dry run",
        "approval": args.approval,
        "commit": git("rev-parse", "HEAD"),
        "frozen_code_commit": preflight.get("frozen_code_commit"),
        "working_tree_clean": git("status", "--porcelain", "--untracked-files=all") == "",
        "command": " ".join(["python", "scripts/phasec/pc_g4_run.py", *(argv or sys.argv[1:])]),
        "key_check": key_check,
        "config": {
            "t_mon": T_MON_FROZEN,
            "t_truth": 2000,
            "arms": list(PC_G4_ARMS),
            "n_boot": args.n_boot,
            "boot_seed": PC_G4_BOOT_SEED,
            "addendum": REGISTERED_SETTINGS["addendum"],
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
        "pumpguard_module": env_info["pumpguard_module"],
        "workers": args.workers,
        "seconds": {**timing, "total": time.time() - t0},
        "files": {p.name: sha256_file(p) for p in files},
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: v["decision"] for k, v in decisions["candidates"].items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
