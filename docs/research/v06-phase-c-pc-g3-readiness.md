# v0.6 Phase C: PC-G3 execution-readiness package

> **Status: conditionally approved for readiness (D-46 Proposed); corrections in §6–§10 for
> readiness acceptance.** The owner reviewed PR #52 at `d49b2ed` (2026-12-12 22:31Z) and gave a
> conditional readiness approval with blocking corrections. **PC-G3 execution is not
> authorised.** No evaluation seed ID (30000–39999) has been generated, and KEY-G3 and KEY-G4
> have not been requested or read. Every number below comes from development seed IDs 0–999
> (or, in tests only, a throwaway entropy on development seed IDs) and only shows that the
> pipeline runs; it is **not** a Phase C result. All Phase C evidence is synthetic (E1/E2) and
> says nothing about real ESP diagnostic accuracy, field reliability or safe industrial
> operation.
>
> Sections 1–5 are the package as first submitted at `d49b2ed`, kept for the record; where §6–§10
> differ, §6–§10 apply.

The registration ([`v06-phase-c-registration.md`](v06-phase-c-registration.md), sha256
`9a091c12…5616`) is unchanged. PC-G2 is closed (D-45): T_mon = 548 days; the primary family is
H1.1-PHDE, H1.3-PHDE, H1.3-Kalman and H4.1-PHDE at two-sided 99 %; H5.2-PHDE is descriptive.

## 1. What is implemented

| Registration | Implementation |
|---|---|
| §5 seeds, keys, substreams | `pumpguard.phasec.evaluation.pc_g3_seed_plan()` (1,300 wells, cell-table order, N2 = 30400–30499 + 31200–31299); registered mode reads the key from `PUMPGUARD_EVAL_KEY_FILE` through the existing `load_evaluation_entropy("KEY-G3")`, which checks the SHA-256 before anything is generated; only "KEY-G3 hash check: PASS" is logged |
| §3.5 F3 verification | Stage 1 generates every well; every well with an F3 event goes to the independent 50-digit verifier (`scripts/phasec/verify_truthgen.py`, run with `python -I`, no package import). Stage 2 applies `apply_f3_verification` **before any arm runs or anything is scored**: an unconfirmed F3 is outcome N. Any verifier disagreement, or no verifier output, confirms no F3 |
| §6.1 cells and arms | `run_batch` runs A-def, A-match, A-0.5, A-2 and A-orc on every valid well, measurements only except A-orc |
| §7.1–7.5 metrics | `pumpguard.phasec.scoring` (per-well metrics, intervals, Brier, D-calibration, decisions) |
| §8.2 bootstrap | `pumpguard.phasec.analysis`: 20,000 resamples, `default_rng(20261218)`, one matrix per cell in cell-table order; descriptive 95 % statistics use the first 2,000 rows; D-calibration `default_rng(20261220)` |
| §8.2 Monte Carlo error | MC-SE at every percentile end; a bound within 2 MC-SE of its margin makes the decision fragile, hence inconclusive |
| §7.5 sensitivity | event and no-event imputation for every primary hypothesis; a decision that differs is inconclusive |
| §9.1 primary | H1.1-PHDE (P2, band ±0.5 pp), H1.3-PHDE and H1.3-Kalman (N2, one-sided 99.5 % Clopper–Pearson upper bound against 0.05), H4.1-PHDE (P2 − R0, margin 0.5 pp, cells resampled independently) |
| §9.2 secondary | H1.2, H2.1, H2.2, H5.1, H5.2 (descriptive) and the arm contrasts with joint denominators and Newcombe intervals |
| §11 isolation | repeated on the final pipeline (section 3) |
| §12 archive | manifest; per well truth parameters, rejection attempts, event day and causes, N flags, F3 verdict; per day truth (w, w_ref, d_tot, δ_op, b, Q, intake pressure), every arm's daily estimates, measurement SHA-256 and the d_tot identity flag; per assessment and arm p̂, cause-specific p̂, q05–q95, interval type, the §7.4 growth fields, stage and availability, and the 300-particle histogram; independent recomputation; SHA-256 of every file |
| §12 recomputation | `scripts/phasec/pc_g3_recompute.py`: no `pumpguard` import; recomputes per-cell counts, Brier(p̂₃₆₅) for every cell, arm and engine, every archived p̂₃₆₅, q10, q90 and interval type, and the four primary decisions with the same seeded bootstrap; exit 0 only if every value agrees to 1e-9 |

Runner: `scripts/phasec/pc_g3_run.py`. `--dev-dry-run --per-cell N` uses development seed IDs
only. `--registered --approval D-NN` refuses to start without an approval ID, a clean working
tree, an empty output directory and the key file.

One change outside the new modules: `harness.run_engines` gains `bearing_status=False`. When it is
true the harness also returns each day's advisor bearing status (needed for the stage strata);
with the default every output is unchanged (the PC-G1 instrumentation byte-identity test still
passes). No engine, advisor, exporter, default scenario or timeline is changed.

One existing PC-G1 control is widened: `test_only_the_oracle_and_controls_import_the_generator`
now also allows `evaluation.py`, the PC-G3 driver, which must generate the wells. It hands only
measurements to the harness; `scoring.py` and `analysis.py` work on archived records and do not
import the generator, and the harness, engines and exporters still cannot.

## 2. Implementation choices for owner acceptance

The registration leaves these open. Each was fixed before any evaluation data exist.

1. **Upper interval end:** q90 = the ⌈0.9 n⌉-th smallest particle day (270th of 300), the
   symmetric counterpart of the registered q10 rule; q05–q95 by the same rule.
2. **Stages** (§7.5 strata): pre-onset = origin before the true onset day; post-onset before
   detection = before the first day the advisor's bearing status (driven by PHDE) is "detected"
   in that arm; post-detection = from that day on. The same PHDE-based stages are used for both
   engines' assessments, so the strata are comparable. Wells without a mechanical onset are
   pre-onset throughout.
3. **H1.2 "flag before wear bias":** the first day |ŵ − w_ref| ≥ 0.01 (1 pp) is the wear-bias
   day; a sensor flag counts as "before" when it is raised earlier.
4. **Monte Carlo SE of a percentile:** the distribution-free order-statistic interval
   B·p ± 1.96·√(B·p·(1 − p)), half-width divided by 1.96. With very few distinct resample means
   (tiny development cells) it can be 0; at N ≥ 50 wells it is positive.
5. **Continuous primaries and failures:** if a primary cell has generation failures or N above
   1 % of its registered wells, that hypothesis is reported as inconclusive with the decision it
   would otherwise have had (H1.3 handles missing wells by §7.5 instead).
6. **Ŝ storage:** Ŝ(t), t = 0…365, is not stored as 366 numbers per assessment; the exact
   particle histogram ([day, mode, count]) is archived instead, from which Ŝ is the exact
   right-continuous step function (`scoring.survival`). This saves about 1 GB and loses nothing.
7. **Cause mapping:** advisor mode 1 (bearing) = F1, mode 0 (underload trip) = F2. F3 and F4
   have no advisor mode, so their cause-specific forecast is not defined and is not reported.
8. **H2.2 exceedance:** reported by stage and over all stages ("all").
9. **Detection delay:** first PHDE "detected" day minus the true onset day, over wells detected
   on or after onset.

## 3. Readiness evidence (development seeds only)

| Check | Result |
|---|---|
| Dry run, 17 cells × 10 wells (N2 10), 5 arms, 20,000 resamples, commit `2107997`, 4 workers | PASS: 0 generation failures, 0 N; 179 s (generation 17 s, engines 116 s, analysis 20 s) |
| Independent recomputation on that archive | PASS: 255 checks, 0 failures |
| Cell order: manifest vs the registered table typed independently in the recompute | PASS |
| Truth randomisation on the final pipeline (A-def, A-match, A-0.5, A-2) | PASS: archived engine blocks byte-identical |
| Positive control: A-orc changes when truth changes | PASS (detected) |
| Engines and harness never import the evaluation side | PASS |
| Unconfirmed F3 becomes N before scoring and is excluded | PASS (unit test with an injected F3 verdict) |
| Archive key hygiene (throwaway key on development seed 7) | PASS: no key bytes, hex or entropy integer in any output |
| Registered mode without approval or key | PASS: refuses |
| Brier decomposition sums exactly; D-calibration mass sums to n; interval order statistics | PASS |
| Archive fields of §12 consistent with the scoring code | PASS |
| Full test suite (1,054 tests), ruff lint and format, mypy | PASS (local Linux; 3-OS CI on the PR and on `main`) |

**Limitation.** F3 and F4 did not occur on development wells (PC-G1), so the F3 → N path is tested
only with injected verdicts, not on a naturally generated F3 well.

**Not a result.** The dry run's decisions are meaningless at 10 wells per cell and on
development seeds; they are not reported.

## 4. Compute and archive size

Measured in the dry run: 3.2 CPU-s per well for five arms. For 1,300 wells: about 1.2 CPU hours,
about 20–25 minutes on 4 workers, within the registered 2–4 CPU hours (§6.3). The archive is about
240 kB per well compressed, about **310 MB** in total; `analysis.json` about 5 MB.

The full archive is too large for the repository. Proposal: commit `manifest.json`,
`analysis.json`, the recomputation summary and a README to `docs/results/phase-c/pc-g3/`; keep the
per-cell well files outside the repository with their SHA-256 in the committed manifest (owner to
choose the location: private project files, or a GitHub release asset).

## 5. Execution procedure (after approval only)

1. Owner approves PC-G3 execution (new register entry, separate from D-43/D-45) and merges this
   package; 3-OS CI on `main` must pass on the merge commit, which is the frozen PC-G3 code commit.
2. Fresh clone pinned to that commit; `pip install -e .[dev]`; record version, Python, NumPy,
   SciPy and module path; empty output directory.
3. Owner releases KEY-G3 as a file outside the repository; its path goes only in
   `PUMPGUARD_EVAL_KEY_FILE`.
4. Run once:

       PUMPGUARD_EVAL_KEY_FILE=/path/outside/repo/key_g3.bin \
         python scripts/phasec/pc_g3_run.py --registered --approval D-NN --out OUT --workers 4
       python -I scripts/phasec/pc_g3_recompute.py OUT --out OUT/recompute.json

5. The key file is deleted from the run machine after the run. Results go to a PR for owner
   review; any deviation is recorded in the register before merge (§13). Never rerun.
6. The §9.3 M0 control (R0 under A-def and A-match against the historical `twin validate` and A4
   values) is written up from the archive, descriptively.

If the run fails, the evidence is kept and the owner decides; nothing is rerun silently.

## 6. Owner review of 2026-12-12 22:31Z: decisions

Choices 1–9 accepted, with these clarifications (all implemented):

- **Choice 2:** every stage table says *"PHDE detection day (advisor bearing status), shared by
  both engines"* (`stage_basis`). Wells of cells without a mechanical family (N0, N2) form a
  separate stratum, `no_mechanical_onset`, instead of `pre_onset`.
- **Choice 4:** the Monte Carlo SE is not claimed to be positive at any well count; a zero SE is
  reported as computed.
- **Choice 5:** conservative inconclusive handling, under the registered denominators and rules
  (§7.3 below).
- **Choice 6:** lossless particle histogram instead of 366 survival values (accepted as is).
- **Choice 7:** F3 and F4 stay in every all-cause outcome. Their cause-specific forecast is
  reported as *unavailable (no advisor failure mode)*, never as zero; their observed 365-day
  cause frequency is still reported.
- **Choice 9:** the detection-delay table also reports valid wells, wells without a mechanical
  onset, onset after monitoring, onset in monitoring, detected after onset, premature
  detections and undetected wells; the delay itself is conditional on detection on or after
  onset.

The widened import control is approved for `evaluation.py` only, as the truth-side driver. No
relaxation for engines, advisor, harness or exporters.

## 7. Corrections

### 7.1 F3 verification without the key (blocking item)

`verify_truthgen.py` regenerates whole wells from the public development entropy, so it cannot
reproduce wells generated from KEY-G3. It is unchanged and remains the PC-G1 verifier. PC-G3
uses a new key-free path:

- **First pass** (`run_batch`): every well is generated once. Its realisation fingerprint
  (SHA-256 over the summary, every truth series and every measurement) is recorded, and for a
  provisional F3 its **event state**: physical parameters, event day, degradation state on that
  day (w for D-H1/D-H3, κ for D-H2), T_mon. Both are written to `first_pass.json` before any
  engine runs. The event state holds no entropy.
- **Verifier** `scripts/phasec/verify_f3_event.py` (`python -I`, no `pumpguard` import, never
  receives a key): rebuilds the well on the event day from the registered text (the model and
  the 50-digit checks of `verify_truthgen.py`, loaded from its file) and gives every well one
  explicit verdict: `confirmed` (50-digit absence of an operating point and its own float
  solver agrees), `not_confirmed`, `float_disagreement` or `invalid_input` (missing, malformed,
  non-finite or inconsistent fields; for D-H2, κ must equal r_l × day). Each verdict echoes the
  SHA-256 of the state it judged. Physical thresholds and tolerances are unchanged.
- **Binding** (`verify_f3`): a well is confirmed only by exactly one verdict for that well,
  equal to `confirmed`, whose echoed hash equals the hash of the state sent. A missing,
  duplicated, malformed, unbound or non-confirming verdict, a verifier exit status other than 0
  or no verifier output makes the well outcome N. Absence from any list is never confirmation.
  Inputs, raw verifier output and per-well decisions are archived in `f3_verification.json`.
- **Second pass:** each well is regenerated and its fingerprint must equal the first pass
  before any engine runs (`RegenerationMismatch` stops the run otherwise); then the verdict is
  applied (unconfirmed F3 = N) and the arms run.
- **Tests** (`tests/test_phasec_pc_g3_f3.py`): the real verifier subprocess on constructed F3
  cases (throwaway entropy, development seed IDs, a test-only configuration that switches off
  the F1/F2/F4 thresholds so wear runs to a missing operating point); wrong, inconsistent and
  malformed states; D-H2 states; nominal disagreement; every binding failure mode; the full
  batch with the real verifier (F3 confirmed, arms run, fingerprints match); and a failed
  verifier making the F3 well outcome N.

**Limitation.** The event-state path verifies the classification of the archived event state.
Re-simulating the whole evaluation well from its random draws would need the key and is not done.

### 7.2 Registered-run safeguards (`scripts/phasec/pc_g3_run.py`)

All checks run before the key is read; tests in `tests/test_phasec_pc_g3_runner.py` (temporary
git repository, no key):

- **Approval record** `docs/research/v06-phase-c-pc-g3-execution-approval.json`, tracked at HEAD,
  with `decision` (= `--approval`), `gate` "PC-G3", `approved_by` "owner", `approved_at`,
  `frozen_code_commit` (full SHA), `output`, `ledger`, `workers` and `settings` (= the
  registered settings below). The decision register at HEAD must have exactly one row for the
  decision, marked Decided and naming the frozen commit.
- **Frozen commit:** HEAD is the frozen code commit, or a descendant that changes only the
  approval record, the decision register and this readiness record.
- **Settings:** the registered 1,300-well plan, five arms, T_mon 548, T_truth 2000, 20,000
  resamples, seeds 20261218 and 20261220, the default generation configuration (the runner has
  no option to change it).
- **Git and checkout:** every git command must succeed; `git status --untracked-files=all` must
  be empty.
- **Locations:** the key file, the output directory and the run ledger lie outside the
  repository; the output directory is empty.
- **Single run:** before the key is read, `PC-G3.initiated.json` is created in the ledger with
  `O_EXCL`; if it exists the run is refused, whatever the output directory.
- **Interruption:** finished cells are written as they complete; `run_status.json` records
  `running`, `interrupted` (with the error) or `complete`. Nothing is deleted.
- **Environment:** `environment.json` holds platform, Python, interpreter path, package path
  and version, NumPy, SciPy, CPU count and every installed distribution with its version.

### 7.3 Statistics and missing outcomes (`analysis.py`)

- **N denominator:** successfully generated wells (generated minus generation failures).
  Generation failures use the registered well count.
- **Generation-failure limit** (over 1 %): inconclusive for every primary using the cell,
  including H1.3.
- **H1.3:** the complete-case decision on valid wells, the event imputation and the no-event
  imputation of the N wells (§7.5) are all reported. The decision stands only if all three
  agree; otherwise it is inconclusive. This also implements the §3.5 rule "N over 1 % is
  inconclusive unless the sensitivity analysis leaves the decision unchanged". No valid wells:
  inconclusive.
- **Continuous primaries (H1.1, H4.1):** complete case. N wells are excluded and counted, never
  imputed; valid wells without a defined value are counted. Because no imputation is registered
  for a continuous metric, N over 1 % makes the hypothesis inconclusive. Counts reported:
  registered, generated, generation failures, successfully generated, N, valid, scored, valid
  but undefined (H1.1 also eligible, ineligible, ineligible with values).
- The four primaries and their levels are unchanged; H5.2 stays descriptive.
- **Field availability** (`field_availability` in `analysis.json`): for each engine, how many
  available assessments carry growth, growth SE, growth source, clipping, onset window and
  stage; a field never present is **NOT VERIFIED**. On the development dry run: PHDE carries
  every field except the growth source, which is present on 2,628 of 23,495 assessments
  (partial; reported as such); **Kalman growth source is NOT VERIFIED** (never exposed).
  True onset day, true growth and true b are archived per well.

### 7.4 Independent recomputation (`scripts/phasec/pc_g3_recompute.py`)

Scope, exactly: (1) SHA-256 of every manifest-listed file and no unlisted file; (2) cell order,
registered seed IDs (typed independently) or development seed IDs, one record per seed ID,
cell labels, arms per well; (3) per-cell counts and both 1 % rules; (4) every archived
forecast's p̂ and cause-specific p̂ at 90, 180, 365 d, q05–q95 and interval type; (5) Brier at
90, 180, 365 d for every cell, arm and engine; (6) the four primary decisions end to end:
per-well quantities, seeded bootstrap, percentile bounds, Monte Carlo SE, fragility,
estimability, Clopper–Pearson bounds, the H1.3 sensitivity, failure-rate rules, counts and the
final decision with its reason. Descriptive and secondary statistics are not recomputed.
Known-answer fixtures (`tests/test_phasec_pc_g3_recompute.py`): numerical failures, cells with
no valid well, a generation failure reaching H1.3, fragile, non-estimable and decisive
bootstrap distributions, and corrupted archives (file hash, unlisted file, duplicated seed,
edited decision, edited count, edited forecast quantile, wrong cell order), each of which fails.

## 8. Evidence after the corrections (development seeds only)

| Check | Result |
|---|---|
| Dry run, 17 cells × 10 wells, 5 arms, 20,000 resamples, commit `40a5f3f`, 4 workers | PASS: 0 generation failures, 0 N, 0 F3; 195 s |
| Independent recomputation, scope §7.4 | PASS: 771 checks, 0 failures |
| Key-free F3 path, real subprocess and batch, constructed F3 (throwaway entropy) | PASS |
| Registered-run preflight: 11 refusal cases, a valid approval passes, single-run ledger refuses a second initiation | PASS |
| Recompute known-answer fixtures (14 tests) | PASS |
| Full test suite (1,090 tests), ruff lint and format, mypy | PASS (local Linux; 3-OS CI on the PR and on `main`) |

The first dry-run evidence (`docs/results/phase-c/pc-g3-readiness/`, commit `2107997`) is kept
unchanged. The new evidence is in `docs/results/phase-c/pc-g3-readiness-corrections/`.

## 9. Archive plan (owner decision)

- The complete raw archive (`wells_<cell>.jsonl.gz`, `first_pass.json`,
  `f3_verification.json`, `analysis.json`, `environment.json`, `run_status.json`,
  `manifest.json`), the recomputation output and the verification records go to an
  **owner-controlled private evidence archive outside the repository** (about 310 MB).
- A verified copy is transferred to the owner (SHA-256 of every file checked after transfer),
  and a separate private backup is kept. Storage space and a test retrieval are confirmed
  before execution.
- The repository gets `docs/results/phase-c/pc-g3/`: a scientific README, `manifest.json`,
  `analysis.json` (split losslessly with a documented manifest if it exceeds the repository's
  file-size rules) and the recomputation summary.
- No raw evaluation file is published as a GitHub release asset without separate approval.
- The key and its derived entropy are never archived.

## 10. Execution procedure (supersedes §5; after separate approval only)

1. Owner accepts readiness; this PR is merged; Linux, Windows and arm64 macOS CI pass on `main`.
2. I submit, for a separate execution approval: the exact frozen commit, the command, the
   environment, the archive destination and the ledger location. KEY-G3 is not requested before
   that approval.
3. After approval: the approval record and the Decided register row are committed (only those
   files change); fresh clone at that commit; `pip install -e .[dev]`; empty output directory
   and ledger outside the repository; the owner releases KEY-G3 as a file outside the
   repository.
4. Run once:

       PUMPGUARD_EVAL_KEY_FILE=/path/outside/repo/key_g3.bin \
         python scripts/phasec/pc_g3_run.py --registered --approval D-NN \
           --out /outside/repo/pc-g3 --ledger /outside/repo/ledger --workers 4
       python -I scripts/phasec/pc_g3_recompute.py /outside/repo/pc-g3 --out /outside/repo/pc-g3/recompute.json

5. The key file is deleted from the run machine. The archive is copied and verified as in §9.
   Results go to a PR for owner review; any deviation is recorded in the register before merge
   (§13 of the registration). Never rerun. A failed or interrupted run keeps every artefact and
   the owner decides.

## 11. Owner acceptance and follow-up before the execution freeze

The owner accepted readiness on 2026-12-14 at 17:32Z after reviewing PR #52 at `0ce3a30`
(PR CI run 49037102611): all nine choices with their clarifications, the widened import control
for `evaluation.py` only, the key-free F3 path, fingerprinting, the run safeguards and ledger, the
corrected failure-rate rules, the recomputation (771/771 checks) and 1,090 passing tests, the
private archive plan and the disclosed growth-source limitations. PR #52 merged as `317302b`.
**This is readiness acceptance only; PC-G3 execution is not authorised.** The single-run ledger is
an operational safeguard, not a guarantee against execution on another machine; its location
stays fixed under owner control.

Carried-forward edge case, fixed in a follow-up PR (no registered threshold, distribution or
physical equation changed):

- **Non-degrading cells.** The generator can classify loss of an operating point as F3 in N0 and
  N2 (uniform model, w = 0). `verify_f3_event.py` rejected those cells as having no hydraulic
  family. It now verifies them with the uniform model at w = 0 and refuses any other w as
  `invalid_input`. Constructed known-answer test: a weakened pump (a_h = −0.5) on a reservoir at
  its 50-bar floor is `confirmed`, the nominal plant is `not_confirmed`, w = 0.1 is
  `invalid_input`; the package's own solver agrees on both plants.
- **Key isolation.** The verifier subprocess now runs with an environment that omits
  `PUMPGUARD_EVAL_KEY_FILE` (tested).

## 12. Readiness closed (D-46 Decided) under the Linux and Windows platform policy (D-47)

- PR #53 merged as `289182f` (owner card 2026-12-14 18:54Z). Main CI run 49366049455 on
  `289182f`: Linux (Python 3.10–3.13) and Windows passed with 1,092 tests each; lint and
  type-check, wheel, no-ML and the viewer replay passed. arm64 macOS: **NOT VERIFIED**. Six
  hosted arm64 jobs were not acquired, and on 2026-12-15 at 17:01Z the owner suspended macOS
  verification and made Linux and Windows the only mandatory platforms (D-47). Step 1 of §10
  therefore reads "Linux and Windows CI pass on `main`"; it is met.
- D-46 records **readiness acceptance only**. PC-G3 execution needs a separate owner approval
  (a new Decided register entry and the approval record) and the release of KEY-G3. PC-G4 is not
  authorised; KEY-G4 stays sealed.
- **Frozen code commit for execution: `289182f`.** Later commits on `main`, including the D-46/D-47
  policy commit itself (which changes `ci.yml`), change files outside the approval paths, so the
  registered runner refuses a checkout of `main`. The execution checkout is therefore
  `289182f` plus one commit that changes only the approval record, the decision register and
  this file. That is what the runner's frozen-commit check allows. The same register rows are
  also merged to `main`.

## 13. Execution approval (D-48)

The owner approved the single registered PC-G3 run on 2026-12-15 at 17:47:37Z (decision card,
"Approve, run here (key upload)"), separately from the D-46 readiness acceptance. The approval
record is `docs/research/v06-phase-c-pc-g3-execution-approval.json`. This commit sits directly on
the frozen code commit `289182f` and changes only the approval record, the decision register and
this file, as the runner's frozen-commit check requires. macOS is NOT VERIFIED (D-47); Linux and
Windows CI passed on `289182f` (run 49366049455). KEY-G3 is released by the owner only after this
approval and is deleted after the run. Never rerun.

Path correction (same location, before any key was handled): the runner compares the resolved
ledger path with the approval record. In this container `/mnt/project-files` is a symbolic link
to `/mnt/attach/project-files`, so the record now names the resolved path
`/mnt/attach/project-files/v06-phase-c/pc-g3-ledger`. This is the same owner-controlled
directory that was approved; the output path and every other field are unchanged.

Clarification (owner review 2026-12-15 20:09Z): the execution checkout contained **two**
approval-only commits on `289182f`: `3bf37af` (approval record, D-48 row, this section) and
`cb0e8b3` (the ledger path correction above, D-50). The run's HEAD was `cb0e8b3`. "One commit"
in §10 and §12 describes the rule (approval-only changes), not the count.

