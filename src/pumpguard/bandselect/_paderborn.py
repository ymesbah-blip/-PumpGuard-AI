"""Real-data steps of amendment 2 that read Paderborn files: gate G2 and the feature cube.

Both need the project owner's approval before they are run on real files (amendment
section 13; decisions D-13 and D-14). Neither computes any V1 outcome:

* :func:`check_gate_g2` counts files, samples and segments at the primary condition and
  compares them with the registered values (section 13, G2, or amendment 2.1). It reads
  sample counts, the speed channel and one phase current (for the implied sampling rate,
  reported as evidence only); no labels beyond the bearing code in the file name.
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
from ._config import Band, FrozenProtocol, G2Amendment
from ._features import BandCube, band_feature_cube

__all__ = ["V04_PROVENANCE", "build_paderborn_cube", "check_gate_g2", "provenance_report"]

#: Stored v0.4 feature-table provenance (one of the four hashed evidence files).
V04_PROVENANCE = "docs/results/paderborn-real3/feature_table_provenance.json"
_FOUR_KHZ = ("force", "torque", "speed")
_SAME_64K = ("phase_current_1", "phase_current_2")
_VERIFICATION = "paderborn_verification.json"
#: Pole pairs of the KAt test-rig motor (Lessmeier et al., 2016, p. 7).
_POLE_PAIRS = 4


def _selected(root: Path, protocol: FrozenProtocol, conditions: Sequence[str]) -> pd.DataFrame:
    index, _ = scan(root)
    spec = TASKS[str(protocol.config["task"])]
    keep = index["bearing"].isin(spec.bearings) & index["operating_condition"].isin(conditions)
    return index[keep]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _spectral_line(x: np.ndarray[Any, Any], fs: float, f0: float, rel: float = 0.15) -> float:
    """Frequency of the largest spectral peak within ``f0 * (1 +/- rel)``.

    Hann window, zero padding to at least 8x the length, parabolic interpolation on
    the log magnitude. Same estimator as ``scripts/protocol/diagnose_g2.py``.
    """
    x = np.asarray(x, dtype=np.float64).ravel()
    if x.size < 16 or not np.isfinite(f0) or f0 <= 0:
        return float("nan")
    x = x - x.mean()
    nfft = 1 << int(np.ceil(np.log2(8 * x.size)))
    spec = np.abs(np.fft.rfft(x * np.hanning(x.size), nfft))
    freqs = np.fft.rfftfreq(nfft, 1 / fs)
    band = np.flatnonzero((freqs >= f0 * (1 - rel)) & (freqs <= f0 * (1 + rel)))
    if band.size < 3:
        return float("nan")
    i = int(band[np.argmax(spec[band])])
    if 0 < i < spec.size - 1:
        a, b, c = np.log(spec[i - 1 : i + 2] + 1e-300)
        denom = a - 2 * b + c
        offset = 0.5 * (a - c) / denom if denom != 0 else 0.0
        return float(freqs[i] + offset * (freqs[1] - freqs[0]))
    return float(freqs[i])


def _file_row(path: Path, name: str, bearing: str, fs: float, seg: int) -> dict[str, Any]:
    """Sample counts of every channel and the implied 64 kHz rate of one file."""
    ch = _channels(path)
    n = {k: int(np.asarray(v["Data"]).size) for k, v in ch.items()}
    n_vib = n.get("vibration_1", 0)
    row: dict[str, Any] = {
        "file": name,
        "bearing": bearing,
        "vibration_samples": n_vib,
        "segments": n_vib // seg,
        **{f"n_{k}": n.get(k) for k in ("vibration_1", *_FOUR_KHZ, *_SAME_64K)},
        **{f"ratio_{k}": n_vib / n[k] if n.get(k) else float("nan") for k in _FOUR_KHZ},
    }
    # Evidence only (amendment 2.1 section 3): implied sampling rate of the 64 kHz system
    # from the motor-current fundamental, f_el = pole_pairs * rpm / 60.
    speed = np.asarray(ch["speed"]["Data"], dtype=np.float64).ravel() if "speed" in ch else None
    finite = speed[np.isfinite(speed)] if speed is not None else np.array([])
    rpm = float(np.median(finite)) if finite.size else float("nan")
    f_el = _POLE_PAIRS * rpm / 60.0
    f_obs = (
        _spectral_line(np.asarray(ch["phase_current_1"]["Data"]), fs, f_el)
        if "phase_current_1" in ch
        else float("nan")
    )
    row["speed_rpm_median"] = rpm
    row["f_el_expected_hz"] = f_el
    row["f_el_observed_hz"] = f_obs
    row["implied_fs_hz"] = fs * f_el / f_obs if np.isfinite(f_obs) and f_obs > 0 else float("nan")
    return row


def _amendment2_checks(table: pd.DataFrame, g2: dict[str, Any]) -> dict[str, Any]:
    target = float(g2["sample_ratio_vib_to_4khz"])
    tol = float(g2["ratio_tolerance"])
    ratio_cols = [f"ratio_{k}" for k in _FOUR_KHZ]
    ratio_ok = table[ratio_cols].apply(lambda c: (c - target).abs() <= tol * target).all(axis=1)
    return {
        "sample_ratio": {
            "files_failing": table.loc[~ratio_ok, "file"].tolist(),
            "min": float(table[ratio_cols].min().min()),
            "max": float(table[ratio_cols].max().max()),
            "expected": target,
            "tolerance": tol,
            "passed": bool(ratio_ok.all()),
        }
    }


def _amendment21_checks(table: pd.DataFrame, g2: dict[str, Any]) -> dict[str, Any]:
    four = [f"n_{k}" for k in g2["four_khz_channels"]]
    expected = int(g2["four_khz_expected_samples"])
    tol = float(g2["four_khz_tolerance"])
    counts = table[four]
    equal = counts.notna().all(axis=1) & counts.nunique(axis=1).eq(1)
    within = counts.apply(lambda c: (c - expected).abs() <= tol * expected).all(axis=1)
    ok_4k = equal & within
    same = [f"n_{k}" for k in g2["same_length_channels"]]
    lengths = table[same]
    ok_64k = lengths.notna().all(axis=1) & lengths.nunique(axis=1).eq(1)
    return {
        "four_khz_length": {
            "criterion": "G2.3",
            "channels": list(g2["four_khz_channels"]),
            "files_failing": table.loc[~ok_4k, "file"].tolist(),
            "files_unequal": table.loc[~equal, "file"].tolist(),
            "min_samples": int(counts.min().min()),
            "max_samples": int(counts.max().max()),
            "expected": expected,
            "tolerance": tol,
            "passed": bool(ok_4k.all()),
        },
        "same_length_64khz": {
            "criterion": "G2.4",
            "channels": list(g2["same_length_channels"]),
            "files_failing": table.loc[~ok_64k, "file"].tolist(),
            "passed": bool(ok_64k.all()),
        },
    }


def provenance_report(
    root: str | Path,
    *,
    frozen_verification: str | Path | None,
    expected_sha256: str | None = None,
    archives: str | Path | None = None,
) -> dict[str, Any]:
    """Provenance of the local data folder, read-only. **Not a gate criterion.**

    Compares the extracted-file inventory with the inventory in the frozen verification
    file, optionally the MD5 of the original ``.rar`` archives with the frozen values,
    and reports whether a verification file is present in the data folder (and its hash).
    Inventory equality is not byte identity; the empirical link to the v0.4 evidence is
    gate G3 (amendment 2.1 section 4).
    """
    from ..datasets.paderborn_archives import check_inventory, verify_archives

    base = Path(root)
    inv = check_inventory(base, task="real3")
    report: dict[str, Any] = {
        "is_gate": False,
        "note": "Provenance only; never affects the G2 verdict (amendment 2.1 section 4).",
        "local_inventory_complete": bool(inv["complete"]),
    }
    frozen: dict[str, Any] | None = None
    if frozen_verification is not None and Path(frozen_verification).is_file():
        path = Path(frozen_verification)
        frozen = json.loads(path.read_text(encoding="utf-8"))
        report["frozen_verification_sha256"] = _sha256(path)
        report["frozen_verification_sha256_matches_evidence"] = (
            None if expected_sha256 is None else _sha256(path) == expected_sha256
        )
        report["local_inventory_equals_frozen"] = inv["bearings"] == frozen.get(
            "inventory", {}
        ).get("bearings")
    else:
        report["frozen_verification_sha256"] = None
        report["local_inventory_equals_frozen"] = None
    copy = base / _VERIFICATION
    report["copy_in_data_folder"] = copy.is_file()
    report["copy_in_data_folder_sha256"] = _sha256(copy) if copy.is_file() else None
    if archives is not None:
        frozen_md5 = {a["bearing"]: a.get("md5") for a in (frozen or {}).get("archives", [])}
        rows = []
        for r in verify_archives(archives, task="real3"):
            want = frozen_md5.get(r["bearing"])
            got = r.get("md5")
            match = got is not None and got == want
            rows.append({**r, "frozen_md5": want, "matches_frozen": match})
        report["archives"] = rows
        report["all_archives_match_frozen"] = bool(rows) and all(r["matches_frozen"] for r in rows)
    return report


def check_gate_g2(
    root: str | Path,
    protocol: FrozenProtocol,
    *,
    amendment: G2Amendment | None = None,
    frozen_verification: str | Path | None = None,
    archives: str | Path | None = None,
    progress: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Gate G2 on the files at the primary condition.

    Without ``amendment``: the criteria of amendment 2, section 13 (config ``gates.G2``),
    kept so that the 2026-12-10 run stays reproducible:

    * ``files``: number of files equals ``files_N09`` (300);
    * ``segments``: 1 s segments of ``vibration_1`` equal ``segments_N09`` (1 196);
    * ``sample_ratio``: vibration samples / samples of each 4 kHz channel is 16 within 0.1 %;
    * ``vibration_length``: every vibration length within 10 % of 4 s;
    * ``short_files``: the files below 256 000 samples are exactly the four registered ones.

    With ``amendment`` (amendment 2.1, v0.5.1): ``sample_ratio`` is replaced by
    ``four_khz_length`` (G2.3: force, torque and speed equally long, 16 000 samples within
    0.1 %) and ``same_length_64khz`` (G2.4: phase currents as long as ``vibration_1``);
    the other four are unchanged (G2.1, G2.2, G2.5, G2.6). If the amendment is a draft,
    the result is labelled "DRAFT, not a gate result" and ``passed`` is ``None``.

    Both modes add, per file, the implied 64 kHz sampling rate from the motor-current
    fundamental (evidence, not a criterion), and a ``provenance`` report that never
    affects the verdict (:func:`provenance_report`). Before amendment 2.1 the
    archive-verification hash was a pass/fail entry here; it was not an amendment 2
    criterion and was moved to the provenance report.
    """
    base = Path(root)
    fs = protocol.fs_hz
    seg = int(round(float(protocol.config["segment_seconds"]) * fs))
    g2 = amendment.g2 if amendment is not None else protocol.gate("G2")
    nominal = float(g2["nominal_seconds"]) * fs
    files = _selected(base, protocol, [protocol.primary_condition])
    rows: list[dict[str, Any]] = []
    for i, item in enumerate(files.itertuples(index=False), start=1):
        if progress is not None:
            progress(i, len(files), item.source_file)
        rows.append(_file_row(Path(item.path), Path(item.source_file).name, item.bearing, fs, seg))
    table = pd.DataFrame(rows)
    checks: dict[str, dict[str, Any]] = {
        "files": {"observed": len(table), "expected": int(g2["files_N09"])},
        "segments": {
            "observed": int(table["segments"].sum()) if len(table) else 0,
            "expected": int(g2["segments_N09"]),
        },
    }
    checks["files"]["passed"] = checks["files"]["observed"] == checks["files"]["expected"]
    checks["segments"]["passed"] = checks["segments"]["observed"] == checks["segments"]["expected"]
    if len(table):
        if amendment is None:
            checks.update(_amendment2_checks(table, g2))
        else:
            checks.update(_amendment21_checks(table, g2))
        length_ok = (table["vibration_samples"] - nominal).abs() <= float(
            g2["vibration_length_tolerance"]
        ) * nominal
        checks["vibration_length"] = {
            "files_failing": table.loc[~length_ok, "file"].tolist(),
            "min_samples": int(table["vibration_samples"].min()),
            "max_samples": int(table["vibration_samples"].max()),
            "passed": bool(length_ok.all()),
        }
        short_mask = table["vibration_samples"] < int(g2["short_file_threshold_samples"])
        short = sorted(Path(f).stem for f in table.loc[short_mask, "file"])
    else:
        checks["no_files"] = {"passed": False, "note": "no files at the primary condition"}
        short = []
    checks["short_files"] = {
        "observed": short,
        "expected": sorted(g2["short_files_N09"]),
        "passed": short == sorted(g2["short_files_N09"]),
    }
    if amendment is not None:
        labels = {"files": "G2.1", "segments": "G2.2", "vibration_length": "G2.5",
                  "short_files": "G2.6"}  # fmt: skip
        for key, label in labels.items():
            if key in checks:
                checks[key]["criterion"] = label

    implied = table["implied_fs_hz"].dropna() if len(table) else pd.Series(dtype=float)
    evidence = {
        "is_criterion": False,
        "method": "f_el = 4 * median(speed) / 60; peak of phase_current_1 within +/-15 %",
        "implied_fs_hz_median": float(implied.median()) if len(implied) else None,
        "implied_fs_hz_range": [float(implied.min()), float(implied.max())]
        if len(implied) else None,
    }  # fmt: skip
    criteria_met = all(c["passed"] for c in checks.values())
    expected_sha = protocol.config["evidence_sha256"][_VERIFICATION]
    result: dict[str, Any] = {
        "gate": "G2",
        "condition": protocol.primary_condition,
        "criteria": "amendment 2" if amendment is None else f"amendment {amendment.number}",
        "base_config_sha256": protocol.config_sha256,
        "checks": checks,
        "criteria_met": criteria_met,
        "passed": criteria_met,
        "implied_sampling_rate": evidence,
        "provenance": provenance_report(
            base,
            frozen_verification=frozen_verification,
            expected_sha256=expected_sha,
            archives=archives,
        ),  # fmt: skip
        "per_file": rows,
    }
    if amendment is not None:
        result["amendment_config_sha256"] = amendment.config_sha256
        result["amendment_sha256"] = amendment.amendment_sha256
        if amendment.draft:
            result["status"] = "DRAFT, not a gate result"
            result["passed"] = None
    return result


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
