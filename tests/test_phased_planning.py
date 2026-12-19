"""Planning study code (PD-G0a v3.1 §7-§10): scoring edges, decisions, transformations."""

from __future__ import annotations

import math

import numpy as np
import pytest

from pumpguard.phasec.streams import development_streams
from pumpguard.phased import planning as pl
from pumpguard.phased.decision import (
    boot_weights,
    bounds,
    combine,
    d1_agg,
    d1_stat,
    d1_value,
    d2_value,
    judge,
    newcombe_guard,
    primary,
)
from pumpguard.phased.records import planning_record
from pumpguard.phased.scoring import (
    D1_KEYS,
    D2_KEYS,
    H_DET,
    alert_starts,
    d1_row,
    d1_unit,
    d2_unit,
    detection,
    t_star,
)

# ---------------------------------------------------------------- scoring edges


def test_detection_window_and_miss() -> None:
    assert detection([100], 100) == (True, 0)
    assert detection([100 + H_DET - 1], 100) == (True, H_DET - 1)  # last day of the window
    assert detection([100 + H_DET], 100) == (False, H_DET)  # outside: a miss, delay H
    assert detection([99], 100) == (False, H_DET)  # early alert is never a detection
    assert detection([], 100) == (False, H_DET)


def test_t_star_needs_seven_days() -> None:
    w = [0.0] * 10 + [0.06] * 6 + [0.04] + [0.06] * 7
    assert t_star(w) == 17
    assert t_star([0.06] * 6) is None


def test_alert_starts() -> None:
    assert alert_starts([False, True, True, False, True]) == [2, 5]


def test_d1_row_scores() -> None:
    r = d1_row([28, True, 10, 50, 0.9], 28 + 30, 2000)
    assert r["score"] == "covered"
    assert not r["open"]
    assert r["is"] == 40
    r = d1_row([28, True, 10, 366, 0.2], None, 2000)
    assert r["open"]
    assert r["score"] == "covered"
    assert r["is"] is None
    assert d1_row([28, False, None, None, None], 100, 2000) is None


# ---------------------------------------------------------------- decision primitives


def test_newcombe_guard_and_undetermined() -> None:
    g = newcombe_guard(0, 0, 0, 400, "le", 0.03)
    assert g["status"] == "pass"
    g = newcombe_guard(0, 40, 0, 360, "le", 0.03)
    assert g["status"] == "fail"
    assert newcombe_guard(0, 0, 0, 0, "le", 0.03)["status"] == "not_estimable"


def test_primary_p_value_and_fragility() -> None:
    vals = np.concatenate([np.full(1990, 0.2), np.full(10, 0.05)])
    p = primary(0.2, vals, 0.10, 0.0125, "increase")
    assert math.isclose(p["p"], 11 / 2001)
    vals = np.full(2000, 0.0)
    p = primary(0.0, vals, 0.10, 0.0125, "increase")
    assert p["status"] == "fail"  # upper bound 0.0 < margin, MC-SE 0: not fragile
    b = bounds(0.1, np.linspace(0.099, 0.101, 2000), 0.95)
    assert judge(b, "ge", 0.0999)["status"] in ("undetermined",)  # within 2 MC-SE


def test_undefined_resamples_make_a_statistic_not_estimable() -> None:
    vals = np.full(2000, 0.5)
    vals[:30] = np.nan  # 1.5 % > 1 %
    assert not bounds(0.5, vals, 0.95).estimable
    assert judge(bounds(0.5, vals, 0.95), "ge", 0.0)["status"] == "not_estimable"


def test_decision_order() -> None:
    ok = {"status": "pass"}
    assert combine(ok, [ok, ok], False) == "accepted"
    assert combine(ok, [ok, {"status": "fail"}], False) == "rejected"
    assert combine({"status": "fail"}, [ok], False) == "rejected"
    assert combine(ok, [ok, {"status": "undetermined"}], False) == "inconclusive"
    assert combine(ok, [ok, {"status": "not_estimable"}], False) == "inconclusive"
    assert combine(ok, [ok], True) == "inconclusive"  # fragile to missingness


def test_weighted_median_statistic_matches_numpy_for_unit_weights() -> None:
    u = np.zeros((5, len(D1_KEYS)))
    i_s, i_n = D1_KEYS.index("wr_sum"), D1_KEYS.index("wr_n")
    vals = [1.0, 3.0, 2.0, 5.0, 4.0]
    u[:, i_s] = vals
    u[:, i_n] = 1
    assert d1_value("width_median", u) == 3.0
    w = np.ones((1, 5))
    assert d1_stat("width_median", d1_agg(u, w))[1][0] == 3.0


# ---------------------------------------------------------------- transformations


@pytest.fixture(scope="module")
def blocks() -> dict:
    recs = [
        planning_record(s, c, streams=development_streams(s))
        for c in ("R0", "B2", "B3", "P2", "N2")
        for s in range(6)
    ]
    return pl.build_blocks(recs)


def test_null_edits_reproduce_the_block(blocks) -> None:
    b3 = blocks["B3"]
    assert np.array_equal(pl.widen_units(b3.records, 1.0), b3.d1)
    p2 = blocks["P2"]
    assert np.allclose(
        pl.shrink_wear_units(p2.records, 1.0), p2.d2, rtol=0, atol=1e-15, equal_nan=True
    )
    u = pl.shift_delay_units(blocks["R0"].d2, blocks["R0"].records, 0)
    assert np.array_equal(u, blocks["R0"].d2, equal_nan=True)


def test_random_edit_deltas_equal_full_recomputation(blocks) -> None:
    """Applying every A1-D1 flip (or every U6 removal) through deltas equals recomputing the
    units from the edited primitives."""
    b2 = blocks["B2"]
    own, dl = pl.flip_deltas(b2.records)
    u = b2.d1.copy()
    np.add.at(u, own, dl)
    ref = []
    for rec in b2.records:
        rows = []
        for a in rec["arms"]["D1"]["assessments"]:
            r = d1_row(a, rec.get("event_day"), rec["t_truth"])
            if r is not None and not r["open"] and r["score"] == "miss" and r["t_obs"] is not None:
                t = r["t_obs"]
                r = d1_row(
                    [a[0], True, min(a[2], t), max(a[3], t), a[4]],
                    rec.get("event_day"),
                    rec["t_truth"],
                )
            rows.append(r)
        ref.append(d1_unit(rec, cand_rows=rows))
    assert np.allclose(u, np.array(ref), rtol=0, atol=1e-9)
    own, dl = pl.removal_deltas(b2.records)
    u = b2.d1.copy()
    np.add.at(u, own, dl)
    ref = np.array(
        [
            d1_unit(rec, cand_rows=[None] * len(rec["arms"]["D1"]["assessments"]))
            for rec in b2.records
        ]
    )
    assert np.allclose(u, ref, rtol=0, atol=1e-9)


def test_every_scenario_attains_its_target_or_is_infeasible(blocks) -> None:
    edits = pl.solve_scenarios(blocks, ("D1", "D2"))
    expected = {("A1-D1", "B2"), ("T1-D1", "B2"), ("U4", "R0"), ("U4", "B3"), ("U5", "R0"),
                ("U5", "B3"), ("U6", "R0"), ("U6", "B2"), ("U6", "B3"), ("A1-D2", "P2"),
                ("T1-D2", "P2"), ("U1", "R0"), ("U2", "R0"), ("U2", "P2"), ("U3", "R0"),
                ("U3", "P2")}  # fmt: skip
    assert set(edits) == expected
    for e in edits.values():
        if not e.feasible:
            assert e.note, e.summary()
            continue
        assert e.achieved is not None
        assert math.isfinite(e.achieved)
        if e.scenario in ("U1", "U2"):
            # whole wells: the achieved contrast is within one well (1/n) of the target
            n = pl._contrast(blocks[e.cell].d2, "fa" if e.scenario == "U1" else "det")[2]
            assert abs(e.achieved - e.target) <= 1.0 / n + 1e-12
        elif e.scenario == "U3":
            assert e.achieved >= e.target
        elif e.scenario in ("A1-D2", "T1-D2"):
            assert abs(e.achieved - e.target) <= 1e-4
        else:
            assert abs(e.achieved - e.target) <= pl.MC_CHECK_TOL + 0.02  # MC check enforced in code


def test_replicates_are_reproducible(blocks) -> None:
    edits = pl.solve_scenarios(blocks, ("D1", "D2"))
    a = pl.simulate(blocks, edits, 100, 100, "A0", "D2", 2, 200)
    b = pl.simulate(blocks, edits, 100, 100, "A0", "D2", 2, 200)
    assert a == b
    w1 = boot_weights(10, 5, pl.rng_for("R0", 100, 200, "A0", 0, 2))
    w2 = boot_weights(10, 5, pl.rng_for("R0", 200, 100, "A0", 0, 2))
    assert not np.array_equal(w1, w2)  # separated by size pair


def test_d2_units_shape(blocks) -> None:
    u = blocks["R0"].d2
    assert u.shape[1] == len(D2_KEYS)
    assert math.isfinite(float(d2_value("est_avail", u)))
    assert d2_unit(blocks["R0"].records[0]).shape == (len(D2_KEYS),)


@pytest.mark.parametrize(
    "name",
    ["fin_cov", "opn_cov", "fin_cov_c", "q10_exc_c", "q10_absdev", "is_ratio", "fin_share",
     "avail", "width_median", "joint_finite"],
)  # fmt: skip
def test_d1_bootstrap_rows_equal_recomputation_on_the_resample(blocks, name) -> None:
    """Each resample's statistic (from W @ U) equals the full-sample statistic recomputed
    on the explicitly resampled wells."""
    u = blocks["B2"].d1
    w = boot_weights(u.shape[0], 4, np.random.default_rng(7))
    _, vals = d1_stat(name, d1_agg(u, w))
    for r in range(4):
        ref = d1_value(name, np.repeat(u, w[r].astype(int), axis=0))
        assert (math.isnan(ref) and math.isnan(vals[r])) or math.isclose(
            vals[r], ref, rel_tol=1e-12, abs_tol=1e-12
        )


@pytest.mark.parametrize("name", ["mae", "est_avail", "sd_cov", "delay"])
def test_d2_bootstrap_rows_equal_recomputation_on_the_resample(blocks, name) -> None:
    from pumpguard.phased.decision import d2_agg, d2_stat

    u = blocks["R0"].d2
    w = boot_weights(u.shape[0], 4, np.random.default_rng(8))
    _, vals = d2_stat(name, d2_agg(u, w))
    for r in range(4):
        ref = d2_value(name, np.repeat(u, w[r].astype(int), axis=0))
        assert (math.isnan(ref) and math.isnan(vals[r])) or math.isclose(
            vals[r], ref, rel_tol=1e-12, abs_tol=1e-12
        )


def test_freeze1b_plans_d1_only(blocks) -> None:
    """Freeze 1b (owner decision 2026-12-19): D1 only; no D2 scenario is solved."""
    assert pl.WORK_PACKAGES == ("D1",)
    edits = pl.solve_scenarios(blocks)
    assert {s for s, _ in edits} <= set(pl.D1_SCEN)
    assert {c for _, c in edits} <= set(pl.D1_CELLS)
    a = pl.simulate(blocks, edits, 100, 0, "A0", "D1", 2, 200)
    assert a == pl.simulate(blocks, edits, 100, 0, "A0", "D1", 2, 200)
    assert not a["infeasible"]


def test_allocate_d1_rule() -> None:
    def res(acc: int, rej: int, a1_feasible: bool = True) -> dict:
        r = {"reps": 100, "infeasible": False}
        out = {s: {**r, "counts": {"B2_conditional": {"rejected": rej}}} for s in ("U4", "U5")}
        out["U6"] = {"infeasible": True}
        out["A1-D1"] = (
            {**r, "counts": {"B2_conditional": {"accepted": acc}}}
            if a1_feasible
            else {"infeasible": True}
        )
        return out

    a = pl.allocate_d1({100: res(70, 90), 200: res(85, 79), 300: res(85, 85), 400: res(90, 99)})
    assert a["chosen"]["n_D1"] == 300
    assert a["chosen"]["total"] == 1200
    assert any("U6 infeasible" in n for n in a["chosen"]["notes"])
    assert pl.allocate_d1({100: res(0, 99, a1_feasible=False)})["chosen"] is None
