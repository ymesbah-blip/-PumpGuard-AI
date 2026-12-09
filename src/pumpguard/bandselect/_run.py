"""One scripted v0.5 run: every arm, then the statistics, then the decision.

:func:`run_band_selection` computes everything before anything is reported, and
its run log records phase names and times only, never an outer metric (check L9).
The results carry seeds, config and amendment hashes, cube hash, package version,
commit and library versions (check L10, amendment section 12).
"""

from __future__ import annotations

import datetime as _dt
import platform
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy

from .._version import __version__
from ..evaluation import classification_metrics
from ._config import FrozenProtocol
from ._features import BandCube
from ._selection import HEALTHY, ArmResult, outer_fold_of_bearing, run_arm
from ._stats import (
    decide,
    marginal_interval,
    paired_bootstrap_delta,
    permutation_test,
    reproducible_band,
)

__all__ = ["RunLog", "check_gate_g3", "environment", "git_commit", "run_band_selection"]

#: The only events the run log may contain (check L9).
LOG_EVENTS: tuple[str, ...] = (
    "run started",
    "config verified",
    "outer folds built",
    "gate G3 checked",
    "arms started",
    "arms finished",
    "statistics started",
    "permutation test started",
    "permutation test finished",
    "statistics finished",
    "decision applied",
    "run finished",
)


class RunLog:
    """Timestamped phase log. Accepts only :data:`LOG_EVENTS`, so no metric can leak."""

    def __init__(self, echo: Callable[[str], None] | None = None) -> None:
        self.entries: list[dict[str, str]] = []
        self._echo = echo

    def __call__(self, event: str) -> None:
        if event not in LOG_EVENTS:
            raise ValueError(f"run log accepts only phase events, not {event!r}")
        stamp = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
        self.entries.append({"time_utc": stamp, "event": event})
        if self._echo is not None:
            self._echo(f"[{stamp}] {event}")


def git_commit(path: str | Path | None = None) -> str:
    """Commit hash of the source tree, or ``"unknown"`` outside a Git checkout."""
    where = Path(path) if path is not None else Path(__file__).resolve().parent
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=where, capture_output=True, text=True, check=True
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=where,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return out.stdout.strip() + ("+dirty" if dirty.stdout.strip() else "")


def environment() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "pandas": pd.__version__,
        "platform": platform.platform(),
    }


def _primary_rows(cube: BandCube, protocol: FrozenProtocol) -> np.ndarray[Any, Any]:
    return np.flatnonzero(cube.column("operating_condition") == protocol.primary_condition)


def check_gate_g3(cube: BandCube, protocol: FrozenProtocol) -> dict[str, Any]:
    """Gate G3: outer folds equal v0.4's and R0 at 900 rpm reproduces the stored value.

    Computes R0 only (the frozen v0.4 rule); no V1 outcome is computed or shown.
    """
    g3 = protocol.gate("G3")
    fold_of = outer_fold_of_bearing(
        cube.column("group_id"), cube.column("label"), protocol.outer_k, protocol.outer_seed
    )
    folds = {str(k): sorted(b for b, f in fold_of.items() if f == k) for k in set(fold_of.values())}
    expected_folds = {k: sorted(v) for k, v in g3["outer_folds_v04"].items()}
    r0 = run_arm(cube, "R0", protocol, fold_of)
    y3 = cube.column("label")[r0.rows]
    in_primary = cube.column("operating_condition")[r0.rows] == protocol.primary_condition
    r0_ba = classification_metrics(
        np.where(y3[in_primary] == HEALTHY, HEALTHY, "damaged"),
        np.where(r0.pred_damaged[in_primary], "damaged", HEALTHY),
    )["balanced_accuracy"]
    expected = float(g3["R0_detection_ba_N09_expected"])
    tol = float(g3["abs_tolerance"])
    return {
        "folds": folds,
        "folds_expected": expected_folds,
        "folds_match": folds == expected_folds,
        "R0_ba_primary": float(r0_ba),
        "R0_expected": expected,
        "abs_tolerance": tol,
        "R0_match": bool(abs(float(r0_ba) - expected) <= tol),
        "passed": bool(folds == expected_folds and abs(float(r0_ba) - expected) <= tol),
    }


def _is_synthetic(cube: BandCube) -> bool:
    if "synthetic" not in cube.meta.columns:
        return False
    return bool(cube.meta["synthetic"].astype(str).str.lower().eq("true").all())


def _labels_det(damaged: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    return np.where(damaged, "damaged", HEALTHY).astype(object)


def _arm_summary(
    cube: BandCube,
    arm: ArmResult,
    protocol: FrozenProtocol,
    *,
    condition: str | None,
) -> dict[str, Any]:
    """Detection metrics with the S1 interval, on the arm's rows within ``condition``."""
    s1 = protocol.statistic("S1_marginal_bootstrap")
    cond = cube.column("operating_condition")[arm.rows]
    keep = np.ones(arm.rows.size, dtype=bool) if condition is None else cond == condition
    y3 = cube.column("label")[arm.rows][keep]
    groups = cube.column("group_id")[arm.rows][keep]
    true = _labels_det(y3 != HEALTHY)
    pred = _labels_det(arm.pred_damaged[keep])
    metrics = classification_metrics(true, pred, [HEALTHY, "damaged"])
    lo, hi = marginal_interval(
        true, pred, groups, replicates=int(s1["replicates"]), seed=int(s1["seed"])
    )
    per_bearing = (
        pd.DataFrame({"bearing": groups, "label": y3, "correct": true == pred})
        .groupby(["bearing", "label"], sort=True)["correct"]
        .agg(["mean", "size"])
        .reset_index()
    )
    out: dict[str, Any] = {
        "condition": condition or "all",
        "balanced_accuracy": float(metrics["balanced_accuracy"]),
        "ci95_S1": [lo, hi],
        "metrics": metrics,
        "per_bearing": [
            {"bearing": r.bearing, "label": r.label, "accuracy": float(r.mean), "n": int(r.size)}
            for r in per_bearing.itertuples(index=False)
        ],
    }
    if arm.pred_diagnosis is not None:
        diag = classification_metrics(y3, arm.pred_diagnosis[keep], [HEALTHY, "outer", "inner"])
        dlo, dhi = marginal_interval(
            y3, arm.pred_diagnosis[keep], groups, replicates=int(s1["replicates"]),
            seed=int(s1["seed"]),
        )  # fmt: skip
        out["diagnosis"] = {
            "balanced_accuracy": float(diag["balanced_accuracy"]),
            "ci95_S1": [dlo, dhi],
            "metrics": diag,
        }
    return out


def run_band_selection(
    cube: BandCube,
    protocol: FrozenProtocol,
    *,
    permutations: int | None = None,
    require_g3: bool = False,
    log: RunLog | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Run every arm, S1-S3, P1/P3/P2 and R1 from the frozen protocol.

    ``permutations`` overrides the registered count (9 999) for synthetic controls and
    tests only; the override is recorded as a deviation in the results. With
    ``require_g3=True`` (the real run) the run stops before any V1 computation if gate
    G3 fails. Arms that need all four conditions (R0, VG) are skipped, with a note,
    when the cube holds only the primary condition.
    """
    log = log or RunLog()
    log("run started")
    if not protocol.verified:
        raise ValueError("protocol is not hash-verified")
    log("config verified")

    primary = _primary_rows(cube, protocol)
    if primary.size == 0:
        raise ValueError(f"cube has no rows for {protocol.primary_condition}")
    groups, y3 = cube.column("group_id"), cube.column("label")
    fold_of = outer_fold_of_bearing(
        groups[primary], y3[primary], protocol.outer_k, protocol.outer_seed
    )
    all_conditions = sorted(set(cube.column("operating_condition").tolist()))
    multi = len(all_conditions) > 1
    if multi:
        fold_all = outer_fold_of_bearing(groups, y3, protocol.outer_k, protocol.outer_seed)
        if fold_all != fold_of:
            raise ValueError("outer folds differ between the primary condition and all rows")
    log("outer folds built")

    g3: dict[str, Any] | None = None
    if require_g3:
        g3 = check_gate_g3(cube, protocol)
        log("gate G3 checked")
        if not g3["passed"]:
            raise RuntimeError(f"gate G3 failed; run stopped before any V1 computation: {g3}")

    log("arms started")
    arms: dict[str, ArmResult] = {
        "V1": run_arm(cube, "V1", protocol, fold_of, diagnosis=True),
        "C0": run_arm(cube, "C0", protocol, fold_of, diagnosis=True),
        "V1-45": run_arm(cube, "V1-45", protocol, fold_of),
        "V2": run_arm(cube, "V2", protocol, fold_of),
        "V1_delta0": run_arm(cube, "V1", protocol, fold_of, delta=0.0),
    }
    if multi:
        arms["R0"] = run_arm(cube, "R0", protocol, fold_of)
        arms["VG"] = run_arm(cube, "VG", protocol, fold_of)
    log("arms finished")

    log("statistics started")
    pc = protocol.primary_condition
    summaries: dict[str, Any] = {}
    for name, arm in arms.items():
        entry = _arm_summary(cube, arm, protocol, condition=pc)
        entry["folds"] = [f.as_dict() for f in arm.folds]
        entry["selected_bands_hz"] = [list(b) for b in arm.selected_bands()]
        if name in ("R0", "VG"):
            entry["per_condition"] = {
                c: _arm_summary(cube, arm, protocol, condition=c)["balanced_accuracy"]
                for c in all_conditions
            }
            entry["overall"] = _arm_summary(cube, arm, protocol, condition=None)[
                "balanced_accuracy"
            ]
        summaries[name] = entry

    v1, c0 = arms["V1"], arms["C0"]
    if not np.array_equal(v1.rows, c0.rows):
        raise AssertionError("V1 and C0 must be evaluated on identical rows")
    s2cfg = protocol.statistic("S2_paired_bootstrap")
    true_det = y3[v1.rows] != HEALTHY
    s2 = paired_bootstrap_delta(
        true_det,
        v1.pred_damaged,
        c0.pred_damaged,
        groups[v1.rows],
        y3[v1.rows],
        replicates=int(s2cfg["replicates"]),
        seed=int(s2cfg["seed"]),
        per_class_draws=int(s2cfg["per_class_draws"]),
    )

    s3cfg = protocol.statistic("S3_permutation")
    registered = int(s3cfg["permutations"])
    n_perm = registered if permutations is None else int(permutations)
    log("permutation test started")
    s3 = permutation_test(
        cube,
        protocol,
        summaries["V1"]["balanced_accuracy"],
        permutations=n_perm,
        seed=int(s3cfg["seed"]),
        progress=progress,
    )
    log("permutation test finished")
    log("statistics finished")

    decision = decide(
        v1_ci_low=summaries["V1"]["ci95_S1"][0],
        c0_ba=summaries["C0"]["balanced_accuracy"],
        delta_ba=s2["delta_ba"],
        delta_ci=s2["ci95"],
        p_value=s3["p"],
        alpha=protocol.p2_alpha,
    )
    r1 = reproducible_band(v1.selected_bands())
    log("decision applied")

    optimism = float(
        np.mean([f.inner_score_selected for f in v1.folds]) - summaries["V1"]["balanced_accuracy"]
    )
    contains_switching = [b[0] <= 16000 <= b[1] for b in arms["V1-45"].selected_bands()]
    log("run finished")
    return {
        "kind": "pumpguard.bandselect results (amendment 2, v0.5)",
        "synthetic": _is_synthetic(cube),
        "protocol": {
            "config_path": protocol.config_path,
            "config_sha256": protocol.config_sha256,
            "amendment_sha256": protocol.amendment_sha256,
            "primary_condition": pc,
            "delta": protocol.delta,
            "inner_k": protocol.inner_k,
            "inner_seed_base": protocol.inner_seed_base,
            "outer_k": protocol.outer_k,
            "outer_seed": protocol.outer_seed,
            "S1": protocol.statistic("S1_marginal_bootstrap"),
            "S2": {k: v for k, v in s2cfg.items() if k != "limitation"},
            "S3": {"seed": s3cfg["seed"], "permutations_registered": registered},
            "deviations": (
                []
                if n_perm == registered
                else [f"S3 run with {n_perm} permutations instead of the registered {registered}"]
            ),
        },
        "code": {"pumpguard_version": __version__, "commit": git_commit()},
        "environment": environment(),
        "data": {
            "cube_sha256": cube.sha256(),
            "n_segments": cube.n_segments,
            "n_segments_primary": int(primary.size),
            "conditions": all_conditions,
            "bearings": sorted(set(groups.tolist())),
            "bands_in_cube": len(cube.bands),
        },
        "outer_folds": {
            str(k): sorted(b for b, f in fold_of.items() if f == k)
            for k in sorted(set(fold_of.values()))
        },
        "gate_G3": g3,
        "arms": summaries,
        "skipped_arms": [] if multi else ["R0", "VG"],
        "primary": {
            "BA_V1": summaries["V1"]["balanced_accuracy"],
            "BA_C0": summaries["C0"]["balanced_accuracy"],
            "S2": {k: v for k, v in s2.items() if k != "distribution"},
            "S3": {
                k: v
                for k, v in s3.items()
                if k not in ("null", "fold_assignments", "selected_bands")
            },
        },
        "decision": decision,
        "R1": r1,
        "secondary": {
            "descriptive_only": True,
            "inner_to_outer_optimism_V1": optimism,
            "V1-45_selected_band_contains_16kHz": contains_switching,
            "delta0_BA_V1": summaries["V1_delta0"]["balanced_accuracy"],
        },
        "run_log": log.entries,
        # Large arrays; the report writer stores them as CSV, not in the JSON.
        "_arrays": {
            "arms": arms,
            "s2_distribution": s2["distribution"],
            "s3_null": s3["null"],
            "s3_fold_assignments": s3["fold_assignments"],
            "s3_selected_bands": s3["selected_bands"],
            "s3_bearings": s3["bearings"],
        },
    }
