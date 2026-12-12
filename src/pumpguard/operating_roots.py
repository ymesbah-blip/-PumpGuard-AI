"""Complete real-root search of a residual polynomial on [-1, 1] (Phase B, PB-G0a s.6).

The operating points of a pump in a well are the real roots of
``r(t) = H_pump(t) - H_sys(t)`` on the model domain, written in the scaled coordinate
``t in [-1, 1]``. This module implements the registered search rules:

* numerical resolution from a running error bound of Horner's scheme,
  ``e(t) = 8 n u sum |a_i| |t|^i`` with ``u = 2**-53``;
* critical points of ``r`` (real roots of ``r'``) split the domain into monotonic pieces;
  a piece whose end values have strictly opposite signs (each beyond its error bound) holds
  exactly one simple root, located by safeguarded Newton iteration inside the piece;
* a critical point is a tangent root only when ``|r(t_c)| <= e(t_c)``; a small but resolvable
  residual is a ``near_miss`` (no root); a flat critical point is an ``unresolved_cluster``;
* distinct roots are never merged by a separation tolerance;
* no root outside the domain is reported or inferred.

It is registered, not tuned: thresholds below are those of ``docs/research/v06-phase-b-g0a.md``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

__all__ = [
    "OUTCOMES",
    "UNIT_ROUNDOFF",
    "Root",
    "RootSearch",
    "error_bound",
    "polish_root",
    "search_unit_interval",
]

#: Unit roundoff of IEEE double precision.
UNIT_ROUNDOFF = 2.0**-53
#: Head-residual acceptance for every reported root (m).
HEAD_RESIDUAL_M = 1e-6
#: Imaginary-part filter for companion-matrix eigenvalues (scaled coordinate).
IMAG_TOL = 1e-7
#: Candidate window around the domain ends (scaled coordinate).
BOUNDARY_TOL = 1e-9

OUTCOMES = (
    "unique",
    "multiple",
    "coincident",
    "unresolved_cluster",
    "none_pump_head_below_system",
    "none_pump_head_above_system",
    "invalid_input",
    "invalid_curve",
    "root_search_inconsistent",
)


@dataclass(frozen=True)
class Root:
    """One operating point in the scaled coordinate ``t``."""

    t: float
    tangent: bool = False
    at_boundary: bool = False
    resolution_width: float | None = None

    @property
    def flags(self) -> tuple[str, ...]:
        out = []
        if self.tangent:
            out.append("tangent")
        if self.at_boundary:
            out.append("at_boundary")
        return tuple(out)


@dataclass(frozen=True)
class RootSearch:
    """Outcome of :func:`search_unit_interval`."""

    outcome: str
    roots: tuple[Root, ...] = ()
    near_miss: tuple[float, ...] = ()  # residual values (m) at non-root critical points
    clusters: tuple[tuple[float, float], ...] = ()  # (t_lo, t_hi) of unresolved regions
    #: (fewest, most) real roots still possible on [-1, 1]; set for ``unresolved_cluster``.
    root_count_range: tuple[int, int] | None = None
    reason: str = ""
    critical_points: tuple[float, ...] = field(default=(), compare=False)

    def __post_init__(self) -> None:
        if self.outcome not in OUTCOMES:
            raise ValueError(f"unknown outcome {self.outcome!r}")


# ------------------------------------------------------------------ helpers


def _horner(a: Sequence[float], t: float) -> float:
    r = 0.0
    for c in reversed(a):
        r = r * t + c
    return r


def error_bound(a: Sequence[float], t: float) -> float:
    """Registered evaluation-error bound ``8 n u sum |a_i| |t|^i`` of Horner's scheme."""
    n = max(len(a) - 1, 1)
    at = abs(t)
    s = 0.0
    p = 1.0
    for c in a:
        s += abs(c) * p
        p *= at
    return 8.0 * n * UNIT_ROUNDOFF * s


def _derivative(a: Sequence[float]) -> list[float]:
    d = [i * a[i] for i in range(1, len(a))]
    return d if d else [0.0]


def _trim(a: Sequence[float]) -> list[float]:
    """Drop leading coefficients with |a_i| <= 8 u sum|a_j| (degenerate degree)."""
    out = [float(c) for c in a]
    total = sum(abs(c) for c in out)
    while len(out) > 1 and abs(out[-1]) <= 8.0 * UNIT_ROUNDOFF * total:
        out.pop()
    return out


def polish_root(
    a: Sequence[float], lo: float, hi: float, start: float | None = None, max_iter: int = 200
) -> float:
    """Safeguarded Newton iteration for a root of ``a`` bracketed by ``[lo, hi]``.

    Requires ``a(lo)`` and ``a(hi)`` of strictly opposite signs. Takes a bisection step
    whenever the derivative is zero, the Newton step leaves the bracket, or ``|r|`` does
    not decrease. No iterate leaves ``[lo, hi]``.
    """
    f_lo, f_hi = _horner(a, lo), _horner(a, hi)
    if f_lo == 0.0:
        return lo
    if f_hi == 0.0:
        return hi
    if (f_lo > 0) == (f_hi > 0):
        raise ValueError("polish_root needs a sign change on [lo, hi]")
    d = _derivative(a)
    t = 0.5 * (lo + hi) if start is None or not lo <= start <= hi else float(start)
    f = _horner(a, t)
    for _ in range(max_iter):
        if f == 0.0:
            return t
        # keep the bracket
        if (f > 0) == (f_lo > 0):
            lo, f_lo = t, f
        else:
            hi = t
        slope = _horner(d, t)
        t_new = None
        if slope != 0.0 and math.isfinite(slope):
            cand = t - f / slope
            if lo < cand < hi:
                f_cand = _horner(a, cand)
                if abs(f_cand) < abs(f):
                    t_new, f_new = cand, f_cand
        if t_new is None:
            t_new = 0.5 * (lo + hi)
            f_new = _horner(a, t_new)
        if abs(t_new - t) <= 4.0 * UNIT_ROUNDOFF * max(1.0, abs(t)):
            return t_new
        t, f = t_new, f_new
    return t


def _resolved(
    d: Sequence[float], t0: float, limit: float, avoid_sign: bool | None
) -> tuple[float, float] | None:
    """First point from t0 towards ``limit`` (doubling steps) where ``|r'| > e'``.

    With ``avoid_sign`` given, the point must also have the opposite sign (``r' > 0`` differs
    from ``avoid_sign``). Returns ``(t, r'(t))`` or ``None`` when ``limit`` is reached first.
    """
    direction = 1.0 if limit > t0 else -1.0
    w = 4.0 * UNIT_ROUNDOFF * max(1.0, abs(t0))
    while True:
        t1 = t0 + direction * w
        if (t1 - limit) * direction >= 0:
            t1 = limit
        g1 = _horner(d, t1)
        if abs(g1) > error_bound(d, t1) and (avoid_sign is None or (g1 > 0) != avoid_sign):
            return t1, g1
        if t1 == limit:
            return None
        w *= 2.0


def _critical_points(a: Sequence[float]) -> list[float]:
    """Real roots of r' in (-1, 1) (PB-G0a section 6, "package versus verifier").

    Candidates are the companion-matrix eigenvalues of r' with ``|Im| <= 1e-7`` and real part
    in (-1, 1); exact duplicates from conjugate pairs are counted once. Each candidate is
    searched only up to half-way to its neighbours, and signs of r' count only where
    ``|r'| > e'`` (beyond its evaluation bound):

    * ``|r'(t0)| > e'(t0)``: on each side, the nearest point with the opposite resolved sign
      brackets a root of r', which is polished by the same safeguarded iteration as the roots
      of r (:func:`polish_root`: bracketed, bisection fallback);
    * ``|r'(t0)| <= e'(t0)``: the nearest resolved values on the two sides are compared. Opposite
      signs: one simple root, polished on that bracket. Same sign, or nothing resolved: t0 is a
      zero of r' at double precision without a sign change (for example a double root of r')
      and is kept as it is.

    A candidate with no resolved sign change and ``|r'(t0)| > e'(t0)`` is not a real critical
    point (for example the real part of a complex pair) and is dropped.
    """
    d = _trim(_derivative(a))
    if len(d) <= 1:
        return []
    eig = np.roots(np.asarray(d[::-1], dtype=np.float64))
    cands = sorted(
        {float(z.real) for z in eig if abs(z.imag) <= IMAG_TOL and -1.0 < float(z.real) < 1.0}
    )
    out: set[float] = set()
    for k, t0 in enumerate(cands):
        lo = -1.0 if k == 0 else 0.5 * (cands[k - 1] + t0)
        hi = 1.0 if k == len(cands) - 1 else 0.5 * (t0 + cands[k + 1])
        g0 = _horner(d, t0)
        if abs(g0) > error_bound(d, t0):
            for limit in (lo, hi):
                hit = _resolved(d, t0, limit, avoid_sign=g0 > 0)
                if hit is not None:
                    out.add(polish_root(d, min(t0, hit[0]), max(t0, hit[0]), start=t0))
            continue
        left = _resolved(d, t0, lo, None)
        right = _resolved(d, t0, hi, None)
        if left is not None and right is not None and (left[1] > 0) != (right[1] > 0):
            out.add(polish_root(d, left[0], right[0], start=t0))
        else:
            out.add(t0)
    return sorted(t for t in out if -1.0 < t < 1.0)


def _merge_intervals(iv: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for lo, hi in sorted(iv):
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


# ------------------------------------------------------------------ search


def search_unit_interval(
    coefficients: Sequence[float],
    *,
    pump_coefficients: Sequence[float] | None = None,
    system_coefficients: Sequence[float] | None = None,
) -> RootSearch:
    """All real roots of ``r(t) = sum a_i t^i`` on ``[-1, 1]``, with registered outcomes.

    ``pump_coefficients`` and ``system_coefficients`` (both in ``t``), when given, are used
    for the coincident-curve test ``|a_i| <= 8 u (sum|p_i| + sum|s_i|)`` for every ``i``.
    """
    a_raw = [float(c) for c in coefficients]
    if not a_raw or not all(math.isfinite(c) for c in a_raw):
        return RootSearch("invalid_input", reason="non-finite or empty residual coefficients")
    if pump_coefficients is not None and system_coefficients is not None:
        scale = sum(abs(float(c)) for c in pump_coefficients) + sum(
            abs(float(c)) for c in system_coefficients
        )
        if all(abs(c) <= 8.0 * UNIT_ROUNDOFF * scale for c in a_raw):
            return RootSearch("coincident", reason="pump and system curves coincide")
    elif all(c == 0.0 for c in a_raw):
        return RootSearch("coincident", reason="residual is identically zero")

    a = _trim(a_raw)
    if len(a) == 1:
        side = "none_pump_head_above_system" if a[0] > 0 else "none_pump_head_below_system"
        if a[0] == 0.0:
            return RootSearch("coincident", reason="residual is identically zero")
        return RootSearch(side, reason="constant residual")

    if len(a) == 2:  # degree 1: closed form (rule "degree 1"), with the boundary rule 4
        for t_end in (-1.0, 1.0):
            if abs(_horner(a, t_end)) <= error_bound(a, t_end):
                return RootSearch("unique", roots=(Root(t_end, at_boundary=True),))
        t_root = -a[0] / a[1]
        if -1.0 < t_root < 1.0:
            return RootSearch("unique", roots=(Root(t_root),))
        # the sign is constant on [-1, 1], so r(0) = a0 gives the side
        side = "none_pump_head_above_system" if a[0] > 0 else "none_pump_head_below_system"
        return RootSearch(side, reason="the only root of the linear residual lies outside")

    d2 = _derivative(_derivative(a))
    cps = _critical_points(a)

    # rule 6: critical points closer than 64 u max(1,|t|) are not resolvable
    clusters: list[tuple[float, float]] = []
    for t1, t2 in zip(cps[:-1], cps[1:], strict=False):
        if t2 - t1 <= 64.0 * UNIT_ROUNDOFF * max(1.0, abs(t1)):
            clusters.append((t1, t2))

    roots: list[Root] = []
    near: list[float] = []
    # rule 4: domain ends
    for t_end in (-1.0, 1.0):
        if abs(_horner(a, t_end)) <= error_bound(a, t_end):
            roots.append(Root(t_end, at_boundary=True))
    # rule 3: critical points
    for tc in cps:
        rc = _horner(a, tc)
        if abs(rc) > error_bound(a, tc):
            if abs(rc) <= HEAD_RESIDUAL_M:
                near.append(rc)
            continue
        r2 = abs(_horner(d2, tc))
        if r2 <= error_bound(d2, tc):
            clusters.append((tc, tc))
            continue
        width = 2.0 * math.sqrt(error_bound(a, tc) / (r2 / 2.0))
        roots.append(Root(tc, tangent=True, resolution_width=width))
    # rule 2: simple roots on monotonic pieces
    knots = [-1.0, *cps, 1.0]
    for lo, hi in zip(knots[:-1], knots[1:], strict=False):
        if hi <= lo:
            continue
        f_lo, f_hi = _horner(a, lo), _horner(a, hi)
        if abs(f_lo) <= error_bound(a, lo) or abs(f_hi) <= error_bound(a, hi):
            continue
        if (f_lo > 0) != (f_hi > 0):
            roots.append(Root(polish_root(a, lo, hi)))

    roots.sort(key=lambda r: r.t)
    # rule 7: overlap of a tangent root's resolution width with another root or critical point
    for r in roots:
        if r.tangent and r.resolution_width is not None:
            w = r.resolution_width
            others = [o.t for o in roots if o is not r] + [c for c in cps if c != r.t]
            if any(abs(o - r.t) <= w for o in others):
                clusters.append((r.t - w, r.t + w))
    if clusters:
        merged = _merge_intervals(clusters)
        firm = [r for r in roots if not any(lo <= r.t <= hi for lo, hi in merged)]
        n_cp = sum(1 for c in cps if any(lo <= c <= hi for lo, hi in merged))
        most = min(len(a) - 1, len(firm) + n_cp + len(merged))
        return RootSearch(
            "unresolved_cluster",
            roots=tuple(firm),
            clusters=tuple(merged),
            root_count_range=(len(firm), max(most, len(firm))),
            near_miss=tuple(near),
            reason="roots or critical points not resolvable at double precision",
            critical_points=tuple(cps),
        )
    # rule 8: acceptance check
    for r in roots:
        if abs(_horner(a, r.t)) > HEAD_RESIDUAL_M:
            return RootSearch(
                "root_search_inconsistent",
                roots=tuple(roots),
                reason=f"residual {_horner(a, r.t):.3g} m at t={r.t:.17g} exceeds 1e-6 m",
                critical_points=tuple(cps),
            )
    if not roots:
        values = [_horner(a, t) for t in knots]
        if all(v > 0 for v in values):
            return RootSearch(
                "none_pump_head_above_system", near_miss=tuple(near), critical_points=tuple(cps)
            )
        if all(v < 0 for v in values):
            return RootSearch(
                "none_pump_head_below_system", near_miss=tuple(near), critical_points=tuple(cps)
            )
        return RootSearch(
            "root_search_inconsistent",
            reason="residual changes sign but no root was isolated",
            critical_points=tuple(cps),
        )
    return RootSearch(
        "unique" if len(roots) == 1 else "multiple",
        roots=tuple(roots),
        near_miss=tuple(near),
        critical_points=tuple(cps),
    )
