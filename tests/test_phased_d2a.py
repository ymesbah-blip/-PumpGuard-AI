"""Phase D D2-a curve-space estimator (development only; v2.1 specification)."""

from __future__ import annotations

import numpy as np
import pytest

from pumpguard.phasec.identifiability import _map, analysis_points
from pumpguard.phasec.model import N_REF_RPM
from pumpguard.phased import d2a

DAY = 86400.0 / 0.158987294928
MODEL = d2a.CurveModel.phase_c()
D4 = [0.90] * 9 + [1.00] * 10 + [1.10] * 9


def _readings(
    theta: dict, nrel: list[float], w: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    m = _map()
    th = dict(theta)
    th["w"] = w
    rows = []
    for r in nrel:
        n = r * N_REF_RPM
        y = m.readings(m.solve(th, n), th, n)
        rows.append((n, float(y[0]) / DAY, float(y[1]), float(y[2])))
    n, q, p_in, p_dis = (np.array(c) for c in zip(*rows, strict=True))
    return n, q, d2a.measured_head(p_in, p_dis, MODEL)


@pytest.mark.parametrize("idx", [0, 2, 3, 9, 17])
def test_reconciles_with_phase_c_map_at_zero_leakage(idx: int) -> None:
    """alpha = (1+a_H)(1+g_rho), beta = (1+a_Q)(1+b_flow): noise-free free fit is exact."""
    t = dict(analysis_points()[idx]["theta"])
    t["kappa"] = 0.0
    fit = d2a.fit_commissioning(*_readings(t, D4, 0.0), MODEL, prior_sd=None)
    truth = [
        np.log((1 + t["a_h"]) * (1 + t["g_rho"])),
        np.log((1 + t["a_q"]) * (1 + t["b_flow"])),
        t["b_dis"] - t["b_in"],
    ]
    np.testing.assert_allclose(fit.theta, truth, atol=1e-9)
    est = d2a.estimate_wear(fit, *_readings(t, [1.0] * 30, t["w"]), MODEL)
    assert abs(est.w - t["w"]) < 1e-9


def test_model_head_equals_map_head() -> None:
    t = dict(analysis_points()[5]["theta"])
    t["kappa"] = 0.0
    n, q, h = _readings(t, [0.9, 1.0, 1.1], t["w"])
    theta = np.array(
        [
            np.log((1 + t["a_h"]) * (1 + t["g_rho"])),
            np.log((1 + t["a_q"]) * (1 + t["b_flow"])),
            t["b_dis"] - t["b_in"],
        ]
    )
    np.testing.assert_allclose(MODEL.head(theta, q, n, t["w"]), h, rtol=1e-12)


def test_analytic_jacobian_matches_differences() -> None:
    theta = np.array([0.03, -0.05, 0.4])
    q = np.array([0.0020, 0.0023])
    n = np.array([3150.0, 3850.0])
    j = MODEL.jac_theta(theta, q, n, 0.07)
    for i in range(3):
        e = np.zeros(3)
        e[i] = 1e-7
        num = (MODEL.head(theta + e, q, n, 0.07) - MODEL.head(theta - e, q, n, 0.07)) / 2e-7
        np.testing.assert_allclose(j[:, i], num, rtol=1e-6)


@pytest.mark.parametrize(
    ("nrel", "ok"),
    [
        (D4, True),
        ([1.0] * 28, False),
        ([0.95] * 9 + [1.0] * 10 + [1.05] * 9, False),
        ([0.90] * 6 + [1.0] * 13 + [1.10] * 9, False),
        ([0.91] * 7 + [1.0] * 7 + [1.09] * 7, True),
    ],
)
def test_ic1_excitation(nrel: list[float], ok: bool) -> None:
    assert d2a.ic1_excitation(np.array(nrel) * N_REF_RPM) is ok


def test_ic3_correlation_scaling_is_unit_invariant() -> None:
    f = np.array([[4.0, 1.9, 0.1], [1.9, 1.0, 0.0], [0.1, 0.0, 9.0]])
    d = np.diag([1e3, 1e-2, 5.0])
    assert d2a.correlation_cond(f) == pytest.approx(d2a.correlation_cond(d @ f @ d), rel=1e-9)
    assert d2a.correlation_cond(np.eye(3)) == pytest.approx(1.0)


def test_single_speed_commissioning_falls_back() -> None:
    t = analysis_points()[4]["theta"]
    fit = d2a.fit_commissioning(*_readings(t, [1.0] * 28, 0.0), MODEL)
    assert not fit.identified
    assert "IC-1" in fit.reasons


def test_ic5_outside_support_and_ic4_precision() -> None:
    t = analysis_points()[4]["theta"]
    fit = d2a.fit_commissioning(*_readings(t, D4, 0.0), MODEL)
    assert fit.identified
    inside = d2a.estimate_wear(fit, *_readings(t, [1.0] * 5, t["w"]), MODEL)
    assert inside.identified
    outside = d2a.estimate_wear(fit, *_readings(t, [1.30] * 5, t["w"]), MODEL)
    assert "IC-5" in outside.reasons
    noisy = d2a.CommissioningFit(**{**fit.__dict__, "cov": fit.cov * 1e6})
    est = d2a.estimate_wear(noisy, *_readings(t, [1.0] * 5, t["w"]), MODEL)
    assert "IC-4" in est.reasons
    assert est.sd > d2a.IC4_SD_MAX


def test_propagated_variance_includes_parameter_term() -> None:
    t = analysis_points()[7]["theta"]
    fit = d2a.fit_commissioning(*_readings(t, D4, 0.0), MODEL)
    est = d2a.estimate_wear(fit, *_readings(t, [1.0] * 90, t["w"]), MODEL)
    assert est.sd_theta > 0
    assert est.sd == pytest.approx(np.hypot(est.sd_noise, est.sd_theta))


def test_stage_two_uses_only_given_readings() -> None:
    """Causal: the day-d estimate depends only on the commissioning fit and the window passed."""
    t = analysis_points()[7]["theta"]
    fit = d2a.fit_commissioning(*_readings(t, D4, 0.0), MODEL)
    n, q, h = _readings(t, [1.0] * 10, t["w"])
    a = d2a.estimate_wear(fit, n[:5], q[:5], h[:5], MODEL)
    h2 = h.copy()
    h2[5:] += 100.0
    b = d2a.estimate_wear(fit, n[:5], q[:5], h2[:5], MODEL)
    assert a == b
