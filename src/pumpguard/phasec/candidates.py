"""PC-G4 candidate options (registration section 10): opt-in, development seeds only.

Each candidate is a post-processing layer that the evaluation harness applies to the
frozen PHDE engine's own outputs. No engine, advisor or default changes: with
``candidate=None`` :func:`~pumpguard.phasec.harness.run_engines` is byte-identical to the
frozen baseline (tested). The Kalman benchmark is never modified.

The layers read only measurements and the engine's own state, never synthetic truth
(``tests/test_phasec_isolation.py``). They read two private members of
:class:`~pumpguard.twin.phde.PhdeEngine` read-only (``_hyd``/``_use``/``_deficit`` for the
unclipped hydraulic trend, ``_vib`` for the bearing observations), because the engine
exposes only the clipped trend level. A test checks that the reconstructed level equals
the engine's own level wherever the engine does not clip.

* **Commissioning offset** (CAND-1, CAND-2, CAND-4): the apparent head deficit of the
  commissioning readings (days 2 to ``calib_end_day``) estimates the as-installed offset
  between the pump and the nominal curve (pump, well and fluid mismatch together). From
  ``calib_end_day + 1`` the wear estimate is the engine's unclipped trend level minus that
  offset, clipped at 0 like the engine's, and the wear alert rule uses it. The offset is
  applied only if it differs from zero by more than ``offset_z`` standard errors. The
  advisor keeps the engine's uncorrected level, because the underload trip depends on the
  total head deficit.

  - ``"prior_rate"``: offset = mean deficit − (prior mean wear rate) × mean day.
  - ``"intercept"``: offset = least-squares intercept at day 0 of deficit on day.

* **Bearing acceleration**, after detection, when the engine's growth comes from its trend:

  - ``"window"`` (CAND-3, CAND-4): when the bearing growth slope of the last
    ``accel_window_days`` exceeds the engine's since-onset slope by more than ``accel_z``
    combined standard errors, the advisor's belief uses the recent slope and level.
  - ``"curvature"`` (CAND-5): when a quadratic fit of log damage on day over every
    observation since onset has a positive quadratic term beyond ``accel_z`` standard
    errors, and its slope today exceeds the engine's, the belief uses the fitted level and
    slope today.

  In both, growth SD is max(fit SD, half the slope difference) and growth is clipped to the
  engine's range [1e-4, 0.2].
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np

from ..twin.advisor import DegradationBelief
from ..twin.phde import PhdeEngine, robust_trend
from ..twin.plant import FleetPrior

__all__ = ["CANDIDATES", "CandidateConfig", "CandidateLayer"]

OffsetMethod = Literal["prior_rate", "intercept"]


@dataclass(frozen=True)
class CandidateConfig:
    """One candidate's options. Every option is off by default."""

    name: str
    commissioning_offset: OffsetMethod | None = None
    calib_start_day: int = 2
    calib_end_day: int = 29
    offset_z: float = 3.0
    bearing_acceleration: bool = False
    accel_window_days: int = 15
    accel_min_points: int = 7
    accel_z: float = 2.0
    accel_method: Literal["window", "curvature"] = "window"

    def __post_init__(self) -> None:
        if not 1 <= self.calib_start_day < self.calib_end_day:
            raise ValueError("need 1 <= calib_start_day < calib_end_day")
        if self.accel_window_days < 3 or self.accel_min_points < 3 or self.accel_z < 0:
            raise ValueError("bad acceleration settings")
        if self.accel_method not in ("window", "curvature"):
            raise ValueError("accel_method must be 'window' or 'curvature'")


CANDIDATES: dict[str, CandidateConfig] = {
    "CAND-1": CandidateConfig("CAND-1", commissioning_offset="prior_rate"),
    "CAND-2": CandidateConfig("CAND-2", commissioning_offset="intercept"),
    "CAND-3": CandidateConfig("CAND-3", bearing_acceleration=True),
    "CAND-4": CandidateConfig(
        "CAND-4", commissioning_offset="prior_rate", bearing_acceleration=True
    ),
    "CAND-5": CandidateConfig(
        "CAND-5", bearing_acceleration=True, accel_method="curvature", accel_z=3.0
    ),
}


class CandidateLayer:
    """Per-well state of one candidate, stepped once per day after the engine."""

    def __init__(self, cfg: CandidateConfig, prior: FleetPrior) -> None:
        self.cfg = cfg
        self.prior = prior
        self._calib: list[tuple[float, float]] = []
        self.offset: float | None = None

    # ---------------------------------------------------------------- hydraulic
    def _unclipped_level(self, ph: PhdeEngine, day: int) -> float | None:
        pts = [o for o in ph._hyd if ph._use("flow", o.day) == "used"]
        if len(pts) < ph.config.min_history_obs:
            return None
        t = np.array([o.day for o in pts], dtype=np.float64)
        if np.ptp(t) < ph.config.min_history_span_days:
            return None
        y = np.array([ph._deficit(o)[1] for o in pts])
        noise = float(np.sqrt(np.mean([o.noise_sd**2 for o in pts])))
        return robust_trend(t, y, float(day), noise_sd=noise).level

    def _fit_offset(self) -> float | None:
        """The commissioning offset, or None if it is not distinguishable from zero at
        ``offset_z`` standard errors (then the engine's estimate is kept unchanged)."""
        n = len(self._calib)
        if n < 4:
            return None
        t = np.array([c[0] for c in self._calib])
        y = np.array([c[1] for c in self._calib])
        if self.cfg.commissioning_offset == "prior_rate":
            r = 0.5 * (self.prior.wear_rate_range[0] + self.prior.wear_rate_range[1])
            resid = y - r * t
            off = float(resid.mean())
            se = float(resid.std(ddof=1)) / math.sqrt(n)
        else:
            slope, intercept = np.polyfit(t, y, 1)
            resid = y - (intercept + slope * t)
            s2 = float(np.sum(resid**2)) / (n - 2)
            sxx = float(np.sum((t - t.mean()) ** 2))
            off = float(intercept)
            se = math.sqrt(s2 * (1.0 / n + t.mean() ** 2 / sxx))
        if abs(off) <= self.cfg.offset_z * se:
            return None
        return off

    def wear(self, ph: PhdeEngine, a: Any, day: int) -> float | None:
        """The candidate's wear estimate for today, or None to keep the engine's."""
        if self.cfg.commissioning_offset is None:
            return None
        h = a.hydraulic
        c = self.cfg
        if c.calib_start_day <= day <= c.calib_end_day:
            if h.valid_today and h.head_deficit is not None:
                self._calib.append((float(day), float(h.head_deficit)))
            if day == c.calib_end_day:
                self.offset = self._fit_offset()
            return None
        if self.offset is None or h.trend_deficit is None:
            return None
        level = self._unclipped_level(ph, day)
        if level is None:
            return None
        return max(level - self.offset, 0.0)

    # ---------------------------------------------------------------- bearing
    def bearing(self, ph: PhdeEngine, a: Any, day: int) -> tuple[float, float, float, float] | None:
        """(damage, damage_sd, growth, growth_sd) when the recent slope is significantly
        steeper than the engine's; otherwise None."""
        b = a.bearing
        if not self.cfg.bearing_acceleration or b.status != "detected":
            return None
        if b.growth_source != "trend" or b.onset_day is None or b.growth_per_day is None:
            return None
        if self.cfg.accel_method == "curvature":
            return self._curvature(ph, b, day)
        floor = ph.detection_limit / 2
        pts = [
            o for o in ph._vib if o.day >= b.onset_day and o.day > day - self.cfg.accel_window_days
        ]
        if len(pts) < self.cfg.accel_min_points:
            return None
        t = np.array([o.day for o in pts], dtype=np.float64)
        if np.ptp(t) <= 0:
            return None
        bb = np.maximum([o.damage for o in pts], floor)
        logb = np.log(bb)
        noise = float(np.sqrt(np.mean((np.array([o.sd for o in pts]) / bb) ** 2)))
        tr = robust_trend(t, logb, float(day), noise_sd=noise)
        g, g_sd = float(b.growth_per_day), float(b.growth_sd or 0.0)
        if tr.slope - g <= self.cfg.accel_z * math.hypot(tr.slope_sd, g_sd):
            return None
        growth = float(np.clip(tr.slope, 1e-4, 0.2))
        growth_sd = max(tr.slope_sd, 0.5 * (tr.slope - g))
        damage = math.exp(tr.level)
        return damage, damage * tr.level_sd, growth, growth_sd

    def _curvature(
        self, ph: PhdeEngine, b: Any, day: int
    ) -> tuple[float, float, float, float] | None:
        """Quadratic least-squares fit of log damage on day over every observation since
        onset. When the quadratic term is positive by more than ``accel_z`` standard errors,
        the belief uses the fitted level and the fitted slope at ``day``."""
        floor = ph.detection_limit / 2
        pts = [o for o in ph._vib if o.day >= b.onset_day]
        if len(pts) < max(self.cfg.accel_min_points, 4):
            return None
        t = np.array([o.day for o in pts], dtype=np.float64) - float(day)
        if np.ptp(t) <= 0:
            return None
        logb = np.log(np.maximum([o.damage for o in pts], floor))
        x = np.column_stack([np.ones_like(t), t, t**2])
        coef, *_ = np.linalg.lstsq(x, logb, rcond=None)
        dof = len(t) - 3
        if dof <= 0:
            return None
        resid = logb - x @ coef
        s2 = float(resid @ resid) / dof
        try:
            cov = s2 * np.linalg.inv(x.T @ x)
        except np.linalg.LinAlgError:
            return None
        c_sd = math.sqrt(max(float(cov[2, 2]), 0.0))
        if not coef[2] > self.cfg.accel_z * c_sd:
            return None
        level, slope = float(coef[0]), float(coef[1])
        level_sd = math.sqrt(max(float(cov[0, 0]), 0.0))
        slope_sd = math.sqrt(max(float(cov[1, 1]), 0.0))
        g = float(b.growth_per_day)
        if not slope > g:
            return None
        growth = float(np.clip(slope, 1e-4, 0.2))
        growth_sd = max(slope_sd, 0.5 * (slope - g))
        damage = math.exp(level)
        return damage, damage * level_sd, growth, growth_sd

    # ---------------------------------------------------------------- belief
    @staticmethod
    def belief(
        bel: DegradationBelief,
        bearing: tuple[float, float, float, float] | None,
    ) -> DegradationBelief:
        """The advisor's belief. The commissioning offset is deliberately not applied: an
        underload trip depends on the total head deficit (wear and as-installed offset
        together), which is what the engine's uncorrected level estimates."""
        out = bel
        if bearing is not None:
            d, d_sd, g, g_sd = bearing
            out = replace(
                out, bearing=d, bearing_sd=d_sd, bearing_growth_per_day=g, bearing_growth_sd=g_sd
            )
        return out
