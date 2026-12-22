"""Phase D D2-a: commissioning-baseline (curve-space) wear estimator -- development only.

Specification: owner-reviewed note ``d2-identifiability-v2.1`` (project store), decisions of
2026-12-22 (2x nuisance prior, IC-1 to IC-5 with unchanged thresholds, IC-3 correlation
scaling). Opt-in: nothing in the Phase C or Phase D defaults calls this module.

Model (Phase C measurement map, zero leakage, nominal density, actual speed N):

    H_meas = (1 - w) * alpha * s * r^2 * h(Q_meas / (beta * r)) + b_delta / (rho_nom g),

with r = N / N_curve, s stages, h the nominal stage polynomial,
alpha = (1 + a_H)(1 + g_rho), beta = (1 + a_Q)(1 + b_flow), b_delta = b_dis - b_in [bar].
The estimator works with theta = (log alpha, log beta, b_delta).

Stage 1 (commissioning, w = 0): weighted least squares for theta with an independent
Gaussian prior centred at 0 (SDs ``PRIOR_SD_2X``). Each reading's variance is
sigma_H^2 + (dH/dQ * flow_rel * Q)^2 (flow error as errors-in-variables), evaluated at the
current fit (two passes). Checks IC-1 (excitation), IC-2 (fit), IC-3 (conditioning) are
evaluated once from commissioning data only.

Stage 2 (causal, per day): given readings up to day d (the caller chooses the window), w is
the weighted least-squares solution of H_i - c = (1 - w) B_i(theta_hat), which is linear in
w. Its variance is the sum of the operational-noise term and g' Sigma_theta g, where g is
the gradient of w_hat with respect to theta_hat; the shared-theta covariance is therefore
included, never assumed zero. Checks IC-4 (precision) and IC-5 (range support) are daily.

On any failed check the caller must use BASE's output unchanged (fallback); this module only
reports the reason. Clearance leakage is not modelled (misspecification stress, v2.1 §3.7).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares

from ..phasec.model import N_CURVE_RPM, N_REF_RPM, G, nominal, nominal_well_parameters
from ..units import BAR_PA

#: 1x prior SDs (Phase C mismatch ranges) for (log alpha, log beta, b_delta [bar]).
PRIOR_SD_1X = np.array([0.116, 0.120, 0.707])
#: Decision setting (owner 2026-12-22): twice the Phase C ranges.
PRIOR_SD_2X = 2.0 * PRIOR_SD_1X
#: Scales used for the IC-2 gradient criterion (v2 parameter scales).
THETA_SCALE = np.array([0.05, 0.06, 0.5])

FLOW_REL_SD = 0.015  # registered generator flow noise, relative
GAUGE_SD_BAR = 0.3  # registered generator gauge noise, per gauge

# Identification-check thresholds (v2.1 §5.2; unchanged by owner decision).
IC1_MIN_PER_LEVEL = 7
IC1_LOW_MAX = 0.91
IC1_HIGH_MIN = 1.09
IC1_LEVEL_TOL = 0.005
IC2_GRAD_MAX = 1e-6
IC2_PRIOR_SD_MAX = 5.0
IC3_COND_MAX = 1e6
S_W = 0.05
IC4_SD_MAX = 0.5 * S_W
IC5_WIDEN = 0.10


@dataclass(frozen=True)
class CurveModel:
    """Nominal stage curve and constants of the curve-space model."""

    coef: tuple[float, ...]
    stages: int
    rho_nom: float

    @classmethod
    def phase_c(cls) -> CurveModel:
        nom = nominal()
        coef = tuple(float(v) for v in nom.head_poly.convert().coef)
        return cls(
            coef=coef, stages=int(nom.n_stages), rho_nom=float(nominal_well_parameters()["density"])
        )

    def _poly(self, x: np.ndarray) -> np.ndarray:
        out = np.zeros_like(x, dtype=float)
        for c in reversed(self.coef):
            out = out * x + c
        return out

    def base(self, theta: np.ndarray, q: np.ndarray, n: np.ndarray) -> np.ndarray:
        """B = alpha s r^2 h(q / (beta r)) [m] (head before wear and bias)."""
        r = n / N_CURVE_RPM
        return np.asarray(
            np.exp(theta[0]) * self.stages * r * r * self._poly(q / (np.exp(theta[1]) * r)),
            dtype=float,
        )

    def _dpoly(self, x: np.ndarray) -> np.ndarray:
        out = np.zeros_like(x, dtype=float)
        for k in range(len(self.coef) - 1, 0, -1):
            out = out * x + k * self.coef[k]
        return out

    def jac_theta(
        self, theta: np.ndarray, q: np.ndarray, n: np.ndarray, w: float = 0.0
    ) -> np.ndarray:
        """Analytic dH/dtheta, shape (len(q), 3)."""
        r = n / N_CURVE_RPM
        x = q / (np.exp(theta[1]) * r)
        pre = (1.0 - w) * np.exp(theta[0]) * self.stages * r * r
        return np.column_stack(
            [
                pre * self._poly(x),
                -pre * self._dpoly(x) * x,
                np.full_like(x, BAR_PA / (self.rho_nom * G)),
            ]
        )

    def bias_head(self, theta: np.ndarray) -> float:
        return float(theta[2] * BAR_PA / (self.rho_nom * G))

    def head(self, theta: np.ndarray, q: np.ndarray, n: np.ndarray, w: float = 0.0) -> np.ndarray:
        return (1.0 - w) * self.base(theta, q, n) + self.bias_head(theta)

    def dhead_dq(
        self, theta: np.ndarray, q: np.ndarray, n: np.ndarray, w: float = 0.0
    ) -> np.ndarray:
        dq = 1e-6 * np.maximum(np.abs(q), 1e-9)
        return np.asarray(
            (self.head(theta, q + dq, n, w) - self.head(theta, q - dq, n, w)) / (2 * dq),
            dtype=float,
        )

    def sigma_h(self) -> float:
        """Head SD [m] from two independent gauges."""
        return float(np.sqrt(2.0) * GAUGE_SD_BAR * BAR_PA / (self.rho_nom * G))

    def reading_sd(
        self, theta: np.ndarray, q: np.ndarray, n: np.ndarray, w: float = 0.0
    ) -> np.ndarray:
        """Effective head SD per reading, flow error propagated (errors-in-variables)."""
        d = self.dhead_dq(theta, q, n, w) * FLOW_REL_SD * q
        return np.asarray(np.sqrt(self.sigma_h() ** 2 + d * d), dtype=float)


def measured_head(p_in_bar: np.ndarray, p_dis_bar: np.ndarray, model: CurveModel) -> np.ndarray:
    """Head [m] from gauge readings at nominal density."""
    return np.asarray(
        (np.asarray(p_dis_bar) - np.asarray(p_in_bar)) * BAR_PA / (model.rho_nom * G), dtype=float
    )


def x_ref(q: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Affinity-normalised measured flow x = Q N_ref / N [m^3/s at N_ref]."""
    return np.asarray(np.asarray(q) * N_REF_RPM / np.asarray(n), dtype=float)


def ic1_excitation(n: np.ndarray) -> bool:
    """IC-1: >= 7 readings at each of >= 3 speed levels, min <= 0.91 and max >= 1.09 N_ref."""
    rel = np.asarray(n, dtype=float) / N_REF_RPM
    levels: list[list[float]] = []
    for v in np.sort(rel):
        if levels and abs(v - levels[-1][0]) <= IC1_LEVEL_TOL:
            levels[-1].append(v)
        else:
            levels.append([v])
    good = [lv[0] for lv in levels if len(lv) >= IC1_MIN_PER_LEVEL]
    return bool(len(good) >= 3 and min(good) <= IC1_LOW_MAX and max(good) >= IC1_HIGH_MIN)


def correlation_cond(info: np.ndarray) -> float:
    """Condition number of the correlation-scaled information, D F D, D = diag(F)^-1/2 (IC-3)."""
    d = np.sqrt(np.diag(info))
    if np.any(d <= 0) or not np.all(np.isfinite(info)):
        return float("inf")
    return float(np.linalg.cond(info / np.outer(d, d)))


@dataclass
class CommissioningFit:
    theta: np.ndarray
    cov: np.ndarray
    info: np.ndarray
    x_lo: float
    x_hi: float
    cond: float
    grad_norm: float
    ic1: bool
    ic2: bool
    ic3: bool
    reasons: list[str] = field(default_factory=list)

    @property
    def identified(self) -> bool:
        return self.ic1 and self.ic2 and self.ic3

    def support(self) -> tuple[float, float]:
        width = self.x_hi - self.x_lo
        return self.x_lo - IC5_WIDEN * width, self.x_hi + IC5_WIDEN * width


def fit_commissioning(
    n: np.ndarray,
    q: np.ndarray,
    h: np.ndarray,
    model: CurveModel | None = None,
    prior_sd: np.ndarray | None = PRIOR_SD_2X,
) -> CommissioningFit:
    """Stage 1 on commissioning readings (w = 0). ``prior_sd=None`` fits free nuisances
    (E1-PRIOR sensitivity only)."""
    model = model or CurveModel.phase_c()
    n, q, h = (np.asarray(a, dtype=float) for a in (n, q, h))
    xs = x_ref(q, n)
    prior = None if prior_sd is None else np.asarray(prior_sd, dtype=float)

    def residuals(theta: np.ndarray, sd: np.ndarray) -> np.ndarray:
        r = (h - model.head(theta, q, n)) / sd
        return r if prior is None else np.concatenate([r, theta / prior])

    def jacobian(theta: np.ndarray, sd: np.ndarray) -> np.ndarray:
        j = -model.jac_theta(theta, q, n) / sd[:, None]
        return j if prior is None else np.vstack([j, np.diag(1.0 / prior)])

    theta = np.zeros(3)
    ok = True
    for _ in range(2):  # weights at the current fit; the last pass's weights define the fit
        sd = model.reading_sd(theta, q, n)
        sol = least_squares(
            residuals,
            theta,
            jac=jacobian,
            args=(sd,),
            x_scale=THETA_SCALE,
            xtol=1e-15,
            ftol=1e-15,
            gtol=1e-15,
        )
        ok = ok and bool(sol.success) and bool(np.all(np.isfinite(sol.x)))
        theta = sol.x
    res = sol.fun
    jac = sol.jac
    info = jac.T @ jac
    grad = jac.T @ res * THETA_SCALE  # gradient of 0.5 * chi^2 in scaled parameters
    grad_norm = float(np.linalg.norm(grad))
    try:
        cov = np.linalg.inv(info)
    except np.linalg.LinAlgError:
        cov = np.full((3, 3), np.nan)
    ic1 = ic1_excitation(n)
    within = prior is None or bool(np.all(np.abs(theta) <= IC2_PRIOR_SD_MAX * prior))
    ic2 = ok and grad_norm <= IC2_GRAD_MAX and within and bool(np.all(np.isfinite(cov)))
    cond = correlation_cond(info)
    ic3 = cond <= IC3_COND_MAX
    reasons = [name for name, flag in (("IC-1", ic1), ("IC-2", ic2), ("IC-3", ic3)) if not flag]
    return CommissioningFit(
        theta=theta,
        cov=cov,
        info=info,
        x_lo=float(xs.min()),
        x_hi=float(xs.max()),
        cond=cond,
        grad_norm=grad_norm,
        ic1=ic1,
        ic2=ic2,
        ic3=ic3,
        reasons=reasons,
    )


@dataclass(frozen=True)
class WearEstimate:
    w: float
    sd: float
    sd_noise: float
    sd_theta: float
    x_mean: float
    ic4: bool
    ic5: bool
    reasons: tuple[str, ...]

    @property
    def identified(self) -> bool:
        return self.ic4 and self.ic5


def _w_hat(
    theta: np.ndarray,
    n: np.ndarray,
    q: np.ndarray,
    h: np.ndarray,
    sd: np.ndarray,
    model: CurveModel,
) -> tuple[float, float]:
    b = model.base(theta, q, n)
    y = b - (h - model.bias_head(theta))
    wts = 1.0 / (sd * sd)
    denom = float(np.sum(wts * b * b))
    return float(np.sum(wts * b * y) / denom), float(1.0 / np.sqrt(denom))


def estimate_wear(
    fit: CommissioningFit,
    n: np.ndarray,
    q: np.ndarray,
    h: np.ndarray,
    model: CurveModel | None = None,
) -> WearEstimate:
    """Stage 2 on operational readings (a causal window chosen by the caller)."""
    model = model or CurveModel.phase_c()
    n, q, h = (np.atleast_1d(np.asarray(a, dtype=float)) for a in (n, q, h))
    w = 0.0
    for _ in range(2):
        sd = model.reading_sd(fit.theta, q, n, w)
        w, sd_noise = _w_hat(fit.theta, n, q, h, sd, model)
    grad = np.zeros(3)
    for i in range(3):
        step = 1e-6 * THETA_SCALE[i]
        e = np.zeros(3)
        e[i] = step
        grad[i] = (
            _w_hat(fit.theta + e, n, q, h, sd, model)[0]
            - _w_hat(fit.theta - e, n, q, h, sd, model)[0]
        ) / (2 * step)
    var_theta = float(grad @ fit.cov @ grad)
    sd_tot = float(np.sqrt(sd_noise**2 + max(var_theta, 0.0)))
    xm = float(np.mean(x_ref(q, n)))
    lo, hi = fit.support()
    ic4 = bool(np.isfinite(sd_tot)) and sd_tot <= IC4_SD_MAX
    ic5 = lo <= xm <= hi
    reasons = tuple(name for name, flag in (("IC-4", ic4), ("IC-5", ic5)) if not flag)
    return WearEstimate(
        w, sd_tot, sd_noise, float(np.sqrt(max(var_theta, 0.0))), xm, ic4, ic5, reasons
    )
