"""D2-a corrections required before the development run (owner 2026-12-22 18:37Z, items 1-4).

Item 1: day-zero intercept (C-2) is exact under commissioning wear; the w = 0 assumption is
not. Item 2: exact 9/10/9 interleaved D4 schedule. Item 3: identical reference-speed
preprocessing for both PHDE arms, raw readings for D2-a. Item 4: local-linear current-day
level (C-4) and the early-window rule. Development fixtures only.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import pytest

from pumpguard.phasec.identifiability import _map, analysis_points
from pumpguard.phasec.model import N_REF_RPM
from pumpguard.phased import d2a
from pumpguard.phased.harness import reference_speed_measurement
from pumpguard.twin.plant import Measurement

DAY = 86400.0 / 0.158987294928
MODEL = d2a.CurveModel.phase_c()
COMM_DAYS = list(range(d2a.COMMISSION_FIRST_DAY, d2a.COMMISSION_LAST_DAY + 1))


def _true_theta(t: dict) -> np.ndarray:
    return np.array(
        [
            np.log((1 + t["a_h"]) * (1 + t["g_rho"])),
            np.log((1 + t["a_q"]) * (1 + t["b_flow"])),
            t["b_dis"] - t["b_in"],
        ]
    )


def _readings(theta: dict, nrel: list[float], w: list[float]):
    m = _map()
    rows = []
    for r, ww in zip(nrel, w, strict=True):
        th = dict(theta)
        th["w"] = ww
        n = r * N_REF_RPM
        y = m.readings(m.solve(th, n), th, n)
        rows.append((n, float(y[0]) / DAY, float(y[1]), float(y[2])))
    n, q, p_in, p_dis = (np.array(c) for c in zip(*rows, strict=True))
    return n, q, d2a.measured_head(p_in, p_dis, MODEL)


# ------------------------------------------------------------------ item 2


def test_d4_schedule_is_exactly_9_10_9_and_interleaved() -> None:
    f = [d2a.d4_speed_factor(d) for d in COMM_DAYS]
    assert len(f) == 28
    assert Counter(f) == {0.90: 9, 1.00: 10, 1.10: 9}
    for i in range(len(f) - 2):  # every three consecutive days hold all three levels
        assert set(f[i : i + 3]) == {0.90, 1.00, 1.10}
    assert d2a.d4_speed_factor(1) == 1.0
    assert all(d2a.d4_speed_factor(d) == 1.0 for d in range(30, 400))
    s = d2a.d4_speeds(40, N_REF_RPM)
    assert len(s) == 40
    assert s[0] == N_REF_RPM
    assert s[29:] == [N_REF_RPM] * 11
    assert [x / N_REF_RPM for x in s[1:29]] == pytest.approx(f, abs=0)
    assert d2a.ic1_excitation(np.array(s[1:29]))


# ------------------------------------------------------------------ item 1


@pytest.mark.parametrize("idx", [3, 9, 17])
@pytest.mark.parametrize("rate", [1e-4, 5e-4])
def test_day_zero_intercept_is_exact_under_commissioning_wear(idx: int, rate: float) -> None:
    """Noise-free, zero leakage, free nuisances: C-2 recovers the day-0 theta and the rate
    exactly; the w = 0 assumption does not."""
    t = dict(analysis_points()[idx]["theta"])
    t["kappa"] = 0.0
    nrel = [d2a.d4_speed_factor(d) for d in COMM_DAYS]
    n, q, h = _readings(t, nrel, [rate * d for d in COMM_DAYS])
    c2 = d2a.fit_commissioning(n, q, h, MODEL, prior_sd=None, t=np.array(COMM_DAYS, float))
    np.testing.assert_allclose(c2.theta, _true_theta(t), atol=1e-8)
    assert c2.r == pytest.approx(rate, abs=1e-10)
    assert c2.identified
    old = d2a.fit_commissioning(n, q, h, MODEL, prior_sd=None)
    assert np.max(np.abs(old.theta - _true_theta(t))) > 1e-4
    w_now = 0.1
    n2, q2, h2 = _readings(t, [1.0] * 30, [w_now] * 30)
    assert d2a.estimate_wear(c2, n2, q2, h2, MODEL).w == pytest.approx(w_now, abs=1e-8)
    assert abs(d2a.estimate_wear(old, n2, q2, h2, MODEL).w - w_now) > 1e-3


def test_c2_ic3_uses_marginal_theta_information() -> None:
    t = analysis_points()[4]["theta"]
    nrel = [d2a.d4_speed_factor(d) for d in COMM_DAYS]
    n, q, h = _readings(t, nrel, [3e-4 * d for d in COMM_DAYS])
    fit = d2a.fit_commissioning(n, q, h, MODEL, t=np.array(COMM_DAYS, float))
    assert fit.info.shape == (3, 3)
    np.testing.assert_allclose(fit.info @ fit.cov, np.eye(3), atol=1e-8)
    assert fit.cond == pytest.approx(d2a.correlation_cond(np.linalg.inv(fit.cov)))


def test_c2_needs_time_spread_not_just_speed_steps() -> None:
    """Blocked (non-interleaved) speeds confound the wear rate with the speed levels;
    the interleaved schedule keeps the commissioning block well conditioned."""
    t = analysis_points()[4]["theta"]
    days = np.array(COMM_DAYS, float)
    inter = [d2a.d4_speed_factor(d) for d in COMM_DAYS]
    blocked = [0.90] * 9 + [1.00] * 10 + [1.10] * 9
    fi = d2a.fit_commissioning(*_readings(t, inter, [0.0] * 28), MODEL, t=days)
    fb = d2a.fit_commissioning(*_readings(t, blocked, [0.0] * 28), MODEL, t=days)
    sd_i = np.sqrt(np.diag(fi.cov))
    sd_b = np.sqrt(np.diag(fb.cov))
    assert np.all(sd_i < sd_b)


# ------------------------------------------------------------------ item 4


def test_local_linear_level_tracks_current_day_wear() -> None:
    """Noise-free linear wear over the window: the local-linear level equals the current-day
    wear; the window mean lags by rate x (mean age of the readings)."""
    t = dict(analysis_points()[7]["theta"])
    t["kappa"] = 0.0
    nrel = [d2a.d4_speed_factor(d) for d in COMM_DAYS]
    fit = d2a.fit_commissioning(
        *_readings(t, nrel, [0.0] * 28), MODEL, prior_sd=None, t=np.array(COMM_DAYS, float)
    )
    rate, w_now = 5e-4, 0.12
    dt = np.arange(-29, 1, dtype=float)
    n, q, h = _readings(t, [1.0] * 30, list(w_now + rate * dt))
    ll = d2a.estimate_wear(fit, n, q, h, MODEL, dt=dt)
    mean = d2a.estimate_wear(fit, n, q, h, MODEL)
    assert ll.w == pytest.approx(w_now, abs=2e-6)
    assert mean.w == pytest.approx(w_now - rate * 14.5, abs=2e-4)
    assert ll.sd > mean.sd  # the slope costs precision


def test_layer_early_window_rule_and_window_length() -> None:
    """Days 30 .. 30 + MIN_OP_READINGS - 2 fall back with reason "window"; readings older
    than the trailing 30-day window never enter the estimate."""
    t = analysis_points()[4]["theta"]
    layer = d2a.D2aLayer()
    m = _map()

    def reading(day: int, nrel: float, w: float):
        th = dict(t)
        th["w"] = w
        n = nrel * N_REF_RPM
        y = m.readings(m.solve(th, n), th, n)
        return float(y[0]), float(y[1]), float(y[2]), n

    out = {}
    for day in range(1, 80):
        f, pi, pd, n = reading(day, d2a.d4_speed_factor(day), 0.0 if day < 30 else 0.05)
        if day == 45:  # a corrupt reading that must leave the window by day 75
            pd += 50.0
        out[day] = layer.update(day, f, pi, pd, True, n)
    first = d2a.COMMISSION_LAST_DAY + d2a.MIN_OP_READINGS
    assert all(out[d].reason == "commissioning" for d in range(1, 30))
    assert all(out[d].reason == "window" for d in range(30, first))
    assert out[first].identified
    assert abs(out[74].w - 0.05) > 1e-3  # day 45 still inside d-29 .. d
    assert out[75].w == pytest.approx(0.05, abs=2e-3)  # day 45 dropped


# ------------------------------------------------------------------ item 3


def test_reference_speed_preprocessing() -> None:
    m = Measurement(5, True, 1000.0, 60.0, 200.0, 0.3, {"x": 0.3})
    assert reference_speed_measurement(m, 3500.0, 3500.0) is m
    off = Measurement(5, False, 0.0, 60.0, 60.0, None)
    assert reference_speed_measurement(off, 3150.0, 3500.0) is off
    k = 3500.0 / 3150.0
    r = reference_speed_measurement(m, 3150.0, 3500.0)
    assert r.flow_bpd == pytest.approx(1000.0 * k, rel=1e-15)
    assert r.discharge_bar - r.intake_bar == pytest.approx(140.0 * k * k, rel=1e-14)
    assert (r.intake_bar, r.vibration, r.vibration_features, r.day) == (60.0, 0.3, {"x": 0.3}, 5)


def test_affinity_normalised_reading_lies_on_the_reference_curve() -> None:
    """Zero gauge bias, nominal density, no flow bias: a reading at 0.9 N_ref normalised to
    N_ref has the same curve-space head deficit as a reading at N_ref (affinity)."""
    t = dict(analysis_points()[0]["theta"])
    t.update(kappa=0.0, b_in=0.0, b_dis=0.0, b_flow=0.0, g_rho=0.0)
    m = _map()
    th = dict(t)
    th["w"] = 0.07
    n = 0.9 * N_REF_RPM
    y = m.readings(m.solve(th, n), th, n)
    meas = Measurement(3, True, float(y[0]), float(y[1]), float(y[2]), None)
    r = reference_speed_measurement(meas, n, N_REF_RPM)
    theta = _true_theta(t)
    h = d2a.measured_head(np.array([r.intake_bar]), np.array([r.discharge_bar]), MODEL)
    q = np.array([r.flow_bpd / DAY])
    b = MODEL.base(theta, q, np.array([N_REF_RPM]))
    assert 1.0 - h[0] / b[0] == pytest.approx(0.07, abs=1e-9)
