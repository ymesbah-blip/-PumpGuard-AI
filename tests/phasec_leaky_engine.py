"""DELIBERATELY LEAKY test-only engines: the positive leakage controls of PC-G1.

``leaky_pipeline`` reads the true wear rate and turns it into its prior. ``field_leak``
builds one leaky pipeline per hidden realisation field (truth, event and outcome metadata):
each lets that field's value perturb the prior. The import-graph check and the
truth-randomisation identity test must detect them. They are never used in any evaluation
and are not part of the package.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, is_dataclass, replace
from typing import Any

import numpy as np

from pumpguard.phasec.harness import arm_prior, run_engines
from pumpguard.phasec.truthgen import WellRealisation  # the leak: a truth type


def leaky_pipeline(r: WellRealisation) -> dict[str, Any]:
    rate = r.params.wear_rate  # the leak: hidden truth read by the "engine"
    prior = replace(arm_prior("A-match"), wear_rate_range=(rate, rate))
    return run_engines(r.measurements, prior)


def _digest(value: Any) -> int:
    def enc(v: Any) -> Any:
        if isinstance(v, np.ndarray):
            return hashlib.sha256(v.tobytes()).hexdigest()
        if is_dataclass(v) and not isinstance(v, type):
            return enc(asdict(v))
        if isinstance(v, dict):
            return {str(k): enc(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [enc(x) for x in v]
        return repr(v)

    return int(hashlib.sha256(json.dumps(enc(value), sort_keys=True).encode()).hexdigest(), 16)


def field_leak(field: str) -> Callable[[WellRealisation], dict[str, Any]]:
    """A pipeline whose prior depends on hidden field ``field`` (the leak)."""

    def pipeline(r: WellRealisation) -> dict[str, Any]:
        k = 1.0 + (_digest(getattr(r, field)) % 997) / 997.0
        base = arm_prior("A-match")
        lo, hi = base.wear_rate_range
        return run_engines(r.measurements, replace(base, wear_rate_range=(lo * k, hi * k)))

    return pipeline
