"""Real-data steps of amendment 2 that read Paderborn files: gate G2 and the feature cube.

Both need the project owner's approval before they are run on real files (amendment
section 13; decisions D-13 and D-14). Neither computes any V1 outcome:

* :func:`check_gate_g2` counts files, samples and segments at the primary condition and
  compares them with the registered values (section 13, G2). It reads sample counts and
  file metadata only, no labels beyond the bearing code in the file name.
* :func:`build_paderborn_cube` segments every ``real3`` recording exactly as the v0.4
  ``build_feature_table`` did (same reader, same duration check, same 1 s segments,
  measured speed) and computes the band features. For gate G3 it is called with D0 only;
  the 45-band cube for G6 is built only after G6 is approved.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..bearings import BearingGeometry
from ..datasets.paderborn import (
    OPERATING_CONDITIONS,
    TASKS,
    PaderbornError,
    _channels,
    read_measurement,
    scan,
)
from ._config import Band, FrozenProtocol
from ._features import BandCube, band_feature_cube

__all__ = ["V04_PROVENANCE", "build_paderborn_cube", "check_gate_g2"]

#: Stored v0.4 feature-table provenance (one of the four hashed evidence files).
V04_PROVENANCE = "docs/results/paderborn-real3/feature_table_provenance.json"
_FOUR_KHZ = ("force", "torque", "speed")
_VERIFICATION = "paderborn_verification.json"


def _selected(root: Path, protocol: FrozenProtocol, conditions: Sequence[str]) -> pd.DataFrame:
    index, _ = scan(root)
    spec = TASKS[str(protocol.config["task"])]
    keep = index["bearing"].isin(spec.bearings) & index["operating_condition"].isin(conditions)
    return index[keep]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_gate_g2(
    root: str | Path,
    protocol: FrozenProtocol,
    *,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Gate G2 on the files at the primary condition (amendment section 13, config ``gates.G2``).

    Checks, each reported separately:

    * number of files equals ``files_N09`` (300) and 1 s segments equal ``segments_N09`` (1 196);
    * every file's vibration samples divided by the samples of each 4 kHz channel (force,
      torque, speed) is 16 within ``ratio_tolerance`` (0.1 %);
    * every vibration length is within ``vibration_length_tolerance`` (10 %) of 4 s;
    * the files below ``short_file_threshold_samples`` are exactly the four registered ones;
    * the archive-verification file in ``root``, if present, has the SHA-256 recorded in
      the frozen config (it is the file the v0.4 evidence was built from).
    """
    base = Path(root)
    g2 = protocol.gate("G2")
    fs = protocol.fs_hz
    seg = int(round(float(protocol.config["segment_seconds"]) * fs))
    nominal = float(g2["nominal_seconds"]) * fs
    files = _selected(base, protocol, [protocol.primary_condition])
    rows: list[dict[str, Any]] = []
    for i, item in enumerate(files.itertuples(index=False), start=1):
        if progress is not None:
            progress(i, len(files), item.source_file)
        ch = _channels(Path(item.path))
        n_vib = int(np.asarray(ch["vibration_1"]["Data"]).size) if "vibration_1" in ch else 0
        ratios = {
            name: n_vib / int(np.asarray(ch[name]["Data"]).size) if name in ch else float("nan")
            for name in _FOUR_KHZ
        }
        rows.append(
            {
                "file": Path(item.source_file).name,
                "bearing": item.bearing,
                "vibration_samples": n_vib,
                "segments": n_vib // seg,
                **{f"ratio_{k}": v for k, v in ratios.items()},
            }
        )
    table = pd.DataFrame(rows)
    target = float(g2["sample_ratio_vib_to_4khz"])
    tol = float(g2["ratio_tolerance"])
    ratio_cols = [f"ratio_{k}" for k in _FOUR_KHZ]
    ratio_ok = (
        table[ratio_cols].apply(lambda c: (c - target).abs() <= tol * target).all(axis=1)
        if len(table)
        else pd.Series(dtype=bool)
    )
    length_ok = (table["vibration_samples"] - nominal).abs() <= float(
        g2["vibration_length_tolerance"]
    ) * nominal if len(table) else pd.Series(dtype=bool)  # fmt: skip
    short = sorted(
        Path(f).stem
        for f in table.loc[
            table["vibration_samples"] < int(g2["short_file_threshold_samples"]), "file"
        ]
    ) if len(table) else []  # fmt: skip
    checks: dict[str, dict[str, Any]] = {
        "files": {"observed": len(table), "expected": int(g2["files_N09"])},
        "segments": {
            "observed": int(table["segments"].sum()) if len(table) else 0,
            "expected": int(g2["segments_N09"]),
        },
        "sample_ratio": {
            "files_failing": table.loc[~ratio_ok, "file"].tolist() if len(table) else [],
            "min": float(table[ratio_cols].min().min()) if len(table) else None,
            "max": float(table[ratio_cols].max().max()) if len(table) else None,
            "expected": target,
            "tolerance": tol,
        },
        "vibration_length": {
            "files_failing": table.loc[~length_ok, "file"].tolist() if len(table) else [],
            "min_samples": int(table["vibration_samples"].min()) if len(table) else None,
            "max_samples": int(table["vibration_samples"].max()) if len(table) else None,
        },
        "short_files": {"observed": short, "expected": sorted(g2["short_files_N09"])},
    }
    checks["files"]["passed"] = checks["files"]["observed"] == checks["files"]["expected"]
    checks["segments"]["passed"] = checks["segments"]["observed"] == checks["segments"]["expected"]
    checks["sample_ratio"]["passed"] = (
        bool(len(table)) and not checks["sample_ratio"]["files_failing"]
    )
    checks["vibration_length"]["passed"] = (
        bool(len(table)) and not checks["vibration_length"]["files_failing"]
    )
    checks["short_files"]["passed"] = short == sorted(g2["short_files_N09"])

    verification = base / _VERIFICATION
    expected_sha = protocol.config["evidence_sha256"][_VERIFICATION]
    if verification.is_file():
        observed = _sha256(verification)
        checks["archive_verification_file"] = {
            "observed_sha256": observed,
            "expected_sha256": expected_sha,
            "passed": observed == expected_sha,
        }
    else:
        checks["archive_verification_file"] = {
            "observed_sha256": None,
            "expected_sha256": expected_sha,
            "passed": False,
            "note": f"{_VERIFICATION} not found in the data folder",
        }
    return {
        "gate": "G2",
        "condition": protocol.primary_condition,
        "checks": checks,
        "passed": all(c["passed"] for c in checks.values()),
        "per_file": rows,
    }


def build_paderborn_cube(
    root: str | Path,
    protocol: FrozenProtocol,
    *,
    bands: Sequence[Band],
    conditions: Sequence[str] | None = None,
    v04_provenance: str | Path | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> tuple[BandCube, dict[str, Any]]:
    """Band-feature cube of the ``real3`` recordings, segmented exactly as v0.4.

    Files that the v0.4 reader rejects (duration outside 4 s ± 10 %) are skipped and
    listed, as v0.4 did. The report compares file and segment counts and the rejected
    files with the stored v0.4 provenance when ``v04_provenance`` is given.
    """
    base = Path(root)
    conds = sorted(conditions) if conditions is not None else sorted(OPERATING_CONDITIONS)
    geometry = BearingGeometry.from_preset(protocol.bearing_geometry)
    seg_len = int(round(float(protocol.config["segment_seconds"]) * protocol.fs_hz))
    files = _selected(base, protocol, conds)
    meta: list[dict[str, Any]] = []
    parts: list[tuple[np.ndarray[Any, Any], ...]] = []
    failures: list[dict[str, str]] = []
    for i, item in enumerate(files.itertuples(index=False), start=1):
        if progress is not None:
            progress(i, len(files), item.source_file)
        try:
            meas = read_measurement(
                item.path, str(protocol.config["channel"]), root=base, expected_duration_s=4.0
            )
        except PaderbornError as exc:
            failures.append({"file": Path(item.source_file).name, "error": str(exc)})
            continue
        if meas.fs != protocol.fs_hz:
            raise ValueError(f"{item.source_file}: fs {meas.fs} differs from {protocol.fs_hz}")
        prov = meas.provenance
        n_seg = meas.x.size // seg_len
        segments = [meas.x[k * seg_len : (k + 1) * seg_len] for k in range(n_seg)]
        rpm = np.full(n_seg, float(prov["rpm"]))
        parts.append(band_feature_cube(segments, meas.fs, rpm, list(bands), geometry))
        for k in range(n_seg):
            meta.append(
                {
                    "sample_id": f"{prov['acquisition_id']}-s{k:02d}",
                    "group_id": prov["group_id"],
                    "label": prov["label"],
                    "operating_condition": prov["operating_condition"],
                    "rpm": float(prov["rpm"]),
                    "rpm_source": prov["rpm_source"],
                    "source_file": Path(prov["source_file"]).as_posix(),
                    "segment_index": k,
                    "synthetic": False,
                }
            )
    if not parts:
        raise ValueError(f"no usable real3 recordings under {base}")
    cube = BandCube(
        bands=tuple((int(b[0]), int(b[1])) for b in bands),
        bpfo=np.concatenate([p[0] for p in parts], axis=1),
        bpfi=np.concatenate([p[1] for p in parts], axis=1),
        sk=np.concatenate([p[2] for p in parts], axis=1),
        meta=pd.DataFrame(meta),
    )
    report: dict[str, Any] = {
        "conditions": conds,
        "n_files_selected": len(files),
        "n_files_used": len(files) - len(failures),
        "n_segments": cube.n_segments,
        "failures": failures,
        "bands": [list(b) for b in cube.bands],
        "cube_sha256": cube.sha256(),
    }
    if v04_provenance is not None:
        v04 = json.loads(Path(v04_provenance).read_text(encoding="utf-8"))
        v04_failed = sorted(Path(f["file"].replace("\\", "/")).name for f in v04["failures"])
        mine = sorted(f["file"] for f in failures)
        report["v04_comparison"] = {
            "n_files_used": [report["n_files_used"], v04["n_files_used"]],
            "n_segments": [report["n_segments"], v04["n_segments"]],
            "rejected_files": [mine, v04_failed],
            "conditions": [sorted(conds), sorted(v04["conditions"])],
            "match": (
                report["n_files_used"] == v04["n_files_used"]
                and report["n_segments"] == v04["n_segments"]
                and mine == v04_failed
                and sorted(conds) == sorted(v04["conditions"])
            ),
        }
    return cube, report
