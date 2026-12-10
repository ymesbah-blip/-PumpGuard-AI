"""Amendment 2 section 9.4 diagnostic: shaft harmonics next to the defect peaks at 900 rpm.

**Registered exploratory output, produced after G6. No decision depends on it.**

Amendment 2 section 9.4 registered this non-confirmatory diagnostic, but the G6 run did not
produce it (deviation recorded as D-32). This script produces it afterwards, without touching
the G6 exports, the frozen protocol or any fitted quantity:

* For every ``real3`` recording at ``N09_M07_F10`` (900 rpm), for D0 and for every band that
  any arm selected in G6 (read from ``G6/selected_bands.csv``), it band-passes and envelopes the
  vibration exactly as the feature cube does (4th-order Butterworth, ``sosfiltfilt``, Hilbert
  magnitude, Hann amplitude spectrum).
* It does so once per 1 s segment (1 Hz bins, as the rule used) and once per full 4 s record
  (0.25 Hz bins, where BPFO and 3x f_r are about 3 bins apart).
* For each spectrum it reports the amplitude at the bin nearest to exact 3x f_r, 5x f_r, BPFO
  and BPFI, the rule's peak value in the ``max(3 bins, 2 %)`` window around BPFO and BPFI, and
  the frequency where that peak was found. Amplitudes are divided by the same median reference
  as the rule (median of the envelope spectrum over ``(0, 5 f0]``), so they compare with the
  rule's peak ratios.
* It summarises the values by class, band and resolution (median and quartiles).

It reads Paderborn recordings, so it runs only where the CC BY-NC data is (the owner's machine).
It fits nothing, uses no label except to group the summary, and refits no threshold.

    python scripts/protocol/diagnostic_94.py <paderborn-root> --out outputs/v05/diagnostic_94
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import signal as sps

from pumpguard import __version__
from pumpguard.bandselect import D0, load_frozen_protocol
from pumpguard.bearings import BearingGeometry
from pumpguard.datasets.paderborn import TASKS, PaderbornError, read_measurement, scan
from pumpguard.spectral import amplitude_spectrum

REPO = Path(__file__).resolve().parents[2]
G6 = REPO / "docs/results/paderborn-real3-v0.5/G6"
CONDITION = "N09_M07_F10"
LABEL = (
    "Registered exploratory output (amendment 2 section 9.4), produced after G6. "
    "No decision depends on it."
)
QUANTITIES = (
    "h3_norm",
    "bpfo_exact_norm",
    "bpfo_rule_peak_norm",
    "h5_norm",
    "bpfi_exact_norm",
    "bpfi_rule_peak_norm",
    "bpfo_peak_nearer_h3",
    "bpfi_peak_nearer_h5",
)


def _git(*args: str) -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=REPO, capture_output=True, text=True, check=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out.stdout.strip()


def bands_to_check(selected_bands: Path) -> list[tuple[int, int]]:
    """D0 first, then every distinct band any arm selected in G6, in ascending order."""
    table = pd.read_csv(selected_bands)
    chosen = {(int(lo), int(hi)) for lo, hi in zip(table.f_lo_hz, table.f_hi_hz, strict=True)}
    chosen.discard(D0)
    return [D0, *sorted(chosen)]


def _window(freqs: np.ndarray[Any, Any], f0: float) -> np.ndarray[Any, Any]:
    df = float(freqs[1] - freqs[0])
    return np.abs(freqs - f0) <= max(3.0 * df, 0.02 * f0)


def spectrum_values(
    x: np.ndarray[Any, Any],
    fs: float,
    sos: np.ndarray[Any, Any],
    fr: float,
    bpfo: float,
    bpfi: float,
) -> dict[str, float]:
    """Envelope-spectrum values of one record or segment in one band (see module docstring)."""
    env = np.abs(sps.hilbert(sps.sosfiltfilt(sos, x)))
    freqs, amp = amplitude_spectrum(env, fs)

    def at(f: float) -> float:
        return float(amp[int(np.argmin(np.abs(freqs - f)))])

    def ref(f0: float) -> float:
        mask = (freqs > 0) & (freqs <= 5.0 * f0)
        return float(np.median(amp[mask]))

    out: dict[str, float] = {"bin_hz": float(freqs[1] - freqs[0])}
    for name, f0, harm in (("bpfo", bpfo, 3.0 * fr), ("bpfi", bpfi, 5.0 * fr)):
        r = ref(f0)
        win = _window(freqs, f0)
        i = int(np.flatnonzero(win)[np.argmax(amp[win])])
        tag = "h3" if name == "bpfo" else "h5"
        out[f"{tag}_hz"] = harm
        out[f"{name}_hz"] = f0
        out[f"{tag}_norm"] = at(harm) / r if r > 0 else math.nan
        out[f"{name}_exact_norm"] = at(f0) / r if r > 0 else math.nan
        out[f"{name}_rule_peak_norm"] = float(amp[i]) / r if r > 0 else math.nan
        out[f"{name}_rule_peak_hz"] = float(freqs[i])
        out[f"{name}_peak_nearer_{tag}"] = float(abs(freqs[i] - harm) < abs(freqs[i] - f0))
        out[f"{tag}_in_rule_window"] = float(abs(harm - f0) <= max(3.0 * out["bin_hz"], 0.02 * f0))
    return out


def run(root: Path, out: Path, selected_bands: Path, config: Path) -> dict[str, Any]:
    protocol = load_frozen_protocol(config)
    geometry = BearingGeometry.from_preset(protocol.bearing_geometry)
    seg_len = int(round(float(protocol.config["segment_seconds"]) * protocol.fs_hz))
    bands = bands_to_check(selected_bands)
    index, _ = scan(root)
    spec = TASKS[str(protocol.config["task"])]
    keep = index["bearing"].isin(spec.bearings) & (index["operating_condition"] == CONDITION)
    files = index[keep]
    rows: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for n, item in enumerate(files.itertuples(index=False), start=1):
        print(f"[{n}/{len(files)}] {Path(item.source_file).name}", file=sys.stderr)
        try:
            meas = read_measurement(
                item.path, str(protocol.config["channel"]), root=root, expected_duration_s=4.0
            )
        except PaderbornError as exc:  # same rejection rule as the cube (v0.4 reader)
            rejected.append({"file": Path(item.source_file).name, "error": str(exc)})
            continue
        prov = meas.provenance
        rpm = float(prov["rpm"])
        d = geometry.defect_frequencies(rpm)
        x = np.asarray(meas.x, dtype=np.float64)
        n_seg = x.size // seg_len
        pieces = [("segment_1s", k, x[k * seg_len : (k + 1) * seg_len]) for k in range(n_seg)]
        pieces.append(("record_4s", -1, x[: n_seg * seg_len]))
        for lo, hi in bands:
            sos = np.asarray(sps.butter(4, [lo, hi], btype="bandpass", fs=meas.fs, output="sos"))
            for resolution, k, piece in pieces:
                values = spectrum_values(piece, meas.fs, sos, rpm / 60.0, d.bpfo, d.bpfi)
                rows.append(
                    {
                        "source_file": Path(prov["source_file"]).as_posix(),
                        "bearing": prov["group_id"],
                        "label": prov["label"],
                        "rpm": rpm,
                        "band": f"{lo / 1000:g}-{hi / 1000:g} kHz",
                        "is_D0": (lo, hi) == D0,
                        "resolution": resolution,
                        "segment_index": k,
                        **values,
                    }
                )
    if not rows:
        raise SystemExit(f"no usable {CONDITION} recordings under {root}")
    records = pd.DataFrame(rows)
    keys = ["resolution", "band", "label"]
    summary = (
        records.groupby(keys, sort=True)[list(QUANTITIES)].quantile([0.25, 0.5, 0.75]).unstack()
    )
    summary.columns = [f"{q}_q{int(p * 100)}" for q, p in summary.columns]
    summary.insert(0, "n", records.groupby(keys, sort=True).size())
    summary = summary.reset_index()
    per_bearing = (
        records.groupby(["resolution", "band", "label", "bearing"], sort=True)[list(QUANTITIES)]
        .median()
        .reset_index()
    )
    out.mkdir(parents=True, exist_ok=True)
    records.to_csv(out / "diagnostic_94_records.csv", index=False, lineterminator="\n")
    summary.to_csv(out / "diagnostic_94_summary.csv", index=False, lineterminator="\n")
    per_bearing.to_csv(out / "diagnostic_94_per_bearing.csv", index=False, lineterminator="\n")
    report = {
        "label": LABEL,
        "protocol_section": "amendment 2 section 9.4 (non-confirmatory)",
        "deviation": "D-32: not produced by the G6 run; produced afterwards by this script",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pumpguard_version": __version__,
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain", "--untracked-files=no")),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "frozen_config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
        "condition": CONDITION,
        "bands": [list(b) for b in bands],
        "n_files_selected": len(files),
        "n_files_used": int(records["source_file"].nunique()),
        "n_bearings": int(records["bearing"].nunique()),
        "rejected_files": rejected,
        "quantities": {
            "h3_norm, h5_norm": "envelope amplitude at the bin nearest exact 3x / 5x f_r",
            "bpfo_exact_norm, bpfi_exact_norm": "amplitude at the bin nearest exact BPFO / BPFI",
            "*_rule_peak_norm": "max in the rule's window f0 +/- max(3 bins, 2 % f0)",
            "*_peak_nearer_h3/h5": "1 if the rule's peak bin is nearer the shaft harmonic",
            "normalisation": "divided by the median envelope amplitude over (0, 5 f0], as the rule",
        },
    }
    (out / "diagnostic_94.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path, help="folder containing the extracted .mat files")
    parser.add_argument("--out", type=Path, default=Path("outputs/v05/diagnostic_94"))
    parser.add_argument("--selected-bands", type=Path, default=G6 / "selected_bands.csv")
    parser.add_argument(
        "--config", type=Path, default=REPO / "docs/protocol/amendment-v0.5-config.json"
    )
    args = parser.parse_args(argv)
    if (args.out / "diagnostic_94.json").exists():
        raise SystemExit(f"{args.out} already holds a diagnostic; choose a new folder")
    report = run(args.root, args.out, args.selected_bands, args.config)
    print(json.dumps({k: report[k] for k in ("label", "n_files_used", "n_bearings")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
