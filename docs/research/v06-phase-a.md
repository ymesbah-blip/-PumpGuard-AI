# v0.6 digital twin, Phase A: evidence integrity

Status: **scope approved by the owner (draft v3, 2026-12-10/11); decision D-33.** This page
defines Phase A. Implementation starts only after this definition is merged, and A4 runs only
after its own registration and a separate owner approval. Phase A is complete only when every
gate PA-G0 to PA-G4 is met.

## 1. Purpose

Phase A makes every value the synthetic ESP twin produces or shows traceable to what it is:
simulator ground truth, a measurement, a physics prediction, a PHDE estimate, an uncertainty, or
an illustration. It also guarantees, by test, that ground truth never reaches an estimate, a
recommendation or a default display. Phase A adds no physics and no new diagnostic capability.

Phase A is synthetic. It produces no evidence about real pumps or ESPs, and v0.5 gives it no
support: in v0.5, no arm of the envelope rule reached a usable operating point at 900 rpm on a
real bearing rig (an engineering judgment; no usability criterion was registered).

## 2. Known gaps on `main` that Phase A closes

| Gap | Where |
|---|---|
| Simulator truth (`true_bias`) is written into a recommendation's evidence and shown in the approval dialog, whatever the truth toggle says | `src/pumpguard/twin/simulation.py` (`ev["true_bias"]`); `web/js/main.js` (`EVIDENCE_NAMES`) |
| No test that estimators, the advisor or the exported evidence never read truth | `tests/` |
| The timeline has no per-value layer tag; the viewer infers layers by field name | timeline schema 2; `web/js/model.js` |
| Rotor spin is a constant illustrative 6 rad/s, unlabelled | `web/js/scene.js` |
| No permanent on-screen statement of what the viewer does not show | `web/index.html` |
| By default the twin's prior equals the simulator's truth prior, so estimation is flattered | `twin/simulation.py` (`twin_prior`); flagged as `twin_prior_differs_from_truth` |

## 3. Scope

| Item | What | Check |
|---|---|---|
| A1 | **Layer contract.** A written schema that tags each exported value with one of six layers, plus an explicit, versioned `truth` block. For each value it documents layer, unit, source (which component produced it) and timestamp (simulation day, and sample time where relevant). It also documents the migration from timeline schema 2 and how older files are read | Schema document, migration note and a validator; the existing timelines validate or are regenerated with a recorded seed |
| A2 | **Truth isolation, by architecture and by test.** The simulator writes truth to a separate object that is never passed to the estimators, the advisor or the exporters; those modules cannot import or reach it (checked by a test of the import graph and call signatures). Truth is removed from evidence blocks. With fixed measurements, operating inputs, estimator initialisation and random seeds, every non-truth output is byte-identical when the truth block is deleted and when it is randomised. Excluded from the comparison: the isolated truth block itself and research-only evaluation metrics, which are allowed to read truth and are labelled as such | Tests in CI |
| A3 | **Viewer labelling, no indirect leakage.** A layer legend; truth shown only behind the toggle, which is off by default; illustrative motion labelled; a permanent limits panel. With the toggle off, no truth value may reach the page directly or indirectly: not through chart series or axis ranges, colours or colour scales, animation speed or state, tooltips, or recommendation text and evidence | The replay test is extended: with the toggle off, the rendered page, tooltips and approval dialog are compared between a timeline and the same timeline with a randomised truth block, and must be identical |
| A4 | **Honest default prior.** The default scenario uses a twin prior that differs from the truth prior. The oracle prior and the independent prior are run on the **same** reserved scenarios and seeds, so the two tables differ only in the prior | Metrics, seeds, prior offsets and statistical methods registered before the run; separate owner approval to run; run once |
| A5 | **Write-up.** What changed, every number that moved, and the limitations | — |

**Out of scope:** new physics (viscosity, gas, VSD as a decision), new geometry or 3D features,
real ESP or pump data, and any use of Paderborn results as a validated detector input.

## 4. Entry criteria

1. v0.5.0 is published, with macOS CI green on the tag (decision D-31 order).
2. This definition is merged and recorded in the decision register.
3. Before A4 runs: its scenarios, seeds, metrics, twin-prior offsets and statistical methods
   (interval method and resampling unit) are registered in the decision register; the seeds are
   disjoint from 10000–10019 and from the seeds below 1000.
4. A4 needs a separate owner approval, given after the registration in 3.

## 5. Gates

| Gate | Measurable pass criterion | Evidence | Who |
|---|---|---|---|
| PA-G0 | Definition merged. A4 scenarios, seeds, prior offsets, metrics and statistical methods are recorded in the decision register before any A4 code runs | Merged PR; register entry with date | Owner |
| PA-G1 | Every committed timeline passes the schema validator with **100 %** of values tagged with layer, unit, source and timestamp. With fixed measurements, operating inputs, estimator initialisation and seeds, every non-truth output and export is **byte-identical** when the truth block is deleted, and when it is randomised (truth block and research-only metrics excluded). **0** truth fields remain outside the truth block. The import-graph test finds **0** paths from estimators, advisor or exporters to the truth object | CI on Linux and Windows; macOS on `main` | Claude implements, owner merges |
| PA-G2 | With the toggle off, the replay test finds **0** differences in the rendered page, chart data and ranges, colours, animation state, tooltips and approval dialog between a timeline and the same timeline with a randomised truth block. The limits panel is present in every view. **0** untagged numbers are rendered | CI run (Playwright) | Claude implements, owner merges |
| PA-G3 | After separate owner approval, A4 run **once** from a clean, recorded commit, oracle and independent priors on the same registered scenarios and seeds. Wear MAE, bearing MAE after onset, false wear alerts and RUL 80 % interval coverage are each reported for both priors with the registered intervals. No threshold, metric or seed is changed after the run. PA-G3 passes when the run is complete and fully reported, whatever the numbers; there is no performance threshold to meet | Result files with SHA-256 values | Owner approves the run |
| PA-G4 | Write-up merged. No existing test skipped or weakened. Protocol checker 99/99. v0.5 evidence files unchanged (hash check) | Merged PR; CI | Owner |

### Implementation requirements (owner, 2026-12-11)

- The independent prior in A4 must be genuinely independent of hidden simulator truth: it is
  set from registered values written before the run, never derived from the truth prior, the
  truth block or any quantity computed from them.
- Truth serialisation stays isolated from the operational exporters: the code that writes the
  truth block is separate from the code that writes timelines, evidence and recommendations, and
  the operational exporters cannot call it.

### Schema clarification (owner, 2026-12-11, D-34)

A narrow clarification of A1. It adds no scope.

- The six scientific evidence layers stay as defined: truth, measurement, physics prediction,
  estimate, uncertainty and illustration.
- A seventh category, `context`, holds **non-evidential metadata only**: configuration,
  identifiers, provenance, and event or decision bookkeeping. It is not scientific evidence.
- `context` never holds hidden simulator truth or a truth-derived research metric. Its values
  stay independent of the hidden truth.
- Units and timestamps that do not apply are marked explicitly as `n/a`.
- The schema validator and the truth-isolation tests cover `context`.

Details are in [`docs/twin-timeline-schema.md`](../twin-timeline-schema.md).

### A4 preregistration (owner, 2026-12-11, D-35)

The A4 design is registered in [`v06-a4-preregistration.md`](v06-a4-preregistration.md).
Executing it needs a separate owner approval.

### Final report (A5)

The A5 write-up and the PA-G0–PA-G4 acceptance table are in
[`v06-phase-a-report.md`](v06-phase-a-report.md).

## 6. Exit criteria

Phase A ends when PA-G4 is merged. Results are reported as PASS, FAIL, BLOCKED or NOT VERIFIED.
If A4 makes PHDE look worse, that is the expected kind of finding, and it is published as is.
Every result is reported, negative ones included, and nothing is tuned after it is seen.

## 7. Kept in parallel, not displaced

The real-data bearing track continues alongside Phase A:

- amendment 3 (U7), which the post-G6 §9.4 output (D-32, done 2026-12-10) motivates but does
  not test;
- U5 and U8;
- the D-19, D-21 and D-24 follow-ups.

Model-mismatch tests and uncertainty calibration stay on the ROADMAP for a later phase.

## 8. Execution order (owner, 2026-12-10)

Steps 1 and 2 were completed on 2026-12-11: every CI job, macOS included, passed on the tag
`v0.5.0` (`d5f8965`), and the release was published.


1. macOS CI passes on v0.5.0 at `d5f8965`.
2. v0.5.0 is published.
3. This definition and decision-register entry D-33 are submitted in a PR.
4. The owner reviews and merges it.
5. A1–A5 are implemented and PA-G0 to PA-G4 are met; A4 runs only after its own approval.
