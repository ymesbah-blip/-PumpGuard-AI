#!/usr/bin/env python
"""Independent verifier of the Phase C truth generator (PC-G1; registration 2, 3, 5).

Does **not** import ``pumpguard``. It rebuilds, from the registered text alone:

1. the C0 stage head as an exact least-squares cubic (rational arithmetic) and the synthetic
   efficiency maximum (BEP) and Q_ref in 50-digit decimal arithmetic; the generator's values
   must agree to a relative 1e-9;
2. each development well from the public development entropy: substream draws (NumPy
   SeedSequence and PCG64 only), mismatch, degradation, operating points (bisection, not the
   generator's Brent/grid), events and measurements; it compares them with the generator's
   export;
3. every F3 ("no operating point") event: G at both domain ends in 50-digit arithmetic, which
   must show no sign change.

The vibration calibration table is taken from the export as data (it is produced by the
package's signal generator and is not re-derived here).

Usage: python scripts/phasec/verify_truthgen.py EXPORT.json.gz --out SUMMARY.json
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from decimal import Decimal, getcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

getcontext().prec = 50

# ---------------------------------------------------------------- registered constants
BBL_M3 = Fraction("0.158987294928")
FT_M = Fraction("0.3048")
DAY_S = 86400
G = 9.80665
Q_BPD = (0, 300, 600, 900, 1200, 1500, 1800, 2000)
H_FT = ("20.5", "20.1", "19.1", "17.6", "15.6", "13.1", "10.0", "7.6")
N_STAGES = 250
N_CURVE, N_REF = 3600.0, 3500.0
Q_R_BPD = 1200
ETA_MAX = Fraction(6, 10)
RHO_REF = 1000
DEV_ENTROPY = 0x5048415345430000
RTOL = 1e-9

GRADES = {
    "M0": (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "M1": (0.02, 0.03, 0.015, 0.10, 0.5, 0.10, 0.02),
    "M2": (0.05, 0.06, 0.05, 0.25, 1.0, 0.20, 0.05),
    "M3": (0.10, 0.12, 0.10, 0.50, 1.5, 0.40, 0.10),
}
CELLS = {
    "R0": ("M0", "M0", "M0", "D-H1", "D-M1"), "P2": ("M2", "M0", "M0", "D-H1", "D-M1"),
    "W2": ("M0", "M2", "M0", "D-H1", "D-M1"), "F2": ("M0", "M0", "M2", "D-H1", "D-M1"),
    "N2": ("M2", "M2", "M2", None, None), "H3": ("M0", "M0", "M0", "D-H3", "D-M1"),
    "B2": ("M0", "M0", "M0", "D-H1", "D-M2"), "P1": ("M1", "M0", "M0", "D-H1", "D-M1"),
    "P3": ("M3", "M0", "M0", "D-H1", "D-M1"), "W1": ("M0", "M1", "M0", "D-H1", "D-M1"),
    "W3": ("M0", "M3", "M0", "D-H1", "D-M1"), "F1": ("M0", "M0", "M1", "D-H1", "D-M1"),
    "F3": ("M0", "M0", "M3", "D-H1", "D-M1"), "H2": ("M0", "M0", "M0", "D-H2", "D-M1"),
    "B3": ("M0", "M0", "M0", "D-H1", "D-M3"), "C2": ("M2", "M2", "M2", "D-H3", "D-M3"),
    "N0": ("M0", "M0", "M0", None, None),
}  # fmt: skip


def bpd_m3s(q: Fraction | float) -> Fraction:
    return Fraction(q) * BBL_M3 / DAY_S


# ---------------------------------------------------------------- 1. nominal model


def exact_cubic() -> list[Fraction]:
    """Least-squares cubic through the 8 invented points, exactly (normal equations)."""
    xs = [bpd_m3s(q) for q in Q_BPD]
    ys = [Fraction(h) * FT_M for h in H_FT]
    a = [[sum(x ** (i + j) for x in xs) for j in range(4)] for i in range(4)]
    b = [sum(y * x**i for x, y in zip(xs, ys, strict=True)) for i in range(4)]
    for c in range(4):  # Gauss-Jordan, exact
        p = next(r for r in range(c, 4) if a[r][c] != 0)
        a[c], a[p], b[c], b[p] = a[p], a[c], b[p], b[c]
        for r in range(4):
            if r != c and a[r][c] != 0:
                f = a[r][c] / a[c][c]
                a[r] = [u - f * v for u, v in zip(a[r], a[c], strict=True)]
                b[r] -= f * b[c]
    return [b[i] / a[i][i] for i in range(4)]


def nominal_values() -> dict[str, Any]:
    c = [Decimal(f.numerator) / Decimal(f.denominator) for f in exact_cubic()]
    q_r = Decimal(bpd_m3s(Q_R_BPD).numerator) / Decimal(bpd_m3s(Q_R_BPD).denominator)
    q_max = Decimal(bpd_m3s(2000).numerator) / Decimal(bpd_m3s(2000).denominator)

    def h(q: Decimal) -> Decimal:
        return c[0] + q * (c[1] + q * (c[2] + q * c[3]))

    def dh(q: Decimal) -> Decimal:
        return c[1] + q * (2 * c[2] + q * 3 * c[3])

    def num(q: Decimal) -> Decimal:  # numerator of d/dQ [Q H / (1 + Q/Q_r)]
        return (h(q) + q * dh(q)) * (1 + q / q_r) - q * h(q) / q_r

    lo, hi = Decimal(0), q_max
    if not (num(lo) > 0 > num(hi)):
        raise SystemExit("efficiency maximum not bracketed")
    for _ in range(400):
        mid = (lo + hi) / 2
        if num(mid) > 0:
            lo = mid
        else:
            hi = mid
    q_eta = (lo + hi) / 2
    s_max = q_eta * h(q_eta) / (1 + q_eta / q_r)
    p0 = (
        Decimal(RHO_REF)
        * Decimal(str(G))
        * s_max
        / Decimal(ETA_MAX.numerator)
        * Decimal(ETA_MAX.denominator)
    )
    to_bpd = Decimal(DAY_S) / (Decimal(BBL_M3.numerator) / Decimal(BBL_M3.denominator))
    return {
        "coef": [float(v) for v in c],
        "q_eta_3600_m3s": float(q_eta),
        "q_eta_3600_bpd": float(q_eta * to_bpd),
        "q_ref_bpd": float(q_eta * to_bpd * Decimal(3500) / Decimal(3600)),
        "q_ref_m3s": float(q_eta * Decimal(3500) / Decimal(3600)),
        "p0_w": float(p0),
        "q_r_m3s": float(q_r),
        "q_max_3600_m3s": float(q_max),
        "decimal": {"q_eta": q_eta, "c": c, "q_max": q_max, "q_r": q_r},
    }


# ---------------------------------------------------------------- 2. physics (floats)


class Model:
    def __init__(self, nv: dict[str, Any]) -> None:
        self.c = nv["coef"]
        self.q_eta = nv["q_eta_3600_m3s"]
        self.q_ref = nv["q_ref_m3s"]
        self.q_max = nv["q_max_3600_m3s"]
        self.p0, self.q_r = nv["p0_w"], nv["q_r_m3s"]
        self.dec = nv["decimal"]

    def hs(self, q: float, n: float) -> float:  # nominal stage head
        r = n / N_CURVE
        x = q / r
        c = self.c
        return r * r * (c[0] + x * (c[1] + x * (c[2] + x * c[3])))

    def h_nom(self, q: float, n: float) -> float:
        return N_STAGES * self.hs(q, n)

    def h_inst(self, p: dict[str, float], q: float, n: float) -> float:
        return (1 + p["a_h"]) * self.h_nom(q / (1 + p["a_q"]), n)

    def p_inst(self, p: dict[str, float], q: float, n: float, rho: float) -> float:
        r = n / N_CURVE
        x = q / (1 + p["a_q"]) / r
        ps = r**3 * self.p0 * (1 + x / self.q_r)
        return (1 + p["a_h"]) * (1 + p["a_q"]) * (1 + p["e_p"]) * N_STAGES * ps * rho / RHO_REF

    def qmax_inst(self, p: dict[str, float], n: float) -> float:
        return (1 + p["a_q"]) * self.q_max * n / N_CURVE


def nominal_well() -> dict[str, float]:
    bbl = float(BBL_M3)
    return {
        "p_r": 90e5, "pi": 30 * bbl / DAY_S / 1e5, "k": 4e5 / (1000 * bbl / DAY_S) ** 2,
        "rho": 950.0, "p_wh": 10e5, "lift": 1500.0,
    }  # fmt: skip


def well_day(p: dict[str, float], day: int, t_mon: int) -> dict[str, float]:
    w = nominal_well()
    p_r = max(w["p_r"] - p["r_d_bar_per_30d"] * 1e5 * day / 30.0, 50e5)
    rho = w["rho"] * (1 + p["g_rho"] * min(day, t_mon) / t_mon)
    return {"p_r": p_r, "pi": w["pi"] * (1 + p["u_pi"]), "k": w["k"] * (1 + p["u_f"]),
            "rho": rho, "p_wh": w["p_wh"], "lift": w["lift"]}  # fmt: skip


def p_in(wl: dict[str, float], q: float) -> float:
    return wl["p_r"] - q / wl["pi"]


def p_out(wl: dict[str, float], q: float) -> float:
    return wl["p_wh"] + wl["rho"] * G * wl["lift"] + wl["k"] * q * q


def h_sys(wl: dict[str, float], q: float) -> float:
    return (p_out(wl, q) - p_in(wl, q)) / (wl["rho"] * G)


def bisect(f: Any, lo: float, hi: float, iters: int = 200) -> float:
    flo = f(lo)
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if mid in (lo, hi):
            break
        fm = f(mid)
        if (fm > 0) == (flo > 0) and fm != 0:
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def op_uniform(m: Model, p: dict[str, float], fac: float, wl: dict[str, float], n: float) -> Any:
    hi = m.qmax_inst(p, n)

    def g(q: float) -> float:
        return fac * m.h_inst(p, q, n) - h_sys(wl, q)

    if g(0.0) < 0 or g(hi) > 0:
        return None
    q = bisect(lambda v: -g(v), 0.0, hi)  # -g increasing
    return q, q, fac * m.h_inst(p, q, n)


def leak_fn(m: Model, p: dict[str, float], kappa: float, n: float) -> Any:
    qe = (1 + p["a_q"]) * m.q_eta * n / N_CURVE
    he = m.h_inst(p, qe, n)
    return lambda qi: kappa * qe * math.sqrt(m.h_inst(p, qi, n) / he)


def op_leak(m: Model, p: dict[str, float], kappa: float, wl: dict[str, float], n: float) -> Any:
    hi = m.qmax_inst(p, n)
    lk = leak_fn(m, p, kappa, n)
    if hi - lk(hi) < 0:
        return None
    lo = 0.0 if kappa == 0 else bisect(lambda v: v - lk(v), 0.0, hi)

    def g(qi: float) -> float:
        return m.h_inst(p, qi, n) - h_sys(wl, max(qi - lk(qi), 0.0))

    if g(lo) < 0 or g(hi) > 0:
        return None
    qi = bisect(lambda v: -g(v), lo, hi)
    return max(qi - lk(qi), 0.0), qi, m.h_inst(p, qi, n)


def w_ref_leak(m: Model, p: dict[str, float], kappa: float) -> float | None:
    if kappa == 0:
        return 0.0
    n = N_REF
    hi = m.qmax_inst(p, n)
    lk = leak_fn(m, p, kappa, n)
    if hi - lk(hi) < m.q_ref:
        return None
    qi = bisect(lambda v: v - lk(v) - m.q_ref, 0.0, hi)
    return 1 - m.h_inst(p, qi, n) / m.h_inst(p, m.q_ref, n)


# ---------------------------------------------------------------- draws


def generator(seed_id: int, sub: int, attempt: int = 0) -> np.random.Generator:
    ss = np.random.SeedSequence(entropy=DEV_ENTROPY, spawn_key=(seed_id, sub, attempt))
    return np.random.Generator(np.random.PCG64(ss))


def draw(seed_id: int, attempt: int, cell: str) -> dict[str, float]:
    pg, wg, fg = (GRADES[g] for g in CELLS[cell][:3])
    rng = generator(seed_id, 1, attempt)
    z_h, z_q = rng.standard_normal(2)
    u_ep, z_pi, u_rd, z_f, u_rho, u_rw = (
        rng.random(), rng.standard_normal(), rng.random(), rng.standard_normal(),
        rng.random(), rng.random(),
    )  # fmt: skip
    e_on, u_l = rng.standard_exponential(), rng.random()
    return {
        "a_h": pg[0] * float(z_h),
        "a_q": pg[1] * (0.5 * float(z_h) + math.sqrt(0.75) * float(z_q)),
        "e_p": pg[2] * float(u_ep),
        "u_pi": wg[3] * float(z_pi),
        "r_d_bar_per_30d": wg[4] * float(u_rd),
        "u_f": wg[5] * float(z_f),
        "g_rho": fg[6] * (2 * float(u_rho) - 1),
        "wear_rate": 0.0001 + 0.0004 * float(u_rw),
        "onset_day": 500.0 * float(e_on),
        "growth": 0.015 + 0.03 * float(u_l),
    }


# ---------------------------------------------------------------- comparison helpers


class Tally:
    def __init__(self) -> None:
        self.checks = 0
        self.fails: list[str] = []
        self.max_rel: dict[str, float] = {}

    def close(self, what: str, a: float | None, b: float | None, rtol: float = RTOL) -> None:
        self.checks += 1
        if a is None or b is None or (isinstance(a, float) and math.isnan(a)):
            ok = (a is None or (isinstance(a, float) and math.isnan(a))) and (
                b is None or (isinstance(b, float) and math.isnan(b))
            )
            if not ok:
                self.fails.append(f"{what}: {a!r} vs {b!r}")
            return
        scale = max(abs(a), abs(b), 1e-300)
        rel = abs(a - b) / scale
        atol = 1e-12
        if abs(a - b) > atol and rel > rtol:
            self.fails.append(f"{what}: {a!r} vs {b!r} (rel {rel:.2e})")
        key = what.split("[")[0].split(":")[-1]
        self.max_rel[key] = max(self.max_rel.get(key, 0.0), rel if abs(a - b) > atol else 0.0)

    def equal(self, what: str, a: Any, b: Any) -> None:
        self.checks += 1
        if a != b:
            self.fails.append(f"{what}: {a!r} vs {b!r}")


def decimal_ends_confirm_no_root(m: Model, p: dict[str, float], fac: float,
                                 wl: dict[str, float], n: float) -> bool:  # fmt: skip
    """50-digit check of G at both domain ends (uniform-wear families)."""
    D = Decimal
    c = m.dec["c"]
    r = D(str(n)) / D(3600)
    a_h, a_q = D(repr(p["a_h"])), D(repr(p["a_q"]))
    q_hi = (1 + a_q) * m.dec["q_max"] * r

    def hs(q: Decimal) -> Decimal:
        x = q / (1 + a_q) / r
        return (1 + a_h) * N_STAGES * r * r * (c[0] + x * (c[1] + x * (c[2] + x * c[3])))

    def g(q: Decimal) -> Decimal:
        rho = D(repr(wl["rho"]))
        pin = D(repr(wl["p_r"])) - q / D(repr(wl["pi"]))
        pout = (
            D(repr(wl["p_wh"])) + rho * D(repr(G)) * D(repr(wl["lift"])) + D(repr(wl["k"])) * q * q
        )
        return D(repr(fac)) * hs(q) - (pout - pin) / (rho * D(repr(G)))

    g0, g1 = g(D(0)), g(q_hi)
    return not (g0 >= 0 >= g1)


def decimal_leak_classify(
    m: Model, p: dict[str, float], kappa: float, wl: dict[str, float], n: float, iters: int = 220
) -> dict[str, Any]:
    """D-H2 in 50-digit arithmetic: is there an admissible operating point? (section 3.4)

    Delivered flow D(Q_imp) = Q_imp - L(Q_imp) increases and G(Q_imp) = H_inst(Q_imp) -
    H_sys(D(Q_imp)) decreases (registration 3.4), so:

    * ``empty_domain``: D(Q_max) < 0, no admissible impeller flow at all;
    * ``no_root``: the domain [lo, Q_max] is nonempty and G(lo) < 0 (pump cannot lift at the
      smallest admissible flow) or G(Q_max) > 0 (curve end exceeded);
    * ``root_exists``: G(lo) >= 0 >= G(Q_max).

    lo (D(lo) = 0) is bracketed by decimal bisection, [lo_a, lo_b] with D(lo_a) < 0 <= D(lo_b).
    G(lo) <= G_clamped(lo_a) (H decreasing, H_sys evaluated at zero delivered flow) and
    G(lo) >= G(lo_b), so each verdict is decided by a bound, not by a rounded point.
    """
    D = Decimal
    c = m.dec["c"]
    r = D(str(n)) / D(3600)
    a_h, a_q = D(repr(p["a_h"])), D(repr(p["a_q"]))
    k = D(repr(kappa))
    q_hi = (1 + a_q) * m.dec["q_max"] * r
    q_e = (1 + a_q) * m.dec["q_eta"] * r
    g_d = D(repr(G))
    rho = D(repr(wl["rho"]))

    def h(q: Decimal) -> Decimal:
        x = q / (1 + a_q) / r
        return (1 + a_h) * N_STAGES * r * r * (c[0] + x * (c[1] + x * (c[2] + x * c[3])))

    h_e = h(q_e)

    def deliv(qi: Decimal) -> Decimal:
        return qi - k * q_e * (h(qi) / h_e).sqrt()

    def hsys(q: Decimal) -> Decimal:
        pin = D(repr(wl["p_r"])) - q / D(repr(wl["pi"]))
        pout = D(repr(wl["p_wh"])) + rho * g_d * D(repr(wl["lift"])) + D(repr(wl["k"])) * q * q
        return (pout - pin) / (rho * g_d)

    def g(qi: Decimal) -> Decimal:
        return h(qi) - hsys(max(deliv(qi), D(0)))

    d_hi = deliv(q_hi)
    if d_hi < 0:
        return {"status": "empty_domain", "delivered_at_q_max": float(d_hi)}
    if k == 0:
        lo_a = lo_b = D(0)
    else:
        lo_a, lo_b = D(0), q_hi
        for _ in range(iters):
            mid = (lo_a + lo_b) / 2
            if deliv(mid) < 0:
                lo_a = mid
            else:
                lo_b = mid
    g_hi = g(q_hi)
    g_lo_upper = g(lo_a)  # >= G(lo)
    g_lo_lower = g(lo_b)  # <= G(lo)
    out = {"g_lo_bounds": [float(g_lo_lower), float(g_lo_upper)], "g_hi": float(g_hi),
           "lo_bracket": [float(lo_a), float(lo_b)]}  # fmt: skip
    if g_hi > 0:
        return {"status": "no_root", "reason": "G(Q_max) > 0", **out}
    if g_lo_upper < 0:
        return {"status": "no_root", "reason": "G(lo) < 0", **out}
    if g_lo_lower >= 0:
        return {"status": "root_exists", **out}
    return {"status": "undecided", **out}  # bounds straddle 0: never classed as F3


# ---------------------------------------------------------------- well re-simulation


def verify_well(rec: dict[str, Any], m: Model, cfg: dict[str, Any], cal: dict[str, Any],
                t: Tally) -> dict[str, Any]:  # fmt: skip
    sid, cell = rec["well_seed_id"], rec["cell"]
    h_fam, m_fam = CELLS[cell][3], CELLS[cell][4]
    tag = f"{cell}/{sid}"
    gp = rec["params"]
    n = N_REF
    t_mon, t_truth = cfg["t_mon"], cfg["t_truth"]
    # draws: attempt index = number of rejections
    attempt = len(rec["rejections"])
    if rec["status"] == "generation_failure":
        return {"well": tag, "skipped": "generation failure"}
    p = draw(sid, attempt, cell)
    for k, v in p.items():
        t.close(f"{tag}:param:{k}", v, gp[k], 1e-12)
    # bound rejections of earlier attempts are re-checked; other V1/V2 reasons are counted
    for a, code, why in rec["rejections"]:
        pr = draw(sid, a, cell)
        pg = GRADES[CELLS[cell][0]]
        out_of_bounds = (abs(pr["a_h"]) > 3 * pg[0] or abs(pr["a_q"]) > 3 * pg[1]
                         or pr["u_pi"] <= -0.8 or pr["u_f"] <= -0.8)  # fmt: skip
        if code == "V1" and ("sigma" in why or "-0.8" in why):
            t.equal(f"{tag}:rejection[{a}] out of bounds", out_of_bounds, True)
    # matching
    target = p["wear_rate"] * 365
    if h_fam == "D-H2":
        p["r_l"] = gp["r_l"]
        w = w_ref_leak(m, p, gp["r_l"] * 365)
        t.close(f"{tag}:match:w_ref365", w, target, 1e-9)
    if h_fam == "D-H3":
        k_e = gp["k_e"]
        w = 0.0
        wl0 = well_day({**p, "a_h": 0, "a_q": 0, "e_p": 0, "u_pi": 0, "u_f": 0,
                        "r_d_bar_per_30d": 0, "g_rho": 0}, 0, t_mon)  # fmt: skip
        p0 = {"a_h": 0.0, "a_q": 0.0, "e_p": 0.0}
        for _d in range(365):
            o = op_uniform(m, p0, 1 - w, wl0, n)
            if o is None:
                w = math.nan
                break
            w = min(w + k_e * (o[0] * N_CURVE / n / m.q_eta) ** 3, 0.59)
        t.close(f"{tag}:match:w365", w, target, 1e-9)
    if m_fam == "D-M2":
        mm, b0 = 1.5, 0.05
        c2 = p["growth"] * (b0 ** (1 - mm) - 1) / ((mm - 1) * math.log(1 / b0))
        t.close(f"{tag}:param:m2_c", c2, gp["m2_c"], 1e-12)
    # trajectory
    z_w = generator(sid, 2).standard_normal(t_truth)
    z_s = generator(sid, 3).standard_normal((t_truth, 3))
    z_v = generator(sid, 4).standard_normal(t_truth)
    tr = rec["truth"]
    x_eta = (1 + p["a_q"]) * m.q_eta
    w = 0.0
    b = 0.0
    onset: int | None = None
    kappa = 0.0
    wl = well_day(p, 0, t_mon)
    o = op_leak(m, p, 0.0, wl, n) if h_fam == "D-H2" else op_uniform(m, p, 1.0, wl, n)
    if o is None:
        t.fails.append(f"{tag}: no day-0 operating point in the verifier")
        return {"well": tag}
    x_prev = o[0] * N_CURVE / n
    event_day: int | None = None
    causes: list[str] = []
    ties: list[str] = []
    meas = {mm["day"]: mm for mm in rec["measurements"]}
    last_day = len(tr["day"]) - 1
    f3_confirmed = None
    for day in range(1, t_truth + 1):
        if h_fam == "D-H1":
            w = min(w + max(p["wear_rate"] + 0.0001 * float(z_w[day - 1]), 0.0), 0.59)
        elif h_fam == "D-H3":
            w = min(w + gp["k_e"] * (x_prev / x_eta) ** 3, 0.59)
        elif h_fam == "D-H2":
            kappa = gp["r_l"] * day
        if m_fam is not None:
            if onset is None:
                if day >= p["onset_day"]:
                    onset, b = day, 0.05
            elif m_fam == "D-M1":
                b *= math.exp(p["growth"])
            elif m_fam == "D-M3":
                b *= math.exp(p["growth"] * (1 + 4.0 * (x_prev / x_eta - 1) ** 2))
            else:
                base = 0.05 ** (-0.5) - gp["m2_c"] * 0.5 * (day - onset)
                b = math.inf if base <= 0 else base ** (1 / (1 - 1.5))
        wl = well_day(p, day, t_mon)
        o = op_leak(m, p, kappa, wl, n) if h_fam == "D-H2" else op_uniform(m, p, 1 - w, wl, n)
        c: list[str] = []
        if o is None:
            c.append("F3")
            # demonstrated absence needs the 50-digit check (uniform families: G at both
            # ends; D-H2: domain and bounds on G); otherwise the outcome is N, never F3
            if h_fam == "D-H2":
                f3_confirmed = decimal_leak_classify(m, p, kappa, wl, n)["status"] in (
                    "empty_domain", "no_root")  # fmt: skip
            else:
                f3_confirmed = decimal_ends_confirm_no_root(m, p, 1 - w, wl, n)
        if b >= 1.0:
            c.append("F1")
            if abs(b - 1.0) < 1e-9:
                ties.append(f"day {day} b")
        if o is not None:
            pin_bar = p_in(wl, o[0]) / 1e5
            q_bpd = o[0] * DAY_S / float(BBL_M3)
            if pin_bar < 5.0:
                c.append("F4")
            if q_bpd < 469.7:
                c.append("F2")
            for val, thr, nm in ((pin_bar, 5.0, "intake"), (q_bpd, 469.7, "flow")):
                if abs(val - thr) < 1e-9 * thr:
                    ties.append(f"day {day} {nm}")
        if day <= last_day:
            i = day
            t.close(f"{tag}:w[{day}]", w, tr["w"][i])
            gb = tr["b"][i]
            t.close(f"{tag}:b[{day}]", b if math.isfinite(b) else None, gb)
            if o is not None:
                t.close(f"{tag}:q_bpd[{day}]", o[0] * DAY_S / float(BBL_M3), tr["q_bpd"][i])
                t.close(f"{tag}:intake[{day}]", p_in(wl, o[0]) / 1e5, tr["intake_bar"][i])
                t.close(f"{tag}:discharge[{day}]", p_out(wl, o[0]) / 1e5, tr["discharge_bar"][i])
                wref = w_ref_leak(m, p, kappa) if h_fam == "D-H2" else w
                t.close(f"{tag}:w_ref[{day}]", wref, tr["w_ref"][i], 1e-8)
                h_del = o[2]
                hn = m.h_nom(o[0], n) if o[0] <= m.q_max * n / N_CURVE * (1 + 1e-12) else None
                t.close(f"{tag}:d_tot[{day}]", None if hn is None else 1 - h_del / hn,
                        tr["d_tot"][i], 1e-8)  # fmt: skip
                q_used = o[1]
                pw = m.p_inst(p, q_used, n, wl["rho"])
                t.close(f"{tag}:power[{day}]", pw, tr["power_w"][i])
        if c:
            event_day, causes = day, c
            break
        x_prev = o[0] * N_CURVE / n
        if day in meas:
            mm = meas[day]
            zz = z_s[day - 1]
            q_bpd = o[0] * DAY_S / float(BBL_M3)
            t.close(f"{tag}:m_flow[{day}]", max(q_bpd * (1 + 0.015 * float(zz[0])), 0.0),
                    mm["flow_bpd"])  # fmt: skip
            t.close(f"{tag}:m_intake[{day}]", p_in(wl, o[0]) / 1e5 + 0.3 * float(zz[1]),
                    mm["intake_bar"])  # fmt: skip
            t.close(f"{tag}:m_discharge[{day}]", p_out(wl, o[0]) / 1e5 + 0.3 * float(zz[2]),
                    mm["discharge_bar"])  # fmt: skip
            be = min(b, cal["severity"][-1])
            vib = float(np.interp(be, cal["severity"], cal["mean"])) + float(
                np.interp(be, cal["severity"], cal["std"])
            ) * float(z_v[day - 1])
            t.close(f"{tag}:m_vib[{day}]", vib, mm["vibration"])
    gen_event = rec["event"]
    if rec["status"] == "numerical_failure":
        t.fails.append(f"{tag}: generator numerical failure {rec['numerical_failure']}")
    elif ties:
        pass  # floating-point ties at a threshold are counted, not compared
    else:
        t.equal(f"{tag}:event_day", event_day, None if gen_event is None else gen_event["day"])
        t.equal(f"{tag}:causes", causes, [] if gen_event is None else gen_event["causes"])
    n_meas_expected = min(rec["measure_until"], (event_day or t_truth + 1) - 1)
    t.equal(f"{tag}:n_measurements", len(rec["measurements"]), n_meas_expected)
    return {"well": tag, "event_day": event_day, "causes": causes, "ties": ties,
            "f3_absence_confirmed_50_digits": f3_confirmed}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("export", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("the verifier must not import pumpguard")
    with gzip.open(args.export, "rt", encoding="utf-8") as fh:
        exp = json.load(fh)
    nv = nominal_values()
    t = Tally()
    gn = exp["nominal"]
    for k in ("q_eta_3600_bpd", "q_ref_bpd", "p0_w"):
        t.close(f"nominal:{k}", nv[k], gn[k], 1e-9)
    m = Model(nv)
    wells = [verify_well(rec, m, exp["config"], exp["calibration"], t) for rec in exp["wells"]]
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("pumpguard was imported during verification")
    f3 = [w for w in wells if w.get("f3_absence_confirmed_50_digits") is not None]
    summary = {
        "verifier": "scripts/phasec/verify_truthgen.py (no pumpguard import)",
        "numpy": np.__version__,
        "python": sys.version.split()[0],
        "nominal": {k: v for k, v in nv.items() if k not in ("decimal", "coef")},
        "nominal_generator": gn,
        "wells_checked": len(wells),
        "checks": t.checks,
        "failures": len(t.fails),
        "first_failures": t.fails[:50],
        "max_relative_difference": t.max_rel,
        "ties": sum(len(w.get("ties", [])) for w in wells),
        "f3_events": len(f3),
        "f3_confirmed": sum(bool(w["f3_absence_confirmed_50_digits"]) for w in f3),
        # registration 3.4: an F3 the verifier does not confirm is outcome N, never F3
        "f3_unconfirmed_to_be_classed_N": [
            w["well"] for w in f3 if not w["f3_absence_confirmed_50_digits"]
        ],
        "result": "PASS" if not t.fails and all(
            w["f3_absence_confirmed_50_digits"] for w in f3) else "FAIL",
    }  # fmt: skip
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("result", "wells_checked", "checks", "failures")}))
    return 0 if summary["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
