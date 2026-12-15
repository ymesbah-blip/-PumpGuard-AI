# v0.6 Phase C — PC-G4 candidate development and draft addendum

**Status:** development report and **draft** candidate addendum. Candidate selection and the
addendum settings are owner-confirmed; nothing is frozen yet. KEY-G4 is sealed and no PC-G4 evaluation well (seed IDs 35000–35699)
has been generated. All numbers are synthetic development evidence (E1/E2), not industrial
or field validation.

Governing text: registration section 10 (`docs/research/v06-phase-c-registration.md`,
unchanged). Defaults, the frozen engines, the advisor, the Kalman benchmark and all registered
guards and margins are unchanged.

## 1. What was developed

Every candidate is an **opt-in post-processing layer** (`src/pumpguard/phasec/candidates.py`)
applied by the harness to the frozen PHDE engine's own outputs. `run_engines(...,
candidate=None)` (the default) and a candidate with every option off are byte-identical to the
frozen PC-G3 baseline at commit 289182f in the PC-G3 execution environment (checked against
hashes computed from that commit). CI compares with the stored frozen outputs at relative
tolerance 1e-9, because other runner CPUs can differ in the last floating-point bits. The
layer reads measurements and the engine's state only; it cannot reach synthetic truth (import
test, constructor signature test). The Kalman benchmark's outputs are unchanged under every
candidate (tested).

| Candidate | Priority addressed | What it does |
|---|---|---|
| CAND-1 | Wear vs model-mismatch separation; commissioning calibration | Commissioning offset from days 2–29 apparent head deficit, removing the prior mean wear rate × day; applied to the wear estimate and the wear alert from day 30 if it differs from 0 by more than 3 SE |
| CAND-2 | Same | As CAND-1, but the offset is the least-squares intercept at day 0 of the commissioning deficit on day (no prior assumption about the wear rate) |
| CAND-3 | RUL uncertainty (bearing) | After detection, if the bearing growth slope of the last 15 days exceeds the engine's since-onset slope by more than 2 combined SE, the advisor uses the recent slope and level |
| CAND-4 | Both | CAND-1 + CAND-3 |
| CAND-5 | RUL uncertainty (bearing) | After detection, a quadratic fit of log damage on day over all observations since onset; if the quadratic term is positive beyond 3 SE and the fitted slope today exceeds the engine's, the advisor uses the fitted level and slope |

Common details: the wear correction is applied to PHDE's wear estimate and to the wear alert
rule only. It is **not** applied to the advisor's belief, because the underload trip depends
on the total head deficit (wear plus as-installed offset), which the engine's uncorrected level
estimates. For the bearing options, growth SD = max(fit SD, half the slope difference), and
growth is clipped to the engine's range [1e-4, 0.2].

## 2. Development protocol (development seeds only)

- **Design block:** seed IDs 100–149 in every PC-G4 cell (R0, P2, W2, F2, N2, H3, B2; 50 wells
  each). Used to characterise the baseline and to tune the candidates.
- **Selection block:** seed IDs 500–599 (100 wells each, the PC-G4 cell size), run once from
  local commit de48de5 after the five candidates were fixed. That commit was rebased onto main
  after PR 55 merged and is 40e7e87 here; the `src/` tree is identical (git tree e45bc8e). Section 10.2 selection is decided on
  this block only.
- Engine settings as PC-G3 (`T_mon` 548, origins every 14 days from day 28, 300 particles).
  Arm A-def. Point estimates from the registered analysis code; bootstrap where stated (paired
  well resampling, 4,000 resamples, seed 20261216, development only).

### 2.1 Everything tried on the design block (reported in full)

| Variant | Outcome on the design block | Fate |
|---|---|---|
| CAND-1 and CAND-2 v1 (no significance gate; correction also fed to the advisor) | R0 wear MAE +0.16 pp and false-alert wells +0.16 (guards fail); P2 finite coverage 0.923 → 0.847, interval score doubled | Revised: 3-SE gate, advisor keeps the uncorrected level |
| CAND-1 v2 (gated) | R0 false-alert wells +0.06 (guard ≤ +0.03 fails) | Kept unchanged for selection, reported |
| CAND-2 v2 (gated) | R0 unchanged; P2 wear MAE 3.83 → 0.88 pp | Kept |
| CAND-3 (window, 15 d, 2 SE) | B2 finite coverage 0.134 → 0.185; R0 finite coverage −0.016, interval score +3.2 % | Kept |
| Window variants: 1 SE; 1 SE/10 d; 0 SE/10 d; 0 SE/21 d | B2 finite coverage up to 0.523, but R0 finite coverage −0.04 to −0.06, width up to +27 %, interval score +8 % to +42 % (guards fail) | Dropped (tuning variants of CAND-3, not separate candidates) |
| Curvature variants: 2 SE; 3 SE; 4 SE | 2 SE: R0 interval score +8 % (fails). 3 SE: R0 unchanged in finite coverage, IS +1.3 %; B2 0.134 → 0.210. 4 SE: B2 0.172 | 3 SE kept as CAND-5 |

## 3. Selection block results (seed IDs 500–599, commit de48de5)

### 3.1 Guards on R0 (candidate − baseline, point estimates)

Baseline R0: wear MAE 0.158 pp, false-alert wells 0, Brier(365) 0.203, lower-quantile exceedance
0.056, false-flag wells 0, availability 1.000, finite coverage 0.836, open coverage 0.951, width
33.2 d, open share 0.851, interval score 40.2.

| Guard (margin) | CAND-1 | CAND-2 | CAND-3 | CAND-4 | CAND-5 |
|---|---|---|---|---|---|
| Wear MAE (≤ +0.10 pp) | +0.061 | +0.009 | 0 | +0.061 | 0 |
| False-alert wells (≤ +0.03) | **+0.07** | 0 | 0 | **+0.07** | 0 |
| Brier 365 (≤ +0.01) | 0 | 0 | −0.00001 | −0.00001 | 0 |
| \|LQ exceedance − 0.10\| (≤ +0.03) | 0 | 0 | +0.0007 | +0.0007 | 0 |
| False-flag wells (≤ +0.03) | 0 | 0 | 0 | 0 | 0 |
| Availability (≥ −0.01) | 0 | 0 | 0 | 0 | 0 |
| Finite / open coverage (each ≥ −0.03) | 0 / 0 | 0 / 0 | −0.009 / 0 | −0.009 / 0 | 0 / 0 |
| Finite coverage ≤ 0.90 (absolute) | 0.836 | 0.836 | 0.827 | 0.827 | 0.836 |
| Width (≤ +10 %) | 0 | 0 | −0.8 % | −0.8 % | 0 |
| Open share (≤ +0.05) | 0 | 0 | −0.0004 | −0.0004 | 0 |
| Interval score (≤ +5 %) | 0 | 0 | **+9.0 %** | **+9.0 %** | 0 |

CAND-5 triggered on 10 days in 6 of the 100 R0 wells, none of them an assessment day: it
changed only the daily PHDE bearing estimate there, and no R0 guard metric.

### 3.2 Targets

| Candidate | Target cell and metric | Baseline | Candidate | Paired 95 % (two-sided) |
|---|---|---|---|---|
| CAND-1 | P2 wear MAE vs w_ref | 4.00 pp | 0.85 pp | — |
| CAND-2 | P2 wear MAE vs w_ref | 4.00 pp | 0.84 pp | −3.16 pp [−3.70, −2.63] |
| CAND-3 | B2 finite 80 % coverage | 0.117 | 0.211 | +0.094 [+0.066, +0.122] |
| CAND-4 | P2 wear MAE / B2 finite coverage | as CAND-1 / CAND-3 | | — |
| CAND-5 | B2 finite 80 % coverage | 0.117 | 0.220 | +0.103 [+0.075, +0.133] |

Other cells (descriptive): CAND-2 lowers wear MAE in W2 (6.60 → 2.94 pp) and N2 (7.37 →
3.59 pp), leaves F2 and H3 unchanged (±0.01 pp), and lowers P2 false-alert wells 0.51 → 0.42.
CAND-5 changes only B2 (lower-quantile exceedance 0.176 → 0.163, interval score 283.6 → 261.6).
Neither changes availability in any cell. B2 finite coverage stays far below the nominal 0.80
with every candidate: CAND-5 is a partial correction of the bearing growth underestimate, not
a fix.

### 3.3 Selection (section 10.2)

| Candidate | Target meets margin | Guards (point) | Availability | **Selected** |
|---|---|---|---|---|
| CAND-1 | yes | **fails** false-alert wells | equal | **No** |
| CAND-2 | yes | pass | equal | **Yes** |
| CAND-3 | yes | **fails** interval score | equal | **No** |
| CAND-4 | yes | **fails** false-alert wells and interval score | equal | **No** |
| CAND-5 | yes | pass | equal | **Yes** |

So k_c = 2, and each improvement bound is one-sided at level 1 − 0.05/2 = 0.975.

## 4. Draft candidate addendum (to be frozen before any execution request)

| Field | CAND-2 | CAND-5 |
|---|---|---|
| Commit | the merge commit of this PR (fixed in the freeze record) | same |
| Configuration | `CANDIDATES["CAND-2"]`: commissioning_offset = intercept, days 2–29, offset_z = 3 | `CANDIDATES["CAND-5"]`: bearing_acceleration, accel_method = curvature, accel_z = 3, accel_min_points = 7 |
| Base arm | A-def | A-def |
| Target cell | P2 | B2 |
| Target metric | PHDE wear MAE vs w_ref (pp), joint availability | PHDE finite 80 % interval coverage, joint availability |
| Direction | decrease | increase |
| **Margin** (owner-confirmed) | 1.0 pp (upper 97.5 % bound below −1.0 pp) | 0.03 (lower 97.5 % bound above +0.03) |
| Guards | section 10.5 on R0, unchanged | section 10.5 on R0, unchanged |
| Addendum cells | none | none |

Margin rationale: 1.0 pp is a quarter of the P2 baseline error and about six
times the R0 wear MAE; 0.03 equals the registered under-coverage guard margin. On the
selection block the bounds were −2.63 pp and +0.075. The owner confirmed both margins and
the guard readings in points 2 and 3 below on 2026-12-15 21:28Z (decision card). They take
effect only in the frozen addendum.

## 5. Owner points (confirmed 2026-12-15 21:28Z)

1. **Margins** in section 4: confirmed as proposed.
2. **Over-coverage guard.** Section 10.5 reads "finite coverage ≤ 0.90" as an absolute limit.
   On the 50-well design block the R0 baseline itself was 0.919, so any candidate that leaves
   RUL unchanged (CAND-2) would fail it there; on the 100-well selection block the baseline is
   0.836 and every candidate passes. Applied literally (confirmed; it cannot be loosened). It is recorded here because the PC-G4 baseline could exceed 0.90
   by chance.
3. **Lower-quantile guard reference.** Section 10.5 uses |exceedance − 0.10|; section 7.3 says
   the reference value is the mean of m10. 0.10 is applied as written (confirmed); the m10
   version is reported alongside and gives the same selection verdicts.
4. **Still to build before an execution request:** the PC-G4 decision code (paired contrasts
   with joint availability, section 10.4 decisions, section 10.6 missing-prediction
   sensitivity, Newcombe interval for false-alert wells), its independent recompute, the
   freeze addendum and an execution-readiness record. KEY-G4 stays sealed until a separate
   approval.

## 6. Evidence

- Code and tests: `src/pumpguard/phasec/candidates.py`, `harness.py` (`candidate=`),
  `evaluation.py` (arm "A-def+CAND-k"), `tests/test_phasec_candidates.py`.
- Development outputs: `docs/results/phase-c/pc-g4-dev/` (selection-block analysis summary,
  R0 guard table, target bootstrap). The raw development wells (about 175 MB) are kept outside
  the repository.
