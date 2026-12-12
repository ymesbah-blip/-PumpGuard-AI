"""v0.6 Phase B, B4 (synthetic only): domains and limits are reported separately."""

from __future__ import annotations

import pytest

from pumpguard.hydraulics import find_operating_points, speed_from_frequency
from pumpguard.regime import illustrative_esp, illustrative_well
from pumpguard.stage_domains import NOT_VERIFIED, ScenarioLimits, assess_operating_point
from pumpguard.synthetic_curves import illustrative_esp_with_power

PUMP = illustrative_esp_with_power()
WELL = illustrative_well()


def _point(f: float) -> tuple[float, float]:
    n = speed_from_frequency(f, 60.0, 3600.0)
    res = find_operating_points(PUMP, WELL, n)
    assert res.outcome == "unique"
    return res.flows_m3_s[0], n


def test_unknown_limits_are_not_verified_and_listed() -> None:
    q, n = _point(60.0)
    rep = assess_operating_point(
        PUMP,
        q,
        n,
        intake_pressure_pa=WELL.intake_pressure_pa(q),
        frequency_hz=60.0,
        speed_basis="frequency_ratio",
    )
    assert rep.status("curve_domain") == "PASS"
    assert rep.status("frequency") == "PASS"
    for name in ("recommended_range", "brake_power", "shaft_torque", "housing_pressure"):
        assert rep.status(name) == NOT_VERIFIED
    assert set(rep.unknown_constraints) >= {
        "recommended_range",
        "motor_rated_output",
        "shaft_torque_limit",
        "rated_working_pressure",
    }


def test_burst_pressure_is_never_a_working_limit() -> None:
    q, n = _point(60.0)
    lim = ScenarioLimits(burst_pressure_pa=1.0e9)
    rep = assess_operating_point(PUMP, q, n, limits=lim, intake_pressure_pa=1e6)
    hp = next(c for c in rep.checks if c.name == "housing_pressure")
    assert hp.status == NOT_VERIFIED
    assert "not a working-pressure limit" in hp.note


def test_limits_pass_and_fail_separately() -> None:
    q, n = _point(60.0)
    p = PUMP.power_w(q, n, WELL.density_kg_m3)
    t = PUMP.torque_nm(q, n, WELL.density_kg_m3)
    intake = WELL.intake_pressure_pa(q)
    housing = intake + PUMP.pressure_rise_pa(q, n, WELL.density_kg_m3)
    lim = ScenarioLimits(
        motor_rated_output_w=p * 1.1,
        shaft_torque_limit_nm=t * 0.9,
        rated_working_pressure_pa=housing * 1.01,
        recommended_range_m3_s=PUMP.operating_range_m3_s,
    )
    rep = assess_operating_point(
        PUMP, q, n, limits=lim, intake_pressure_pa=intake, density_kg_m3=WELL.density_kg_m3
    )
    assert rep.status("brake_power") == "PASS"
    assert rep.status("shaft_torque") == "FAIL"
    assert rep.status("housing_pressure") == "PASS"
    assert rep.status("recommended_range") in ("PASS", "FAIL")
    assert rep.unknown_constraints == ()


@pytest.mark.parametrize(
    ("f", "status"), [(40.0, NOT_VERIFIED), (70.0, NOT_VERIFIED), (50.0, "PASS")]
)
def test_frequency_extension_is_labelled(f: float, status: str) -> None:
    n = speed_from_frequency(f, 60.0, 3600.0)
    q = 0.5 * PUMP.flow_range_m3_s(n)[1]
    rep = assess_operating_point(PUMP, q, n, frequency_hz=f, speed_basis="frequency_ratio")
    assert rep.status("frequency") == status
    assert rep.frequency_status == ("catalog" if f == 50.0 else "unvalidated_extension")


def test_outside_curve_domain_produces_no_value() -> None:
    hi = PUMP.flow_range_m3_s(3600.0)[1]
    rep = assess_operating_point(PUMP, hi * 1.2, 3600.0)
    assert rep.status("curve_domain") == "FAIL"
    assert all(c.value is None for c in rep.checks if c.name in ("brake_power", "shaft_torque"))


def test_curve_without_power_is_not_verified() -> None:
    pump = illustrative_esp()
    rep = assess_operating_point(pump, 1e-3, 3600.0)
    assert rep.status("brake_power") == NOT_VERIFIED
    assert "brake_power_curve" in rep.unknown_constraints


def test_frequency_basis_needs_a_frequency() -> None:
    with pytest.raises(ValueError, match="frequency_hz"):
        assess_operating_point(PUMP, 1e-3, 3600.0, speed_basis="frequency_ratio")


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan")])
def test_limits_must_be_positive(bad: float) -> None:
    with pytest.raises(ValueError, match="finite and > 0"):
        ScenarioLimits(motor_rated_output_w=bad)
