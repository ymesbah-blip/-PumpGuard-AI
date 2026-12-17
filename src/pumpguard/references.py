"""Published manufacturer stage data, kept as reference values (not as a fitted curve).

A pump data sheet gives a best-efficiency point (BEP) and an operating range. That is not
enough catalog points to build a :class:`~pumpguard.hydraulics.PumpCurve` without inventing
the rest of the curve, so this module does not build one. It records only what the source
prints, in SI, with the source, and compares a model curve against those values.

Nothing here is a measurement of a real pump in a real well. The values describe one stage
on the manufacturer's test bench (water, specific gravity 1.0).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .hydraulics import PumpCurve
from .units import STANDARD_GRAVITY, WATER_DENSITY_KG_M3, bpd_to_m3s, ft_to_m

__all__ = [
    "CENTRILIFT_538FLEXPUMP15",
    "HP_W",
    "IN_M",
    "CurveComparison",
    "ManufacturerStageSpec",
    "compare_curve_to_spec",
]

#: Mechanical horsepower in watts (550 ft lbf/s, exact definition).
HP_W = 745.6998715822702
#: International inch in metres (exact).
IN_M = 0.0254


@dataclass(frozen=True)
class ManufacturerStageSpec:
    """Published single-stage data at the source's test conditions, converted to SI."""

    name: str
    manufacturer: str
    source_title: str
    source_url: str
    source_copyright_year: int
    series: str
    outer_diameter_m: float
    stage_geometry: str
    test_speed_rpm: float
    test_frequency_hz: float
    test_specific_gravity: float
    bep_flow_m3_s: float
    bep_head_m_per_stage: float
    bep_power_w_per_stage: float
    bep_efficiency: float
    operating_range_m3_s: tuple[float, float]
    extended_range_m3_s: tuple[float, float] | None = None
    note: str = ""

    def __post_init__(self) -> None:
        for label, value in (
            ("outer_diameter_m", self.outer_diameter_m),
            ("test_speed_rpm", self.test_speed_rpm),
            ("test_frequency_hz", self.test_frequency_hz),
            ("test_specific_gravity", self.test_specific_gravity),
            ("bep_flow_m3_s", self.bep_flow_m3_s),
            ("bep_head_m_per_stage", self.bep_head_m_per_stage),
            ("bep_power_w_per_stage", self.bep_power_w_per_stage),
        ):
            if not (math.isfinite(value) and value > 0):
                raise ValueError(f"{label} must be finite and > 0, got {value!r}")
        if not 0 < self.bep_efficiency < 1:
            raise ValueError("bep_efficiency must lie in (0, 1)")
        lo, hi = self.operating_range_m3_s
        if not 0 <= lo < self.bep_flow_m3_s < hi:
            raise ValueError("the BEP flow must lie inside the operating range")

    def implied_efficiency(self) -> float:
        """rho g Q H / P at the published BEP: a consistency check of the printed numbers."""
        rho = self.test_specific_gravity * WATER_DENSITY_KG_M3
        hydraulic_w = rho * STANDARD_GRAVITY * self.bep_flow_m3_s * self.bep_head_m_per_stage
        return hydraulic_w / self.bep_power_w_per_stage


#: Baker Hughes Centrilift 538FLEXPump15, 60 Hz values from the published data sheet.
#: Head per stage at BEP is printed as 55.8 ft and brake power as 1.2 bhp, so the implied
#: efficiency (about 0.566) differs from the printed 56.4 % only by that rounding.
CENTRILIFT_538FLEXPUMP15 = ManufacturerStageSpec(
    name="538FLEXPump15",
    manufacturer="Baker Hughes (Centrilift)",
    source_title="Centrilift 538FLEXPump15 pump specification sheet",
    source_url=(
        "https://dam.bakerhughes.com/m/278b5aa0c17a1983/original/"
        "Centrilift-538FLEXPump15-pump-spec.pdf"
    ),
    source_copyright_year=2020,
    series="538",
    outer_diameter_m=5.38 * IN_M,
    stage_geometry="mixed-flow",
    test_speed_rpm=3500.0,
    test_frequency_hz=60.0,
    test_specific_gravity=1.0,
    bep_flow_m3_s=bpd_to_m3s(1650.0),
    bep_head_m_per_stage=ft_to_m(55.8),
    bep_power_w_per_stage=1.2 * HP_W,
    bep_efficiency=0.564,
    operating_range_m3_s=(bpd_to_m3s(800.0), bpd_to_m3s(2250.0)),
    extended_range_m3_s=(bpd_to_m3s(200.0), bpd_to_m3s(2250.0)),
    note=(
        "Standard range 800-2,250 bbl/d; the SSD option extends it down to 200 bbl/d. "
        "One stage, 3,500 rpm, specific gravity 1.0. Only the published BEP and ranges are "
        "recorded; no head-flow points were read off the plotted curve."
    ),
)


@dataclass(frozen=True)
class CurveComparison:
    """How a model stage curve sits against a published BEP, at the spec's test speed."""

    spec_name: str
    speed_rpm: float
    bep_flow_in_curve_range: bool
    curve_head_at_bep_m: float | None
    head_ratio: float | None
    curve_efficiency_at_bep: float | None
    operating_range_covered: bool

    def summary(self) -> str:
        if not self.bep_flow_in_curve_range:
            return (
                f"{self.spec_name}: the published BEP flow lies outside the model curve's "
                f"flow range at {self.speed_rpm:.0f} rpm; no head comparison is possible."
            )
        assert self.head_ratio is not None
        text = (
            f"{self.spec_name}: model head at the published BEP flow is "
            f"{self.head_ratio:.2f} x the published head per stage"
        )
        if self.curve_efficiency_at_bep is not None:
            text += f"; model efficiency there is {self.curve_efficiency_at_bep:.3f}"
        return text + "."


def compare_curve_to_spec(curve: PumpCurve, spec: ManufacturerStageSpec) -> CurveComparison:
    """Compare a model stage curve with a published BEP at the spec's test speed.

    The curve is affinity-scaled to ``spec.test_speed_rpm``. This is a reference check, not a
    validation: a data sheet BEP is one bench point, not field behaviour.
    """
    speed = spec.test_speed_rpm
    lo, hi = curve.flow_range_m3_s(speed)
    q = spec.bep_flow_m3_s
    in_range = lo <= q <= hi
    op_lo, op_hi = spec.operating_range_m3_s
    covered = lo <= op_lo and op_hi <= hi
    if not in_range:
        return CurveComparison(spec.name, speed, False, None, None, None, covered)
    head = curve.stage_head_m(q, speed)
    eta = curve.efficiency(q, speed) if curve.has_power else None
    return CurveComparison(
        spec.name, speed, True, head, head / spec.bep_head_m_per_stage, eta, covered
    )
