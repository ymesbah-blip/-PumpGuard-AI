"""v0.6 Phase C, PC-G3 readiness: the final evaluation pipeline, its scoring and its controls.

Development seeds and a throwaway test key only. No evaluation seed ID is generated and
no registered key is read.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from pumpguard.phasec import evaluation, scoring
from pumpguard.phasec.analysis import analyse
from pumpguard.phasec.controls import import_violations, truth_randomisation_identity
from pumpguard.phasec.evaluation import (
    dev_seed_plan,
    evaluate_well,
    pc_g3_seed_plan,
    run_arm,
    run_batch,
)
from pumpguard.phasec.streams import WellStreams, development_streams
from pumpguard.phasec.truthgen import CELLS, Event, GenerationConfig, generate_well

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pumpguard"
RUNNER = ROOT / "scripts" / "phasec" / "pc_g3_run.py"
RECOMPUTE = ROOT / "scripts" / "phasec" / "pc_g3_recompute.py"
CFG = GenerationConfig(t_mon=548)


def _trim(r, days: int):  # noqa: ANN001, ANN202
    return replace(r, measurements=r.measurements[:days])


@pytest.fixture(scope="module")
def wells():  # noqa: ANN201
    return [
        _trim(generate_well(development_streams(s), c, CFG), 120)
        for s, c in ((1, "P2"), (2, "W2"), (3, "F2"), (4, "R0"))
    ]


def test_seed_plan_matches_registration() -> None:
    plan = pc_g3_seed_plan()
    assert sum(len(v) for v in plan.values()) == 1300
    assert plan["N2"][:1] == [30400]
    assert plan["N2"][-1] == 31299
    assert len(plan["N2"]) == 200
    assert all(30000 <= s <= 31299 for v in plan.values() for s in v)
    with pytest.raises(ValueError, match="development"):
        dev_seed_plan(1001)


def test_engines_and_harness_never_import_the_evaluation_side() -> None:
    for path in (SRC / "twin").glob("*.py"):
        assert "phasec" not in path.read_text("utf-8"), path.name
    src = (SRC / "phasec" / "harness.py").read_text("utf-8")
    assert not import_violations(
        src, modules={"evaluation", "scoring", "analysis", "truthgen", "oracle", "controls"}
    )


@pytest.mark.parametrize("arm", ["A-def", "A-match", "A-0.5", "A-2"])
def test_final_pipeline_truth_randomisation(wells, arm: str) -> None:
    """Registration 11 repeated on the final pipeline: every non-oracle arm's archived
    engine block is byte-identical when the hidden truth is replaced."""
    res = truth_randomisation_identity(lambda r: run_arm(r, arm, CFG), wells[0], wells[1:])
    assert res["identical"], res


def test_oracle_arm_reads_truth_positive_control(wells) -> None:
    res = truth_randomisation_identity(lambda r: run_arm(r, "A-orc", CFG), wells[0], wells[1:])
    assert not res["identical"]


def test_unconfirmed_f3_is_n_before_scoring(monkeypatch: pytest.MonkeyPatch) -> None:
    real = evaluation.generate_well

    def fake(*a, **k):  # noqa: ANN002, ANN003, ANN202
        r = real(*a, **k)
        return replace(r, event=Event(r.event.day, ("F3",)))

    monkeypatch.setattr(evaluation, "generate_well", fake)
    for verdict in (False, None):
        rec = evaluate_well(development_streams(5), "R0", ("A-def",), f3_confirmed=verdict)
        assert rec["status"] == "numerical_failure"
        assert rec["event"] is None
        assert rec["arms"] == {}
    ok = evaluate_well(development_streams(5), "R0", ("A-def",), f3_confirmed=True)
    assert ok["status"] == "valid"
    assert ok["event"]["causes"] == ["F3"]
    # N is excluded from every denominator and counted, never an event or "no alert"
    out = analyse({"N2": [rec]}, ("A-def",), registered_counts={"N2": 1}, n_boot=50)
    assert out["status"]["N2"]["numerical_failures"] == 1
    assert out["status"]["N2"]["valid"] == 0
    assert out["primary"]["H1.3-PHDE"]["decision"] == "inconclusive"


def test_brier_decomposition_is_exact() -> None:
    rng = np.random.default_rng(0)
    p = rng.random(500)
    y = (rng.random(500) < p).astype(float)
    d = scoring.brier_decomposition(p, y)
    assert abs(d["sum_check"]) < 1e-12


def test_interval_order_statistics_and_scoring() -> None:
    days = np.array([5] * 29 + [10] + [20] * 240 + [366] * 30)
    iv = scoring.interval_from_particles(days)
    assert iv["q10"] == 10  # the 30th smallest
    assert iv["q90"] == 20  # the 270th smallest
    assert iv["m10"] == pytest.approx(29 / 300)
    assert not iv["open"]
    assert scoring.score_interval(10, 20, False, 15, 999) == "covered"
    assert scoring.score_interval(10, 20, False, 25, 999) == "miss"
    assert scoring.score_interval(10, 366, True, None, 400) == "covered"
    assert scoring.score_interval(10, 20, False, None, 15) == "unscorable"
    s = scoring.survival(days)
    assert s[0] == 1.0
    assert s[365] == pytest.approx(0.1)


def test_dcal_mass_sums_to_n() -> None:
    rows = [
        {"surv": scoring.survival(np.array([10] * 150 + [366] * 150)), "t_obs": t}
        for t in (5, 10, 400, None)
    ]
    d = scoring.dcal_bins(rows, np.random.default_rng(20261220))
    assert sum(d["proportions"]) == pytest.approx(1.0)


def test_archive_key_hygiene(tmp_path: Path, capsys) -> None:  # noqa: ANN001
    """A throwaway key on a development seed ID never reaches the archive or the output."""
    key = bytes(range(2, 34))
    entropy = int.from_bytes(key, "big")
    secrets = [key.hex(), str(entropy), hashlib.sha256(key).hexdigest()]
    run_batch(
        {"R0": [7]},
        lambda s: WellStreams(s, entropy, "test"),
        tmp_path,
        arms=("A-def",),
        workers=1,
        log=lambda _m: None,
    )
    out = capsys.readouterr()
    for f in tmp_path.iterdir():
        blob = f.read_bytes()
        if f.suffix == ".gz":
            import gzip

            blob = gzip.decompress(blob)
        for s in secrets:
            assert s.encode() not in blob, f.name
    for s in secrets:
        assert s not in out.out
        assert s not in out.err


def test_registered_mode_refuses_without_approval_and_key(tmp_path: Path) -> None:
    for args in (
        ["--registered", "--out", str(tmp_path / "a")],
        ["--registered", "--approval", "D-XX", "--out", str(tmp_path / "b")],
    ):
        env = {k: v for k, v in __import__("os").environ.items() if k != "PUMPGUARD_EVAL_KEY_FILE"}
        p = subprocess.run(
            [sys.executable, str(RUNNER), *args], capture_output=True, text=True, env=env, cwd=ROOT
        )
        assert p.returncode != 0
        assert not (tmp_path / "a").exists() or not any((tmp_path / "a").iterdir())
        assert not (tmp_path / "b").exists() or not any((tmp_path / "b").iterdir())


@pytest.mark.slow
def test_dry_run_and_independent_recomputation(tmp_path: Path) -> None:
    out = tmp_path / "dry"
    p = subprocess.run(
        [
            sys.executable,
            str(RUNNER),
            "--dev-dry-run",
            "--per-cell",
            "1",
            "--n-boot",
            "200",
            "--workers",
            "2",
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert p.returncode == 0, p.stderr[-2000:]
    man = json.loads((out / "manifest.json").read_text())
    assert man["key_check"].startswith("not used")
    for name, digest in man["files"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    rc = subprocess.run(
        [sys.executable, "-I", str(RECOMPUTE), str(out), "--out", str(tmp_path / "rc.json")],
        capture_output=True,
        text=True,
    )
    assert rc.returncode == 0, rc.stdout + rc.stderr
    assert json.loads((tmp_path / "rc.json").read_text())["result"] == "PASS"
    assert man["config"]["cell_order"] == list(CELLS)
    assert [row[0] for row in man["config"]["cells"]] == list(CELLS)


def test_archive_fields_of_registration_12() -> None:
    """Per-day measurement hash and identity flag; per-assessment p_hat, cause-specific
    p_hat, q05..q95 and interval type, consistent with the scoring code."""
    rec = evaluation.evaluate_well(development_streams(4), "R0", ("A-def",))
    assert rec["status"] == "valid"
    by_day = rec["measurement_sha256_by_day"]
    assert len(by_day) == rec["n_measurements"]
    assert all(len(h) == 64 for _d, h in by_day)
    flags = rec["truth_days"]["identity_flag"]
    assert len(flags) == len(rec["truth_days"]["w"])
    assert all(flags)  # R0 is D-H1: the exact identity holds every day
    rows = [a for a in rec["arms"]["A-def"]["assessments"] if "forecast" in a]
    assert rows
    for a in rows:
        f = a["forecast"]
        days, _modes = scoring.particles_arrays(a["particles"])
        iv = scoring.interval_from_particles(days)
        assert f["quantiles"]["q10"] == iv["q10"]
        assert f["quantiles"]["q90"] == iv["q90"]
        assert f["interval_type"] == ("open" if iv["open"] else "finite")
        assert f["p_hat"]["365"] == pytest.approx(1 - scoring.survival(days)[365], abs=1e-12)
        assert sum(f["p_hat_cause"][c]["365"] for c in ("F1", "F2")) <= f["p_hat"]["365"] + 1e-12
