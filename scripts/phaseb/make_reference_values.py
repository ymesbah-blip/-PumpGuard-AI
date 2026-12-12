"""Write the Phase B reference-value fixture (PB-G0a sections 6.1, 7 and 8).

Pure standard library: values are computed in decimal arithmetic at 40 significant digits
from exact constant definitions and stored with 20 significant digits. Generic constants and
synthetic values only.

    python scripts/phaseb/make_reference_values.py tests/data/phaseb_reference_values.json
    python scripts/phaseb/make_reference_values.py --check tests/data/phaseb_reference_values.json
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, getcontext
from pathlib import Path

getcontext().prec = 40

D = Decimal
# pi to 50 digits (exact constant definition)
PI = D("3.14159265358979323846264338327950288419716939937510")
G = D("9.80665")  # standard gravity, exact
BBL_M3 = D("0.158987294928")  # 42 US gal, exact
DAY_S = D(86400)


def sig20(x: Decimal) -> str:
    return f"{x:.19E}"


def newton(f, df, x0: Decimal, n: int = 200) -> Decimal:  # type: ignore[no-untyped-def]
    x = x0
    for _ in range(n):
        step = f(x) / df(x)
        x -= step
        if abs(step) < D("1e-38"):
            break
    return x


def values() -> dict[str, str]:
    v: dict[str, Decimal] = {}
    rho, q, h = D(1000), D("1e-3"), D(10)
    v["hand1_hydraulic_power_w"] = rho * G * q * h
    v["hand2_efficiency_at_150w"] = v["hand1_hydraulic_power_w"] / D(150)
    s = D(5) / D(6)
    v["hand3_affinity_flow"] = s
    v["hand3_affinity_head"] = s**2
    v["hand3_affinity_power"] = s**3
    v["hand4_omega_3000rpm_rad_s"] = 2 * PI * D(3000) / D(60)
    v["hand4_torque_150w_nm"] = D(150) / v["hand4_omega_3000rpm_rad_s"]
    v["hand5_torque_factor"] = s**2
    v["hand6_density_factor"] = D(850) / D(1000)
    v["hand7_pressure_rise_pa"] = rho * G * h
    v["hand8_q_r_m3_s"] = D(1200) * BBL_M3 / DAY_S
    v["hand9_v1_eta_at_1"] = D(2015) / D(1696)
    # speed basis
    v["b1_frequency_ratio_60_to_50"] = D(50) / D(60)
    v["b2_rpm_ratio_3600_to_2950"] = D(2950) / D(3600)
    # polisher N2: real root of t^3 - 2t + 2
    v["n2_root"] = newton(lambda t: t**3 - 2 * t + 2, lambda t: 3 * t**2 - 2, D("-1.77"))
    # root-search inputs
    v["r7_root"] = D("1e-4")
    # regression case a = 0, x_max = 2, b = 0.225, c = 1: root of p near 0.95199
    a, b, c = D(0), D("0.225"), D(1)

    def p(x: Decimal) -> Decimal:
        return 1 + 2 * a * x + (a * c - 3 * b) * x**2 - 2 * b * c * x**3

    def dp(x: Decimal) -> Decimal:
        return 2 * a + 2 * (a * c - 3 * b) * x - 6 * b * c * x**2

    x_hat = newton(p, dp, D("0.95"))
    v["regression_x_hat"] = x_hat

    def s_fn(x: Decimal) -> Decimal:
        return x * (1 + a * x - b * x**2) / (1 + c * x)

    v["regression_eta_at_1_corrected"] = D("0.8") * s_fn(D(1)) / s_fn(x_hat)
    v["regression_eta_at_1_v1_rule"] = D("0.8") * s_fn(D(1)) / s_fn(D("1.6"))
    return {k: sig20(val) for k, val in v.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", type=Path)
    ap.add_argument("--check", action="store_true", help="compare instead of writing")
    args = ap.parse_args(argv)
    doc = {
        "description": "PB-G0a reference values: decimal, 40 digits computed, 20 stored",
        "precision_digits_computed": 40,
        "precision_digits_stored": 20,
        "values": values(),
    }
    if args.check:
        stored = json.loads(args.path.read_text(encoding="utf-8"))
        if stored != doc:
            print("fixture differs from a fresh decimal computation", file=sys.stderr)
            return 1
        print("fixture matches")
        return 0
    args.path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
