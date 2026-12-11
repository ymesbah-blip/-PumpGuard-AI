"""Synthetic ESP well: degradation truth model, production table and noisy sensors.

The "plant" is what a real well would be: a hidden true state (stage wear and bearing
damage) that the twin cannot see, and daily sensor readings that it can. Everything
is **synthetic** and seeded; no number here is calibrated to a real ESP.

Truth model, per day of pump age ``a``:

* **Stage wear** ``w`` (fraction of head lost per stage, abrasion by sand) grows
  linearly with a pump-specific rate plus small non-negative noise. Every stage's
  catalog head is multiplied by ``1 - w``; the operating point is re-solved on the
  well's system curve, so wear shows up as less flow and changed pressures.
* **Bearing damage** ``b`` (the generator's ``bearing_outer`` severity) is zero until
  a random onset day, then starts at ``b0`` and grows exponentially, a common
  simplification of spall growth. The ESP fails when ``b >= 1``.
* The drive trips on **underload** when the flow falls below a fraction of the new
  pump's flow; that also ends the run life.

Sensors: a surface flowmeter, downhole intake and discharge pressure gauges, and a
downhole vibration channel reported as the envelope BPFO peak ratio (in ``signal``
mode also RMS, kurtosis and the envelope BPFI ratio). Any hydraulic sensor can be
given a slow linear drift, and the vibration channel can have outages, during which
it reports ``None`` (never a made-up healthy value).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Literal

import numpy as np

from .._validation import FloatArray, require_positive
from ..features import extract_all_features
from ..hydraulics import OperatingPointError, PumpCurve, WellSystem, solve_operating_point
from ..regime import illustrative_esp, illustrative_well
from ..signals import SignalConfig, simulate
from ..units import BAR_PA as BAR
from ..units import m3s_to_bpd

__all__ = [
    "SENSORS",
    "VIBRATION_FEATURES",
    "EspPlant",
    "EspSite",
    "FleetPrior",
    "Measurement",
    "ProductionTable",
    "PumpLife",
    "SensorDrift",
    "SensorNoise",
    "FeatureCalibrations",
    "VibrationCalibration",
    "feature_calibrations",
    "production_table",
    "vibration_calibration",
]

Sensor = Literal["flow", "intake", "discharge"]
SENSORS: tuple[Sensor, ...] = ("flow", "intake", "discharge")
VibrationMode = Literal["surrogate", "signal"]

VIBRATION_FEATURE = "env_bpfo_ratio"
#: Features the downhole vibration channel can supply (all of them only in signal mode).
VIBRATION_FEATURES: tuple[str, ...] = ("env_bpfo_ratio", "rms", "kurtosis", "env_bpfi_ratio")


# ------------------------------------------------------------------ site


@dataclass(frozen=True)
class EspSite:
    """The well and the ESP installed in it (illustrative presets by default)."""

    pump: PumpCurve = field(default_factory=illustrative_esp)
    well: WellSystem = field(default_factory=illustrative_well)
    speed_rpm: float = 3500.0
    n_vanes: int = 7
    underload_fraction: float = 0.4

    def __post_init__(self) -> None:
        require_positive("speed_rpm", self.speed_rpm)
        if int(self.n_vanes) != self.n_vanes or self.n_vanes < 1:
            raise ValueError("n_vanes must be a positive integer")
        if not 0 < self.underload_fraction < 1:
            raise ValueError("underload_fraction must be in (0, 1)")

    def worn_pump(self, wear: float) -> PumpCurve:
        """The pump curve with every stage's head multiplied by ``1 - wear``."""
        if not 0 <= wear < 1:
            raise ValueError("wear must be in [0, 1)")
        heads = tuple(h * (1.0 - wear) for h in self.pump.head_m_per_stage)
        return replace(self.pump, head_m_per_stage=heads)

    def new_head_m(self, flow_m3_s: float) -> float:
        """Head of the *unworn* pump at ``flow_m3_s`` and the site speed."""
        return self.pump.head_m(flow_m3_s, self.speed_rpm)

    def head_from_pressures_m(self, intake_bar: float, discharge_bar: float) -> float:
        rho_g = self.well.density_kg_m3 * self.well.g
        return (discharge_bar - intake_bar) * 1e5 / rho_g

    def catalog_flow_range_bpd(self) -> tuple[float, float]:
        """Flow range over which the pump curve is defined, at the site speed (affinity)."""
        k = self.speed_rpm / self.pump.reference_speed_rpm
        q = self.pump.flow_m3_s
        return m3s_to_bpd(q[0] * k), m3s_to_bpd(q[-1] * k)

    def recommended_flow_range_bpd(self) -> tuple[float, float] | None:
        """Manufacturer's recommended operating range at the site speed, if known."""
        if self.pump.operating_range_m3_s is None:
            return None
        k = self.speed_rpm / self.pump.reference_speed_rpm
        lo, hi = self.pump.operating_range_m3_s
        return m3s_to_bpd(lo * k), m3s_to_bpd(hi * k)


@dataclass(frozen=True)
class ProductionTable:
    """Operating point as a function of stage wear, solved once on a grid."""

    wear: FloatArray
    flow_bpd: FloatArray
    intake_bar: FloatArray
    discharge_bar: FloatArray
    underload_bpd: float

    @classmethod
    def build(cls, site: EspSite, n: int = 241) -> ProductionTable:
        wear = np.linspace(0.0, 0.6, n)
        flow, p_in, p_out = (np.zeros(n) for _ in range(3))
        for i, w in enumerate(wear):
            try:
                res = solve_operating_point(site.worn_pump(float(w)), site.well, site.speed_rpm)
            except OperatingPointError:
                # No lift: the well column stands still. Flow 0, static pressures.
                p_in[i] = site.well.intake_pressure_pa(0.0)
                p_out[i] = site.well.discharge_pressure_pa(0.0)
                continue
            flow[i] = m3s_to_bpd(res.operating_point.flow_m3_s)
            p_in[i] = res.intake_pressure_pa
            p_out[i] = res.discharge_pressure_pa
        if flow[0] <= 0:
            raise ValueError("the new pump cannot lift this well at the site speed")
        return cls(
            wear=wear,
            flow_bpd=flow,
            intake_bar=p_in / BAR,
            discharge_bar=p_out / BAR,
            underload_bpd=site.underload_fraction * float(flow[0]),
        )

    @property
    def new_flow_bpd(self) -> float:
        return float(self.flow_bpd[0])

    def flow_at(self, wear: FloatArray | float) -> FloatArray:
        return np.asarray(np.interp(wear, self.wear, self.flow_bpd, right=0.0), dtype=np.float64)

    def intake_at(self, wear: float) -> float:
        return float(np.interp(wear, self.wear, self.intake_bar))

    def discharge_at(self, wear: float) -> float:
        return float(np.interp(wear, self.wear, self.discharge_bar))

    @property
    def trip_wear(self) -> float:
        """Smallest tabulated wear at which the flow drops below the underload limit."""
        below = np.nonzero(self.flow_bpd < self.underload_bpd)[0]
        return float(self.wear[below[0]]) if below.size else float(self.wear[-1])


# ------------------------------------------------------- vibration channel


@dataclass(frozen=True)
class VibrationCalibration:
    """Mean and spread of the envelope BPFO ratio versus bearing severity.

    Built by running the package's own signal generator and feature extractor, so the
    fast surrogate used in long simulations stays tied to the real signal path.
    """

    severity: FloatArray
    mean: FloatArray
    std: FloatArray

    @classmethod
    def build(
        cls,
        speed_rpm: float,
        n_vanes: int,
        severities: tuple[float, ...] = tuple(np.round(np.linspace(0, 1.2, 13), 3)),
        n_seeds: int = 8,
        duration_s: float = 1.0,
    ) -> VibrationCalibration:
        means, stds = [], []
        for s in severities:
            values = [
                _vibration_from_signal(float(s), speed_rpm, n_vanes, seed, duration_s)
                for seed in range(n_seeds)
            ]
            means.append(float(np.mean(values)))
            stds.append(float(np.std(values, ddof=1)))
        mean = np.maximum.accumulate(np.asarray(means))  # enforce monotone response
        return cls(
            severity=np.asarray(severities, dtype=np.float64),
            mean=mean,
            std=np.maximum(np.asarray(stds), 0.05),
        )

    def mean_at(self, b: FloatArray | float) -> FloatArray:
        return np.asarray(np.interp(b, self.severity, self.mean), dtype=np.float64)

    def std_at(self, b: float) -> float:
        return float(np.interp(b, self.severity, self.std))

    def slope_at(self, b: float, db: float = 0.02) -> float:
        lo, hi = max(b - db, 0.0), b + db
        return float((self.mean_at(hi) - self.mean_at(lo)) / (hi - lo))


def _vibration_from_signal(
    severity: float, speed_rpm: float, n_vanes: int, seed: int, duration_s: float = 1.0
) -> float:
    sig = simulate(
        SignalConfig(
            condition="bearing_outer",
            rpm=speed_rpm,
            n_vanes=n_vanes,
            severity=severity,
            seed=seed,
            duration=duration_s,
        )
    )
    feats = extract_all_features(
        sig.x, sig.fs, rpm=speed_rpm, n_vanes=n_vanes, bearing=sig.config.bearing
    )
    return float(feats[VIBRATION_FEATURE])


@lru_cache(maxsize=8)
def vibration_calibration(speed_rpm: float, n_vanes: int) -> VibrationCalibration:
    """Cached :meth:`VibrationCalibration.build` for a site."""
    return VibrationCalibration.build(speed_rpm, n_vanes)


def _vibration_features_from_signal(
    severity: float, speed_rpm: float, n_vanes: int, seed: int, duration_s: float = 1.0
) -> dict[str, float]:
    sig = simulate(
        SignalConfig(
            condition="bearing_outer",
            rpm=speed_rpm,
            n_vanes=n_vanes,
            severity=severity,
            seed=seed,
            duration=duration_s,
        )
    )
    feats = extract_all_features(
        sig.x, sig.fs, rpm=speed_rpm, n_vanes=n_vanes, bearing=sig.config.bearing
    )
    return {k: float(feats[k]) for k in VIBRATION_FEATURES}


@dataclass(frozen=True)
class FeatureCalibrations:
    """Calibration of every vibration feature against outer-race damage.

    ``responsive`` lists the features whose healthy-to-failed change exceeds three
    healthy standard deviations and that rise monotonically with damage: only those
    are inverted into a damage estimate. The others (the BPFI ratio for an outer-race
    defect) are still compared with their healthy reference as a cross-check.
    """

    tables: dict[str, VibrationCalibration]
    responsive: tuple[str, ...]

    @classmethod
    def build(
        cls,
        speed_rpm: float,
        n_vanes: int,
        severities: tuple[float, ...] = tuple(np.round(np.linspace(0, 1.2, 13), 3)),
        n_seeds: int = 8,
    ) -> FeatureCalibrations:
        values: dict[str, list[list[float]]] = {k: [] for k in VIBRATION_FEATURES}
        for s in severities:
            rows = [
                _vibration_features_from_signal(float(s), speed_rpm, n_vanes, seed)
                for seed in range(n_seeds)
            ]
            for k in VIBRATION_FEATURES:
                values[k].append([r[k] for r in rows])
        sev = np.asarray(severities, dtype=np.float64)
        tables: dict[str, VibrationCalibration] = {}
        responsive: list[str] = []
        for k, rows_k in values.items():
            raw = np.array([np.mean(v) for v in rows_k])
            std = np.array([np.std(v, ddof=1) for v in rows_k])
            # same floor as VibrationCalibration for the BPFO ratio; 1 % of the healthy
            # level for the others, so no feature is ever trusted as noise-free
            std = np.maximum(std, 0.05 if k == VIBRATION_FEATURE else 0.01 * abs(raw[0]))
            mono = np.maximum.accumulate(raw)
            i1 = int(np.argmin(np.abs(sev - 1.0)))
            rises = bool(np.all(np.diff(raw[: i1 + 1]) > -2 * std[:i1]))
            if (mono[i1] - mono[0]) / std[0] >= 3.0 and rises:
                responsive.append(k)
                mean = mono
            else:
                mean = raw
            tables[k] = VibrationCalibration(severity=sev, mean=mean, std=std)
        return cls(tables=tables, responsive=tuple(responsive))


@lru_cache(maxsize=4)
def feature_calibrations(speed_rpm: float, n_vanes: int) -> FeatureCalibrations:
    """Cached :meth:`FeatureCalibrations.build` for a site (only needed in signal mode)."""
    return FeatureCalibrations.build(speed_rpm, n_vanes)


# ------------------------------------------------------------ degradation


@dataclass(frozen=True)
class PumpLife:
    """Hidden degradation parameters of one installed ESP (the "truth")."""

    wear_rate_per_day: float
    bearing_onset_day: float
    bearing_growth_per_day: float

    def __post_init__(self) -> None:
        if self.wear_rate_per_day < 0:
            raise ValueError("wear_rate_per_day must be >= 0")
        if self.bearing_onset_day < 0:
            raise ValueError("bearing_onset_day must be >= 0")
        require_positive("bearing_growth_per_day", self.bearing_growth_per_day)


@dataclass(frozen=True)
class FleetPrior:
    """Population the pump lives are drawn from (also what the advisor assumes)."""

    wear_rate_range: tuple[float, float] = (0.0001, 0.0005)
    wear_noise_per_day: float = 0.0001
    onset_mean_days: float = 500.0
    growth_range: tuple[float, float] = (0.015, 0.045)
    initial_severity: float = 0.05
    failure_severity: float = 1.0

    def __post_init__(self) -> None:
        lo, hi = self.wear_rate_range
        if not 0 <= lo <= hi:
            raise ValueError("wear_rate_range must satisfy 0 <= low <= high")
        glo, ghi = self.growth_range
        if not 0 < glo <= ghi:
            raise ValueError("growth_range must satisfy 0 < low <= high")
        require_positive("onset_mean_days", self.onset_mean_days)
        if not 0 < self.initial_severity < self.failure_severity:
            raise ValueError("need 0 < initial_severity < failure_severity")
        if self.wear_noise_per_day < 0:
            raise ValueError("wear_noise_per_day must be >= 0")

    def sample(self, rng: np.random.Generator) -> PumpLife:
        return PumpLife(
            wear_rate_per_day=float(rng.uniform(*self.wear_rate_range)),
            bearing_onset_day=float(rng.exponential(self.onset_mean_days)),
            bearing_growth_per_day=float(rng.uniform(*self.growth_range)),
        )

    @property
    def onset_hazard_per_day(self) -> float:
        return 1.0 / self.onset_mean_days

    @property
    def growth_mean(self) -> float:
        return 0.5 * (self.growth_range[0] + self.growth_range[1])

    @property
    def growth_std(self) -> float:
        return (self.growth_range[1] - self.growth_range[0]) / math.sqrt(12.0)

    @property
    def wear_rate_mean(self) -> float:
        return 0.5 * (self.wear_rate_range[0] + self.wear_rate_range[1])

    @property
    def wear_rate_std(self) -> float:
        return (self.wear_rate_range[1] - self.wear_rate_range[0]) / math.sqrt(12.0)


# ----------------------------------------------------------------- sensors


@dataclass(frozen=True)
class SensorNoise:
    """1-sigma measurement noise of the daily readings."""

    flow_rel: float = 0.015
    pressure_bar: float = 0.3


@dataclass(frozen=True)
class SensorDrift:
    """A sensor whose reading drifts linearly from ``start_day``.

    ``rate_per_day`` is in bar/day for pressure gauges and in fraction/day for the
    flowmeter (0.001 = the reading grows 0.1 % per day).
    """

    sensor: Sensor
    start_day: int
    rate_per_day: float

    def __post_init__(self) -> None:
        if self.sensor not in SENSORS:
            raise ValueError(f"sensor must be one of {SENSORS}")
        if self.start_day < 0:
            raise ValueError("start_day must be >= 0")


@dataclass(frozen=True)
class Measurement:
    """One day of readings as the control room sees them.

    ``vibration`` is the envelope BPFO ratio, or ``None`` when the channel supplied no
    reading that day. ``vibration_features`` holds every feature the channel supplied
    (only the BPFO ratio in surrogate mode, all of :data:`VIBRATION_FEATURES` in signal
    mode), or ``None`` when it supplied nothing.
    """

    day: int
    running: bool
    flow_bpd: float
    intake_bar: float
    discharge_bar: float
    vibration: float | None
    vibration_features: dict[str, float] | None = None


@dataclass
class _PumpState:
    index: int
    installed_day: int
    life: PumpLife
    wear: float = 0.0
    bearing: float = 0.0

    def age(self, day: int) -> int:
        return day - self.installed_day


class EspPlant:
    """One synthetic ESP well, advanced one day at a time.

    Randomness is keyed by ``(seed, unit, ...)`` so that two policies run on the same
    unit see the same pump lives and the same sensor noise (common random numbers).
    """

    def __init__(
        self,
        site: EspSite | None = None,
        prior: FleetPrior | None = None,
        *,
        seed: int = 0,
        unit: int = 0,
        first_life: PumpLife | None = None,
        noise: SensorNoise | None = None,
        drifts: tuple[SensorDrift, ...] = (),
        vibration_mode: VibrationMode = "surrogate",
        vibration_outages: tuple[tuple[int, int], ...] = (),
    ) -> None:
        if vibration_mode not in ("surrogate", "signal"):
            raise ValueError("vibration_mode must be 'surrogate' or 'signal'")
        self.site = site or EspSite()
        self.prior = prior or FleetPrior()
        self.seed = int(seed)
        self.unit = int(unit)
        self.noise = noise or SensorNoise()
        self.vibration_mode: VibrationMode = vibration_mode
        self.table = _table_for(self.site)
        self.calibration = vibration_calibration(self.site.speed_rpm, self.site.n_vanes)
        self._first_life = first_life
        self._drifts = list(drifts)
        for a, b in vibration_outages:
            if not 0 <= a <= b:
                raise ValueError(
                    "vibration outages must be (first_day, last_day) with first <= last"
                )
        self.vibration_outages = tuple(vibration_outages)
        self._cleared: dict[Sensor, list[int]] = {}
        self.pump = self._new_pump(index=0, day=0)

    # -- pumps
    def _life(self, index: int) -> PumpLife:
        if index == 0 and self._first_life is not None:
            return self._first_life
        return self.prior.sample(np.random.default_rng([self.seed, self.unit, index, 11]))

    def _new_pump(self, index: int, day: int) -> _PumpState:
        return _PumpState(index=index, installed_day=day, life=self._life(index))

    def replace_pump(self, day: int) -> None:
        """Install a new ESP on ``day``. Downhole gauges come out with the old one."""
        self.pump = self._new_pump(self.pump.index + 1, day)
        for sensor in ("intake", "discharge"):
            self.clear_sensor(sensor, day)

    def clear_sensor(self, sensor: Sensor, day: int) -> None:
        """Recalibrate or replace a sensor: its accumulated drift is removed."""
        self._cleared.setdefault(sensor, []).append(day)

    # -- truth
    def advance(self, day: int) -> None:
        """Advance the hidden state from ``day - 1`` to ``day``."""
        p = self.pump
        age = p.age(day)
        rng = np.random.default_rng([self.seed, self.unit, p.index, max(age, 0), 3])
        step = p.life.wear_rate_per_day + self.prior.wear_noise_per_day * rng.standard_normal()
        p.wear = min(p.wear + max(step, 0.0), 0.59)
        if p.bearing > 0:
            p.bearing *= math.exp(p.life.bearing_growth_per_day)
        elif age >= p.life.bearing_onset_day:
            p.bearing = self.prior.initial_severity

    def failure(self) -> str | None:
        """Reason the ESP has stopped, or ``None`` while it runs."""
        if self.pump.bearing >= self.prior.failure_severity:
            return "bearing failure"
        if float(self.table.flow_at(self.pump.wear)) < self.table.underload_bpd:
            return "underload trip (worn stages)"
        return None

    def true_flow_bpd(self) -> float:
        return float(self.table.flow_at(self.pump.wear))

    # -- sensors
    def drift_bias(self, sensor: Sensor, day: int) -> float:
        """Accumulated drift of ``sensor`` on ``day``. A drift ends for good once the
        sensor is recalibrated or replaced on or after its start day."""
        bias = 0.0
        for d in self._drifts:
            if d.sensor != sensor or day < d.start_day:
                continue
            if any(d.start_day <= c <= day for c in self._cleared.get(sensor, [])):
                continue
            bias += d.rate_per_day * (day - d.start_day)
        return bias

    def measure(self, day: int) -> Measurement:
        rng = np.random.default_rng([self.seed, self.unit, day, 5])
        w, b = self.pump.wear, self.pump.bearing
        q = self.true_flow_bpd()
        p_in, p_out = self.table.intake_at(w), self.table.discharge_at(w)
        z = rng.standard_normal(4)
        flow = q * (1 + self.noise.flow_rel * z[0]) * (1 + self.drift_bias("flow", day))
        intake = p_in + self.noise.pressure_bar * z[1] + self.drift_bias("intake", day)
        discharge = p_out + self.noise.pressure_bar * z[2] + self.drift_bias("discharge", day)
        b_eff = min(b, float(self.calibration.severity[-1]))
        feats: dict[str, float] | None
        if self.vibration_mode == "signal":
            feats = _vibration_features_from_signal(
                b_eff, self.site.speed_rpm, self.site.n_vanes, int(rng.integers(2**31))
            )
        else:
            vib = float(self.calibration.mean_at(b_eff)) + self.calibration.std_at(b_eff) * z[3]
            feats = {VIBRATION_FEATURE: vib}
        if self.vibration_missing(day):
            feats = None
        return Measurement(
            day=day,
            running=True,
            flow_bpd=max(flow, 0.0),
            intake_bar=intake,
            discharge_bar=discharge,
            vibration=None if feats is None else feats[VIBRATION_FEATURE],
            vibration_features=feats,
        )

    def vibration_missing(self, day: int) -> bool:
        """True when the vibration channel supplies no reading on ``day``."""
        return any(a <= day <= b for a, b in self.vibration_outages)

    def reference_head_test(self, day: int, sd: float = 0.004) -> float:
        """Head deficit measured by a well test with calibrated reference instruments.

        Stands in for the field diagnostic that a hydraulic inspection performs: it
        observes the true stage wear with a small, independent error.
        """
        rng = np.random.default_rng([self.seed, self.unit, day, 13])
        return float(self.pump.wear + sd * rng.standard_normal())


@lru_cache(maxsize=8)
def _table_for(site: EspSite) -> ProductionTable:
    return ProductionTable.build(site)


def production_table(site: EspSite) -> ProductionTable:
    """Cached :meth:`ProductionTable.build` for a site (depends on the site only)."""
    return _table_for(site)
