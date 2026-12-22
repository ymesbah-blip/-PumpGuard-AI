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
from dataclasses import replace
from typing import Any

import numpy as np

from ..phasec.evaluation import f3_event_state, verify_f3
from ..phasec.freeze import T_MON_FROZEN
from ..phasec.harness import arm_prior
from ..phasec.model import AsInstalledCurve
from ..phasec.scoring import interval_from_particles
from ..phasec.streams import WellStreams, development_streams
from ..phasec.truthgen import (
    CELLS,
    GenerationConfig,
    NoOperatingPoint,
    WellRealisation,
    _measure,
    apply_f3_verification,
    export_document,
    generate_well,
    solve_uniform,
    well_on_day,
)
from ..twin.plant import Measurement, vibration_calibration
from ..units import BAR_PA, m3s_to_bpd
from .d2a import d4_speed_factor
from .harness import Option, run_phase_d
from .streams import planning_streams

__all__ = [
    "BASE_PRIOR_ARM",
    "CELL_ARMS",
    "D1_CELLS",
    "D2A_DEV_CELLS",
    "D2A_DEV_IDS",
    "D2_CELLS",
    "arm_primitives",
    "d2a_dev_record",
    "generate_d4_well",
    "planning_record",
    "arm_primitives_days",
    "remeasure",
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


# ---------------------------------------------------------------- D2-a development wells
#: Owner approval 2026-12-22 18:37Z: one development-only run, IDs 200-399 in P2 and R0.
D2A_DEV_CELLS = ("P2", "R0")
D2A_DEV_IDS = (200, 399)


def remeasure(
    r: WellRealisation, streams: WellStreams, day: int, speed_rpm: float
) -> Measurement | None:
    """Day ``day``'s reading of generated D-H1 well ``r`` re-taken at drive speed
    ``speed_rpm``: same truth state (wear, bearing, well), same sensor and vibration draws
    (Phase C primitives, nothing edited). Returns None when the stepped operating point
    vanishes or would trigger F2/F4 (the caller keeps the reference-speed reading). At the
    generator's own speed it reproduces the original reading exactly (tested)."""
    cfg = r.config
    spec = CELLS[r.cell]
    if spec.hydraulic != "D-H1" or r.params is None:
        raise ValueError("D4 re-measurement is defined for valid D-H1 wells only")
    p = r.params
    curve = AsInstalledCurve(p.a_h, p.a_q, p.e_p)
    well = well_on_day(p, day, cfg)
    w = float(r.truth["w"][day])
    op = solve_uniform(curve, 1.0 - w, well, speed_rpm)
    if isinstance(op, NoOperatingPoint):
        return None
    if float(well.intake_pa(op.q)) / BAR_PA < cfg.low_intake_bar or m3s_to_bpd(op.q) < cfg.q_ul_bpd:
        return None
    if streams.well_seed_id != r.well_seed_id or streams.label != r.stream_label:
        raise ValueError("streams do not belong to this well")
    z_sens = streams.generator("sensor").standard_normal((cfg.t_truth, 3))
    z_vib = streams.generator("vibration").standard_normal(cfg.t_truth)
    cal = vibration_calibration(cfg.speed_rpm, 7)
    b = float(r.truth["b"][day])
    return _measure(day, op, well, b, cal, float(cal.severity[-1]), z_sens, z_vib)


def generate_d4_well(
    streams: WellStreams, cell: str, cfg: GenerationConfig
) -> tuple[WellRealisation, list[float], dict[str, Any]]:
    """P-1 (owner 2026-12-22): a Phase C well whose commissioning days 2-29 follow the D4
    schedule (:func:`.d2a.d4_speed_factor`, 9/10/9 interleaved). The well is generated by
    the frozen generator at its constant speed; each measured day of 2-29 is then re-taken
    at its commanded speed with :func:`remeasure` (truth, events and every other day are
    unchanged; D-H1 wear and D-M1 bearing growth do not depend on speed). A day whose
    stepped operating point vanishes or would trigger F2/F4 keeps its reference-speed
    reading and speed (counted). Returns the well with the new measurements, the commanded
    speed per measured day and diagnostics. Truth rows (flow, head, ...) stay those of the
    reference speed; scoring uses w_ref and event days only."""
    r = generate_well(streams, cell, cfg)
    if r.status != "valid":
        return r, [], {"stepped": 0, "kept_reference": []}
    n_ref = float(cfg.speed_rpm)
    ms = list(r.measurements)
    speeds = [n_ref] * len(ms)
    kept: list[int] = []
    stepped = 0
    for i, m in enumerate(ms):
        f = d4_speed_factor(m.day)
        if f == 1.0:
            continue
        new = remeasure(r, streams, m.day, n_ref * f)
        if new is None:
            kept.append(m.day)
            continue
        ms[i], speeds[i] = new, n_ref * f
        stepped += 1
    return replace(r, measurements=tuple(ms)), speeds, {"stepped": stepped, "kept_reference": kept}


def d2a_dev_record(
    well_seed_id: int,
    cell: str,
    *,
    streams: WellStreams | None = None,
    t_mon: int = T_MON_FROZEN,
) -> dict[str, Any]:
    """One D2-a development well (P2 or R0, IDs 200-399): D4 commissioning (P-1), then BASE
    and D2A on identical readings and commanded speeds (P-2(a) preprocessing in both).
    ``streams`` overrides the development streams in tests only."""
    if cell not in D2A_DEV_CELLS:
        raise ValueError("D2-a development wells are P2 and R0 only")
    if streams is None:
        lo, hi = D2A_DEV_IDS
        if not lo <= int(well_seed_id) <= hi:
            raise ValueError("D2-a development wells use IDs 200-399 only")
        streams = development_streams(well_seed_id)
    cfg = GenerationConfig(t_mon=t_mon)
    t0 = time.process_time()
    r, speeds, d4 = generate_d4_well(streams, cell, cfg)
    rec: dict[str, Any] = {
        "cell": cell,
        "well_seed_id": int(well_seed_id),
        "stream_label": streams.label,
        "status": r.status,
        "rejections": len(r.rejections),
        "t_mon": t_mon,
        "t_truth": cfg.t_truth,
        "d4": d4,
    }
    if r.status == "valid" and r.event is not None and "F3" in r.event.causes:
        verdicts, _ = verify_f3([f3_event_state(r)], export_document([])["nominal"])
        f3 = bool(verdicts.get((r.cell, r.well_seed_id), False))
        r = apply_f3_verification(r, f3)
        rec["f3_verdict"] = f3
        rec["status"] = r.status
    cpu: dict[str, float] = {"generation": time.process_time() - t0}
    if r.status != "valid":
        rec["cpu_s"] = cpu
        return rec
    last = r.measurements[-1].day if r.measurements else 0
    rec["event_day"] = None if r.event is None else int(r.event.day)
    rec["causes"] = [] if r.event is None else list(r.event.causes)
    rec["n_days"] = last
    rec["w_ref"] = [_num(v) for v in r.truth["w_ref"][: last + 2]]
    rec["speeds"] = speeds
    prior = arm_prior(BASE_PRIOR_ARM)
    rec["arms"] = {}
    arm_opts: tuple[tuple[str, Option | None], ...] = (("BASE", None), ("D2A", "D2A"))
    for arm, opt in arm_opts:
        t1 = time.process_time()
        out = run_phase_d(r.measurements, prior, option=opt, speeds=speeds)
        prim = arm_primitives_days(out)
        if opt is not None:
            pdx = out["phase_d"]
            prim["failure"] = pdx["failure"]
            prim["d2a_days"] = pdx["days"]
        rec["arms"][arm] = prim
        cpu[arm] = time.process_time() - t1
    rec["cpu_s"] = cpu
    return rec


def arm_primitives_days(out: dict[str, Any]) -> dict[str, Any]:
    """Per-day primitives of one arm (D2 scoring needs no advisor intervals)."""
    days = out["days"]
    return {
        "wear": [x["phde_wear"] for x in days],
        "sd": [x["phde_wear_sd"] for x in days],
        "alert": [bool(x["alert_phde"]) for x in days],
        "flag": [bool(x["flag_phde"]) for x in days],
        "credible": list(out["credible"]),
    }
