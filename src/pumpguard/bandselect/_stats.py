"""Statistics and decision rules of amendment section 10.

* S1 :func:`marginal_interval` - v0.4 bearing bootstrap, unchanged;
* S2 :func:`paired_bootstrap_delta` - class-stratified paired bearing bootstrap of
  BA(V1) - BA(C0): one bearing draw per replicate, applied to both arms (check L13);
* S3 :func:`permutation_test` - empirical null of V1 under exchange of bearing labels,
  regenerating the outer folds and rerunning the complete nested selection for every
  permutation (check L11);
* :func:`decide` - P1, P3, P2 and the wording of section 10.3;
* :func:`reproducible_band` - criterion R1.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats as sps_stats

from ..evaluation import classification_metrics, group_bootstrap_ci
from ._config import Band, FrozenProtocol
from ._features import BandCube
from ._selection import HEALTHY, binary_balanced_accuracy, outer_fold_of_bearing, run_arm

__all__ = [
    "CONCLUSIONS",
    "clopper_pearson",
    "decide",
    "marginal_interval",
    "paired_bootstrap_delta",
    "permutation_p_value",
    "permutation_test",
    "reproducible_band",
]


def _det_labels(damaged: NDArray[np.bool_]) -> NDArray[np.object_]:
    return np.where(damaged, "damaged", HEALTHY).astype(object)


def _ba_metric(t: NDArray[np.object_], p: NDArray[np.object_]) -> float:
    return float(classification_metrics(t, p)["balanced_accuracy"])


def marginal_interval(
    true_labels: ArrayLike,
    pred_labels: ArrayLike,
    groups: ArrayLike,
    *,
    replicates: int,
    seed: int,
    level: float = 0.95,
) -> tuple[float, float]:
    """S1: 95 % percentile bootstrap over bearings, not stratified (the v0.4 procedure)."""
    return group_bootstrap_ci(
        true_labels, pred_labels, groups, _ba_metric, n_boot=replicates, alpha=1 - level, seed=seed
    )


def paired_bootstrap_delta(
    true_damaged: ArrayLike,
    pred_a: ArrayLike,
    pred_b: ArrayLike,
    groups: ArrayLike,
    labels3: ArrayLike,
    *,
    replicates: int,
    seed: int,
    per_class_draws: int,
    level: float = 0.95,
) -> dict[str, Any]:
    """S2: class-stratified paired bearing bootstrap of BA(a) - BA(b).

    Each replicate draws ``per_class_draws`` bearings with replacement within each
    3-class label (classes in sorted order), pools their rows, and evaluates **both**
    arms on the same rows. Returns the point estimate, the percentile interval and
    the replicate distribution.
    """
    t = np.asarray(true_damaged, dtype=bool).ravel()
    a = np.asarray(pred_a, dtype=bool).ravel()
    b = np.asarray(pred_b, dtype=bool).ravel()
    g = np.asarray(groups, dtype=object).ravel()
    y3 = np.asarray(labels3, dtype=object).ravel()
    if not (t.size == a.size == b.size == g.size == y3.size) or t.size == 0:
        raise ValueError("all inputs must be non-empty and equally long")
    by_class: list[list[NDArray[np.intp]]] = []
    for cls in sorted(set(y3.tolist()), key=str):
        bearings = sorted(set(g[y3 == cls].tolist()), key=str)
        by_class.append([np.flatnonzero(g == bearing) for bearing in bearings])
    rng = np.random.default_rng(seed)
    deltas = np.empty(replicates)
    for r in range(replicates):
        parts = []
        for members in by_class:
            for i in rng.integers(0, len(members), size=per_class_draws):
                parts.append(members[i])
        idx = np.concatenate(parts)
        deltas[r] = binary_balanced_accuracy(t[idx], a[idx]) - binary_balanced_accuracy(
            t[idx], b[idx]
        )
    alpha = 1 - level
    lo, hi = np.quantile(deltas, [alpha / 2, 1 - alpha / 2])
    point = binary_balanced_accuracy(t, a) - binary_balanced_accuracy(t, b)
    return {
        "delta_ba": float(point),
        "ci95": [float(lo), float(hi)],
        "replicates": int(replicates),
        "seed": int(seed),
        "per_class_draws": int(per_class_draws),
        "distribution": deltas,
    }


def clopper_pearson(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Exact binomial interval for ``k / n``."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("need 0 <= k <= n and n > 0")
    alpha = 1 - level
    lo = 0.0 if k == 0 else float(sps_stats.beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(sps_stats.beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lo, hi


def permutation_p_value(null: ArrayLike, observed: float) -> tuple[float, int, int]:
    """``p = (1 + k) / (1 + N)`` with ``k = #{null >= observed}``; returns ``(p, k, N)``."""
    values = np.asarray(null, dtype=np.float64).ravel()
    n = int(values.size)
    k = int(np.sum(values >= observed))
    return (1 + k) / (1 + n), k, n


def permutation_test(
    cube: BandCube,
    protocol: FrozenProtocol,
    observed: float,
    *,
    permutations: int,
    seed: int,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """S3: empirical null of the complete V1 procedure (amendment section 10.2).

    For each permutation the 3-class labels are permuted among the bearings
    (class counts preserved), the outer folds are regenerated with the registered
    outer seed, and V1 (inner CV, delta rule, threshold) is rerun from scratch. Each
    permutation's fold assignment and selected bands are recorded (check L11).
    """
    groups = cube.column("group_id")
    y3 = cube.column("label")
    bearing_label: dict[str, str] = {}
    for gi, yi in zip(groups, y3, strict=True):
        bearing_label.setdefault(str(gi), str(yi))
    bearings = sorted(bearing_label)
    labels = [bearing_label[b] for b in bearings]
    primary = cube.column("operating_condition") == protocol.primary_condition
    rng = np.random.default_rng(seed)
    null = np.empty(permutations)
    assignments: list[list[int]] = []
    selections: list[list[Band]] = []
    for i in range(permutations):
        order = rng.permutation(len(bearings))
        permuted = {b: labels[j] for b, j in zip(bearings, order, strict=True)}
        y3_perm = np.array([permuted[str(g)] for g in groups], dtype=object)
        fold_of = outer_fold_of_bearing(
            groups[primary], y3_perm[primary], protocol.outer_k, protocol.outer_seed
        )
        arm = run_arm(cube, "V1", protocol, fold_of, labels3=y3_perm)
        true = y3_perm[arm.rows] != HEALTHY
        null[i] = binary_balanced_accuracy(true, arm.pred_damaged)
        assignments.append([fold_of[b] for b in bearings])
        selections.append(arm.selected_bands())
        if progress is not None:
            progress(i + 1, permutations)
    p, k, n = permutation_p_value(null, observed)
    lo, hi = clopper_pearson(k, n)
    return {
        "observed_ba": float(observed),
        "seed": int(seed),
        "permutations_requested": int(permutations),
        "permutations_completed": n,
        "k": k,
        "p": p,
        "exceedance_ci95_clopper_pearson": [lo, hi],
        "bearings": bearings,
        "null": null,
        "fold_assignments": assignments,
        "selected_bands": selections,
    }


#: Section 10.3 wording. "{delta}" is filled with "ΔBA = x [lo, hi]".
CONCLUSIONS: dict[str, str] = {
    "supported": (
        "Training-only band selection improved 900 rpm detection on unseen bearings under the "
        "pre-registered criteria."
    ),
    "inconclusive": (
        "Inconclusive: V1 beats the control, but its score is not distinguishable from the "
        "empirical permutation null."
    ),
    "p3_only": (
        "H1 not supported under the project's decision rule. The paired difference favours V1 "
        "({delta}) but is below the pre-registered threshold for a meaningful difference."
    ),
    "p1_only": "H1 not supported: the paired difference is not distinguishable from zero.",
    "no_meaningful": "H1 not supported: no meaningful improvement at the pre-registered criteria.",
    "negative": "H1 not supported: band selection did not help and may have hurt.",
}


def decide(
    *,
    v1_ci_low: float,
    c0_ba: float,
    delta_ba: float,
    delta_ci: Sequence[float],
    p_value: float,
    alpha: float,
) -> dict[str, Any]:
    """P1, P3, P2 and the reported conclusion (amendment section 10.3).

    Precedence where the table's rows overlap: all three hold; P1 and P3 hold;
    ΔBA < 0; P3 only; P1 only; otherwise "no meaningful improvement".
    """
    p1 = bool(v1_ci_low > c0_ba)
    p3 = bool(delta_ci[0] > 0)
    p2 = bool(p_value <= alpha)
    if p1 and p3 and p2:
        key = "supported"
    elif p1 and p3:
        key = "inconclusive"
    elif delta_ba < 0:
        key = "negative"
    elif p3:
        key = "p3_only"
    elif p1:
        key = "p1_only"
    else:
        key = "no_meaningful"
    delta_text = f"ΔBA = {delta_ba:.3f} [{delta_ci[0]:.3f}, {delta_ci[1]:.3f}]"
    return {
        "P1": p1,
        "P3": p3,
        "P2": p2,
        "H1_supported": key == "supported",
        "outcome": key,
        "conclusion": CONCLUSIONS[key].format(delta=delta_text),
    }


def _overlap_fraction(a: Band, b: Band) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    return inter / min(a[1] - a[0], b[1] - b[0])


def reproducible_band(selected: Sequence[Band], *, min_folds: int = 4) -> dict[str, Any]:
    """R1: in >= ``min_folds`` folds the selected band overlaps the modal band by >= 50 %
    of the narrower band's width.

    The modal band is the most frequently selected one; a tie in frequency is broken
    like the selection tie-break (wider bandwidth, then lower f_lo).
    """
    bands = [(int(b[0]), int(b[1])) for b in selected]
    if not bands:
        raise ValueError("no selected bands")
    counts: dict[Band, int] = {}
    for b in bands:
        counts[b] = counts.get(b, 0) + 1
    modal = sorted(counts, key=lambda b: (-counts[b], -(b[1] - b[0]), b[0]))[0]
    overlapping = sum(_overlap_fraction(b, modal) >= 0.5 for b in bands)
    return {
        "modal_band_hz": list(modal),
        "folds_overlapping": int(overlapping),
        "folds": len(bands),
        "R1": bool(overlapping >= min_folds),
    }
