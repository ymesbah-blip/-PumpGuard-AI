"""D2-a development-run machinery (owner 2026-12-22 18:37Z): P-1 generator wrapper, mixed
identified/fallback sequences (item 5), the development guard evaluator (item 6) and its
denominators (item 7). Fixture wells are development wells already used by the Phase D tests
(101 P2, 102 R0); IDs 200-399 are never generated here.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
import pytest

from pumpguard.phasec.harness import arm_prior, canonical_bytes
from pumpguard.phasec.model import N_REF_RPM
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well
from pumpguard.phased import d2a, d2a_eval, records
from pumpguard.phased.harness import run_phase_d
from pumpguard.phased.scoring import recompute_alerts

CFG = GenerationConfig(t_mon=400)
KEYS = ("days", "assessments", "credible")


@pytest.fixture(scope="module")
def plain() -> dict:
    return {k: generate_well(development_streams(k[0]), k[1], CFG)
            for k in ((101, "P2"), (102, "R0"))}  # fmt: skip


@pytest.fixture(scope="module")
def d4wells() -> dict:
    return {
        k: records.generate_d4_well(development_streams(k[0]), k[1], CFG)
        for k in ((101, "P2"), (102, "R0"))
    }


# ------------------------------------------------------------------ P-1


def test_remeasure_at_reference_speed_reproduces_the_generator(plain) -> None:
    for (wid, _), r in plain.items():
        st = development_streams(wid)
        for m in r.measurements:
            assert records.remeasure(r, st, m.day, CFG.speed_rpm) == m


def test_d4_well_changes_only_commissioning_readings(plain, d4wells) -> None:
    for k, r in plain.items():
        r4, speeds, diag = d4wells[k]
        assert r4.truth.keys() == r.truth.keys()
        for key, v in r.truth.items():
            np.testing.assert_array_equal(r4.truth[key], v)
        assert r4.event == r.event
        assert len(r4.measurements) == len(r.measurements) == len(speeds)
        assert speeds == d2a.d4_speeds(len(speeds), N_REF_RPM)
        assert diag == {"stepped": 18, "kept_reference": []}
        for m4, m, s in zip(r4.measurements, r.measurements, speeds, strict=True):
            if s == N_REF_RPM:
                assert m4 == m
            else:
                assert 2 <= m.day <= 29
                assert m4.vibration == m.vibration
                assert m4.flow_bpd != m.flow_bpd
                assert (m4.flow_bpd < m.flow_bpd) == (s < N_REF_RPM)


def test_remeasure_refuses_foreign_streams_and_other_hydraulics(plain) -> None:
    r = plain[(101, "P2")]
    with pytest.raises(ValueError, match="streams"):
        records.remeasure(r, development_streams(102), 5, 3150.0)
    h2 = generate_well(development_streams(110), "H2", GenerationConfig(t_mon=40))
    with pytest.raises(ValueError, match="D-H1"):
        records.remeasure(h2, development_streams(110), 5, 3150.0)


def test_dev_record_guards_its_well_range_and_cells() -> None:
    with pytest.raises(ValueError, match="200-399"):
        records.d2a_dev_record(199, "P2")
    with pytest.raises(ValueError, match="200-399"):
        records.d2a_dev_record(400, "R0")
    with pytest.raises(ValueError, match="P2 and R0"):
        records.d2a_dev_record(250, "N2")


def test_constant_speeds_are_the_identity(plain) -> None:
    """Passing the site speed for every day changes nothing (preprocessing is the identity)."""
    prior = arm_prior("A-def")
    r = plain[(101, "P2")]
    a = run_phase_d(r.measurements, prior)
    b = run_phase_d(r.measurements, prior, speeds=[N_REF_RPM] * len(r.measurements))
    assert canonical_bytes({k: a[k] for k in KEYS}) == canonical_bytes({k: b[k] for k in KEYS})


# ------------------------------------------------------------------ item 5


@pytest.fixture(scope="module")
def dev_r0() -> dict:
    """A D4 development record of the R0 fixture well (both arms, same readings)."""
    return records.d2a_dev_record(102, "R0", streams=development_streams(102), t_mon=400)


def test_mixed_sequence_level_sd_and_alerts(dev_r0, monkeypatch) -> None:
    """Force fallback on alternating 20-day blocks of an identified well: fallback days give
    BASE's level and SD exactly, identified days the D2-a values, and every alert is the
    frozen rule applied to the edited level/SD history (so alerts may differ from BASE on
    fallback days through the rule's state; those are counted separately)."""
    real = d2a.D2aLayer.update

    def mixed(self, day, *a):  # type: ignore[no-untyped-def]
        res = real(self, day, *a)
        if res.identified and (day // 20) % 2 == 0:
            return d2a.D2aDay(day, False, "forced")
        return res

    monkeypatch.setattr(d2a.D2aLayer, "update", mixed)
    # IC-2's gradient criterion (1e-6) sits at the solver's numerical floor for this fit:
    # 1e-13 relative perturbations of the readings move the gradient norm from ~1e-12 to
    # ~1.2e-6, so whether this fixture identifies depends on the platform. This test is
    # about the mixing mechanics, so IC-2 is disabled here (see the D-63 record).
    monkeypatch.setattr(d2a, "IC2_GRAD_MAX", math.inf)
    r, speeds, _ = records.generate_d4_well(development_streams(102), "R0", CFG)
    prior = arm_prior("A-def")
    base = run_phase_d(r.measurements, prior, speeds=speeds)
    out = run_phase_d(r.measurements, prior, option="D2A", speeds=speeds)
    diag = {row[0]: row for row in out["phase_d"]["days"]}
    kinds = {"identified": 0, "forced": 0}
    for got, ref in zip(out["days"], base["days"], strict=True):
        row = diag[got["day"]]
        if row[1]:
            kinds["identified"] += 1
            assert (got["phde_wear"], got["phde_wear_sd"]) == (row[3], row[4])
        else:
            kinds["forced"] += row[2] == "forced"
            assert (got["phde_wear"], got["phde_wear_sd"]) == (
                ref["phde_wear"],
                ref["phde_wear_sd"],
            )
    reasons = Counter(row[2] for row in diag.values())
    assert kinds["identified"] > 50, reasons
    assert kinds["forced"] > 50
    alerts = recompute_alerts(
        [x["phde_wear"] for x in out["days"]],
        [x["phde_wear_sd"] for x in out["days"]],
        out["credible"],
    )
    assert alerts == [x["alert_phde"] for x in out["days"]]
    assert out["credible"] == base["credible"]
    assert out["assessments"] == base["assessments"]


def _toy(n_days: int, *, ident: set[int], fail_day: int | None = None, w0: float = 0.0) -> dict:
    """A synthetic development record: w_ref rises linearly; BASE and D2A are given."""
    wr = [w0 + 0.0004 * d for d in range(n_days + 2)]
    base = {
        "wear": [],
        "sd": [],
        "alert": [],
        "flag": [False] * n_days,
        "credible": [True] * n_days,
    }
    c = {"wear": [], "sd": [], "alert": [], "flag": [False] * n_days, "credible": [True] * n_days,
         "failure": None if fail_day is None else {"day": fail_day, "error": "x"},
         "d2a_days": []}  # fmt: skip
    for d in range(1, n_days + 1):
        base["wear"].append(wr[d] + 0.001)
        base["sd"].append(0.002)
        base["alert"].append(wr[d] > 0.05)
        if fail_day is not None and d >= fail_day:
            c["wear"].append(None)
            c["sd"].append(None)
            c["alert"].append(False)
            continue
        if d in ident:
            c["wear"].append(wr[d])
            c["sd"].append(0.003)
            c["d2a_days"].append([d, True, None, wr[d], 0.003])
        else:
            c["wear"].append(base["wear"][-1])
            c["sd"].append(base["sd"][-1])
            c["d2a_days"].append([d, False, "commissioning" if d < 30 else "IC-4", None, None])
        c["alert"].append(wr[d] > 0.048)
    return {"status": "valid", "n_days": n_days, "w_ref": wr, "arms": {"BASE": base, "D2A": c}}


def test_well_counts_partition_and_alert_discrepancies() -> None:
    rec = _toy(200, ident=set(range(40, 120)), fail_day=150)
    c = d2a_eval.well_counts(rec)
    assert c["op_days"] == 171
    assert c["identified"] == 80
    assert c["missing_numerical"] == 51
    assert c["fallback"] == 171 - 80 - 51
    assert c["identified"] + c["fallback"] + c["missing_numerical"] == c["op_days"]
    assert c["fallback_reasons"] == {"IC-4": 40}
    assert c["missing_c"] == 51
    assert c["missing_b"] == 0
    assert c["fallback_days_level_sd_equal"] == 40
    assert c["fallback_days_level_sd_differ"] == 0
    # alerts: BASE fires when w > 0.05 (day > 125), D2A when w > 0.048 (day > 120)
    assert c["alert_diff_fallback"] == 5  # days 121-125 are fallback days with a discrepancy
    assert c["alert_diff_identified"] == 0
    assert c["alert_diff_missing"] == 51  # BASE alerts after the failure, D2A has no alert
    assert not c["alert_starts_equal"]
    assert c["numerical_failure_day"] == 150


# ------------------------------------------------------------------ items 6 and 7


def _cell(n: int, seed: int, w0: float) -> list[dict]:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        lo = int(rng.integers(30, 60))
        out.append(_toy(400, ident=set(range(lo, 401)), w0=w0))
    out.append({"status": "generation_failure"})
    return out


def test_evaluator_guards_labels_and_stop_rules() -> None:
    res = d2a_eval.evaluate({"P2": _cell(40, 1, 0.0), "R0": _cell(40, 2, 0.0)})
    gs = res["guards"]
    n2 = [g for g in gs if g["cell"] == "N2"]
    assert n2
    assert all(g["outcome"] == "not_evaluated" for g in n2)
    assert {g["cell"] for g in gs} == {"P2", "R0", "N2"}
    assert all(g["outcome"] in ("pass", "fail", "inconclusive") for g in gs if g["cell"] != "N2")
    assert all(g.get("status") != "unknown" for g in gs)
    for cell in ("P2", "R0"):
        t = res["cells"][cell]
        assert t["wells"] == 40
        assert t["not_valid_wells"] == {"generation_failure": 1}
        assert t["identified"] + t["fallback"] + t["missing_numerical"] == t["op_days"]
        assert t["rates"]["fallback"] == pytest.approx(t["fallback"] / t["op_days"])
        assert t["wells_numerical_failure"] == 0
    # toy D2A is exact on identified days: SD coverage 1 > 0.995 -> the R0 upper guard fails
    up = next(g for g in gs if g["guard"] == "sd_cov" and g["cell"] == "R0" and g["kind"] == "le")
    assert up["outcome"] == "fail"
    assert res["stop_rules"]["S-4"]["triggered"]
    assert "sd_cov:R0" in res["stop_rules"]["S-4"]["failed_guards"]
    assert res["stop_rules"]["S-3"]["triggered"] is False
    assert res["stop"] is True
    assert res["descriptive"]["p2_mae_difference"]["note"].startswith("descriptive")


def test_evaluator_s3_is_per_cell() -> None:
    p2 = _cell(30, 3, 0.0)
    r0 = [_toy(400, ident=set(range(300, 401))) for _ in range(30)]  # mostly fallback
    res = d2a_eval.evaluate({"P2": p2, "R0": r0})
    assert res["stop_rules"]["S-3"]["by_cell"] == {"P2": False, "R0": True}
    assert res["cells"]["R0"]["rates"]["fallback"] > d2a_eval.S3_MAX
    assert math.isfinite(res["stop_rules"]["S-2"]["p2_sd_cov_point"])


def test_evaluator_is_deterministic() -> None:
    cells = {"P2": _cell(20, 4, 0.0), "R0": _cell(20, 5, 0.0)}
    a, b = d2a_eval.evaluate(cells), d2a_eval.evaluate(cells)
    assert canonical_bytes(a) == canonical_bytes(b)
