"""PB-G1 supplementary B3 verification, independent side (does NOT import ``pumpguard``).

Recomputes every value written by ``b3_supplementary_package.py`` from its own closed forms:
the C1 curves are redrawn from PCG64(20261213) and their derived parameters computed here
(helpers of ``verify_generic.py``, which also does not import ``pumpguard``); C0 uses this
side's own least-squares fit of the invented catalog points and its own power scale. Package
values are compared with the registered fitted-value class (rtol 1e-9, atol 1e-9 * S_q), and
the unit conversions with this side's own exact constants (closed-form class, 1e-12).
NumPy is used for the RNG and for element-wise arithmetic only (no polynomial, eigenvalue or
linear-algebra routines).

    python scripts/phaseb/b3_supplementary_verify.py DIR \
        --registered-parameters docs/results/phase-b/g1/c1_parameters.csv
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("phaseb_verify_generic", HERE / "verify_generic.py")
if _spec is None or _spec.loader is None:
    raise ImportError("verify_generic.py not found")
VG = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(VG)

G, RHO, Q_REF, H_REF, N_REF, F_REF = VG.G, VG.RHO, VG.Q_REF, VG.H_REF, VG.N_REF, VG.F_REF
BBL, FT, BAR = VG.BBL, VG.FT, VG.BAR
PSI = 0.45359237 * 9.80665 / 0.0254**2  # lbf/in^2 in Pa, from exact definitions
FREQUENCIES_HZ = (40.0, 50.0, 60.0, 70.0)
BASES = ("frequency_ratio", "rpm_ratio")
STAGES = 250


class Tally:
    def __init__(self) -> None:
        self.props: dict[str, dict[str, Any]] = {}

    def check(
        self, name: str, got: np.ndarray, want: np.ndarray, scale: float, rtol: float, where: str
    ) -> None:
        got, want = np.asarray(got, dtype=float), np.asarray(want, dtype=float)
        diff = np.abs(got - want)
        bad = ~(diff <= rtol * scale + rtol * np.maximum(np.abs(got), np.abs(want)))
        d = self.props.setdefault(name, {"checked": 0, "failed": 0, "max_abs_error": 0.0,
                                         "failures": []})  # fmt: skip
        d["checked"] += int(got.size)
        d["failed"] += int(bad.sum())
        d["max_abs_error"] = max(d["max_abs_error"], float(np.max(diff)))
        for k in np.flatnonzero(bad)[: max(0, 50 - len(d["failures"]))]:
            d["failures"].append({"where": where, "index": int(k), "got": float(got[k]),
                                  "want": float(want[k])})  # fmt: skip


def horner(coef: list[float], x: np.ndarray) -> np.ndarray:
    r = np.zeros_like(x)
    for c in reversed(coef):
        r = r * x + c
    return r


def c1_params() -> list[dict[str, float]]:
    rng = np.random.Generator(np.random.PCG64(VG.SEED))
    out = []
    for i in range(200):
        x_max = float(rng.uniform(1.5, 3.0))
        a = float(rng.uniform(-0.3, 0.3))
        c = float(rng.uniform(0.2, 2.0))
        eta_max = float(rng.uniform(0.30, 0.80))
        b = (0.9 + a * x_max) / x_max**2
        _, s_max, _ = VG.s_max_c1(a, b, c, x_max)
        p0 = RHO * G * Q_REF * H_REF * s_max / eta_max
        out.append({"index": i, "x_max": x_max, "a": a, "c": c, "eta_max": eta_max, "b": b,
                    "p0": p0})  # fmt: skip
    return out


def c0_model() -> dict[str, Any]:
    q_bpd = (0, 300, 600, 900, 1200, 1500, 1800, 2000)
    h_ft = (20.5, 20.1, 19.1, 17.6, 15.6, 13.1, 10.0, 7.6)
    qs = [qb * BBL / 86400 for qb in q_bpd]
    hs = [hf * FT for hf in h_ft]
    q0, q1 = qs[0], qs[-1]
    head_t = VG.lstsq_poly([(2 * q - (q0 + q1)) / (q1 - q0) for q in qs], hs, 3)
    q_r = 1200 * BBL / 86400
    head_x = VG.compose_linear(head_t, -(q0 + q1) / (q1 - q0), 2 * q_r / (q1 - q0))
    num = VG.padd(
        VG.pmul(VG.padd(head_x, VG.pmul([0.0, 1.0], VG.der(head_x))), [1.0, 1.0]),
        VG.pscale(VG.pmul([0.0, 1.0], head_x), -1.0),
    )
    x_end = q1 / q_r
    cands = [x_end, *VG.real_roots(num, 0.0, x_end)]
    s_max = max(x * VG.ev(head_x, x) / (1 + x) for x in cands)
    p0 = RHO * G * q_r * s_max / 0.60
    return {"head_t": head_t, "q0": q0, "q1": q1, "q_r": q_r, "p0": p0, "n_ref": 3600.0,
            "f_ref": 60.0}  # fmt: skip


def analytic(name: str, prm: dict[str, Any], q: np.ndarray, s: float) -> dict[str, np.ndarray]:
    """Stage head, power at reference density, at flow q and speed ratio s (closed forms)."""
    if name == "C0":
        t = (2 * (q / s) - (prm["q0"] + prm["q1"])) / (prm["q1"] - prm["q0"])
        head = s * s * horner(prm["head_t"], t)
        power = s**3 * prm["p0"] * (1 + (q / s) / prm["q_r"])
    else:
        x = q / (s * Q_REF)
        head = s * s * H_REF * (1 + prm["a"] * x - prm["b"] * x * x)
        power = s**3 * prm["p0"] * (1 + prm["c"] * x)
    return {"head": head, "power": power}


def verify(run_dir: Path, registered: Path) -> dict[str, Any]:
    tally = Tally()
    params = c1_params()
    # preserve the registered curves: redrawn parameters equal the archived registered ones
    with registered.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    same = len(rows) == 200 and all(
        [float(r[k]) for k in ("x_max", "a", "c", "eta_max")]
        == [p["x_max"], p["a"], p["c"], p["eta_max"]]
        and VG.agree(float(r["p0_w"]), p["p0"], 1e-12, 0.0)
        for r, p in zip(rows, params, strict=True)
    )
    tally.check("registered_parameters_preserved", np.array([float(same)]), np.array([1.0]), 0.0,
                0.0, "c1_parameters.csv")  # fmt: skip
    c0 = c0_model()
    present = {f.stem for f in (run_dir / "arrays").glob("*.npz")}
    names = [n for n in [f"C1-{p['index']:03d}" for p in params] + ["C0"] if n in present]
    for name in names:
        prm = c0 if name == "C0" else params[int(name[3:])]
        f_ref = c0["f_ref"] if name == "C0" else F_REF
        n1 = c0["n_ref"] if name == "C0" else N_REF
        h_s = (
            float(analytic(name, prm, np.array([c0["q_r"]]), 1.0)["head"][0])
            if name == "C0"
            else H_REF
        )
        p_s = prm["p0"]
        t_s = p_s / (2 * math.pi * n1 / 60)
        dp_s = RHO * G * h_s
        data = np.load(run_dir / "arrays" / f"{name}.npz")
        q = data["ref_q"]
        ref = analytic(name, prm, q, 1.0)
        tally.check("ref_head", data["ref_head"], ref["head"], h_s, 1e-9, name)
        tally.check("ref_power", data["ref_power"], ref["power"], p_s, 1e-9, name)
        # units with this side's own constants
        tally.check(
            "units_bpd", data["unit_bpd"], q * 86400 / BBL, q[-1] * 86400 / BBL, 1e-12, name
        )
        tally.check("units_ft", data["unit_ft"], data["ref_head"] / FT, h_s / FT, 1e-12, name)
        tally.check(
            "units_bar", data["unit_bar"], data["ref_pressure"] / BAR, dp_s / BAR, 1e-12, name
        )
        tally.check(
            "units_psi", data["unit_psi"], data["ref_pressure"] / PSI, dp_s / PSI, 1e-12, name
        )
        tally.check(
            "units_bpd_round_trip_own", data["unit_bpd"] * BBL / 86400, q, q[-1], 1e-12, name
        )
        for f in FREQUENCIES_HZ:
            for basis in BASES:
                key = f"{basis}_{int(f)}"
                where = f"{name} {key}"
                s = f / f_ref  # N = N_ref f / f_ref under both bases (slip ignored)
                n2 = float(data[f"{key}_speed_rpm"][0])
                tally.check("speed", np.array([n2]), np.array([n1 * s]), n1, 1e-15, where)
                q2 = q * s
                an = analytic(name, prm, q2, s)
                head, power = an["head"], an["power"]
                omega = 2 * math.pi * n2 / 60
                eta = np.where(q2 > 0, RHO * G * q2 * head / power, 0.0)
                tally.check("head", data[f"{key}_head"], head, h_s, 1e-9, where)
                tally.check("power", data[f"{key}_power"], power, p_s, 1e-9, where)
                tally.check("torque", data[f"{key}_torque"], power / omega, t_s, 1e-9, where)
                tally.check("efficiency", data[f"{key}_efficiency"], eta, 1.0, 1e-9, where)
                tally.check(
                    "power_rho850", data[f"{key}_power_rho850"], 0.85 * power, p_s, 1e-9, where
                )
                tally.check("pressure", data[f"{key}_pressure"], RHO * G * head, dp_s, 1e-9, where)
                tally.check("pressure_rho850", data[f"{key}_pressure_rho850"], 850.0 * G * head,
                            dp_s, 1e-9, where)  # fmt: skip
                tally.check("head_250_stages", data[f"{key}_head_250"], STAGES * head,
                            STAGES * h_s, 1e-9, where)  # fmt: skip
                tally.check("power_250_stages", data[f"{key}_power_250"], STAGES * power,
                            STAGES * p_s, 1e-9, where)  # fmt: skip
                tally.check("efficiency_250_stages", data[f"{key}_efficiency_250"], eta, 1.0, 1e-9,
                            where)  # fmt: skip
    for d in tally.props.values():
        d["status"] = "PASS" if d["failed"] == 0 else "FAIL"
    total = sum(d["checked"] for d in tally.props.values())
    failed = sum(d["failed"] for d in tally.props.values())
    return {
        "kind": "independent check of the supplementary B3 verification (no pumpguard import)",
        "overall": "PASS" if failed == 0 else "FAIL",
        "curves": len(names),
        "total_checked": total,
        "total_failed": failed,
        "properties": tally.props,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--registered-parameters", type=Path, required=True)
    args = ap.parse_args(argv)
    res = verify(args.run_dir, args.registered_parameters)
    (args.run_dir / "verifier_summary.json").write_text(json.dumps(res, indent=1) + "\n",
                                                        encoding="utf-8")  # fmt: skip
    print(f"independent side: {res['overall']}, {res['total_checked']} checks, "
          f"{res['total_failed']} failed")  # fmt: skip
    return 0 if res["overall"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
