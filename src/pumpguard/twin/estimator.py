"""Kalman benchmark estimator and the shared sensor check for the ESP twin.

:mod:`pumpguard.twin.phde` is the primary condition-assessment engine; the filters
here are kept as a selectable benchmark (``--estimator kalman``).

* **Stage wear** (linear Kalman filter). Each day the measured head
  ``(p_discharge - p_intake) / (rho g)`` is compared with the new pump's head at the
  measured flow: ``w_obs = 1 - H_measured / H_new(Q)``. The state is ``[w, dw/dt]``
  with a constant-rate model.
* **Bearing damage** (extended Kalman filter). The state is ``[b, lambda]`` with
  ``b_next = b * exp(lambda)`` (exponential growth); the measurement is the envelope
  BPFO ratio, related to ``b`` through the calibration curve of the signal generator.
* **Sensor drift** (analytic redundancy, :class:`SensorCheck`, shared with PHDE). The
  well's inflow model ties the intake pressure to the flow, and the tubing model ties
  the discharge pressure to the flow.
  Their standardised residuals are smoothed with an EWMA. When one leaves its limit,
  the twin blames the sensor whose *fault direction* best matches the pair of EWMAs:
  a gauge bias moves only its own residual, a flowmeter bias moves both in a fixed
  ratio. A flagged gauge is replaced by its model value in the wear filter until
  someone recalibrates it.

All of it is plain NumPy so every equation can be read and tested.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

import numpy as np

from .._validation import FloatArray
from ..units import bpd_to_m3s, pa_to_bar
from .plant import (
    SENSORS,
    EspSite,
    FleetPrior,
    Measurement,
    Sensor,
    SensorNoise,
    VibrationCalibration,
)

__all__ = [
    "BearingFilter",
    "DriftMonitor",
    "KalmanFilter",
    "SensorCheck",
    "SensorCheckResult",
    "TwinEstimate",
    "TwinEstimator",
    "WearFilter",
]


# ------------------------------------------------------------- generic KF


class KalmanFilter:
    """Minimal (extended) Kalman filter with a scalar measurement and Joseph update."""

    def __init__(self, x0: FloatArray, p0: FloatArray) -> None:
        self.x = np.asarray(x0, dtype=np.float64).copy()
        self.P = np.asarray(p0, dtype=np.float64).copy()
        n = self.x.size
        if self.x.ndim != 1 or self.P.shape != (n, n):
            raise ValueError("x0 must be 1-D and p0 square with matching size")

    def predict(
        self, F: FloatArray, Q: FloatArray, f: Callable[[FloatArray], FloatArray] | None = None
    ) -> None:
        """``x <- f(x)`` (or ``F x``), ``P <- F P F' + Q``. ``F`` is the Jacobian of ``f``."""
        self.x = f(self.x) if f is not None else F @ self.x
        self.P = F @ self.P @ F.T + Q
        self.P = 0.5 * (self.P + self.P.T)

    def update(
        self, z: float, H: FloatArray, R: float, hx: float | None = None
    ) -> tuple[float, float]:
        """Scalar update. ``hx`` is the predicted measurement (EKF); default ``H x``.

        Returns the innovation and its variance.
        """
        H = np.asarray(H, dtype=np.float64).reshape(1, -1)
        pred = float((H @ self.x)[0]) if hx is None else hx
        y = z - pred
        S = float((H @ self.P @ H.T)[0, 0]) + R
        K = (self.P @ H.T / S).reshape(-1)
        self.x = self.x + K * y
        I_KH = np.eye(self.x.size) - np.outer(K, H)
        self.P = I_KH @ self.P @ I_KH.T + R * np.outer(K, K)
        return y, S


# --------------------------------------------------------------- filters


class WearFilter:
    """Kalman filter on ``[wear, wear_rate_per_day]``."""

    def __init__(self, prior: FleetPrior, initial_sd: float = 0.003) -> None:
        self.kf = KalmanFilter(
            np.array([0.0, prior.wear_rate_mean]),
            np.diag([initial_sd**2, prior.wear_rate_std**2]),
        )
        self.F = np.array([[1.0, 1.0], [0.0, 1.0]])
        self.Q = np.diag([prior.wear_noise_per_day**2, 1e-12])

    def predict(self) -> None:
        self.kf.predict(self.F, self.Q)

    def update(self, w_obs: float, var: float) -> None:
        self.kf.update(w_obs, np.array([1.0, 0.0]), var)
        self.kf.x[0] = max(self.kf.x[0], 0.0)

    @property
    def mean(self) -> float:
        return float(self.kf.x[0])

    @property
    def sd(self) -> float:
        return math.sqrt(max(float(self.kf.P[0, 0]), 0.0))

    @property
    def rate(self) -> float:
        return float(self.kf.x[1])

    @property
    def rate_sd(self) -> float:
        return math.sqrt(max(float(self.kf.P[1, 1]), 0.0))


class BearingFilter:
    """Extended Kalman filter on ``[b, lambda]`` with ``b_next = b exp(lambda)``."""

    LAMBDA_BOUNDS = (1e-4, 0.2)

    def __init__(
        self, prior: FleetPrior, calibration: VibrationCalibration, onset_sd: float = 0.01
    ) -> None:
        self.cal = calibration
        self.kf = KalmanFilter(
            np.array([0.0, prior.growth_mean]), np.diag([1e-6, prior.growth_std**2])
        )
        self.Q = np.diag([onset_sd**2, 1e-8])

    def predict(self) -> None:
        b, lam = self.kf.x
        g = math.exp(lam)
        F = np.array([[g, b * g], [0.0, 1.0]])
        self.kf.predict(F, self.Q, f=lambda x: np.array([x[0] * math.exp(x[1]), x[1]]))

    def update(self, vibration: float) -> None:
        b = max(float(self.kf.x[0]), 0.0)
        R = self.cal.std_at(b) ** 2
        hx = float(self.cal.mean_at(b))
        self.kf.update(vibration, np.array([self.cal.slope_at(b), 0.0]), R, hx=hx)
        self.kf.x[0] = max(self.kf.x[0], 0.0)
        self.kf.x[1] = float(np.clip(self.kf.x[1], *self.LAMBDA_BOUNDS))

    @property
    def mean(self) -> float:
        return float(self.kf.x[0])

    @property
    def sd(self) -> float:
        return math.sqrt(max(float(self.kf.P[0, 0]), 0.0))

    @property
    def growth(self) -> float:
        return float(self.kf.x[1])

    @property
    def growth_sd(self) -> float:
        return math.sqrt(max(float(self.kf.P[1, 1]), 0.0))


# ------------------------------------------------------------ drift checks


class DriftMonitor:
    """EWMA of a standardised residual with a latched alarm.

    The EWMA of unit-variance white noise has standard deviation
    ``sqrt(lam / (2 - lam))``; the alarm fires when ``|ewma|`` exceeds ``limit`` times
    that for ``persistence`` consecutive days.
    """

    def __init__(self, lam: float = 0.1, limit: float = 4.0, persistence: int = 3) -> None:
        if not 0 < lam <= 1:
            raise ValueError("lam must be in (0, 1]")
        self.lam, self.limit, self.persistence = lam, limit, persistence
        self.reset()

    @property
    def threshold(self) -> float:
        return self.limit * math.sqrt(self.lam / (2.0 - self.lam))

    def reset(self) -> None:
        self.ewma = 0.0
        self.count = 0
        self.alarm = False

    def update(self, z: float) -> bool:
        self.ewma = (1 - self.lam) * self.ewma + self.lam * z
        self.count = self.count + 1 if abs(self.ewma) > self.threshold else 0
        if self.count >= self.persistence:
            self.alarm = True
        return self.alarm


@dataclass(frozen=True)
class SensorCheckResult:
    """One day of the gauge-versus-well-model check (JSON-friendly)."""

    intake_model_bar: float
    discharge_model_bar: float
    residual_intake_bar: float
    residual_discharge_bar: float
    z_intake: float
    z_discharge: float
    ewma_intake: float
    ewma_discharge: float
    threshold: float
    flagged: tuple[Sensor, ...]
    newly_flagged: Sensor | None
    match_scores: dict[str, float]

    @property
    def in_band(self) -> bool:
        """Both smoothed residuals are inside the alarm band today."""
        return (
            abs(self.ewma_intake) <= self.threshold and abs(self.ewma_discharge) <= self.threshold
        )


class SensorCheck:
    """Analytic redundancy: the well itself ties the three hydraulic readings together.

    The inflow model gives the intake pressure that the measured rate implies
    (``p_r - Q/PI``) and the tubing model the discharge pressure (``p_wh + rho g L +
    k Q^2``). Each standardised residual is smoothed with an EWMA
    (:class:`DriftMonitor`). On an alarm, the sensor whose *fault direction* best
    matches the pair of EWMAs is flagged: a gauge bias moves only its own residual, a
    flowmeter bias moves both in a ratio set by the model slopes. A flag stays until
    :meth:`cleared` is called (recalibration, or new downhole gauges with a new pump).
    """

    def __init__(self, site: EspSite, noise: SensorNoise | None = None) -> None:
        self.site = site
        self.noise = noise or SensorNoise()
        self.monitors: dict[str, DriftMonitor] = {
            "intake": DriftMonitor(),
            "discharge": DriftMonitor(),
        }
        self.flagged: set[Sensor] = set()
        self.flag_day: dict[Sensor, int] = {}
        self.flag_scores: dict[Sensor, dict[str, float]] = {}

    # -- models
    def intake_model_bar(self, flow_bpd: float) -> float:
        return pa_to_bar(self.site.well.intake_pressure_pa(bpd_to_m3s(max(flow_bpd, 0.0))))

    def discharge_model_bar(self, flow_bpd: float) -> float:
        return pa_to_bar(self.site.well.discharge_pressure_pa(bpd_to_m3s(max(flow_bpd, 0.0))))

    def residual_sd(self, model: Callable[[float], float], flow: float) -> float:
        h = max(1e-3 * flow, 0.1)
        slope = (model(flow + h) - model(flow - h)) / (2 * h)
        return math.hypot(self.noise.pressure_bar, slope * self.noise.flow_rel * flow)

    # -- lifecycle
    def cleared(self, sensor: Sensor) -> None:
        self.flagged.discard(sensor)
        self.flag_day.pop(sensor, None)
        self.flag_scores.pop(sensor, None)
        if sensor in self.monitors:
            self.monitors[sensor].reset()
        else:  # flowmeter fixed: both residual checks restart
            for m in self.monitors.values():
                m.reset()

    # -- daily check
    def update(self, m: Measurement) -> SensorCheckResult:
        p_in = self.intake_model_bar(m.flow_bpd)
        p_out = self.discharge_model_bar(m.flow_bpd)
        r_in = m.intake_bar - p_in
        r_out = m.discharge_bar - p_out
        z_in = r_in / self.residual_sd(self.intake_model_bar, m.flow_bpd)
        z_out = r_out / self.residual_sd(self.discharge_model_bar, m.flow_bpd)
        a_in = self.monitors["intake"].update(z_in)
        a_out = self.monitors["discharge"].update(z_out)
        before = set(self.flagged)
        scores = self._isolate(m.day, m.flow_bpd, a_in or a_out)
        new = next(iter(self.flagged - before), None)
        return SensorCheckResult(
            intake_model_bar=p_in,
            discharge_model_bar=p_out,
            residual_intake_bar=r_in,
            residual_discharge_bar=r_out,
            z_intake=z_in,
            z_discharge=z_out,
            ewma_intake=self.monitors["intake"].ewma,
            ewma_discharge=self.monitors["discharge"].ewma,
            threshold=self.monitors["intake"].threshold,
            flagged=tuple(s for s in SENSORS if s in self.flagged),
            newly_flagged=new,
            match_scores=scores,
        )

    def fault_directions(self, flow_bpd: float) -> dict[Sensor, FloatArray]:
        """Unit vectors in (z_intake, z_discharge) space that each sensor's bias moves.

        A gauge bias moves only its own residual. A flowmeter bias moves both, in the
        proportion set by the slopes of the inflow and tubing models.
        """
        dq = self.noise.flow_rel * max(flow_bpd, 1.0)
        h = max(1e-3 * flow_bpd, 0.1)
        s_in = (self.intake_model_bar(flow_bpd + h) - self.intake_model_bar(flow_bpd - h)) / (2 * h)
        s_out = (
            self.discharge_model_bar(flow_bpd + h) - self.discharge_model_bar(flow_bpd - h)
        ) / (2 * h)
        # A positive flow bias lowers the modelled intake (residual up) and raises the
        # modelled discharge (residual down).
        v = np.array(
            [
                -s_in * dq / self.residual_sd(self.intake_model_bar, flow_bpd),
                -s_out * dq / self.residual_sd(self.discharge_model_bar, flow_bpd),
            ]
        )
        return {
            "intake": np.array([1.0, 0.0]),
            "discharge": np.array([0.0, 1.0]),
            "flow": v / float(np.linalg.norm(v)),
        }

    def _isolate(self, day: int, flow_bpd: float, alarm: bool) -> dict[str, float]:
        """On an alarm, blame the sensor whose fault direction best matches the EWMAs.

        Returns the match scores (|cosine| between the EWMA pair and each fault
        direction) on the day a sensor is flagged, otherwise an empty dict.
        """
        if self.flagged or not alarm:
            return {}
        e = np.array([self.monitors["intake"].ewma, self.monitors["discharge"].ewma])
        norm = float(np.linalg.norm(e)) or 1.0
        scores: dict[str, float] = {
            s: abs(float(e @ d)) / norm for s, d in self.fault_directions(flow_bpd).items()
        }
        suspect = cast(Sensor, max(scores, key=lambda k: scores[k]))
        self.flagged.add(suspect)
        self.flag_day[suspect] = day
        self.flag_scores[suspect] = scores
        return dict(scores)

    def drift_estimate(self, sensor: Sensor, flow_bpd: float) -> float:
        """Approximate bias of a flagged gauge in bar (EWMA times residual sigma)."""
        if sensor == "intake":
            return self.monitors["intake"].ewma * self.residual_sd(self.intake_model_bar, flow_bpd)
        if sensor == "discharge":
            return self.monitors["discharge"].ewma * self.residual_sd(
                self.discharge_model_bar, flow_bpd
            )
        return float("nan")


# ------------------------------------------------------------------ twin


@dataclass(frozen=True)
class TwinEstimate:
    """What the twin believes on one day (JSON-friendly)."""

    day: int
    wear: float
    wear_sd: float
    wear_rate_per_day: float
    wear_rate_sd: float
    bearing: float
    bearing_sd: float
    bearing_growth_per_day: float
    bearing_growth_sd: float
    residual_intake_bar: float
    residual_discharge_bar: float
    ewma_intake: float
    ewma_discharge: float
    flagged: tuple[Sensor, ...]
    hydraulic_health: float
    bearing_health: float

    @property
    def health(self) -> float:
        return min(self.hydraulic_health, self.bearing_health)


class TwinEstimator:
    """Kalman benchmark: wear filter, bearing filter and the shared sensor check.

    Kept as the benchmark for :mod:`pumpguard.twin.phde` (the primary engine). A
    flagged gauge is replaced by its well-model value in the wear observation; a
    flagged flowmeter skips the wear update; a missing vibration reading skips the
    bearing update (the filter then only predicts, so its uncertainty grows).
    """

    def __init__(
        self,
        site: EspSite,
        prior: FleetPrior,
        calibration: VibrationCalibration,
        noise: SensorNoise | None = None,
        trip_wear: float = 0.42,
    ) -> None:
        self.site, self.prior, self.cal = site, prior, calibration
        self.noise = noise or SensorNoise()
        self.trip_wear = trip_wear
        self.check = SensorCheck(site, self.noise)
        self.new_pump()

    # -- shared sensor check (kept as attributes for backward compatibility)
    @property
    def monitors(self) -> dict[str, DriftMonitor]:
        return self.check.monitors

    @property
    def flagged(self) -> set[Sensor]:
        return self.check.flagged

    @property
    def flag_day(self) -> dict[Sensor, int]:
        return self.check.flag_day

    # -- lifecycle
    def new_pump(self) -> None:
        self.wear = WearFilter(self.prior)
        self.bearing = BearingFilter(self.prior, self.cal)
        for sensor in ("intake", "discharge"):
            self.sensor_cleared(sensor)

    def sensor_cleared(self, sensor: Sensor) -> None:
        self.check.cleared(sensor)

    # -- models
    def intake_model_bar(self, flow_bpd: float) -> float:
        return self.check.intake_model_bar(flow_bpd)

    def discharge_model_bar(self, flow_bpd: float) -> float:
        return self.check.discharge_model_bar(flow_bpd)

    def _wear_obs(self, flow: float, intake: float, discharge: float) -> float:
        if "intake" in self.flagged:
            intake = self.intake_model_bar(flow)
        if "discharge" in self.flagged:
            discharge = self.discharge_model_bar(flow)
        head = self.site.head_from_pressures_m(intake, discharge)
        return 1.0 - head / self.site.new_head_m(bpd_to_m3s(flow))

    def _wear_obs_var(self, m: Measurement) -> float:
        """First-order error propagation of the sensor noise into ``w_obs``."""
        x0 = (m.flow_bpd, m.intake_bar, m.discharge_bar)
        sig = (self.noise.flow_rel * m.flow_bpd, self.noise.pressure_bar, self.noise.pressure_bar)
        var = 0.0
        for i, s in enumerate(sig):
            h = 1e-3 * max(abs(x0[i]), 1.0)
            xp, xm = list(x0), list(x0)
            xp[i] += h
            xm[i] -= h
            d = (self._wear_obs(*xp) - self._wear_obs(*xm)) / (2 * h)
            var += (d * s) ** 2
        return var

    # -- daily step
    def step(self, m: Measurement) -> TwinEstimate:
        self.wear.predict()
        self.bearing.predict()
        chk = self.check.update(m)

        if "flow" not in self.flagged:
            self.wear.update(
                self._wear_obs(m.flow_bpd, m.intake_bar, m.discharge_bar), self._wear_obs_var(m)
            )
        if m.vibration is not None:
            self.bearing.update(m.vibration)

        return TwinEstimate(
            day=m.day,
            wear=self.wear.mean,
            wear_sd=self.wear.sd,
            wear_rate_per_day=self.wear.rate,
            wear_rate_sd=self.wear.rate_sd,
            bearing=self.bearing.mean,
            bearing_sd=self.bearing.sd,
            bearing_growth_per_day=self.bearing.growth,
            bearing_growth_sd=self.bearing.growth_sd,
            residual_intake_bar=chk.residual_intake_bar,
            residual_discharge_bar=chk.residual_discharge_bar,
            ewma_intake=chk.ewma_intake,
            ewma_discharge=chk.ewma_discharge,
            flagged=chk.flagged,
            hydraulic_health=float(np.clip(1.0 - self.wear.mean / self.trip_wear, 0.0, 1.0)),
            bearing_health=float(
                np.clip(1.0 - self.bearing.mean / self.prior.failure_severity, 0.0, 1.0)
            ),
        )

    def fault_directions(self, flow_bpd: float) -> dict[Sensor, FloatArray]:
        return self.check.fault_directions(flow_bpd)

    def drift_estimate(self, sensor: Sensor, flow_bpd: float) -> float:
        return self.check.drift_estimate(sensor, flow_bpd)
