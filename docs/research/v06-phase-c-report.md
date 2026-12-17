# v0.6 Phase C: final scientific synthesis (PC-G5 assessment and PC-G6 report)

> **Status: PC-G5 (RUL and uncertainty calibration assessment) and PC-G6 (final report) closed
> on this report (D-57, Decided 2026-12-17). Phase C is closed.** PC-G0 to PC-G4 were closed
> earlier (D-43, D-44, D-45, D-49, D-55).
>
> **Evidence class.** Every result here is synthetic: E1 (mathematical and numerical
> verification) or E2 (synthetic experiments). None of it is evidence about real ESP diagnostic
> accuracy, field reliability or safe industrial operation. E3 (manufacturer calibration) stays
> BLOCKED, and E4 (field data) was out of scope.
>
> **Defaults unchanged.** No engine, advisor or scenario default changed in Phase C. PC-G3 and
> PC-G4 each ran once and are never rerun.

Definition: [`v06-phase-c.md`](v06-phase-c.md). Registration (unchanged, sha256 `9a091c12…5616`):
[`v06-phase-c-registration.md`](v06-phase-c-registration.md). Errata:
[`v06-phase-c-errata.md`](v06-phase-c-errata.md).

## 1. The question

Phase C asked how the twin's condition estimates (PHDE and the Kalman benchmark) and its RUL
forecasts (advisor) behave when the simulated well is **not** the model the engines assume. It
used three kinds of model mismatch (pump, well, fluid), three hydraulic and three mechanical
degradation families, and a truth generator kept separate from the engines.

## 2. Gate record

| Gate | What it established | Decision | Main evidence |
|---|---|---|---|
| PC-G0 | Definition, registration, owner-held keys committed by SHA-256 | D-43 Decided | `v06-phase-c.md`, registration |
| PC-G1 | Truth generator and isolation: independent 50-digit verifier on 850 dev wells (6.8 M checks, 0 failures); import-graph, truth-randomisation and positive-leakage controls | D-44 Decided | `docs/results/phase-c/pc-g1/`, `pc-g1-supplementary/` |
| PC-G2 | Identifiability with two independent derivative implementations; T_mon = 548 d; H5.2-PHDE made descriptive (99 % CITL half-width 0.089 > 0.05) | D-45 Decided | `v06-phase-c-pc-g2-freeze.md`, `docs/results/phase-c/pc-g2/` |
| PC-G3 | Frozen engines on 1,300 evaluation wells (17 cells, 5 arms), run once; recompute 772/772 | D-48 approval, D-49 Decided | `docs/results/phase-c/pc-g3/` |
| PC-G4 | Two frozen candidates on 700 new wells, run once; recompute 458/458 | D-53 readiness, D-54 approval, D-55 Decided | `docs/results/phase-c/pc-g4/` |
| PC-G5 | RUL and uncertainty calibration assessment from PC-G3 and PC-G4 outputs | D-57 Decided | this report, §5 |
| PC-G6 | Final report with evidence labels, deviations, limitations | D-57 Decided | this report |

CI policy: Linux and Windows are mandatory; macOS verification is suspended (D-47), so macOS is
NOT VERIFIED for this version. This supersedes the "3-OS CI" wording of fixed rule 6.

## 3. E1 results: identifiability (PC-G2)

| Prediction | Outcome | What it means |
|---|---|---|
| P3.1: under S0, impeller head factor a_H and D-H1 wear are locally confounded (rank 1) | **Confirmed** at all 23 points, numerically and structurally | With head and flow alone, a constant head shortfall cannot be split between "built that way" and "worn" |
| P3.2: S3 identifies wear against a_H but not against a static density offset | **Refuted** | The commissioning epoch fixes a constant density offset as well as a_H; wear was identifiable against both at all 23 points |
| P3.3: S1 separates a_H from a_Q; S2 separates D-H2 from D-H1 | **Confirmed** | Pairwise only: the {a_H, a_Q} block has rank 2 under S1 (speed steps at 0.95/1.05 N_ref) and the {w, κ} block (D-H1 wear vs D-H2 leakage) has rank 2 under S2 (added synthetic shaft power), at all 23 points and structurally |

P3.1 is the structural reason why the commissioning-offset candidate (CAND-2) was worth testing:
under the default sensor set, a commissioning head deficit and early wear look the same.

**Scope of these results.** They concern the named parameter pairs only. With the full parameter
vector no sensor set gave a full-rank Fisher matrix (ranks S0 3, S1 7, S2 4, S3 6 of 11 or 12),
so no set makes the model jointly identifiable. S1 does **not** separate a_H from wear: the
{a_H, w} block stays rank 1 under S1. The pair (a_H, w) is separated only with the S3
commissioning baseline, which also separates wear from a static density offset (P3.2).

## 4. E2 results: frozen engines (PC-G3) and candidates (PC-G4)

### 4.1 Confirmatory (PC-G3, Bonferroni over five)

H1.1 and H4.1 use two-sided 99 % well-cluster bootstrap intervals for a continuous statistic.
H1.3 uses one-sided 99.5 % Clopper–Pearson bounds on a proportion (the registered rule): support
needs the lower bound above 0.05, non-support the upper bound below 0.05.

| Hypothesis | Result | Decision |
|---|---|---|
| H1.1-PHDE: wear-estimate bias vs d_tot, P2 eligible wells (d_tot ≥ 0.005 on every analysed day), days ≥ 120 | −0.006 pp, two-sided 99 % [−0.025, +0.014] | supported (interval inside the ±0.5 pp equivalence margin) |
| H1.3-PHDE: false-alert wells > 5 % in N2 | 0/200, one-sided 99.5 % upper bound 2.6 % | not supported (upper bound below 5 %) |
| H1.3-Kalman: same | 0/200, one-sided 99.5 % upper bound 2.6 % | not supported |
| H4.1-PHDE: pump mismatch raises wear MAE vs w_ref by > 0.5 pp | +4.17 pp, two-sided 99 % [3.40, 5.02] | supported |
| H5.2-PHDE: 365-day probability calibration | made descriptive in PC-G2 (§5) | — |

**Reading.** In this synthetic setting, for the registered eligible P2 wells (d_tot ≥ 0.005 on
every analysed day, days ≥ 120), PHDE's mean wear-estimate bias against the observable deficit
d_tot lay inside the registered ±0.5 pp equivalence margin. This says nothing about wells or days
outside that population, such as the clipping region near zero wear. No false wear alert was
observed in the 200 non-degrading mismatched N2 wells for either engine (one-sided 99.5 % upper
bound 2.6 %, below 5 %). A pump-curve mismatch (P2) added about 4 pp of wear MAE against the physical
wear reference w_ref. That is consistent with the engine attributing the mismatch to wear (P3.1),
but this mechanism was not tested separately.

### 4.2 Secondary, descriptive (PC-G3, 95 %)

- **H1.2 (well mismatch):** sensor-flag rate 0/100 in W0 and 100 % in W1–W3 for both engines, so
  monotonic. In PHDE, the flag came before any wear bias in 50/50, 99/100 and 50/50 wells.
- **H2.1 (D-H3):** Kalman's small wear-MAE advantage in R0 (+0.036 pp in Kalman's favour)
  reverses under D-H3 (change −0.070 pp, 95 % [−0.127, −0.036] pp).
- **H2.2 (D-M2, accelerating bearing damage):** the advisor's lower-quantile (q10) exceedance is
  0.05 before onset but **0.82 after PHDE detects the damage** (Kalman 0.51). Once accelerating
  bearing damage is detected, the event comes before q10 in most assessments, so the lower bound
  is too late. (The §5 table's 0.18 for B2 covers all assessments, most of them before
  detection.)
- **H5.1 (growth-rate uncertainty, D-M1 cells):** SD of the post-detection z-scores is 0.83–0.94,
  well below the 1.25 the hypothesis needed. So it is **not supported**: these data give no
  indication that the advisor understates growth uncertainty for the exponential family (an SD
  below 1 is consistent with adequate or conservative SEs).

### 4.3 Candidates (PC-G4)

| Candidate | Target (registered) | Improvement | Guard outcome on R0 | Decision |
|---|---|---|---|---|
| CAND-2, commissioning-offset correction of the wear estimate | P2 wear MAE vs w_ref, ≥ 1.0 pp lower | −3.41 pp (upper 97.5 % bound −2.93 pp) | false-alert wells undetermined (two R0 wells alert under CAND-2 only); over-coverage fragile (upper 0.8996 vs 0.90) | **inconclusive** |
| CAND-5, since-onset curvature for bearing growth | B2 finite 80 % coverage, ≥ +0.03 | +0.100 (lower bound +0.074) | interval score undetermined (upper +6.3 % vs 5 %) | **inconclusive** |

For both candidates the point estimate and its one-sided 97.5 % bound were beyond the registered
margin. Neither candidate cleared every R0 guard at
one-sided 95 % on 100 wells, so neither is accepted. No guard failed, so neither is rejected.
The defaults stay as they are. Three things were known before the key was released
(readiness record §4–§5):
- inconclusive outcomes were the likely result at this sample size;
- the registered Newcombe false-alert guard cannot pass with 1–2 concordant R0 alerts;
- CAND-2's offset uncertainty is not propagated into the alert-rule SD.

The CAND-2 R0 false alerts are consistent with that last point.

## 5. PC-G5: RUL and uncertainty calibration assessment (descriptive)

Source: the PC-G3 and PC-G4 archives' descriptive blocks (first 2,000 bootstrap rows, 95 %). No
new run. PHDE engine; 80 % RUL interval [q10, q90]; "finite" means q90 ≤ 365 d. CITL means
observed minus mean predicted 365-day failure probability. D-cal is the maximum absolute
deviation of the ten D-calibration bin proportions from 0.10. The lower-quantile column is the
share of assessments where the event came before q10 (nominal 0.10).

| Evaluation, cell | Arm | Assessments | Finite share | Finite cov. | Open cov. | CITL [95 %] | D-cal | q10 exceed. |
|---|---|---|---|---|---|---|---|---|
| G3 R0 (reference) | A-def | 2,931 | 0.15 | 0.87 | 0.96 | +0.04 [−0.02, +0.11] | 0.05 | 0.04 |
| G3 R0 | A-match | 2,931 | 0.15 | 0.85 | 0.96 | −0.06 [−0.12, +0.01] | 0.05 | 0.05 |
| G3 P2 (pump mismatch) | A-def | 2,741 | 0.17 | 0.84 | 0.95 | +0.05 [−0.01, +0.12] | 0.05 | 0.06 |
| G3 W2 (well mismatch) | A-def | 2,439 | 0.22 | 0.82 | 0.96 | +0.02 [−0.04, +0.09] | 0.04 | 0.05 |
| G3 F2 (fluid mismatch) | A-def | 2,685 | 0.18 | 0.84 | 0.94 | **+0.12 [+0.06, +0.19]** | 0.07 | 0.06 |
| G3 H3 (D-H3 hydraulic) | A-def | 2,662 | 0.18 | 0.82 | 0.94 | +0.07 [+0.00, +0.14] | 0.05 | 0.06 |
| G3 B2 (D-M2 bearing) | A-def | 2,782 | 0.14 | **0.10** | 0.93 | +0.07 [−0.01, +0.14] | 0.09 | **0.18** |
| G3 B3 (D-M3 bearing) | A-def | 1,424 | 0.14 | 0.89 | 0.95 | +0.04 [−0.05, +0.14] | 0.04 | 0.05 |
| G3 N2 (non-degrading, mismatched) | A-def | 5,776 | 0.00 | — | 1.00 | **−0.34 [−0.34, −0.34]** | 0.10 | 0.00 |
| G4 R0 | A-def | 2,536 | 0.19 | 0.87 | 0.94 | +0.10 [+0.04, +0.16] | 0.06 | 0.06 |
| G4 B2 | A-def | 2,655 | 0.14 | 0.08 | 0.92 | +0.06 [−0.00, +0.14] | 0.09 | 0.19 |
| G4 B2 | A-def+CAND-5 | 2,655 | 0.14 | **0.18** | 0.92 | +0.06 [−0.00, +0.14] | 0.08 | 0.18 |

**Assessment (PC-G5 findings, E2, descriptive):**
1. **Reference and mismatch cells.** Finite 80 % intervals cover 0.80–0.90 and open intervals
   about 0.95, so coverage is at or above the nominal 0.80 ("conservative" in this report). The q10 is exceeded 4–7 % of the time against a nominal
   10 %. D-calibration deviations are at most 0.07 per bin. Calibration-in-the-large is mostly
   within ±0.10. Matching the prior (A-match) turns a slight under-prediction (A-def, positive
   CITL) into a slight over-prediction.
2. **Fluid mismatch (F2) and D-H3** shift calibration-in-the-large to clear under-prediction
   (+0.12 and +0.07; F2's 95 % interval excludes 0, H3's lower bound is at 0.00) without a
   visible loss of coverage.
3. **Accelerating bearing damage (D-M2, B2) is the main calibration failure.** Finite intervals
   cover only 8–10 % and q10 is exceeded 18–19 % of the time. This is consistent with the advisor
   extrapolating a constant log-growth rate while the truth accelerates. CAND-5 raises finite
   coverage from 0.08 to 0.18 on the same assessments (descriptive), still far below 0.80.
4. **Non-degrading wells (N0, N2).** Every interval is open, as it should be. But the 365-day
   failure probability averages about 0.34 (A-def) and 0.45 (A-match) while no failure occurs.
   That is the prior's bearing-onset hazard applied to wells that, in this population, have no
   degradation mechanism. It is a property of the prior relative to the N-cell population, not a
   measurement-driven error. It still means the advisor's absolute probabilities for healthy wells
   should not be read as calibrated.
5. **Growth-rate uncertainty (H5.1)** was tested only in the exponential-family (D-M1) cells,
   where it was not understated. H5.1 does not test growth uncertainty under D-M2, so this
   report does not attribute the B2 calibration failure to model form rather than to growth
   uncertainty. Both may contribute; separating them is a Phase D question.

H5.2 itself could not be decided at the registered precision (PC-G2). The table is descriptive
and makes no confirmatory claim.

## 6. What Phase C supports and what it does not

**Supported (synthetic E1/E2, and only within the registered truth families, priors, sensor
noise and sample sizes):**
- The truth generator agreed with an independent verifier (0 failures in 6.8 M checks), and the
  isolation controls detected no truth leakage through any tested pathway.
- The default sensor set cannot separate a commissioning head deficit from early wear (P3.1),
  nor can the speed-step set S1. A commissioning baseline (S3) separates them. S1 separates
  a_H from a_Q, and an added shaft-power signal (S2) separates D-H1 wear from D-H2 leakage
  (P3.3). These are pairwise results; no sensor set made the full model jointly identifiable.
- For the registered eligible P2 wells and days ≥ 120, PHDE's mean wear bias against the
  observable deficit lies within the ±0.5 pp equivalence margin. No false
  wear alert was observed in 200 non-degrading mismatched wells for either engine.
- A pump-curve mismatch adds about 4 pp of wear MAE against the physical reference. A
  commissioning-offset correction reduced P2 wear MAE by 3.41 pp, but its effect on R0 alert
  behaviour could not be decided at 100 wells.
- RUL interval coverage was at or above nominal in the reference and mismatch cells tested. It
  was far below nominal for power-law (accelerating) bearing damage, and a since-onset curvature
  fit improved it only partly.

**Not supported or not shown:**
- No candidate is accepted. No default changes.
- Nothing here applies to real pumps, field data or manufacturer curves (E3 and E4).
- Absolute failure probabilities for healthy wells are not calibrated (§5 point 4).
- macOS is NOT VERIFIED for this version (D-47).

## 7. Deviations, errata and corrections

| Item | What | Effect |
|---|---|---|
| E-1 | PC-G1 errata (PHDE growth clip [1e-4, 0.2], not the prior range) | documentation |
| E-2 | Newcombe method 10 keeps negative φ; Table III, not II | documentation; implementation as registered |
| D-47 | macOS verification suspended; Linux and Windows mandatory | CI policy |
| D-50–D-52 | PC-G3 operational (ledger path spelling, mount file mode, duplicate package entry) | none on results |
| C-1 | PC-G4 development: wrong outcome-label filter in a selection bootstrap file; recomputed, original kept | verdicts unchanged |
| Readiness §9 | PC-G4 decision-code corrections before freezing (undefined statistics, joint-day wear MAE, recompute checks) | dev results unchanged |
| D-56 | PC-G4 operational (mount file mode, duplicate package entry, read-only chat copy of the key) | none on results |

## 8. Limitations

- The truth families, priors and sensor noise were chosen by the same team that built the
  engines. The keys protect against inspecting evaluation wells, not against shared modelling
  assumptions.
- Sample sizes (100 wells per primary cell, 50 per secondary) limit the precision of calibration
  and of rare binary guards. H5.2 was made descriptive for this reason, and the PC-G4 guards were
  decisive only when no R0 well alerted.
- The advisor has no failure mode for F3 or F4, so cause-specific forecasts are missing for
  them.
- Kalman `growth_source` is NOT VERIFIED. PHDE `growth_source` is only partly recorded.
- Single platform for the registered runs (Linux x86_64, Python 3.13). Linux and Windows CI cover
  the code, but not a second registered run.

## 9. Closure (D-57)

- **PC-G5:** closed on the descriptive assessment in §5. No new run was made.
- **PC-G6:** closed on this report. Linux and Windows CI must be green on `main`, and history and
  tags are unchanged.

Owner decisions: the roadmap approval of 2026-12-17 (19:18Z) closes PC-G5 and PC-G6, and the
scientific wording clarifications of 19:31Z are applied above. Phase B manufacturer calibration
stays blocked. The next phase (Phase D) is defined separately; all of its evidence will also be
synthetic E1/E2.
