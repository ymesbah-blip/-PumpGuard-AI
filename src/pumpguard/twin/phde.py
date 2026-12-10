"""Pump Health & Degradation Engine (PHDE): condition assessment for the ESP twin.

PHDE is the primary condition-assessment engine of the digital twin. Each day it
answers, per assembly, *what changed*, *which measurements support it*, *how
uncertain the estimate is*, and it raises findings that a maintenance action can be
tied to. The Kalman filters in :mod:`pumpguard.twin.estimator` stay available as a
benchmark.

**Hydraulics (pump stages).** From the validated flow, intake and discharge readings:

* expected head ``H_exp = H_new(Q_measured)``: the unworn catalog curve at the
  measured rate and the site speed (affinity laws), in meters;
* measured head ``H_meas = (p_discharge - p_intake) / (rho g)``, in meters;
* signed head residual ``H_meas - H_exp`` (kept as evidence) and relative head
  deficit ``(H_exp - H_meas) / H_exp``, a *measured* performance difference;
* a robust trend (Theil-Sen slope, median intercept) of the daily head deficit over
  the last ``trend_window_days`` of comparable readings gives the current deficit and
  its rate. Stage wear multiplies every stage's head by ``1 - w``, so at a given flow
  the trend level is the stage wear estimate. The **Stage Wear Index** (SWI) puts it
  on its own 0-100 scale: 0 = new stages, 100 = the wear at which the modeled
  operating point reaches the underload trip.

Comparable readings: pump running, at least ``startup_exclusion_days`` after start,
same (fixed) drive speed, measured flow inside the catalog flow range of the curve.
At least ``min_history_obs`` readings spanning ``min_history_span_days`` are needed;
otherwise the hydraulic estimate is reported as *insufficient history*.

Flagged readings (shared :class:`~pumpguard.twin.estimator.SensorCheck`): a flagged
gauge is **substituted** by its well-model value at the measured flow, retroactively
over the trend window since its last recalibration (the drift began before it was
detected). A flagged flowmeter **excludes** the hydraulic reading, because the
expected head depends on the flow.

**Bearings (motor and bearing assembly).** Every supplied vibration feature is
compared with its healthy reference (calibration at zero damage). Features that
respond to outer-race damage (the envelope BPFO ratio; RMS and kurtosis in signal
mode) are inverted through the calibration of the package's own signal generator
and fused by inverse variance; their weights are reported as contributions. The
BPFI ratio does not respond to an outer-race defect and is reported as a cross-check
only. A defect is *detected* when the fused damage exceeds the BPFO 3-sigma detection
limit on 3 of the last 5 readings; damage and its exponential growth then come from a
Theil-Sen fit of ``log(damage)`` since onset. The **Bearing Damage Index** (BDI): 0 =
no damage, 100 = the modeled failure severity.

A missing vibration reading is never read as a healthy bearing: the last estimate
is *projected* with growing uncertainty (``projected``), and after
``unavailable_after_days`` the index is reported *unavailable*. Until enough readings
exist it is *insufficient history*.

**Pump Health Index** (PHI): ``100 - max(SWI, BDI)``, 100 = the healthy reference.
The larger index names the limiting assembly. If one index is unavailable, PHI is
reported as an upper bound and marked incomplete.

Everything here is synthetic and not calibrated to a real ESP.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from .._validation import FloatArray
from ..units import bpd_to_m3s
from .advisor import DegradationBelief
from .estimator import SensorCheck, SensorCheckResult
from .plant import (
    SENSORS,
    VIBRATION_FEATURE,
    EspSite,
    FeatureCalibrations,
    FleetPrior,
    Measurement,
    Sensor,
    SensorNoise,
    VibrationCalibration,
    feature_calibrations,
)

__all__ = [
    "BearingAssessment",
    "HealthSummary",
    "HydraulicAssessment",
    "PhdeAssessment",
    "PhdeConfig",
    "PhdeEngine",
    "RobustTrend",
    "robust_trend",
]

HydraulicStatus = Literal["ok", "insufficient_history"]
BearingStatus = Literal[
    "insufficient_history", "not_detected", "detected", "projected", "unavailable"
]
ReadingUse = Literal["used", "substituted", "excluded", "not_used"]
HealthStatus = Literal["normal", "watch", "alert", "unknown"]

#: Theil-Sen has ~91 % of the efficiency of least squares on Gaussian noise; its
#: standard errors are the least-squares ones inflated by 1/sqrt(0.91).
_TS_INFLATION = 1.0 / math.sqrt(0.91)
_MAD_TO_SD = 1.4826


@dataclass(frozen=True)
class PhdeConfig:
    """Windows, minimum histories and thresholds (documented in ``docs/phde.md``)."""

    trend_window_days: int = 90
    min_history_obs: int = 14
    min_history_span_days: int = 10
    startup_exclusion_days: int = 2
    bearing_window_days: int = 45
    bearing_min_readings: int = 3
    detect_k: int = 3
    detect_of: int = 5
    detection_sigma: float = 3.0
    bearing_min_growth_points: int = 7
    unavailable_after_days: int = 14
    inspection_thresholds: tuple[float, ...] = (0.05, 0.10)
    inspection_persistence_days: int = 7
    watch_below: float = 70.0
    alert_below: float = 40.0
    #: Ablation switch for evaluation only: False ignores the sensor check (no
    #: substitution, no credibility gate on findings).
    validate_sensors: bool = True

    def __post_init__(self) -> None:
        if self.min_history_obs < 3 or self.trend_window_days < self.min_history_span_days:
            raise ValueError("need min_history_obs >= 3 and a window longer than the min span")
        if not 0 < self.detect_k <= self.detect_of:
            raise ValueError("need 0 < detect_k <= detect_of")
        if self.bearing_min_growth_points < 3:
            raise ValueError("bearing_min_growth_points must be >= 3")
        if not 0 < self.alert_below < self.watch_below <= 100:
            raise ValueError("need 0 < alert_below < watch_below <= 100")
        if any(not 0 < t < 1 for t in self.inspection_thresholds):
            raise ValueError("inspection thresholds are head-deficit fractions in (0, 1)")


# ------------------------------------------------------------ robust trend


@dataclass(frozen=True)
class RobustTrend:
    """Theil-Sen line evaluated at ``t_ref`` with standard errors."""

    level: float
    level_sd: float
    slope: float
    slope_sd: float
    n: int
    span: float
    scatter: float


def robust_trend(
    t: FloatArray, y: FloatArray, t_ref: float, noise_sd: float | None = None
) -> RobustTrend:
    """Theil-Sen slope, median intercept, level at ``t_ref`` and standard errors.

    The residual scale is the larger of the robust scatter (1.4826 MAD) and
    ``noise_sd`` (the measurement noise propagated to ``y``), so the estimate never
    claims less noise than the sensors carry. Standard errors are the least-squares
    ones for that scale, inflated for Theil-Sen's efficiency.
    """
    t = np.asarray(t, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = t.size
    if n < 3 or y.size != n:
        raise ValueError("robust_trend needs at least 3 points and equal lengths")
    i, j = np.triu_indices(n, 1)
    dt = t[j] - t[i]
    ok = dt != 0
    if not ok.any():
        raise ValueError("robust_trend needs at least two distinct times")
    slope = float(np.median((y[j] - y[i])[ok] / dt[ok]))
    intercept = float(np.median(y - slope * t))
    resid = y - (intercept + slope * t)
    scatter = _MAD_TO_SD * float(np.median(np.abs(resid - np.median(resid))))
    s = max(scatter, noise_sd or 0.0, 1e-12)
    t_bar = float(t.mean())
    sxx = float(np.sum((t - t_bar) ** 2))
    level_sd = _TS_INFLATION * s * math.sqrt(1.0 / n + (t_ref - t_bar) ** 2 / sxx)
    slope_sd = _TS_INFLATION * s / math.sqrt(sxx)
    return RobustTrend(
        level=intercept + slope * t_ref,
        level_sd=level_sd,
        slope=slope,
        slope_sd=slope_sd,
        n=n,
        span=float(t.max() - t.min()),
        scatter=scatter,
    )


# ------------------------------------------------------------ assessments


@dataclass(frozen=True)
class HydraulicAssessment:
    """Pump-stage condition on one day."""

    status: HydraulicStatus
    valid_today: bool
    excluded_reason: str | None
    expected_head_m: float | None
    measured_head_m: float | None
    measured_head_raw_m: float | None
    head_residual_m: float | None
    head_deficit: float | None
    head_deficit_raw: float | None
    trend_deficit: float | None
    trend_deficit_sd: float | None
    wear_rate_per_day: float | None
    wear_rate_sd: float | None
    n_obs: int
    span_days: float
    window_days: int
    swi: float | None
    swi_sd: float | None
    readings: dict[str, ReadingUse]
    in_recommended_range: bool | None
    sustained_days: int


@dataclass(frozen=True)
class FeatureEvidence:
    """One vibration feature against its healthy reference."""

    value: float
    healthy_ref: float
    healthy_sd: float
    z: float
    responsive: bool
    damage_obs: float | None
    contribution: float


@dataclass(frozen=True)
class BearingAssessment:
    """Motor and bearing condition on one day."""

    status: BearingStatus
    features: dict[str, FeatureEvidence]
    supplied: tuple[str, ...]
    damage_obs: float | None
    damage: float | None
    damage_sd: float | None
    growth_per_day: float | None
    growth_sd: float | None
    growth_source: Literal["trend", "prior"] | None
    bdi: float | None
    bdi_sd: float | None
    onset_day: int | None
    days_since_reading: int | None
    n_readings: int
    detection_limit: float
    cross_check: str | None


@dataclass(frozen=True)
class SensorAssessment:
    """One sensor's credibility against the well model and how PHDE used it."""

    status: Literal["credible", "suspect"]
    use: ReadingUse
    measured: float | None
    model: float | None
    residual: float | None
    z: float | None
    ewma: float | None
    threshold: float
    flag_day: int | None
    match_scores: dict[str, float]


@dataclass(frozen=True)
class HealthSummary:
    """Pump Health Index and the limiting assembly."""

    phi: float | None
    phi_lo: float | None
    phi_hi: float | None
    status: HealthStatus
    limiting: Literal["pump_stages", "motor_bearings"] | None
    complete: bool
    note: str | None


@dataclass(frozen=True)
class PhdeAssessment:
    """Everything PHDE concludes on one day (JSON-friendly via :meth:`to_dict`)."""

    day: int
    age_days: int
    hydraulic: HydraulicAssessment
    bearing: BearingAssessment
    sensors: dict[str, SensorAssessment]
    health: HealthSummary
    findings: tuple[dict[str, Any], ...]
    belief: DegradationBelief | None
    check: SensorCheckResult = field(repr=False)

    @property
    def ready(self) -> bool:
        """True when the evidence supports a remaining-life forecast."""
        return self.belief is not None

    @property
    def flagged(self) -> tuple[Sensor, ...]:
        """Sensors the well-model check currently marks as suspect."""
        return self.check.flagged

    def legacy_estimate(self) -> dict[str, Any] | None:
        """The v1 ``estimate`` block (wear and bearing in model units) for old clients."""
        h, b = self.hydraulic, self.bearing
        if h.trend_deficit is None or h.trend_deficit_sd is None or self.belief is None:
            return None
        bear = b.damage if b.bdi is not None else None
        bear_sd = b.damage_sd if b.bdi is not None else None
        hh = None if h.swi is None else 1.0 - h.swi / 100.0
        bh = None if b.bdi is None else 1.0 - b.bdi / 100.0
        return {
            "wear": _r(max(h.trend_deficit, 0.0)),
            "wear_sd": _r(h.trend_deficit_sd),
            "bearing": None if bear is None else _r(bear),
            "bearing_sd": None if bear_sd is None else _r(bear_sd),
            "hydraulic_health": None if hh is None else _r(hh, 3),
            "bearing_health": None if bh is None else _r(bh, 3),
            "health": None if self.health.phi is None else _r(self.health.phi / 100.0, 3),
            "ewma_intake": _r(self.check.ewma_intake, 3),
            "ewma_discharge": _r(self.check.ewma_discharge, 3),
            "flagged": list(self.check.flagged),
        }

    def to_dict(self) -> dict[str, Any]:
        """Compact JSON form: ``None`` and empty values are dropped (absent = unknown).

        Day-invariant references (EWMA limit, healthy feature levels, detection
        limit) are written once, see :meth:`PhdeEngine.references`.
        """
        h, b = self.hydraulic, self.bearing
        return _compact(
            {
                "hydraulic": {
                    "status": h.status,
                    "valid_today": h.valid_today,
                    "excluded_reason": h.excluded_reason,
                    "expected_head_m": _r(h.expected_head_m, 1),
                    "measured_head_m": _r(h.measured_head_m, 1),
                    "measured_head_raw_m": _r(h.measured_head_raw_m, 1),
                    "head_residual_m": _r(h.head_residual_m, 1),
                    "head_deficit": _r(h.head_deficit),
                    "head_deficit_raw": _r(h.head_deficit_raw),
                    "trend_deficit": _r(h.trend_deficit),
                    "trend_deficit_sd": _r(h.trend_deficit_sd, 5),
                    "wear_rate_per_day": _r(h.wear_rate_per_day, 6),
                    "wear_rate_sd": _r(h.wear_rate_sd, 6),
                    "n_obs": h.n_obs,
                    "span_days": _r(h.span_days, 0),
                    "swi": _r(h.swi, 1),
                    "swi_sd": _r(h.swi_sd, 2),
                    "readings": h.readings,
                    "in_recommended_range": h.in_recommended_range,
                    "sustained_days": h.sustained_days,
                },
                "bearing": {
                    "status": b.status,
                    "features": {
                        k: {
                            "value": _r(f.value, 4),
                            "z": _r(f.z, 2),
                            "damage_obs": _r(f.damage_obs, 4),
                            "contribution": _r(f.contribution, 3),
                        }
                        for k, f in b.features.items()
                    },
                    "damage_obs": _r(b.damage_obs),
                    "damage": _r(b.damage),
                    "damage_sd": _r(b.damage_sd),
                    "growth_per_day": _r(b.growth_per_day, 5),
                    "growth_sd": _r(b.growth_sd, 5),
                    "growth_source": b.growth_source,
                    "bdi": _r(b.bdi, 1),
                    "bdi_sd": _r(b.bdi_sd, 2),
                    "onset_day": b.onset_day,
                    "days_since_reading": b.days_since_reading,
                    "n_readings": b.n_readings,
                    "cross_check": b.cross_check,
                },
                "sensors": {
                    k: {
                        "status": s.status,
                        "use": s.use,
                        "measured": _r(s.measured, 2),
                        "model": _r(s.model, 2),
                        "residual": _r(s.residual, 3),
                        "z": _r(s.z, 2),
                        "ewma": _r(s.ewma, 3),
                        "flag_day": s.flag_day,
                        "match": {kk: _r(vv, 3) for kk, vv in s.match_scores.items()},
                    }
                    for k, s in self.sensors.items()
                },
                "health": {
                    "phi": _r(self.health.phi, 1),
                    "phi_lo": _r(self.health.phi_lo, 1),
                    "phi_hi": _r(self.health.phi_hi, 1),
                    "status": self.health.status,
                    "limiting": self.health.limiting,
                    "complete": self.health.complete,
                    "note": self.health.note,
                },
            }
        )


def _compact(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            v = _compact(v)
        if v is None or v == {} or v == []:
            continue
        out[k] = v
    return out


def _r(x: float | None, nd: int = 4) -> float | None:
    if x is None or not math.isfinite(x):
        return None
    return round(float(x), nd)


# ----------------------------------------------------------------- engine


@dataclass
class _HydObs:
    day: int
    flow: float
    expected_head: float
    intake: float
    discharge: float
    intake_model: float
    discharge_model: float
    noise_sd: float


@dataclass
class _VibObs:
    day: int
    damage: float
    sd: float
    exceeds: bool


class PhdeEngine:
    """Daily condition assessment of one ESP (resets with each new pump)."""

    def __init__(
        self,
        site: EspSite,
        prior: FleetPrior,
        calibration: VibrationCalibration,
        noise: SensorNoise | None = None,
        trip_wear: float = 0.42,
        config: PhdeConfig | None = None,
    ) -> None:
        self.site, self.prior, self.cal = site, prior, calibration
        self.noise = noise or SensorNoise()
        self.trip_wear = trip_wear
        self.config = config or PhdeConfig()
        self.check = SensorCheck(site, self.noise)
        self._features: FeatureCalibrations | None = None
        self._catalog = site.catalog_flow_range_bpd()
        self._recommended = site.recommended_flow_range_bpd()
        rho_g = site.well.density_kg_m3 * site.well.g
        self._bar_to_m = 1e5 / rho_g
        # BPFO detection limit: the damage at which the mean ratio reaches the healthy
        # reference plus `detection_sigma` healthy standard deviations.
        thr = float(calibration.mean[0] + self.config.detection_sigma * calibration.std[0])
        self.detection_limit = float(np.interp(thr, calibration.mean, calibration.severity))
        self._suspect: dict[Sensor, list[list[float]]] = {s: [] for s in SENSORS}
        self._last_clear: dict[Sensor, int] = dict.fromkeys(SENSORS, 0)
        self.new_pump(day=0)

    def references(self, signal_features: bool = False) -> dict[str, Any]:
        """Day-invariant references used by the assessments (for the JSON header)."""
        feats: dict[str, Any] = {
            VIBRATION_FEATURE: {
                "ref": _r(float(self.cal.mean[0]), 4),
                "ref_sd": _r(float(self.cal.std[0]), 4),
                "responsive": True,
            }
        }
        if signal_features:
            fc = feature_calibrations(self.site.speed_rpm, self.site.n_vanes)
            for k, cal in fc.tables.items():
                if k != VIBRATION_FEATURE:
                    feats[k] = {
                        "ref": _r(float(cal.mean[0]), 4),
                        "ref_sd": _r(float(cal.std[0]), 4),
                        "responsive": k in fc.responsive,
                    }
        return {
            "ewma_limit_sigma": _r(self.check.monitors["intake"].threshold, 4),
            "bearing_detection_limit": _r(self.detection_limit, 4),
            "trend_window_days": self.config.trend_window_days,
            "vibration_features": feats,
        }

    # -- lifecycle
    def new_pump(self, day: int) -> None:
        """A new ESP (and new downhole gauges) is installed on ``day``."""
        self.install_day = day
        self._hyd: deque[_HydObs] = deque()
        self._vib: deque[_VibObs] = deque()
        self._n_vib = 0
        self._last_vib_day: int | None = None
        self._onset_day: int | None = None
        self._last_bearing: tuple[int, BearingAssessment] | None = None
        self._cross_z: dict[str, deque[float]] = {}
        self._next_threshold = 0
        self._sustained = 0
        for sensor in ("intake", "discharge"):
            self.sensor_cleared(sensor, day)

    def sensor_cleared(self, sensor: Sensor, day: int) -> None:
        """``sensor`` was recalibrated (or replaced) on ``day``: its drift has ended."""
        self.check.cleared(sensor)
        for iv in self._suspect[sensor]:
            if iv[1] == math.inf:
                iv[1] = day - 1
        self._last_clear[sensor] = day

    # -- hydraulics
    def _use(self, sensor: Sensor, day: int) -> ReadingUse:
        for a, b in self._suspect[sensor]:
            if a <= day <= b:
                return "excluded" if sensor == "flow" else "substituted"
        return "used"

    def _deficit(self, o: _HydObs, raw: bool = False) -> tuple[float, float]:
        """(measured head in m, relative deficit) for one stored reading."""
        p_in, p_out = o.intake, o.discharge
        if not raw:
            if self._use("intake", o.day) == "substituted":
                p_in = o.intake_model
            if self._use("discharge", o.day) == "substituted":
                p_out = o.discharge_model
        head = (p_out - p_in) * self._bar_to_m
        return head, (o.expected_head - head) / o.expected_head

    def _noise_sd(self, flow: float, intake: float, discharge: float) -> float:
        """First-order propagation of the sensor noise into the head deficit."""

        def deficit(q: float, pi: float, po: float) -> float:
            return 1.0 - (po - pi) * self._bar_to_m / self.site.new_head_m(bpd_to_m3s(q))

        x0 = (flow, intake, discharge)
        sig = (self.noise.flow_rel * flow, self.noise.pressure_bar, self.noise.pressure_bar)
        var = 0.0
        for i, s in enumerate(sig):
            h = 1e-3 * max(abs(x0[i]), 1.0)
            xp, xm = list(x0), list(x0)
            xp[i] += h
            xm[i] -= h
            var += ((deficit(*xp) - deficit(*xm)) / (2 * h) * s) ** 2
        return math.sqrt(var)

    def _hydraulic(self, m: Measurement, chk: SensorCheckResult) -> HydraulicAssessment:
        cfg = self.config
        age = m.day - self.install_day
        reason: str | None = None
        lo, hi = self._catalog
        if age <= cfg.startup_exclusion_days:
            reason = (
                f"start-up: the first {cfg.startup_exclusion_days} days after start are excluded"
            )
        elif not lo < m.flow_bpd < hi:
            reason = "measured flow is outside the pump curve's flow range"
        elif self._use("flow", m.day) == "excluded":
            reason = "flowmeter is suspect: the hydraulic reading is excluded"

        expected = measured = measured_raw = resid = deficit = deficit_raw = None
        in_range: bool | None = None
        if m.flow_bpd > 0 and lo < m.flow_bpd < hi:
            expected = self.site.new_head_m(bpd_to_m3s(m.flow_bpd))
            obs = _HydObs(
                day=m.day,
                flow=m.flow_bpd,
                expected_head=expected,
                intake=m.intake_bar,
                discharge=m.discharge_bar,
                intake_model=chk.intake_model_bar,
                discharge_model=chk.discharge_model_bar,
                noise_sd=self._noise_sd(m.flow_bpd, m.intake_bar, m.discharge_bar),
            )
            measured, deficit = self._deficit(obs)
            measured_raw, deficit_raw = self._deficit(obs, raw=True)
            resid = measured - expected
            if self._recommended is not None:
                in_range = bool(self._recommended[0] <= m.flow_bpd <= self._recommended[1])
            if reason is None:
                self._hyd.append(obs)
        while self._hyd and self._hyd[0].day <= m.day - cfg.trend_window_days:
            self._hyd.popleft()

        readings: dict[str, ReadingUse] = {}
        for s in SENSORS:
            if reason is not None and not reason.startswith("flowmeter"):
                readings[s] = "not_used"
            elif reason is not None:  # flowmeter suspect: the whole reading is excluded
                readings[s] = "excluded"
            else:
                readings[s] = self._use(s, m.day)

        pts = [o for o in self._hyd if self._use("flow", o.day) == "used"]
        n = len(pts)
        span = float(pts[-1].day - pts[0].day) if n else 0.0
        if n < cfg.min_history_obs or span < cfg.min_history_span_days:
            self._sustained = 0
            return HydraulicAssessment(
                status="insufficient_history",
                valid_today=reason is None,
                excluded_reason=reason,
                expected_head_m=expected,
                measured_head_m=measured,
                measured_head_raw_m=measured_raw,
                head_residual_m=resid,
                head_deficit=deficit,
                head_deficit_raw=deficit_raw,
                trend_deficit=None,
                trend_deficit_sd=None,
                wear_rate_per_day=None,
                wear_rate_sd=None,
                n_obs=n,
                span_days=span,
                window_days=cfg.trend_window_days,
                swi=None,
                swi_sd=None,
                readings=readings,
                in_recommended_range=in_range,
                sustained_days=0,
            )
        t = np.array([o.day for o in pts], dtype=np.float64)
        y = np.array([self._deficit(o)[1] for o in pts])
        noise = float(np.sqrt(np.mean([o.noise_sd**2 for o in pts])))
        tr = robust_trend(t, y, float(m.day), noise_sd=noise)
        level = max(tr.level, 0.0)
        swi = float(np.clip(100.0 * level / self.trip_wear, 0.0, 100.0))
        swi_sd = 100.0 * tr.level_sd / self.trip_wear

        credible = (not chk.flagged and chk.in_band) or not cfg.validate_sensors
        if self._next_threshold < len(cfg.inspection_thresholds):
            thr = cfg.inspection_thresholds[self._next_threshold]
            self._sustained = (
                self._sustained + 1 if credible and level - 2 * tr.level_sd >= thr else 0
            )
        else:
            self._sustained = 0
        return HydraulicAssessment(
            status="ok",
            valid_today=reason is None,
            excluded_reason=reason,
            expected_head_m=expected,
            measured_head_m=measured,
            measured_head_raw_m=measured_raw,
            head_residual_m=resid,
            head_deficit=deficit,
            head_deficit_raw=deficit_raw,
            trend_deficit=level,
            trend_deficit_sd=tr.level_sd,
            wear_rate_per_day=tr.slope,
            wear_rate_sd=tr.slope_sd,
            n_obs=n,
            span_days=span,
            window_days=cfg.trend_window_days,
            swi=swi,
            swi_sd=swi_sd,
            readings=readings,
            in_recommended_range=in_range,
            sustained_days=self._sustained,
        )

    # -- bearings
    def _feature_tables(self, names: set[str]) -> FeatureCalibrations | None:
        if names <= {VIBRATION_FEATURE}:
            return None
        if self._features is None:
            self._features = feature_calibrations(self.site.speed_rpm, self.site.n_vanes)
        return self._features

    def _invert(self, cal: VibrationCalibration, value: float) -> tuple[float, float]:
        b = float(np.interp(value, cal.mean, cal.severity))
        slope = max(cal.slope_at(b), 1e-9)
        return b, cal.std_at(b) / slope

    def _bearing(self, m: Measurement, age: int) -> BearingAssessment:
        cfg = self.config
        feats = m.vibration_features
        if feats is None and m.vibration is not None:
            feats = {VIBRATION_FEATURE: m.vibration}
        if not feats:
            return self._bearing_without_reading(m.day, age)

        tables = self._feature_tables(set(feats))
        evidence: dict[str, FeatureEvidence] = {}
        weights: dict[str, float] = {}
        estimates: dict[str, float] = {}
        cross: str | None = None
        others: dict[str, tuple[VibrationCalibration, float]] = {}
        for name, value in feats.items():
            if name == VIBRATION_FEATURE:
                cal, responsive = self.cal, True
            elif tables is not None and name in tables.tables:
                cal, responsive = tables.tables[name], name in tables.responsive
            else:
                continue
            ref, ref_sd = float(cal.mean[0]), float(cal.std[0])
            z = (value - ref) / ref_sd
            dmg: float | None = None
            if responsive:
                dmg, sd = self._invert(cal, value)
                estimates[name] = dmg
                weights[name] = 1.0 / max(sd, 1e-6) ** 2
            else:
                others[name] = (cal, value)
            evidence[name] = FeatureEvidence(value, ref, ref_sd, z, responsive, dmg, 0.0)
        if not weights:
            return self._bearing_without_reading(m.day, age)
        wsum = sum(weights.values())
        for name in weights:
            f = evidence[name]
            evidence[name] = FeatureEvidence(
                f.value, f.healthy_ref, f.healthy_sd, f.z, f.responsive, f.damage_obs,
                weights[name] / wsum,
            )  # fmt: skip
        b_obs = sum(weights[k] * estimates[k] for k in weights) / wsum
        sd_obs = 1.0 / math.sqrt(wsum)
        cross = self._cross_check(others, b_obs)

        self._n_vib += 1
        self._last_vib_day = m.day
        self._vib.append(_VibObs(m.day, b_obs, sd_obs, bool(b_obs > self.detection_limit)))
        while self._vib and self._vib[0].day <= m.day - cfg.bearing_window_days:
            self._vib.popleft()

        recent = list(self._vib)[-cfg.detect_of :]
        if self._onset_day is None and sum(o.exceeds for o in recent) >= cfg.detect_k:
            self._onset_day = next(o.day for o in recent if o.exceeds)

        base: dict[str, Any] = {
            "features": evidence,
            "supplied": tuple(feats),
            "damage_obs": b_obs,
            "days_since_reading": 0,
            "n_readings": self._n_vib,
            "detection_limit": self.detection_limit,
            "cross_check": cross,
        }
        if self._n_vib < cfg.bearing_min_readings:
            out = BearingAssessment(
                status="insufficient_history",
                damage=None, damage_sd=None, growth_per_day=None, growth_sd=None,
                growth_source=None, bdi=None, bdi_sd=None, onset_day=None, **base,
            )  # fmt: skip
        elif self._onset_day is None:
            out = BearingAssessment(
                status="not_detected",
                damage=0.0, damage_sd=self.detection_limit / 2,
                growth_per_day=None, growth_sd=None, growth_source=None,
                bdi=0.0, bdi_sd=100.0 * self.detection_limit / 2 / self.prior.failure_severity,
                onset_day=None, **base,
            )  # fmt: skip
        else:
            out = self._bearing_trend(m.day, base)
        self._last_bearing = (m.day, out)
        return out

    def _cross_check(
        self, others: dict[str, tuple[VibrationCalibration, float]], b_obs: float
    ) -> str | None:
        """Is each non-responsive feature explained by the outer-race damage estimate?

        The feature is compared with its calibration *at the estimated damage* (an
        outer-race defect moves the BPFI ratio a little too). A separate signature is
        reported only when it exceeds that by ``detection_sigma`` on ``detect_k`` of the
        last ``detect_of`` readings: single readings have heavy tails.
        """
        cfg = self.config
        notes: list[str] = []
        for name, (cal, value) in others.items():
            z = (value - float(cal.mean_at(b_obs))) / cal.std_at(b_obs)
            hist = self._cross_z.setdefault(name, deque(maxlen=cfg.detect_of))
            hist.append(z)
            hits = sum(abs(v) > cfg.detection_sigma for v in hist)
            label = "BPFI ratio" if name == "env_bpfi_ratio" else name
            if hits >= cfg.detect_k:
                notes.append(
                    f"{label} exceeds what the outer-race estimate explains on {hits} of the last "
                    f"{len(hist)} readings: inspect for a defect the calibration does not cover "
                    "(e.g. inner race)"
                )
            else:
                notes.append(
                    f"{label} consistent with the outer-race estimate: no separate signature"
                )
        return "; ".join(notes) or None

    def _bearing_trend(self, day: int, base: dict[str, Any]) -> BearingAssessment:
        cfg = self.config
        if self._onset_day is None:  # only called after onset detection
            raise RuntimeError("bearing trend requested before damage onset was detected")
        floor = self.detection_limit / 2
        pts = [o for o in self._vib if o.day >= self._onset_day]
        t = np.array([o.day for o in pts], dtype=np.float64)
        b = np.maximum([o.damage for o in pts], floor)
        logb = np.log(b)
        sd_log = np.array([o.sd for o in pts]) / b
        noise = float(np.sqrt(np.mean(sd_log**2)))
        lo_g, hi_g = 1e-4, 0.2
        if len(pts) >= cfg.bearing_min_growth_points and np.ptp(t) > 0:
            tr = robust_trend(t, logb, float(day), noise_sd=noise)
            growth = float(np.clip(tr.slope, lo_g, hi_g))
            growth_sd, source = tr.slope_sd, "trend"
            level, level_sd = tr.level, tr.level_sd
            if growth != tr.slope:  # slope clipped: re-anchor the level on the bound
                level = float(np.median(logb + growth * (day - t)))
        else:
            growth, growth_sd, source = self.prior.growth_mean, self.prior.growth_std, "prior"
            level = float(np.median(logb + growth * (day - t)))
            level_sd = math.sqrt(noise**2 / len(pts) + (growth_sd * float(np.mean(day - t))) ** 2)
        damage = math.exp(level)
        damage_sd = damage * level_sd
        fs = self.prior.failure_severity
        return BearingAssessment(
            status="detected",
            damage=damage,
            damage_sd=damage_sd,
            growth_per_day=growth,
            growth_sd=growth_sd,
            growth_source=source,  # type: ignore[arg-type]
            bdi=float(np.clip(100.0 * damage / fs, 0.0, 100.0)),
            bdi_sd=100.0 * damage_sd / fs,
            onset_day=self._onset_day,
            **base,
        )

    def _bearing_without_reading(self, day: int, age: int) -> BearingAssessment:
        """No usable vibration reading today: project, never assume healthy."""
        cfg = self.config
        gap = None if self._last_vib_day is None else day - self._last_vib_day
        common: dict[str, Any] = {
            "features": {},
            "supplied": (),
            "damage_obs": None,
            "days_since_reading": gap,
            "n_readings": self._n_vib,
            "detection_limit": self.detection_limit,
            "cross_check": None,
        }
        last = self._last_bearing
        if last is None or last[1].status == "insufficient_history" or gap is None:
            return BearingAssessment(
                status="insufficient_history" if gap is None or gap <= cfg.unavailable_after_days
                else "unavailable",
                damage=None, damage_sd=None, growth_per_day=None, growth_sd=None,
                growth_source=None, bdi=None, bdi_sd=None, onset_day=None, **common,
            )  # fmt: skip
        prev = last[1]
        status: BearingStatus = "projected" if gap <= cfg.unavailable_after_days else "unavailable"
        fs = self.prior.failure_severity
        if prev.status == "not_detected" or prev.damage is None:
            # Below detection at the last reading; a defect may have started since.
            p_start = 1.0 - math.exp(-gap / self.prior.onset_mean_days)
            dmg, sd = 0.0, self.detection_limit / 2 + p_start * self.prior.initial_severity
            growth, growth_sd, source = None, None, None
            onset = None
        else:
            growth = prev.growth_per_day or self.prior.growth_mean
            growth_sd = prev.growth_sd if prev.growth_sd is not None else self.prior.growth_std
            dmg = prev.damage * math.exp(growth * gap)
            rel = math.hypot((prev.damage_sd or 0.0) / max(prev.damage, 1e-9), growth_sd * gap)
            sd = dmg * rel
            source = prev.growth_source
            onset = prev.onset_day
        shown = status == "projected"
        return BearingAssessment(
            status=status,
            damage=dmg,
            damage_sd=sd,
            growth_per_day=growth,
            growth_sd=growth_sd,
            growth_source=source,
            bdi=float(np.clip(100.0 * dmg / fs, 0.0, 100.0)) if shown else None,
            bdi_sd=100.0 * sd / fs if shown else None,
            onset_day=onset,
            **common,
        )

    # -- health and belief
    def _health(self, h: HydraulicAssessment, b: BearingAssessment) -> HealthSummary:
        cfg = self.config
        fs = self.prior.failure_severity
        idx: dict[str, tuple[float, float]] = {}
        notes: list[str] = []
        if h.swi is not None and h.swi_sd is not None:
            idx["pump_stages"] = (h.swi, h.swi_sd)
        if b.bdi is not None and b.bdi_sd is not None:
            idx["motor_bearings"] = (b.bdi, b.bdi_sd)
            if b.status == "projected":
                notes.append(f"bearing projected from a reading {b.days_since_reading} days old")
        elif b.status == "unavailable" and b.damage is not None and b.damage_sd is not None:
            # Silent for too long to display, but the last evidence still counts.
            idx["motor_bearings"] = (
                float(np.clip(100.0 * b.damage / fs, 0.0, 100.0)),
                100.0 * b.damage_sd / fs,
            )
            notes.append(
                f"no vibration data for {b.days_since_reading} days: bearing term is a projection"
            )
        if not idx:
            return HealthSummary(
                None, None, None, "unknown", None, False,
                "insufficient history for a health index",
            )  # fmt: skip
        top = max(idx, key=lambda k: idx[k][0])
        worst = idx[top][0]
        complete = len(idx) == 2
        # With one index unknown, name a limiting assembly only if the known one is
        # already degraded; otherwise the unknown one could be the worse.
        limiting: str | None = top if complete or worst > 0 else None
        phi = 100.0 - worst
        hi = 100.0 - max(max(v - 2 * s, 0.0) for v, s in idx.values())
        lo = 100.0 - min(max(v + 2 * s for v, s in idx.values()), 100.0)
        status: HealthStatus = (
            "alert" if phi < cfg.alert_below else "watch" if phi < cfg.watch_below else "normal"
        )
        if not complete:
            missing = "bearing" if "motor_bearings" not in idx else "hydraulic"
            notes.append(
                f"{missing} condition unknown (insufficient history): PHI is an upper bound"
            )
            lo = 0.0
            if status == "normal":  # an unknown assembly must not read as healthy
                status = "unknown"
        return HealthSummary(
            phi, max(lo, 0.0), min(hi, 100.0), status, limiting,  # type: ignore[arg-type]
            complete, "; ".join(notes) or None,
        )  # fmt: skip

    def _belief(
        self, h: HydraulicAssessment, b: BearingAssessment, age: int
    ) -> DegradationBelief | None:
        """Hand the advisor means and uncertainties; ``None`` = insufficient history."""
        if (
            h.trend_deficit is None
            or h.trend_deficit_sd is None
            or h.wear_rate_per_day is None
            or h.wear_rate_sd is None
        ):
            return None
        if b.damage is not None and b.growth_per_day is not None:  # detected (or projected)
            bear, bear_sd = b.damage, b.damage_sd or 0.0
            growth = b.growth_per_day
            growth_sd = b.growth_sd if b.growth_sd is not None else self.prior.growth_std
            window = 0.0
        else:
            # Nothing detected: below the detection limit at the last reading, and a
            # defect may have started unseen since then (or since installation if the
            # channel has not yet given enough readings).
            bear, bear_sd = 0.0, self.detection_limit / 2
            growth, growth_sd = self.prior.growth_mean, self.prior.growth_std
            if b.n_readings < self.config.bearing_min_readings:
                window = float(max(age, 0))
            else:
                window = float(b.days_since_reading or 0)
        return DegradationBelief(
            wear=h.trend_deficit,
            wear_sd=h.trend_deficit_sd,
            wear_rate_per_day=h.wear_rate_per_day,
            wear_rate_sd=h.wear_rate_sd,
            bearing=bear,
            bearing_sd=bear_sd,
            bearing_growth_per_day=growth,
            bearing_growth_sd=growth_sd,
            bearing_onset_window_days=window,
        )

    def _sensors(
        self, m: Measurement, chk: SensorCheckResult, h: HydraulicAssessment
    ) -> dict[str, SensorAssessment]:
        out: dict[str, SensorAssessment] = {}
        rows: dict[Sensor, tuple[float | None, ...]] = {
            "flow": (m.flow_bpd, None, None, None, None),
            "intake": (
                m.intake_bar, chk.intake_model_bar, chk.residual_intake_bar, chk.z_intake,
                chk.ewma_intake,
            ),
            "discharge": (
                m.discharge_bar, chk.discharge_model_bar, chk.residual_discharge_bar,
                chk.z_discharge, chk.ewma_discharge,
            ),
        }  # fmt: skip
        for s in SENSORS:
            measured, model, resid, z, ewma = rows[s]
            out[s] = SensorAssessment(
                status="suspect" if s in chk.flagged else "credible",
                use=h.readings[s],
                measured=measured,
                model=model,
                residual=resid,
                z=z,
                ewma=ewma,
                threshold=chk.threshold,
                flag_day=self.check.flag_day.get(s),
                match_scores=self.check.flag_scores.get(s, {}),
            )
        return out

    # -- daily step
    def step(self, m: Measurement) -> PhdeAssessment:
        """Assess one day of readings from a running pump."""
        cfg = self.config
        age = m.day - self.install_day
        chk = self.check.update(m)
        findings: list[dict[str, Any]] = []
        if chk.newly_flagged is not None and cfg.validate_sensors:
            s = chk.newly_flagged
            start = max(self._last_clear[s], m.day - cfg.trend_window_days, self.install_day)
            self._suspect[s].append([float(start), math.inf])
            findings.append({"kind": "sensor_check", "sensor": s, "suspect_since": start})
        h = self._hydraulic(m, chk)
        b = self._bearing(m, age)
        health = self._health(h, b)
        belief = self._belief(h, b, age)
        if (
            h.status == "ok"
            and self._next_threshold < len(cfg.inspection_thresholds)
            and h.sustained_days >= cfg.inspection_persistence_days
        ):
            findings.append(
                {
                    "kind": "hydraulic_inspection",
                    "threshold": cfg.inspection_thresholds[self._next_threshold],
                    "sustained_days": h.sustained_days,
                }
            )
            self._next_threshold += 1
            self._sustained = 0
        return PhdeAssessment(
            day=m.day,
            age_days=age,
            hydraulic=h,
            bearing=b,
            sensors=self._sensors(m, chk, h),
            health=health,
            findings=tuple(findings),
            belief=belief,
            check=chk,
        )
