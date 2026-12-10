"""Post-hoc descriptive check of the C0 fold thresholds against D0 scores at 900 rpm.

**Post hoc, descriptive only, produced after G6. No decision depends on it.**

The independent review of G6 (finding M2) noted that C0's fold-1 threshold (17.74) is 2.2 to
2.7 times its other four thresholds, and that KA16, the bearing that carries most of the V1-C0
difference, is tested in fold 1. This script shows, from the G6 feature cube, where each
bearing's D0 detection scores lie relative to all five C0 thresholds:

* per bearing at ``N09_M07_F10``: quartiles, minimum and maximum of the D0 score
  ``max(BPFO ratio, BPFI ratio)`` (the score C0 and R0 used);
* per bearing and per C0 fold threshold: the share of segments with ``score > threshold``.

It reads the cube that G6 used (checked against the recorded SHA-256) and the exported C0
thresholds. It refits nothing, reselects nothing, and changes no G6 number.

    python scripts/protocol/c0_threshold_check.py outputs/v05/cube_full --out outputs/v05/c0_check
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from pumpguard.bandselect import D0, BandCube

REPO = Path(__file__).resolve().parents[2]
G6 = REPO / "docs/results/paderborn-real3-v0.5/G6"
CONDITION = "N09_M07_F10"
LABEL = "Post hoc, descriptive only, produced after G6. No decision depends on it."


def check(cube: BandCube, thresholds: pd.DataFrame) -> pd.DataFrame:
    """One row per bearing: D0 score quantiles and the share above each C0 fold threshold."""
    keep = cube.column("operating_condition") == CONDITION
    score = cube.score[cube.band_index(D0), keep]
    meta = cube.meta.loc[keep].reset_index(drop=True)
    rows = []
    for bearing, idx in meta.groupby("group_id").groups.items():
        s = score[np.asarray(idx)]
        row = {
            "bearing": bearing,
            "label": meta.loc[idx[0], "label"],
            "n_segments": int(s.size),
            "min": float(s.min()),
            "q25": float(np.quantile(s, 0.25)),
            "median": float(np.median(s)),
            "q75": float(np.quantile(s, 0.75)),
            "max": float(s.max()),
        }
        for t in thresholds.itertuples(index=False):
            row[f"share_above_fold{t.fold}_{t.threshold:.2f}"] = float(np.mean(s > t.threshold))
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["label", "bearing"]).reset_index(drop=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cube_dir", type=Path, help="folder with cube.npz and segments.csv")
    parser.add_argument("--out", type=Path, default=Path("outputs/v05/c0_check"))
    parser.add_argument("--g6", type=Path, default=G6)
    args = parser.parse_args(argv)
    cube = BandCube.load(args.cube_dir)
    expected = json.loads((args.g6 / "results.json").read_text(encoding="utf-8"))
    expected_sha = expected["data"]["cube_sha256"]
    sha = cube.sha256()
    bands = pd.read_csv(args.g6 / "selected_bands.csv")
    c0 = bands[bands["arm"] == "C0"][["fold", "threshold"]].sort_values("fold")
    table = check(cube, c0)
    args.out.mkdir(parents=True, exist_ok=True)
    table.to_csv(args.out / "c0_threshold_check.csv", index=False, lineterminator="\n")
    report = {
        "label": LABEL,
        "review_finding": "M2 (independent G6 review)",
        "cube_sha256": sha,
        "cube_matches_g6": sha == expected_sha,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "condition": CONDITION,
        "c0_thresholds": {int(f): float(t) for f, t in zip(c0.fold, c0.threshold, strict=True)},
        "bearings": table.to_dict(orient="records"),
    }
    (args.out / "c0_threshold_check.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(table.round(3).to_string(index=False))
    print(f"cube matches the G6 cube: {report['cube_matches_g6']}")
    return 0 if report["cube_matches_g6"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
