"""Registered D2 E1 Monte Carlo tests (PD-G0a v3.1 §6 table), run once at Freeze 1.

Settings (fixed before any planning well exists): commissioning days 2..29; window
[max(d - 89, 2), d] for d in {60 (shared readings), 120, 300}; y_t = O + r t + e_t with
r = 0.0002 / day, sigma = 0.005, e_t iid or AR(1) (stationary); the engine's noise floor
noise_sd = sigma; 10,000 series per setting; fixture entropy bytes(range(132, 164)).

* contrast variance (OLS surrogate, iota = 1): empirical SD of L~ - O^ - r d over predicted
  sqrt(mean V1): iid in [0.95, 1.05]; AR(1) rho in {0.3, 0.6, 0.9} in [0.90, 1.10];
* Theil-Sen vs surrogate (iid, iota = 1/sqrt(0.91)): empirical SD of L^ - O^ - r d over
  predicted in [0.90, 1.10];
* pre-test coverage (d = 120, iid, full estimator incl. the 3-SE rule and the mixture
  variance): coverage of +-1.96 SD in [0.93, 0.97] for z_true in {0, 1, 2, 3, 4, 6}.

Each result carries its Monte Carlo SE. Exit code 0 only if every registered test passes.
Usage: python scripts/phased/e1_d2_montecarlo.py OUT.json [--n 10000]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

from pumpguard.phased.d2 import contrast_variance, fit_offset, ols_level_weights, pretest_mixture
from pumpguard.twin.phde import _TS_INFLATION, robust_trend

SIGMA = 0.005
RATE = 0.0002
TC = np.arange(2, 30, dtype=np.float64)
ENTROPY = list(range(132, 164))
DAYS = (60, 120, 300)


def _noise(rng: np.random.Generator, n_days: int, rho: float, n: int) -> np.ndarray:
    z = rng.standard_normal((n, n_days)) * SIGMA
    if rho == 0.0:
        return z
    z[:, 1:] *= math.sqrt(1 - rho**2)
    return lfilter([1.0], [1.0, -rho], z, axis=1)


def _scale(t: np.ndarray, y: np.ndarray) -> float:
    r = y - np.polyval(np.polyfit(t, y, 1), t)
    return max(1.4826 * float(np.median(np.abs(r - np.median(r)))), SIGMA)


def contrast_ratio(rho: float, d: int, theil_sen: bool, n: int, seed: int) -> dict:
    rng = np.random.default_rng([*ENTROPY, seed])
    tw = np.arange(max(d - 89, 2), d + 1, dtype=np.float64)
    e = _noise(rng, d + 1, rho, n)
    emp, pred = np.empty(n), np.empty(n)
    b = ols_level_weights(tw, float(d))
    for i in range(n):
        yc = 0.03 + RATE * TC + e[i, TC.astype(int)]
        yw = 0.03 + RATE * tw + e[i, tw.astype(int)]
        fit = fit_offset(TC, yc)
        assert fit is not None
        if theil_sen:
            tr = robust_trend(tw, yw, float(d), noise_sd=SIGMA)
            level, s_w, iota = tr.level, max(tr.scatter, SIGMA), _TS_INFLATION
        else:
            level, s_w, iota = float(b @ yw), _scale(tw, yw), 1.0
        emp[i] = level - fit.offset - RATE * d
        pred[i] = contrast_variance(fit, tw, s_w, float(d), iota)
    ratio = float(emp.std(ddof=1) / math.sqrt(pred.mean()))
    return {"ratio": ratio, "mc_se": ratio / math.sqrt(2 * (n - 1))}


def pretest_coverage(z_true: float, n: int, seed: int, d: int = 120) -> dict:
    rng = np.random.default_rng([*ENTROPY, seed])
    tw = np.arange(d - 89, d + 1, dtype=np.float64)
    a_norm = math.sqrt(1.0 / TC.size + TC.mean() ** 2 / np.sum((TC - TC.mean()) ** 2))
    offset = z_true * SIGMA * a_norm
    e = _noise(rng, d + 1, 0.0, n)
    cov = 0
    for i in range(n):
        yc = offset + RATE * TC + e[i, TC.astype(int)]
        yw = offset + RATE * tw + e[i, tw.astype(int)]
        fit = fit_offset(TC, yc)
        assert fit is not None
        tr = robust_trend(tw, yw, float(d), noise_sd=SIGMA)
        v0 = tr.level_sd**2
        v1 = contrast_variance(fit, tw, max(tr.scatter, SIGMA), float(d))
        _, var, applied = pretest_mixture(fit.offset, fit.se, v0, v1)
        w_hat = max(tr.level - fit.offset, 0.0) if applied else max(tr.level, 0.0)
        cov += abs(w_hat - RATE * d) <= 1.96 * math.sqrt(var)
    p = cov / n
    return {"coverage": p, "mc_se": math.sqrt(p * (1 - p) / n)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--n", type=int, default=10_000)
    args = ap.parse_args(argv)
    n = args.n
    rows = []
    seed = 0
    for d in DAYS:
        for rho, lo, hi in (
            (0.0, 0.95, 1.05),
            (0.3, 0.90, 1.10),
            (0.6, 0.90, 1.10),
            (0.9, 0.90, 1.10),
        ):
            seed += 1
            r = contrast_ratio(rho, d, False, n, seed)
            name = "contrast variance, iid" if rho == 0 else f"contrast variance, AR(1) rho={rho}"
            rows.append(
                {"test": name, "d": d, **r, "band": [lo, hi], "pass": lo <= r["ratio"] <= hi}
            )
        seed += 1
        r = contrast_ratio(0.0, d, True, n, seed)
        rows.append({"test": "Theil-Sen vs surrogate, iid", "d": d, **r, "band": [0.90, 1.10],
                     "pass": 0.90 <= r["ratio"] <= 1.10})  # fmt: skip
    for z in (0, 1, 2, 3, 4, 6):
        seed += 1
        r = pretest_coverage(float(z), n, seed)
        rows.append({"test": f"pre-test coverage z_true={z}", "d": 120, **r, "band": [0.93, 0.97],
                     "pass": 0.93 <= r["coverage"] <= 0.97})  # fmt: skip
    doc = {
        "schema": "pumpguard.phased.e1_d2_montecarlo/1",
        "settings": {
            "sigma": SIGMA,
            "rate": RATE,
            "calibration_days": [2, 29],
            "days": DAYS,
            "n_series": n,
            "entropy": "bytes(range(132, 164)) + [test index]",
        },  # fmt: skip
        "results": rows,
        "all_pass": all(r["pass"] for r in rows),
    }
    args.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for r in rows:
        v = r.get("ratio", r.get("coverage"))
        print(
            f"{'PASS' if r['pass'] else 'FAIL'}  {r['test']:<40} d={r['d']:<4} "
            f"{v:.4f} +- {r['mc_se']:.4f}  band {r['band']}"
        )
    return 0 if doc["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
