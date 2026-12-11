"""Integrity of the archived A4 run (docs/results/twin-v0.6/a4): read-only checks."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
A4 = ROOT / "docs" / "results" / "twin-v0.6" / "a4"

pytestmark = pytest.mark.skipif(not A4.exists(), reason="A4 archive not present")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "twin" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_archived_files_match_manifest():
    manifest = json.loads((A4 / "a4_manifest.json").read_text())
    assert manifest["commit"] == "b27673d14572c1ff990c0441b4f2c8fa4f2f84b2"
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((A4 / name).read_bytes()).hexdigest() == digest, name


def test_identity_held_for_every_well():
    wells = pd.read_csv(A4 / "a4_wells.csv")
    assert len(wells) == 5 * 20 * 2 * 2
    assert wells["identical_measurements"].all()
    pairs = wells.pivot_table(
        index=["scenario", "well", "engine"],
        columns="arm",
        values="measurement_sha256",
        aggfunc="first",
    )
    assert (pairs["O"] == pairs["I"]).all()


def test_finite_open_breakdown_reproduces_registered_m4():
    table = _load("a4_coverage_breakdown").breakdown(pd.read_csv(A4 / "a4_assessments.csv"))
    summary = pd.DataFrame(json.loads((A4 / "a4_results.json").read_text())["summary"])
    m4 = summary[summary["metric"].str.startswith("M4")]
    for r in table.to_dict(orient="records"):
        row = m4[(m4.scenario == r["scenario"]) & (m4.engine == r["engine"])].iloc[0]
        assert r["scorable"] == row[f"scorable_{r['arm']}"]
        assert r["finite_n"] + r["open_n"] == r["scorable"]
        assert r["all_coverage"] == pytest.approx(row[f"value_{r['arm']}"], abs=5e-4)


def test_independent_recomputation_finds_only_the_known_count_erratum():
    """Every value and interval reproduces; only the D-38 day counts differ (fleet, bearing)."""
    problems, counts, checked = _load("a4_verify").verify(A4)
    assert checked == 34
    assert len(problems) == 8
    assert all("eligible days reported" in p for p in problems)
    assert {p.split()[0] for p in problems} == {"fleet", "bearing"}
    assert (counts["paired_days"] == counts["available_days_O"]).all()
