"""PC-G4 decisions and their independent recomputation (development seeds only).

A two-well-per-cell development dry run of ``scripts/phasec/pc_g4_run.py`` is the base
archive. Copies of it get missing candidate predictions, numerical failures and corrupted
files; the package decisions are re-run on the modified records, and the independent
script must agree with them, or must fail where the archive is corrupt. The decision rules
are also checked on constructed inputs.
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any

import pytest

from pumpguard.phasec import pcg4
from pumpguard.phasec.candidates import CANDIDATES
from pumpguard.phasec.evaluation import load_archive, sha256_file
from pumpguard.phasec.pcg4 import (
    ADDENDUM,
    PC_G4_ARMS,
    PC_G4_SEED_IDS,
    decide_pc_g4,
    pc_g4_seed_plan,
)
from pumpguard.phasec.streams import PC_G4_SEED_RANGE

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "phasec" / "pc_g4_run.py"
RECOMPUTE = ROOT / "scripts" / "phasec" / "pc_g4_recompute.py"
ADDENDUM_DOC = ROOT / "docs" / "research" / "v06-phase-c-pc-g4-addendum.md"
_spec = importlib.util.spec_from_file_location("pc_g4_recompute", RECOMPUTE)
assert _spec is not None
assert _spec.loader is not None
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)


# ------------------------------------------------------------------ frozen settings


def test_seed_plan_is_registration_6_2() -> None:
    plan = pc_g4_seed_plan()
    assert list(plan) == ["R0", "P2", "W2", "F2", "N2", "H3", "B2"]
    assert [plan[c][0] for c in plan] == list(range(35000, 35700, 100))
    assert all(len(v) == 100 for v in plan.values())
    lo, hi = PC_G4_SEED_RANGE
    assert all(lo <= s <= hi for v in plan.values() for s in v)
    assert max(s for v in plan.values() for s in v) == 35699


def test_addendum_entries_are_the_selected_candidates() -> None:
    assert [(e.candidate, e.target_cell, e.metric, e.direction, e.margin) for e in ADDENDUM] == [
        ("CAND-2", "P2", "wear_mae_wref", "decrease", 0.01),
        ("CAND-5", "B2", "finite_coverage", "increase", 0.03),
    ]
    assert PC_G4_ARMS == ("A-def", "A-match", "A-def+CAND-2", "A-def+CAND-5", "A-orc")
    c2, c5 = CANDIDATES["CAND-2"], CANDIDATES["CAND-5"]
    assert (c2.commissioning_offset, c2.calib_start_day, c2.calib_end_day, c2.offset_z) == (
        "intercept",
        2,
        29,
        3.0,
    )
    assert not c2.bearing_acceleration
    assert (c5.bearing_acceleration, c5.accel_method, c5.accel_z, c5.accel_min_points) == (
        True,
        "curvature",
        3.0,
        7,
    )
    assert c5.commissioning_offset is None


def test_addendum_document_matches_the_code() -> None:
    """The frozen addendum's machine-readable block equals the code's addendum."""
    text = ADDENDUM_DOC.read_text("utf-8")
    m = re.search(r"```json addendum\n(.*?)\n```", text, re.S)
    assert m is not None
    doc = json.loads(m.group(1))
    assert doc["addendum"] == [
        [e.candidate, e.base_arm, e.target_cell, e.metric, e.direction, e.margin] for e in ADDENDUM
    ]
    assert doc["arms"] == list(PC_G4_ARMS)
    assert doc["guards"] == [list(g) for g in pcg4.GUARDS]
    assert doc["boot_seed"] == 20261219
    assert doc["resamples"] == 20000
    assert doc["cells"] == {c: list(v) for c, v in PC_G4_SEED_IDS.items()}


def test_recompute_types_the_same_frozen_settings() -> None:
    assert rc.REGISTERED_SEEDS == PC_G4_SEED_IDS
    assert list(PC_G4_ARMS) == rc.REGISTERED_ARMS
    assert [
        [e.candidate, e.base_arm, e.target_cell, e.metric, e.direction, e.margin] for e in ADDENDUM
    ] == rc.ADDENDUM
    assert dict(rc.GUARDS) == {n: (k, m) for n, k, m in pcg4.GUARDS}


# ------------------------------------------------------------------ decision rules


def _b(lo: float, hi: float, se: float = 0.0) -> dict[str, Any]:
    return {"upper": hi, "lower": lo, "upper_mc_se": se, "lower_mc_se": se}


@pytest.mark.parametrize(
    ("bounds", "kind", "margin", "expected"),
    [
        (_b(-0.05, -0.02), "le", -0.01, "pass"),  # CAND-2 beyond margin
        (_b(-0.005, 0.01), "le", -0.01, "fail"),  # short of margin
        (_b(-0.02, -0.005), "le", -0.01, "undetermined"),
        (_b(-0.05, -0.0101, 0.001), "le", -0.01, "fragile"),
        (_b(0.04, 0.10), "ge", 0.03, "pass"),  # CAND-5 beyond margin
        (_b(0.00, 0.02), "ge", 0.03, "fail"),
        (_b(0.02, 0.06), "ge", 0.03, "undetermined"),
        (_b(0.0, 0.0), "le", 0.001, "pass"),  # identical arms on a guard
        ({"upper": None}, "le", 0.001, "not_estimable"),
    ],
)
def test_judge_known_answers(bounds, kind, margin, expected) -> None:
    assert pcg4._judge(bounds, kind, margin) == expected
    mine = {
        "estimable": bounds.get("upper") is not None,
        "upper": bounds.get("upper"),
        "lower": bounds.get("lower"),
        "upper_se": bounds.get("upper_mc_se"),
        "lower_se": bounds.get("lower_mc_se"),
    }
    assert rc.judge(mine, kind, margin) == expected


def test_combine_rules() -> None:
    ok = {"a": {"status": "pass"}, "b": {"status": "pass"}}
    assert pcg4._combine({"status": "beyond_margin"}, ok, None)["decision"] == "accepted"
    assert pcg4._combine({"status": "short_of_margin"}, ok, None)["decision"] == "rejected"
    one_fail = {**ok, "b": {"status": "fail"}}
    assert pcg4._combine({"status": "beyond_margin"}, one_fail, None)["decision"] == "rejected"
    undet = {**ok, "b": {"status": "undetermined"}}
    assert pcg4._combine({"status": "beyond_margin"}, undet, None)["decision"] == "inconclusive"
    frag = pcg4._combine({"status": "fragile"}, ok, None)
    assert frag["decision"] == "inconclusive"
    bad = pcg4._combine({"status": "beyond_margin"}, ok, "generation failures over 1 % in R0")
    assert bad["decision"] == "inconclusive"
    assert bad["would_be"] == "accepted"


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ([0, 0, 0, 100], "pass"),  # no false alerts in either arm
        ([0, 12, 0, 88], "fail"),  # candidate adds 12 false-alert wells
        ([0, 3, 0, 97], "undetermined"),
        # registered construction at n = 100 is not monotone in concordant alerts
        # (readiness record section 5.1): 1 or 2 wells alerting in both arms leave
        # the guard undetermined, 0 or 3 pass
        ([1, 0, 0, 99], "undetermined"),
        ([2, 0, 0, 98], "undetermined"),
        ([3, 0, 0, 97], "pass"),
        ([1, 0, 1, 98], "pass"),
        ([1, 1, 1, 97], "undetermined"),
    ],
)
def test_binary_guard_newcombe(table, expected) -> None:
    e, f, g, h = table
    units = (
        [{"false_alert": (True, True)}] * e
        + [{"false_alert": (True, False)}] * f
        + [{"false_alert": (False, True)}] * g
        + [{"false_alert": (False, False)}] * h
    )
    res = pcg4._binary_guard(units, "false_alert", 0.03)
    assert res["status"] == expected
    lo, hi = rc.newcombe10(e, f, g, h, 0.90)
    assert res["lower"] == pytest.approx(lo, rel=1e-12)
    assert res["upper"] == pytest.approx(hi, rel=1e-12)


# ------------------------------------------------------------------ archive fixtures


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("pcg4") / "dry"
    p = subprocess.run(
        [sys.executable, str(RUNNER), "--dev-dry-run", "--per-cell", "2", "--dev-offset", "900",
         "--n-boot", "200", "--workers", "2", "--out", str(out)],
        capture_output=True, text=True, cwd=ROOT,
    )  # fmt: skip
    assert p.returncode == 0, p.stderr
    return out


def _copy(base: Path, tmp: Path) -> Path:
    d = tmp / "a"
    shutil.copytree(base, d)
    return d


def _records(d: Path) -> dict[str, list[dict[str, Any]]]:
    man = json.loads((d / "manifest.json").read_text())
    return load_archive(d, man["config"]["cell_order"])


def _rewrite(d: Path, recs: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Write modified records, re-run the package decisions, refresh the manifest hashes."""
    for c, rs in recs.items():
        with gzip.open(d / f"wells_{c}.jsonl.gz", "wt", encoding="utf-8") as fh:
            for r in rs:
                fh.write(json.dumps(r, sort_keys=True) + "\n")
    man = json.loads((d / "manifest.json").read_text())
    counts = {row[0]: row[3] for row in man["config"]["cells"]}
    res = decide_pc_g4(recs, registered_counts=counts, n_boot=man["config"]["n_boot"])
    (d / "decisions.json").write_text(json.dumps(res, sort_keys=True, default=float))
    _rehash(d)
    return res


def _rehash(d: Path) -> None:
    man = json.loads((d / "manifest.json").read_text())
    man["files"] = {n: sha256_file(d / n) for n in man["files"]}
    (d / "manifest.json").write_text(json.dumps(man, sort_keys=True))


def test_base_archive_agrees(base: Path) -> None:
    res = rc.recompute(base)
    assert res["result"] == "PASS", res["first_failures"]
    assert res["checks"] > 200
    assert set(res["decisions"]) == {"CAND-2", "CAND-5"}


def test_recompute_script_runs_isolated(base: Path, tmp_path: Path) -> None:
    out = tmp_path / "rc.json"
    p = subprocess.run(
        [sys.executable, "-I", str(RECOMPUTE), str(base), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert json.loads(out.read_text())["result"] == "PASS"


def _drop_candidate_forecasts(rec: dict[str, Any], arm: str, every: int) -> int:
    n = 0
    for i, a in enumerate(rec["arms"][arm]["assessments"]):
        if a["engine"] == "phde" and a["available"] and i % every == 0:
            for k in ("particles", "forecast", "belief", "rul_low", "rul_high", "median"):
                a.pop(k, None)
            a["available"] = False
            n += 1
    return n


def test_missing_candidate_predictions_reach_the_sensitivity(base: Path, tmp_path: Path) -> None:
    d = _copy(base, tmp_path)
    recs = _records(d)
    dropped = 0
    for c in ("R0", "B2"):
        for r in recs[c]:
            if r["status"] == "valid":
                dropped += _drop_candidate_forecasts(r, "A-def+CAND-5", 3)
    assert dropped > 0
    res = _rewrite(d, recs)
    cnt = res["candidates"]["CAND-5"]["counts"]
    assert cnt["target_cand_missing_base_available"] + cnt["r0_cand_missing_base_available"] > 0
    out = rc.recompute(d)
    assert out["result"] == "PASS", out["first_failures"]


def test_numerical_failure_rule_reaches_the_decision(base: Path, tmp_path: Path) -> None:
    d = _copy(base, tmp_path)
    recs = _records(d)
    r = recs["R0"][0]
    recs["R0"][0] = {**r, "status": "numerical_failure", "event": None, "arms": {},
                     "numerical_failure": {"day": 1, "diagnostic": "fixture"}}  # fmt: skip
    res = _rewrite(d, recs)
    for name in ("CAND-2", "CAND-5"):
        assert res["candidates"][name]["decision"] == "inconclusive"
    out = rc.recompute(d)
    assert out["result"] == "PASS", out["first_failures"]


@pytest.mark.parametrize("corruption", ["decision", "guard_bound", "well_file", "addendum"])
def test_corrupted_archives_fail(base: Path, tmp_path: Path, corruption: str) -> None:
    d = _copy(base, tmp_path)
    dec = json.loads((d / "decisions.json").read_text())
    if corruption == "decision":
        cur = dec["candidates"]["CAND-2"]["decision"]
        dec["candidates"]["CAND-2"]["decision"] = "accepted" if cur != "accepted" else "rejected"
    elif corruption == "guard_bound":
        g = dec["candidates"]["CAND-5"]["primary"]["guards"]["brier_365"]
        g["point"] = (g["point"] or 0.0) + 0.123
    elif corruption == "addendum":
        dec["addendum"][1]["margin"] = 0.02
    if corruption == "well_file":
        p = d / "wells_B2.jsonl.gz"
        p.write_bytes(p.read_bytes()[:-10] + b"0123456789")  # not rehashed
    else:
        (d / "decisions.json").write_text(json.dumps(dec, sort_keys=True))
        _rehash(d)
    try:
        out = rc.recompute(d)
    except (OSError, EOFError, ValueError, zlib.error):
        return  # a corrupt gzip stream also stops the recomputation
    assert out["result"] == "FAIL"


def test_candidate_archive_key_hygiene(tmp_path: Path, capsys) -> None:  # noqa: ANN001
    """A throwaway key on a development seed ID never reaches a candidate-arm archive."""
    from pumpguard.phasec.evaluation import run_batch
    from pumpguard.phasec.streams import WellStreams

    key = bytes(range(40, 72))
    entropy = int.from_bytes(key, "big")
    secrets = [key.hex(), str(entropy), hashlib.sha256(key).hexdigest()]
    run_batch(
        {"P2": [7]},
        lambda s: WellStreams(s, entropy, "test"),
        tmp_path,
        arms=("A-def", "A-def+CAND-2", "A-def+CAND-5"),
        workers=1,
        log=lambda _m: None,
    )
    out = capsys.readouterr()
    for f in tmp_path.iterdir():
        blob = f.read_bytes()
        if f.suffix == ".gz":
            blob = gzip.decompress(blob)
        for s in secrets:
            assert s.encode() not in blob, f.name
    for s in secrets:
        assert s not in out.out
        assert s not in out.err


def test_registered_mode_refuses_without_approval_and_key(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "PUMPGUARD_EVAL_KEY_FILE"}
    for name, extra in (("a", []), ("b", ["--approval", "D-XX"])):
        out = tmp_path / name
        p = subprocess.run(
            [sys.executable, str(RUNNER), "--registered", *extra, "--out", str(out)],
            capture_output=True,
            text=True,
            env=env,
            cwd=ROOT,
        )
        assert p.returncode != 0
        assert not out.exists() or not any(out.iterdir())
