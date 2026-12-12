#!/usr/bin/env python
"""Independent CW3 derivative implementation I-B (registration 4.2 and 4.3).

Does **not** import ``pumpguard``. It rebuilds the static measurement map from the
registered text (the exact C0 cubic and BEP of ``verify_truthgen.py``, the nominal well),
re-solves every operating point with ``mpmath.findroot`` at 50 digits, and differentiates by
central differences with Richardson extrapolation (no complex step). It then

1. compares its Jacobians with the package's (I-A, read from the input file) entry by entry:
   |J_A - J_B| <= atol + rtol max(|J_A|, |J_B|), rtol 1e-7, atol 1e-10 max|J| per matrix;
2. computes the structural (generic local) rank of each sensor set and of the registered
   parameter blocks as the maximum rank over the 20 random points, in 50-digit arithmetic
   with relative tolerance 1e-30 (not a differential-algebra proof).

Usage: python -I scripts/phasec/verify_identifiability.py IA.json --out SUMMARY.json
"""

from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import mpmath as mp

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_truthgen as vt  # noqa: E402  (no pumpguard import either)

mp.mp.dps = 50
RTOL, ATOL_REL = mp.mpf("1e-7"), mp.mpf("1e-10")
STRUCT_RTOL = mp.mpf("1e-30")
PARAMS = (
    "a_h",
    "a_q",
    "e_p",
    "u_pi",
    "u_f",
    "dp_r",
    "g_rho",
    "b_flow",
    "b_in",
    "b_dis",
    "w",
    "kappa",
)
H0 = mp.mpf("1e-6")  # first step, normalised units
LEVELS = 5
SETS = {
    "S0": (("nref",), False),
    "S1": (("lo", "nref", "hi"), False),
    "S2": (("nref",), True),
    "S3": (("comm", "nref"), False),
}
SPEED = {"nref": mp.mpf(1), "lo": mp.mpf("0.95"), "hi": mp.mpf("1.05"), "comm": mp.mpf(1)}
BLOCKS = {
    "S0": [("a_h", "w"), ("a_h", "a_q"), ("w", "kappa")],
    "S1": [("a_h", "w"), ("a_h", "a_q")],
    "S2": [("w", "kappa"), ("a_h", "w")],
    "S3": [("a_h", "w"), ("w", "g_rho")],
}


def fr(x: Fraction | int) -> mp.mpf:
    x = Fraction(x)
    return mp.mpf(x.numerator) / x.denominator


class MpModel:
    def __init__(self) -> None:
        nv = vt.nominal_values()
        self.c = [fr(f) for f in vt.exact_cubic()]
        self.q_eta = mp.mpf(str(nv["decimal"]["q_eta"]))
        self.q_max = fr(vt.bpd_m3s(2000))
        self.q_r = fr(vt.bpd_m3s(vt.Q_R_BPD))
        bbl = fr(vt.BBL_M3)
        self.to_bpd = 86400 / bbl
        self.g = mp.mpf("9.80665")
        s_max = self.q_eta * self.poly(self.q_eta) / (1 + self.q_eta / self.q_r)
        self.p0 = 1000 * self.g * s_max / fr(vt.ETA_MAX)
        self.well = {
            "p_r": mp.mpf(90) * 10**5,
            "pi": 30 * bbl / 86400 / 10**5,
            "k": mp.mpf(4) * 10**5 / (1000 * bbl / 86400) ** 2,
            "rho": mp.mpf(950),
            "p_wh": mp.mpf(10) * 10**5,
            "lift": mp.mpf(1500),
        }

    def poly(self, x: Any) -> Any:
        c = self.c
        return c[0] + x * (c[1] + x * (c[2] + x * c[3]))

    def parts(self, q: Any, t: dict[str, Any], nrel: Any) -> dict[str, Any]:
        r = nrel * mp.mpf(3500) / 3600
        alpha, beta = 1 + t["a_h"], 1 + t["a_q"]
        x = q / (beta * r)
        h_inst = alpha * 250 * r * r * self.poly(x)
        leak = t["kappa"] * beta * self.q_eta * r * mp.sqrt(self.poly(x) / self.poly(self.q_eta))
        qd = q - leak
        wl = self.well
        rho = wl["rho"] * (1 + t["g_rho"])
        p_in = wl["p_r"] + t["dp_r"] * 10**5 - qd / (wl["pi"] * (1 + t["u_pi"]))
        p_dis = wl["p_wh"] + rho * self.g * wl["lift"] + wl["k"] * (1 + t["u_f"]) * qd * qd
        resid = (1 - t["w"]) * h_inst - (p_dis - p_in) / (rho * self.g)
        power = (
            alpha * beta * (1 + t["e_p"]) * 250 * r**3 * self.p0 * (1 + x / self.q_r) * rho / 1000
        )
        y = [
            qd * self.to_bpd * (1 + t["b_flow"]),
            p_in / 10**5 + t["b_in"],
            p_dis / 10**5 + t["b_dis"],
            power,
        ]
        return {"resid": resid, "qd": qd, "y": y}

    def solve(self, t: dict[str, Any], nrel: Any, guess: float | None = None) -> Any:
        r = nrel * mp.mpf(3500) / 3600
        qmax = (1 + t["a_q"]) * self.q_max * r

        def g(q: Any) -> Any:
            return self.parts(q, t, nrel)["resid"]

        lo = mp.mpf(0)
        if self.parts(lo, t, nrel)["qd"] < 0:
            a, b = mp.mpf(0), qmax
            for _ in range(80):
                m = (a + b) / 2
                a, b = (m, b) if self.parts(m, t, nrel)["qd"] < 0 else (a, m)
            lo = b
        a, b = lo, qmax
        if not (g(a) > 0 > g(b)):
            return None
        if guess is None:
            for _ in range(60):  # coarse bracket in 50 digits
                m = (a + b) / 2
                a, b = (m, b) if g(m) > 0 else (a, m)
            guess = (a + b) / 2
        q = mp.findroot(
            g,
            (mp.mpf(guess), mp.mpf(guess) * (1 + mp.mpf("1e-12"))),
            solver="secant",
            tol=mp.mpf(10) ** (-2 * mp.mp.dps + 10),
        )
        if not (a <= q <= b) or abs(g(q)) > mp.mpf(10) ** (-mp.mp.dps + 8):
            raise RuntimeError("findroot left the bracket or did not converge")
        return q

    def readings(self, t: dict[str, Any], cond: str, guess: Any = None) -> tuple[list[Any], Any]:
        tt = dict(t)
        if cond == "comm":
            tt["w"] = mp.mpf(0)
        q = self.solve(tt, SPEED[cond], guess)
        if q is None:
            raise RuntimeError("infeasible operating point")
        return self.parts(q, tt, SPEED[cond])["y"], q


def jacobian(
    m: MpModel, theta: dict[str, Any], scales: dict[str, Any], cond: str
) -> dict[str, Any]:
    """Raw dy/dtheta (physical units), 4 x 12, by Richardson-extrapolated central differences."""
    y0, q0 = m.readings(theta, cond)
    cols, err = [], mp.mpf(0)
    for p in PARAMS:
        if cond == "comm" and p == "w":
            cols.append([mp.mpf(0)] * 4)
            continue
        table: list[list[list[Any]]] = []
        for k in range(LEVELS):
            h = H0 / 2**k
            yp, _ = m.readings({**theta, p: theta[p] + h * scales[p]}, cond, q0)
            ym, _ = m.readings({**theta, p: theta[p] - h * scales[p]}, cond, q0)
            row = [[(a - b) / (2 * h) for a, b in zip(yp, ym, strict=True)]]
            for j in range(1, k + 1):
                f = mp.mpf(4) ** j
                row.append(
                    [
                        (f * a - b) / (f - 1)
                        for a, b in zip(row[j - 1], table[k - 1][j - 1], strict=True)
                    ]
                )
            table.append(row)
        best, prev = table[-1][-1], table[-2][-2]
        err = max(
            err,
            max(abs(a - b) / (abs(a) + mp.mpf(10) ** -40) for a, b in zip(best, prev, strict=True)),
        )
        cols.append([v / scales[p] for v in best])
    jac = [[cols[j][i] for j in range(len(PARAMS))] for i in range(4)]
    return {"y": y0, "jac": jac, "richardson_rel_err": err}


def rank(rows: list[list[Any]]) -> tuple[int, list[str]]:
    a = mp.matrix(rows)
    s = mp.svd_r(a, compute_uv=False)
    sv = sorted((abs(s[i]) for i in range(len(s))), reverse=True)
    if not sv or sv[0] == 0:
        return 0, []
    return sum(v > STRUCT_RTOL * sv[0] for v in sv), [mp.nstr(v / sv[0], 5) for v in sv]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ia", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("the verifier must not import pumpguard")
    ia = json.loads(args.ia.read_text())
    scales = {k: mp.mpf(repr(v)) for k, v in ia["scales"].items()}
    m = MpModel()
    agree_fail: list[str] = []
    checks = 0
    max_ratio = mp.mpf(0)
    max_rich = mp.mpf(0)
    struct: dict[str, Any] = {
        s: {"set_rank": [], "blocks": {str(b): [] for b in BLOCKS[s]}} for s in SETS
    }
    for pt in ia["points"]:
        theta = {k: mp.mpf(repr(v)) for k, v in pt["theta"].items()}
        jb: dict[str, Any] = {}
        for cond in ("nref", "lo", "hi", "comm"):
            if cond not in pt["conditions"]:
                continue
            r = jacobian(m, theta, scales, cond)
            jb[cond] = r
            max_rich = max(max_rich, r["richardson_rel_err"])
            ja = pt["conditions"][cond]["jac"]
            amax = max(abs(mp.mpf(repr(v))) for row in ja for v in row)
            atol = ATOL_REL * amax
            for i in range(4):
                for j in range(len(PARAMS)):
                    a, b = mp.mpf(repr(ja[i][j])), r["jac"][i][j]
                    checks += 1
                    tol = atol + RTOL * max(abs(a), abs(b))
                    max_ratio = max(max_ratio, abs(a - b) / tol)
                    if abs(a - b) > tol:
                        agree_fail.append(f"{pt['label']}:{cond}:y{i}:{PARAMS[j]}")
        if not pt["label"].startswith("M3"):
            continue
        for s, (conds, power) in SETS.items():
            if not all(c in jb for c in conds):
                continue
            names = [p for p in PARAMS if power or p != "e_p"]
            nrow = 4 if power else 3
            rows = []
            for c in conds:
                y = jb[c]["y"]
                sd = [
                    mp.mpf("0.015") * y[0] / (1 + theta["b_flow"]),
                    mp.mpf("0.3"),
                    mp.mpf("0.3"),
                    mp.mpf("0.02") * y[3],
                ]
                for i in range(nrow):
                    rows.append(
                        [jb[c]["jac"][i][PARAMS.index(p)] * scales[p] / sd[i] for p in names]
                    )
            rk, sv = rank(rows)
            struct[s]["set_rank"].append({"point": pt["label"], "rank": rk, "sv_rel": sv})
            for blk in BLOCKS[s]:
                sub = [[row[names.index(c)] for c in blk] for row in rows]
                struct[s]["blocks"][str(blk)].append(rank(sub)[0])
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("pumpguard was imported during verification")
    structural = {
        s: {
            "parameters": 12 if SETS[s][1] else 11,
            "structural_rank": max((r["rank"] for r in v["set_rank"]), default=None),
            "per_point": v["set_rank"],
            "blocks": {
                b: {"structural_rank": max(x) if x else None, "per_point": x}
                for b, x in v["blocks"].items()
            },
        }
        for s, v in struct.items()
    }
    summary = {
        "verifier": "scripts/phasec/verify_identifiability.py (I-B; no pumpguard import)",
        "mpmath": mp.__version__,
        "dps": mp.mp.dps,
        "python": sys.version.split()[0],
        "richardson": {
            "h0": str(H0),
            "levels": LEVELS,
            "max_rel_change_last_level": mp.nstr(max_rich, 5),
        },
        "agreement": {
            "rtol": "1e-7",
            "atol": "1e-10 * max|J| per matrix",
            "entries": checks,
            "failures": len(agree_fail),
            "first_failures": agree_fail[:30],
            "max_diff_over_tolerance": mp.nstr(max_ratio, 5),
        },
        "structural": structural,
        "structural_rtol": "1e-30",
        "result": "PASS" if not agree_fail and checks > 0 else "FAIL",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"result": summary["result"], "entries": checks, "failures": len(agree_fail)}))
    return 0 if summary["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
