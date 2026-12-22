"""D2-a E1 verification on development fixtures (v2.1 §5.5). Development only.

Fixtures: the 23 PC-G2 analysis points (``pumpguard.phasec.identifiability.analysis_points``),
clearance leakage kappa as drawn. Readings come from the Phase C measurement map with the
registered generator noise (flow 1.5 % relative, gauges 0.3 bar each). Design: D4
commissioning 28 readings at 0.90/1.00/1.10 N_ref (9/10/9) with w = 0, then an operational
window of 90 readings at N_ref at the point's w. No well generator, no planning or
evaluation well, no key.

Checks per point (2x prior, decision setting):
* E1-1 empirical SD of w_hat / RMS propagated SD within 0.95-1.05 (iid readings);
* E1-2 abs(bias) <= 0.25 x RMS propagated SD; bias, SD and MSE reported separately;
* E1-3 coverage of w_hat +- 1.96 SD within 0.93-0.97.
Report-only: E1-PRIOR (1x prior, free nuisances) and E1-SENS (load-dependent slip and random
speed error; the estimator uses the drive speed).

RNG: ``numpy.random.default_rng([seed, point_index, variant_index, setting_index])`` with seed
20261222 for run 1 (no correction; archived as failed) and 20261226 for run 2 (correction
C-1). Run 1's speed-error sensitivity rows used an invalid simulation (the error was put on
the speed seen by IC-1); from run 2 the error is on the actual speed and the estimator uses
the commanded speed.

Usage: python scripts/phased/d2a_e1.py OUT.json --run 2 [--reps 4000] [--sens-reps 1000]
[--workers 4] [--points 0,1,...]
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpguard.phasec.identifiability import _map, analysis_points  # noqa: E402
from pumpguard.phasec.model import N_REF_RPM  # noqa: E402
from pumpguard.phased import d2a  # noqa: E402

SEED_RUN1 = 20261222  # E1 run 1 (no correction), archived as failed
SEED_RUN2 = 20261226  # E1 run 2 (correction C-1)
DESIGN = ((0.90, 9), (1.00, 10), (1.10, 9))
N_OP = 90
DAY = 86400.0 / 0.158987294928  # m^3/s -> bbl/d
VARIANTS = {"prior2x": d2a.PRIOR_SD_2X, "prior1x": d2a.PRIOR_SD_1X, "free": None}
SENS = [(s0, sn) for s0 in (0.0, 0.02, 0.04) for sn in (0.0, 0.002, 0.005)]
BANDS = {"sd_ratio": (0.95, 1.05), "coverage": (0.93, 0.97), "bias_sd": 0.25}


def _truth(theta: dict, nrel_list: list[float], w: float, slip0: float, p_rated: float):
    """Noise-free delivered flow (with b_flow) and gauge pressures at actual speed; the drive
    speed is nrel * N_ref; actual speed N = N_drive (1 - slip0 P / P_rated). Columns:
    n_drive, n_act, q, p_in, p_dis, then dq/dN, dp_in/dN, dp_dis/dN at the actual speed
    (central differences, used to apply a small random actual-speed error, E1-SENS)."""
    m = _map()
    th = dict(theta)
    th["w"] = w
    rows = []
    cache: dict[float, tuple] = {}
    for nrel in nrel_list:
        if nrel not in cache:
            n_drive = nrel * N_REF_RPM
            n_act = n_drive
            for _ in range(3 if slip0 > 0 else 1):  # slip depends on power at actual speed
                q = m.solve(th, n_act)
                power = float(m.parts(q, th, n_act)["power"])
                n_act = n_drive * (1.0 - slip0 * power / p_rated)

            def read(nn: float) -> np.ndarray:
                y = m.readings(m.solve(th, nn), th, nn)
                return np.array([float(y[0]) / DAY, float(y[1]), float(y[2])])

            dn = 1e-3 * n_act
            dy = (read(n_act + dn) - read(n_act - dn)) / (2 * dn)
            cache[nrel] = (n_drive, n_act, *read(n_act), *dy)
        rows.append(cache[nrel])
    return np.array(rows)


def _p_rated() -> float:
    m = _map()
    t = dict(analysis_points()[0]["theta"])
    n = 1.10 * N_REF_RPM
    return float(m.parts(m.solve(t, n), t, n)["power"])


def _noisy(rows: np.ndarray, rng: np.random.Generator, sigma_n: float):
    """Registered sensor noise; with sigma_n > 0 the actual speed of each reading deviates
    randomly from its (slip-shifted) value by a relative N(0, sigma_n^2) error, applied to the
    true readings to first order. The estimator always uses the commanded drive speed."""
    z = rng.standard_normal((len(rows), 3))
    base = rows[:, 2:5].copy()
    if sigma_n > 0:
        dn = rows[:, 1] * sigma_n * rng.standard_normal(len(rows))
        base = base + rows[:, 5:8] * dn[:, None]
    q = base[:, 0] * (1.0 + d2a.FLOW_REL_SD * z[:, 0])
    p_in = base[:, 1] + d2a.GAUGE_SD_BAR * z[:, 1]
    p_dis = base[:, 2] + d2a.GAUGE_SD_BAR * z[:, 2]
    return rows[:, 0], q, p_in, p_dis


def run_point(args: tuple) -> dict:
    idx, reps, sens_reps, seed, eiv = args
    model = d2a.CurveModel.phase_c()
    p = analysis_points()[idx]
    t = p["theta"]
    p_rated = _p_rated()
    comm_n = [nrel for nrel, c in DESIGN for _ in range(c)]
    out: dict = {"label": p["label"], "w": t["w"], "kappa": t["kappa"], "variants": {}, "sens": {}}

    def mc(prior, rng, reps_, slip0, sigma_n):
        rc = _truth(t, comm_n, 0.0, slip0, p_rated)
        ro = _truth(t, [1.0] * N_OP, t["w"], slip0, p_rated)
        w_hat, sd, fails = [], [], {}
        for _ in range(reps_):
            n, q, pi, pd = _noisy(rc, rng, sigma_n)
            fit = d2a.fit_commissioning(
                n, q, d2a.measured_head(pi, pd, model), model, prior_sd=prior, eiv_correction=eiv
            )
            n2, q2, pi2, pd2 = _noisy(ro, rng, sigma_n)
            est = d2a.estimate_wear(
                fit, n2, q2, d2a.measured_head(pi2, pd2, model), model, eiv_correction=eiv
            )
            for r in list(fit.reasons) + list(est.reasons):
                fails[r] = fails.get(r, 0) + 1
            w_hat.append(est.w)
            sd.append(est.sd)
        w_hat, sd = np.array(w_hat), np.array(sd)
        finite = np.isfinite(sd) & np.isfinite(w_hat)
        n_nonfinite = int((~finite).sum())
        w_hat, sd = w_hat[finite], sd[finite]
        reps_ = int(finite.sum())
        err = w_hat - t["w"]
        rms_sd = float(np.sqrt(np.mean(sd**2)))
        emp_sd = float(np.std(w_hat, ddof=1))
        return {
            "reps": reps_,
            "bias": float(err.mean()),
            "bias_mcse": float(emp_sd / np.sqrt(reps_)),
            "emp_sd": emp_sd,
            "rms_prop_sd": rms_sd,
            "sd_ratio": emp_sd / rms_sd,
            "sd_ratio_mcse": float(emp_sd / rms_sd / np.sqrt(2 * (reps_ - 1))),
            "bias_over_sd": float(err.mean() / rms_sd),
            "mse": float(np.mean(err**2)),
            "coverage": float(np.mean(np.abs(err) <= 1.96 * sd)),
            "fallback_reasons": fails,
            "nonfinite": n_nonfinite,
        }

    for vi, (name, prior) in enumerate(VARIANTS.items()):
        out["variants"][name] = mc(prior, np.random.default_rng([seed, idx, vi, 0]), reps, 0.0, 0.0)
    for si, (s0, sn) in enumerate(SENS):
        if s0 == 0 and sn == 0:
            continue
        rng = np.random.default_rng([seed, idx, 0, si + 1])
        out["sens"][f"slip{s0}_sn{sn}"] = mc(d2a.PRIOR_SD_2X, rng, sens_reps, s0, sn)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--reps", type=int, default=4000)
    ap.add_argument("--sens-reps", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--points", type=str, default="")
    ap.add_argument("--run", type=int, choices=(1, 2), default=2)
    a = ap.parse_args()
    idx = [int(i) for i in a.points.split(",")] if a.points else list(range(len(analysis_points())))
    seed, eiv = (SEED_RUN1, False) if a.run == 1 else (SEED_RUN2, True)
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(run_point, [(i, a.reps, a.sens_reps, seed, eiv) for i in idx]))
    v = [r["variants"]["prior2x"] for r in res]
    lo, hi = BANDS["sd_ratio"]
    clo, chi = BANDS["coverage"]
    summary = {
        "E1-1_sd_ratio_pass": sum(lo <= x["sd_ratio"] <= hi for x in v),
        "E1-2_bias_pass": sum(abs(x["bias_over_sd"]) <= BANDS["bias_sd"] for x in v),
        "E1-3_coverage_pass": sum(clo <= x["coverage"] <= chi for x in v),
        "points": len(v),
    }
    a.out.write_text(
        json.dumps(
            {
                "schema": "pumpguard.phased.d2a_e1/1",
                "seed": seed,
                "eiv_correction": eiv,
                "run": a.run,
                "bands": BANDS,
                "summary": summary,
                "points": res,
            },
            indent=1,
        )
    )
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
