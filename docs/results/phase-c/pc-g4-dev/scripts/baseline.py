"""Development-only baseline characterisation for PC-G4 candidate design (dev seeds only)."""

import json
import sys
import time
from pathlib import Path

from pumpguard.phasec.analysis import analyse
from pumpguard.phasec.evaluation import dev_seed_plan, load_archive, run_batch
from pumpguard.phasec.streams import development_streams

CELLS4 = ["R0", "P2", "W2", "F2", "N2", "H3", "B2"]
per, off, out = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
plan = {c: v for c, v in dev_seed_plan(per, off).items() if c in CELLS4}
arms = sys.argv[4].split(",") if len(sys.argv) > 4 else ["A-def", "A-match"]
out.mkdir(parents=True, exist_ok=True)
t = time.time()
run_batch(plan, development_streams, out, arms=arms, workers=4)
recs = load_archive(out, list(plan))
res = analyse(recs, arms, registered_counts={c: len(v) for c, v in plan.items()}, n_boot=2000)
(out / "analysis.json").write_text(json.dumps(res, default=str))
print("done", round(time.time() - t, 1), "s")
