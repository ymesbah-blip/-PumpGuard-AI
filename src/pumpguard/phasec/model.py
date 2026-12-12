"""Nominal model and as-installed truth curves (registration sections 2 and 3.1).

The nominal model is what the frozen engines assume: the invented C0 stage
(:func:`pumpguard.synthetic_curves.illustrative_esp_with_power`, 250 stages, 3600 rpm
reference) in the invented well :func:`pumpguard.regime.illustrative_well` at 3500 rpm.

As-installed truth (mismatch parameters a_H, a_Q, e_P):

    H_inst(Q, N) = (1 + a_H) H_nom(Q / (1 + a_Q), N)
    P_inst(Q, N) = (1 + a_H)(1 + a_Q)(1 + e_P) P_nom(Q / (1 + a_Q), N)
    eta_inst     = eta_nom(Q / (1 + a_Q), N) / (1 + e_P)

Units are SI inside (m^3/s, Pa, m, W). Totals are over all stages unless "stage" is in the
name. Brake power scales with density (Phase B rule); head in metres does not.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numpy.polynomial import Polynomial

from ..regime import illustrative_well
from ..synthetic_curves import RHO_REF_KG_M3, c0_power, illustrative_esp_with_power
from ..units import BAR_PA, STANDARD_GRAVITY, m3s_to_bpd

__all__ = [
    "N_CURVE_RPM",
    "N_REF_RPM",
    "N_STAGES",
    "Q_UL_BPD",
    "AsInstalledCurve",
    "NominalModel",
    "WellState",
    "nominal",
]

N_CURVE_RPM = 3600.0
N_REF_RPM = 3500.0
N_STAGES = 250
#: Fixed underload threshold for every well (registration sections 3.2 and 3.5).
Q_UL_BPD = 469.7
G = STANDARD_GRAVITY


@dataclass(frozen=True)
class NominalModel:
    """The engines' model, as plain numbers and one polynomial."""

    head_poly: Polynomial  # stage head (m) at 3600 rpm, argument Q in m^3/s
    q_max_3600: float  # end of the curve domain at 3600 rpm (m^3/s)
    p0_w: float  # stage brake power at Q = 0, 3600 rpm, rho_ref
    q_r: float  # synthetic power reference flow (m^3/s), not a BEP
    q_eta_3600: float  # synthetic efficiency maximum at 3600 rpm (m^3/s)
    eta_max: float
    rho_ref: float = RHO_REF_KG_M3
    n_stages: int = N_STAGES

    # -- stage quantities at speed n (affinity)
    def stage_head(self, q: float | np.ndarray, n: float) -> float | np.ndarray:
        r = n / N_CURVE_RPM
        return r * r * self.head_poly(np.asarray(q) / r)

    def stage_head_slope(self, q: float, n: float) -> float:
        r = n / N_CURVE_RPM
        return float(r * self.head_poly.deriv()(q / r))

    def stage_power(self, q: float | np.ndarray, n: float) -> float | np.ndarray:
        r = n / N_CURVE_RPM
        return r**3 * self.p0_w * (1.0 + (np.asarray(q) / r) / self.q_r)

    def q_max(self, n: float) -> float:
        return self.q_max_3600 * n / N_CURVE_RPM

    def q_eta(self, n: float) -> float:
        return self.q_eta_3600 * n / N_CURVE_RPM

    @property
    def q_ref(self) -> float:
        """Degradation reference flow Q_ref = Q_eta,nom(N_ref) (m^3/s)."""
        return self.q_eta(N_REF_RPM)

    def head(self, q: float, n: float) -> float:
        return float(self.n_stages * self.stage_head(q, n))

    def efficiency(self, q: float | np.ndarray, n: float) -> float | np.ndarray:
        return self.rho_ref * G * np.asarray(q) * self.stage_head(q, n) / self.stage_power(q, n)


@lru_cache(maxsize=1)
def nominal() -> NominalModel:
    pump = illustrative_esp_with_power(N_STAGES)
    pw = c0_power()
    q_eta, eta, at_boundary = pump.efficiency_maximum()
    if at_boundary:  # pragma: no cover - registered C0 has an interior maximum
        raise RuntimeError("C0 efficiency maximum on the domain boundary")
    return NominalModel(
        head_poly=pump._poly,
        q_max_3600=float(pump.flow_m3_s[-1]),
        p0_w=float(pw.p0_w),
        q_r=float(pw.q_r_m3_s),
        q_eta_3600=float(q_eta),
        eta_max=float(eta),
    )


@dataclass(frozen=True)
class AsInstalledCurve:
    """The pump as built (section 3.1). ``a_h``, ``a_q`` > -1, ``e_p`` >= 0."""

    a_h: float = 0.0
    a_q: float = 0.0
    e_p: float = 0.0

    @property
    def nom(self) -> NominalModel:
        return nominal()

    def q_max(self, n: float) -> float:
        return (1.0 + self.a_q) * self.nom.q_max(n)

    def q_eta(self, n: float) -> float:
        return (1.0 + self.a_q) * self.nom.q_eta(n)

    def head(self, q: float | np.ndarray, n: float) -> float | np.ndarray:
        """Total head (m)."""
        return (
            (1.0 + self.a_h)
            * self.nom.n_stages
            * self.nom.stage_head(np.asarray(q) / (1.0 + self.a_q), n)
        )

    def head_slope(self, q: float, n: float) -> float:
        return (
            (1.0 + self.a_h)
            * self.nom.n_stages
            * self.nom.stage_head_slope(q / (1.0 + self.a_q), n)
            / (1.0 + self.a_q)
        )

    def power(self, q: float | np.ndarray, n: float, rho: float) -> float | np.ndarray:
        """Total brake power (W) at density ``rho``."""
        k = (1.0 + self.a_h) * (1.0 + self.a_q) * (1.0 + self.e_p)
        return (
            k
            * self.nom.n_stages
            * self.nom.stage_power(np.asarray(q) / (1.0 + self.a_q), n)
            * rho
            / self.nom.rho_ref
        )

    def efficiency(self, q: float | np.ndarray, n: float) -> float | np.ndarray:
        return self.nom.efficiency(np.asarray(q) / (1.0 + self.a_q), n) / (1.0 + self.e_p)

    # -- physical validity (section 3.1, hard requirement)
    def validity_violations(self, n_grid: int = 1001) -> list[str]:
        """H > 0 and strictly decreasing on [0, Q_max], P > 0, 0 <= eta < 1, eta(0) = 0,
        finite values, and the affinity identities between 3600 rpm and N_ref."""
        out: list[str] = []
        if not (self.a_h > -1 and self.a_q > -1 and self.e_p >= 0):
            return ["mismatch parameters outside (-1, inf) / [0, inf)"]
        n0 = N_CURVE_RPM
        q = np.linspace(0.0, self.q_max(n0), n_grid)
        h = np.asarray(self.head(q, n0))
        p = np.asarray(self.power(q, n0, self.nom.rho_ref))
        eta = np.asarray(self.efficiency(q, n0))
        if not (np.all(np.isfinite(h)) and np.all(np.isfinite(p)) and np.all(np.isfinite(eta))):
            out.append("non-finite curve value")
            return out
        # analytic: stationary points of the cubic head inside the domain
        dpoly = self.nom.head_poly.deriv()
        crit = [
            float(z.real)
            for z in np.atleast_1d(dpoly.roots())
            if abs(z.imag) <= 1e-12 and 0.0 <= float(z.real) <= self.nom.q_max_3600
        ]
        if crit:
            out.append("head has a stationary point inside the domain (not strictly decreasing)")
        if np.any(np.diff(h) >= 0):
            out.append("head not strictly decreasing on the grid")
        h_pts = [self.head(x * (1.0 + self.a_q), n0) for x in [0.0, self.nom.q_max_3600]]
        if min(np.min(h), *h_pts) <= 0:
            out.append("head <= 0 inside the domain")
        if np.any(p <= 0):
            out.append("brake power <= 0")
        if eta[0] != 0.0 or np.any(eta < 0) or np.any(eta >= 1):
            out.append("efficiency outside [0, 1) or nonzero at shutoff")
        # affinity identities at N_ref
        r = N_REF_RPM / n0
        qa = q * r
        lhs = (np.asarray(self.head(qa, N_REF_RPM)), np.asarray(self.power(qa, N_REF_RPM, 950.0)))
        rhs = (r**2 * h, r**3 * np.asarray(self.power(q, n0, 950.0)))
        for a, b, what in zip(lhs, rhs, ("head", "power"), strict=True):
            if not np.allclose(a, b, rtol=1e-12, atol=0.0):
                out.append(f"affinity identity fails for {what}")
        if not np.allclose(np.asarray(self.efficiency(qa, N_REF_RPM)), eta, rtol=1e-12, atol=1e-15):
            out.append("affinity identity fails for efficiency")
        return out


@dataclass(frozen=True)
class WellState:
    """The well on one day (single-phase liquid, linear IPR; section 3.3)."""

    reservoir_pa: float
    pi_m3s_per_pa: float
    friction_pa_per_m3s2: float
    density: float
    wellhead_pa: float
    lift_m: float

    def intake_pa(self, q: float | np.ndarray) -> float | np.ndarray:
        return self.reservoir_pa - np.asarray(q) / self.pi_m3s_per_pa

    def discharge_pa(self, q: float | np.ndarray) -> float | np.ndarray:
        return (
            self.wellhead_pa
            + self.density * G * self.lift_m
            + self.friction_pa_per_m3s2 * np.asarray(q) ** 2
        )

    def required_head(self, q: float | np.ndarray) -> float | np.ndarray:
        return (self.discharge_pa(q) - self.intake_pa(q)) / (self.density * G)


def nominal_well_parameters() -> dict[str, float]:
    w = illustrative_well()
    if w.intake_offset_pa != 0.0:  # pragma: no cover - registered well has none
        raise RuntimeError("registered well has no intake offset")
    return {
        "reservoir_pa": w.reservoir_pressure_pa,
        "pi_m3s_per_pa": w.productivity_index_m3_s_per_pa,
        "friction_pa_per_m3s2": w.friction_pa_per_m3s2,
        "density": w.density_kg_m3,
        "wellhead_pa": w.wellhead_pressure_pa,
        "lift_m": w.lift_height_m,
    }


def bpd(q_m3s: float) -> float:
    return float(m3s_to_bpd(q_m3s))


def bar(p_pa: float) -> float:
    return float(p_pa) / BAR_PA


def finite(*xs: float) -> bool:
    return all(math.isfinite(float(x)) for x in xs)
