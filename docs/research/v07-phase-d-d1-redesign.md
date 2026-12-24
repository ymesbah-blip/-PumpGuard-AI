# v0.7 Phase D: D1 redesign, stopped at the design stage

Status: **closed, not viable on the design set** (D-62, owner decision 2026-12-19 22:17Z).
Synthetic E1/E2, development wells only. The development selection set (wells 500–999) was
**not opened**. No planning well, D-M4 realisation, KEY-D, reserved evaluation well or
registered run was used. Defaults, registrations, frozen results and tags are unchanged.

> **Clarification, 2026-12-23 (wording only; no result changes).** "Not opened" and "unopened" in
> this record mean that no D1 selection pass was performed on development wells 500–999. They do
> not mean that the wells were never seen: 300 of the 500 IDs (500–599 and 700–899) had been
> generated and inspected under PC-G4, as section A1 documents. Section A1 also says that no use of
> IDs 600–699 and 900–999 was found. It missed two unit tests (`tests/test_phasec_truthgen.py`,
> since PC-G1) that draw the well parameters of all IDs 0–999 in R0 and P2 to check their
> distribution, without readings, events or estimates. These wells must not be described as
> independent, previously unseen validation data. The original wording is kept below.

## Outcome

- The owner accepted a prospective D1 redesign after PD-G0b failed (D-60): development wells
  0–499 for design, 500–999 for one frozen selection pass, at most three candidates.
- Three candidates were built and tested (C1 out-of-sample forecast-skill weights, C2 BASE's
  own particles as the F-exp component, C3 both). **None passes the unchanged §7.1 D1 guards
  on the design set** (section B2).
- A supported interpretation, not an established causal finding, is onset selection bias in
  the observed damage series (section B3). In an exploratory check (wells 0–124, point
  estimates only, no bootstrap bounds), a post-onset burn-in removed most of the coverage loss,
  but the interval score stayed about 20 % worse than BASE, against a +5 % guard.
- The owner chose to stop D1 here and keep the selection set unopened, so a future,
  differently motivated proposal can still use it. No candidate was frozen and no selection
  pass was run. The candidate code stays opt-in (`D1Variant`; `FROZEN_VARIANT` reproduces
  Freeze 1b exactly, tested) and changes no default.

Evidence: [`../results/phase-d/d1-redesign/`](../results/phase-d/d1-redesign/)
(`select_design.json` = guard results on the design set; `design_diagnosis.json`;
`archive_SHA256SUMS.txt` = hashes of the raw records and scripts kept in the owner-controlled
project store).

# Part A. Exposure audit and design-set diagnosis

## A1. Exposure audit of development wells 500–999

| IDs | Earlier use | Cells | Inspected? |
|---|---|---|---|
| 500–599 | PC-G4 selection block (CAND-1 to 5 selected on it) | R0, P2, W2, F2, N2, H3, B2 | **yes**: BASE (PHDE) and candidate outcomes, including B2 RUL coverage |
| 700–799 | PC-G4 readiness trial dry run | the same 7 cells | **yes**: decisions and guards |
| 800–899 | PC-G4 readiness final dry run | the same 7 cells | **yes** |
| 600–699, 900–999 | no use found in the repository, the scripts or the project records | – | no record of inspection |
| B3, IDs 500–999 | B3 is not a PC-G4 cell; no use found | – | no record of inspection |
| Phase D so far | development wells 0–11, 100–139, and B2 wells 2 and 8 in tests | – | all in the design set |

**Label:** wells 500–999 are a **development selection set**, not independent held-out
validation. 300 of the 500 IDs were inspected in R0 and B2 under PC-G4. Results on this set
will be reported under that label. The D1 model was never run on them.

## A2. Design-set diagnosis (wells 0–499; R0, B2, B3; Freeze 1b D1-C vs BASE)

All 1,500 wells were valid. About 2,370 D1-eligible assessments per cell, all with an
observed outcome. Of the 13,400 assessments per cell, 11,000 were ineligible because the
bearing trend was not yet detected; there D1 equals BASE.

**D-a. Where D1's intervals go wrong (eligible assessments):**

| Cell | Outcome below q10 / inside / above q90, BASE | Same, D1-C | Median Δq10 / Δq90 (days) |
|---|---|---|---|
| R0 | 189 / 2,056 / 144 | 262 / 1,596 / **531** | −4 / 0 |
| B3 | 219 / 2,030 / 115 | 272 / 1,567 / **525** | −4 / 0 |
| B2 | **2,031** / 356 / 1 | 701 / 1,525 / 162 | −21 / −9 |

In R0 and B3, D1 mainly adds **"failure later than q90"** misses: it expects failure too early.
In B2, D1 removes most of BASE's "failure earlier than q10" misses.

**D-b. The forms driving the width and the misses (jointly finite assessments):**

| Cell | Dominant form | n | D1 / BASE width ratio | D1 coverage | BASE coverage |
|---|---|---|---|---|---|
| R0 | F-exp | 1,143 | 1.23 | 0.777 | 0.877 |
| R0 | **F-quad** | 710 | 2.00 | **0.473** | 0.846 |
| R0 | F-pow | 221 | 2.90 | 0.602 | 0.774 |
| B3 | F-exp | 1,103 | 1.25 | 0.765 | 0.869 |
| B3 | **F-quad** | 730 | 2.00 | **0.490** | 0.844 |
| B3 | F-pow | 223 | 3.00 | 0.601 | 0.812 |
| B2 | F-exp | 574 | 0.99 | 0.404 | 0.120 |
| B2 | F-quad | 358 | 2.00 | 0.749 | 0.017 |
| B2 | F-pow | 780 | 2.23 | 0.824 | 0.001 |

**D-d. AICc weights grow on the flexible forms as the series lengthens, even in R0 and B3:**

| Cell | Short series (7–39 obs): weight F-quad / F-pow | Long series (≥ 75 obs): F-quad / F-pow |
|---|---|---|
| R0 | 0.12 / 0.06 | 0.45 / 0.30 |
| B3 | 0.12 / 0.06 | 0.45 / 0.31 |
| B2 | 0.13 / 0.04 | 0.33 / 0.59 |

The in-sample fit therefore prefers accelerating forms where the truth does not accelerate
the way they extrapolate. AICc measures in-sample fit, not forecast skill.

**D-c. Parameter sampling and singularity draws are minor:**
- 3 % of eligible assessments have any day-0 particle, with a mean share of 0.5 %.
- Clipped draws total 162–511 per cell over about 700,000 particles.

Even where F-exp dominates, D1 covers less than BASE (0.77 against 0.88). D1's own F-exp
fit and particle spread differ from the engine's growth model. This argues for keeping
BASE's forecast in the mixture.

## A3. What this implies for the candidates (to be fixed in the protocol)

- **R1 (forecast-skill weights)** targets the main failure. Weight forms by causal
  out-of-sample predictive score instead of AICc.
- **R2 (BASE in the mixture)** targets the F-exp shortfall and gives automatic shrinkage to
  BASE.
- **R3 (F-pow sampling)** targets a minor issue (D-c). It is dropped as a stand-alone
  candidate and kept, if at all, only inside another candidate.

# Part B. Candidates on the design set

## B1. Candidates (accepted directions R1 and R2)

| ID | Weights | F-exp component | Code |
|---|---|---|---|
| C1 | out-of-sample predictive score (first ⌈2n/3⌉ observations fitted, the rest scored), AICc fallback | D1's own F-exp fit | `D1Variant("C1", "validation", False)` |
| C2 | AICc (as frozen) | BASE's own particles (the engine's model) | `D1Variant("C2", "aicc", True)` |
| C3 | out-of-sample score | BASE's particles | `D1Variant("C3", "validation", True)` |

**Tests:** `tests/test_phased_d1_redesign.py`, 11 pass. They cover:
- validation scores against an independent computation (rel 1e-10);
- the AICc fallback;
- softmax weights;
- frozen-variant identity;
- daily outputs and ineligible assessments identical to BASE;
- **C2 with every particle on F-exp is byte-identical to BASE**;
- causal prefix.

## B2. Design-set result (wells 0–499, 1,500 valid wells)

The registered §7.1 guards were applied with unchanged thresholds: well-cluster bootstrap,
B = 2,000, seed 20261225. Each cell shows the **point estimate** on the design set, then in
brackets the **one-sided 95 % bootstrap bound** that the guard is decided on (lower bound for
"≥" guards, upper bound for "≤" guards). The B2 benefit condition is decided on the point
estimate only. All numbers are read from the archived `select_design.json`; nothing was rerun.

| Guard (bound used; threshold) | D1 frozen | C1 | C2 | C3 |
|---|---|---|---|---|
| B2 Δ finite coverage, point only (≥ +0.10) | +0.569 | +0.127 | +0.576 | +0.118 |
| R0 Δ finite coverage: point (lower; ≥ −0.03) | −0.189 (−0.212) ✗ | −0.321 (−0.346) ✗ | −0.148 (−0.168) ✗ | −0.094 (−0.107) ✗ |
| B3 Δ finite coverage: point (lower; ≥ −0.03) | −0.192 (−0.214) ✗ | −0.342 (−0.369) ✗ | −0.145 (−0.164) ✗ | −0.098 (−0.111) ✗ |
| R0 IS ratio − 1: point (upper; ≤ +0.05) | +1.005 (+1.149) ✗ | +0.996 (+1.142) ✗ | +0.598 (+0.690) ✗ | +0.308 (+0.372) ✗ |
| B3 IS ratio − 1: point (upper; ≤ +0.05) | +0.997 (+1.141) ✗ | +1.012 (+1.157) ✗ | +0.553 (+0.636) ✗ | +0.300 (+0.359) ✗ |
| B2 IS ratio − 1: point (upper; ≤ +0.05) | −0.354 (−0.326) ✓ | +0.237 (+0.275) ✗ | −0.508 (−0.489) ✓ | −0.170 (−0.157) ✓ |
| R0 width ratio: point (upper; ≤ 1.25) | 1.830 (1.891) ✗ | 1.055 (1.083) ✓ | 1.691 (1.718) ✗ | 1.123 (1.143) ✓ |
| B2 width ratio: point (upper; ≤ 1.25) | 1.772 (1.820) ✗ | 0.944 (0.960) ✓ | 1.729 (1.762) ✗ | 1.000 (1.000) ✓ |
| B3 width ratio: point (upper; ≤ 1.25) | 1.840 (1.892) ✗ | 1.047 (1.090) ✓ | 1.702 (1.745) ✗ | 1.112 (1.154) ✓ |
| Other guards (open coverage, q10, finite share, availability, over-coverage), on their registered bounds | pass | pass | pass | pass |

**No candidate is eligible.** C3 is closest: its widths pass, but its R0/B3 Δ finite coverage
(points −0.094/−0.098, lower bounds −0.107/−0.111) and its R0/B3 interval score (points
+0.31/+0.30, upper bounds +0.37/+0.36) fail.

## B3. Interpretation: onset selection bias in the observed damage series (supported, not established)

R0 is D-M1, so true log damage is exactly linear after onset. Yet the flexible forms gain
weight there (diagnosis D-d). Comparing the engine's damage observations with the truth on
development wells points to one explanation:

- The first observations after the detected onset are noisy, near the detection floor, and
  biased upward, because detection is triggered by high readings.
- In log space this bends the early series and makes it look accelerating.

Excluding the first days after onset is consistent with this explanation. This check is
**exploratory**: design wells 0–124 only, point estimates only (no bootstrap bounds), variants
chosen after seeing the design-set result, and no other explanation was formally excluded.
It is therefore a supported interpretation, not an established causal finding:

| Variant | R0 Δ fin. cov. | B3 Δ fin. cov. | R0 / B3 IS − 1 | Width | B2 Δ fin. cov. |
|---|---|---|---|---|---|
| C3 | −0.101 | −0.108 | +0.23 / +0.24 | 1.10 | +0.093 |
| C3 + 14-day burn-in | −0.070 | −0.072 | +0.34 / +0.33 | 1.10 | +0.172 |
| C3 + 28-day burn-in | −0.023 | −0.030 | +0.21 / +0.20 | 1.02 | +0.226 |
| C2 + 28-day burn-in | −0.027 | −0.017 | +0.42 / +0.36 | 1.62 | +0.575 |

On these point estimates the 28-day burn-in removes most of the coverage loss, but the
interval score stays about 20 % worse than BASE, well above the +0.05 guard. No variant
reaches every guard threshold even on point estimates, so no bound would pass either.

## B4. Options put to the owner

1. **Stop D1 at the design stage (recommended).** Record "not viable on the design set". Keep
   the selection set unopened, so a future, differently motivated proposal could still use
   it. The interpretation (onset selection bias in the observed damage series) is a hypothesis
   for any later bearing-RUL work to test prospectively.
2. **One further bounded design iteration.** Look at the burn-in variants and the source of
   the interval-score gap, then freeze at most three candidates and run the single
   selection pass. On present evidence this likely ends "not viable".
3. **Freeze C3, C3 + 28-day burn-in and C2 + 28-day burn-in now** and run the selection pass to
   get a formal outcome. This uses up the selection set to confirm what the design set
   already shows.

**Owner decision (2026-12-19 22:17Z): option 1, stop D1 at the design stage** (D-62). Stop and
merge confirmed 2026-12-20 12:39Z, with the point-estimate/bound distinction and the
interpretation wording above as conditions.
