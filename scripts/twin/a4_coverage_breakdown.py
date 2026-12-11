"""Finite vs open-ended RUL interval coverage from the archived A4 outputs (post-hoc, descriptive).

Reads only ``a4_assessments.csv`` as written by the registered run; nothing is re-simulated.
An interval is *open-ended* when its upper end is beyond the advisor horizon (``high`` empty).
This split is not a registered metric: it is a descriptive breakdown of the registered M4
denominators, reported because open-ended intervals can be "covered" without being informative.

Usage: python scripts/twin/a4_coverage_breakdown.py docs/results/twin-v0.6/a4
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ORDER = ["fleet", "healthy", "wear", "bearing", "drift"]


def breakdown(assessments: pd.DataFrame) -> pd.DataFrame:
    a = assessments[assessments["available"].astype(bool)].copy()
    a = a[a["result"].isin(["covered", "miss"])]  # scorable only (registration 6.2)
    a["interval"] = a["high"].isna().map({True: "open", False: "finite"})
    rows = []
    for (sc, eng, arm), g in a.groupby(["scenario", "engine", "arm"], sort=False):
        row = {"scenario": sc, "engine": eng, "arm": arm, "scorable": len(g)}
        for kind in ("finite", "open"):
            k = g[g["interval"] == kind]
            n, cov = len(k), int((k["result"] == "covered").sum())
            row[f"{kind}_n"] = n
            row[f"{kind}_covered"] = cov
            row[f"{kind}_coverage"] = round(cov / n, 3) if n else None
        row["all_coverage"] = round(int((g["result"] == "covered").sum()) / len(g), 3)
        rows.append(row)
    out = pd.DataFrame(rows)
    out["scenario"] = pd.Categorical(out["scenario"], ORDER, ordered=True)
    return out.sort_values(
        ["scenario", "engine", "arm"], ascending=[True, False, True]
    ).reset_index(drop=True)


def main(folder: str) -> None:
    root = Path(folder)
    table = breakdown(pd.read_csv(root / "a4_assessments.csv"))
    out = root / "derived"
    out.mkdir(exist_ok=True)
    table.to_csv(out / "coverage_finite_vs_open.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/results/twin-v0.6/a4")
