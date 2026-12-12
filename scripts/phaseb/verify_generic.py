"""Independent verifier of the v0.6 Phase B generic suite (PB-G0a section 6, B5 synthetic).

It does NOT import ``pumpguard``. It uses the Python standard library, plus ``numpy.random``
only to redraw the registered C1 parameters (no eigenvalues, no ``numpy.polynomial``).
Polynomials, the evaluation-error bound, the root search (recursive derivative isolation,
closed-form linear and quadratic cases, Brent's method) and the least-squares fit of C0 are
implemented here from the specification, not shared as code with the package.

    python scripts/phaseb/verify_generic.py outputs/phaseb/g1 \
        --fixture tests/data/phaseb_reference_values.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

U = 2.0**-53
EPS_H = 1e-6  # head-residual acceptance (m)
G = 9.80665
RHO = 1000.0
Q_REF, H_REF, N_REF, F_REF = 1.0e-3, 10.0, 3000.0, 50.0
BBL = 0.158987294928
FT = 0.3048
BAR = 1.0e5
SEED = 20261213

# --------------------------------------------------------------------- polynomials


def ev(p: list[float], t: float) -> float:
    r = 0.0
    for c in reversed(p):
        r = r * t + c
    return r


def ebound(p: list[float], t: float) -> float:
    n = max(len(p) - 1, 1)
    return 8.0 * n * U * sum(abs(c) * abs(t) ** i for i, c in enumerate(p))


def der(p: list[float]) -> list[float]:
    return [i * p[i] for i in range(1, len(p))] or [0.0]


def trim(p: list[float]) -> list[float]:
    q = list(p)
    tot = sum(abs(c) for c in q)
    while len(q) > 1 and abs(q[-1]) <= 8.0 * U * tot:
        q.pop()
    return q


def padd(p: list[float], q: list[float]) -> list[float]:
    n = max(len(p), len(q))
    return [(p[i] if i < len(p) else 0.0) + (q[i] if i < len(q) else 0.0) for i in range(n)]


def pmul(p: list[float], q: list[float]) -> list[float]:
    out = [0.0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        for j, b in enumerate(q):
            out[i + j] += a * b
    return out


def pscale(p: list[float], k: float) -> list[float]:
    return [k * c for c in p]


def compose_linear(p: list[float], alpha: float, beta: float) -> list[float]:
    """p(alpha + beta t) as coefficients in t."""
    out = [0.0]
    lin = [alpha, beta]
    powk = [1.0]
    for c in p:
        out = padd(out, pscale(powk, c))
        powk = pmul(powk, lin)
    return out


def brent(f: Any, a: float, b: float, max_iter: int = 500) -> float:
    """Brent's method on a bracket [a, b] with f(a) f(b) < 0."""
    fa, fb = f(a), f(b)
    if fa == 0.0:
        return a
    if fb == 0.0:
        return b
    if abs(fa) < abs(fb):
        a, b, fa, fb = b, a, fb, fa
    c, fc, d, mflag = a, fa, a, True
    for _ in range(max_iter):
        if fb == 0.0:
            return b
        tol = 4.0 * U * max(1.0, abs(b))
        if abs(b - a) <= tol:
            return b
        if fa != fc and fb != fc:
            s = (
                a * fb * fc / ((fa - fb) * (fa - fc))
                + b * fa * fc / ((fb - fa) * (fb - fc))
                + c * fa * fb / ((fc - fa) * (fc - fb))
            )
        else:
            s = b - fb * (b - a) / (fb - fa)
        lo, hi = sorted(((3 * a + b) / 4, b))
        if (
            not lo < s < hi
            or (mflag and abs(s - b) >= abs(b - c) / 2)
            or (not mflag and abs(s - b) >= abs(c - d) / 2)
            or (mflag and abs(b - c) < tol)
            or (not mflag and abs(c - d) < tol)
        ):
            s = (a + b) / 2
            mflag = True
        else:
            mflag = False
        fs = f(s)
        d, c, fc = c, b, fb
        if (fa < 0) != (fs < 0):
            b, fb = s, fs
        else:
            a, fa = s, fs
        if abs(fa) < abs(fb):
            a, b, fa, fb = b, a, fb, fa
    return b


def real_roots(p: list[float], lo: float, hi: float) -> list[float]:
    """Real roots of p in the open interval (lo, hi) by recursive derivative isolation."""
    p = trim(p)
    deg = len(p) - 1
    if deg <= 0:
        return []
    if deg == 1:
        t = -p[0] / p[1]
        return [t] if lo < t < hi else []
    if deg == 2:
        c0, c1, c2 = p
        vertex = -c1 / (2 * c2)
        # double root at double precision: the vertex value is within its evaluation bound
        if abs(ev(p, vertex)) <= ebound(p, vertex):
            return [vertex] if lo < vertex < hi else []
        disc = c1 * c1 - 4 * c2 * c0
        if disc <= 0:
            return []
        sq = math.sqrt(disc)
        q = -0.5 * (c1 + math.copysign(sq, c1))
        cand = sorted({q / c2, c0 / q} if q != 0 else {0.0})
        return [t for t in cand if lo < t < hi]
    crit = real_roots(der(p), lo, hi)
    out = [c for c in crit if abs(ev(p, c)) <= ebound(p, c)]  # touching roots
    knots = [lo, *crit, hi]
    for a, b in zip(knots[:-1], knots[1:], strict=False):
        fa, fb = ev(p, a), ev(p, b)
        if abs(fa) <= ebound(p, a) or abs(fb) <= ebound(p, b):
            continue
        if (fa > 0) != (fb > 0):
            out.append(brent(lambda t: ev(p, t), a, b))
    return sorted(out)


def search(
    r: list[float], pump: list[float] | None = None, system: list[float] | None = None
) -> dict[str, Any]:
    """Registered outcome rules (PB-G0a section 6), applied to r on [-1, 1]."""
    if not r or not all(math.isfinite(c) for c in r):
        return {"outcome": "invalid_input", "roots": [], "flags": [], "clusters": 0}
    if pump is not None and system is not None:
        scale = sum(map(abs, pump)) + sum(map(abs, system))
        if all(abs(c) <= 8.0 * U * scale for c in r):
            return {"outcome": "coincident", "roots": [], "flags": [], "clusters": 0}
    elif all(c == 0.0 for c in r):
        return {"outcome": "coincident", "roots": [], "flags": [], "clusters": 0}
    a = trim(r)
    if len(a) == 1:
        side = "above" if a[0] > 0 else "below"
        return {"outcome": f"none_pump_head_{side}_system", "roots": [], "flags": [], "clusters": 0}
    roots: list[tuple[float, list[str], float | None]] = []
    for e in (-1.0, 1.0):
        if abs(ev(a, e)) <= ebound(a, e):
            roots.append((e, ["at_boundary"], None))
    if len(a) == 2:
        if not roots:
            t = -a[0] / a[1]
            if -1.0 < t < 1.0:
                roots.append((t, [], None))
        return _finish(a, roots, [], [])
    crit = real_roots(der(a), -1.0, 1.0)
    clusters = 0
    for t1, t2 in zip(crit[:-1], crit[1:], strict=False):
        if t2 - t1 <= 64.0 * U * max(1.0, abs(t1)):
            clusters += 1
    a2 = der(der(a))
    near: list[float] = []
    for tc in crit:
        rc = ev(a, tc)
        if abs(rc) > ebound(a, tc):
            if abs(rc) <= EPS_H:
                near.append(rc)
            continue
        r2 = abs(ev(a2, tc))
        if r2 <= ebound(a2, tc):
            clusters += 1
            continue
        width = 2.0 * math.sqrt(ebound(a, tc) / (r2 / 2.0))
        roots.append((tc, ["tangent"], width))
    knots = [-1.0, *crit, 1.0]
    for lo, hi in zip(knots[:-1], knots[1:], strict=False):
        flo, fhi = ev(a, lo), ev(a, hi)
        if abs(flo) <= ebound(a, lo) or abs(fhi) <= ebound(a, hi):
            continue
        if (flo > 0) != (fhi > 0):
            roots.append((brent(lambda t: ev(a, t), lo, hi), [], None))
    roots.sort()
    for t, fl, w in roots:
        if w is not None and "tangent" in fl:
            others = [o for o, _, _ in roots if o != t] + [c for c in crit if c != t]
            if any(abs(o - t) <= w for o in others):
                clusters += 1
    if clusters:
        return {"outcome": "unresolved_cluster", "roots": [], "flags": [], "clusters": clusters}
    return _finish(a, roots, crit, near)


def _finish(
    a: list[float],
    roots: list[tuple[float, list[str], float | None]],
    crit: list[float],
    near: list[float],
) -> dict[str, Any]:
    roots.sort()
    for t, _, _ in roots:
        if abs(ev(a, t)) > EPS_H:
            return {"outcome": "root_search_inconsistent", "roots": [], "flags": [], "clusters": 0}
    if not roots:
        vals = [ev(a, t) for t in [-1.0, *crit, 1.0]]
        if all(v > 0 for v in vals):
            out = "none_pump_head_above_system"
        elif all(v < 0 for v in vals):
            out = "none_pump_head_below_system"
        else:
            out = "root_search_inconsistent"
        return {"outcome": out, "roots": [], "flags": [], "clusters": 0, "near_miss": near}
    return {
        "outcome": "unique" if len(roots) == 1 else "multiple",
        "roots": [t for t, _, _ in roots],
        "flags": [sorted(fl) for _, fl, _ in roots],
        "clusters": 0,
        "near_miss": near,
    }


# --------------------------------------------------------------------- helpers


def agree(a: float, b: float, rtol: float, atol: float) -> bool:
    return abs(a - b) <= atol + rtol * max(abs(a), abs(b))


class Report:
    def __init__(self) -> None:
        self.checks: dict[str, dict[str, Any]] = {}

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        d = self.checks.setdefault(name, {"checked": 0, "failed": 0, "first_failure": ""})
        d["checked"] += 1
        if not ok:
            d["failed"] += 1
            if not d["first_failure"]:
                d["first_failure"] = detail

    def summary(self) -> dict[str, Any]:
        for d in self.checks.values():
            d["status"] = "PASS" if d["failed"] == 0 else "FAIL"
        overall = all(d["failed"] == 0 for d in self.checks.values())
        return {"overall": "PASS" if overall else "FAIL", "checks": self.checks}


def s_max_c1(a: float, b: float, c: float, x_max: float) -> tuple[float, float, bool]:
    p = [1.0, 2 * a, a * c - 3 * b, -2 * b * c]
    cands = [x_max, *real_roots(p, 0.0, x_max)]
    vals = [x * (1 + a * x - b * x * x) / (1 + c * x) for x in cands]
    k = max(range(len(vals)), key=vals.__getitem__)
    return cands[k], vals[k], k == 0


def lstsq_poly(x: list[float], y: list[float], deg: int) -> list[float]:
    """Least squares in the scaled coordinate (normal equations, partial pivoting)."""
    n = deg + 1
    m = [[sum(xi ** (i + j) for xi in x) for j in range(n)] for i in range(n)]
    v = [sum(yi * xi**i for xi, yi in zip(x, y, strict=False)) for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        v[col], v[piv] = v[piv], v[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for k in range(col, n):
                m[r][k] -= f * m[col][k]
            v[r] -= f * v[col]
    sol = [0.0] * n
    for r in range(n - 1, -1, -1):
        sol[r] = (v[r] - sum(m[r][k] * sol[k] for k in range(r + 1, n))) / m[r][r]
    return sol


def system_coefficients(w: dict[str, float]) -> tuple[float, float, float]:
    rg = w["density_kg_m3"] * w["g"]
    a0 = (
        w["wellhead_pressure_pa"]
        + rg * w["lift_height_m"]
        - w["reservoir_pressure_pa"]
        + w["intake_offset_pa"]
    ) / rg
    return a0, 1.0 / (w["productivity_index_m3_s_per_pa"] * rg), w["friction_pa_per_m3s2"] / rg


def compare_search(
    rep: Report,
    name: str,
    pkg: dict[str, Any],
    ver: dict[str, Any],
    half: float,
    mid: float,
    ver_poly: list[float],
    pkg_poly: list[float],
    flows_pkg: list[float],
) -> None:
    rep.add(
        f"{name}:category",
        pkg["outcome"] == ver["outcome"],
        f"{pkg['outcome']} vs {ver['outcome']}",
    )
    rep.add(f"{name}:count", len(flows_pkg) == len(ver["roots"]))
    rep.add(f"{name}:flags", [sorted(f) for f in pkg["flags"]] == ver["flags"])
    if len(flows_pkg) != len(ver["roots"]):
        return
    for qp, tv in zip(flows_pkg, ver["roots"], strict=False):
        qv = mid + half * tv
        rep.add(f"{name}:position", agree(qp, qv, 1e-6, 1e-6), f"{qp} vs {qv}")
        tp = (qp - mid) / half
        rep.add(f"{name}:pkg_root_in_verifier_residual", abs(ev(ver_poly, tp)) <= EPS_H)
        rep.add(f"{name}:verifier_root_in_pkg_residual", abs(ev(pkg_poly, tv)) <= EPS_H)


# --------------------------------------------------------------------- expected cases

EXPECTED = {
    "R1": ("unique", [0.5]),
    "R2": ("multiple", [-0.4, 0.2]),
    "R3": ("multiple", None),
    "R4": ("multiple", None),
    "R5": ("unique", [0.3]),
    "R6": ("none_pump_head_above_system", []),
    "R7": ("multiple", [-1e-4, 1e-4]),
    "R8": ("unresolved_cluster", None),
    "R9a": ("unique", [-1.0]),
    "R9b": ("unique", [1.0]),
    "R10": ("none_pump_head_below_system", []),
    "R11": ("none_pump_head_above_system", []),
    "R12": ("coincident", []),
    "R13": ("unique", [0.5]),
    "R14": ("none_pump_head_above_system", []),
}
EXPECTED_FLAGS = {"R5": [["tangent"]], "R9a": [["at_boundary"]], "R9b": [["at_boundary"]]}


def verify(suite_dir: Path, fixture: Path) -> dict[str, Any]:
    rep = Report()
    doc = json.loads((suite_dir / "suite.json").read_text(encoding="utf-8"))
    fx = {k: float(v) for k, v in json.loads(fixture.read_text(encoding="utf-8"))["values"].items()}
    cases = doc["registered_cases"]

    # 1. hand cases, exact rational arithmetic (independent of the decimal fixture code)
    hand = {
        "hand1_hydraulic_power_w": Fraction("1000") * Fraction("9.80665") * Fraction("1e-3") * 10,
        "hand3_affinity_power": Fraction(5, 6) ** 3,
        "hand8_q_r_m3_s": Fraction(1200) * Fraction("0.158987294928") / 86400,
        "hand9_v1_eta_at_1": Fraction(2015, 1696),
        "b2_rpm_ratio_3600_to_2950": Fraction(2950, 3600),
    }
    for k, val in hand.items():
        rep.add("fixture_rational", agree(float(val), fx[k], 1e-15, 0.0), k)
    # 2. root-search cases R1-R14: verifier vs expected vs package
    for k, (outcome, roots) in EXPECTED.items():
        coef = cases[k]["coefficients"]
        ver = search(coef, [3.0, -1.0, 0.5], [3.0, -1.0, 0.5]) if k == "R12" else search(coef)
        rep.add(
            "root_cases:verifier_vs_registered", ver["outcome"] == outcome, f"{k} {ver['outcome']}"
        )
        rep.add("root_cases:package_vs_registered", cases[k]["outcome"] == outcome, k)
        rep.add("root_cases:package_vs_verifier", cases[k]["outcome"] == ver["outcome"], k)
        if roots is not None:
            for t_exp, t_pkg, t_ver in zip(roots, cases[k]["roots"], ver["roots"], strict=False):
                rep.add(
                    "root_cases:positions",
                    agree(t_pkg, t_exp, 1e-9, 1e-12) and agree(t_ver, t_exp, 1e-9, 1e-12),
                    k,
                )
            rep.add(
                "root_cases:count", len(cases[k]["roots"]) == len(roots) == len(ver["roots"]), k
            )
        elif outcome == "multiple":
            rep.add("root_cases:count", len(cases[k]["roots"]) == 2 == len(ver["roots"]), k)
        exp_flags = EXPECTED_FLAGS.get(k, [[] for _ in (roots or [])])
        if roots is not None:
            rep.add("root_cases:flags", cases[k]["flags"] == exp_flags == ver["flags"], k)
        for t in ver["roots"]:
            rep.add("root_cases:verifier_residual", abs(ev(coef, t)) <= EPS_H, k)
        for t in cases[k]["roots"]:
            rep.add("root_cases:package_residual", abs(ev(coef, t)) <= EPS_H, k)
    rep.add("R6:near_miss", cases["R6"]["near_miss"] == [1e-8])
    rep.add("N1:bisection_fallback", agree(cases["N1"]["root"], 1.0, 1e-12, 1e-12))
    rep.add("N2:safeguard", agree(cases["N2"]["root"], fx["n2_root"], 1e-12, 1e-12))
    # 3. validity cases V1-V3 (exact rational checks of the defect, package must reject)
    b = Fraction(9, 40)  # 0.225, the endpoint rule with a = 0, x_max = 2

    def s_frac(x: Fraction) -> Fraction:
        return x * (1 - b * x * x) / (1 + x)

    eta1 = Fraction(4, 5) * s_frac(Fraction(1)) / s_frac(Fraction(8, 5))
    rep.add("V1:defect_exact", eta1 == Fraction(2015, 1696) and eta1 > 1)
    rep.add("V2:defect_exact", 1 - Fraction(3, 5) * 2 < 0)
    rep.add("V3:defect_exact", 1 - Fraction(4, 5) * 2 < 0)
    for k in ("V1", "V2", "V3"):
        rep.add(f"{k}:package_invalid_curve", cases[k]["outcome"] == "invalid_curve")
    x_hat_reg, _, _ = s_max_c1(0.0, 0.225, 1.0, 2.0)
    rep.add("regression:x_hat", agree(x_hat_reg, fx["regression_x_hat"], 1e-12, 0.0))
    rep.add(
        "regression:package_x_hat",
        agree(cases["regression"]["x_hat"], fx["regression_x_hat"], 1e-12, 0.0),
    )
    # 4. density, stages, speed basis
    for d in cases["D1"]:
        rep.add(
            "D1",
            d["head_ratio"] == 1.0
            and agree(d["power_ratio"], 0.85, 1e-12, 1e-12)
            and agree(d["pressure_ratio"], 0.85, 1e-12, 1e-12),
            d["curve"],
        )
    rep.add("D2", all(v == "invalid_input" for v in cases["D2"].values()), str(cases["D2"]))
    rep.add("S2", all(v == "invalid_input" for v in cases["S2"].values()), str(cases["S2"]))
    rep.add("S3", cases["S3"]["head_250.0_equals_250"] is True)
    rep.add(
        "B1",
        agree(cases["B1"]["ratio"], 5 / 6, 1e-15, 0)
        and agree(cases["B1"]["speed_rpm"], 3000.0, 1e-15, 0),
    )
    rep.add("B2", agree(cases["B2"]["ratio"], fx["b2_rpm_ratio_3600_to_2950"], 1e-15, 0))
    rep.add(
        "B3",
        cases["B3"]
        == {
            "40": "unvalidated_extension",
            "50": "catalog",
            "60": "catalog",
            "70": "unvalidated_extension",
            "39": "outside_model",
            "71": "outside_model",
        },
        str(cases["B3"]),
    )
    rep.add("B4", all(v == "invalid_input" for v in cases["B4"].values()), str(cases["B4"]))

    # 5. C1: redraw and rederive every curve
    import numpy as np  # RNG only

    rng = np.random.Generator(np.random.PCG64(SEED))
    params: dict[int, dict[str, float]] = {}
    with (suite_dir / "c1_parameters.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        i = int(row["index"])
        x_max = float(rng.uniform(1.5, 3.0))
        a = float(rng.uniform(-0.3, 0.3))
        c = float(rng.uniform(0.2, 2.0))
        eta_max = float(rng.uniform(0.30, 0.80))
        bb = (0.9 + a * x_max) / x_max**2
        x_hat, s_max, at_b = s_max_c1(a, bb, c, x_max)
        p0 = RHO * G * Q_REF * H_REF * s_max / eta_max
        rep.add(
            "c1:draws_identical",
            [float(row[k]) for k in ("x_max", "a", "c", "eta_max")] == [x_max, a, c, eta_max],
            str(i),
        )
        rep.add("c1:b", agree(float(row["b"]), bb, 1e-12, 1e-12), str(i))
        rep.add("c1:x_hat", agree(float(row["x_hat"]), x_hat, 1e-9, 1e-12), str(i))
        rep.add("c1:s_max", agree(float(row["s_max"]), s_max, 1e-12, 1e-12), str(i))
        rep.add("c1:p0", agree(float(row["p0_w"]), p0, 1e-12, 1e-12 * p0), str(i))
        rep.add("c1:flag", bool(int(row["eta_max_at_boundary"])) == at_b, str(i))
        # analytic validity: h(0) = 1, h(x_max) = 0.1 (b >= 0), eta <= eta_max on a 1,000-point grid
        rep.add("c1:b_nonnegative", bb >= 0, str(i))
        rep.add("c1:h_end", agree(1 + a * x_max - bb * x_max**2, 0.1, 1e-12, 1e-12), str(i))
        etas = []
        for k in range(1000):
            x = x_max * k / 999
            h = 1 + a * x - bb * x * x
            etas.append(RHO * G * Q_REF * x * H_REF * h / (p0 * (1 + c * x)))
        rep.add(
            "c1:eta_range",
            etas[0] == 0.0 and all(0 < e <= eta_max * (1 + 1e-12) for e in etas[1:]),
            str(i),
        )
        params[i] = {"x_max": x_max, "a": a, "b": bb, "c": c, "p0": p0}
    # 6. C1 values: affinity, density, torque, pressure (closed-form formulas here)
    with (suite_dir / "c1_values.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            p = params[int(row["curve"])]
            n2 = float(row["speed_rpm"])
            s = n2 / N_REF
            q = float(row["flow_m3_s"])
            x = q / (s * Q_REF)
            h = s * s * H_REF * (1 + p["a"] * x - p["b"] * x * x)
            pw = s**3 * p["p0"] * (1 + p["c"] * x)
            om = 2 * math.pi * n2 / 60
            rep.add("values:head", agree(float(row["head_m"]), h, 1e-9, 1e-9 * H_REF))
            rep.add("values:power", agree(float(row["power_w"]), pw, 1e-9, 1e-9 * p["p0"]))
            rep.add(
                "values:power_rho850",
                agree(float(row["power_w_rho850"]), 0.85 * pw, 1e-9, 1e-9 * p["p0"]),
            )
            rep.add(
                "values:efficiency",
                agree(float(row["efficiency"]), RHO * G * q * h / pw if q > 0 else 0.0, 1e-9, 1e-9),
            )
            rep.add(
                "values:torque",
                agree(
                    float(row["torque_nm"]),
                    pw / om,
                    1e-9,
                    1e-9 * p["p0"] / (2 * math.pi * N_REF / 60),
                ),
            )
            rep.add(
                "values:pressure",
                agree(float(row["pressure_rise_pa"]), RHO * G * h, 1e-9, 1e-9 * RHO * G * H_REF),
            )
            # columns added by the corrective PR (absent in the registered b712355 outputs)
            if "pressure_rise_pa_rho850" in row:
                rep.add(
                    "values:pressure_rho850",
                    agree(
                        float(row["pressure_rise_pa_rho850"]),
                        850.0 * G * h,
                        1e-9,
                        1e-9 * RHO * G * H_REF,
                    ),
                )
            if "head_m_250_stages" in row:
                rep.add(
                    "values:head_250_stages",
                    agree(float(row["head_m_250_stages"]), 250 * h, 1e-9, 250e-9 * H_REF),
                )
                rep.add(
                    "values:power_250_stages",
                    agree(float(row["power_w_250_stages"]), 250 * pw, 1e-9, 250e-9 * p["p0"]),
                )
            if "basis" in row:
                f = float(row["frequency_hz"])
                expected_s = f / F_REF  # both bases: N = N_ref f / f_ref (slip ignored)
                rep.add(f"values:speed_{row['basis']}", agree(s, expected_s, 1e-15, 0.0))
    # 7. C1 operating points
    ver_outcomes: dict[str, int] = {}
    systems = {w["id"]: w for w in doc["systems"]}
    for op in doc["operating_points"]:
        p = params[op["curve"]]
        w = systems[op["system"]]
        n2 = op["speed_rpm"]
        s = n2 / N_REF
        lo, hi = 0.0, p["x_max"] * Q_REF * s
        max_flow = w["productivity_index_m3_s_per_pa"] * (
            w["reservoir_pressure_pa"] - w["intake_offset_pa"]
        )
        hi = min(hi, max_flow * (1 - 1e-9))
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        rep.add("op:domain", agree(op["domain_m3_s"][1], hi, 1e-12, 1e-15))
        # pump head in t: s^2 H_ref h(x), x = (mid + half t) / (s Q_ref)
        h_x = [1.0, p["a"], -p["b"]]
        pump_t = pscale(compose_linear(h_x, mid / (s * Q_REF), half / (s * Q_REF)), s * s * H_REF)
        a0, a1, a2 = system_coefficients(w)
        sys_t = compose_linear([a0, a1, a2], mid, half)
        r_t = padd(pump_t, pscale(sys_t, -1.0))
        ver = search(r_t, pump_t, sys_t)
        ver_outcomes[ver["outcome"]] = ver_outcomes.get(ver["outcome"], 0) + 1
        compare_search(
            rep, "op", op, ver, half, mid, r_t, op["residual_coefficients"], op["flows_m3_s"]
        )
    # 8. C0 full system, own least-squares fit of the invented points
    q_bpd = (0, 300, 600, 900, 1200, 1500, 1800, 2000)
    h_ft = (20.5, 20.1, 19.1, 17.6, 15.6, 13.1, 10.0, 7.6)
    qs = [qb * BBL / 86400 for qb in q_bpd]
    hs = [hf * FT for hf in h_ft]
    rep.add(
        "c0:points_identical",
        all(
            agree(a_, b_, 1e-15, 0)
            for a_, b_ in zip(
                qs + hs, doc["c0"]["flow_m3_s"] + doc["c0"]["head_m_per_stage"], strict=True
            )
        ),
    )
    q0, q1 = qs[0], qs[-1]
    tq = [(2 * q - (q0 + q1)) / (q1 - q0) for q in qs]
    head_t = lstsq_poly(tq, hs, 3)
    # head in x = Q / Q_r: t = (2 Q_r x - (q0 + q1)) / (q1 - q0)
    q_r = 1200 * BBL / 86400
    head_x = compose_linear(head_t, -(q0 + q1) / (q1 - q0), 2 * q_r / (q1 - q0))
    num = padd(
        pmul(padd(head_x, pmul([0.0, 1.0], der(head_x))), [1.0, 1.0]),
        pscale(pmul([0.0, 1.0], head_x), -1.0),
    )
    x_end = q1 / q_r
    cands = [x_end, *real_roots(num, 0.0, x_end)]
    svals = [x * ev(head_x, x) / (1 + x) for x in cands]
    kbest = max(range(len(cands)), key=svals.__getitem__)
    p0_c0 = RHO * G * q_r * svals[kbest] / 0.60
    rep.add("c0:x_hat", agree(doc["c0"]["x_hat"], cands[kbest], 1e-9, 1e-12))
    rep.add("c0:p0", agree(doc["c0"]["p0_w"], p0_c0, 1e-9, 1e-9 * p0_c0))
    well = {
        "reservoir_pressure_pa": 90 * BAR,
        "productivity_index_m3_s_per_pa": 30 * BBL / 86400 / BAR,
        "wellhead_pressure_pa": 10 * BAR,
        "lift_height_m": 1500.0,
        "density_kg_m3": 950.0,
        "friction_pa_per_m3s2": 4 * BAR / (1000 * BBL / 86400) ** 2,
        "intake_offset_pa": 0.0,
        "g": G,
    }
    for fs in doc["full_system_c0"]:
        n2 = fs["speed_rpm"]
        s = n2 / 3600.0
        lo, hi = q0 * s, q1 * s
        hi = min(
            hi, well["productivity_index_m3_s_per_pa"] * well["reservoir_pressure_pa"] * (1 - 1e-9)
        )
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        # pump head: 250 s^2 head_t(tq), tq = (2 Q / s - (q0 + q1)) / (q1 - q0), Q = mid + half t
        alpha = (2 * mid / s - (q0 + q1)) / (q1 - q0)
        beta = 2 * half / s / (q1 - q0)
        pump_t = pscale(compose_linear(head_t, alpha, beta), 250 * s * s)
        a0, a1, a2 = system_coefficients(well)
        sys_t = compose_linear([a0, a1, a2], mid, half)
        r_t = padd(pump_t, pscale(sys_t, -1.0))
        ver = search(r_t, pump_t, sys_t)
        pkg = {"outcome": fs["outcome"], "flags": [[] for _ in fs["flows_m3_s"]]}
        compare_search(
            rep,
            "c0_full_system",
            pkg,
            ver,
            half,
            mid,
            r_t,
            fs["residual_coefficients"],
            fs["flows_m3_s"],
        )
        rep.add("c0_full_system:unique", ver["outcome"] == "unique")
        rep.add("c0_full_system:vs_solve_operating_point", fs["status"] == "PASS")
    # 9. B4 domain reports: rules, not values
    for row in doc["domains_b4"]:
        if "checks" not in row:
            continue
        ch = row["checks"]
        if row["limits"] in ("no limits known", "burst only"):
            rep.add(
                "b4:unknown_limits_not_verified",
                all(
                    ch[k] == "NOT VERIFIED"
                    for k in (
                        "brake_power",
                        "shaft_torque",
                        "housing_pressure",
                        "recommended_range",
                    )
                ),
            )
        if row["limits"] == "burst only":
            rep.add("b4:burst_not_a_limit", ch["housing_pressure"] == "NOT VERIFIED")
        exp_f = "PASS" if row["frequency_hz"] in (50.0, 60.0) else "NOT VERIFIED"
        rep.add("b4:frequency_status", ch["frequency"] == exp_f)
    # 10. B3 properties reported by the package
    rep.add(
        "package_properties_all_pass",
        all(d["status"] == "PASS" for d in doc["properties"].values()),
    )
    out = rep.summary()
    out["counts"] = {
        "c1_curves": len(rows),
        "operating_point_cases": len(doc["operating_points"]),
        "verifier_operating_point_outcomes": ver_outcomes,
    }
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("suite_dir", type=Path)
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    res = verify(args.suite_dir, args.fixture)
    text = json.dumps(res, indent=1) + "\n"
    (args.out or args.suite_dir / "verifier_report.json").write_text(text, encoding="utf-8")
    failed = {k: v for k, v in res["checks"].items() if v["failed"]}
    print(f"verifier: {res['overall']} ({len(res['checks'])} check groups, {len(failed)} failed)")
    for k, v in failed.items():
        print(
            f"  FAIL {k}: {v['failed']}/{v['checked']} first: {v['first_failure']}", file=sys.stderr
        )
    return 0 if res["overall"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
