"""D2: commissioning-offset correction with a propagated wear SD (PD-G0a v3.1 section 6).

The point estimate is CAND-2's, unchanged: the least-squares intercept at day 0 of the
apparent head deficit on the commissioning days (2-29), applied from day 30 when
|z| = |offset| / SE > 3, to the engine's unclipped trend level, clipped at 0.

What changes is the SD that the wear alert rule uses and that is reported. It is a
**working approximation**, accepted only through the registered E1 tests
(``tests/test_phased_d2.py``):

* Theil-Sen level -> linear OLS surrogate L~ = b.y (level at day d over the engine's
  window), scale s_W = max(1.4826 MAD, noise) and inflation iota = 1/sqrt(0.91) (the engine's);
* offset O^ = a.y (OLS intercept weights on the commissioning days), scale s_C;
* covariance Cov(y_i, y_j) = s_i s_j rho^|t_i - t_j| with rho the lag-1-day autocorrelation
  of the commissioning residuals, clipped to [0, 0.95] (0 with fewer than 8 readings);
  readings of the same day share correlation 1;
* V1 = iota^2 s_W^2 b'P_WW b + s_C^2 a'P_CC a - 2 iota s_W s_C a'P_CW b;
* pre-test mixture: pi = Phi(|z| - 3) + Phi(-|z| - 3) and
  Var = pi V1 + (1 - pi) V0 + pi (1 - pi) O^2, V0 = the engine's level variance.

The advisor is not changed: it keeps the uncorrected level (identity test). The layer reads
measurements and the engine's own state only, never synthetic truth.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.stats import norm

from ..twin.phde import _TS_INFLATION, PhdeEngine, robust_trend

__all__ = [
    "D2Config",
    "D2Estimate",
    "D2Layer",
    "OffsetFit",
    "ar1_corr",
    "contrast_variance",
    "fit_offset",
    "lag1_rho",
    "ols_intercept_weights",
    "ols_level_weights",
    "pretest_mixture",
]


@dataclass(frozen=True)
class D2Config:
    calib_start_day: int = 2
    calib_end_day: int = 29
    offset_z: float = 3.0
    min_calib_obs: int = 4
    min_rho_obs: int = 8
    rho_max: float = 0.95


@dataclass(frozen=True)
class D2Estimate:
    wear: float
    sd: float
    applied: bool
    pi: float
    v0: float
    v1: float
    rho: float


def ols_intercept_weights(t: np.ndarray) -> np.ndarray:
    """a with a.y = OLS intercept at t = 0 of y on (1, t)."""
    x = np.column_stack([np.ones_like(t), t])
    return np.asarray(np.linalg.solve(x.T @ x, x.T)[0], dtype=np.float64)


def ols_level_weights(t: np.ndarray, t_ref: float) -> np.ndarray:
    """b with b.y = OLS fitted value at t_ref of y on (1, t)."""
    x = np.column_stack([np.ones_like(t), t])
    return np.asarray(np.array([1.0, t_ref]) @ np.linalg.solve(x.T @ x, x.T), dtype=np.float64)


def ar1_corr(ta: np.ndarray, tb: np.ndarray, rho: float) -> np.ndarray:
    """rho^|t_a - t_b| (1 on equal days; rho = 0 gives the identity pattern)."""
    lag = np.abs(ta[:, None] - tb[None, :])
    if rho <= 0.0:
        return np.asarray(lag == 0, dtype=np.float64)
    return np.asarray(np.power(rho, lag), dtype=np.float64)


def lag1_rho(t: np.ndarray, r: np.ndarray, min_obs: int, rho_max: float) -> float:
    """Lag-1-day autocorrelation of residuals r at days t, clipped to [0, rho_max]."""
    if t.size < min_obs:
        return 0.0
    order = np.argsort(t)
    t, r = t[order], r[order]
    pair = np.diff(t) == 1
    den = float(np.mean(r**2))
    if not pair.any() or den <= 0:
        return 0.0
    num = float(np.mean(r[:-1][pair] * r[1:][pair]))
    return float(min(max(num / den, 0.0), rho_max))


@dataclass(frozen=True)
class OffsetFit:
    """CAND-2's commissioning offset with the quantities D2 propagates."""

    offset: float
    se: float
    s_c: float
    rho: float
    a: np.ndarray
    t: np.ndarray


def fit_offset(t: np.ndarray, y: np.ndarray, cfg: D2Config | None = None) -> OffsetFit | None:
    """OLS intercept at day 0 of y on (1, t) (CAND-2's), its SE s_C ||a||, the residual
    scale s_C and the clipped lag-1 residual autocorrelation."""
    cfg = cfg or D2Config()
    t = np.asarray(t, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = t.size
    if n < cfg.min_calib_obs or np.ptp(t) <= 0:
        return None
    slope, intercept = np.polyfit(t, y, 1)
    resid = y - (intercept + slope * t)
    s2 = float(np.sum(resid**2)) / (n - 2)
    sxx = float(np.sum((t - t.mean()) ** 2))
    return OffsetFit(
        offset=float(intercept),
        se=math.sqrt(s2 * (1.0 / n + t.mean() ** 2 / sxx)),
        s_c=math.sqrt(s2),
        rho=lag1_rho(t, resid, cfg.min_rho_obs, cfg.rho_max),
        a=ols_intercept_weights(t),
        t=t,
    )


def contrast_variance(
    fit: OffsetFit, tw: np.ndarray, s_w: float, t_ref: float, iota: float = _TS_INFLATION
) -> float:
    """V1 = iota^2 Var(L~) + Var(O^) - 2 iota Cov(L~, O^) under the AR(1) working model."""
    tw = np.asarray(tw, dtype=np.float64)
    b = ols_level_weights(tw, t_ref)
    a, tc = fit.a, fit.t
    v = (
        iota**2 * s_w**2 * float(b @ ar1_corr(tw, tw, fit.rho) @ b)
        + fit.s_c**2 * float(a @ ar1_corr(tc, tc, fit.rho) @ a)
        - 2.0 * iota * s_w * fit.s_c * float(a @ ar1_corr(tc, tw, fit.rho) @ b)
    )
    return max(v, 0.0)


def pretest_mixture(
    offset: float, se: float, v0: float, v1: float, z_gate: float = 3.0
) -> tuple[float, float, bool]:
    """(pi, Var, applied): pi = Phi(|z| - 3) + Phi(-|z| - 3),
    Var = pi V1 + (1 - pi) V0 + pi (1 - pi) O^2, applied = |z| > 3."""
    z = abs(offset) / se if se > 0 else math.inf
    pi = float(norm.cdf(z - z_gate) + norm.cdf(-z - z_gate))
    var = pi * v1 + (1.0 - pi) * v0 + pi * (1.0 - pi) * offset**2
    return pi, max(var, 0.0), bool(z > z_gate)


class D2Layer:
    """Per-well D2 state; call :meth:`update` once per day after the engine's step."""

    def __init__(self, cfg: D2Config | None = None) -> None:
        self.cfg = cfg or D2Config()
        self._calib: list[tuple[float, float]] = []
        self.fit: OffsetFit | None = None

    def update(self, ph: PhdeEngine, a: Any, day: int) -> D2Estimate | None:
        """The D2 estimate for today, or None to keep the engine's level and SD."""
        h = a.hydraulic
        c = self.cfg
        if c.calib_start_day <= day <= c.calib_end_day:
            if h.valid_today and h.head_deficit is not None:
                self._calib.append((float(day), float(h.head_deficit)))
            if day == c.calib_end_day and self._calib:
                self.fit = fit_offset(
                    np.array([x[0] for x in self._calib]), np.array([x[1] for x in self._calib]), c
                )
            return None
        fit = self.fit
        if day < c.calib_start_day or fit is None or h.trend_deficit is None:
            return None
        if h.trend_deficit_sd is None:
            return None
        pts = [o for o in ph._hyd if ph._use("flow", o.day) == "used"]
        if len(pts) < ph.config.min_history_obs:
            return None
        tw = np.array([o.day for o in pts], dtype=np.float64)
        if np.ptp(tw) < ph.config.min_history_span_days:
            return None
        yw = np.array([ph._deficit(o)[1] for o in pts])
        noise = float(np.sqrt(np.mean([o.noise_sd**2 for o in pts])))
        tr = robust_trend(tw, yw, float(day), noise_sd=noise)
        s_w = max(tr.scatter, noise, 1e-12)  # the engine's scale: max(1.4826 MAD, noise)
        v1 = contrast_variance(fit, tw, s_w, float(day))
        v0 = float(h.trend_deficit_sd) ** 2
        pi, var, applied = pretest_mixture(fit.offset, fit.se, v0, v1, c.offset_z)
        wear = max(tr.level - fit.offset, 0.0) if applied else float(h.trend_deficit)
        return D2Estimate(
            wear=float(wear), sd=math.sqrt(var), applied=applied, pi=pi, v0=v0, v1=v1,
            rho=fit.rho,
        )  # fmt: skip
