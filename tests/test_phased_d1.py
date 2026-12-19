"""D1 E1 and identity tests (PD-G0a v3.1 §4.6 and §6 "D1 E1 tolerances")."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from pumpguard.phasec.harness import NOMINAL_SITE, arm_prior, canonical_bytes
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well
from pumpguard.phased import d1 as d1mod
from pumpguard.phased.d1 import (
    D1Mixture,
    FormFit,
    aicc,
    akaike_weights,
    allocate_particles,
    bearing_days,
    draw_bearing_days,
    fit_forms,
    fit_mixture,
    log_damage,
    pow_jacobian,
)
from pumpguard.phased.harness import run_phase_d
from pumpguard.twin.advisor import AdvisorConfig
from pumpguard.twin.phde import PhdeConfig, PhdeEngine
from pumpguard.twin.plant import production_table, vibration_calibration

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "phased" / "verify_d1_forecast.py"
FAIL = math.log(1.0)
FLOOR = 0.01
ELL_BOUNDS = (math.log(FLOOR), 0.0)
#: Development B2 wells (seed IDs 0-999, design range) with eligible D1 assessments.
D1_WELLS = (2, 8)


@pytest.fixture(scope="module")
def wells() -> dict[int, object]:
    cfg = GenerationConfig(t_mon=548)
    return {s: generate_well(development_streams(s), "B2", cfg) for s in D1_WELLS}


@pytest.fixture(scope="module")
def runs(wells) -> dict[int, dict]:
    prior = arm_prior("A-def")
    out = {}
    for s, r in wells.items():
        out[s] = {
            "base": run_phase_d(r.measurements, prior, particles=True),
            "d1": run_phase_d(
                r.measurements, prior, option="D1", particles=True, export_draws=True
            ),
        }
    return out


# ---------------------------------------------------------------- recovery (rel 1e-6)


def _series(form: str, theta: np.ndarray, tau1: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    tau = np.arange(0.0, 60.0, 3.0) + tau1
    y = log_damage(form, theta, tau, tau1)
    return tau, y


@pytest.mark.parametrize(
    ("form", "theta"),
    [
        ("F-exp", np.array([math.log(0.05), 0.03])),
        ("F-quad", np.array([math.log(0.05), 0.02, 2e-4])),
        ("F-pow", np.array([math.log(0.05), math.log(0.02), 1.6])),
        ("F-pow", np.array([math.log(0.08), math.log(0.05), 2.4])),
    ],
)
def test_noiseless_series_recover_parameters(form: str, theta: np.ndarray) -> None:
    tau, y = _series(form, theta)
    w = np.full(tau.size, 400.0)
    fits = {f.form: f for f in fit_forms(tau, y, w, ELL_BOUNDS)}
    f = fits[form]
    assert f.ok, f.reason
    assert np.allclose(f.theta, theta, rtol=1e-6, atol=0.0), (f.theta, theta)
    assert f.rss_floored  # zero RSS is floored, never log(0)
    assert math.isfinite(f.aicc)


def test_pow_jacobian_matches_finite_differences() -> None:
    th = np.array([math.log(0.06), math.log(0.03), 1.8])
    tau = np.linspace(0.0, 40.0, 9)
    jac = pow_jacobian(th, tau, 0.0)
    for j in range(3):
        h = 1e-6
        tp, tm = th.copy(), th.copy()
        tp[j] += h
        tm[j] -= h
        num = (log_damage("F-pow", tp, tau, 0.0) - log_damage("F-pow", tm, tau, 0.0)) / (2 * h)
        assert np.allclose(jac[:, j], num, rtol=1e-6, atol=1e-8)


def test_aicc_and_weights_match_an_independent_reference() -> None:
    rng = np.random.default_rng(list(range(132, 164)))
    for _ in range(200):
        n = int(rng.integers(7, 60))
        rss = [float(rng.uniform(0.01, 5.0)) for _ in range(3)]
        ps = [2, 3, 3]
        ref = []
        for r, p in zip(rss, ps, strict=True):
            k = p + 1  # independent reference: AICc with the residual variance counted
            ref.append(n * math.log(r / n) + 2 * k + (2 * k * k + 2 * k) / (n - k - 1))
        got = [aicc(r, n, p) for r, p in zip(rss, ps, strict=True)]
        assert all(
            math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) for a, b in zip(got, ref, strict=True)
        )
        m = min(ref)
        e = [math.exp(-(v - m) / 2) for v in ref]
        refw = [x / sum(e) for x in e]
        assert np.allclose(akaike_weights(got), refw, rtol=0, atol=1e-12)


def test_largest_remainder_allocation() -> None:
    assert list(allocate_particles([1.0, 0.0, 0.0], 300)) == [300, 0, 0]
    assert list(allocate_particles([1 / 3, 1 / 3, 1 / 3], 300)) == [100, 100, 100]
    assert list(allocate_particles([0.5, 0.25, 0.25], 301)) == [151, 75, 75]  # tie -> earlier
    assert sum(allocate_particles([0.123, 0.456, 0.421], 300)) == 300


def test_negative_curvature_drops_quad_and_short_series_are_ineligible() -> None:
    tau = np.arange(0.0, 30.0, 3.0)
    y = math.log(0.05) + 0.04 * tau - 5e-4 * tau**2
    fits = {f.form: f for f in fit_forms(tau, y, np.ones_like(tau), ELL_BOUNDS)}
    assert not fits["F-quad"].ok
    assert fits["F-quad"].reason == "negative_curvature"
    obs = [(int(t) + 10, math.exp(v), 0.01) for t, v in zip(tau[:6], y[:6], strict=True)]
    mix, why = fit_mixture(obs, 10, 40, FLOOR / 1, 1.0, 300)
    assert mix is None
    assert why == "few_observations"


# ---------------------------------------------------------------- invalid power-law draws


def _pow_mixture(theta: np.ndarray, cov: np.ndarray, tau_d: float) -> D1Mixture:
    fit = FormFit("F-pow", 3, True, theta=theta, cov=cov, chol=np.linalg.cholesky(cov))
    fit.lower = np.array([ELL_BOUNDS[0], -20.0, 1.05])
    fit.upper = np.array([ELL_BOUNDS[1], 5.0, 4.0])
    return D1Mixture(10, 0, tau_d, 0.0, 9, [fit], {"F-pow": 1.0}, {"F-pow": 300}, FAIL)


def test_invalid_power_law_draws_are_deterministic_and_finite() -> None:
    """Draws past the singularity at tau_d: redrawn up to 20 times, clipped, and if still
    invalid the bearing day is 0. Same stream -> same output; every day finite."""
    theta = np.array([math.log(0.5), math.log(4.0), 3.5])  # singular well before tau_d
    mix = _pow_mixture(theta, np.diag([0.01, 0.01, 0.01]), tau_d=50.0)
    a, da = draw_bearing_days(mix, np.random.default_rng([0, 10, 29]), 365)
    b, db = draw_bearing_days(mix, np.random.default_rng([0, 10, 29]), 365)
    assert np.array_equal(a, b)
    assert da.theta == db.theta
    assert a.size == 300
    assert np.all((a >= 0) & (a <= 366))
    assert sum(da.invalid_after_clip) > 0
    assert all(d == 0 for d, bad in zip(da.bearing_day, da.invalid_after_clip, strict=True) if bad)
    assert all(r <= d1mod.N_REDRAW for r in da.redraws)
    assert all(np.all(np.isfinite(t)) for t in da.theta)


def test_out_of_bounds_draws_are_clipped() -> None:
    theta = np.array([-0.001, math.log(1e-4), 1.06])  # near the upper l and lower m bounds
    mix = _pow_mixture(theta, np.diag([1.0, 1.0, 1.0]), tau_d=5.0)
    days, dr = draw_bearing_days(mix, np.random.default_rng([0, 10, 29]), 365)
    lo, hi = mix.fits[0].lower, mix.fits[0].upper
    assert sum(dr.clipped) > 0
    assert all(np.all((np.array(t) >= lo) & (np.array(t) <= hi)) for t in dr.theta)
    assert np.all((days >= 0) & (days <= 366))


def test_bearing_day_rule() -> None:
    th = np.array([math.log(0.1), 0.01])  # crosses 1.0 at tau = ln(10)/0.01 = 230.26
    assert bearing_days("F-exp", th[None, :], 200.0, 0.0, 365, FAIL)[0] == 31
    assert bearing_days("F-exp", th[None, :], 0.0, 0.0, 30, FAIL)[0] == 31  # none: H + 1


# ---------------------------------------------------------------- identities on dev wells


def test_d1_daily_outputs_equal_base(runs) -> None:
    for r in runs.values():
        assert canonical_bytes(r["d1"]["days"]) == canonical_bytes(r["base"]["days"])


def test_ineligible_assessments_are_byte_identical_to_base(runs) -> None:
    n_inel = n_el = 0
    for r in runs.values():
        reasons = {a["day"]: a["reason"] for a in r["d1"]["phase_d"]["assessments"]}
        parts_b = {p[0]: p for p in r["base"]["particles"]}
        parts_d = {p[0]: p for p in r["d1"]["particles"]}
        for ab, ad in zip(r["base"]["assessments"], r["d1"]["assessments"], strict=True):
            if reasons.get(ad["day"]) == "eligible":
                n_el += 1
                continue
            n_inel += 1
            assert canonical_bytes(ab) == canonical_bytes(ad)
            if ab["day"] in parts_b:
                assert parts_b[ab["day"]] == parts_d[ab["day"]]
    assert n_inel > 0
    assert n_el > 0


def test_hydraulic_draws_and_trip_days_are_base(runs, wells) -> None:
    """Stream 17 is consumed as in BASE: recomputing w0, r and the trip day from a fresh
    default_rng([0, day, 17]) gives the D1 trip days exactly."""
    table = production_table(NOMINAL_SITE)
    cfg = AdvisorConfig()
    for s, r in runs.items():
        for a in r["d1"]["phase_d"]["assessments"]:
            if "export" not in a:
                continue
            day = a["day"]
            # the belief the advisor saw is the engine's: rerun to get it
            rng = np.random.default_rng([cfg.seed, day, 17])
            bel = _belief_on(wells[s], day)
            w0 = np.maximum(rng.normal(bel.wear, bel.wear_sd, cfg.n_particles), 0.0)
            rr = np.maximum(
                rng.normal(bel.wear_rate_per_day, bel.wear_rate_sd, cfg.n_particles), 0.0
            )
            d = np.arange(cfg.horizon_days + 1, dtype=np.float64)
            trip = table.flow_at(w0[:, None] + rr[:, None] * d[None, :]) < table.underload_bpd
            td = np.where(trip.any(axis=1), trip.argmax(axis=1), cfg.horizon_days + 1)
            assert [int(v) for v in td] == a["export"]["trip_day"]


def _belief_on(well, day: int):
    site = NOMINAL_SITE
    table = production_table(site)
    ph = PhdeEngine(site, arm_prior("A-def"), vibration_calibration(site.speed_rpm, site.n_vanes),
                    trip_wear=table.trip_wear, config=PhdeConfig())  # fmt: skip
    a = None
    for m in well.measurements[:day]:
        a = ph.step(m)
    assert a is not None
    return a.belief


def test_independent_forecast_verifier(runs, tmp_path) -> None:
    recs = []
    for r in runs.values():
        rows = {a["day"]: a for a in r["d1"]["assessments"]}
        for a in r["d1"]["phase_d"]["assessments"]:
            if "export" not in a:
                continue
            ex = a["export"]
            row = rows[a["day"]]
            recs.append({**ex, "day": a["day"], "horizon": 365, "rul_low": row["rul_low"],
                         "rul_high": row["rul_high"], "p_horizon": row["p_horizon"]})  # fmt: skip
    assert recs
    path = tmp_path / "export.json"
    path.write_text(json.dumps(recs), encoding="utf-8")
    res = subprocess.run([sys.executable, "-I", str(VERIFIER), str(path)], capture_output=True,
                         text=True, check=False)  # fmt: skip
    out = json.loads(res.stdout)
    assert out["n"] == len(recs)
    assert out["all_pass"], [x for x in out["results"] if not x["pass"]][:3]


def test_independent_verifier_on_an_f_exp_only_mixture(tmp_path) -> None:
    """omega_exp = 1: every particle from F-exp."""
    obs = [(10 + 3 * k, 0.05 * math.exp(0.03 * 3 * k) * (1 + 0.02 * (-1) ** k), 0.004)
           for k in range(12)]  # fmt: skip
    mix, why = fit_mixture(obs, 10, 46, FLOOR, 1.0, 300)
    assert mix is not None
    assert why == "eligible"
    exp = [f for f in mix.fits if f.form == "F-exp"][0]
    only = replace(mix, fits=[exp], weights={"F-exp": 1.0}, counts={"F-exp": 300})
    days, dr = draw_bearing_days(only, np.random.default_rng([0, 46, 29]), 365)
    trip = [366] * 300
    fail = np.minimum(days, 366)
    lo, hi = np.percentile(fail, [10.0, 90.0])
    rec = {"tau_d": only.tau_d, "tau1": only.tau1, "log_fail": only.log_fail, "horizon": 365,
           "draw_form": dr.form, "draw_theta": dr.theta, "draw_invalid": dr.invalid_after_clip,
           "bearing_day": dr.bearing_day, "trip_day": trip,
           "rul_low": float(lo) if lo <= 365 else None,
           "rul_high": float(hi) if hi <= 365 else None,
           "p_horizon": float(np.mean(fail <= 365))}  # fmt: skip
    path = tmp_path / "exp.json"
    path.write_text(json.dumps([rec]), encoding="utf-8")
    res = subprocess.run([sys.executable, "-I", str(VERIFIER), str(path)], capture_output=True,
                         text=True, check=False)  # fmt: skip
    assert json.loads(res.stdout)["all_pass"]


def test_verifier_has_no_package_import() -> None:
    src = VERIFIER.read_text("utf-8")
    assert "pumpguard" not in src.split('"""', 2)[2]


@pytest.mark.parametrize("seed", D1_WELLS)
def test_d1_forecasts_are_causal(wells, seed) -> None:
    """Causal prefix (exact): outputs for days <= t are identical when only measurements up
    to t exist, and when later measurements change."""
    meas = wells[seed].measurements
    prior = arm_prior("A-def")
    full = run_phase_d(meas, prior, option="D1")
    for t in (60, len(meas) // 2, len(meas) - 15):
        part = run_phase_d(meas[:t], prior, option="D1")
        assert canonical_bytes(part["days"]) == canonical_bytes(full["days"][:t])
        early = [a for a in full["assessments"] if a["day"] <= t]
        assert canonical_bytes(part["assessments"]) == canonical_bytes(early)
    cut = len(meas) // 2
    late = [replace(m, vibration=None if m.vibration is None else m.vibration * 2.0)
            if m.day > cut else m for m in meas]  # fmt: skip
    alt = run_phase_d(late, prior, option="D1")
    early = [a for a in full["assessments"] if a["day"] <= cut]
    assert canonical_bytes([a for a in alt["assessments"] if a["day"] <= cut]) == canonical_bytes(
        early
    )
