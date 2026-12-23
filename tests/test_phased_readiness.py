"""Readiness checks (roadmap R-2): existing development fixture wells 101 (P2) and 102 (R0)
only, which earlier Phase D tests already use. No new well IDs, no planning or evaluation
well."""

from __future__ import annotations

import copy
from functools import cache

import numpy as np
import pytest

from pumpguard.phasec.harness import arm_prior
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well
from pumpguard.phased import d2a, readiness, records
from pumpguard.phased.harness import run_phase_d

CFG = GenerationConfig(t_mon=400)


@cache
def _wells(wid: int, cell: str):
    plain = generate_well(development_streams(wid), cell, CFG)
    d4, speeds, _ = records.generate_d4_well(development_streams(wid), cell, CFG)
    return plain, d4, speeds


@cache
def _base(wid: int, cell: str):
    plain, _, _ = _wells(wid, cell)
    return run_phase_d(plain.measurements, arm_prior("A-def"))


def test_compare_consumers_identity_and_single_change():
    out = _base(102, "R0")
    same = readiness.compare_consumers(out, copy.deepcopy(out))
    assert same["all_identical"]
    changed = copy.deepcopy(out)
    changed["days"][99]["alert_phde"] = not changed["days"][99]["alert_phde"]
    changed["credible"][49] = not changed["credible"][49]
    cmp = readiness.compare_consumers(out, changed)
    assert not cmp["all_identical"]
    assert cmp["alert_phde"] == {"identical": False, "n_diff": 1, "first_diff_day": 100}
    assert cmp["credible"]["first_diff_day"] == 50
    assert cmp["phde_wear"]["identical"]


def test_base_invariance_constant_speed_is_identity():
    plain, _, _ = _wells(102, "R0")
    speeds = [CFG.speed_rpm] * len(plain.measurements)
    res = readiness.base_invariance(plain.measurements, arm_prior("A-def"), speeds=speeds)
    assert res["all_identical"]
    assert res["transformed"] == res["reference"]


@pytest.mark.parametrize(
    "kwargs", [{"option": "D2A"}, {"option": "D1"}, {"option": None}, {"d1_variant": None}]
)
def test_base_invariance_rejects_non_base_runs(kwargs):
    """Regression (owner review 2026-12-23): only BASE may be checked; an option such as
    D2A must be refused before any run."""
    plain, d4, speeds = _wells(102, "R0")
    with pytest.raises(ValueError, match="BASE only"):
        readiness.base_invariance(
            d4.measurements,
            arm_prior("A-def"),
            speeds=speeds,
            reference=plain.measurements,
            **kwargs,
        )


@pytest.mark.parametrize(("wid", "cell"), [(102, "R0"), (101, "P2")])
def test_base_invariance_detects_the_p2a_defect(wid, cell):
    """The D-63 setup defect: BASE on a D4 well with P-2(a) is not BASE on the same well at
    constant speed. The check flags it at the sensor-check consumer first."""
    plain, d4, speeds = _wells(wid, cell)
    res = readiness.base_invariance(
        d4.measurements, arm_prior("A-def"), speeds=speeds, reference=plain.measurements
    )
    assert not res["all_identical"]
    tr, ref = res["transformed"], res["reference"]
    assert tr["first_flag_day"] is not None
    assert 5 <= tr["first_flag_day"] <= 17
    assert tr["credible_days_from_first_flag"] == 0
    assert ref["flag_days"] == 0
    assert not res["consumers"]["flag_phde"]["identical"]


def test_dry_run_summary_reports_d2a_fallbacks():
    _, d4, speeds = _wells(102, "R0")
    out = run_phase_d(d4.measurements, arm_prior("A-def"), option="D2A", speeds=speeds)
    s = readiness.dry_run_summary(out)
    assert s["option"] == "D2A"
    assert s["option_failure"] is None
    assert s["days"] == 400
    assert s["fallback_reasons"]["commissioning"] == 29
    assert s["identified_days"] + sum(s["fallback_reasons"].values()) == len(out["phase_d"]["days"])
    assert s["credible_days"] == sum(out["credible"])


def test_guard_informativeness_labels():
    g = readiness.guard_informativeness
    assert g([False] * 4, [False] * 4)["label"] == "no_events"
    r = g([True, True, False], [True, True, False])
    assert r["label"] == "no_discordance"
    assert r["both"] == 2
    assert r["neither"] == 1
    r = g([True, False, False], [False, True, False])
    assert r["label"] == "discordant"
    assert r["only_a"] == 1
    assert r["only_b"] == 1
    with pytest.raises(ValueError, match="same wells"):
        g([True], [True, False])


def test_dh1_wear_path_reproduces_the_generator():
    plain, _, _ = _wells(102, "R0")
    assert plain.params.r_l is None
    assert plain.params.k_e is None
    z = development_streams(102).generator("degradation").standard_normal(CFG.t_truth)
    path = readiness.dh1_wear_path(z, plain.params.wear_rate)
    truth = np.asarray(plain.truth["w"], dtype=float)
    np.testing.assert_array_equal(path[: len(truth)], truth)
    win = readiness.path_window(path, 100, 30)
    assert win.shape == (30,)
    assert win[-1] == path[100]
    assert np.all(np.diff(win) >= 0)
    with pytest.raises(ValueError, match="window"):
        readiness.path_window(path, 10, 30)


def test_threshold_stability_flags_a_knife_edge():
    res = readiness.threshold_stability(lambda x: float(x.sum()), np.array([1.0]), 1.0)
    assert res["knife_edge"]
    assert 0 < res["n_pass"] < res["evaluations"]
    safe = readiness.threshold_stability(lambda x: float(x.sum()), np.array([1.0]), 2.0)
    assert not safe["knife_edge"]
    assert safe["n_pass"] == safe["evaluations"]


def test_ic2_gradient_is_noise_dominated_on_fixture_102():
    """L7b: the IC-2 gradient norm on fixture 102 (R0) spreads over orders of magnitude
    under 1e-13 relative flow perturbations, so its 1e-6 threshold is not a stable check.
    Only the spread is asserted; where the threshold falls in it is platform-dependent."""
    _, d4, speeds = _wells(102, "R0")
    curve = d2a.CurveModel.phase_c()
    rows = [
        (m.day, s, m.flow_bpd * d2a.BPD_TO_M3S,
         float(d2a.measured_head(np.array([m.intake_bar]), np.array([m.discharge_bar]), curve)[0]))
        for m, s in zip(d4.measurements[1:29], speeds[1:29], strict=True)
    ]  # fmt: skip
    t, n, q, h = (np.array([r[i] for r in rows], dtype=float) for i in range(4))
    res = readiness.threshold_stability(
        lambda qq: d2a.fit_commissioning(n, qq, h, eiv_correction=True, t=t).grad_norm,
        q,
        d2a.IC2_GRAD_MAX,
    )
    assert res["errors"] == 0
    assert res["max"] / res["min"] > 100
