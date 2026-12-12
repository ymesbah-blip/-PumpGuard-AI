"""Synthetic stage curves of the v0.6 Phase B generic registration (PB-G0a section 3).

Two independent sources, neither derived from manufacturer data:

* **C1**, a parametric family of 200 curves drawn with ``PCG64(20261213)``
  (head ``H = H_ref (1 + a x - b x^2)``, brake power ``P = P0 (1 + c x)``, ``x = Q / Q_ref``);
* **C0**, the existing invented stage :func:`pumpguard.regime.illustrative_esp` (commit
  84c58d0), given a synthetic brake-power law ``P = P0 (1 + Q / Q_r)`` with ``eta_max = 0.60``.

The efficiency maximum is an output of each curve (the global maximum of
``s(x) = x h(x) / (1 + c x)``); it is never called a BEP. No curve is rejected, redrawn or
tuned. These equations are exact as written; they are illustrations, not equipment.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .hydraulics import PumpCurve
from .regime import illustrative_esp
from .units import STANDARD_GRAVITY, bpd_to_m3s

__all__ = [
    "C0_ETA_MAX",
    "C1_SEED",
    "C1_SIZE",
    "F_REF_HZ",
    "H_REF_M",
    "N_REF_RPM",
    "Q_REF_M3_S",
    "RHO_REF_KG_M3",
    "C0Power",
    "C1Params",
    "c0_power",
    "c0_reference_flow_m3_s",
    "c1_from_shape",
    "c1_pump_curve",
    "generate_c1",
    "illustrative_esp_with_power",
    "s_maximum",
]

#: Reference scales of C1 (generic, arbitrary).
Q_REF_M3_S = 1.0e-3
H_REF_M = 10.0
N_REF_RPM = 3000.0
F_REF_HZ = 50.0
RHO_REF_KG_M3 = 1000.0
#: Registered RNG seed and suite size.
C1_SEED = 20261213
C1_SIZE = 200
#: C0 synthetic efficiency maximum and power slope (P = P0 (1 + C0_POWER_SLOPE Q / Q_r)).
C0_ETA_MAX = 0.60
C0_POWER_SLOPE = 1.0
#: Grid points used to hand a C1 curve to :class:`PumpCurve` (exact low-degree fits).
C1_FIT_POINTS = 11
#: Imaginary-part filter for the eigenvalue roots of the stationarity polynomial.
_IMAG_TOL = 1e-12


def s_maximum(
    head_coefficients: tuple[float, ...], c: float, x_max: float
) -> tuple[float, float, bool]:
    """Global maximum of ``s(x) = x h(x) / (1 + c x)`` on ``[0, x_max]``.

    ``head_coefficients`` are ``h``'s power-series coefficients in ``x``. The candidates are
    the real roots in ``(0, x_max)`` of ``(h + x h')(1 + c x) - c x h`` (the numerator of
    ``s'``), found as companion-matrix eigenvalues with ``|Im| <= 1e-12``, plus ``x_max``.
    Returns ``(x_hat, s_max, at_boundary)``.
    """
    h = np.polynomial.Polynomial(head_coefficients)
    x = np.polynomial.Polynomial([0.0, 1.0])
    lin = np.polynomial.Polynomial([1.0, c])
    numerator = (h + x * h.deriv()) * lin - c * x * h
    coef = numerator.coef
    candidates = [float(x_max)]
    if numerator.degree() >= 1:
        for z in np.roots(coef[::-1]):
            if abs(z.imag) <= _IMAG_TOL and 0.0 < z.real < x_max:
                candidates.append(float(z.real))

    def s(xv: float) -> float:
        return float(xv * h(xv) / (1.0 + c * xv))

    values = [s(xc) for xc in candidates]
    k = int(np.argmax(values))
    return candidates[k], values[k], k == 0


@dataclass(frozen=True)
class C1Params:
    """One C1 curve: drawn parameters, derived parameters and flags (SI units)."""

    index: int
    x_max: float
    a: float
    c: float
    eta_max: float
    b: float
    x_hat: float
    s_max: float
    p0_w: float
    eta_max_at_boundary: bool

    @property
    def flags(self) -> tuple[str, ...]:
        return ("eta_max_at_boundary",) if self.eta_max_at_boundary else ()

    # analytic reference values (stage, reference speed and density)
    def head_m(self, flow_m3_s: float) -> float:
        x = flow_m3_s / Q_REF_M3_S
        return H_REF_M * (1.0 + self.a * x - self.b * x * x)

    def power_w(self, flow_m3_s: float) -> float:
        return self.p0_w * (1.0 + self.c * flow_m3_s / Q_REF_M3_S)

    def efficiency(self, flow_m3_s: float) -> float:
        return (
            RHO_REF_KG_M3
            * STANDARD_GRAVITY
            * flow_m3_s
            * self.head_m(flow_m3_s)
            / self.power_w(flow_m3_s)
        )


def c1_from_shape(
    index: int, x_max: float, a: float, c: float, eta_max: float, b: float | None = None
) -> C1Params:
    """Derive b (endpoint rule h(x_max) = 0.1 unless given), the s maximum and P0."""
    if b is None:
        b = (0.9 + a * x_max) / (x_max * x_max)
    x_hat, s_max, at_boundary = s_maximum((1.0, a, -b), c, x_max)
    p0 = RHO_REF_KG_M3 * STANDARD_GRAVITY * Q_REF_M3_S * H_REF_M * s_max / eta_max
    return C1Params(index, x_max, a, c, eta_max, b, x_hat, s_max, p0, at_boundary)


def generate_c1(n: int = C1_SIZE, seed: int = C1_SEED) -> list[C1Params]:
    """The registered C1 suite: one RNG, scalar draws in the order x_max, a, c, eta_max."""
    rng = np.random.Generator(np.random.PCG64(seed))
    out = []
    for i in range(n):
        x_max = float(rng.uniform(1.5, 3.0))
        a = float(rng.uniform(-0.3, 0.3))
        c = float(rng.uniform(0.2, 2.0))
        eta_max = float(rng.uniform(0.30, 0.80))
        out.append(c1_from_shape(i, x_max, a, c, eta_max))
    return out


def c1_pump_curve(
    params: C1Params,
    *,
    n_stages: int = 1,
    p0_w: float | None = None,
    head_coefficients: tuple[float, ...] | None = None,
    power_slope: float | None = None,
) -> PumpCurve:
    """Hand a C1 curve to :class:`PumpCurve` (head degree 2, power degree 1, exact fits).

    ``p0_w``, ``head_coefficients`` (``h`` in ``x``) and ``power_slope`` override the curve
    for the registered validity cases V1 to V3. Construction runs the validity checks and
    raises :class:`pumpguard.hydraulics.InvalidCurveError` for an invalid curve.
    """
    x = np.linspace(0.0, params.x_max, C1_FIT_POINTS)
    h_coef = head_coefficients if head_coefficients is not None else (1.0, params.a, -params.b)
    h = np.polynomial.Polynomial(h_coef)(x)
    p0 = params.p0_w if p0_w is None else p0_w
    slope = params.c if power_slope is None else power_slope
    return PumpCurve(
        flow_m3_s=tuple(float(v) for v in Q_REF_M3_S * x),
        head_m_per_stage=tuple(float(v) for v in H_REF_M * h),
        reference_speed_rpm=N_REF_RPM,
        n_stages=n_stages,
        degree=len(h_coef) - 1 if len(h_coef) > 1 else 1,
        power_w_per_stage=tuple(float(p0 * (1.0 + slope * v)) for v in x),
        power_degree=1,
        reference_density_kg_m3=RHO_REF_KG_M3,
        require_monotonic=False,
        name=f"synthetic C1 curve {params.index}",
        source="synthetic, PB-G0a section 3.1 (PCG64 seed 20261213); not equipment",
    )


# ------------------------------------------------------------------------- C0


def c0_reference_flow_m3_s() -> float:
    """Q_r = 1,200 bbl/d: a synthetic reference flow, not a BEP."""
    return bpd_to_m3s(1200.0)


@dataclass(frozen=True)
class C0Power:
    """Synthetic power law of C0: P = P0 (1 + Q / Q_r), eta_max = 0.60."""

    q_r_m3_s: float
    x_hat: float
    s_max_m: float
    p0_w: float
    eta_max_at_boundary: bool

    @property
    def flow_at_eta_max_m3_s(self) -> float:
        return self.x_hat * self.q_r_m3_s


def c0_power(pump: PumpCurve | None = None) -> C0Power:
    """P0 of C0 from the global maximum of s(x) = x H(x) / (1 + x), x = Q / Q_r.

    ``H`` is the existing fitted stage head of :func:`illustrative_esp` (metres), so ``s``
    has the unit of metres and ``eta = rho_ref g Q_r s / P0``.
    """
    pump = pump if pump is not None else illustrative_esp(n_stages=1)
    q_r = c0_reference_flow_m3_s()
    head_q = pump._poly.convert(domain=[-1.0, 1.0], window=[-1.0, 1.0])
    # substitute Q = Q_r x
    head_x = np.polynomial.Polynomial([float(cf) * q_r**i for i, cf in enumerate(head_q.coef)])
    x_max = pump.flow_m3_s[-1] / q_r
    x_hat, s_max, at_boundary = s_maximum(
        tuple(float(cf) for cf in head_x.coef), C0_POWER_SLOPE, x_max
    )
    p0 = RHO_REF_KG_M3 * STANDARD_GRAVITY * q_r * s_max / C0_ETA_MAX
    return C0Power(q_r, x_hat, s_max, p0, at_boundary)


def illustrative_esp_with_power(n_stages: int = 250) -> PumpCurve:
    """C0 with the synthetic power law. The default illustrative stage is unchanged."""
    base = illustrative_esp(n_stages=n_stages)
    pw = c0_power()
    return PumpCurve(
        flow_m3_s=base.flow_m3_s,
        head_m_per_stage=base.head_m_per_stage,
        reference_speed_rpm=base.reference_speed_rpm,
        n_stages=n_stages,
        degree=base.degree,
        bep_flow_m3_s=base.bep_flow_m3_s,
        operating_range_m3_s=base.operating_range_m3_s,
        name="illustrative ESP stage with synthetic power (Phase B C0)",
        source=base.source + "; power law synthetic, PB-G0a section 3.2",
        power_w_per_stage=tuple(
            pw.p0_w * (1.0 + C0_POWER_SLOPE * q / pw.q_r_m3_s) for q in base.flow_m3_s
        ),
        power_degree=1,
        reference_density_kg_m3=RHO_REF_KG_M3,
    )
