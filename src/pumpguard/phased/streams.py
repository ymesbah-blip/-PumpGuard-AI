"""Development planning wells for the Phase D planning study (PD-G0a v3.1 section 10.2).

Planning wells use the public development entropy with seed IDs 2000-2999 only. They are
development wells: no key is involved. The Phase C development range (0-999) is unchanged.
"""

from __future__ import annotations

from ..phasec.streams import DEV_ENTROPY, WellStreams

__all__ = [
    "BENCHMARK_IDS",
    "PLANNING_CELL_IDS",
    "PLANNING_SEED_RANGE",
    "planning_seed_plan",
    "planning_streams",
]

PLANNING_SEED_RANGE = (2000, 2999)
#: Registration section 10.2: explicit allocation of the 1,000 planning wells.
PLANNING_CELL_IDS: dict[str, tuple[int, int]] = {
    "R0": (2000, 2299),
    "B2": (2300, 2499),
    "B3": (2500, 2649),
    "P2": (2650, 2849),
    "N2": (2850, 2999),
}
#: Registration section 10.8: the first 10 IDs of each cell's own block (timing only).
BENCHMARK_IDS: dict[str, tuple[int, int]] = {
    c: (lo, lo + 9) for c, (lo, _) in PLANNING_CELL_IDS.items()
}


def planning_streams(well_seed_id: int) -> WellStreams:
    """Streams of a planning well. Only seed IDs 2000-2999 are accepted."""
    if isinstance(well_seed_id, bool) or int(well_seed_id) != well_seed_id:
        raise ValueError("well_seed_id must be an integer")
    s = int(well_seed_id)
    if not PLANNING_SEED_RANGE[0] <= s <= PLANNING_SEED_RANGE[1]:
        raise ValueError("planning wells use seed IDs 2000-2999 only")
    return WellStreams(s, DEV_ENTROPY, "development-planning")


def planning_seed_plan() -> dict[str, list[int]]:
    plan = {c: list(range(lo, hi + 1)) for c, (lo, hi) in PLANNING_CELL_IDS.items()}
    if sum(len(v) for v in plan.values()) != 1000:
        raise RuntimeError("planning plan does not match registration 10.2")  # pragma: no cover
    return plan
