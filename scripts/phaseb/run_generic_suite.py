"""Registered synthetic suite of v0.6 Phase B (PB-G0a), package side.

Runs generic B1 and B3 and synthetic-only B4 on the PB-G0a curves (C1: 200 curves,
PCG64 seed 20261213; C0: the illustrative stage with its synthetic power law; C2: the
registered adversarial inputs) and writes machine-readable outputs for the independent
verifier ``scripts/phaseb/verify_generic.py``. Synthetic data only; no manufacturer data.

    python scripts/phaseb/run_generic_suite.py --out outputs/phaseb/g1
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from pumpguard import __version__
from pumpguard.hydraulics import (
    InvalidCurveError,
    WellSystem,
    find_operating_points,
    frequency_status,
    solve_operating_point,
    speed_from_frequency,
    speed_ratio,
)
from pumpguard.operating_roots import RootSearch, polish_root, search_unit_interval
from pumpguard.regime import illustrative_esp, illustrative_well
from pumpguard.stage_domains import ScenarioLimits, assess_operating_point
from pumpguard.synthetic_curves import (
    C1_SEED,
    F_REF_HZ,
    H_REF_M,
    N_REF_RPM,
    Q_REF_M3_S,
    RHO_REF_KG_M3,
    C1Params,
    c0_power,
    c1_from_shape,
    c1_pump_curve,
    generate_c1,
    illustrative_esp_with_power,
)
from pumpguard.units import (
    STANDARD_GRAVITY,
    bar_to_pa,
    bpd_to_m3s,
    ft_to_m,
    m3s_to_bpd,
    m_to_ft,
    pa_to_bar,
    pa_to_psi,
    psi_to_pa,
)

FREQUENCIES_HZ = (40.0, 50.0, 60.0, 70.0)
GRID_POINTS = 1000
VALUE_POINTS = 5  # flows per curve and frequency written for the verifier
# Synthetic well systems for the C1 operating-point runs (implementation choice, fixed
# before the registered run): required head A0 + A1 Q + A2 Q^2 with A0 in {2, 5, 8} m,
# A1 = 0.5 m per Q_ref, A2 = 0.5 m per Q_ref^2. Built as WellSystem objects.
SYSTEM_A0_M = (2.0, 5.0, 8.0)
SYSTEM_A1 = 0.5 / Q_REF_M3_S
SYSTEM_A2 = 0.5 / Q_REF_M3_S**2
RESERVOIR_HEAD_M = 100.0

# registered root-search inputs (PB-G0a section 6.1), coefficients in increasing powers of t
ROOT_CASES: dict[str, list[float]] = {
    "R1": [0.5, -1.0],
    "R2": [0.08, -0.2, -1.0],  # -(t - 0.2)(t + 0.4)
    "R3": [-(0.1 * 0.1002), 0.2002, -1.0],  # -(t - 0.1)(t - 0.1002)
    "R4": [-(0.1 * 0.1000005), 0.2000005, -1.0],  # -(t - 0.1)(t - 0.1000005)
    "R5": [0.09, -0.6, 1.0],  # (t - 0.3)^2
    "R6": [1e-8, 0.0, 1.0],
    "R7": [-1e-8, 0.0, 1.0],
    "R8": [-0.027, 0.27, -0.9, 1.0],  # (t - 0.3)^3
    "R9a": [1.0, 1.0],
    "R9b": [1.0, -1.0],
    "R10": [-1.0, 0.0, -1.0],
    "R11": [2.0, 1.0],
    "R12": [0.0, 0.0, 0.0],  # p = s = (3, -1, 0.5)
    "R13": [0.5, -1.0, 0.0, 0.0],
    "R14": [0.7],
}
R12_PUMP = [3.0, -1.0, 0.5]


def well_from_coefficients(a0: float, a1: float, a2: float) -> WellSystem:
    rho_g = RHO_REF_KG_M3 * STANDARD_GRAVITY
    return WellSystem(
        reservoir_pressure_pa=RESERVOIR_HEAD_M * rho_g,
        productivity_index_m3_s_per_pa=1.0 / (a1 * rho_g),
        wellhead_pressure_pa=0.0,
        lift_height_m=RESERVOIR_HEAD_M + a0,
        density_kg_m3=RHO_REF_KG_M3,
        friction_pa_per_m3s2=a2 * rho_g,
    )


def well_dict(w: WellSystem) -> dict[str, float]:
    return {
        "reservoir_pressure_pa": w.reservoir_pressure_pa,
        "productivity_index_m3_s_per_pa": w.productivity_index_m3_s_per_pa,
        "wellhead_pressure_pa": w.wellhead_pressure_pa,
        "lift_height_m": w.lift_height_m,
        "density_kg_m3": w.density_kg_m3,
        "friction_pa_per_m3s2": w.friction_pa_per_m3s2,
        "intake_offset_pa": w.intake_offset_pa,
        "g": w.g,
    }


def root_dict(res: RootSearch) -> dict[str, Any]:
    return {
        "outcome": res.outcome,
        "roots": [r.t for r in res.roots],
        "flags": [list(r.flags) for r in res.roots],
        "resolution_width": [r.resolution_width for r in res.roots],
        "near_miss": list(res.near_miss),
        "clusters": [list(c) for c in res.clusters],
        "root_count_range": list(res.root_count_range) if res.root_count_range else None,
    }


def agree(a: float, b: float, rtol: float, atol: float) -> bool:
    return abs(a - b) <= atol + rtol * max(abs(a), abs(b))


# ---------------------------------------------------------------- B3 properties


def properties(curves: list[C1Params]) -> dict[str, Any]:
    """Consistency properties of every C1 curve and C0 (PB-G0a section 5)."""
    out: dict[str, dict[str, Any]] = {}

    def record(name: str, ok: bool, err: float) -> None:
        d = out.setdefault(name, {"checked": 0, "failed": 0, "max_error": 0.0})
        d["checked"] += 1
        d["failed"] += 0 if ok else 1
        d["max_error"] = max(d["max_error"], err)

    def rel(a: float, b: float, scale: float) -> float:
        return abs(a - b) / (1e-300 + max(abs(a), abs(b), scale))

    entries: list[tuple[str, Any, float, float, float, float]] = []
    for p in curves:
        entries.append((f"C1-{p.index}", c1_pump_curve(p), Q_REF_M3_S, H_REF_M, p.p0_w, p.x_max))
    c0 = illustrative_esp_with_power(n_stages=1)
    pw = c0_power()
    h_c0 = c0.stage_head_m(pw.q_r_m3_s, c0.reference_speed_rpm)
    entries.append(("C0", c0, pw.q_r_m3_s, h_c0, pw.p0_w, c0.flow_m3_s[-1] / pw.q_r_m3_s))

    for name, pump, q_s, h_s, p_s, x_end in entries:
        n_ref = pump.reference_speed_rpm
        omega_ref = 2 * math.pi * n_ref / 60
        t_s = p_s / omega_ref
        dp_s = RHO_REF_KG_M3 * STANDARD_GRAVITY * h_s
        lo, hi = pump.flow_range_m3_s(n_ref)
        grid = np.linspace(lo, hi, GRID_POINTS)
        # validity on the grid (the analytic check ran at construction)
        heads = np.array([pump.stage_head_m(q, n_ref) for q in grid])
        powers = np.array([pump.stage_power_w(q, n_ref) for q in grid])
        etas = np.array([pump.efficiency(q, n_ref) for q in grid])
        record("validity_head_positive", bool(np.all(heads > 0)), 0.0)
        record("validity_power_positive", bool(np.all(powers > 0)), 0.0)
        record(
            "validity_efficiency_range",
            bool(np.all(etas[1:] > 0) and np.all(etas < 1) and (grid[0] > 0 or etas[0] == 0)),
            0.0,
        )
        record("analytic_validity_no_violation", not pump.physics_violations(), 0.0)
        # fitted values against the analytic C1 curve (fitted class 1e-9)
        if name.startswith("C1"):
            p = curves[int(name.split("-")[1])]
            e_h = max(rel(pump.stage_head_m(q, n_ref), p.head_m(q), h_s) for q in grid)
            e_p = max(rel(pump.stage_power_w(q, n_ref), p.power_w(q), p_s) for q in grid)
            e_e = max(abs(pump.efficiency(q, n_ref) - p.efficiency(q)) for q in grid)
            record("fit_head_vs_analytic", e_h <= 1e-9, e_h)
            record("fit_power_vs_analytic", e_p <= 1e-9, e_p)
            record("fit_efficiency_vs_analytic", e_e <= 1e-9, e_e)
            q_hat, eta_hat, _ = pump.efficiency_maximum()
            record("eta_max_value", agree(eta_hat, p.eta_max, 1e-9, 1e-9), abs(eta_hat - p.eta_max))
            record("eta_max_le_registered", float(np.max(etas)) <= p.eta_max + 1e-12, 0.0)
        # affinity, torque, density and stages at 40-70 Hz under both bases
        probe = grid[[0, GRID_POINTS // 3, 2 * GRID_POINTS // 3, GRID_POINTS - 1]]
        for f in FREQUENCIES_HZ:
            for basis in ("frequency_ratio", "rpm_ratio"):
                if basis == "frequency_ratio":
                    s = speed_ratio(basis, F_REF_HZ, f)
                    n2 = speed_from_frequency(f, F_REF_HZ, n_ref)
                else:
                    n2 = n_ref * f / F_REF_HZ
                    s = speed_ratio(basis, n_ref, n2)
                for q in probe:
                    q2 = q * s
                    h1, h2 = pump.stage_head_m(q, n_ref), pump.stage_head_m(q2, n2)
                    p1, p2 = pump.stage_power_w(q, n_ref), pump.stage_power_w(q2, n2)
                    t1, t2 = pump.torque_nm(q, n_ref), pump.torque_nm(q2, n2)
                    e1, e2 = pump.efficiency(q, n_ref), pump.efficiency(q2, n2)
                    record(
                        "affinity_head",
                        agree(h2, s * s * h1, 1e-12, 1e-12 * h_s),
                        rel(h2, s * s * h1, h_s),
                    )
                    record(
                        "affinity_power",
                        agree(p2, s**3 * p1, 1e-12, 1e-12 * p_s),
                        rel(p2, s**3 * p1, p_s),
                    )
                    record(
                        "affinity_torque",
                        agree(t2, s * s * t1, 1e-12, 1e-12 * t_s),
                        rel(t2, s * s * t1, t_s),
                    )
                    record("affinity_efficiency", agree(e2, e1, 1e-12, 1e-12), abs(e2 - e1))
                    # torque definition T = P / omega
                    om = 2 * math.pi * n2 / 60
                    record(
                        "torque_definition",
                        agree(t2, p2 / om, 1e-12, 1e-12 * t_s),
                        rel(t2, p2 / om, t_s),
                    )
        for q in probe:
            p1000 = pump.stage_power_w(q, n_ref, 1000.0)
            p850 = pump.stage_power_w(q, n_ref, 850.0)
            record(
                "density_power",
                agree(p850, 0.85 * p1000, 1e-12, 1e-12 * p_s),
                rel(p850, 0.85 * p1000, p_s),
            )
            dp1, dp2 = (
                pump.pressure_rise_pa(q, n_ref, 1000.0),
                pump.pressure_rise_pa(q, n_ref, 850.0),
            )
            record(
                "density_pressure",
                agree(dp2, 0.85 * dp1, 1e-12, 1e-12 * dp_s),
                rel(dp2, 0.85 * dp1, dp_s),
            )
            record(
                "pressure_definition",
                agree(dp1, 1000.0 * STANDARD_GRAVITY * pump.head_m(q, n_ref), 1e-12, 1e-12 * dp_s),
                0.0,
            )
        # stages (corrective PR): every curve, both bases, all frequencies
        stage250 = (
            c1_pump_curve(curves[int(name.split("-")[1])], n_stages=250)
            if name.startswith("C1")
            else illustrative_esp_with_power(n_stages=250)
        )
        for f in FREQUENCIES_HZ:
            for basis in ("frequency_ratio", "rpm_ratio"):
                n2 = (
                    speed_from_frequency(f, F_REF_HZ, n_ref)
                    if basis == "frequency_ratio"
                    else n_ref * speed_ratio("rpm_ratio", F_REF_HZ, f)
                )
                for q in probe * (n2 / n_ref):
                    h1, h250 = pump.head_m(q, n2), stage250.head_m(q, n2)
                    p1, p250 = pump.power_w(q, n2), stage250.power_w(q, n2)
                    record("stages_head", agree(h250, 250 * h1, 1e-12, 250e-12 * h_s), 0.0)
                    record("stages_power", agree(p250, 250 * p1, 1e-12, 250e-12 * p_s), 0.0)
                    record(
                        "stages_efficiency",
                        agree(stage250.efficiency(q, n2), pump.efficiency(q, n2), 1e-12, 1e-12),
                        0.0,
                    )
        # units (corrective PR): SI round trips of this curve's flows, heads and pressures
        for q in probe:
            h = pump.stage_head_m(q, n_ref)
            dp = pump.pressure_rise_pa(q, n_ref)
            record(
                "units_flow_bpd_round_trip",
                agree(bpd_to_m3s(m3s_to_bpd(q)), q, 1e-12, 1e-12 * q_s),
                0.0,
            )
            record(
                "units_head_ft_round_trip", agree(ft_to_m(m_to_ft(h)), h, 1e-12, 1e-12 * h_s), 0.0
            )
            record(
                "units_pressure_bar_round_trip",
                agree(bar_to_pa(pa_to_bar(dp)), dp, 1e-12, 1e-12 * dp_s),
                0.0,
            )
            record(
                "units_pressure_psi_round_trip",
                agree(psi_to_pa(pa_to_psi(dp)), dp, 1e-12, 1e-12 * dp_s),
                0.0,
            )
            record(
                "units_head_pressure_consistency",
                agree(
                    dp / (RHO_REF_KG_M3 * STANDARD_GRAVITY),
                    pump.head_m(q, n_ref),
                    1e-12,
                    1e-12 * h_s,
                ),
                0.0,
            )
        _ = x_end
    for d in out.values():
        d["status"] = "PASS" if d["failed"] == 0 else "FAIL"
    return out


# ---------------------------------------------------------------- operating points


def c1_operating_points(
    curves: list[C1Params],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    systems = [well_from_coefficients(a0, SYSTEM_A1, SYSTEM_A2) for a0 in SYSTEM_A0_M]
    sys_rows = [
        {"id": f"W{k}", "A0_m": a0, **well_dict(w)}
        for k, (a0, w) in enumerate(zip(SYSTEM_A0_M, systems, strict=False))
    ]
    rows = []
    for p in curves:
        pump = c1_pump_curve(p)
        for k, w in enumerate(systems):
            for f in FREQUENCIES_HZ:
                n2 = speed_from_frequency(f, F_REF_HZ, N_REF_RPM)
                res = find_operating_points(pump, w, n2)
                rows.append(
                    {
                        "curve": p.index,
                        "system": f"W{k}",
                        "frequency_hz": f,
                        "speed_rpm": n2,
                        "frequency_status": frequency_status(f),
                        "outcome": res.outcome,
                        "flows_m3_s": list(res.flows_m3_s),
                        "heads_m": list(res.heads_m),
                        "flags": [list(fl) for fl in res.flags],
                        "domain_m3_s": list(res.domain_m3_s) if res.domain_m3_s else None,
                        "residual_coefficients": list(res.residual_coefficients),
                        "near_miss_m": list(res.near_miss_m),
                        "clusters_m3_s": [list(c) for c in res.clusters_m3_s],
                    }
                )
    return sys_rows, rows


def full_system_c0() -> list[dict[str, Any]]:
    out = []
    pump, well = illustrative_esp(), illustrative_well()
    for n in (3600.0, 3000.0):
        res = find_operating_points(pump, well, n)
        old = solve_operating_point(pump, well, n).operating_point.flow_m3_s
        ok = res.outcome == "unique" and agree(res.flows_m3_s[0], old, 1e-6, 1e-6)
        out.append(
            {
                "speed_rpm": n,
                "outcome": res.outcome,
                "flows_m3_s": list(res.flows_m3_s),
                "solve_operating_point_flow_m3_s": old,
                "domain_m3_s": list(res.domain_m3_s) if res.domain_m3_s else None,
                "residual_coefficients": list(res.residual_coefficients),
                "status": "PASS" if ok else "FAIL",
            }
        )
    return out


# ---------------------------------------------------------------- registered cases


def registered_cases(curves: list[C1Params]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, coef in ROOT_CASES.items():
        if k == "R12":
            res = search_unit_interval(
                coef, pump_coefficients=R12_PUMP, system_coefficients=R12_PUMP
            )
        else:
            res = search_unit_interval(coef)
        out[k] = {"coefficients": coef, **root_dict(res)}
    out["N1"] = {"root": polish_root([0.0, -1.0, 0.0, 1.0], 0.5, 1.5, start=1 / math.sqrt(3))}
    out["N2"] = {"root": polish_root([2.0, -2.0, 0.0, 1.0], -2.0, 0.0, start=0.0)}
    # validity cases V1-V3 on the C1-type shape a = 0, x_max = 2, c = 1
    shape = c1_from_shape(-1, 2.0, 0.0, 1.0, 0.8)
    s16 = 1.6 * (1 - shape.b * 1.6**2) / (1 + 1.6)
    p0_v1 = RHO_REF_KG_M3 * STANDARD_GRAVITY * Q_REF_M3_S * H_REF_M * s16 / 0.8
    for k, kw in (
        ("V1", {"p0_w": p0_v1}),
        ("V2", {"head_coefficients": (1.0, -0.6)}),
        ("V3", {"power_slope": -0.8}),
    ):
        try:
            c1_pump_curve(shape, **kw)  # type: ignore[arg-type]
            out[k] = {"outcome": "accepted"}
        except InvalidCurveError as exc:
            out[k] = {"outcome": "invalid_curve", "reason": str(exc)}
    out["regression"] = {"x_hat": shape.x_hat, "s_max": shape.s_max, "b": shape.b}
    # density D1/D2, stages S1-S3, speed basis B1-B5
    c0 = illustrative_esp_with_power(n_stages=1)
    q = c0.flow_m3_s[4]
    d1 = []
    for name, pump in (("C0", c0), ("C1-0", c1_pump_curve(curves[0]))):
        qq = q if name == "C0" else 1e-3
        n = pump.reference_speed_rpm
        d1.append(
            {
                "curve": name,
                "head_ratio": pump.stage_head_m(qq, n) / pump.stage_head_m(qq, n),
                "power_ratio": pump.stage_power_w(qq, n, 850.0) / pump.stage_power_w(qq, n, 1000.0),
                "pressure_ratio": pump.pressure_rise_pa(qq, n, 850.0)
                / pump.pressure_rise_pa(qq, n, 1000.0),
            }
        )
    out["D1"] = d1
    d2 = {}
    for rho in (0.0, -1.0, float("nan"), float("inf")):
        try:
            c0.stage_power_w(q, 3600.0, rho)
            d2[repr(rho)] = "accepted"
        except InvalidCurveError:
            d2[repr(rho)] = "invalid_curve"
        except ValueError:
            d2[repr(rho)] = "invalid_input"
    out["D2"] = d2
    s2 = {}
    for n_st in (0, -3, 2.5, float("nan"), True):
        try:
            illustrative_esp_with_power(n_stages=n_st)  # type: ignore[arg-type]
            s2[repr(n_st)] = "accepted"
        except InvalidCurveError:
            s2[repr(n_st)] = "invalid_curve"
        except ValueError:
            s2[repr(n_st)] = "invalid_input"
    out["S2"] = s2
    out["S3"] = {
        "head_250.0_equals_250": illustrative_esp_with_power(n_stages=250.0).head_m(q, 3600.0)  # type: ignore[arg-type]
        == illustrative_esp_with_power(n_stages=250).head_m(q, 3600.0)
    }
    out["B1"] = {
        "ratio": speed_ratio("frequency_ratio", 60.0, 50.0),
        "speed_rpm": speed_from_frequency(50.0, 60.0, 3600.0),
    }
    out["B2"] = {"ratio": speed_ratio("rpm_ratio", 3600.0, 2950.0)}
    out["B3"] = {f"{f:g}": frequency_status(f) for f in (40.0, 50.0, 60.0, 70.0, 39.0, 71.0)}
    b4 = {}
    for label, call in (
        ("f=0", lambda: speed_ratio("frequency_ratio", 50.0, 0.0)),
        ("N=0", lambda: speed_ratio("rpm_ratio", 3600.0, 0.0)),
        ("f=-50", lambda: speed_from_frequency(-50.0, 50.0, 3000.0)),
        ("N=nan", lambda: speed_ratio("rpm_ratio", 3600.0, float("nan"))),
    ):
        try:
            call()
            b4[label] = "accepted"
        except ValueError:
            b4[label] = "invalid_input"
    out["B4"] = b4
    return out


def domain_examples() -> list[dict[str, Any]]:
    """Synthetic-only B4: C0 operating points against synthetic scenario limits."""
    pump, well = illustrative_esp_with_power(), illustrative_well()
    rows = []
    cases = [
        ("no limits known", ScenarioLimits()),
        (
            "synthetic limits",
            ScenarioLimits(
                motor_rated_output_w=60_000.0,
                shaft_torque_limit_nm=200.0,
                rated_working_pressure_pa=300e5,
                recommended_range_m3_s=pump.operating_range_m3_s,
                source="synthetic example values, not equipment",
            ),
        ),
        ("burst only", ScenarioLimits(burst_pressure_pa=600e5, source="synthetic")),
    ]
    for f in (50.0, 60.0, 70.0):
        n = speed_from_frequency(f, 60.0, 3600.0)
        res = find_operating_points(pump, well, n)
        if res.outcome != "unique":
            rows.append({"frequency_hz": f, "outcome": res.outcome})
            continue
        q = res.flows_m3_s[0]
        for label, lim in cases:
            rep = assess_operating_point(
                pump,
                q,
                n,
                limits=lim,
                intake_pressure_pa=well.intake_pressure_pa(q),
                density_kg_m3=well.density_kg_m3,
                frequency_hz=f,
                speed_basis="frequency_ratio",
            )
            rows.append(
                {
                    "frequency_hz": f,
                    "limits": label,
                    "flow_m3_s": q,
                    "checks": {c.name: c.status for c in rep.checks},
                    "unknown_constraints": list(rep.unknown_constraints),
                }
            )
    return rows


def c1_values(curves: list[C1Params]) -> list[dict[str, Any]]:
    rows = []
    for p in curves:
        pump = c1_pump_curve(p)
        pump250 = c1_pump_curve(p, n_stages=250)
        for f in FREQUENCIES_HZ:
            for basis in ("frequency_ratio", "rpm_ratio"):
                if basis == "frequency_ratio":
                    n2 = speed_from_frequency(f, F_REF_HZ, N_REF_RPM)
                else:
                    n2 = N_REF_RPM * speed_ratio("rpm_ratio", F_REF_HZ, f)
                lo, hi = pump.flow_range_m3_s(n2)
                for q in np.linspace(lo, hi, VALUE_POINTS):
                    q = float(q)
                    rows.append(
                        {
                            "curve": p.index,
                            "basis": basis,
                            "frequency_hz": f,
                            "speed_rpm": n2,
                            "flow_m3_s": q,
                            "head_m": pump.stage_head_m(q, n2),
                            "power_w": pump.stage_power_w(q, n2),
                            "power_w_rho850": pump.stage_power_w(q, n2, 850.0),
                            "efficiency": pump.efficiency(q, n2),
                            "torque_nm": pump.torque_nm(q, n2),
                            "pressure_rise_pa": pump.pressure_rise_pa(q, n2),
                            "pressure_rise_pa_rho850": pump.pressure_rise_pa(q, n2, 850.0),
                            "head_m_250_stages": pump250.head_m(q, n2),
                            "power_w_250_stages": pump250.power_w(q, n2),
                        }
                    )
    return rows


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).resolve().parents[2],
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: repr(v) if isinstance(v, float) else v for k, v in r.items()})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=200, help="C1 curves (registered: 200)")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    curves = generate_c1(args.n, C1_SEED)
    write_csv(
        args.out / "c1_parameters.csv",
        [
            {
                "index": p.index,
                "x_max": p.x_max,
                "a": p.a,
                "c": p.c,
                "eta_max": p.eta_max,
                "b": p.b,
                "x_hat": p.x_hat,
                "s_max": p.s_max,
                "p0_w": p.p0_w,
                "eta_max_at_boundary": int(p.eta_max_at_boundary),
            }
            for p in curves
        ],
    )
    write_csv(args.out / "c1_values.csv", c1_values(curves))
    props = properties(curves)
    sys_rows, op_rows = c1_operating_points(curves)
    pw = c0_power()
    doc = {
        "registered_cases": registered_cases(curves),
        "properties": props,
        "systems": sys_rows,
        "operating_points": op_rows,
        "full_system_c0": full_system_c0(),
        "domains_b4": domain_examples(),
        "c0": {
            "q_r_m3_s": pw.q_r_m3_s,
            "x_hat": pw.x_hat,
            "s_max_m": pw.s_max_m,
            "p0_w": pw.p0_w,
            "eta_max_at_boundary": pw.eta_max_at_boundary,
            "flow_m3_s": list(illustrative_esp().flow_m3_s),
            "head_m_per_stage": list(illustrative_esp().head_m_per_stage),
        },
        "summary": {
            "c1_curves": len(curves),
            "c1_flag_eta_max_at_boundary": sum(p.eta_max_at_boundary for p in curves),
            "c1_rejected": 0,
            "operating_point_outcomes": dict(Counter(r["outcome"] for r in op_rows)),
            "operating_point_flags": dict(
                Counter(f for r in op_rows for fl in r["flags"] for f in fl)
            ),
            "properties_failed": sum(d["failed"] for d in props.values()),
        },
    }
    (args.out / "suite.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    record = {
        "commit": git_commit(),
        "pumpguard_version": __version__,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "platform": f"{platform.system()} {platform.machine()}",
        "seed": C1_SEED,
        "c1_curves": len(curves),
        "clean_environment": os.environ.get("PHASEB_CLEAN_ENV_LOG", "not recorded"),
    }
    (args.out / "run_record.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(doc["summary"], indent=1))
    return 0 if doc["summary"]["properties_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
