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
import os
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from .candidates import CANDIDATES
from .freeze import T_MON_FROZEN
from .harness import ARM_NAMES, NOMINAL_SITE, arm_prior, run_engines
from .oracle import oracle_site
from .scoring import forecast_summary
from .streams import KEY_ENV_VAR, WellStreams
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
    "f3_event_state",
    "realisation_fingerprint",
    "RegenerationMismatch",
]

ROOT = Path(__file__).resolve().parents[3]
F3_EVENT_VERIFIER = ROOT / "scripts" / "phasec" / "verify_f3_event.py"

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
    """The frozen engines and the advisor on one arm (measurements only, except A-orc).

    An arm "BASE+CAND-k" runs BASE with the opt-in PC-G4 candidate layer CAND-k.
    """
    base, _, cand = arm.partition("+")
    candidate = CANDIDATES[cand] if cand else None
    if base == "A-orc":
        assert r.params is not None
        site = oracle_site(r.params, cfg)
    else:
        site = NOMINAL_SITE
    out = run_engines(
        r.measurements,
        arm_prior(base),
        site,
        instrument=True,
        bearing_status=True,
        candidate=candidate,
    )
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


class RegenerationMismatch(RuntimeError):
    """A well regenerated for the engine stage differs from the first-pass realisation."""


def realisation_fingerprint(r: WellRealisation) -> str:
    """SHA-256 binding a realisation: its summary, every truth series and every measurement.
    Computed in the first pass and again after regeneration, before any engine runs."""
    h = hashlib.sha256()
    h.update(json.dumps(r.summary(), sort_keys=True, default=json_default).encode())
    for k in sorted(r.truth):
        h.update(k.encode())
        h.update(np.ascontiguousarray(r.truth[k], dtype=np.float64).tobytes())
    h.update(measurement_digest(r).encode())
    return h.hexdigest()


F3_STATE_SCHEMA = "pumpguard.phasec.f3_event_state/1"


def f3_event_state(r: WellRealisation) -> dict[str, Any]:
    """The archived event state of a provisional F3 well, as the key-free verifier reads
    it: physical parameters, event day, degradation state on that day and T_mon. Holds no
    entropy and nothing derived from it beyond the realisation itself."""
    assert r.event is not None
    assert "F3" in r.event.causes
    assert r.params is not None
    d = r.event.day
    return {
        "well": f"{r.cell}/{r.well_seed_id}",
        "cell": r.cell,
        "well_seed_id": r.well_seed_id,
        "event_day": d,
        "provisional_causes": list(r.event.causes),
        "params": {k: _num(v) for k, v in asdict(r.params).items()},
        "state": {"w": _num(r.truth["w"][d]), "kappa": _num(r.truth["kappa"][d])},
        "t_mon": r.config.t_mon,
    }


def canonical_sha256(rec: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(rec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def evaluate_well(
    streams: WellStreams,
    cell: str,
    arms: Sequence[str] = PC_G3_ARMS,
    *,
    t_mon: int = T_MON_FROZEN,
    f3_confirmed: bool | None = None,
    expected_fingerprint: str | None = None,
    gen_cfg: GenerationConfig | None = None,
) -> dict[str, Any]:
    """Generate one well, apply the F3 verdict, run every arm, return its archive record.

    ``f3_confirmed`` is the independent verifier's verdict for a well whose event includes
    F3 (None = no verdict); an unconfirmed F3 is outcome N and no arm is run.
    ``expected_fingerprint`` is the first-pass :func:`realisation_fingerprint`; a
    regenerated well that differs raises :class:`RegenerationMismatch` before any engine
    runs. ``gen_cfg`` replaces the registered configuration in tests only (the registered
    runner refuses it).
    """
    cfg = gen_cfg if gen_cfg is not None else GenerationConfig(t_mon=t_mon)
    r = generate_well(streams, cell, cfg)
    fp = realisation_fingerprint(r)
    if expected_fingerprint is not None and fp != expected_fingerprint:
        raise RegenerationMismatch(f"{cell}/{streams.well_seed_id}: regenerated well differs")
    has_f3 = r.event is not None and "F3" in r.event.causes
    if has_f3:
        r = apply_f3_verification(r, bool(f3_confirmed))
    rec: dict[str, Any] = r.summary()
    rec["stream_label"] = r.stream_label
    rec["hydraulic_family"] = CELLS[cell].hydraulic
    rec["mechanical_family"] = CELLS[cell].mechanical
    rec["realisation_sha256"] = fp
    rec["f3_verdict"] = bool(f3_confirmed) if has_f3 else None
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


def generate_only(
    streams: WellStreams,
    cell: str,
    t_mon: int = T_MON_FROZEN,
    gen_cfg: GenerationConfig | None = None,
) -> WellRealisation:
    cfg = gen_cfg if gen_cfg is not None else GenerationConfig(t_mon=t_mon)
    return generate_well(streams, cell, cfg)


#: The only verdict that confirms an F3; every other verdict, and any absent, duplicated,
#: malformed or mismatched entry, is outcome N.
F3_CONFIRMED = "confirmed"


def verify_f3(
    states: list[dict[str, Any]],
    nominal: dict[str, float],
    runner: Callable[..., Any] = subprocess.run,
) -> tuple[dict[tuple[str, int], bool], dict[str, Any]]:
    """Key-free independent verification of provisional F3 events (registration 3.4/3.5).

    ``states`` are :func:`f3_event_state` records. They go to
    ``scripts/phasec/verify_f3_event.py`` (run with ``python -I``, no package import, no
    key). A well is confirmed only by exactly one well-specific verdict ``confirmed``
    whose echoed input hash equals the hash of the state sent. Returns (cell, seed ID) ->
    confirmed, and the evidence (inputs, raw verifier output, per-well decision)."""
    sent = {(s["cell"], s["well_seed_id"]): s for s in states}
    if len(sent) != len(states):
        raise ValueError("duplicate F3 state records")
    evidence: dict[str, Any] = {
        "verifier": "scripts/phasec/verify_f3_event.py (no pumpguard import, no key)",
        "inputs": {"schema": F3_STATE_SCHEMA, "nominal": nominal, "wells": states},
        "input_sha256": {f"{c}/{s}": canonical_sha256(v) for (c, s), v in sent.items()},
    }
    if not states:
        evidence.update(raw_output=None, decisions={})
        return {}, evidence
    raw: Any = None
    with tempfile.TemporaryDirectory() as d:
        inp = Path(d) / "states.json"
        inp.write_text(json.dumps(evidence["inputs"], sort_keys=True), encoding="utf-8")
        out = Path(d) / "verdicts.json"
        # the verifier never needs the key: its environment omits the key variable
        env = {k: v for k, v in os.environ.items() if k != KEY_ENV_VAR}
        proc = runner(
            [sys.executable, "-I", str(F3_EVENT_VERIFIER), str(inp), "--out", str(out)],
            capture_output=True,
            text=True,
            env=env,
        )
        evidence["returncode"] = getattr(proc, "returncode", None)
        try:
            raw = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        except ValueError:
            raw = None
    evidence["raw_output"] = raw
    entries = raw.get("verdicts") if isinstance(raw, dict) else None
    by_well: dict[str, list[Any]] = {}
    for e in entries if isinstance(entries, list) else []:
        if isinstance(e, dict) and isinstance(e.get("well"), str):
            by_well.setdefault(e["well"], []).append(e)
    verdicts: dict[tuple[str, int], bool] = {}
    decisions: dict[str, str] = {}
    for c, s in sent:
        tag = f"{c}/{s}"
        es = by_well.get(tag, [])
        if evidence["returncode"] != 0 or raw is None:
            why = "verifier failed or wrote no output"
        elif len(es) != 1:
            why = "no verdict" if not es else "duplicated verdict"
        elif es[0].get("input_sha256") != evidence["input_sha256"][tag]:
            why = "verdict bound to a different input"
        elif es[0].get("verdict") != F3_CONFIRMED:
            why = f"verdict {es[0].get('verdict')!r}"
        else:
            why = F3_CONFIRMED
        verdicts[(c, s)] = why == F3_CONFIRMED
        decisions[tag] = why if why == F3_CONFIRMED else f"N ({why})"
    evidence["decisions"] = decisions
    return verdicts, evidence


def json_default(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o).__name__)


# ------------------------------------------------------------------ batch runner


GenJob = tuple[Any, ...]


def _gen_job(job: GenJob) -> tuple[str, int, str, dict[str, Any] | None]:
    streams, cell, t_mon, gen_cfg = job
    r = generate_only(streams, cell, t_mon, gen_cfg)
    has_f3 = r.event is not None and "F3" in r.event.causes
    state = f3_event_state(r) if has_f3 else None
    return cell, streams.well_seed_id, realisation_fingerprint(r), state


def _eval_job(job: tuple[Any, ...]) -> dict[str, Any]:
    streams, cell, arms, t_mon, verdict, fp, gen_cfg = job
    return evaluate_well(
        streams,
        cell,
        arms,
        t_mon=t_mon,
        f3_confirmed=verdict,
        expected_fingerprint=fp,
        gen_cfg=gen_cfg,
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(
        json.dumps(obj, indent=1, sort_keys=True, default=json_default) + "\n", encoding="utf-8"
    )


def run_batch(
    plan: dict[str, list[int]],
    streams_for: Callable[[int], WellStreams],
    out_dir: Path,
    *,
    arms: Sequence[str] = PC_G3_ARMS,
    t_mon: int = T_MON_FROZEN,
    workers: int = 4,
    log: Callable[[str], None] = print,
    gen_cfg: GenerationConfig | None = None,
    verifier_runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Generate every well, verify F3 independently, run every arm, write the archive.

    First pass: generate every well, record its :func:`realisation_fingerprint` and, for a
    provisional F3, its event state; write ``first_pass.json`` and verify F3 (key-free) into
    ``f3_verification.json`` **before** any engine runs. Second pass: regenerate each well,
    check its fingerprint against the first pass, apply the verdict (unconfirmed F3 = N),
    run the arms; write ``wells_<cell>.jsonl.gz`` per cell as soon as it is complete, so an
    interruption leaves the finished cells on disk. Nothing written here contains key
    material: streams never serialise their entropy.
    """
    import time
    from multiprocessing import Pool

    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(streams_for(s), c, t_mon, gen_cfg) for c, seeds in plan.items() for s in seeds]
    t0 = time.time()
    pool = Pool(workers) if workers > 1 else None
    pmap = pool.map if pool is not None else (lambda f, it, chunksize=1: list(map(f, it)))
    try:
        gen = pmap(_gen_job, jobs, chunksize=4)
        t_gen = time.time() - t0
        fps = {(c, s): fp for c, s, fp, _ in gen}
        states = [st for *_, st in gen if st is not None]
        _write_json(
            out_dir / "first_pass.json",
            {
                "wells": [[c, s, fp] for (c, s), fp in fps.items()],
                "f3_event_states": states,
            },
        )
        nom = export_document([])["nominal"]
        verdicts, evidence = verify_f3(states, nom, verifier_runner)
        _write_json(out_dir / "f3_verification.json", evidence)
        log(f"generation {t_gen:.1f} s; F3 wells {len(states)}, confirmed {sum(verdicts.values())}")
        t1 = time.time()
        n_done = 0
        for c, seeds in plan.items():
            ejobs = [
                (streams_for(s), c, tuple(arms), t_mon, verdicts.get((c, s)), fps[(c, s)], gen_cfg)
                for s in seeds
            ]
            recs = pmap(_eval_job, ejobs, chunksize=1)
            tmp = out_dir / f"wells_{c}.jsonl.gz.partial"
            with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                for rec in recs:
                    fh.write(json.dumps(rec, sort_keys=True, default=json_default) + "\n")
            tmp.replace(out_dir / f"wells_{c}.jsonl.gz")
            n_done += len(recs)
        t_eval = time.time() - t1
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    log(f"engines {t_eval:.1f} s for {n_done} wells x {len(arms)} arms")
    return {
        "seconds_generation": t_gen,
        "seconds_engines": t_eval,
        "f3_wells": len(states),
        "f3_confirmed": sum(verdicts.values()),
    }


def load_archive(out_dir: Path, cells: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    out = {}
    for c in cells:
        with gzip.open(out_dir / f"wells_{c}.jsonl.gz", "rt", encoding="utf-8") as fh:
            out[c] = [json.loads(line) for line in fh]
    return out
