"""Nested, bearing-wise band selection and the arms of amendment section 7.

Data flow (leakage checks L1-L4):

* outer folds are built from bearings and their 3-class labels only
  (:func:`outer_fold_of_bearing`, the v0.4 assignment, check L5);
* :func:`select_band_nested` and :func:`select_band_kurtosis` receive **only the
  rows of the outer-training bearings**; they have no access to the test rows;
* the outer-test rows are passed only to the frozen band and threshold
  (``score > threshold``).

The threshold fit (:func:`fit_threshold`) is exactly
:meth:`pumpguard.baselines.EnvelopeRule.fit` in detection mode, written on arrays
so that the permutation test (9 999 nested runs) is affordable; a test checks the
two agree.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from ..baselines import EnvelopeRule, best_threshold
from ..evaluation import stratified_group_kfold
from ._config import Band, FrozenProtocol
from ._features import BandCube

__all__ = [
    "ARMS",
    "ArmResult",
    "apply_delta_rule",
    "FoldFit",
    "binary_balanced_accuracy",
    "fit_threshold",
    "outer_fold_of_bearing",
    "pick_band",
    "run_arm",
    "select_band_kurtosis",
    "select_band_nested",
]

HEALTHY = "healthy"
#: Absolute tolerance for "equal" inner scores (tie-break) and for the delta rule.
#: Scores are ratios of small integers; this only absorbs floating-point rounding.
SCORE_ATOL = 1e-12

BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.intp]

#: Arm name -> (rows used, band rule). See amendment section 7.
ARMS: dict[str, dict[str, str]] = {
    "V1": {"rows": "primary", "selection": "nested", "candidates": "eligible"},
    "C0": {"rows": "primary", "selection": "fixed_D0", "candidates": "none"},
    "R0": {"rows": "all", "selection": "fixed_D0", "candidates": "none"},
    "V1-45": {"rows": "primary", "selection": "nested", "candidates": "full"},
    "V2": {"rows": "primary", "selection": "kurtosis", "candidates": "eligible"},
    "VG": {"rows": "all", "selection": "nested", "candidates": "eligible"},
}


# ------------------------------------------------------------------ primitives


def fit_threshold(score: ArrayLike, damaged: ArrayLike) -> float:
    """Detection threshold of :class:`~pumpguard.baselines.EnvelopeRule` on arrays.

    Maximises training balanced accuracy of ``score > t``; an inverted rule is never
    accepted (the threshold is then set above every training score).
    """
    s = np.asarray(score, dtype=np.float64).ravel()
    if not np.all(np.isfinite(s)):
        raise ValueError("non-finite envelope scores in the training rows")
    t, direction, _ = best_threshold(s, np.asarray(damaged, dtype=bool))
    return t if direction > 0 else float(np.max(s)) + 1.0


def binary_balanced_accuracy(true_damaged: ArrayLike, pred_damaged: ArrayLike) -> float:
    """Mean recall over the classes present, as :func:`classification_metrics` defines it."""
    t = np.asarray(true_damaged, dtype=bool).ravel()
    p = np.asarray(pred_damaged, dtype=bool).ravel()
    if t.size == 0 or t.size != p.size:
        raise ValueError("true and predicted labels must be non-empty and equally long")
    recalls = [float(np.mean(p[t == cls] == cls)) for cls in (False, True) if np.any(t == cls)]
    return float(np.mean(recalls))


def pick_band(scores: dict[Band, float]) -> Band:
    """Highest score; ties broken by wider bandwidth, then lower f_lo (section 9.2)."""
    if not scores:
        raise ValueError("no candidate bands")
    best = max(scores.values())
    tied = [b for b, s in scores.items() if s >= best - SCORE_ATOL]
    return sorted(tied, key=lambda b: (-(b[1] - b[0]), b[0]))[0]


def apply_delta_rule(scores: dict[Band, float], best: Band, d0: Band, delta: float) -> Band:
    """``best`` if ``S[best] >= S[D0] + delta`` (up to rounding), else D0 (section 9.2)."""
    return best if scores[best] - scores[d0] >= delta - SCORE_ATOL else d0


# ------------------------------------------------------------------ outer folds


def outer_fold_of_bearing(
    groups: ArrayLike, labels3: ArrayLike, n_splits: int, seed: int
) -> dict[str, int]:
    """Bearing -> outer fold index, via the v0.4 ``stratified_group_kfold``."""
    g = np.asarray(groups, dtype=object).ravel()
    folds = stratified_group_kfold(g, labels3, n_splits=n_splits, seed=seed)
    out: dict[str, int] = {}
    for k, (_, test) in enumerate(folds):
        for bearing in set(g[test]):
            out[str(bearing)] = k
    return out


# ------------------------------------------------------------------ selection


@dataclass
class FoldFit:
    """What one outer fold fitted, from its training rows only."""

    fold: int
    train_bearings: list[str]
    test_bearings: list[str]
    band: Band
    threshold: float
    best_band: Band | None = None
    fell_back: bool = False
    inner_scores: dict[Band, float] = field(default_factory=dict)
    inner_folds: list[dict[str, list[str]]] = field(default_factory=list)
    kurtosis_medians: dict[Band, float] = field(default_factory=dict)

    @property
    def inner_score_selected(self) -> float:
        return self.inner_scores.get(self.band, float("nan"))

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "fold": self.fold,
            "train_bearings": self.train_bearings,
            "test_bearings": self.test_bearings,
            "band_hz": list(self.band),
            "threshold": self.threshold,
        }
        if self.inner_scores:
            out["best_band_hz"] = list(self.best_band) if self.best_band else None
            out["fell_back_to_D0"] = self.fell_back
            out["inner_score_selected"] = self.inner_score_selected
            out["inner_folds"] = self.inner_folds
        return out


def select_band_nested(
    score: NDArray[np.float64],
    bands: Sequence[Band],
    labels3: ArrayLike,
    groups: ArrayLike,
    *,
    candidates: Sequence[Band],
    d0: Band,
    delta: float,
    inner_k: int,
    seed: int,
) -> tuple[Band, Band, dict[Band, float], list[dict[str, list[str]]]]:
    """Inner-CV band selection of amendment section 9.2, on training rows only.

    ``score`` is ``(len(bands), n_training_rows)`` (max envelope ratio). Returns
    ``(b_star, b_best, S, inner_folds)``: ``b_star = b_best`` if
    ``S[b_best] >= S[D0] + delta``, else D0.
    """
    y3 = np.asarray(labels3, dtype=object).ravel()
    g = np.asarray(groups, dtype=object).ravel()
    if score.shape != (len(bands), y3.size) or g.size != y3.size:
        raise ValueError("score must be (n_bands, n_rows) with one label and group per row")
    damaged = y3 != HEALTHY
    inner = stratified_group_kfold(g, y3, n_splits=inner_k, seed=seed)
    index = {b: i for i, b in enumerate(bands)}
    scores: dict[Band, float] = {}
    for band in dict.fromkeys([*candidates, d0]):
        row = score[index[band]]
        pooled = np.zeros(y3.size, dtype=bool)
        for tr, va in inner:
            pooled[va] = row[va] > fit_threshold(row[tr], damaged[tr])
        scores[band] = binary_balanced_accuracy(damaged, pooled)
    best = pick_band({b: scores[b] for b in candidates})
    chosen = apply_delta_rule(scores, best, d0, delta)
    folds = [
        {"train": sorted(set(map(str, g[tr]))), "validation": sorted(set(map(str, g[va])))}
        for tr, va in inner
    ]
    return chosen, best, scores, folds


def select_band_kurtosis(
    sk: NDArray[np.float64], bands: Sequence[Band], *, candidates: Sequence[Band]
) -> tuple[Band, dict[Band, float]]:
    """Arm V2: largest median spectral kurtosis over the training rows; no labels."""
    index = {b: i for i, b in enumerate(bands)}
    medians = {b: float(np.median(sk[index[b]])) for b in candidates}
    return pick_band(medians), medians


# ------------------------------------------------------------------ arms


@dataclass
class ArmResult:
    """Pooled outer predictions of one arm and what each fold fitted."""

    arm: str
    rows: IntArray
    pred_damaged: BoolArray
    folds: list[FoldFit]
    pred_diagnosis: NDArray[np.object_] | None = None

    def selected_bands(self) -> list[Band]:
        return [f.band for f in self.folds]


def _rows_for(cube: BandCube, which: str, primary: str) -> IntArray:
    if which == "all":
        return np.arange(cube.n_segments)
    return np.flatnonzero(cube.column("operating_condition") == primary)


def run_arm(
    cube: BandCube,
    arm: str,
    protocol: FrozenProtocol,
    fold_of_bearing: dict[str, int],
    *,
    labels3: NDArray[np.object_] | None = None,
    delta: float | None = None,
    diagnosis: bool = False,
    only_folds: Sequence[int] | None = None,
) -> ArmResult:
    """Run one arm over the outer folds given by ``fold_of_bearing``.

    ``labels3`` overrides the cube's labels (used by the permutation test). ``delta``
    overrides the registered delta (used only for the delta = 0 sensitivity analysis).
    ``diagnosis=True`` also fits the 3-class envelope rule on the fold's band.
    ``only_folds`` runs a subset of folds (leakage canaries); predictions of the other
    folds' test rows are then left ``False``.
    """
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}; choose from {list(ARMS)}")
    spec = ARMS[arm]
    y3_all = cube.column("label") if labels3 is None else np.asarray(labels3, dtype=object)
    groups_all = cube.column("group_id")
    rows = _rows_for(cube, spec["rows"], protocol.primary_condition)
    if rows.size == 0:
        raise ValueError(f"arm {arm}: no rows for its data set")
    y3, groups = y3_all[rows], groups_all[rows]
    damaged = y3 != HEALTHY
    score = cube.score[:, rows]
    sk = cube.sk[:, rows]
    bands = cube.bands
    d0 = protocol.bands.d0
    candidates = {"eligible": protocol.bands.eligible, "full": protocol.bands.full}.get(
        spec["candidates"], ()
    )
    fold_ids = np.array([fold_of_bearing[str(b)] for b in groups])
    pred = np.zeros(rows.size, dtype=bool)
    pred_diag = np.empty(rows.size, dtype=object) if diagnosis else None
    fits: list[FoldFit] = []
    for k in sorted(set(fold_ids.tolist())):
        if only_folds is not None and k not in only_folds:
            continue
        train, test = np.flatnonzero(fold_ids != k), np.flatnonzero(fold_ids == k)
        fit = FoldFit(
            fold=int(k),
            train_bearings=sorted(set(map(str, groups[train]))),
            test_bearings=sorted(set(map(str, groups[test]))),
            band=d0,
            threshold=float("nan"),
        )
        # ---- selection: training rows only
        if spec["selection"] == "nested":
            fit.band, fit.best_band, fit.inner_scores, fit.inner_folds = select_band_nested(
                score[:, train],
                bands,
                y3[train],
                groups[train],
                candidates=candidates,
                d0=d0,
                delta=protocol.delta if delta is None else delta,
                inner_k=protocol.inner_k,
                seed=protocol.inner_seed_base + int(k),
            )
            fit.fell_back = fit.band == d0 and fit.best_band != d0
        elif spec["selection"] == "kurtosis":
            fit.band, fit.kurtosis_medians = select_band_kurtosis(
                sk[:, train], bands, candidates=candidates
            )
        b = bands.index(fit.band)
        fit.threshold = fit_threshold(score[b, train], damaged[train])
        # ---- outer test rows: frozen band and threshold only
        pred[test] = score[b, test] > fit.threshold
        if pred_diag is not None:
            pred_diag[test] = _diagnose(cube, rows, b, train, test, y3)
        fits.append(fit)
    return ArmResult(arm=arm, rows=rows, pred_damaged=pred, folds=fits, pred_diagnosis=pred_diag)


def _diagnose(
    cube: BandCube,
    rows: IntArray,
    b: int,
    train: IntArray,
    test: IntArray,
    y3: NDArray[np.object_],
) -> NDArray[np.object_]:
    frame = pd.DataFrame(
        {"env_bpfo_ratio": cube.bpfo[b, rows], "env_bpfi_ratio": cube.bpfi[b, rows]}
    )
    rule = EnvelopeRule("diagnosis").fit(frame.iloc[train], y3[train])
    return rule.predict(frame.iloc[test])
