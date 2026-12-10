"""Read-only diagnosis of the gate G2 failures (amendment 2, v0.5). Writes only to --out.

Two questions:

1. **Sample ratio.** Why does vibration_1 hold more than 16 x the samples of the 4 kHz
   channels in some files? Two explanations predict different things:

   * (a) the 64 kHz recording simply runs longer than the 4 kHz recording, at the
     documented 64 kHz. Then the other 64 kHz channels (phase currents) are as long as
     vibration_1, and spectral lines read at 64 kHz sit where physics puts them;
   * (b) the 64 kHz channels were sampled faster than documented. Then every frequency
     read at 64 kHz is shifted by the factor ``ratio / 16``.

   The motor current fundamental is a sharp line at f_el = p * f_r (p = 4 pole pairs,
   f_r from the measured speed channel): 60 Hz at 900 rpm. Its observed position, read
   assuming 64 kHz, gives the implied sampling rate ``64 000 * f_el_expected / f_el_observed``.
   (a) predicts about 64 000 Hz in every file; (b) predicts ``4 000 * ratio`` Hz.

2. **Archive verification.** Is the local data set the one verified on 2026-11-21?
   Re-runs the inventory check and, if the .rar archives are given, their MD5s, without
   writing ``paderborn_verification.json``, and compares both with the frozen copy in
   ``docs/results/paderborn-real3/``.

Usage (Windows PowerShell)::

    py scripts\\protocol\\diagnose_g2.py DATA_FOLDER --out outputs\\v05\\g2_diagnosis
    py scripts\\protocol\\diagnose_g2.py DATA_FOLDER --archives RAR_FOLDER --out ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from pumpguard.datasets.paderborn import TASKS, _channels, _text, scan
from pumpguard.datasets.paderborn_archives import check_inventory, verify_archives

REPO = Path(__file__).resolve().parents[2]
FROZEN_VERIFICATION = REPO / "docs/results/paderborn-real3/paderborn_verification.json"
POLE_PAIRS = 4  # Lessmeier et al. (2016), p. 7
FS_DOC = 64_000.0
FOUR_KHZ = ("force", "torque", "speed")


def _line(x: np.ndarray[Any, Any], fs: float, f0: float, rel: float = 0.15) -> float:
    """Frequency of the largest spectral peak within f0 * (1 +/- rel), Hann window,
    8x zero padding, parabolic interpolation."""
    x = np.asarray(x, dtype=np.float64).ravel()
    x = x - x.mean()
    n = x.size
    nfft = 1 << int(np.ceil(np.log2(8 * n)))
    spec = np.abs(np.fft.rfft(x * np.hanning(n), nfft))
    freqs = np.fft.rfftfreq(nfft, 1 / fs)
    band = np.flatnonzero((freqs >= f0 * (1 - rel)) & (freqs <= f0 * (1 + rel)))
    if band.size < 3:
        return float("nan")
    i = int(band[np.argmax(spec[band])])
    if 0 < i < spec.size - 1:
        a, b, c = np.log(spec[i - 1 : i + 2] + 1e-300)
        offset = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
        return float(freqs[i] + offset * (freqs[1] - freqs[0]))
    return float(freqs[i])


def ratio_diagnosis(root: Path, condition: str) -> pd.DataFrame:
    index, _ = scan(root)
    sel = index[
        index["bearing"].isin(TASKS["real3"].bearings) & (index["operating_condition"] == condition)
    ]
    rows = []
    for i, item in enumerate(sel.itertuples(index=False), start=1):
        if i == 1 or i % 50 == 0 or i == len(sel):
            print(f"  [{i}/{len(sel)}] {item.source_file}", file=sys.stderr)
        ch = _channels(Path(item.path))
        n = {name: int(np.asarray(c["Data"]).size) for name, c in ch.items()}
        raster = {name: _text(c.get("Raster")) for name, c in ch.items()}
        speed = np.asarray(ch["speed"]["Data"], dtype=np.float64).ravel() if "speed" in ch else None
        rpm = float(np.median(speed[np.isfinite(speed)])) if speed is not None else float("nan")
        f_el = POLE_PAIRS * rpm / 60.0
        row: dict[str, Any] = {
            "file": Path(item.source_file).name,
            "bearing": item.bearing,
            "n_vibration_1": n.get("vibration_1"),
            "n_phase_current_1": n.get("phase_current_1"),
            "n_phase_current_2": n.get("phase_current_2"),
            **{f"n_{k}": n.get(k) for k in FOUR_KHZ},
            "raster_vibration_1": raster.get("vibration_1"),
            "raster_force": raster.get("force"),
            "speed_rpm_median": rpm,
            "f_el_expected_hz": f_el,
        }
        row["ratio_vib_to_4khz"] = row["n_vibration_1"] / row["n_force"] if row["n_force"] else None
        row["vib_seconds_at_64k"] = row["n_vibration_1"] / FS_DOC
        row["mech_seconds_at_4k"] = row["n_force"] / 4000.0 if row["n_force"] else None
        for cur in ("phase_current_1", "phase_current_2"):
            if cur in ch and np.isfinite(f_el):
                f_obs = _line(np.asarray(ch[cur]["Data"]), FS_DOC, f_el)
                row[f"f_el_observed_{cur}_hz"] = f_obs
                row[f"implied_fs_{cur}_hz"] = FS_DOC * f_el / f_obs if f_obs else float("nan")
        rows.append(row)
    return pd.DataFrame(rows)


def summarize(table: pd.DataFrame) -> dict[str, Any]:
    out_of_tol = (table["ratio_vib_to_4khz"] - 16).abs() > 0.016
    groups = {"outside_tolerance": table[out_of_tol], "within_tolerance": table[~out_of_tol]}
    summary: dict[str, Any] = {"n_files": len(table), "n_outside_tolerance": int(out_of_tol.sum())}
    for name, g in groups.items():
        if g.empty:
            summary[name] = None
            continue
        s: dict[str, Any] = {
            "n": len(g),
            "ratio_range": [
                float(g["ratio_vib_to_4khz"].min()),
                float(g["ratio_vib_to_4khz"].max()),
            ],
            "vib_seconds_range": [
                float(g["vib_seconds_at_64k"].min()),
                float(g["vib_seconds_at_64k"].max()),
            ],
            "mech_seconds_range": [
                float(g["mech_seconds_at_4k"].min()),
                float(g["mech_seconds_at_4k"].max()),
            ],
            "four_khz_channels_equal_length": bool(
                (g["n_force"] == g["n_torque"]).all() and (g["n_force"] == g["n_speed"]).all()
            ),
            "phase_currents_same_length_as_vibration": bool(
                (g["n_phase_current_1"] == g["n_vibration_1"]).all()
                and (g["n_phase_current_2"] == g["n_vibration_1"]).all()
            ),
            "rasters_vibration_1": sorted(set(map(str, g["raster_vibration_1"]))),
            "rasters_force": sorted(set(map(str, g["raster_force"]))),
        }
        col = "implied_fs_phase_current_1_hz"
        if col in g:
            s["implied_fs_hz_median"] = float(g[col].median())
            s["implied_fs_hz_range"] = [float(g[col].min()), float(g[col].max())]
            s["fs_if_hypothesis_b_hz_range"] = [4000 * x for x in s["ratio_range"]]
        summary[name] = s
    return summary


def provenance_diagnosis(root: Path, archives: Path | None) -> dict[str, Any]:
    frozen = json.loads(FROZEN_VERIFICATION.read_text(encoding="utf-8"))
    inv = check_inventory(root, task="real3")
    result: dict[str, Any] = {
        "frozen_file_sha256": hashlib.sha256(FROZEN_VERIFICATION.read_bytes()).hexdigest(),
        "local_inventory_complete": inv["complete"],
        "local_inventory_equals_frozen": inv["bearings"] == frozen["inventory"]["bearings"],
        "copy_in_data_folder": (root / "paderborn_verification.json").is_file(),
    }
    if archives is not None:
        rows = verify_archives(archives, task="real3")
        frozen_md5 = {a["bearing"]: a.get("md5") for a in frozen.get("archives", [])}
        checked = []
        for r in rows:
            want = frozen_md5.get(r["bearing"])
            got = r.get("md5")
            checked.append(
                {**r, "frozen_md5": want, "matches_frozen": got is not None and got == want}
            )
        result["archives"] = checked
        result["all_archives_match_frozen"] = all(r["matches_frozen"] for r in result["archives"])
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only diagnosis of the G2 failures.")
    parser.add_argument("root", type=Path, help="folder with the extracted .mat files")
    parser.add_argument(
        "--archives", type=Path, help="folder with the original <bearing>.rar files"
    )
    parser.add_argument("--condition", default="N09_M07_F10")
    parser.add_argument("--out", type=Path, default=Path("outputs/v05/g2_diagnosis"))
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    table = ratio_diagnosis(args.root, args.condition)
    table.to_csv(args.out / "per_file.csv", index=False)
    report = {
        "ratio": summarize(table),
        "provenance": provenance_diagnosis(args.root, args.archives),
    }
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
