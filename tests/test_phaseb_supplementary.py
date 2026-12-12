"""v0.6 Phase B corrective PR: targeted regression and supplementary engineering tests.

These tests are NOT part of the registered PB-G1 execution (commit b712355, evidence in
docs/results/phase-b/g1/). They cover the items found in the owner's evidence review:

* the registered safeguarded iteration for critical points (README section 4.2, decision 7);
* the verifier's double-root rule (decision 16) and package/verifier agreement on
  near-degenerate residuals (section 4.4);
* B3 coverage gaps against registration section 5 (section 4.5): stages under both bases,
  affinity, torque and density on the full 1,000-point grid, and SI unit round trips.

They use a few named curves and seeded test polynomials; the registered 200-curve suite is not
rerun here.
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from pumpguard.hydraulics import speed_from_frequency, speed_ratio
from pumpguard.operating_roots import (
    _critical_points,
    error_bound,
    search_unit_interval,
)
from pumpguard.synthetic_curves import (
    F_REF_HZ,
    c1_pump_curve,
    generate_c1,
    illustrative_esp_with_power,
)
from pumpguard.units import (
    bar_to_pa,
    bpd_to_m3s,
    ft_to_m,
    m3s_to_bpd,
    m_to_ft,
    pa_to_bar,
    pa_to_psi,
    psi_to_pa,
)

ROOT = Path(__file__).resolve().parents[1]
CURVES = generate_c1()
NAMED = (0, 1, 100, 199)


def _verifier() -> Any:
    spec = importlib.util.spec_from_file_location(
        "phaseb_verifier_supp", ROOT / "scripts" / "phaseb" / "verify_generic.py"
    )
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V = _verifier()


def agree(a: float, b: float, rtol: float, atol: float) -> bool:
    return abs(a - b) <= atol + rtol * max(abs(a), abs(b))


def cubic_inflection(delta: float) -> list[float]:
    """r = t^3 - 0.9 t^2 + (0.27 + delta) t + c with r(0.3) = 0; r' = 3 (t - 0.3)^2 + delta."""
    b = 0.27 + delta
    return [-(0.027 - 0.081 + b * 0.3), b, -0.9, 1.0]


# ------------------------------------------------------------------ critical points


def test_critical_points_are_polished_to_roots_of_r_prime() -> None:
    # r = t^3 - t: r' = 3 t^2 - 1, critical points +-1/sqrt(3)
    cps = _critical_points([0.0, -1.0, 0.0, 1.0])
    assert len(cps) == 2
    for t, exact in zip(cps, (-1 / math.sqrt(3), 1 / math.sqrt(3)), strict=True):
        assert abs(t - exact) <= 8 * 2.0**-53
        assert abs(3 * t * t - 1) <= error_bound([-1.0, 0.0, 3.0], t)


def test_complex_pair_near_the_real_axis_is_not_a_critical_point() -> None:
    # r' = 3 (t - 0.3)^2 + 1e-14 has no real root; |Im| ~ 5.8e-8 passes the 1e-7 filter
    r = cubic_inflection(1e-14)
    assert _critical_points(r) == []
    res = search_unit_interval(r)
    assert res.outcome == "unique"
    assert V.search(r)["outcome"] == "unique"


def test_double_root_of_r_prime_is_kept() -> None:
    r = [-0.027, 0.27, -0.9, 1.0]  # (t - 0.3)^3, R8
    cps = _critical_points(r)
    assert len(cps) == 1
    assert abs(cps[0] - 0.3) < 1e-7
    assert search_unit_interval(r).outcome == "unresolved_cluster"


def test_close_pair_of_critical_points_is_not_lost() -> None:
    # r' = 3 (t - 0.3)^2 - 1e-16 (after rounding): two real roots ~1e-8 apart, r ~ 0 there
    r = cubic_inflection(-1e-16)
    assert search_unit_interval(r).outcome == "unresolved_cluster"
    assert V.search(r)["outcome"] == "unresolved_cluster"


@pytest.mark.parametrize(
    "delta",
    [1e-6, 1e-10, 1e-12, 1e-13, 1e-14, 3e-15, 2e-15, 1.5e-15, 1e-15, 5e-16, 1e-16, 0.0,
     -1e-16, -1e-15, -1e-14, -1e-12, -1e-10, -1e-6],
)  # fmt: skip
def test_package_and_verifier_agree_near_an_inflection(delta: float) -> None:
    r = cubic_inflection(delta)
    p, v = search_unit_interval(r), V.search(r)
    assert p.outcome == v["outcome"]
    assert len(p.roots) == len(v["roots"])


def test_package_and_verifier_agree_on_seeded_near_degenerate_polynomials() -> None:
    rng = np.random.default_rng(20261212)
    disagreements = []
    for _ in range(1500):
        t0 = rng.uniform(-0.9, 0.9)
        d = 10 ** rng.uniform(-12, -2)
        k = rng.choice([-1, 1]) * 10 ** rng.uniform(-3, 1)
        deg = int(rng.choice([3, 4]))
        roots = [t0, t0 + d * rng.choice([-1, 1, 0]), *rng.uniform(-1.5, 1.5, deg - 2)]
        r = list(np.polynomial.polynomial.polyfromroots(roots) * k)
        r[0] += rng.choice([0, 1, -1]) * 10 ** rng.uniform(-18, -6)
        r = [float(c) for c in r]
        p, v = search_unit_interval(r), V.search(r)
        if p.outcome != v["outcome"] or len(p.roots) != len(v["roots"]):
            disagreements.append((r, p.outcome, v["outcome"]))
        else:
            for a, b in zip((x.t for x in p.roots), v["roots"], strict=True):
                assert agree(a, b, 1e-6, 1e-9)
    assert disagreements == []


# ------------------------------------------------------------------ decision 16


@pytest.mark.parametrize(
    ("eps", "outcome", "flag"),
    [
        (1e-6, "none_pump_head_above_system", None),
        (1e-10, "none_pump_head_above_system", None),
        (1e-13, "none_pump_head_above_system", None),
        (1e-15, "none_pump_head_above_system", None),
        (1e-16, "unique", "tangent"),  # below e(0.3) ~ 6.4e-16: registered tangent rule
        (0.0, "unique", "tangent"),
    ],
)
def test_near_miss_versus_tangent(eps: float, outcome: str, flag: str | None) -> None:
    r = [0.09 + eps, -0.6, 1.0]  # (t - 0.3)^2 + eps
    p, v = search_unit_interval(r), V.search(r)
    assert p.outcome == v["outcome"] == outcome
    if flag:
        assert p.roots[0].flags == (flag,)
        assert v["flags"] == [[flag]]
    else:
        assert p.near_miss or eps >= 1e-6
        assert v["roots"] == []


def test_verifier_negative_discriminant_is_not_a_double_root() -> None:
    # 3 t^2 + 0.1: discriminant -1.2, far beyond the bound -> no real root
    assert V.real_roots([0.1, 0.0, 3.0], -1.0, 1.0) == []
    # r' = 3 (t - 0.3)^2 + 1e-14: vertex value 1e-14 > e' -> no real root
    assert V.real_roots(V.der(cubic_inflection(1e-14)), -1.0, 1.0) == []
    # exact double root: one root at the vertex
    assert V.real_roots([0.27, -1.8, 3.0], -1.0, 1.0) == [pytest.approx(0.3, abs=1e-15)]


def test_verifier_critical_points_never_become_roots_directly() -> None:
    # r = t^2 + 1e-8: a critical point at 0 with r = 1e-8 > e -> near miss, no root
    res = V.search([1e-8, 0.0, 1.0])
    assert res["outcome"] == "none_pump_head_above_system"
    assert res["roots"] == []
    assert res["near_miss"] == [1e-8]


# ------------------------------------------------------------------ B3 coverage gaps


def _pumps() -> list[tuple[str, Any, float]]:
    out = [(f"C1-{i}", c1_pump_curve(CURVES[i]), F_REF_HZ) for i in NAMED]
    out.append(("C0", illustrative_esp_with_power(n_stages=1), 60.0))
    return out


@pytest.mark.parametrize("basis", ["frequency_ratio", "rpm_ratio"])
@pytest.mark.parametrize("f", [40.0, 50.0, 60.0, 70.0])
@pytest.mark.parametrize("which", range(len(NAMED) + 1))
def test_grid_affinity_torque_density_and_stages(basis: str, f: float, which: int) -> None:
    name, pump, f_ref = _pumps()[which]
    n1 = pump.reference_speed_rpm
    if basis == "frequency_ratio":
        s = speed_ratio(basis, f_ref, f)
        n2 = speed_from_frequency(f, f_ref, n1)
    else:
        n2 = n1 * f / f_ref
        s = speed_ratio(basis, n1, n2)
    many = (
        c1_pump_curve(CURVES[int(name.split("-")[1])], n_stages=250)
        if name.startswith("C1")
        else illustrative_esp_with_power(n_stages=250)
    )
    lo, hi = pump.flow_range_m3_s(n1)
    grid = np.linspace(lo, hi, 1000)
    h_s = max(pump.stage_head_m(q, n1) for q in grid[::50])
    p_s = max(pump.stage_power_w(q, n1) for q in grid[::50])
    t_s = p_s / (2 * math.pi * n1 / 60)
    for q in grid:
        q2 = q * s
        assert agree(
            pump.stage_head_m(q2, n2), s * s * pump.stage_head_m(q, n1), 1e-12, 1e-12 * h_s
        )
        assert agree(
            pump.stage_power_w(q2, n2), s**3 * pump.stage_power_w(q, n1), 1e-12, 1e-12 * p_s
        )
        assert agree(pump.torque_nm(q2, n2), s * s * pump.torque_nm(q, n1), 1e-12, 1e-12 * t_s)
        assert agree(
            pump.stage_power_w(q2, n2, 850.0), 0.85 * pump.stage_power_w(q2, n2), 1e-12, 1e-12 * p_s
        )
        assert agree(many.head_m(q2, n2), 250 * pump.head_m(q2, n2), 1e-12, 250e-12 * h_s)
        assert agree(many.power_w(q2, n2), 250 * pump.power_w(q2, n2), 1e-12, 250e-12 * p_s)


@pytest.mark.parametrize("which", range(len(NAMED) + 1))
def test_si_unit_round_trips_on_curve_values(which: int) -> None:
    _, pump, _ = _pumps()[which]
    n = pump.reference_speed_rpm
    lo, hi = pump.flow_range_m3_s(n)
    for q in np.linspace(lo, hi, 50):
        h = pump.head_m(q, n)
        dp = pump.pressure_rise_pa(q, n)
        assert agree(bpd_to_m3s(m3s_to_bpd(q)), q, 1e-12, 1e-18)
        assert agree(ft_to_m(m_to_ft(h)), h, 1e-12, 1e-12)
        assert agree(bar_to_pa(pa_to_bar(dp)), dp, 1e-12, 1e-6)
        assert agree(psi_to_pa(pa_to_psi(dp)), dp, 1e-12, 1e-6)
        assert agree(dp / (1000.0 * 9.80665), h, 1e-12, 1e-12)


def test_suite_reports_stage_and_unit_properties_for_every_curve(tmp_path: Path) -> None:
    import subprocess
    import sys

    res = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "phaseb" / "run_generic_suite.py"),
         "--out", str(tmp_path), "--n", "3"],
        capture_output=True, text=True, cwd=ROOT,
    )  # fmt: skip
    assert res.returncode == 0, res.stderr
    import json

    props = json.loads((tmp_path / "suite.json").read_text(encoding="utf-8"))["properties"]
    # 3 C1 curves + C0, 4 frequencies x 2 bases x 4 probe flows
    assert props["stages_head"]["checked"] == 4 * 4 * 2 * 4
    assert props["units_flow_bpd_round_trip"]["checked"] == 4 * 4
    assert all(v["status"] == "PASS" for v in props.values())
    check = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "phaseb" / "verify_generic.py"), str(tmp_path),
         "--fixture", str(ROOT / "tests" / "data" / "phaseb_reference_values.json")],
        capture_output=True, text=True,
    )  # fmt: skip
    assert check.returncode == 0, check.stdout + check.stderr
    report = json.loads((tmp_path / "verifier_report.json").read_text(encoding="utf-8"))
    assert report["checks"]["values:speed_rpm_ratio"]["checked"] == 3 * 4 * 5
    assert report["checks"]["values:head_250_stages"]["status"] == "PASS"
