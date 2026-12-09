"""Synthetic controls of amendment section 13.1 (gates G4a, G4b, G5).

They validate the implementation, not the v0.5 hypothesis. The set-up is read from
the frozen config: 64 kHz, 1 s segments, 6203 geometry, 900 rpm with per-segment
drift ``rpm * (1 + 0.005 N(0, 1))``, 5 machines per class, 20 segments per machine,
noise 0.03-0.10 and severity 0.5-1.5 drawn per machine, data seed 2026.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..bearings import BearingGeometry
from ..signals import SignalConfig, simulate
from ._config import Band, FrozenProtocol
from ._features import BandCube, band_feature_cube

__all__ = ["evaluate_g4", "evaluate_g5", "synthetic_cube"]

_LABEL = {"healthy": "healthy", "bearing_outer": "outer", "bearing_inner": "inner"}


def synthetic_cube(
    protocol: FrozenProtocol,
    *,
    resonance_hz: float,
    seed: int | None = None,
    all_healthy: bool = False,
    machines_per_class: int | None = None,
    segments_per_machine: int | None = None,
    bands: tuple[Band, ...] | None = None,
) -> BandCube:
    """Feature cube of synthetic machines, all at the primary condition.

    ``all_healthy=True`` (G5) generates every signal healthy and assigns the three
    class labels to machines at random, 5 / 5 / 5, with the same seed stream.
    ``machines_per_class`` and ``segments_per_machine`` default to the registered
    values; smaller values are for fast tests only.
    """
    syn = protocol.synthetic
    fs = float(syn["fs_hz"])
    duration = float(syn["segment_seconds"])
    rpm = float(syn["rpm"])
    n_mach = int(syn["machines_per_class"]) if machines_per_class is None else machines_per_class
    n_seg = (
        int(syn["segments_per_machine"]) if segments_per_machine is None else segments_per_machine
    )
    noise_lo, noise_hi = (float(v) for v in syn["noise_std_range"])
    sev_lo, sev_hi = (float(v) for v in syn["severity_range"])
    geometry = BearingGeometry.from_preset(str(syn["bearing_geometry"]))
    rng = np.random.default_rng(int(syn["data_seed"]) if seed is None else seed)

    classes = [str(c) for c in syn["classes"]]
    machine_labels = [_LABEL[c] for c in classes for _ in range(n_mach)]
    if all_healthy:
        machine_labels = [machine_labels[i] for i in rng.permutation(len(machine_labels))]

    signals, rows = [], []
    for m, label in enumerate(machine_labels):
        condition = "healthy" if all_healthy else classes[m // n_mach]
        group = f"m{m:02d}"
        noise = float(rng.uniform(noise_lo, noise_hi))
        severity = 0.0 if condition == "healthy" else float(rng.uniform(sev_lo, sev_hi))
        for s in range(n_seg):
            seg_seed = int(rng.integers(0, 2**31 - 1))
            rpm_s = rpm * (1.0 + 0.005 * float(rng.standard_normal()))
            cfg = SignalConfig(
                condition=condition,
                fs=fs,
                duration=duration,
                rpm=rpm_s,
                seed=seg_seed,
                noise_std=noise,
                severity=severity,
                bearing=geometry,
                resonance_hz=resonance_hz,
            )
            signals.append(simulate(cfg).x)
            rows.append(
                {
                    "sample_id": f"{group}-s{s:02d}",
                    "group_id": group,
                    "label": label,
                    "operating_condition": protocol.primary_condition,
                    "rpm": rpm_s,
                    "synthetic": True,
                }
            )
    use = protocol.bands.full if bands is None else bands
    speeds = np.array([r["rpm"] for r in rows])
    bpfo, bpfi, sk = band_feature_cube(signals, fs, speeds, use, geometry)
    return BandCube(bands=tuple(use), bpfo=bpfo, bpfi=bpfi, sk=sk, meta=pd.DataFrame(rows))


def evaluate_g4(results: dict[str, Any], protocol: FrozenProtocol, gate: str) -> dict[str, Any]:
    """Apply the frozen pass criterion of G4a or G4b to a synthetic run."""
    if gate not in ("G4a", "G4b"):
        raise ValueError("gate must be 'G4a' or 'G4b'")
    g = protocol.gate(gate)
    f0 = float(g["resonance_hz"])
    d0 = list(protocol.bands.d0)
    selected = results["arms"]["V1"]["selected_bands_hz"]
    if gate == "G4a":
        ok = [b != d0 and b[0] < f0 < b[1] for b in selected]
    else:
        ok = [b == d0 or b[0] < f0 < b[1] for b in selected]
    s2 = results["primary"]["S2"]
    folds_ok = sum(ok) >= int(g["min_folds"])
    delta_ok = s2["delta_ba"] >= float(g["min_delta_ba"])
    s2_ok = s2["ci95"][0] > 0 if g.get("require_S2_lower_bound_gt_0") else True
    return {
        "gate": gate,
        "folds_meeting_condition": int(sum(ok)),
        "delta_ba": s2["delta_ba"],
        "S2_ci95": s2["ci95"],
        "passed": bool(folds_ok and delta_ok and s2_ok),
    }


def evaluate_g5(p_values: list[float], protocol: FrozenProtocol) -> dict[str, Any]:
    """G5: at most ``max_significant`` of the data sets reach p <= alpha."""
    g = protocol.gate("G5")
    if len(p_values) != int(g["datasets"]):
        raise ValueError(f"G5 needs exactly {g['datasets']} data sets, got {len(p_values)}")
    significant = sum(p <= float(g["alpha"]) for p in p_values)
    return {
        "gate": "G5",
        "significant": int(significant),
        "datasets": len(p_values),
        "passed": bool(significant <= int(g["max_significant"])),
    }
