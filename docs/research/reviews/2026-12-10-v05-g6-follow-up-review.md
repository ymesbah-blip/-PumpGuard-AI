# Follow-up review: corrections to the v0.5 G6 report (PR #29, tag v0.5.0)

**Reviewer:** fresh independent Claude review thread (no part in developing PumpGuard-AI, and not the author of the first G6 review)
**Date:** 2026-12-10
**Scope:** public repository only. PR #29, merged as `f7971e5`; annotated tag `v0.5.0` points to `f7971e5`, which is current `main`. I read the first review (`docs/research/reviews/2026-12-10-v05-g6-independent-review.md`), the results README (especially §12), D-32, `docs/protocol/README.md`, `docs/releases/v0.5.0.md`, CHANGELOG [0.5.0], both new scripts with their tests, frozen amendment 2 §9.4 and §10.1, the cube builder and feature code in `pumpguard.bandselect`, `release.yml` and `ci.yml`.
**Read-only:** I changed nothing in the repository, did not rerun G6, and did not change any method.

---

## Verdict: **Accept with minor revisions**

The corrections resolve every Major finding of the first review that can be resolved in documentation (M1 and M2). The report no longer says anything about compliance that is false. The two new scripts are read-only, refit nothing, and cannot change any G6 number. Every G6 number I recomputed is unchanged.

What is still open is either already known (macOS CI on the tag, M3; the two scripts have not run on real data) or a small wording problem in the new text. None of it touches the registered conclusion, "H1 not supported".

**v0.5.0 should not be published yet.** M3 is still open: on `f7971e5` the macOS job was cancelled in the push run, and it is still *queued* in the `workflow_dispatch` run on `v0.5.0` (run 48646069040).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | none |
| Major | 0 | none (M3 from the first review is still open, see section 2) |
| Minor | 5 | N1 to N5 |
| Recommendations | 6 | NR1 to NR6 |

---

## 1. What I verified

| Check | Result |
|---|---|
| G6 exports unchanged | `git diff dae305d v0.5.0` on `G6/`: nothing changed. The SHA-256 values of all eight files match README §11 |
| Frozen protocol unchanged | No diff on `docs/protocol/amendment-v0.5*` |
| Code under test unchanged | `git diff 5fc3f8d v0.5.0 -- src` changes only `_version.py`. This confirms the release-notes claim |
| Headline numbers | Recomputed from `outer_predictions.csv` (900 rpm): V1 BA 0.584, sensitivity 0.281, specificity 0.887. C0 0.525, 0.120, 0.930. VG 0.636, 0.494, 0.777. R0 0.469, 0.859, 0.078. All match |
| KA16 / KI18 leave-out | ΔBA without KA16 +0.0122, without KI18 +0.0359, without both −0.0197. Matches §8.3 and §4 |
| Bearing-level view (§8.2a) | Majority vote: V1 detects KA04, KA16 and KI18; C0 detects KA04 only; all healthy bearings are cleared in both arms. Two discordant bearings, both favouring V1. Exact one-sided p = 0.5² = 0.25. Correct |
| Minimum detectable effect arithmetic | P1 needs BA(V1) − 0.144 > 0.525, so BA(V1) ≳ 0.669. P2 needs BA(V1) ≳ 0.659 (null 95th percentile). P3 needs ΔBA ≳ 0.092. P1 is the binding criterion, so ΔBA ≈ +0.14. The arithmetic is correct (see N1 on what it means) |
| C0 fold thresholds (§4 table) | 6.52 / 17.74 / 6.95 / 8.13 / 6.92, as in `selected_bands.csv` |
| Tests | Fresh venv, Python 3.13: `tests/test_protocol_scripts.py` 2 passed; full suite 418 passed, 10 skipped, 0 failed |
| CI on `f7971e5` | Linux py3.10 to py3.13, Windows, lint/type-check, wheel, no-[ml], Playwright: **success**. macOS: **cancelled** (push run), **queued** (dispatch run on tag `v0.5.0`) |

---

## 2. Status of each first-review finding

| ID | Status | Evidence / remaining gap |
|---|---|---|
| **M1** §9.4 missing; false compliance claim | **Resolved** (disclosure and claims). Output still pending | D-32 recorded. The false "no deviation … every registered output exists" sentence is corrected in the results README, in its provenance table (separate "deviations found afterwards" row), in D-30, in `docs/protocol/README.md`, the release notes, the CHANGELOG and the top-level README. `diagnostic_94.py` implements §9.4 faithfully (section 3). This meets the first review's own fix ("either compute §9.4 now … or state plainly that it was not produced"). The output itself does not exist yet |
| **M2** KA16 gain may come from C0's fold-1 threshold | **Resolved** (documentation). Descriptive check pending | Per-fold thresholds table, the alternative mechanism (marked "not verified"), and the note that S2 does not include this variability, all in §4. The same caution is in the release notes and the README. `c0_threshold_check.py` implements the requested descriptive check (section 3) |
| **M3** macOS CI not green | **Open** (known) | See N4: the gate is manual, not enforced by `release.yml` before publication |
| m1 "independent audit" | Resolved | §3 renamed "Recomputation audit" and explains why it is not independent |
| m2 S1 unstratified | Resolved | §9 |
| m3 S2 with 5 clusters | Resolved | §4 note and §9 |
| m4 BA hides false negatives | Resolved | Sensitivity and specificity in the README header, §4, top-level README, ROADMAP, CHANGELOG and release notes |
| m5 "no leakage" wording | Resolved | §10 now says what was checked and on what data |
| m6 first G2 output not archived | **Open** (disclosed) | The G2 README says the file has not been uploaded; the release notes say "described but not yet archived". Acceptable as a disclosed gap |
| m7 version labels | Resolved | Release notes and CHANGELOG state `5fc3f8d` = `pumpguard 0.4.0`, and that `src/` differs only in version. Verified |
| m8 "not yet executed" | Resolved | `docs/protocol/README.md`, which is not hashed |
| R1 run §9.4 before release | **Partly** | The script exists but has not run. The release notes say its output "will be added unchanged when available" (see NR1) |
| R2 minimum detectable effect | Resolved, with a wording issue | See N1 |
| R3 bearing-level reporting | Resolved, with a wording issue | See N2 |
| R4 "Reproduce G6" | Resolved | §13 lists the commands (they match the CLI; `--task` defaults to `real3`), the expected cube hash and a tolerance fallback |
| R5 release hygiene | **Partly** | The tag equals `main` after the fixes, and the notes lead with the negative result. No DOI yet, and `CITATION.cff` has no `date-released` (NR5) |
| R6 amendment 3 priority | Resolved (planned) | ROADMAP and 12-week roadmap: "kept in parallel with v0.6, not displaced" |
| R7 U5 / U8 | **Partly** | On the roadmap. The D-24 email has still not been sent (§9 says so) |
| R8 public Phase A definition | **Open** (acknowledged) | The 12-week roadmap and the progress report say Phase A "needs a public definition first". None is in the repository yet. This does not block the release, but it is a precondition for starting Phase A |

---

## 3. The two scripts (question 2)

### `scripts/protocol/diagnostic_94.py`: faithful to amendment 2 §9.4

What §9.4 asks for, and what the script does:

- **900 rpm only:** yes, `N09_M07_F10`.
- **Amplitude at exact 3× and 5× f_r next to the BPFO and BPFI peak values:** yes, `h3_norm` and `h5_norm`. Each is reported alongside two values: `*_exact_norm` (bin nearest the defect frequency) and `*_rule_peak_norm` (the rule's own window peak).
- **By class:** yes, in `summary` and in `per_bearing`.
- **D0 and each selected band:** yes. It takes D0 plus every distinct band any arm selected (V1, V1-45, V2, VG), which is a superset of what §9.4 asks for.
- **Full 4 s records at 0.25 Hz:** yes, `x[:4·64000]`. The test asserts 0.25 Hz bins.

Fidelity to the G6 features is good. The script uses the same file selection (`scan` plus `TASKS` filter), the same reader rejection rule (`expected_duration_s=4.0`) and the same segmentation (`k·seg_len`). The speed is the same per-file median from the speed channel. The filter is the same (4th-order Butterworth, `sosfiltfilt`, Hilbert magnitude, Hann `amplitude_spectrum`). The window is the same `max(3 bins, 2 % f0)`, and so is the normalisation (median over `(0, 5 f0]`). The test shows that the 1 s D0 rule peaks equal `segment_band_features` to 1e-12, on synthetic fixtures. `load_frozen_protocol` verifies the frozen config hash.

**Read-only.** The script reads the recordings and `G6/selected_bands.csv`. It writes only to a new `--out` folder and refuses an existing one. It fits nothing, uses labels only to group the summary, and records the commit, dirty flag, script hash and config hash. It cannot change a G6 number.

Caveats for interpretation (N5, NR2):

1. **At 4 s, the rule's window still contains the shaft harmonic.** The window half-width is max(0.75 Hz, 0.92 Hz) = 0.92 Hz, and 3× f_r is 0.81 Hz from BPFO, so `*_rule_peak_norm` at 4 s does not separate the two. Only the exact-bin values do. The script computes `h3_in_rule_window` and `h5_in_rule_window` but leaves them out of the summary.
2. **"Exact" BPFO and BPFI ignore rolling-element slip.** Typical slip of 1 to 2 % moves BPFO by about 0.5 to 0.9 Hz, which is as large as the 0.81 Hz separation. At 0.25 Hz resolution the "exact BPFO bin" can therefore miss the real defect line. The per-record `*_rule_peak_hz` column is the evidence to read alongside it. This is a property of what §9.4 registered, not a script defect, but it must be stated when the output is reported.
3. The summary takes quartiles of the 0/1 indicators `*_peak_nearer_h3/h5`. Quartiles of a binary variable carry almost no information; a proportion would.
4. README §8.7 says "its 1 s peak values reproduce the cube's features". That has been shown on synthetic fixtures only.

### `scripts/protocol/c0_threshold_check.py`: implements the M2 check

- **Score:** `max(BPFO ratio, BPFI ratio)` on D0, the same `BandCube.score` that C0 and R0 used.
- **Comparator:** `s > t`, the same as the rule (`_selection.py`: "score > threshold").
- **Thresholds:** read from `G6/selected_bands.csv` at full precision.
- **Cube check:** the cube hash is checked against `results.json` (`data.cube_sha256`), and the exit code is 1 if it does not match.
- **Output:** per-bearing quartiles and min/max, and the share of segments above each of the five C0 thresholds. This is exactly the check the first review asked for.

**Read-only:** it reads the cube and the exports and refits nothing. It overwrites its own output folder, unlike `diagnostic_94.py`. That is harmless.

**Python 3.10 compatibility.** `datetime.UTC` (3.11+) was replaced by `timezone.utc`. `zip(strict=True)` needs 3.10, which `requires-python` allows. CI py3.10 passes.

---

## 4. Findings

### Critical
None.

### Major
None new. M3 is still open (section 2) and blocks publication.

### Minor

**N1. "Minimum detectable effect" is the wrong name for what was computed.**
The value (ΔBA ≈ +0.14) is the smallest observed effect that would have met all three criteria, if the interval widths and the null stayed as observed. In the usual sense, an MDE is tied to a power level (commonly 80 %). An effect of exactly +0.14 would pass only about half the time, so the 80 %-power MDE is larger. The arithmetic is right, but the name overstates the design's sensitivity a little. *Fix:* call it "smallest effect that could have met the registered criteria (about +0.14; a power-based minimum detectable effect would be larger)". The same applies in §4, §9, the release notes and the CHANGELOG.

**N2. "This is the effective sample behind ΔBA" (§8.2a) overstates.**
The bearing-level majority vote and the sign test are post hoc and descriptive. The point they make is that only 2 of 15 bearings change their call between arms. *Fix:* "Only two bearings change their majority call between arms, both towards V1 (exact one-sided sign test p = 0.25, post hoc)."

**N3. "Not a usable detector in any tested band" needs its criterion stated.**
No usability threshold was pre-specified, so this is an engineering judgment. It is a defensible one, but it should be labelled as a judgment. Two further limits:

- On unseen bearings, only D0 and the bands the arms selected were evaluated. The other candidate bands were scored only inside the training folds.
- The "sensitivity ≤ 0.28" quoted in §10 is true for V1 and C0. It is not true for VG, which reached sensitivity 0.494 at specificity 0.777, BA 0.636.

The judgment survives: no arm combines usable sensitivity with usable specificity, and R0 trades misses for 92 % false alarms. But a reader will check VG.

*Fix:* "No arm reached a usable operating point (best: VG, sensitivity 0.49 at specificity 0.78; V1 0.28 / 0.89; R0 0.86 / 0.08). This is a judgment; no usability criterion was registered."

**N4. The macOS gate is described as enforced by `release.yml`, but it is not enforced before publication.**
README §12 (M3 row) cites `release.yml`, and the CHANGELOG header says v0.5.0 is "published only after the full CI, macOS included, succeeds on the tag". However, `release.yml` triggers on `release: published`. It runs the full CI *after* the GitHub Release is public and gates only the PyPI build and publish. Nothing automated stops a GitHub Release from being published before macOS passes. The pre-publication condition is therefore a manual check.

In addition, `ci.yml` uses `concurrency: cancel-in-progress` keyed on workflow and ref, so a newer push to `main` cancels a queued macOS job on `main`. This fits the repeated cancellations. A `workflow_dispatch` run on the tag ref has its own group and is not affected by `main` pushes. The release notes' "Quality" section is also written in the past tense ("had to succeed"), which reads as though the condition is already met.

*Fix:* state that the condition is checked by hand on the `workflow_dispatch` CI run for `v0.5.0` (currently run 48646069040, macOS queued), and that `release.yml` is a second, post-publication gate for PyPI. Keep the condition worded as a condition until it is met.

**N5. Interpretation caveats for the §9.4 output are not yet written down** (section 3, caveats 1 to 4). Add them to §8.7 before the output is published, so that the numbers are not read against criteria chosen after they are seen.

### Recommendations

- **NR1.** Run both scripts on the owner's machine before publishing v0.5.0, if that is practical. Neither changes the conclusion, and the release would then carry the registered §9.4 output instead of a promise. If not, the current disclosure is honest and acceptable.
- **NR2.** In `diagnostic_94.py`, add an optional `--cube` cross-check. It would compare the 1 s D0 and selected-band rule peaks with the G6 cube's `bpfo`/`bpfi` (for example rtol 1e-9) and record the result in `diagnostic_94.json`. This turns "reproduces the cube's features" from a synthetic-test claim into a verified claim on the real data. Also report proportions, not quartiles, for the binary indicators, and add `h*_in_rule_window` to the summary.
- **NR3.** In `c0_threshold_check.py`, add a self-consistency assertion. For each bearing, the share above *its own* fold's C0 threshold must equal C0's per-bearing outcome in `outer_predictions.csv`. This checks the cube, the thresholds and the comparator together, independently of the hash.
- **NR4.** The CHANGELOG [0.5.0] section also contains the synthetic v0.6 twin and PHDE additions, including dollar-figure "Results (synthetic)". They are labelled synthetic, and the release notes say they are outside the v0.5 evidence. Consider one line in the release notes saying that the v0.5.0 package *contains* these preview modules, so that a reader of the tag knows what ships.
- **NR5.** At publication, add `date-released` to `CITATION.cff`, and consider a Zenodo DOI for the tag (R5).
- **NR6.** Before Phase A starts, publish its public definition (scope, data, entry and exit criteria, gates) in the repository (R8). It must say that Phase A does not use real-data envelope-rule detections at low speed as validated inputs.

---

## 5. Answers to the four questions

1. **Finding status.** Resolved: M1 (disclosure), M2 (documentation), m1 to m5, m7, m8, R2, R3, R4, R6. Partly resolved: R1, R5, R7. Open: M3 (known), m6 (disclosed), R8 (acknowledged; not release-blocking). Details in section 2.
2. **Scripts.** Both implement what they claim. `diagnostic_94.py` covers every element of §9.4 and uses the G6 feature path; `c0_threshold_check.py` uses the C0 score and comparator. Both are read-only: no refitting, no reselection, no writes to `G6/` or `docs/protocol/`, and no possible effect on a G6 number. Their interpretation needs the caveats in N5.
3. **New claims.** The numbers are all correct. Three wordings overstate slightly: "minimum detectable effect" (N1), "effective sample" (N2), and "not a usable detector in any tested band" without a criterion and without mentioning VG (N3). None is unsupported in substance.
4. **Release notes.** Honest. They lead with the negative result, give sensitivity and specificity, disclose D-32, amendment 2.1 and the unarchived G2 output, say what the release does not show, and give the version labels accurately. Two gaps: N4 (the macOS gate is manual, and the notes read as if it were already met) and NR4 (the shipped synthetic preview modules).

**Verdict: Accept with minor revisions.** Fix N1 to N5 (wording only), confirm that macOS CI succeeds on tag `v0.5.0`, then publish. The registered conclusion stands as published.
