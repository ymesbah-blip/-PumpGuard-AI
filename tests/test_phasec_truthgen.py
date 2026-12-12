"""v0.6 Phase C, PC-G1: truth generator physics, streams and key hygiene.

Development seeds (0-999) and the public development entropy only. No evaluation seed ID is
generated and no evaluation key is used (registration section 5).
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import logging
import math
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest
from scipy import stats

from pumpguard.phasec import model, streams, truthgen
from pumpguard.phasec.harness import arm_prior, run_engines
from pumpguard.phasec.model import N_REF_RPM, AsInstalledCurve, nominal
from pumpguard.phasec.streams import (
    DEV_ENTROPY,
    EvaluationKeyError,
    WellStreams,
    development_streams,
    evaluation_streams,
    load_evaluation_entropy,
)
from pumpguard.phasec.truthgen import (
    CELLS,
    GenerationConfig,
    NoOperatingPoint,
    draw_parameters,
    erosive_path,
    export_document,
    generate_well,
    leakage_w_ref,
    solve_leakage,
    solve_uniform,
    well_on_day,
)
from pumpguard.twin.plant import EspSite, production_table
from pumpguard.units import m3s_to_bpd

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_truthgen.py"
CFG = GenerationConfig()


def _gen(seed: int, cell: str, until: int | None = None) -> truthgen.WellRealisation:
    return generate_well(development_streams(seed), cell, measure_until=until)


def _verifier_module():
    spec = importlib.util.spec_from_file_location("phasec_verifier", VERIFIER)
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ section 2


def test_synthetic_bep_and_q_ref_agree_with_the_independent_verifier() -> None:
    """PC-G1 check (section 2): BEP and Q_ref recomputed without the package, rel 1e-9."""
    nom = nominal()
    assert round(m3s_to_bpd(nom.q_eta_3600), 2) == 1140.42
    assert round(m3s_to_bpd(nom.q_ref), 2) == 1108.74
    assert nom.eta_max == pytest.approx(0.60, rel=1e-12)
    ref = _verifier_module().nominal_values()
    assert m3s_to_bpd(nom.q_eta_3600) == pytest.approx(ref["q_eta_3600_bpd"], rel=1e-9)
    assert m3s_to_bpd(nom.q_ref) == pytest.approx(ref["q_ref_bpd"], rel=1e-9)
    assert nom.p0_w == pytest.approx(ref["p0_w"], rel=1e-9)
    lo, hi = EspSite().recommended_flow_range_bpd()  # 875-1458 bbl/d at N_ref
    assert lo < m3s_to_bpd(nom.q_ref) < hi


def test_underload_threshold_is_the_historical_value() -> None:
    table = production_table(EspSite())
    assert round(table.underload_bpd, 1) == truthgen.Q_UL_BPD == 469.7


def test_nominal_and_bounding_curves_are_physically_valid() -> None:
    assert AsInstalledCurve().validity_violations() == []
    for a_h in (-0.3, 0.3):
        for a_q in (-0.36, 0.36):
            assert AsInstalledCurve(a_h, a_q, 0.1).validity_violations() == []
    assert AsInstalledCurve(-1.5, 0.0, 0.0).validity_violations()  # negative control


def test_as_installed_definitions_and_bep_shift() -> None:
    c = AsInstalledCurve(0.04, -0.05, 0.03)
    nom = nominal()
    q = 0.0015
    assert c.head(q, 3500) == pytest.approx(1.04 * nom.head(q / 0.95, 3500), rel=1e-14)
    eta = c.efficiency(np.linspace(0, c.q_max(3600), 4001), 3600)
    i = int(np.argmax(eta))
    assert np.linspace(0, c.q_max(3600), 4001)[i] == pytest.approx(c.q_eta(3600), rel=1e-3)
    assert float(np.max(eta)) <= nom.eta_max / 1.03 + 1e-12
    assert float(c.efficiency(0.0, 3600)) == 0.0
    assert float(c.power(0.0, 3600, 950.0)) > 0


# ------------------------------------------------------------------ section 5


PINNED = {
    0: (0.4463751873906201, -0.6378273514752764, 0.36826642501704043, -1.5167386518775456,
        -1.281980018733421, 0.866097095372898, 0.39904687756216395),
    999: (-0.7726008143017336, -1.048377972679043, -0.4804992915604238, -0.5992591233168143,
          0.4444869073807712, 0.21333682706891866, 0.9891957977133277),
}  # fmt: skip


@pytest.mark.parametrize("seed", sorted(PINNED))
def test_development_key_outputs_are_pinned(seed: int) -> None:
    """Registration section 5: known outputs for the development key (NumPy recorded)."""
    s = development_streams(seed)
    got = (
        *s.generator("truth").standard_normal(2),
        s.generator("degradation").standard_normal(),
        s.generator("sensor").standard_normal(),
        s.generator("vibration").standard_normal(),
        s.generator("speed_schedule").random(),
        s.generator("truth", 1).random(),
    )
    np.testing.assert_allclose(got, PINNED[seed], rtol=1e-13, atol=0)


def test_pinned_development_well() -> None:
    r = _gen(0, "R0", 30)
    p = r.params
    assert p is not None
    assert p.wear_rate == pytest.approx(0.00017135734502606606, rel=1e-13)
    assert p.onset_day == pytest.approx(149.48898165090606, rel=1e-13)
    assert p.growth == pytest.approx(0.026728801187239026, rel=1e-13)
    m = r.measurements[0]
    assert (m.flow_bpd, m.intake_bar, m.discharge_bar) == pytest.approx(
        (1147.318687812441, 50.53794387303411, 154.7200014418252), rel=1e-9
    )
    assert m.vibration == pytest.approx(1.2271017938269781, rel=1e-6)
    assert r.event is not None
    assert (r.event.day, r.event.causes) == (263, ("F1",))


def test_entropy_and_spawn_key_follow_the_registration() -> None:
    s = development_streams(7)
    ss = np.random.SeedSequence(entropy=0x5048415345430000, spawn_key=(7, 2, 0))
    assert s.generator("degradation").random() == np.random.Generator(np.random.PCG64(ss)).random()
    assert DEV_ENTROPY == 0x5048415345430000


@pytest.mark.parametrize("bad", [1000, 30000, 35000, 39999, -1, True])
def test_development_streams_refuse_other_seed_ids(bad: int) -> None:
    with pytest.raises(ValueError, match="integer|0-999"):
        development_streams(bad)


def test_attempt_index_is_for_substream_1_only() -> None:
    s = development_streams(1)
    with pytest.raises(ValueError, match="attempt index"):
        s.generator("sensor", 1)
    with pytest.raises(ValueError, match="0..19"):
        s.generator("truth", 20)


def test_evaluation_streams_refuse_out_of_range_ids() -> None:
    with pytest.raises(ValueError, match="30000-34999"):
        evaluation_streams("KEY-G3", 5, 123)
    with pytest.raises(ValueError, match="35000-39999"):
        evaluation_streams("KEY-G4", 34999, 123)


def test_key_hygiene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog, capsys) -> None:
    """A key is checked against its commitment before use and never reaches a repr, a log,
    an error message or an output. A throwaway test key and a development seed ID only."""
    caplog.set_level(logging.DEBUG)
    key = bytes(range(1, 33))
    path = tmp_path / "k.bin"
    path.write_bytes(key)
    env = {streams.KEY_ENV_VAR: str(path)}
    secrets = [key.hex(), str(int.from_bytes(key, "big")), hashlib.sha256(key).hexdigest()]
    with pytest.raises(EvaluationKeyError) as exc:  # not a registered commitment
        load_evaluation_entropy("KEY-G3", env=env)
    assert all(s not in str(exc.value) for s in secrets[:2])
    with pytest.raises(EvaluationKeyError):
        load_evaluation_entropy("KEY-G3", env={})
    (tmp_path / "short.bin").write_bytes(key[:31])
    with pytest.raises(EvaluationKeyError):
        load_evaluation_entropy("KEY-G3", env={streams.KEY_ENV_VAR: str(tmp_path / "short.bin")})
    monkeypatch.setitem(streams.REGISTERED_KEY_SHA256, "KEY-G3", secrets[2])
    entropy = load_evaluation_entropy("KEY-G3", env=env)
    assert entropy == int.from_bytes(key, "big")
    ws = WellStreams(3, entropy, "test")  # development seed ID: no evaluation realisation
    assert all(s not in repr(ws) for s in secrets)
    r = generate_well(ws, "R0", GenerationConfig(), measure_until=40)
    blob = json.dumps(export_document([r])) + repr(r) + json.dumps(r.summary())
    out = capsys.readouterr()
    for s in secrets[:2]:
        assert s not in blob
        assert s not in caplog.text
        assert s not in out.out
        assert s not in out.err


def test_registered_commitments_match_the_registration() -> None:
    text = (ROOT / "docs" / "research" / "v06-phase-c-registration.md").read_text("utf-8")
    for h in streams.REGISTERED_KEY_SHA256.values():
        assert f"`{h}`" in text


# ------------------------------------------------------------------ section 3


def test_m0_draws_follow_the_historical_fleet_prior() -> None:
    """M0 is distributionally equivalent to FleetPrior() (section 3.2)."""
    draws = [
        draw_parameters(development_streams(s).generator("truth"), CELLS["R0"], CFG)
        for s in range(1000)
    ]
    rw = np.array([d.wear_rate for d in draws])
    on = np.array([d.onset_day for d in draws])
    gr = np.array([d.growth for d in draws])
    assert stats.kstest(rw, stats.uniform(0.0001, 0.0004).cdf).pvalue > 0.001
    assert stats.kstest(on, stats.expon(scale=500).cdf).pvalue > 0.001
    assert stats.kstest(gr, stats.uniform(0.015, 0.03).cdf).pvalue > 0.001
    assert all(d.a_h == 0 and d.a_q == 0 and d.u_pi == 0 for d in draws)


def test_mismatch_correlation_and_bounds() -> None:
    d = [draw_parameters(development_streams(s).generator("truth"), CELLS["P2"], CFG)
         for s in range(1000)]  # fmt: skip
    a_h = np.array([x.a_h for x in d])
    a_q = np.array([x.a_q for x in d])
    assert np.corrcoef(a_h, a_q)[0, 1] == pytest.approx(0.5, abs=0.06)
    assert np.std(a_h) == pytest.approx(0.05, rel=0.1)
    assert np.std(a_q) == pytest.approx(0.06, rel=0.1)
    e = np.array([x.e_p for x in d])
    assert e.min() >= 0
    assert e.max() <= 0.05


def test_common_random_numbers_across_cells() -> None:
    a = draw_parameters(development_streams(4).generator("truth"), CELLS["R0"], CFG)
    b = draw_parameters(development_streams(4).generator("truth"), CELLS["P3"], CFG)
    assert (a.wear_rate, a.onset_day, a.growth) == (b.wear_rate, b.onset_day, b.growth)


def test_wear_identity_under_uniform_families() -> None:
    """d_tot = w + delta_op - w delta_op exactly under D-H1 and D-H3 (section 3.1)."""
    for cell, seed in (("P2", 3), ("P3", 5), ("C2", 2)):
        r = _gen(seed, cell, 30)
        t = r.truth
        ok = np.isfinite(t["d_tot"]) & np.isfinite(t["delta_op"])
        lhs = t["d_tot"][ok]
        rhs = t["w"][ok] + t["delta_op"][ok] - t["w"][ok] * t["delta_op"][ok]
        assert ok.sum() > 100
        assert np.max(np.abs(lhs - rhs)) < 1e-12, cell


def test_delta_ref_definition() -> None:
    r = _gen(3, "P2", 5)
    p = r.params
    c = AsInstalledCurve(p.a_h, p.a_q, p.e_p)
    q = nominal().q_ref
    assert r.delta_ref == pytest.approx(1 - c.head(q, N_REF_RPM) / nominal().head(q, N_REF_RPM))


def test_leakage_and_erosion_are_severity_matched() -> None:
    h2 = _gen(1, "H2", 5)
    p = h2.params
    assert p.r_l is not None
    c = AsInstalledCurve(p.a_h, p.a_q, p.e_p)
    assert leakage_w_ref(c, p.r_l * 365) == pytest.approx(p.wear_rate * 365, abs=1e-11)
    h3 = _gen(1, "H3", 5)
    assert erosive_path(h3.params.k_e, CFG) == pytest.approx(h3.params.wear_rate * 365, abs=1e-11)


def test_leakage_operating_point_is_unique_and_stable() -> None:
    """Section 3.4: G is strictly decreasing, so one sign change; day-0 root is stable."""
    p = _gen(1, "H2", 5).params
    c = AsInstalledCurve(p.a_h, p.a_q, p.e_p)
    for day in (0, 100, 300, 600):
        kappa = p.r_l * day
        well = well_on_day(p, day, CFG)
        op = solve_leakage(c, kappa, well, N_REF_RPM, None)
        assert not isinstance(op, NoOperatingPoint)
        lo = truthgen._admissible_low(c, kappa, N_REF_RPM)
        x = np.linspace(lo, c.q_max(N_REF_RPM), 2001)
        leak = truthgen._leak(c, kappa, N_REF_RPM)
        g = np.asarray(c.head(x, N_REF_RPM)) - np.asarray(
            well.required_head(np.maximum(x - leak(x), 0))
        )
        assert np.all(np.diff(g) < 0)
        assert np.count_nonzero(np.diff(np.sign(g))) == 1
        same = solve_leakage(c, kappa, well, N_REF_RPM, op.q_imp * 1.01)
        assert same.q_imp == pytest.approx(op.q_imp, rel=1e-12)


def test_no_operating_point_is_reported_not_invented() -> None:
    c = AsInstalledCurve()
    well = well_on_day(_gen(0, "R0", 2).params, 0, CFG)
    assert isinstance(solve_uniform(c, 0.3, well, N_REF_RPM), NoOperatingPoint)
    assert isinstance(solve_leakage(c, 50.0, well, N_REF_RPM, None), NoOperatingPoint)


def test_power_law_bearing_fails_on_the_exponential_day() -> None:
    """D-M2 matches D-M1's failure day: ceil(ln(1/b0)/lambda) after onset (section 3.4)."""
    n = 0
    for seed in range(12):
        a, b = _gen(seed, "R0", 5), _gen(seed, "B2", 5)
        if a.event and b.event and a.event.causes == ("F1",) == b.event.causes:
            onset = math.ceil(a.params.onset_day) if a.params.onset_day > 0 else 1
            tau = math.log(1 / 0.05) / a.params.growth
            assert b.event.day == a.event.day == onset + math.ceil(tau - 1e-9)
            n += 1
    assert n >= 5


def test_non_degrading_population() -> None:
    for cell in ("N0", "N2"):
        r = _gen(2, cell, 120)
        t = r.truth
        assert np.all(t["w"] == 0)
        assert np.all(t["b"] == 0)
        assert np.all(t["w_ref"] == 0)


def test_event_day_has_no_measurement_and_monitoring_stops() -> None:
    r = _gen(0, "R0")
    assert r.event is not None
    assert len(r.measurements) == r.event.day - 1
    assert [m.day for m in r.measurements] == list(range(1, r.event.day))
    n0 = _gen(0, "N0")
    assert n0.censored
    assert len(n0.measurements) == CFG.t_mon
    assert len(n0.truth["day"]) == CFG.t_truth + 1


def test_rejection_uses_new_attempt_indices() -> None:
    r = _gen(9, "W3", 5)
    assert r.rejections == ((0, "V1", "u_f <= -0.8"),)
    assert r.attempts_used == 2
    again = draw_parameters(development_streams(9).generator("truth", 1), CELLS["W3"], CFG)
    assert asdict(r.params)["u_f"] == again.u_f


def test_generation_failure_after_twenty_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(truthgen, "_validate_attempt", lambda p, c, cfg: (None, "V2", "forced"))
    r = _gen(0, "R0", 5)
    assert r.status == "generation_failure"
    assert len(r.rejections) == 20
    assert r.params is None


def test_numerical_failure_is_never_an_event(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    real = truthgen.solve_uniform

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] > 50:
            raise truthgen.NumericalFailure("forced")
        return real(*a, **k)

    monkeypatch.setattr(truthgen, "solve_uniform", flaky)
    r = _gen(0, "R0", 100)
    assert r.status == "numerical_failure"
    assert r.event is None
    assert not r.censored
    assert r.numerical_failure is not None
    assert "forced" in r.numerical_failure["diagnostic"]


def test_physical_validity_on_every_simulated_day() -> None:
    for cell in ("P3", "W3", "F3", "H2", "C2"):
        t = _gen(6, cell, 5).truth
        ok = np.isfinite(t["q_bpd"])
        assert np.all(t["head_m"][ok] > 0)
        assert np.all(t["power_w"][ok] > 0)
        assert np.all((t["eta"][ok] >= 0) & (t["eta"][ok] < 1))


def test_density_and_depletion_follow_the_registration() -> None:
    r = _gen(5, "C2", 5)
    p = r.params
    t = r.truth
    assert t["density"][730] == pytest.approx(950 * (1 + p.g_rho))
    n = min(len(t["density"]) - 1, 1500)
    assert t["density"][n] == t["density"][min(n, 730)] or n <= 730
    assert np.all(t["reservoir_bar"] >= 50 - 1e-12)


def test_measurements_feed_the_frozen_engines() -> None:
    r = _gen(3, "P2", 60)
    out = run_engines(r.measurements, arm_prior("A-def"))
    assert len(out["days"]) == 60
    assert [a["day"] for a in out["assessments"]][:2] == [28, 28]


@pytest.mark.parametrize("arm", ["A-0.5", "A-2"])
def test_prior_grid_arms(arm: str) -> None:
    f = 0.5 if arm == "A-0.5" else 2.0
    p, m = arm_prior(arm), arm_prior("A-match")
    assert p.wear_rate_range == pytest.approx(tuple(f * x for x in m.wear_rate_range))
    assert p.growth_range == pytest.approx(tuple(f * x for x in m.growth_range))
    assert p.onset_mean_days == pytest.approx(m.onset_mean_days / f)
    assert (p.wear_noise_per_day, p.initial_severity, p.failure_severity) == (
        m.wear_noise_per_day, m.initial_severity, m.failure_severity)  # fmt: skip


# ------------------------------------------------------------------ verifier


def test_independent_verifier_agrees(tmp_path: Path) -> None:
    """Every cell family, re-simulated without importing the package (python -I)."""
    rs = [_gen(s, c, 120) for c in ("R0", "P2", "W3", "F3", "N2", "H2", "H3", "B2", "B3", "C2")
          for s in (0, 1)]  # fmt: skip
    exp = tmp_path / "exp.json.gz"
    with gzip.open(exp, "wt", encoding="utf-8") as fh:
        json.dump(export_document(rs), fh)
    out = tmp_path / "ver.json"
    proc = subprocess.run(
        [sys.executable, "-I", str(VERIFIER), str(exp), "--out", str(out)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    summary = json.loads(out.read_text())
    assert summary["first_failures"] == []
    assert summary["result"] == "PASS", proc.stdout + proc.stderr
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert summary["checks"] > 10000
    assert summary["wells_checked"] == 20


def test_verifier_does_not_import_the_package() -> None:
    import ast

    tree = ast.parse(VERIFIER.read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(not a.name.startswith("pumpguard") for a in node.names)
        if isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith("pumpguard")


def test_model_module_constants() -> None:
    assert model.N_STAGES == 250
    assert model.N_REF_RPM == 3500.0
    assert model.N_CURVE_RPM == 3600.0


def test_verifier_confirms_absence_of_an_operating_point_in_50_digits() -> None:
    """F3 needs the verifier's 50-digit end check (section 3.4). No F3 occurred on the
    development wells, so the check is exercised on a constructed case and its control."""
    v = _verifier_module()
    m = v.Model(v.nominal_values())
    p = dict.fromkeys(("a_h", "a_q", "e_p", "u_pi", "r_d_bar_per_30d", "u_f", "g_rho"), 0.0)
    wl = v.well_day(p, 0, 730)
    assert v.decimal_ends_confirm_no_root(m, p, 0.3, wl, 3500.0) is True
    assert v.decimal_ends_confirm_no_root(m, p, 1.0, wl, 3500.0) is False
    well = well_on_day(_gen(0, "R0", 2).params, 0, CFG)
    assert isinstance(solve_uniform(AsInstalledCurve(), 0.3, well, N_REF_RPM), NoOperatingPoint)
    assert not isinstance(solve_uniform(AsInstalledCurve(), 1.0, well, N_REF_RPM), NoOperatingPoint)


# ------------------------------------------------------------------ D-H2 F3 (targeted review 1)


def _vw(well: truthgen.WellState) -> dict[str, float]:
    return {"p_r": well.reservoir_pa, "pi": well.pi_m3s_per_pa,
            "k": well.friction_pa_per_m3s2, "rho": well.density, "p_wh": well.wellhead_pa,
            "lift": well.lift_m}  # fmt: skip


def _p0() -> dict[str, float]:
    return dict.fromkeys(("a_h", "a_q", "e_p", "u_pi", "r_d_bar_per_30d", "u_f", "g_rho"), 0.0)


def _well_with_root_at(c: AsInstalledCurve, kappa: float, qi: float, base: truthgen.WellState):
    """Wellhead pressure that puts the D-H2 root of G exactly at impeller flow ``qi``
    (delivered flow clamped at 0 below the admissible domain)."""
    leak = truthgen._leak(c, kappa, N_REF_RPM)
    q = max(qi - float(leak(qi)), 0.0)
    rho_g = base.density * 9.80665
    p_wh = (float(c.head(qi, N_REF_RPM)) * rho_g - rho_g * base.lift_m
            - base.friction_pa_per_m3s2 * q * q + float(base.intake_pa(q)))  # fmt: skip
    return replace(base, wellhead_pa=p_wh)


D_H2_CASES = {
    # name: (kappa, where the root is put: fraction of the admissible domain, expected)
    "interior": (0.30, 0.5, "root_exists"),
    "near_upper_inside": (0.30, 1 - 1e-7, "root_exists"),
    "near_upper_outside": (0.30, 1 + 1e-7, "no_root"),
    "near_lower_inside": (0.30, 1e-7, "root_exists"),
    "near_lower_outside": (0.30, -1e-3, "no_root"),
}


@pytest.mark.parametrize("name", sorted(D_H2_CASES))
def test_d_h2_constructed_cases_agree_with_the_50_digit_verifier(name: str) -> None:
    kappa, frac, expected = D_H2_CASES[name]
    v = _verifier_module()
    m = v.Model(v.nominal_values())
    c = AsInstalledCurve()
    base = well_on_day(_gen(0, "R0", 2).params, 0, CFG)
    lo = truthgen._admissible_low(c, kappa, N_REF_RPM)
    hi = c.q_max(N_REF_RPM)
    qi = lo + frac * (hi - lo)
    well = _well_with_root_at(c, kappa, qi, base)
    op = solve_leakage(c, kappa, well, N_REF_RPM, None)
    verdict = v.decimal_leak_classify(m, _p0(), kappa, _vw(well), N_REF_RPM)
    assert verdict["status"] == expected, verdict
    if expected == "root_exists":
        assert not isinstance(op, NoOperatingPoint)
        assert op.q_imp == pytest.approx(qi, rel=1e-9)
        assert v.op_leak(m, _p0(), kappa, _vw(well), N_REF_RPM) is not None
    else:
        assert isinstance(op, NoOperatingPoint)
        assert v.op_leak(m, _p0(), kappa, _vw(well), N_REF_RPM) is None


def test_d_h2_empty_admissible_domain() -> None:
    v = _verifier_module()
    m = v.Model(v.nominal_values())
    c = AsInstalledCurve()
    well = well_on_day(_gen(0, "R0", 2).params, 0, CFG)
    assert truthgen._admissible_low(c, 50.0, N_REF_RPM) is None
    op = solve_leakage(c, 50.0, well, N_REF_RPM, None)
    assert isinstance(op, NoOperatingPoint)
    assert "delivered flow < 0" in op.reason
    assert v.decimal_leak_classify(m, _p0(), 50.0, _vw(well), N_REF_RPM)["status"] == (
        "empty_domain"
    )
    # nonempty domain, pump cannot lift at its smallest admissible flow
    high = replace(well, wellhead_pa=well.wellhead_pa + 400e5)
    assert isinstance(solve_leakage(c, 0.3, high, N_REF_RPM, None), NoOperatingPoint)
    got = v.decimal_leak_classify(m, _p0(), 0.3, _vw(high), N_REF_RPM)
    assert (got["status"], got["reason"]) == ("no_root", "G(lo) < 0")


def test_unconfirmed_f3_becomes_numerical_failure() -> None:
    r = _gen(0, "R0", 5)
    f3 = replace(r, event=truthgen.Event(r.event.day, ("F3", "F1")))
    assert truthgen.apply_f3_verification(f3, True) is f3
    for verdict in (False, None):
        n = truthgen.apply_f3_verification(f3, verdict)
        assert n.status == "numerical_failure"
        assert n.event is None
        assert not n.censored
        assert n.numerical_failure["provisional_causes"] == ["F3", "F1"]
    assert truthgen.apply_f3_verification(r, False) is r  # F1 only: unchanged


def test_d_h2_solver_failure_is_numerical_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    real = truthgen._brent

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] > 400:
            raise truthgen.NumericalFailure("forced D-H2 non-convergence")
        return real(*a, **k)

    monkeypatch.setattr(truthgen, "_brent", flaky)
    r = _gen(1, "H2", 50)
    assert r.status == "numerical_failure"
    assert r.event is None
    assert "forced" in r.numerical_failure["diagnostic"]
