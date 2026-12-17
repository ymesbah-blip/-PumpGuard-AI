# v0.6 Phase C: PC-G4 execution-readiness package (CAND-2, CAND-5)

> **Status: readiness accepted (D-53 Decided, 2026-12-16 13:45Z, readiness only; §10) after the
> owner's independent review and the §9 corrections. PC-G4 execution is not authorised.** KEY-G4 is sealed: it has not been requested, read or used, and no PC-G4
> evaluation seed ID (35000–35699) has been generated. Every number below comes from
> development seed IDs (0–999) and only shows that the pipeline runs and how its rules behave;
> it is **not** a PC-G4 result. All Phase C evidence is synthetic (E1/E2) and says nothing about
> real ESP diagnostic accuracy, field reliability or safe industrial operation.

The registration ([`v06-phase-c-registration.md`](v06-phase-c-registration.md), sha256
`9a091c12…5616`) is unchanged. PC-G3 is closed (D-49). Candidate development and selection are
in [`v06-phase-c-pc-g4-development.md`](v06-phase-c-pc-g4-development.md) (PR 56, correction
C-1). The frozen settings are in the addendum
[`v06-phase-c-pc-g4-addendum.md`](v06-phase-c-pc-g4-addendum.md); its machine-readable block is
checked against the code by a test.

Nothing in this package changes the candidate configurations, the margins (1.0 pp and +0.03),
the guards, the frozen baseline (`289182f`) or any default.

## 1. What is implemented

| Registration | Implementation |
|---|---|
| §6.2 cells, seeds, arms | `pumpguard.phasec.pcg4.pc_g4_seed_plan()`: R0, P2, W2, F2, N2, H3, B2, 100 wells each, seed IDs 35000–35699 in cell-table order; arms A-def, A-match, A-def+CAND-2, A-def+CAND-5, A-orc on identical measurements (A-orc alone sees truth inputs) |
| §3.5 F3 verification | As in PC-G3: every F3 well goes to the key-free event-state verifier before any arm runs; an unconfirmed F3 is outcome N |
| §8.2 bootstrap | one well-level matrix per cell, 20,000 resamples, `default_rng(20261219)`, drawn in cell-table order; MC-SE at each bound; fragile within 2 MC-SE; not estimable above 1 % undefined resamples |
| §8.2 paired binary | Newcombe (1998) method 10 for false-alert and false-flag wells (the PC-G3 implementation, tested against Newcombe's worked examples) |
| §10.4 decision | `pcg4.decide_pc_g4`: improvement at one-sided 1 − 0.05/k_c = 0.975 (k_c = 2); twelve R0 guards at one-sided 95 % as an intersection-union test; accepted / rejected / inconclusive |
| §10.5 guards | all registered guards, margins unchanged (addendum §3 table) |
| §10.6 missing predictions | joint availability for contrasts; the full decision is recomputed under the sensitivity rule; a changed decision is inconclusive |
| Failure rules | > 1 % generation failures or > 1 % numerical failures in R0 or the target cell → inconclusive |
| §12 archive | `scripts/phasec/pc_g4_run.py`: manifest, per-cell well files (per assessment and arm), `decisions.json`, descriptive `analysis.json`, SHA-256 of every file |
| §12 recompute | `scripts/phasec/pc_g4_recompute.py`: imports nothing from `pumpguard`; checks the registered structure (origins, particle counts, T_mon, T_truth, §9); rebuilds per-well rows from the particle histograms (q10/q90 order statistics, A4 score rule, p̂₃₆₅, interval score), redraws the bootstrap, recomputes every bound, Newcombe interval, status and decision, primary and sensitivity |
| §11 controls | see §3 |

**Registered-run safeguards** (carried over from PC-G3, retargeted to PC-G4):
- `--registered` refuses to start without `docs/research/v06-phase-c-pc-g4-execution-approval.json`
  for gate PC-G4, a Decided register row naming it, and HEAD = the frozen code commit plus
  commits that change only the approval record, the register and this readiness record;
- the registered settings (arms, addendum, boot seed, resamples, t_mon 548, t_truth 2000) must
  match the record exactly; a PC-G3 record is refused (tested);
- clean checkout; output and ledger outside the repository; the ledger file
  `PC-G4.initiated.json` is created exclusively (O_EXCL), so a second start is refused;
- KEY-G4 is read only from `PUMPGUARD_EVAL_KEY_FILE` and its SHA-256 is checked against the
  registered hash before anything is generated; only "KEY-G4 hash check: PASS" is logged.

## 2. Implementation choices for owner acceptance

1. **Joint availability and denominators** are those defined in correction C-1 (addendum §3):
   coverage contrasts pool each arm's own scored finite (or open) intervals over the jointly
   available assessments; open/finite transitions are counted and reported.
2. **Availability guard** uses all eligible assessments of each arm (not the joint set), since
   joint availability would hide a loss of availability.
3. **Lower-quantile guard:** exceedance of q10, over assessments with observed follow-up,
   reference 0.10 (owner confirmation 2026-12-15).
4. **Over-coverage guard** is absolute: the candidate's own R0 finite coverage, upper one-sided
   95 % bound ≤ 0.90 (owner confirmation 2026-12-15).
5. **Width guard** is "not applicable", and passes, when the base's R0 finite coverage point
   estimate on the joint set is below 0.75 (registration wording "unless the baseline's finite
   coverage is below 0.75").
6. **Interval score** is the 80 % interval score (2/α = 10) on finite intervals with observed
   outcomes, as a ratio of means minus 1.
7. **Newcombe guards:** one-sided 95 % bounds are the ends of the two-sided 90 % interval. They
   are analytic, so the MC-SE "fragile" rule does not apply to them.
8. **Rejection** uses the opposite one-sided bound at the same level as the decision (0.975 for
   improvement, 0.95 for guards), as §10.4 states.
9. **Undetermined guard** (neither pass nor fail, fragile, or not estimable) makes the decision
   inconclusive unless another rule rejects it.
10. **Sensitivity rule (10.6):** a candidate-missing / base-available assessment is a candidate
    miss in both its finite and open coverage denominators; the base keeps its own forecast. For
    wear MAE, every candidate-missing / base-available **day** takes the base's error, for
    partly and wholly missing candidate wells alike (§9, correction 2).
11. **Failure-rule scope:** generation failures are counted against registered wells and
    numerical failures against generated wells, per cell; only R0 and the candidate's target
    cell can make its decision inconclusive. Other cells are reported.
12. **CAND-2 uncertainty:** CAND-2 keeps the engine's original wear SD; the uncertainty of the
    commissioning offset is not propagated (development report, correction C-1 note). The same
    original SD is the one the wear alert rule uses (an alert needs level − 2 SD above the
    threshold on consecutive credible days), so the unpropagated offset uncertainty can make
    CAND-2 alerts more frequent and **can affect the R0 false-alert guard**; the final dry run's
    one candidate-only R0 false alert (§4) is consistent with this. Wear intervals are not part
    of the CAND-2 decision.
13. **Development dry runs** use the same development seed ID block in every cell, as the PC-G3
    dry runs did; each cell draws from its own substream, so wells differ between cells.

## 3. Isolation, causality and integrity tests

| Test | File | What it shows |
|---|---|---|
| Truth audit of the candidate module | `tests/test_phasec_candidates.py` | `candidates.py` imports nothing from the truth generator (import-graph control) |
| Candidate truth randomisation | same | CAND-2 and CAND-5 outputs are byte-identical when the hidden truth is replaced by donor wells' truth and measurements are held fixed (P2 and B2 wells) |
| Causal prefixes | same | for no candidate, CAND-2 and CAND-5, outputs on days ≤ t from the prefix of measurements up to t equal those from the full series (t = 20, 29, 30, 56, 200, 330, across the CAND-2 commissioning window) |
| Late-measurement perturbation | same | changing discharge pressure and vibration after a cut day leaves every earlier candidate output unchanged |
| Frozen baseline | same | `candidate=None` reproduces the stored `289182f` outputs (relative 1e-9) |
| Addendum = code | `tests/test_phasec_pc_g4.py` | the addendum JSON block equals `ADDENDUM`, `GUARDS` and the seed plan; recompute constants match |
| Decision known answers | same | `_judge`, `_combine` and Newcombe guard cases, in the package and the recompute |
| Recompute agreement | same | package and recompute agree on a small dev archive, run with `python -I` |
| Missing-prediction sensitivity | same | dropping every third CAND-5 forecast: sensitivity decision and recompute agree |
| Failure rule | same | one numerical failure in R0 → inconclusive; recompute agrees |
| Corruption | same | a changed decision, guard bound, well file or addendum makes the recompute FAIL |
| Runner safeguards | `tests/test_phasec_pc_g4_runner.py` | approval record, frozen commit, registered settings, clean tree, ledger, key hygiene |

Full suite at commit `cb1ddb1`: 1,154 passed, 10 skipped (Python 3.13, Linux); after the §9
corrections 1,174 passed, 10 skipped; ruff and mypy
clean. Linux and Windows CI run on the PR (D-47; macOS NOT VERIFIED).

## 4. Development dry runs (development seeds only)

Two full-size dry runs, 100 wells per cell (700 wells), five arms, 20,000 resamples:

| Run | Code | Seed IDs | Generation / numerical failures | F3 | Recompute | CAND-2 | CAND-5 |
|---|---|---|---|---|---|---|---|
| Trial | `d67d53c` + uncommitted readiness code | 700–799 per cell | 0 / 0 | 0 | PASS, 316 checks | inconclusive | inconclusive |
| Final | `cb1ddb1` (clean clone, clean tree) | 800–899 per cell | 0 / 0 | 0 | PASS, 316 checks | inconclusive | inconclusive |

Summaries of the final run (manifest, decisions, descriptive analysis, recompute, environment)
are in [`../results/phase-c/pc-g4-readiness/`](../results/phase-c/pc-g4-readiness/); the trial
run's decisions and recompute are there too.

What decided each outcome (primary and §10.6 sensitivity identical in both runs; no
candidate-missing / base-available assessment, no open/finite transition):

| Run | Candidate | Improvement, point [decisive one-sided 97.5 % bound] | Guards not passing (all others pass) |
|---|---|---|---|
| Selection block 500–599 (PR 56, for comparison) | CAND-2 | −3.16 pp [upper −2.64 pp] | none → accepted |
| | CAND-5 | +0.103 [lower +0.076] | none → accepted |
| Trial 700–799 | CAND-2 | −3.10 pp [upper −2.58 pp] | false-alert wells: table (1, 1, 0, 98), upper +0.047 > 0.03 → undetermined |
| | CAND-5 | +0.090 [lower +0.067] | false-alert wells: table (1, 0, 0, 99), upper +0.0305 > 0.03 → undetermined |
| Final 800–899 | CAND-2 | −2.75 pp [upper −2.28 pp] | false-alert wells: table (0, 1, 0, 99), upper +0.044 → undetermined (one R0 well alerts under CAND-2 only) |
| | CAND-5 | +0.066 [lower +0.043] | interval score: +2.7 %, upper +6.5 % > 5 % → undetermined (CAND-5 changes 8 of 100 R0 wells, those with bearing damage) |

Table order is (both alert, candidate only, base only, neither). In every run each improvement
bound was beyond its margin and no guard failed; the selection-block numbers were recomputed
with this decision code at 2,000 resamples. **On development seeds, the registered rules
accepted both candidates on one block of three and left both inconclusive on the other two.**
An inconclusive PC-G4 outcome is therefore a realistic result of the registered design, and it
leaves the defaults unchanged (§10.8).

## 5. Known operating characteristics (no rule changed)

### 5.1 False-alert guard at 100 R0 wells (main risk)

The registered Newcombe method-10 interval is computed even with no discordant pairs (§8.2).
At n = 100 its one-sided 95 % upper bound is **not monotone** in the number of wells that alert
in both arms (e) when no well alerts in one arm only:

| e (both alert), no discordant wells | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Upper bound of the difference | 0.0263 | 0.0305 | 0.0300 | 0.0296 | 0.0292 |
| Guard (≤ 0.03) | pass | undetermined | undetermined | pass | pass |

Any well that alerts under the candidate only, without a matching base-only well, also leaves
the guard undetermined. So a candidate that changes nothing on R0 is still **inconclusive** if
one or two R0 wells raise a wear alert under A-def. This is what happened in the trial run: one
R0 well alerted in both arms for CAND-5 (table 1, 0, 0, 99) and for CAND-2 (1, 1, 0, 98), so
both candidates were inconclusive although every improvement bound was beyond its margin.

Observed A-def false-alert wells on R0 development blocks: 0/100 (selection block 500–599),
1/100 (trial 700–799), 0/100 (final 800–899). If the base rate is p and the candidate does
not change alerts, the probability that the guard cannot pass because of 1–2 concordant alerts
is 22 % at p = 0.0025, 38 % at p = 0.005 and 55 % at p = 0.01. Both candidates share the same
R0 base, so this risk is common to them.

The registration forbids loosening a guard (§10.7) and fixes the Newcombe construction,
including the no-discordance case (§8.2). The package therefore keeps the rule as registered and
reports the risk before KEY-G4 is released. Changing it would need an owner decision recorded as
a registration amendment before execution; this package does not propose one.

### 5.2 Over-coverage guard

The candidate's own R0 finite coverage was 0.836 (upper bound 0.865) on the selection block,
0.832 (0.866) in the trial and, in the final run, 0.856 (0.887) for CAND-2 and 0.851 (0.882) for CAND-5, against the absolute limit of
0.90. A chance exceedance on new wells is possible but was not seen on development seeds.

## 6. Compute and archive size

Final dry run on 4 workers: generation 47 s, engines 568 s for 700 wells × 5 arms, analysis
and decisions 83 s; total 699 s (about 12 minutes; the recompute takes about 25 s). The
archive is about 144 MB; the registered run has the same size. Both dry-run archives are kept
in the private project store (`v06-phase-c/pc-g4-readiness/`, tar SHA-256 `3c56dc8d…4a15`
final, `276c31d3…b7a9` trial); `analysis.json` (2 MB) is not committed.

## 7. Proposed execution package (for a separate approval, after this PR is accepted)

1. Owner accepts readiness (D-53) and this PR is merged; Linux and Windows CI pass on `main`.
   The merge commit is the frozen PC-G4 code commit.
2. I then submit, for a separate execution approval (new register entry): the frozen commit,
   the exact command, the environment (Python, NumPy, SciPy, package path), the output
   directory and the ledger location (owner-controlled project store, as for PC-G3), and the
   archive destination (private store; summaries only in
   `docs/results/phase-c/pc-g4/`). KEY-G4 is not requested before that approval.
3. After approval: an approval-only commit (approval record + Decided register row); fresh
   clone at that commit; editable install; empty output directory; the owner provides KEY-G4 as
   a file outside the repository, its SHA-256 is checked against the registered hash, and the
   path goes only in `PUMPGUARD_EVAL_KEY_FILE`.
4. Run once:

       PUMPGUARD_EVAL_KEY_FILE=/outside/repo/key_g4.bin \
         python scripts/phasec/pc_g4_run.py --registered --approval D-NN \
           --out /outside/repo/pc-g4 --ledger /owner/store/pc-g4-ledger --workers 4
       python -I scripts/phasec/pc_g4_recompute.py /outside/repo/pc-g4 \
           --out /outside/repo/pc-g4/recompute.json

5. Every copy of the key is deleted after the run. The archive is copied and verified. Results
   go to a PR for owner review; any deviation is recorded in the register before merge
   (registration §13). Never rerun. A failed or interrupted run keeps every artefact and the
   owner decides.

## 8. What is never done

- No change to candidate configurations, margins, guards, the frozen baseline or defaults.
- No PC-G4 evaluation well before the separate execution approval and KEY-G4 release.
- PC-G3, A4 and G6 are never rerun. Phase B manufacturer calibration stays blocked.
- Keys stay out of the repository, logs and public outputs.

## 9. Corrections after the independent readiness review (2026-12-16 13:08Z)

The owner reviewed PR 57 at `9db3e2b` (all nine CI jobs green). Accepted: the scientific design,
candidate configurations, margins, the twelve guards and the dry-run results. **No registration
amendment:** Newcombe method 10, the 100-well R0 cell and every margin stay; inconclusive
outcomes are acceptable. Narrow corrections, made without retuning and without new simulation:

1. **Empty well sets and zero denominators.** Every statistic now returns "undefined" instead of
   raising: availability arrays keep their shape when empty; the width and interval-score ratios
   no longer divide a zero float; a paired binary guard with no valid well is not estimable; an
   undefined base coverage no longer makes the width guard "not applicable". Undefined values
   follow the registered not-estimable → inconclusive rule. Same changes in the independent
   recompute.
2. **Wear MAE on jointly available daily estimates.** The CAND-2 contrast and the R0 wear guard
   are now per-well means over the days ≥ 30 on which both arms estimate wear, then an equal-
   weight mean over wells (`pcg4.wear_mae_pair`). Before, each arm's MAE was taken over its own
   days. The 10.6 imputation (the baseline's error for the candidate) now applies to every
   candidate-missing / base-available day, for partly and wholly missing wells. New counts:
   joint wear days and candidate-missing days (target and R0).
3. **Recompute checks.** Per valid well and arm: daily records on days 1..n with n ≤ T_mon = 548;
   PHDE origins 28, 42, … ≤ n, identical across arms; 300 particles in every available forecast;
   truth records covering the monitoring period; event day ≤ T_truth = 2000; manifest t_mon and
   t_truth. Also undefined-resample counts (improvement and guards) and guard MC-SEs, and the new
   wear counts. Checks per archive: 316 → 457.

**Clarification (choice 12):** the unpropagated CAND-2 offset uncertainty also concerns the SD of
the wear alert rule and can therefore affect the false-alert guard.

**Verification on the existing development archives** (both kept unchanged; the corrected code
was applied to hard-linked copies with only `decisions.json` and `manifest.json` replaced):

| Archive | Decision values vs the committed `decisions.json` | New counts (CAND-2 / CAND-5) | Corrected recompute |
|---|---|---|---|
| Final 800–899 | identical (every point, bound, MC-SE, status, decision) | joint wear days 37,806 / 37,458; missing days 0 | PASS, 457 checks |
| Trial 700–799 | identical | joint wear days 36,759 / 36,759; missing days 0 | PASS, 457 checks |

In the dev archives the candidate and the base estimate wear on exactly the same days, so the
joint-day rule changes no number there; it matters only when the candidate drops days, which the
new constructed tests cover. On the unmodified original archives the corrected recompute agrees on
every value it checked before and reports only the six new count fields as absent (451 of 457).

**New tests** (`tests/test_phasec_pc_g4.py`): every statistic on an empty well set (package and
recompute, primary and sensitivity); no valid wells in R0 or in the target cell → not estimable,
inconclusive, recompute PASS; no forecast in any arm on R0 → every assessment-based guard not
estimable; wear-MAE known answers (partly missing candidate days, joint-day mean −0.01 and
sensitivity −0.008; wholly missing candidate well; equal well weight vs pooling; a resample
holding only an undefined well); recompute failures for altered particle counts, origins,
monitoring days, t_mon, undefined counts and guard MC-SEs.

## 10. Readiness accepted (D-53 Decided)

The owner accepted readiness and approved merging PR 57 at `8bae0c2` (decision card,
2026-12-16 13:45:13Z). PR 57 was merged as `13693f0`, which is the proposed frozen PC-G4 code
commit. This record and the register row were then updated in a separate commit that changes
only these two files, both of which the registered runner treats as approval-only paths, so the
frozen code is unchanged. Execution still needs a separate owner approval (new register entry and
`v06-phase-c-pc-g4-execution-approval.json`); KEY-G4 has not been requested.

## 11. Execution (D-54) and outcome (D-55 Decided)

The owner approved one registered run (D-54, decision card 2026-12-16 21:36:55Z) and reviewed the
approval-only commit `bc9a6ca` (21:52Z). KEY-G4 was uploaded and matched its registered SHA-256.
The run executed once from `bc9a6ca` (frozen code `13693f0`), 21:54–22:07Z, exit 0. The
independent recompute passed with 458 checks. Both candidates are **inconclusive**; neither is
accepted or rejected, and the defaults are unchanged. Results:
[`../results/phase-c/pc-g4/README.md`](../results/phase-c/pc-g4/README.md). Never rerun.

Owner final outcome acceptance (2026-12-17 17:43Z): both candidates inconclusive, archive
verified on Windows, D-55 and D-56 Decided. **PC-G4 closed.**
