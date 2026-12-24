# v0.7 Phase D: D2-a development and its single development run (D-63, Decided)

Status: **closure record, D-63 Decided** (owner 2026-12-22 20:11Z: D2 closed as stopped,
no corrected run, retuning or replacement wells; S-4 is the procedural stop outcome and the
scientific comparison remains inconclusive because P-2(a) altered BASE), 2026-12-22. Synthetic E1/E2 evidence on development
fixtures and development wells only. No KEY-D, planning well, reserved evaluation well,
registration or default change was used. D1 stays closed (D-62).

## 1. Outcome

The single development run stopped D2 under the pre-fixed rule **S-4**: the R0 wear-MAE guard
failed. S-4 is the **procedural** stop outcome. **The scientific comparison of D2-a against
BASE remains inconclusive**, because the run's P-2(a) preprocessing altered BASE (§6). D2 is
closed: no corrected run, no retuning, no replacement wells.

**The run had a setup defect that limits its validity.** The run's reference-speed
preprocessing (P-2(a)) latched a PHDE sensor flag in both arms. That altered BASE itself, so
the run was **not a clean comparison of D2-a against BASE**. The effects:
- The alert, detection, delay and failure-flag guards were uninformative. Both arms behaved
  identically: no wear alert in any well, every detection-eligible well missed, every well
  flagged.
- The MAE and coverage comparisons were made against an altered BASE.

The frozen alert rule is not at fault (§6). S-4 was triggered under the pre-fixed rules, and
the stop stands. The indication that it would also hold against an unaltered BASE rests on
two fixture wells only (§6).

## 2. What D2-a is

D2-a is a curve-space commissioning-baseline wear estimator (module `pumpguard.phased.d2a`,
opt-in harness arm `option="D2A"`):
- **Stage 1, commissioning.** On days 2–29, ±10 % speed steps (D4 schedule, 9/10/9 days
  at 0.90/1.00/1.10, interleaved) identify the as-installed curve and gauge-bias
  nuisances θ = (log α, log β, b_Δ), with a 2× Phase C prior.
- **Stage 2, daily.** Wear is estimated from the trailing 30-day window, and θ's covariance is
  propagated.
- **Checks.** IC-1 to IC-5 (excitation, fit, conditioning with correlation scaling,
  precision, range support) send a day back to BASE's level and SD unchanged (exact
  fallback).

Specification: owner-reviewed identifiability note v2.1 and the decisions of 2026-12-22.

## 3. History (all archived; nothing rerun)

| Step | Date (UTC) | Result |
|---|---|---|
| E1 run 1 | 2026-12-22 | **Failed**. Seed 20261222, 23 points, 4,000 reps, 2× prior. SD ratio passed at 22/23 points, bias at 13/23, coverage at 21/23. The S-1 stop rule was triggered. Cause: errors-in-variables bias from the 1.5 % flow noise |
| C-1 | 17:35Z (owner card) | One documented correction: subtract the second-order errors-in-variables bias computed from the registered flow noise (both stages). Nothing tuned |
| E1 run 2 | 2026-12-22 | **Passed** 23/23 on all three checks. Seed 20261226. Bias −0.19 to +0.15 SD, coverage 0.943–0.959 |
| E1-4 | 2026-12-22 | Exact fallback to BASE level and SD for IC-1 (constant speed) and forced IC-2 to IC-5 |
| Owner conditions 1–7 | 18:37Z | See §4 |
| E1-W | 2026-12-22 | See §4.1 |
| Freeze | 2026-12-22 | Code `9827332`, manifest SHA-256 `2160d4f6…5052`, full suite 1,313 passed |
| Development run | 19:07–19:08Z (owner card "Run now as frozen") | **S-4 triggered** (§5) |

## 4. Corrections before the run (owner conditions of 18:37Z)

- **C-2, day-zero intercept.** The generator accumulates wear from day 1. Commissioning
  therefore fits H = (1 − r·t)·B + c with a free commissioning wear rate r, so θ describes
  the day-0 pump. IC-3 uses θ's marginal information (the Schur complement of r).
- **C-4, current-day level.** The daily estimate is the local-linear level at day d over the
  fixed 30-day window, instead of the window mean (which lags by about 14.5 days of wear).
  Early window: at least 7 valid readings (fixed before E1-W ran), otherwise the day falls
  back with reason "window".
- **Schedule.** One source (`d2a.D4_CYCLE`, 1.00/0.90/1.10 from day 2), giving 10/9/9 at
  1.00/0.90/1.10, interleaved.
- **P-1.** `records.generate_d4_well` re-takes days 2–29 at the commanded speed from the same
  truth state and noise draws. Phase C code is not edited. At N_ref it reproduces the
  generator exactly (tested).
- **P-2(a).** Before PHDE, both arms receive the affinity-normalised reading. D2-a receives
  the raw reading and the commanded speed. **See §6: this step caused the flag defect.**
- **Development evaluator.** `pumpguard.phased.d2a_eval` uses the existing D2 scoring and
  decision code with unchanged margins. N2 is reported as not evaluated. `undetermined` and
  `not_estimable` both count as inconclusive. Day denominators are partitioned into
  identified, fallback and missing.

### 4.1 E1-W (seed 20261228; 23 points; 2,000 reps)

Wear follows the generator's D-H1 law. Every estimator is scored against the current-day
wear. Entries are points passing the SD-ratio / bias / coverage bands.

| Rate r (per day) | Old: w = 0 at commissioning, window mean | C-2 + C-4 |
|---|---|---|
| 0 | 21 / 23 / 23 | 23 / 23 / 23 |
| 1e-4 | 22 / 0 / 0 | 23 / 23 / 23 |
| 3e-4 | 20 / 0 / 0 | 23 / 22 / 23 |
| 5e-4 | 21 / 0 / 0 | 23 / 20 / 22 |

**C-2 + C-4 misses four point-rate cases.** All are at points whose current wear is below the
wear accrued inside the window: M3 #19 (w = 0.0025) at 3e-4 and 5e-4; M3 #18 (w = 0.0058)
and M3 #5 (w = 0.0116) at 5e-4.
- In these cases the fixture clips the window's earlier wear at 0. In a generated well,
  w(D) ≥ w(D) − w(D−29) always holds, so such a clipped window cannot occur there. But the
  fixture's stated w is a current wear set independently of the path, and the generator's
  wear law is stochastic: the accrued window wear is random (steps max(r + 0.0001·z, 0)).
  **w ≥ 29·r is therefore not a strict reachability condition.** It is a post-hoc proxy
  for the points where clipping is unlikely, not a boundary between possible and impossible
  states.
- All four failed cases stand as failures of E1-W and are kept in the archive and the
  summary.
- **This split was made after seeing the results.** Restricted to points with w ≥ 29·r,
  C-2 + C-4 passes all bands: 20/20, 19/19 and 18/18 points at r = 1e-4, 3e-4 and 5e-4.
- Unrestricted, the worst bias is −0.48 SD.
- The owner was told of these misses before approving the run.

Summary: [`../results/phase-d/d2a-dev-run/e1w_summary.json`](../results/phase-d/d2a-dev-run/e1w_summary.json).

## 5. The single development run

**Set-up**
- Wells: development IDs 200–399 in P2 and R0, T_mon 548. All 400 wells valid, with no run
  error and no D2-a numerical failure.
- Arms: BASE and D2A on identical readings.
- Bootstrap: B = 2,000, `default_rng([20261227, cell, stat])`.

**Stop rules**

| Rule | Result |
|---|---|
| S-2: P2 wear-SD coverage < 0.85 | Not triggered: 0.928 (one-sided 95 % lower bound 0.914) |
| S-3: fallback > 20 % in P2, or in R0 | Not triggered: P2 5.1 %, R0 7.2 % |
| S-4: any guard fails | **Triggered: R0 MAE.** D2A − BASE = +0.00185 (bounds 0.00166–0.00206) against a margin of ≤ 0.001. Not fragile |

**Guards**
- Passed: estimate availability (R0, P2), wear-SD coverage ≥ 0.85 (R0 0.950, P2 0.928),
  and wear-SD coverage ≤ 0.995 (R0).
- **Uninformative:** delay, false alerts, failure flags and detection. Both arms were
  identical: no alert in any well, the 103 detection-eligible wells per cell missed by both,
  and failure flags in 200 of 200 R0 wells in both arms. §6 gives the cause.
- **N2:** not evaluated.

**Denominators** (operational well-days 72,292 per cell)

| | P2 | R0 |
|---|---|---|
| Identified | 94.9 % | 92.8 % |
| Fallback | 5.1 % (IC-1 553, IC-5 1,955, window 1,188) | 7.2 % (IC-1 633, IC-2 1,520, IC-5 1,884, window 1,164) |
| Missing after numerical failure | 0 | 0 |
| Missing estimates in either arm | 0.8 % | 0.9 % |

- On every fallback day, D2A's level and SD equalled BASE's exactly.
- **IC-2 is numerically knife-edge (found after the run, from a CI failure on PR 66).**
  - The IC-2 gradient criterion (≤ 1e-6 in scaled parameters) sits at the solver's numerical
    floor for the 4-parameter C-2 fit.
  - On fixture well 102 (R0), relative perturbations of 1e-13 in the readings move the
    gradient norm between about 1e-12 and 1.2e-6 (30 trials).
  - So whether a well passes IC-2 can depend on the platform's floating-point path. One CI
    platform found the whole fixture well falling back on IC-2, while the others identified
    it.
  - The run's IC-2 fallbacks (1,520 R0 well-days; none in P2) may therefore be partly
    numerical, and the run is not bit-reproducible across machines. The archived records
    are the record.
  - This does not change the S-4 stop or the D-63 decision. The mixed-sequence test now
    disables IC-2, because it tests fallback mechanics.
- Coverage on identified days only: P2 0.953, R0 0.949.

**Descriptive only, and unreliable**
- P2 wear MAE: D2A − BASE = −0.0346 (bounds −0.0377 to −0.0315). This was measured against
  the altered BASE (§6), so it is not a valid estimate of D2-a's benefit over BASE.
- In R0 (no curve mismatch), D2-a's MAE is higher than BASE's. A **possible
  interpretation**, not established here, is D2-a's larger estimation variance: its
  propagated SD is about 0.004 against BASE's 0.0015. The altered BASE (§6) is a further
  reason this comparison is inconclusive.

## 6. Why no alert fired, why every eligible well was missed, and why every well was flagged

**From the archived records**
- In both arms and both cells, PHDE's sensor flag is set on day 5–17 of every well and never
  clears.
- **While the flag is latched, credible days are zero.** In every well of both cells and
  both arms, no day after the first flag day is credible, and no operational day (day ≥ 30)
  is credible.
- The "about 1 %" figure is credible days over **all measured days, 1 to E**: P2 808 of
  78,092 (1.03 %), R0 795 of 78,092 (1.02 %), identical in both arms. All of these fall
  before the flag latches (days 1–16).
- The frozen alert rule fires only after 7 consecutive *credible* days with level − 2·SD ≥
  0.05. In BASE, a median of about 170 days per well met the level condition, but none of
  them was credible.
- Consequences:
  - no alert in either arm;
  - every detection-eligible well missed (delay 180 in both);
  - a failure flag in every well.

**Mechanism** (diagnosed on the two fixture wells the tests already use, 102 R0 and 101 P2;
[`flag_diagnosis.json`](../results/phase-d/d2a-dev-run/flag_diagnosis.json), script
`scripts/phased/d2a_flag_diagnosis.py`):
- PHDE's sensor check compares the intake and discharge gauges with the *well* model at the
  measured flow (inflow p_r − Q/PI; tubing p_wh + ρgL + kQ²). That relation is a property of
  the well, not of the pump, so it does not obey the affinity laws.
- P-2(a) scales flow by N_ref/N and pump ΔP by (N_ref/N)². On the 0.90 and 1.10 commissioning
  days the discharge residual becomes about +64 and −51 standard deviations. The discharge
  gauge is flagged on day 5 or 8, and the flag latches by design.

**Fixture comparison**

| Fixture well | Input | First flag | Alert days | Flag days | Wear MAE (day ≥ 30) |
|---|---|---|---|---|---|
| R0-102 | Plain (constant speed) | none | 248 | 0 | 0.00129 |
| R0-102 | D4 + P-2(a), as run | day 5, discharge | 0 | 396 | 0.00179 |
| R0-102 | D4, no normalisation | none | 248 | 0 | 0.00131 |
| P2-101 | Plain | none | 338 | 0 | 0.01965 |
| P2-101 | D4 + P-2(a), as run | day 8, discharge | 0 | 393 | 0.02011 |
| P2-101 | D4, no normalisation | none | 335 | 0 | 0.01982 |

**Assessment**
- **The frozen alert rule behaved as specified. It is not the defect.** The defect is a
  setup defect in the run: its P-2(a) preprocessing normalised the gauge readings that PHDE
  also checks against a speed-independent well model.
- **It altered BASE itself.** On the R0 fixture well, BASE's wear MAE went from 0.00129 to
  0.00179, and every PHDE output on flagged days changed. So the run is not a clean
  D2-a-versus-BASE comparison, and this limits the validity of the run as a whole, not only
  of the alert guards.
- **S-4.** It was triggered under the pre-fixed rules, and the stop stands as a procedural
  outcome. Whether the R0 MAE guard would also fail against an unaltered BASE is
  **indicative only, from n = 2 fixture wells** (one R0, one P2):
  - The R0 fixture suggests BASE would be better without the defect (0.00129 against 0.00179).
  - D2-a's own estimate uses raw readings and is unaffected by the flag.
  - The R0 deficit would therefore likely grow rather than shrink. This was not established
    on the run's wells.
- **P2 benefit.** The descriptive P2 MAE difference (−0.035) was measured against the altered
  BASE and is **unreliable**. The P2 fixture shows only a small BASE change (0.01965 →
  0.02011), but one well cannot bound the effect across 200.
- **Why the pre-run checks missed it.** Several gaps lined up:
  - The identity tests covered constant-speed wells, where preprocessing is the identity.
  - The D4 tests used a fixture whose commissioning readings were already consistent with
    the well model (noise-free map readings at the nominal point).
  - The fallback tests compared D2A with BASE under the *same* preprocessing, so a change
    common to both arms could not show.
  - No test or plan item checked PHDE's sensor flags, credible-day counts or alert counts
    on stepped commissioning days. No smoke run of BASE on a D4 well compared it with the
    same well at constant speed.
  - The P-2(a) design note (plan v1, P-2) considered PHDE's hydraulic history, but not its
    well-model sensor check.
- **Earlier results are unaffected.** Preprocessing exists only when `speeds` is passed,
  which no earlier Phase C or Phase D run did. With constant speed it is the identity (tested
  byte for byte), and the plain fixtures show no flags. PC-G3, PC-G4, the Phase D planning
  study, D-60 and D-62 are therefore unaffected.
- **For any future D4 design.** Feed PHDE the raw stepped readings with the commanded speed,
  or exempt commissioning days from the sensor check. That would be a new design, needing its
  own approval, and is not proposed here.

## 7. Evidence

Archive, outside the repository: SHA-256 list
[`../results/phase-d/d2a-dev-run/archive_SHA256SUMS.txt`](../results/phase-d/d2a-dev-run/archive_SHA256SUMS.txt).
It covers:
- the manifest;
- the run's `initiated.json`, both record files, `result.json` and its SHA256SUMS;
- E1 runs 1 and 2;
- E1-W.

Copies in the repository: `result.json`, `manifest.json`, `e1w_summary.json` and
`flag_diagnosis.json`.

Code (opt-in, no default changed): `pumpguard.phased.d2a`, `pumpguard.phased.d2a_eval`, the
D2A harness option, the `records` D4 wrapper, and scripts `scripts/phased/d2a_*.py`. Tests:
`tests/test_phased_d2a*.py`.
