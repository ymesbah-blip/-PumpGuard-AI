"""Dev-only sweep of bearing-acceleration variants (B2 + R0, design seeds)."""

import json
import sys
import time
from dataclasses import replace
from pathlib import Path

from pumpguard.phasec import candidates as C
from pumpguard.phasec.analysis import analyse
from pumpguard.phasec.evaluation import dev_seed_plan, load_archive, run_batch
from pumpguard.phasec.streams import development_streams

base = C.CANDIDATES["CAND-3"]
V = {
    "Q2": {"accel_method": "curvature", "accel_z": 2.0},
    "Q3": {"accel_method": "curvature", "accel_z": 3.0},
    "Q4": {"accel_method": "curvature", "accel_z": 4.0},
}
for k, v in V.items():
    C.CANDIDATES[k] = replace(base, name=k, **v)
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
plan = {c: v for c, v in dev_seed_plan(50, 100).items() if c in ("R0", "B2")}
arms = ["A-def", "A-def+CAND-3"] + [f"A-def+{k}" for k in V]
t = time.time()
run_batch(plan, development_streams, out, arms=arms, workers=4)
res = analyse(
    load_archive(out, list(plan)),
    arms,
    registered_counts={c: len(v) for c, v in plan.items()},
    n_boot=500,
)
(out / "analysis.json").write_text(json.dumps(res, default=str))
print("done", round(time.time() - t), "s")
