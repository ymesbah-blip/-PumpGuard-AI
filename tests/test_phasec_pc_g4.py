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
import math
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


@pytest.mark.parametrize(
    "corruption",
    ["decision", "guard_bound", "well_file", "addendum", "undefined", "guard_mc_se", "t_mon"],
)
def test_corrupted_archives_fail(base: Path, tmp_path: Path, corruption: str) -> None:
    d = _copy(base, tmp_path)
    dec = json.loads((d / "decisions.json").read_text())
    if corruption == "t_mon":
        man = json.loads((d / "manifest.json").read_text())
        man["config"]["t_mon"] = 730
        (d / "manifest.json").write_text(json.dumps(man, sort_keys=True))
        out = rc.recompute(d)
        assert out["result"] == "FAIL"
        assert any(f[0] == "t_mon" for f in out["first_failures"])
        return
    if corruption == "undefined":
        dec["candidates"]["CAND-2"]["primary"]["improvement"]["undefined"] = 7
    elif corruption == "guard_mc_se":
        g = dec["candidates"]["CAND-5"]["primary"]["guards"]["open_share"]
        g["upper_mc_se"] = (g.get("upper_mc_se") or 0.0) + 1e-3
    elif corruption == "decision":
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


# ------------------------------------------------------------------ registered structure


@pytest.mark.parametrize("change", ["particles", "origins", "monitoring_days"])
def test_recompute_checks_the_registered_structure(base: Path, tmp_path: Path, change: str) -> None:
    d = _copy(base, tmp_path)
    recs = _records(d)
    r = next(x for x in recs["R0"] if x["status"] == "valid")
    for arm in r["arms"].values():  # every arm, so the arms stay mutually consistent
        ph = [a for a in arm["assessments"] if a["engine"] == "phde"]
        if change == "particles":
            ok = next(a for a in ph if a["available"] and "particles" in a)
            ok["particles"][0][2] += 1
        elif change == "origins":
            ph[-1]["day"] += 1
        else:
            arm["days"]["day"][-1] += 1
    for c, rs in recs.items():
        with gzip.open(d / f"wells_{c}.jsonl.gz", "wt", encoding="utf-8") as fh:
            for x in rs:
                fh.write(json.dumps(x, sort_keys=True) + "\n")
    _rehash(d)
    out = rc.recompute(d)
    assert out["result"] == "FAIL"
    assert any("registered structure" in f[0] for f in out["first_failures"]), out["first_failures"]


# ------------------------------------------------------------------ empty and undefined


ALL_STATS = [g for g, _, _ in pcg4.GUARDS if not g.endswith("_wells")]


@pytest.mark.parametrize("sensitivity", [False, True])
def test_statistics_of_an_empty_well_set_are_undefined(sensitivity: bool) -> None:
    import numpy as np

    idx = np.zeros((50, 0), dtype=int)
    for name in ALL_STATS:
        point = pcg4._statistic(name, [], None, sensitivity)
        boot = pcg4._statistic(name, [], idx, sensitivity)
        assert math.isnan(float(point)), name
        assert np.isnan(boot).all(), name
        assert math.isnan(float(rc.stat(name, [], None, sensitivity))), name
        assert np.isnan(rc.stat(name, [], idx, sensitivity)).all(), name
    for key in ("false_alert", "false_flag"):
        assert pcg4._binary_guard([], key, 0.03)["status"] == "not_estimable"
    guards = pcg4._guards([], idx, sensitivity)
    assert {v["status"] for v in guards.values()} == {"not_estimable"}


def _fail_wells(recs: dict[str, list[dict[str, Any]]], cell: str) -> None:
    recs[cell] = [
        {
            **r,
            "status": "numerical_failure",
            "event": None,
            "arms": {},
            "numerical_failure": {"day": 1, "diagnostic": "fixture"},
        }  # fmt: skip
        for r in recs[cell]
    ]


@pytest.mark.parametrize("cell", ["R0", "P2"])
def test_no_valid_wells_gives_not_estimable_and_inconclusive(
    base: Path, tmp_path: Path, cell: str
) -> None:
    d = _copy(base, tmp_path)
    recs = _records(d)
    _fail_wells(recs, cell)
    res = _rewrite(d, recs)
    for name in ("CAND-2", "CAND-5"):
        assert res["candidates"][name]["decision"] == "inconclusive"
    c2 = res["candidates"]["CAND-2"]["primary"]
    if cell == "R0":
        assert set(c2["guard_status"].values()) == {"not_estimable"}
    else:
        assert c2["improvement"]["status"] == "not_estimable"
    out = rc.recompute(d)
    assert out["result"] == "PASS", out["first_failures"]


def test_zero_denominators_give_not_estimable(base: Path, tmp_path: Path) -> None:
    """No forecast in any arm on R0: every assessment-based guard is undefined, none raises,
    and the width guard is not waved through as 'not applicable'."""
    d = _copy(base, tmp_path)
    recs = _records(d)
    for r in recs["R0"]:
        if r["status"] == "valid":
            for arm in r["arms"]:
                _drop_candidate_forecasts(r, arm, 1)
    res = _rewrite(d, recs)
    g = res["candidates"]["CAND-5"]["primary"]["guard_status"]
    for name in ("brier_365", "finite_coverage", "open_coverage", "finite_coverage_candidate",
                 "finite_width_rel", "interval_score_rel", "open_share",
                 "lower_quantile_abs_dev"):  # fmt: skip
        assert g[name] == "not_estimable", name
    assert g["availability"] == "pass"  # eligible origins remain: 0 of n in both arms
    assert res["candidates"]["CAND-5"]["decision"] == "inconclusive"
    out = rc.recompute(d)
    assert out["result"] == "PASS", out["first_failures"]


# ------------------------------------------------------------------ wear MAE known answers


def _wear_record(cand: list[float | None], base: list[float | None], w_ref: list[float]) -> dict:
    """Days 1..n; truth_days indexed by day (index 0 unused)."""
    n = len(cand)
    days = list(range(1, n + 1))
    return {
        "truth_days": {"w_ref": [None, *w_ref, None]},
        "arms": {
            "C": {"days": {"day": days, "phde_wear": cand}},
            "B": {"days": {"day": days, "phde_wear": base}},
        },
    }


def test_wear_mae_contrast_known_answers() -> None:
    n = 40
    w = [0.10] * n
    # days 1..29 never count; on days 30..40 the base errs by 0.02 every day; the candidate
    # by 0.01, except days 35 and 36 where it has no estimate, and the base has none on 40
    base = [0.12] * n
    base[39] = None
    cand: list[float | None] = [0.11] * n
    cand[34] = cand[35] = None
    rec = _wear_record(cand, base, w)
    got = pcg4.wear_mae_pair(rec, "C", "B")
    # joint days: 30..39 minus 35, 36 -> 8 days, each 0.01 - 0.02
    assert got["joint_days"] == 8
    assert got["cand_missing_days"] == 2
    assert got["primary"] == pytest.approx(-0.01, abs=1e-15)
    # sensitivity: 8 joint days at -0.01 and 2 imputed days at 0 -> -0.08 / 10
    assert got["sensitivity"] == pytest.approx(-0.008, abs=1e-15)
    mine = rc.mae_diff(rec, "C", "B")
    assert mine["primary"] == pytest.approx(got["primary"], abs=1e-15)
    assert mine["sensitivity"] == pytest.approx(got["sensitivity"], abs=1e-15)
    assert (mine["joint_days"], mine["missing_days"]) == (8, 2)


def test_wear_mae_contrast_wholly_missing_candidate_and_equal_well_weight() -> None:
    import numpy as np

    n = 40
    w = [0.10] * n
    # well A: 11 joint days at -0.01; well B: candidate never estimates (base errs 0.03);
    # well C: 1 joint day (day 30) at +0.02, base missing afterwards
    a = _wear_record([0.11] * n, [0.12] * n, w)
    b = _wear_record([None] * n, [0.13] * n, w)
    c_base: list[float | None] = [0.10] * 30 + [None] * 10
    c = _wear_record([0.12] * n, c_base, w)
    units = [{"mae_diff": pcg4.wear_mae_pair(r, "C", "B")} for r in (a, b, c)]
    assert units[1]["mae_diff"]["primary"] is None
    assert units[1]["mae_diff"]["sensitivity"] == 0.0
    # primary: equal weight over wells A and C (not pooled over their 12 days)
    p = pcg4._statistic("wear_mae_wref", units, None, False)
    assert p == pytest.approx((-0.01 + 0.02) / 2, abs=1e-15)
    # sensitivity: well B takes the baseline's error -> contributes 0
    s = pcg4._statistic("wear_mae_wref", units, None, True)
    assert s == pytest.approx((-0.01 + 0.0 + 0.02) / 3, abs=1e-15)
    rc_units = [{"mae": rc.mae_diff(r, "C", "B")} for r in (a, b, c)]
    assert rc.stat("wear_mae_wref", rc_units, None, False) == pytest.approx(p, abs=1e-15)
    assert rc.stat("wear_mae_wref", rc_units, None, True) == pytest.approx(s, abs=1e-15)
    idx = np.array([[0, 0, 0], [1, 1, 1], [0, 1, 2]])
    boot = pcg4._statistic("wear_mae_wref", units, idx, False)
    assert boot[0] == pytest.approx(-0.01, abs=1e-15)
    assert math.isnan(boot[1])  # only well B: undefined, not an error
    assert boot[2] == pytest.approx(0.005, abs=1e-15)
    assert np.allclose(rc.stat("wear_mae_wref", rc_units, idx, False), boot, equal_nan=True)
