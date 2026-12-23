# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) (pre-1.0: minor versions may break APIs).

## [Unreleased]

### Engineering review corrections (2026-12-23)

- `pumpguard.phased.readiness`: `base_invariance` accepts an explicit `option=None`, passes it to
  both arms and refuses every other option before running. NaN and infinite statistics are failed
  evaluations in `threshold_stability` (new counts `attempts` and `nonfinite`). Checks with nothing
  to check, invalid settings and yes/no values that are not True, False, 1 or 0 raise `ValueError`.
  Inputs are not modified and summaries are valid JSON.
- `scripts/phased/readiness_dry_run.py` never overwrites an existing file, even one that another
  process creates while the diagnostics are running. The archived dry run is unchanged.
- Phase D documents: "not opened" for development wells 500–999 means that no D1 selection pass was
  run; 300 of the 500 IDs had earlier PC-G4 exposure. The planning simulations are no longer called
  a power analysis. D-64 is Decided (accepted by the owner on 2026-12-23).
- `CONTRIBUTING.md`: the registered-run rules say how publication works with confidential or
  licensed data.
- No engine, option, default, registered threshold, frozen file or archived result changes.

### Open-source quality: licences, contributing rules, coverage, dependency pins

- `NOTICE` is now shipped in the Python package (before, only `LICENSE` was). It gains the bundled
  three.js viewer code (MIT, section 7), says that the synthetic G4/G5 runs are not derived from
  Paderborn data, and completes the list of files that quote real3 numbers.
- `CONTRIBUTING.md`: rules for registered runs and amendments, dependency versions, supported CI
  platforms, and a working clone command.
- `constraints.txt` pins the exact versions CI tests, for Python 3.10 to 3.13. A new CI job tests
  the lowest versions `pyproject.toml` allows. The NumPy minimum rises from 1.24.0 to 1.24.1:
  1.24.0 emits false cast warnings when pandas writes CSV files, and 5 tests failed on it.
- New tests for the Phase C identifiability ranks, Fisher information and profiles (against the
  committed PC-G2 record), the timeline validator's command line, the candidate settings and
  offset fit, and packaging consistency. The coverage floor rises from 85 % to 90 %.
- `SECURITY.md`: the latest published release is the supported one (the table still named 0.3.x).
- No scientific code, default, registered file or result is changed.

### v0.7 Phase D harness hardening (R-2)

- `pumpguard.phased.readiness` (opt-in diagnostics): dry-run summaries, consumer-level run
  comparison, BASE-invariance check, guard-informativeness labels (descriptive; registered
  guard outcomes unchanged), path-consistent D-H1 fixture wear, numerical threshold-stability
  check. Script `scripts/phased/readiness_dry_run.py` on existing fixture wells 101/102;
  results `docs/results/phase-d/r2-readiness/`; note `docs/research/v07-phase-d-harness-hardening.md`.
  No engine, evaluator, guard or default changed.

### v0.7 Phase D closure report (D-64, Decided)

- `docs/research/v07-phase-d-report.md`: Phase D synthesis and closure. PD-G0a v3.1 accepted,
  PD-G0b not passed, no registered evaluation; D1 and D2 stopped (D-62, D-63); lessons L1–L8
  (including L7b on numerical thresholds); owner-ordered next steps. Documentation only.

### v0.7 Phase D: D2-a developed and stopped by its single development run (D-63, Decided)

- `pumpguard.phased.d2a` (opt-in harness arm `option="D2A"`): curve-space commissioning-baseline
  wear estimator with ±10 % D4 commissioning steps, corrections C-1 (flow errors-in-variables),
  C-2 (day-zero intercept) and C-4 (local-linear current-day level), IC-1 to IC-5 with exact
  fallback to BASE. `harness.reference_speed_measurement` (used only when `speeds` is passed),
  `records.generate_d4_well` / `d2a_dev_record`, development evaluator `pumpguard.phased.d2a_eval`.
  Scripts `scripts/phased/d2a_*.py`; tests `tests/test_phased_d2a*.py`. No default changed.
- The single development run (P2/R0 wells 200–399) triggered stop rule S-4 (R0 wear MAE guard),
  the procedural outcome; D2 is closed and the scientific comparison is inconclusive. A setup defect limits the run's validity: its reference-speed preprocessing latched a
  PHDE sensor flag in both arms, altering BASE itself, so the alert-based guards were
  uninformative and the P2 MAE difference is unreliable (earlier results unaffected). Report:
  `docs/research/v07-phase-d-d2a-development.md`. Synthetic E1/E2 only.

### v0.7 Phase D: D1 redesign stopped at the design stage (D-62; development wells only)

- `pumpguard.phased.d1.D1Variant` (opt-in): forecast-skill (out-of-sample) form weights and/or
  BASE's own particles as the F-exp component; `FROZEN_VARIANT` reproduces Freeze 1b exactly.
  Scripts `scripts/phased/d1_candidate_records.py` and `scripts/phased/d1_select.py`; tests
  `tests/test_phased_d1_redesign.py`. No default changed.
- No candidate passes the unchanged D1 guards on design wells 0–499; the owner stopped D1 there.
  No D1 selection pass was run on the development selection set (wells 500–999; IDs 500–599
  and 700–899 had earlier PC-G4 exposure). Report:
  `docs/research/v07-phase-d-d1-redesign.md`. Synthetic E1/E2 only.

### Reference pump: Baker Hughes Centrilift 538FLEXPump15

- `pumpguard.references`: published single-stage data of the Centrilift 538FLEXPump15 (BEP
  1,650 bbl/d, 55.8 ft per stage, 1.2 bhp, 56.4 %; ranges 800-2,250 and 200-2,250 bbl/d; 60 Hz,
  3,500 rpm, SG 1.0), stored in SI with its source. `compare_curve_to_spec` reports a model
  curve's head and efficiency at the published BEP. Reference values only: no curve is fitted,
  this is not the Phase B manufacturer calibration, and no result is a validation on this pump.
  Details: `docs/references/centrilift-538flexpump15.md`. The values are cited, not licensed
  (NOTICE section 6), and kept under a narrow exception to D-41 (decision D-59) that the
  Phase B isolation tests enforce.

## [0.6.0] - unreleased (published only after a manually started CI run on the tag succeeds on Linux and Windows; macOS NOT VERIFIED, D-47)

v0.6.0 is a research release of the synthetic ESP digital twin: Phases A–C with all evidence
synthetic E1/E2, no default changed by Phase C, Phase B manufacturer calibration blocked, and no
new real-bearing validation results (the v0.5 conclusions remain unchanged). Release notes:
`docs/releases/v0.6.0.md`.

### Phase C closed: final synthesis (PC-G5 and PC-G6, D-57 Decided)

- `docs/research/v06-phase-c-report.md`: final Phase C scientific synthesis from the PC-G2,
  PC-G3 and PC-G4 records, with a descriptive RUL and uncertainty calibration assessment
  (PC-G5) taken from the archived outputs. No new run and no default change; synthetic E1/E2
  evidence only. PC-G5 and PC-G6 closed (D-57); Phase C closed.

### Tooling

- Cap `mypy` below 2.5 in the `dev` extra. mypy 2.5.0 reports seven new numpy-typing errors in
  `pumpguard.phasec.model` and `identifiability` (reproduced on `main` `27f3fc0`); no source code
  changes. Revisit the typing deliberately later.

### v0.6 Phase C: PC-G4 executed once and closed (D-54 approval, D-55 outcome Decided)

- Registered PC-G4 run on 700 synthetic evaluation wells from frozen code `13693f0` (checkout
  `bc9a6ca`). CAND-2 and CAND-5 both **inconclusive**: each improvement was beyond its margin,
  but an R0 guard was undetermined (CAND-2: false-alert wells and over-coverage; CAND-5: interval
  score). Defaults unchanged. Independent recompute PASS (458 checks). Summaries in
  `docs/results/phase-c/pc-g4/`; the full archive stays in private storage. Synthetic evidence
  only.

### v0.6 Phase C: PC-G4 execution readiness (D-53 Proposed; development seeds only)

- `pumpguard.phasec.pcg4`: registration §10.4–10.6 decision for the two frozen candidates
  (CAND-2, CAND-5): improvement bound, twelve R0 guards, failure rules and the
  missing-prediction sensitivity. Runner `scripts/phasec/pc_g4_run.py` (registered mode needs a
  separate approval record and KEY-G4) and independent recompute
  `scripts/phasec/pc_g4_recompute.py`.
- Freeze addendum `docs/research/v06-phase-c-pc-g4-addendum.md` and readiness record
  `docs/research/v06-phase-c-pc-g4-readiness.md`; dry-run summaries in
  `docs/results/phase-c/pc-g4-readiness/`. Candidate truth-randomisation, causal-prefix,
  late-perturbation and key-hygiene tests. KEY-G4 sealed; no evaluation well generated.
- Corrections after the independent readiness review: undefined statistics (empty well sets,
  zero denominators) are not estimable instead of raising; the wear-MAE contrast uses jointly
  available daily estimates with per-day baseline-error imputation; the recompute also checks
  origins, particle counts, T_mon, T_truth, undefined counts and guard MC-SEs. Dev archives
  unchanged; their decisions reproduce exactly.

### v0.6 Phase C: PC-G4 candidate development (development seeds only)

- `pumpguard.phasec.candidates`: five opt-in candidate layers on the frozen PHDE outputs
  (CAND-1/2 commissioning offset, CAND-3/5 bearing acceleration, CAND-4 combined);
  `run_engines(candidate=...)` and evaluation arms `A-def+CAND-k`. Defaults, engines, advisor
  and Kalman unchanged; `candidate=None` is byte-identical to the frozen 289182f baseline.
- Development report and draft addendum `docs/research/v06-phase-c-pc-g4-development.md`;
  evidence `docs/results/phase-c/pc-g4-dev/`. Selected on development seeds: CAND-2 and CAND-5;
  CAND-1, CAND-3 and CAND-4 not selected (guard failures). Not frozen; KEY-G4 sealed.
- Correction C-1: the first committed `target_bootstrap.json` had zero coverage contrasts (wrong
  outcome-label filter); recomputed from the archived selection outputs as
  `target_bootstrap_v2.json`, original kept. Verdicts unchanged.

### v0.6 Phase C: PC-G3 executed once and closed (D-48 approval, D-49 outcome Decided)

- Registered PC-G3 run on 1,300 synthetic evaluation wells from frozen code `289182f` (checkout
  `cb0e8b3`, approval-only commits). H1.1-PHDE supported, H1.3 (PHDE and Kalman) not supported
  (0/200 false-alert wells), H4.1-PHDE supported. Independent recompute PASS (772 checks).
  Summaries in `docs/results/phase-c/pc-g3/`; the full archive stays in private storage.
  Synthetic evidence only.

### CI policy: macOS verification suspended (D-47); PC-G3 readiness accepted (D-46)

- `ci.yml`: the `test-macos` job and its weekly schedule are removed (owner decision D-47, after
  six arm64 macOS jobs for `289182f` were not acquired by GitHub). Linux and Windows are the
  mandatory platforms; macOS is **NOT VERIFIED** for the current version. Tests unchanged.
- D-46 Decided: PC-G3 readiness accepted at frozen code commit `289182f`. PC-G3 execution is
  not authorised.

### v0.6 Phase C: PC-G3 execution readiness (D-46 Proposed)

- `pumpguard.phasec.evaluation`, `scoring` and `analysis`: the registered PC-G3 evaluation
  pipeline (F3 verification and N reclassification before scoring, section 12 archive).
  `scripts/phasec/pc_g3_run.py` (development dry run; registered mode needs an approval ID and
  the owner's key) and `scripts/phasec/pc_g3_recompute.py` (independent, no package import).
  Readiness record `docs/research/v06-phase-c-pc-g3-readiness.md`. Not run on evaluation seeds.
- After the owner's conditional review: key-free F3 event-state verifier
  (`scripts/phasec/verify_f3_event.py`), registered-run safeguards, registered failure-rate and
  missing-data rules, end-to-end recomputation of the primary decisions with known-answer
  fixtures. Evidence in `docs/results/phase-c/pc-g3-readiness-corrections/`.

### v0.6 Phase C: development freeze (PC-G2 closed, D-45)

- `pumpguard.phasec.stats` (Clopper–Pearson, Wilson, Newcombe method 10, well-level bootstrap),
  `pumpguard.phasec.identifiability` (CW3 static map, I-A analytic derivatives, ranks, Fisher,
  profiles) and `pumpguard.phasec.freeze` (T_mon = 548).
- `scripts/phasec/verify_identifiability.py`: independent I-B (mpmath, 50 digits; no package
  import). `scripts/phasec/pc_g2_*.py`: evidence in `docs/results/phase-c/pc-g2/`; freeze record
  `docs/research/v06-phase-c-pc-g2-freeze.md`; erratum E-2. `mpmath` added to the `dev` extra.
  Development seeds only.

### v0.6 Phase C: truth generator (PC-G1 closed, D-44)

- `pumpguard.phasec`: synthetic truth generator of the Phase C registration (mismatch M0–M3,
  degradation D-H1–H3 and D-M1–M3, events F1–F4, V1/V2 rejection, numerical failures), a runner
  of the frozen engines on measurements only, the A-orc site builder and the isolation controls.
  Development seeds only; no engine, advisor or default changes.
- `scripts/phasec/verify_truthgen.py`: independent verifier (no package import).
  `scripts/phasec/pc_g1_package.py`: evidence package. Results in
  `docs/results/phase-c/pc-g1/` (D-44 Proposed).
- Targeted corrections after the owner's review: 50-digit D-H2 F3 verification (unconfirmed F3
  is outcome N), truth randomisation of every hidden realisation field with per-field positive
  controls, erratum E-1 (`docs/research/v06-phase-c-errata.md`). Supplementary evidence in
  `docs/results/phase-c/pc-g1-supplementary/`; generator outputs unchanged.

### v0.6 Phase C: definition and registration (PC-G0)

- `docs/research/v06-phase-c.md` and `docs/research/v06-phase-c-registration.md`: synthetic
  robustness, identifiability and uncertainty study of the twin, registered before any Phase C
  code (D-43, Decided; PC-G0 closed on merge). No code change; Phase B stays open and manufacturer-dependent work
  BLOCKED.

### v0.6 Phase B: PB-G1 closed

- Supplementary B3 verification of the corrected code (all 200 C1 curves and C0, both speed
  bases, stages, density, units), run once from `e54bb3c`: 0 failures on both sides. Results in
  `docs/results/phase-b/g1-supplementary/`. PB-G1 closed (D-42). The registered PB-G1 outputs are
  unchanged; PB-G0b stays blocked.

### v0.6 Phase B: corrective changes after the PB-G1 evidence review
- Critical points of the operating-point residual are polished with the registered safeguarded
  (bracketed) iteration; near-real complex pairs of r′ are no longer treated as critical points.
- Verifier: double roots of a quadratic decided by the vertex value against its evaluation
  bound (decision 16 revised).
- Suite and verifier cover stage scaling on every curve and under both speed bases, SI unit
  round trips, Δp density scaling and the `rpm_ratio` basis. Supplementary tests:
  `tests/test_phaseb_supplementary.py`. The registered PB-G1 outputs (`b712355`) are unchanged.

### v0.6 Phase B: generic stage model, root search, synthetic B4/B5 (PB-G1 candidate)
- `PumpCurve` gains optional brake power, efficiency, torque, differential pressure rise,
  density scaling, validity checks (`InvalidCurveError`) and an opt-in relaxed monotonic check.
  Existing curves behave as before. Speed basis helpers `speed_ratio`, `speed_from_frequency`,
  `frequency_status` (50/60 Hz catalog, 40–70 Hz unvalidated extension).
- `find_operating_points` and `pumpguard.operating_roots`: complete operating-point root
  search with the registered outcome categories (PB-G0a section 6). `solve_operating_point`
  is unchanged.
- `pumpguard.synthetic_curves` (C1, 200 curves, PCG64 seed 20261213; C0 with a synthetic power
  law) and `pumpguard.stage_domains` (B4, synthetic only: PASS / FAIL / NOT VERIFIED per limit).
- Independent verifier `scripts/phaseb/verify_generic.py` (no `pumpguard` import), suite runner,
  decimal reference fixture, and the registered run in `docs/results/phase-b/g1/`.
  Documentation: `docs/stage-model.md`. Synthetic only; catalog calibration stays blocked.
- **Compatibility:** `PumpCurve(n_stages=True)` is now rejected with `ValueError` (it was
  accepted as one stage). This is an intentional input-validation correction required by the
  registered case S2. Integer and integral-float stage counts behave as before.

### v0.6 Phase B: definition and generic registration (no code)
- `docs/research/v06-phase-b.md`: Phase B definition (physics-based ESP stage model; catalog
  calibration blocked until permission). `docs/research/v06-phase-b-g0a.md`: generic
  registration PB-G0a (synthetic curves, complete operating-point root search, comparison
  rules, clean-environment controls). Decision D-41.

### v0.6 Phase A, A5: independent prior as the default; final report (synthetic twin)
- `TwinScenario` now uses `A4_INDEPENDENT_PRIOR` by default, as registered in D-35 section 3.3.
  The implicit fallback to the simulator's own prior is removed: `twin_prior=None` raises, and
  the oracle prior is only ever passed explicitly. The A4 harness keeps the oracle arm.
- `pumpguard twin validate` uses the independent prior by default (it used the plant's prior).
  `pumpguard twin evaluate` reports which prior the twin used.
- The four viewer timelines in `web/data/` are regenerated with the same commands. The same
  commands with the oracle prior reproduce the old files byte for byte. 2,968 values changed:
  Kalman fields, advisor fields, a few PHDE bearing days. Events, decision days and kinds,
  costs, measurements and PHDE wear estimates are unchanged. Full list in
  `docs/results/twin-v0.6/a5/`.
- A4 harness: day counts use only observed days (erratum D-38), with a regression test.
- PA-G1 macOS evidence archived (`docs/research/evidence/pa-g1-macos-validation-2026-12-11.md`, D-39).
- Final Phase A report with the PA-G0–PA-G4 table: `docs/research/v06-phase-a-report.md`.
- Archived fleet and PHDE results keep their numbers (produced with the oracle prior; noted in
  `docs/digital-twin.md` and `docs/phde.md`).

### v0.6 Phase A, A4: registered prior comparison executed (synthetic twin)
- The registered A4 run (D-35) executed once on 2026-12-11 from b27673d (D-36, D-37). Outputs,
  manifest, SHA-256 hashes and run record in `docs/results/twin-v0.6/a4/`.
- PHDE: no material difference between the oracle and the independent prior (its wear trend does
  not use the prior). Kalman benchmark: the independent prior lowers fleet RUL-interval coverage
  from 0.899 to 0.837 and raises fleet wear error. No false wear alerts in any arm. Healthy and
  drift coverage comes only from open-ended intervals. Synthetic; descriptive intervals.
- Post-hoc, descriptive: finite vs open-ended RUL interval coverage from the archived outputs
  (`scripts/twin/a4_coverage_breakdown.py`, `derived/`); archive integrity tests
  (`tests/test_a4_archive.py`).
- Independent recomputation of every A4 value, interval and count (`scripts/twin/a4_verify.py`).
  Erratum D-38: the M1/M2 eligible and missing day counts of the fleet and bearing scenarios in
  `a4_results.json` are overstated; corrected counts in the A4 README. Values are unaffected.
- The default prior is unchanged until A5.

### v0.6 Phase A, A4: harness for the registered prior comparison (synthetic twin, not run)
- `pumpguard.twin.a4_prior.A4_INDEPENDENT_PRIOR`: the independent prior of
  `docs/research/v06-a4-preregistration.md` §3.1, as literal values.
- `pumpguard.twin.a4` and `pumpguard twin a4 --smoke | --registered --out DIR`: runs both arms
  (oracle prior O, independent prior I) on identical measurement streams, checks that identity
  by SHA-256 per well, scores RUL assessments with the registered censoring rules, and writes
  JSON, Markdown, per-well and per-assessment CSVs, the daily table (one reproducible gzip per
  scenario) and a manifest (commit, command, config, environment, file hashes).
- Guards: seeds at or above 1000 are refused unless `--registered`; `--registered` runs only
  the registered configuration, from a clean working tree, into an empty output folder.
- `tests/test_a4.py` (non-reserved seeds only). The registered run has **not** been executed;
  it needs the owner's separate approval. The default prior is unchanged.

### v0.6 Phase A, A3: viewer labelling without truth leakage (synthetic twin)
- Every number the 3D viewer renders, and every tooltip with a number, is tagged with its
  evidence layer (`data-layer`): a dotted underline in the layer's colour, the layer named in
  the tooltip, and an "Evidence layers" legend in the dashboard. Layers follow
  `docs/twin-timeline-schema.md`.
- Permanent "Limits" line in the header (a short form on phones) with *What this does not
  show*; 3D motion labelled illustrative. Simulator truth stays behind the toggle, off by default.
- Text painted into canvases (3D depth marks, chart axes) goes through `paintText()` /
  `paintLines()` in `web/js/painted.js`, which records each label with its layer. The 3D depth
  marks are tagged illustration and read "≈ 400 m / illustrative" (not measured or validated
  depths); the legend says so. Chart axis numbers are tagged context.
- 3D labels update their status even when off-screen, so a label never keeps a stale status.
- `tests/e2e/viewer_replay.cjs`: with the truth toggle off, three runs and their copies with a
  randomised truth block render identically (panel HTML, chart pixels, 3D scene state and
  labels, approval dialogs, info panels); with the toggle on the difference is detected
  (control). No untagged number or tooltip; limits line visible in every camera view on a
  desktop and a phone. `--only` runs selected steps while debugging.

### v0.6 Phase A, A1: timeline layer contract (synthetic twin)
- Timeline schema 3: all simulator truth moves into one top-level `truth` block written by the
  new module `pumpguard.twin.truth` (per-day wear, bearing damage, true flow, true sensor bias
  and true lost production; the hidden pump life, injected drifts and fleet prior; the
  true-cost run summary). Day records no longer carry `truth` or `cost_usd.lost_production`;
  the top-level `summary` and the scenario's `first_life`, `drifts` and
  `twin_prior_differs_from_truth` are gone from the operational part.
- `operational_timeline()` builds the non-truth part of the file from the twin's records, the
  site and the twin's assumed prior only; it no longer constructs the plant. Changing or
  randomising every truth value leaves it byte-for-byte identical (tested).
- `pumpguard.twin.timeline_schema`: layer, unit, source and timestamp for every field path,
  a validator (every value tagged, truth only in `truth/`) and `migrate()` for schema-1 and
  schema-2 files, which moves their truth (including the pre-A2 `true_bias` evidence) into the
  `truth` block and changes nothing else. Rule table and layer definitions in
  `docs/twin-timeline-schema.md`; tests in `tests/test_timeline_schema.py`.
- Seventh schema category `context` for non-evidential metadata only (owner clarification,
  D-34): the six evidence layers are unchanged, `context` may never cover or derive from truth
  (checked at import and by the validator), its values are tested to be independent of the
  truth, and units and timestamps that do not apply are marked `n/a`.
- 3D viewer: truth is split from the file in one place (`splitTruth`), older files get the same
  split, and "Lost production" (simulator truth) is shown only with the hidden-truth toggle on.
- `web/data/*.json` regenerated with the same commands (schema 3).

### v0.6 Phase A, A2: truth isolation (synthetic twin)
- A sensor-check recommendation's evidence no longer carries the simulator's injected drift
  (`true_bias`), which the 3D viewer showed in the approval dialog. The drift is recorded in the
  day's `truth` block as `sensor_bias` (`flow_rel`, `intake_bar`, `discharge_bar`).
- The condition engines are built without the plant object; one function, `_truth_record`,
  writes the exported truth block (replaced by `pumpguard.twin.truth` in A1).
- `tests/test_truth_isolation.py`: no import or attribute path from the estimators, PHDE, the
  advisor, the decision log or the economics module to the plant's hidden state; no truth key
  in any evidence; the rest of the export and the decision log byte-identical when the truth
  block is randomised or deleted; estimates, findings, advice and decisions byte-identical when
  the same measurements come from a different hidden pump life.
- `web/data/*.json` regenerated with the same commands; only the truth block, the removed
  evidence field and the version label change. The viewer never shows `true_bias` from older
  files. `docs/results/twin-v0.6/story/` is a historical schema-1 result and is not edited.

### Code-quality cleanup (no change to results)
- Three `assert` statements that guarded internal invariants in `baselines.py`,
  `twin/phde.py` and `cli.py` are now explicit checks that raise `RuntimeError` / `ValueError`,
  so they also hold under `python -O`. Reachable behaviour is unchanged.
- Direct unit tests for `pumpguard._validation` (`as_signal`, `require_positive`,
  `require_band`), including boundary and invalid inputs, plus one test per replaced assert.
- `docs/security-findings.md` records the disposition of each static-analysis security finding.
  `bandselect/` and `scripts/protocol/` are frozen and were not touched.

## [0.5.0] - 2026-12-11

v0.5.0 is a research release whose main content is a **negative pre-registered result**: on the
Paderborn bearing rig at 900 rpm, training-only demodulation band selection did not improve the
envelope rule at the registered criteria (H1 not supported), and no arm reached a usable
operating point at that speed (selected band: sensitivity 0.28 at specificity 0.89; best balance,
the secondary all-condition arm: 0.49 at 0.78; a judgment, no usability criterion was registered). Paderborn is a
bearing test rig; nothing here validates pump or ESP diagnosis. Release notes:
`docs/releases/v0.5.0.md`.

**Version labels.** The G6 run used commit `5fc3f8d` (tag `v0.5-g6-run`), whose package label is
still `pumpguard 0.4.0`; every G6 output records that label. Between `5fc3f8d` and v0.5.0,
`src/pumpguard/` changes only in `_version.py`; the other changes are documentation and
read-only scripts under `scripts/protocol/`.

### Post-G6 outputs and records (documentation only)
- Outputs of `diagnostic_94.py` (§9.4, registered exploratory, D-32) and `c0_threshold_check.py`
  (post hoc, review M2), run once by the owner on 2026-12-10 from `29673c5`, archived in
  `docs/results/paderborn-real3-v0.5/post-g6/` with hashes and receipt checks, and reported in
  section 8.7 of the results page with figure 9. Both cross-checks against the G6 records pass.
  No G6 number, frozen file or conclusion changes.
- First-run G2 report (`gate_G2.json`, amendment 2 criteria, FAIL) archived byte for byte in
  `docs/results/paderborn-real3-v0.5/G2/` (review m6).
- `post_g6_report.py`: figure legend no longer cut off; title states the full-record lengths.
- The two review reports are no longer in the repository; their findings and responses stay in
  section 12 of the results page.

### Follow-up independent review (Accept with minor revisions)
- Follow-up review of the corrections (full report kept outside the repository; findings
  summarized in section 12 of the results page): 0 critical, 0 major, 5 minor.
- Wording fixed: "minimum detectable effect" renamed (smallest effect that could have met the
  criteria; a power-based value would be larger); the bearing-level view no longer called the
  effective sample; "not a usable detector" stated as a judgment with every arm's operating point,
  VG included; the macOS release condition described as a manual check (`release.yml` gates only
  PyPI, after publication); interpretation caveats for the §9.4 output written before it is seen.
- `diagnostic_94.py`: proportions instead of quartiles for 0/1 indicators, harmonic-in-window
  flags in the summary, optional `--cube` cross-check against the G6 features.
  `c0_threshold_check.py`: self-consistency check against C0's G6 outcomes.
  `post_g6_report.py`: tables and a figure from both outputs.

### Independent review of the G6 result and corrections (decision D-32)
- Independent review (2026-12-10; full report kept outside the repository, findings and
  responses in section 12 of the results page): every registered statistic
  reproduced with separate code, 0 critical findings, verdict "major revisions to the report, not
  to the experiment".
- **Deviation recorded (D-32):** the amendment 2 §9.4 exploratory diagnostic was registered but
  not produced by the run. The results page's "no deviation … every registered output exists"
  is corrected; D-30 annotated. New read-only script `scripts/protocol/diagnostic_94.py`
  produces it after G6 on the machine holding the data (labelled; no decision depends on it).
- KA16: per-fold C0 thresholds (fold 1: 17.74 vs 6.52–8.13) and the alternative explanation
  (control-threshold composition) added; ΔBA without KA16 and KI18 is −0.020. New read-only
  script `scripts/protocol/c0_threshold_check.py` (post hoc, descriptive, needs the cube).
- Sensitivity and specificity next to BA in every summary; "independent audit" renamed
  recomputation audit; leakage wording limited to what was checked; limitations on S1
  stratification, S2 small-cluster coverage and the smallest effect that could have met the criteria (ΔBA ≈ +0.14);
  bearing-level view (V1 3 of 10 damaged bearings, C0 1 of 10; sign test p = 0.25); "Reproduce
  G6" section; `docs/protocol/README.md` records which frozen protocols have been executed.
- Version 0.5.0 in `_version.py` and `CITATION.cff`.

### v0.5 G6 result: H1 not supported (real data, single pre-registered run)
- G6 executed once on 2026-12-10 by the owner (tag `v0.5-g6-run` = `5fc3f8d`, no rerun; one
  exploratory output missing, see D-32). Registered conclusion: **"H1 not supported: no meaningful improvement at the
  pre-registered criteria."** BA(V1) 0.584 [0.440, 0.722], BA(C0) 0.525 [0.444, 0.630],
  ΔBA +0.059 (S2 95 % [−0.033, +0.173]), S3 p = 0.2006 (9 999 permutations). R1 holds (1–5 kHz)
  but no band is adopted. Sensitivity 0.281 (V1) vs 0.120 (C0) at specificity 0.887 vs 0.930.
  Secondary arms are descriptive only; VG 0.636 at 900 rpm.
- Original outputs stored byte for byte in `docs/results/paderborn-real3-v0.5/G6/`; write-up,
  figures, audit and labelled post-hoc tables in `docs/results/paderborn-real3-v0.5/`, listed in
  `NOTICE`. `scripts/protocol/g6_report.py` recomputes every statistic from the exports (all
  identical) and regenerates the figures.
- Decision register D-30 (outcome) and D-31 (review, then v0.5.0 release, then v0.6 twin Phase A); README, ROADMAP, 12-week
  roadmap and progress report updated.

### v0.5 gate G3 closed; G6 readiness report (real data, pre-check only)
- G3 **PASS** on 2026-12-10 (owner's run, commit `6c86524`): R0 = 0.4685836297141851 exactly
  (tolerance 1e-9), outer folds identical to v0.4, 1 196 of 1 200 files, 4 765 segments and the same
  4 rejected files as v0.4. Reports and closure record in `docs/results/paderborn-real3-v0.5/G3/`,
  listed in `NOTICE`. Only D0 was computed; no V1 outcome.
- `docs/research/g6-readiness.md`: gates G0–G5, frozen hashes, leakage tests, reproducibility
  items, G6 commands and possible outcomes. G6 has not been run and needs the owner's approval.
- Amendment 2 section 14 documentation: pointer in `docs/benchmark-protocol.md`, `ROADMAP.md`
  v0.5 item, dataset card (inverter, pole pairs, charge-amplifier filter order).
- `docs/research/progress-report.md`: gate status G2 PASS, G3 PASS, G6 ready.

### v0.5 gate G2 closed (real data, pre-check only)
- G2 **PASS** under frozen amendment 2.1 on 2026-12-10 (owner's run on Windows): 300 files,
  1 196 segments, 4 kHz channels equal and 16 000–16 008 samples, phase currents as long as
  vibration, vibration 4 s ± 10 %, the four registered short files. Implied 64 kHz rate (evidence
  only) median 64 001 Hz. Closure record, the passing report and the read-only diagnosis of the
  first (amendment 2, FAIL) run are in `docs/results/paderborn-real3-v0.5/G2/`, listed in `NOTICE`.
  No V1 outcome was computed. G3 is next; G6 still needs the owner's separate approval.

### Protocol freeze: amendment 2.1 (v0.5.1), gate G2 criteria
- **Amendment 2.1 frozen on 2026-12-10** by the project owner (text signed off, decision D-29).
- SHA-256 of `docs/protocol/amendment-v0.5.1-g2-recording-length.md`:
  `59b99a54795aa40ac417da9aad94abfc053be799a03a82879890ae23da2a43d1`
- SHA-256 of `docs/protocol/amendment-v0.5.1-config.json`:
  `301c3bc522da291b34a2dc8b1411f9cd730eada067e8b48ce1fd294cb79ff5ac`
- Machine-readable record: `docs/protocol/amendment-v0.5.1-freeze-record.json`. Amendment 2 files
  and hashes unchanged.

### Added: amendment 2.1 (v0.5.1), gate G2 recording length (decision D-29)
- `docs/protocol/amendment-v0.5.1-g2-recording-length.md` and `amendment-v0.5.1-config.json`,
  drafted and then frozen on 2026-12-10. The first G2 run (2026-12-10) failed the sample-ratio rule on
  33 of 300 files: their 64 kHz recording is 4.004–4.33 s long while force, torque and speed are
  4.0 s. The motor-current fundamental puts the 64 kHz rate at 63 969–64 026 Hz, so the rule's
  premise (both systems record equally long) is false. The amendment replaces it with G2.3 and G2.4;
  the frozen amendment 2 files and hashes are unchanged.
- `check_gate_g2(..., amendment=...)` evaluates G2.1–G2.6; without it, the amendment 2 criteria
  (so the failed run stays reproducible). Both add the implied 64 kHz rate per file (evidence, not
  a criterion) and a `provenance` report (inventory vs the frozen verification file, optional
  archive MD5s, copy in the data folder) that never affects the verdict.
- `load_g2_amendment` refuses a draft unless `allow_draft`; the output is then labelled
  "DRAFT, not a gate result" with `passed: null`. A frozen amendment must match its freeze record
  and `CHANGELOG.md`.
- CLI: `pumpguard paderborn g2 ... [--amendment PATH] [--allow-draft] [--archives DIR]`; the
  output file is never overwritten.
- `scripts/protocol/diagnose_g2.py`: the read-only diagnosis behind the draft.

### Changed
- Gate G2: the archive-verification hash check is no longer a pass/fail entry. It was added in
  the implementation and was not an amendment 2 criterion (amendment 2.1 section 4).

### Changed: owner decisions D-19 to D-26 (2026-12-10)
- `docs/research/decision-register.md`: the eight review-finding proposals are now owner decisions,
  D-24 to D-26 with conditions (email to the KAt researchers before any U8 claim; five separate
  statuses for the Python downloader; a registered protocol before any `artificial_to_real` run).
- `docs/research/progress-report.md`: status of 2026-12-10 (G0, G1, G4a, G4b, G5 pass; G2, G3, G6
  blocked until they run on the owner's machine); D-13 recorded as decided (G2 and G3 authorized,
  G6 not). Frozen amendment 2 and its config are unchanged.

### Changed: PR #15 follow-ups (decision D-27)
- README: the ESP twin section is marked as a synthetic preview outside the v0.5 evidence.
- `.github/workflows/pages.yml` runs only by hand; a push to `main` no longer tries to publish the
  viewer (a Pages site can be public even for a private repository).

### Fixed
- Viewer: the illustrative fluid speed followed the simulator's hidden true flow; it now follows
  the flowmeter reading. The tubing info text shows the flowmeter reading instead of the true rate.
  A timeline without `truth` (as real data would be) no longer breaks the page;
  `tests/e2e/viewer_replay.cjs` checks this case.

### Added: PHDE, the twin's condition engine (synthetic)
- `pumpguard.twin.phde`: Pump Health & Degradation Engine. Expected vs measured head (m), signed
  head residual and relative head deficit at the measured flow; robust 90-day Theil–Sen trend
  (minimum history 14 readings over 10 days, start-up days excluded, catalog flow range);
  Stage Wear Index (0 new, 100 underload trip). Bearings: BPFO, RMS and kurtosis inverted through
  the generator's calibration and fused by inverse variance (contributions reported), BPFI as a
  cross-check, 3-of-5 detection, log-Theil–Sen growth, Bearing Damage Index; missing vibration
  is projected, then unavailable, never healthy. Pump Health Index (0–100), limiting assembly,
  status and range; incomplete pictures are upper bounds.
- Shared `SensorCheck`: a flagged gauge is substituted by its well-model value (retroactively
  over the trend window), a flagged flowmeter excludes the reading; used / substituted /
  excluded is recorded per reading.
- Advisor: `DegradationBelief` (with the bearing-onset window), RUL to the first modeled event
  (median, 80 % prediction interval, limiting failure mode, explicit beyond-horizon), kept
  separate from the economic pull date.
- Evidence-linked recommendations with a `component`: sensor check, **hydraulic inspection**
  (new decision kind; $5 k + 0.5 day, `Economics.inspection_usd`, `inspection_downtime_days`),
  workover. Approve / reject workflow unchanged.
- Kalman filters kept as a benchmark: `--estimator kalman`, policy `twin_kalman`, and a `kalman`
  series in every PHDE timeline.
- Timeline schema 2 (`schema_version`, `phde` per day, `phde_config`, `phde_reference`, `indices`,
  `advice.rul`); older timelines still open in the viewer.
- `pumpguard twin run --scenario {story,healthy,wear,bearing,drift} --estimator
  --vibration-outage`; `pumpguard twin validate` (PHDE vs Kalman on reserved seeds 10000+, with a
  no-sensor-check ablation).
- Viewer: click the pump, motor, a gauge or the new flowline flowmeter for PHDE's evidence on the
  playback day (camera focus, selection brackets, charts); dashboard with PHI, limiting assembly,
  RUL range and recommendation; status symbols + text and a hatched "no data" state; run
  selector (story, wear, drift, bearing cases); narrow-screen layout; legacy files labelled.
  Fixed: clicks on parts inside the see-through casing selected the casing.
- `tests/e2e/viewer_replay.cjs` (Playwright) and a `viewer-e2e` CI job: the two acceptance cases
  through CLI → JSON → viewer, narrow screen, schema-1 file. `twin validate` CI smoke step.
- `docs/phde.md`, results in `docs/results/phde/`, screenshots `docs/images/phde_pump_wear.jpg`,
  `phde_sensor_drift.jpg`; `docs/images/twin_run.png` regenerated (workover days are gaps).
- 25 PHDE tests and viewer-data checks for every committed run.

### Results (synthetic)
- Gauge drift, 20 wells: 0/20 false wear alerts with the sensor check (PHDE and Kalman), 20/20
  without it. Bearing RUL 80 % interval coverage 76 % (PHDE) vs 71 % (Kalman), 220 assessments.
  Kalman wear error is lower by 0.04 pp of head [0.03, 0.06].
- Fleet (30 wells × 3 years): PHDE twin $811 k/well/year, $118 k [$61 k, $181 k] below the best
  calendar, but $25 k [$20 k, $33 k] above the Kalman twin, the cost of 1.2 hydraulic
  inspections per well-year that an exact simulator cannot reward.

### Added: ESP digital twin (v0.6 research preview, synthetic)
- `pumpguard.twin`: `plant` (stage wear + bearing damage truth model on the v0.3 hydraulics,
  noisy sensors, sensor drift, vibration calibrated from the signal generator), `estimator`
  (Kalman / extended Kalman filters, EWMA residual checks with directional fault isolation),
  `advisor` (renewal-reward workover timing), `decisions` (approval log, JSON Lines),
  `simulation` (policies on common random numbers, timeline export, figure) and `evaluation`
  (paired fleet comparison with bootstrap intervals).
- `pumpguard twin run` and `pumpguard twin evaluate [--mismatched-prior]`.
- `web/`: Three.js 3D viewer of the wellsite and ESP string that replays the twin's timeline and
  takes Approve / Reject decisions.
- `docs/digital-twin.md`, results in `docs/results/twin-v0.6/`, figure `docs/images/twin_run.png`.
- `docs/images/twin_3d_viewer.jpg`, `.github/workflows/pages.yml` (optional GitHub Pages deploy of `web/`).
- 29 tests (309 in total).

First run on measured data (Paderborn `real3`) under the fixed protocol and amendment 1, plus
archive verification for the Paderborn loader.

### Added
- v0.5 real-data pre-check tooling (authorized 2026-12-10, G2/G3 only): `pumpguard paderborn g2`
  (gate G2 counts and ratios) and `pumpguard paderborn cube` (D0-only cube for G3, segmented
  exactly as v0.4 and compared with the stored v0.4 provenance); `bandselect --g3-only` now
  saves `gate_G3.json`. Runbook: `docs/v05-real-data-prechecks.md`.

### Fixed
- `BandCube.load` read `rpm` with pandas' default float parser, so a saved cube failed its own
  SHA-256 check after loading. It now reads floats round-trip exactly. Found while testing the
  cube builder; the G4/G5 runs did not load cubes and are unaffected.

### Added: v0.5 band selection, synthetic controls and earlier entries
- Synthetic controls of amendment 2 run once from commit `977139c` (synthetic data only):
  G4a, G4b and G5 all pass their frozen criteria. Results, per-gate `gate.json` and a README in
  `docs/results/paderborn-real3-v0.5/synthetic/`; runner `scripts/protocol/run_synthetic_controls.py`.
  G5 data-set seeds 2026–2045 registered beforehand as decision D-28.
- `pumpguard.bandselect` (v0.5, for gate G1; **not executed on real data**): hash-verified
  loader of the frozen amendment 2 config, candidate band sets from the frequency rule, per-band
  envelope feature cube, nested bearing-wise selection for arms V1, C0, R0, V1-45, V2 and VG,
  statistics S1–S3, decision rules P1/P3/P2 and R1, report writer, synthetic controls (G4a, G4b,
  G5 helpers) and `pumpguard bandselect`. Implementation choices the amendment leaves open are
  listed in `docs/bandselect-implementation.md`. `tests/test_bandselect.py` covers leakage checks
  L1–L13, band sets, tie-break, δ rule, S2 pairing and stratification, the permutation p formula
  and determinism (56 tests, 386 in total after merging main).
- `pumpguard.datasets.paderborn_archives` and `pumpguard paderborn verify`: sizes and MD5s of all
  31 archives in the Zenodo mirror (DOI 10.5281/zenodo.15845309), a check that each bearing has
  20 measurements × 4 operating conditions (gaps, extras and duplicates are reported), and
  `paderborn_verification.json`, which `build_feature_table` copies into its report.
- `scripts/paderborn/fetch_real3.ps1`: Windows download + MD5 + extraction helper for `real3`.
- `examples/paderborn_real3_figure.py` and figure `docs/images/paderborn_real3.png`.
- Dataset card: Zenodo mirror section (licence label, missing KA08, what the MD5s do and do not
  prove), fact-sheet check and values observed in real files.
- 10 tests (280 in total).
- Protocol amendment 2 (v0.5 demodulation-band selection), **frozen 2026-11-22, not
  executed**: `docs/protocol/amendment-v0.5-demodulation-band-selection.md` and its config
  `docs/protocol/amendment-v0.5-config.json`, with the freeze record, the Draft 4 → 5 change
  report, the PR #12 evidence review and the freeze-readiness report in `docs/protocol/`.
- `scripts/protocol/check_amendment2.py`: checks the amendment against its config (registered
  parameters, band sets recomputed from the rule, prose values, status fields), against the
  evidence hashes and the stored G3 value, recomputes the G3 folds and, once frozen, compares
  the recorded freeze hashes with the files. 10 tests (290 in total).
- `docs/research/`: 12-week roadmap and scientific decision register.
- `pumpguard.datasets.paderborn_fetch` and `pumpguard paderborn fetch DEST --task T`:
  cross-platform (pure Python) download of a task's archives from the Zenodo mirror, with resume,
  retries, size and MD5 checks against the pinned manifest, and the SHA-256 of each verified
  archive (PR #12 follow-up F1). It does not extract RAR files (follow-up F2 stays open).
  10 tests with a fake server; a live download was not tested from the development container.
- `docs/research/review-findings-2026-12.md` (investigation of review findings, verified vs
  hypotheses) and `docs/research/progress-report.md` (engineering progress report with
  PASS / FAIL / BLOCKED / NOT VERIFIED criteria); decision register entries D-19 to D-26
  (proposed).
- `NOTICE`: the MIT License covers the code only; the Paderborn `real3` results and figure
  derive from CC BY-NC 4.0 data and carry its attribution and terms (decision D-15).

### Fixed
- Windows: the amendment checks failed because Git checked the frozen files out with CRLF line
  endings, which changes their SHA-256. `.gitattributes` now keeps `docs/protocol/` and
  `docs/results/` byte-for-byte on every OS, and a test names any file with CRLF line endings.

### Protocol freeze
- **Amendment 2 (v0.5) frozen on 2026-11-22** by the project owner, after gate G0: evidence
  PR #12 merged into `main` as `0ca01b4` (evidence commit `d203b5e`, four result hashes as in
  section 2.1 of the amendment), checker passing, owner sign-off recorded.
- SHA-256 of `docs/protocol/amendment-v0.5-demodulation-band-selection.md`:
  `34fc3dd2522d429c404d7ea5150df18f8631853a0535a646164ebedad1730f0a`
- SHA-256 of `docs/protocol/amendment-v0.5-config.json`:
  `1d638e670cac6568a84ee1d41ee240f6d2528d1c0cf8ff78c8bad64cc63ef9fd`
- Owner decisions: S3 permutation test with 9 999 permutations, p = (1 + k) / 10 000; decision
  rules P1, P3 and P2, with R1 for any reproducible-band claim. Machine-readable record:
  `docs/protocol/amendment-v0.5-freeze-record.json`.
- Not executed: no v0.5 code exists yet, and no v0.5 computation has run on real data.

### Results
- Paderborn `real3` from the Zenodo mirror (15/15 archives MD5-verified, 1 200/1 200 files
  present, 1 196 used, 4 765 segments). Unseen-bearing balanced accuracy: detection 0.766
  [0.60, 0.92] (single-feature threshold), diagnosis 0.583 [0.44, 0.73] (envelope rule). No
  learned model beats every baseline. A random segment split inflates the random forest to 0.994
  (+0.48 in diagnosis). Write-up, reports and verification record in
  `docs/results/paderborn-real3/`.

### Fixed
- Real Paderborn files store `Unit` as an empty MATLAB array; `read_measurement` and
  `inspect_file` raised `ValueError` or printed `[]`. Empty fields now read as "" ("unspecified
  in source" in provenance). Found on the first real file; regression test added.
- Benchmark report header: "a electromechanical" → "an electromechanical".

### Changed
- Bearing table: KI04 and KI14 note the outer-ring indentation listed in their fact sheets
  (label unchanged: `inner`).
- Model cards, README, `docs/leakage-experiment.md` and `ROADMAP.md` updated with the real-data
  results.
- Pre-commit: the trailing-whitespace hook skips `.diff` files, whose context lines end with a
  space.

## [0.4.0] - 2026-11-21

Research-preview v0.4 includes: learned models judged against the baselines, and the random-split vs
group-split experiment.

### Added
- Optional extra `[ml]` (`scikit-learn>=1.3`). The core package never imports scikit-learn.
  Without the extra, learned models raise `ImportError` with the install command.
- `pumpguard.models`: `LogisticRegressionModel` (z-score, L2, balanced class weights) and
  `RandomForestModel` (300 trees, min leaf 3, balanced class weights). Both use the baseline
  interface (`fit`, `predict`, `describe`) with fixed hyperparameters. Readable explanations:
  `coefficients()` and `importances()`.
- `run_benchmark(..., learned=True)` and `pumpguard benchmark --learned`. Learned models run on
  the same folds as the baselines and are included in the leakage check.
  `results["decision"]` applies the protocol rule: a model counts as better only if its lower
  95 % bound beats every baseline's point estimate. The report has a matching section.
- `pumpguard.leakage.compare_splits` and `pumpguard leakage`: the same model under group k-fold
  and random k-fold over several fold seeds, with inflation per repeat, a Markdown + JSON report
  and an explanation of below-chance group scores.
- `synthetic_feature_table(severity_range=...)` for subtle-fault synthetic tables.
- `examples/leakage_experiment.py` and figure `docs/images/leakage_vs_severity.png`.
- Docs: `docs/leakage-experiment.md`, model cards for both learned models, and protocol
  amendment 1 (learned models, fixed hyperparameters, written before any real result).
- 25 tests (270 in total). The learned-model tests skip without scikit-learn.

### Changed
- Benchmark report: the results table column is now "Model", and each row has
  `kind: baseline | learned` in `results.json`. Baseline results are unchanged.
- CLI: a missing optional dependency exits with code 2 and a message instead of a traceback.
- CI installs `.[dev,ml]`, runs the learned benchmark and the leakage experiment, and adds a
  core-only job without scikit-learn.

## [0.3.0] - development milestone (included in v0.4.0)

First opt-in path to real measurements (scope of issue #3) and a mechanically interpretable
pump/ESP layer (scope of issue #4).

### Added
- `pumpguard.datasets.provenance`: required provenance schema for every recording,
  `validate_provenance()` raising `ProvenanceError` with **all** problems listed.
- `pumpguard.datasets.paderborn`: reader for locally downloaded Paderborn KAt bearing files
  (CC BY-NC 4.0, never bundled). Covers the operating-condition and bearing tables from Lessmeier
  et al. (2016), a filename parser, and a `.mat` reader that finds channels by name instead of
  hard-coded struct indices. Also checks documented sampling rates and the 4 s duration, uses
  the measured speed channel with a ±20 % plausibility check, skips corrupt files and reports
  them, and builds a feature table with `group_id` = physical bearing.
- Predefined tasks `real3`, `artificial_to_real` and `all_single`.
- `pumpguard.baselines`: majority class, single-feature threshold, envelope physics rule,
  nearest centroid. All numpy-only and able to describe the rule they learned.
- `pumpguard.evaluation`: stratified group k-fold, random k-fold (for leakage checks only),
  metrics, group-bootstrap confidence intervals.
- `pumpguard.benchmark` and CLI `pumpguard benchmark`: detection and diagnosis tasks, 95 %
  intervals over groups, per-group and per-condition failure modes, a leakage check, and a
  Markdown + JSON report. `--synthetic` gives a dry run.
- CLI `pumpguard paderborn index | inspect | features`.
- `6203` bearing preset (8 balls, 6.75 mm, pitch 28.55 mm).
- Docs: Paderborn dataset card, benchmark protocol written before any real result.
- Example `examples/benchmark_paderborn.py`; 72 new tests using only invented `.mat` fixtures.

#### Pump operating point, orders and sensors (issue #4)
- `pumpguard.units`: exact SI conversions (BPD, ft, bar, psi, temperature).
- `pumpguard.hydraulics`: typed `OperatingPoint` with derived hydraulic power, efficiency and
  NPSH margin. Inconsistent data (efficiency > 1) is rejected. Also adds `PumpCurve`
  (multistage, affinity-scaled, invertible, no extrapolation), `WellSystem` (linear IPR, static
  lift, friction) and `solve_operating_point`, which finds the pump/system intersection.
- `pumpguard.orders` (mechanism): shaft and vane-pass frequencies, rpm from VSD frequency with
  poles and slip.
- `pumpguard.sensors` (sensor): `SensorSpec`, observability checks (Nyquist, anti-alias,
  2.56× margin), voltage-to-acceleration conversion, `measure()` for simulating acquisition.
- `pumpguard.regime`: synthetic speed sweep (consistent intersections), speed × flow grid, and
  `naive_affinity_projection` to quantify the error of Q ∝ f / Δp ∝ f² projections.
- `pumpguard.datasets.scada`: typed SCADA CSV loader (units, finite values, logging interval,
  gaps) and `time_block_split` (by day, chronological, optional embargo).
- Docs `esp-operating-point.md` and `lab-rig-plan.md` (instrumentation, acquisition IDs,
  rig-to-dataset path, safety boundaries, claim limits). Example
  `examples/esp_operating_regime.py` with figure. 64 exact and property tests.

### Fixed
- README clone instructions: `cd -PumpGuard-AI` fails because `cd` reads the leading `-` as an
  option. The repository is now cloned into `pumpguard-ai`.
- `docs/datasets.md` and `docs/validation.md` described features that do not exist
  (`--input-csv`, Welch PSD, order band power, a "4.2x impulse", three labels, crest factor 0).
  Both now match the implementation.

### Changed
- Dataset policy: loaders read user-downloaded files from a local path; nothing is downloaded
  automatically (licence terms stay with the user).
- `.gitignore` excludes `*.mat` and `*.rar`.

## [0.2.0] - unreleased

### Fixed
- Quick start failed with `ModuleNotFoundError`: the `src/` layout requires installing the
  package. Docs now use `pip install -e .`; tests are collected correctly.
- `LICENSE` was missing the MIT liability paragraph.
- Bearing impacts were rounded to whole samples, shifting the repetition rate (133 Hz instead of
  126 Hz in the v0.1 demo). Impacts are now placed at exact sub-sample times.
- The generator accepted a resonance above Nyquist (aliasing). Configurations that would alias
  now raise `ValueError`.

### Added
- Bearing kinematics: `BearingGeometry`, BPFO/BPFI/FTF/BSF, `6205` preset.
- Synthetic conditions `misalignment`, `bearing_outer`, `bearing_inner`, `cavitation_like`;
  vane-pass tone in every signal; `severity`, `noise_std`, `n_vanes`, slip and resonance
  parameters via `SignalConfig`.
- `simulate()` returning a `SyntheticSignal` with provenance metadata (`"synthetic": true`).
- Frequency-domain features: amplitude spectrum, shaft-order amplitudes, vane-pass amplitude,
  spectral centroid, high-frequency energy ratio, envelope spectrum and envelope peak ratios.
- More time-domain features: skewness, std, peak-to-peak, shape/impulse/clearance factors.
- `make_synthetic_dataset()` with virtual machines (`group_id`) and leakage-safe
  `group_train_test_split()`.
- CSV + JSON-sidecar I/O (`save_signal`, `load_signal`) usable with real recordings.
- `pumpguard` CLI with `demo`, `features`, `dataset`, `bearing` commands.
- Three-panel overview figure (waveform, spectrum, envelope spectrum).
- Test suite (105 tests), CI on Linux/Windows/macOS for Python 3.10–3.13, ruff, strict mypy,
  pre-commit, Dependabot, PyPI trusted-publishing workflow.
- Community files: Code of Conduct, Security policy, issue/PR templates, citation file,
  roadmap, dataset and model card templates.

### Changed
- Default sampling rate is now 12 kHz (was 2 kHz) so bearing resonances fit below Nyquist.
  Pass `fs=2000` to `generate_signal` for the old rate.
- `bearing_like` is deprecated in favour of `bearing_outer` (still accepted, with a warning).
- Undefined ratios (e.g. crest factor of an all-zero signal) are `nan` instead of `0.0`.
- Non-finite input to feature functions raises `ValueError`.
- `demo_health_score` moved to `pumpguard.health` (still importable from `pumpguard.features`).

## [0.1.0] - 2026

### Added
- Initial prototype: synthetic healthy / imbalance / bearing-like signals, RMS, peak, crest
  factor, kurtosis, toy health score, CSV and plot export.
