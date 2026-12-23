# v0.7 Phase D: closure report and synthesis

> **Status: D-64 Decided (2026-12-23, accepted by the owner).** Phase D is closed without a
> registered evaluation:
> - the PD-G0a v3.1 registration was accepted (D-58);
> - PD-G0b was **not passed** (D-60);
> - **no registered evaluation took place**: no KEY-D was created and no reserved evaluation
>   well was generated;
> - D1 stopped at the design stage (D-62), and D2 stopped through its single development run
>   (D-63, a procedural stop with an inconclusive scientific comparison).
>
> **Evidence class.** Every result here is synthetic: E1 (mathematical and numerical
> verification) or E2 (synthetic experiments on development fixtures, development wells and
> planning wells). None of it is evidence about real ESP diagnostic accuracy or field
> reliability. Phase B manufacturer calibration (E3) stays blocked.
>
> **Defaults unchanged.** All Phase D code is opt-in. G6, A4, PC-G3 and PC-G4 are never rerun.
> Linux and Windows are the mandatory CI platforms (macOS NOT VERIFIED, D-47).
>
> **Wells.** Development wells 500–999 (the D1 development selection set) were not used for
> any D1 selection pass, and the D1 model was never run on them (D-62). They are **not
> unexposed**: under PC-G4, IDs 500–599 (candidate selection) and 700–899 (readiness dry runs)
> were generated and inspected in R0, P2, W2, F2, N2, H3 and B2. No use of IDs 600–699 or
> 900–999, or of cell B3, was found, except that two unit tests (`tests/test_phasec_truthgen.py`,
> since PC-G1) draw the well parameters of all IDs 0–999 in R0 and P2 to check their distribution;
> they generate no readings, events or estimates. So 300 of the 500 IDs were inspected before, and
> none is strictly unused. These wells must not be
> described as independent, previously unseen validation data; results on them would be reported
> as development selection. The exposure audit is section A1 of
> [`v07-phase-d-d1-redesign.md`](v07-phase-d-d1-redesign.md). Planning wells 2000–2649 are used;
> planning wells 2650–2999 are unused.

Definition: Phase D definition v2.3 (D-58). Gate records:
[`v07-phase-d-freeze1.md`](v07-phase-d-freeze1.md),
[`v07-phase-d-planning-d1.md`](v07-phase-d-planning-d1.md),
[`v07-phase-d-d1-redesign.md`](v07-phase-d-d1-redesign.md),
[`v07-phase-d-d2a-development.md`](v07-phase-d-d2a-development.md).

## 1. What Phase D set out to do

Phase D took two primary work packages from the Phase C findings
([`v06-phase-c-report.md`](v06-phase-c-report.md)):

| WP | Question |
|---|---|
| **D1** | Usable RUL intervals for accelerating bearing damage (Phase C B2 coverage 8–10 % against 80 %) through causal model selection and model-form uncertainty, without hurting the reference cells |
| **D2** | Propagated commissioning-offset uncertainty (Phase C CAND-2 recovered about 4 pp of wear MAE under pump mismatch, but its offset uncertainty was not propagated and its R0 alert effect was undetermined), with true-alert detection protected |

D3 (healthy-well probability calibration) was deferred. D4 (monitoring design) was optional and
E1-only. The PD-G0a v3.1 registration required a planning study before any sample size was
frozen (PD-G0b).

## 2. Chronology

| Date | Step | Outcome | Decision |
|---|---|---|---|
| 12-17/18 | Definition v2.3, PD-G0a v3.1 | Accepted | D-58 |
| 12-18 | Freeze 1 (`cce1a92`) | D2 E1 failed 13 of 21 tests (plug-in variance; pre-test bias). D1 E1 passed | — |
| 12-18 | D2 revision analysis | No D2 variant met every requirement on development data | D2 back to definition |
| 12-19 | Freeze 1b (`cf14bd1`), D1 planning study (wells 2000–2649) | D1 rejected in 1,000 of 1,000 replicates at every n_D1 (an empirical planning estimate) | D-60: PD-G0b not passed. D-61: quantile deviation |
| 12-19 | D1 redesign on design wells 0–499 (C1–C3) | No candidate eligible | D-62: D1 stopped at the design stage; no D1 selection pass run |
| 12-19–22 | D2 redefinition: D2-a curve-space commissioning baseline | Identifiability v1 → v2 → v2.1; ±10 % commissioning excitation selected | Owner decisions 12-20 and 12-22 |
| 12-22 | D2-a E1 run 1 | Failed (bias 13/23): flow errors-in-variables | One documented correction, C-1 |
| 12-22 | D2-a E1 run 2 | Passed 23/23 | — |
| 12-22 | Owner conditions 1–7; C-2, C-4; E1-W | E1-W: 4 failed point-rate cases, all kept; a post-hoc restricted analysis | — |
| 12-22 | Single development run (P2/R0 200–399) | S-4 triggered (R0 MAE guard). Setup defect: P-2(a) preprocessing latched a PHDE sensor flag in both arms and altered BASE | D-63: D2 closed as stopped; comparison inconclusive |

## 3. What Phase D established

Each finding states its evidence level and scope.

1. **D1 as defined does not give usable intervals on the synthetic cells** (D-60, D-62).
   - The planning study rejected D1 in 1,000 of 1,000 replicates at every n_D1 from 100 to 800.
     This "1.000" is an **empirical planning estimate** (Clopper–Pearson lower bound 0.997),
     not a statement about evaluation data.
   - The registered **power and type-I checks were unavailable**: the A1-D1, T1-D1, T2, U4 and
     U5 transformations were infeasible because the observed contrasts were already past their
     targets. This stays on the record (D-60).
   - The AICc mixture favours the steep forms (F-quad, F-pow) as series lengthen: width ratio
     1.82–1.97 against the 1.25 guard, while finite coverage in R0 and B3 falls.
   - Supported interpretation, not established: onset selection bias in the observed damage
     series. The B2 benefit was real (+0.55 finite coverage) but came with the reference-cell
     penalties.
   - The redesign (C1–C3, design wells 0–499) found no eligible candidate. No D1 selection
     pass was run on wells 500–999 (which had earlier PC-G4 exposure; see the header).
2. **The Phase C D2 candidate (CAND-2 with propagated offset) failed its own E1 checks.** A
   plug-in AR(1) variance from 28 residuals was anti-conservative, and the pre-test gate was
   biased. No revision met every guard on development data.
3. **Commissioning speed variation makes wear separable from the as-installed curve in
   principle** (mathematical identifiability and E1; identifiability notes v2 and v2.1).
   - **±10 % commissioning excitation was the selected synthetic design condition**, chosen
     for operating-range support and precision: range support at 23/23 analysis points and
     SD(w)/s_w at most 0.273 with the 1.5 % flow error propagated.
   - **Corrected finding on ±5 %:** wear is *locally* estimable at ±5 % (v1's rank counts were
     threshold artefacts), but ±5 % meets range support at only 14/23 points (fails at 9/23)
     and is less precise.
   - The nuisance block (α, β, b_Δ) is near-singular without a weak prior, so a 2× nuisance
     prior was used. The 1.5 % flow noise needs a second-order errors-in-variables correction
     (C-1).
   - This agrees with Phase C P3.1/P3.3: the default sensors at constant speed cannot separate
     a commissioning deficit from early wear.
4. **Wear from day 1 must be modelled at commissioning, and the target must be current-day
   wear** (E1-W, seed 20261228).
   - Assuming w = 0 at commissioning, with a window-mean estimate, gave bias up to −14.5 SD and
     coverage near 0 at the generator's wear rates.
   - The day-zero intercept (C-2) with the local-linear current-day level (C-4) passed every
     band at r = 0 and 1e-4.
   - At r = 3e-4 and 5e-4 it **failed 4 point-rate cases** (worst bias −0.48 SD), all at
     low-wear points. All four are kept as failures.
   - A **post-hoc** restricted analysis, defined after seeing the results, excluded points with
     w < 29·r and passed every band. The fixture set current wear independently of the wear
     path, so the window's earlier wear was clipped at 0 at those points. Under the stochastic
     wear law, w ≥ 29·r is a proxy, not a strict reachability condition, so the excluded states
     are unlikely rather than impossible.
5. **Whether D2-a improves on BASE is not known** (D-63).
   - Procedurally, the single development run stopped on S-4: R0 wear MAE D2A − BASE
     +0.00185 (one-sided 95 % bounds 0.00166–0.00206) against the 0.001 margin.
   - Scientifically the comparison is **inconclusive**: the P-2(a) preprocessing altered BASE
     (R0 fixture MAE 0.00129 → 0.00179). The P2 MAE difference (−3.5 pp) is unreliable. That
     the R0 result would hold against an unaltered BASE is indicative only (n = 2 fixture
     wells). D2-a's larger estimation variance is a possible interpretation of the R0 loss,
     not an established cause.
   - While the sensor flag was latched no day was credible: all 795–808 credible days of
     78,092 measured days per cell precede the latch.
6. **Earlier Phase C and Phase D results are unaffected** by the defect. The preprocessing
   exists only when `speeds` is passed, which no earlier run did.

## 4. Lessons

**L1. A transformation of a shared input must be checked at every consumer.**
P-2(a) rescaled flow and pump ΔP for PHDE's hydraulic estimate. The same readings also feed
PHDE's well-model sensor check, which does not follow the affinity laws. The plan and its review
considered only the first consumer.
*Practice:* for any input transformation, list every consumer (estimate, sensor check,
credibility, alert rule, advisor) and check each one.

**L2. Comparing arms under the same transformation cannot reveal a common-mode change.**
The fallback tests (D2A against BASE, both preprocessed) were correct but blind to the defect.
*Practice:* a BASE-invariance check: BASE on the modified input against BASE on the original
input must agree, or the difference must be quantified and accepted before freeze.

**L3. Readiness needs a diagnostic dry run that reports the evaluator's own outputs.**
One D4 fixture well, reported with sensor-flag days, credible-day share, alert counts and
fallback reasons, would have shown "no credible days after day 5" before the freeze.
*Practice:* a dry-run summary on already-used fixture wells is a readiness item.

**L4. Report guard informativeness separately from the registered guard outcome.**
In the development run, the alert, detection, delay and failure-flag guards had identical
results in both arms (no discordant wells). The registered guard outcome stands as computed.
*Practice:* report a separate **diagnostic-informativeness label** next to each guard outcome
(for example "no discordant wells; no alerts in either arm"). The label is descriptive. Zero
discordance alone does not invalidate a non-inferiority result: identical behaviour in both
arms can be a legitimate non-inferiority finding. Whether a guard was informative for a given
run is judged together with the other diagnostics (credible days, flags, event counts).

**L5. E1 fixtures must follow the generator's own path law.**
E1-W set current wear independently of the wear path, which produced clipped states and the
post-hoc restricted analysis.
*Practice:* generate fixture paths with the generator's stochastic law, so every state is
consistent by construction.

**L6. Check estimator assumptions against generator assumptions before E1.**
The w = 0 commissioning assumption conflicted with wear from day 1. The owner's review caught
it, not the E1 design.
*Practice:* keep an assumption cross-check table (estimator against generator) in every
definition note.

**L7. Single-shot runs magnify setup errors.**
*Practice:* pre-specify run-validity conditions whose failure voids the comparison, such as
"BASE identical to its unmodified-input run". Each outcome then has a fixed reading: stop,
invalid, or valid comparison.

**L7b. Numerical thresholds can sit at the solver's floor.**
Found from a CI failure while merging PR 66: the IC-2 gradient limit (1e-6) is at the
optimiser's numerical floor for the C-2 fit. Perturbing the readings by 1e-13 (relative) moves
the gradient norm between about 1e-12 and 1.2e-6 (30 trials, fixture well 102 R0), so IC-2
fallbacks can differ between platforms. The run's 1,520 R0 IC-2 fallback days may be partly
numerical, and the run is not bit-reproducible across machines. S-4 and D-63 are unchanged.
*Practice:* check every numerical acceptance threshold against the solver's attainable
precision (perturbation test) before freezing it.

**L8. What worked.** The empirical planning simulations showed cheaply, on development planning
wells, that D1 as frozen would be rejected (1,000 of 1,000 replicates). They were not a completed
power analysis: the power and type-I checks were unavailable (§3, item 1). Frozen manifests, runner
refusal guards and SHA-256 archives worked as intended. Pre-fixed stop rules prevented retuning.
Post-hoc analyses were labelled as such. Owner review caught two design gaps before any well was
generated (the w = 0 commissioning assumption and a test fixture whose speed schedule did not have
the planned 9/10/9 days at 0.90/1.00/1.10).

## 5. Next steps (owner priority, 2026-12-22)

Phase D is the **last synthetic-twin phase before field-data planning**. A successor may be
reconsidered only after the field requirements review, with a new scientific justification and
independent approval.

| Order | Item | Scope |
|---|---|---|
| R-1 | Phase D closure | This report and D-64 |
| R-2 | Harness hardening | Existing fixtures only: BASE invariance, consumer-level checks, path-consistent fixtures, diagnostic dry-run summaries, guard-informativeness labels, numerical-stability checks (L1–L5, L7b) |
| R-3 | v0.6.0 GitHub release | Tag `v0.6.0` exists on `54230e2`; publication needs a separate owner approval. PyPI stays off |
| R-6 | Field-data requirements and feasibility note | Planning only |
| R-4 | Amendment 3 | Drafting only |
| R-5 | Open-source quality | In parallel |

No new experiments, keys, evaluation wells, reruns, retuning or default changes are authorised.
Phase B manufacturer calibration stays blocked.

## 6. Evidence index

- Decision register: D-58, D-60 to D-64 ([`decision-register.md`](decision-register.md)).
- Gate records listed at the top of this report.
- Results with archive SHA-256 lists: `docs/results/phase-d/freeze1/`,
  `docs/results/phase-d/planning-d1/`, `docs/results/phase-d/d1-redesign/`,
  `docs/results/phase-d/d2a-dev-run/`.
- Identifiability notes v1, v2 and v2.1, E1 runs, E1-W and the development-run archive are kept
  in the owner-controlled project store.
