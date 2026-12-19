"""D2 deterministic E1 tests (PD-G0a v3.1 §6 table) and D2 identities.

The registered Monte Carlo E1 tests (contrast variance iid/AR(1), Theil-Sen vs surrogate,
pre-test coverage) run at Freeze 1 through ``scripts/phased/e1_d2_montecarlo.py``; their
results are part of the Freeze 1 record, not of this suite.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from pumpguard.phasec.candidates import CANDIDATES
from pumpguard.phasec.harness import arm_prior, canonical_bytes, run_engines
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well
from pumpguard.phased.d2 import (
    ar1_corr,
    contrast_variance,
    fit_offset,
    ols_intercept_weights,
    ols_level_weights,
    pretest_mixture,
)
from pumpguard.phased.harness import run_phase_d
from pumpguard.twin.phde import robust_trend

FIXTURE_ENTROPY = list(range(132, 164))


def test_ols_weight_identities_on_random_day_sets() -> None:
    """a, b against the closed forms, 1,000 random day sets, rel 1e-12."""
    rng = np.random.default_rng(FIXTURE_ENTROPY)
    for _ in range(1000):
        n = int(rng.integers(4, 90))
        t = np.sort(rng.choice(np.arange(2, 600), size=n, replace=False)).astype(float)
        t_ref = float(t.max() + rng.integers(0, 5))
        tb, sxx = t.mean(), float(np.sum((t - t.mean()) ** 2))
        a_ref = 1.0 / n - tb * (t - tb) / sxx
        b_ref = 1.0 / n + (t_ref - tb) * (t - tb) / sxx
        assert np.allclose(ols_intercept_weights(t), a_ref, rtol=1e-12, atol=1e-15)
        assert np.allclose(ols_level_weights(t, t_ref), b_ref, rtol=1e-12, atol=1e-15)
        assert math.isclose(float(ols_intercept_weights(t).sum()), 1.0, rel_tol=1e-12)
        assert math.isclose(float(ols_level_weights(t, t_ref).sum()), 1.0, rel_tol=1e-12)


@pytest.mark.parametrize("bias", [-0.05, 0.05])
def test_constant_shared_bias_cancels(bias: float) -> None:
    """L - O changes by < 1e-12 when every reading shifts by a constant (surrogate and
    Theil-Sen); the predicted V1 is unchanged up to rounding of the scale."""
    rng = np.random.default_rng(FIXTURE_ENTROPY)
    tc = np.arange(2, 30, dtype=float)
    tw = np.arange(31, 121, dtype=float)
    y = lambda t: 0.02 + 2e-4 * t + 0.005 * rng.standard_normal(t.size)  # noqa: E731
    yc, yw = y(tc), y(tw)
    f0, f1 = fit_offset(tc, yc), fit_offset(tc, yc + bias)
    assert f0 is not None
    assert f1 is not None
    b = ols_level_weights(tw, 120.0)
    sur0 = float(b @ yw) - f0.offset
    sur1 = float(b @ (yw + bias)) - f1.offset
    assert abs(sur1 - sur0) < 1e-12
    ts0 = robust_trend(tw, yw, 120.0).level - f0.offset
    ts1 = robust_trend(tw, yw + bias, 120.0).level - f1.offset
    assert abs(ts1 - ts0) < 1e-12


def test_mixture_known_answers() -> None:
    """pi -> 0 gives V0 and pi -> 1 gives V1 exactly (rel 1e-12)."""
    v0, v1 = 3.1e-5, 7.7e-6
    pi, var, applied = pretest_mixture(0.0, 1.0, v0, v1)  # |z| = 0: pi = 2 Phi(-3)
    assert not applied
    assert math.isclose(pi, 2 * 0.0013498980316301035, rel_tol=1e-9)
    pi, var, applied = pretest_mixture(1e9, 1.0, v0, v1)  # |z| huge: pi = 1, (1 - pi) = 0
    assert applied
    assert pi == 1.0
    assert math.isclose(var, v1, rel_tol=1e-12)
    pi, var, _ = pretest_mixture(1e-300, 1.0, v0, v1, z_gate=40.0)  # pi underflows to 0
    assert pi == 0.0
    assert math.isclose(var, v0, rel_tol=1e-12)


def test_contrast_variance_closed_form_without_correlation() -> None:
    """rho = 0: V1 = iota^2 s_W^2 |b|^2 + s_C^2 |a|^2 - 2 iota s_W s_C sum_{shared} a_i b_i."""
    tc = np.arange(2, 30, dtype=float)
    y = 0.03 + 1e-4 * tc + 0.004 * np.cos(tc)
    fit = fit_offset(tc, y)
    assert fit is not None
    fit = type(fit)(fit.offset, fit.se, fit.s_c, 0.0, fit.a, fit.t)
    for tw in (np.arange(31, 121, dtype=float), np.arange(3, 61, dtype=float)):
        b = ols_level_weights(tw, float(tw[-1]))
        shared = np.isin(tc, tw)
        bs = np.array(
            [b[np.flatnonzero(tw == t)[0]] if s else 0.0 for t, s in zip(tc, shared, strict=True)]
        )
        io, sw = 1.2, 0.006
        ref = (
            io**2 * sw**2 * float(b @ b)
            + fit.s_c**2 * float(fit.a @ fit.a)
            - 2 * io * sw * fit.s_c * float(fit.a @ bs)
        )
        assert math.isclose(
            contrast_variance(fit, tw, sw, float(tw[-1]), io), max(ref, 0.0), rel_tol=1e-12
        )


def test_ar1_correlation_pattern() -> None:
    t = np.array([2.0, 3.0, 5.0])
    assert np.allclose(ar1_corr(t, t, 0.5), [[1, 0.5, 0.125], [0.5, 1, 0.25], [0.125, 0.25, 1]])
    assert np.array_equal(ar1_corr(t, t, 0.0), np.eye(3))


# ---------------------------------------------------------------- identities


@pytest.fixture(scope="module")
def wells() -> dict:
    cfg = GenerationConfig(t_mon=548)
    return {
        (s, c): generate_well(development_streams(s), c, cfg)
        for s, c in ((1, "P2"), (4, "P2"), (3, "R0"))
    }


def test_d2_point_estimate_is_cand2(wells) -> None:
    """D2's wear equals CAND-2's wherever CAND-2 corrects; elsewhere both keep the engine's."""
    prior = arm_prior("A-def")
    for r in wells.values():
        c2 = run_engines(r.measurements, prior, candidate=CANDIDATES["CAND-2"])
        d2 = run_phase_d(r.measurements, prior, option="D2")
        a = [d["phde_wear"] for d in c2["days"]]
        b = [d["phde_wear"] for d in d2["days"]]
        assert a == b


def test_d2_leaves_the_advisor_unchanged(wells) -> None:
    prior = arm_prior("A-def")
    for r in wells.values():
        base = run_phase_d(r.measurements, prior, particles=True)
        d2 = run_phase_d(r.measurements, prior, option="D2", particles=True)
        assert canonical_bytes(base["assessments"]) == canonical_bytes(d2["assessments"])
        assert base["particles"] == d2["particles"]
        assert [d["flag_phde"] for d in base["days"]] == [d["flag_phde"] for d in d2["days"]]
