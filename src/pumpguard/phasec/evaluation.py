"""Phase C evaluation pipeline: generation, F3 verification, engine arms and the archive.

Registration sections 5, 6, 7.4 and 12. One function runs one well end to end; the batch
runner adds the independent F3 verification (an unconfirmed F3 becomes outcome N
**before** any scoring) and writes the archive.

Truth-side module: it imports the generator and the oracle. The engines, the advisor, the
exporters and :mod:`.harness` never import it (isolation test). Engine inputs are the
measurements only, except the labelled A-orc arm, whose site comes from
:func:`.oracle.oracle_site`.

Evaluation seed IDs need the owner's key and a separate execution approval; this module
only accepts streams it is given. The development dry run uses development streams.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from .freeze import T_MON_FROZEN
from .harness import ARM_NAMES, NOMINAL_SITE, arm_prior, run_engines
from .oracle import oracle_site
from .scoring import forecast_summary
from .streams import WellStreams
from .truthgen import (
    CELLS,
    GenerationConfig,
    WellRealisation,
    apply_f3_verification,
    export_document,
    generate_well,
)

__all__ = [
    "ARCHIVE_TRUTH_FIELDS",
    "PC_G3_ARMS",
    "PC_G3_SEED_IDS",
    "dev_seed_plan",
    "evaluate_well",
    "measurement_digest",
    "pc_g3_seed_plan",
    "load_archive",
    "run_batch",
    "verify_f3",
]

ROOT = Path(__file__).resolve().parents[3]
F3_VERIFIER = ROOT / "scripts" / "phasec" / "verify_truthgen.py"

#: Registration 6.1 (cell table order) -> inclusive seed-ID ranges.
PC_G3_SEED_IDS: dict[str, tuple[tuple[int, int], ...]] = {
    "R0": ((30000, 30099),),
    "P2": ((30100, 30199),),
    "W2": ((30200, 30299),),
    "F2": ((30300, 30399),),
    "N2": ((30400, 30499), (31200, 31299)),
    "H3": ((30500, 30599),),
    "B2": ((30600, 30699),),
    "P1": ((30700, 30749),),
    "P3": ((30750, 30799),),
    "W1": ((30800, 30849),),
    "W3": ((30850, 30899),),
    "F1": ((30900, 30949),),
    "F3": ((30950, 30999),),
    "H2": ((31000, 31049),),
    "B3": ((31050, 31099),),
    "C2": ((31100, 31149),),
    "N0": ((31150, 31199),),
}
PC_G3_ARMS = ARM_NAMES  # A-def, A-match, A-0.5, A-2, A-orc
#: Truth series archived per day (days 0 .. last measured day + 1).
ARCHIVE_TRUTH_FIELDS = ("w", "w_ref", "d_tot", "delta_op", "b", "q_bpd", "intake_bar")


def pc_g3_seed_plan() -> dict[str, list[int]]:
    plan = {c: [s for lo, hi in r for s in range(lo, hi + 1)] for c, r in PC_G3_SEED_IDS.items()}
    if sum(len(v) for v in plan.values()) != 1300 or list(plan) != list(CELLS):
        raise RuntimeError("PC-G3 seed plan does not match registration 6.1")  # pragma: no cover
    return plan


def dev_seed_plan(per_cell: int, offset: int = 0) -> dict[str, list[int]]:
    """Development dry-run plan: the same cells, development seed IDs offset..offset+n-1."""
    if per_cell < 1 or offset < 0 or offset + per_cell > 1000:
        raise ValueError("development seed IDs 0-999 only")
    return {c: list(range(offset, offset + per_cell)) for c in CELLS}


def measurement_digest(r: WellRealisation) -> str:
    h = hashlib.sha256()
    for m in r.measurements:
        h.update(json.dumps(asdict(m), sort_keys=True).encode())
        h.update(b"\n")
    return h.hexdigest()


def measurement_digests_by_day(r: WellRealisation) -> list[list[Any]]:
    """[day, sha256 of that day's measurement record] (registration 12, per-day hash)."""
    return [
        [m.day, hashlib.sha256(json.dumps(asdict(m), sort_keys=True).encode()).hexdigest()]
        for m in r.measurements
    ]


IDENTITY_TOL = 1e-12


def identity_flags(r: WellRealisation, last: int) -> list[bool | None]:
    """Per truth day: does d_tot = w + delta_op - w * delta_op hold (|residual| <= 1e-12)?
    Defined for the uniform-wear families D-H1 and D-H3 only (registration 2); None
    otherwise."""
    if CELLS[r.cell].hydraulic not in ("D-H1", "D-H3"):
        return [None] * (last + 1)
    w, dop, dt = (np.asarray(r.truth[k][: last + 1], float) for k in ("w", "delta_op", "d_tot"))
    return [bool(x) for x in np.abs(dt - (w + dop - w * dop)) <= IDENTITY_TOL]


def _num(x: Any) -> float | None:
    if x is None:
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def _compact_days(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    keys = list(rows[0]) if rows else []
    return {k: [r[k] for r in rows] for k in keys}


def _particle_histogram(days: Sequence[int], modes: Sequence[int]) -> list[list[int]]:
    """Sorted [day, mode, count]; day = horizon + 1 means no event within the horizon.
    The survival function S(t) = #{T_i > t}/n follows exactly."""
    c = Counter(zip((int(d) for d in days), (int(m) for m in modes), strict=True))
    return [[d, m, k] for (d, m), k in sorted(c.items())]


def run_arm(r: WellRealisation, arm: str, cfg: GenerationConfig) -> dict[str, Any]:
    """The frozen engines and the advisor on one arm (measurements only, except A-orc)."""
    if arm == "A-orc":
        assert r.params is not None
        site = oracle_site(r.params, cfg)
    else:
        site = NOMINAL_SITE
    out = run_engines(r.measurements, arm_prior(arm), site, instrument=True, bearing_status=True)
    instr = {(b["day"], b["engine"]): b for b in out["instrumentation"]}
    ass = []
    for a in out["assessments"]:
        rec = dict(a)
        b = instr.get((a["day"], a["engine"]))
        if b is not None:
            rec["particles"] = _particle_histogram(b["particle_fail_days"], b["particle_modes"])
            rec["belief"] = b["belief"]
            rec["growth_source"] = b["growth_source"]
            rec["growth_clipped_derived"] = b["growth_clipped_derived"]
            rec["forecast"] = forecast_summary(rec["particles"])
        ass.append(rec)
    return {
        "days": _compact_days(out["days"]),
        "assessments": ass,
        "bearing_status": out["bearing_status"],
    }


def evaluate_well(
    streams: WellStreams,
    cell: str,
    arms: Sequence[str] = PC_G3_ARMS,
    *,
    t_mon: int = T_MON_FROZEN,
    f3_confirmed: bool | None = None,
) -> dict[str, Any]:
    """Generate one well, apply the F3 verdict, run every arm, return its archive record.

    ``f3_confirmed`` is the independent verifier's verdict for a well whose event includes
    F3 (None = no verdict); an unconfirmed F3 is outcome N and no arm is run.
    """
    cfg = GenerationConfig(t_mon=t_mon)
    r = generate_well(streams, cell, cfg)
    has_f3 = r.event is not None and "F3" in r.event.causes
    if has_f3:
        r = apply_f3_verification(r, f3_confirmed)
    rec: dict[str, Any] = r.summary()
    rec["stream_label"] = r.stream_label
    rec["f3_verdict"] = f3_confirmed if has_f3 else None
    rec["true_onset_day"] = None if r.params is None else r.params.onset_day
    rec["true_growth"] = None if r.params is None else r.params.growth
    if r.status != "valid":
        rec["arms"] = {}
        return rec
    last = (r.measurements[-1].day if r.measurements else 0) + 1
    rec["truth_days"] = {k: [_num(v) for v in r.truth[k][: last + 1]] for k in ARCHIVE_TRUTH_FIELDS}
    rec["truth_days"]["identity_flag"] = identity_flags(r, last)
    rec["measurement_sha256"] = measurement_digest(r)
    rec["measurement_sha256_by_day"] = measurement_digests_by_day(r)
    rec["arms"] = {arm: run_arm(r, arm, cfg) for arm in arms}
    return rec


def generate_only(streams: WellStreams, cell: str, t_mon: int = T_MON_FROZEN) -> WellRealisation:
    return generate_well(streams, cell, GenerationConfig(t_mon=t_mon))


def verify_f3(
    wells: list[WellRealisation], runner: Callable[..., Any] = subprocess.run
) -> dict[tuple[str, int], bool]:
    """Independent 50-digit verification (scripts/phasec/verify_truthgen.py, no pumpguard
    import) of every well with an F3 event. Returns (cell, seed ID) -> confirmed. A verifier
    failure on a well, or no verdict, counts as not confirmed (outcome N)."""
    if not wells:
        return {}
    with tempfile.TemporaryDirectory() as d:
        exp = Path(d) / "f3.json.gz"
        with gzip.open(exp, "wt", encoding="utf-8") as fh:
            json.dump(export_document(wells), fh)
        out = Path(d) / "v.json"
        runner(
            [sys.executable, "-I", str(F3_VERIFIER), str(exp), "--out", str(out)],
            capture_output=True,
            text=True,
        )
        summ = json.loads(out.read_text()) if out.exists() else None
    if summ is None:
        return {(r.cell, r.well_seed_id): False for r in wells}
    bad = set(summ["f3_unconfirmed_to_be_classed_N"])
    clean = summ["failures"] == 0  # any verifier disagreement: no F3 is confirmed
    return {
        (r.cell, r.well_seed_id): clean and f"{r.cell}/{r.well_seed_id}" not in bad for r in wells
    }


def json_default(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o).__name__)


# ------------------------------------------------------------------ batch runner


def _gen_job(job: tuple[WellStreams, str, int]) -> tuple[str, int, WellRealisation | None]:
    streams, cell, t_mon = job
    r = generate_only(streams, cell, t_mon)
    has_f3 = r.event is not None and "F3" in r.event.causes
    return cell, streams.well_seed_id, r if has_f3 else None


def _eval_job(job: tuple[WellStreams, str, tuple[str, ...], int, bool | None]) -> dict[str, Any]:
    streams, cell, arms, t_mon, verdict = job
    return evaluate_well(streams, cell, arms, t_mon=t_mon, f3_confirmed=verdict)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_batch(
    plan: dict[str, list[int]],
    streams_for: Callable[[int], WellStreams],
    out_dir: Path,
    *,
    arms: Sequence[str] = PC_G3_ARMS,
    t_mon: int = T_MON_FROZEN,
    workers: int = 4,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Generate every well, verify F3 independently, run every arm, write the archive.

    Archive: ``wells_<cell>.jsonl.gz`` (one record per generated well, in seed order) and
    ``f3_verification.json``. Returns the timing and the F3 verdicts. The caller writes the
    manifest. Nothing written here contains key material: streams never serialise their
    entropy, and records hold seed IDs and stream labels only.
    """
    import time
    from multiprocessing import Pool

    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(streams_for(s), c, t_mon) for c, seeds in plan.items() for s in seeds]
    t0 = time.time()
    pool = Pool(workers) if workers > 1 else None
    pmap = pool.map if pool is not None else (lambda f, it, chunksize=1: list(map(f, it)))
    try:
        gen = pmap(_gen_job, jobs, chunksize=4)
        t_gen = time.time() - t0
        f3_wells = [r for _, _, r in gen if r is not None]
        verdicts = verify_f3(f3_wells)
        log(
            f"generation {t_gen:.1f} s; F3 wells {len(f3_wells)}, confirmed "
            f"{sum(verdicts.values())}"
        )
        ejobs = [
            (streams_for(s), c, tuple(arms), t_mon, verdicts.get((c, s)))
            for c, seeds in plan.items()
            for s in seeds
        ]
        t1 = time.time()
        recs = pmap(_eval_job, ejobs, chunksize=1)
        t_eval = time.time() - t1
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    by_cell: dict[str, list[dict[str, Any]]] = {c: [] for c in plan}
    for rec in recs:
        by_cell[rec["cell"]].append(rec)
    for c, rs in by_cell.items():
        with gzip.open(out_dir / f"wells_{c}.jsonl.gz", "wt", encoding="utf-8") as fh:
            for rec in rs:
                fh.write(json.dumps(rec, sort_keys=True, default=json_default) + "\n")
    (out_dir / "f3_verification.json").write_text(
        json.dumps(
            {
                "f3_wells": [f"{c}/{s}" for (c, s) in verdicts],
                "confirmed": [f"{c}/{s}" for (c, s), v in verdicts.items() if v],
                "verifier": "scripts/phasec/verify_truthgen.py (no pumpguard import)",
            },
            indent=1,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    log(f"engines {t_eval:.1f} s for {len(recs)} wells x {len(arms)} arms")
    return {
        "seconds_generation": t_gen,
        "seconds_engines": t_eval,
        "f3_wells": len(f3_wells),
        "f3_confirmed": sum(verdicts.values()),
    }


def load_archive(out_dir: Path, cells: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    out = {}
    for c in cells:
        with gzip.open(out_dir / f"wells_{c}.jsonl.gz", "rt", encoding="utf-8") as fh:
            out[c] = [json.loads(line) for line in fh]
    return out
