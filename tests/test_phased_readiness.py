"""Readiness checks (roadmap R-2): existing development fixture wells 101 (P2) and 102 (R0)
only, which earlier Phase D tests already use. No new well IDs, no planning or evaluation
well."""

from __future__ import annotations

import copy
import json
import math
import subprocess
import sys
from functools import cache
from pathlib import Path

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


def _day(day, **changes):
    """One invented per-day row in the shape ``run_phase_d`` returns."""
    row = {
        "day": day,
        "phde_wear": 0.01,
        "phde_wear_sd": 0.002,
        "flag_phde": False,
        "alert_phde": False,
        "phde_bearing": None,
    }
    return {**row, **changes}


def _out(days, credible=None, assessments=()):
    cred = [True] * len(days) if credible is None else credible
    return {"days": days, "credible": cred, "assessments": list(assessments)}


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


class _Spy:
    """Stands in for ``run_phase_d``: records each call and returns a one-day output."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple, dict]] = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return _out([_day(1)])


@pytest.fixture
def spy(monkeypatch):
    s = _Spy()
    monkeypatch.setattr(readiness, "run_phase_d", s)
    return s


@pytest.mark.parametrize(
    "kwargs",
    [
        {"option": "D1"},
        {"option": "D2"},
        {"option": "D2A"},
        {"option": "D9"},
        {"option": ""},
        {"option": False},
        {"d1_variant": None},
    ],
)
def test_base_invariance_rejects_non_base_runs_before_running(spy, kwargs):
    """Regression (owner review 2026-12-23): an option run compared with another option run
    is not a BASE check. It must be refused before either arm runs."""
    with pytest.raises(ValueError, match="BASE only"):
        readiness.base_invariance(["m"], "prior", speeds=[1.0], reference=["r"], **kwargs)
    assert spy.calls == []


@pytest.mark.parametrize("kwargs", [{}, {"option": None}])
def test_base_invariance_runs_both_arms_as_base_with_the_callers_arguments(spy, kwargs):
    """Both arms get ``option=None`` and the same run arguments; only the transformed arm gets
    ``speeds``; the caller's dictionary is not changed."""
    run_args = {"assess_every": 7, "last_day": 90, "n_particles": 50, **kwargs}
    before = dict(run_args)
    res = readiness.base_invariance(["m"], "prior", speeds=[1.0], reference=["r"], **run_args)
    assert res["all_identical"]
    assert run_args == before
    common = {"assess_every": 7, "last_day": 90, "n_particles": 50, "option": None}
    assert spy.calls == [
        ((["m"], "prior"), {"speeds": [1.0], **common}),
        ((["r"], "prior"), common),
    ]


def test_base_invariance_reference_defaults_to_the_same_measurements(spy):
    readiness.base_invariance(["m"], "prior", speeds=[1.0])
    assert [args for args, _ in spy.calls] == [(["m"], "prior")] * 2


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


# --- numerical robustness: small invented inputs, no well is generated ----------------------


def test_dry_run_summary_counts_a_hand_made_run():
    """Five days: flag from day 3, credible on days 1, 2 and 5, wear missing on three days
    (None, NaN and the harness's text form of a NaN)."""
    days = [
        _day(1, phde_wear=None),
        _day(2, phde_wear=math.nan),
        _day(3, phde_wear="nan", flag_phde=True),
        _day(4, flag_phde=True, alert_phde=True),
        _day(5),
    ]
    s = readiness.dry_run_summary(_out(days, [True, True, False, False, True]))
    assert (s["days"], s["flag_days"], s["first_flag_day"]) == (5, 2, 3)
    assert (s["credible_days"], s["credible_share"]) == (3, 0.6)
    assert s["credible_days_from_first_flag"] == 1
    assert (s["alert_days"], s["first_alert_day"]) == (1, 4)
    assert s["missing_wear_days"] == 3


def test_dry_run_summary_treats_day_zero_as_a_day():
    """A flag on day 0 is a flag: 0 must not be read as "no flag"."""
    s = readiness.dry_run_summary(_out([_day(0, flag_phde=True), _day(1)], [False, True]))
    assert s["first_flag_day"] == 0
    assert s["credible_days_from_first_flag"] == 1


def test_dry_run_summary_without_days_reports_no_share():
    s = readiness.dry_run_summary(_out([]))
    assert s["days"] == 0
    assert s["credible_share"] is None


def test_summaries_and_comparisons_of_numpy_values_are_valid_json():
    a = _out(
        [_day(np.int64(1), phde_wear=np.float32(0.5), flag_phde=np.bool_(True))],
        np.array([True]),
    )
    b = _out([_day(np.int64(1), phde_wear=np.float64(0.25), flag_phde=np.bool_(False))])
    cmp = readiness.compare_consumers(a, b)
    assert cmp["phde_wear"]["max_abs_diff"] == 0.25
    assert cmp["flag_phde"] == {"identical": False, "n_diff": 1, "first_diff_day": 1}
    for result in (cmp, readiness.dry_run_summary(a)):
        assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_compare_consumers_missing_and_non_finite_values():
    """NaN equals NaN. A value missing in one run only is a difference, but it has no size."""
    a = _out([_day(1, phde_wear=math.nan), _day(2, phde_wear=math.nan), _day(3)])
    b = _out([_day(1, phde_wear=math.nan), _day(2), _day(3, phde_wear=0.04)])
    e = readiness.compare_consumers(a, b)["phde_wear"]
    assert (e["n_diff"], e["first_diff_day"]) == (2, 2)
    assert e["max_abs_diff"] == pytest.approx(0.03)


def test_compare_consumers_rejects_runs_that_do_not_line_up():
    one = _out([_day(1)])
    with pytest.raises(ValueError, match="no days"):
        readiness.compare_consumers(_out([]), _out([]))
    with pytest.raises(ValueError, match="same days"):
        readiness.compare_consumers(one, _out([_day(2)]))
    with pytest.raises(ValueError, match="credibility value per day"):
        readiness.compare_consumers(one, _out([_day(1)], []))
    with pytest.raises(ValueError, match="same assessment days"):
        readiness.compare_consumers(one, _out([_day(1)], assessments=[{"day": 1}]))


def test_guard_informativeness_accepts_numpy_and_zero_one_events():
    r = readiness.guard_informativeness(np.array([True, False]), [1, 0])
    assert r["label"] == "no_discordance"
    assert (r["both"], r["neither"]) == (1, 1)
    json.dumps(r, allow_nan=False)


@pytest.mark.parametrize("bad", [None, math.nan, "False", 2, 0.5])
def test_guard_informativeness_refuses_undefined_events(bad):
    """``bool(nan)`` and ``bool("False")`` are True and ``bool(None)`` is False: a missing
    outcome must not turn silently into an event or into "no event"."""
    with pytest.raises(ValueError, match="event indicator"):
        readiness.guard_informativeness([bad], [False])


def test_guard_informativeness_refuses_empty_arms():
    with pytest.raises(ValueError, match="no wells"):
        readiness.guard_informativeness([], [])


def test_dh1_wear_path_by_hand():
    """rate 0.01, noise 0.01: steps 0.02, 0 (never negative), 0.03 cut by the cap 0.04."""
    path = readiness.dh1_wear_path([1.0, -5.0, 2.0], 0.01, noise=0.01, cap=0.04)
    np.testing.assert_allclose(path, [0.0, 0.02, 0.02, 0.04], rtol=0, atol=1e-15)
    assert readiness.dh1_wear_path([], 0.01).tolist() == [0.0]


@pytest.mark.parametrize(
    ("z", "kwargs"),
    [
        ([0.0, math.nan], {}),
        ([math.inf], {}),
        ([[0.0, 1.0]], {}),
        ([0.0], {"rate": math.nan}),
        ([0.0], {"noise": -1e-4}),
        ([0.0], {"cap": -0.1}),
        ([0.0], {"cap": math.nan}),
    ],
)
def test_dh1_wear_path_rejects_invalid_input(z, kwargs):
    with pytest.raises(ValueError, match="must be"):
        readiness.dh1_wear_path(z, **{"rate": 1e-3, **kwargs})


def test_path_window_is_a_copy_and_rejects_missing_wear():
    path = np.linspace(0.0, 0.1, 11)
    win = readiness.path_window(path, 10, 3)
    win[:] = 9.0
    assert path[-1] == 0.1
    path[5] = math.nan
    with pytest.raises(ValueError, match="non-finite"):
        readiness.path_window(path, 6, 3)
    with pytest.raises(ValueError, match="one-dimensional"):
        readiness.path_window(np.zeros((40, 2)), 10, 3)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_threshold_stability_non_finite_statistic_is_a_failed_evaluation(value):
    """-inf <= threshold is true, so without this rule a broken statistic would pass."""
    res = readiness.threshold_stability(lambda x: value, np.array([1.0]), 1.0, trials=4)
    assert (res["attempts"], res["evaluations"]) == (5, 0)
    assert (res["errors"], res["nonfinite"]) == (5, 5)
    assert res["n_pass"] == 0
    assert res["min"] is res["median"] is res["max"] is res["unperturbed"] is None
    json.dumps(res, allow_nan=False)


def test_threshold_stability_counts_mixed_failures():
    """Unperturbed value fine, then NaN, overflow, fine, fine: 5 attempts, 3 evaluations."""
    outcomes = iter([0.5, math.nan, OverflowError("too large"), 0.7, 0.6])

    def statistic(x):
        v = next(outcomes)
        if isinstance(v, Exception):
            raise v
        return v

    res = readiness.threshold_stability(statistic, np.array([1.0]), 1.0, trials=4)
    assert (res["attempts"], res["evaluations"]) == (5, 3)
    assert (res["errors"], res["nonfinite"]) == (2, 1)
    assert (res["min"], res["median"], res["max"]) == (0.5, 0.6, 0.7)
    assert res["unperturbed"] == 0.5
    assert res["n_pass"] == 3
    assert res["knife_edge"]  # some inputs pass, others cannot be evaluated


def test_threshold_stability_does_not_hide_programming_errors():
    with pytest.raises(KeyError):
        readiness.threshold_stability(lambda x: {}["typo"], np.array([1.0]), 1.0)


def test_threshold_stability_protects_the_callers_array():
    x = np.array([3.0, 1.0, 2.0])

    def smallest_after_sorting_in_place(v):
        v.sort()
        return v[0]

    readiness.threshold_stability(smallest_after_sorting_in_place, x, 5.0)
    assert x.tolist() == [3.0, 1.0, 2.0]


def test_threshold_stability_with_a_numpy_threshold_is_valid_json():
    res = readiness.threshold_stability(lambda x: x.sum(), np.array([1.0]), np.float64(1.0))
    assert json.loads(json.dumps(res, allow_nan=False)) == res


@pytest.mark.parametrize(
    ("x", "threshold", "kwargs", "match"),
    [
        ([], 1.0, {}, "x must be"),
        ([1.0, math.nan], 1.0, {}, "x must be"),
        ([0.0, 0.0], 1.0, {}, "x must be"),
        ([1.0], math.nan, {}, "threshold"),
        ([1.0], math.inf, {}, "threshold"),
        ([1.0], 1.0, {"rel": 0.0}, "rel"),
        ([1.0], 1.0, {"rel": -1e-13}, "rel"),
        ([1.0], 1.0, {"rel": math.nan}, "rel"),
        ([1.0], 1.0, {"trials": 0}, "trials"),
        ([1.0], 1.0, {"trials": -3}, "trials"),
        ([1.0], 1.0, {"trials": 2.5}, "trials"),
        ([1.0], 1.0, {"trials": True}, "trials"),
    ],
)
def test_threshold_stability_rejects_checks_that_check_nothing(x, threshold, kwargs, match):
    with pytest.raises(ValueError, match=match):
        readiness.threshold_stability(lambda v: 0.0, np.array(x), threshold, **kwargs)


def test_archived_dry_run_records_the_setup_defect():
    """The committed dry run (read only) holds the findings the documents quote."""
    root = Path(__file__).resolve().parents[1]
    res = json.loads((root / "docs/results/phase-d/r2-readiness/dry_run.json").read_text())
    for well, first_flag, credible_days in (("R0-102", 5, 2), ("P2-101", 8, 4)):
        inv = res[well]["base_invariance_d4_p2a"]
        assert not inv["all_identical"]
        assert inv["transformed"]["first_flag_day"] == first_flag
        assert inv["transformed"]["credible_days"] == credible_days
        assert inv["transformed"]["credible_days_from_first_flag"] == 0
        assert inv["transformed"]["alert_days"] == 0
        assert inv["reference"]["flag_days"] == 0
        assert inv["reference"]["alert_days"] > 0


def test_dry_run_script_never_overwrites_a_result(tmp_path):
    out = tmp_path / "dry_run.json"
    out.write_text("archived")
    script = Path(__file__).resolve().parents[1] / "scripts/phased/readiness_dry_run.py"
    run = subprocess.run(
        [sys.executable, str(script), str(out)], capture_output=True, text=True, check=False
    )
    assert run.returncode != 0
    assert "never overwritten" in run.stderr
    assert out.read_text() == "archived"


@pytest.mark.parametrize("bad", [math.nan, None, "False", np.inf])
@pytest.mark.parametrize("field", ["credible", "flag_phde", "alert_phde", "available"])
def test_invalid_indicator_is_not_evidence_of_agreement(field, bad):
    row = _out([_day(1)], assessments=[{"day": 1, "available": True}])
    if field == "credible":
        row["credible"][0] = bad
    elif field == "available":
        row["assessments"][0][field] = bad
    else:
        row["days"][0][field] = bad
    with pytest.raises(ValueError, match="event indicator"):
        readiness.dry_run_summary(row)
    with pytest.raises(ValueError, match="event indicator"):
        readiness.compare_consumers(row, row)


def test_invalid_identification_cannot_count_as_identified():
    row = _out([_day(1)])
    row["phase_d"] = {"option": "D2A", "failure": None, "days": [[1, np.nan, None]]}
    with pytest.raises(ValueError, match="event indicator"):
        readiness.dry_run_summary(row)


@pytest.mark.parametrize("bad", [math.nan, None, "False", 2])
def test_invalid_pass_predicate_is_rejected(bad):
    with pytest.raises(ValueError, match="event indicator"):
        readiness.threshold_stability(np.sum, np.ones(1), 0.5, passes=lambda v, t: bad)


def test_output_created_while_computing_is_preserved(tmp_path, monkeypatch):
    """Simulate a second writer after the early existence check, with no pump execution."""
    import runpy

    script = Path(__file__).resolve().parents[1] / "scripts/phased/readiness_dry_run.py"
    out = tmp_path / "result.json"
    monkeypatch.setattr(sys, "argv", [str(script), str(out)])
    main = runpy.run_path(str(script))["main"]
    scope = main.__globals__

    def fake_prior(name):
        out.write_text("other writer")
        return None

    class DummyWell:
        measurements = ()

    monkeypatch.setitem(scope, "arm_prior", fake_prior)
    monkeypatch.setitem(scope, "development_streams", lambda wid: None)
    monkeypatch.setitem(scope, "generate_well", lambda *args: DummyWell())
    monkeypatch.setitem(scope, "run_phase_d", lambda *args, **kwargs: _out([_day(1)]))
    monkeypatch.setitem(scope, "_ic2", lambda *args: {"knife_edge": False})
    monkeypatch.setattr(records, "generate_d4_well", lambda *args: (DummyWell(), (), None))
    inv = {"all_identical": True, "transformed": {"first_flag_day": None}}
    monkeypatch.setattr(readiness, "base_invariance", lambda *args, **kwargs: inv)
    with pytest.raises(SystemExit, match="never overwritten"):
        main()
    assert out.read_text() == "other writer"
