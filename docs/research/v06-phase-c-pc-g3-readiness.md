# v0.6 Phase C: PC-G3 execution-readiness package

> **Status: for owner review (D-46 Proposed).** Nothing in this package evaluates anything.
> PC-G3 is **not authorised**. No evaluation seed ID (30000–39999) has been generated, and
> KEY-G3 and KEY-G4 have not been requested or read. Every number below comes from development
> seed IDs 0–999 with the public development entropy and only shows that the pipeline runs; it
> is **not** a Phase C result. All Phase C evidence is synthetic (E1/E2) and says nothing about
> real ESP diagnostic accuracy, field reliability or safe industrial operation.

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
