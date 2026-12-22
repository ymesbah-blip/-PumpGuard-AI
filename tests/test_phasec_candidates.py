"""v0.6 Phase C, PC-G4 candidate layer (registration section 10). Development seeds only.

* with no candidate, and with a candidate whose options are all off, the harness output is
  the frozen PC-G3 baseline (outputs stored from the frozen commit 289182f; byte-identical
  in the PC-G3 environment, rel 1e-9 elsewhere), and the two are byte-identical to each
  other everywhere;
* the candidate layer's unclipped hydraulic level reproduces the engine's own level
  wherever the engine does not clip;
* candidates change only PHDE-derived fields: the Kalman benchmark is untouched;
* the candidate module cannot reach synthetic truth (import graph, signature).
"""

from __future__ import annotations

import ast
import gzip
import hashlib
import inspect
import json
import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pumpguard.phasec import candidates as cand_mod
from pumpguard.phasec.candidates import CANDIDATES, CandidateConfig, CandidateLayer
from pumpguard.phasec.controls import import_violations, truth_randomisation_identity
from pumpguard.phasec.harness import (
    NOMINAL_SITE,
    arm_prior,
    canonical_bytes,
    production_table,
    run_engines,
    vibration_calibration,
)
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import WellRealisation, generate_well
from pumpguard.twin.phde import PhdeConfig, PhdeEngine
from pumpguard.twin.plant import FleetPrior

#: run_engines(A-def) on development wells, measured to day 400, at frozen commit 289182f,
#: computed in the PC-G3 execution environment. In that environment the hashes below match
#: exactly. Other CPUs can differ in the last floating-point bits (numpy SIMD dispatch), so
#: portable tests compare with the stored frozen outputs at a tight relative tolerance.
FROZEN_SHA = {
    (101, "P2"): "0cd6cf22526b4f19ad7a88a1ecb3a1c889b8d3ec4bf6f49eb598424f6e1a3709",
    (102, "B2"): "6925ab96a8abfbdae5e5a2e7001f78e19a25407257bdacb1dbf1d6932830cc61",
    (105, "B2"): "a1568a952b4f50ff7fe135a9090f724a8bdf2333d9e3060fb592caa53975ee50",
}
FIXTURE = Path(__file__).resolve().parent / "data" / "phasec_pc_g4_frozen_baseline.json.gz"


@pytest.fixture(scope="module")
def wells() -> dict[tuple[int, str], WellRealisation]:
    return {
        k: generate_well(development_streams(k[0]), k[1], measure_until=400) for k in FROZEN_SHA
    }


def _sha(out: dict) -> str:
    return hashlib.sha256(canonical_bytes(out)).hexdigest()


def _close(a: Any, b: Any, path: str = "") -> list[str]:
    """Paths where a and b differ: exact for non-floats, rel 1e-9 (abs 1e-12) for floats."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return [path + " keys"]
        return [d for k in a for d in _close(a[k], b[k], f"{path}/{k}")]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [path + " length"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in _close(x, y, f"{path}[{i}]")
        ]
    if isinstance(a, float) or isinstance(b, float):
        ok = isinstance(a, (int, float)) and isinstance(b, (int, float))
        if ok and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12):
            return []
        return [f"{path}: {a!r} != {b!r}"]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


@pytest.fixture(scope="module")
def frozen() -> dict[str, Any]:
    with gzip.open(FIXTURE, "rt") as f:
        doc = json.load(f)
    assert doc["frozen_commit"].startswith("289182f")
    return doc["outputs"]


@pytest.mark.parametrize("key", [(101, "P2"), (105, "B2")], ids=lambda k: f"{k[1]}-{k[0]}")
@pytest.mark.parametrize("cand", [None, CandidateConfig("X")], ids=["none", "all-off"])
def test_no_candidate_matches_the_frozen_baseline(wells, frozen, key, cand) -> None:
    out = json.loads(
        canonical_bytes(run_engines(wells[key].measurements, arm_prior("A-def"), candidate=cand))
    )
    diffs = _close(out, frozen[f"{key[1]}-{key[0]}"])
    assert diffs == [], diffs[:5]


def test_fixture_is_the_frozen_hash(frozen) -> None:
    """The stored outputs are exactly the frozen-environment outputs."""
    for (seed, cell), digest in FROZEN_SHA.items():
        if f"{cell}-{seed}" in frozen:
            assert _sha(frozen[f"{cell}-{seed}"]) == digest


@pytest.mark.parametrize("key", list(FROZEN_SHA), ids=lambda k: f"{k[1]}-{k[0]}")
def test_candidate_with_every_option_off_is_the_baseline(wells, key) -> None:
    base = run_engines(wells[key].measurements, arm_prior("A-def"))
    out = run_engines(wells[key].measurements, arm_prior("A-def"), candidate=CandidateConfig("X"))
    assert _sha(out) == _sha(base)


def test_candidates_are_at_most_five_and_opt_in() -> None:
    assert sorted(CANDIDATES) == ["CAND-1", "CAND-2", "CAND-3", "CAND-4", "CAND-5"]
    assert inspect.signature(run_engines).parameters["candidate"].default is None
    off = CandidateConfig("X")
    assert off.commissioning_offset is None
    assert off.bearing_acceleration is False


@pytest.mark.parametrize("name", sorted(CANDIDATES))
def test_candidates_leave_the_kalman_benchmark_untouched(wells, name: str) -> None:
    for w in wells.values():
        base = run_engines(w.measurements, arm_prior("A-def"))
        out = run_engines(w.measurements, arm_prior("A-def"), candidate=CANDIDATES[name])
        assert [d["kalman_wear"] for d in out["days"]] == [d["kalman_wear"] for d in base["days"]]
        kb = [a for a in base["assessments"] if a.get("engine") == "kalman"]
        ko = [a for a in out["assessments"] if a.get("engine") == "kalman"]
        assert canonical_bytes(ko) == canonical_bytes(kb)


@pytest.mark.parametrize(
    ("name", "key", "field"),
    [
        ("CAND-2", (101, "P2"), "days"),
        ("CAND-3", (105, "B2"), "assessments"),
        ("CAND-5", (105, "B2"), "assessments"),
    ],
)
def test_candidates_are_active_on_their_target(wells, name: str, key, field: str) -> None:
    """Positive control for the identity tests: each option does change PHDE outputs."""
    w = wells[key]
    base = run_engines(w.measurements, arm_prior("A-def"))
    out = run_engines(w.measurements, arm_prior("A-def"), candidate=CANDIDATES[name])
    assert canonical_bytes(out[field]) != canonical_bytes(base[field])


def test_unclipped_level_reproduces_the_engine_level(wells) -> None:
    """Re-run PHDE day by day; wherever the engine's level is positive, the layer's
    reconstruction equals it exactly, and where the engine clips, it is <= 0."""
    site, prior = NOMINAL_SITE, arm_prior("A-def")
    cal = vibration_calibration(site.speed_rpm, site.n_vanes)
    trip = production_table(site).trip_wear
    ph = PhdeEngine(site, prior, cal, trip_wear=trip, config=PhdeConfig())
    w = wells[(101, "P2")]
    layer = CandidateLayer(CANDIDATES["CAND-2"], prior)
    checked = 0
    for m in w.measurements[:200]:
        a = ph.step(m)
        lvl = a.hydraulic.trend_deficit
        if lvl is None:
            continue
        rec = layer._unclipped_level(ph, m.day)
        assert rec is not None
        if lvl > 0:
            assert rec == lvl
        else:
            assert rec <= 0
        checked += 1
    assert checked > 100


def test_candidate_module_cannot_reach_truth() -> None:
    tree = ast.parse(Path(cand_mod.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
        elif isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
    assert not any("truthgen" in m or "oracle" in m or "controls" in m for m in imported)
    assert set(inspect.signature(CandidateLayer.__init__).parameters) == {"self", "cfg", "prior"}


# ------------------------------------------------------------------ PC-G4 readiness (PR 56 review)

SELECTED = ("CAND-2", "CAND-5")


def test_candidate_module_passes_the_truth_audit() -> None:
    """The registration-11 static audit (truth modules, names and attributes)."""
    assert import_violations(Path(cand_mod.__file__).read_text("utf-8")) == []


@pytest.fixture(scope="module")
def donors() -> dict[str, list[WellRealisation]]:
    """Fixed measurements, re-randomised truth: donors of the same cell, other seeds."""
    return {
        cell: [generate_well(development_streams(s), cell, measure_until=400) for s in seeds]
        for cell, seeds in (("P2", (111, 112)), ("B2", (113, 114)))
    }


@pytest.mark.parametrize("name", SELECTED)
@pytest.mark.parametrize("key", [(101, "P2"), (105, "B2")], ids=lambda k: f"{k[1]}-{k[0]}")
def test_candidate_truth_randomisation_gives_byte_identity(wells, donors, name, key) -> None:
    """H6.1 for each selected candidate: outputs depend on measurements only."""
    res = truth_randomisation_identity(
        lambda r: run_engines(r.measurements, arm_prior("A-def"), candidate=CANDIDATES[name]),
        wells[key],
        donors[key[1]],
    )
    assert res["identical"] is True
    assert len(set(res["sha256"])) == 1


@pytest.mark.parametrize("name", [None, *SELECTED])
@pytest.mark.parametrize("key", [(101, "P2"), (105, "B2")], ids=lambda k: f"{k[1]}-{k[0]}")
def test_candidate_outputs_are_causal(wells, name, key) -> None:
    """Causal prefix: the outputs for days 1..t (and every origin <= t) are identical when
    only the measurements up to t exist, whatever follows. Prefixes span the commissioning
    window (CAND-2 fixes its offset on day 29), the first origin and late detection."""
    meas = wells[key].measurements
    cand = None if name is None else CANDIDATES[name]
    full = run_engines(meas, arm_prior("A-def"), candidate=cand)
    for t in (20, 29, 30, 56, 200, 330):
        part = run_engines(meas[:t], arm_prior("A-def"), candidate=cand)
        assert canonical_bytes(part["days"]) == canonical_bytes(full["days"][:t])
        early = [a for a in full["assessments"] if a["day"] <= t]
        assert canonical_bytes(part["assessments"]) == canonical_bytes(early)


@pytest.mark.parametrize("name", SELECTED)
def test_later_measurements_cannot_change_earlier_candidate_outputs(wells, name) -> None:
    """Perturbing every measurement after mid-record leaves the earlier days unchanged."""
    w = wells[(105, "B2")] if name == "CAND-5" else wells[(101, "P2")]
    meas = list(w.measurements)
    cut = len(meas) // 2
    late = [
        replace(
            m,
            discharge_bar=m.discharge_bar * 0.95,
            vibration=None if m.vibration is None else m.vibration * 3.0,
        )
        if m.day > cut
        else m
        for m in meas
    ]
    a = run_engines(meas, arm_prior("A-def"), candidate=CANDIDATES[name])
    b = run_engines(late, arm_prior("A-def"), candidate=CANDIDATES[name])
    assert canonical_bytes(a["days"][:cut]) == canonical_bytes(b["days"][:cut])
    assert canonical_bytes(a["days"][cut:]) != canonical_bytes(b["days"][cut:])


# ------------------------------------------------------------------ settings and the offset fit


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"calib_start_day": 0}, "calib_start_day"),
        ({"calib_start_day": 29, "calib_end_day": 29}, "calib_start_day"),
        ({"accel_window_days": 2}, "acceleration"),
        ({"accel_min_points": 2}, "acceleration"),
        ({"accel_z": -1.0}, "acceleration"),
        ({"accel_method": "spline"}, "accel_method"),
    ],
)
def test_bad_candidate_settings_are_rejected(kwargs: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        CandidateConfig("X", **kwargs)


def _fitted_offset(name: str, points: list[tuple[float, float]]) -> float | None:
    layer = CandidateLayer(CANDIDATES[name], FleetPrior())
    layer._calib = points
    return layer._fit_offset()


def _calibration(offset: float, rate: float, ripple: float) -> list[tuple[float, float]]:
    """Head deficit over the commissioning days: a line plus an alternating +- ripple."""
    return [(float(d), offset + rate * d + ripple * (-1) ** d) for d in range(2, 30)]


@pytest.mark.parametrize("name", ["CAND-1", "CAND-2"])
def test_offset_fit_recovers_a_clear_offset(name: str) -> None:
    lo, hi = FleetPrior().wear_rate_range  # CAND-1 removes wear at the prior's mean rate
    got = _fitted_offset(name, _calibration(0.04, 0.5 * (lo + hi), 0.002))
    assert got == pytest.approx(0.04, abs=1e-3)


@pytest.mark.parametrize("name", ["CAND-1", "CAND-2"])
def test_offset_within_the_noise_keeps_the_engine_estimate(name: str) -> None:
    assert _fitted_offset(name, _calibration(0.0005, 0.0003, 0.02)) is None


def test_offset_needs_four_calibration_days() -> None:
    assert _fitted_offset("CAND-2", _calibration(0.04, 0.0003, 0.0)[:3]) is None
