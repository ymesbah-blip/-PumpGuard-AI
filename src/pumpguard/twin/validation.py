"""PHDE versus the Kalman benchmark on reproducible synthetic cases.

Four cases, each a population of wells whose hidden degradation is drawn from a
case-specific range: ``healthy``, ``wear`` (fast stage wear), ``bearing`` (an
outer-race defect) and ``drift`` (slow wear with a discharge gauge drifting *low*,
which on its own looks like lost head). Both engines read the **same** daily
measurements of the same wells (same seeds); nothing is repaired during a run, so the
comparison isolates the condition assessment. Simulator ground truth is used only to
score.

Evaluation runs use the reserved seed range starting at :data:`EVAL_SEED_BASE`; the
demo scenarios and the unit tests use seeds below 1000, so the engines' thresholds
were not tuned on the wells they are scored on.

Metrics (all synthetic):

* wear error: absolute error of the head-loss (stage wear) estimate, in percentage
  points of head, on the days both engines report one;
* bearing error: absolute error of the bearing damage estimate (0-1 severity scale)
  on the days both engines report one, and after the true onset only;
* false wear alerts: wells where the wear-alert rule fired while the true head loss
  was below the alert threshold. The rule is PHDE's inspection rule, applied to each
  engine's own estimate: ``level - 2 sd >= 5 %`` for 7 consecutive days, no flagged
  sensor, both gauge checks in band. An ablation, ``phde_raw`` (PHDE with the sensor
  check switched off), shows what the same trend does with unvalidated readings;
* RUL interval coverage: share of assessments (every ``assess_every`` days) where the
  true days to the first modeled event fall inside the advisor's 80 % prediction
  interval, with its sample count. The true event day comes from continuing the same
  well without intervention (up to ``truth_days``); an interval open beyond the
  forecast horizon covers any later event.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .a4_prior import A4_INDEPENDENT_PRIOR
from .advisor import RUL_INTERVAL, AdvisorConfig, DegradationBelief, WorkoverAdvisor
from .economics import Economics
from .estimator import TwinEstimator
from .phde import PhdeConfig, PhdeEngine
from .plant import EspPlant, FleetPrior, PumpLife, SensorDrift
from .simulation import DISCLAIMER

__all__ = [
    "CASES",
    "EVAL_SEED_BASE",
    "EngineComparison",
    "WearAlertRule",
    "case_well",
    "evaluate_engines",
    "write_engine_comparison",
]

CASES = ("healthy", "wear", "bearing", "drift")
#: Engines scored: PHDE, the Kalman benchmark, and PHDE without sensor validation.
ENGINES = ("phde", "kalman", "phde_raw")
#: First seed of the range reserved for evaluation runs.
EVAL_SEED_BASE = 10_000
_NO_DEFECT = 1e6


def case_well(case: str, well: int, seed_base: int = EVAL_SEED_BASE) -> dict[str, Any]:
    """Hidden life, drifts and plant seed of one evaluation well (reproducible)."""
    if case not in CASES:
        raise ValueError(f"unknown case {case!r}; choose from {CASES}")
    seed = seed_base + well
    rng = np.random.default_rng([seed, CASES.index(case), 99])
    drifts: tuple[SensorDrift, ...] = ()
    if case == "healthy":
        life = PumpLife(float(rng.uniform(0.00005, 0.00015)), _NO_DEFECT, 0.03)
    elif case == "wear":
        life = PumpLife(float(rng.uniform(0.0004, 0.0007)), _NO_DEFECT, 0.03)
    elif case == "bearing":
        life = PumpLife(
            float(rng.uniform(0.0001, 0.0003)),
            float(rng.uniform(30, 120)),
            float(rng.uniform(0.02, 0.04)),
        )
    else:
        life = PumpLife(float(rng.uniform(0.00005, 0.00015)), _NO_DEFECT, 0.03)
        drifts = (
            SensorDrift("discharge", int(rng.integers(45, 121)), float(rng.uniform(-0.04, -0.015))),
        )
    return {"seed": seed, "unit": CASES.index(case), "life": life, "drifts": drifts}


@dataclass
class WearAlertRule:
    """PHDE's hydraulic-inspection rule, applicable to any engine's wear estimate."""

    threshold: float = 0.05
    persistence_days: int = 7
    run: int = 0

    def update(self, level: float | None, sd: float | None, credible: bool) -> bool:
        ok = level is not None and sd is not None and credible
        self.run = self.run + 1 if ok and level - 2 * sd >= self.threshold else 0  # type: ignore[operator]
        return self.run >= self.persistence_days


def _true_event_day(case_args: dict[str, Any], truth_days: int) -> int | None:
    """Day of the first modeled event of the well's first pump, left untouched."""
    plant = EspPlant(seed=case_args["seed"], unit=case_args["unit"], first_life=case_args["life"])
    for day in range(1, truth_days + 1):
        plant.advance(day)
        if plant.failure() is not None:
            return day
    return None


def _covered(lo: float | None, hi: float | None, horizon: int, truth: float | None) -> bool:
    """Is the true RUL inside the interval? ``None`` truth = beyond the truth window."""
    lo_v = float(horizon) if lo is None else lo  # interval entirely beyond the horizon
    if truth is None:
        return hi is None
    return lo_v <= truth and (hi is None or truth <= hi)


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Rows as plain JSON values: NumPy scalars unwrapped, NaN (not applicable) as null."""
    out = []
    for row in df.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for k, v in row.items():
            if isinstance(v, np.generic):
                v = v.item()
            clean[str(k)] = None if isinstance(v, float) and not np.isfinite(v) else v
        out.append(clean)
    return out


@dataclass
class EngineComparison:
    """Per-assessment rows and the per-case summary table."""

    daily: pd.DataFrame
    rul: pd.DataFrame
    alerts: pd.DataFrame
    summary: pd.DataFrame
    paired: pd.DataFrame
    n_wells: int
    days: int
    seed_base: int
    settings: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "synthetic": True,
            "disclaimer": DISCLAIMER,
            "n_wells_per_case": self.n_wells,
            "days": self.days,
            "seed_base": self.seed_base,
            "settings": self.settings,
            "summary": _records(self.summary),
            "paired_differences": _records(self.paired),
        }

    def to_markdown(self) -> str:
        s = self.summary
        lines = [
            "# PHDE vs Kalman benchmark (synthetic)",
            "",
            f"> {DISCLAIMER}",
            "",
            f"{self.n_wells} simulated wells per case, {self.days} days each, evaluation seeds "
            f"{self.seed_base}-{self.seed_base + self.n_wells - 1} (reserved for scoring). Both "
            "engines read the same daily measurements; nothing is repaired during a run. "
            "Simulator ground truth is used only to score.",
            "",
            "| case | engine | wear MAE (pp of head) | wear P90 abs err | bearing MAE "
            "| bearing MAE after onset | false wear alerts (wells) | first wear alert, days "
            f"after truth crosses 5 % | RUL {RUL_INTERVAL:.0%} PI coverage |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for r in s.itertuples():
            delay = "n/a" if pd.isna(r.alert_delay_median) else f"{r.alert_delay_median:+.0f}"
            cov = "n/a" if r.rul_n == 0 else f"{r.rul_coverage:.0%} ({r.rul_covered}/{r.rul_n})"
            onset = "n/a" if pd.isna(r.bearing_mae_onset) else f"{r.bearing_mae_onset:.3f}"
            bear = "n/a" if pd.isna(r.bearing_mae) else f"{r.bearing_mae:.3f}"
            lines.append(
                f"| {r.case} | {r.engine} | {100 * r.wear_mae:.2f} | {100 * r.wear_p90:.2f} "
                f"| {bear} | {onset} | {r.false_alert_wells}/{r.n_wells} "
                f"| {delay} | {cov} |"
            )
        lines += [
            "",
            "## Paired differences (PHDE minus Kalman, mean over wells, 95 % bootstrap CI)",
            "",
            "Negative = PHDE has the smaller error.",
            "",
            "| case | metric | mean difference | 95 % CI |",
            "|---|---|---:|---:|",
        ]
        for r in self.paired.itertuples():
            scale = 100.0 if r.metric.startswith("wear") else 1.0
            unit = " pp" if scale == 100.0 else ""
            lines.append(
                f"| {r.case} | {r.metric} | {scale * r.mean:+.3f}{unit} | "
                f"[{scale * r.ci_low:+.3f}, {scale * r.ci_high:+.3f}] |"
            )
        lines += [
            "",
            "How to read it:",
            "",
            "- *Wear error* compares each engine's head-loss estimate with the simulator's "
            "stage wear on the days both report one (PHDE reports none during its minimum "
            "history).",
            "- *False wear alerts*: wells where the wear-alert rule fired while the true head "
            "loss was below 5 %. The drift case is the critical one: a gauge drifting low "
            "lowers the apparent head exactly like wear.",
            "- *phde_raw* is an ablation, not an engine: PHDE with the sensor check switched "
            "off (drifting readings used as they are). It has no RUL rows.",
            "- *RUL coverage*: a well-calibrated 80 % interval covers about 80 % of the "
            "assessments. Assessments are not independent within a well.",
            "- Both engines know the simulator's well model and pump curve exactly; real data "
            "would be harder.",
        ]
        return "\n".join(lines) + "\n"


def evaluate_engines(
    n_wells: int = 20,
    days: int = 365,
    seed_base: int = EVAL_SEED_BASE,
    assess_every: int = 14,
    truth_days: int = 2000,
    n_boot: int = 2000,
    cases: tuple[str, ...] = CASES,
    advisor: AdvisorConfig | None = None,
    prior: FleetPrior = A4_INDEPENDENT_PRIOR,
) -> EngineComparison:
    """Run both engines on ``n_wells`` wells of every case and score them.

    ``prior`` is what the engines and the advisor believe about the fleet: the independent prior
    by default (A4, D-35). The simulator's own prior is used only if passed explicitly.
    """
    if n_wells < 2:
        raise ValueError("n_wells must be >= 2")
    adv_cfg = advisor or AdvisorConfig(n_particles=300)
    daily_rows: list[dict[str, Any]] = []
    rul_rows: list[dict[str, Any]] = []
    alert_rows: list[dict[str, Any]] = []
    econ = Economics()
    for case in cases:
        for w in range(n_wells):
            args = case_well(case, w, seed_base)
            event_day = _true_event_day(args, truth_days)
            plant = EspPlant(
                seed=args["seed"], unit=args["unit"], first_life=args["life"], drifts=args["drifts"]
            )
            pr = prior
            ph = PhdeEngine(plant.site, pr, plant.calibration, trip_wear=plant.table.trip_wear,
                            config=PhdeConfig())  # fmt: skip
            raw = PhdeEngine(plant.site, pr, plant.calibration, trip_wear=plant.table.trip_wear,
                             config=PhdeConfig(validate_sensors=False))  # fmt: skip
            kf = TwinEstimator(plant.site, pr, plant.calibration, trip_wear=plant.table.trip_wear)
            advise = WorkoverAdvisor(plant.table, econ, pr, adv_cfg)
            rules = {e: WearAlertRule() for e in ENGINES}
            first_alert: dict[str, int | None] = dict.fromkeys(ENGINES)
            false_alert = dict.fromkeys(ENGINES, False)
            cross_day: int | None = None
            for day in range(1, days + 1):
                plant.advance(day)
                if plant.failure() is not None:
                    break
                m = plant.measure(day)
                a = ph.step(m)
                k = kf.step(m)
                ar = raw.step(m).hydraulic
                w_true, b_true = plant.pump.wear, plant.pump.bearing
                if cross_day is None and w_true >= 0.05:
                    cross_day = day
                h = a.hydraulic
                bel = a.belief
                b_phde = (
                    None
                    if bel is None or a.bearing.status == "insufficient_history"
                    else bel.bearing
                )
                daily_rows.append(
                    {
                        "case": case, "well": w, "day": day, "true_wear": w_true,
                        "true_bearing": b_true, "phde_wear": h.trend_deficit,
                        "kalman_wear": k.wear, "phde_raw_wear": ar.trend_deficit,
                        "phde_bearing": b_phde, "kalman_bearing": k.bearing,
                        "phde_raw_bearing": None,  # the ablation only changes hydraulics
                    }
                )  # fmt: skip
                credible_k = not k.flagged and max(abs(k.ewma_intake), abs(k.ewma_discharge)) <= (
                    kf.monitors["intake"].threshold
                )
                credible_p = not a.flagged and a.check.in_band
                for name, level, sd, cred in (
                    ("phde", h.trend_deficit, h.trend_deficit_sd, credible_p),
                    ("kalman", k.wear, k.wear_sd, credible_k),
                    ("phde_raw", ar.trend_deficit, ar.trend_deficit_sd, True),
                ):
                    if rules[name].update(level, sd, cred) and first_alert[name] is None:
                        first_alert[name] = day
                        false_alert[name] = w_true < rules[name].threshold
                if day % assess_every == 0 and bel is not None:
                    truth = None if event_day is None else float(event_day - day)
                    for name, belief in (
                        ("phde", bel),
                        ("kalman", DegradationBelief.from_estimate(k)),
                    ):
                        adv = advise.advise(day, day, 0.0, belief)
                        rul_rows.append(
                            {
                                "case": case, "well": w, "day": day, "engine": name,
                                "median": adv.median_days_to_failure, "low": adv.rul_low_days,
                                "high": adv.rul_high_days, "true_rul": truth,
                                "covered": _covered(adv.rul_low_days, adv.rul_high_days,
                                                    adv.horizon_days, truth),
                            }
                        )  # fmt: skip
            for name in ENGINES:
                fa = first_alert[name]
                alert_rows.append(
                    {
                        "case": case, "well": w, "engine": name, "first_alert_day": fa,
                        "false_alert": false_alert[name], "true_cross_day": cross_day,
                        "delay": None if fa is None or cross_day is None else fa - cross_day,
                    }
                )  # fmt: skip

    daily = pd.DataFrame(daily_rows)
    rul = pd.DataFrame(rul_rows)
    alerts = pd.DataFrame(alert_rows)
    summary, paired = _summarise(daily, rul, alerts, cases, n_wells, n_boot, seed_base)
    return EngineComparison(
        daily, rul, alerts, summary, paired, n_wells, days, seed_base,
        settings={"assess_every_days": assess_every, "truth_days": truth_days,
                  "rul_interval": RUL_INTERVAL, "advisor_particles": adv_cfg.n_particles,
                  "wear_alert_threshold": WearAlertRule().threshold,
                  "wear_alert_persistence_days": WearAlertRule().persistence_days},
    )  # fmt: skip


def _boot(x: np.ndarray, n_boot: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, size=(n_boot, x.size))
    lo, hi = np.percentile(x[idx].mean(axis=1), [2.5, 97.5])
    return float(lo), float(hi)


def _summarise(
    daily: pd.DataFrame,
    rul: pd.DataFrame,
    alerts: pd.DataFrame,
    cases: tuple[str, ...],
    n_wells: int,
    n_boot: int,
    seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    paired: list[dict[str, Any]] = []
    for case in cases:
        d = daily[daily.case == case]
        both_w = d.dropna(subset=["phde_wear"])
        both_b = d.dropna(subset=["phde_bearing"])
        onset_b = both_b[both_b.true_bearing > 0]
        per_well: dict[str, dict[str, pd.Series]] = {}
        for eng in ENGINES:
            ew = (both_w[f"{eng}_wear"] - both_w.true_wear).abs()
            eb = (both_b[f"{eng}_bearing"] - both_b.true_bearing).abs()
            eo = (onset_b[f"{eng}_bearing"] - onset_b.true_bearing).abs()
            per_well[eng] = {
                "wear": ew.groupby(both_w.well).mean(),
                "bearing": eb.groupby(both_b.well).mean(),
            }
            al = alerts[(alerts.case == case) & (alerts.engine == eng)]
            r = rul[(rul.case == case) & (rul.engine == eng)]
            rows.append(
                {
                    "case": case,
                    "engine": eng,
                    "n_wells": n_wells,
                    "wear_mae": float(ew.mean()) if len(ew) else float("nan"),
                    "wear_p90": float(ew.quantile(0.9)) if len(ew) else float("nan"),
                    "bearing_mae": float(eb.mean()) if len(eb) else float("nan"),
                    "bearing_mae_onset": float(eo.mean()) if len(eo) else float("nan"),
                    "false_alert_wells": int(al.false_alert.sum()),
                    "alert_wells": int(al.first_alert_day.notna().sum()),
                    "alert_delay_median": float(al.delay.dropna().median())
                    if al.delay.notna().any()
                    else float("nan"),
                    "rul_n": len(r),
                    "rul_covered": int(r.covered.sum()) if len(r) else 0,
                    "rul_coverage": float(r.covered.mean()) if len(r) else float("nan"),
                }
            )
        for metric in ("wear", "bearing"):
            diff = (per_well["phde"][metric] - per_well["kalman"][metric]).dropna().to_numpy()
            if diff.size >= 2:
                lo, hi = _boot(diff, n_boot, seed)
                paired.append(
                    {
                        "case": case,
                        "metric": f"{metric} MAE",
                        "mean": float(diff.mean()),
                        "ci_low": lo,
                        "ci_high": hi,
                    }
                )
    return pd.DataFrame(rows), pd.DataFrame(paired)


def write_engine_comparison(result: EngineComparison, out_dir: str | Path) -> dict[str, Path]:
    """Write the PHDE vs Kalman report (Markdown, strict JSON and two CSVs) to ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "report": out / "phde_vs_kalman.md",
        "json": out / "phde_vs_kalman.json",
        "rul": out / "phde_rul_assessments.csv",
        "alerts": out / "phde_wear_alerts.csv",
    }
    paths["report"].write_text(result.to_markdown(), encoding="utf-8")
    paths["json"].write_text(json.dumps(result.to_dict(), indent=2) + "\n", encoding="utf-8")
    result.rul.to_csv(paths["rul"], index=False)
    result.alerts.to_csv(paths["alerts"], index=False)
    return paths
