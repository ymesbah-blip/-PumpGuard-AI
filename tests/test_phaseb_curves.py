"""v0.6 Phase B: generic B1 stage model and B3 consistency properties (PB-G0a 2-5, 6.1, 8)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from pumpguard.hydraulics import (
    InvalidCurveError,
    PumpCurve,
    frequency_status,
    hydraulic_power_w,
    speed_from_frequency,
    speed_ratio,
)
from pumpguard.regime import illustrative_esp
from pumpguard.synthetic_curves import (
    H_REF_M,
    N_REF_RPM,
    Q_REF_M3_S,
    C1Params,
    c0_power,
    c0_reference_flow_m3_s,
    c1_from_shape,
    c1_pump_curve,
    generate_c1,
    illustrative_esp_with_power,
)
from pumpguard.units import STANDARD_GRAVITY

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "data" / "phaseb_reference_values.json"
REF = {k: float(v) for k, v in json.loads(FIXTURE.read_text(encoding="utf-8"))["values"].items()}
CURVES = generate_c1()


def agree(a: float, b: float, rtol: float, atol: float) -> bool:
    return abs(a - b) <= atol + rtol * max(abs(a), abs(b))


def closed(a: float, b: float, scale: float = 1.0) -> bool:
    return agree(a, b, 1e-12, 1e-12 * scale)


# ------------------------------------------------------------------ fixture


def test_fixture_matches_a_fresh_decimal_computation() -> None:
    script = ROOT / "scripts" / "phaseb" / "make_reference_values.py"
    res = subprocess.run(
        [sys.executable, str(script), "--check", str(FIXTURE)], capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr


# ------------------------------------------------------------------ hand cases (section 8)


def test_hand_cases() -> None:
    assert closed(hydraulic_power_w(1e-3, 10.0, 1000.0), REF["hand1_hydraulic_power_w"], 98.0)
    assert closed(REF["hand1_hydraulic_power_w"] / 150.0, REF["hand2_efficiency_at_150w"])
    s = speed_ratio("frequency_ratio", 60.0, 50.0)
    assert closed(s, REF["hand3_affinity_flow"])
    assert closed(s**2, REF["hand3_affinity_head"])
    assert closed(s**3, REF["hand3_affinity_power"])
    omega = 2 * math.pi * 3000.0 / 60.0
    assert closed(omega, REF["hand4_omega_3000rpm_rad_s"], 314.0)
    assert closed(150.0 / omega, REF["hand4_torque_150w_nm"])
    assert closed(c0_reference_flow_m3_s(), REF["hand8_q_r_m3_s"], 2.2e-3)


def test_hand_cases_through_the_model() -> None:
    # a constant-head, constant-power stage: H = 10 m, P = 150 W at 3,000 rpm
    q = (0.0, 0.5e-3, 1.0e-3, 1.5e-3)
    pump = PumpCurve(
        flow_m3_s=q,
        head_m_per_stage=(10.0,) * 4,
        reference_speed_rpm=3000.0,
        degree=1,
        power_w_per_stage=(150.0,) * 4,
        require_monotonic=False,
    )
    assert closed(pump.efficiency(1e-3, 3000.0), REF["hand2_efficiency_at_150w"])
    assert closed(pump.torque_nm(1e-3, 3000.0), REF["hand4_torque_150w_nm"])
    assert closed(pump.pressure_rise_pa(1e-3, 3000.0), REF["hand7_pressure_rise_pa"], 1e5)
    t1, t2 = pump.torque_nm(1e-3, 3000.0), pump.torque_nm(1e-3 * 5 / 6, 2500.0)
    assert closed(t2 / t1, REF["hand5_torque_factor"])
    p1, p2 = pump.power_w(1e-3, 3000.0, 1000.0), pump.power_w(1e-3, 3000.0, 850.0)
    assert closed(p2 / p1, REF["hand6_density_factor"])


# ------------------------------------------------------------------ C1 generator


def test_c1_is_reproducible_and_complete() -> None:
    assert len(CURVES) == 200
    again = generate_c1()
    assert [c.x_max for c in again] == [c.x_max for c in CURVES]
    rng = np.random.Generator(np.random.PCG64(20261213))
    first = [
        float(rng.uniform(lo, hi)) for lo, hi in ((1.5, 3.0), (-0.3, 0.3), (0.2, 2.0), (0.3, 0.8))
    ]
    c0 = CURVES[0]
    assert first == [c0.x_max, c0.a, c0.c, c0.eta_max]


@pytest.mark.parametrize("curve", CURVES, ids=lambda c: f"C1-{c.index}")
def test_c1_curve_properties(curve: C1Params) -> None:
    # endpoint rule: h(0) = 1, h(x_max) = 0.1, b >= 0
    assert curve.b >= 0
    assert closed(1 + curve.a * curve.x_max - curve.b * curve.x_max**2, 0.1)
    pump = c1_pump_curve(curve)  # validity checks run here; an invalid curve raises
    assert pump.physics_violations() == []
    n = N_REF_RPM
    grid = np.linspace(0.0, curve.x_max * Q_REF_M3_S, 1000)
    eta = np.array([pump.efficiency(q, n) for q in grid])
    assert eta[0] == 0.0
    assert np.all(eta[1:] > 0)
    assert np.all(eta < 1)
    assert float(np.max(eta)) <= curve.eta_max + 1e-12
    for q in grid[::111]:
        assert agree(pump.stage_head_m(q, n), curve.head_m(q), 1e-9, 1e-9 * H_REF_M)
        assert agree(pump.stage_power_w(q, n), curve.power_w(q), 1e-9, 1e-9 * curve.p0_w)
    q_hat, eta_hat, at_boundary = pump.efficiency_maximum()
    assert agree(eta_hat, curve.eta_max, 1e-9, 1e-9)
    assert agree(q_hat, curve.x_hat * Q_REF_M3_S, 1e-9, 1e-12)
    assert at_boundary == curve.eta_max_at_boundary


def test_regression_case_v1_rule_versus_corrected_rule() -> None:
    shape = c1_from_shape(-1, 2.0, 0.0, 1.0, 0.8)
    assert closed(shape.b, 0.225)
    assert agree(shape.x_hat, REF["regression_x_hat"], 1e-12, 0)
    assert agree(shape.efficiency(Q_REF_M3_S), REF["regression_eta_at_1_corrected"], 1e-12, 1e-12)
    assert shape.efficiency(Q_REF_M3_S) <= 0.8
    # the v1 rule (eta = 0.8 at x* = 1.6) gives eta(1) = 2015/1696 > 1
    s = lambda x: x * (1 - 0.225 * x * x) / (1 + x)  # noqa: E731
    assert agree(0.8 * s(1.0) / s(1.6), REF["hand9_v1_eta_at_1"], 1e-12, 0)


def _v1_p0() -> float:
    s16 = 1.6 * (1 - 0.225 * 1.6**2) / 2.6
    return 1000.0 * STANDARD_GRAVITY * Q_REF_M3_S * H_REF_M * s16 / 0.8


@pytest.mark.parametrize(
    ("case", "kwargs", "message"),
    [
        ("V1", {"p0_w": None}, "efficiency >= 1"),
        ("V2", {"head_coefficients": (1.0, -0.6)}, "heads must be > 0"),
        ("V3", {"power_slope": -0.8}, "brake power <= 0"),
    ],
)
def test_validity_cases_are_invalid_curve(case: str, kwargs: dict, message: str) -> None:
    shape = c1_from_shape(-1, 2.0, 0.0, 1.0, 0.8)
    if case == "V1":
        kwargs = {"p0_w": _v1_p0()}
    with pytest.raises(InvalidCurveError, match=message):
        c1_pump_curve(shape, **kwargs)


# ------------------------------------------------------------------ C0


def test_c0_provenance_and_default_unchanged() -> None:
    base = illustrative_esp()
    assert base.source == "invented for PumpGuard examples; not a catalog curve"
    assert base.power_w_per_stage is None
    assert not base.has_power
    assert base.require_monotonic is True
    withp = illustrative_esp_with_power()
    assert withp.flow_m3_s == base.flow_m3_s
    assert withp.head_m_per_stage == base.head_m_per_stage
    for q in np.linspace(base.flow_m3_s[0], base.flow_m3_s[-1], 50):
        assert withp.head_m(q, 3600.0) == base.head_m(q, 3600.0)


def test_c0_power_law_and_eta_max() -> None:
    pw = c0_power()
    pump = illustrative_esp_with_power(n_stages=1)
    q_hat, eta_hat, at_boundary = pump.efficiency_maximum()
    assert agree(eta_hat, 0.60, 1e-9, 1e-9)
    assert agree(q_hat, pw.flow_at_eta_max_m3_s, 1e-9, 1e-12)
    assert not at_boundary
    q_r = c0_reference_flow_m3_s()
    assert agree(pump.stage_power_w(q_r, 3600.0), 2 * pw.p0_w, 1e-9, 1e-9 * pw.p0_w)
    assert pump.physics_violations() == []


# ------------------------------------------------------------------ B3 properties


@pytest.mark.parametrize("basis", ["frequency_ratio", "rpm_ratio"])
@pytest.mark.parametrize("f", [40.0, 50.0, 60.0, 70.0])
@pytest.mark.parametrize("which", ["C1-0", "C1-199", "C0"])
def test_affinity_torque_under_both_bases(basis: str, f: float, which: str) -> None:
    if which == "C0":
        pump, f_ref, p_s = illustrative_esp_with_power(n_stages=1), 60.0, c0_power().p0_w
    else:
        cur = CURVES[int(which.split("-")[1])]
        pump, f_ref, p_s = c1_pump_curve(cur), 50.0, cur.p0_w
    n1 = pump.reference_speed_rpm
    if basis == "frequency_ratio":
        s = speed_ratio(basis, f_ref, f)
        n2 = speed_from_frequency(f, f_ref, n1)
    else:
        n2 = n1 * f / f_ref
        s = speed_ratio(basis, n1, n2)
    lo, hi = pump.flow_range_m3_s(n1)
    h_s = pump.stage_head_m(lo, n1)
    t_s = p_s / (2 * math.pi * n1 / 60)
    for q in np.linspace(lo, hi, 7):
        assert closed(pump.stage_head_m(q * s, n2), s * s * pump.stage_head_m(q, n1), h_s)
        assert closed(pump.stage_power_w(q * s, n2), s**3 * pump.stage_power_w(q, n1), p_s)
        assert closed(pump.torque_nm(q * s, n2), s * s * pump.torque_nm(q, n1), t_s)
        assert closed(pump.efficiency(q * s, n2), pump.efficiency(q, n1))


@pytest.mark.parametrize("which", ["C0", "C1-0"])
def test_d1_density_scaling(which: str) -> None:
    pump = illustrative_esp_with_power(n_stages=1) if which == "C0" else c1_pump_curve(CURVES[0])
    n = pump.reference_speed_rpm
    lo, hi = pump.flow_range_m3_s(n)
    for q in np.linspace(lo, hi, 9):
        # H does not depend on rho: the head implied by the pressure rise is unchanged
        g = 9.80665
        h850 = pump.pressure_rise_pa(q, n, 850.0) / (850.0 * g)
        assert closed(h850, pump.head_m(q, n), 10.0)
        assert closed(pump.stage_power_w(q, n, 850.0), 0.85 * pump.stage_power_w(q, n, 1000.0), 1.0)
        assert closed(
            pump.pressure_rise_pa(q, n, 850.0), 0.85 * pump.pressure_rise_pa(q, n, 1000.0), 1e5
        )
        assert closed(pump.efficiency(q, n), pump.efficiency(q, n))


@pytest.mark.parametrize("rho", [0.0, -1.0, float("nan"), float("inf")])
def test_d2_invalid_density(rho: float) -> None:
    pump = illustrative_esp_with_power(n_stages=1)
    q = pump.flow_m3_s[3]
    for call in (pump.stage_power_w, pump.pressure_rise_pa, pump.torque_nm):
        with pytest.raises(ValueError, match="density_kg_m3") as info:
            call(q, 3600.0, rho)
        assert not isinstance(info.value, InvalidCurveError)


def test_s1_stage_scaling() -> None:
    one, many = illustrative_esp_with_power(n_stages=1), illustrative_esp_with_power(n_stages=250)
    for q in np.linspace(0.0, one.flow_m3_s[-1], 9):
        assert closed(many.head_m(q, 3600.0), 250 * one.head_m(q, 3600.0), 1e3)
        assert closed(many.power_w(q, 3600.0), 250 * one.power_w(q, 3600.0), 1e4)
        assert closed(many.efficiency(q, 3600.0), one.efficiency(q, 3600.0))


@pytest.mark.parametrize("n", [0, -3, 2.5, float("nan"), True])
def test_s2_invalid_stage_count(n: object) -> None:
    with pytest.raises(ValueError, match="n_stages|integer") as info:
        illustrative_esp_with_power(n_stages=n)  # type: ignore[arg-type]
    assert not isinstance(info.value, InvalidCurveError)


def test_s3_float_stage_count_accepted() -> None:
    a = illustrative_esp_with_power(n_stages=250.0)  # type: ignore[arg-type]
    b = illustrative_esp_with_power(n_stages=250)
    assert a.head_m(1e-3, 3600.0) == b.head_m(1e-3, 3600.0)


def test_b1_b2_speed_basis() -> None:
    assert speed_ratio("frequency_ratio", 60.0, 50.0) == 5 / 6
    assert closed(speed_ratio("frequency_ratio", 60.0, 50.0), REF["b1_frequency_ratio_60_to_50"])
    assert speed_from_frequency(50.0, 60.0, 3600.0) == 3000.0
    assert closed(speed_ratio("rpm_ratio", 3600.0, 2950.0), REF["b2_rpm_ratio_3600_to_2950"])
    with pytest.raises(ValueError, match="basis"):
        speed_ratio("slip_corrected", 60.0, 50.0)


def test_b3_frequency_status() -> None:
    assert frequency_status(50.0) == frequency_status(60.0) == "catalog"
    assert frequency_status(40.0) == frequency_status(70.0) == "unvalidated_extension"
    assert frequency_status(39.0) == frequency_status(71.0) == "outside_model"


@pytest.mark.parametrize(
    "call",
    [
        lambda: speed_ratio("frequency_ratio", 50.0, 0.0),
        lambda: speed_ratio("rpm_ratio", 3600.0, 0.0),
        lambda: speed_ratio("rpm_ratio", 3600.0, -1.0),
        lambda: speed_ratio("rpm_ratio", 3600.0, float("nan")),
        lambda: speed_from_frequency(-50.0, 50.0, 3000.0),
        lambda: frequency_status(float("nan")),
        lambda: illustrative_esp_with_power().head_m(1e-3, 0.0),
    ],
)
def test_b4_invalid_speed_or_frequency(call) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match="must be|finite"):
        call()


def test_b5_torque_scales_with_speed_squared_under_both_bases() -> None:
    pump = c1_pump_curve(CURVES[5])
    q = 0.5 * CURVES[5].x_max * Q_REF_M3_S
    s_f = speed_ratio("frequency_ratio", 50.0, 60.0)
    s_n = speed_ratio("rpm_ratio", 3000.0, 3600.0)
    assert s_f == s_n
    t1 = pump.torque_nm(q, 3000.0)
    assert closed(pump.torque_nm(q * s_f, 3600.0), s_f**2 * t1, t1)


def test_no_extrapolation_outside_the_domain() -> None:
    pump = c1_pump_curve(CURVES[0])
    hi = pump.flow_range_m3_s(N_REF_RPM)[1]
    with pytest.raises(ValueError, match="outside catalog range"):
        pump.stage_power_w(hi * 1.01, N_REF_RPM)


def test_existing_monotonic_check_unchanged() -> None:
    q = (0.0, 1e-3, 2e-3, 3e-3, 4e-3)
    rising = (10.0, 11.0, 10.5, 9.0, 7.0)
    with pytest.raises(ValueError, match="rises with flow"):
        PumpCurve(flow_m3_s=q, head_m_per_stage=rising, reference_speed_rpm=3000.0, degree=2)
    PumpCurve(
        flow_m3_s=q,
        head_m_per_stage=rising,
        reference_speed_rpm=3000.0,
        degree=2,
        require_monotonic=False,
    )


def test_power_curve_input_checks() -> None:
    q = (0.0, 1e-3, 2e-3, 3e-3)
    h = (10.0, 9.0, 7.0, 4.0)
    with pytest.raises(ValueError, match="match the flow"):
        PumpCurve(
            flow_m3_s=q,
            head_m_per_stage=h,
            reference_speed_rpm=3000.0,
            degree=2,
            power_w_per_stage=(100.0, 120.0),
        )
    with pytest.raises(ValueError, match="no brake-power"):
        PumpCurve(
            flow_m3_s=q, head_m_per_stage=h, reference_speed_rpm=3000.0, degree=2
        ).stage_power_w(1e-3, 3000.0)
