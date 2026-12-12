"""CW3 observability and identifiability, implementation I-A (registration section 4).

The static measurement map of one daily reading at speed N:

* impeller flow q solves G(q; theta) = (1 - w) H_inst(q, N) - H_req(Q(q)) = 0, with the
  as-installed curve of section 3.1, the clearance leakage of D-H2,
  L(q) = kappa Q_eta,inst(N) sqrt(H_inst(q)/H_inst(Q_eta,inst)), and delivered flow
  Q = q - L(q) (with kappa = 0 this is D-H1);
* readings y = (Q (1 + b_flow) [bbl/d], p_in(Q) + b_in [bar], p_dis(Q) + b_dis [bar]) and,
  for S2 only, the synthetic shaft power P_inst(q) [W] (never an engine input);
* noise Sigma = diag((0.015 Q)^2, 0.3^2, 0.3^2[, (0.02 P)^2]) per reading.

Derivatives (I-A): the analytic partial derivatives of G and y are evaluated exactly by
forward-mode dual numbers (no step size, no truncation error) and combined through the
implicit-function theorem: dq/dtheta = -G_theta / G_q, dy/dtheta = y_theta + y_q dq/dtheta.
The independent implementation I-B is ``scripts/phasec/verify_identifiability.py`` (mpmath,
50 digits, central differences with Richardson extrapolation; no pumpguard import).

Operational definitions (fixed in this module before any identifiability result was
computed; they interpret registration 4.2 and 4.4 where the text leaves room, and are
listed for the owner in the PC-G2 freeze record):

* Parameters theta and scales s_i: see :data:`PARAMS`. ``dp_r`` is a static reservoir
  pressure offset [bar]; its scale is the M2 depletion half-range over one year,
  0.5 bar/30 d x 365 d = 6.083 bar (the registration gives no scale for it). ``g_rho`` is a
  static relative density offset (scale 0.05 = the M2 half-range). The others follow 4.1.
* Sets: S0 = 90 readings at N_ref. S1 = the same 90 days with the registered schedule
  (3 days at 0.95 N_ref and 3 at 1.05 N_ref every 30 days: 9 + 72 + 9 readings). S2 = S0
  plus power (theta includes e_P only here). S3 = 14 commissioning readings (days 2-15) at
  w = 0 plus the 90 readings at the analysis w; the static offsets are the same in both
  epochs. The local and structural rank use one row block per distinct condition (S1: three
  speeds; S3: two epochs); the Fisher information weights each block by its reading count.
* "Block {X, Y} rank" = numerical rank of the columns X, Y of J~ (sigma_i > 1e-8 sigma_1).
* P3.1 confirmed iff under S0 the {a_H, w} block has rank 1 at every non-singular analysis
  point and structurally.
* P3.3 (a) confirmed iff under S1 the {a_H, a_Q} block has rank 2 at every non-singular
  point and structurally; (b) confirmed iff under S2 the {w, kappa} block has rank 2 at every
  non-singular point and structurally. The S0 block ranks are reported beside them.
* P3.2: "w practically identifiable with respect to X" = the Fisher information of S3
  restricted to {w, X} (all other parameters held at their true values) is full rank,
  cond < 1e8, the Cramer-Rao SD of w / s_w is <= 0.5, and the profile likelihood of w over
  +-2 s_w with X profiled out is not flat (max Delta log L >= 1.92). P3.2 is confirmed iff
  w is identifiable with respect to a_H and not identifiable with respect to g_rho at every
  non-singular analysis point; otherwise refuted, with the per-point breakdown reported.
* Profile likelihoods (registration 4.2) use the expected (noise-free) readings of each
  development well, so Delta log L reflects the design, not one noise draw.

Everything is synthetic E1 analysis of the registered model; nothing here is equipment data.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import brentq, least_squares

from ..units import BAR_PA, m3s_to_bpd
from .model import N_CURVE_RPM, N_REF_RPM, G, nominal, nominal_well_parameters

__all__ = [
    "PARAMS",
    "SCALES",
    "SETS",
    "Dual",
    "OperatingCondition",
    "block_rank",
    "fisher",
    "jacobian_rows",
    "local_rank",
    "profile_likelihood",
    "set_jacobian",
]

#: theta (registration 4.1) and the normalisation s_i.
PARAMS = (
    "a_h",
    "a_q",
    "e_p",
    "u_pi",
    "u_f",
    "dp_r",
    "g_rho",
    "b_flow",
    "b_in",
    "b_dis",
    "w",
    "kappa",
)
SCALES = {
    "a_h": 0.05,
    "a_q": 0.06,
    "e_p": 0.025,
    "u_pi": 0.25,
    "u_f": 0.20,
    "dp_r": 0.5 * 365.0 / 30.0,
    "g_rho": 0.05,
    "b_flow": 0.01,
    "b_in": 0.5,
    "b_dis": 0.5,
    "w": 0.05,
    "kappa": 0.01,
}
RANK_RTOL = 1e-8
WEAK = 1e-3
#: Readings per condition over the 90-day window (and the 14-day commissioning window).
SETS: dict[str, dict[str, Any]] = {
    "S0": {"conditions": [("nref", 90)], "power": False},
    "S1": {"conditions": [("lo", 9), ("nref", 72), ("hi", 9)], "power": False},
    "S2": {"conditions": [("nref", 90)], "power": True},
    "S3": {"conditions": [("comm", 14), ("nref", 90)], "power": False},
}
SPEED = {"nref": 1.0, "lo": 0.95, "hi": 1.05, "comm": 1.0}


def set_params(name: str) -> tuple[str, ...]:
    return PARAMS if SETS[name]["power"] else tuple(p for p in PARAMS if p != "e_p")


# ------------------------------------------------------------------ dual numbers


class Dual:
    """Value and exact gradient (forward mode)."""

    __slots__ = ("g", "v")

    def __init__(self, v: float, g: np.ndarray) -> None:
        self.v = float(v)
        self.g = g

    @staticmethod
    def lift(x: Any, n: int) -> Dual:
        return x if isinstance(x, Dual) else Dual(float(x), np.zeros(n))

    def __add__(self, o: Any) -> Dual:
        o = Dual.lift(o, self.g.size)
        return Dual(self.v + o.v, self.g + o.g)

    __radd__ = __add__

    def __sub__(self, o: Any) -> Dual:
        o = Dual.lift(o, self.g.size)
        return Dual(self.v - o.v, self.g - o.g)

    def __rsub__(self, o: Any) -> Dual:
        return Dual.lift(o, self.g.size) - self

    def __mul__(self, o: Any) -> Dual:
        o = Dual.lift(o, self.g.size)
        return Dual(self.v * o.v, self.g * o.v + o.g * self.v)

    __rmul__ = __mul__

    def __truediv__(self, o: Any) -> Dual:
        o = Dual.lift(o, self.g.size)
        return Dual(self.v / o.v, (self.g * o.v - o.g * self.v) / (o.v * o.v))

    def __rtruediv__(self, o: Any) -> Dual:
        return Dual.lift(o, self.g.size) / self

    def __neg__(self) -> Dual:
        return Dual(-self.v, -self.g)

    def sqrt(self) -> Dual:
        r = math.sqrt(self.v)
        return Dual(r, self.g / (2.0 * r))


def _sqrt(x: Any) -> Any:
    return x.sqrt() if isinstance(x, Dual) else math.sqrt(x)


# ------------------------------------------------------------------ the static map


@dataclass(frozen=True)
class OperatingCondition:
    """One analysis point: theta in physical units (``dp_r`` in bar)."""

    theta: dict[str, float]

    def at(self, **kw: float) -> OperatingCondition:
        return OperatingCondition({**self.theta, **kw})


class _Map:
    """Residual and readings as functions of (q, theta) on floats or :class:`Dual`."""

    def __init__(self) -> None:
        nom = nominal()
        # power-basis coefficients in Q (m^3/s): convert() removes the domain/window map
        self.c = [float(v) for v in nom.head_poly.convert().coef]
        self.q_eta = nom.q_eta_3600
        self.q_max = nom.q_max_3600
        self.p0, self.q_r, self.rho_ref = nom.p0_w, nom.q_r, nom.rho_ref
        self.stages = nom.n_stages
        self.well = nominal_well_parameters()

    def poly(self, x: Any) -> Any:
        c = self.c
        return c[0] + x * (c[1] + x * (c[2] + x * c[3]))

    def parts(self, q: Any, t: dict[str, Any], n: float) -> dict[str, Any]:
        r = n / N_CURVE_RPM
        alpha, beta = 1.0 + t["a_h"], 1.0 + t["a_q"]
        x = q / (beta * r)
        h_inst = alpha * self.stages * r * r * self.poly(x)
        ratio = self.poly(x) / self.poly(self.q_eta)
        leak = t["kappa"] * beta * self.q_eta * r * _sqrt(ratio)
        qd = q - leak
        wl = self.well
        rho = wl["density"] * (1.0 + t["g_rho"])
        p_r = wl["reservoir_pa"] + t["dp_r"] * BAR_PA
        pi = wl["pi_m3s_per_pa"] * (1.0 + t["u_pi"])
        k = wl["friction_pa_per_m3s2"] * (1.0 + t["u_f"])
        p_in = p_r - qd / pi
        p_dis = wl["wellhead_pa"] + rho * G * wl["lift_m"] + k * qd * qd
        resid = (1.0 - t["w"]) * h_inst - (p_dis - p_in) / (rho * G)
        power = (
            alpha
            * beta
            * (1.0 + t["e_p"])
            * self.stages
            * r**3
            * self.p0
            * (1.0 + x / self.q_r)
            * rho
            / self.rho_ref
        )
        return {"resid": resid, "qd": qd, "p_in": p_in, "p_dis": p_dis, "power": power}

    def readings(self, q: Any, t: dict[str, Any], n: float) -> list[Any]:
        p = self.parts(q, t, n)
        day = 86400.0 / 0.158987294928  # m^3/s -> bbl/d (same constant as pumpguard.units)
        return [
            p["qd"] * day * (1.0 + t["b_flow"]),
            p["p_in"] / BAR_PA + t["b_in"],
            p["p_dis"] / BAR_PA + t["b_dis"],
            p["power"],
        ]

    def solve(self, t: dict[str, float], n: float) -> float | None:
        """Impeller flow at the operating point; None if no admissible root."""
        r = n / N_CURVE_RPM
        qmax = (1.0 + t["a_q"]) * self.q_max * r

        def g(q: float) -> float:
            return float(self.parts(q, t, n)["resid"])

        def qd(q: float) -> float:
            return float(self.parts(q, t, n)["qd"])

        lo = 0.0
        if qd(0.0) < 0:
            if qd(qmax) <= 0:
                return None
            lo = brentq(qd, 0.0, qmax, xtol=1e-16, rtol=1e-14)
        if not (g(lo) > 0 > g(qmax)):
            return None
        return float(brentq(g, lo, qmax, xtol=1e-18, rtol=4 * np.finfo(float).eps))


_MAP: _Map | None = None


def _map() -> _Map:
    global _MAP
    if _MAP is None:
        _MAP = _Map()
    return _MAP


def jacobian_rows(
    cond: OperatingCondition,
    n_rel: float,
    *,
    epoch_w0: bool = False,
    names: tuple[str, ...] = PARAMS,
) -> dict[str, Any]:
    """Readings, raw Jacobian dy/dtheta (physical units) and noise SDs at speed n_rel N_ref.

    ``epoch_w0``: the S3 commissioning epoch, evaluated at w = 0 (column w is zero).
    """
    m = _map()
    t = dict(cond.theta)
    if epoch_w0:
        t["w"] = 0.0
    n = n_rel * N_REF_RPM
    q = m.solve(t, n)
    if q is None:
        return {"feasible": False}
    k = len(names) + 1  # slot 0: q, then theta
    dt = {}
    for name in PARAMS:
        g = np.zeros(k)
        if name in names and not (epoch_w0 and name == "w"):
            g[1 + names.index(name)] = 1.0
        dt[name] = Dual(t[name], g)
    qg = np.zeros(k)
    qg[0] = 1.0
    qd = Dual(q, qg)
    parts = m.parts(qd, dt, n)
    resid = parts["resid"]
    g_q = resid.g[0]
    dq = -resid.g[1:] / g_q
    ys = m.readings(qd, dt, n)
    jac = np.array([y.g[1:] + y.g[0] * dq for y in ys])
    vals = np.array([y.v for y in ys])
    sd = np.array([0.015 * m3s_to_bpd(parts["qd"].v), 0.3, 0.3, 0.02 * vals[3]])
    # tangency scale: |dG/dq| against |dH_inst/dq| (registration 4.1)
    r = n / N_CURVE_RPM
    beta = 1.0 + t["a_q"]
    hq = Dual(q / (beta * r), np.array([1.0 / (beta * r)]))
    h_slope = abs((1.0 + t["a_h"]) * m.stages * r * r * m.poly(hq).g[0])
    return {
        "feasible": True,
        "q_imp": q,
        "q_bpd": m3s_to_bpd(parts["qd"].v),
        "y": vals,
        "jac": jac,
        "sd": sd,
        "g_q": g_q,
        "singular": abs(g_q) < 1e-9 * h_slope,
    }


def set_jacobian(cond: OperatingCondition, set_name: str) -> dict[str, Any]:
    """J~ = Sigma^-1/2 dy/dtheta diag(s) per condition block, and reading counts."""
    names = set_params(set_name)
    spec = SETS[set_name]
    rows = 4 if spec["power"] else 3
    blocks = []
    singular = False
    for c, count in spec["conditions"]:
        jr = jacobian_rows(cond, SPEED[c], epoch_w0=(c == "comm"), names=names)
        if not jr["feasible"]:
            return {"feasible": False, "condition": c}
        singular |= bool(jr["singular"])
        s = np.array([SCALES[p] for p in names])
        jt = (jr["jac"][:rows] / jr["sd"][:rows, None]) * s[None, :]
        blocks.append({"condition": c, "count": count, "jt": jt, "q_bpd": jr["q_bpd"]})
    return {
        "feasible": True,
        "singular": singular,
        "names": names,
        "blocks": blocks,
        "stacked": np.vstack([b["jt"] for b in blocks]),
    }


def local_rank(j: np.ndarray) -> dict[str, Any]:
    u, s, vt = np.linalg.svd(j)
    rank = int(np.sum(s > RANK_RTOL * s[0])) if s.size else 0
    null = vt[rank:].T if rank < vt.shape[0] else np.zeros((vt.shape[0], 0))
    return {
        "rank": rank,
        "singular_values": s.tolist(),
        "weak": [i for i, v in enumerate(s) if v / s[0] < WEAK],
        "null_basis": null.tolist(),
    }


def block_rank(j: np.ndarray, names: tuple[str, ...], cols: tuple[str, ...]) -> int:
    sub = j[:, [names.index(c) for c in cols]]
    s = np.linalg.svd(sub, compute_uv=False)
    return int(np.sum(s > RANK_RTOL * s[0])) if s.size and s[0] > 0 else 0


def fisher(sj: dict[str, Any], only: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Fisher information in normalised units (sum over readings), and the CRLB rule."""
    names = sj["names"]
    f = sum(b["count"] * b["jt"].T @ b["jt"] for b in sj["blocks"])
    if only is not None:
        ix = [names.index(c) for c in only]
        f = f[np.ix_(ix, ix)]
        names = only
    s = np.linalg.svd(f, compute_uv=False)
    rank = int(np.sum(s > RANK_RTOL * s[0]))
    out: dict[str, Any] = {
        "names": list(names),
        "rank": rank,
        "full_rank": rank == len(names),
        "eigen": s.tolist(),
    }
    if rank < len(names):
        _, _, vt = np.linalg.svd(f)
        null = vt[rank:].T
        out["null_basis"] = null.tolist()
        out["not_identifiable"] = [n for i, n in enumerate(names) if np.max(np.abs(null[i])) > 1e-6]
        out["crlb_sd"] = None
        return out
    cond_ = float(s[0] / s[-1])
    sd = np.sqrt(np.diag(np.linalg.inv(f)))
    out["cond"] = cond_
    out["crlb_sd"] = dict(zip(names, sd.tolist(), strict=True))
    out["practically_identifiable"] = [
        n for n, v in zip(names, sd, strict=True) if v <= 0.5 and cond_ < 1e8
    ]
    return out


def _resid_vec(
    cond: OperatingCondition,
    set_name: str,
    data: list[tuple[np.ndarray, np.ndarray]],
    free: tuple[str, ...],
    z: np.ndarray,
) -> np.ndarray:
    theta = dict(cond.theta)
    for name, v in zip(free, z, strict=True):
        theta[name] += v * SCALES[name]
    spec = SETS[set_name]
    rows = 4 if spec["power"] else 3
    m = _map()
    out = []
    for (c, count), y0 in zip(spec["conditions"], data, strict=True):
        t = dict(theta)
        if c == "comm":
            t["w"] = 0.0
        n = SPEED[c] * N_REF_RPM
        q = m.solve(t, n)
        if q is None:
            return np.full(rows * len(data), 1e6)
        y = np.array(m.readings(q, t, n))[:rows]
        out.append(math.sqrt(count) * (y - y0[0][:rows]) / y0[1][:rows])
    return np.concatenate(out)


def profile_likelihood(
    cond: OperatingCondition,
    set_name: str,
    param: str,
    others: tuple[str, ...] | None = None,
    grid: np.ndarray | None = None,
) -> dict[str, Any]:
    """Profile of ``param`` over truth +- 2 s (normalised grid), other parameters
    (``others``; default all) profiled out, on the expected readings at ``cond``.
    Delta log L = 0.5 min sum r^2 (truth gives 0). Flat if max Delta < 1.92."""
    names = set_params(set_name)
    others = tuple(n for n in (others if others is not None else names) if n != param)
    grid = np.linspace(-2.0, 2.0, 9) if grid is None else grid
    spec = SETS[set_name]
    data = []
    m = _map()
    for c, _count in spec["conditions"]:
        t = dict(cond.theta)
        if c == "comm":
            t["w"] = 0.0
        n = SPEED[c] * N_REF_RPM
        q = m.solve(t, n)
        if q is None:
            return {"feasible": False}
        y = np.array(m.readings(q, t, n))
        sd = np.array([0.015 * y[0] / (1.0 + t["b_flow"]), 0.3, 0.3, 0.02 * y[3]])
        data.append((y, sd))
    prof = []
    for gv in grid:
        base = cond.at(**{param: cond.theta[param] + gv * SCALES[param]})
        fun = lambda z, b=base: _resid_vec(b, set_name, data, others, z)  # noqa: E731
        sol = least_squares(
            fun,
            np.zeros(len(others)),
            method="trf",
            xtol=1e-12,
            ftol=1e-12,
            gtol=1e-12,
            max_nfev=4000,
        )
        prof.append(0.5 * float(sol.fun @ sol.fun))
    return {
        "feasible": True,
        "param": param,
        "profiled": list(others),
        "grid": grid.tolist(),
        "delta_loglik": prof,
        "max_delta": max(prof),
        "flat": max(prof) < 1.92,
    }


def analysis_points(seed: int = 20261217, n_random: int = 20) -> list[dict[str, Any]]:
    """Registration 4.1: w in {0, 0.05, 0.15} at the M0 site, plus 20 points from the M3
    ranges drawn with ``numpy.random.default_rng(20261217)``. Per random point, in this
    order: a_H, a_Q (bivariate normal, rho 0.5, |.| <= 3 sigma by redraw), e_P ~ U(0, 0.10),
    u_PI ~ N(0, 0.5), u_f ~ N(0, 0.4) (> -0.8 by redraw), dp_r = -U(0, 1.5) x 365/30 bar,
    g_rho ~ U(-0.10, 0.10), b_flow ~ N(0, 0.01), b_in, b_dis ~ N(0, 0.5), w ~ U(0, 0.15),
    kappa ~ U(0, 0.02). (The registration gives no ranges for the last five; these are the
    operational choices.)"""
    zero = dict.fromkeys(PARAMS, 0.0)
    pts = [{"label": f"M0 w={w}", "theta": {**zero, "w": w}} for w in (0.0, 0.05, 0.15)]
    rng = np.random.default_rng(seed)
    while len(pts) < 3 + n_random:
        zh, zq = rng.standard_normal(2)
        a_h, a_q = 0.10 * zh, 0.12 * (0.5 * zh + math.sqrt(0.75) * zq)
        e_p = 0.10 * rng.random()
        u_pi, u_f = 0.5 * rng.standard_normal(), 0.4 * rng.standard_normal()
        dp_r = -1.5 * rng.random() * 365 / 30
        g_rho = 0.10 * (2 * rng.random() - 1)
        b_flow, b_in, b_dis = 0.01 * rng.standard_normal(), *(0.5 * rng.standard_normal(2))
        w, kappa = 0.15 * rng.random(), 0.02 * rng.random()
        if abs(zh) > 3 or abs(0.5 * zh + math.sqrt(0.75) * zq) > 3 or u_pi <= -0.8 or u_f <= -0.8:
            continue
        pts.append(
            {
                "label": f"M3 #{len(pts) - 2}",
                "theta": {
                    "a_h": a_h,
                    "a_q": a_q,
                    "e_p": e_p,
                    "u_pi": u_pi,
                    "u_f": u_f,
                    "dp_r": dp_r,
                    "g_rho": g_rho,
                    "b_flow": b_flow,
                    "b_in": float(b_in),
                    "b_dis": float(b_dis),
                    "w": w,
                    "kappa": kappa,
                },
            }
        )
    return pts
