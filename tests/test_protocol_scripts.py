"""Read-only post-G6 scripts (amendment 2 section 9.4 diagnostic, C0 threshold check).

Runs on INVENTED fixture files and an invented cube; no Paderborn data.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from pumpguard.bandselect import (
    D0,
    BandCube,
    build_paderborn_cube,
    load_frozen_protocol,
    segment_band_features,
)
from pumpguard.bearings import BearingGeometry
from pumpguard.datasets.paderborn import read_measurement

sys.path.insert(0, str(Path(__file__).parent))
from paderborn_fixtures import write_mat  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "protocol"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_diagnostic_94_reproduces_cube_features_and_resolutions(tmp_path: Path) -> None:
    diag = _load("diagnostic_94")
    for i, bearing in enumerate(("K001", "KA04", "KI04")):
        path = tmp_path / "data" / bearing / f"N09_M07_F10_{bearing}_1.mat"
        write_mat(path, seed=i, duration=4.0)
    out = tmp_path / "out"
    config = diag.REPO / "docs/protocol/amendment-v0.5-config.json"
    bands = diag.bands_to_check(diag.G6 / "selected_bands.csv")
    cube, _ = build_paderborn_cube(
        tmp_path / "data", load_frozen_protocol(config), bands=bands, conditions=["N09_M07_F10"]
    )
    cube.save(tmp_path / "cube")
    report = diag.run(
        tmp_path / "data", out, diag.G6 / "selected_bands.csv", config, tmp_path / "cube"
    )
    cross = report["cube_cross_check"]
    assert cross["all_close"]
    assert cross["n_values_compared"] == 2 * cross["n_segment_rows"]
    assert report["n_files_used"] == 3
    assert report["bands"][0] == list(D0)
    records = pd.read_csv(out / "diagnostic_94_records.csv")
    assert set(records["resolution"]) == {"segment_1s", "record_4s"}
    assert records.groupby("resolution")["bin_hz"].first().to_dict() == {
        "record_4s": 0.25,
        "segment_1s": 1.0,
    }
    # 1 s segment values in D0 equal the feature cube's values (same envelope steps)
    path = next((tmp_path / "data" / "KA04").glob("*.mat"))
    meas = read_measurement(path, "vibration_1", expected_duration_s=None)
    geometry = BearingGeometry.from_preset("6203")
    bpfo, bpfi, _ = segment_band_features(
        meas.x[:64_000], meas.fs, meas.provenance["rpm"], D0, geometry
    )
    row = records[
        records["source_file"].str.contains("KA04")
        & records["is_D0"]
        & (records["segment_index"] == 0)
    ].iloc[0]
    assert row["bpfo_rule_peak_norm"] == pytest.approx(bpfo, rel=1e-12)
    assert row["bpfi_rule_peak_norm"] == pytest.approx(bpfi, rel=1e-12)
    summary = pd.read_csv(out / "diagnostic_94_summary.csv")
    assert {"healthy", "outer", "inner"} <= set(summary["label"])
    assert summary["share_h3_in_rule_window"].eq(1.0).all()  # 0.81 Hz < window half-width
    meta = json.loads((out / "diagnostic_94.json").read_text())
    assert "No decision depends on it" in meta["label"]
    report = _load("post_g6_report")
    assert report.main(["--diag", str(out), "--out", str(tmp_path / "rep")]) == 0
    table = (tmp_path / "rep" / "diagnostic_94.md").read_text(encoding="utf-8")
    assert "No decision depends on it" in table
    assert "| record_4s | 6.4-25.6 kHz | healthy | 1 |" in table
    assert (tmp_path / "rep" / "fig9_diagnostic_94.png").stat().st_size > 0


def test_c0_threshold_check_shares(tmp_path: Path) -> None:
    check = _load("c0_threshold_check")
    rows = [
        {"sample_id": f"{b}-{cond}-{k}", "group_id": b, "label": lab, "operating_condition": cond}
        for b, lab in (("K001", "healthy"), ("KA16", "outer"))
        for cond in ("N09_M07_F10", "N15_M01_F10")
        for k in range(4)
    ]
    meta = pd.DataFrame(rows)
    score = np.array([1, 2, 3, 4, 50, 50, 50, 50, 5, 6, 7, 20, 50, 50, 50, 50], dtype=float)
    zeros = np.zeros((1, len(meta)))
    cube = BandCube(bands=(D0,), bpfo=score[None, :], bpfi=zeros, sk=zeros, meta=meta)
    thresholds = pd.DataFrame({"fold": [0, 1], "threshold": [2.5, 6.5]})
    table = check.check(cube, thresholds)
    g6 = tmp_path / "g6"
    g6.mkdir()
    (g6 / "results.json").write_text(json.dumps({"outer_folds": {"0": ["K001"], "1": ["KA16"]}}))
    n09 = meta["operating_condition"] == "N09_M07_F10"
    preds = meta[n09].assign(
        pred_C0=np.where(
            score[n09.to_numpy()] > np.where(meta[n09].group_id == "K001", 2.5, 6.5),
            "damaged",
            "healthy",
        )
    )
    preds.to_csv(g6 / "outer_predictions.csv", index=False)
    consistency = check.self_consistency(table, thresholds, g6)
    assert consistency["consistent"].all()
    preds.loc[preds.index[0], "pred_C0"] = "damaged"  # break one G6 outcome
    preds.to_csv(g6 / "outer_predictions.csv", index=False)
    assert not check.self_consistency(table, thresholds, g6)["consistent"].all()
    table = table.set_index("bearing")
    assert table.loc["K001", "n_segments"] == 4  # 900 rpm rows only
    assert table.loc["K001", "share_above_fold0_2.50"] == 0.5
    assert table.loc["KA16", "share_above_fold1_6.50"] == 0.5
    assert table.loc["KA16", "max"] == 20.0
