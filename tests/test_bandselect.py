"""Tests of pumpguard.bandselect against the frozen amendment 2 (v0.5).

Leakage checks L1-L13 of amendment section 11 are labelled in the test names. All
data here are synthetic: a toy feature cube built directly from random numbers
(fast), and a small generated-signal cube for the end-to-end smoke test. No
Paderborn file is read; the real bearing codes and labels are used only as names
(fold reproduction, L5).
"""

from __future__ import annotations

import inspect
import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from pumpguard.bandselect import (
    D0,
    BandCube,
    FrozenConfigError,
    FrozenProtocol,
    RunLog,
    apply_delta_rule,
    band_feature_cube,
    binary_balanced_accuracy,
    candidate_bands,
    check_gate_g3,
    clopper_pearson,
    decide,
    evaluate_g4,
    evaluate_g5,
    fit_threshold,
    load_frozen_protocol,
    outer_fold_of_bearing,
    paired_bootstrap_delta,
    permutation_p_value,
    permutation_test,
    pick_band,
    reproducible_band,
    run_arm,
    run_band_selection,
    segment_band_features,
    select_band_nested,
    synthetic_cube,
    write_results,
)
from pumpguard.bandselect._run import LOG_EVENTS
from pumpguard.baselines import EnvelopeRule
from pumpguard.bearings import BearingGeometry
from pumpguard.cli import main
from pumpguard.evaluation import classification_metrics
from pumpguard.spectral import spectral_features

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "docs/protocol/amendment-v0.5-config.json"
PRIMARY = "N09_M07_F10"
OTHER = ("N15_M07_F10", "N15_M01_F10", "N15_M07_F04")
SIGNAL_BAND = (2000, 4000)


@pytest.fixture(scope="module")
def protocol() -> FrozenProtocol:
    return load_frozen_protocol(CONFIG)


def _paderborn_bearings() -> dict[str, str]:
    from pumpguard.datasets.paderborn import BEARINGS, TASKS

    return {b: BEARINGS[b].label for b in sorted(TASKS["real3"].bearings)}


def toy_cube(
    protocol: FrozenProtocol,
    *,
    bearings: dict[str, str] | None = None,
    segments: int = 6,
    conditions: tuple[str, ...] = (PRIMARY,),
    effect: float = 1.5,
    seed: int = 0,
) -> BandCube:
    """Random envelope ratios, with damage visible only in ``SIGNAL_BAND``."""
    if bearings is None:
        bearings = {f"{p}{i}": lab for p, lab in (("H", "healthy"), ("O", "outer"),
                                                   ("I", "inner")) for i in range(5)}  # fmt: skip
    rng = np.random.default_rng(seed)
    bands = protocol.bands.full
    rows = [
        {"sample_id": f"{b}-{c}-{s}", "group_id": b, "label": lab, "operating_condition": c}
        for b, lab in bearings.items()
        for c in conditions
        for s in range(segments)
    ]
    meta = pd.DataFrame(rows)
    n = len(meta)
    bpfo = 1.0 + rng.lognormal(0.0, 0.3, size=(len(bands), n))
    bpfi = 1.0 + rng.lognormal(0.0, 0.3, size=(len(bands), n))
    sk = rng.normal(0.0, 1.0, size=(len(bands), n))
    i = bands.index(SIGNAL_BAND)
    lab = meta["label"].to_numpy()
    bpfo[i, lab == "outer"] += effect
    bpfi[i, lab == "inner"] += effect
    sk[i] += 3.0
    return BandCube(bands=bands, bpfo=bpfo, bpfi=bpfi, sk=sk, meta=meta)


@pytest.fixture(scope="module")
def cube(protocol: FrozenProtocol) -> BandCube:
    return toy_cube(protocol)


@pytest.fixture(scope="module")
def folds(cube: BandCube, protocol: FrozenProtocol) -> dict[str, int]:
    return outer_fold_of_bearing(
        cube.column("group_id"), cube.column("label"), protocol.outer_k, protocol.outer_seed
    )


# ------------------------------------------------------------------ band sets (L12)


def test_band_sets_match_amendment_section_8(protocol: FrozenProtocol) -> None:
    sets = candidate_bands()
    assert (len(sets.grid), len(sets.excluded), len(sets.eligible), len(sets.full)) == (
        44, 9, 35, 45,
    )  # fmt: skip
    widths = [b[1] - b[0] for b in sets.grid]
    assert [widths.count(w) for w in (2000, 4000, 8000, 16000)] == [25, 12, 5, 2]
    assert set(sets.excluded) == {
        (14000, 16000), (15000, 17000), (16000, 18000), (13000, 17000), (15000, 19000),
        (9000, 17000), (13000, 21000), (1000, 17000), (9000, 25000),
    }  # fmt: skip
    assert sets.full[-1] == D0 == (6400, 25600)
    assert all(1000 <= lo < hi <= 27000 and hi - lo >= 2000 for lo, hi in sets.grid)
    assert not any(lo <= 16000 <= hi for lo, hi in sets.eligible)
    assert sets.as_lists() == {k: protocol.config["bands"][k] for k in sets.as_lists()}


def test_L12_candidate_bands_has_no_data_argument() -> None:
    params = inspect.signature(candidate_bands).parameters
    assert set(params) == {
        "bandwidths_hz", "f_lo_min_hz", "f_hi_max_hz", "switching_frequency_hz", "default_d0",
    }  # fmt: skip
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params.values())
    assert candidate_bands() == candidate_bands()


# ------------------------------------------------------------------ frozen config (L8)


def test_L8_frozen_config_is_hash_verified(protocol: FrozenProtocol) -> None:
    record = json.loads((CONFIG.parent / "amendment-v0.5-freeze-record.json").read_text())
    assert protocol.verified
    assert protocol.config_sha256 == record["config"]["sha256"]
    assert protocol.amendment_sha256 == record["amendment"]["sha256"]
    assert protocol.delta == 0.05
    assert (protocol.inner_k, protocol.inner_seed_base) == (4, 1000)
    assert (protocol.outer_k, protocol.outer_seed) == (5, 0)
    assert protocol.statistic("S3_permutation")["permutations"] == 9999


def _repo_copy(tmp_path: Path) -> Path:
    for rel in (
        "CHANGELOG.md",
        "docs/protocol/amendment-v0.5-config.json",
        "docs/protocol/amendment-v0.5-freeze-record.json",
        "docs/protocol/amendment-v0.5-demodulation-band-selection.md",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    return tmp_path / "docs/protocol/amendment-v0.5-config.json"


def test_L8_copy_of_the_frozen_files_loads(tmp_path: Path) -> None:
    assert load_frozen_protocol(_repo_copy(tmp_path)).verified


def test_L8_changed_config_is_refused(tmp_path: Path) -> None:
    cfg = _repo_copy(tmp_path)
    cfg.write_text(cfg.read_text(encoding="utf-8").replace('"delta": 0.05', '"delta": 0.0'))
    with pytest.raises(FrozenConfigError, match="config SHA-256"):
        load_frozen_protocol(cfg)


def test_L8_changed_amendment_or_missing_changelog_entry_is_refused(tmp_path: Path) -> None:
    cfg = _repo_copy(tmp_path)
    md = tmp_path / "docs/protocol/amendment-v0.5-demodulation-band-selection.md"
    md.write_text(md.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("no hashes here\n", encoding="utf-8")
    with pytest.raises(FrozenConfigError) as info:
        load_frozen_protocol(cfg)
    text = str(info.value)
    assert "amendment SHA-256" in text
    assert "not recorded" in text


# ------------------------------------------------------------------ primitives


def test_fit_threshold_equals_envelope_rule() -> None:
    rng = np.random.default_rng(1)
    for trial in range(30):
        n = int(rng.integers(6, 80))
        bpfo, bpfi = rng.lognormal(size=n), rng.lognormal(size=n)
        y = np.where(rng.random(n) < 0.5, "healthy", "damaged")
        y[:2] = ["healthy", "damaged"]
        if trial % 3 == 0:  # make the inverted rule the training optimum
            bpfo[y == "damaged"] *= 0.1
            bpfi[y == "damaged"] *= 0.1
        frame = pd.DataFrame({"env_bpfo_ratio": bpfo, "env_bpfi_ratio": bpfi})
        rule = EnvelopeRule("detection").fit(frame, y)
        score = np.maximum(bpfo, bpfi)
        assert fit_threshold(score, y == "damaged") == rule.threshold_
        assert np.array_equal(score > rule.threshold_, rule.predict(frame) == "damaged")


def test_fit_threshold_rejects_non_finite() -> None:
    with pytest.raises(ValueError, match="non-finite"):
        fit_threshold([1.0, np.nan, 2.0], [False, True, True])


def test_binary_balanced_accuracy_equals_classification_metrics() -> None:
    rng = np.random.default_rng(2)
    for _ in range(30):
        t, p = rng.random(50) < 0.4, rng.random(50) < 0.5
        ref = classification_metrics(np.where(t, "d", "h"), np.where(p, "d", "h"))
        assert binary_balanced_accuracy(t, p) == ref["balanced_accuracy"]
    only_damaged = np.ones(4, dtype=bool)
    assert binary_balanced_accuracy(only_damaged, [True, False, True, True]) == 0.75


def test_tie_break_prefers_wider_then_lower_f_lo() -> None:
    scores = {(1000, 3000): 0.8, (5000, 9000): 0.8, (1000, 5000): 0.8, (3000, 5000): 0.7}
    assert pick_band(scores) == (1000, 5000)
    assert pick_band({(3000, 5000): 0.6, (1000, 3000): 0.6}) == (1000, 3000)
    assert pick_band({(3000, 5000): 0.6 + 1e-15, (1000, 5000): 0.6}) == (1000, 5000)
    assert pick_band({(3000, 5000): 0.61, (1000, 5000): 0.6}) == (3000, 5000)


def test_delta_rule() -> None:
    best = (1000, 3000)
    assert apply_delta_rule({best: 0.70, D0: 0.66}, best, D0, 0.05) == D0
    assert apply_delta_rule({best: 0.71, D0: 0.66}, best, D0, 0.05) == best
    # exactly delta above D0 counts, despite floating-point rounding (0.55 - 0.5 < 0.05)
    assert apply_delta_rule({best: 0.55, D0: 0.5}, best, D0, 0.05) == best
    assert apply_delta_rule({best: 0.5, D0: 0.5}, best, D0, 0.0) == best


def test_nested_selection_keeps_D0_when_nothing_beats_it(protocol: FrozenProtocol) -> None:
    cube = toy_cube(protocol, effect=0.0)  # no band carries information
    i = cube.bands.index(D0)
    lab = cube.meta["label"].to_numpy()
    cube.bpfo[i, lab != "healthy"] += 3.0  # D0 separates perfectly, nothing else does
    band, best, scores, _ = select_band_nested(
        cube.score, cube.bands, cube.column("label"), cube.column("group_id"),
        candidates=protocol.bands.eligible, d0=D0, delta=0.05, inner_k=4, seed=1000,
    )  # fmt: skip
    assert scores[D0] == 1.0
    assert best != D0
    assert band == D0


def test_nested_selection_finds_the_informative_band(
    cube: BandCube, protocol: FrozenProtocol, folds: dict[str, int]
) -> None:
    arm = run_arm(cube, "V1", protocol, folds)
    assert all(f.band == SIGNAL_BAND for f in arm.folds)
    assert binary_balanced_accuracy(cube.column("label") != "healthy", arm.pred_damaged) > 0.9


# ------------------------------------------------------------------ folds (L2, L4, L5)


def test_L5_outer_folds_equal_the_v04_assignment(protocol: FrozenProtocol) -> None:
    bearings = _paderborn_bearings()
    groups = np.repeat(list(bearings), 3)  # fold assignment depends on bearings only
    labels = np.repeat(list(bearings.values()), 3)
    fold_of = outer_fold_of_bearing(groups, labels, protocol.outer_k, protocol.outer_seed)
    got = {str(k): sorted(b for b, f in fold_of.items() if f == k) for k in range(5)}
    assert got == protocol.gate("G3")["outer_folds_v04"]


@pytest.mark.parametrize("arm_name", ["V1", "V1-45", "VG"])
def test_L2_L4_inner_and_outer_folds_are_bearing_disjoint(
    protocol: FrozenProtocol, arm_name: str
) -> None:
    cube = toy_cube(protocol, conditions=(PRIMARY, *OTHER), segments=2)
    fold_of = outer_fold_of_bearing(
        cube.column("group_id"), cube.column("label"), protocol.outer_k, protocol.outer_seed
    )
    arm = run_arm(cube, arm_name, protocol, fold_of)
    assert len(arm.folds) == 5
    tested = [b for f in arm.folds for b in f.test_bearings]
    assert sorted(tested) == sorted(set(cube.column("group_id")))  # each tested exactly once
    for f in arm.folds:
        train, test = set(f.train_bearings), set(f.test_bearings)
        assert not train & test  # L4, outer level
        assert len(f.inner_folds) == protocol.inner_k
        for inner in f.inner_folds:
            itrain, ival = set(inner["train"]), set(inner["validation"])
            assert itrain | ival <= train  # L2: inner bearings come from T_k only
            assert not (itrain | ival) & test
            assert not itrain & ival  # L4, inner level
        assert sorted(b for i in f.inner_folds for b in i["validation"]) == sorted(train)


# ------------------------------------------------------------------ canaries (L1, L3)


def _corrupt(cube: BandCube, rows: np.ndarray[Any, Any], value: str, seed: int) -> BandCube:
    bpfo, bpfi, sk = cube.bpfo.copy(), cube.bpfi.copy(), cube.sk.copy()
    rng = np.random.default_rng(seed)
    for arr in (bpfo, bpfi, sk):
        shape = (arr.shape[0], rows.size)
        arr[:, rows] = np.nan if value == "nan" else rng.lognormal(2.0, 2.0, shape)
    return BandCube(bands=cube.bands, bpfo=bpfo, bpfi=bpfi, sk=sk, meta=cube.meta)


@pytest.mark.parametrize("value", ["nan", "random"])
@pytest.mark.parametrize("arm_name", ["V1", "V1-45", "V2", "C0", "R0", "VG"])
def test_L1_L3_outer_test_rows_never_reach_selection_or_threshold(
    protocol: FrozenProtocol, arm_name: str, value: str
) -> None:
    cube = toy_cube(protocol, conditions=(PRIMARY, OTHER[0]), segments=3, effect=0.4)
    fold_of = outer_fold_of_bearing(
        cube.column("group_id"), cube.column("label"), protocol.outer_k, protocol.outer_seed
    )
    clean = run_arm(cube, arm_name, protocol, fold_of)
    groups = cube.column("group_id")
    for k, fit in enumerate(clean.folds):
        test_rows = np.flatnonzero(np.isin(groups, fit.test_bearings))
        dirty_cube = _corrupt(cube, test_rows, value, seed=k)
        # NaN rows would also break the other folds, which legitimately train on them.
        only = [k] if value == "nan" else None
        dirty = run_arm(dirty_cube, arm_name, protocol, fold_of, only_folds=only)
        other = next(f for f in dirty.folds if f.fold == k)
        assert other.band == fit.band  # L1
        assert other.best_band == fit.best_band
        assert other.inner_scores == fit.inner_scores
        assert other.kurtosis_medians == fit.kurtosis_medians
        assert other.threshold == fit.threshold  # L3


# ------------------------------------------------------------------ features (L6, L7)


@pytest.fixture(scope="module")
def three_segments() -> tuple[list[np.ndarray[Any, Any]], np.ndarray[Any, Any]]:
    from pumpguard.signals import SignalConfig, simulate

    geometry = BearingGeometry.from_preset("6203")
    segs = [
        simulate(SignalConfig(condition=c, fs=64000.0, duration=1.0, rpm=900.0, seed=s,
                              bearing=geometry)).x
        for s, c in enumerate(("healthy", "bearing_outer", "bearing_inner"))
    ]  # fmt: skip
    return segs, np.array([899.6, 900.1, 900.0])


def test_L6_features_of_a_segment_do_not_depend_on_the_batch(
    three_segments: tuple[list[np.ndarray[Any, Any]], np.ndarray[Any, Any]],
) -> None:
    segs, rpm = three_segments
    geometry = BearingGeometry.from_preset("6203")
    bands = [(1000, 3000), D0, (17000, 25000)]
    batch = band_feature_cube(segs, 64000.0, rpm, bands, geometry)
    reversed_batch = band_feature_cube(segs[::-1], 64000.0, rpm[::-1], bands, geometry)
    for j, seg in enumerate(segs):
        alone = band_feature_cube([seg], 64000.0, rpm[j : j + 1], bands, geometry)
        for name in range(3):
            assert np.array_equal(alone[name][:, 0], batch[name][:, j])
            assert np.array_equal(alone[name][:, 0], reversed_batch[name][:, 2 - j])
        for i, band in enumerate(bands):
            single = segment_band_features(seg, 64000.0, float(rpm[j]), band, geometry)
            assert single == (batch[0][i, j], batch[1][i, j], batch[2][i, j])


def test_D0_features_equal_the_v04_feature_code(
    three_segments: tuple[list[np.ndarray[Any, Any]], np.ndarray[Any, Any]],
) -> None:
    segs, rpm = three_segments
    geometry = BearingGeometry.from_preset("6203")
    for seg, speed in zip(segs, rpm, strict=True):
        v04 = spectral_features(seg, 64000.0, rpm=float(speed), bearing=geometry)
        bpfo, bpfi, _ = segment_band_features(seg, 64000.0, float(speed), D0, geometry)
        assert (bpfo, bpfi) == (v04["env_bpfo_ratio"], v04["env_bpfi_ratio"])


def test_spectral_kurtosis_definition() -> None:
    rng = np.random.default_rng(3)
    x = rng.standard_normal(64000)
    geometry = BearingGeometry.from_preset("6203")
    _, _, sk_noise = segment_band_features(x, 64000.0, 900.0, (3000, 5000), geometry)
    assert abs(sk_noise) < 0.1  # Gaussian noise: spectral kurtosis about 0
    x[::6400] += 40.0  # sparse impulses: strongly positive
    _, _, sk_imp = segment_band_features(x, 64000.0, 900.0, (3000, 5000), geometry)
    assert sk_imp > 1.0


def test_L7_feature_functions_take_no_labels() -> None:
    for fn in (band_feature_cube, segment_band_features):
        names = set(inspect.signature(fn).parameters)
        assert not names & {"label", "labels", "y", "target", "groups", "meta"}


def test_cube_round_trip_and_hash(tmp_path: Path, cube: BandCube) -> None:
    cube.save(tmp_path / "cube")
    loaded = BandCube.load(tmp_path / "cube")
    assert loaded.sha256() == cube.sha256()
    assert np.array_equal(loaded.bpfo, cube.bpfo)
    (tmp_path / "cube" / "cube_sha256.txt").write_text("0" * 64 + "\n")
    with pytest.raises(ValueError, match="does not match"):
        BandCube.load(tmp_path / "cube")


# ------------------------------------------------------------------ statistics (L13, S3)


def test_L13_identical_predictions_give_zero_delta_in_every_replicate() -> None:
    rng = np.random.default_rng(4)
    groups = np.repeat([f"b{i}" for i in range(15)], 4)
    y3 = np.repeat(["healthy"] * 5 + ["outer"] * 5 + ["inner"] * 5, 4)
    pred = rng.random(groups.size) < 0.5
    s2 = paired_bootstrap_delta(
        y3 != "healthy", pred, pred.copy(), groups, y3, replicates=2000, seed=0, per_class_draws=5
    )
    assert np.all(s2["distribution"] == 0.0)
    assert s2["ci95"] == [0.0, 0.0]


def test_S2_is_stratified_by_class() -> None:
    groups = np.repeat([f"b{i}" for i in range(15)], 4)
    y3 = np.repeat(["healthy"] * 5 + ["outer"] * 5 + ["inner"] * 5, 4)
    true = y3 != "healthy"
    always_damaged = np.ones(groups.size, dtype=bool)
    # Perfect minus always-"damaged": exactly 1 - 0.5 whenever healthy bearings are drawn.
    s2 = paired_bootstrap_delta(
        true, true, always_damaged, groups, y3, replicates=2000, seed=0, per_class_draws=5
    )
    assert np.all(s2["distribution"] == 0.5)


def test_S2_is_paired_and_reproducible() -> None:
    rng = np.random.default_rng(5)
    groups = np.repeat([f"b{i}" for i in range(15)], 4)
    y3 = np.repeat(["healthy"] * 5 + ["outer"] * 5 + ["inner"] * 5, 4)
    a, b = rng.random(60) < 0.5, rng.random(60) < 0.5
    args = (y3 != "healthy", a, b, groups, y3)
    s2 = paired_bootstrap_delta(*args, replicates=500, seed=0, per_class_draws=5)
    again = paired_bootstrap_delta(*args, replicates=500, seed=0, per_class_draws=5)
    swapped = paired_bootstrap_delta(
        y3 != "healthy", b, a, groups, y3, replicates=500, seed=0, per_class_draws=5
    )
    assert np.array_equal(s2["distribution"], again["distribution"])
    assert np.array_equal(s2["distribution"], -swapped["distribution"])


def test_permutation_p_formula_and_clopper_pearson() -> None:
    p, k, n = permutation_p_value([0.4, 0.5, 0.6, 0.7], 0.6)
    assert (k, n) == (2, 4)
    assert p == 3 / 5
    p0, k0, n0 = permutation_p_value(np.zeros(9999), 0.9)
    assert (p0, k0, n0) == (1 / 10000, 0, 9999)
    lo, hi = clopper_pearson(0, 9999)
    assert lo == 0.0
    assert hi == pytest.approx(1 - 0.025 ** (1 / 9999), rel=1e-9)
    lo, hi = clopper_pearson(50, 1000)
    assert lo < 0.05 < hi
    assert clopper_pearson(10, 10)[1] == 1.0


def test_L11_permutations_regenerate_folds_and_rerun_selection(
    cube: BandCube, protocol: FrozenProtocol
) -> None:
    s3 = permutation_test(cube, protocol, 0.9, permutations=25, seed=12345)
    assert s3["permutations_completed"] == 25
    assignments = {tuple(a) for a in s3["fold_assignments"]}
    selections = {tuple(s) for s in s3["selected_bands"]}
    assert len(assignments) > 1  # folds are regenerated per permutation
    assert len(selections) > 1  # selection is rerun and varies
    assert s3["null"].shape == (25,)
    again = permutation_test(cube, protocol, 0.9, permutations=25, seed=12345)
    assert np.array_equal(s3["null"], again["null"])


# ------------------------------------------------------------------ decision rules


@pytest.mark.parametrize(
    ("v1_lo", "delta", "delta_ci", "p", "outcome"),
    [
        (0.70, 0.20, (0.05, 0.30), 0.01, "supported"),
        (0.70, 0.20, (0.05, 0.30), 0.20, "inconclusive"),
        (0.55, 0.10, (0.02, 0.20), 0.01, "p3_only"),
        (0.70, 0.10, (-0.02, 0.20), 0.01, "p1_only"),
        (0.55, 0.05, (-0.05, 0.15), 0.01, "no_meaningful"),
        (0.40, -0.05, (-0.15, 0.05), 0.50, "negative"),
    ],
)
def test_decision_rules(
    v1_lo: float, delta: float, delta_ci: tuple[float, float], p: float, outcome: str
) -> None:
    d = decide(v1_ci_low=v1_lo, c0_ba=0.60, delta_ba=delta, delta_ci=delta_ci, p_value=p,
               alpha=0.05)  # fmt: skip
    assert d["outcome"] == outcome
    assert d["H1_supported"] == (outcome == "supported")
    if outcome == "p3_only":
        assert "ΔBA = 0.100 [0.020, 0.200]" in d["conclusion"]


def test_p2_threshold_is_inclusive() -> None:
    d = decide(v1_ci_low=0.7, c0_ba=0.6, delta_ba=0.2, delta_ci=(0.1, 0.3), p_value=0.05,
               alpha=0.05)  # fmt: skip
    assert d["P2"]


def test_R1_reproducible_band() -> None:
    same = [(1000, 3000)] * 4 + [(20000, 22000)]
    assert reproducible_band(same)["R1"]
    overlapping = [(1000, 3000), (2000, 4000), (1000, 3000), (1000, 5000), (1000, 3000)]
    r = reproducible_band(overlapping)
    assert r["modal_band_hz"] == [1000, 3000]
    assert r["folds_overlapping"] == 5  # (2, 4) overlaps by 1 kHz = 50 % of 2 kHz
    scattered = [(1000, 3000), (5000, 7000), (9000, 11000), (1000, 3000), (20000, 22000)]
    assert not reproducible_band(scattered)["R1"]


# ------------------------------------------------------------------ whole run (L9, L10)


@pytest.fixture(scope="module")
def full_cube(protocol: FrozenProtocol) -> BandCube:
    return toy_cube(protocol, conditions=(PRIMARY, *OTHER), segments=3)


@pytest.fixture(scope="module")
def results(full_cube: BandCube, protocol: FrozenProtocol) -> dict[str, Any]:
    return run_band_selection(full_cube, protocol, permutations=20)


def test_run_produces_every_arm_and_registered_seeds(results: dict[str, Any]) -> None:
    assert set(results["arms"]) == {"V1", "C0", "R0", "V1-45", "V2", "VG", "V1_delta0"}
    assert results["arms"]["V1"]["selected_bands_hz"] == [list(SIGNAL_BAND)] * 5
    assert set(results["arms"]["VG"]["per_condition"]) == {PRIMARY, *OTHER}
    assert "diagnosis" in results["arms"]["V1"]
    proto = results["protocol"]
    assert proto["S1"]["seed"] == 0
    assert proto["S1"]["replicates"] == 1000
    assert (proto["S2"]["seed"], proto["S2"]["replicates"]) == (0, 10000)
    assert proto["S3"] == {"seed": 12345, "permutations_registered": 9999}
    assert proto["deviations"] == ["S3 run with 20 permutations instead of the registered 9999"]


def test_L10_results_record_hashes_code_and_environment(
    results: dict[str, Any], full_cube: BandCube, protocol: FrozenProtocol
) -> None:
    assert results["protocol"]["config_sha256"] == protocol.config_sha256
    assert results["protocol"]["amendment_sha256"] == protocol.amendment_sha256
    assert results["data"]["cube_sha256"] == full_cube.sha256()
    assert results["code"]["commit"]
    assert set(results["environment"]) >= {"python", "numpy", "scipy", "pandas"}


def test_L9_run_log_holds_phases_only(
    full_cube: BandCube, protocol: FrozenProtocol, capsys: pytest.CaptureFixture[str]
) -> None:
    log = RunLog()
    run_band_selection(full_cube, protocol, permutations=3, log=log)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""
    events = [e["event"] for e in log.entries]
    assert events[0] == "run started"
    assert events[-1] == "run finished"
    assert set(events) <= set(LOG_EVENTS)
    with pytest.raises(ValueError, match="phase events"):
        log("V1 balanced accuracy 0.81")


def test_determinism(full_cube: BandCube, protocol: FrozenProtocol) -> None:
    def strip(r: dict[str, Any]) -> str:
        public = {k: v for k, v in r.items() if k not in ("_arrays", "run_log")}
        return json.dumps(public, sort_keys=True, default=str)

    a = run_band_selection(full_cube, protocol, permutations=10)
    b = run_band_selection(full_cube, protocol, permutations=10)
    assert strip(a) == strip(b)
    assert np.array_equal(a["_arrays"]["s3_null"], b["_arrays"]["s3_null"])
    assert np.array_equal(a["_arrays"]["s2_distribution"], b["_arrays"]["s2_distribution"])


def test_primary_only_cube_skips_R0_and_VG(cube: BandCube, protocol: FrozenProtocol) -> None:
    r = run_band_selection(cube, protocol, permutations=2)
    assert r["skipped_arms"] == ["R0", "VG"]
    assert "R0" not in r["arms"]


def test_write_results_and_refuse_overwrite(
    tmp_path: Path, results: dict[str, Any], full_cube: BandCube
) -> None:
    paths = write_results(results, full_cube, tmp_path / "out")
    for path in paths.values():
        assert path.is_file()
    saved = json.loads(paths["results.json"].read_text(encoding="utf-8"))
    assert "_arrays" not in saved
    assert saved["decision"]["conclusion"] == results["decision"]["conclusion"]
    report = paths["report.md"].read_text(encoding="utf-8")
    assert results["decision"]["conclusion"] in report
    assert "Deviation from the registered protocol" in report
    preds = pd.read_csv(paths["outer_predictions.csv"])
    assert {"pred_V1", "pred_C0", "pred_R0", "diag_V1"} <= set(preds.columns)
    assert len(pd.read_csv(paths["s2_replicates.csv"])) == 10000
    assert len(pd.read_csv(paths["permutation_null.csv"])) == 20
    with pytest.raises(FileExistsError):
        write_results(results, full_cube, tmp_path / "out")


# ------------------------------------------------------------------ gate G3 and CLI


def test_gate_G3_checks_folds_and_stops_the_run(protocol: FrozenProtocol) -> None:
    cube = toy_cube(protocol, bearings=_paderborn_bearings(), conditions=(PRIMARY, *OTHER),
                    segments=2)  # fmt: skip
    g3 = check_gate_g3(cube, protocol)
    assert g3["folds_match"]
    assert not g3["R0_match"]  # toy numbers cannot reproduce the stored v0.4 value
    assert not g3["passed"]
    log = RunLog()
    with pytest.raises(RuntimeError, match="gate G3 failed"):
        run_band_selection(cube, protocol, permutations=2, require_g3=True, log=log)
    assert "arms started" not in [e["event"] for e in log.entries]


def test_cli_g3_only_and_no_overwrite(tmp_path: Path, protocol: FrozenProtocol) -> None:
    cube = toy_cube(protocol, bearings=_paderborn_bearings(), conditions=(PRIMARY, *OTHER),
                    segments=2)  # fmt: skip
    cube.save(tmp_path / "cube")
    code = main(["bandselect", str(tmp_path / "cube"), "--config", str(CONFIG), "--g3-only"])
    assert code == 1  # folds match, R0 does not: gate fails, nothing else is computed
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "results.json").write_text("{}")
    with pytest.raises(SystemExit):
        main(["bandselect", str(tmp_path / "cube"), "--config", str(CONFIG),
              "--out", str(tmp_path / "out")])  # fmt: skip


# ------------------------------------------------------------------ synthetic controls


def test_synthetic_control_smoke(protocol: FrozenProtocol) -> None:
    """Harness check only (2 segments per machine); the gates use the registered sizes."""
    cube = synthetic_cube(protocol, resonance_hz=3000, segments_per_machine=2)
    assert cube.n_segments == 30
    assert set(cube.meta["synthetic"]) == {True}
    r = run_band_selection(cube, protocol, permutations=5)
    assert r["synthetic"]
    g4 = evaluate_g4(r, protocol, "G4a")
    assert set(g4) == {"gate", "folds_meeting_condition", "delta_ba", "S2_ci95", "passed"}
    healthy = synthetic_cube(protocol, resonance_hz=3000, segments_per_machine=1,
                             all_healthy=True, bands=(D0, (1000, 3000)))  # fmt: skip
    assert sorted(healthy.meta["label"].value_counts().tolist()) == [5, 5, 5]
    assert evaluate_g5([0.5] * 17 + [0.01] * 3, protocol)["passed"]
    assert not evaluate_g5([0.5] * 16 + [0.01] * 4, protocol)["passed"]


# ---------------------------------------------------------- real-data steps (invented files)


@pytest.fixture(scope="module")
def invented_real3(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One invented 4 s file per real3 bearing at 900 rpm, plus one at 1 500 rpm.

    Not Paderborn data: see ``tests/paderborn_fixtures.py``.
    """
    from paderborn_fixtures import write_mat

    root = tmp_path_factory.mktemp("invented_real3")
    for i, bearing in enumerate(_paderborn_bearings()):
        write_mat(root / bearing / f"{PRIMARY}_{bearing}_1.mat", seed=i, duration=4.0)
        write_mat(root / bearing / f"N15_M07_F10_{bearing}_1.mat", seed=50 + i, duration=4.0)
    write_mat(root / "K001" / f"{PRIMARY}_K001_2.mat", seed=99, duration=4.6)  # rejected
    return root


def test_gate_G2_reports_each_check(invented_real3: Path, protocol: FrozenProtocol) -> None:
    from pumpguard.bandselect import check_gate_g2

    g2 = check_gate_g2(invented_real3, protocol)
    checks = g2["checks"]
    assert checks["files"]["observed"] == 16
    assert not checks["files"]["passed"]  # 16 invented files, 300 registered
    assert checks["sample_ratio"]["passed"]
    assert checks["sample_ratio"]["min"] == checks["sample_ratio"]["max"] == 16.0
    assert checks["vibration_length"]["files_failing"] == [f"{PRIMARY}_K001_2.mat"]  # 4.6 s
    assert checks["short_files"]["observed"] == []
    assert g2["criteria"] == "amendment 2"
    # The archive hash was never an amendment 2 criterion: it is in the provenance report.
    assert "archive_verification_file" not in checks
    assert g2["provenance"]["is_gate"] is False
    assert g2["provenance"]["copy_in_data_folder"] is False
    assert not g2["passed"]


def test_paderborn_cube_d0_and_gate_G3_folds(
    invented_real3: Path, protocol: FrozenProtocol
) -> None:
    from pumpguard.bandselect import build_paderborn_cube

    cube, report = build_paderborn_cube(
        invented_real3, protocol, bands=[D0], conditions=[PRIMARY, "N15_M07_F10"],
        v04_provenance=REPO / "docs/results/paderborn-real3/feature_table_provenance.json",
    )  # fmt: skip
    assert report["n_files_selected"] == 31
    assert [f["file"] for f in report["failures"]] == [f"{PRIMARY}_K001_2.mat"]
    assert report["n_segments"] == 30 * 4
    assert not report["v04_comparison"]["match"]  # invented files, not the v0.4 set
    assert cube.bands == (D0,)
    first = cube.meta.iloc[0]
    assert first["sample_id"].endswith("-s00")
    assert first["rpm_source"] == "measured_speed_channel"
    g3 = check_gate_g3(cube, protocol)
    assert g3["folds_match"]  # the fold assignment depends on bearing codes and labels only


def test_cli_paderborn_g2_and_cube(invented_real3: Path, tmp_path: Path) -> None:
    g2_out = tmp_path / "gate_G2.json"
    assert main(["paderborn", "g2", str(invented_real3), "--config", str(CONFIG),
                 "--out", str(g2_out)]) == 1  # fmt: skip
    assert not json.loads(g2_out.read_text())["passed"]
    cube_dir = tmp_path / "cube_d0"
    assert (
        main(
            [
                "paderborn",
                "cube",
                str(invented_real3),
                "--config",
                str(CONFIG),
                "--out",
                str(cube_dir),
            ]
        )
        == 1
    )  # fmt: skip  (invented set != v0.4 set)
    assert (cube_dir / "cube_report.json").is_file()
    assert BandCube.load(cube_dir).bands == (D0,)
    code = main(["bandselect", str(cube_dir), "--config", str(CONFIG), "--g3-only",
                 "--out", str(tmp_path / "g3")])  # fmt: skip
    assert code == 1
    assert json.loads((tmp_path / "g3" / "gate_G3.json").read_text())["folds_match"]


# ------------------------------------------------- gate G2 under amendment 2.1 (draft)

AMENDMENT_21 = REPO / "docs/protocol/amendment-v0.5.1-config.json"
AMENDMENT_21_MD = REPO / "docs/protocol/amendment-v0.5.1-g2-recording-length.md"


def _draft_copy(tmp_path: Path) -> Path:
    """A DRAFT copy of the amendment 2.1 config, laid out like the repository."""
    folder = tmp_path / "draft_repo" / "docs" / "protocol"
    folder.mkdir(parents=True)
    shutil.copy(AMENDMENT_21_MD, folder / AMENDMENT_21_MD.name)
    cfg = json.loads(AMENDMENT_21.read_text())
    cfg["protocol_status"] = "DRAFT"
    path = folder / AMENDMENT_21.name
    path.write_text(json.dumps(cfg))
    return path


def test_amendment_21_is_frozen_and_hash_verified(protocol: FrozenProtocol) -> None:
    from pumpguard.bandselect import load_g2_amendment

    frozen = load_g2_amendment(base=protocol)  # freeze record and CHANGELOG checked
    assert not frozen.draft
    assert frozen.config["frozen_on"] == "2026-12-10"


@pytest.fixture(scope="module")
def invented_two_systems(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Invented 900 rpm files; one has a 4.2 s 64 kHz recording and 4.0 s 4 kHz channels.

    That is the pattern seen in 33 real files (amendment 2.1 section 1). Not Paderborn data.
    """
    from paderborn_fixtures import write_mat

    root = tmp_path_factory.mktemp("invented_two_systems")
    f_el = 4 * 900.0 * 0.995 / 60.0  # fixture speed channel is centred on 0.995 x nominal
    for i, bearing in enumerate(list(_paderborn_bearings())[:3]):
        write_mat(root / bearing / f"{PRIMARY}_{bearing}_1.mat", seed=i, duration=4.0,
                  current_line_hz=f_el)  # fmt: skip
    write_mat(root / "K001" / f"{PRIMARY}_K001_2.mat", seed=7, duration=4.2, mech_duration=4.0,
              current_line_hz=f_el)  # fmt: skip
    return root


def test_amendment_21_loader_refuses_draft_and_foreign_base(
    protocol: FrozenProtocol, tmp_path: Path
) -> None:
    from pumpguard.bandselect import FrozenConfigError, load_g2_amendment

    draft_path = _draft_copy(tmp_path)
    with pytest.raises(FrozenConfigError, match="not FROZEN"):
        load_g2_amendment(draft_path, base=protocol)
    draft = load_g2_amendment(draft_path, base=protocol, allow_draft=True)
    assert draft.draft
    assert draft.number == "2.1"
    assert draft.g2["four_khz_expected_samples"] == 16000
    cfg = json.loads(draft_path.read_text())
    cfg["base_config_sha256"] = "0" * 64
    other = tmp_path / "docs/protocol/a.json"
    other.parent.mkdir(parents=True)
    other.write_text(json.dumps(cfg))
    with pytest.raises(FrozenConfigError, match="base_config_sha256"):
        load_g2_amendment(other, base=protocol, allow_draft=True, repo_root=REPO)


def test_amendment_21_loader_checks_freeze_record(protocol: FrozenProtocol, tmp_path: Path) -> None:
    """A FROZEN amendment loads only if its hashes match the freeze record and CHANGELOG."""
    import hashlib

    from pumpguard.bandselect import FrozenConfigError, load_g2_amendment

    cfg = json.loads(AMENDMENT_21.read_text())
    cfg["protocol_status"] = "FROZEN"
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(cfg))
    cfg_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    md_sha = hashlib.sha256((REPO / cfg["amendment"]).read_bytes()).hexdigest()
    record = tmp_path / "record.json"
    changelog = tmp_path / "CHANGELOG.md"
    record.write_text(json.dumps({"protocol_status": "FROZEN", "config": {"sha256": cfg_sha},
                                  "amendment": {"sha256": md_sha}}))  # fmt: skip
    changelog.write_text(f"{cfg_sha}\n{md_sha}\n")
    frozen = load_g2_amendment(path, base=protocol, freeze_record=record, changelog=changelog,
                               repo_root=REPO)  # fmt: skip
    assert not frozen.draft
    changelog.write_text(f"{md_sha}\n")
    with pytest.raises(FrozenConfigError, match="not recorded in CHANGELOG"):
        load_g2_amendment(path, base=protocol, freeze_record=record, changelog=changelog,
                          repo_root=REPO)  # fmt: skip


def test_gate_G2_amendment_21_replaces_ratio_rule(
    invented_two_systems: Path, protocol: FrozenProtocol, tmp_path: Path
) -> None:
    from pumpguard.bandselect import check_gate_g2, load_g2_amendment

    long_file = f"{PRIMARY}_K001_2.mat"
    old = check_gate_g2(invented_two_systems, protocol)
    assert old["checks"]["sample_ratio"]["files_failing"] == [long_file]  # 16.8, not 16
    amendment = load_g2_amendment(base=protocol)
    new = check_gate_g2(invented_two_systems, protocol, amendment=amendment)
    checks = new["checks"]
    assert "sample_ratio" not in checks
    assert checks["four_khz_length"]["criterion"] == "G2.3"
    assert checks["four_khz_length"]["passed"]
    assert checks["four_khz_length"]["min_samples"] == checks["four_khz_length"]["max_samples"]
    assert checks["same_length_64khz"]["passed"]
    assert checks["vibration_length"]["passed"]  # 4.2 s is within 10 % of 4 s
    assert not checks["files"]["passed"]  # 4 invented files, 300 registered
    assert not new["criteria_met"]
    assert new["passed"] is False
    assert "status" not in new
    assert new["criteria"] == "amendment 2.1"
    assert new["amendment_config_sha256"] == amendment.config_sha256
    draft = load_g2_amendment(_draft_copy(tmp_path), base=protocol, allow_draft=True)
    labelled = check_gate_g2(invented_two_systems, protocol, amendment=draft)
    assert labelled["status"] == "DRAFT, not a gate result"
    assert labelled["passed"] is None
    # Evidence only: implied rate from the invented current line is 64 kHz.
    fs = [r["implied_fs_hz"] for r in new["per_file"]]
    assert all(abs(x - 64_000) < 64 for x in fs)
    assert new["implied_sampling_rate"]["is_criterion"] is False


def test_gate_G2_amendment_21_catches_unequal_channels(
    protocol: FrozenProtocol, tmp_path: Path
) -> None:
    from paderborn_fixtures import write_mat
    from pumpguard.bandselect import check_gate_g2, load_g2_amendment

    write_mat(
        tmp_path / "K001" / f"{PRIMARY}_K001_1.mat", seed=1, duration=4.0, mech_duration=3.9
    )  # fmt: skip  (16 000 - 2.5 %)
    amendment = load_g2_amendment(base=protocol)
    checks = check_gate_g2(tmp_path, protocol, amendment=amendment)["checks"]
    assert checks["four_khz_length"]["files_failing"] == [f"{PRIMARY}_K001_1.mat"]
    assert checks["four_khz_length"]["files_unequal"] == []


def test_provenance_report_compares_inventory_and_copy(tmp_path: Path) -> None:
    from pumpguard.bandselect import provenance_report

    frozen = REPO / "docs/results/paderborn-real3/paderborn_verification.json"
    (tmp_path / "paderborn_verification.json").write_text("{}")
    report = provenance_report(tmp_path, frozen_verification=frozen)
    assert report["is_gate"] is False
    assert report["local_inventory_complete"] is False
    assert report["local_inventory_equals_frozen"] is False
    assert report["copy_in_data_folder"] is True
    assert report["copy_in_data_folder_sha256"] != report["frozen_verification_sha256"]


def test_cli_paderborn_g2_amendment_draft(
    invented_two_systems: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "gate_G2_draft.json"
    draft_path = _draft_copy(tmp_path)
    with pytest.raises(SystemExit):
        main(["paderborn", "g2", str(invented_two_systems), "--config", str(CONFIG),
              "--amendment", str(draft_path), "--out", str(out)])  # fmt: skip
    code = main(["paderborn", "g2", str(invented_two_systems), "--config", str(CONFIG),
                 "--amendment", str(draft_path), "--allow-draft", "--out", str(out)])  # fmt: skip
    assert code == 1  # 4 files, not 300
    result = json.loads(out.read_text())
    assert result["status"] == "DRAFT, not a gate result"
    assert result["passed"] is None
    assert "not FROZEN" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["paderborn", "g2", str(invented_two_systems), "--config", str(CONFIG),
              "--out", str(out)])  # fmt: skip


def test_cli_paderborn_g2_amendment_frozen(invented_two_systems: Path, tmp_path: Path) -> None:
    out = tmp_path / "gate_G2_v051.json"
    code = main(["paderborn", "g2", str(invented_two_systems), "--config", str(CONFIG),
                 "--amendment", str(AMENDMENT_21), "--out", str(out)])  # fmt: skip
    assert code == 1  # 4 invented files, not 300
    result = json.loads(out.read_text())
    assert result["criteria"] == "amendment 2.1"
    assert result["passed"] is False
