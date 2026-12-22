"""D2-a E1-W: wear during commissioning and in the operational window (owner items 1 and 4,
2026-12-22 18:37Z). Development only; no well generator, no planning or evaluation well.

Fixtures: the 23 PC-G2 analysis points, readings from the Phase C measurement map with the
registered noise (flow 1.5 % relative, gauges 0.3 bar). Wear follows the generator's D-H1
law from day 1: w_d = w_(d-1) + max(r + 0.0001 z_d, 0) with rate r. Commissioning: days
2-29 on the D4 schedule (``d2a.d4_speed_factor``, 9/10/9 interleaved) with w = w_d.
Operational window: one N_ref reading per day on days D-29 .. D with
w = w_point + (w_d - w_D) (clipped at 0), so the point's w is the current-day wear w_ref(D).

Estimators (all with the 2x prior and correction C-1):
* old-mean: commissioning assumes w = 0, window-mean level (E1 runs 1-2);
* c2-mean:  day-zero intercept C-2 (commissioning wear rate fitted), window mean;
* old-ll:   w = 0 commissioning, local-linear level at day D (C-4);
* c2-ll:    C-2 + C-4 (proposed).
Each is scored against the current-day wear w_ref(D) with the E1 bands (SD ratio 0.95-1.05,
abs bias <= 0.25 RMS propagated SD, coverage 0.93-0.97). The window means are also scored
against the window-average wear (report only).

Settings: rate 0 without wear noise (the E1 run-2 condition) and rates 1e-4, 3e-4, 5e-4
(generator range) with the generator's wear noise. Early window (c2-ll, rate 5e-4): the
first k operational days (k = 2 .. 30), target day 29 + k; MIN_OP_READINGS = 7 was fixed
before this script was run.

RNG ``default_rng([20261228, point, setting, purpose])``. 20261228 is new (20261219-20261227
used or reserved).

Usage: python scripts/phased/d2a_e1_wear.py OUT.json [--reps 2000] [--early-reps 1000]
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

SEED = 20261228
DAY = 86400.0 / 0.158987294928  # m^3/s -> bbl/d
WEAR_NOISE = 0.0001
SETTINGS = ((0.0, 0.0), (1e-4, WEAR_NOISE), (3e-4, WEAR_NOISE), (5e-4, WEAR_NOISE))
EARLY_K = (2, 3, 5, 7, 10, 15, 20, 25, 30)
COMM_DAYS = np.arange(d2a.COMMISSION_FIRST_DAY, d2a.COMMISSION_LAST_DAY + 1)
TARGET_DAY = 365
BANDS = {"sd_ratio": (0.95, 1.05), "coverage": (0.93, 0.97), "bias_sd": 0.25}
ESTIMATORS = ("old-mean", "c2-mean", "old-ll", "c2-ll")


class Truth:
    """Noise-free readings [q (m^3/s), p_in, p_dis] at relative speed nrel and wear w, by
    linear interpolation on a fine w grid (spacing 2.5e-4; max interpolation error far
    below the gauge noise)."""

    def __init__(self, theta: dict, nrels: tuple[float, ...], w_lo: float, w_hi: float):
        m = _map()
        self.grid = np.arange(max(w_lo, 0.0), w_hi + 5e-4, 2.5e-4)
        self.tab: dict[float, np.ndarray] = {}
        for nrel in nrels:
            n = nrel * N_REF_RPM
            rows = []
            for w in self.grid:
                th = dict(theta)
                th["w"] = float(w)
                y = m.readings(m.solve(th, n), th, n)
                rows.append([float(y[0]) / DAY, float(y[1]), float(y[2])])
            self.tab[nrel] = np.array(rows)

    def __call__(self, nrel: float, w: np.ndarray) -> np.ndarray:
        t = self.tab[nrel]
        return np.column_stack([np.interp(w, self.grid, t[:, j]) for j in range(3)])


def _path(rng: np.random.Generator, rate: float, noise: float, days: int) -> np.ndarray:
    steps = np.maximum(rate + noise * rng.standard_normal(days), 0.0)
    return np.concatenate([[0.0], np.cumsum(steps)])  # index = day


def _noisy(y: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    z = rng.standard_normal((len(y), 3))
    q = y[:, 0] * (1.0 + d2a.FLOW_REL_SD * z[:, 0])
    p_in = y[:, 1] + d2a.GAUGE_SD_BAR * z[:, 1]
    p_dis = y[:, 2] + d2a.GAUGE_SD_BAR * z[:, 2]
    return q, d2a.measured_head(p_in, p_dis, d2a.CurveModel.phase_c())


def _stats(w_hat: list, sd: list, target: list, fails: dict) -> dict:
    w_hat, sd, target = np.array(w_hat), np.array(sd), np.array(target)
    ok = np.isfinite(w_hat) & np.isfinite(sd)
    err = w_hat[ok] - target[ok]
    sd = sd[ok]
    n = int(ok.sum())
    if n < 3:
        return {"reps": n, "fallback_reasons": fails}
    rms = float(np.sqrt(np.mean(sd**2)))
    emp = float(np.std(err, ddof=1))
    return {
        "reps": n,
        "bias": float(err.mean()),
        "emp_sd": emp,
        "rms_prop_sd": rms,
        "sd_ratio": emp / rms,
        "bias_over_sd": float(err.mean() / rms),
        "bias_mcse_over_sd": float(emp / np.sqrt(n) / rms),
        "coverage": float(np.mean(np.abs(err) <= 1.96 * sd)),
        "mse": float(np.mean(err**2)),
        "fallback_reasons": fails,
    }


def run_point(args: tuple) -> dict:
    idx, reps, early_reps = args
    model = d2a.CurveModel.phase_c()
    p = analysis_points()[idx]
    th = p["theta"]
    w_pt = float(th["w"])
    comm_nrel = [d2a.d4_speed_factor(int(d)) for d in COMM_DAYS]
    truth = Truth(th, d2a.D4_CYCLE, 0.0, max(w_pt, 0.0) + 0.03)
    out: dict = {"label": p["label"], "w": w_pt, "kappa": th["kappa"], "settings": {}}
    win = np.arange(TARGET_DAY - d2a.OP_WINDOW_DAYS + 1, TARGET_DAY + 1)

    def commissioning(rng, path):
        y = np.vstack(
            [truth(nr, np.array([path[d]])) for nr, d in zip(comm_nrel, COMM_DAYS, strict=True)]
        )
        q, h = _noisy(y, rng)
        n = np.array(comm_nrel) * N_REF_RPM
        f_old = d2a.fit_commissioning(n, q, h, model, eiv_correction=True)
        f_c2 = d2a.fit_commissioning(n, q, h, model, eiv_correction=True, t=COMM_DAYS.astype(float))
        return f_old, f_c2

    for si, (rate, noise) in enumerate(SETTINGS):
        rng = np.random.default_rng([SEED, idx, si, 0])
        res: dict = {k: ([], [], [], {}) for k in ESTIMATORS}
        mean_vs_avg: dict = {k: ([], [], [], {}) for k in ("old-mean", "c2-mean")}
        r_hat = []
        for _ in range(reps):
            path = _path(rng, rate, noise, TARGET_DAY)
            f_old, f_c2 = commissioning(rng, path)
            r_hat.append(f_c2.r)
            w_win = np.maximum(w_pt + (path[win] - path[TARGET_DAY]), 0.0)
            q, h = _noisy(truth(1.0, w_win), rng)
            n = np.full(len(q), N_REF_RPM)
            dt = (win - TARGET_DAY).astype(float)
            for name, fit, ll in (
                ("old-mean", f_old, False),
                ("c2-mean", f_c2, False),
                ("old-ll", f_old, True),
                ("c2-ll", f_c2, True),
            ):
                est = d2a.estimate_wear(
                    fit, n, q, h, model, eiv_correction=True, dt=dt if ll else None
                )
                reasons = list(fit.reasons) + list(est.reasons)
                acc = res[name]
                for r in reasons:
                    acc[3][r] = acc[3].get(r, 0) + 1
                acc[0].append(est.w)
                acc[1].append(est.sd)
                acc[2].append(w_win[-1])
                if not ll:
                    m2 = mean_vs_avg[name]
                    m2[0].append(est.w)
                    m2[1].append(est.sd)
                    m2[2].append(float(np.mean(w_win)))
        out["settings"][f"r{rate:g}_noise{noise:g}"] = {
            "vs_current_day": {k: _stats(*v) for k, v in res.items()},
            "mean_vs_window_average": {k: _stats(*v) for k, v in mean_vs_avg.items()},
            "c2_rate_hat": {
                "mean": float(np.nanmean(r_hat)),
                "sd": float(np.nanstd(r_hat)),
                "true_rate_plus_clip": float(np.mean(np.maximum(rate + noise * 0, 0))),
            },
        }

    # Early window: first k operational days, c2-ll, generator's top rate.
    rng = np.random.default_rng([SEED, idx, len(SETTINGS), 1])
    early: dict = {k: ([], [], [], {}) for k in EARLY_K}
    for _ in range(early_reps):
        last = 29 + max(EARLY_K)
        path = _path(rng, 5e-4, WEAR_NOISE, last)
        _, f_c2 = commissioning(rng, path)
        days = np.arange(30, last + 1)
        w_ops = np.maximum(w_pt + (path[days] - path[last]), 0.0)
        q_all, h_all = _noisy(truth(1.0, w_ops), rng)
        for k in EARLY_K:
            q, h = q_all[:k], h_all[:k]
            dt = (days[:k] - days[k - 1]).astype(float)
            est = d2a.estimate_wear(
                f_c2, np.full(k, N_REF_RPM), q, h, model, eiv_correction=True, dt=dt
            )
            acc = early[k]
            for r in list(f_c2.reasons) + list(est.reasons):
                acc[3][r] = acc[3].get(r, 0) + 1
            acc[0].append(est.w)
            acc[1].append(est.sd)
            acc[2].append(w_ops[k - 1])
    out["early_c2_ll_r5e-4"] = {str(k): _stats(*v) for k, v in early.items()}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--early-reps", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--points", type=str, default="")
    a = ap.parse_args()
    idx = [int(i) for i in a.points.split(",")] if a.points else list(range(len(analysis_points())))
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(run_point, [(i, a.reps, a.early_reps) for i in idx]))
    lo, hi = BANDS["sd_ratio"]
    clo, chi = BANDS["coverage"]
    summary: dict = {}
    for s in res[0]["settings"]:
        summary[s] = {}
        for k in ESTIMATORS:
            v = [r["settings"][s]["vs_current_day"][k] for r in res]
            summary[s][k] = {
                "sd_ratio_pass": sum(lo <= x.get("sd_ratio", -1) <= hi for x in v),
                "bias_pass": sum(abs(x.get("bias_over_sd", 9)) <= BANDS["bias_sd"] for x in v),
                "coverage_pass": sum(clo <= x.get("coverage", -1) <= chi for x in v),
                "bias_over_sd_range": [
                    min(x.get("bias_over_sd", np.nan) for x in v),
                    max(x.get("bias_over_sd", np.nan) for x in v),
                ],
                "coverage_range": [
                    min(x.get("coverage", np.nan) for x in v),
                    max(x.get("coverage", np.nan) for x in v),
                ],
                "points": len(v),
            }
    a.out.write_text(
        json.dumps(
            {
                "schema": "pumpguard.phased.d2a_e1_wear/1",
                "seed": SEED,
                "bands": BANDS,
                "settings": [list(x) for x in SETTINGS],
                "target_day": TARGET_DAY,
                "min_op_readings": d2a.MIN_OP_READINGS,
                "summary": summary,
                "points": res,
            },
            indent=1,
        )
    )
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
