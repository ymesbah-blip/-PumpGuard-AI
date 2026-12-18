"""Phase D decisions (PD-G0a v3.1 §7-§9) on matrices of well units (:mod:`.scoring`).

The same code serves the registered run (B = 20,000, seed 20261222) and every planning
replicate (B = 2,000, §10.5): the caller passes one multinomial bootstrap weight matrix
per cell (B x n, rows = resamples, columns = wells). Statistics are ratios of weighted
column sums, weighted means or weighted medians, so a resample costs one matrix product.

* Continuous contrasts: well-cluster bootstrap percentile bounds; one-sided 95 % = the 5th
  or 95th percentile (``np.percentile``, linear).
* Primary p = (1 + #{resamples on the wrong side of the margin}) / (B + 1); primary bounds at
  one-sided (1 - alpha_adj).
* Paired binary guards: Newcombe method 10; the one-sided 95 % bound is an end of the
  two-sided 90 % interval; never fragile.
* Fragility: the B resamples split into 5 consecutive batches; MC-SE = SD(batch values)/sqrt(5);
  a decisive bound (or p) within 2 MC-SE of its margin (or alpha) is fragile.
* Not estimable: undefined point estimate or more than 1 % undefined resamples.
* Order (§7.5): rejected if any guard fails non-fragilely or the primary is non-fragilely
  short; accepted if the primary passes non-fragilely, every guard passes non-fragilely and
  the verdict is not fragile to missingness; otherwise inconclusive (including anything not
  estimable).
* Multiplicity (§9): D1 alpha 0.0125 with Holm over B2 and BH (first level 0.00625); D2
  alpha 0.0125; guards unadjusted.

No outcome changes a default.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..phasec.stats import newcombe_paired
from .scoring import D1_KEYS, D2_KEYS

__all__ = [
    "ALPHA_D1",
    "ALPHA_D2",
    "D1_GUARDS",
    "D2_GUARDS",
    "HOLM_FIRST",
    "N_BATCHES",
    "boot_weights",
    "decide_d1",
    "decide_d2",
]

ALPHA_D1 = 0.0125
ALPHA_D2 = 0.0125
HOLM_FIRST = 0.00625
GUARD_LEVEL = 0.95
N_BATCHES = 5
UNDEFINED_MAX = 0.01
D1_MARGIN = 0.10
D2_MARGIN = -0.01
_I1 = {k: i for i, k in enumerate(D1_KEYS)}
_I2 = {k: i for i, k in enumerate(D2_KEYS)}


def boot_weights(n: int, b: int, rng: np.random.Generator) -> np.ndarray:
    """Well counts of B resamples of n wells drawn uniformly with replacement (B x n):
    row r counts how often each well appears in resample r."""
    if n < 1:
        return np.zeros((b, 0))
    idx = rng.integers(0, n, size=(b, n))
    flat = (idx + np.arange(b)[:, None] * n).ravel()
    return np.bincount(flat, minlength=b * n).reshape(b, n).astype(np.float64)


# ---------------------------------------------------------------- statistic helpers


class Agg:
    """Column sums of one cell's units: the full sample and every resample (W @ U, one
    matrix product). ``extra`` adds derived per-well columns (masked values)."""

    def __init__(
        self,
        u: np.ndarray,
        w: np.ndarray | None,
        keys: tuple[str, ...],
        extra: dict[str, np.ndarray] | None = None,
    ) -> None:
        self.u, self.w = u, w
        names = list(keys) + list(extra or {})
        cols = [u] + [np.asarray(v, dtype=np.float64)[:, None] for v in (extra or {}).values()]
        m = np.hstack(cols) if len(cols) > 1 else u
        self.idx = {k: i for i, k in enumerate(names)}
        self.full = m.sum(axis=0)
        self.boot = None if w is None else w @ m

    def s(self, *keys: str) -> tuple[float, np.ndarray | None]:
        i = [self.idx[k] for k in keys]
        full = float(self.full[i].sum())
        return full, None if self.boot is None else self.boot[:, i].sum(axis=1)


Stat = tuple[float, "np.ndarray | None"]


def _div(a: Stat, b: Stat) -> Stat:
    def one(x: Any, y: Any) -> Any:
        x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(y > 0, x / np.where(y > 0, y, 1.0), np.nan)

    full = float(one(a[0], b[0]))
    boot = None if a[1] is None or b[1] is None else one(a[1], b[1])
    return full, boot


def _lin(f: Any, *xs: Stat) -> Stat:
    full = float(f(*(x[0] for x in xs)))
    boot = None if any(x[1] is None for x in xs) else np.asarray(f(*(x[1] for x in xs)))
    return full, boot


def _wmedian(x: np.ndarray, w: np.ndarray | None) -> Any:
    """Lower weighted median over the defined entries of x."""
    ok = np.isfinite(x)
    xs = x[ok]
    if xs.size == 0:
        return math.nan if w is None else np.full(w.shape[0], np.nan)
    order = np.argsort(xs, kind="stable")
    xs = xs[order]
    ww = np.ones((1, xs.size)) if w is None else w[:, ok][:, order]
    cw = np.cumsum(ww, axis=1)
    tot = cw[:, -1]
    idx = (cw >= (tot / 2)[:, None]).argmax(axis=1)
    out = np.where(tot > 0, xs[idx], np.nan)
    return float(out[0]) if w is None else out


def d1_agg(u: np.ndarray, w: np.ndarray | None) -> Agg:
    return Agg(u, w, D1_KEYS)


def d2_agg(u: np.ndarray, w: np.ndarray | None) -> Agg:
    c = {k: u[:, i] for i, k in enumerate(D2_KEYS)}
    el = c["det_elig"] > 0
    extra = {}
    for k in ("mae", "mae_sens"):
        ok = np.isfinite(c[k])
        extra[f"{k}_v"], extra[f"{k}_ok"] = np.where(ok, c[k], 0.0), ok
    dd = c["delay_c"] - c["delay_b"]
    extra["dd_v"], extra["dd_ok"] = np.where(el, np.nan_to_num(dd), 0.0), el
    return Agg(u, w, D2_KEYS, extra)


# ---------------------------------------------------------------- D1 statistics


def d1_stat(name: str, g: Agg, sensitivity: bool = False) -> Stat:
    """Candidate - BASE (or the candidate's own value) on one cell's D1 units: (full
    sample, resamples)."""
    if name in ("fin_cov", "opn_cov"):
        kind = name[:3]
        c_den = g.s(f"{kind}_n_c", *(("miss",) if sensitivity else ()))
        b_num = g.s(f"{kind}_cov_b", *((f"bo_{kind}_cov",) if sensitivity else ()))
        b_den = g.s(f"{kind}_n_b", *((f"bo_{kind}_n",) if sensitivity else ()))
        return _lin(np.subtract, _div(g.s(f"{kind}_cov_c"), c_den), _div(b_num, b_den))
    if name == "fin_cov_c":
        return _div(g.s("fin_cov_c"), g.s("fin_n_c"))
    if name == "q10_exc_c":
        return _div(g.s("lq_below_c"), g.s("lq_n_c"))
    if name == "q10_absdev":
        ea = _div(g.s("lq_below_c"), g.s("lq_n_c"))
        eb = _div(g.s("lq_below_b"), g.s("lq_n_b"))
        return _lin(lambda a, b: np.abs(a - 0.10) - np.abs(b - 0.10), ea, eb)
    if name == "is_ratio":
        a = _div(g.s("is_sum_c"), g.s("is_n_c"))
        b = _div(g.s("is_sum_b"), g.s("is_n_b"))
        return _lin(lambda x: x - 1.0, _div(a, b))
    if name == "fin_share":
        return _lin(
            np.subtract, _div(g.s("fin_cnt_c"), g.s("nJ")), _div(g.s("fin_cnt_b"), g.s("nJ"))
        )
    if name == "avail":
        return _lin(np.subtract, _div(g.s("av_c"), g.s("el")), _div(g.s("av_b"), g.s("el")))
    if name == "width_median":
        n_ = g.u[:, _I1["wr_n"]]
        with np.errstate(invalid="ignore", divide="ignore"):
            x = np.where(n_ > 0, g.u[:, _I1["wr_sum"]] / np.where(n_ > 0, n_, 1), np.nan)
        return float(_wmedian(x, None)), None if g.w is None else _wmedian(x, g.w)
    if name == "joint_finite":
        num = _lin(np.subtract, g.s("jf_cov_c"), g.s("jf_cov_b"))
        return _div(num, g.s("jf_n"))
    raise KeyError(name)


def d1_value(name: str, u: np.ndarray, sensitivity: bool = False) -> float:
    """Full-sample value of a D1 statistic (planning targets)."""
    return d1_stat(name, d1_agg(u, None), sensitivity)[0]


#: (statistic, cells, kind, margin). kind "ge": lower bound must be >= margin (fail: upper
#: < margin); "le": upper bound <= margin (fail: lower > margin). §7.1 table.
D1_GUARDS: tuple[tuple[str, tuple[str, ...], str, float], ...] = (
    ("fin_cov", ("R0", "B3"), "ge", -0.03),
    ("opn_cov", ("R0", "B3"), "ge", -0.03),
    ("q10_absdev", ("R0", "B3"), "le", 0.03),
    ("is_ratio", ("R0", "B3", "B2", "BH"), "le", 0.05),
    ("fin_share", ("R0", "B2", "B3", "BH"), "ge", -0.03),
    ("avail", ("R0", "B2", "B3", "BH"), "ge", -0.01),
    ("width_median", ("R0", "B2", "B3", "BH"), "le", 1.25),
    ("fin_cov_c", ("R0", "B3"), "le", 0.90),
)
BH_SPECIFIC = ("is_ratio", "fin_share", "avail", "width_median")


# ---------------------------------------------------------------- D2 statistics


def d2_stat(name: str, g: Agg, sensitivity: bool = False) -> Stat:
    if name == "mae":
        k = "mae_sens" if sensitivity else "mae"
        return _div(g.s(f"{k}_v"), g.s(f"{k}_ok"))
    if name == "est_avail":
        return _lin(
            np.subtract, _div(g.s("est_c"), g.s("days_n")), _div(g.s("est_b"), g.s("days_n"))
        )
    if name == "sd_cov":
        return _div(g.s("sd_cov"), g.s("sd_n"))
    if name == "delay":
        return _div(g.s("dd_v"), g.s("dd_ok"))
    raise KeyError(name)


def d2_value(name: str, u: np.ndarray, sensitivity: bool = False) -> float:
    """Full-sample value of a D2 statistic (planning targets)."""
    return d2_stat(name, d2_agg(u, None), sensitivity)[0]


#: Continuous D2 guards (§7.2): (statistic, cells, kind, margin).
D2_GUARDS: tuple[tuple[str, tuple[str, ...], str, float], ...] = (
    ("mae", ("R0",), "le", 0.001),
    ("est_avail", ("R0", "P2"), "ge", -0.01),
    ("sd_cov", ("R0", "P2"), "ge", 0.85),
    ("sd_cov", ("R0",), "le", 0.995),
    ("delay", ("R0", "P2"), "le", 14.0),
)
#: Paired binary D2 guards (Newcombe): (event, cells, kind, margin).
D2_BINARY: tuple[tuple[str, tuple[str, ...], str, float], ...] = (
    ("fa", ("R0", "N2"), "le", 0.03),
    ("ff", ("R0",), "le", 0.03),
    ("det", ("R0", "P2"), "ge", -0.03),
)


# ---------------------------------------------------------------- bounds and judging


@dataclass
class Bound:
    point: float
    lower: float | None
    upper: float | None
    lower_se: float | None
    upper_se: float | None
    undefined: float
    estimable: bool


def _batch_se(vals: np.ndarray, q: float) -> float:
    parts = np.array_split(vals, N_BATCHES)
    bs = []
    for p in parts:
        f = p[np.isfinite(p)]
        if f.size == 0:
            return math.nan
        bs.append(float(np.percentile(f, 100 * q)))
    return float(np.std(bs, ddof=1) / math.sqrt(N_BATCHES))


def bounds(point: float, vals: np.ndarray, level: float) -> Bound:
    """One-sided ``level`` lower and upper percentile bounds with batch MC-SE."""
    vals = np.asarray(vals, dtype=float)
    und = float(np.mean(~np.isfinite(vals))) if vals.size else 1.0
    ok = math.isfinite(point) and und <= UNDEFINED_MAX
    if not ok:
        return Bound(point, None, None, None, None, und, False)
    f = vals[np.isfinite(vals)]
    lo, hi = np.percentile(f, [100 * (1 - level), 100 * level])
    return Bound(
        point,
        float(lo),
        float(hi),
        _batch_se(vals, 1 - level),
        _batch_se(vals, level),
        und,
        True,
    )


def _fragile(x: float, se: float | None, margin: float) -> bool:
    return se is None or not math.isfinite(se) or abs(x - margin) < 2.0 * se


def judge(b: Bound, kind: str, margin: float) -> dict[str, Any]:
    """'pass', 'fail' or 'undetermined' (with fragile flag) for a continuous guard."""
    if not b.estimable:
        return {"status": "not_estimable", "fragile": False}
    assert b.lower is not None
    assert b.upper is not None
    if kind == "ge":
        good, good_se, bad, bad_se = b.lower >= margin, b.lower_se, b.upper < margin, b.upper_se
        gx, bx = b.lower, b.upper
    else:
        good, good_se, bad, bad_se = b.upper <= margin, b.upper_se, b.lower > margin, b.lower_se
        gx, bx = b.upper, b.lower
    if good:
        fr = _fragile(gx, good_se, margin)
        return {"status": "undetermined" if fr else "pass", "fragile": fr}
    if bad:
        fr = _fragile(bx, bad_se, margin)
        return {"status": "undetermined" if fr else "fail", "fragile": fr}
    return {"status": "undetermined", "fragile": False}


def newcombe_guard(e: int, f: int, g: int, h: int, kind: str, margin: float) -> dict[str, Any]:
    n = e + f + g + h
    if n == 0:
        return {"status": "not_estimable", "table": [e, f, g, h], "fragile": False}
    lo, hi = newcombe_paired(e, f, g, h, 2 * GUARD_LEVEL - 1)
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return {"status": "not_estimable", "table": [e, f, g, h], "fragile": False}
    if kind == "le":
        st = "pass" if hi <= margin else "fail" if lo > margin else "undetermined"
    else:
        st = "pass" if lo >= margin else "fail" if hi < margin else "undetermined"
    return {"status": st, "table": [e, f, g, h], "lo": lo, "hi": hi, "point": (f - g) / n,
            "fragile": False}  # fmt: skip


def primary(
    point: float, vals: np.ndarray, margin: float, alpha: float, direction: str
) -> dict[str, Any]:
    """Primary endpoint at alpha: p-value, one-sided (1 - alpha) bounds, fragility.
    ``direction`` 'increase' (H1: stat > margin) or 'decrease' (H1: stat < margin)."""
    vals = np.asarray(vals, dtype=float)
    b = bounds(point, vals, 1 - alpha)
    out: dict[str, Any] = {"point": point, "alpha": alpha, "undefined": b.undefined}
    if not b.estimable:
        out.update(status="not_estimable")
        return out
    f = vals[np.isfinite(vals)]

    def wrong(v: np.ndarray) -> np.ndarray:
        return np.asarray(v <= margin) if direction == "increase" else np.asarray(v >= margin)

    p = (1 + int(np.sum(wrong(f)))) / (f.size + 1)
    ps = []
    for part in np.array_split(vals, N_BATCHES):
        pf = part[np.isfinite(part)]
        ps.append((1 + int(np.sum(wrong(pf)))) / (pf.size + 1))
    p_se = float(np.std(ps, ddof=1) / math.sqrt(N_BATCHES))
    assert b.lower is not None
    assert b.upper is not None
    if direction == "increase":
        short, short_x, short_se = b.upper < margin, b.upper, b.upper_se
    else:
        short, short_x, short_se = b.lower > margin, b.lower, b.lower_se
    passes = p <= alpha
    if passes:
        status = "undetermined" if abs(p - alpha) < 2 * p_se else "pass"
    elif short:
        status = "undetermined" if _fragile(short_x, short_se, margin) else "fail"
    else:
        status = "undetermined"
    out.update(
        status=status, p=p, p_mc_se=p_se, lower=b.lower, upper=b.upper,
        lower_se=b.lower_se, upper_se=b.upper_se,
    )  # fmt: skip
    return out


def combine(prim: dict[str, Any], guards: list[dict[str, Any]], fragile_missing: bool,
            extra_inconclusive: bool = False) -> str:  # fmt: skip
    """§7.5 decision order."""
    if any(g["status"] == "fail" for g in guards) or prim["status"] == "fail":
        return "rejected"
    if (
        prim["status"] == "pass"
        and all(g["status"] == "pass" for g in guards)
        and not fragile_missing
        and not extra_inconclusive
    ):
        return "accepted"
    return "inconclusive"


# ---------------------------------------------------------------- D1


def _vals(st: Stat) -> tuple[float, np.ndarray]:
    assert st[1] is not None
    return st[0], np.asarray(st[1], dtype=float)


def d1_guards(aggs: Mapping[str, Agg]) -> list[dict[str, Any]]:
    out = []
    for name, cells, kind, margin in D1_GUARDS:
        for cell in cells:
            if cell not in aggs:
                out.append({"guard": name, "cell": cell, "status": "unknown", "fragile": False})
                continue
            pt, vals = _vals(d1_stat(name, aggs[cell]))
            b = bounds(pt, vals, GUARD_LEVEL)
            j = judge(b, kind, margin)
            out.append({"guard": name, "cell": cell, **j, "point": pt, "lower": b.lower,
                        "upper": b.upper})  # fmt: skip
    return out


def d1_primary(g: Agg, alpha: float) -> tuple[dict[str, Any], bool, dict[str, Any]]:
    """Primary of one cell: decision at alpha, fragility to missingness, extras."""
    pt, vals = _vals(d1_stat("fin_cov", g))
    prim = primary(pt, vals, D1_MARGIN, alpha, "increase")
    pts, vs = _vals(d1_stat("fin_cov", g, sensitivity=True))
    sens = primary(pts, vs, D1_MARGIN, alpha, "increase")
    fragile_missing = sens["status"] != prim["status"]
    jpt, jv = _vals(d1_stat("joint_finite", g))
    jb = bounds(jpt, jv, 0.975)
    disagree = bool(jb.estimable and jb.upper is not None and jb.upper < 0)
    cpt, cv = _vals(d1_stat("fin_cov_c", g))
    cb = bounds(cpt, cv, 0.975)
    qpt, qv = _vals(d1_stat("q10_exc_c", g))
    qb = bounds(qpt, qv, 0.975)
    calibrated = bool(
        cb.estimable
        and qb.estimable
        and cb.lower is not None
        and cb.upper is not None
        and qb.upper is not None
        and cb.lower >= 0.70
        and cb.upper <= 0.90
        and qb.upper <= 0.15
    )
    extra = {
        "sensitivity_status": sens["status"],
        "joint_finite": {
            "point": jpt,
            "lower": jb.lower,
            "upper": jb.upper,
            "disagree": disagree,
        },  # fmt: skip
        "calibration": {
            "finite_coverage": [cb.lower, cpt, cb.upper],
            "q10_exceedance": [qpt, qb.upper],
            "met": calibrated,
        },  # fmt: skip
    }
    return prim, fragile_missing, extra


def decide_d1(
    units: Mapping[str, np.ndarray],
    weights: Mapping[str, np.ndarray],
    *,
    bh_available: bool | None = None,
) -> dict[str, Any]:
    """D1 decision. ``units`` holds R0, B3, B2 and (registered run) BH. Without BH (planning)
    B2 is judged at the first Holm level 0.00625 and the BH-specific guards are 'unknown'
    and assumed to pass (B2 result labelled *conditional*, §10.7)."""
    has_bh = "BH" in units if bh_available is None else bh_available
    aggs = {c: d1_agg(units[c], weights[c]) for c in units}
    guards = d1_guards(aggs)
    shared = [g for g in guards if g["cell"] != "BH"]
    bh_g = [g for g in guards if g["cell"] == "BH"]
    res: dict[str, Any] = {"guards": guards}
    p_b2, fm_b2, ex_b2 = d1_primary(aggs["B2"], HOLM_FIRST)
    # Planning (§10.7): B2 at the first Holm level, BH-specific guards assumed to pass.
    cond = combine(p_b2, shared, fm_b2, ex_b2["joint_finite"]["disagree"])
    res["B2_conditional"] = {"primary": p_b2, "fragile_missing": fm_b2, **ex_b2,
                             "outcome": cond, "label": _label(cond, ex_b2),
                             "conditional_on_bh_guards": True}  # fmt: skip
    if not has_bh:
        res["outcome"] = cond
        return res
    p_bh, fm_bh, ex_bh = d1_primary(aggs["BH"], HOLM_FIRST)
    # Holm: the endpoint with the smaller p is judged at 0.00625; the other at 0.0125 only
    # if the first passes, otherwise it cannot be accepted.
    pv = {"B2": p_b2.get("p", 1.0), "BH": p_bh.get("p", 1.0)}
    first = min(pv, key=lambda k: (pv[k], k))
    second = "BH" if first == "B2" else "B2"
    prims = {"B2": (p_b2, fm_b2, ex_b2), "BH": (p_bh, fm_bh, ex_bh)}
    first_pass = prims[first][0]["status"] == "pass"
    p2, fm2, ex2 = d1_primary(aggs[second], ALPHA_D1)
    if not first_pass and p2["status"] == "pass":
        p2 = {**p2, "status": "undetermined", "holm_blocked": True}
    prims[second] = (p2, fm2, ex2)
    all_guards = shared + bh_g
    for k in ("B2", "BH"):
        pr, fm, ex = prims[k]
        oc = combine(pr, all_guards, fm, ex["joint_finite"]["disagree"])
        res[k] = {"primary": pr, "fragile_missing": fm, **ex, "outcome": oc,
                  "holm_order": 1 if k == first else 2}  # fmt: skip
    return res


def _label(outcome: str, extra: Mapping[str, Any]) -> str:
    if outcome != "accepted":
        return outcome
    return "accepted and calibrated" if extra["calibration"]["met"] else "accepted, not calibrated"


# ---------------------------------------------------------------- D2


def _paired(u: np.ndarray, kind: str) -> tuple[int, int, int, int]:
    if kind == "det":
        el = u[:, _I2["det_elig"]] > 0
        a, b = u[el, _I2["det_c"]] > 0, u[el, _I2["det_b"]] > 0
    else:
        a, b = u[:, _I2[f"{kind}_c"]] > 0, u[:, _I2[f"{kind}_b"]] > 0
    e = int(np.sum(a & b))
    f = int(np.sum(a & ~b))
    g = int(np.sum(~a & b))
    return e, f, g, int(a.size - e - f - g)


def decide_d2(units: Mapping[str, np.ndarray], weights: Mapping[str, np.ndarray]) -> dict[str, Any]:
    """D2 decision on R0, P2 and N2 units."""
    guards: list[dict[str, Any]] = []
    aggs = {c: d2_agg(units[c], weights[c]) for c in units}
    for name, cells, kind, margin in D2_GUARDS:
        for cell in cells:
            pt, vals = _vals(d2_stat(name, aggs[cell]))
            b = bounds(pt, vals, GUARD_LEVEL)
            guards.append({"guard": name, "cell": cell, "kind": kind, **judge(b, kind, margin),
                           "point": pt, "lower": b.lower, "upper": b.upper})  # fmt: skip
    for name, cells, kind, margin in D2_BINARY:
        for cell in cells:
            e, f, g, h = _paired(units[cell], name)
            guards.append({"guard": name, "cell": cell, **newcombe_guard(e, f, g, h, kind, margin)})
    pt, vals = _vals(d2_stat("mae", aggs["P2"]))
    prim = primary(pt, vals, D2_MARGIN, ALPHA_D2, "decrease")
    pts, vs = _vals(d2_stat("mae", aggs["P2"], sensitivity=True))
    sens = primary(pts, vs, D2_MARGIN, ALPHA_D2, "decrease")
    fm = sens["status"] != prim["status"]
    outcome = combine(prim, guards, fm)
    return {"primary": prim, "sensitivity_status": sens["status"], "fragile_missing": fm,
            "guards": guards, "outcome": outcome}  # fmt: skip
