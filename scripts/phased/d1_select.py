"""D1 redesign: candidate evaluation and the single selection pass (development only).

Input: records with arms BASE, D1 (frozen) and the candidates C1-C3 on development wells of
R0, B2 and B3 (``d1_candidate_records.py``). For each candidate, every §7.1 D1 guard that
applies to R0, B2 and B3 is computed against BASE with the registered decision code
(``pumpguard.phased.decision.d1_guards``: one-sided 95 % well-cluster bootstrap bounds,
batch MC-SE fragility), plus the B2 primary contrast (Δ marginal finite coverage).

Selection rule (frozen in the selection protocol before the selection set is opened):

* eligible iff every applicable guard has status "pass" and is not fragile, and the B2
  Δ finite-coverage point estimate is >= +0.10;
* among eligible candidates the largest B2 point estimate wins; an exact tie (|diff| <=
  1e-12) is broken by the fixed order C2, C1, C3 (fewest changes first);
* no eligible candidate: D1 stops ("not viable").

Bootstrap: B = 2,000 resamples per cell, weights from ``default_rng([SEED, cell_index,
candidate_index])`` with SEED = 20261225, cell_index R0 0, B2 1, B3 2, candidate_index
C1 1, C2 2, C3 3 (frozen D1 0, reported only).

Usage: python scripts/phased/d1_select.py RECORDS.json.gz OUT.json --set design|selection
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from pumpguard.phased.decision import boot_weights, d1_agg, d1_guards, d1_stat
from pumpguard.phased.scoring import d1_unit

SEED = 20261225
B = 2000
CELLS = {"R0": 0, "B2": 1, "B3": 2}
CANDIDATES = {"D1": 0, "C1": 1, "C2": 2, "C3": 3}
TIE_ORDER = ("C2", "C1", "C3")
B2_MIN_POINT = 0.10
SETS = {"design": (0, 499), "selection": (500, 999)}


def evaluate(records: list[dict[str, Any]], cand: str) -> dict[str, Any]:
    aggs = {}
    for cell, ci in CELLS.items():
        recs = sorted(
            (r for r in records if r["cell"] == cell and r["status"] == "valid"),
            key=lambda r: r["well_seed_id"],
        )
        u = np.array([d1_unit(r, cand=cand) for r in recs])
        w = boot_weights(len(recs), B, np.random.default_rng([SEED, ci, CANDIDATES[cand]]))
        aggs[cell] = d1_agg(u, w)
    guards = d1_guards(aggs)
    applicable = [g for g in guards if g["cell"] in CELLS]
    b2 = float(d1_stat("fin_cov", aggs["B2"])[0])
    ok = all(g["status"] == "pass" and not g["fragile"] for g in applicable)
    return {
        "guards": applicable,
        "b2_fin_cov_point": b2,
        "all_guards_pass": ok,
        "eligible": bool(ok and b2 >= B2_MIN_POINT),
        "wells": {c: int(a.u.shape[0]) for c, a in aggs.items()},
    }


def select(results: dict[str, dict[str, Any]]) -> str | None:
    el = [c for c in TIE_ORDER if results[c]["eligible"]]
    if not el:
        return None
    best = max(results[c]["b2_fin_cov_point"] for c in el)
    return next(c for c in el if abs(results[c]["b2_fin_cov_point"] - best) <= 1e-12)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("records", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--set", choices=tuple(SETS), required=True)
    args = ap.parse_args(argv)
    if args.out.exists():
        print("refusing to overwrite", args.out, file=sys.stderr)
        return 2
    with gzip.open(args.records, "rt", encoding="utf-8") as f:
        records = json.load(f)
    lo, hi = SETS[args.set]
    if any(not lo <= r["well_seed_id"] <= hi for r in records):
        print(f"records outside the {args.set} set {lo}-{hi}", file=sys.stderr)
        return 2
    results = {c: evaluate(records, c) for c in CANDIDATES}
    doc = {
        "schema": "pumpguard.phased.d1_select/1",
        "set": args.set,
        "seed": SEED,
        "bootstrap": B,
        "results": results,
        "selected": select({c: results[c] for c in TIE_ORDER}),
    }
    args.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for c, r in results.items():
        bad = [
            f"{g['guard']}@{g['cell']}:{g['status']}" for g in r["guards"] if g["status"] != "pass"
        ]
        print(c, "B2 dfin", round(r["b2_fin_cov_point"], 3), "eligible", r["eligible"], bad)
    print("selected", doc["selected"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
