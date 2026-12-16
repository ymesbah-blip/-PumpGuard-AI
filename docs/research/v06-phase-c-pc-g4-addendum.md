# v0.6 Phase C — PC-G4 candidate addendum (registration section 10.3)

**Status:** proposed for freezing. The addendum is frozen when the readiness PR that adds it is
merged into `main`; that merge commit is the frozen code commit named in the execution
approval. The registration (`docs/research/v06-phase-c-registration.md`, sha256 9a091c12…5616) is
unchanged. KEY-G4 is sealed, and no PC-G4 evaluation well (seed IDs 35000–35699) has been
generated. Execution needs a separate owner approval. All results are synthetic E1/E2
evidence.

Development and selection: `docs/research/v06-phase-c-pc-g4-development.md` (PR 56, with
correction C-1). Owner confirmations: candidate selection, margins of 1.0 pp and +0.03, the
over-coverage guard read as an absolute limit (≤ 0.90), and the lower-quantile reference of
0.10 (decision card, 2026-12-15 21:28Z); PR 56 review accepted on 2026-12-15 at 22:33Z.

## 1. Frozen candidates

| Field | CAND-2 | CAND-5 |
|---|---|---|
| Code | `pumpguard.phasec.candidates.CANDIDATES["CAND-2"]` | `CANDIDATES["CAND-5"]` |
| Configuration | commissioning offset = least-squares intercept at day 0 of the apparent head deficit on days 2–29, applied from day 30 when \|offset\| > 3 SE; applied to the PHDE wear estimate and the wear alert rule only; the advisor keeps the uncorrected level; the reported wear SD **and the SD used by the wear alert rule** are the engine's original SD (offset uncertainty not propagated, so it can affect the false-alert guard) | after detection with a trend-based growth, a quadratic fit of log damage on day over all observations since onset (≥ 7 points); when the quadratic term is > 3 SE and the fitted slope today exceeds the engine's, the advisor uses the fitted level and slope (growth SD = max(fit SD, half the slope difference), growth clipped to [1e-4, 0.2]) |
| Base arm | A-def | A-def |
| Arm | `A-def+CAND-2` | `A-def+CAND-5` |
| Target cell | P2 | B2 |
| Target metric | PHDE wear MAE vs w_ref (days ≥ 30 with a wear estimate in both arms, per-well contrast, equal well weight) | PHDE finite 80 % interval coverage |
| Direction | decrease | increase |
| Margin | 1.0 pp (0.01) | +0.03 |
| Improvement test | upper one-sided 97.5 % bound of (candidate − base) < −0.01 | lower one-sided 97.5 % bound > +0.03 |
| Addendum cells | none | none |

k_c = 2, so the improvement level is 1 − 0.05/2 = 0.975 (section 10.4).

## 2. Evaluation design (registration 6.2, unchanged)

- Cells R0, P2, W2, F2, N2, H3, B2; 100 new wells each; seed IDs 35000–35699 from KEY-G4.
- Arms on identical measurements: A-def, A-match, A-def+CAND-2, A-def+CAND-5, A-orc. A-match and
  A-orc are reported descriptively; they enter no decision.
- T_mon 548 days (D-45), origins every 14 days from day 28, 300 particles, T_truth 2000.
- Bootstrap: one well-level matrix per cell, 20,000 resamples, seed 20261219, drawn in
  cell-table order from one generator; descriptive tables use its first 2,000 rows.
- F3 verification and N reclassification before scoring, as in PC-G3.

## 3. Decision rules (implemented in `pumpguard.phasec.pcg4`)

**Definitions** (PHDE, per assessment of a valid well):
- *available* means the arm produced a forecast;
- *jointly available* means available in both the candidate and the base arm;
- *finite* means q90 ≤ 365 days, *open* otherwise;
- *scored* means the A4 6.2 score is not "unscorable".

**Improvement contrasts:**
- CAND-2: per well, mean over the days ≥ 30 on which **both** arms have a wear estimate (joint
  daily availability) of |ŵ_cand − w_ref| − |ŵ_base − w_ref|; then the unweighted mean over
  wells with at least one such day (equal well weight).
- CAND-5: the candidate's finite coverage minus the base's, each pooled over its own scored
  finite intervals on the jointly available assessments.
- Open/finite transitions between the arms are counted and reported.

**Guards on R0** (candidate − base, jointly available assessments). Each is decided at
one-sided 95 %; the margins are those of section 10.5:

| Guard | Statistic | Pass | Fail |
|---|---|---|---|
| Wear MAE | as the CAND-2 contrast (joint days, equal well weight) | upper ≤ +0.001 | lower > +0.001 |
| False-alert wells | Newcombe method 10 paired difference; one-sided 95 % = ends of the two-sided 90 % interval | upper ≤ +0.03 | lower > +0.03 |
| Brier (365 d) | pooled mean of (p̂₃₆₅ − y)² | upper ≤ +0.01 | lower > +0.01 |
| Lower-quantile exceedance | \|exc_cand − 0.10\| − \|exc_base − 0.10\|, over assessments with observed follow-up | upper ≤ +0.03 | lower > +0.03 |
| False-flag wells | Newcombe, as for false alerts | upper ≤ +0.03 | lower > +0.03 |
| Availability | share of eligible assessments with a forecast (all origins, not joint) | lower ≥ −0.01 | upper < −0.01 |
| Finite coverage | as the CAND-5 contrast | lower ≥ −0.03 | upper < −0.03 |
| Open coverage | the same for open intervals | lower ≥ −0.03 | upper < −0.03 |
| Over-coverage | the candidate's own finite coverage (absolute) | upper ≤ 0.90 | lower > 0.90 |
| Width | ratio of mean finite widths − 1 | upper ≤ +0.10 | lower > +0.10 |
| Open-ended share | difference of open shares | upper ≤ +0.05 | lower > +0.05 |
| Interval score | ratio of mean finite interval scores (observed outcomes) − 1 | upper ≤ +0.05 | lower > +0.05 |

The width guard is "not applicable" (it passes) when the base's finite coverage on the joint
set is below 0.75 (point estimate). An undefined base coverage does not make it not applicable:
the guard is then judged on its own bound, which is undefined (not estimable).

**Undefined statistics.** A statistic with an empty well set or a zero denominator (in the
whole sample or a resample) is undefined, never an error. Undefined resamples are counted; above
1 % the bound is not estimable; a paired binary guard with no valid well is not estimable. Any
not-estimable improvement or guard makes the decision inconclusive unless another rule rejects
it.

**Status of a bound:**
- *fragile* if the decisive bound is within 2 Monte Carlo SE of its margin;
- *not estimable* if more than 1 % of resamples are undefined.

Both count as undetermined.

**Decision:**
- **Accepted:** the improvement is beyond its margin and every guard passes.
- **Rejected:** the improvement falls short of its margin, or any guard fails.
- **Inconclusive:** otherwise.

**Failure rules:** more than 1 % generation failures (of registered wells), or more than 1 %
numerical failures (of generated wells), in R0 or the target cell makes the decision
inconclusive.

**Missing-prediction sensitivity (10.6):** the whole decision is recomputed with these rules:
- every candidate-missing / baseline-available assessment counts as a candidate miss, added to
  both its finite and its open coverage denominators;
- the base keeps its own forecasts at those origins;
- for wear MAE, every day on which the base has a wear estimate and the candidate has none
  takes the base's error for the candidate (contribution 0), whether the candidate misses some
  days or all of them; a well with no such day and no joint day stays undefined.

If the decision changes, it is inconclusive.

## 4. Machine-readable addendum

Checked against the code by `tests/test_phasec_pc_g4.py`:

```json addendum
{
 "addendum": [
  ["CAND-2", "A-def", "P2", "wear_mae_wref", "decrease", 0.01],
  ["CAND-5", "A-def", "B2", "finite_coverage", "increase", 0.03]
 ],
 "arms": ["A-def", "A-match", "A-def+CAND-2", "A-def+CAND-5", "A-orc"],
 "guards": [
  ["wear_mae_wref", "le", 0.001],
  ["false_alert_wells", "le", 0.03],
  ["brier_365", "le", 0.01],
  ["lower_quantile_abs_dev", "le", 0.03],
  ["false_flag_wells", "le", 0.03],
  ["availability", "ge", -0.01],
  ["finite_coverage", "ge", -0.03],
  ["open_coverage", "ge", -0.03],
  ["finite_coverage_candidate", "abs_le", 0.9],
  ["finite_width_rel", "le", 0.1],
  ["open_share", "le", 0.05],
  ["interval_score_rel", "le", 0.05]
 ],
 "boot_seed": 20261219,
 "resamples": 20000,
 "cells": {
  "R0": [35000, 35099],
  "P2": [35100, 35199],
  "W2": [35200, 35299],
  "F2": [35300, 35399],
  "N2": [35400, 35499],
  "H3": [35500, 35599],
  "B2": [35600, 35699]
 }
}
```

## 5. What is never done

- No candidate configuration, margin, guard or baseline changes after this addendum is frozen.
- Defaults stay unchanged whatever the outcome. Rejecting both candidates is a valid result.
- PC-G4 runs once, under a separate approval with KEY-G4, and is never rerun. PC-G3 is never
  rerun.
