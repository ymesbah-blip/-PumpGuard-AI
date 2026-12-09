"""Report writer: results JSON, CSV tables and a Markdown report (amendment section 12)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ._features import BandCube
from ._selection import ArmResult

__all__ = ["write_results"]

_OUTPUTS = (
    "results.json",
    "report.md",
    "outer_predictions.csv",
    "inner_scores.csv",
    "selected_bands.csv",
    "s2_replicates.csv",
    "permutation_null.csv",
)


def _json_default(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


def _f(x: Any, digits: int = 3) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    return f"{float(x):.{digits}f}"


def _band(b: Any) -> str:
    return f"{b[0] / 1000:g}-{b[1] / 1000:g} kHz"


def _markdown(results: dict[str, Any]) -> str:
    arms = results["arms"]
    prim = results["primary"]
    dec = results["decision"]
    s2, s3 = prim["S2"], prim["S3"]
    pc = results["protocol"]["primary_condition"]
    synthetic = bool(results.get("synthetic"))
    lines = [
        "# v0.5 demodulation band selection: results",
        "",
    ]
    if synthetic:
        lines += [
            "> **Synthetic data.** These numbers validate the implementation only. They are not "
            "evidence about the Paderborn data or any machine.",
            "",
        ]
    lines += [
        f"Protocol: amendment 2 (frozen), config SHA-256 `{results['protocol']['config_sha256']}`, "
        f"amendment SHA-256 `{results['protocol']['amendment_sha256']}`.",
        f"Code: pumpguard {results['code']['pumpguard_version']}, commit "
        f"`{results['code']['commit']}`. Feature cube SHA-256 `{results['data']['cube_sha256']}`.",
        "",
    ]
    for d in results["protocol"]["deviations"]:
        lines.append(f"**Deviation from the registered protocol:** {d}.")
    if results["protocol"]["deviations"]:
        lines.append("")
    lines += [
        "## Conclusion (section 10.3 wording)",
        "",
        f"**{dec['conclusion']}**",
        "",
        "| Criterion | Statistic | Holds |",
        "|---|---|---|",
        f"| P1 | lower S1 bound of BA(V1) {_f(arms['V1']['ci95_S1'][0])} > BA(C0) "
        f"{_f(arms['C0']['balanced_accuracy'])} | {'yes' if dec['P1'] else 'no'} |",
        f"| P3 | S2 lower bound of ΔBA {_f(s2['ci95'][0])} > 0 | {'yes' if dec['P3'] else 'no'} |",
        f"| P2 | S3 p = {_f(s3['p'], 4)} ≤ 0.05 (precondition, not evidence of V1 > C0) | "
        f"{'yes' if dec['P2'] else 'no'} |",
        "",
        f"ΔBA = BA(V1) − BA(C0) = {_f(s2['delta_ba'])}, S2 95 % interval "
        f"[{_f(s2['ci95'][0])}, {_f(s2['ci95'][1])}] ({s2['replicates']} replicates, seed "
        f"{s2['seed']}). S2 holds the fitted bands and thresholds fixed; it does not include "
        "selection variability (amendment section 15, limitation 9).",
        "",
        f"S3: seed {s3['seed']}, {s3['permutations_completed']} of "
        f"{s3['permutations_requested']} permutations completed, k = {s3['k']}, p = "
        f"{_f(s3['p'], 4)}, Clopper–Pearson 95 % interval for k/N "
        f"[{_f(s3['exceedance_ci95_clopper_pearson'][0], 4)}, "
        f"{_f(s3['exceedance_ci95_clopper_pearson'][1], 4)}].",
    ]
    lo, hi = s3["exceedance_ci95_clopper_pearson"]
    if lo <= 0.05 <= hi:
        lines.append("The interval contains 0.05: P2 is close to the threshold.")
    r1 = results["R1"]
    lines += [
        "",
        f"R1 (reproducible band): {r1['folds_overlapping']} of {r1['folds']} folds overlap the "
        f"modal band {_band(r1['modal_band_hz'])} by ≥ 50 %: "
        + ("holds." if r1["R1"] else "does not hold; any improvement is fold-dependent and no "
           "band is recommended as a new default."),
        "",
        f"## Detection at {pc} (outer-test bearings, pooled over folds)",
        "",
        "| Arm | BA | S1 95 % interval | Selected band per outer fold |",
        "|---|---|---|---|",
    ]  # fmt: skip
    for name in ("V1", "C0", "R0", "V1-45", "V2", "VG", "V1_delta0"):
        if name not in arms:
            continue
        a = arms[name]
        sel = ", ".join(_band(b) for b in a["selected_bands_hz"])
        lines.append(
            f"| {name} | {_f(a['balanced_accuracy'])} | [{_f(a['ci95_S1'][0])}, "
            f"{_f(a['ci95_S1'][1])}] | {sel} |"
        )
    if results.get("skipped_arms"):
        lines += [
            "",
            f"Not run (cube holds one condition only): {', '.join(results['skipped_arms'])}.",
        ]
    lines += [
        "",
        "V1_delta0 is the δ = 0 sensitivity analysis; it cannot change the primary conclusion. "
        "All secondary results are descriptive only.",
        "",
    ]
    for name in ("R0", "VG"):
        if name in arms:
            per = ", ".join(f"{c}: {_f(v)}" for c, v in arms[name]["per_condition"].items())
            lines.append(
                f"{name} per condition: {per}; all conditions: {_f(arms[name]['overall'])}."
            )
    if results.get("gate_G3"):
        g3 = results["gate_G3"]
        lines += [
            "",
            f"Gate G3: folds match v0.4: {g3['folds_match']}; R0 = {g3['R0_ba_primary']!r} vs "
            f"expected {g3['R0_expected']!r} (tolerance {g3['abs_tolerance']:g}): "
            f"{'pass' if g3['passed'] else 'FAIL'}.",
        ]
    diag = [n for n in ("V1", "C0") if "diagnosis" in arms.get(n, {})]
    if diag:
        lines += ["", f"## Diagnosis at {pc} (descriptive, decision U2)", ""]
        for n in diag:
            d = arms[n]["diagnosis"]
            lines.append(
                f"- {n}: BA {_f(d['balanced_accuracy'])} [{_f(d['ci95_S1'][0])}, "
                f"{_f(d['ci95_S1'][1])}]"
            )
    sec = results["secondary"]
    lines += [
        "",
        "## Other secondary results (descriptive)",
        "",
        f"- Inner-to-outer optimism of V1 (mean inner S[b*] − outer BA): "
        f"{_f(sec['inner_to_outer_optimism_V1'])}",
        f"- V1-45 selected a band containing 16 kHz in "
        f"{sum(sec['V1-45_selected_band_contains_16kHz'])} of "
        f"{len(sec['V1-45_selected_band_contains_16kHz'])} folds",
        "",
        "## Run log",
        "",
    ]
    lines += [f"- {e['time_utc']} {e['event']}" for e in results["run_log"]]
    return "\n".join(lines) + "\n"


def write_results(
    results: dict[str, Any], cube: BandCube, out_dir: str | Path, *, overwrite: bool = False
) -> dict[str, Path]:
    """Write every output of amendment section 12. Refuses to overwrite a previous run
    unless ``overwrite=True`` (a rerun must be visible, check L10)."""
    out = Path(out_dir)
    existing = [name for name in _OUTPUTS if (out / name).exists()]
    if existing and not overwrite:
        raise FileExistsError(f"{out} already holds results ({existing}); a rerun must be reported")
    out.mkdir(parents=True, exist_ok=True)
    arrays = results["_arrays"]
    arms: dict[str, ArmResult] = arrays["arms"]

    pred = cube.meta[["sample_id", "group_id", "label", "operating_condition"]].copy()
    for name, arm in arms.items():
        col = np.full(cube.n_segments, "", dtype=object)
        col[arm.rows] = np.where(arm.pred_damaged, "damaged", "healthy")
        pred[f"pred_{name}"] = col
        if arm.pred_diagnosis is not None:
            diag = np.full(cube.n_segments, "", dtype=object)
            diag[arm.rows] = arm.pred_diagnosis
            pred[f"diag_{name}"] = diag

    inner_rows, sel_rows = [], []
    for name, arm in arms.items():
        for f in arm.folds:
            sel_rows.append(
                {
                    "arm": name,
                    "fold": f.fold,
                    "f_lo_hz": f.band[0],
                    "f_hi_hz": f.band[1],
                    "best_f_lo_hz": f.best_band[0] if f.best_band else None,
                    "best_f_hi_hz": f.best_band[1] if f.best_band else None,
                    "fell_back_to_D0": f.fell_back,
                    "threshold": f.threshold,
                }
            )
            for band, s in f.inner_scores.items():
                inner_rows.append(
                    {"arm": name, "fold": f.fold, "f_lo_hz": band[0], "f_hi_hz": band[1], "S": s}
                )
            for band, m in f.kurtosis_medians.items():
                inner_rows.append(
                    {
                        "arm": name,
                        "fold": f.fold,
                        "f_lo_hz": band[0],
                        "f_hi_hz": band[1],
                        "median_spectral_kurtosis": m,
                    }
                )

    null = pd.DataFrame({"permutation": np.arange(len(arrays["s3_null"])), "ba": arrays["s3_null"]})
    for j, bearing in enumerate(arrays["s3_bearings"]):
        null[f"fold_{bearing}"] = [a[j] for a in arrays["s3_fold_assignments"]]
    for k in range(len(arrays["s3_selected_bands"][0]) if arrays["s3_selected_bands"] else 0):
        null[f"band_fold{k}"] = [_band(s[k]) for s in arrays["s3_selected_bands"]]

    paths = {name: out / name for name in _OUTPUTS}
    public = {k: v for k, v in results.items() if k != "_arrays"}
    paths["results.json"].write_text(
        json.dumps(public, indent=2, default=_json_default, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    paths["report.md"].write_text(_markdown(public), encoding="utf-8")
    pred.to_csv(paths["outer_predictions.csv"], index=False, lineterminator="\n")
    pd.DataFrame(inner_rows).to_csv(paths["inner_scores.csv"], index=False, lineterminator="\n")
    pd.DataFrame(sel_rows).to_csv(paths["selected_bands.csv"], index=False, lineterminator="\n")
    pd.DataFrame({"delta_ba": arrays["s2_distribution"]}).to_csv(
        paths["s2_replicates.csv"], index=False, lineterminator="\n"
    )
    null.to_csv(paths["permutation_null.csv"], index=False, lineterminator="\n")
    return paths
