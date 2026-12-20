"""D1 redesign candidates (development; owner decision 2026-12-19): E1 and identity tests."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.stats import norm

from pumpguard.phasec.harness import arm_prior
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well
from pumpguard.phased import d1 as d1mod
from pumpguard.phased.d1 import (
    FROZEN_VARIANT,
    D1Variant,
    fit_forms,
    fit_mixture,
    log_damage,
    validation_scores,
)
from pumpguard.phased.harness import run_phase_d

FLOOR = 0.01
ELL = (math.log(FLOOR), 0.0)
C1 = D1Variant("C1", "validation", False)
C2 = D1Variant("C2", "aicc", True)
C3 = D1Variant("C3", "validation", True)


def _series(n: int = 30, noise: float = 0.05, seed: int = 0):
    rng = np.random.default_rng([*range(164, 196), seed])  # development fixture entropy
    tau = np.arange(n, dtype=np.float64) * 3.0
    y = -3.0 + 0.02 * tau + noise * rng.standard_normal(n)
    w = np.full(n, 1.0 / noise**2)
    return tau, y, w


def test_validation_scores_match_an_independent_computation() -> None:
    tau, y, w = _series()
    sc = validation_scores(tau, y, w, ELL)
    assert sc is not None
    n_fit = math.ceil(2 * tau.size / 3)
    fits = {f.form: f for f in fit_forms(tau[:n_fit], y[:n_fit], w[:n_fit], ELL) if f.ok}
    for form in ("F-exp", "F-quad"):
        if form not in sc:
            continue
        f = fits[form]
        tv = tau[n_fit:]
        x = np.column_stack([np.ones_like(tv), tv] + ([tv**2] if form == "F-quad" else []))
        s2 = f.rss / (n_fit - f.p)
        var = s2 / w[n_fit:] + np.array([r @ f.cov @ r for r in x])
        ref = norm.logpdf(y[n_fit:], loc=x @ f.theta, scale=np.sqrt(var)).sum()
        assert sc[form] == pytest.approx(ref, rel=1e-10)


def test_short_series_fall_back_to_aicc() -> None:
    tau, y, w = _series(n=9)  # 6 fit + 3 scored would pass; 9 -> n_fit 6 < 7
    assert validation_scores(tau, y, w, ELL) is None
    obs = [
        (int(t) + 10, float(math.exp(v)), 0.05 * math.exp(v)) for t, v in zip(tau, y, strict=True)
    ]
    mix, reason = fit_mixture(obs, 10, 10 + int(tau[-1]), FLOOR, 1.0, 300, C1)
    assert reason == "eligible"
    assert mix is not None
    assert mix.weight_source == "aicc_fallback"
    frozen, _ = fit_mixture(obs, 10, 10 + int(tau[-1]), FLOOR, 1.0, 300, FROZEN_VARIANT)
    assert frozen is not None
    assert mix.weights == frozen.weights
    assert mix.counts == frozen.counts


def test_validation_weights_favour_the_form_that_forecasts() -> None:
    """Truth exponential (linear log damage): the held-out score must not prefer a form
    that bends away, and the weights are a softmax of the scores."""
    tau, y, w = _series(n=45, noise=0.02, seed=3)
    obs = [
        (int(t) + 5, float(math.exp(v)), 0.02 * math.exp(v)) for t, v in zip(tau, y, strict=True)
    ]
    mix, _ = fit_mixture(obs, 5, 5 + int(tau[-1]), FLOOR, 1.0, 300, C1)
    assert mix is not None
    assert mix.weight_source == "validation"
    sc = validation_scores(tau, y, w, ELL)
    assert sc is not None
    forms = list(mix.weights)
    v = np.array([sc[f] for f in forms])
    ref = np.exp(v - v.max()) / np.exp(v - v.max()).sum()
    assert np.allclose([mix.weights[f] for f in forms], ref, rtol=0, atol=1e-12)
    assert sum(mix.counts.values()) == 300


@pytest.fixture(scope="module")
def b2_well():
    return generate_well(development_streams(2), "B2", GenerationConfig(t_mon=548))


def test_frozen_variant_is_the_frozen_d1(b2_well) -> None:
    prior = arm_prior("A-def")
    a = run_phase_d(b2_well.measurements, prior, option="D1", particles=True)
    b = run_phase_d(
        b2_well.measurements, prior, option="D1", particles=True, d1_variant=FROZEN_VARIANT
    )
    assert a["assessments"] == b["assessments"]
    assert a["particles"] == b["particles"]


@pytest.mark.parametrize("variant", [C1, C2, C3])
def test_candidates_keep_daily_outputs_and_ineligible_assessments(b2_well, variant) -> None:
    prior = arm_prior("A-def")
    base = run_phase_d(b2_well.measurements, prior, particles=True)
    c = run_phase_d(b2_well.measurements, prior, option="D1", particles=True, d1_variant=variant)
    assert c["days"] == base["days"]
    elig = {a["day"] for a in c["phase_d"]["assessments"] if "weights" in a}
    assert elig, "test well must have eligible assessments"
    for x, y in zip(c["assessments"], base["assessments"], strict=True):
        if x["day"] not in elig:
            assert x == y


def test_base_for_exp_with_all_weight_on_f_exp_is_base(b2_well, monkeypatch) -> None:
    """C2 identity: if every particle is allocated to F-exp, the forecast is BASE's."""
    prior = arm_prior("A-def")
    real = d1mod.allocate_particles

    def all_exp(weights, n):  # first surviving form is F-exp in the fixed order
        out = np.zeros(len(weights), dtype=np.int64)
        out[0] = n
        return out

    monkeypatch.setattr(d1mod, "allocate_particles", all_exp)
    c = run_phase_d(b2_well.measurements, prior, option="D1", particles=True, d1_variant=C2)
    monkeypatch.setattr(d1mod, "allocate_particles", real)
    base = run_phase_d(b2_well.measurements, prior, particles=True)
    assert c["particles"] == base["particles"]
    for x, y in zip(c["assessments"], base["assessments"], strict=True):
        assert x == y


@pytest.mark.parametrize("variant", [C1, C3])
def test_candidates_are_causal(b2_well, variant) -> None:
    prior = arm_prior("A-def")
    full = run_phase_d(b2_well.measurements, prior, option="D1", particles=True,
                       d1_variant=variant)  # fmt: skip
    cut = 300
    part = run_phase_d(b2_well.measurements[:cut], prior, option="D1", particles=True,
                       d1_variant=variant)  # fmt: skip
    a = [x for x in full["assessments"] if x["day"] <= cut]
    assert a == part["assessments"]


def test_log_damage_is_used_unchanged() -> None:
    assert log_damage("F-exp", np.array([1.0, 2.0]), np.array([3.0]))[0] == pytest.approx(7.0)
