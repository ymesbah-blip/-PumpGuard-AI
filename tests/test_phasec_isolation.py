"""v0.6 Phase C, PC-G1: truth isolation and its positive controls (registration 11, H6.1).

* import graph: no engine, advisor, exporter or the harness can import the truth generator;
* truth randomisation: byte-identical engine outputs when truth changes and measurements
  are held fixed (H6.1, decided here as an E1 test);
* positive leakage controls: a deliberately leaky test-only engine is detected by both
  checks;
* oracle confinement, read-only instrumentation, commissioning causality, the recorded
  clipping behaviour of the frozen engines, and byte identity of history and frozen code.
Development seeds only.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import json
from dataclasses import replace
from pathlib import Path

import pytest

from pumpguard.phasec import harness, oracle
from pumpguard.phasec.controls import import_violations, truth_randomisation_identity
from pumpguard.phasec.harness import (
    NOMINAL_SITE,
    arm_prior,
    canonical_bytes,
    commissioning_baseline,
    run_engines,
)
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import WellRealisation, generate_well
from pumpguard.twin.plant import Measurement

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pumpguard"
PHASEC = SRC / "phasec"
LEAKY = Path(__file__).resolve().parent / "phasec_leaky_engine.py"

#: Engines, advisor, decisions, economics, simulation and exporters of the twin.
TWIN_MODULES = sorted((SRC / "twin").glob("*.py"))


def _well(seed: int, cell: str = "P2", days: int = 120) -> WellRealisation:
    return generate_well(development_streams(seed), cell, measure_until=days)


@pytest.mark.parametrize("path", TWIN_MODULES, ids=lambda p: p.name)
def test_twin_modules_never_import_phase_c(path: Path) -> None:
    tree = ast.parse(path.read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert "phasec" not in (node.module or ""), path.name
        elif isinstance(node, ast.Import):
            assert all("phasec" not in a.name for a in node.names), path.name


def test_harness_cannot_reach_truth() -> None:
    assert import_violations((PHASEC / "harness.py").read_text("utf-8")) == []
    sig = inspect.signature(harness.run_engines).parameters
    assert list(sig)[:3] == ["measurements", "prior", "site"]
    assert all("Realisation" not in str(p.annotation) for p in sig.values())


def test_static_positive_control_is_detected() -> None:
    found = import_violations(LEAKY.read_text("utf-8"))
    assert any("truthgen" in f or "WellRealisation" in f for f in found)
    assert any(".params" in f for f in found)


def test_only_the_oracle_and_controls_import_the_generator() -> None:
    importers = set()
    for path in PHASEC.glob("*.py"):
        if path.name in ("truthgen.py", "__init__.py"):
            continue
        tree = ast.parse(path.read_text("utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("truthgen"):
                importers.add(path.name)
    # evaluation.py is the PC-G3 driver: it generates wells (truth side) and hands only
    # measurements to the harness. Scoring and analysis read archived records, not the
    # generator, and the harness never imports it.
    assert importers == {"oracle.py", "controls.py", "evaluation.py"}


@pytest.fixture(scope="module")
def wells() -> list[WellRealisation]:
    return [_well(s) for s in (3, 4, 5, 6)]


@pytest.mark.parametrize("arm", ["A-def", "A-match"])
def test_truth_randomisation_gives_byte_identity(wells, arm: str) -> None:
    """H6.1: fixed measurements, re-randomised truth -> byte-identical outputs."""
    res = truth_randomisation_identity(
        lambda r: run_engines(r.measurements, arm_prior(arm)), wells[0], wells[1:]
    )
    assert res["identical"] is True
    assert len(set(res["sha256"])) == 1


def test_dynamic_positive_control_is_detected(wells) -> None:
    from phasec_leaky_engine import leaky_pipeline

    res = truth_randomisation_identity(leaky_pipeline, wells[0], wells[1:])
    assert res["identical"] is False


def test_oracle_confinement(wells) -> None:
    """Truth reaches only A-orc, through oracle.oracle_site; other arms use the nominal site."""
    r = wells[0]
    site = oracle.oracle_site(r.params)
    assert site != NOMINAL_SITE
    assert site.well.density_kg_m3 != 0
    assert inspect.signature(run_engines).parameters["site"].default is NOMINAL_SITE
    a = run_engines(r.measurements, arm_prior("A-def"))
    o = run_engines(r.measurements, arm_prior("A-orc"), site)
    assert canonical_bytes(a) != canonical_bytes(o)
    assert arm_prior("A-orc") == arm_prior("A-def")
    assert "day-0" in oracle.ORACLE_LIMITATION


def test_instrumentation_is_read_only(wells) -> None:
    """Section 7.4: byte identity of every engine output with and without instrumentation."""
    r = wells[1]
    plain = run_engines(r.measurements, arm_prior("A-def"))
    inst = run_engines(r.measurements, arm_prior("A-def"), instrument=True)
    block = inst.pop("instrumentation")
    assert canonical_bytes(plain) == canonical_bytes(inst)
    assert block
    assert len(block) == sum(a["available"] for a in plain["assessments"])
    rows = {(a["day"], a["engine"]): a for a in plain["assessments"] if a["available"]}
    for b in block:
        days = b["particle_fail_days"]
        assert len(days) == 300
        p_h = sum(d <= 365 for d in days) / 300
        assert p_h == pytest.approx(rows[(b["day"], b["engine"])]["p_horizon"], abs=1e-15)


def _perturb(ms: tuple[Measurement, ...], from_day: int, d: float) -> list[Measurement]:
    return [replace(m, flow_bpd=m.flow_bpd + d, intake_bar=m.intake_bar - d) if m.day >= from_day
            else m for m in ms]  # fmt: skip


def test_commissioning_baseline_is_causal(wells) -> None:
    ms = wells[2].measurements
    base = commissioning_baseline(ms)
    assert base["n"] == 14
    assert base["days"] == list(range(2, 16))
    assert commissioning_baseline(_perturb(ms, 16, 37.0)) == base
    assert commissioning_baseline(_perturb(ms, 5, 37.0)) != base  # positive control


def test_frozen_engines_clip_negative_wear_levels() -> None:
    """Recorded in PC-G1 (section 7.2): both engines report wear levels >= 0 even when the
    apparent deficit is negative (a_H > 0). The Kalman wear-rate state is not clipped and
    goes negative on this well."""
    r = generate_well(development_streams(3), "P2", measure_until=200)
    assert r.params.a_h > 0
    assert r.delta_ref < 0
    out = run_engines(r.measurements, arm_prior("A-def"), instrument=True)
    phde = [d["phde_wear"] for d in out["days"] if d["phde_wear"] is not None]
    kal = [d["kalman_wear"] for d in out["days"]]
    assert min(phde) == 0.0
    assert min(kal) == 0.0
    rates = [b["belief"]["wear_rate_per_day"] for b in out["instrumentation"]
             if b["engine"] == "kalman"]  # fmt: skip
    assert min(rates) < 0


def test_history_and_frozen_code_are_byte_identical() -> None:
    """Viewer data, results, protocol documents, bandselect/ and the frozen protocol scripts
    are byte-identical to main at the PC-G0 merge (CRLF normalised)."""
    man = json.loads((ROOT / "tests" / "data" / "phasec_history_manifest.json").read_text())
    assert len(man["files"]) > 100
    for rel, digest in man["files"].items():
        data = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, rel


# ------------------------------------------------------------------ targeted review item 2


def test_realisation_field_audit_is_complete() -> None:
    from dataclasses import fields

    from pumpguard.phasec.controls import HIDDEN_FIELDS, PERMITTED_FIELDS

    names = {f.name for f in fields(WellRealisation)}
    assert names == HIDDEN_FIELDS | PERMITTED_FIELDS
    assert not HIDDEN_FIELDS & PERMITTED_FIELDS


@pytest.fixture(scope="module")
def extended() -> tuple[WellRealisation, list[WellRealisation]]:
    """Base well and donors that differ in every hidden field: another P2 well, a W3 well
    with a rejected attempt (other cell, rejections), and a numerical-failure outcome."""
    base = _well(3)
    other = _well(4)
    rejected = generate_well(development_streams(9), "W3", measure_until=120)
    assert rejected.rejections
    failed = replace(
        _well(5),
        status="numerical_failure",
        event=None,
        numerical_failure={"day": 77, "diagnostic": "constructed donor"},
    )
    return base, [other, rejected, failed]


def test_randomised_truth_replaces_every_hidden_field(extended) -> None:
    from pumpguard.phasec.controls import HIDDEN_FIELDS, PERMITTED_FIELDS, randomised_truth

    base, donors = extended
    for d in donors:
        r = randomised_truth(base, d)
        for f in HIDDEN_FIELDS:
            assert getattr(r, f) is getattr(d, f), f
        for f in PERMITTED_FIELDS:
            assert getattr(r, f) is getattr(base, f), f
    for f in HIDDEN_FIELDS:  # the donor set exercises every hidden field
        assert any(repr(getattr(d, f)) != repr(getattr(base, f)) for d in donors), f


@pytest.mark.parametrize("arm", ["A-def", "A-match", "A-0.5", "A-2"])
def test_identity_with_donors_differing_in_every_hidden_field(extended, arm: str) -> None:
    base, donors = extended
    res = truth_randomisation_identity(
        lambda r: run_engines(r.measurements, arm_prior(arm)), base, donors
    )
    assert res["identical"] is True


@pytest.mark.parametrize(
    "field",
    ["cell", "delta_ref", "event", "numerical_failure", "params", "rejections", "status",
     "truth"],
)  # fmt: skip
def test_per_field_positive_leakage_controls_are_detected(extended, field: str) -> None:
    from phasec_leaky_engine import field_leak

    base, donors = extended
    res = truth_randomisation_identity(field_leak(field), base, donors)
    assert res["identical"] is False, field
