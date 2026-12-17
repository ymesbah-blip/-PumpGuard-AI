"""Tests for published manufacturer reference values (pumpguard.references)."""

import math

import pytest

from pumpguard.hydraulics import PumpCurve
from pumpguard.references import (
    CENTRILIFT_538FLEXPUMP15,
    HP_W,
    ManufacturerStageSpec,
    compare_curve_to_spec,
)
from pumpguard.units import bpd_to_m3s, ft_to_m, m3s_to_bpd, m_to_ft

SPEC = CENTRILIFT_538FLEXPUMP15


def test_published_values_round_trip_to_sheet_units():
    assert m3s_to_bpd(SPEC.bep_flow_m3_s) == pytest.approx(1650.0, rel=1e-12)
    assert m_to_ft(SPEC.bep_head_m_per_stage) == pytest.approx(55.8, rel=1e-12)
    assert SPEC.bep_power_w_per_stage / HP_W == pytest.approx(1.2, rel=1e-12)
    lo, hi = SPEC.operating_range_m3_s
    assert (m3s_to_bpd(lo), m3s_to_bpd(hi)) == pytest.approx((800.0, 2250.0), rel=1e-12)
    assert SPEC.outer_diameter_m == pytest.approx(0.136652, rel=1e-6)
    assert SPEC.test_speed_rpm == 3500.0
    assert SPEC.source_url.startswith("https://dam.bakerhughes.com/")


def test_printed_bep_is_self_consistent():
    # 1.2 bhp is rounded to one decimal, so allow the efficiency that rounding permits.
    eta = SPEC.implied_efficiency()
    assert eta == pytest.approx(SPEC.bep_efficiency, abs=0.03)
    lo = SPEC.implied_efficiency() * 1.2 / 1.25
    hi = SPEC.implied_efficiency() * 1.2 / 1.15
    assert lo <= SPEC.bep_efficiency <= hi


def _curve(head_at_bep_m: float, *, with_power: bool) -> PumpCurve:
    q_bep = SPEC.bep_flow_m3_s
    qs = tuple(q_bep * f for f in (0.0, 0.4, 0.8, 1.2, 1.6))
    # Falling quadratic through head_at_bep_m at the BEP flow.
    hs = tuple(head_at_bep_m * (1.25 - 0.25 * (q / q_bep) ** 2) for q in qs)
    kwargs: dict[str, object] = {}
    if with_power:
        kwargs["power_w_per_stage"] = tuple(600.0 + 200.0 * q / q_bep for q in qs)
    return PumpCurve(qs, hs, SPEC.test_speed_rpm, degree=2, **kwargs)  # type: ignore[arg-type]


def test_comparison_reports_head_ratio_at_published_bep():
    target = 1.1 * SPEC.bep_head_m_per_stage
    cmp = compare_curve_to_spec(_curve(target, with_power=False), SPEC)
    assert cmp.bep_flow_in_curve_range
    assert cmp.head_ratio == pytest.approx(1.1, rel=1e-9)
    assert cmp.curve_efficiency_at_bep is None
    assert cmp.operating_range_covered
    assert "1.10 x" in cmp.summary()


def test_comparison_reports_efficiency_when_curve_has_power():
    cmp = compare_curve_to_spec(_curve(SPEC.bep_head_m_per_stage, with_power=True), SPEC)
    assert cmp.curve_efficiency_at_bep is not None
    assert 0.0 < cmp.curve_efficiency_at_bep < 1.0
    assert "efficiency" in cmp.summary()


def test_comparison_outside_range_gives_no_head():
    q = tuple(bpd_to_m3s(b) for b in (0.0, 200.0, 400.0, 600.0, 800.0))
    h = tuple(ft_to_m(60.0 - 0.01 * b) for b in (0.0, 200.0, 400.0, 600.0, 800.0))
    cmp = compare_curve_to_spec(PumpCurve(q, h, SPEC.test_speed_rpm, degree=2), SPEC)
    assert not cmp.bep_flow_in_curve_range
    assert cmp.head_ratio is None
    assert cmp.curve_head_at_bep_m is None
    assert not cmp.operating_range_covered
    assert "outside" in cmp.summary()


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("bep_flow_m3_s", 0.0, "bep_flow_m3_s"),
        ("bep_head_m_per_stage", math.nan, "bep_head_m_per_stage"),
        ("bep_efficiency", 1.2, "bep_efficiency"),
    ],
)
def test_spec_rejects_bad_values(field, value, match):
    kwargs = {k: getattr(SPEC, k) for k in SPEC.__dataclass_fields__}
    kwargs[field] = value
    with pytest.raises(ValueError, match=match):
        ManufacturerStageSpec(**kwargs)


def test_spec_rejects_bep_outside_operating_range():
    kwargs = {k: getattr(SPEC, k) for k in SPEC.__dataclass_fields__}
    kwargs["operating_range_m3_s"] = (bpd_to_m3s(1700.0), bpd_to_m3s(2250.0))
    with pytest.raises(ValueError, match="operating range"):
        ManufacturerStageSpec(**kwargs)
