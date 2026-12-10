"""Per-segment, per-band envelope features (the feature cube of amendment section 12).

Each value is a fixed function of one segment, its measured shaft speed and the
band: no fitted parameter, no label, no other segment (amendment section 9.3,
leakage checks L6 and L7). The envelope steps are exactly those of
:func:`pumpguard.spectral.envelope` and :func:`pumpguard.spectral.peak_to_median_ratio`,
so the D0 column reproduces the v0.4 ``env_bpfo_ratio`` / ``env_bpfi_ratio`` values.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray
from scipy import signal as sps

from .._validation import require_band
from ..bearings import BearingGeometry
from ..spectral import amplitude_spectrum, peak_to_median_ratio
from ._config import Band

__all__ = [
    "REQUIRED_COLUMNS",
    "BandCube",
    "band_feature_cube",
    "segment_band_features",
]

#: Segment metadata the cube needs. ``label`` is the 3-class label (healthy/outer/inner).
REQUIRED_COLUMNS: tuple[str, ...] = ("sample_id", "group_id", "label", "operating_condition")

FloatMatrix = NDArray[np.float64]


def _sos(band: Band, fs: float) -> NDArray[np.float64]:
    low, high = require_band((float(band[0]), float(band[1])), fs)
    return np.asarray(sps.butter(4, [low, high], btype="bandpass", fs=fs, output="sos"))


def _one(
    x: NDArray[np.float64], fs: float, sos: NDArray[np.float64], bpfo: float, bpfi: float
) -> tuple[float, float, float]:
    filtered = sps.sosfiltfilt(sos, x)
    analytic = sps.hilbert(filtered)
    env = np.asarray(np.abs(analytic), dtype=np.float64)
    freqs, amp = amplitude_spectrum(env, fs)
    power = env**2
    mean_power = float(np.mean(power))
    sk = float(np.mean(power**2)) / mean_power**2 - 2.0 if mean_power > 0 else math.nan
    return peak_to_median_ratio(freqs, amp, bpfo), peak_to_median_ratio(freqs, amp, bpfi), sk


def segment_band_features(
    segment: ArrayLike, fs: float, rpm: float, band: Band, geometry: BearingGeometry
) -> tuple[float, float, float]:
    """``(env_bpfo_ratio, env_bpfi_ratio, spectral_kurtosis)`` of one segment in one band.

    Spectral kurtosis follows amendment section 7 (Antoni):
    ``mean(|a|^4) / mean(|a|^2)^2 - 2`` with ``a`` the analytic signal of the
    band-passed segment.
    """
    x = np.asarray(segment, dtype=np.float64).ravel()
    d = geometry.defect_frequencies(rpm)
    return _one(x, fs, _sos(band, fs), d.bpfo, d.bpfi)


def band_feature_cube(
    segments: Sequence[ArrayLike] | NDArray[np.float64],
    fs: float,
    rpm: ArrayLike,
    bands: Sequence[Band],
    geometry: BearingGeometry,
) -> tuple[FloatMatrix, FloatMatrix, FloatMatrix]:
    """Features of every segment in every band: three ``(n_bands, n_segments)`` arrays.

    Returns ``(bpfo_ratio, bpfi_ratio, spectral_kurtosis)``. Segments are processed one
    at a time, so a segment's values do not depend on which other segments are in the
    batch (check L6). There is deliberately no label argument (check L7).
    """
    speeds = np.asarray(rpm, dtype=np.float64).ravel()
    if len(segments) != speeds.size:
        raise ValueError("one rpm value per segment is required")
    filters = [_sos(b, fs) for b in bands]
    shape = (len(bands), speeds.size)
    bpfo, bpfi, sk = np.empty(shape), np.empty(shape), np.empty(shape)
    for j, (seg, speed) in enumerate(zip(segments, speeds, strict=True)):
        x = np.asarray(seg, dtype=np.float64).ravel()
        d = geometry.defect_frequencies(float(speed))
        for i, sos in enumerate(filters):
            bpfo[i, j], bpfi[i, j], sk[i, j] = _one(x, fs, sos, d.bpfo, d.bpfi)
    return bpfo, bpfi, sk


@dataclass(frozen=True)
class BandCube:
    """Feature cube: ``bands`` x segments, with one metadata row per segment."""

    bands: tuple[Band, ...]
    bpfo: FloatMatrix
    bpfi: FloatMatrix
    sk: FloatMatrix
    meta: pd.DataFrame

    def __post_init__(self) -> None:
        missing = [c for c in REQUIRED_COLUMNS if c not in self.meta.columns]
        if missing:
            raise ValueError(f"segment metadata is missing column(s) {missing}")
        shape = (len(self.bands), len(self.meta))
        for name in ("bpfo", "bpfi", "sk"):
            if getattr(self, name).shape != shape:
                raise ValueError(f"{name} must have shape {shape}")
        if self.meta["sample_id"].duplicated().any():
            raise ValueError("sample_id values must be unique")
        if len(set(self.bands)) != len(self.bands):
            raise ValueError("bands must be unique")

    @property
    def n_segments(self) -> int:
        return len(self.meta)

    @property
    def score(self) -> FloatMatrix:
        """Detection score of the envelope rule: max(BPFO ratio, BPFI ratio)."""
        return np.maximum(self.bpfo, self.bpfi)

    def band_index(self, band: Band) -> int:
        return self.bands.index((int(band[0]), int(band[1])))

    def column(self, name: str) -> NDArray[np.object_]:
        values: NDArray[np.object_] = self.meta[name].astype(str).to_numpy(dtype=object)
        return values

    def sha256(self) -> str:
        """Content hash of bands, the three arrays and the metadata (amendment section 12)."""
        h = hashlib.sha256()
        h.update(json.dumps([list(b) for b in self.bands]).encode())
        for arr in (self.bpfo, self.bpfi, self.sk):
            h.update(np.ascontiguousarray(arr, dtype="<f8").tobytes())
        h.update(self.meta.to_csv(index=False, lineterminator="\n").encode("utf-8"))
        return h.hexdigest()

    def save(self, directory: str | Path) -> Path:
        out = Path(directory)
        out.mkdir(parents=True, exist_ok=True)
        np.savez(
            out / "cube.npz",
            bands=np.asarray(self.bands, dtype=np.int64),
            bpfo=self.bpfo,
            bpfi=self.bpfi,
            sk=self.sk,
        )
        self.meta.to_csv(out / "segments.csv", index=False, lineterminator="\n")
        (out / "cube_sha256.txt").write_text(self.sha256() + "\n", encoding="utf-8")
        return out

    @classmethod
    def load(cls, directory: str | Path) -> BandCube:
        src = Path(directory)
        with np.load(src / "cube.npz") as data:
            bands = tuple((int(a), int(b)) for a, b in data["bands"])
            cube = cls(
                bands=bands,
                bpfo=np.asarray(data["bpfo"], dtype=np.float64),
                bpfi=np.asarray(data["bpfi"], dtype=np.float64),
                sk=np.asarray(data["sk"], dtype=np.float64),
                meta=pd.read_csv(
                    src / "segments.csv",
                    dtype={"group_id": str, "label": str},
                    float_precision="round_trip",
                ),
            )
        stamp = src / "cube_sha256.txt"
        if stamp.is_file() and stamp.read_text(encoding="utf-8").strip() != cube.sha256():
            raise ValueError(f"cube content does not match {stamp}")
        return cube
