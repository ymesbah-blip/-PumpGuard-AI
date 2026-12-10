# v0.5: training-only demodulation band selection at 900 rpm (G6 result)

> **Bearing test rig, not a pump.** Lessmeier et al. (2016), KAt-DataCenter, Paderborn
> University, CC BY-NC 4.0 (see `NOTICE`). These results describe bearing-damage signatures on one
> rig at one speed. They say nothing about diagnosing centrifugal pumps or ESPs in the field.

| | |
|---|---|
| **Experiment** | Executed once, as pre-registered (gate G6, 2026-12-10). Experimental completion: **yes** |
| **Primary hypothesis H1** | **Not supported.** Hypothesis acceptance: **no** |
| **Registered conclusion** (amendment 2 §10.3) | **"H1 not supported: no meaningful improvement at the pre-registered criteria."** |

The experiment ran to completion with no deviation from the frozen protocol, and every
registered output exists. Its answer to the primary question is negative under the criteria fixed
before the run. Completing the experiment is not the same as supporting the hypothesis; this
page reports both, and keeps every unfavourable number.

Protocol: [amendment 2](../../protocol/amendment-v0.5-demodulation-band-selection.md) (frozen
2026-11-22), with gate G2 per [amendment 2.1](../../protocol/amendment-v0.5.1-g2-recording-length.md).
Gate records: [G2](G2/README.md), [G3](G3/README.md), [G4/G5 (synthetic)](synthetic/README.md).
Readiness audit before the run: [`g6-readiness.md`](../../research/g6-readiness.md).

## 1. Question and design (unchanged from the protocol)

At 900 rpm (`N09_M07_F10`), the v0.4 envelope rule detected damage on unseen bearings at chance
level (R0, balanced accuracy 0.469). H1: choosing the demodulation band by nested, bearing-wise
cross-validation on training bearings only (**V1**, 35 eligible 2–16 kHz-wide bands between 1 and
27 kHz, none containing the 16 kHz inverter frequency; D0 kept unless a band beats it by δ = 0.05)
detects damage on unseen bearings better than the same rule with the v0.4 default band
**D0 = 6.4–25.6 kHz** and the same 900 rpm threshold fitting (**C0**). 15 bearings (5 healthy,
5 outer-race, 5 inner-race), 1 196 one-second segments, 5 outer folds equal to v0.4's.

H1 is supported only if **P1** (S1 lower bound of BA(V1) > BA(C0)), **P3** (S2 lower bound of
ΔBA > 0) and **P2** (S3 permutation p ≤ 0.05) all hold.

## 2. Run provenance

| Item | Value |
|---|---|
| Executed by | Project owner, Windows 11, Python 3.12.10 (NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.2) |
| Code | `pumpguard` 0.4.0, commit `5fc3f8d910d4614cf7274815ccba82bd1a473778`, clean tree (no `+dirty`); annotated tag `v0.5-g6-run` → this commit, created 16:19 UTC, before the run |
| Frozen config / amendment | `1d638e67…f9fd` / `34fc3dd2…0f0a`, verified by the code at start (L8) |
| Feature cube | 45 bands × 4 765 segments (all four conditions), SHA-256 `e5678742…324f`; same 1 196 files, 4 765 segments and 4 rejected files as v0.4 (`cube_report.json`) |
| Run log | started 17:16:45 UTC; G3 re-checked on the 45-band cube (pass, R0 exact); arms 17:16:45–17:16:47; permutations 17:17:05–18:33:49; finished 18:33:49 |
| Permutations | 9 999 of 9 999, seed 12345 |
| Deviations recorded | none |
| Reruns | none (this is the only G6 run) |

## 3. Independent audit of the exported results

`scripts/protocol/g6_report.py` recomputes every registered statistic from the exported files
with the frozen code paths (no data, no refitting). Output: [`g6_audit_posthoc.json`](g6_audit_posthoc.json).

| Check | Result |
|---|---|
| BA and S1 interval of V1, C0, R0, V1-45, V2, VG, V1 (δ = 0) from `outer_predictions.csv` | all identical to `results.json` |
| S2 ΔBA and interval recomputed (10 000 replicates, seed 0) | identical; percentile interval of the exported replicates also identical |
| S3 k, p, Clopper–Pearson interval from `permutation_null.csv` | identical (k = 2 005, p = 0.2006) |
| Permutations regenerate folds (L11) | 9 434 distinct fold assignments in 9 999; every fold has 3 bearings |
| Decision table from the recomputed values | identical (P1, P3, P2 all false; "no meaningful improvement") |
| V1 bands re-derived from `inner_scores.csv` (tie-break, δ rule) | identical to `selected_bands.csv` |
| Outer and inner folds bearing-disjoint in every arm's fold record (L2, L4) | yes |
| Outer folds equal v0.4 (L5, G3) | yes |
| R0 per condition equals the frozen v0.4 envelope-rule values | yes, all four conditions exactly |
| R1 recomputed | identical (modal band 1–5 kHz, 4 of 5 folds) |

Not independently verifiable from the exports: the feature values themselves (the cube stays on
the owner's machine, CC BY-NC data). The cube hash, the exact v0.4 reproduction in G3 and the
re-check of G3 inside the run tie it to the v0.4 evidence.

## 4. Primary result

| Arm | Detection BA, unseen bearings | S1 95 % interval |
|---|---|---|
| **V1** (selected band) | **0.584** | [0.440, 0.722] |
| **C0** (D0, 900 rpm threshold) | **0.525** | [0.444, 0.630] |
| R0 (v0.4 rule, frozen reference) | 0.469 | [0.398, 0.531] |

| Criterion | Value | Required | Holds |
|---|---|---|---|
| P1 | S1 lower bound of BA(V1) = 0.440 | > BA(C0) = 0.525 | **no** |
| P3 | ΔBA = **+0.059**, S2 95 % [−0.033, +0.173] | lower bound > 0 | **no** |
| P2 | S3 p = **0.2006** (k = 2 005 of 9 999; CP 95 % for k/N [0.193, 0.209]) | p ≤ 0.05 | **no** |

![Detection balanced accuracy by arm](figures/fig1_ba_by_arm.png)

![S2 paired bootstrap of ΔBA](figures/fig2_s2_delta_ba.png)

![S3 permutation null](figures/fig3_permutation_null.png)

### Why V1 is numerically higher but H1 is not supported

- **The difference is small against the bearing-to-bearing spread.** With 5 bearings per class,
  the paired interval for ΔBA spans about 0.21 and includes 0. The registered test (P3) cannot
  distinguish +0.059 from no effect.
- **It rests on two bearings.** V1 detects all of KA16 (C0: none) and 72 % of KI18 (C0: 15 %).
  On every other damaged bearing, V1 and C0 both miss nearly everything. Removing KA16 alone
  reduces ΔBA to +0.012 (post-hoc table in section 7). A difference carried by one or two of 15
  units is what the bearing-level statistics are designed not to over-read.
- **V1 is not separated from its own null.** Under permuted bearing labels the complete nested
  procedure scores 0.500 on average (SD 0.095); 20 % of permutations reach 0.584 or more. The
  null is wide because 15 bearings in 5 folds of 3 give few distinct outcomes, which also causes
  the spikes in the histogram.
- **Selection is optimistic.** The inner score of the selected band exceeded V1's outer score by
  0.075 on average (inner-to-outer optimism, secondary).

The numerical gain is therefore reported as what it is: a point difference in the expected
direction that the experiment cannot distinguish from chance. It is not evidence for band
selection, and it is not evidence against a small real effect that 15 bearings cannot resolve.

## 5. Selected bands (RQ6, RQ7)

| Arm | Fold 0 | Fold 1 | Fold 2 | Fold 3 | Fold 4 |
|---|---|---|---|---|---|
| V1 | 1–5 kHz | 1–3 kHz | 1–5 kHz | 9–11 kHz | 2–4 kHz |
| V1-45 | same as V1 | | | | |
| V1, δ = 0 | same as V1 | | | | |
| V2 (label-free, max spectral kurtosis) | 23–27 kHz | 23–27 kHz | 21–25 kHz | 23–27 kHz | 21–25 kHz |
| VG (all four conditions) | 2–4 kHz | 1–3 kHz | 2–4 kHz | 2–4 kHz | 1–3 kHz |
| C0, R0 | D0 6.4–25.6 kHz in every fold | | | | |

- **R1 holds:** 4 of 5 folds overlap the modal band 1–5 kHz by at least 50 %. By the protocol,
  R1 matters only together with a supported H1, so **no band is recommended as a new default**
  (amendment §10.3; adopting any band needs a further amendment).
- V1 never fell back to D0, and in no fold did V1-45 choose a band containing 16 kHz (RQ7).
- The inner scores (figure 7) show training information below 5 kHz and around 9–11 kHz, and
  none above about 12 kHz, where every band scores near 0.5. D0 lies mostly in that region.

![Selected bands](figures/fig4_selected_bands.png)

![Inner selection scores](figures/fig7_inner_scores.png)

## 6. Per-bearing results and confusion matrices

| Bearing | Class | Fold | V1 | C0 | R0 | V2 | VG |
|---|---|---|---|---|---|---|---|
| K001 | healthy | 3 | 1.00 | 1.00 | 0.00 | 1.00 | 0.70 |
| K002 | healthy | 4 | 0.68 | 0.86 | 0.00 | 0.62 | 0.65 |
| K003 | healthy | 0 | 0.75 | 0.79 | 0.00 | 0.00 | 0.56 |
| K004 | healthy | 2 | 1.00 | 1.00 | 0.20 | 1.00 | 0.98 |
| K005 | healthy | 1 | 1.00 | 1.00 | 0.19 | 1.00 | 1.00 |
| KA04 | outer | 0 | 0.96 | 0.96 | 0.98 | 0.42 | 0.98 |
| KA15 | outer | 4 | 0.08 | 0.00 | 0.92 | 0.04 | 0.01 |
| KA16 | outer | 1 | **1.00** | **0.00** | 1.00 | 0.00 | 1.00 |
| KA22 | outer | 2 | 0.00 | 0.00 | 0.91 | 0.00 | 0.01 |
| KA30 | outer | 3 | 0.00 | 0.00 | 0.85 | 0.00 | 0.26 |
| KI04 † | inner | 3 | 0.00 | 0.08 | 1.00 | 0.02 | 1.00 |
| KI14 † | inner | 1 | 0.00 | 0.00 | 0.71 | 0.00 | 0.01 |
| KI16 | inner | 2 | 0.02 | 0.01 | 0.69 | 0.00 | 0.40 |
| KI18 | inner | 4 | **0.72** | **0.15** | 1.00 | 0.05 | 1.00 |
| KI21 | inner | 0 | 0.01 | 0.00 | 0.53 | 0.65 | 0.25 |

Segment accuracy of the detection decision on outer-test predictions. † KI04 and KI14 carry
multiple damage (an outer-ring indentation as well) and keep the label `inner` (decision D-23).

![Per-bearing accuracy](figures/fig5_per_bearing.png)

![Confusion matrices](figures/fig6_confusion.png)

Detection confusion at 900 rpm (healthy / damaged rows; predicted healthy, damaged):
V1 [[354, 45], [573, 224]]; C0 [[371, 28], [701, 96]]; R0 [[31, 368], [112, 685]];
VG [[310, 89], [403, 394]].

## 7. Secondary questions (pre-specified, descriptive only)

| Question | Result | Reading |
|---|---|---|
| RQ2: does 900 rpm threshold fitting alone help? (C0 vs R0) | C0 0.525 [0.444, 0.630] vs R0 0.469 | Lower bound 0.444 is not above 0.469: **not met** |
| RQ3: label-free band (V2) vs C0 | V2 0.421 [0.199, 0.581] | Below C0. V2 chose 21–27 kHz, a region with no training detection information (figure 7) |
| RQ4: one band for all conditions (VG) | 900 rpm 0.636; 1 500 rpm 0.603 / 0.828 / 0.620 (v0.4 R0: 0.771 / 0.762 / 0.764); all conditions 0.671 (R0 0.691) | Higher at 900 rpm, lower at two of three 1 500 rpm conditions, lower overall. Descriptive; **not a replacement for H1** |
| RQ5: diagnosis at 900 rpm (3 classes) | V1 0.478 [0.305, 0.664], C0 0.384 [0.298, 0.533] | Descriptive (decision U2) |
| RQ6: stability | R1 holds (1–5 kHz, 4 of 5 folds) | No default recommended because H1 is not supported |
| RQ7: including 16 kHz bands (V1-45) | Identical to V1; no band with 16 kHz selected | Exclusion made no difference here |
| δ = 0 sensitivity | Identical to V1 | The δ rule did not decide any fold |

**On VG.** VG reached the highest point value at 900 rpm (0.636, interval [0.474, 0.784]). It
was a pre-specified secondary arm with no confirmatory role, its interval overlaps C0's and V1's,
and it lowered detection at two of the three 1 500 rpm conditions. It is recorded as a descriptive observation. It is not a
finding that replaces or rescues H1, and no claim is made from it.

**Against the frozen v0.4 baselines at 900 rpm (§10.4):** `single_feature_threshold` 0.671 and
`logistic_regression` 0.753 (learned, context only). V1 (0.584) is below both. v0.5 makes no
claim about beating them.

**D-19 note.** Healthy bearings K001–K003 had high kurtosis in v0.4. V2's label-free band choice
(maximum spectral kurtosis) can be steered by impulsive healthy signals. V2 classified K003 as
damaged in every segment and missed most damage, which is consistent with that concern but does
not prove it.

## 8. Post-hoc analyses (designated after the result was seen; descriptive only)

> **Post hoc.** Everything in this section was chosen after the G6 result was known. It uses
> only the exported predictions and fold records, makes no inferential claim, and changes nothing
> above. Hypotheses raised here need their own registered protocol before they can be tested.

**8.1 False negatives.** V1 missed 573 of 797 damaged segments (outer 235 of 398, inner 338 of
399) while classifying 89 % of healthy segments correctly. The misses are bearing-level, not
scattered: 7 of 10 damaged bearings were missed in ≥ 90 % of segments (KA15, KA22, KA30, KI04,
KI14, KI16, KI21), 2 were detected in ≥ 90 % (KA04, KA16), and KI18 in 72 %. Fitted thresholds on
the envelope-peak ratio were 3.8–5.6 for V1 and 6.5–17.7 for C0 (D0). In other words, the rule
fitted on 12 training bearings places the threshold where it separates the few damaged bearings
with strong envelope peaks; the remaining damaged bearings look like healthy ones on this one
feature. The sharp contrast with R0, which calls 92 % of healthy 900 rpm segments damaged because
its threshold is fitted mostly on 1 500 rpm data, shows that the 900 rpm feature scale differs
from 1 500 rpm. Threshold refitting moves the errors from false alarms to misses without
separating the classes.

**8.2 Candidate explanation (hypothesis, not verified).** At 900 rpm the 6203 defect frequencies
lie 0.81 Hz from shaft harmonics: BPFO 45.81 Hz vs 3 × f_r = 45.00 Hz, BPFI 74.19 Hz vs
5 × f_r = 75.00 Hz (amendment 2 §6; open item U7, decision D-12). With 1 s segments (1 Hz bins)
and a peak window of ±max(3 bins, 2 %), the window around each defect frequency also covers a shaft
harmonic, so healthy and damaged bearings can show similar "defect" peaks. That would cap any
band choice. This is the question reserved for amendment 3 (roadmap week 9). It has not been
tested here, and the feature values needed to check it stay on the owner's machine.

**8.3 Dependence on single bearings (leave one bearing out).** ΔBA without each bearing in turn:
+0.012 without KA16, +0.036 without KI18, +0.054 to +0.076 without any other bearing. The point
estimate depends mainly on KA16.

**8.4 Folds.** Per-fold BA (3 test bearings each) V1 / C0: 0.62 / 0.64, 0.75 / 0.50,
0.51 / 0.50, 0.50 / 0.52, 0.54 / 0.47. Only fold 1 (KA16) shows a clear difference.

**8.5 Segment agreement.** V1 and C0 agree on 989 of 1 196 segments (419 both correct, 570 both
wrong); 159 segments are correct only under V1 and 48 only under C0.

**8.6 Operating-condition dependence.** At 1 500 rpm the v0.4 rule with D0 detects at
0.76–0.77; at 900 rpm, no arm and no band reaches that level. VG's lower-frequency bands helped at
900 rpm and at `N15_M07_F04` but hurt at `N15_M01_F10` and `N15_M07_F10` (figure 8). One band does
not serve all speeds and loads on this rig. That is consistent with speed-dependent impact
energy and spectral content, but it is not tested here.

![Detection by operating condition](figures/fig8_conditions.png)

## 9. Limitations

- **Small sample.** 15 bearings, 5 per class; every interval is wide and the power to detect a
  small improvement is low. A negative result here does not show that band selection cannot help.
- **One rig, one bearing type, one speed for the primary question.** Nothing transfers to pumps,
  ESPs or other machines without new data.
- **One feature family.** The envelope peak-ratio rule with one threshold; nothing is said about
  learned models or other features.
- **S2 holds bands and thresholds fixed** (amendment §15, limitation 9); selection variability is
  shown separately (R1, optimism), not in the ΔBA interval.
- **Undocumented signal chain.** The accelerometer response (U5) and acquisition anti-alias filter
  (U8) are unknown; the email to the KAt researchers (D-24) has not been sent. V2's 21–27 kHz
  choice lies near the 30 kHz charge-amplifier low-pass and the unknown anti-alias region.
- **Labels.** KI04 and KI14 have multiple damage (D-23); labels were kept as registered.
- **Feature values not public.** The audit recomputes every statistic from predictions; the
  features themselves can be checked only on a machine holding the CC BY-NC data.

## 10. What this result does and does not mean

- It **does** show, on this rig, that nested training-only band selection did not produce a
  pre-registered meaningful improvement of the envelope rule at 900 rpm.
- It **does** show that the selection procedure behaved as designed (no leakage, stable region,
  full reproduction of the v0.4 reference).
- It **does not** show that band selection is useless in general, that a 1–5 kHz band is better,
  or that VG should replace anything.
- It **does not** validate or invalidate PumpGuard-AI for pumps, ESPs or industrial diagnosis.

## 11. Files

Original G6 outputs, stored byte for byte as exported by the run (`G6/`):

| File | SHA-256 |
|---|---|
| `results.json` | `4ac2c10cd5e3d342e07e3b6c13b8e703864a414f9a30845e12bf72e021cbf82f` |
| `report.md` | `bd76295874aab04c4227c960cb97344d3692e86cd9f676546d66f48cc86ed52a` |
| `outer_predictions.csv` | `5f3660455f52bba5fafa889f4af2a1f768374444c583458ad23b8d2c43e3ed2b` |
| `inner_scores.csv` | `1bb648f3edaffead3901687fce1b9b7f8c8cba25ffa149d11c25d71c7066ad5c` |
| `selected_bands.csv` | `2db651427a10fa3d8ab6d7fc7ad738fef241f50a2a301563c6deba6d487b3f7e` |
| `s2_replicates.csv` | `4b33d672a70e358423f814d90e50d7ccfa13ca74cbb7b58e55e8b0b63c642192` |
| `permutation_null.csv` | `5c38a2185c9a7286d95cfb1f60e154bd4c82e0363f3eef38e30d4f8a4e094fab` |
| `cube_report.json` | `14fc321ee0e14629be3e7cc9f57228ffc2ac8d6e1772fc9e9ef65997beb5f1f5` |

Archive received from the owner: `g6_results.zip`, SHA-256
`b53c87a10377d27f15c731759c60261774f63128466d107c22458116aa09d24f`.
Derived here (regenerate with `python scripts/protocol/g6_report.py`): `figures/`,
`g6_audit_posthoc.json`. The 45-band cube is not committed (CC BY-NC data).
