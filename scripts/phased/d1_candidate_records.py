"""D1 redesign: development records for BASE, the frozen D1 and candidates C1-C3.

Development wells only (public development entropy): ``--set design`` = IDs 0-499,
``--set selection`` = IDs 500-999 (opened once, after the selection protocol is frozen).
Cells R0, B2 and B3. Never planning wells (2000-2999) or the held-out D-M4 family.

Candidates (``pumpguard.phased.d1.D1Variant``):

* C1: forecast-skill (out-of-sample predictive) form weights instead of AICc;
* C2: AICc weights, with the F-exp particles keeping the frozen advisor's (BASE) failure
  day and mode;
* C3: C1 and C2 together.

Usage: python scripts/phased/d1_candidate_records.py OUT.json.gz --set design|selection
       [--workers 4]
"""

from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import gzip  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
from multiprocessing import Pool  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

from pumpguard.phasec.evaluation import f3_event_state, verify_f3  # noqa: E402
from pumpguard.phasec.freeze import T_MON_FROZEN  # noqa: E402
from pumpguard.phasec.harness import arm_prior  # noqa: E402
from pumpguard.phasec.streams import development_streams  # noqa: E402
from pumpguard.phasec.truthgen import (  # noqa: E402
    GenerationConfig,
    apply_f3_verification,
    export_document,
    generate_well,
)
from pumpguard.phased.d1 import FROZEN_VARIANT, D1Variant  # noqa: E402
from pumpguard.phased.harness import run_phase_d  # noqa: E402
from pumpguard.phased.records import BASE_PRIOR_ARM, _num, arm_primitives  # noqa: E402

VARIANTS: dict[str, D1Variant] = {
    "D1": FROZEN_VARIANT,
    "C1": D1Variant("C1", "validation", False),
    "C2": D1Variant("C2", "aicc", True),
    "C3": D1Variant("C3", "validation", True),
}
CELLS = ("R0", "B2", "B3")
SETS = {"design": (0, 499), "selection": (500, 999)}


def candidate_record(cell: str, seed: int) -> dict[str, Any]:
    cfg = GenerationConfig(t_mon=T_MON_FROZEN)
    r = generate_well(development_streams(seed), cell, cfg)
    if r.status == "valid" and r.event is not None and "F3" in r.event.causes:
        v, _ = verify_f3([f3_event_state(r)], export_document([])["nominal"])
        r = apply_f3_verification(r, bool(v.get((r.cell, r.well_seed_id), False)))
    rec: dict[str, Any] = {"cell": cell, "well_seed_id": seed, "status": r.status,
                           "t_mon": T_MON_FROZEN, "t_truth": cfg.t_truth}  # fmt: skip
    if r.status != "valid":
        return rec
    last = r.measurements[-1].day if r.measurements else 0
    rec["event_day"] = None if r.event is None else int(r.event.day)
    rec["causes"] = [] if r.event is None else list(r.event.causes)
    rec["n_days"] = last
    rec["w_ref"] = [_num(v) for v in r.truth["w_ref"][: last + 2]]
    prior = arm_prior(BASE_PRIOR_ARM)
    rec["arms"] = {"BASE": arm_primitives(run_phase_d(r.measurements, prior, particles=True))}
    for name, variant in VARIANTS.items():
        out = run_phase_d(r.measurements, prior, option="D1", particles=True, d1_variant=variant)
        rec["arms"][name] = arm_primitives(out)
        rec["arms"][name]["weight_source"] = sorted(
            {str(a.get("weight_source")) for a in out["phase_d"]["assessments"] if "weights" in a}
        )
    return rec


def _one(job: tuple[str, int]) -> dict[str, Any]:
    return candidate_record(*job)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--set", choices=tuple(SETS), required=True)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args(argv)
    if args.out.exists():
        print("refusing to overwrite", args.out, file=sys.stderr)
        return 2
    lo, hi = SETS[args.set]
    jobs = [(c, s) for c in CELLS for s in range(lo, hi + 1)]
    with Pool(args.workers) as pool:
        recs = pool.map(_one, jobs, chunksize=4)
    with gzip.open(args.out, "wt", encoding="utf-8") as f:
        json.dump(recs, f, separators=(",", ":"), allow_nan=False)
    print(len(recs), "records", args.set)
    return 0


if __name__ == "__main__":
    sys.exit(main())
