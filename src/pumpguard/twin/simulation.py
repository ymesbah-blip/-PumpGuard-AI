"""Run one synthetic ESP well day by day under a maintenance policy.

Policies share the same plant, the same pump lives and the same sensor noise
(common random numbers), so their costs can be compared unit by unit:

* ``run_to_failure``: pull the ESP only after it fails;
* ``fixed``: pull it at a fixed age (calendar maintenance), or earlier if it fails;
* ``twin``: the twin's condition assessment (PHDE by default, see
  :mod:`pumpguard.twin.phde`) drives sensor checks, hydraulic inspections and the
  :class:`~pumpguard.twin.advisor.WorkoverAdvisor`; each recommendation waits for the
  operator's approval;
* ``twin_kalman``: the same, with the Kalman benchmark as the condition engine (no
  hydraulic-inspection findings: the benchmark does not raise them).

The cost bookkept here is the **true** cost (the twin itself never sees the truth):
production lost against a new pump, including downtime days with no production, plus
the direct cost of each workover.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from .._version import __version__
from .a4_prior import A4_INDEPENDENT_PRIOR
from .advisor import RUL_INTERVAL, Advice, AdvisorConfig, DegradationBelief, WorkoverAdvisor
from .decisions import DecisionLog, SimulatedOperator
from .economics import Economics
from .estimator import TwinEstimate, TwinEstimator
from .phde import PhdeAssessment, PhdeConfig, PhdeEngine
from .plant import (
    EspPlant,
    EspSite,
    FleetPrior,
    PumpLife,
    Sensor,
    SensorDrift,
    SensorNoise,
    VibrationCalibration,
    VibrationMode,
    production_table,
    vibration_calibration,
)
from .truth import truth_day, truth_document

if TYPE_CHECKING:
    from matplotlib.figure import Figure

__all__ = [
    "DISCLAIMER",
    "SCENARIOS",
    "TIMELINE_SCHEMA_VERSION",
    "Policy",
    "TwinScenario",
    "UnitResult",
    "plot_twin_run",
    "run_unit",
    "operational_timeline",
    "write_timeline",
]

DISCLAIMER = (
    "Synthetic digital-twin run: invented well, invented pump curve, invented costs. "
    "Not a measurement, not calibrated to any real ESP, not for operational decisions."
)

PolicyKind = Literal["run_to_failure", "fixed", "twin", "twin_kalman"]
EstimatorKind = Literal["phde", "kalman"]

#: Version of the JSON timeline written by :func:`write_timeline`. Version 1 (no
#: ``schema_version`` key) had no ``phde`` block. Version 3 moved every simulator-truth
#: value into one top-level ``truth`` block (v0.6 Phase A); older files are read through
#: :func:`pumpguard.twin.timeline_schema.migrate`.
TIMELINE_SCHEMA_VERSION = 3

#: Named synthetic scenarios (``pumpguard twin run --scenario NAME``).
SCENARIOS = ("story", "healthy", "wear", "bearing", "drift")


@dataclass(frozen=True)
class Policy:
    kind: PolicyKind
    interval_days: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("run_to_failure", "fixed", "twin", "twin_kalman"):
            raise ValueError("unknown policy kind")
        if (self.kind == "fixed") != (self.interval_days is not None):
            raise ValueError("interval_days is required for, and only for, the fixed policy")
        if self.interval_days is not None and self.interval_days < 1:
            raise ValueError("interval_days must be >= 1")

    @property
    def name(self) -> str:
        return f"fixed_{self.interval_days}d" if self.kind == "fixed" else self.kind

    @property
    def uses_twin(self) -> bool:
        return self.kind in ("twin", "twin_kalman")


@dataclass(frozen=True)
class TwinScenario:
    """Everything one run needs. Defaults tell a one-year story with a gauge drift."""

    days: int = 365
    seed: int = 7
    unit: int = 0
    site: EspSite = field(default_factory=EspSite)
    prior: FleetPrior = field(default_factory=FleetPrior)
    #: What the twin believes about the fleet. Default: the independent prior registered and
    #: tested in A4 (D-35). The simulator's own prior (``prior``) reaches the twin only when it
    #: is passed here explicitly, as in the oracle arm of the A4 research comparison.
    twin_prior: FleetPrior = field(default_factory=lambda: A4_INDEPENDENT_PRIOR)
    economics: Economics = field(default_factory=Economics)
    noise: SensorNoise = field(default_factory=SensorNoise)
    advisor: AdvisorConfig = field(default_factory=AdvisorConfig)
    phde: PhdeConfig = field(default_factory=PhdeConfig)
    estimator: EstimatorKind = "phde"
    first_life: PumpLife | None = None
    drifts: tuple[SensorDrift, ...] = ()
    vibration_outages: tuple[tuple[int, int], ...] = ()
    vibration_mode: VibrationMode = "surrogate"
    recalibration_days: int = 2
    inspection_lead_days: int = 1
    advise_every_days: int = 7
    start_date: date = date(2026, 1, 1)
    name: str = "custom"

    @property
    def assumed_prior(self) -> FleetPrior:
        """What the twin believes about the fleet (``twin_prior``; never an implicit fallback)."""
        return self.twin_prior

    def __post_init__(self) -> None:
        if not isinstance(self.twin_prior, FleetPrior):
            raise TypeError(
                "twin_prior must be a FleetPrior; there is no fallback to the simulator's prior "
                "(pass scenario.prior explicitly for the oracle comparison)"
            )
        if self.days < 1:
            raise ValueError("days must be >= 1")
        if self.recalibration_days < 0 or self.advise_every_days < 1:
            raise ValueError("recalibration_days must be >= 0 and advise_every_days >= 1")
        if self.inspection_lead_days < 0:
            raise ValueError("inspection_lead_days must be >= 0")
        if self.estimator not in ("phde", "kalman"):
            raise ValueError("estimator must be 'phde' or 'kalman'")

    @classmethod
    def story(cls, days: int = 365, seed: int = 7, **kwargs: Any) -> TwinScenario:
        """The demo year: steady sand wear, a bearing defect from day 150 and a
        discharge gauge that starts drifting on day 90."""
        kwargs.setdefault("first_life", PumpLife(0.00035, 150.0, 0.028))
        kwargs.setdefault("drifts", (SensorDrift("discharge", 90, 0.02),))
        kwargs.setdefault("name", "story")
        return cls(days=days, seed=seed, **kwargs)

    @classmethod
    def named(cls, name: str, days: int = 365, seed: int = 7, **kwargs: Any) -> TwinScenario:
        """One of :data:`SCENARIOS`. Every pump life and drift is invented.

        * ``story``: the demo year (wear, a gauge drifting high, a bearing defect);
        * ``healthy``: slow wear, no defect, credible sensors;
        * ``wear``: fast sand wear (0.06 % of head per day), credible sensors;
        * ``bearing``: an outer-race defect from day 60, slow wear;
        * ``drift``: slow wear and a discharge gauge drifting *low* from day 60
          (-0.03 bar/day), which on its own would look like lost head.
        """
        no_defect = 5000.0
        lives = {
            "healthy": (PumpLife(0.0001, no_defect, 0.03), ()),
            "wear": (PumpLife(0.0006, no_defect, 0.03), ()),
            "bearing": (PumpLife(0.0002, 60.0, 0.03), ()),
            "drift": (PumpLife(0.0001, no_defect, 0.03), (SensorDrift("discharge", 60, -0.03),)),
        }
        if name == "story":
            return cls.story(days=days, seed=seed, **kwargs)
        if name not in lives:
            raise ValueError(f"unknown scenario {name!r}; choose from {SCENARIOS}")
        life, drifts = lives[name]
        kwargs.setdefault("first_life", life)
        kwargs.setdefault("drifts", drifts)
        return cls(days=days, seed=seed, name=name, **kwargs)


@dataclass
class UnitResult:
    policy: str
    days: int
    lost_production_usd: float = 0.0
    intervention_usd: float = 0.0
    produced_bbl: float = 0.0
    failures: int = 0
    planned_workovers: int = 0
    inspections: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    #: Operational day records (measurements, estimates, advice): no simulator truth.
    timeline: list[dict[str, Any]] = field(default_factory=list)
    #: The same days' hidden truth, kept apart and written only by :mod:`.truth`.
    truth_days: list[dict[str, Any]] = field(default_factory=list)
    log: DecisionLog = field(default_factory=DecisionLog)

    @property
    def total_cost_usd(self) -> float:
        return self.lost_production_usd + self.intervention_usd

    def summary(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "days": self.days,
            "total_cost_usd": round(self.total_cost_usd, 2),
            "lost_production_usd": round(self.lost_production_usd, 2),
            "intervention_usd": round(self.intervention_usd, 2),
            "produced_bbl": round(self.produced_bbl, 1),
            "failures": self.failures,
            "planned_workovers": self.planned_workovers,
            "inspections": self.inspections,
        }


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


_COMPONENT = {"flow": "flowmeter", "intake": "intake_gauge", "discharge": "discharge_gauge"}
_LIMITING_TARGET = {"pump_stages": "pump", "motor_bearings": "motor"}


class _Engine:
    """The selected condition engine behind one interface (PHDE or Kalman)."""

    def __init__(
        self,
        kind: EstimatorKind,
        sc: TwinScenario,
        calibration: VibrationCalibration,
        trip_wear: float,
    ) -> None:
        # Truth isolation (Phase A, A2): an engine is built from the site description, the
        # twin's assumed prior, the healthy vibration calibration and the noise model. It
        # never receives the plant, whose state is the hidden simulator truth.
        self.kind = kind
        self.phde: PhdeEngine | None = None
        self.kalman: TwinEstimator | None = None
        args = (sc.site, sc.assumed_prior, calibration, sc.noise)
        if kind == "phde":
            self.phde = PhdeEngine(*args, trip_wear=trip_wear, config=sc.phde)
        else:
            self.kalman = TwinEstimator(*args, trip_wear=trip_wear)

    def new_pump(self, day: int) -> None:
        if self.phde is not None:
            self.phde.new_pump(day)
        if self.kalman is not None:
            self.kalman.new_pump()

    def sensor_cleared(self, sensor: Sensor, day: int) -> None:
        if self.phde is not None:
            self.phde.sensor_cleared(sensor, day)
        if self.kalman is not None:
            self.kalman.sensor_cleared(sensor)


def run_unit(scenario: TwinScenario, policy: Policy, record: bool = False) -> UnitResult:
    """Simulate ``scenario.days`` days of one well under ``policy``."""
    sc = scenario
    plant = EspPlant(
        sc.site,
        sc.prior,
        seed=sc.seed,
        unit=sc.unit,
        first_life=sc.first_life,
        noise=sc.noise,
        drifts=sc.drifts,
        vibration_mode=sc.vibration_mode,
        vibration_outages=sc.vibration_outages,
    )
    table, econ = plant.table, sc.economics
    q_new, net = table.new_flow_bpd, econ.net_usd_per_liquid_bbl
    kind: EstimatorKind = "kalman" if policy.kind == "twin_kalman" else sc.estimator
    cal, trip = plant.calibration, table.trip_wear
    engine = _Engine(kind, sc, cal, trip) if policy.uses_twin or record else None
    # When recording a PHDE run, the Kalman benchmark runs alongside for comparison.
    bench = _Engine("kalman", sc, cal, trip) if record and kind == "phde" else None
    advisor = (
        WorkoverAdvisor(table, econ, sc.assumed_prior, sc.advisor) if policy.uses_twin else None
    )
    operator = SimulatedOperator(start_date=sc.start_date)
    res = UnitResult(policy=policy.name, days=sc.days)

    running, back_on_day = True, 0
    pull_day: int | None = None
    cycle_cost_est = 0.0
    next_advice_day = 1
    recal_due: dict[Sensor, int] = {}
    inspection_due: int | None = None
    inspection_rec: str | None = None
    reported: set[Sensor] = set()
    last_level: float | None = None  # the engine's latest head-deficit (wear) estimate

    def event(day: int, kind: str, **info: Any) -> None:
        res.events.append({"day": day, "event": kind, **info})

    event(0, "install", pump=plant.pump.index)

    for day in range(1, sc.days + 1):
        assessment: PhdeAssessment | None = None
        kal: TwinEstimate | None = None
        bench_est: TwinEstimate | None = None
        advice: Advice | None = None
        status = "running"

        if not running:
            if day < back_on_day:
                res.lost_production_usd += q_new * net
                if record:
                    _record(sc, day, plant, None, None, None, None, None, "workover", res)
                continue
            plant.replace_pump(day)
            for e in (engine, bench):
                if e is not None:
                    e.new_pump(day)
            running, pull_day, cycle_cost_est = True, None, 0.0
            next_advice_day, last_level = day + 1, None
            inspection_due = inspection_rec = None
            reported -= {"intake", "discharge"}
            recal_due.pop("intake", None)
            recal_due.pop("discharge", None)
            event(day, "install", pump=plant.pump.index)

        plant.advance(day)
        age = plant.pump.age(day)
        reason = plant.failure()
        planned = (pull_day is not None and day >= pull_day) or (
            policy.kind == "fixed"
            and policy.interval_days is not None
            and age >= policy.interval_days
        )
        if reason is not None or planned:
            failed = reason is not None
            res.intervention_usd += econ.planned_workover_usd + (
                econ.failure_extra_usd if failed else 0.0
            )
            res.lost_production_usd += q_new * net
            if failed:
                res.failures += 1
                event(day, "failure", reason=reason, pump=plant.pump.index, age_days=age)
            else:
                res.planned_workovers += 1
                event(day, "planned_workover", pump=plant.pump.index, age_days=age)
            running = False
            back_on_day = day + int(econ.downtime_days(failed))
            status = "failed" if failed else "pulled"
            if record:
                _record(sc, day, plant, None, None, None, None, None, status, res)
            continue

        flow = plant.true_flow_bpd()
        meas = plant.measure(day)

        # Approved hydraulic inspection: a well test with reference gauges (no pull).
        if inspection_due is not None and day >= inspection_due:
            shut_in = econ.inspection_downtime_days * flow
            res.intervention_usd += econ.inspection_usd
            res.lost_production_usd += shut_in * net
            res.produced_bbl -= shut_in
            res.inspections += 1
            ref = plant.reference_head_test(day)
            agrees = last_level is not None and abs(ref - last_level) <= 0.015
            event(
                day,
                "hydraulic_inspection",
                recommendation=inspection_rec,
                reference_head_deficit=_r(ref),
                twin_head_deficit=_r(last_level),
                finding=(
                    "reference test confirms the head deficit"
                    if agrees
                    else "reference test differs from the twin estimate: review the evidence"
                ),
            )
            inspection_due = inspection_rec = None
        res.lost_production_usd += (q_new - flow) * net
        res.produced_bbl += flow

        belief: DegradationBelief | None = None
        new_flags: list[Sensor] = []
        if engine is not None and engine.phde is not None:
            assessment = engine.phde.step(meas)
            belief = assessment.belief
            new_flags = [f["sensor"] for f in assessment.findings if f["kind"] == "sensor_check"]
            last_level = assessment.hydraulic.trend_deficit
        elif engine is not None and engine.kalman is not None:
            kal = engine.kalman.step(meas)
            belief = DegradationBelief.from_estimate(kal)
            new_flags = [s for s in kal.flagged if s not in reported]
            last_level = kal.wear
        if bench is not None and bench.kalman is not None:
            bench_est = bench.kalman.step(meas)

        if engine is not None:
            if belief is not None:
                cycle_cost_est += (q_new - float(table.flow_at(max(belief.wear, 0.0)))) * net
            for sensor in new_flags:
                if sensor in reported:
                    continue
                reported.add(sensor)
                event(day, "sensor_flag", sensor=sensor)
                rec = res.log.recommend(
                    day,
                    "recalibrate",
                    sensor,
                    _sensor_message(sensor),
                    **_sensor_evidence(engine, sensor, meas, assessment),
                )
                if operator.decide(res.log, rec).approved:
                    recal_due[sensor] = day + sc.recalibration_days
            for sensor, due in list(recal_due.items()):
                if day >= due:
                    plant.clear_sensor(sensor, day)
                    engine.sensor_cleared(sensor, day)
                    if bench is not None:
                        bench.sensor_cleared(sensor, day)
                    reported.discard(sensor)
                    del recal_due[sensor]
                    event(day, "sensor_recalibrated", sensor=sensor)
            if assessment is not None and policy.uses_twin:
                for f in assessment.findings:
                    if f["kind"] != "hydraulic_inspection" or inspection_due is not None:
                        continue
                    rec = res.log.recommend(
                        day,
                        "hydraulic_inspection",
                        f"pump stages (ESP #{plant.pump.index + 1})",
                        _inspection_message(assessment, f["threshold"]),
                        **_inspection_evidence(assessment, f),
                    )
                    event(day, "hydraulic_finding", threshold=f["threshold"])
                    if operator.decide(res.log, rec).approved:
                        inspection_due = day + sc.inspection_lead_days
                        inspection_rec = rec.id

        if (
            advisor is not None
            and belief is not None
            and pull_day is None
            and day >= next_advice_day
        ):
            advice = advisor.advise(day, age, cycle_cost_est, belief)
            next_advice_day = day + (1 if advice.best_pull_in_days < 30 else sc.advise_every_days)
            if advice.recommend_workover:
                rec = res.log.recommend(
                    day,
                    "workover",
                    f"ESP #{plant.pump.index + 1}",
                    advice.reason,
                    **_workover_evidence(advice, belief, assessment),
                )
                if operator.decide(res.log, rec).approved:
                    pull_day = day + sc.advisor.rig_lead_days
                    event(day, "workover_approved", pull_day=pull_day)

        if record:
            _record(sc, day, plant, meas, assessment, kal, bench_est, advice, status, res)
    return res


def _sensor_message(sensor: Sensor) -> str:
    if sensor == "flow":
        return (
            "the flowmeter disagrees with both pressure gauges through the well model; "
            "check it against a test separator or a portable meter"
        )
    return (
        f"the {sensor} gauge reading is inconsistent with the well model at the measured "
        "rate; check or recalibrate the gauge before trusting a head deficit"
    )


def _sensor_evidence(
    engine: _Engine,
    sensor: Sensor,
    meas: Any,
    a: PhdeAssessment | None,
) -> dict[str, Any]:
    """Evidence shown with a sensor-check recommendation: measured and engine values only.
    Simulator truth (the injected drift) is recorded in the day's ``truth`` block instead."""
    check = engine.phde.check if engine.phde is not None else engine.kalman.check  # type: ignore[union-attr]
    ev: dict[str, Any] = {"component": _COMPONENT[sensor], "engine": engine.kind}
    if sensor in ("intake", "discharge"):
        model = (check.intake_model_bar if sensor == "intake" else check.discharge_model_bar)(
            meas.flow_bpd
        )
        measured = meas.intake_bar if sensor == "intake" else meas.discharge_bar
        mon = check.monitors[sensor]
        ev.update(
            measured_bar=_r(measured, 2),
            well_model_bar=_r(model, 2),
            residual_bar=_r(measured - model, 2),
            ewma_sigma=_r(mon.ewma, 2),
            limit_sigma=_r(mon.threshold, 2),
            estimated_bias=_r(check.drift_estimate(sensor, meas.flow_bpd), 3),
        )
    scores = check.flag_scores.get(sensor, {})
    if scores:
        ev["fault_match"] = {k: _r(v, 3) for k, v in scores.items()}
    if a is not None:
        ev["phde_use"] = "excluded" if sensor == "flow" else "substituted"
        ev["head_deficit_raw"] = _r(a.hydraulic.head_deficit_raw)
        ev["head_deficit_validated"] = _r(a.hydraulic.head_deficit)
    return ev


def _inspection_message(a: PhdeAssessment, threshold: float) -> str:
    h = a.hydraulic
    return (
        f"head deficit has stayed above {threshold:.0%} for {h.sustained_days} days with "
        "credible flow and pressure readings; inspect the pump hydraulics (well test with "
        "reference gauges, step-rate test) to confirm stage wear"
    )


def _inspection_evidence(a: PhdeAssessment, f: dict[str, Any]) -> dict[str, Any]:
    h = a.hydraulic
    return {
        "component": "pump",
        "engine": "phde",
        "threshold": f["threshold"],
        "sustained_days": f["sustained_days"],
        "head_deficit_trend": _r(h.trend_deficit),
        "head_deficit_trend_sd": _r(h.trend_deficit_sd, 5),
        "expected_head_m": _r(h.expected_head_m, 1),
        "measured_head_m": _r(h.measured_head_m, 1),
        "head_residual_m": _r(h.head_residual_m, 1),
        "wear_rate_per_day": _r(h.wear_rate_per_day, 6),
        "swi": _r(h.swi, 1),
        "trend_readings": h.n_obs,
        "sensors_credible": True,
        "ewma_intake_sigma": _r(a.check.ewma_intake, 2),
        "ewma_discharge_sigma": _r(a.check.ewma_discharge, 2),
        "limit_sigma": _r(a.check.threshold, 2),
    }


def _workover_evidence(
    adv: Advice, belief: DegradationBelief, a: PhdeAssessment | None
) -> dict[str, Any]:
    ev: dict[str, Any] = {
        "failure_prob_30d": _r(adv.failure_prob_30d, 3),
        "rate_now_usd_day": _r(adv.rate_if_pulled_now_usd_day, 0),
        "rate_run_to_failure_usd_day": _r(adv.rate_run_to_failure_usd_day, 0),
        "rul_median_days": _r(adv.median_days_to_failure, 0),
        "rul_low_days": _r(adv.rul_low_days, 0),
        "rul_high_days": _r(adv.rul_high_days, 0),
        "rul_interval": RUL_INTERVAL,
        "limiting_mode": adv.limiting_mode,
        "estimated_wear": _r(belief.wear),
        "estimated_bearing": _r(belief.bearing),
    }
    if a is not None:
        ev.update(
            component=_LIMITING_TARGET.get(a.health.limiting or "", "esp"),
            engine="phde",
            phi=_r(a.health.phi, 1),
            swi=_r(a.hydraulic.swi, 1),
            bdi=_r(a.bearing.bdi, 1),
        )
    else:
        ev.update(component="esp", engine="kalman")
    return ev


def _advice_record(advice: Advice) -> dict[str, Any]:
    return {
        "best_pull_in_days": advice.best_pull_in_days,
        "recommend_workover": advice.recommend_workover,
        "failure_prob_30d": _r(advice.failure_prob_30d, 3),
        "rate_now_usd_day": _r(advice.rate_if_pulled_now_usd_day, 0),
        "rate_best_usd_day": _r(advice.rate_at_best_usd_day, 0),
        "rate_run_to_failure_usd_day": _r(advice.rate_run_to_failure_usd_day, 0),
        "reason": advice.reason,
        "rul": {
            "median_days": _r(advice.median_days_to_failure, 0),
            "low_days": _r(advice.rul_low_days, 0),
            "high_days": _r(advice.rul_high_days, 0),
            "interval": RUL_INTERVAL,
            "horizon_days": advice.horizon_days,
            "operational_at_horizon": _r(advice.operational_at_horizon, 3),
            "beyond_horizon": advice.rul_beyond_horizon,
            "limiting_mode": advice.limiting_mode,
            "mode_shares": {k: _r(v, 3) for k, v in advice.mode_shares},
            "text": advice.rul_text(),
        },
    }


def _day_record(
    sc: TwinScenario,
    day: int,
    plant: EspPlant,
    meas: Any,
    a: PhdeAssessment | None,
    kal: TwinEstimate | None,
    bench: TwinEstimate | None,
    advice: Advice | None,
    status: str,
    res: UnitResult,
) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "day": day,
        "date": (sc.start_date + timedelta(days=day)).isoformat(),
        "status": status,
        "pump": plant.pump.index,
        "age_days": plant.pump.age(day),
        "cost_usd": {"interventions": _r(res.intervention_usd, 0)},
    }
    if meas is not None:
        rec["measured"] = {
            "flow_bpd": _r(meas.flow_bpd, 1),
            "intake_bar": _r(meas.intake_bar, 2),
            "discharge_bar": _r(meas.discharge_bar, 2),
            "vibration_env_bpfo": _r(meas.vibration, 2),
        }
        if meas.vibration_features and len(meas.vibration_features) > 1:
            rec["measured"]["vibration_features"] = {
                k: _r(v, 4) for k, v in meas.vibration_features.items()
            }
    est = _kalman_record(kal) if kal is not None else None
    if a is not None:
        est = a.legacy_estimate()
        rec["phde"] = a.to_dict()
    if est is not None:
        rec["estimate"] = est
    if bench is not None:
        rec["kalman"] = [
            _r(bench.wear), _r(bench.wear_sd), _r(bench.bearing), _r(bench.bearing_sd),
        ]  # fmt: skip
    if advice is not None:
        rec["advice"] = _advice_record(advice)
    return rec


def _record(
    sc: TwinScenario,
    day: int,
    plant: EspPlant,
    meas: Any,
    a: PhdeAssessment | None,
    kal: TwinEstimate | None,
    bench: TwinEstimate | None,
    advice: Advice | None,
    status: str,
    res: UnitResult,
) -> None:
    """Record one day: the operational record, and the hidden truth kept apart from it."""
    res.timeline.append(_day_record(sc, day, plant, meas, a, kal, bench, advice, status, res))
    res.truth_days.append(truth_day(plant, day, status == "running", res.lost_production_usd))


def _kalman_record(est: TwinEstimate) -> dict[str, Any]:
    return {
        "wear": _r(est.wear),
        "wear_sd": _r(est.wear_sd),
        "bearing": _r(est.bearing),
        "bearing_sd": _r(est.bearing_sd),
        "hydraulic_health": _r(est.hydraulic_health, 3),
        "bearing_health": _r(est.bearing_health, 3),
        "health": _r(est.health, 3),
        "ewma_intake": _r(est.ewma_intake, 3),
        "ewma_discharge": _r(est.ewma_discharge, 3),
        "flagged": list(est.flagged),
    }


def write_timeline(scenario: TwinScenario, result: UnitResult, path: str | Path) -> Path:
    """Write the run as JSON for the 3D viewer (``web/``) or any other client.

    The document is the operational timeline (:func:`operational_timeline`) plus a separate
    top-level ``truth`` block written by :func:`pumpguard.twin.truth.truth_document`.
    """
    doc = operational_timeline(scenario, result)
    doc["truth"] = truth_document(scenario, result)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")
    return path


def operational_timeline(scenario: TwinScenario, result: UnitResult) -> dict[str, Any]:
    """Everything in the timeline that a real well could also supply: configuration,
    measurements, estimates, findings, advice, events and decisions. No simulator truth:
    this function does not read :attr:`UnitResult.truth_days`, the scenario's hidden pump
    life, its injected drifts or the true fleet prior."""
    if not result.timeline:
        raise ValueError("run_unit(..., record=True) is needed to export a timeline")
    sc = scenario
    # Site-only models: the production table and the healthy vibration calibration depend on
    # the site description alone, never on hidden state.
    plant_table = production_table(sc.site)
    calibration = vibration_calibration(sc.site.speed_rpm, sc.site.n_vanes)
    cat = sc.site.catalog_flow_range_bpd()
    recm = sc.site.recommended_flow_range_bpd()
    engine = "kalman" if result.policy == "twin_kalman" else sc.estimator
    doc = {
        "synthetic": True,
        "schema_version": TIMELINE_SCHEMA_VERSION,
        "disclaimer": DISCLAIMER,
        "generator": "pumpguard.twin.simulation.run_unit",
        "generator_version": __version__,
        "policy": result.policy,
        "estimator": engine,
        "start_date": sc.start_date.isoformat(),
        "site": {
            "speed_rpm": sc.site.speed_rpm,
            "n_stages": sc.site.pump.n_stages,
            "pump_name": sc.site.pump.name,
            "lift_height_m": sc.site.well.lift_height_m,
            "density_kg_m3": sc.site.well.density_kg_m3,
            "new_flow_bpd": _r(plant_table.new_flow_bpd, 1),
            "underload_bpd": _r(plant_table.underload_bpd, 1),
            "trip_wear": plant_table.trip_wear,
            "catalog_flow_bpd": [_r(cat[0], 0), _r(cat[1], 0)],
            "recommended_flow_bpd": None if recm is None else [_r(recm[0], 0), _r(recm[1], 0)],
            "bpfo_healthy_ref": _r(float(calibration.mean[0]), 3),
            "bpfo_healthy_sd": _r(float(calibration.std[0]), 3),
            # The twin's assumed failure severity; the true prior is in the truth block.
            "failure_severity": sc.assumed_prior.failure_severity,
        },
        "phde_config": asdict(sc.phde) if engine == "phde" else None,
        "phde_reference": (
            PhdeEngine(
                sc.site,
                sc.assumed_prior,
                calibration,
                sc.noise,
                trip_wear=plant_table.trip_wear,
                config=sc.phde,
            ).references(signal_features=sc.vibration_mode == "signal")
            if engine == "phde"
            else None
        ),  # fmt: skip
        "indices": {
            "phi": "Pump Health Index, 0-100: 100 = healthy reference, 0 = a modeled "
            "failure threshold reached; 100 - max(SWI, BDI)",
            "swi": "Stage Wear Index, 0-100: 0 = new stages, 100 = stage wear at which "
            "the modeled operating point reaches the underload trip",
            "bdi": "Bearing Damage Index, 0-100: 0 = no damage, 100 = modeled bearing "
            "failure severity",
            "head_deficit": "(expected head - measured head) / expected head, a measured "
            "performance difference at the measured flow",
        },
        "economics": asdict(sc.economics),
        "scenario": {
            "name": sc.name,
            "days": sc.days,
            "seed": sc.seed,
            "vibration_outages": [list(o) for o in sc.vibration_outages],
            "vibration_mode": sc.vibration_mode,
        },
        "events": result.events,
        "decisions": result.log.records(),
        "days": result.timeline,
    }
    return doc


def plot_twin_run(result: UnitResult, title: str = "ESP digital twin (synthetic)") -> Figure:
    """Four panels: wear, bearing damage, flow and the drift checks, truth vs estimate."""
    import numpy as np
    from matplotlib.figure import Figure

    from ..plotting import GRID, GUIDE, SERIES, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY

    truth_color, est_color = GUIDE, SERIES
    tl = result.timeline
    if not any("estimate" in r for r in tl):
        raise ValueError("the result has no recorded estimates")
    d = np.array([r["day"] for r in tl])
    # Days without a running pump (workover, failure) are gaps, not straight lines.
    running = [r["status"] == "running" for r in tl]

    def col(group: str, key: str) -> np.ndarray:
        # The research plot shows truth next to the estimate; truth comes from its own list.
        rows = result.truth_days if group == "truth" else [r.get(group, {}) for r in tl]
        vals = [r.get(key) if ok else None for r, ok in zip(rows, running, strict=True)]
        return np.array([np.nan if v is None else v for v in vals], dtype=float)

    engine = "PHDE" if any("phde" in r for r in tl) else "Kalman"
    nan4 = [np.nan] * 4
    bench = np.array(
        [r.get("kalman", nan4) if ok else nan4 for r, ok in zip(tl, running, strict=True)],
        dtype=float,
    )

    fig = Figure(figsize=(10, 9), facecolor="white")
    axes = fig.subplots(4, 1, sharex=True)
    panels = [
        ("Stage wear (head lost)", "wear", "wear_sd", "fraction"),
        ("Bearing damage", "bearing", "bearing_sd", "severity"),
    ]
    for k, (ax, (name, key, sd_key, unit)) in enumerate(zip(axes[:2], panels, strict=False)):
        m, s = col("estimate", key), col("estimate", sd_key)
        ax.plot(d, col("truth", key), color=truth_color, lw=1.2, label="truth (hidden)")
        ax.plot(d, m, color=est_color, lw=1.4, label=f"{engine} estimate")
        ax.fill_between(d, m - 2 * s, m + 2 * s, color=est_color, alpha=0.2, lw=0)
        if np.isfinite(bench[:, 2 * k]).any():
            ax.plot(d, bench[:, 2 * k], color="#c2410c", lw=1.0, ls="--", label="Kalman benchmark")
        ax.set_ylabel(unit, color=TEXT_SECONDARY, fontsize=9)
        ax.set_title(name, loc="left", fontsize=11, color=TEXT_PRIMARY)
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")

    axes[2].plot(d, col("measured", "flow_bpd"), color=GUIDE, lw=0.8, label="measured")
    axes[2].plot(d, col("truth", "flow_bpd"), color=est_color, lw=1.4, label="true")
    axes[2].set_title("Liquid rate", loc="left", fontsize=11, color=TEXT_PRIMARY)
    axes[2].set_ylabel("BPD", color=TEXT_SECONDARY, fontsize=9)
    axes[2].legend(frameon=False, fontsize=8, loc="lower left")

    from .estimator import DriftMonitor

    thr = DriftMonitor().threshold
    axes[3].plot(d, col("estimate", "ewma_intake"), color="#c2410c", lw=1.2, label="intake")
    axes[3].plot(d, col("estimate", "ewma_discharge"), color=est_color, lw=1.2, label="discharge")
    for y in (thr, -thr):
        axes[3].axhline(y, color=TEXT_SECONDARY, lw=0.8, ls="--")
    axes[3].set_title(
        "Gauge vs well model (EWMA of standardised residual)",
        loc="left",
        fontsize=11,
        color=TEXT_PRIMARY,
    )
    axes[3].set_ylabel("sigma", color=TEXT_SECONDARY, fontsize=9)
    axes[3].set_xlabel("day", color=TEXT_SECONDARY, fontsize=9)
    axes[3].legend(frameon=False, fontsize=8, loc="upper left")

    for ax in axes:
        ax.set_facecolor(SURFACE)
        ax.grid(True, color=GRID, linewidth=0.6)
        ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)
        for ev in result.events:
            if ev["event"] in ("failure", "planned_workover", "sensor_flag"):
                ax.axvline(
                    ev["day"],
                    color="#b91c1c" if ev["event"] == "failure" else GUIDE,
                    lw=0.8,
                    ls=":",
                )
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=TEXT_PRIMARY)
    fig.tight_layout()
    return fig
