"""Scripted synthetic controls of amendment 2 (v0.5), section 13.1: gates G4a, G4b and G5.

Synthetic data only. These runs validate the implementation of ``pumpguard.bandselect``;
they are not evidence about the Paderborn data or any machine.

* G4a / G4b: the registered synthetic set-up (data seed 2026) with a 3 kHz / 8 kHz
  resonance, the complete run with the registered 9 999 permutations, judged by the frozen
  criterion (``evaluate_g4``).
* G5: 20 data sets of healthy signals with random 5/5/5 labels, data seeds 2026 + i
  (decision D-28), complete V1 procedure and S3 with the registered 200 permutations each,
  judged by ``evaluate_g5``.

Each gate writes to its own folder and refuses to overwrite an earlier run.

Usage::

    python scripts/protocol/run_synthetic_controls.py G4a   # also G4b, G5
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from pumpguard.bandselect import (
    evaluate_g4,
    evaluate_g5,
    load_frozen_protocol,
    run_band_selection,
    synthetic_cube,
    write_results,
)
from pumpguard.bandselect._run import environment, git_commit

REPO = Path(__file__).resolve().parents[2]
G1_MERGE = "54226a89b708b62f8841d183e7854787b6a217e4"
G5_SEEDS = [2026 + i for i in range(20)]  # decision D-28
G5_RESONANCE_HZ = 3000.0  # unused: healthy signals contain no impacts


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _provenance() -> dict[str, Any]:
    unchanged = (
        subprocess.run(
            ["git", "diff", "--quiet", G1_MERGE, "HEAD", "--", "src/pumpguard/bandselect"],
            cwd=REPO,
        ).returncode
        == 0
    )
    return {
        "commit": git_commit(REPO),
        "bandselect_unchanged_since_G1_merge": unchanged,
        "G1_merge_commit": G1_MERGE,
        "environment": environment(),
        "synthetic": True,
        "disclaimer": "Synthetic signals; validates the implementation only.",
    }


def _dump(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8")


def run_g4(gate: str, out: Path) -> dict[str, Any]:
    protocol = load_frozen_protocol(REPO / "docs/protocol/amendment-v0.5-config.json")
    folder = out / gate
    if (folder / "gate.json").exists():
        raise FileExistsError(f"{folder} already holds a {gate} run")
    started = _now()
    t0 = time.perf_counter()
    cube = synthetic_cube(protocol, resonance_hz=float(protocol.gate(gate)["resonance_hz"]))
    results = run_band_selection(cube, protocol)  # registered 9 999 permutations
    write_results(results, cube, folder)
    verdict = evaluate_g4(results, protocol, gate)
    summary = {
        **verdict,
        "criterion": protocol.gate(gate),
        "selected_bands_V1": results["arms"]["V1"]["selected_bands_hz"],
        "BA_V1": results["arms"]["V1"]["balanced_accuracy"],
        "BA_C0": results["arms"]["C0"]["balanced_accuracy"],
        "cube_sha256": cube.sha256(),
        "data_seed": protocol.synthetic["data_seed"],
        "permutations": results["primary"]["S3"]["permutations_completed"],
        "started_utc": started,
        "finished_utc": _now(),
        "seconds": round(time.perf_counter() - t0, 1),
        **_provenance(),
    }
    _dump(folder / "gate.json", summary)
    return summary


def run_g5(out: Path) -> dict[str, Any]:
    protocol = load_frozen_protocol(REPO / "docs/protocol/amendment-v0.5-config.json")
    g5 = protocol.gate("G5")
    folder = out / "G5"
    if (folder / "gate.json").exists():
        raise FileExistsError(f"{folder} already holds a G5 run")
    folder.mkdir(parents=True, exist_ok=True)
    started = _now()
    t0 = time.perf_counter()
    rows = []
    for i, seed in enumerate(G5_SEEDS):
        cube = synthetic_cube(protocol, resonance_hz=G5_RESONANCE_HZ, seed=seed, all_healthy=True)
        results = run_band_selection(cube, protocol, permutations=int(g5["permutations_each"]))
        public = {k: v for k, v in results.items() if k != "_arrays"}
        _dump(folder / f"dataset_{i:02d}_seed{seed}.json", public)
        s3 = results["primary"]["S3"]
        rows.append(
            {
                "dataset": i,
                "data_seed": seed,
                "cube_sha256": cube.sha256(),
                "BA_V1": results["arms"]["V1"]["balanced_accuracy"],
                "selected_bands_V1": results["arms"]["V1"]["selected_bands_hz"],
                "k": s3["k"],
                "permutations": s3["permutations_completed"],
                "p": s3["p"],
            }
        )
        print(f"  G5 data set {i + 1}/{len(G5_SEEDS)} done", file=sys.stderr)
    verdict = evaluate_g5([r["p"] for r in rows], protocol)
    summary = {
        **verdict,
        "criterion": g5,
        "seeds_rule": "data seed 2026 + i, i = 0..19 (decision D-28)",
        "datasets": rows,
        "started_utc": started,
        "finished_utc": _now(),
        "seconds": round(time.perf_counter() - t0, 1),
        **_provenance(),
    }
    _dump(folder / "gate.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("gate", choices=("G4a", "G4b", "G5"))
    default_out = REPO / "docs/results/paderborn-real3-v0.5/synthetic"
    parser.add_argument("--out", type=Path, default=default_out)
    args = parser.parse_args(argv)
    summary = run_g5(args.out) if args.gate == "G5" else run_g4(args.gate, args.out)
    print(json.dumps({k: summary[k] for k in ("gate", "passed")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
