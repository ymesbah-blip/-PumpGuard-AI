"""Phase D derived quantities, always recomputed from record primitives (PD-G0a v3.1 §5,
§7.3, §8, §10.3).

Truth-side module (reads ``w_ref`` and event days); never imported by an engine, the
advisor, the options or :mod:`.harness`.

Every well becomes a **unit**: a vector of additive sufficient statistics (D1) or of
per-well quantities (D2). Decisions (:mod:`.decision`) work on matrices of units, so the
well-cluster bootstrap is a multinomial weight matrix times these columns.

Definitions fixed at Freeze 1 where the registration leaves a detail open (each is listed
in the Freeze 1 record):

* q10/q90 are Phase C's order statistics of the particle fail days (PC-G3/PC-G4
  convention); finite = q90 <= 365. Score = A4 §6.2 (``score_interval``), censoring at
  T_truth - s.
* q10 exceedance (PC-G4 convention): among jointly available assessments with an observed
  outcome or censoring at >= 365 d, the share with outcome < q10.
* Interval score (alpha = 0.2) on finite intervals with an observed outcome; the guard is
  the ratio of the arms' mean interval scores minus 1.
* Median relative finite width: per well, the mean over jointly finite assessments of
  width_c / width_b (widths floored at 1 d); the statistic is the well-weighted median of
  that per-well value over wells that have one.
* False alert (§7.3): an alert start (the day the rule fires) on a day with w_ref < 0.05.
  Detection: the first alert start in [t*, t* + H - 1]; a miss has delay H = 180.
* Wear days: days >= 30 up to E = the last measured day (min(T_mon, e - 1)).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from ..phasec.scoring import ALPHA_IS, score_interval
from ..twin.validation import WearAlertRule

__all__ = [
    "D1_KEYS",
    "D2_KEYS",
    "H_DET",
    "alert_starts",
    "d1_row",
    "d1_unit",
    "d2_unit",
    "detection",
    "recompute_alerts",
    "t_star",
]

H_DET = 180
W_THRESHOLD = 0.05
PERSIST = 7
WEAR_FIRST_DAY = 30
Z_SD = 1.96

D1_KEYS = (
    "el", "av_c", "av_b", "nJ",
    "fin_n_c", "fin_cov_c", "opn_n_c", "opn_cov_c", "fin_cnt_c",
    "lq_n_c", "lq_below_c", "is_sum_c", "is_n_c",
    "fin_n_b", "fin_cov_b", "opn_n_b", "opn_cov_b", "fin_cnt_b",
    "lq_n_b", "lq_below_b", "is_sum_b", "is_n_b",
    "jf_n", "jf_cov_c", "jf_cov_b", "wr_sum", "wr_n",
    "miss", "bo_fin_n", "bo_fin_cov", "bo_opn_n", "bo_opn_cov",
    "t_f2o", "t_o2f",
)  # fmt: skip
_IDX = {k: i for i, k in enumerate(D1_KEYS)}

D2_KEYS = (
    "mae", "mae_sens", "days_n", "est_c", "est_b",
    "fa_c", "fa_b", "ff_c", "ff_b",
    "sd_n", "sd_cov",
    "det_elig", "det_c", "det_b", "delay_c", "delay_b", "det_partial",
)  # fmt: skip


# ---------------------------------------------------------------- D1


def d1_row(a: Sequence[Any], event_day: int | None, t_truth: int) -> dict[str, Any] | None:
    """Derived quantities of one assessment primitive [day, available, q10, q90, p365]."""
    d, av, q10, q90 = int(a[0]), bool(a[1]), a[2], a[3]
    if not av:
        return None
    q10, q90 = int(q10), int(q90)
    open_ = q90 > 365
    t_obs = None if event_day is None else int(event_day) - d
    c = t_truth - d
    score = score_interval(q10, q90, open_, t_obs, c)
    row: dict[str, Any] = {
        "q10": q10,
        "q90": q90,
        "open": open_,
        "score": score,
        "lq": t_obs is not None or c >= 365,
        "below": bool(t_obs is not None and t_obs < q10),
        "is": None,
        "t_obs": t_obs,
    }
    if not open_ and t_obs is not None:
        row["is"] = (q90 - q10) + (2 / ALPHA_IS) * (max(q10 - t_obs, 0) + max(t_obs - q90, 0))
    return row


def _arm_contrib(v: np.ndarray, r: dict[str, Any], s: str) -> None:
    scored = r["score"] != "unscorable"
    cov = r["score"] == "covered"
    if r["open"]:
        if scored:
            v[_IDX[f"opn_n_{s}"]] += 1
            v[_IDX[f"opn_cov_{s}"]] += cov
    else:
        v[_IDX[f"fin_cnt_{s}"]] += 1
        if scored:
            v[_IDX[f"fin_n_{s}"]] += 1
            v[_IDX[f"fin_cov_{s}"]] += cov
    if r["lq"]:
        v[_IDX[f"lq_n_{s}"]] += 1
        v[_IDX[f"lq_below_{s}"]] += r["below"]
    if r["is"] is not None:
        v[_IDX[f"is_sum_{s}"]] += r["is"]
        v[_IDX[f"is_n_{s}"]] += 1


def pair_contrib(rc: dict[str, Any] | None, rb: dict[str, Any] | None) -> np.ndarray:
    """Additive contribution of one origin (candidate row, BASE row; None = missing)."""
    v = np.zeros(len(D1_KEYS))
    v[_IDX["el"]] = 1
    v[_IDX["av_c"]] = rc is not None
    v[_IDX["av_b"]] = rb is not None
    if rc is not None and rb is not None:
        v[_IDX["nJ"]] = 1
        _arm_contrib(v, rc, "c")
        _arm_contrib(v, rb, "b")
        if not rc["open"] and not rb["open"]:
            v[_IDX["wr_sum"]] = max(rc["q90"] - rc["q10"], 1) / max(rb["q90"] - rb["q10"], 1)
            v[_IDX["wr_n"]] = 1
            if rc["score"] != "unscorable" and rb["score"] != "unscorable":
                v[_IDX["jf_n"]] = 1
                v[_IDX["jf_cov_c"]] = rc["score"] == "covered"
                v[_IDX["jf_cov_b"]] = rb["score"] == "covered"
        v[_IDX["t_f2o"]] = rc["open"] and not rb["open"]
        v[_IDX["t_o2f"]] = rb["open"] and not rc["open"]
    elif rb is not None:
        v[_IDX["miss"]] = 1
        if rb["score"] != "unscorable":
            k = "opn" if rb["open"] else "fin"
            v[_IDX[f"bo_{k}_n"]] = 1
            v[_IDX[f"bo_{k}_cov"]] = rb["score"] == "covered"
    return v


def d1_rows(rec: dict[str, Any], arm: str) -> list[dict[str, Any] | None]:
    return [
        d1_row(a, rec.get("event_day"), rec["t_truth"]) for a in rec["arms"][arm]["assessments"]
    ]


def d1_unit(
    rec: dict[str, Any],
    cand: str = "D1",
    base: str = "BASE",
    cand_rows: list[dict[str, Any] | None] | None = None,
) -> np.ndarray:
    """The D1 unit of one well (sum of origin contributions)."""
    rc = cand_rows if cand_rows is not None else d1_rows(rec, cand)
    rb = d1_rows(rec, base)
    if [a[0] for a in rec["arms"][cand]["assessments"]] != [
        a[0] for a in rec["arms"][base]["assessments"]
    ]:
        raise ValueError("arms have different prediction origins")
    v = np.zeros(len(D1_KEYS))
    for x, y in zip(rc, rb, strict=True):
        v += pair_contrib(x, y)
    return v


# ---------------------------------------------------------------- D2


def alert_starts(alerts: Sequence[bool]) -> list[int]:
    """Days (1-based) on which the rule fires (alert raised)."""
    out, prev = [], False
    for i, f in enumerate(alerts):
        if f and not prev:
            out.append(i + 1)
        prev = bool(f)
    return out


def recompute_alerts(
    wear: Sequence[float | None], sd: Sequence[float | None], credible: Sequence[bool]
) -> list[bool]:
    """The frozen :class:`WearAlertRule` (threshold 0.05, persistence 7) on edited primitives."""
    rule = WearAlertRule()
    return [rule.update(w, s, c) for w, s, c in zip(wear, sd, credible, strict=True)]


def t_star(w_ref: Sequence[float | None]) -> int | None:
    """First day d with w_ref >= 0.05 on days d .. d + 6 (indices are days)."""
    run = 0
    for d in range(len(w_ref)):
        v = w_ref[d]
        run = run + 1 if v is not None and v >= W_THRESHOLD else 0
        if run >= PERSIST:
            return d - PERSIST + 1
    return None


def detection(starts: Sequence[int], ts: int) -> tuple[bool, int]:
    """(detected, delay) in [t*, t* + H - 1]; a miss has delay H."""
    for s in starts:
        if ts <= s <= ts + H_DET - 1:
            return True, s - ts
    return False, H_DET


def d2_unit(
    rec: dict[str, Any],
    cand: str = "D2",
    base: str = "BASE",
    cand_arm: dict[str, Any] | None = None,
) -> np.ndarray:
    """The D2 unit of one well. ``cand_arm`` replaces the candidate's primitives (planning
    transformations)."""
    c = cand_arm if cand_arm is not None else rec["arms"][cand]
    b = rec["arms"][base]
    wr = rec["w_ref"]
    e_last = int(rec["n_days"])
    diffs: list[float] = []
    sens: list[float] = []
    days_n = est_c = est_b = sd_n = sd_cov = 0
    for d in range(WEAR_FIRST_DAY, e_last + 1):
        w = wr[d]
        if w is None:
            continue
        days_n += 1
        wc, wb = c["wear"][d - 1], b["wear"][d - 1]
        est_c += wc is not None
        est_b += wb is not None
        if wb is not None:
            if wc is not None:
                x = abs(wc - w) - abs(wb - w)
                diffs.append(x)
                sens.append(x)
            else:
                sens.append(0.0)
        sc = c["sd"][d - 1]
        if wc is not None and sc is not None:
            sd_n += 1
            sd_cov += abs(wc - w) <= Z_SD * sc
    st_c, st_b = alert_starts(c["alert"]), alert_starts(b["alert"])
    fa_c = any(wr[d] is not None and wr[d] < W_THRESHOLD for d in st_c)
    fa_b = any(wr[d] is not None and wr[d] < W_THRESHOLD for d in st_b)
    ts = t_star(wr)
    elig = ts is not None and ts + H_DET - 1 <= e_last
    partial = ts is not None and ts <= e_last < ts + H_DET - 1
    det_c = det_b = False
    del_c = del_b = math.nan
    if elig:
        assert ts is not None
        det_c, del_c = detection(st_c, ts)
        det_b, del_b = detection(st_b, ts)
    return np.array(
        [
            float(np.mean(diffs)) if diffs else math.nan,
            float(np.mean(sens)) if sens else math.nan,
            days_n,
            est_c,
            est_b,
            fa_c,
            fa_b,
            any(c["flag"]),
            any(b["flag"]),
            sd_n,
            sd_cov,
            elig,
            det_c,
            det_b,
            del_c,
            del_b,
            partial,
        ],  # fmt: skip
        dtype=float,
    )
