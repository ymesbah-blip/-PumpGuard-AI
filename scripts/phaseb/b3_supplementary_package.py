"""PB-G1 supplementary B3 verification, package side (owner authorisation 2026-12-12 14:26Z).

Supplementary engineering verification of the corrected code. It is NOT a rerun or replacement
of the registered PB-G1 execution (commit b712355). Plan:
docs/results/phase-b/g1-supplementary/PLAN.md.

For the 200 registered C1 curves (PCG64 20261213, parameters unchanged) and C0, on the full
1,000-point reference grid, at 40/50/60/70 Hz under both speed bases, this checks with the
registered closed-form tolerance (rtol 1e-12, atol 1e-12 * S_q):
affinity (head, power, torque, efficiency), density (power, pressure rise), stage scaling
(x250 head and power, efficiency unchanged) and SI unit round trips. It writes every package
value for the independent check in ``b3_supplementary_verify.py``.

    python scripts/phaseb/b3_supplementary_package.py --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from pumpguard import __version__
from pumpguard.hydraulics import speed_from_frequency, speed_ratio
from pumpguard.synthetic_curves import (
    C1_SEED,
    C1_SIZE,
    F_REF_HZ,
    H_REF_M,
    RHO_REF_KG_M3,
    c0_power,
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
BASES = ("frequency_ratio", "rpm_ratio")
GRID = 1000
STAGES = 250
RTOL = 1e-12  # registered closed-form class (PB-G0a section 7)
ATOL_FACTOR = 1e-12


class Tally:
    def __init__(self) -> None:
        self.props: dict[str, dict[str, Any]] = {}

    def check(self, name: str, got: np.ndarray, want: np.ndarray, scale: float, where: str) -> None:
        got, want = np.asarray(got, dtype=float), np.asarray(want, dtype=float)
        tol = ATOL_FACTOR * scale + RTOL * np.maximum(np.abs(got), np.abs(want))
        diff = np.abs(got - want)
        bad = ~(diff <= tol)
        d = self.props.setdefault(
            name, {"checked": 0, "failed": 0, "max_normalised_error": 0.0, "failures": []}
        )
        d["checked"] += int(got.size)
        d["failed"] += int(bad.sum())
        norm = diff / np.maximum.reduce([np.abs(got), np.abs(want), np.full_like(got, scale)])
        d["max_normalised_error"] = max(d["max_normalised_error"], float(np.max(norm)))
        for k in np.flatnonzero(bad)[: max(0, 50 - len(d["failures"]))]:
            d["failures"].append(
                {"where": where, "index": int(k), "got": float(got[k]), "want": float(want[k])}
            )


def entries(smoke: bool = False) -> list[tuple[str, Any, Any, float, float, float]]:
    out = []
    curves = generate_c1(C1_SIZE, C1_SEED)
    for p in curves[:1] if smoke else curves:
        out.append(
            (f"C1-{p.index:03d}", c1_pump_curve(p), c1_pump_curve(p, n_stages=STAGES),
             F_REF_HZ, H_REF_M, p.p0_w)
        )  # fmt: skip
    pw = c0_power()
    c0 = illustrative_esp_with_power(n_stages=1)
    h_c0 = c0.stage_head_m(pw.q_r_m3_s, c0.reference_speed_rpm)
    out.append(("C0", c0, illustrative_esp_with_power(n_stages=STAGES), 60.0, h_c0, pw.p0_w))
    return out


def vec(f: Any, qs: np.ndarray, *args: Any) -> np.ndarray:
    return np.array([f(float(q), *args) for q in qs])


def run(out: Path, smoke: bool = False) -> dict[str, Any]:
    arrays = out / "arrays"
    arrays.mkdir(parents=True, exist_ok=False)
    tally = Tally()
    rho_g = RHO_REF_KG_M3 * STANDARD_GRAVITY
    for name, pump, many, f_ref, h_s, p_s in entries(smoke):
        n1 = pump.reference_speed_rpm
        t_s = p_s / (2 * math.pi * n1 / 60)
        dp_s = rho_g * h_s
        lo, hi = pump.flow_range_m3_s(n1)
        q = np.linspace(lo, hi, GRID)
        ref = {
            "q": q,
            "head": vec(pump.stage_head_m, q, n1),
            "power": vec(pump.stage_power_w, q, n1),
            "torque": vec(pump.torque_nm, q, n1),
            "efficiency": vec(pump.efficiency, q, n1),
            "pressure": vec(pump.pressure_rise_pa, q, n1),
        }
        data = {f"ref_{k}": v for k, v in ref.items()}
        # units: SI round trips on this curve's values (reference speed)
        data["unit_bpd"] = vec(m3s_to_bpd, q)
        data["unit_ft"] = vec(m_to_ft, ref["head"])
        data["unit_bar"] = vec(pa_to_bar, ref["pressure"])
        data["unit_psi"] = vec(pa_to_psi, ref["pressure"])
        tally.check("units_flow_bpd_round_trip", vec(bpd_to_m3s, data["unit_bpd"]), q, q[-1], name)
        tally.check(
            "units_head_ft_round_trip", vec(ft_to_m, data["unit_ft"]), ref["head"], h_s, name
        )
        tally.check(
            "units_pressure_bar_round_trip",
            vec(bar_to_pa, data["unit_bar"]),
            ref["pressure"],
            dp_s,
            name,
        )  # noqa: E501
        tally.check(
            "units_pressure_psi_round_trip",
            vec(psi_to_pa, data["unit_psi"]),
            ref["pressure"],
            dp_s,
            name,
        )  # noqa: E501
        tally.check(
            "units_head_pressure_consistency", ref["pressure"] / rho_g, ref["head"], h_s, name
        )
        for f in FREQUENCIES_HZ:
            for basis in BASES:
                if basis == "frequency_ratio":
                    s = speed_ratio(basis, f_ref, f)
                    n2 = speed_from_frequency(f, f_ref, n1)
                else:
                    n2 = n1 * f / f_ref
                    s = speed_ratio(basis, n1, n2)
                q2 = q * s
                key = f"{basis}_{int(f)}"
                where = f"{name} {key}"
                v = {
                    "speed_rpm": np.array([n2]),
                    "head": vec(pump.stage_head_m, q2, n2),
                    "power": vec(pump.stage_power_w, q2, n2),
                    "torque": vec(pump.torque_nm, q2, n2),
                    "efficiency": vec(pump.efficiency, q2, n2),
                    "power_rho850": vec(pump.stage_power_w, q2, n2, 850.0),
                    "pressure": vec(pump.pressure_rise_pa, q2, n2),
                    "pressure_rho850": vec(pump.pressure_rise_pa, q2, n2, 850.0),
                    "head_250": vec(many.head_m, q2, n2),
                    "power_250": vec(many.power_w, q2, n2),
                    "efficiency_250": vec(many.efficiency, q2, n2),
                }
                for k, arr in v.items():
                    data[f"{key}_{k}"] = arr
                tally.check("affinity_head", v["head"], s * s * ref["head"], h_s, where)
                tally.check("affinity_power", v["power"], s**3 * ref["power"], p_s, where)
                tally.check("affinity_torque", v["torque"], s * s * ref["torque"], t_s, where)
                tally.check("affinity_efficiency", v["efficiency"], ref["efficiency"], 1.0, where)
                tally.check("density_power", v["power_rho850"], 0.85 * v["power"], p_s, where)
                tally.check(
                    "density_pressure", v["pressure_rho850"], 0.85 * v["pressure"], dp_s, where
                )
                tally.check("stages_head", v["head_250"], STAGES * v["head"], h_s, where)
                tally.check("stages_power", v["power_250"], STAGES * v["power"], p_s, where)
                tally.check("stages_efficiency", v["efficiency_250"], v["efficiency"], 1.0, where)
        np.savez_compressed(arrays / f"{name}.npz", **data)
    for d in tally.props.values():
        d["status"] = "PASS" if d["failed"] == 0 else "FAIL"
    return tally.props


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--smoke", action="store_true", help="script check on C1 curve 0 and C0 only (not evidence)"
    )
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        print("output folder is not empty", file=sys.stderr)
        return 2
    props = run(args.out, args.smoke)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True,
        cwd=Path(__file__).resolve().parents[2],
    ).stdout.strip()  # fmt: skip
    summary = {
        "kind": "supplementary engineering verification (not the registered PB-G1 execution)",
        "commit": commit,
        "pumpguard_version": __version__,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "platform": f"{platform.system()} {platform.machine()}",
        "clean_environment": os.environ.get("PHASEB_CLEAN_ENV_LOG", "not recorded"),
        "seed": C1_SEED,
        "c1_curves": 1 if args.smoke else C1_SIZE,
        "smoke": args.smoke,
        "c0": True,
        "grid_points": GRID,
        "frequencies_hz": list(FREQUENCIES_HZ),
        "bases": list(BASES),
        "tolerance": {"rtol": RTOL, "atol": "1e-12 * S_q"},
        "properties": props,
        "total_checked": sum(d["checked"] for d in props.values()),
        "total_failed": sum(d["failed"] for d in props.values()),
    }
    (args.out / "package_summary.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8"
    )
    print(f"package side: {summary['total_checked']} checks, {summary['total_failed']} failed")
    return 0 if summary["total_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
