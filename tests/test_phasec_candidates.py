"""v0.6 Phase C, PC-G4 candidate layer (registration section 10). Development seeds only.

* with no candidate, and with a candidate whose options are all off, the harness output is
  byte-identical to the frozen PC-G3 baseline (hashes computed from the frozen commit
  289182f);
* the candidate layer's unclipped hydraulic level reproduces the engine's own level
  wherever the engine does not clip;
* candidates change only PHDE-derived fields: the Kalman benchmark is untouched;
* the candidate module cannot reach synthetic truth (import graph, signature).
"""

from __future__ import annotations

import ast
import hashlib
import inspect
from pathlib import Path

import pytest

from pumpguard.phasec import candidates as cand_mod
from pumpguard.phasec.candidates import CANDIDATES, CandidateConfig, CandidateLayer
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

#: run_engines(A-def) on development wells, measured to day 400, at frozen commit 289182f.
FROZEN_SHA = {
    (101, "P2"): "0cd6cf22526b4f19ad7a88a1ecb3a1c889b8d3ec4bf6f49eb598424f6e1a3709",
    (102, "B2"): "6925ab96a8abfbdae5e5a2e7001f78e19a25407257bdacb1dbf1d6932830cc61",
    (105, "B2"): "a1568a952b4f50ff7fe135a9090f724a8bdf2333d9e3060fb592caa53975ee50",
}


@pytest.fixture(scope="module")
def wells() -> dict[tuple[int, str], WellRealisation]:
    return {
        k: generate_well(development_streams(k[0]), k[1], measure_until=400) for k in FROZEN_SHA
    }


def _sha(out: dict) -> str:
    return hashlib.sha256(canonical_bytes(out)).hexdigest()


@pytest.mark.parametrize("key", list(FROZEN_SHA), ids=lambda k: f"{k[1]}-{k[0]}")
def test_no_candidate_is_the_frozen_baseline(wells, key) -> None:
    out = run_engines(wells[key].measurements, arm_prior("A-def"))
    assert _sha(out) == FROZEN_SHA[key]


@pytest.mark.parametrize("key", list(FROZEN_SHA), ids=lambda k: f"{k[1]}-{k[0]}")
def test_candidate_with_every_option_off_is_the_frozen_baseline(wells, key) -> None:
    out = run_engines(wells[key].measurements, arm_prior("A-def"), candidate=CandidateConfig("X"))
    assert _sha(out) == FROZEN_SHA[key]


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
