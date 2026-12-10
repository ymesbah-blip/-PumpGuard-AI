"""Tables and a figure from the two post-G6 outputs (section 9.4 diagnostic, C0 threshold check).

Reads the folders written on the owner's machine by ``diagnostic_94.py`` and
``c0_threshold_check.py`` (copied unchanged into the repository) and writes:

* ``diagnostic_94.md``: by band and class, median normalised envelope amplitude at exact 3x f_r
  next to BPFO and at 5x f_r next to BPFI, for 1 s segments and full records (4 s; 3 s for 4
  short ones), and the share of rule peaks found nearer the shaft harmonic than the defect
  frequency;
* ``fig9_diagnostic_94.png``: the full-record medians by class, D0 and each selected band;
* ``c0_threshold_check.md``: per bearing, D0 score quartiles and the share above each C0 threshold.

Descriptive only. Nothing here changes a G6 number or feeds a decision.

    python scripts/protocol/post_g6_report.py --diag <diag-dir> --c0 <c0-dir> --out <dir>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

CLASSES = ("healthy", "outer", "inner")
# Reference categorical palette (same slots as g6_report.py) and recessive inks.
COLORS = {"healthy": "#8a8a8a", "outer": "#257de0", "inner": "#f47230"}
INK2, GRID = "#666666", "#e6e6e6"
PAIRS = (
    ("h3_norm", "bpfo_exact_norm", "3x f_r", "BPFO"),
    ("h5_norm", "bpfi_exact_norm", "5x f_r", "BPFI"),
)


def _band_key(band: str) -> float:
    lo, hi = band.replace(" kHz", "").split("-")
    return float(lo) * 1000 + float(hi)


def diagnostic_table(records: pd.DataFrame) -> str:
    """Markdown table: medians of the amplitudes, shares (means) of the peak-location flags."""
    g = records.groupby(["resolution", "band", "label"])
    t = g[["h3_norm", "bpfo_exact_norm", "h5_norm", "bpfi_exact_norm"]].median()
    t = t.join(g[["bpfo_peak_nearer_h3", "bpfi_peak_nearer_h5"]].mean()).join(g.size().rename("n"))
    t = t.reset_index()
    t["_r"] = t["resolution"].map({"record_4s": 0, "segment_1s": 1})
    t["_b"] = t["band"].map(_band_key)
    t["_c"] = t["label"].map({k: i for i, k in enumerate(CLASSES)})
    t = t.sort_values(["_r", "_b", "_c"])
    head = (
        "| Resolution | Band | Class | n | 3x f_r | BPFO | BPFO peak nearer 3x f_r | "
        "5x f_r | BPFI | BPFI peak nearer 5x f_r |\n|---|---|---|---|---|---|---|---|---|---|\n"
    )
    rows = [
        f"| {r.resolution} | {r.band} | {r.label} | {int(r.n)} | {r.h3_norm:.2f} | "
        f"{r.bpfo_exact_norm:.2f} | {r.bpfo_peak_nearer_h3:.0%} | {r.h5_norm:.2f} | "
        f"{r.bpfi_exact_norm:.2f} | {r.bpfi_peak_nearer_h5:.0%} |"
        for r in t.itertuples(index=False)
    ]
    return head + "\n".join(rows) + "\n"


def diagnostic_figure(records: pd.DataFrame, path: Path) -> None:
    """4 s records: median normalised amplitude at the harmonic vs the defect frequency."""
    rec = records[records["resolution"] == "record_4s"]
    bands = sorted(rec["band"].unique(), key=_band_key)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.0), sharey=True)
    for ax, (harm, defect, hname, dname) in zip(axes, PAIRS, strict=True):
        med = rec.groupby(["band", "label"])[[harm, defect]].median()
        x = range(len(bands))
        for j, cls in enumerate(CLASSES):
            off = (j - 1) * 0.25
            for i, b in enumerate(bands):
                if (b, cls) not in med.index:
                    continue
                h, d = med.loc[(b, cls), harm], med.loc[(b, cls), defect]
                ax.plot([i + off, i + off], [h, d], color=COLORS[cls], lw=2)
                ax.plot(
                    i + off,
                    d,
                    "o",
                    color=COLORS[cls],
                    ms=8,
                    mec="white",
                    mew=2,
                    label=f"{cls}: {dname}" if i == 0 else None,
                )
                ax.plot(
                    i + off,
                    h,
                    "s",
                    color=COLORS[cls],
                    ms=7,
                    mfc="white",
                    mew=2,
                    label=f"{cls}: {hname}" if i == 0 else None,
                )
        ax.set_xticks(list(x), bands, rotation=30, ha="right")
        ax.set_title(f"{dname} vs exact {hname}, full records", fontsize=9, color=INK2)
        ax.grid(axis="y", color=GRID)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Median amplitude / median reference")
    handles, labels = axes[0].get_legend_handles_labels()
    labels = [
        lab.replace("3x f_r", "shaft harmonic").replace("BPFO", "defect frequency")
        for lab in labels
    ]
    fig.legend(handles, labels, fontsize=7, frameon=False, ncol=3, loc="lower center")
    fig.suptitle(
        "Envelope amplitude at the defect frequency (dot) and the nearby shaft harmonic (square), "
        "900 rpm;\nfull records (4 s, 0.25 Hz bins; 3 s for 4 short records); "
        "descriptive, produced after G6",
        fontsize=8,
        color=INK2,
    )
    fig.tight_layout(rect=(0, 0.11, 1, 1))
    fig.savefig(path, dpi=200)
    plt.close(fig)


def c0_table(table: pd.DataFrame) -> str:
    share_cols = [c for c in table.columns if c.startswith("share_above_")]
    labels = [c.replace("share_above_", "").replace("_", " > ") for c in share_cols]
    head = "| Bearing | Class | n | median | q25–q75 | " + " | ".join(labels) + " |\n"
    head += "|---" * (5 + len(labels)) + "|\n"
    rows = [
        f"| {r['bearing']} | {r['label']} | {int(r['n_segments'])} | {r['median']:.2f} | "
        f"{r['q25']:.2f}–{r['q75']:.2f} | " + " | ".join(f"{r[c]:.0%}" for c in share_cols) + " |"
        for _, r in table.iterrows()
    ]
    return head + "\n".join(rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--diag", type=Path, help="folder written by diagnostic_94.py")
    parser.add_argument("--c0", type=Path, help="folder written by c0_threshold_check.py")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.diag:
        label = json.loads((args.diag / "diagnostic_94.json").read_text(encoding="utf-8"))["label"]
        records = pd.read_csv(args.diag / "diagnostic_94_records.csv")
        text = (
            f"> {label}\n\nAmplitudes: medians over records or segments, divided by the rule's "
            "median reference. Peak location: share of records or segments.\n\n"
            + diagnostic_table(records)
        )
        (args.out / "diagnostic_94.md").write_text(text, encoding="utf-8")
        diagnostic_figure(records, args.out / "fig9_diagnostic_94.png")
    if args.c0:
        report = json.loads((args.c0 / "c0_threshold_check.json").read_text(encoding="utf-8"))
        table = pd.read_csv(args.c0 / "c0_threshold_check.csv")
        text = (
            f"> {report['label']} Cube matches the G6 cube: {report['cube_matches_g6']}.\n\n"
            + c0_table(table)
        )
        (args.out / "c0_threshold_check.md").write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
