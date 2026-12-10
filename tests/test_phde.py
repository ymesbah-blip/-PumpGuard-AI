"""Pump Health & Degradation Engine (PHDE): focused regression tests (synthetic)."""

import json
import math
from dataclasses import replace

import numpy as np
import pytest

from pumpguard.cli import SCENARIO_CHOICES, main
from pumpguard.twin.advisor import AdvisorConfig, DegradationBelief, WorkoverAdvisor
from pumpguard.twin.economics import Economics
from pumpguard.twin.phde import PhdeConfig, PhdeEngine, robust_trend
from pumpguard.twin.plant import EspPlant, FleetPrior, PumpLife, SensorDrift
from pumpguard.twin.simulation import SCENARIOS, Policy, TwinScenario, run_unit, write_timeline
from pumpguard.twin.validation import (
    ENGINES,
    EVAL_SEED_BASE,
    WearAlertRule,
    case_well,
    evaluate_engines,
    write_engine_comparison,
)

NO_DEFECT = 1e6


def _engine(life, drifts=(), outages=(), seed=3, mode="surrogate", config=None):
    plant = EspPlant(
        seed=seed, first_life=life, drifts=drifts, vibration_outages=outages, vibration_mode=mode
    )
    eng = PhdeEngine(
        plant.site, plant.prior, plant.calibration, trip_wear=plant.table.trip_wear, config=config
    )
    return plant, eng


def _run(plant, eng, days, start=1):
    out = []
    for d in range(start, start + days):
        plant.advance(d)
        out.append((plant.pump.wear, plant.pump.bearing, eng.step(plant.measure(d))))
    return out


# ------------------------------------------------------------ robust trend


def test_robust_trend_recovers_a_line_and_ignores_outliers():
    t = np.arange(40.0)
    y = 0.01 + 0.0005 * t
    tr = robust_trend(t, y, t_ref=50.0, noise_sd=0.001)
    assert tr.slope == pytest.approx(0.0005)
    assert tr.level == pytest.approx(0.01 + 0.0005 * 50)
    assert tr.scatter == pytest.approx(0.0, abs=1e-12)
    assert tr.level_sd > 0  # never below the stated measurement noise
    y_bad = y.copy()
    y_bad[[5, 17, 30]] += 0.2  # three gross outliers
    assert robust_trend(t, y_bad, 50.0).slope == pytest.approx(0.0005, rel=0.05)
    with pytest.raises(ValueError, match="at least 3"):
        robust_trend(t[:2], y[:2], 1.0)
    with pytest.raises(ValueError, match="distinct"):
        robust_trend(np.ones(5), y[:5], 1.0)


def test_config_validation():
    with pytest.raises(ValueError, match="min_history_obs"):
        PhdeConfig(min_history_obs=2)
    with pytest.raises(ValueError, match="detect_k"):
        PhdeConfig(detect_k=6)
    with pytest.raises(ValueError, match="inspection"):
        PhdeConfig(inspection_thresholds=(1.5,))
    with pytest.raises(ValueError, match="alert_below"):
        PhdeConfig(alert_below=80.0)


# ------------------------------------------------------- insufficient history


def test_insufficient_history_is_reported_not_guessed():
    cfg = PhdeConfig()
    plant, eng = _engine(PumpLife(0.0004, NO_DEFECT, 0.03))
    out = _run(plant, eng, 30)
    first = out[0][2]
    assert first.hydraulic.status == "insufficient_history"
    assert first.hydraulic.excluded_reason.startswith("start-up")
    assert first.hydraulic.readings == {"flow": "not_used", "intake": "not_used",
                                        "discharge": "not_used"}  # fmt: skip
    assert first.bearing.status == "insufficient_history"
    assert first.health.phi is None
    assert first.health.status == "unknown"
    assert first.belief is None
    assert not first.ready
    # the first ready day needs min_history_obs readings after the start-up exclusion
    ready = next(a for _, _, a in out if a.ready)
    assert ready.day == cfg.startup_exclusion_days + cfg.min_history_obs
    assert ready.hydraulic.n_obs == cfg.min_history_obs
    assert ready.hydraulic.swi is not None
    assert ready.health.complete


def test_no_advice_or_rul_before_minimum_history():
    sc = TwinScenario.named("healthy", days=25)
    res = run_unit(sc, Policy("twin"), record=True)
    advised = [r["day"] for r in res.timeline if "advice" in r]
    assert advised
    assert min(advised) >= PhdeConfig().startup_exclusion_days + PhdeConfig().min_history_obs
    early = res.timeline[3]
    assert early["phde"]["hydraulic"]["status"] == "insufficient_history"
    assert "trend_deficit" not in early["phde"]["hydraulic"]  # absent = unknown, not zero


# ----------------------------------------------------------- hydraulics


def test_head_deficit_evidence_and_stage_wear_index():
    plant, eng = _engine(PumpLife(0.0006, NO_DEFECT, 0.03))
    out = _run(plant, eng, 200)
    wear, _, a = out[-1]
    h = a.hydraulic
    assert h.status == "ok"
    assert h.head_residual_m == pytest.approx(h.measured_head_m - h.expected_head_m)
    assert h.head_deficit == pytest.approx(
        (h.expected_head_m - h.measured_head_m) / h.expected_head_m
    )
    assert abs(h.trend_deficit - wear) < 4 * h.trend_deficit_sd + 0.003
    assert h.wear_rate_per_day == pytest.approx(0.0006, rel=0.25)
    assert h.swi == pytest.approx(100 * h.trend_deficit / plant.table.trip_wear)
    assert h.n_obs <= PhdeConfig().trend_window_days
    assert a.health.limiting == "pump_stages"
    assert a.health.phi == pytest.approx(100 - h.swi)
    kinds = [f["kind"] for _, _, x in out for f in x.findings]
    assert kinds == ["hydraulic_inspection", "hydraulic_inspection"]  # at 5 % then 10 %
    first = next(x for _, _, x in out if x.findings)
    assert first.findings[0]["threshold"] == 0.05
    assert first.hydraulic.trend_deficit - 2 * first.hydraulic.trend_deficit_sd >= 0.05


def test_drifting_gauge_is_substituted_and_raises_no_wear_finding():
    drift = SensorDrift("discharge", 60, -0.03)
    plant, eng = _engine(PumpLife(0.0001, NO_DEFECT, 0.03), drifts=(drift,))
    out = _run(plant, eng, 250)
    flagged_day = next(a.day for _, _, a in out if a.flagged)
    checks = [f for _, _, a in out for f in a.findings]
    assert [f["kind"] for f in checks] == ["sensor_check"]
    assert checks[0]["sensor"] == "discharge"
    assert flagged_day > drift.start_day
    wear, _, a = out[-1]
    h = a.hydraulic
    assert h.readings["discharge"] == "substituted"
    assert a.sensors["discharge"].status == "suspect"
    assert a.sensors["discharge"].use == "substituted"
    assert a.sensors["intake"].status == "credible"
    assert a.sensors["discharge"].match_scores["discharge"] > 0.9
    # the raw head deficit carries the drift (about 5 bar = 5 % of head); PHDE does not
    assert h.head_deficit_raw - h.head_deficit > 0.03
    assert abs(h.trend_deficit - wear) < 0.006
    # the ablation without sensor validation reads the drift as wear
    plant2, raw = _engine(PumpLife(0.0001, NO_DEFECT, 0.03), drifts=(drift,),
                          config=PhdeConfig(validate_sensors=False))  # fmt: skip
    out2 = _run(plant2, raw, 250)
    assert out2[-1][2].hydraulic.trend_deficit - wear > 0.03
    assert any(f["kind"] == "hydraulic_inspection" for _, _, x in out2 for f in x.findings)


def test_flagged_flowmeter_excludes_the_hydraulic_reading():
    plant, eng = _engine(
        PumpLife(0.0002, NO_DEFECT, 0.03), drifts=(SensorDrift("flow", 40, 0.002),), seed=5
    )
    out = _run(plant, eng, 160)
    a = out[-1][2]
    assert "flow" in a.flagged
    assert a.hydraulic.readings == {"flow": "excluded", "intake": "excluded",
                                    "discharge": "excluded"}  # fmt: skip
    assert a.hydraulic.excluded_reason.startswith("flowmeter")
    assert a.sensors["flow"].use == "excluded"


def test_recalibration_ends_substitution_for_new_readings():
    plant, eng = _engine(PumpLife(0.0001, NO_DEFECT, 0.03),
                         drifts=(SensorDrift("discharge", 30, -0.05),))  # fmt: skip
    out = _run(plant, eng, 80)
    flag = next(a.day for _, _, a in out if a.flagged)
    plant.clear_sensor("discharge", 81)
    eng.sensor_cleared("discharge", 81)
    after = _run(plant, eng, 10, start=81)[-1][2]
    assert not after.flagged
    assert after.hydraulic.readings["discharge"] == "used"
    assert eng._use("discharge", flag) == "substituted"  # history stays substituted


# --------------------------------------------------------------- bearings


def test_bearing_defect_is_detected_with_growth_and_feature_contribution():
    plant, eng = _engine(PumpLife(0.0002, 60.0, 0.03))
    out = _run(plant, eng, 140)
    before = out[50][2].bearing
    assert before.status == "not_detected"
    assert before.bdi == 0.0
    assert before.damage_sd == pytest.approx(eng.detection_limit / 2)
    _, b_true, a = out[-1]
    b = a.bearing
    assert b.status == "detected"
    assert 60 <= b.onset_day <= 85
    assert b.growth_source == "trend"
    assert b.growth_per_day == pytest.approx(0.03, rel=0.2)
    assert abs(b.damage - b_true) < 4 * b.damage_sd + 0.02
    assert b.features["env_bpfo_ratio"].contribution == pytest.approx(1.0)
    assert b.features["env_bpfo_ratio"].z > 3
    assert a.health.limiting == "motor_bearings"


def test_missing_vibration_never_reads_as_a_healthy_bearing():
    # no reading at all for the first 60 days: the bearing is unknown, not healthy
    plant, eng = _engine(PumpLife(0.0002, 30.0, 0.03), outages=((1, 60),))
    out = _run(plant, eng, 60)
    a = out[-1][2]
    assert a.bearing.status == "insufficient_history"
    assert a.bearing.bdi is None
    assert a.health.status == "unknown"
    assert not a.health.complete
    assert "upper bound" in a.health.note
    assert a.belief.bearing_onset_window_days == pytest.approx(a.age_days)

    # a defect seen, then the channel goes silent: projected, then unavailable
    plant, eng = _engine(PumpLife(0.0002, 40.0, 0.03), outages=((100, 125),))
    out = _run(plant, eng, 125)
    seen = out[98][2].bearing
    assert seen.status == "detected"
    projected = out[105][2].bearing
    assert projected.status == "projected"
    assert projected.days_since_reading == 7
    assert projected.damage > seen.damage
    assert projected.damage_sd > seen.damage_sd
    gone = out[-1][2]
    assert gone.bearing.status == "unavailable"
    assert gone.bearing.bdi is None
    assert gone.health.limiting == "motor_bearings"  # the projection still counts
    assert gone.health.status != "normal"
    assert "no vibration data" in gone.health.note
    assert gone.belief.bearing > seen.damage


def test_silent_channel_widens_the_failure_forecast():
    plant = EspPlant(seed=0)
    adv = WorkoverAdvisor(plant.table, Economics(), FleetPrior(), AdvisorConfig(seed=2))
    seen = DegradationBelief(0.02, 0.002, 0.0002, 0.00005, 0.0, 0.02, 0.03, 0.009)
    blind = replace(seen, bearing_onset_window_days=400.0)
    assert adv.advise(100, 100, 0.0, blind).failure_prob_horizon > (
        adv.advise(100, 100, 0.0, seen).failure_prob_horizon + 0.1
    )


def test_signal_mode_supplies_all_features_and_bpfi_is_a_cross_check():
    plant, eng = _engine(PumpLife(0.0002, 5.0, 0.04), mode="signal")
    out = _run(plant, eng, 40)
    b = out[-1][2].bearing
    assert set(b.supplied) == {"env_bpfo_ratio", "rms", "kurtosis", "env_bpfi_ratio"}
    responsive = {k for k, f in b.features.items() if f.responsive}
    assert responsive == {"env_bpfo_ratio", "rms", "kurtosis"}
    assert sum(f.contribution for f in b.features.values()) == pytest.approx(1.0)
    assert b.features["env_bpfi_ratio"].contribution == 0.0
    assert b.features["env_bpfi_ratio"].damage_obs is None
    assert "BPFI" in b.cross_check
    assert b.status == "detected"


# ------------------------------------------------------------ replacement


def test_pump_replacement_resets_the_assessment():
    plant, eng = _engine(PumpLife(0.0006, 40.0, 0.03))
    out = _run(plant, eng, 120)
    assert out[-1][2].hydraulic.status == "ok"
    assert out[-1][2].bearing.status == "detected"
    plant.replace_pump(126)
    eng.new_pump(126)
    after = _run(plant, eng, 6, start=126)
    a = after[1][2]
    assert a.age_days == 1
    assert a.hydraulic.status == "insufficient_history"
    assert a.bearing.status == "insufficient_history"  # 2 readings on the new pump
    assert a.health.phi is None
    assert a.belief is None
    later = after[-1][2]
    assert later.bearing.status == "not_detected"  # the old pump's defect is not carried over
    assert later.bearing.onset_day is None
    assert later.hydraulic.status == "insufficient_history"


def test_replacement_in_a_run_restarts_history_and_inspection_thresholds():
    sc = TwinScenario.named("wear", days=330)
    res = run_unit(sc, Policy("twin"), record=True)
    installs = [e["day"] for e in res.events if e["event"] == "install"]
    assert len(installs) == 2
    first_day_new = next(r for r in res.timeline if r["day"] == installs[1])
    assert first_day_new["phde"]["hydraulic"]["status"] == "insufficient_history"
    findings = [e for e in res.events if e["event"] == "hydraulic_finding"]
    assert [f["threshold"] for f in findings] == [0.05, 0.05]  # once per pump
    assert findings[1]["day"] > installs[1]


# ------------------------------------------------------- RUL and horizon


def test_forecast_beyond_the_horizon_is_reported_explicitly():
    plant = EspPlant(seed=0)
    adv = WorkoverAdvisor(plant.table, Economics(), FleetPrior(onset_mean_days=5000),
                          AdvisorConfig(seed=1))  # fmt: skip
    healthy = DegradationBelief(0.01, 0.002, 0.0001, 0.00002, 0.0, 0.01, 0.03, 0.009)
    a = adv.advise(30, 30, 0.0, healthy)
    assert a.rul_beyond_horizon
    assert a.median_days_to_failure is None
    assert a.rul_high_days is None
    assert a.operational_at_horizon >= 0.5
    assert a.limiting_mode is None
    assert "beyond the 365-day forecast horizon" in a.rul_text()

    failing = DegradationBelief(0.05, 0.003, 0.0002, 0.00003, 0.4, 0.02, 0.03, 0.003)
    f = adv.advise(200, 200, 0.0, failing)
    assert not f.rul_beyond_horizon
    assert f.rul_low_days <= f.median_days_to_failure <= f.rul_high_days
    assert f.limiting_mode == "bearing failure"
    assert dict(f.mode_shares)["bearing failure"] > 0.9
    assert "80% prediction interval" in f.rul_text()
    assert "bearing failure" in f.rul_text()


def test_wear_limited_forecast_names_the_underload_trip():
    plant = EspPlant(seed=0)
    adv = WorkoverAdvisor(plant.table, Economics(), FleetPrior(onset_mean_days=1e5),
                          AdvisorConfig(seed=1))  # fmt: skip
    worn = DegradationBelief(0.35, 0.005, 0.0008, 0.00005, 0.0, 0.01, 0.03, 0.009)
    a = adv.advise(300, 300, 0.0, worn)
    assert a.limiting_mode == "underload trip"
    assert a.median_days_to_failure < 150


# -------------------------------------------------- the two acceptance cases


def test_wear_case_recommends_hydraulic_inspection_with_traceable_evidence():
    res = run_unit(TwinScenario.named("wear", days=200), Policy("twin"), record=True)
    recs = res.log.recommendations
    assert recs[0].kind == "hydraulic_inspection"
    ev = recs[0].evidence
    assert ev["component"] == "pump"
    assert ev["sensors_credible"] is True
    assert ev["head_deficit_trend"] - 2 * ev["head_deficit_trend_sd"] >= 0.05
    assert ev["measured_head_m"] < ev["expected_head_m"]
    assert abs(ev["ewma_discharge_sigma"]) <= ev["limit_sigma"]
    assert not any(r.kind == "recalibrate" for r in recs)
    done = next(e for e in res.events if e["event"] == "hydraulic_inspection")
    assert done["recommendation"] == recs[0].id
    assert "confirms" in done["finding"]
    day = next(r for r in res.timeline if r["day"] == recs[0].day)
    assert day["phde"]["sensors"]["discharge"]["status"] == "credible"


def test_drift_case_recommends_a_sensor_check_not_a_hydraulic_inspection():
    res = run_unit(TwinScenario.named("drift", days=200), Policy("twin"), record=True)
    kinds = [r.kind for r in res.log.recommendations]
    assert kinds == ["recalibrate"]
    ev = res.log.recommendations[0].evidence
    assert ev["component"] == "discharge_gauge"
    assert ev["phde_use"] == "substituted"
    assert abs(ev["ewma_sigma"]) > ev["limit_sigma"]
    assert ev["residual_bar"] < 0  # reads low against the tubing model
    assert ev["fault_match"]["discharge"] == max(ev["fault_match"].values())
    assert res.inspections == 0


# ------------------------------------------------------ engine selection


def test_kalman_benchmark_stays_selectable(tmp_path):
    sc = TwinScenario.named("bearing", days=120, estimator="kalman")
    res = run_unit(sc, Policy("twin"), record=True)
    assert "phde" not in res.timeline[50]
    assert "estimate" in res.timeline[50]
    doc = json.loads(write_timeline(sc, res, tmp_path / "k.json").read_text())
    assert doc["estimator"] == "kalman"
    assert doc["phde_reference"] is None
    k2 = run_unit(TwinScenario.named("bearing", days=120), Policy("twin_kalman"))
    assert k2.policy == "twin_kalman"
    assert k2.inspections == 0
    with pytest.raises(ValueError, match="estimator"):
        TwinScenario(estimator="oracle")  # type: ignore[arg-type]


def test_named_scenarios_and_cli_choices_agree():
    assert SCENARIO_CHOICES == SCENARIOS
    for name in SCENARIOS:
        assert TwinScenario.named(name, days=5).name == name
    with pytest.raises(ValueError, match="unknown scenario"):
        TwinScenario.named("volcano")
    assert TwinScenario.named("drift").drifts[0].rate_per_day < 0


def test_inspection_economics_validation():
    with pytest.raises(ValueError, match="inspection"):
        Economics(inspection_downtime_days=2.0)


def test_timeline_v2_header_and_compact_days(tmp_path):
    sc = TwinScenario.named("story", days=60, vibration_outages=((40, 45),))
    res = run_unit(sc, Policy("twin"), record=True)
    doc = json.loads(write_timeline(sc, res, tmp_path / "t.json").read_text())
    ref = doc["phde_reference"]
    assert ref["ewma_limit_sigma"] == pytest.approx(4 * math.sqrt(0.1 / 1.9), abs=1e-4)
    assert ref["vibration_features"]["env_bpfo_ratio"]["responsive"] is True
    assert {"phi", "swi", "bdi", "head_deficit"} <= set(doc["indices"])
    assert doc["scenario"]["vibration_outages"] == [[40, 45]]
    d = doc["days"][42]
    assert d["measured"]["vibration_env_bpfo"] is None
    assert d["phde"]["bearing"]["status"] in ("projected", "insufficient_history")
    for r in doc["days"]:
        if "advice" in r:
            assert {"median_days", "interval", "horizon_days", "text"} <= set(r["advice"]["rul"])


# ------------------------------------------------------------- validation


def test_engine_comparison_on_reserved_seeds(tmp_path):
    assert case_well("drift", 0)["seed"] == EVAL_SEED_BASE
    assert case_well("drift", 0) == case_well("drift", 0)
    with pytest.raises(ValueError, match="unknown case"):
        case_well("volcano", 0)
    res = evaluate_engines(n_wells=2, days=150, n_boot=100, cases=("drift", "bearing"))
    s = res.summary.set_index(["case", "engine"])
    assert set(res.summary.engine) == set(ENGINES)
    assert s.loc[("drift", "phde"), "false_alert_wells"] == 0
    assert s.loc[("bearing", "phde"), "rul_n"] > 0
    assert 0 <= s.loc[("bearing", "phde"), "rul_coverage"] <= 1
    md = res.to_markdown()
    assert "synthetic" in md
    assert "phde_raw" in md
    paths = write_engine_comparison(res, tmp_path)
    doc = json.loads(paths["json"].read_text(), parse_constant=lambda c: pytest.fail(f"bare {c}"))
    assert doc["synthetic"] is True
    raw = next(r for r in doc["summary"] if r["engine"] == "phde_raw")
    assert raw["rul_coverage"] is None  # not applicable is null, not NaN
    with pytest.raises(ValueError, match="n_wells"):
        evaluate_engines(n_wells=1)


def test_wear_alert_rule():
    rule = WearAlertRule(threshold=0.05, persistence_days=3)
    assert not rule.update(0.07, 0.005, True)
    assert not rule.update(0.07, 0.005, True)
    assert rule.update(0.07, 0.005, True)
    assert not rule.update(0.07, 0.005, False)  # a suspect sensor resets it
    assert not rule.update(None, None, True)


def test_cli_scenarios_estimator_outage_and_validate(tmp_path, capsys):
    out = tmp_path / "run"
    assert main(["twin", "run", "--scenario", "drift", "--days", "120", "--out", str(out),
                 "--no-plot", "--vibration-outage", "50", "55"]) == 0  # fmt: skip
    doc = json.loads((out / "twin_timeline.json").read_text())
    assert doc["scenario"]["name"] == "drift"
    assert doc["scenario"]["vibration_outages"] == [[50, 55]]
    assert "sensor_flag" in capsys.readouterr().out
    assert main(["twin", "run", "--scenario", "healthy", "--days", "30", "--estimator",
                 "kalman", "--out", str(out), "--no-plot"]) == 0  # fmt: skip
    assert json.loads((out / "twin_timeline.json").read_text())["estimator"] == "kalman"
    val = tmp_path / "val"
    assert main(["twin", "validate", "--wells", "2", "--days", "60", "--n-boot", "50",
                 "--out", str(val)]) == 0  # fmt: skip
    assert (val / "phde_vs_kalman.md").exists()


def test_bearing_trend_before_onset_raises_explicitly():
    # Internal invariant: the trend is only computed after onset detection. Calling it
    # earlier must raise a clear error even under ``python -O``.
    _, eng = _engine(PumpLife(0.0004, NO_DEFECT, 0.03))
    with pytest.raises(RuntimeError, match="before damage onset"):
        eng._bearing_trend(1, {})
