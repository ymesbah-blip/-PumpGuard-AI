# Review findings, December 2026: what is verified and what is a hypothesis

Date: 2026-12-09. Scope: the additional review findings the owner listed for integration into the
roadmap and decision register, except the data-licence NOTICE (D-15), which is handled
separately. Each finding is classified as:

- **Verified**: checked against a committed file, the code, or a computation shown here.
- **Reported**: stated in a committed report from an earlier run, but the underlying data
  (feature table, raw files) is not in the repository, so it was not re-derived here.
- **Hypothesis**: a possible explanation or improvement that has not been tested.

Nothing here was run on real Paderborn data. No sample was removed, no label changed and no
evaluation condition altered. The frozen amendment 2 (v0.5) and its config are untouched; their
SHA-256 values still equal the freeze record (`34fc3dd2…` and `1d638e67…`), and
`scripts/protocol/check_amendment2.py` reports 99 passed, 0 failed.

Decision-register entries D-19 to D-26 carry the proposals below. **The owner decided all eight on
2026-12-10**, D-24 to D-26 with conditions; the register holds the binding wording. This file keeps
the evidence as it stood on 2026-12-09.

---

## 1. High kurtosis in healthy bearings K001–K003 (D-19)

**Reported.** `docs/results/paderborn-real3/README.md` (v0.4 run, 2026-11-21) states that
K001–K003 have median kurtosis 15–17, above every damaged `real3` bearing (highest KI18, 10.0).
The per-bearing kurtosis values are not in `benchmark_results.json`, and the feature table is
not committed (derived from CC BY-NC data), so the numbers were not re-derived here.

**Verified consequences** (from `benchmark_results.json`, detection, per-bearing accuracy on
unseen bearings):

| Model | K001 | K002 | K003 | K004 | K005 |
|---|---|---|---|---|---|
| `single_feature_threshold` (`spectral_centroid_hz`) | 1.00 | 1.00 | 1.00 | 0.24 | 0.39 |
| `envelope_rule` | 0.75 | 0.26 | 0.75 | 0.72 | 0.69 |
| `logistic_regression` | 1.00 | 0.00 | 1.00 | 0.93 | 0.61 |
| `random_forest` | 1.00 | 0.07 | 1.00 | 0.71 | 0.14 |

So K001 and K003 are not "hard" for every model; K002 is the bearing most models miss. The
healthy class is heterogeneous between bearings, which is the reason evaluation is by bearing
(D-01).

**Verified design interaction.** In the `artificial_to_real` task defined in
`pumpguard.datasets.paderborn.TASKS`, the healthy **training** bearings are exactly K001–K003 and
the healthy **test** bearings are K004–K006. A transfer result on that task would therefore mix
the artificial-to-real damage shift with a healthy-bearing shift (see section 9).

**Verified interaction with v0.5 (frozen).** V2 (secondary, RQ3) selects the band with the
largest median spectral kurtosis over the training bearings of each fold, with no labels. Healthy
bearings with impulsive content take part in that median. This does not change the primary
hypothesis H1 (V1 vs C0, envelope peak ratio), and the protocol is not changed.

**Hypotheses, untested:** (a) different run-in history or operating hours of the healthy
bearings (to check in each bearing's fact sheet, shipped inside its archive); (b) sparse
electrical or acquisition spikes in the vibration channel, to which kurtosis is very sensitive;
(c) mounting or measurement-campaign differences; (d) genuine surface features of new bearings.

**Proposal.** Keep all bearings and labels. In the v0.5 report, state that V2's band can be
influenced by impulsive healthy bearings. After G6, a descriptive (non-confirmatory) check:
fact-sheet run-in data for K001–K006, and per-bearing kurtosis and spike counts re-derived from
the files. No exclusion of K001–K003 from any evaluation.

## 2. Performance degradation at 900 rpm (D-20)

**Verified** from `benchmark_results.json` (`per_condition`, detection balanced accuracy):

| Model | 900 rpm (`N09_M07_F10`) | 1 500 rpm (three conditions) |
|---|---|---|
| `envelope_rule` | 0.469 | 0.762–0.771 |
| `single_feature_threshold` | 0.671 | 0.786–0.810 |
| `logistic_regression` | **0.753** | 0.721–0.751 |
| `random_forest` | 0.616 | 0.690–0.758 |

Diagnosis, `envelope_rule`: 0.418 at 900 rpm against 0.603–0.669 at 1 500 rpm.

The degradation is **specific to the threshold-based rules**, not a property of the data:
logistic regression is no worse at 900 rpm. These values have no per-condition interval, so the
differences between 1 500 rpm conditions are not interpretable.

**Already addressed.** This finding is the motivation of amendment 2 (section 2); its competing
explanations (threshold shared across speeds, shaft harmonics within 0.81 Hz of BPFO/BPFI, lower
impact energy) are pre-registered there, with arm C0 separating the threshold effect.

**Proposal.** No new work before G6. Any further 900 rpm change waits for the v0.5 result and
amendment 3 (U7, D-12).

## 3. Measured-speed-based feature extraction (D-21)

**Verified: already implemented.** `read_measurement` (`src/pumpguard/datasets/paderborn.py`,
`use_measured_speed=True` by default) uses the median of the 4 kHz `speed` channel when it lies
within ±20 % of the nominal setting and records `rpm_source`. Tests cover both paths
(`tests/test_paderborn.py`). In the committed v0.4 provenance `speed_notes` is empty, so no
`real3` file fell back to the nominal speed (the results README states the same: measured speed
for all 1 196 files).

**Limitation (verified from the code):** one speed per file (median over 4 s), applied to all
of its segments. Amendment 2 records 899.3–900.2 rpm at 900 rpm; the dataset card records
1 499–1 501 rpm inside one 1 500 rpm file (KA04).

**Proposal.** No change for Paderborn. Recording per-file speed minimum and maximum in the
provenance would be useful, but it touches the pipeline that G3 must reproduce, so it waits
until after G6.

## 4. Order-tracking improvements (D-22)

**Hypothesis, with a computed upper bound on its benefit for Paderborn.** Order tracking
(resampling to constant shaft angle) removes smearing caused by speed variation within a
record. For the 6203 geometry (BPFO = 3.0543 f_r, BPFI = 4.9457 f_r):

| Case | Speed spread | Shift of f_r | Shift of BPFO | Shift of BPFI |
|---|---|---|---|---|
| 900 rpm, across files (amendment 2) | 0.9 rpm | 0.015 Hz | 0.046 Hz | 0.074 Hz |
| 1 500 rpm, inside one file (KA04) | 2 rpm | 0.033 Hz | 0.10 Hz | 0.16 Hz |

The envelope spectrum of a 1 s segment has 1 Hz resolution and the peak window is ±3 Hz, so
these shifts are about 6 to 20 times smaller than one bin. Expected benefit on steady Paderborn conditions
is therefore small. Order tracking also does **not** separate BPFO/BPFI from the 3× and 5×
shaft harmonics (0.054 f_r apart): that needs longer records (amendment 3, U7).

**Proposal.** No Paderborn amendment for order tracking. Keep it as a requirement for
variable-speed machines (VSD-driven pumps, ESPs), in the long-term list.

## 5. Multiple damage in KI04 and KI14 (D-23)

**Verified** from the fact sheets (dataset card, 2026-11-21 check): inner-ring fatigue pitting
**and** plastic deformation on the outer ring ("damage combination: M"). Both keep the label
`inner`, as in the publication. Amendment 2 records the consequence: detection is unaffected,
diagnosis (RQ5) is.

**Verified per-bearing diagnosis accuracy** (fraction of segments called `inner`, unseen
bearings):

| Model | KI04 | KI14 | KI16 | KI18 | KI21 |
|---|---|---|---|---|---|
| `envelope_rule` | 0.53 | 0.33 | 0.21 | 0.98 | 0.51 |
| `nearest_centroid` | 0.75 | 0.27 | 0.40 | 1.00 | 0.48 |
| `logistic_regression` | 0.61 | 0.43 | 0.24 | 1.00 | 0.51 |

KI14 is poorly diagnosed, but so is KI16, whose fact sheet lists only inner-ring damage, and
KI21 is near 0.5. The secondary outer-ring damage is a plausible contributor for KI14, **not** a
sufficient explanation of the inner-to-outer confusion.

**Proposal.** Keep the labels. Flag KI04 and KI14 in every per-bearing table. Any analysis that
treats them differently (for example, counting `outer` as acceptable for them) must be
pre-registered, reported next to the primary result and never replace it.

## 6. Undocumented anti-alias filtering, U8 (D-24, extends D-11)

**Verified as an open documentation gap.** Amendment 2 (sections 5, 6, 15) documents only the
charge amplifier's 30 kHz 2nd-order low-pass; the acquisition system's anti-alias filter is not
documented, so the claim that switching harmonics above 32 kHz alias onto 16 kHz is
conditional. A web search on 2026-12-09 found no public statement of the acquisition filter;
the KAt "test rig and measurement equipment" page was not read (fetch limit), so this remains
unresolved rather than confirmed absent.

**Proposal.** (1) The owner asks the KAt-DataCenter authors which acquisition hardware and
anti-alias filter were used (an outbound message, so the owner's decision). (2) After G6, a
label-free descriptive check of the vibration spectrum's roll-off between 25 and 32 kHz on
healthy files. Until then the frozen 16 kHz band exclusion stays as it is.

## 7. Cross-platform Python dataset download tooling (D-25)

**Verified gap.** Only `scripts/paderborn/fetch_real3.ps1` (Windows PowerShell, `real3` only)
downloaded archives. The Python package could verify archives but not fetch them.

**Done (merged in PR #17, `fc9cfeb`).** `pumpguard.datasets.paderborn_fetch.download_archives` and
`pumpguard paderborn fetch DEST --task T`: downloads any task's archives from the Zenodo mirror,
resumes partial files with HTTP range requests, retries, keeps an archive only when size and
MD5 match the pinned manifest, and records SHA-256 (PR #12 follow-up F1). 10 tests with a fake
server cover resume, servers that ignore ranges, corrupt data and network errors. A live
download was **not verified**: the development container's network policy blocks
`zenodo.org`. Extraction is not included (the standard library cannot read RAR; follow-up F2,
safe extraction, stays open).

## 8. Data-licence NOTICE (D-15)

Out of scope here; handled in a separate work item.

## 9. Unfinished `artificial_to_real` experiment (D-26)

**Verified unfinished.** The task is defined in code and tested (`tests/test_paderborn.py`), and
the benchmark protocol lists it, but no result exists in `docs/results/`; protocol question 4
is unanswered.

**Verified facts from the task definition:**

- 28 bearings; 13 are not in `real3` (K006, KA01, KA03, KA05–KA09, KI01, KI03, KI05, KI07, KI08).
  KA08 is missing from the Zenodo mirror, so **12** more archives can be downloaded and the
  artificial outer-race training class has 6 bearings instead of 7.
- Healthy training bearings are K001–K003 and healthy test bearings K004–K006 (see section 1).
- KI04 and KI14 (multiple damage) are in the test set (see section 5).
- The split is this project's definition, not the publication's.

**Proposal.** Run it only under its own pre-registered amendment, after the v0.5 report
(roadmap week 7 or later), so it does not compete with the frozen experiment. That amendment
must fix, before any run: the KA08 gap, the healthy split, the metric and the decision rule.

---

## What this does not establish

None of these findings, and no result on Paderborn, shows that PumpGuard-AI works on centrifugal
pumps or ESPs in the field. Paderborn is one bearing test rig with one bearing type under steady
conditions.
