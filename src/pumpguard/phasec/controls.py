"""Truth-isolation controls of Phase C (registration section 11; H6.1 decided in PC-G1).

* :func:`randomised_truth`: the same measurements with another well's hidden truth.
* :func:`truth_randomisation_identity`: runs a pipeline on a realisation and on truth-
  randomised copies and compares the canonical bytes of its outputs. A pipeline that only
  reads measurements gives identical bytes; one that reads truth does not (the positive
  leakage control in ``tests/phasec_leaky_engine.py`` must be detected).
* :func:`import_violations`: static import-graph and attribute check of a source file.

Evaluation-side code; the engines, the advisor, the exporters and :mod:`.harness` never
import it.
"""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from typing import Any

from .harness import canonical_bytes
from .truthgen import WellRealisation

__all__ = [
    "TRUTH_ATTRIBUTES",
    "TRUTH_MODULES",
    "TRUTH_NAMES",
    "import_violations",
    "randomised_truth",
    "truth_randomisation_identity",
]

#: Phase C modules that hold or build truth.
TRUTH_MODULES = frozenset({"truthgen", "oracle", "controls"})
#: Names that carry Phase C truth.
TRUTH_NAMES = frozenset(
    {"WellRealisation", "TruthParams", "generate_well", "oracle_site", "randomised_truth",
     "draw_parameters", "well_on_day", "truthgen", "oracle", "controls"}
)  # fmt: skip
#: Attributes of a realisation that hold truth.
TRUTH_ATTRIBUTES = frozenset(
    {"truth", "params", "delta_ref", "event", "numerical_failure", "rejections", "summary"}
)


def randomised_truth(r: WellRealisation, donor: WellRealisation) -> WellRealisation:
    """``r``'s measurements with ``donor``'s hidden truth (parameters, trajectory, event)."""
    return replace(
        r,
        params=donor.params,
        delta_ref=donor.delta_ref,
        truth=donor.truth,
        event=donor.event,
        rejections=donor.rejections,
        cell=donor.cell,
    )


def truth_randomisation_identity(
    pipeline: Callable[[WellRealisation], Any],
    realisation: WellRealisation,
    donors: Sequence[WellRealisation],
) -> dict[str, Any]:
    """Identical output bytes for every truth-randomised copy? (H6.1)"""
    ref = canonical_bytes(pipeline(realisation))
    digests = [hashlib.sha256(ref).hexdigest()]
    identical = True
    for d in donors:
        if d.params == realisation.params:
            raise ValueError("a donor must carry different truth")
        out = canonical_bytes(pipeline(randomised_truth(realisation, d)))
        digests.append(hashlib.sha256(out).hexdigest())
        identical = identical and out == ref
    return {"identical": identical, "sha256": digests, "n_donors": len(donors)}


def import_violations(
    source: str,
    *,
    modules: Iterable[str] = TRUTH_MODULES,
    names: Iterable[str] = TRUTH_NAMES,
    attributes: Iterable[str] = TRUTH_ATTRIBUTES,
) -> list[str]:
    """Imports of truth modules, uses of truth names and reads of truth attributes."""
    mods, nms, attrs = set(modules), set(names), set(attributes)
    out: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            parts = set((node.module or "").split("."))
            got = ({a.name for a in node.names} & (nms | mods)) | (parts & mods)
            if got:
                out.append(f"line {node.lineno}: imports {sorted(got)}")
        elif isinstance(node, ast.Import):
            for a in node.names:
                if set(a.name.split(".")) & mods:
                    out.append(f"line {node.lineno}: imports {a.name}")
        elif isinstance(node, ast.Name) and node.id in nms:
            out.append(f"line {node.lineno}: uses {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in attrs:
            out.append(f"line {node.lineno}: reads .{node.attr}")
    return out
