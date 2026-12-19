"""Independent D1 forecast verifier (PD-G0a v3.1 §4.6 item 3). No pumpguard import.

Input (JSON): a list of exported D1 assessments, each with ``tau_d``, ``tau1``,
``log_fail``, ``horizon``, the stream-29 draws (``draw_form``, ``draw_theta``,
``draw_invalid``), the trip days and the reported ``bearing_day`` and advisor outputs
(``rul_low``, ``rul_high``, ``p_horizon``).

For every particle the verifier recomputes the bearing day from the draw: the first
k in 0..horizon with predicted log damage at tau_d + k >= log_fail (horizon + 1 if none),
where

* F-exp: y = a + b tau;  F-quad: y = a + b tau + c tau^2;
* F-pow: y = l + log(1 - exp(log c) (m - 1) exp(l (m - 1)) (tau - tau1)) / (1 - m), and
  +infinity where the argument is <= 0;
* a draw flagged invalid after clipping has bearing day 0.

Fail day = min(trip day, bearing day). It then recomputes the advisor's q10/q90 with
``numpy.percentile`` (RUL interval 0.8; None beyond the horizon) and p = share of fail
days <= horizon. Particle days must be identical; quantiles and p must match to rel 1e-12.

Usage: python -I scripts/phased/verify_d1_forecast.py EXPORT.json  (prints a JSON verdict)
"""

from __future__ import annotations

import json
import math
import sys

import numpy as np


def log_damage(form: str, th: list[float], tau: np.ndarray, tau1: float) -> np.ndarray:
    if form == "F-exp":
        return th[0] + th[1] * tau
    if form == "F-quad":
        return th[0] + th[1] * tau + th[2] * tau * tau
    if form == "F-pow":
        ell, logc, m = th
        u = m - 1.0
        arg = 1.0 - math.exp(logc) * u * math.exp(ell * u) * (tau - tau1)
        out = np.full(tau.shape, math.inf)
        ok = arg > 0
        out[ok] = ell + np.log(arg[ok]) / (1.0 - m)
        return out
    raise ValueError(form)


def check(rec: dict) -> dict:
    h = int(rec["horizon"])
    k = np.arange(h + 1, dtype=np.float64)
    days = []
    for form, th, bad in zip(rec["draw_form"], rec["draw_theta"], rec["draw_invalid"], strict=True):
        if bad:
            days.append(0)
            continue
        hit = log_damage(form, th, rec["tau_d"] + k, rec["tau1"]) >= rec["log_fail"]
        days.append(int(np.argmax(hit)) if hit.any() else h + 1)
    same_days = days == list(rec["bearing_day"])
    fail = np.minimum(np.array(rec["trip_day"]), np.array(days))
    q_lo, q_hi = np.percentile(fail, [10.0, 90.0])
    lo = float(q_lo) if q_lo <= h else None
    hi = float(q_hi) if q_hi <= h else None
    p = float(np.mean(fail <= h))

    def close(a: float | None, b: float | None) -> bool:
        if a is None or b is None:
            return a is None and b is None
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=0.0)

    ok = (
        same_days
        and close(lo, rec["rul_low"])
        and close(hi, rec["rul_high"])
        and close(p, rec["p_horizon"])
    )
    return {"day": rec.get("day"), "particle_days_identical": same_days, "pass": ok,
            "recomputed": {"rul_low": lo, "rul_high": hi, "p_horizon": p}}  # fmt: skip


def main(argv: list[str]) -> int:
    with open(argv[1], encoding="utf-8") as f:
        recs = json.load(f)
    res = [check(r) for r in recs]
    out = {"n": len(res), "all_pass": all(r["pass"] for r in res), "results": res}
    print(json.dumps(out))
    return 0 if out["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
