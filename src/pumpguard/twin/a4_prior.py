"""The independent twin prior of v0.6 Phase A, A4 (registered, D-35).

The values are the absolute numbers of ``docs/research/v06-a4-preregistration.md`` section 3.1,
fixed before any A4 run. They are written here as literals: this module reads nothing from the
simulator's truth prior, and ``tests/test_a4.py`` checks that by inspecting this file. Their
independence is procedural, not externally established (registration section 3.2).
"""

from __future__ import annotations

from .plant import FleetPrior

__all__ = ["A4_INDEPENDENT_PRIOR"]

A4_INDEPENDENT_PRIOR = FleetPrior(
    wear_rate_range=(0.00005, 0.0008),
    wear_noise_per_day=0.0002,
    onset_mean_days=800.0,
    growth_range=(0.01, 0.06),
    initial_severity=0.05,
    failure_severity=1.0,
)
