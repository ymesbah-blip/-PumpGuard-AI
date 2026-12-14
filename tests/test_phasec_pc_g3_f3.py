"""PC-G3 key-free F3 verification: the real verifier subprocess and the batch integration.

Constructed F3 cases: development seed IDs with a throwaway entropy (never an evaluation key)
and a test-only configuration that switches off the F1, F2 and F4 thresholds so that wear runs
until no operating point exists. The registered runner refuses such a configuration.
"""

from __future__ import annotations

import gzip
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pumpguard.phasec import evaluation
from pumpguard.phasec.evaluation import (
    RegenerationMismatch,
    evaluate_well,
    f3_event_state,
    generate_only,
    run_batch,
    verify_f3,
)
from pumpguard.phasec.streams import WellStreams
from pumpguard.phasec.truthgen import GenerationConfig, export_document

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_f3_event.py"
THROWAWAY = int.from_bytes(bytes(range(100, 132)), "big")
CFG = GenerationConfig(t_mon=548, q_ul_bpd=0.0, low_intake_bar=-1e9, failure_severity=math.inf)
F3_SEEDS = (0, 7)  # constructed F3 events on days 1191 and 1127 under CFG and THROWAWAY


def _streams(s: int) -> WellStreams:
    assert 0 <= s <= 999
    return WellStreams(s, THROWAWAY, "throwaway-test")


@pytest.fixture(scope="module")
def states() -> list[dict[str, Any]]:
    out = []
    for s in F3_SEEDS:
        r = generate_only(_streams(s), "F3", gen_cfg=CFG)
        assert r.event is not None
        assert r.event.causes == ("F3",)
        out.append(f3_event_state(r))
    return out


@pytest.fixture(scope="module")
def nominal() -> dict[str, float]:
    return export_document([])["nominal"]


def _run(tmp: Path, doc: dict[str, Any]) -> dict[str, Any]:
    inp = tmp / "in.json"
    inp.write_text(json.dumps(doc), encoding="utf-8")
    p = subprocess.run(
        [sys.executable, "-I", str(VERIFIER), str(inp), "--out", str(tmp / "v.json")],
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0, p.stderr
    return json.loads((tmp / "v.json").read_text())


def _doc(nominal: dict[str, float], wells: list[Any]) -> dict[str, Any]:
    return {"schema": evaluation.F3_STATE_SCHEMA, "nominal": nominal, "wells": wells}


def test_state_carries_no_entropy(states) -> None:  # noqa: ANN001
    blob = json.dumps(states)
    assert str(THROWAWAY) not in blob
    assert f"{THROWAWAY:x}" not in blob


def test_verifier_subprocess_confirms_constructed_f3(tmp_path: Path, states, nominal) -> None:  # noqa: ANN001
    out = _run(tmp_path, _doc(nominal, states))
    assert out["nominal_agrees"] is True
    assert [v["verdict"] for v in out["verdicts"]] == ["confirmed"] * len(states)
    for st, v in zip(states, out["verdicts"], strict=True):
        assert v["well"] == st["well"]
        assert v["input_sha256"] == evaluation.canonical_sha256(st)


def test_verifier_subprocess_rejects_wrong_states(tmp_path: Path, states, nominal) -> None:  # noqa: ANN001
    healthy = json.loads(json.dumps(states[0]))
    healthy["state"]["w"] = 0.0  # a new pump has an operating point
    bad_w = json.loads(json.dumps(states[0]))
    bad_w["state"]["w"] = 0.9
    missing = {k: v for k, v in states[0].items() if k != "params"}
    label = dict(states[0], well="F3/999")
    leak = json.loads(json.dumps(states[0]))
    leak.update(cell="H2", well=f"H2/{leak['well_seed_id']}")
    leak["params"]["r_l"] = 0.002
    leak["state"]["kappa"] = 0.5  # inconsistent with r_l x day
    out = _run(tmp_path, _doc(nominal, [healthy, bad_w, missing, label, leak, "junk"]))
    got = [v["verdict"] for v in out["verdicts"]]
    assert got == ["not_confirmed"] + ["invalid_input"] * 5


def test_verifier_decides_d_h2_states(tmp_path: Path, states, nominal) -> None:  # noqa: ANN001
    base = json.loads(json.dumps(states[0]))
    base.update(cell="H2", well=f"H2/{base['well_seed_id']}", event_day=100)
    recs = []
    for r_l in (0.0, 0.05):  # no leakage: a point exists; kappa 5: empty domain
        rec = json.loads(json.dumps(base))
        rec["params"]["r_l"] = r_l
        rec["state"] = {"w": None, "kappa": r_l * 100}
        recs.append(rec)
    out = _run(tmp_path, _doc(nominal, recs))
    assert [v["verdict"] for v in out["verdicts"]] == ["not_confirmed", "confirmed"]


def test_nominal_disagreement_confirms_nothing(tmp_path: Path, states, nominal) -> None:  # noqa: ANN001
    out = _run(tmp_path, _doc(dict(nominal, q_ref_bpd=nominal["q_ref_bpd"] * 1.01), states))
    assert {v["verdict"] for v in out["verdicts"]} == {"invalid_input"}


def _fake(payload: Any, returncode: int = 0):  # noqa: ANN202
    def runner(cmd: list[str], **_k: Any) -> Any:
        out = Path(cmd[cmd.index("--out") + 1])
        if payload is not None:
            out.write_text(payload if isinstance(payload, str) else json.dumps(payload))
        return SimpleNamespace(returncode=returncode)

    return runner


def test_verdicts_must_be_explicit_and_bound(states, nominal) -> None:  # noqa: ANN001
    tags = [s["well"] for s in states]
    hashes = [evaluation.canonical_sha256(s) for s in states]

    def entry(i: int, verdict: str = "confirmed", h: str | None = None) -> dict[str, Any]:
        return {"well": tags[i], "verdict": verdict, "input_sha256": h or hashes[i]}

    good = {"verdicts": [entry(0), entry(1)]}
    v, ev = verify_f3(states, nominal, _fake(good))
    assert all(v.values())
    assert len(v) == 2
    cases = {
        "no output": _fake(None),
        "malformed": _fake("{not json"),
        "exit status": _fake(good, returncode=1),
        "absent": _fake({"verdicts": [entry(0)]}),
        "duplicate": _fake({"verdicts": [entry(0), entry(1), entry(1)]}),
        "other input": _fake({"verdicts": [entry(0), entry(1, h="0" * 64)]}),
        "undecided": _fake({"verdicts": [entry(0), entry(1, "not_confirmed")]}),
        "unknown word": _fake({"verdicts": [entry(0), entry(1, "yes")]}),
    }
    for name, runner in cases.items():
        v, ev = verify_f3(states, nominal, runner)
        assert v[("F3", F3_SEEDS[1])] is False, name
        assert ev["decisions"][tags[1]].startswith("N ("), name
    # an empty "unconfirmed" list is not a confirmation
    v, _ = verify_f3(states, nominal, _fake({"verdicts": [], "unconfirmed": []}))
    assert not any(v.values())


def test_regeneration_must_match_first_pass() -> None:
    with pytest.raises(RegenerationMismatch):
        evaluate_well(_streams(7), "R0", ("A-def",), expected_fingerprint="0" * 64)


@pytest.mark.slow
def test_batch_integration_with_the_real_verifier(tmp_path: Path) -> None:
    plan = {"F3": [*F3_SEEDS, 1], "R0": [1]}
    res = run_batch(
        plan, _streams, tmp_path, arms=("A-def",), workers=1, log=lambda _m: None, gen_cfg=CFG
    )
    assert res["f3_wells"] == 2
    assert res["f3_confirmed"] == 2
    ev = json.loads((tmp_path / "f3_verification.json").read_text())
    assert ev["returncode"] == 0
    assert set(ev["decisions"].values()) == {"confirmed"}
    first = json.loads((tmp_path / "first_pass.json").read_text())
    assert len(first["wells"]) == 4
    assert len(first["f3_event_states"]) == 2
    with gzip.open(tmp_path / "wells_F3.jsonl.gz", "rt") as fh:
        recs = {r["well_seed_id"]: r for r in map(json.loads, fh)}
    fps = {(c, s): fp for c, s, fp in first["wells"]}
    for s in F3_SEEDS:
        assert recs[s]["status"] == "valid"
        assert recs[s]["event"]["causes"] == ["F3"]
        assert recs[s]["f3_verdict"] is True
        assert recs[s]["arms"]
        assert recs[s]["realisation_sha256"] == fps[("F3", s)]
    assert recs[1]["f3_verdict"] is None


@pytest.mark.slow
def test_batch_verifier_failure_makes_f3_outcome_n(tmp_path: Path) -> None:
    res = run_batch(
        {"F3": [F3_SEEDS[0]]},
        _streams,
        tmp_path,
        arms=("A-def",),
        workers=1,
        log=lambda _m: None,
        gen_cfg=CFG,
        verifier_runner=_fake(None, 1),
    )
    assert res["f3_confirmed"] == 0
    with gzip.open(tmp_path / "wells_F3.jsonl.gz", "rt") as fh:
        (rec,) = map(json.loads, fh)
    assert rec["status"] == "numerical_failure"
    assert rec["event"] is None
    assert rec["arms"] == {}
    assert rec["numerical_failure"]["provisional_causes"] == ["F3"]
