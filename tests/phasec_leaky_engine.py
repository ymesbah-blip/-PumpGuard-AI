"""DELIBERATELY LEAKY test-only engine: the positive leakage control of PC-G1.

It reads hidden truth (the true wear rate) and turns it into its prior. The import-graph
check and the truth-randomisation identity test must both detect it. It is never used in
any evaluation and is not part of the package.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from pumpguard.phasec.harness import arm_prior, run_engines
from pumpguard.phasec.truthgen import WellRealisation  # the leak: a truth type


def leaky_pipeline(r: WellRealisation) -> dict[str, Any]:
    rate = r.params.wear_rate  # the leak: hidden truth read by the "engine"
    prior = replace(arm_prior("A-match"), wear_rate_range=(rate, rate))
    return run_engines(r.measurements, prior)
