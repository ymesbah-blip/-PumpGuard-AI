"""Operating domains and limits of one operating point (v0.6 Phase B, B4, synthetic only).

Each operating point is reported against each domain or limit **separately**
(definition section 6): the curve domain, the recommended flow range, the frequency
status, scenario mechanical limits, and the constraints that are unknown. Every check is
``PASS``, ``FAIL`` or ``NOT VERIFIED``; a check without a source limit is ``NOT VERIFIED``
and no limit is ever invented.

Pressure: the stage pressure rise ``rho g H`` is differential. A housing pressure is only
compared with a **rated working pressure**. A burst pressure is recorded but never used as
a working-pressure limit, so a burst pressure alone leaves the check ``NOT VERIFIED``.

The result does not establish safe industrial operation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .hydraulics import PumpCurve, frequency_status, speed_ratio

__all__ = [
    "NOT_VERIFIED",
    "DomainCheck",
    "DomainReport",
    "ScenarioLimits",
    "assess_operating_point",
]

PASS = "PASS"
FAIL = "FAIL"
NOT_VERIFIED = "NOT VERIFIED"


@dataclass(frozen=True)
class ScenarioLimits:
    """Mechanical limits of a scenario. ``None`` means the limit is unknown."""

    motor_rated_output_w: float | None = None
    shaft_torque_limit_nm: float | None = None
    rated_working_pressure_pa: float | None = None
    burst_pressure_pa: float | None = None  # recorded, never used as a limit
    recommended_range_m3_s: tuple[float, float] | None = None  # at the reference speed
    source: str = "unspecified"

    def __post_init__(self) -> None:
        for name in (
            "motor_rated_output_w",
            "shaft_torque_limit_nm",
            "rated_working_pressure_pa",
            "burst_pressure_pa",
        ):
            v = getattr(self, name)
            if v is not None and not (math.isfinite(v) and v > 0):
                raise ValueError(f"{name} must be finite and > 0 when given")
        if self.recommended_range_m3_s is not None:
            lo, hi = self.recommended_range_m3_s
            if not (math.isfinite(lo) and math.isfinite(hi) and 0 <= lo < hi):
                raise ValueError("recommended_range_m3_s must satisfy 0 <= lo < hi")


@dataclass(frozen=True)
class DomainCheck:
    name: str
    status: str  # PASS, FAIL or NOT VERIFIED
    value: float | None = None
    limit: str = ""
    note: str = ""


@dataclass(frozen=True)
class DomainReport:
    flow_m3_s: float
    speed_rpm: float
    speed_basis: str
    speed_ratio: float
    frequency_hz: float | None
    frequency_status: str | None
    checks: tuple[DomainCheck, ...]
    unknown_constraints: tuple[str, ...] = field(default=())

    def status(self, name: str) -> str:
        for c in self.checks:
            if c.name == name:
                return c.status
        raise KeyError(name)


def _limit(name: str, value: float, limit: float | None, unit: str) -> DomainCheck:
    if limit is None:
        return DomainCheck(name, NOT_VERIFIED, value, "", "no source limit")
    return DomainCheck(name, PASS if value <= limit else FAIL, value, f"<= {limit:.6g} {unit}")


def assess_operating_point(
    pump: PumpCurve,
    flow_m3_s: float,
    speed_rpm: float,
    *,
    limits: ScenarioLimits | None = None,
    intake_pressure_pa: float | None = None,
    density_kg_m3: float | None = None,
    frequency_hz: float | None = None,
    speed_basis: str = "rpm_ratio",
) -> DomainReport:
    """Report one operating point against each domain and limit separately.

    ``speed_basis`` is ``rpm_ratio`` or ``frequency_ratio``; with ``frequency_ratio`` a
    ``frequency_hz`` is required and its status (catalog, unvalidated extension, outside
    the model) is reported. Outside the curve domain no hydraulic value is produced.
    """
    limits = limits if limits is not None else ScenarioLimits()
    if speed_basis == "frequency_ratio" and frequency_hz is None:
        raise ValueError("frequency_ratio needs frequency_hz")
    s = speed_ratio("rpm_ratio", pump.reference_speed_rpm, speed_rpm)
    f_status = frequency_status(frequency_hz) if frequency_hz is not None else None
    checks: list[DomainCheck] = []
    unknown: list[str] = []

    lo, hi = pump.flow_range_m3_s(speed_rpm)
    q = float(flow_m3_s)
    in_domain = math.isfinite(q) and lo <= q <= hi
    checks.append(
        DomainCheck(
            "curve_domain",
            PASS if in_domain else FAIL,
            q,
            f"[{lo:.6g}, {hi:.6g}] m^3/s",
            "" if in_domain else "outside the model domain: no value is produced",
        )
    )
    if f_status is not None:
        checks.append(
            DomainCheck(
                "frequency",
                {"catalog": PASS, "unvalidated_extension": NOT_VERIFIED}.get(f_status, FAIL),
                frequency_hz,
                "catalog 50/60 Hz; 40-70 Hz unvalidated modelling range",
                f_status,
            )
        )
    if limits.recommended_range_m3_s is None:
        checks.append(DomainCheck("recommended_range", NOT_VERIFIED, q, "", "no source range"))
        unknown.append("recommended_range")
    else:
        r_lo, r_hi = (v * s for v in limits.recommended_range_m3_s)
        ok = r_lo <= q <= r_hi
        checks.append(
            DomainCheck(
                "recommended_range",
                PASS if ok else FAIL,
                q,
                f"[{r_lo:.6g}, {r_hi:.6g}] m^3/s",
                "" if ok else "outside the recommended range (reportable; value still produced)",
            )
        )
    if not in_domain:
        for name in ("brake_power", "shaft_torque", "housing_pressure"):
            checks.append(DomainCheck(name, NOT_VERIFIED, None, "", "outside the model domain"))
        return DomainReport(
            q, speed_rpm, speed_basis, s, frequency_hz, f_status, tuple(checks), tuple(unknown)
        )

    if pump.has_power:
        p = pump.power_w(q, speed_rpm, density_kg_m3)
        t = pump.torque_nm(q, speed_rpm, density_kg_m3)
        checks.append(_limit("brake_power", p, limits.motor_rated_output_w, "W"))
        checks.append(_limit("shaft_torque", t, limits.shaft_torque_limit_nm, "N m"))
        if limits.motor_rated_output_w is None:
            unknown.append("motor_rated_output")
        if limits.shaft_torque_limit_nm is None:
            unknown.append("shaft_torque_limit")
    else:
        for name in ("brake_power", "shaft_torque"):
            checks.append(DomainCheck(name, NOT_VERIFIED, None, "", "curve has no power data"))
        unknown.append("brake_power_curve")

    note = ""
    if limits.burst_pressure_pa is not None:
        note = "burst pressure recorded; it is not a working-pressure limit"
    if intake_pressure_pa is None:
        checks.append(
            DomainCheck("housing_pressure", NOT_VERIFIED, None, "", "intake pressure unknown")
        )
        unknown.append("intake_pressure")
    else:
        housing = intake_pressure_pa + pump.pressure_rise_pa(q, speed_rpm, density_kg_m3)
        if limits.rated_working_pressure_pa is None:
            checks.append(
                DomainCheck(
                    "housing_pressure",
                    NOT_VERIFIED,
                    housing,
                    "",
                    ("no rated working pressure; " + note).strip("; "),
                )
            )
        else:
            c = _limit("housing_pressure", housing, limits.rated_working_pressure_pa, "Pa")
            checks.append(DomainCheck(c.name, c.status, c.value, c.limit, note))
    if limits.rated_working_pressure_pa is None:
        unknown.append("rated_working_pressure")
    return DomainReport(
        q, speed_rpm, speed_basis, s, frequency_hz, f_status, tuple(checks), tuple(unknown)
    )
