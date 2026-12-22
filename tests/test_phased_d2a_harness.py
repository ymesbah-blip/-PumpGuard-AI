"""D2-a opt-in arm in the Phase D harness: E1-4, exact BASE fallback (development only).

Every day on which D2-a does not identify wear (commissioning, IC-1 to IC-5) must give
BASE's level, SD and alert exactly, so a well that falls back on every day is byte-identical
to BASE. Fixture wells are development wells already used by the Phase D tests.
"""

from __future__ import annotations

import dataclasses

import pytest

from pumpguard.phasec.harness import arm_prior, canonical_bytes
from pumpguard.phasec.identifiability import _map, analysis_points
from pumpguard.phasec.model import N_REF_RPM
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import generate_well
from pumpguard.phased import d2a
from pumpguard.phased.harness import run_phase_d

KEYS = ("days", "assessments", "credible")


@pytest.fixture(scope="module")
def wells() -> dict:
    return {k: generate_well(development_streams(k[0]), k[1], measure_until=400)
            for k in ((101, "P2"), (105, "B2"), (102, "R0"))}  # fmt: skip


@pytest.fixture(scope="module")
def base(wells) -> dict:
    prior = arm_prior("A-def")
    return {k: run_phase_d(r.measurements, prior) for k, r in wells.items()}


def _same(a: dict, b: dict) -> bool:
    return canonical_bytes({k: a[k] for k in KEYS}) == canonical_bytes({k: b[k] for k in KEYS})


@pytest.fixture(scope="module")
def d4(wells) -> dict:
    """The R0 fixture well with its commissioning readings (days 2-29) replaced by
    noise-free readings of the Phase C map at the nominal point (w = 0) at the commanded D4
    speeds, so that the D2-a fit is consistent. These tests check the fallback mechanics,
    not the estimate's accuracy; BASE is run on the same modified stream."""
    m = _map()
    t = dict(analysis_points()[0]["theta"])
    r = wells[(102, "R0")]
    speeds = d2a.d4_speeds(len(r.measurements), N_REF_RPM)
    meas = list(r.measurements)
    for i, mm in enumerate(meas):
        if 2 <= mm.day <= 29 and mm.running:
            n = speeds[i]
            y = m.readings(m.solve(t, n), t, n)
            meas[i] = dataclasses.replace(
                mm, flow_bpd=float(y[0]), intake_bar=float(y[1]), discharge_bar=float(y[2])
            )
    base = run_phase_d(meas, arm_prior("A-def"), speeds=speeds)  # same preprocessing as D2A
    return {"meas": meas, "speeds": speeds, "base": base}


def test_constant_speed_stream_falls_back_every_day(wells, base) -> None:
    prior = arm_prior("A-def")
    for k, r in wells.items():
        out = run_phase_d(r.measurements, prior, option="D2A")
        assert _same(out, base[k])
        diag = out["phase_d"]["days"]
        assert len(diag) == len(r.measurements)
        assert not any(row[1] for row in diag)
        assert {row[2] for row in diag if row[0] > d2a.COMMISSION_LAST_DAY} == {"IC-1"}


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        ({"IC2_GRAD_MAX": -1.0}, "IC-2"),
        ({"IC3_COND_MAX": 0.0}, "IC-3"),
        ({"IC4_SD_MAX": 0.0}, "IC-4"),
        ({"IC5_WIDEN": -10.0}, "IC-5"),
    ],
)
def test_each_fallback_reason_is_exactly_base(d4, monkeypatch, patch, reason) -> None:
    for name, value in patch.items():
        monkeypatch.setattr(d2a, name, value)
    out = run_phase_d(d4["meas"], arm_prior("A-def"), option="D2A", speeds=d4["speeds"])
    diag = [row for row in out["phase_d"]["days"] if row[0] > d2a.COMMISSION_LAST_DAY]
    assert not any(row[1] for row in diag)
    first = d2a.COMMISSION_LAST_DAY + d2a.MIN_OP_READINGS
    if reason in ("IC-2", "IC-3"):  # commissioning checks: every operational day
        assert {row[2] for row in diag} == {reason}
    else:  # daily checks start once the early-window rule is met
        assert {row[2] for row in diag if row[0] < first} == {"window"}
        assert {row[2] for row in diag if row[0] >= first} == {reason}
    assert _same(out, d4["base"])


def test_identified_days_change_only_those_days(d4) -> None:
    """With consistent D4 commissioning the estimator identifies days; on every other day
    the level and SD equal BASE exactly, and the advisor is unchanged."""
    out = run_phase_d(d4["meas"], arm_prior("A-def"), option="D2A", speeds=d4["speeds"])
    ident = {row[0] for row in out["phase_d"]["days"] if row[1]}
    assert ident, "expected identified days with consistent D4 commissioning"
    for got, ref in zip(out["days"], d4["base"]["days"], strict=True):
        if got["day"] not in ident:
            assert got["phde_wear"] == ref["phde_wear"]
            assert got["phde_wear_sd"] == ref["phde_wear_sd"]
    assert out["assessments"] == d4["base"]["assessments"]


def test_speeds_length_is_checked(wells) -> None:
    r = wells[(101, "P2")]
    with pytest.raises(ValueError, match="speeds"):
        run_phase_d(r.measurements, arm_prior("A-def"), option="D2A", speeds=[N_REF_RPM])
