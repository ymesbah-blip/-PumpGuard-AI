"""List every number that changed in the committed viewer timelines when the default prior changed.

Compares two sets of timeline JSON files (before: oracle prior, after: independent prior; same
commands, same seeds) value by value, and writes a summary and the full list of changes.

Usage: python scripts/twin/a5_timeline_diff.py OLD_DIR NEW_DIR OUT_DIR
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

FILES = ["twin_timeline.json", "case_wear.json", "case_drift.json", "case_bearing.json"]


def _walk(a: Any, b: Any, path: str, out: list[tuple[str, Any, Any]]) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            _walk(a.get(k, "<absent>"), b.get(k, "<absent>"), f"{path}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list):
        for i in range(max(len(a), len(b))):
            _walk(
                a[i] if i < len(a) else "<absent>",
                b[i] if i < len(b) else "<absent>",
                f"{path}/{i}",
                out,
            )
    elif a != b:
        out.append((path, a, b))


def _field(path: str) -> str:
    """Path with list indices replaced by '*', e.g. /days/*/phde/wear."""
    return "/".join("*" if p.isdigit() else p for p in path.split("/"))


def main(old_dir: str, new_dir: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    with (out / "timeline_changes.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "path", "before", "after"])
        for f in FILES:
            a = json.loads((Path(old_dir) / f).read_text(encoding="utf-8"))
            b = json.loads((Path(new_dir) / f).read_text(encoding="utf-8"))
            changes: list[tuple[str, Any, Any]] = []
            _walk(a, b, "", changes)
            for p, x, y in changes:
                w.writerow([f, p, json.dumps(x), json.dumps(y)])
            summary[f] = {
                "changed_values": len(changes),
                "by_field": dict(Counter(_field(p) for p, _, _ in changes).most_common()),
                "events_changed": a["events"] != b["events"],
                "truth_summary_changed": a["truth"]["summary"] != b["truth"]["summary"],
                "decisions_before": [
                    {k: d.get(k) for k in ("id", "day", "kind", "message")}
                    for d in a["decisions"]
                    if d.get("type") == "recommendation"
                ],
                "decisions_after": [
                    {k: d.get(k) for k in ("id", "day", "kind", "message")}
                    for d in b["decisions"]
                    if d.get("type") == "recommendation"
                ],
            }
    (out / "timeline_changes_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for f, s in summary.items():
        print(f, s["changed_values"], "changed values; events changed:", s["events_changed"])


if __name__ == "__main__":
    main(*sys.argv[1:4])
