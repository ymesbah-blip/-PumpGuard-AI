"""The single D2-a development run (owner approval 2026-12-22 18:37Z). Development only.

Wells: development IDs 200-399 in P2 and R0 (``pumpguard.phased.records.d2a_dev_record``):
D4 commissioning (P-1), BASE and D2A on identical readings and commanded speeds (P-2(a)),
30-day trailing window (P-3, local-linear current-day level). Evaluation:
``pumpguard.phased.d2a_eval.evaluate`` (existing scoring primitives, unchanged margins, N2 not
evaluated, stop rules S-2/S-3/S-4 of plan v1 §5).

Run once. The script refuses to start unless
* the working tree is clean and HEAD equals the commit named in the frozen manifest
  (``--manifest``), and
* the output directory does not exist yet (it is created with ``exist_ok=False``);
and it writes an ``initiated`` marker before the first well. Every record is archived,
including generation and numerical failures.

Usage: python scripts/phased/d2a_dev_run.py --manifest MANIFEST.json --out OUT_DIR [--workers 4]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import numpy as np  # noqa: E402
import scipy  # noqa: E402

from pumpguard.phased import d2a_eval  # noqa: E402
from pumpguard.phased.records import D2A_DEV_CELLS, D2A_DEV_IDS, d2a_dev_record  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _one(args: tuple[int, str]) -> dict[str, Any]:
    wid, cell = args
    try:
        return d2a_dev_record(wid, cell)
    except Exception as exc:  # archived as a failure, never retried
        return {"cell": cell, "well_seed_id": wid, "status": "run_error", "error": repr(exc)}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    man = json.loads(a.manifest.read_text("utf-8"))
    head = _git("rev-parse", "HEAD")
    if _git("status", "--porcelain"):
        raise SystemExit("refused: working tree is not clean")
    if man["code_commit"] != head:
        raise SystemExit(f"refused: HEAD {head} is not the frozen commit {man['code_commit']}")
    lo, hi = D2A_DEV_IDS
    if (man["cells"], man["well_ids"]) != (list(D2A_DEV_CELLS), [lo, hi]):
        raise SystemExit("refused: manifest wells differ from the code's")
    a.out.mkdir(parents=True, exist_ok=False)
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (a.out / "initiated.json").write_text(
        json.dumps({"started_utc": started, "head": head, "manifest_sha256": _sha(a.manifest)})
    )
    jobs = [(w, c) for c in D2A_DEV_CELLS for w in range(lo, hi + 1)]
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        recs = list(ex.map(_one, jobs, chunksize=4))
    wall = time.time() - t0
    by_cell = {c: [r for r in recs if r["cell"] == c] for c in D2A_DEV_CELLS}
    for c in D2A_DEV_CELLS:
        path = a.out / f"records_{c}.jsonl.gz"
        with gzip.open(path, "wt", encoding="utf-8") as f:
            for r in by_cell[c]:
                f.write(json.dumps(r, sort_keys=True) + "\n")
    errors = [r for r in recs if r["status"] == "run_error"]
    result: dict[str, Any] = {
        "schema": "pumpguard.phased.d2a_dev_run/1",
        "started_utc": started,
        "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "head": head,
        "manifest_sha256": _sha(a.manifest),
        "wall_s": wall,
        "cpu_s": sum(sum(r.get("cpu_s", {}).values()) for r in recs),
        "env": {"python": platform.python_version(), "numpy": np.__version__,
                "scipy": scipy.__version__, "platform": platform.platform()},
        "run_errors": [[r["cell"], r["well_seed_id"], r["error"]] for r in errors],
        "d4": {c: {"stepped": sum(r.get("d4", {}).get("stepped", 0) for r in by_cell[c]),
                   "kept_reference_days": sum(len(r.get("d4", {}).get("kept_reference", []))
                                              for r in by_cell[c])}
               for c in D2A_DEV_CELLS},
    }  # fmt: skip
    try:
        result["evaluation"] = d2a_eval.evaluate(
            {c: [r for r in by_cell[c] if r["status"] != "run_error"] for c in D2A_DEV_CELLS}
        )
    except Exception as exc:  # archived; never rerun
        result["evaluation_error"] = repr(exc)
    (a.out / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True))
    sums = "".join(
        f"{_sha(p)}  {p.name}\n" for p in sorted(a.out.iterdir()) if p.name != "SHA256SUMS"
    )
    (a.out / "SHA256SUMS").write_text(sums)
    print(json.dumps({k: result[k] for k in ("wall_s", "cpu_s", "run_errors")}))
    ev = result.get("evaluation", {})
    print(json.dumps({"stop": ev.get("stop"), "stop_rules": ev.get("stop_rules")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
