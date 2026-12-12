"""Interval methods of the Phase C registration (section 8.2), for development use in PC-G2.

* :func:`clopper_pearson`: exact single-proportion bounds from beta quantiles (valid with 0
  or n events).
* :func:`wilson`: Wilson score limits for one proportion.
* :func:`newcombe_paired`: Newcombe (1998) method 10, the paired hybrid-score interval with
  the continuity-corrected phi. Implemented from the paper and tested against all 18 rows of
  its Table III. The paper keeps a negative phi; it does **not** truncate phi at 0 (see
  erratum E-2 in ``docs/research/v06-phase-c-errata.md``).
* :func:`cluster_bootstrap`: well-level percentile bootstrap.

These functions see numbers only; they never import truth or engine code.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np
from scipy.stats import beta, norm

__all__ = [
    "bootstrap_indices",
    "clopper_pearson",
    "cluster_bootstrap",
    "newcombe_paired",
    "wilson",
]


def clopper_pearson(x: int, n: int, level: float, *, sided: str = "two") -> tuple[float, float]:
    """Exact bounds. ``sided="two"``: the (1-level)/2 tails; ``"one"``: each bound is the
    one-sided ``level`` bound in its own direction (registration 8.2 conventions)."""
    if not 0 <= x <= n or n <= 0:
        raise ValueError("need 0 <= x <= n and n > 0")
    a = (1.0 - level) / 2.0 if sided == "two" else 1.0 - level
    lo = 0.0 if x == 0 else float(beta.ppf(a, x, n - x + 1))
    hi = 1.0 if x == n else float(beta.ppf(1.0 - a, x + 1, n - x))
    return lo, hi


def wilson(x: int, n: int, z: float) -> tuple[float, float]:
    p = x / n
    c = z * z
    den = 1.0 + c / n
    mid = (p + c / (2.0 * n)) / den
    hw = z * math.sqrt(p * (1.0 - p) / n + c / (4.0 * n * n)) / den
    return mid - hw, mid + hw


def newcombe_paired(e: int, f: int, g: int, h: int, level: float = 0.95) -> tuple[float, float]:
    """Newcombe (1998) method 10 for the paired difference (e + f)/n - (e + g)/n.

    Cells follow the paper: e = both yes, f = first only, g = second only, h = neither.
    phi = (eh - fg) / sqrt((e+f)(g+h)(e+g)(f+h)); 0 if that denominator is 0; when eh > fg
    the numerator is max(eh - fg - n/2, 0). A negative phi is used as it is.
    """
    n = e + f + g + h
    if n <= 0 or min(e, f, g, h) < 0:
        raise ValueError("cell counts must be >= 0 with n > 0")
    z = float(norm.ppf(1.0 - (1.0 - level) / 2.0))
    p1, p2 = (e + f) / n, (e + g) / n
    l2, u2 = wilson(e + f, n, z)
    l3, u3 = wilson(e + g, n, z)
    den = (e + f) * (g + h) * (e + g) * (f + h)
    num = float(e * h - f * g)
    if e * h > f * g:
        num = max(e * h - f * g - n / 2.0, 0.0)
    phi = 0.0 if den == 0 else num / math.sqrt(den)
    dl2, du2, dl3, du3 = p1 - l2, u2 - p1, p2 - l3, u3 - p2
    d = math.sqrt(max(dl2**2 - 2.0 * phi * dl2 * du3 + du3**2, 0.0))
    u = math.sqrt(max(du2**2 - 2.0 * phi * du2 * dl3 + dl3**2, 0.0))
    diff = (f - g) / n
    return diff - d, diff + u


def bootstrap_indices(n_units: int, n_resamples: int, rng: np.random.Generator) -> np.ndarray:
    """One resample matrix (rows = resamples) of unit indices, drawn in one call."""
    return rng.integers(0, n_units, size=(n_resamples, n_units))


def cluster_bootstrap(
    units: Sequence[Any],
    statistic: Callable[[list[Any]], float | None],
    idx: np.ndarray,
    levels: Sequence[float] = (0.95, 0.99),
) -> dict[str, Any]:
    """Percentile intervals of ``statistic`` over well-level resamples ``idx``.

    A resample whose statistic is ``None`` (zero denominator) is "undefined": counted and
    excluded. With more than 1 % undefined the interval is "not estimable".
    """
    point = statistic(list(units))
    vals = []
    undefined = 0
    for row in idx:
        v = statistic([units[i] for i in row])
        if v is None or not math.isfinite(v):
            undefined += 1
        else:
            vals.append(v)
    out: dict[str, Any] = {
        "point": point,
        "resamples": int(idx.shape[0]),
        "undefined": undefined,
        "estimable": undefined <= 0.01 * idx.shape[0] and len(vals) > 0,
    }
    arr = np.asarray(vals)
    for lv in levels:
        key = f"{round(lv * 100)}"
        if not out["estimable"]:
            out[key] = None
            continue
        lo, hi = np.percentile(arr, [50 * (1 - lv), 50 * (1 + lv)])
        out[key] = {"lo": float(lo), "hi": float(hi), "half_width": float((hi - lo) / 2)}
    return out
