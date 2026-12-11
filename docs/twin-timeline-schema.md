# Twin timeline schema 3: layer contract

Status: v0.6 Phase A, item A1 (see `docs/research/v06-phase-a.md`). Synthetic data only.

`pumpguard twin run` writes `twin_timeline.json`. From schema 3 every value in that file is
tagged with a **layer**, a **unit**, a **source** and a **timestamp**, and all simulator
ground truth sits in one top-level `truth` block that the operational part of the file never
reads. The tags live in `pumpguard.twin.timeline_schema` (attached to field paths rather than
repeated inside every record) and the table at the end of this page is generated from it.

## Layers

The six scientific evidence layers of the Phase A definition:

| Layer | Meaning |
|---|---|
| `truth` | simulator ground truth or a quantity computed from it; evaluation only |
| `measurement` | a reading as a real well would supply it (simulated here) |
| `physics_prediction` | a value computed by a physics or reference model |
| `estimate` | a condition estimate, finding or advice from the twin's engines |
| `uncertainty` | the spread or interval belonging to an estimate or reference |
| `illustration` | a value that only drives a display, with no physical meaning |

One metadata category, added by the owner's clarification of 2026-12-11 (D-34):

| Category | Meaning |
|---|---|
| `context` | metadata: configuration, identifiers, provenance and event or decision bookkeeping; not evidence |

`context` is **metadata, not scientific evidence**. It holds configuration, identifiers,
provenance and event or decision bookkeeping: for example the site description, the run's
seed, a recommendation's id or an operator's comment. These describe a run rather than the
pump's condition. The following rules apply to it:

* It never holds hidden simulator truth or a truth-derived research metric. A `context` rule
  may not cover a path under `truth/`, and its pattern and source may not name truth or hidden
  state. The rule table is rejected at import if one does.
* `validate()` reports any `context` value inside the truth block, or named like truth, as a
  context violation.
* Its values do not depend on the truth. The tests show that:
  * every `context` value is unchanged when all truth values are randomised;
  * site settings such as `failure_severity` come from the twin's *assumed* prior, never from
    the hidden one.

No timeline field is currently tagged `illustration`: the viewer's illustrative animation
(pump spin, fluid particles) is computed in the browser and is not written to the file.

## Units and timestamps

A value with no physical unit has the explicit unit `n/a`: text, an identifier, a flag, a
version or an empty-list marker. A value that describes the file itself rather than a moment
of the run has the explicit timestamp `n/a`: the format flags, provenance and the index
definitions.

| Timestamp | Meaning |
|---|---|
| `run` | the whole run (fixed for the file) |
| `day` | the simulation day of its record (`day`; calendar date `start_date + day`) |
| `event` | the event's simulation day |
| `recommendation` | the recommendation's simulation day |
| `decision` | `decided_at`, on the run's simulated calendar |
| `n/a` | not time-dependent: file format, provenance or definitions |

## Truth isolation

* `pumpguard.twin.truth` is the single writer of simulator truth: per-day stage wear, bearing
  damage, true flow, true sensor bias and true lost production (`truth.days`), the hidden pump
  life, injected drifts and fleet prior (`truth.scenario`) and the true-cost run summary
  (`truth.summary`).
* `operational_timeline()` builds everything else from the twin's own records, the site and the
  twin's *assumed* prior. It never reads the plant, the hidden prior or any truth value; a test
  randomises every truth value and checks the operational export is byte-for-byte unchanged.
* Day records carry no `truth` and `cost_usd` holds only `interventions`. The run summary and
  the scenario's `first_life`, `drifts` and `twin_prior_differs_from_truth` are no longer at
  the top level.
* `validate()` fails a file if any value is untagged, if a truth-layer value is outside
  `truth/`, if any path outside `truth/` has a segment containing `truth` or `true_`, or if a
  `context` value breaks the rules above.

## Files from earlier schemas

`migrate()` reads schema-1 and schema-2 timelines into the schema-3 layout without modifying
the input: day `truth` records, `cost_usd.lost_production`, the top-level `summary`, the
scenario's hidden life, drifts and prior flag, and any `true_*` key in a recommendation's
evidence (written by schema-2 files before A2) move into `truth`; everything else is
unchanged. The migrated file records `migrated_from_schema`. The viewer applies the same split
when it opens an older file (`splitTruth` in `web/js/model.js`). The historical result in
`docs/results/twin-v0.6/story/` stays as written (schema 1).

## Command line

```
python -m pumpguard.twin.timeline_schema web/data/*.json            # validate
python -m pumpguard.twin.timeline_schema --migrate old_timeline.json # validate an older file
python -m pumpguard.twin.timeline_schema --markdown                  # print the rule table
```

## Rule table

Patterns use `/` between keys, `*` for any list index or key and `[]` for a list of plain
values. The first matching rule wins.

<!-- rules:start -->
| Path | Layer | Unit | Source | Timestamp |
|---|---|---|---|---|
| `truth/truth_schema_version` | truth | n/a | pumpguard.twin.truth | n/a |
| `truth/note` | truth | n/a | pumpguard.twin.truth | n/a |
| `truth/scenario/first_life/wear_rate_per_day` | truth | fraction of head/d | hidden pump life | run |
| `truth/scenario/first_life/bearing_onset_day` | truth | day | hidden pump life | run |
| `truth/scenario/first_life/bearing_growth_per_day` | truth | severity/d | hidden pump life | run |
| `truth/scenario/first_life` | truth | n/a | hidden pump life (drawn from the prior) | run |
| `truth/scenario/drifts/*/sensor` | truth | n/a | injected sensor drift | run |
| `truth/scenario/drifts/*/start_day` | truth | day | injected sensor drift | run |
| `truth/scenario/drifts/*/rate_per_day` | truth | bar/d (flow: fraction/d) | injected sensor drift | run |
| `truth/scenario/drifts/[]` | truth | n/a | injected sensor drift (none) | run |
| `truth/scenario/prior/*_range/[]` | truth | as named | true fleet prior | run |
| `truth/scenario/prior/*` | truth | as named | true fleet prior | run |
| `truth/scenario/prior` | truth | n/a | true fleet prior (unknown for migrated files) | run |
| `truth/scenario/twin_prior_differs_from_truth` | truth | n/a | scenario | run |
| `truth/summary/*_usd` | truth | USD | true cost accounting (evaluation only) | run |
| `truth/summary/produced_bbl` | truth | bbl | true production (evaluation only) | run |
| `truth/summary/*` | truth | as named | true cost accounting (evaluation only) | run |
| `truth/summary` | truth | n/a | true cost accounting (evaluation only) | run |
| `truth/days/*/day` | truth | day | simulation calendar | day |
| `truth/days/*/wear` | truth | fraction of head | hidden plant state | day |
| `truth/days/*/bearing` | truth | severity | hidden plant state | day |
| `truth/days/*/flow_bpd` | truth | bbl/d | hidden plant state | day |
| `truth/days/*/sensor_bias/flow_rel` | truth | fraction | injected sensor drift | day |
| `truth/days/*/sensor_bias/*` | truth | bar | injected sensor drift | day |
| `truth/days/*/lost_production_usd` | truth | USD | true cost accounting (cumulative) | day |
| `truth/legacy_evidence/*/*` | truth | as named | truth found in a pre-schema-3 recommendation | recommendation |
| `truth/days/[]` | truth | n/a | (no recorded days) | day |
| `synthetic` | context | n/a | generator | n/a |
| `schema_version` | context | n/a | generator | n/a |
| `migrated_from_schema` | context | n/a | timeline_schema.migrate | n/a |
| `disclaimer` | context | n/a | generator | n/a |
| `generator` | context | n/a | generator | n/a |
| `generator_version` | context | n/a | generator | n/a |
| `policy` | context | n/a | scenario | run |
| `estimator` | context | n/a | scenario | run |
| `start_date` | context | date | scenario | run |
| `site/speed_rpm` | context | rpm | site description | run |
| `site/n_stages` | context | count | site description | run |
| `site/pump_name` | context | n/a | site description | run |
| `site/lift_height_m` | context | m | site description | run |
| `site/density_kg_m3` | context | kg/m3 | site description | run |
| `site/new_flow_bpd` | physics_prediction | bbl/d | operating-point model (new pump) | run |
| `site/underload_bpd` | context | bbl/d | site description (trip setting) | run |
| `site/trip_wear` | physics_prediction | fraction of head | operating-point model | run |
| `site/catalog_flow_bpd/[]` | context | bbl/d | pump curve | run |
| `site/recommended_flow_bpd/[]` | context | bbl/d | pump curve | run |
| `site/recommended_flow_bpd` | context | n/a | pump curve (no recommended range) | run |
| `site/bpfo_healthy_ref` | physics_prediction | ratio | vibration calibration (signal model) | run |
| `site/bpfo_healthy_sd` | uncertainty | ratio | vibration calibration (signal model) | run |
| `site/failure_severity` | context | severity | twin's assumed fleet prior | run |
| `phde_config/inspection_thresholds/[]` | context | fraction of head | PHDE configuration | run |
| `phde_config/*` | context | as named | PHDE configuration | run |
| `phde_config` | context | n/a | (Kalman run: no PHDE configuration) | run |
| `phde_reference/vibration_features/*/ref` | physics_prediction | feature units | PHDE healthy reference | run |
| `phde_reference/vibration_features/*/ref_sd` | uncertainty | feature units | PHDE healthy reference | run |
| `phde_reference/vibration_features/*/responsive` | context | n/a | PHDE healthy reference | run |
| `phde_reference/*` | context | as named | PHDE configuration | run |
| `phde_reference` | context | n/a | (Kalman run: no PHDE reference) | run |
| `indices/*` | context | n/a | definitions | n/a |
| `economics/*_usd` | context | USD | economics (invented) | run |
| `economics/*_usd_bbl` | context | USD/bbl | economics (invented) | run |
| `economics/*_days` | context | d | economics (invented) | run |
| `economics/water_cut` | context | fraction | economics (invented) | run |
| `scenario/name` | context | n/a | scenario | run |
| `scenario/days` | context | d | scenario | run |
| `scenario/seed` | context | n/a | scenario | run |
| `scenario/vibration_mode` | context | n/a | scenario | run |
| `scenario/vibration_outages/*/[]` | context | day | scenario (channel outage) | run |
| `scenario/vibration_outages/[]` | context | n/a | scenario (no outage) | run |
| `events/[]` | context | n/a | event log (empty) | event |
| `decisions/[]` | context | n/a | decision log (empty) | recommendation |
| `events/*/reference_head_deficit` | measurement | fraction of head | reference well test | event |
| `events/*/twin_head_deficit` | estimate | fraction of head | condition engine | event |
| `events/*/finding` | estimate | n/a | comparison of reference test and engine | event |
| `events/*/threshold` | context | fraction of head | PHDE configuration | event |
| `events/*/*` | context | as named | event log | event |
| `decisions/*/message` | estimate | n/a | advisor or condition engine | recommendation |
| `decisions/*/evidence/component` | context | n/a | recommendation | recommendation |
| `decisions/*/evidence/engine` | context | n/a | recommendation | recommendation |
| `decisions/*/evidence/threshold` | context | fraction of head | PHDE configuration | recommendation |
| `decisions/*/evidence/limit_sigma` | context | sigma | PHDE configuration | recommendation |
| `decisions/*/evidence/rul_interval` | context | probability | advisor configuration | recommendation |
| `decisions/*/evidence/measured_bar` | measurement | bar | pressure gauge | recommendation |
| `decisions/*/evidence/measured_head_m` | measurement | m | gauges via well model | recommendation |
| `decisions/*/evidence/well_model_bar` | physics_prediction | bar | well model at measured rate | recommendation |
| `decisions/*/evidence/expected_head_m` | physics_prediction | m | pump curve at measured flow | recommendation |
| `decisions/*/evidence/*_sd` | uncertainty | as named | condition engine | recommendation |
| `decisions/*/evidence/rul_low_days` | uncertainty | d | advisor | recommendation |
| `decisions/*/evidence/rul_high_days` | uncertainty | d | advisor | recommendation |
| `decisions/*/evidence/*_bar` | estimate | bar | condition engine | recommendation |
| `decisions/*/evidence/estimated_bias` | estimate | bar | condition engine | recommendation |
| `decisions/*/evidence/*_m` | estimate | m | condition engine | recommendation |
| `decisions/*/evidence/*_usd_day` | estimate | USD/d | advisor | recommendation |
| `decisions/*/evidence/*_days` | estimate | d | advisor or PHDE | recommendation |
| `decisions/*/evidence/*_sigma` | estimate | sigma | condition engine | recommendation |
| `decisions/*/evidence/fault_match/*` | estimate | match score 0-1 | condition engine | recommendation |
| `decisions/*/evidence/*` | estimate | as named | condition engine or advisor | recommendation |
| `decisions/*/day` | context | day | decision log | recommendation |
| `decisions/*/*` | context | n/a | decision log | recommendation |
| `days/*/day` | context | day | simulation calendar | day |
| `days/*/date` | context | date | simulation calendar | day |
| `days/*/status` | context | n/a | operations log | day |
| `days/*/pump` | context | index | operations log | day |
| `days/*/age_days` | context | d | operations log | day |
| `days/*/cost_usd/interventions` | context | USD | operations log (cumulative spend) | day |
| `days/*/measured/flow_bpd` | measurement | bbl/d | flowmeter | day |
| `days/*/measured/intake_bar` | measurement | bar | intake gauge | day |
| `days/*/measured/discharge_bar` | measurement | bar | discharge gauge | day |
| `days/*/measured/vibration_env_bpfo` | measurement | ratio | accelerometer (envelope BPFO ratio) | day |
| `days/*/measured/vibration_features/*` | measurement | feature units | accelerometer features | day |
| `days/*/phde/sensors/flow/measured` | measurement | bbl/d | flowmeter | day |
| `days/*/phde/sensors/*/measured` | measurement | bar | pressure gauge | day |
| `days/*/phde/sensors/*/model` | physics_prediction | bar | well model at measured rate | day |
| `days/*/phde/sensors/*/residual` | estimate | bar | PHDE sensor check | day |
| `days/*/phde/sensors/*/ewma` | estimate | sigma | PHDE sensor check | day |
| `days/*/phde/sensors/*/z` | estimate | sigma | PHDE sensor check | day |
| `days/*/phde/sensors/*/flag_day` | estimate | day | PHDE sensor check | day |
| `days/*/phde/sensors/*/match/*` | estimate | match score 0-1 | PHDE sensor check | day |
| `days/*/phde/sensors/*/*` | estimate | n/a | PHDE sensor check | day |
| `days/*/phde/hydraulic/expected_head_m` | physics_prediction | m | pump curve at measured flow | day |
| `days/*/phde/hydraulic/measured_head_m` | measurement | m | gauges via well model | day |
| `days/*/phde/hydraulic/measured_head_raw_m` | measurement | m | gauges via well model (unvalidated) | day |
| `days/*/phde/hydraulic/*_sd` | uncertainty | as named | PHDE hydraulic | day |
| `days/*/phde/hydraulic/head_residual_m` | estimate | m | PHDE hydraulic | day |
| `days/*/phde/hydraulic/swi` | estimate | index 0-100 | PHDE hydraulic | day |
| `days/*/phde/hydraulic/wear_rate_per_day` | estimate | fraction of head/d | PHDE hydraulic | day |
| `days/*/phde/hydraulic/*_days` | estimate | d | PHDE hydraulic | day |
| `days/*/phde/hydraulic/n_obs` | estimate | count | PHDE hydraulic | day |
| `days/*/phde/hydraulic/*deficit*` | estimate | fraction of head | PHDE hydraulic | day |
| `days/*/phde/hydraulic/readings/*` | estimate | n/a | PHDE hydraulic | day |
| `days/*/phde/hydraulic/*` | estimate | n/a | PHDE hydraulic | day |
| `days/*/phde/bearing/features/*/value` | measurement | feature units | accelerometer features | day |
| `days/*/phde/bearing/features/*/z` | estimate | sigma | PHDE bearing | day |
| `days/*/phde/bearing/features/*/*` | estimate | severity | PHDE bearing | day |
| `days/*/phde/bearing/*_sd` | uncertainty | as named | PHDE bearing | day |
| `days/*/phde/bearing/bdi` | estimate | index 0-100 | PHDE bearing | day |
| `days/*/phde/bearing/growth_per_day` | estimate | severity/d | PHDE bearing | day |
| `days/*/phde/bearing/onset_day` | estimate | day | PHDE bearing | day |
| `days/*/phde/bearing/days_since_reading` | estimate | d | PHDE bearing | day |
| `days/*/phde/bearing/n_readings` | estimate | count | PHDE bearing | day |
| `days/*/phde/bearing/damage*` | estimate | severity | PHDE bearing | day |
| `days/*/phde/bearing/*` | estimate | n/a | PHDE bearing | day |
| `days/*/phde/health/phi_lo` | uncertainty | index 0-100 | PHDE health | day |
| `days/*/phde/health/phi_hi` | uncertainty | index 0-100 | PHDE health | day |
| `days/*/phde/health/phi` | estimate | index 0-100 | PHDE health | day |
| `days/*/phde/health/*` | estimate | n/a | PHDE health | day |
| `days/*/estimate/*_sd` | uncertainty | as named | condition engine (legacy view) | day |
| `days/*/estimate/wear` | estimate | fraction of head | condition engine (legacy view) | day |
| `days/*/estimate/bearing` | estimate | severity | condition engine (legacy view) | day |
| `days/*/estimate/*_health` | estimate | 0-1 | condition engine (legacy view) | day |
| `days/*/estimate/health` | estimate | 0-1 | condition engine (legacy view) | day |
| `days/*/estimate/ewma_*` | estimate | sigma | condition engine (legacy view) | day |
| `days/*/estimate/flagged/[]` | estimate | n/a | condition engine (legacy view) | day |
| `days/*/kalman/[]` | estimate | [wear, wear sd, bearing, bearing sd] | Kalman benchmark | day |
| `days/*/advice/rul/low_days` | uncertainty | d | advisor | day |
| `days/*/advice/rul/high_days` | uncertainty | d | advisor | day |
| `days/*/advice/rul/interval` | context | probability | advisor configuration | day |
| `days/*/advice/rul/horizon_days` | context | d | advisor configuration | day |
| `days/*/advice/rul/mode_shares/*` | estimate | probability | advisor | day |
| `days/*/advice/rul/*` | estimate | as named | advisor | day |
| `days/*/advice/*_usd_day` | estimate | USD/d | advisor | day |
| `days/*/advice/*` | estimate | as named | advisor | day |
<!-- rules:end -->
