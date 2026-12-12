"""v0.6 Phase B: complete operating-point root search (PB-G0a section 6 and 6.1)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from pumpguard.hydraulics import find_operating_points, solve_operating_point
from pumpguard.operating_roots import (
    UNIT_ROUNDOFF,
    error_bound,
    polish_root,
    search_unit_interval,
)
from pumpguard.regime import illustrative_esp, illustrative_well

FIXTURE = Path(__file__).parent / "data" / "phaseb_reference_values.json"
REF = {k: float(v) for k, v in json.loads(FIXTURE.read_text(encoding="utf-8"))["values"].items()}


def agree(a: float, b: float, rtol: float, atol: float) -> bool:
    return abs(a - b) <= atol + rtol * max(abs(a), abs(b))


def roots(coef: list[float]) -> list[float]:
    return [r.t for r in search_unit_interval(coef).roots]


def test_r1_linear() -> None:
    res = search_unit_interval([0.5, -1.0])
    assert res.outcome == "unique"
    assert roots([0.5, -1.0]) == [0.5]


def test_r2_two_roots() -> None:
    res = search_unit_interval([0.08, -0.2, -1.0])  # -(t - 0.2)(t + 0.4)
    assert res.outcome == "multiple"
    assert [round(t, 12) for t in roots([0.08, -0.2, -1.0])] == [-0.4, 0.2]


@pytest.mark.parametrize(("second", "label"), [(0.1002, "R3"), (0.1000005, "R4")])
def test_r3_r4_close_roots_are_never_merged(second: float, label: str) -> None:
    coef = [-(0.1 * second), 0.1 + second, -1.0]
    res = search_unit_interval(coef)
    assert res.outcome == "multiple", label
    assert len(res.roots) == 2
    assert agree(res.roots[0].t, 0.1, 1e-9, 1e-12)
    assert agree(res.roots[1].t, second, 1e-9, 1e-12)
    # R4 separation is below the retired 1e-6 deduplication tolerance
    assert res.roots[1].t - res.roots[0].t > 0


def test_r5_tangent() -> None:
    res = search_unit_interval([0.09, -0.6, 1.0])
    assert res.outcome == "unique"
    (root,) = res.roots
    assert root.flags == ("tangent",)
    assert agree(root.t, 0.3, 1e-12, 1e-12)
    assert root.resolution_width is not None
    assert 0 < root.resolution_width < 1e-6


def test_r6_near_miss_is_not_a_root() -> None:
    res = search_unit_interval([1e-8, 0.0, 1.0])
    assert res.outcome == "none_pump_head_above_system"
    assert res.roots == ()
    assert res.near_miss == (1e-8,)


def test_r7_two_small_roots() -> None:
    res = search_unit_interval([-1e-8, 0.0, 1.0])
    assert res.outcome == "multiple"
    assert agree(res.roots[0].t, -REF["r7_root"], 1e-9, 1e-15)
    assert agree(res.roots[1].t, REF["r7_root"], 1e-9, 1e-15)


def test_r8_triple_root_is_unresolved_cluster() -> None:
    res = search_unit_interval([-0.027, 0.27, -0.9, 1.0])
    assert res.outcome == "unresolved_cluster"
    assert res.clusters
    lo, hi = res.clusters[0]
    assert lo - 1e-6 <= 0.3 <= hi + 1e-6
    assert res.root_count_range is not None
    assert res.root_count_range[1] >= 1


@pytest.mark.parametrize(("coef", "t"), [([1.0, 1.0], -1.0), ([1.0, -1.0], 1.0)])
def test_r9_boundary(coef: list[float], t: float) -> None:
    res = search_unit_interval(coef)
    assert res.outcome == "unique"
    assert res.roots[0].t == t
    assert res.roots[0].flags == ("at_boundary",)


def test_r10_r11_r14_no_crossing() -> None:
    assert search_unit_interval([-1.0, 0.0, -1.0]).outcome == "none_pump_head_below_system"
    # the root at t = -2 lies outside the domain and is not inferred
    r11 = search_unit_interval([2.0, 1.0])
    assert r11.outcome == "none_pump_head_above_system"
    assert r11.roots == ()
    assert search_unit_interval([0.7]).outcome == "none_pump_head_above_system"


def test_r12_coincident() -> None:
    p = [3.0, -1.0, 0.5]
    res = search_unit_interval([0.0, 0.0, 0.0], pump_coefficients=p, system_coefficients=p)
    assert res.outcome == "coincident"
    assert res.roots == ()


def test_r13_zero_leading_coefficients() -> None:
    assert roots([0.5, -1.0, 0.0, 0.0]) == roots([0.5, -1.0]) == [0.5]


def test_invalid_input() -> None:
    assert search_unit_interval([]).outcome == "invalid_input"
    assert search_unit_interval([1.0, float("nan")]).outcome == "invalid_input"


def test_error_bound_formula() -> None:
    a = [1.0, -2.0, 3.0]
    assert error_bound(a, 0.5) == 8 * 2 * UNIT_ROUNDOFF * (1 + 2 * 0.5 + 3 * 0.25)


def test_n1_bisection_fallback_from_a_critical_point() -> None:
    a = [0.0, -1.0, 0.0, 1.0]  # t^3 - t, r'(1/sqrt 3) = 0
    t = polish_root(a, 0.5, 1.5, start=1 / math.sqrt(3))
    assert t == pytest.approx(1.0, abs=1e-15)


def test_n2_newton_cycle_is_safeguarded() -> None:
    a = [2.0, -2.0, 0.0, 1.0]  # t^3 - 2t + 2
    # plain Newton cycles 0 -> 1 -> 0
    t = 0.0
    for _ in range(2):
        t = t - (t**3 - 2 * t + 2) / (3 * t**2 - 2)
    assert t == 0.0
    root = polish_root(a, -2.0, 0.0, start=0.0)
    assert agree(root, REF["n2_root"], 1e-12, 1e-12)


def test_polisher_needs_a_bracket() -> None:
    with pytest.raises(ValueError, match="sign change"):
        polish_root([1.0, 0.0, 1.0], -1.0, 1.0)


@pytest.mark.parametrize("speed", [3600.0, 3000.0])
def test_full_system_c0_matches_existing_solver(speed: float) -> None:
    pump, well = illustrative_esp(), illustrative_well()
    res = find_operating_points(pump, well, speed)
    old = solve_operating_point(pump, well, speed)
    assert res.outcome == "unique"
    assert agree(res.flows_m3_s[0], old.operating_point.flow_m3_s, 1e-6, 1e-6)
    assert agree(res.heads_m[0], old.operating_point.head_m, 1e-6, 1e-3)


def test_find_operating_points_invalid_speed() -> None:
    res = find_operating_points(illustrative_esp(), illustrative_well(), float("nan"))
    assert res.outcome == "invalid_input"
