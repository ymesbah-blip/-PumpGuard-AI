"""Development-only planning study (PD-G0a v3.1 §10.3-§10.7).

Input: planning-well records (:mod:`.records`). Output: operating characteristics
P(accepted), P(rejected), P(inconclusive) of the complete §7-§9 decision for every size
pair (n_D1, n_D2) on the grid and every scenario, and the §10.6 allocation.

**Scenario transformations** edit candidate primitives only (BASE is never changed) and
every derived quantity is recomputed (:mod:`.scoring`). Deterministic edits (U3, U4, U5,
A1-D2, T1-D2) are applied once to the planning block. Random edits (A1-D1, T1-D1, T2, U1,
U2, U6) are drawn per replicate on the whole planning block (purpose 1), before the
replicate's resampling (purpose 0). A random edit of one assessment changes its well's
unit by an exact precomputed delta (recomputed contribution minus original).

**Targets.** Each solved constant (pi, c, r, q, k, s) is computed once on the full planning
block and checked: the target must be attained (deterministic edits: within the bisection
tolerance; random edits: the mean statistic over 200 transformation draws within
0.005 + 2 MC-SE of the target). Otherwise the scenario is reported as infeasible for that
cell and not simulated. Freeze 1 choices where the registration is silent:

* A1-D1/T1-D1 edit only assessments with an observed outcome (a censored miss has no
  outcome to move a bound to); pi is solved on the expected unit sums.
* U1/U2 edit k = ceil(max(target - c0, 0) n) wells (c0 = the observed contrast), which
  equals the registered ceil(0.05 n) when c0 = 0 and attains the target otherwise.
* U3 uses the smallest whole-day shift s >= 30 whose restricted-delay contrast reaches
  +30 d (the registered +30 d shift when that suffices).
* A1-D2/T1-D2 and U4/U5 are applied to the target cell(s) named in §10.4 only.

RNG: ``default_rng([20261221, cell_index, n_D1, n_D2, scenario_id, replicate, purpose])``,
cell_index R0 0, B2 1, B3 2, P2 3, N2 4, BH proxy 5; purpose 0 resampling, 1
transformation, 2 bootstrap.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .decision import boot_weights, d1_value, d2_value, decide_d1, decide_d2
from .scoring import (
    D1_KEYS,
    D2_KEYS,
    H_DET,
    d1_row,
    d1_rows,
    d1_unit,
    d2_unit,
    pair_contrib,
    recompute_alerts,
)

__all__ = [
    "GRID",
    "PLANNING_SEED",
    "SCENARIOS",
    "Block",
    "allocate",
    "allocate_d1",
    "build_blocks",
    "simulate",
    "solve_scenarios",
]

PLANNING_SEED = 20261221
GRID = (100, 200, 300, 400, 600, 800)
CELL_INDEX = {"R0": 0, "B2": 1, "B3": 2, "P2": 3, "N2": 4, "BH": 5}
SCENARIOS: dict[str, int] = {
    "A0": 0, "A1-D1": 1, "A1-D2": 2, "T1-D1": 3, "T1-D2": 4, "T2": 5,
    "U1": 6, "U2": 7, "U3": 8, "U4": 9, "U5": 10, "U6": 11,
}  # fmt: skip
D1_SCEN = ("A0", "A1-D1", "T1-D1", "T2", "U4", "U5", "U6")
D2_SCEN = ("A0", "A1-D2", "T1-D2", "U1", "U2", "U3")
TARGETS = {
    "A1-D1": 0.15, "T1-D1": 0.10, "A1-D2": -0.015, "T1-D2": -0.010,
    "U1": 0.05, "U2": -0.05, "U3": 30.0, "U4": 1.4, "U5": 0.10, "U6": -0.03,
}  # fmt: skip
#: Work packages planned (owner decision 2026-12-19, Freeze 1b): D1 only; D2 returns to
#: definition. With D1 only, n_D2 = 0 everywhere (RNG key, R0 size = n_D1) and the D1
#: allocation (:func:`allocate_d1`) applies.
WORK_PACKAGES: tuple[str, ...] = ("D1",)
D1_CELLS = ("R0", "B2", "B3")
BISECT_TOL = 1e-4
MC_CHECK_DRAWS = 200
MC_CHECK_TOL = 0.005
_I1 = {k: i for i, k in enumerate(D1_KEYS)}
_I2 = {k: i for i, k in enumerate(D2_KEYS)}


def rng_for(cell: str, n1: int, n2: int, scen: str, rep: int, purpose: int) -> np.random.Generator:
    return np.random.default_rng(
        [PLANNING_SEED, CELL_INDEX[cell], n1, n2, SCENARIOS[scen], rep, purpose]
    )


# ---------------------------------------------------------------- blocks


@dataclass
class Block:
    """One cell's planning block: valid well records and their units."""

    cell: str
    records: list[dict[str, Any]]
    d1: np.ndarray | None = None
    d2: np.ndarray | None = None
    excluded: dict[str, int] = field(default_factory=dict)


def build_blocks(records: Iterable[dict[str, Any]]) -> dict[str, Block]:
    blocks: dict[str, Block] = {}
    for r in records:
        b = blocks.setdefault(r["cell"], Block(r["cell"], []))
        if r["status"] != "valid":
            b.excluded[r["status"]] = b.excluded.get(r["status"], 0) + 1
            continue
        b.records.append(r)
    for b in blocks.values():
        b.records.sort(key=lambda r: r["well_seed_id"])
        if b.records and "D1" in b.records[0]["arms"]:
            b.d1 = np.array([d1_unit(r) for r in b.records])
        if b.records and "D2" in b.records[0]["arms"]:
            b.d2 = np.array([d2_unit(r) for r in b.records])
    return blocks


# ---------------------------------------------------------------- edits


def _bisect(f: Callable[[float], float], target: float, lo: float, hi: float,
            increasing: bool, tol: float = BISECT_TOL, max_iter: int = 200) -> float:  # fmt: skip
    """x in [lo, hi] with f(x) = target for monotone f (direction given)."""
    for _ in range(max_iter):
        if hi - lo <= tol:
            break
        mid = 0.5 * (lo + hi)
        v = f(mid)
        if (v < target) == increasing:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def flip_deltas(recs: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """A1-D1 edit candidates: per candidate assessment that is available, finite, scored,
    a miss with an observed outcome: (owner well index, unit delta) after
    q10 <- min(q10, t), q90 <- max(q90, t)."""
    owners, deltas = [], []
    for i, rec in enumerate(recs):
        rc_all, rb_all = d1_rows(rec, "D1"), d1_rows(rec, "BASE")
        for a, rc, rb in zip(rec["arms"]["D1"]["assessments"], rc_all, rb_all, strict=True):
            if rc is None or rc["open"] or rc["score"] != "miss" or rc["t_obs"] is None:
                continue
            t = rc["t_obs"]
            new = d1_row([a[0], True, min(rc["q10"], t), max(rc["q90"], t), a[4]],
                         rec.get("event_day"), rec["t_truth"])  # fmt: skip
            owners.append(i)
            deltas.append(pair_contrib(new, rb) - pair_contrib(rc, rb))
    k = len(D1_KEYS)
    return np.array(owners, dtype=np.int64), np.array(deltas).reshape(-1, k)


def removal_deltas(recs: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    """U6 edit candidates: every available candidate assessment -> missing."""
    owners, deltas = [], []
    for i, rec in enumerate(recs):
        for rc, rb in zip(d1_rows(rec, "D1"), d1_rows(rec, "BASE"), strict=True):
            if rc is None:
                continue
            owners.append(i)
            deltas.append(pair_contrib(None, rb) - pair_contrib(rc, rb))
    return np.array(owners, dtype=np.int64), np.array(deltas).reshape(-1, len(D1_KEYS))


def widen_units(recs: list[dict[str, Any]], r: float) -> np.ndarray:
    """U4/U5: candidate q90' = q10 + r (q90 - q10) (rounded up to a whole day)."""
    out = []
    for rec in recs:
        rows: list[dict[str, Any] | None] = []
        for a in rec["arms"]["D1"]["assessments"]:
            if not a[1]:
                rows.append(None)
                continue
            q90 = a[2] + math.ceil(r * (a[3] - a[2]) - 1e-9)
            rows.append(d1_row([a[0], True, a[2], int(q90), a[4]], rec.get("event_day"),
                               rec["t_truth"]))  # fmt: skip
        out.append(d1_unit(rec, cand_rows=rows))
    return np.array(out)


def shrink_wear_units(recs: list[dict[str, Any]], c: float) -> np.ndarray:
    """A1-D2/T1-D2: w' = w_ref + c (w - w_ref) on days >= 30; alerts recomputed by the
    frozen WearAlertRule from (w', SD, credibility)."""
    out = []
    for rec in recs:
        arm = rec["arms"]["D2"]
        wr = rec["w_ref"]
        wear = list(arm["wear"])
        for d in range(30, len(wear) + 1):
            if wear[d - 1] is not None and wr[d] is not None:
                wear[d - 1] = wr[d] + c * (wear[d - 1] - wr[d])
        alerts = recompute_alerts(wear, arm["sd"], arm["credible"])
        out.append(d2_unit(rec, cand_arm={**arm, "wear": wear, "alert": alerts}))
    return np.array(out)


def shift_delay_units(units: np.ndarray, recs: list[dict[str, Any]], s: int) -> np.ndarray:
    """U3: every candidate alert start >= t* moves s days later (detection and delay
    recomputed; a detection pushed past t* + H - 1 is a miss)."""
    u = units.copy()
    for i, _rec in enumerate(recs):
        if u[i, _I2["det_elig"]] <= 0:
            continue
        if u[i, _I2["det_c"]] > 0:
            d = u[i, _I2["delay_c"]] + s
            if d > H_DET - 1:
                u[i, _I2["det_c"]], u[i, _I2["delay_c"]] = 0.0, float(H_DET)
            else:
                u[i, _I2["delay_c"]] = d
    return u


def _contrast(u: np.ndarray, kind: str) -> tuple[float, np.ndarray, int]:
    if kind == "det":
        el = u[:, _I2["det_elig"]] > 0
        a, b = u[el, _I2["det_c"]] > 0, u[el, _I2["det_b"]] > 0
        idx = np.flatnonzero(el)
    else:
        a, b = u[:, _I2[f"{kind}_c"]] > 0, u[:, _I2[f"{kind}_b"]] > 0
        idx = np.arange(u.shape[0])
    n = a.size
    return ((np.sum(a & ~b) - np.sum(~a & b)) / n if n else math.nan), idx, n


# ---------------------------------------------------------------- solving


@dataclass
class Edit:
    scenario: str
    cell: str
    feasible: bool
    constant: float | None
    achieved: float | None
    target: float
    note: str = ""
    units: np.ndarray | None = None  # deterministic edits: the edited block units
    owners: np.ndarray | None = None  # random edits: per-row owner well
    deltas: np.ndarray | None = None
    prob: float | None = None
    pick: np.ndarray | None = None  # U1/U2: candidate well indices and count
    k: int = 0

    def summary(self) -> dict[str, Any]:
        return {"scenario": self.scenario, "cell": self.cell, "feasible": self.feasible,
                "constant": self.constant, "achieved": self.achieved, "target": self.target,
                "note": self.note}  # fmt: skip


def apply_random(e: Edit, base: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """One transformation draw of a random edit on the whole block."""
    u = base.copy()
    if e.owners is not None and e.deltas is not None and e.prob is not None:
        m = rng.random(e.owners.size) < e.prob
        if m.any():
            np.add.at(u, e.owners[m], e.deltas[m])
    elif e.pick is not None and e.k > 0:
        chosen = rng.choice(e.pick, size=e.k, replace=False)
        if e.scenario == "U1":
            u[chosen, _I2["fa_c"]] = 1.0
        else:  # U2: e -> g, the candidate misses
            u[chosen, _I2["det_c"]] = 0.0
            u[chosen, _I2["delay_c"]] = float(H_DET)
    return u


def _mc_check(e: Edit, base: np.ndarray, stat: Callable[[np.ndarray], float], seed: int) -> None:
    rng = np.random.default_rng([PLANNING_SEED, CELL_INDEX[e.cell], SCENARIOS[e.scenario], seed])
    vals = np.array([stat(apply_random(e, base, rng)) for _ in range(MC_CHECK_DRAWS)])
    vals = vals[np.isfinite(vals)]
    if vals.size < MC_CHECK_DRAWS // 2:
        e.feasible, e.note = False, "target statistic undefined"
        return
    mean = float(vals.mean())
    se = float(vals.std(ddof=1) / math.sqrt(vals.size))
    e.achieved = mean
    if abs(mean - e.target) > MC_CHECK_TOL + 2 * se:
        e.feasible = False
        e.note = (e.note + "; " if e.note else "") + (
            f"target not attained (mean {mean:.4f} +- {se:.4f})"
        )


def solve_scenarios(
    blocks: Mapping[str, Block], work_packages: tuple[str, ...] = WORK_PACKAGES
) -> dict[tuple[str, str], Edit]:
    """Every solved constant, computed once on the full planning blocks, with target checks.
    D2 scenarios are solved only when ``"D2"`` is among ``work_packages``."""
    out: dict[tuple[str, str], Edit] = {}

    # A1-D1 / T1-D1 on B2 (and the BH proxy uses the same constant).
    b2 = blocks["B2"]
    assert b2.d1 is not None
    own, dl = flip_deltas(b2.records)
    base = b2.d1
    for scen in ("A1-D1", "T1-D1"):
        tgt = TARGETS[scen]

        def expected(p: float, base: np.ndarray = base, dl: np.ndarray = dl,
                     own: np.ndarray = own) -> float:  # fmt: skip
            u = base.copy()
            np.add.at(u, own, p * dl)
            return float(d1_value("fin_cov", u))

        e = Edit(scen, "B2", True, None, None, tgt, owners=own, deltas=dl)
        v0, v1 = expected(0.0), expected(1.0)
        if not (v0 <= tgt <= v1):
            e.feasible, e.note, e.achieved = (
                False,
                f"pi outside [0, 1] (stat {v0:.4f}..{v1:.4f})",
                v0,
            )
        else:
            e.prob = e.constant = _bisect(expected, tgt, 0.0, 1.0, increasing=True)
            _mc_check(e, base, lambda u: float(d1_value("fin_cov", u)), 1)
        out[(scen, "B2")] = e

    # U4 / U5 on R0 and B3 (deterministic width edit).
    for scen, stat_name, tgt in (("U4", "width_median", 1.4), ("U5", "is_ratio", 0.10)):
        for cell in ("R0", "B3"):
            blk = blocks[cell]
            assert blk.d1 is not None

            def f(r: float, blk: Block = blk, stat_name: str = stat_name) -> float:
                return float(d1_value(stat_name, widen_units(blk.records, r)))

            e = Edit(scen, cell, True, None, None, tgt)
            v1, vmax = f(1.0), f(10.0)
            if not (v1 <= tgt <= vmax):
                e.feasible, e.achieved = False, v1
                e.note = f"r outside [1, 10] (stat {v1:.4f}..{vmax:.4f})"
            else:
                r = _bisect(f, tgt, 1.0, 10.0, increasing=True, tol=1e-3)
                e.constant, e.units = r, widen_units(blk.records, r)
                e.achieved = float(d1_value(stat_name, e.units))
                if abs(e.achieved - tgt) > MC_CHECK_TOL:
                    e.feasible = False
                    e.note = f"target not attained ({e.achieved:.4f})"
            out[(scen, cell)] = e

    # U6 on every D1 cell (random removal with probability q).
    for cell in ("R0", "B2", "B3"):
        blk = blocks[cell]
        assert blk.d1 is not None
        u = blk.d1
        el, avc, avb = (float(u[:, _I1[k]].sum()) for k in ("el", "av_c", "av_b"))
        tgt = TARGETS["U6"]
        q = 1.0 - (tgt * el + avb) / avc if avc > 0 else math.nan
        own, dl = removal_deltas(blk.records)
        e = Edit("U6", cell, bool(0.0 <= q <= 1.0), q, None, tgt, owners=own, deltas=dl, prob=q)
        if not e.feasible:
            e.note = f"q = {q:.4f} outside [0, 1]"
        else:
            _mc_check(e, u, lambda x: float(d1_value("avail", x)), 6)
        out[("U6", cell)] = e

    if "D2" not in work_packages:
        return out

    # A1-D2 / T1-D2 on P2 (deterministic wear shrink).
    p2 = blocks["P2"]
    for scen in ("A1-D2", "T1-D2"):
        tgt = TARGETS[scen]

        def g(c: float, p2: Block = p2) -> float:
            return float(d2_value("mae", shrink_wear_units(p2.records, c)))

        e = Edit(scen, "P2", True, None, None, tgt)
        v0, v1 = g(0.0), g(1.0)
        if not (v0 <= tgt <= v1):
            e.feasible, e.achieved = False, v1
            e.note = f"c outside [0, 1] (stat {v0:.4f}..{v1:.4f})"
        else:
            c = _bisect(g, tgt, 0.0, 1.0, increasing=True)
            e.constant, e.units = c, shrink_wear_units(p2.records, c)
            e.achieved = float(d2_value("mae", e.units))
            if abs(e.achieved - tgt) > 1e-4:
                e.feasible, e.note = False, f"target not attained ({e.achieved:.5f})"
        out[(scen, "P2")] = e

    # U1 (R0 false alerts), U2 (R0, P2 detection): whole-well random choices.
    for scen, cells, kind in (("U1", ("R0",), "fa"), ("U2", ("R0", "P2"), "det")):
        for cell in cells:
            blk = blocks[cell]
            assert blk.d2 is not None
            u = blk.d2
            c0, idx, n = _contrast(u, kind)
            tgt = TARGETS[scen]
            if scen == "U1":
                k = math.ceil(max(tgt - c0, 0.0) * n - 1e-9)
                sub = idx[(u[idx, _I2["fa_c"]] <= 0) & (u[idx, _I2["fa_b"]] <= 0)]
            else:
                k = math.ceil(max(c0 - tgt, 0.0) * n - 1e-9)
                sub = idx[(u[idx, _I2["det_c"]] > 0) & (u[idx, _I2["det_b"]] > 0)]
            e = Edit(scen, cell, k <= sub.size and n > 0, float(k), None, tgt, pick=sub, k=k)
            if not e.feasible:
                e.note = f"needs {k} wells, {sub.size} available"
            else:
                e.achieved = float(_contrast(apply_random(e, u, np.random.default_rng(0)), kind)[0])
                if abs(e.achieved - tgt) > 1.0 / n + 1e-12:
                    e.feasible, e.note = False, f"target not attained ({e.achieved:.4f})"
            out[(scen, cell)] = e

    # U3 (R0, P2 restricted delay +30 d): smallest shift s >= 30 reaching +30 d.
    for cell in ("R0", "P2"):
        blk = blocks[cell]
        assert blk.d2 is not None
        e = Edit("U3", cell, False, None, None, TARGETS["U3"])
        for s in range(30, H_DET + 1):
            uu = shift_delay_units(blk.d2, blk.records, s)
            v = float(d2_value("delay", uu))
            if math.isfinite(v) and v >= TARGETS["U3"]:
                e.feasible, e.constant, e.units, e.achieved = True, float(s), uu, v
                break
        if not e.feasible:
            e.note = "restricted-delay contrast +30 d not reachable"
        out[("U3", cell)] = e
    return out


# ---------------------------------------------------------------- simulation


def _cell_units(
    blocks: Mapping[str, Block], edits: Mapping[tuple[str, str], Edit], scen: str, cell: str,
    wp: str, rng_t: np.random.Generator,
) -> np.ndarray | None:  # fmt: skip
    src = "B2" if cell == "BH" else cell
    blk = blocks[src]
    base = blk.d1 if wp == "D1" else blk.d2
    assert base is not None
    key_scen = "T1-D1" if scen == "T2" else scen
    e = edits.get((key_scen, src))
    if e is None:
        return base
    if not e.feasible:
        return None
    if e.units is not None:
        return e.units
    return apply_random(e, base, rng_t)


def run_replicate(
    blocks: Mapping[str, Block], edits: Mapping[tuple[str, str], Edit],
    n1: int, n2: int, scen: str, rep: int, b: int, wp: str,
) -> dict[str, Any] | None:  # fmt: skip
    """One replicate of one work package's complete decision; None if infeasible."""
    if wp == "D1":
        cells = ["R0", "B2", "B3"] + (["BH"] if scen in ("T2", "A0", "A1-D1", "T1-D1") else [])
    else:
        cells = ["R0", "P2", "N2"]
    sizes = {"R0": max(n1, n2), "B2": n1, "B3": n1, "BH": n1, "P2": n2, "N2": n2}
    units: dict[str, np.ndarray] = {}
    weights: dict[str, np.ndarray] = {}
    for cell in cells:
        u = _cell_units(blocks, edits, scen, cell, wp, rng_for(cell, n1, n2, scen, rep, 1))
        if u is None:
            return None
        idx = rng_for(cell, n1, n2, scen, rep, 0).integers(0, u.shape[0], size=sizes[cell])
        units[cell] = u[idx]
        weights[cell] = boot_weights(sizes[cell], b, rng_for(cell, n1, n2, scen, rep, 2))
    if wp == "D2":
        return {"D2": decide_d2(units, weights)["outcome"]}
    full = decide_d1(units, weights)
    out: dict[str, Any] = {"B2_conditional": full["B2_conditional"]["outcome"]}
    if "BH" in units:
        out["B2_proxy"] = full["B2"]["outcome"]
        out["BH_proxy"] = full["BH"]["outcome"]
        out["any_accepted_proxy"] = "accepted" in (full["B2"]["outcome"], full["BH"]["outcome"])
    return out


def simulate(
    blocks: Mapping[str, Block], edits: Mapping[tuple[str, str], Edit],
    n1: int, n2: int, scen: str, wp: str, reps: int, b: int,
) -> dict[str, Any]:  # fmt: skip
    """R replicates of one (pair, scenario, work package): outcome counts."""
    counts: dict[str, dict[str, int]] = {}
    for rep in range(reps):
        r = run_replicate(blocks, edits, n1, n2, scen, rep, b, wp)
        if r is None:
            return {"infeasible": True}
        for k, v in r.items():
            key = str(v)
            counts.setdefault(k, {})
            counts[k][key] = counts[k].get(key, 0) + 1
    return {"infeasible": False, "reps": reps, "counts": counts}


def prob(counts: Mapping[str, int], outcome: str, reps: int) -> tuple[float, float]:
    p = counts.get(outcome, 0) / reps
    return p, math.sqrt(p * (1 - p) / reps)


def allocate(results: Mapping[tuple[int, int], Mapping[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """§10.6: smallest qualifying pair by total wells (BH counted as n_D1), ties by the
    smaller maximum."""
    rows = []
    for (n1, n2), res in results.items():
        ok, why = True, []

        def p_of(scen: str, key: str, outcome: str, res: Any = res) -> float | None:
            r = res.get(scen)
            if r is None or r.get("infeasible"):
                return None
            return float(r["counts"].get(key, {}).get(outcome, 0) / r["reps"])

        for scen, key in (("A1-D1", "B2_conditional"), ("A1-D2", "D2")):
            p = p_of(scen, key, "accepted")
            if p is None or p < 0.80:
                ok = False
                why.append(f"P(accepted|{scen}) = {p}")
        for scen, key in (("U4", "B2_conditional"), ("U5", "B2_conditional"),
                          ("U6", "B2_conditional"), ("U1", "D2"), ("U2", "D2"),
                          ("U3", "D2")):  # fmt: skip
            p = p_of(scen, key, "rejected")
            if p is None:
                why.append(f"{scen} infeasible (not required)")
                continue
            if p < 0.80:
                ok = False
                why.append(f"P(rejected|{scen}) = {p}")
        total = max(n1, n2) + 3 * n1 + 2 * n2
        rows.append({"n_D1": n1, "n_D2": n2, "total": total, "max": max(n1, n2),
                     "qualifies": ok, "notes": why})  # fmt: skip
    q = sorted((r for r in rows if r["qualifies"]), key=lambda r: (r["total"], r["max"]))
    return {"pairs": rows, "chosen": q[0] if q else None}


def allocate_d1(results: Mapping[int, Mapping[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """§10.6 restricted to D1 (Freeze 1b): n_D1 qualifies if P(accepted | A1-D1) >= 0.80
    (B2, conditional on the BH-specific guards) and P(rejected | U_k) >= 0.80 for every
    feasible U4, U5, U6; the smallest qualifying n_D1 is chosen (R0, B2, B3 and BH all n_D1).
    An infeasible A1-D1 means no size qualifies: reported, the owner decides."""
    rows = []
    for n1, res in sorted(results.items()):
        ok, why = True, []

        def p_of(scen: str, outcome: str, res: Any = res) -> float | None:
            r = res.get(scen)
            if r is None or r.get("infeasible"):
                return None
            c = r["counts"].get("B2_conditional", {})
            return float(c.get(outcome, 0) / r["reps"])

        p = p_of("A1-D1", "accepted")
        if p is None or p < 0.80:
            ok = False
            why.append(f"P(accepted|A1-D1) = {p}")
        for scen in ("U4", "U5", "U6"):
            p = p_of(scen, "rejected")
            if p is None:
                why.append(f"{scen} infeasible (not required)")
                continue
            if p < 0.80:
                ok = False
                why.append(f"P(rejected|{scen}) = {p}")
        rows.append({"n_D1": n1, "total": 4 * n1, "qualifies": ok, "notes": why})
    q = [r for r in rows if r["qualifies"]]
    return {"sizes": rows, "chosen": q[0] if q else None}
