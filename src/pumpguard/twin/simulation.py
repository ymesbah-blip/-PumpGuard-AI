"""Run one synthetic ESP well day by day under a maintenance policy.

Three policies share the same plant, the same pump lives and the same sensor noise
(common random numbers), so their costs can be compared unit by unit:

* ``run_to_failure``: pull the ESP only after it fails;
* ``fixed``: pull it at a fixed age (calendar maintenance), or earlier if it fails;
* ``twin``: pull it when the :class:`~pumpguard.twin.advisor.WorkoverAdvisor`
  recommends it and the operator approves.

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
from .advisor import Advice, AdvisorConfig, WorkoverAdvisor
from .decisions import DecisionLog, SimulatedOperator
from .economics import Economics
from .estimator import TwinEstimate, TwinEstimator
from .plant import (
    EspPlant,
    EspSite,
    FleetPrior,
    PumpLife,
    Sensor,
    SensorDrift,
    SensorNoise,
    VibrationMode,
)

if TYPE_CHECKING:
    from matplotlib.figure import Figure

__all__ = [
    "DISCLAIMER",
    "Policy",
    "TwinScenario",
    "UnitResult",
    "plot_twin_run",
    "run_unit",
    "write_timeline",
]

DISCLAIMER = (
    "Synthetic digital-twin run: invented well, invented pump curve, invented costs. "
    "Not a measurement, not calibrated to any real ESP, not for operational decisions."
)

PolicyKind = Literal["run_to_failure", "fixed", "twin"]


@dataclass(frozen=True)
class Policy:
    kind: PolicyKind
    interval_days: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("run_to_failure", "fixed", "twin"):
            raise ValueError("unknown policy kind")
        if (self.kind == "fixed") != (self.interval_days is not None):
            raise ValueError("interval_days is required for, and only for, the fixed policy")
        if self.interval_days is not None and self.interval_days < 1:
            raise ValueError("interval_days must be >= 1")

    @property
    def name(self) -> str:
        return f"fixed_{self.interval_days}d" if self.kind == "fixed" else self.kind


@dataclass(frozen=True)
class TwinScenario:
    """Everything one run needs. Defaults tell a one-year story with a gauge drift."""

    days: int = 365
    seed: int = 7
    unit: int = 0
    site: EspSite = field(default_factory=EspSite)
    prior: FleetPrior = field(default_factory=FleetPrior)
    twin_prior: FleetPrior | None = None
    economics: Economics = field(default_factory=Economics)
    noise: SensorNoise = field(default_factory=SensorNoise)
    advisor: AdvisorConfig = field(default_factory=AdvisorConfig)
    first_life: PumpLife | None = None
    drifts: tuple[SensorDrift, ...] = ()
    vibration_mode: VibrationMode = "surrogate"
    recalibration_days: int = 2
    advise_every_days: int = 7
    start_date: date = date(2026, 1, 1)

    @property
    def assumed_prior(self) -> FleetPrior:
        """What the twin believes about the fleet (by default, the truth)."""
        return self.twin_prior if self.twin_prior is not None else self.prior

    def __post_init__(self) -> None:
        if self.days < 1:
            raise ValueError("days must be >= 1")
        if self.recalibration_days < 0 or self.advise_every_days < 1:
            raise ValueError("recalibration_days must be >= 0 and advise_every_days >= 1")

    @classmethod
    def story(cls, days: int = 365, seed: int = 7, **kwargs: Any) -> TwinScenario:
        """The demo year: steady sand wear, a bearing defect from day 150 and a
        discharge gauge that starts drifting on day 90."""
        kwargs.setdefault("first_life", PumpLife(0.00035, 150.0, 0.028))
        kwargs.setdefault("drifts", (SensorDrift("discharge", 90, 0.02),))
        return cls(days=days, seed=seed, **kwargs)


@dataclass
class UnitResult:
    policy: str
    days: int
    lost_production_usd: float = 0.0
    intervention_usd: float = 0.0
    produced_bbl: float = 0.0
    failures: int = 0
    planned_workovers: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    timeline: list[dict[str, Any]] = field(default_factory=list)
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
        }


def _r(x: float, nd: int = 4) -> float:
    return round(float(x), nd)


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
    )
    table, econ = plant.table, sc.economics
    q_new, net = table.new_flow_bpd, econ.net_usd_per_liquid_bbl
    estimator = (
        TwinEstimator(
            sc.site, sc.assumed_prior, plant.calibration, sc.noise, trip_wear=table.trip_wear
        )
        if policy.kind == "twin" or record
        else None
    )
    advisor = (
        WorkoverAdvisor(table, econ, sc.assumed_prior, sc.advisor)
        if policy.kind == "twin"
        else None
    )
    operator = SimulatedOperator(start_date=sc.start_date)
    res = UnitResult(policy=policy.name, days=sc.days)

    running, back_on_day = True, 0
    pull_day: int | None = None
    cycle_cost_est = 0.0
    next_advice_day = 1
    recal_due: dict[Sensor, int] = {}
    reported: set[Sensor] = set()

    def event(day: int, kind: str, **info: Any) -> None:
        res.events.append({"day": day, "event": kind, **info})

    event(0, "install", pump=plant.pump.index)

    for day in range(1, sc.days + 1):
        est: TwinEstimate | None = None
        advice: Advice | None = None
        status = "running"

        if not running:
            if day < back_on_day:
                res.lost_production_usd += q_new * net
                if record:
                    res.timeline.append(
                        _day_record(sc, day, plant, None, None, None, "workover", res)
                    )
                continue
            plant.replace_pump(day)
            if estimator is not None:
                estimator.new_pump()
            running, pull_day, cycle_cost_est = True, None, 0.0
            next_advice_day = day + 1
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
                res.timeline.append(_day_record(sc, day, plant, None, None, None, status, res))
            continue

        flow = plant.true_flow_bpd()
        res.lost_production_usd += (q_new - flow) * net
        res.produced_bbl += flow
        meas = plant.measure(day)

        if estimator is not None:
            est = estimator.step(meas)
            cycle_cost_est += (q_new - float(table.flow_at(est.wear))) * net
            for sensor in est.flagged:
                if sensor in reported:
                    continue
                reported.add(sensor)
                bias = estimator.drift_estimate(sensor, meas.flow_bpd)
                event(day, "sensor_flag", sensor=sensor)
                rec = res.log.recommend(
                    day,
                    "recalibrate",
                    sensor,
                    f"{sensor} reading disagrees with the well model; check or recalibrate it",
                    estimated_bias=_r(bias, 3),
                    true_bias=_r(plant.drift_bias(sensor, day), 3),
                )
                if operator.decide(res.log, rec).approved:
                    recal_due[sensor] = day + sc.recalibration_days
            for sensor, due in list(recal_due.items()):
                if day >= due:
                    plant.clear_sensor(sensor, day)
                    estimator.sensor_cleared(sensor)
                    reported.discard(sensor)
                    del recal_due[sensor]
                    event(day, "sensor_recalibrated", sensor=sensor)

        if advisor is not None and est is not None and pull_day is None and day >= next_advice_day:
            advice = advisor.advise(day, age, cycle_cost_est, est)
            next_advice_day = day + (1 if advice.best_pull_in_days < 30 else sc.advise_every_days)
            if advice.recommend_workover:
                rec = res.log.recommend(
                    day,
                    "workover",
                    f"ESP #{plant.pump.index}",
                    advice.reason,
                    failure_prob_30d=_r(advice.failure_prob_30d, 3),
                    rate_now_usd_day=_r(advice.rate_if_pulled_now_usd_day, 0),
                    rate_run_to_failure_usd_day=_r(advice.rate_run_to_failure_usd_day, 0),
                    estimated_wear=_r(est.wear),
                    estimated_bearing=_r(est.bearing),
                )
                if operator.decide(res.log, rec).approved:
                    pull_day = day + sc.advisor.rig_lead_days
                    event(day, "workover_approved", pull_day=pull_day)

        if record:
            res.timeline.append(_day_record(sc, day, plant, meas, est, advice, status, res))

    return res


def _day_record(
    sc: TwinScenario,
    day: int,
    plant: EspPlant,
    meas: Any,
    est: TwinEstimate | None,
    advice: Advice | None,
    status: str,
    res: UnitResult,
) -> dict[str, Any]:
    running = status == "running"
    rec: dict[str, Any] = {
        "day": day,
        "date": (sc.start_date + timedelta(days=day)).isoformat(),
        "status": status,
        "pump": plant.pump.index,
        "age_days": plant.pump.age(day),
        "truth": {
            "wear": _r(plant.pump.wear),
            "bearing": _r(plant.pump.bearing),
            "flow_bpd": _r(plant.true_flow_bpd() if running else 0.0, 1),
        },
        "cost_usd": {
            "lost_production": _r(res.lost_production_usd, 0),
            "interventions": _r(res.intervention_usd, 0),
        },
    }
    if meas is not None:
        rec["measured"] = {
            "flow_bpd": _r(meas.flow_bpd, 1),
            "intake_bar": _r(meas.intake_bar, 2),
            "discharge_bar": _r(meas.discharge_bar, 2),
            "vibration_env_bpfo": _r(meas.vibration, 2),
        }
    if est is not None:
        rec["estimate"] = {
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
    if advice is not None:
        rec["advice"] = {
            "best_pull_in_days": advice.best_pull_in_days,
            "recommend_workover": advice.recommend_workover,
            "failure_prob_30d": _r(advice.failure_prob_30d, 3),
            "rate_now_usd_day": _r(advice.rate_if_pulled_now_usd_day, 0),
            "rate_best_usd_day": _r(advice.rate_at_best_usd_day, 0),
            "rate_run_to_failure_usd_day": _r(advice.rate_run_to_failure_usd_day, 0),
            "reason": advice.reason,
        }
    return rec


def write_timeline(scenario: TwinScenario, result: UnitResult, path: str | Path) -> Path:
    """Write the run as JSON for the 3D viewer (``web/``) or any other client."""
    if not result.timeline:
        raise ValueError("run_unit(..., record=True) is needed to export a timeline")
    sc = scenario
    plant_table = EspPlant(sc.site, sc.prior, seed=sc.seed).table
    doc = {
        "synthetic": True,
        "disclaimer": DISCLAIMER,
        "generator": "pumpguard.twin.simulation.run_unit",
        "generator_version": __version__,
        "policy": result.policy,
        "start_date": sc.start_date.isoformat(),
        "site": {
            "speed_rpm": sc.site.speed_rpm,
            "n_stages": sc.site.pump.n_stages,
            "pump_name": sc.site.pump.name,
            "lift_height_m": sc.site.well.lift_height_m,
            "new_flow_bpd": _r(plant_table.new_flow_bpd, 1),
            "underload_bpd": _r(plant_table.underload_bpd, 1),
            "trip_wear": plant_table.trip_wear,
        },
        "economics": asdict(sc.economics),
        "scenario": {
            "days": sc.days,
            "seed": sc.seed,
            "first_life": asdict(sc.first_life) if sc.first_life else None,
            "drifts": [asdict(d) for d in sc.drifts],
            "vibration_mode": sc.vibration_mode,
            "twin_prior_differs_from_truth": sc.twin_prior is not None,
        },
        "summary": result.summary(),
        "events": result.events,
        "decisions": result.log.records(),
        "days": result.timeline,
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=None, separators=(",", ":")), encoding="utf-8")
    return path


def plot_twin_run(result: UnitResult, title: str = "ESP digital twin (synthetic)") -> Figure:
    """Four panels: wear, bearing damage, flow and the drift checks, truth vs estimate."""
    import numpy as np
    from matplotlib.figure import Figure

    from ..plotting import GRID, GUIDE, SERIES, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY

    truth_color, est_color = GUIDE, SERIES
    tl = [r for r in result.timeline if "estimate" in r]
    if not tl:
        raise ValueError("the result has no recorded estimates")
    d = np.array([r["day"] for r in tl])

    def col(group: str, key: str) -> np.ndarray:
        return np.array([r[group][key] for r in tl], dtype=float)

    fig = Figure(figsize=(10, 9), facecolor="white")
    axes = fig.subplots(4, 1, sharex=True)
    panels = [
        ("Stage wear (head lost)", "wear", "wear_sd", "fraction"),
        ("Bearing damage", "bearing", "bearing_sd", "severity"),
    ]
    for ax, (name, key, sd_key, unit) in zip(axes[:2], panels, strict=False):
        m, s = col("estimate", key), col("estimate", sd_key)
        ax.plot(d, col("truth", key), color=truth_color, lw=1.2, label="truth (hidden)")
        ax.plot(d, m, color=est_color, lw=1.4, label="Kalman estimate")
        ax.fill_between(d, m - 2 * s, m + 2 * s, color=est_color, alpha=0.2, lw=0)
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
