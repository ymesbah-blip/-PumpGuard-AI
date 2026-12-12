"""A4 harness (v0.6 Phase A, D-35): tests on non-reserved seeds only.

The registered seeds (20000-20019, 21000-21019) are never run here.
"""

from __future__ import annotations

import ast
import inspect
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pumpguard.twin import a4, a4_prior
from pumpguard.twin.a4 import (
    REGISTERED,
    SMOKE,
    A4Config,
    measurement_digest,
    run_a4,
    score_assessment,
    well_args,
)
from pumpguard.twin.a4_prior import A4_INDEPENDENT_PRIOR
from pumpguard.twin.plant import FleetPrior

TINY = A4Config(
    n_wells=2,
    days=45,
    case_seed_base=500,
    fleet_seed_base=600,
    n_boot=40,
    scenarios=("fleet", "bearing", "drift"),
)


@pytest.fixture(scope="module")
def tiny():
    return run_a4(TINY)


# ------------------------------------------------------------ registration values


def test_independent_prior_equals_registered_values():
    assert asdict(A4_INDEPENDENT_PRIOR) == {
        "wear_rate_range": (0.00005, 0.0008),
        "wear_noise_per_day": 0.0002,
        "onset_mean_days": 800.0,
        "growth_range": (0.01, 0.06),
        "initial_severity": 0.05,
        "failure_severity": 1.0,
    }
    assert FleetPrior() != A4_INDEPENDENT_PRIOR


def test_independent_prior_module_reads_no_truth_prior():
    """Only literal numbers go into the prior; nothing is read from FleetPrior() or truth."""
    tree = ast.parse(inspect.getsource(a4_prior))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert len(calls) == 1
    assert calls[0].func.id == "FleetPrior"
    for kw in calls[0].keywords:
        for node in ast.walk(kw.value):
            assert isinstance(node, (ast.Constant, ast.Tuple, ast.Load, ast.UnaryOp, ast.USub)), (
                kw.arg,
                ast.dump(node),
            )
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert names <= {"FleetPrior", "A4_INDEPENDENT_PRIOR", "__all__", "annotations"}
    imports = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert {(i.module, tuple(a.name for a in i.names)) for i in imports} == {
        ("__future__", ("annotations",)),
        ("plant", ("FleetPrior",)),
    }


def test_registered_configuration():
    assert A4Config() == REGISTERED
    assert (REGISTERED.n_wells, REGISTERED.days, REGISTERED.truth_days) == (20, 365, 2000)
    assert (REGISTERED.case_seed_base, REGISTERED.fleet_seed_base) == (20000, 21000)
    assert (REGISTERED.n_boot, REGISTERED.boot_seed) == (2000, 20261211)
    assert REGISTERED.assess_every == 14
    assert REGISTERED.scenarios == ("fleet", "healthy", "wear", "bearing", "drift")
    seeds = set(REGISTERED.seeds())
    assert seeds == set(range(20000, 20020)) | set(range(21000, 21020))
    assert not seeds & set(range(10000, 10020))
    assert min(seeds) >= 1000
    assert set(SMOKE.seeds()) == {900, 901, 902}


def test_oracle_prior_only_as_explicit_arm():
    p = a4.priors()
    assert p["O"] == FleetPrior()
    assert p["I"] is A4_INDEPENDENT_PRIOR
    # arms receive their prior as an argument; the arm code never builds the truth prior
    tree = ast.parse(inspect.getsource(a4._run_arm))
    built = [
        n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    ]
    assert "FleetPrior" not in built


# ------------------------------------------------------------ run guards


def test_reserved_seeds_refused_without_registration():
    with pytest.raises(ValueError, match="registered"):
        run_a4(REGISTERED)
    with pytest.raises(ValueError, match="registered"):
        run_a4(replace(TINY, case_seed_base=20000))


def test_registered_flag_needs_registered_config():
    with pytest.raises(ValueError, match="exactly the registered"):
        run_a4(TINY, registered=True)


def test_registered_run_refuses_existing_output(tmp_path, monkeypatch):
    monkeypatch.setattr(a4, "_git", lambda *c: "" if c[0] == "status" else "abc123")
    (tmp_path / "old.json").write_text("{}")
    with pytest.raises(ValueError, match="already holds"):
        a4.check_can_run_registered(tmp_path)
    assert a4.check_can_run_registered(tmp_path / "new") == "abc123"
    monkeypatch.setattr(a4, "_git", lambda *c: " M file" if c[0] == "status" else "abc123")
    with pytest.raises(ValueError, match="clean"):
        a4.check_can_run_registered(tmp_path / "new")


# ------------------------------------------------------------ scoring rules (6.2)


@pytest.mark.parametrize(
    ("low", "high", "event", "expected"),
    [
        (10, 50, 130, ("covered", False)),  # observed T = 30 inside
        (10, 50, 160, ("miss", False)),  # observed T = 60 above
        (40, 50, 120, ("miss", False)),  # observed T = 20 below
        (10, None, 600, ("covered", True)),  # open upper end, T = 500
        (None, None, 600, ("covered", True)),  # (365, inf), T = 500
        (None, None, 300, ("miss", False)),  # (365, inf), T = 200
        (10, 50, None, ("miss", False)),  # censored T > 1900 >= 50
        (10, None, None, ("covered", True)),  # censored, open, lo <= C
    ],
)
def test_score_assessment(low, high, event, expected):
    assert score_assessment(low, high, 365, 100, event, 2000) == expected


def test_censoring_is_never_a_failure_and_unscorable_cases():
    # censored at C = 2000 - 1900 = 100: a finite upper end above C cannot be scored
    assert score_assessment(10, 150, 365, 1900, None, 2000) == ("unscorable", False)
    # open interval starting beyond C cannot be scored either
    assert score_assessment(None, None, 365, 1900, None, 2000) == ("unscorable", False)
    # the truth-window end is not an event: T is not set to C
    assert score_assessment(90, 99, 365, 1900, None, 2000) == ("miss", False)


# ------------------------------------------------------------ harness behaviour


def test_measurement_identity_across_arms(tiny):
    assert tiny.identity_ok
    w = tiny.wells
    assert w.identical_measurements.all()
    assert (w.groupby(["scenario", "well"]).measurement_sha256.nunique() == 1).all()


def test_digest_detects_a_changed_measurement():
    plant = a4._plant(well_args("drift", 0, TINY))
    ms = []
    for day in range(1, 6):
        plant.advance(day)
        ms.append(plant.measure(day))
    ref = measurement_digest(ms)
    ms[2] = replace(ms[2], discharge_bar=ms[2].discharge_bar + 1e-12)
    assert measurement_digest(ms) != ref


def test_arms_differ_only_in_prior(monkeypatch):
    """With the same prior in both arms, every output is identical."""
    monkeypatch.setattr(a4, "priors", lambda: {"O": FleetPrior(), "I": FleetPrior()})
    r = run_a4(replace(TINY, scenarios=("bearing",)))
    o = r.daily[r.daily.arm == "O"].drop(columns="arm").reset_index(drop=True)
    i = r.daily[r.daily.arm == "I"].drop(columns="arm").reset_index(drop=True)
    assert o.equals(i)
    ao = r.assessments[r.assessments.arm == "O"].drop(columns="arm").reset_index(drop=True)
    ai = r.assessments[r.assessments.arm == "I"].drop(columns="arm").reset_index(drop=True)
    assert ao.equals(ai)
    diffs = r.summary.dropna(subset=["value_diff"]).value_diff
    assert (diffs == 0).all()


def test_summary_has_every_cell_and_counts(tiny):
    s = tiny.summary
    assert len(s) == len(TINY.scenarios) * 2 * 4
    for r in s.to_dict(orient="records"):
        if r["metric"].startswith(("M1", "M2")) and not isinstance(r.get("na_reason"), str):
            for k in (
                "eligible_days",
                "available_days_O",
                "missing_days_O",
                "available_days_I",
                "missing_days_I",
                "paired_days",
                "wells_paired",
            ):
                assert r[k] == r[k], k  # present, not NaN
            assert r["available_days_O"] + r["missing_days_O"] == r["eligible_days"]
        if r["metric"].startswith("M4"):
            for arm in ("O", "I"):
                assert r[f"available_{arm}"] + r[f"missing_{arm}"] == r[f"due_{arm}"]
                assert r[f"scorable_{arm}"] + r[f"unscorable_{arm}"] == r[f"available_{arm}"]
            assert r["censored_wells"] == r["censored_wells"]


def test_bootstrap_keeps_pairs_and_is_reproducible(tiny):
    again = run_a4(TINY)
    a = tiny.summary.fillna(-1).to_dict(orient="records")
    b = again.summary.fillna(-1).to_dict(orient="records")
    assert a == b
    idx1 = np.random.default_rng([TINY.boot_seed, 0, 0]).integers(0, 2, size=(TINY.n_boot, 2))
    idx2 = np.random.default_rng([TINY.boot_seed, 0, 0]).integers(0, 2, size=(TINY.n_boot, 2))
    assert (idx1 == idx2).all()


def test_m1_is_unweighted_mean_over_wells(tiny):
    d = tiny.daily[(tiny.daily.scenario == "drift")]
    per = {}
    for arm in ("O", "I"):
        x = d[d.arm == arm].dropna(subset=["phde_wear"])
        per[arm] = (x.phde_wear - x.true_wear).abs().groupby(x.well).mean()
    row = tiny.summary[
        (tiny.summary.scenario == "drift")
        & (tiny.summary.engine == "phde")
        & tiny.summary.metric.str.startswith("M1")
    ].iloc[0]
    assert row.value_O == pytest.approx(per["O"].mean())


def test_outputs_and_manifest(tiny, tmp_path):
    paths = a4.write_a4(
        tiny, tmp_path, command="pumpguard twin a4 --smoke", started="t0", commit="smoke"
    )
    m = json.loads(paths["manifest"].read_text())
    assert set(m["files"]) == {
        "a4_results.json",
        "a4_results.md",
        "a4_wells.csv",
        "a4_assessments.csv",
        *(f"daily/a4_daily_{sc}.csv.gz" for sc in TINY.scenarios),
    }
    # Daily table round-trips exactly, and the gzip bytes are reproducible.
    back = pd.concat(pd.read_csv(paths[f"daily_{sc}"], compression="gzip") for sc in TINY.scenarios)
    pd.testing.assert_frame_equal(
        back.reset_index(drop=True), tiny.daily.reset_index(drop=True), check_dtype=False
    )
    again = a4.write_a4(tiny, tmp_path / "again", command="x", started="t0", commit="smoke")
    for sc in TINY.scenarios:
        assert again[f"daily_{sc}"].read_bytes() == paths[f"daily_{sc}"].read_bytes()
    assert m["config"] == json.loads(json.dumps(asdict(TINY)))
    assert {"python", "platform", "versions", "installed_packages_sha256"} <= set(m["environment"])
    doc = json.loads(paths["json"].read_text())
    assert doc["synthetic"] is True
    assert doc["identity_ok"] is True
    assert doc["priors"]["I"]["onset_mean_days"] == 800.0
    assert Path(paths["markdown"]).read_text().startswith("# A4")


def test_day_counts_use_only_observed_days():
    """Regression for erratum D-38: days after a well's failure are not eligible."""
    import pandas as pd

    rows = []
    for arm in ("O", "I"):
        rows += [
            {"well": 0, "day": d, "arm": arm, "phde_wear": 0.01, "true_wear": 0.0}
            for d in (1, 2, 3)
        ]
        rows += [{"well": 1, "day": 1, "arm": arm, "phde_wear": None, "true_wear": 0.0}]
    r = a4._well_mae(pd.DataFrame(rows), "phde", "wear", [0, 1])
    assert r["counts"] == {
        "eligible_days": 4,
        "available_days_O": 3,
        "missing_days_O": 1,
        "available_days_I": 3,
        "missing_days_I": 1,
        "paired_days": 3,
    }
