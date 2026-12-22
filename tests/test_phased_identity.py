"""Phase D arm identities and isolation (PD-G0a v3.1 §1, §12)."""

from __future__ import annotations

import ast
import gzip
import json
from pathlib import Path

import pytest

from pumpguard.phasec.controls import import_violations, truth_randomisation_identity
from pumpguard.phasec.harness import arm_prior, canonical_bytes, run_engines
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import generate_well
from pumpguard.phased.harness import run_phase_d
from pumpguard.phased.streams import (
    BENCHMARK_IDS,
    PLANNING_CELL_IDS,
    planning_seed_plan,
    planning_streams,
)

ROOT = Path(__file__).resolve().parents[1]
PHASED = ROOT / "src" / "pumpguard" / "phased"
FIXTURE = ROOT / "tests" / "data" / "phasec_pc_g4_frozen_baseline.json.gz"
PHDE_DAY_KEYS = ("day", "phde_wear", "phde_wear_sd", "phde_bearing", "alert_phde", "flag_phde")
#: Modules that see measurements only (never truth).
ENGINE_SIDE = ("harness.py", "d1.py", "d2.py", "d2a.py", "streams.py")


@pytest.fixture(scope="module")
def wells() -> dict:
    return {k: generate_well(development_streams(k[0]), k[1], measure_until=400)
            for k in ((101, "P2"), (105, "B2"))}  # fmt: skip


def _phde_only(out: dict) -> dict:
    return {
        "days": [{k: d[k] for k in PHDE_DAY_KEYS} for d in out["days"]],
        "assessments": [a for a in out["assessments"] if a["engine"] == "phde"],
    }


def test_base_is_the_phase_c_harness(wells) -> None:
    prior = arm_prior("A-def")
    for r in wells.values():
        ref = _phde_only(run_engines(r.measurements, prior))
        got = run_phase_d(r.measurements, prior)
        assert canonical_bytes(
            {"days": got["days"], "assessments": got["assessments"]}
        ) == canonical_bytes(ref)


def test_base_matches_the_frozen_baseline_fixture(wells) -> None:
    """BASE equals the stored PC-G3/PC-G4 frozen outputs (rel 1e-9; see
    tests/test_phasec_candidates.py for the cross-CPU tolerance)."""
    import math

    with gzip.open(FIXTURE, "rt") as f:
        frozen = json.load(f)["outputs"]
    prior = arm_prior("A-def")
    for (seed, cell), r in wells.items():
        ref = _phde_only(frozen[f"{cell}-{seed}"])
        got = json.loads(canonical_bytes(run_phase_d(r.measurements, prior)))
        for x, y in zip(got["days"], ref["days"], strict=True):
            for k in PHDE_DAY_KEYS:
                a, b = x[k], y[k]
                if isinstance(a, float) and isinstance(b, float):
                    assert math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
                else:
                    assert a == b
        assert len(got["assessments"]) == len(ref["assessments"])


@pytest.mark.parametrize("option", ["D1", "D2"])
def test_options_depend_on_measurements_only(wells, option) -> None:
    """H6.1 analogue: fixed measurements, re-randomised truth -> byte-identical outputs."""
    donors = [generate_well(development_streams(s), "B2", measure_until=400) for s in (113, 114)]
    res = truth_randomisation_identity(
        lambda r: run_phase_d(r.measurements, arm_prior("A-def"), option=option),
        wells[(105, "B2")],
        donors,
    )
    assert res["identical"] is True


@pytest.mark.parametrize("name", ENGINE_SIDE)
def test_engine_side_modules_cannot_reach_truth(name: str) -> None:
    assert import_violations((PHASED / name).read_text("utf-8")) == []


def test_only_truth_side_modules_import_the_generator() -> None:
    importers = set()
    for path in PHASED.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom) and (
                (node.module or "").endswith("truthgen")
                or (node.module or "").endswith("evaluation")
            ):
                importers.add(path.name)
    assert importers == {"records.py"}


def test_planning_wells_are_development_ids_2000_2999_only() -> None:
    plan = planning_seed_plan()
    assert {c: (v[0], v[-1]) for c, v in plan.items()} == PLANNING_CELL_IDS
    assert sum(len(v) for v in plan.values()) == 1000
    assert {c: (lo, lo + 9) for c, (lo, _) in PLANNING_CELL_IDS.items()} == BENCHMARK_IDS
    for bad in (1999, 3000, 30000, 40000):
        with pytest.raises(ValueError, match="2000-2999"):
            planning_streams(bad)
    assert planning_streams(2000).label == "development-planning"
