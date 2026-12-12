import json
import math
from dataclasses import replace

import numpy as np
import pytest

from pumpguard.cli import main
from pumpguard.hydraulics import solve_operating_point
from pumpguard.twin.advisor import AdvisorConfig, WorkoverAdvisor
from pumpguard.twin.decisions import DecisionLog, SimulatedOperator
from pumpguard.twin.economics import Economics
from pumpguard.twin.estimator import DriftMonitor, KalmanFilter, TwinEstimate, TwinEstimator
from pumpguard.twin.evaluation import MISMATCHED_PRIOR, evaluate_policies, write_comparison
from pumpguard.twin.plant import (
    EspPlant,
    EspSite,
    FleetPrior,
    PumpLife,
    SensorDrift,
    VibrationCalibration,
    _vibration_from_signal,
    vibration_calibration,
)
from pumpguard.twin.simulation import (
    Policy,
    TwinScenario,
    plot_twin_run,
    run_unit,
    write_timeline,
)
from pumpguard.units import m3s_to_bpd

NO_BEARING = PumpLife(0.0004, 1e6, 0.03)


def _run_estimator(drifts=(), days=300, seed=1, life=NO_BEARING):
    plant = EspPlant(seed=seed, first_life=life, drifts=drifts)
    est = TwinEstimator(plant.site, plant.prior, plant.calibration, trip_wear=plant.table.trip_wear)
    out = []
    for d in range(1, days + 1):
        plant.advance(d)
        out.append((plant.pump.wear, plant.pump.bearing, est.step(plant.measure(d))))
    return plant, out


def _estimate(**kw):
    base = {
        "day": 1,
        "wear": 0.0,
        "wear_sd": 0.002,
        "wear_rate_per_day": 0.0003,
        "wear_rate_sd": 1e-5,
        "bearing": 0.0,
        "bearing_sd": 0.005,
        "bearing_growth_per_day": 0.03,
        "bearing_growth_sd": 0.005,
        "residual_intake_bar": 0.0,
        "residual_discharge_bar": 0.0,
        "ewma_intake": 0.0,
        "ewma_discharge": 0.0,
        "flagged": (),
        "hydraulic_health": 1.0,
        "bearing_health": 1.0,
    }
    base.update(kw)
    return TwinEstimate(**base)


# --------------------------------------------------------------- economics


def test_economics_margin_and_intervention_cost():
    e = Economics()
    assert e.net_usd_per_liquid_bbl == pytest.approx(0.5 * (70 - 15))
    assert e.intervention_cost_usd(False, 1000) == pytest.approx(150_000 + 5 * 1000 * 27.5)
    assert e.intervention_cost_usd(True, 1000) == pytest.approx(250_000 + 20 * 1000 * 27.5)
    with pytest.raises(ValueError, match="water_cut"):
        Economics(water_cut=1.0)
    with pytest.raises(ValueError, match="failure_downtime"):
        Economics(failure_downtime_days=1)


# ------------------------------------------------------------------ plant


def test_worn_pump_scales_every_stage_head():
    site = EspSite()
    worn = site.worn_pump(0.2)
    assert worn.head_m(0.001, 3500) == pytest.approx(0.8 * site.pump.head_m(0.001, 3500))
    with pytest.raises(ValueError, match="wear"):
        site.worn_pump(1.0)


def test_production_table_matches_solver_and_falls_with_wear():
    site = EspSite()
    plant = EspPlant(site, seed=0)
    table = plant.table
    direct = solve_operating_point(site.pump, site.well, site.speed_rpm)
    assert table.new_flow_bpd == pytest.approx(m3s_to_bpd(direct.operating_point.flow_m3_s))
    running = table.flow_bpd[table.flow_bpd > 0]
    assert np.all(np.diff(running) < 0)
    assert float(table.flow_at(table.trip_wear)) < table.underload_bpd
    assert table.underload_bpd == pytest.approx(0.4 * table.new_flow_bpd)


def test_vibration_calibration_is_monotone_and_matches_signal_path():
    cal = vibration_calibration(3500.0, 7)
    assert np.all(np.diff(cal.mean) >= 0)
    assert cal.mean[-1] > 20 * cal.mean[0]
    values = [_vibration_from_signal(0.5, 3500.0, 7, seed) for seed in range(100, 106)]
    assert abs(np.mean(values) - float(cal.mean_at(0.5))) < 3 * cal.std_at(0.5)
    assert cal.slope_at(0.5) > 0


def test_plant_is_reproducible_and_bearing_grows_exponentially():
    life = PumpLife(0.0003, 10.0, 0.04)
    a, b = EspPlant(seed=3, first_life=life), EspPlant(seed=3, first_life=life)
    for d in range(1, 41):
        a.advance(d)
        b.advance(d)
    assert a.measure(40) == b.measure(40)
    # onset on day 10 at 0.05, then 30 multiplications by exp(0.04)
    assert a.pump.bearing == pytest.approx(0.05 * math.exp(0.04 * 30))
    assert a.pump.wear == pytest.approx(40 * 0.0003, rel=0.1)


def test_drift_bias_is_linear_and_ends_when_cleared():
    plant = EspPlant(seed=0, drifts=(SensorDrift("discharge", 10, 0.05),))
    assert plant.drift_bias("discharge", 9) == 0.0
    assert plant.drift_bias("discharge", 30) == pytest.approx(1.0)
    assert plant.drift_bias("intake", 30) == 0.0
    plant.clear_sensor("discharge", 31)
    assert plant.drift_bias("discharge", 40) == 0.0
    with pytest.raises(ValueError, match="sensor"):
        SensorDrift("temperature", 0, 1.0)  # type: ignore[arg-type]


def test_replace_pump_resets_state_and_failure_reasons():
    plant = EspPlant(seed=0, first_life=PumpLife(0.0, 0.0, 0.2))
    day = 0
    while plant.failure() is None:
        day += 1
        plant.advance(day)
    assert plant.failure() == "bearing failure"
    plant.replace_pump(day)
    assert plant.pump.index == 1
    assert plant.pump.bearing == 0
    assert plant.pump.wear == 0
    worn = EspPlant(seed=0, first_life=PumpLife(0.01, 1e6, 0.03))
    for d in range(1, 80):
        worn.advance(d)
    assert worn.failure() == "underload trip (worn stages)"


# --------------------------------------------------------------- estimator


def test_kalman_filter_matches_conjugate_posterior():
    rng = np.random.default_rng(0)
    p0, r, truth = 4.0, 0.25, 1.3
    kf = KalmanFilter(np.array([0.0]), np.array([[p0]]))
    zs = truth + math.sqrt(r) * rng.standard_normal(50)
    for z in zs:
        kf.predict(np.eye(1), np.zeros((1, 1)))
        kf.update(float(z), np.array([1.0]), r)
    post_var = 1.0 / (1.0 / p0 + zs.size / r)
    assert kf.P[0, 0] == pytest.approx(post_var)
    assert kf.x[0] == pytest.approx(post_var * zs.sum() / r)


def test_wear_and_bearing_estimates_track_hidden_truth():
    _, out = _run_estimator(life=PumpLife(0.0004, 120.0, 0.03), days=200)
    for wear, _bearing, est in out[30:]:
        assert abs(est.wear - wear) < 4 * est.wear_sd + 0.002
    late = [(b, e) for _, b, e in out if b > 0.2]
    assert late
    assert all(abs(e.bearing - b) < 0.1 for b, e in late)
    assert out[0][2].health == pytest.approx(min(out[0][2].hydraulic_health, 1.0))


def test_drift_monitor_threshold_and_alarm():
    m = DriftMonitor(lam=0.1, limit=4.0, persistence=3)
    assert m.threshold == pytest.approx(4 * math.sqrt(0.1 / 1.9))
    assert not any(m.update(0.0) for _ in range(100))
    days = next(i for i in range(1, 100) if m.update(2.0))
    assert 8 <= days <= 12  # EWMA of a step of 2 crosses 0.918 after ~6 days, +2 persistence
    m.reset()
    assert not m.alarm
    with pytest.raises(ValueError, match="lam"):
        DriftMonitor(lam=0)


@pytest.mark.parametrize(
    ("sensor", "rate"), [("discharge", 0.02), ("intake", 0.03), ("flow", 0.0005)]
)
def test_drifting_sensor_is_flagged_and_isolated(sensor, rate):
    _, out = _run_estimator(drifts=(SensorDrift(sensor, 100, rate),), seed=1)
    flagged = [(i + 1, e.flagged) for i, (_, _, e) in enumerate(out) if e.flagged]
    assert flagged, "drift was not detected"
    day, who = flagged[0]
    assert who == (sensor,)
    assert 100 < day < 200


def test_no_false_alarm_without_drift():
    _, out = _run_estimator(days=365, seed=2)
    assert not any(e.flagged for _, _, e in out)


def test_flagged_gauge_is_replaced_by_model_in_wear_filter():
    plant, out = _run_estimator(drifts=(SensorDrift("discharge", 50, 0.05),), days=250)
    wear, _, est = out[-1]
    assert est.flagged == ("discharge",)
    assert plant.drift_bias("discharge", 250) == pytest.approx(10.0)
    assert abs(est.wear - wear) < 0.01  # a 10 bar bias alone would shift wear by ~0.06


# ---------------------------------------------------------------- advisor


def _advisor():
    plant = EspPlant(seed=0)
    return WorkoverAdvisor(plant.table, Economics(), FleetPrior(), AdvisorConfig(seed=1))


def test_advisor_keeps_new_pump_running_and_rate_now_is_analytic():
    adv = _advisor().advise(day=1, age_days=0, cost_so_far_usd=0.0, est=_estimate())
    assert not adv.recommend_workover
    e = Economics()
    q_new = _advisor().table.new_flow_bpd
    assert adv.rate_if_pulled_now_usd_day == pytest.approx(
        e.intervention_cost_usd(False, q_new) / e.planned_downtime_days
    )
    assert adv.failure_prob_30d < 0.1


def test_advisor_recommends_pull_for_a_failing_bearing():
    est = _estimate(wear=0.08, bearing=0.85, bearing_sd=0.02, bearing_growth_per_day=0.03)
    adv = _advisor().advise(day=250, age_days=250, cost_so_far_usd=500_000.0, est=est)
    assert adv.recommend_workover
    assert adv.failure_prob_30d > 0.5
    assert adv.rate_at_best_usd_day < adv.rate_run_to_failure_usd_day
    assert "pulling now" in adv.reason
    with pytest.raises(ValueError, match="horizon"):
        AdvisorConfig(horizon_days=10)


# -------------------------------------------------------------- decisions


def test_decision_log_roundtrip_and_rules(tmp_path):
    log = DecisionLog()
    rec = log.recommend(5, "workover", "ESP #0", "pull it", failure_prob_30d=0.4)
    assert rec.id == "R0001"
    assert log.pending() == [rec]
    op = SimulatedOperator()
    dec = op.decide(log, rec)
    assert dec.approved
    assert dec.operator == "simulated operator"
    assert dec.decided_at.startswith("2026-01-06T08:00")
    with pytest.raises(ValueError, match="already decided"):
        log.decide(rec, False, "Ana", "2026-01-07T09:00:00")
    rec2 = log.recommend(6, "recalibrate", "discharge", "check it")
    with pytest.raises(ValueError, match="name"):
        log.decide(rec2, True, " ", "2026-01-07T09:00:00")
    with pytest.raises(ValueError, match="isoformat"):
        log.decide(rec2, True, "Ana", "yesterday")
    log.decide(rec2, False, "Ana", "2026-01-07T09:00:00", "gauge checked on site, fine")
    back = DecisionLog.read_jsonl(log.write_jsonl(tmp_path / "log.jsonl"))
    assert back.records() == log.records()
    assert [r["type"] for r in back.records()] == [
        "recommendation", "decision", "recommendation", "decision"
    ]  # fmt: skip


# ------------------------------------------------------------- simulation


def test_policy_validation():
    assert Policy("fixed", 90).name == "fixed_90d"
    with pytest.raises(ValueError, match="interval_days"):
        Policy("fixed")
    with pytest.raises(ValueError, match="interval_days"):
        Policy("twin", 30)


@pytest.fixture(scope="module")
def story_runs():
    sc = TwinScenario.story()
    return sc, {
        p.name: run_unit(sc, p, record=True) for p in (Policy("twin"), Policy("run_to_failure"))
    }


def test_story_twin_pulls_before_failure_and_flags_gauge(story_runs):
    _, runs = story_runs
    twin, rtf = runs["twin"], runs["run_to_failure"]
    assert rtf.failures == 1
    assert twin.failures == 0
    assert twin.planned_workovers == 1
    fail_day = next(e["day"] for e in rtf.events if e["event"] == "failure")
    pull_day = next(e["day"] for e in twin.events if e["event"] == "planned_workover")
    assert pull_day < fail_day
    assert any(e["event"] == "sensor_flag" and e["sensor"] == "discharge" for e in twin.events)
    kinds = [r.kind for r in twin.log.recommendations]
    # gauge check first, then a hydraulic inspection on the first pump, then the pull
    assert kinds[:3] == ["recalibrate", "hydraulic_inspection", "workover"]
    assert twin.inspections >= 1
    assert twin.total_cost_usd < rtf.total_cost_usd


def test_cost_accounting_identity(story_runs):
    sc, runs = story_runs
    q_new = EspPlant(sc.site, sc.prior).table.new_flow_bpd
    net = sc.economics.net_usd_per_liquid_bbl
    for r in runs.values():
        assert r.lost_production_usd == pytest.approx((q_new * sc.days - r.produced_bbl) * net)
        expected = (
            r.planned_workovers * sc.economics.planned_workover_usd
            + r.failures * (sc.economics.planned_workover_usd + sc.economics.failure_extra_usd)
            + r.inspections * sc.economics.inspection_usd
        )
        assert r.intervention_usd == pytest.approx(expected)
        assert len(r.timeline) == sc.days


def test_common_random_numbers_across_policies():
    sc = replace(TwinScenario(), days=60, unit=3)
    a = run_unit(sc, Policy("run_to_failure"), record=True)
    b = run_unit(sc, Policy("fixed", 365), record=True)
    assert a.timeline == b.timeline


def test_timeline_export_and_plot(story_runs, tmp_path):
    sc, runs = story_runs
    path = write_timeline(sc, runs["twin"], tmp_path / "tl.json")
    doc = json.loads(path.read_text())
    assert doc["synthetic"] is True
    assert "not for operational" in doc["disclaimer"]
    assert len(doc["days"]) == sc.days
    assert doc["schema_version"] == 3
    assert doc["estimator"] == "phde"
    assert {"measured", "phde", "kalman"} <= set(doc["days"][10])
    assert {"measured", "phde", "estimate"} <= set(doc["days"][40])
    assert all("truth" not in d for d in doc["days"])
    assert len(doc["truth"]["days"]) == sc.days
    assert doc["truth"]["summary"] == runs["twin"].summary()
    assert doc["decisions"][0]["type"] == "recommendation"
    fig = plot_twin_run(runs["twin"])
    assert len(fig.axes) == 4
    with pytest.raises(ValueError, match="record=True"):
        write_timeline(sc, run_unit(replace(sc, days=5), Policy("run_to_failure")), tmp_path / "x")


def test_signal_vibration_mode_runs():
    sc = replace(TwinScenario.story(days=20), vibration_mode="signal")
    r = run_unit(sc, Policy("twin"), record=True)
    assert len(r.timeline) == 20
    with pytest.raises(ValueError, match="vibration_mode"):
        EspPlant(vibration_mode="laser")  # type: ignore[arg-type]


# ------------------------------------------------------------- evaluation


def test_evaluate_policies_small_fleet(tmp_path):
    res = evaluate_policies(n_units=3, days=200, intervals=(90,), n_boot=200)
    assert set(res.comparison["policy"]) == {"twin", "twin_kalman", "run_to_failure", "fixed_90d"}
    assert res.best_fixed == "fixed_90d"
    row = res.comparison.set_index("policy").loc["run_to_failure"]
    assert row["ci_low"] <= row["saving_per_year"] <= row["ci_high"]
    md = res.to_markdown()
    assert "synthetic" in md
    assert "hindsight" in md
    paths = write_comparison(res, tmp_path)
    assert json.loads(paths["json"].read_text())["synthetic"] is True
    with pytest.raises(ValueError, match="n_units"):
        evaluate_policies(n_units=1)


# -------------------------------------------------------------------- CLI


def test_cli_twin_run_and_evaluate(tmp_path, capsys):
    out = tmp_path / "run"
    assert main(["twin", "run", "--days", "40", "--out", str(out), "--no-plot"]) == 0
    assert (out / "twin_timeline.json").exists()
    assert (out / "decision_log.jsonl").exists()
    assert main(["twin", "run", "--days", "30", "--policy", "fixed", "--interval", "20",
                 "--drift", "intake", "5", "0.05", "--out", str(out)]) == 0  # fmt: skip
    assert (out / "twin_run.png").exists()
    assert "planned_workover" in capsys.readouterr().out
    ev = tmp_path / "ev"
    assert main(["twin", "evaluate", "--units", "2", "--years", "0.3", "--intervals", "60",
                 "--n-boot", "100", "--out", str(ev)]) == 0  # fmt: skip
    assert (ev / "twin_policy_report.md").exists()


def test_vibration_calibration_validates_inputs():
    cal = VibrationCalibration.build(3500.0, 7, severities=(0.0, 0.5, 1.0), n_seeds=3)
    assert cal.severity.shape == (3,)
    assert np.all(cal.std >= 0.05)


def test_mismatched_prior_reaches_twin_only():
    res = evaluate_policies(n_units=2, days=120, intervals=(60,), n_boot=50,
                            twin_prior=MISMATCHED_PRIOR)  # fmt: skip
    assert not res.twin_prior_matches
    assert "wrong on purpose" in res.to_markdown()
    sc = replace(TwinScenario(days=10), twin_prior=MISMATCHED_PRIOR)
    assert sc.assumed_prior is MISMATCHED_PRIOR
    assert res.twin_prior == "mismatched"


def test_independent_prior_is_the_default_and_oracle_only_explicit():
    """A5 (D-35 section 3.3): no implicit fallback from the twin to the simulator's prior."""
    from pumpguard.twin.a4_prior import A4_INDEPENDENT_PRIOR

    sc = TwinScenario()
    assert sc.twin_prior == A4_INDEPENDENT_PRIOR
    assert sc.assumed_prior == A4_INDEPENDENT_PRIOR
    assert sc.assumed_prior != sc.prior
    for name in ("story", "wear", "drift", "bearing"):
        assert TwinScenario.named(name, days=10).assumed_prior == A4_INDEPENDENT_PRIOR
    oracle = replace(sc, twin_prior=sc.prior)  # the oracle prior only as an explicit argument
    assert oracle.assumed_prior is sc.prior
    with pytest.raises(TypeError, match="no fallback"):
        TwinScenario(twin_prior=None)  # type: ignore[arg-type]


# Each committed viewer file and the `pumpguard twin run` arguments that produce it.
WEB_RUNS = [
    ("twin_timeline.json", "story", 365, {}),
    ("case_wear.json", "wear", 200, {}),
    ("case_drift.json", "drift", 160, {}),
    (
        "case_bearing.json",
        "bearing",
        200,
        {"vibration_mode": "signal", "vibration_outages": ((120, 134),)},
    ),
]


@pytest.mark.parametrize(("filename", "scenario", "days", "kwargs"), WEB_RUNS)
def test_web_viewer_data_matches_generator(filename, scenario, days, kwargs):
    """The committed timelines for the 3D viewer must be what `twin run` produces."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "web" / "data" / filename
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["synthetic"] is True
    assert doc["schema_version"] == 3
    assert doc["scenario"]["name"] == scenario
    sc = TwinScenario.named(scenario, days=days, **kwargs)
    fresh = run_unit(sc, Policy("twin"), record=True)
    assert doc["truth"]["summary"] == fresh.summary()
    assert doc["events"] == fresh.events
    assert path.stat().st_size < 1024 * 1024  # pre-commit large-file limit


def test_web_viewer_run_list_matches_committed_files():
    """Every run in the viewer's selector exists, and every committed run is selectable."""
    import re
    from pathlib import Path

    web = Path(__file__).resolve().parents[1] / "web"
    main_js = (web / "js" / "main.js").read_text(encoding="utf-8")
    listed = set(re.findall(r'file: "data/([\w.]+\.json)"', main_js))
    assert listed == {f for f, *_ in WEB_RUNS}
    assert all((web / "data" / f).is_file() for f in listed)
