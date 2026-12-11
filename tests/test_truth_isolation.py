"""v0.6 Phase A, A2: simulator truth never reaches the condition engines, the advisor,
the decision log or a recommendation's evidence (docs/research/v06-phase-a.md)."""

from __future__ import annotations

import ast
import inspect
import json
import random
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pumpguard.twin import simulation
from pumpguard.twin.plant import EspPlant, PumpLife
from pumpguard.twin.simulation import Policy, TwinScenario, run_unit, write_timeline

TWIN = Path(simulation.__file__).resolve().parent

#: Modules that turn measurements into estimates, findings, advice and decisions.
OPERATIONAL_MODULES = ("estimator.py", "phde.py", "advisor.py", "decisions.py", "economics.py")

#: Plant names that carry or change hidden simulator state.
TRUTH_NAMES = {"EspPlant", "PumpLife", "SensorDrift", "simulation"}
TRUTH_ATTRIBUTES = {
    "true_flow_bpd",
    "drift_bias",
    "reference_head_test",
    "replace_pump",
    "clear_sensor",
    "first_life",
    "drifts",
}


@pytest.mark.parametrize("module", OPERATIONAL_MODULES)
def test_operational_modules_cannot_reach_the_plant(module: str) -> None:
    """Import graph and attribute use: no path from an engine to the hidden plant state."""
    tree = ast.parse((TWIN / module).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported = {a.name for a in node.names} | {(node.module or "").rsplit(".", 1)[-1]}
            assert not imported & TRUTH_NAMES, f"{module} imports {imported & TRUTH_NAMES}"
        elif isinstance(node, ast.Import):
            for a in node.names:
                assert a.name.rsplit(".", 1)[-1] not in TRUTH_NAMES, f"{module} imports {a.name}"
        elif isinstance(node, ast.Name):
            assert node.id not in TRUTH_NAMES, f"{module} uses {node.id}"
        elif isinstance(node, ast.Attribute):
            assert node.attr not in TRUTH_ATTRIBUTES, f"{module} reads .{node.attr}"


def test_engines_are_built_without_the_plant() -> None:
    params = inspect.signature(simulation._Engine.__init__).parameters
    assert "plant" not in params
    assert all("EspPlant" not in str(p.annotation) for p in params.values())
    evidence = inspect.signature(simulation._sensor_evidence).parameters
    assert "plant" not in evidence
    assert "day" not in evidence


def _story(days: int = 365, **kw: Any) -> TwinScenario:
    return TwinScenario.named("story", days=days, **kw)


def test_recommendation_evidence_holds_no_truth() -> None:
    for name, days in (("story", 365), ("drift", 160)):
        res = run_unit(TwinScenario.named(name, days=days), Policy("twin"), record=True)
        recs = res.log.records()
        assert any(r["kind"] == "recalibrate" for r in recs)
        for r in recs:
            for key in r.get("evidence", {}):
                assert "true" not in key, (name, r["id"], key)
                assert "truth" not in key, (name, r["id"], key)


def test_injected_drift_is_recorded_in_the_truth_block() -> None:
    res = run_unit(_story(), Policy("twin"), record=True)
    flagged = next(r for r in res.log.records() if r["kind"] == "recalibrate")
    day = next(d for d in res.timeline if d["day"] == flagged["day"])
    assert day["truth"]["sensor_bias"]["discharge_bar"] > 0
    assert day["truth"]["sensor_bias"]["intake_bar"] == 0


def _log(res: simulation.UnitResult) -> str:
    return json.dumps(res.log.records(), sort_keys=True)


def _without_truth(doc: dict[str, Any]) -> str:
    doc = json.loads(json.dumps(doc))
    for d in doc["days"]:
        d.pop("truth", None)
    return json.dumps(doc, sort_keys=True)


@pytest.mark.parametrize("mode", ["randomised", "deleted"])
def test_non_truth_export_is_identical_when_truth_block_changes(
    mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The truth block is written in one place, and nothing else in the export reads it."""
    sc = _story(days=200)
    ref = write_timeline(sc, run_unit(sc, Policy("twin"), record=True), tmp_path / "a.json")
    ref_log = _log(run_unit(sc, Policy("twin"), record=True))

    rng = random.Random(2026)

    def fake_truth(plant: EspPlant, day: int, running: bool) -> dict[str, Any]:
        if mode == "deleted":
            return {}
        return {"wear": rng.random(), "bearing": rng.random(), "flow_bpd": rng.random() * 1e4,
                "sensor_bias": {"flow_rel": rng.random()}}  # fmt: skip

    monkeypatch.setattr(simulation, "_truth_record", fake_truth)
    res = run_unit(sc, Policy("twin"), record=True)
    out = write_timeline(sc, res, tmp_path / "b.json")
    a, b = json.loads(ref.read_text()), json.loads(out.read_text())
    assert a["days"][50]["truth"] != b["days"][50]["truth"]
    assert _without_truth(a) == _without_truth(b)
    assert _log(res) == ref_log


def test_engine_outputs_depend_only_on_measurements(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fixed measurements, inputs, initialisation and seeds: a different hidden pump life
    and no injected drift give byte-identical estimates, findings, advice and decisions."""
    days = 120
    stream: dict[int, Any] = {}
    original = EspPlant.measure

    def capture(self: EspPlant, day: int) -> Any:
        stream[day] = original(self, day)
        return stream[day]

    monkeypatch.setattr(EspPlant, "measure", capture)
    sc_a = _story(days=days)
    a = run_unit(sc_a, Policy("twin"), record=True)

    monkeypatch.setattr(EspPlant, "measure", lambda self, day: stream[day])
    sc_b = replace(sc_a, first_life=PumpLife(0.0001, 5000.0, 0.03), drifts=())
    b = run_unit(sc_b, Policy("twin"), record=True)

    assert a.failures == b.failures == 0
    keys = ("day", "status", "measured", "phde", "estimate", "kalman", "advice")
    for da, db in zip(a.timeline, b.timeline, strict=True):
        assert da["truth"] != db["truth"] or da["day"] < 90
        assert json.dumps({k: da.get(k) for k in keys}, sort_keys=True) == json.dumps(
            {k: db.get(k) for k in keys}, sort_keys=True
        )
    assert _log(a) == _log(b)
