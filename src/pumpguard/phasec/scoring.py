"""Phase C scoring (registration sections 7, 8 and 9) on archive records.

Input: the per-well records written by :mod:`.evaluation` (truth summary, daily truth
series, every arm's engine outputs). Output: per-well metrics, cell statistics and the
registered decisions. This module reads truth to score; it is never imported by an engine,
the advisor, an exporter or :mod:`.harness`.

Primary family after D-45 (owner decision 2026-12-12): H1.1-PHDE, H1.3-PHDE, H1.3-Kalman,
H4.1-PHDE, each at two-sided 99 % (one-sided 99.5 % per tail). H5.2-PHDE is descriptive.

Implementation choices the registration leaves open are marked "choice" in the docstrings
and listed in the PC-G3 readiness report.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from .stats import clopper_pearson, newcombe_paired

__all__ = [
    "BINS",
    "HORIZONS",
    "PRIMARY",
    "brier_decomposition",
    "decide_h11",
    "decide_h13",
    "decide_h41",
    "dcal_bins",
    "interval_from_particles",
    "mc_se_percentile",
    "survival",
    "well_metrics",
]

HORIZONS = (90, 180, 365)
BINS = (0.0, 0.05, 0.15, 0.30, 0.50, 0.70, 0.90, 1.0)
ENGINES = ("phde", "kalman")
PRIMARY = ("H1.1-PHDE", "H1.3-PHDE", "H1.3-Kalman", "H4.1-PHDE")
ALPHA_IS = 0.2
CAUSE_MODE = {"F1": 1, "F2": 0}  # advisor mode codes: 1 bearing, 0 underload trip
#: F3 and F4 stay in every all-cause outcome; the advisor has no failure mode for them, so
#: their cause-specific forecast is unavailable (never reported as zero).
CAUSES_WITHOUT_FORECAST = ("F3", "F4")
#: Choice 2 (owner-accepted with clarification): stages come from the PHDE detection day
#: (first day the advisor's PHDE-driven bearing status is "detected" in that arm) and are
#: shared by both engines' assessments. Wells of cells without a mechanical family are
#: "no_mechanical_onset" throughout.
STAGE_BASIS = "PHDE detection day (advisor bearing status), shared by both engines"
STAGES = ("pre_onset", "post_onset_undetected", "post_detection", "no_mechanical_onset")


# ------------------------------------------------------------------ forecasts


def particles_arrays(hist: Sequence[Sequence[int]]) -> tuple[np.ndarray, np.ndarray]:
    days = np.repeat([h[0] for h in hist], [h[2] for h in hist])
    modes = np.repeat([h[1] for h in hist], [h[2] for h in hist])
    return days.astype(int), modes.astype(int)


def forecast_summary(hist: Sequence[Sequence[int]]) -> dict[str, Any]:
    """Archive fields of one assessment (registration 12) from its particle histogram:
    p_hat and cause-specific p_hat at 90/180/365 d, q05..q95 by the order-statistic rule of
    ``interval_from_particles`` and the interval type. S_hat(t), t = 0..365, is the exact
    step function ``survival`` of the same histogram and is not stored a second time."""
    pd_, pm = particles_arrays(hist)
    iv = interval_from_particles(pd_)
    return {
        "p_hat": {str(h): float(np.mean(pd_ <= h)) for h in HORIZONS},
        "p_hat_cause": {
            c: {str(h): float(np.mean((pd_ <= h) & (pm == code))) for h in HORIZONS}
            for c, code in CAUSE_MODE.items()
        },
        "quantiles": {k: v for k, v in iv.items() if k.startswith("q")},
        "interval_type": "open" if iv["open"] else "finite",
    }


def survival(days: np.ndarray, horizon: int = 365) -> np.ndarray:
    """S(t) = #{T_i > t}/n for t = 0..horizon (right-continuous step function)."""
    t = np.arange(horizon + 1)
    return (days[None, :] > t[:, None]).mean(axis=1)


def interval_from_particles(days: np.ndarray) -> dict[str, Any]:
    """q10 = the ceil(0.1 n)-th smallest particle day (lower order statistic, registration
    7.3); q90 = the ceil(0.9 n)-th smallest (choice: the symmetric upper order statistic).
    Open-ended if q90 > 365. Also q05..q95 by the same rule, and m10 = mass below q10."""
    s = np.sort(days)
    n = s.size

    def q(p: float) -> int:
        return int(s[max(math.ceil(p * n) - 1, 0)])

    out: dict[str, Any] = {
        f"q{int(p * 100):02d}": q(p) for p in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
    }
    out["m10"] = float(np.mean(s < out["q10"]))
    out["open"] = out["q90"] > 365
    return out


def score_interval(lo: int, hi: int, open_: bool, t_obs: int | None, c: int) -> str:
    """A4 registration 6.2 rule. ``t_obs`` = observed remaining life, else censored at c."""
    low = float(min(lo, 366)) if lo <= 365 else 365.0
    if t_obs is not None:
        if t_obs < low:
            return "miss"
        if open_:
            return "covered"
        return "covered" if t_obs <= hi else "miss"
    if not open_:
        return "miss" if hi <= c else "unscorable"
    return "covered" if low <= c else "unscorable"


# ------------------------------------------------------------------ per-well metrics


def _alert_starts(flags: Sequence[bool], days: Sequence[int]) -> list[int]:
    out, prev = [], False
    for d, f in zip(days, flags, strict=True):
        if f and not prev:
            out.append(int(d))
        prev = bool(f)
    return out


def _detection_day(status: Sequence[Sequence[Any]]) -> int | None:
    """Choice: PHDE's detection day = first day its bearing status is "detected"."""
    for d, s in status:
        if s == "detected":
            return int(d)
    return None


def well_metrics(rec: dict[str, Any], arm: str, t_truth: int = 2000) -> dict[str, Any]:
    """Every per-well quantity of section 7 for one arm (both engines)."""
    a = rec["arms"][arm]
    tr = rec["truth_days"]
    days = a["days"]["day"]
    w_ref, d_tot, b_true = tr["w_ref"], tr["d_tot"], tr["b"]
    ev = rec["event"]
    e_day = None if ev is None else int(ev["day"])
    causes = [] if ev is None else ev["causes"]
    no_mech = "mechanical_family" in rec and rec["mechanical_family"] is None
    onset = None if no_mech else rec["true_onset_day"]
    onset_day = None if onset is None or not math.isfinite(onset) else math.ceil(onset)
    det = _detection_day(a["bearing_status"])
    out: dict[str, Any] = {
        "exposure_days": len(days),
        "event_day": e_day,
        "causes": causes,
        "onset_day": onset_day,
        "no_mechanical_onset": no_mech,
        "phde_detection_day": det,
    }
    for e in ENGINES:
        west = a["days"][f"{e}_wear"]
        er, et, h11, bear = [], [], [], []
        h11_ok = True
        for i, d in enumerate(days):
            v = west[i]
            if v is None:
                continue
            if d >= 30 and w_ref[d] is not None:
                er.append(v - w_ref[d])
            if d >= 30 and d_tot[d] is not None:
                et.append(v - d_tot[d])
            if d >= 120:
                if d_tot[d] is None or d_tot[d] < 0.005:
                    h11_ok = False
                else:
                    h11.append(v - d_tot[d])
            bb = a["days"][f"{e}_bearing"][i]
            if onset_day is not None and d >= onset_day and bb is not None:
                bear.append(bb - b_true[d])
        starts = _alert_starts(a["days"][f"alert_{e}"], days)
        flags = a["days"][f"flag_{e}"]
        m: dict[str, Any] = {
            "mae_wref": float(np.mean(np.abs(er))) if er else None,
            "rmse_wref": float(np.sqrt(np.mean(np.square(er)))) if er else None,
            "bias_wref": float(np.mean(er)) if er else None,
            "mae_dtot": float(np.mean(np.abs(et))) if et else None,
            "rmse_dtot": float(np.sqrt(np.mean(np.square(et)))) if et else None,
            "bias_dtot": float(np.mean(et)) if et else None,
            "n_wear_days": len(er),
            "h11_eligible": h11_ok and bool(h11),
            "h11_mean": float(np.mean(h11)) if h11 else None,
            "bearing_mae_after_onset": float(np.mean(np.abs(bear))) if bear else None,
            "alert_starts": starts,
            "false_alert": any(w_ref[d] is not None and w_ref[d] < 0.05 for d in starts),
            "false_alert_04": any(w_ref[d] is not None and w_ref[d] < 0.04 for d in starts),
            "any_alert": bool(starts),
            "sensor_flag": any(flags),
            "first_flag_day": next((int(d) for d, f in zip(days, flags, strict=True) if f), None),
            # choice (H1.2): wear bias appears on the first day |w_hat - w_ref| >= 1 pp
            "first_bias_day": next(
                (
                    int(d)
                    for d, v in zip(days, west, strict=True)
                    if v is not None and w_ref[d] is not None and abs(v - w_ref[d]) >= 0.01
                ),
                None,
            ),
            "assessments": [],
        }
        for asm in a["assessments"]:
            if asm["engine"] != e:
                continue
            s = int(asm["day"])
            row: dict[str, Any] = {"day": s, "available": bool(asm["available"]), "causes": causes}
            stage = (
                "no_mechanical_onset"
                if no_mech
                else "pre_onset"
                if onset_day is None or s < onset_day
                else "post_onset_undetected"
                if det is None or s < det
                else "post_detection"
            )
            row["stage"] = stage
            if asm["available"] and "particles" in asm:
                pd_, pm = particles_arrays(asm["particles"])
                surv = survival(pd_)
                iv = interval_from_particles(pd_)
                t_obs = None if e_day is None else e_day - s
                row.update(
                    p={h: float(np.mean(pd_ <= h)) for h in HORIZONS},
                    p_cause={
                        c: {h: float(np.mean((pd_ <= h) & (pm == code))) for h in HORIZONS}
                        for c, code in CAUSE_MODE.items()
                    },
                    y={h: int(t_obs is not None and t_obs <= h) for h in HORIZONS},
                    y_cause={
                        c: {
                            h: int(t_obs is not None and t_obs <= h and c in causes)
                            for h in HORIZONS
                        }
                        for c in CAUSE_MODE
                    },
                    surv=surv,
                    interval=iv,
                    t_obs=t_obs,
                    censor_c=t_truth - s,
                    score=score_interval(iv["q10"], iv["q90"], iv["open"], t_obs, t_truth - s),
                    below_q10=bool(t_obs is not None and t_obs < iv["q10"]),
                    growth_source=asm.get("growth_source"),
                    growth_clipped=asm.get("growth_clipped_derived"),
                    growth=None
                    if asm.get("belief") is None
                    else asm["belief"].get("bearing_growth_per_day"),
                    growth_sd=None
                    if asm.get("belief") is None
                    else asm["belief"].get("bearing_growth_sd"),
                    onset_window_days=None
                    if asm.get("belief") is None
                    else asm["belief"].get("bearing_onset_window_days"),
                )
                if not iv["open"] and t_obs is not None:
                    lo, hi = iv["q10"], iv["q90"]
                    row["interval_score"] = (hi - lo) + (2 / ALPHA_IS) * (
                        max(lo - t_obs, 0) + max(t_obs - hi, 0)
                    )
            m["assessments"].append(row)
        out[e] = m
    return out


# ------------------------------------------------------------------ calibration


def brier_decomposition(p: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    """Murphy decomposition on the registered bins with Stephenson et al. (2008) within-bin
    variance (WBV) and covariance (WBC) terms: BS = REL - RES + UNC + WBV - WBC (exact)."""
    n = p.size
    if n == 0:
        return {"n": 0}
    obar = y.mean()
    rel = res = wbv = wbc = 0.0
    bins = []
    for k in range(len(BINS) - 1):
        lo, hi = BINS[k], BINS[k + 1]
        m = (p >= lo) & ((p < hi) if k < len(BINS) - 2 else (p <= hi))
        nk = int(m.sum())
        if nk == 0:
            bins.append({"bin": [lo, hi], "n": 0})
            continue
        fk, ok = p[m].mean(), y[m].mean()
        rel += nk * (fk - ok) ** 2
        res += nk * (ok - obar) ** 2
        wbv += float(np.sum((p[m] - fk) ** 2))
        wbc += float(np.sum((p[m] - fk) * (y[m] - ok)))
        bins.append({"bin": [lo, hi], "n": nk, "mean_p": float(fk), "obs": float(ok)})
    bs = float(np.mean((p - y) ** 2))
    comp = {
        "rel": rel / n,
        "res": res / n,
        "unc": float(obar * (1 - obar)),
        "wbv": wbv / n,
        "wbc": 2 * wbc / n,
    }
    total = comp["rel"] - comp["res"] + comp["unc"] + comp["wbv"] - comp["wbc"]
    return {"n": n, "brier": bs, **comp, "sum_check": total - bs, "bins": bins}


def dcal_bins(rows: list[dict[str, Any]], rng: np.random.Generator) -> dict[str, Any]:
    """Discrete D-calibration (Haider et al. 2020) as registered in 7.3 (descriptive)."""
    mass = np.zeros(10)
    violations = 0
    edges = np.linspace(0, 1, 11)
    for r in rows:
        s = r["surv"]
        t = r["t_obs"]
        if t is not None and t <= 365:
            hi = 1.0 if t == 0 else s[t - 1]
            u = rng.uniform(s[t], hi) if hi > s[t] else s[t]
            mass[min(int(u * 10), 9)] += 1
        else:
            sc = s[365]
            if sc == 0:
                mass[0] += 1
                violations += 1
                continue
            for k in range(10):
                mass[k] += (min(edges[k + 1], sc) - min(edges[k], sc)) / sc
    n = len(rows)
    prop = mass / n if n else mass
    return {
        "n": n,
        "proportions": prop.tolist(),
        "max_abs_dev": float(np.max(np.abs(prop - 0.1))) if n else None,
        "certainty_violations": violations,
    }


# ------------------------------------------------------------------ bootstrap helpers


def mc_se_percentile(vals: np.ndarray, p: float) -> float:
    """Choice: Monte Carlo SE of a bootstrap percentile from the distribution-free order-
    statistic interval (B p +- 1.96 sqrt(B p (1-p))), divided by 2 x 1.96."""
    v = np.sort(vals[np.isfinite(vals)])
    b = v.size
    if b < 10:
        return math.inf
    half = 1.96 * math.sqrt(b * p * (1 - p))
    lo = v[max(int(math.floor(b * p - half)), 0)]
    hi = v[min(int(math.ceil(b * p + half)), b - 1)]
    return float((hi - lo) / (2 * 1.96))


def ratio_resample(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """Pooled ratio sum(num)/sum(den) over each resample of wells; NaN if den is 0."""
    n_ = num[idx].sum(axis=1)
    d_ = den[idx].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(d_ > 0, n_ / np.where(d_ > 0, d_, 1), np.nan)


def interval_summary(
    vals: np.ndarray, point: float | None, levels: Sequence[float]
) -> dict[str, Any]:
    finite = vals[np.isfinite(vals)]
    undefined = int(vals.size - finite.size)
    out: dict[str, Any] = {
        "point": point,
        "resamples": int(vals.size),
        "undefined": undefined,
        "estimable": undefined <= 0.01 * vals.size and finite.size > 0,
    }
    for lv in levels:
        key = f"{lv * 100:g}"
        if not out["estimable"]:
            out[key] = None
            continue
        pl, ph = 50 * (1 - lv), 50 * (1 + lv)
        lo, hi = np.percentile(finite, [pl, ph])
        out[key] = {
            "lo": float(lo),
            "hi": float(hi),
            "mc_se_lo": mc_se_percentile(finite, pl / 100),
            "mc_se_hi": mc_se_percentile(finite, ph / 100),
        }
    return out


# ------------------------------------------------------------------ primary decisions


def _fragile(bound: float, se: float, margin: float) -> bool:
    return abs(bound - margin) <= 2 * se


def decide_h11(ci: dict[str, Any], band: float = 0.005) -> dict[str, Any]:
    """Supported: 99 % interval inside [-band, band]; not supported: disjoint; else
    inconclusive. Fragile bounds (within 2 MC-SE of a margin) give inconclusive."""
    if not ci["estimable"]:
        return {"decision": "inconclusive", "reason": "not estimable"}
    c = ci["99"]
    lo, hi = c["lo"], c["hi"]
    frag = any(
        _fragile(x, s, m)
        for x, s in ((lo, c["mc_se_lo"]), (hi, c["mc_se_hi"]))
        for m in (-band, band)
    )
    if -band <= lo and hi <= band:
        d = "supported"
    elif hi < -band or lo > band:
        d = "not supported"
    else:
        d = "inconclusive"
    if frag and d != "inconclusive":
        return {"decision": "inconclusive", "reason": "fragile", "would_be": d}
    return {"decision": d}


def decide_h13(x: int, n: int, threshold: float = 0.05) -> dict[str, Any]:
    if n == 0:
        return {"decision": "inconclusive", "reason": "no valid wells"}
    lo, hi = clopper_pearson(x, n, 0.995, sided="one")
    d = "supported" if lo > threshold else "not supported" if hi < threshold else "inconclusive"
    return {"decision": d, "x": x, "n": n, "lower_99_5": lo, "upper_99_5": hi}


def decide_h41(ci: dict[str, Any], margin: float = 0.005) -> dict[str, Any]:
    if not ci["estimable"]:
        return {"decision": "inconclusive", "reason": "not estimable"}
    c = ci["99"]
    lo, hi = c["lo"], c["hi"]
    frag = _fragile(lo, c["mc_se_lo"], margin) or _fragile(hi, c["mc_se_hi"], margin)
    d = "supported" if lo > margin else "not supported" if hi < margin else "inconclusive"
    if frag and d != "inconclusive":
        return {"decision": "inconclusive", "reason": "fragile", "would_be": d}
    return {"decision": d}


def paired_binary(a: Sequence[bool], b: Sequence[bool], level: float) -> dict[str, Any]:
    e = sum(x and y for x, y in zip(a, b, strict=True))
    f = sum(x and not y for x, y in zip(a, b, strict=True))
    g = sum(y and not x for x, y in zip(a, b, strict=True))
    h = len(a) - e - f - g
    lo, hi = newcombe_paired(e, f, g, h, level) if len(a) else (math.nan, math.nan)
    return {
        "table_e_f_g_h": [e, f, g, h],
        "point": (f - g) / len(a) if a else None,
        "lo": lo,
        "hi": hi,
    }
