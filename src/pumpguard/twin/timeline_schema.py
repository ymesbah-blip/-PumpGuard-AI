# ruff: noqa: E501  (the rule table below is easier to read unwrapped)
"""Layer contract for the twin timeline (v0.6 Phase A, A1).

Every value in a timeline written by :func:`pumpguard.twin.simulation.write_timeline` is
tagged here with:

* a **layer**: what kind of value it is (:data:`LAYERS`);
* a **unit**;
* a **source**: which component produced it;
* a **timestamp**: when it applies (:data:`TIMESTAMPS`).

Tags are attached to field paths, not repeated inside the file: ``days/*/measured/flow_bpd``
names the field ``flow_bpd`` in the ``measured`` block of every day record. A path segment
``*`` stands for any list index or key, and ``[]`` marks a list of plain values. The first
matching rule wins. :func:`validate` checks that every value in a file is tagged and that
simulator truth appears only in the top-level ``truth`` block. :func:`migrate` reads
timelines written before schema 3 into the same layout without letting truth leave that
block. The rule table is also rendered in ``docs/twin-timeline-schema.md``.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

__all__ = [
    "EVIDENCE_LAYERS",
    "FIELDS",
    "LAYERS",
    "METADATA_LAYERS",
    "NOT_APPLICABLE",
    "TIMESTAMPS",
    "FieldRule",
    "ValidationReport",
    "classify",
    "leaf_paths",
    "migrate",
    "rules_markdown",
    "validate",
]

#: The six scientific evidence layers of the Phase A definition (A1).
EVIDENCE_LAYERS: dict[str, str] = {
    "truth": "simulator ground truth or a quantity computed from it; evaluation only",
    "measurement": "a reading as a real well would supply it (simulated here)",
    "physics_prediction": "a value computed by a physics or reference model",
    "estimate": "a condition estimate, finding or advice from the twin's engines",
    "uncertainty": "the spread or interval belonging to an estimate or reference",
    "illustration": "a value that only drives a display, with no physical meaning",
}

#: Non-evidential metadata (owner clarification 2026-12-11, D-34): configuration,
#: identifiers, provenance and event or decision bookkeeping. ``context`` is not scientific
#: evidence, never holds hidden simulator truth or a truth-derived research metric, and its
#: values do not depend on the truth (checked by :func:`validate` and the tests).
METADATA_LAYERS: dict[str, str] = {
    "context": "metadata: configuration, identifiers, provenance and event or decision bookkeeping; not evidence",
}

LAYERS: dict[str, str] = {**EVIDENCE_LAYERS, **METADATA_LAYERS}

#: Explicit marker for a value that has no physical unit (text, identifier, flag, version,
#: or an empty-list marker) or no time of its own.
NOT_APPLICABLE = "n/a"

#: When a value applies.
TIMESTAMPS: dict[str, str] = {
    "run": "the whole run (fixed for the file)",
    "day": "the simulation day of its record (`day`; calendar date `start_date + day`)",
    "event": "the event's simulation day",
    "recommendation": "the recommendation's simulation day",
    "decision": "`decided_at`, on the run's simulated calendar",
    NOT_APPLICABLE: "not time-dependent: file format, provenance or definitions",
}

# Fields that describe the file itself rather than any moment of the run.
_TIMELESS = frozenset({
    "synthetic", "schema_version", "migrated_from_schema", "disclaimer", "generator",
    "generator_version", "indices/*", "truth/truth_schema_version", "truth/note",
})  # fmt: skip


@dataclass(frozen=True)
class FieldRule:
    pattern: str
    layer: str
    unit: str
    source: str

    @property
    def timestamp(self) -> str:
        if self.pattern in _TIMELESS:
            return NOT_APPLICABLE
        head = self.pattern.split("/", 1)[0]
        if head in ("days",) or self.pattern.startswith("truth/days/"):
            return "day"
        if head == "events":
            return "event"
        if self.pattern.startswith("truth/legacy_evidence/"):
            return "recommendation"
        if head == "decisions":
            return "decision" if self.pattern.endswith(("decided_at", "approved", "operator",
                                                        "comment")) else "recommendation"  # fmt: skip
        return "run"


# pattern | layer | unit | source. Order matters: the first match wins.
_SPEC = """
truth/truth_schema_version                | truth       | n/a      | pumpguard.twin.truth
truth/note                                | truth       | n/a      | pumpguard.twin.truth
truth/scenario/first_life/wear_rate_per_day | truth     | fraction of head/d | hidden pump life
truth/scenario/first_life/bearing_onset_day | truth     | day      | hidden pump life
truth/scenario/first_life/bearing_growth_per_day | truth | severity/d | hidden pump life
truth/scenario/first_life                 | truth       | n/a      | hidden pump life (drawn from the prior)
truth/scenario/drifts/*/sensor            | truth       | n/a      | injected sensor drift
truth/scenario/drifts/*/start_day         | truth       | day      | injected sensor drift
truth/scenario/drifts/*/rate_per_day      | truth       | bar/d (flow: fraction/d) | injected sensor drift
truth/scenario/drifts/[]                  | truth       | n/a      | injected sensor drift (none)
truth/scenario/prior/*_range/[]           | truth       | as named | true fleet prior
truth/scenario/prior/*                    | truth       | as named | true fleet prior
truth/scenario/prior                      | truth       | n/a      | true fleet prior (unknown for migrated files)
truth/scenario/twin_prior_differs_from_truth | truth    | n/a      | scenario
truth/summary/*_usd                       | truth       | USD      | true cost accounting (evaluation only)
truth/summary/produced_bbl                | truth       | bbl      | true production (evaluation only)
truth/summary/*                           | truth       | as named | true cost accounting (evaluation only)
truth/summary                             | truth       | n/a      | true cost accounting (evaluation only)
truth/days/*/day                          | truth       | day      | simulation calendar
truth/days/*/wear                         | truth       | fraction of head | hidden plant state
truth/days/*/bearing                      | truth       | severity | hidden plant state
truth/days/*/flow_bpd                     | truth       | bbl/d    | hidden plant state
truth/days/*/sensor_bias/flow_rel         | truth       | fraction | injected sensor drift
truth/days/*/sensor_bias/*                | truth       | bar      | injected sensor drift
truth/days/*/lost_production_usd          | truth       | USD      | true cost accounting (cumulative)
truth/legacy_evidence/*/*                 | truth       | as named | truth found in a pre-schema-3 recommendation
truth/days/[]                             | truth       | n/a      | (no recorded days)
synthetic                                 | context     | n/a      | generator
schema_version                            | context     | n/a      | generator
migrated_from_schema                      | context     | n/a      | timeline_schema.migrate
disclaimer                                | context     | n/a      | generator
generator                                 | context     | n/a      | generator
generator_version                         | context     | n/a      | generator
policy                                    | context     | n/a      | scenario
estimator                                 | context     | n/a      | scenario
start_date                                | context     | date     | scenario
site/speed_rpm                            | context     | rpm      | site description
site/n_stages                             | context     | count    | site description
site/pump_name                            | context     | n/a      | site description
site/lift_height_m                        | context     | m        | site description
site/density_kg_m3                        | context     | kg/m3    | site description
site/new_flow_bpd                         | physics_prediction | bbl/d | operating-point model (new pump)
site/underload_bpd                        | context     | bbl/d    | site description (trip setting)
site/trip_wear                            | physics_prediction | fraction of head | operating-point model
site/catalog_flow_bpd/[]                  | context     | bbl/d    | pump curve
site/recommended_flow_bpd/[]              | context     | bbl/d    | pump curve
site/recommended_flow_bpd                 | context     | n/a      | pump curve (no recommended range)
site/bpfo_healthy_ref                     | physics_prediction | ratio | vibration calibration (signal model)
site/bpfo_healthy_sd                      | uncertainty | ratio    | vibration calibration (signal model)
site/failure_severity                     | context     | severity | twin's assumed fleet prior
phde_config/inspection_thresholds/[]      | context     | fraction of head | PHDE configuration
phde_config/*                             | context     | as named | PHDE configuration
phde_config                               | context     | n/a      | (Kalman run: no PHDE configuration)
phde_reference/vibration_features/*/ref   | physics_prediction | feature units | PHDE healthy reference
phde_reference/vibration_features/*/ref_sd | uncertainty | feature units | PHDE healthy reference
phde_reference/vibration_features/*/responsive | context | n/a   | PHDE healthy reference
phde_reference/*                          | context     | as named | PHDE configuration
phde_reference                            | context     | n/a      | (Kalman run: no PHDE reference)
indices/*                                 | context     | n/a      | definitions
economics/*_usd                           | context     | USD      | economics (invented)
economics/*_usd_bbl                       | context     | USD/bbl  | economics (invented)
economics/*_days                          | context     | d        | economics (invented)
economics/water_cut                       | context     | fraction | economics (invented)
scenario/name                             | context     | n/a      | scenario
scenario/days                             | context     | d        | scenario
scenario/seed                             | context     | n/a      | scenario
scenario/vibration_mode                   | context     | n/a      | scenario
scenario/vibration_outages/*/[]           | context     | day      | scenario (channel outage)
scenario/vibration_outages/[]             | context     | n/a      | scenario (no outage)
events/[]                                 | context     | n/a      | event log (empty)
decisions/[]                              | context     | n/a      | decision log (empty)
events/*/reference_head_deficit           | measurement | fraction of head | reference well test
events/*/twin_head_deficit                | estimate    | fraction of head | condition engine
events/*/finding                          | estimate    | n/a      | comparison of reference test and engine
events/*/threshold                        | context     | fraction of head | PHDE configuration
events/*/*                                | context     | as named | event log
decisions/*/message                       | estimate    | n/a      | advisor or condition engine
decisions/*/evidence/component            | context     | n/a      | recommendation
decisions/*/evidence/engine               | context     | n/a      | recommendation
decisions/*/evidence/threshold            | context     | fraction of head | PHDE configuration
decisions/*/evidence/limit_sigma          | context     | sigma    | PHDE configuration
decisions/*/evidence/rul_interval         | context     | probability | advisor configuration
decisions/*/evidence/measured_bar         | measurement | bar      | pressure gauge
decisions/*/evidence/measured_head_m      | measurement | m        | gauges via well model
decisions/*/evidence/well_model_bar       | physics_prediction | bar | well model at measured rate
decisions/*/evidence/expected_head_m      | physics_prediction | m | pump curve at measured flow
decisions/*/evidence/*_sd                 | uncertainty | as named | condition engine
decisions/*/evidence/rul_low_days         | uncertainty | d        | advisor
decisions/*/evidence/rul_high_days        | uncertainty | d        | advisor
decisions/*/evidence/*_bar                | estimate    | bar      | condition engine
decisions/*/evidence/estimated_bias       | estimate    | bar      | condition engine
decisions/*/evidence/*_m                  | estimate    | m        | condition engine
decisions/*/evidence/*_usd_day            | estimate    | USD/d    | advisor
decisions/*/evidence/*_days               | estimate    | d        | advisor or PHDE
decisions/*/evidence/*_sigma              | estimate    | sigma    | condition engine
decisions/*/evidence/fault_match/*        | estimate    | match score 0-1 | condition engine
decisions/*/evidence/*                    | estimate    | as named | condition engine or advisor
decisions/*/day                           | context     | day      | decision log
decisions/*/*                             | context     | n/a      | decision log
days/*/day                                | context     | day      | simulation calendar
days/*/date                               | context     | date     | simulation calendar
days/*/status                             | context     | n/a      | operations log
days/*/pump                               | context     | index    | operations log
days/*/age_days                           | context     | d        | operations log
days/*/cost_usd/interventions             | context     | USD      | operations log (cumulative spend)
days/*/measured/flow_bpd                  | measurement | bbl/d    | flowmeter
days/*/measured/intake_bar                | measurement | bar      | intake gauge
days/*/measured/discharge_bar             | measurement | bar      | discharge gauge
days/*/measured/vibration_env_bpfo        | measurement | ratio    | accelerometer (envelope BPFO ratio)
days/*/measured/vibration_features/*      | measurement | feature units | accelerometer features
days/*/phde/sensors/flow/measured         | measurement | bbl/d    | flowmeter
days/*/phde/sensors/*/measured            | measurement | bar      | pressure gauge
days/*/phde/sensors/*/model               | physics_prediction | bar | well model at measured rate
days/*/phde/sensors/*/residual            | estimate    | bar      | PHDE sensor check
days/*/phde/sensors/*/ewma                | estimate    | sigma    | PHDE sensor check
days/*/phde/sensors/*/z                   | estimate    | sigma    | PHDE sensor check
days/*/phde/sensors/*/flag_day            | estimate    | day      | PHDE sensor check
days/*/phde/sensors/*/match/*             | estimate    | match score 0-1 | PHDE sensor check
days/*/phde/sensors/*/*                   | estimate    | n/a      | PHDE sensor check
days/*/phde/hydraulic/expected_head_m     | physics_prediction | m | pump curve at measured flow
days/*/phde/hydraulic/measured_head_m     | measurement | m        | gauges via well model
days/*/phde/hydraulic/measured_head_raw_m | measurement | m        | gauges via well model (unvalidated)
days/*/phde/hydraulic/*_sd                | uncertainty | as named | PHDE hydraulic
days/*/phde/hydraulic/head_residual_m     | estimate    | m        | PHDE hydraulic
days/*/phde/hydraulic/swi                 | estimate    | index 0-100 | PHDE hydraulic
days/*/phde/hydraulic/wear_rate_per_day   | estimate    | fraction of head/d | PHDE hydraulic
days/*/phde/hydraulic/*_days              | estimate    | d        | PHDE hydraulic
days/*/phde/hydraulic/n_obs               | estimate    | count    | PHDE hydraulic
days/*/phde/hydraulic/*deficit*           | estimate    | fraction of head | PHDE hydraulic
days/*/phde/hydraulic/readings/*          | estimate    | n/a      | PHDE hydraulic
days/*/phde/hydraulic/*                   | estimate    | n/a      | PHDE hydraulic
days/*/phde/bearing/features/*/value      | measurement | feature units | accelerometer features
days/*/phde/bearing/features/*/z          | estimate    | sigma    | PHDE bearing
days/*/phde/bearing/features/*/*          | estimate    | severity | PHDE bearing
days/*/phde/bearing/*_sd                  | uncertainty | as named | PHDE bearing
days/*/phde/bearing/bdi                   | estimate    | index 0-100 | PHDE bearing
days/*/phde/bearing/growth_per_day        | estimate    | severity/d | PHDE bearing
days/*/phde/bearing/onset_day             | estimate    | day      | PHDE bearing
days/*/phde/bearing/days_since_reading    | estimate    | d        | PHDE bearing
days/*/phde/bearing/n_readings            | estimate    | count    | PHDE bearing
days/*/phde/bearing/damage*               | estimate    | severity | PHDE bearing
days/*/phde/bearing/*                     | estimate    | n/a      | PHDE bearing
days/*/phde/health/phi_lo                 | uncertainty | index 0-100 | PHDE health
days/*/phde/health/phi_hi                 | uncertainty | index 0-100 | PHDE health
days/*/phde/health/phi                    | estimate    | index 0-100 | PHDE health
days/*/phde/health/*                      | estimate    | n/a      | PHDE health
days/*/estimate/*_sd                      | uncertainty | as named | condition engine (legacy view)
days/*/estimate/wear                      | estimate    | fraction of head | condition engine (legacy view)
days/*/estimate/bearing                   | estimate    | severity | condition engine (legacy view)
days/*/estimate/*_health                  | estimate    | 0-1      | condition engine (legacy view)
days/*/estimate/health                    | estimate    | 0-1      | condition engine (legacy view)
days/*/estimate/ewma_*                    | estimate    | sigma    | condition engine (legacy view)
days/*/estimate/flagged/[]                | estimate    | n/a      | condition engine (legacy view)
days/*/kalman/[]                          | estimate    | [wear, wear sd, bearing, bearing sd] | Kalman benchmark
days/*/advice/rul/low_days                | uncertainty | d        | advisor
days/*/advice/rul/high_days               | uncertainty | d        | advisor
days/*/advice/rul/interval                | context     | probability | advisor configuration
days/*/advice/rul/horizon_days            | context     | d        | advisor configuration
days/*/advice/rul/mode_shares/*           | estimate    | probability | advisor
days/*/advice/rul/*                       | estimate    | as named | advisor
days/*/advice/*_usd_day                   | estimate    | USD/d    | advisor
days/*/advice/*                           | estimate    | as named | advisor
"""


def _names_truth(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in ("truth", "true_", "hidden"))


def _parse(spec: str) -> tuple[FieldRule, ...]:
    out = []
    for line in spec.strip().splitlines():
        pattern, layer, unit, source = (part.strip() for part in line.split("|"))
        if layer not in LAYERS:
            raise ValueError(f"unknown layer {layer!r} in rule {pattern!r}")
        if layer in METADATA_LAYERS and (
            pattern.startswith("truth") or _names_truth(pattern) or _names_truth(source)
        ):
            raise ValueError(f"metadata rule {pattern!r} may not cover or derive from truth")
        out.append(FieldRule(pattern, layer, unit, source))
    return tuple(out)


FIELDS: tuple[FieldRule, ...] = _parse(_SPEC)


def _match(pattern: str, path: str) -> bool:
    pp, sp = pattern.split("/"), path.split("/")
    if pp[-1] == "**":
        return len(sp) >= len(pp) - 1 and all(
            fnmatchcase(s, p) for s, p in zip(sp, pp[:-1], strict=False)
        )
    return len(pp) == len(sp) and all(fnmatchcase(s, p) for s, p in zip(sp, pp, strict=True))


def classify(path: str) -> FieldRule | None:
    """The rule that tags ``path``, or ``None`` if no rule does."""
    for rule in FIELDS:
        if _match(rule.pattern, path):
            return rule
    return None


def leaf_paths(doc: Any, prefix: str = "") -> Iterator[str]:
    """Every value's path in ``doc``; list indices become ``*``, plain-value lists ``[]``."""
    if isinstance(doc, dict):
        for k, v in doc.items():
            yield from leaf_paths(v, f"{prefix}/{k}" if prefix else str(k))
    elif isinstance(doc, list):
        if all(not isinstance(v, (dict, list)) for v in doc):
            yield f"{prefix}/[]"
        else:
            for v in doc:
                yield from leaf_paths(v, f"{prefix}/*")
    else:
        yield prefix


@dataclass(frozen=True)
class ValidationReport:
    n_values: int
    n_tagged: int
    untagged: tuple[str, ...]
    truth_outside_block: tuple[str, ...]
    errors: tuple[str, ...]
    #: ``context`` (metadata) paths that sit in the truth block or are named like truth.
    context_violations: tuple[str, ...] = ()

    @property
    def tagged_share(self) -> float:
        return self.n_tagged / self.n_values if self.n_values else 1.0

    @property
    def ok(self) -> bool:
        return not (
            self.untagged or self.truth_outside_block or self.errors or self.context_violations
        )


_TRUTH_WORDS = ("truth", "true_")


def validate(doc: dict[str, Any]) -> ValidationReport:
    """Check a schema-3 timeline against the layer contract."""
    errors: list[str] = []
    if doc.get("synthetic") is not True:
        errors.append("'synthetic' must be true")
    if doc.get("schema_version") != 3:
        errors.append(f"schema_version must be 3, got {doc.get('schema_version')!r}")
    paths = list(leaf_paths(doc))
    untagged, outside, context_bad = [], [], []
    for p in paths:
        rule = classify(p)
        if rule is None:
            untagged.append(p)
            continue
        in_block = p == "truth" or p.startswith("truth/")
        truth_word = any(w in seg for seg in p.split("/") for w in _TRUTH_WORDS)
        if (rule.layer == "truth") != in_block or (not in_block and truth_word):
            outside.append(p)
        if rule.layer in METADATA_LAYERS and (in_block or truth_word):
            context_bad.append(p)
    return ValidationReport(
        n_values=len(paths),
        n_tagged=len(paths) - len(untagged),
        untagged=tuple(sorted(set(untagged))),
        truth_outside_block=tuple(sorted(set(outside))),
        errors=tuple(errors),
        context_violations=tuple(sorted(set(context_bad))),
    )


def migrate(doc: dict[str, Any]) -> dict[str, Any]:
    """Return a schema-3 copy of a timeline written with schema 1 or 2.

    Every simulator-truth value moves into the top-level ``truth`` block: day records'
    ``truth``, the true lost production, the run summary (true costs), the scenario's
    hidden pump life, injected drifts and prior flag, and the ``true_bias`` that older
    files put into a recommendation's evidence. Nothing else changes; the input is not
    modified.
    """
    old = doc.get("schema_version", 1)
    out = copy.deepcopy(doc)
    if old >= 3:
        return out
    scenario = out.get("scenario") or {}
    truth: dict[str, Any] = {
        "truth_schema_version": 1,
        "note": f"Migrated from a schema-{old} timeline by pumpguard.twin.timeline_schema.",
        "scenario": {
            "first_life": scenario.pop("first_life", None),
            "drifts": scenario.pop("drifts", []),
            "prior": None,
            "twin_prior_differs_from_truth": scenario.pop("twin_prior_differs_from_truth", None),
        },
        "summary": out.pop("summary", None),
        "days": [],
    }
    for d in out.get("days", []):
        t = dict(d.pop("truth", None) or {})
        cost = d.get("cost_usd") or {}
        if "lost_production" in cost:
            t["lost_production_usd"] = cost.pop("lost_production")
        truth["days"].append({"day": d.get("day"), **t})
    legacy = []
    for r in out.get("decisions", []):
        ev = r.get("evidence") or {}
        for key in [k for k in ev if any(w in k for w in _TRUTH_WORDS)]:
            legacy.append({"recommendation_id": r.get("id"), "day": r.get("day"),
                           key: ev.pop(key)})  # fmt: skip
    if legacy:
        truth["legacy_evidence"] = legacy
    out["schema_version"] = 3
    out["migrated_from_schema"] = old
    out["truth"] = truth
    return out


def rules_markdown() -> str:
    """The rule table as Markdown, for ``docs/twin-timeline-schema.md``."""
    rows = ["| Path | Layer | Unit | Source | Timestamp |", "|---|---|---|---|---|"]
    for r in FIELDS:
        rows.append(f"| `{r.pattern}` | {r.layer} | {r.unit} | {r.source} | {r.timestamp} |")
    return "\n".join(rows) + "\n"


def _main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Validate twin timelines against the layer contract")
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--migrate", action="store_true", help="migrate schema 1/2 files first")
    ap.add_argument("--markdown", action="store_true", help="print the rule table and exit")
    args = ap.parse_args(argv)
    if args.markdown:
        print(rules_markdown(), end="")
        return 0
    status = 0
    for f in args.files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        if args.migrate:
            doc = migrate(doc)
        rep = validate(doc)
        verdict = "PASS" if rep.ok else "FAIL"
        print(f"{verdict} {f}: {rep.n_tagged}/{rep.n_values} values tagged "
              f"({rep.tagged_share:.1%}), {len(rep.truth_outside_block)} truth paths outside "
              f"the truth block, {len(rep.context_violations)} context violations")  # fmt: skip
        for p in rep.untagged + rep.truth_outside_block + rep.context_violations + rep.errors:
            print(f"  {p}")
        status |= 0 if rep.ok else 1
    return status


if __name__ == "__main__":
    raise SystemExit(_main())
