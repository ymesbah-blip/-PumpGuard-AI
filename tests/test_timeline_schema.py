"""Layer contract for twin timelines (v0.6 Phase A, A1).

Every value a timeline carries is tagged with a layer, a unit, a source and a timestamp;
simulator truth sits only in the top-level ``truth`` block; files written before schema 3
migrate into the same layout without truth leaving that block; and the operational part of
a file does not depend on the truth at all.
"""

from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import pytest

from pumpguard.twin import simulation
from pumpguard.twin.simulation import Policy, TwinScenario, operational_timeline, run_unit
from pumpguard.twin.timeline_schema import (
    EVIDENCE_LAYERS,
    FIELDS,
    LAYERS,
    METADATA_LAYERS,
    NOT_APPLICABLE,
    TIMESTAMPS,
    ValidationReport,
    _main,
    _parse,
    classify,
    leaf_paths,
    migrate,
    rules_markdown,
    validate,
)

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = sorted((ROOT / "web" / "data").glob("*.json"))
LEGACY = [
    ROOT / "tests" / "e2e" / "fixtures" / "timeline_schema1.json",
    ROOT / "tests" / "e2e" / "fixtures" / "timeline_schema2_drift.json",
    ROOT / "docs" / "results" / "twin-v0.6" / "story" / "twin_timeline.json",
]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _timeline(scenario: str, days: int, **kwargs) -> dict:
    sc = TwinScenario.named(scenario, days=days, **kwargs)
    res = run_unit(sc, Policy("twin"), record=True)
    doc = operational_timeline(sc, res)
    doc["truth"] = simulation.truth_document(sc, res)
    return json.loads(json.dumps(doc))


def test_rule_table_is_well_formed():
    assert FIELDS
    for rule in FIELDS:
        assert rule.layer in LAYERS, rule
        assert rule.timestamp in TIMESTAMPS, rule
        assert rule.unit, rule
        assert rule.source, rule
    patterns = [r.pattern for r in FIELDS]
    assert len(patterns) == len(set(patterns)), "duplicate rule"
    assert "-" not in {r.unit for r in FIELDS}, "use the explicit n/a marker"


def test_six_evidence_layers_are_preserved_and_context_is_metadata():
    assert list(EVIDENCE_LAYERS) == [
        "truth", "measurement", "physics_prediction", "estimate", "uncertainty", "illustration",
    ]  # fmt: skip
    assert list(METADATA_LAYERS) == ["context"]
    assert "not evidence" in METADATA_LAYERS["context"]
    assert set(LAYERS) == set(EVIDENCE_LAYERS) | set(METADATA_LAYERS)


def test_context_rules_never_cover_or_derive_from_truth():
    context = [r for r in FIELDS if r.layer == "context"]
    assert context
    for r in context:
        assert not r.pattern.startswith("truth"), r
        for text in (r.pattern, r.source):
            assert not any(w in text.lower() for w in ("truth", "true_", "hidden")), r


def test_a_context_rule_naming_truth_is_rejected():
    from pumpguard.twin.timeline_schema import _parse

    with pytest.raises(ValueError, match="metadata rule"):
        _parse("site/x | context | n/a | hidden pump life")
    with pytest.raises(ValueError, match="metadata rule"):
        _parse("truth/x | context | n/a | generator")


def test_not_applicable_markers():
    assert classify("site/pump_name").unit == NOT_APPLICABLE
    assert classify("scenario/seed").unit == NOT_APPLICABLE
    assert classify("decisions/*/day").unit == "day"
    for path in ("synthetic", "schema_version", "generator_version", "indices/swi", "truth/note"):
        assert classify(path).timestamp == NOT_APPLICABLE, path
    assert classify("start_date").timestamp == "run"
    assert classify("days/*/date").timestamp == "day"


@pytest.mark.parametrize("path", WEB_DATA, ids=lambda p: p.name)
def test_committed_viewer_timelines_are_fully_tagged(path):
    rep = validate(_load(path))
    assert rep.errors == ()
    assert rep.untagged == ()
    assert rep.truth_outside_block == ()
    assert rep.context_violations == ()
    assert rep.tagged_share == 1.0


@pytest.mark.parametrize(
    ("scenario", "kwargs"),
    [
        ("healthy", {}),
        ("wear", {}),
        ("drift", {}),
        ("bearing", {"vibration_mode": "signal", "vibration_outages": ((40, 45),)}),
        ("story", {"estimator": "kalman"}),
    ],
)
def test_fresh_timelines_are_fully_tagged(scenario, kwargs):
    rep = validate(_timeline(scenario, 90, **kwargs))
    assert rep.ok, (rep.untagged, rep.truth_outside_block, rep.errors)


def test_every_truth_value_is_in_the_truth_block():
    doc = _load(ROOT / "web" / "data" / "case_drift.json")
    layers = {}
    for p in leaf_paths(doc):
        layers.setdefault(classify(p).layer, []).append(p)
    assert all(p.startswith("truth/") for p in layers["truth"])
    outside = list(leaf_paths({k: v for k, v in doc.items() if k != "truth"}))
    assert not any("truth" in p or "true_" in p for p in outside)
    assert not any(classify(p).layer == "truth" for p in outside)
    for day in doc["days"]:
        assert "truth" not in day
        assert set(day["cost_usd"]) == {"interventions"}
    assert "summary" not in doc
    assert not {"first_life", "drifts", "twin_prior_differs_from_truth"} & set(doc["scenario"])


def test_validator_rejects_truth_outside_the_block():
    doc = _load(ROOT / "web" / "data" / "case_wear.json")
    leaked = copy.deepcopy(doc)
    leaked["days"][10]["truth"] = {"wear": 0.1}
    rep = validate(leaked)
    assert not rep.ok
    assert "days/*/truth/wear" in rep.untagged + rep.truth_outside_block
    leaked = copy.deepcopy(doc)
    leaked["days"][10]["phde"]["true_wear"] = 0.1
    assert not validate(leaked).ok
    leaked = copy.deepcopy(doc)
    leaked["summary"] = doc["truth"]["summary"]
    assert not validate(leaked).ok
    leaked = copy.deepcopy(doc)
    leaked["site"]["true_trip_wear"] = 0.4  # truth-named value in a context (metadata) block
    rep = validate(leaked)
    assert not rep.ok
    assert "site/true_trip_wear" in rep.untagged + rep.truth_outside_block
    unknown = copy.deepcopy(doc)
    unknown["days"][0]["measured"]["new_channel"] = 1.0
    assert validate(unknown).untagged == ("days/*/measured/new_channel",)


@pytest.mark.parametrize("path", LEGACY, ids=lambda p: p.parent.name + "/" + p.name)
def test_legacy_timelines_migrate_with_truth_isolated(path):
    old = _load(path)
    before = copy.deepcopy(old)
    new = migrate(old)
    assert old == before, "migrate must not modify its input"
    rep = validate(new)
    assert rep.ok, (rep.untagged[:5], rep.truth_outside_block[:5], rep.errors)
    assert new["schema_version"] == 3
    assert new["migrated_from_schema"] == old.get("schema_version", 1)
    # all truth moved, nothing else changed
    assert len(new["truth"]["days"]) == len(old["days"])
    for d_old, d_new, t in zip(old["days"], new["days"], new["truth"]["days"], strict=True):
        assert t["day"] == d_old["day"]
        stripped = {k: v for k, v in d_old.items() if k != "truth"}
        if "cost_usd" in stripped:
            cost = dict(stripped["cost_usd"])
            assert t["lost_production_usd"] == cost.pop("lost_production")
            stripped["cost_usd"] = cost
        assert d_new == stripped
        for k, v in (d_old.get("truth") or {}).items():
            assert t[k] == v
    assert new["truth"]["summary"] == old.get("summary")
    for key in ("events", "site", "start_date", "policy"):
        assert new.get(key) == old.get(key)


def test_schema2_true_bias_moves_to_legacy_evidence():
    old = _load(ROOT / "tests" / "e2e" / "fixtures" / "timeline_schema2_drift.json")
    recs = [r for r in old["decisions"] if "true_bias" in (r.get("evidence") or {})]
    assert recs, "fixture must contain the pre-A2 true_bias evidence"
    new = migrate(old)
    for r in new["decisions"]:
        assert "true_bias" not in (r.get("evidence") or {})
    moved = new["truth"]["legacy_evidence"]
    assert [m["recommendation_id"] for m in moved] == [r["id"] for r in recs]
    assert [m["true_bias"] for m in moved] == [r["evidence"]["true_bias"] for r in recs]


def test_schema3_files_pass_through_migrate_unchanged():
    doc = _load(ROOT / "web" / "data" / "case_bearing.json")
    assert migrate(doc) == doc


def test_operational_part_is_byte_identical_whatever_the_truth():
    """Randomising every truth value leaves the operational export byte for byte the same."""
    sc = TwinScenario.named("drift", days=120)
    res = run_unit(sc, Policy("twin"), record=True)
    ref = json.dumps(operational_timeline(sc, res), sort_keys=True)
    rng = random.Random(7)
    for t in res.truth_days:
        for k in ("wear", "bearing", "flow_bpd", "lost_production_usd"):
            t[k] = rng.random()
        t["sensor_bias"] = {k: rng.random() for k in t["sensor_bias"]}
    assert json.dumps(operational_timeline(sc, res), sort_keys=True) == ref


def _context_values(doc: dict) -> list:
    """Every (path, value) of the operational document that is tagged ``context``."""
    out = []

    def walk(o, p):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{p}/{k}" if p else k)
        elif isinstance(o, list) and o and all(isinstance(x, (dict, list)) for x in o):
            for x in o:
                walk(x, f"{p}/*")
        else:
            key = f"{p}/[]" if isinstance(o, list) else p
            rule = classify(key)
            if rule is not None and rule.layer == "context":
                out.append((key, json.dumps(o, sort_keys=True)))

    walk(doc, "")
    return out


def test_context_metadata_is_independent_of_hidden_truth():
    """Configuration, identifiers and decision bookkeeping do not move with the truth."""
    sc = TwinScenario.named("story", days=200)
    res = run_unit(sc, Policy("twin"), record=True)
    doc = json.loads(json.dumps(operational_timeline(sc, res)))
    ref = _context_values(doc)
    assert len(ref) > 50
    rng = random.Random(11)
    for t in res.truth_days:
        t["wear"], t["bearing"], t["lost_production_usd"] = rng.random(), rng.random(), rng.random()
    again = json.loads(json.dumps(operational_timeline(sc, res)))
    assert _context_values(again) == ref
    assert validate({**again, "truth": simulation.truth_document(sc, res)}).context_violations == ()


def test_context_uses_the_twins_assumed_prior_not_the_hidden_one():
    from dataclasses import replace

    from pumpguard.twin.plant import FleetPrior

    assumed = replace(FleetPrior(), failure_severity=FleetPrior().failure_severity * 0.8)
    sc = replace(TwinScenario.named("wear", days=60), twin_prior=assumed)
    res = run_unit(sc, Policy("twin"), record=True)
    doc = operational_timeline(sc, res)
    assert doc["site"]["failure_severity"] == assumed.failure_severity
    assert doc["site"]["failure_severity"] != sc.prior.failure_severity
    truth = simulation.truth_document(sc, res)
    assert truth["scenario"]["prior"]["failure_severity"] == sc.prior.failure_severity


def test_schema_doc_matches_rule_table():
    text = (ROOT / "docs" / "twin-timeline-schema.md").read_text(encoding="utf-8")
    start = "<!-- rules:start -->\n"
    end = "<!-- rules:end -->"
    table = text.split(start, 1)[1].split(end, 1)[0]
    assert table == rules_markdown(), (
        "docs/twin-timeline-schema.md is out of date: regenerate the table with "
        "`python -m pumpguard.twin.timeline_schema --markdown`"
    )


def test_unknown_layer_is_rejected():
    with pytest.raises(ValueError, match="unknown layer 'guess'"):
        _parse("days/*/x | guess | - | somewhere")


def test_validate_reports_header_errors():
    rep = validate({"synthetic": False, "schema_version": 2})
    assert not rep.ok
    assert rep.errors == ("'synthetic' must be true", "schema_version must be 3, got 2")
    assert ValidationReport(0, 0, (), (), ()).tagged_share == 1.0


def test_command_line_passes_a_valid_file(capsys):
    assert _main([str(ROOT / "web" / "data" / "case_wear.json")]) == 0
    out = capsys.readouterr().out
    assert out.startswith("PASS ")
    assert "(100.0%), 0 truth paths outside the truth block" in out


def test_command_line_fails_a_legacy_file_until_it_is_migrated(capsys):
    old = str(LEGACY[1])
    assert _main([old]) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL ")
    assert "  schema_version must be 3, got 2\n" in out
    assert _main(["--migrate", old]) == 0
    assert capsys.readouterr().out.startswith("PASS ")


def test_command_line_exit_status_covers_every_file(capsys):
    good = str(ROOT / "web" / "data" / "case_wear.json")
    assert _main([str(LEGACY[1]), good]) == 1, "a later PASS must not hide an earlier FAIL"
    assert [line[:4] for line in capsys.readouterr().out.splitlines() if line[0] != " "] == [
        "FAIL",
        "PASS",
    ]


def test_command_line_prints_the_rule_table(capsys):
    assert _main(["--markdown"]) == 0
    assert capsys.readouterr().out == rules_markdown()
