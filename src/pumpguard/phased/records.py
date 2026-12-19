"""Planning-well records: generation, the three arms and the primitives (PD-G0a v3.1 §10.3).

Truth-side module: it imports the Phase C generator. The engines, the advisor, the Phase D
options and :mod:`.harness` never import it (isolation test).

A record holds **primitives** only; everything derived is recomputed from them by
:mod:`.scoring`:

* truth: ``w_ref`` per day (0 .. last measured day + 1), the first physical event day and
  causes, T_mon;
* per arm, per day: wear estimate, its SD, alert, sensor flag, credibility (the alert
  rule's input), as lists indexed by measured day - 1;
* per arm, per assessment: [day, available, q10, q90, p365], with q10/q90 the Phase C
  order statistics of the particle fail days (``interval_from_particles``: the
  ceil(0.1 n)-th and ceil(0.9 n)-th smallest; 366 = no failure within the horizon);
* option diagnostics (D1 eligibility and redraw counts, D2 pre-test probabilities).

Arms: BASE everywhere, D1-C in the D1 cells (R0, B2, B3), D2-C in the D2 cells (R0, P2, N2).
"""

from __future__ import annotations

import math
import time
from collections import Counter
from typing import Any

import numpy as np

from ..phasec.evaluation import f3_event_state, verify_f3
from ..phasec.freeze import T_MON_FROZEN
from ..phasec.harness import arm_prior
from ..phasec.scoring import interval_from_particles
from ..phasec.streams import WellStreams
from ..phasec.truthgen import (
    GenerationConfig,
    apply_f3_verification,
    export_document,
    generate_well,
)
from .harness import Option, run_phase_d
from .streams import planning_streams

__all__ = [
    "BASE_PRIOR_ARM",
    "CELL_ARMS",
    "D1_CELLS",
    "D2_CELLS",
    "arm_primitives",
    "planning_record",
]

#: The BASE arm's prior: Phase C's primary arm A-def (the A4 independent prior).
BASE_PRIOR_ARM = "A-def"
D1_CELLS = ("R0", "B2", "B3")
D2_CELLS = ("R0", "P2", "N2")
CELL_ARMS: dict[str, tuple[str, ...]] = {
    "R0": ("BASE", "D1", "D2"),
    "B2": ("BASE", "D1"),
    "B3": ("BASE", "D1"),
    "P2": ("BASE", "D2"),
    "N2": ("BASE", "D2"),
}


def _num(x: Any) -> float | None:
    if x is None:
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def arm_primitives(out: dict[str, Any]) -> dict[str, Any]:
    """Primitives of one arm from :func:`run_phase_d` output (with ``particles=True``)."""
    parts = {int(p[0]): p[1] for p in out.get("particles", [])}
    ass: list[list[Any]] = []
    for a in out["assessments"]:
        d = int(a["day"])
        if a["available"] and d in parts:
            fd = np.asarray(parts[d], dtype=np.int64)
            iv = interval_from_particles(fd)
            ass.append([d, True, int(iv["q10"]), int(iv["q90"]), float(np.mean(fd <= 365))])
        else:
            ass.append([d, False, None, None, None])
    days = out["days"]
    rec: dict[str, Any] = {
        "wear": [x["phde_wear"] for x in days],
        "sd": [x["phde_wear_sd"] for x in days],
        "alert": [bool(x["alert_phde"]) for x in days],
        "flag": [bool(x["flag_phde"]) for x in days],
        "credible": list(out["credible"]),
        "assessments": ass,
    }
    pdx = out.get("phase_d")
    if pdx is not None:
        rec["failure"] = pdx["failure"]
    if pdx is not None and pdx["option"] == "D1":
        reasons = Counter(a["reason"] for a in pdx["assessments"])
        el = [a for a in pdx["assessments"] if "weights" in a]
        rec["diag"] = {
            "reasons": dict(sorted(reasons.items())),
            "dropped": dict(
                sorted(Counter(f"{k}:{v}" for a in el for k, v in a["dropped"].items()).items())
            ),
            "redraws": int(sum(a["redraws"] for a in el)),
            "clipped": int(sum(a["clipped"] for a in el)),
            "invalid_after_clip": int(sum(a["invalid_after_clip"] for a in el)),
            "rss_floored": int(sum(len(a["rss_floored"]) for a in el)),
            "mean_weights": {
                f: float(np.mean([a["weights"].get(f, 0.0) for a in el])) if el else None
                for f in ("F-exp", "F-quad", "F-pow")
            },
        }
    elif pdx is not None and pdx["option"] == "D2":
        dd = pdx["days"]
        rec["diag"] = {
            "days": len(dd),
            "applied_days": int(sum(bool(x[1]) for x in dd)),
            "mean_pi": float(np.mean([x[2] for x in dd])) if dd else None,
        }
    return rec


def planning_record(
    well_seed_id: int,
    cell: str,
    *,
    streams: WellStreams | None = None,
    t_mon: int = T_MON_FROZEN,
    arms: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Generate one planning well and run its arms. ``streams`` overrides the planning
    streams in tests only (e.g. fixture entropy)."""
    st = streams if streams is not None else planning_streams(well_seed_id)
    cfg = GenerationConfig(t_mon=t_mon)
    t0 = time.process_time()
    r = generate_well(st, cell, cfg)
    f3 = None
    if r.status == "valid" and r.event is not None and "F3" in r.event.causes:
        verdicts, _ = verify_f3([f3_event_state(r)], export_document([])["nominal"])
        f3 = bool(verdicts.get((r.cell, r.well_seed_id), False))
        r = apply_f3_verification(r, f3)
    rec: dict[str, Any] = {
        "cell": cell,
        "well_seed_id": int(well_seed_id),
        "stream_label": st.label,
        "status": r.status,
        "rejections": len(r.rejections),
        "f3_verdict": f3,
        "t_mon": t_mon,
        "t_truth": cfg.t_truth,
    }
    gen_cpu = time.process_time() - t0
    if r.status != "valid":
        rec["cpu_s"] = {"generation": gen_cpu}
        return rec
    last = r.measurements[-1].day if r.measurements else 0
    rec["event_day"] = None if r.event is None else int(r.event.day)
    rec["causes"] = [] if r.event is None else list(r.event.causes)
    rec["n_days"] = last
    rec["w_ref"] = [_num(v) for v in r.truth["w_ref"][: last + 2]]
    prior = arm_prior(BASE_PRIOR_ARM)
    cpu: dict[str, float] = {"generation": gen_cpu}
    rec["arms"] = {}
    for arm in arms if arms is not None else CELL_ARMS[cell]:
        t1 = time.process_time()
        opt: Option | None = None if arm == "BASE" else ("D1" if arm == "D1" else "D2")
        out = run_phase_d(r.measurements, prior, option=opt, particles=True)
        rec["arms"][arm] = arm_primitives(out)
        cpu[arm] = time.process_time() - t1
    rec["cpu_s"] = cpu
    return rec
