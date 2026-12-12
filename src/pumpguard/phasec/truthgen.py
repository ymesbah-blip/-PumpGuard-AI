"""Synthetic truth generator of v0.6 Phase C (registration sections 3 and 5).

One call of :func:`generate_well` gives one well's hidden truth and its daily measurements:

* mismatch (CW1): pump a_H, a_Q, e_P; well productivity, depletion and friction; fluid
  density, drawn once per well by grade M0-M3 (section 3.3);
* hydraulic degradation (CW2): D-H1 uniform wear (historical law), D-H2 clearance leakage,
  D-H3 erosive wear coupled to the operating point (section 3.4);
* mechanical degradation: D-M1 exponential (historical), D-M2 power law, D-M3 load-coupled;
* events F1-F4, administrative censoring and numerical failures N (section 3.5);
* generation validity V1/V2 with up to 20 attempts (section 3.6);
* measurements in the frozen engines' format (:class:`pumpguard.twin.plant.Measurement`).

Daily order for day d: advance degradation from d - 1 to d, solve the operating point, check
events, and only if there is no event generate the day-d measurement.

The condition engines, the advisor and the exporters never import this module. Truth is for
scoring, for the independent verifier and for the labelled A-orc research arm only.
Everything is synthetic; nothing here describes real equipment.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Literal

import numpy as np
from scipy.optimize import brentq

from ..twin.plant import VIBRATION_FEATURE, Measurement, vibration_calibration
from ..units import BAR_PA, bpd_to_m3s, m3s_to_bpd
from .model import (
    N_CURVE_RPM,
    N_REF_RPM,
    Q_UL_BPD,
    AsInstalledCurve,
    WellState,
    nominal,
    nominal_well_parameters,
)
from .streams import WellStreams

__all__ = [
    "CELLS",
    "GRADES",
    "CellSpec",
    "Event",
    "GenerationConfig",
    "TruthParams",
    "WellRealisation",
    "apply_f3_verification",
    "draw_parameters",
    "generate_well",
    "solve_leakage",
    "solve_uniform",
]

Hydraulic = Literal["D-H1", "D-H2", "D-H3"]
Mechanical = Literal["D-M1", "D-M2", "D-M3"]

# ------------------------------------------------------------------ grades and cells

#: Section 3.3: (sigma a_H, sigma a_Q, e for e_P, sigma u_PI, d for r_d [bar/30 d],
#: sigma u_f, g for g_rho).
GRADES: dict[str, dict[str, float]] = {
    "M0": {"s_ah": 0.0, "s_aq": 0.0, "e_p": 0.0, "s_pi": 0.0, "d": 0.0, "s_f": 0.0, "g": 0.0},
    "M1": {"s_ah": 0.02, "s_aq": 0.03, "e_p": 0.015, "s_pi": 0.10, "d": 0.5, "s_f": 0.10,
           "g": 0.02},
    "M2": {"s_ah": 0.05, "s_aq": 0.06, "e_p": 0.05, "s_pi": 0.25, "d": 1.0, "s_f": 0.20,
           "g": 0.05},
    "M3": {"s_ah": 0.10, "s_aq": 0.12, "e_p": 0.10, "s_pi": 0.50, "d": 1.5, "s_f": 0.40,
           "g": 0.10},
}  # fmt: skip
RHO_AH_AQ = 0.5


@dataclass(frozen=True)
class CellSpec:
    """A cell: mismatch grades of pump, well and fluid, degradation families, population."""

    name: str
    pump: str
    well: str
    fluid: str
    hydraulic: Hydraulic | None
    mechanical: Mechanical | None

    @property
    def degrading(self) -> bool:
        return self.hydraulic is not None

    def __post_init__(self) -> None:
        for g in (self.pump, self.well, self.fluid):
            if g not in GRADES:
                raise ValueError(f"unknown grade {g!r}")
        if (self.hydraulic is None) != (self.mechanical is None):
            raise ValueError("a non-degrading cell has neither hydraulic nor mechanical family")


def _cell(name: str, p: str, w: str, f: str, h: str | None, m: str | None) -> CellSpec:
    return CellSpec(name, p, w, f, h, m)  # type: ignore[arg-type]


#: Cells of section 6.1 (definitions only; the evaluation seed mapping is not used here).
CELLS: dict[str, CellSpec] = {
    c.name: c
    for c in (
        _cell("R0", "M0", "M0", "M0", "D-H1", "D-M1"),
        _cell("P2", "M2", "M0", "M0", "D-H1", "D-M1"),
        _cell("W2", "M0", "M2", "M0", "D-H1", "D-M1"),
        _cell("F2", "M0", "M0", "M2", "D-H1", "D-M1"),
        _cell("N2", "M2", "M2", "M2", None, None),
        _cell("H3", "M0", "M0", "M0", "D-H3", "D-M1"),
        _cell("B2", "M0", "M0", "M0", "D-H1", "D-M2"),
        _cell("P1", "M1", "M0", "M0", "D-H1", "D-M1"),
        _cell("P3", "M3", "M0", "M0", "D-H1", "D-M1"),
        _cell("W1", "M0", "M1", "M0", "D-H1", "D-M1"),
        _cell("W3", "M0", "M3", "M0", "D-H1", "D-M1"),
        _cell("F1", "M0", "M0", "M1", "D-H1", "D-M1"),
        _cell("F3", "M0", "M0", "M3", "D-H1", "D-M1"),
        _cell("H2", "M0", "M0", "M0", "D-H2", "D-M1"),
        _cell("B3", "M0", "M0", "M0", "D-H1", "D-M3"),
        _cell("C2", "M2", "M2", "M2", "D-H3", "D-M3"),
        _cell("N0", "M0", "M0", "M0", None, None),
    )
}

# ------------------------------------------------------------------ configuration


@dataclass(frozen=True)
class GenerationConfig:
    """Registered constants. ``t_mon`` and ``t_truth`` are the provisional values; PC-G2
    fixes T_mon by the registered rule on development seeds only."""

    t_mon: int = 730
    t_truth: int = 2000
    speed_rpm: float = N_REF_RPM
    wear_rate_range: tuple[float, float] = (0.0001, 0.0005)
    wear_noise: float = 0.0001
    wear_cap: float = 0.59
    onset_mean_days: float = 500.0
    growth_range: tuple[float, float] = (0.015, 0.045)
    b0: float = 0.05
    failure_severity: float = 1.0
    m2_exponent: float = 1.5
    m3_beta: float = 4.0
    q_ul_bpd: float = Q_UL_BPD
    low_intake_bar: float = 5.0
    depletion_floor_bar: float = 50.0
    max_attempts: int = 20
    leak_grid: int = 2001
    match_bracket: tuple[float, float] = (0.0, 0.01)
    match_days: int = 365

    def __post_init__(self) -> None:
        if self.t_truth < self.t_mon + 365:
            raise ValueError("T_truth >= T_mon + 365 must hold (section 3.5)")


# ------------------------------------------------------------------ parameters


@dataclass(frozen=True)
class TruthParams:
    """One well's hidden parameters (drawn once; derived matching values included)."""

    a_h: float
    a_q: float
    e_p: float
    u_pi: float
    r_d_bar_per_30d: float
    u_f: float
    g_rho: float
    wear_rate: float
    onset_day: float
    growth: float
    r_l: float | None = None  # D-H2 leakage rate per day
    k_e: float | None = None  # D-H3 erosion coefficient per day
    m2_c: float | None = None  # D-M2 coefficient


def draw_parameters(rng: np.random.Generator, cell: CellSpec, cfg: GenerationConfig) -> TruthParams:
    """Substream 1 draws, always in this order and always all of them (the layout is the
    same for every cell, so a seed ID gives common random numbers across cells):
    z_H, z_Q, u_eP, z_PI, u_rd, z_f, u_rho, u_rw, e_on (standard exponential), u_lambda."""
    pg, wg, fg = GRADES[cell.pump], GRADES[cell.well], GRADES[cell.fluid]
    z_h, z_q = (float(v) for v in rng.standard_normal(2))
    u_ep = float(rng.random())
    z_pi = float(rng.standard_normal())
    u_rd = float(rng.random())
    z_f = float(rng.standard_normal())
    u_rho = float(rng.random())
    u_rw = float(rng.random())
    e_on = float(rng.standard_exponential())
    u_lam = float(rng.random())
    a_h = pg["s_ah"] * z_h
    a_q = pg["s_aq"] * (RHO_AH_AQ * z_h + math.sqrt(1.0 - RHO_AH_AQ**2) * z_q)
    lo, hi = cfg.wear_rate_range
    glo, ghi = cfg.growth_range
    return TruthParams(
        a_h=a_h,
        a_q=a_q,
        e_p=pg["e_p"] * u_ep,
        u_pi=wg["s_pi"] * z_pi,
        r_d_bar_per_30d=wg["d"] * u_rd,
        u_f=wg["s_f"] * z_f,
        g_rho=fg["g"] * (2.0 * u_rho - 1.0),
        wear_rate=lo + (hi - lo) * u_rw,
        onset_day=cfg.onset_mean_days * e_on,
        growth=glo + (ghi - glo) * u_lam,
    )


def _bounds_violation(p: TruthParams, cell: CellSpec) -> str | None:
    pg, wg = GRADES[cell.pump], GRADES[cell.well]
    if abs(p.a_h) > 3 * pg["s_ah"]:
        return "|a_H| > 3 sigma"
    if abs(p.a_q) > 3 * pg["s_aq"]:
        return "|a_Q| > 3 sigma"
    if not p.u_pi > -0.8:
        return "u_PI <= -0.8"
    if not p.u_f > -0.8:
        return "u_f <= -0.8"
    if wg["s_pi"] == 0 and p.u_pi != 0:  # pragma: no cover - by construction
        return "u_PI nonzero at M0"
    return None


# ------------------------------------------------------------------ well over time


def well_on_day(p: TruthParams, day: int, cfg: GenerationConfig) -> WellState:
    """Section 3.3: depletion with a 50 bar floor; density ramps to T_mon, then constant."""
    nom = nominal_well_parameters()
    p_r = max(
        nom["reservoir_pa"] - p.r_d_bar_per_30d * BAR_PA * day / 30.0,
        cfg.depletion_floor_bar * BAR_PA,
    )
    rho = nom["density"] * (1.0 + p.g_rho * min(day, cfg.t_mon) / cfg.t_mon)
    return WellState(
        reservoir_pa=p_r,
        pi_m3s_per_pa=nom["pi_m3s_per_pa"] * (1.0 + p.u_pi),
        friction_pa_per_m3s2=nom["friction_pa_per_m3s2"] * (1.0 + p.u_f),
        density=rho,
        wellhead_pa=nom["wellhead_pa"],
        lift_m=nom["lift_m"],
    )


# ------------------------------------------------------------------ operating points


class NumericalFailure(RuntimeError):
    """Outcome N: a solver did not converge or a value was not finite (section 3.5)."""


@dataclass(frozen=True)
class OperatingPoint:
    """``q`` delivered flow, ``q_imp`` impeller flow (= q except under D-H2), ``head``
    the delivered head (m)."""

    q: float
    q_imp: float
    head: float


@dataclass(frozen=True)
class NoOperatingPoint:
    """Demonstrated absence on the admissible domain (provisional F3; the independent
    verifier confirms the end values in 50-digit arithmetic)."""

    reason: str
    g_low: float
    g_high: float


def _brent(f: Any, a: float, b: float) -> float:
    root, res = brentq(f, a, b, xtol=1e-22, rtol=1e-12, maxiter=300, full_output=True, disp=False)
    if not res.converged or not math.isfinite(root):
        raise NumericalFailure(f"Brent did not converge on [{a!r}, {b!r}]")
    return float(root)


def solve_uniform(
    curve: AsInstalledCurve, factor: float, well: WellState, n: float
) -> OperatingPoint | NoOperatingPoint:
    """Root of G(Q) = factor H_inst(Q) - H_sys(Q) on [0, Q_max,inst(N)].

    G is strictly decreasing (H_inst strictly decreasing by V1, H_sys increasing), so there
    is a root iff G(0) >= 0 >= G(Q_max)."""

    def g(q: float) -> float:
        return float(factor * curve.head(q, n) - well.required_head(q))

    hi = curve.q_max(n)
    g0, g1 = g(0.0), g(hi)
    if not (math.isfinite(g0) and math.isfinite(g1)):
        raise NumericalFailure("non-finite G at the domain ends")
    if g0 < 0:
        return NoOperatingPoint("pump cannot lift at zero flow", g0, g1)
    if g1 > 0:
        return NoOperatingPoint("required head below pump head at the curve end", g0, g1)
    if g0 == 0:
        q = 0.0
    elif g1 == 0:
        q = hi
    else:
        q = _brent(g, 0.0, hi)
    return OperatingPoint(q, q, float(factor * curve.head(q, n)))


def _leak(curve: AsInstalledCurve, kappa: float, n: float) -> Any:
    q_eta = curve.q_eta(n)
    h_eta = float(curve.head(q_eta, n))

    def leak(qi: Any) -> Any:
        return kappa * q_eta * np.sqrt(np.asarray(curve.head(qi, n)) / h_eta)

    return leak


def _admissible_low(curve: AsInstalledCurve, kappa: float, n: float) -> float | None:
    """Smallest impeller flow with delivered flow >= 0, or None if none on the domain."""
    if kappa == 0:
        return 0.0
    leak = _leak(curve, kappa, n)
    hi = curve.q_max(n)

    def d(qi: float) -> float:
        return float(qi - leak(qi))

    if d(hi) < 0:
        return None
    return _brent(d, 0.0, hi)


def solve_leakage(
    curve: AsInstalledCurve,
    kappa: float,
    well: WellState,
    n: float,
    prev_q_imp: float | None,
    grid: int = 2001,
) -> OperatingPoint | NoOperatingPoint:
    """D-H2 operating point (section 3.4): grid bracketing on 2,001 points, then Brent.

    Day 0 (``prev_q_imp`` None): the stable crossing (dG/dQ_imp < 0) with the largest
    delivered flow. Later days: the root nearest the previous day's impeller flow."""
    leak = _leak(curve, kappa, n)
    lo = _admissible_low(curve, kappa, n)
    hi = curve.q_max(n)
    if lo is None:
        return NoOperatingPoint("delivered flow < 0 on the whole domain", math.nan, math.nan)

    def g(qi: Any) -> Any:
        q = np.maximum(np.asarray(qi) - leak(qi), 0.0)
        return np.asarray(curve.head(qi, n)) - np.asarray(well.required_head(q))

    x = np.linspace(lo, hi, grid)
    gx = g(x)
    if not np.all(np.isfinite(gx)):
        raise NumericalFailure("non-finite G on the D-H2 grid")
    roots: list[tuple[float, bool]] = []  # (q_imp, decreasing crossing)
    for i in range(grid - 1):
        a, b = float(gx[i]), float(gx[i + 1])
        if a == 0.0:
            roots.append((float(x[i]), b < 0))
        elif a * b < 0:
            r = _brent(lambda v: float(g(v)), float(x[i]), float(x[i + 1]))
            roots.append((r, b < a))
    if gx[-1] == 0.0:
        roots.append((float(x[-1]), True))
    if prev_q_imp is None:
        roots = [r for r in roots if r[1]]
    if not roots:
        return NoOperatingPoint("no admissible root of G", float(gx[0]), float(gx[-1]))
    if prev_q_imp is None:
        qi = max(roots, key=lambda r: r[0] - float(leak(r[0])))[0]
    else:
        qi = min(roots, key=lambda r: abs(r[0] - prev_q_imp))[0]
    q = max(qi - float(leak(qi)), 0.0)
    return OperatingPoint(q, qi, float(curve.head(qi, n)))


def leakage_w_ref(curve: AsInstalledCurve, kappa: float) -> float | None:
    """w_ref under D-H2: Q_imp at delivered Q_ref (N_ref), then 1 - H(Q_imp)/H(Q_ref).
    ``None`` when the degraded curve cannot deliver Q_ref (not evaluable)."""
    n = N_REF_RPM
    q_ref = nominal().q_ref
    if kappa == 0:
        return 0.0
    leak = _leak(curve, kappa, n)
    hi = curve.q_max(n)

    def d(qi: float) -> float:
        return float(qi - leak(qi)) - q_ref

    if d(hi) < 0:
        return None
    qi = _brent(d, 0.0, hi)
    return 1.0 - float(curve.head(qi, n)) / float(curve.head(q_ref, n))


# ------------------------------------------------------------------ matching (V1 on failure)


def _bisect(f: Any, lo: float, hi: float, tol: float = 1e-12) -> float | None:
    """Root of an increasing f on [lo, hi]; f may return +inf beyond its domain.
    None if there is no root in the bracket or no convergence."""
    f_lo, f_hi = f(lo), f(hi)
    if not f_lo < 0 or f_hi < 0:
        return None
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if math.isfinite(fm) and abs(fm) <= tol:
            return mid
        if fm < 0:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 0.0 or mid in (lo, hi) and hi == np.nextafter(lo, np.inf):
            break
    fm = f(0.5 * (lo + hi))
    return 0.5 * (lo + hi) if math.isfinite(fm) and abs(fm) <= tol else None


def match_leakage(curve: AsInstalledCurve, target: float, cfg: GenerationConfig) -> float | None:
    """r_L with w_ref(365) = target (the deterministic D-H1 value r_w * 365)."""
    days = cfg.match_days

    def f(r: float) -> float:
        w = leakage_w_ref(curve, r * days)
        return math.inf if w is None else w - target

    return _bisect(f, *cfg.match_bracket)


def erosive_path(k_e: float, cfg: GenerationConfig) -> float | None:
    """Deterministic D-H3 path on the nominal pump and nominal well (M0), no event checks.
    Returns w(match_days) or None when the path loses its operating point."""
    nom = nominal()
    curve = AsInstalledCurve()
    well = well_on_day(TruthParams(0, 0, 0, 0, 0, 0, 0, 0, 0, 0.03), 0, cfg)
    n = cfg.speed_rpm
    x_eta = nom.q_eta_3600
    w = 0.0
    for _ in range(cfg.match_days):
        op = solve_uniform(curve, 1.0 - w, well, n)
        if isinstance(op, NoOperatingPoint):
            return None
        x = op.q * N_CURVE_RPM / n
        w = min(w + k_e * (x / x_eta) ** 3, cfg.wear_cap)
    return w


def match_erosion(target: float, cfg: GenerationConfig) -> float | None:
    def f(k: float) -> float:
        w = erosive_path(k, cfg)
        return math.inf if w is None else w - target

    return _bisect(f, *cfg.match_bracket)


def m2_coefficient(growth: float, cfg: GenerationConfig) -> float:
    """C = lambda (b0^(1-m) - 1) / ((m - 1) ln(1/b0)): same continuous time to failure."""
    m, b0 = cfg.m2_exponent, cfg.b0
    return float(growth * (b0 ** (1 - m) - 1) / ((m - 1) * math.log(1 / b0)))


# ------------------------------------------------------------------ outputs


@dataclass(frozen=True)
class Event:
    """Event day and every cause that holds on it (F1-F4). ``primary`` follows the
    single-cause precedence F3 > F1 > F4 > F2."""

    day: int
    causes: tuple[str, ...]

    @property
    def primary(self) -> str:
        for c in ("F3", "F1", "F4", "F2"):
            if c in self.causes:
                return c
        raise ValueError("event without a cause")  # pragma: no cover


TRUTH_FIELDS = (
    "day", "w", "kappa", "b", "q_bpd", "q_imp_bpd", "intake_bar", "discharge_bar",
    "reservoir_bar", "density", "head_m", "power_w", "eta", "w_ref", "delta_op", "d_tot",
)  # fmt: skip


@dataclass(frozen=True)
class WellRealisation:
    """One generated well. ``status`` is ``valid`` (event or censored), ``generation_failure``
    (20 rejected attempts) or ``numerical_failure`` (outcome N, never an event)."""

    well_seed_id: int
    cell: str
    stream_label: str
    status: Literal["valid", "generation_failure", "numerical_failure"]
    rejections: tuple[tuple[int, str, str], ...]  # (attempt, V1|V2, reason)
    params: TruthParams | None
    delta_ref: float | None
    truth: dict[str, np.ndarray] = field(default_factory=dict, repr=False)
    event: Event | None = None
    numerical_failure: dict[str, Any] | None = None
    measurements: tuple[Measurement, ...] = field(default=(), repr=False)
    config: GenerationConfig = field(default_factory=GenerationConfig, repr=False)
    measure_until: int = 730

    @property
    def attempts_used(self) -> int:
        return len(self.rejections) + (0 if self.status == "generation_failure" else 1)

    @property
    def censored(self) -> bool:
        return self.status == "valid" and self.event is None

    def summary(self) -> dict[str, Any]:
        """Truth summary (JSON-friendly); for archives and the verifier, never an engine."""
        return {
            "well_seed_id": self.well_seed_id,
            "cell": self.cell,
            "status": self.status,
            "rejections": [list(r) for r in self.rejections],
            "params": None if self.params is None else asdict(self.params),
            "delta_ref": self.delta_ref,
            "event": None
            if self.event is None
            else {
                "day": self.event.day,
                "causes": list(self.event.causes),
                "primary": self.event.primary,
            },
            "numerical_failure": self.numerical_failure,
            "n_measurements": len(self.measurements),
            "measure_until": self.measure_until,
        }


# ------------------------------------------------------------------ generation


def _validate_attempt(
    p: TruthParams, cell: CellSpec, cfg: GenerationConfig
) -> tuple[TruthParams | None, str | None, str | None]:
    """Returns (params with matching values, rejection code, reason)."""
    why = _bounds_violation(p, cell)
    if why:
        return None, "V1", why
    curve = AsInstalledCurve(p.a_h, p.a_q, p.e_p)
    bad = curve.validity_violations()
    if bad:
        return None, "V1", "; ".join(bad)
    # V2: initial state
    nom = nominal()
    if nom.q_ref > curve.q_max(N_REF_RPM):
        return None, "V2", "Q_ref outside the as-installed curve domain"
    well0 = well_on_day(p, 0, cfg)
    op = solve_uniform(curve, 1.0, well0, cfg.speed_rpm)
    if isinstance(op, NoOperatingPoint):
        return None, "V2", f"no admissible day-0 operating point ({op.reason})"
    if m3s_to_bpd(op.q) < cfg.q_ul_bpd:
        return None, "V2", "initial flow below Q_UL"
    if float(well0.intake_pa(op.q)) / BAR_PA < cfg.low_intake_bar:
        return None, "V2", "initial intake pressure below 5 bar"
    # matching (V1 on failure)
    target = p.wear_rate * cfg.match_days
    r_l = k_e = c2 = None
    if cell.hydraulic == "D-H2":
        r_l = match_leakage(curve, target, cfg)
        if r_l is None:
            return None, "V1", "D-H2 severity matching failed"
    elif cell.hydraulic == "D-H3":
        k_e = match_erosion(target, cfg)
        if k_e is None:
            return None, "V1", "D-H3 severity matching failed"
    if cell.mechanical == "D-M2":
        c2 = m2_coefficient(p.growth, cfg)
    return TruthParams(**{**asdict(p), "r_l": r_l, "k_e": k_e, "m2_c": c2}), None, None


def _delta(curve: AsInstalledCurve, q: float, n: float, head: float) -> float | None:
    nom = nominal()
    if q > nom.q_max(n) * (1 + 1e-12):
        return None  # outside the nominal curve: not evaluable, never extrapolated
    return 1.0 - head / nom.head(q, n)


def generate_well(
    streams: WellStreams,
    cell: str | CellSpec,
    cfg: GenerationConfig | None = None,
    *,
    measure_until: int | None = None,
) -> WellRealisation:
    """Generate one well (registration sections 3 and 5).

    ``measure_until`` (default T_mon) is the last day with a measurement; truth runs to
    T_truth or the event, whichever is first.
    """
    cfg = cfg or GenerationConfig()
    spec = CELLS[cell] if isinstance(cell, str) else cell
    last_measure = cfg.t_mon if measure_until is None else int(measure_until)
    rejections: list[tuple[int, str, str]] = []
    params: TruthParams | None = None
    for attempt in range(cfg.max_attempts):
        raw = draw_parameters(streams.generator("truth", attempt), spec, cfg)
        try:
            params, code, why = _validate_attempt(raw, spec, cfg)
        except NumericalFailure as exc:  # a solver failure during validation: reject, count
            params, code, why = None, "V1", f"numerical failure in validation: {exc}"
        if params is not None:
            break
        rejections.append((attempt, str(code), str(why)))
    if params is None:
        return WellRealisation(
            streams.well_seed_id, spec.name, streams.label, "generation_failure",
            tuple(rejections), None, None, config=cfg, measure_until=last_measure,
        )  # fmt: skip

    curve = AsInstalledCurve(params.a_h, params.a_q, params.e_p)
    nom = nominal()
    n = cfg.speed_rpm
    q_ref = nom.q_ref
    delta_ref = 1.0 - float(curve.head(q_ref, N_REF_RPM)) / nom.head(q_ref, N_REF_RPM)
    x_eta = curve.q_eta(N_CURVE_RPM)  # speed-normalised as-installed BEP
    z_wear = streams.generator("degradation").standard_normal(cfg.t_truth)
    z_sens = streams.generator("sensor").standard_normal((cfg.t_truth, 3))
    z_vib = streams.generator("vibration").standard_normal(cfg.t_truth)
    cal = vibration_calibration(n, 7)
    b_cal_max = float(cal.severity[-1])

    rows: dict[str, list[float | None]] = {k: [] for k in TRUTH_FIELDS}
    measurements: list[Measurement] = []
    w = 0.0
    b = 0.0
    onset_seen: int | None = None
    kappa = 0.0
    prev_qi: float | None = None
    x_prev = 0.0
    event: Event | None = None
    failure: dict[str, Any] | None = None

    def record(day: int, op: OperatingPoint | None, well: WellState) -> None:
        if op is None:
            vals: dict[str, Any] = dict.fromkeys(TRUTH_FIELDS)
        else:
            q_used = op.q_imp if spec.hydraulic == "D-H2" else op.q
            power = float(curve.power(q_used, n, well.density))
            eta = well.density * 9.80665 * op.q * op.head / power
            w_ref = leakage_w_ref(curve, kappa) if spec.hydraulic == "D-H2" else w
            vals = {
                "q_bpd": m3s_to_bpd(op.q),
                "q_imp_bpd": m3s_to_bpd(op.q_imp),
                "intake_bar": float(well.intake_pa(op.q)) / BAR_PA,
                "discharge_bar": float(well.discharge_pa(op.q)) / BAR_PA,
                "head_m": op.head,
                "power_w": power,
                "eta": eta,
                "w_ref": w_ref,
                "delta_op": _delta(curve, op.q, n, float(curve.head(op.q, n))),
                "d_tot": _delta(curve, op.q, n, op.head),
            }
            if not (op.head > 0 and power > 0 and 0 <= eta < 1 and math.isfinite(eta)):
                raise NumericalFailure(f"physical validity fails at the operating point on {day}")
        vals.update(day=day, w=w, kappa=kappa, b=b, reservoir_bar=well.reservoir_pa / BAR_PA,
                    density=well.density)  # fmt: skip
        for k in TRUTH_FIELDS:
            rows[k].append(vals[k])

    try:
        well = well_on_day(params, 0, cfg)
        op0 = (
            solve_leakage(curve, 0.0, well, n, None, cfg.leak_grid)
            if spec.hydraulic == "D-H2"
            else solve_uniform(curve, 1.0, well, n)
        )
        if isinstance(op0, NoOperatingPoint):  # pragma: no cover - excluded by V2
            raise NumericalFailure("day-0 operating point vanished after V2")
        prev_qi = op0.q_imp
        x_prev = op0.q * N_CURVE_RPM / n
        record(0, op0, well)
        for day in range(1, cfg.t_truth + 1):
            # 1. advance degradation d-1 -> d
            if spec.hydraulic == "D-H1":
                step = params.wear_rate + cfg.wear_noise * float(z_wear[day - 1])
                w = min(w + max(step, 0.0), cfg.wear_cap)
            elif spec.hydraulic == "D-H3":
                assert params.k_e is not None
                w = min(w + params.k_e * (x_prev / x_eta) ** 3, cfg.wear_cap)
            elif spec.hydraulic == "D-H2":
                assert params.r_l is not None
                kappa = params.r_l * day
            if spec.mechanical is not None:
                if onset_seen is None:
                    if day >= params.onset_day:
                        onset_seen, b = day, cfg.b0
                elif spec.mechanical == "D-M1":
                    b *= math.exp(params.growth)
                elif spec.mechanical == "D-M3":
                    ratio = x_prev / x_eta
                    b *= math.exp(params.growth * (1 + cfg.m3_beta * (ratio - 1) ** 2))
                else:  # D-M2 closed form, tau = days since onset
                    assert params.m2_c is not None
                    m, tau = cfg.m2_exponent, day - onset_seen
                    base = cfg.b0 ** (1 - m) - params.m2_c * (m - 1) * tau
                    b = math.inf if base <= 0 else base ** (1 / (1 - m))
            # 2. operating point
            well = well_on_day(params, day, cfg)
            if spec.hydraulic == "D-H2":
                op = solve_leakage(curve, kappa, well, n, prev_qi, cfg.leak_grid)
            else:
                op = solve_uniform(curve, 1.0 - w, well, n)
            # 3. events
            causes: list[str] = []
            if isinstance(op, NoOperatingPoint):
                causes.append("F3")
            if b >= cfg.failure_severity:
                causes.append("F1")
            if isinstance(op, OperatingPoint):
                if float(well.intake_pa(op.q)) / BAR_PA < cfg.low_intake_bar:
                    causes.append("F4")
                if m3s_to_bpd(op.q) < cfg.q_ul_bpd:
                    causes.append("F2")
            record(day, op if isinstance(op, OperatingPoint) else None, well)
            if causes:
                event = Event(day, tuple(causes))
                break
            assert isinstance(op, OperatingPoint)
            prev_qi = op.q_imp
            x_prev = op.q * N_CURVE_RPM / n
            # 4. measurement
            if day <= last_measure:
                measurements.append(_measure(day, op, well, b, cal, b_cal_max, z_sens, z_vib))
    except NumericalFailure as exc:
        failure = {"day": len(rows["day"]), "diagnostic": str(exc)}

    truth = {k: np.array([np.nan if v is None else v for v in rows[k]], dtype=np.float64)
             for k in TRUTH_FIELDS}  # fmt: skip
    return WellRealisation(
        well_seed_id=streams.well_seed_id,
        cell=spec.name,
        stream_label=streams.label,
        status="numerical_failure" if failure else "valid",
        rejections=tuple(rejections),
        params=params,
        delta_ref=delta_ref,
        truth=truth,
        event=None if failure else event,
        numerical_failure=failure,
        measurements=tuple(measurements),
        config=cfg,
        measure_until=last_measure,
    )


def _measure(
    day: int,
    op: OperatingPoint,
    well: WellState,
    b: float,
    cal: Any,
    b_cal_max: float,
    z_sens: np.ndarray,
    z_vib: np.ndarray,
) -> Measurement:
    """Day-d readings: flow 1.5 % relative, gauges 0.3 bar, vibration surrogate."""
    z = z_sens[day - 1]
    q = m3s_to_bpd(op.q)
    flow = q * (1 + 0.015 * float(z[0]))
    intake = float(well.intake_pa(op.q)) / BAR_PA + 0.3 * float(z[1])
    discharge = float(well.discharge_pa(op.q)) / BAR_PA + 0.3 * float(z[2])
    b_eff = min(b, b_cal_max)
    vib = float(cal.mean_at(b_eff)) + cal.std_at(b_eff) * float(z_vib[day - 1])
    return Measurement(
        day=day,
        running=True,
        flow_bpd=max(flow, 0.0),
        intake_bar=intake,
        discharge_bar=discharge,
        vibration=vib,
        vibration_features={VIBRATION_FEATURE: vib},
    )


def q_ref_bpd() -> float:
    return m3s_to_bpd(nominal().q_ref)


def q_ul_m3s() -> float:
    return bpd_to_m3s(Q_UL_BPD)


def apply_f3_verification(r: WellRealisation, confirmed: bool | None) -> WellRealisation:
    """Registration 3.4/3.5: F3 is a physical event only if the independent verifier
    confirms the absence of an operating point. An unconfirmed F3 (``confirmed`` False or
    None, i.e. disagreement or no verdict) becomes outcome N: excluded, counted, never an
    event and never a well without false alerts. Other wells are returned unchanged."""
    if r.event is None or "F3" not in r.event.causes or confirmed:
        return r
    return replace(
        r,
        status="numerical_failure",
        event=None,
        numerical_failure={
            "day": r.event.day,
            "diagnostic": "F3 not confirmed by the independent verifier (outcome N)",
            "provisional_causes": list(r.event.causes),
        },
    )


def _clean(v: float) -> float | None:
    v = float(v)
    return v if math.isfinite(v) else None


def export_document(realisations: list[WellRealisation]) -> dict[str, Any]:
    """Truth export for the independent verifier and the archive (never an engine input).

    Holds the generator's nominal values, the configuration, the vibration calibration
    table (as data), and per well: parameters, rejections, event, status, the daily truth
    trajectory and the measurements. Non-finite values are written as null.
    """
    cfg = realisations[0].config if realisations else GenerationConfig()
    nom = nominal()
    cal = vibration_calibration(cfg.speed_rpm, 7)
    wells = []
    for r in realisations:
        rec = r.summary()
        rec["truth"] = {k: [_clean(x) for x in v] for k, v in r.truth.items()}
        rec["measurements"] = [
            {"day": m.day, "flow_bpd": m.flow_bpd, "intake_bar": m.intake_bar,
             "discharge_bar": m.discharge_bar, "vibration": m.vibration}
            for m in r.measurements
        ]  # fmt: skip
        wells.append(rec)
    return {
        "note": "Synthetic Phase C truth (development seeds only). Not equipment data.",
        "nominal": {
            "q_eta_3600_bpd": m3s_to_bpd(nom.q_eta_3600),
            "q_ref_bpd": m3s_to_bpd(nom.q_ref),
            "p0_w": nom.p0_w,
            "eta_max": nom.eta_max,
            "q_ul_bpd": cfg.q_ul_bpd,
        },
        "config": asdict(cfg),
        "calibration": {
            "severity": [float(x) for x in cal.severity],
            "mean": [float(x) for x in cal.mean],
            "std": [float(x) for x in cal.std],
        },
        "wells": wells,
    }
