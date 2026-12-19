"""D1: bearing growth-form mixture for the advisor's bearing failure day (PD-G0a v3.1 §4).

D1 changes only the **bearing** failure day of the advisor's particles. Everything else is
the frozen advisor's:

1. The frozen :meth:`WorkoverAdvisor.sample_futures_with_modes` runs first, on the
   advisor's own stream ``default_rng([seed, day, 17])``, and consumes every draw in the
   same order. The hydraulic draws (w0, r), the lost-value matrix and the underload-trip
   day of each particle are therefore byte-identical to BASE (tested).
2. Each particle gets a bearing day from one of three growth forms of log damage, fitted
   by weighted least squares on every vibration observation since the engine's onset day
   (causal: only data up to the assessment day):

   * F-exp ``y = alpha + beta tau``;
   * F-quad ``y = alpha + beta tau + gamma tau^2`` (dropped if gamma < 0);
   * F-pow ``y = l + log(1 - c (m-1) e^{l (m-1)} (tau - tau_1)) / (1 - m)``, the solution
     of ``db/dt = c b^m`` anchored at the first observation's time tau_1, with fitted
     parameters (l, log c, m).

   Forms are weighted by AICc; 300 particles are allocated to forms by largest remainder;
   each particle draws its parameters from N(theta^, Sigma^) on the D1 stream
   ``default_rng([seed, day, 29])``.
3. Fail day = min(trip day, D1 bearing day); the mode code and every output (percentiles,
   p365, costs, recommendation) use the advisor's own code path.

Where D1 is ineligible the advisor is the frozen one, byte for byte (BASE fallback).

**Invalid power-law draws (deterministic, finite handling).** A draw outside the F-pow
bounds, or whose log argument is <= 0 at the assessment day tau_d, is redrawn up to 20
times; the last draw is then clipped to the bounds (registration §4.5). If the clipped
draw's argument at tau_d is still <= 0, the form's damage passed its finite-time
singularity before day d, so the predicted damage already exceeds the failure severity:
the particle's bearing day is 0. Every such case is counted. Future days where the
argument is <= 0 are likewise failed (damage beyond every bound). Every comparison is made
in log space, so no overflow or NaN can reach the fail day.

The layer reads measurements and the engine's own state only (``ph._vib``, read-only),
never synthetic truth.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.optimize import least_squares

from ..twin.advisor import DegradationBelief, WorkoverAdvisor
from ..twin.phde import PhdeEngine

__all__ = [
    "FROZEN_VARIANT",
    "D1Variant",
    "validation_scores",
    "D1_STREAM",
    "FORMS",
    "N_REDRAW",
    "D1Advisor",
    "D1Mixture",
    "D1Recorder",
    "FormFit",
    "aicc",
    "akaike_weights",
    "allocate_particles",
    "bearing_days",
    "fit_forms",
    "fit_mixture",
    "log_damage",
    "pow_jacobian",
]

FORMS = ("F-exp", "F-quad", "F-pow")
D1_STREAM = 29
N_REDRAW = 20
MIN_OBS = 7
COND_MAX = 1e12
RSS_FLOOR = 1e-12
LOGC_BOUNDS = (-20.0, 5.0)
M_BOUNDS = (1.05, 4.0)


# ---------------------------------------------------------------- forms


def _pow_arg(theta: np.ndarray, tau: np.ndarray, tau1: float) -> np.ndarray:
    ell, logc, m = float(theta[0]), float(theta[1]), float(theta[2])
    u = m - 1.0
    with np.errstate(over="ignore"):
        k = math.exp(logc) * u * math.exp(ell * u)
    return 1.0 - k * (tau - tau1)


def log_damage(form: str, theta: np.ndarray, tau: np.ndarray, tau1: float = 0.0) -> np.ndarray:
    """Predicted log damage. F-pow returns +inf where its argument is <= 0 (past the
    finite-time singularity)."""
    tau = np.asarray(tau, dtype=np.float64)
    if form == "F-exp":
        return np.asarray(theta[0] + theta[1] * tau, dtype=np.float64)
    if form == "F-quad":
        return np.asarray(theta[0] + theta[1] * tau + theta[2] * tau**2, dtype=np.float64)
    if form == "F-pow":
        arg = _pow_arg(theta, tau, tau1)
        out = np.full(tau.shape, np.inf)
        ok = arg > 0
        out[ok] = theta[0] + np.log(arg[ok]) / (1.0 - theta[2])
        return out
    raise ValueError(f"unknown form {form!r}")


def pow_jacobian(theta: np.ndarray, tau: np.ndarray, tau1: float) -> np.ndarray:
    """d log-damage / d (l, log c, m) for F-pow (analytic; requires argument > 0)."""
    ell, m = float(theta[0]), float(theta[2])
    u = m - 1.0
    a = _pow_arg(theta, tau, tau1)
    one_m_a = 1.0 - a
    d_ell = 1.0 / a
    d_logc = one_m_a / (u * a)
    d_m = np.log(a) / u**2 + one_m_a * (1.0 + u * ell) / (u**2 * a)
    return np.column_stack([d_ell, d_logc, d_m])


@dataclass
class FormFit:
    """One form's fit on one assessment. ``ok`` False means dropped (``reason``)."""

    form: str
    p: int
    ok: bool
    reason: str | None = None
    theta: np.ndarray = field(default_factory=lambda: np.zeros(0))
    cov: np.ndarray = field(default_factory=lambda: np.zeros((0, 0)))
    chol: np.ndarray = field(default_factory=lambda: np.zeros((0, 0)))
    rss: float = math.nan
    rss_floored: bool = False
    aicc: float = math.inf
    lower: np.ndarray | None = None
    upper: np.ndarray | None = None


def aicc(rss: float, n: int, p: int) -> float:
    """AICc with k = p + 1 (the residual variance counts), RSS floored at n*1e-12."""
    k = p + 1
    return n * math.log(max(rss, n * RSS_FLOOR) / n) + 2 * k + 2 * k * (k + 1) / (n - p - 2)


def akaike_weights(values: Sequence[float]) -> np.ndarray:
    v = np.asarray(values, dtype=np.float64)
    w = np.exp(-(v - v.min()) / 2.0)
    return np.asarray(w / w.sum(), dtype=np.float64)


def allocate_particles(weights: Sequence[float] | np.ndarray, n: int) -> np.ndarray:
    """Largest-remainder rounding of n * weights in the given (fixed) order; ties go to
    the earlier entry."""
    q = n * np.asarray(weights, dtype=np.float64)
    base = np.floor(q).astype(int)
    rem = q - base
    left = n - int(base.sum())
    order = sorted(range(len(q)), key=lambda i: (-rem[i], i))
    for i in order[:left]:
        base[i] += 1
    return base


def _finish(
    fit: FormFit, jac: np.ndarray, y: np.ndarray, yhat: np.ndarray, w: np.ndarray
) -> FormFit:
    n = y.size
    rss = float(np.sum(w * (y - yhat) ** 2))
    fit.rss = rss
    fit.rss_floored = rss < n * RSS_FLOOR
    jtwj = jac.T @ (w[:, None] * jac)
    try:
        cond = np.linalg.cond(jtwj)
    except np.linalg.LinAlgError:  # pragma: no cover - defensive
        cond = math.inf
    if not np.isfinite(cond) or cond > COND_MAX:
        fit.ok, fit.reason = False, "singular"
        return fit
    try:
        inv = np.linalg.inv(jtwj)
    except np.linalg.LinAlgError:
        fit.ok, fit.reason = False, "singular"
        return fit
    s2 = max(rss, n * RSS_FLOOR) / (n - fit.p)
    cov = s2 * inv
    cov = 0.5 * (cov + cov.T)
    try:
        fit.chol = np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        fit.ok, fit.reason = False, "singular"
        return fit
    fit.cov = cov
    fit.aicc = aicc(rss, n, fit.p)
    return fit


def _fit_linear(form: str, tau: np.ndarray, y: np.ndarray, w: np.ndarray) -> FormFit:
    cols = [np.ones_like(tau), tau] + ([tau**2] if form == "F-quad" else [])
    x = np.column_stack(cols)
    p = x.shape[1]
    fit = FormFit(form, p, True)
    sw = np.sqrt(w)
    q, r = np.linalg.qr(x * sw[:, None])
    if np.min(np.abs(np.diag(r))) <= 0:
        fit.ok, fit.reason = False, "singular"
        return fit
    theta = np.linalg.solve(r, q.T @ (sw * y))
    fit.theta = theta
    if form == "F-quad" and theta[2] < 0:
        fit.ok, fit.reason = False, "negative_curvature"
        return fit
    return _finish(fit, x, y, x @ theta, w)


def _fit_pow(
    tau: np.ndarray,
    y: np.ndarray,
    w: np.ndarray,
    ell_bounds: tuple[float, float],
    beta_exp: float | None,
) -> FormFit:
    fit = FormFit("F-pow", 3, True)
    lower = np.array([ell_bounds[0], LOGC_BOUNDS[0], M_BOUNDS[0]])
    upper = np.array([ell_bounds[1], LOGC_BOUNDS[1], M_BOUNDS[1]])
    fit.lower, fit.upper = lower, upper
    tau1 = float(tau[0])
    sw = np.sqrt(w)
    span = upper - lower
    x0 = np.array([y[0], math.log(max(beta_exp or 0.0, 1e-6)), 1.5])
    x0 = np.clip(x0, lower + 1e-9 * span, upper - 1e-9 * span)
    # A start whose argument is <= 0 at an observed tau is moved to smaller c
    # (deterministic: halve c up to 60 times).
    for _ in range(60):
        if np.all(_pow_arg(x0, tau, tau1) > 0) or x0[1] <= lower[1] + 1e-9 * span[1]:
            break
        x0[1] = max(x0[1] - math.log(2.0), lower[1] + 1e-9 * span[1])
    tiny = 1e-12

    def resid(th: np.ndarray) -> np.ndarray:
        a = np.maximum(_pow_arg(th, tau, tau1), tiny)
        return np.asarray(sw * (y - (th[0] + np.log(a) / (1.0 - th[2]))), dtype=np.float64)

    def jac(th: np.ndarray) -> np.ndarray:
        a = _pow_arg(th, tau, tau1)
        if np.any(a <= tiny):
            th_a = np.array(th, dtype=np.float64)
            # Evaluate on the safe argument (residual uses the same floor).
            a = np.maximum(a, tiny)
            u = th_a[2] - 1.0
            om = 1.0 - a
            j = np.column_stack(
                [1.0 / a, om / (u * a), np.log(a) / u**2 + om * (1.0 + u * th_a[0]) / (u**2 * a)]
            )
        else:
            j = pow_jacobian(th, tau, tau1)
        return np.asarray(-sw[:, None] * j, dtype=np.float64)

    try:
        res = least_squares(
            resid,
            x0,
            jac=jac,
            bounds=(lower, upper),
            method="trf",
            x_scale="jac",
            ftol=1e-12,
            xtol=1e-12,
            gtol=1e-12,
            max_nfev=2000,
        )
    except (ValueError, FloatingPointError, np.linalg.LinAlgError):
        fit.ok, fit.reason = False, "optimiser_error"
        return fit
    theta = np.asarray(res.x, dtype=np.float64)
    fit.theta = theta
    if res.status <= 0 or not np.all(np.isfinite(theta)):
        fit.ok, fit.reason = False, "not_converged"
        return fit
    if np.any(res.active_mask != 0):
        fit.ok, fit.reason = False, "active_bound"
        return fit
    if np.any(_pow_arg(theta, tau, tau1) <= 0):
        fit.ok, fit.reason = False, "invalid_argument"
        return fit
    return _finish(fit, pow_jacobian(theta, tau, tau1), y, log_damage("F-pow", theta, tau, tau1), w)


def fit_forms(
    tau: np.ndarray, y: np.ndarray, w: np.ndarray, ell_bounds: tuple[float, float]
) -> list[FormFit]:
    """Fits of the three forms in the fixed order (F-exp, F-quad, F-pow)."""
    exp = _fit_linear("F-exp", tau, y, w)
    quad = _fit_linear("F-quad", tau, y, w)
    beta = float(exp.theta[1]) if exp.theta.size == 2 else None
    pw = _fit_pow(tau, y, w, ell_bounds, beta)
    return [exp, quad, pw]


# ---------------------------------------------------------------- mixture


@dataclass
class D1Mixture:
    """Everything the D1 forecast needs on one assessment."""

    day: int
    onset_day: int
    tau_d: float
    tau1: float
    n_obs: int
    fits: list[FormFit]
    weights: dict[str, float]
    counts: dict[str, int]
    log_fail: float
    weight_source: str = "aicc"

    def surviving(self) -> list[FormFit]:
        return [f for f in self.fits if f.ok and f.form in self.counts]


@dataclass(frozen=True)
class D1Variant:
    """A D1 redesign candidate (development; PD-G0b follow-up, owner 2026-12-19). The
    frozen Freeze 1 D1 is ``D1Variant("frozen", "aicc", False)``.

    * ``weights="validation"``: forms are weighted by their out-of-sample predictive score
      instead of AICc. The first ``ceil(VAL_FIT_SHARE n)`` observations since onset are fitted
      (the same three forms, the same rules), the remaining ones are scored by their Gaussian
      log predictive density N(y; y_hat, s2 / w + J Sigma J'), and the weights are the
      softmax of those scores over forms that survive both the validation fit and the full
      fit. Particles are drawn from the full-data fits as in the frozen D1. Fallback to AICc
      (recorded) when fewer than ``VAL_MIN_FIT`` fit or ``VAL_MIN_SCORE`` scored
      observations exist, or no surviving form has a finite score.
    * ``base_for_exp=True``: the particles allocated to F-exp keep the frozen advisor's own
      (BASE) failure day and mode instead of a D1 F-exp bearing day, so the exponential
      component is the engine's model.
    """

    name: str
    weights: str = "aicc"
    base_for_exp: bool = False
    burn_in_days: int = 0


FROZEN_VARIANT = D1Variant("frozen")
VAL_FIT_SHARE = 2.0 / 3.0
VAL_MIN_FIT = MIN_OBS
VAL_MIN_SCORE = 3


def _predict(fit: FormFit, tau: np.ndarray, tau1: float) -> tuple[np.ndarray, np.ndarray]:
    """Predicted log damage and the variance of the fitted mean at tau."""
    yhat = log_damage(fit.form, fit.theta, tau, tau1)
    if fit.form == "F-pow":
        if not np.all(np.isfinite(yhat)):
            return yhat, np.full(tau.shape, np.inf)
        j = pow_jacobian(fit.theta, tau, tau1)
    else:
        j = np.column_stack([np.ones_like(tau), tau] + ([tau**2] if fit.form == "F-quad" else []))
    return yhat, np.einsum("ij,jk,ik->i", j, fit.cov, j)


def validation_scores(
    tau: np.ndarray, y: np.ndarray, w: np.ndarray, ell_bounds: tuple[float, float]
) -> dict[str, float] | None:
    """Out-of-sample log predictive density per form, or None (AICc fallback)."""
    n = y.size
    n_fit = math.ceil(VAL_FIT_SHARE * n)
    if n_fit < VAL_MIN_FIT or n - n_fit < VAL_MIN_SCORE:
        return None
    fits = fit_forms(tau[:n_fit], y[:n_fit], w[:n_fit], ell_bounds)
    tv, yv, wv = tau[n_fit:], y[n_fit:], w[n_fit:]
    out: dict[str, float] = {}
    for f in fits:
        if not f.ok:
            continue
        s2 = max(f.rss, n_fit * RSS_FLOOR) / (n_fit - f.p)
        yhat, vmean = _predict(f, tv, float(tau[0]))
        var = s2 / wv + vmean
        if not (np.all(np.isfinite(yhat)) and np.all(np.isfinite(var)) and np.all(var > 0)):
            continue
        out[f.form] = float(np.sum(-0.5 * np.log(2 * math.pi * var) - 0.5 * (yv - yhat) ** 2 / var))
    return out or None


def fit_mixture(
    obs: Sequence[tuple[int, float, float]],
    onset_day: int,
    day: int,
    floor: float,
    failure_severity: float,
    n_particles: int,
    variant: D1Variant = FROZEN_VARIANT,
) -> tuple[D1Mixture | None, str]:
    """The D1 mixture from observations (day, damage, sd) on assessment day ``day``.

    Returns (None, reason) when D1 is ineligible on the data (fewer than 7 observations
    since onset, or no surviving form)."""
    pts = [o for o in obs if onset_day + variant.burn_in_days <= o[0] <= day]
    if len(pts) < MIN_OBS:
        return None, "few_observations"
    t = np.array([o[0] for o in pts], dtype=np.float64)
    b = np.maximum(np.array([o[1] for o in pts], dtype=np.float64), floor)
    sd = np.array([o[2] for o in pts], dtype=np.float64)
    tau = t - float(onset_day)
    y = np.log(b)
    s = sd / b
    if np.any(~np.isfinite(s)) or np.any(s <= 0):
        return None, "bad_observation_sd"
    w = 1.0 / s**2
    fits = fit_forms(tau, y, w, (math.log(floor), math.log(failure_severity)))
    ok = [f for f in fits if f.ok]
    if not ok:
        return None, "no_form"
    weight_source = "aicc"
    wts = akaike_weights([f.aicc for f in ok])
    if variant.weights == "validation":
        sc = validation_scores(tau, y, w, (math.log(floor), math.log(failure_severity)))
        both = [f for f in ok if sc is not None and f.form in sc]
        if both:
            assert sc is not None
            ok = both
            v = np.array([sc[f.form] for f in ok])
            e = np.exp(v - v.max())
            wts = e / e.sum()
            weight_source = "validation"
        else:
            weight_source = "aicc_fallback"
    counts = allocate_particles(wts, n_particles)
    return (
        D1Mixture(
            day=day,
            onset_day=onset_day,
            tau_d=float(day - onset_day),
            tau1=float(tau[0]),
            n_obs=len(pts),
            fits=fits,
            weights={f.form: float(x) for f, x in zip(ok, wts, strict=True)},
            counts={f.form: int(c) for f, c in zip(ok, counts, strict=True)},
            log_fail=math.log(failure_severity),
            weight_source=weight_source,
        ),
        "eligible",
    )


def _valid_draw(fit: FormFit, theta: np.ndarray, tau_d: float, tau1: float) -> bool:
    if fit.form != "F-pow":
        return bool(np.all(np.isfinite(theta)))
    assert fit.lower is not None
    assert fit.upper is not None
    if np.any(theta < fit.lower) or np.any(theta > fit.upper):
        return False
    return bool(_pow_arg(theta, np.array([tau_d]), tau1)[0] > 0)


def bearing_days(
    form: str,
    thetas: np.ndarray,
    tau_d: float,
    tau1: float,
    horizon: int,
    log_fail: float,
) -> np.ndarray:
    """First k in 0..horizon with predicted log damage at tau_d + k >= log_fail, else
    horizon + 1. Pure function of the parameter draws (used by the independent verifier
    as the specification)."""
    k = np.arange(horizon + 1, dtype=np.float64)
    out = np.empty(len(thetas), dtype=np.int64)
    for i, th in enumerate(thetas):
        yk = log_damage(form, th, tau_d + k, tau1)
        hit = yk >= log_fail
        out[i] = int(np.argmax(hit)) if hit.any() else horizon + 1
    return out


@dataclass
class D1Draws:
    """The stream-29 draws of one assessment (exported for the independent verifier)."""

    form: list[str]
    theta: list[list[float]]
    redraws: list[int]
    clipped: list[bool]
    invalid_after_clip: list[bool]
    bearing_day: list[int]


def draw_bearing_days(
    mix: D1Mixture, rng: np.random.Generator, horizon: int
) -> tuple[np.ndarray, D1Draws]:
    """Bearing days of all particles, in form order (F-exp, F-quad, F-pow)."""
    forms: list[str] = []
    thetas: list[list[float]] = []
    redraws: list[int] = []
    clipped: list[bool] = []
    invalid: list[bool] = []
    days: list[int] = []
    for fit in mix.surviving():
        n_k = mix.counts[fit.form]
        for _ in range(n_k):
            theta = fit.theta + fit.chol @ rng.standard_normal(fit.p)
            tries = 0
            while not _valid_draw(fit, theta, mix.tau_d, mix.tau1) and tries < N_REDRAW:
                theta = fit.theta + fit.chol @ rng.standard_normal(fit.p)
                tries += 1
            was_clipped = bad = False
            if not _valid_draw(fit, theta, mix.tau_d, mix.tau1):
                if fit.lower is not None and fit.upper is not None:
                    theta = np.clip(theta, fit.lower, fit.upper)
                    was_clipped = True
                bad = not _valid_draw(fit, theta, mix.tau_d, mix.tau1)
            if bad:
                day = 0
            else:
                day = int(
                    bearing_days(
                        fit.form, theta[None, :], mix.tau_d, mix.tau1, horizon, mix.log_fail
                    )[0]
                )
            forms.append(fit.form)
            thetas.append([float(v) for v in theta])
            redraws.append(tries)
            clipped.append(was_clipped)
            invalid.append(bad)
            days.append(day)
    return np.array(days, dtype=np.int64), D1Draws(forms, thetas, redraws, clipped, invalid, days)


# ---------------------------------------------------------------- recorder


class D1Recorder:
    """Accumulates every vibration observation the engine records (the engine itself keeps
    only a 45-day window). Call :meth:`update` once per day after ``PhdeEngine.step``."""

    def __init__(self, variant: D1Variant = FROZEN_VARIANT) -> None:
        self.obs: list[tuple[int, float, float]] = []
        self.variant = variant

    def update(self, ph: PhdeEngine, day: int) -> None:
        v = ph._vib
        if v and v[-1].day == day and (not self.obs or self.obs[-1][0] != day):
            o = v[-1]
            self.obs.append((int(o.day), float(o.damage), float(o.sd)))

    def mixture(
        self, ph: PhdeEngine, a: Any, day: int, n_particles: int
    ) -> tuple[D1Mixture | None, str]:
        b = a.bearing
        if b.status != "detected" or b.growth_source != "trend":
            return None, "not_detected_trend"
        if b.onset_day is None:
            return None, "no_onset"
        return fit_mixture(
            self.obs,
            int(b.onset_day),
            day,
            ph.detection_limit / 2,
            ph.prior.failure_severity,
            n_particles,
            self.variant,
        )


# ---------------------------------------------------------------- advisor


class D1Advisor(WorkoverAdvisor):
    """The frozen advisor with D1 bearing days. Set :attr:`mixture` before ``advise``;
    with ``mixture=None`` the frozen method runs unchanged (BASE fallback)."""

    mixture: D1Mixture | None = None
    variant: D1Variant = FROZEN_VARIANT
    last_draws: D1Draws | None = None
    last_trip: np.ndarray | None = None
    last_base_first: np.ndarray | None = None

    def sample_futures_with_modes(
        self, est: DegradationBelief | Any, rng: np.random.Generator
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        mix = self.mixture
        self.last_draws = None
        if mix is None:
            return super().sample_futures_with_modes(est, rng)
        if not isinstance(est, DegradationBelief):
            est = DegradationBelief.from_estimate(est)
        state = rng.bit_generator.state
        lost, base_first, base_mode = super().sample_futures_with_modes(est, rng)
        # Replay the hydraulic draws (the first two normal vectors of stream 17).
        replay = np.random.Generator(type(rng.bit_generator)())
        replay.bit_generator.state = state
        n, horizon = self.config.n_particles, self.config.horizon_days
        d = np.arange(horizon + 1, dtype=np.float64)
        w0 = np.maximum(replay.normal(est.wear, est.wear_sd, n), 0.0)
        r = np.maximum(replay.normal(est.wear_rate_per_day, est.wear_rate_sd, n), 0.0)
        flow = self.table.flow_at(w0[:, None] + r[:, None] * d[None, :])
        trip = flow < self.table.underload_bpd
        trip_day = np.where(trip.any(axis=1), trip.argmax(axis=1), horizon + 1)
        cfg = self.config
        d1_rng = np.random.default_rng([cfg.seed, mix.day, D1_STREAM])
        bear_day, draws = draw_bearing_days(mix, d1_rng, horizon)
        if bear_day.size != n:  # pragma: no cover - allocation always sums to n
            raise RuntimeError("D1 particle allocation does not match n_particles")
        first = np.minimum(trip_day, bear_day)
        mode = np.where(first <= horizon, np.where(bear_day <= trip_day, 1, 0), -1)
        if self.variant.base_for_exp:
            k = mix.counts.get("F-exp", 0)  # F-exp particles come first (form order)
            first[:k] = base_first[:k]
            mode[:k] = base_mode[:k]
        self.last_draws = draws
        self.last_trip = trip_day
        self.last_base_first = base_first
        return lost, first.astype(base_first.dtype), mode
