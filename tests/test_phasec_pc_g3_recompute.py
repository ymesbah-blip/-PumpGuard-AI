"""Known-answer fixtures for the independent PC-G3 recomputation (development seeds only).

A one-well-per-cell development dry run is the base archive. Copies of it get numerical
failures, empty cells and deliberately corrupted metadata; the package analysis is re-run on
the modified records, and the independent script must agree with it, or must fail where the
archive is corrupt. Decision rules are also checked on constructed bootstrap distributions
(fragile, non-estimable, decisive) against the package's rules.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from pumpguard.phasec.analysis import analyse
from pumpguard.phasec.evaluation import PC_G3_ARMS, load_archive, sha256_file
from pumpguard.phasec.scoring import decide_h11, decide_h41, interval_summary

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "phasec" / "pc_g3_run.py"
RECOMPUTE = ROOT / "scripts" / "phasec" / "pc_g3_recompute.py"
_spec = importlib.util.spec_from_file_location("pc_g3_recompute", RECOMPUTE)
assert _spec is not None
assert _spec.loader is not None
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("pcg3") / "dry"
    p = subprocess.run(
        [sys.executable, str(RUNNER), "--dev-dry-run", "--per-cell", "1", "--n-boot", "200",
         "--workers", "2", "--out", str(out)],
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


def _rewrite(d: Path, recs: dict[str, list[dict[str, Any]]]) -> None:
    """Write modified records, re-run the package analysis, refresh the manifest hashes."""
    for c, rs in recs.items():
        with gzip.open(d / f"wells_{c}.jsonl.gz", "wt", encoding="utf-8") as fh:
            for r in rs:
                fh.write(json.dumps(r, sort_keys=True) + "\n")
    man = json.loads((d / "manifest.json").read_text())
    counts = {row[0]: row[3] for row in man["config"]["cells"]}
    res = analyse(recs, PC_G3_ARMS, registered_counts=counts, n_boot=man["config"]["n_boot"])
    (d / "analysis.json").write_text(json.dumps(res, sort_keys=True, default=float))
    _rehash(d)


def _rehash(d: Path) -> None:
    man = json.loads((d / "manifest.json").read_text())
    man["files"] = {n: sha256_file(d / n) for n in man["files"]}
    (d / "manifest.json").write_text(json.dumps(man, sort_keys=True))


def _n(rec: dict[str, Any]) -> dict[str, Any]:
    return {**rec, "status": "numerical_failure", "event": None, "arms": {},
            "numerical_failure": {"day": 1, "diagnostic": "fixture"}}  # fmt: skip


def _check(d: Path) -> dict[str, Any]:
    return rc.recompute(d)


def test_base_archive_agrees(base: Path) -> None:
    res = _check(base)
    assert res["result"] == "PASS", res["first_failures"]


def test_numerical_failures_and_empty_cells_agree(base: Path, tmp_path: Path) -> None:
    d = _copy(base, tmp_path)
    recs = _records(d)
    recs["P2"] = [_n(r) for r in recs["P2"]]  # P2 has no valid well: H1.1, H4.1 inconclusive
    recs["N2"] = [_n(recs["N2"][0]), *recs["N2"][1:]]  # N over 1 % in N2: 7.5 sensitivity
    _rewrite(d, recs)
    res = _check(d)
    assert res["result"] == "PASS", res["first_failures"]
    ana = json.loads((d / "analysis.json").read_text())
    assert ana["primary"]["H1.1-PHDE"]["decision"] == "inconclusive"
    assert ana["primary"]["H4.1-PHDE"]["decision"] == "inconclusive"
    assert res["decisions"]["H1.1-PHDE"][0] == "inconclusive"
    assert ana["status"]["N2"]["numerical_failure_over_1pct"] is True


def test_generation_failure_rule_reaches_h13(base: Path, tmp_path: Path) -> None:
    d = _copy(base, tmp_path)
    recs = _records(d)
    r0 = recs["N2"][0]
    recs["N2"][0] = {**r0, "status": "generation_failure", "event": None, "arms": {}}
    _rewrite(d, recs)
    res = _check(d)
    assert res["result"] == "PASS", res["first_failures"]
    for key in ("H1.3-PHDE", "H1.3-Kalman"):
        assert res["decisions"][key] == ["inconclusive", "generation_failures"]


@pytest.mark.parametrize("corruption", ["hash", "unlisted file", "duplicate seed", "decision",
                                        "count", "forecast"])  # fmt: skip
def test_corrupted_archives_fail(base: Path, tmp_path: Path, corruption: str) -> None:
    d = _copy(base, tmp_path)
    if corruption == "hash":
        man = json.loads((d / "manifest.json").read_text())
        man["files"]["analysis.json"] = "0" * 64
        (d / "manifest.json").write_text(json.dumps(man))
    elif corruption == "unlisted file":
        (d / "extra.json").write_text("{}")
    elif corruption == "duplicate seed":
        recs = _records(d)
        recs["R0"].append(recs["R0"][0])
        _rewrite(d, recs)
    elif corruption in ("decision", "count"):
        ana = json.loads((d / "analysis.json").read_text())
        if corruption == "decision":
            ana["primary"]["H4.1-PHDE"]["decision"] = "not supported"
        else:
            ana["status"]["R0"]["valid"] += 1
        (d / "analysis.json").write_text(json.dumps(ana))
        _rehash(d)
    else:
        recs = _records(d)
        a = next(a for a in recs["R0"][0]["arms"]["A-def"]["assessments"] if "forecast" in a)
        a["forecast"]["quantiles"]["q95"] += 1
        with gzip.open(d / "wells_R0.jsonl.gz", "wt", encoding="utf-8") as fh:
            for r in recs["R0"]:
                fh.write(json.dumps(r) + "\n")
        _rehash(d)
    assert _check(d)["result"] == "FAIL"


def test_wrong_cell_order_is_refused(base: Path, tmp_path: Path) -> None:
    d = _copy(base, tmp_path)
    man = json.loads((d / "manifest.json").read_text())
    man["config"]["cell_order"] = list(reversed(man["config"]["cell_order"]))
    (d / "manifest.json").write_text(json.dumps(man))
    with pytest.raises(SystemExit, match="cell-table order"):
        _check(d)


def _pkg_interval(boot: np.ndarray) -> dict[str, Any]:
    return interval_summary(boot, 0.0, (0.95, 0.99))


@pytest.mark.parametrize(
    ("center", "spread", "expected_h41"),
    [
        (0.0200, 0.001, ("supported", None)),
        (0.0010, 0.0005, ("not supported", None)),
        (0.0050, 0.0020, ("inconclusive", None)),
    ],
)
def test_decision_rules_known_answers(center: float, spread: float, expected_h41: Any) -> None:
    boot = np.random.default_rng(1).normal(center, spread, 20000)
    iv = rc.interval99(boot)
    assert rc.decide_margin(iv) == expected_h41
    pkg = decide_h41(_pkg_interval(boot))
    assert [pkg["decision"], rc.reason_code(pkg)] == list(expected_h41)


def test_fragile_and_not_estimable_known_answers() -> None:
    # 99.5th percentile placed at the H4.1 margin: within 2 MC-SE, hence fragile
    rng = np.random.default_rng(2)
    boot = rng.normal(0.0, 0.001, 20000)
    boot += 0.005 - np.percentile(boot, 99.5) - 1e-7
    iv = rc.interval99(boot)
    assert rc.decide_margin(iv) == ("inconclusive", "fragile")
    pkg = decide_h41(_pkg_interval(boot))
    assert pkg["decision"] == "inconclusive"
    assert pkg["reason"] == "fragile"
    # more than 1 % undefined resamples: not estimable
    bad = boot.copy()
    bad[:300] = np.nan
    assert rc.decide_band(rc.interval99(bad)) == ("inconclusive", "not_estimable")
    assert decide_h11(_pkg_interval(bad))["reason"] == "not estimable"
    # zero valid wells: every resample undefined
    empty = rc.boot_mean(np.array([]), np.zeros((50, 0), dtype=int))
    assert not rc.interval99(empty)["estimable"]
    assert rc.decide_cp(0, 0) == "inconclusive"
