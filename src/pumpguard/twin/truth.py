"""Serialisation of the simulator's hidden truth (v0.6 Phase A, A1 and A2).

Everything a synthetic run knows that a real operator would not is written here, and only
here: the pump's true stage wear and bearing damage, the true flow, the injected sensor
drifts, the hidden pump life, the true fleet prior, and the cost accounting computed from
the true flow. The result goes into the timeline's top-level ``truth`` block.

The condition engines, the advisor, the decision log and the operational part of the
timeline never import this module or read its output (``tests/test_truth_isolation.py``).
Truth is for evaluation and for the viewer's truth toggle only.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .plant import EspPlant
    from .simulation import TwinScenario, UnitResult

__all__ = ["TRUTH_SCHEMA_VERSION", "truth_day", "truth_document"]

#: Version of the ``truth`` block layout.
TRUTH_SCHEMA_VERSION = 1

TRUTH_NOTE = (
    "Simulator ground truth and evaluation-only quantities. Hidden from the condition "
    "engines, the advisor and the decision log; never available from a real well."
)


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


def truth_day(
    plant: EspPlant, day: int, running: bool, lost_production_usd: float
) -> dict[str, Any]:
    """The day's hidden plant state and the true lost production up to that day."""
    return {
        "day": day,
        "wear": _r(plant.pump.wear),
        "bearing": _r(plant.pump.bearing),
        "flow_bpd": _r(plant.true_flow_bpd() if running else 0.0, 1),
        "sensor_bias": {
            "flow_rel": _r(plant.drift_bias("flow", day), 4),
            "intake_bar": _r(plant.drift_bias("intake", day), 3),
            "discharge_bar": _r(plant.drift_bias("discharge", day), 3),
        },
        "lost_production_usd": _r(lost_production_usd, 0),
    }


def truth_document(scenario: TwinScenario, result: UnitResult) -> dict[str, Any]:
    """The timeline's ``truth`` block for one recorded run."""
    sc = scenario
    return {
        "truth_schema_version": TRUTH_SCHEMA_VERSION,
        "note": TRUTH_NOTE,
        "scenario": {
            "first_life": asdict(sc.first_life) if sc.first_life else None,
            "drifts": [asdict(d) for d in sc.drifts],
            "prior": asdict(sc.prior),
            "twin_prior_differs_from_truth": sc.twin_prior != sc.prior,
        },
        "summary": result.summary(),
        "days": result.truth_days,
    }
