# Independent review of the v0.5 G6 result (PumpGuard-AI)

**Reviewer:** independent Claude review thread (no part in developing PumpGuard-AI)
**Date:** 2026-12-10
**Scope:** public repository only: PR #28 (merged to `main` as `dae305d`), frozen amendment 2 (v0.5) and amendment 2.1 (v0.5.1) with their configs and freeze records, code at tag `v0.5-g6-run` = `5fc3f8d`, and the G6 evidence under `docs/results/paderborn-real3-v0.5/`. I did not read earlier development discussions or private project notes. I did not change the repository, rerun G6, or alter methodology. The 45-band feature cube is not public, so nothing that needs feature values was checked.

---

## Final verdict: **Major revisions required (to the report, not to the experiment)**

The registered conclusion, **"H1 not supported: no meaningful improvement at the pre-registered criteria"**, is correct, protocol-compliant on every confirmatory element, and I reproduced it exactly with my own code. Nothing found here threatens it, and I found **no critical issues**.

The verdict is "major revisions" because the write-up says the run had "no deviation" and that "every registered output exists". That is not true. A pre-registered exploratory diagnostic (amendment 2, §9.4) was neither implemented nor reported. It is the very analysis that bears on the leading explanation for the false negatives. Second, the reading of the KA16 effect leaves out an alternative explanation that the exported evidence supports. Both can be fixed in the documentation, plus one descriptive computation on the owner's machine, without touching G6. Release readiness also fails one stated condition: macOS CI is not green.

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | none |
| Major | 3 | M1 to M3 |
| Minor | 8 | m1 to m8 |
| Recommendations | 8 | R1 to R8 |

---

## 1. What I verified independently

| Check | Method | Result |
|---|---|---|
| Frozen amendment 2 text and config hashes | SHA-256 of the files at `5fc3f8d` and at `dae305d`, compared with `amendment-v0.5-freeze-record.json` | `34fc3dd2…` and `1d638e67…`, **match** at both commits |
| Amendment 2.1 text and config hashes | same, against `amendment-v0.5.1-freeze-record.json` | `59b99a54…` and `301c3bc5…`, **match** |
| Four v0.4 evidence hashes (§2.1) | same | all four **match** |
| G6 export hashes (README §11) | SHA-256 of the eight files in `G6/` | all eight **match** |
| Run code = tag | `git cat-file` on the tag; `results.json` commit field | annotated tag 16:19:51 UTC, run started 17:16:45 UTC; `results.json` records `5fc3f8d…` with no `+dirty` suffix (the code appends one for a dirty tree, `_run.py` L69–86) |
| Code drift between run and `main` | `git diff 5fc3f8d dae305d -- src tests scripts pyproject.toml` | only `scripts/protocol/g6_report.py` was added; `src/` and `tests/` are unchanged |
| Test suite at the run tag | fresh venv, `pip install -e .[dev]`, `pytest` (Linux, Python 3.11) | **416 passed, 10 skipped** (`[ml]` extra), 0 failed |
| Primary metrics | my own BA code on `outer_predictions.csv` | V1 0.584136, C0 0.525138, ΔBA +0.058998, R0 0.4685836297 (= G3 value), VG per condition and R0 per condition all **identical** |
| S1 intervals | own reimplementation of the v0.4 bearing bootstrap (1 000 replicates, seed 0) | V1 [0.440, 0.722], C0 [0.444, 0.630], **identical** |
| S2 interval | own reimplementation (class-stratified, 5 per class, 10 000 replicates, seed 0) | [−0.0327, +0.1734], replicate vector **identical** to `s2_replicates.csv`. Seeds 1 to 3 give [−0.033, +0.174] ±0.001, so the interval is not seed-fragile |
| S3 | `permutation_null.csv` | N = 9 999, k = 2 005, p = 0.2006, Clopper–Pearson [0.1927, 0.2085]. k is unchanged with a 1e-9 tolerance. Null mean 0.500, SD 0.095, 95th percentile 0.659. 9 434 distinct fold assignments, so folds were regenerated (L11) |
| Decision logic | P1, P3 and P2 evaluated by hand against §10.3 | all false → "no meaningful improvement" (ΔBA ≥ 0), **correct row of the table** |
| Leakage structure in the run | fold records in `results.json` | every outer fold is bearing-disjoint; every inner fold ⊂ outer-train; inner validation sets partition the 12 training bearings; outer folds equal the G3 list (L2, L4, L5) |
| Selection logic | re-derived from `inner_scores.csv` | argmax over the 35 eligible bands plus the tie-break reproduces every V1 band. The δ rule never bound (S[best] − S[D0] ≥ 0.086 in every fold), so the δ = 0 arm being identical is expected |
| Code vs protocol | read `bandselect/_selection.py`, `_stats.py`, `baselines.best_threshold`, `evaluation.stratified_group_kfold` | inner seed 1000 + k, 4 inner folds (1 bearing per class), δ rule, inverted rule refused, S2 pairing (one bearing draw applied to both arms), p = (1+k)/(1+N): **all as registered** |
| CI on the run commit and on `main` | GitHub check runs | all Linux and Windows jobs, lint, wheel and Playwright pass. **macOS: `cancelled` at `5fc3f8d`, `queued` at `dae305d`** |

---

## 2. Findings

### Critical

None. I found no leakage path, no change to the frozen protocol after the outcome was known, no rerun, no selective reporting of the confirmatory result, and no statistical error that changes the decision.

### Major

**M1. A pre-registered exploratory output (§9.4) is missing, and the report states compliance.**
Amendment 2 §9.4 and §10.1 register a non-confirmatory diagnostic. It asks for envelope-spectrum amplitudes at exact 3× and 5× f_r next to the BPFO and BPFI peaks, by class, for D0 and each selected band, plus full 4 s record spectra at 0.25 Hz resolution. No code in `pumpguard.bandselect` produces it, and nothing in `results.json`, `report.md` or the README contains it. The results README nevertheless says the run had "no deviation from the frozen protocol, and every registered output exists", and `results.json` records `deviations: []`. README §8.2 then presents the shaft-harmonic explanation as a post-hoc "hypothesis, not verified … the feature values needed to check it stay on the owner's machine". In fact it was a registered descriptive output that would have quantified that explanation.
*Why Major:* H1 is unaffected, because §9.4 "cannot change any decision". However, an explicit compliance claim that is not true is exactly what an academic reviewer will find, and it weakens the credibility of everything else.
*Fix:* record the omission as a deviation in the results README and the decision register. Either compute §9.4 now on the cube, labelled "registered exploratory output, produced after G6, no decision depends on it", or state plainly that it was not produced and why. The G6 exports themselves stay untouched.

**M2. The KA16 effect is read as a band effect, but the evidence also fits an instability in the control arm's threshold.**
The README says V1 "detects all of KA16 (C0: none)", and the leave-one-out analysis shows ΔBA falls to +0.012 without KA16. I confirm both numbers. Without KA16 *and* KI18, ΔBA is **−0.020**. The report does not mention the following, which is visible in `selected_bands.csv`:

- KA16 is tested in outer fold 1. C0's fold-1 threshold is **17.74**, against 6.52 to 8.13 in the other four folds, which is 2.2 to 2.7 times higher. (V2's fold-1 threshold is also its second highest.)
- Under R0, with the same D0 band and a threshold of 2.86, KA16 is detected in **100 %** of segments. KA16 therefore has elevated D0 peak ratios. Whether they exceed the C0 thresholds of the other folds (about 6.5 to 8.1) cannot be checked from the exports.
- Fold 1 is the only fold whose training set contains all four healthy bearings K001 to K004. The other folds test K003, K004, K001 and K002. The README's own D-19 note says K001 to K003 are impulsive (high kurtosis), and R0 flags 92 % of healthy segments as damaged at D0. A plausible mechanism, unverified, is that impulsive healthy bearings in training push the BA-maximising D0 threshold up in fold 1 only, so that C0 misses KA16 for reasons of training composition, not band.

If that is so, much of the +0.059 is fold-composition variance of the control rather than evidence that the band helps. This is the variability that S2 explicitly does not capture (limitation 9). The conclusion "H1 not supported" stands either way. What changes is the descriptive sentence about where the gain comes from.
*Fix:* add the per-fold C0 thresholds to the report, state the alternative explanation, and, as a labelled descriptive check on the cube, report KA16's D0 score distribution against all five C0 thresholds.

**M3. Release readiness: macOS CI is not green.**
`Tests (py3.12, macos-latest)` is `cancelled` on the run commit `5fc3f8d` and `queued` on `main` (`dae305d`). Every other job passes. The project's own stated condition for v0.5.0 is a successful macOS run on the release tag. This is not a scientific defect, but v0.5.0 should not be tagged as a release until it passes. If no macOS runner can be obtained, the release notes must say that macOS is untested.

### Minor

**m1. The "independent audit" is a self-recomputation.** `g6_report.py` was written by the same authors and reuses the frozen code paths. It is valuable, but it is not independent. Call it a "recomputation audit". (This review independently confirms the same numbers with separate code; see section 1.)

**m2. S1 is the unstratified v0.4 bootstrap.** In 2 of 1 000 replicates no healthy bearing is drawn, so BA reduces to sensitivity alone. The effect on the interval is negligible, and keeping it was a pre-registered choice. Note it, and keep it for comparability.

**m3. S2 with 5 clusters per stratum is somewhat anti-conservative.** A percentile bootstrap over n = 5 clusters underestimates variance by roughly (n−1)/n, and percentile intervals under-cover at small n. This works *against* the null, and the interval still includes 0, so the conclusion is robust. It should still be stated whenever S2 is quoted.

**m4. Headline numbers hide the false-negative rate.** BA 0.584 is sensitivity **0.281** plus specificity 0.887. C0 is 0.120 and 0.930. The top-level README and the CHANGELOG quote BA only. Put sensitivity and specificity next to BA wherever the result is summarised (see also section 3.6).

**m5. The "no leakage" wording in README §10 is too strong.** The L1/L3 canaries and the L6 batch-invariance check ran on synthetic and toy data. On the real run, what was verified is the structural fold disjointness. Say "no leakage detected by registered checks L1 to L13 (synthetic) and by the fold records of the real run".

**m6. The first G2 output (amendment 2 criteria, FAIL) is not archived.** It is disclosed and its numbers are quoted in amendment 2.1, which is good practice, but the primary artefact of a failed gate belongs in the repository. Add it, or record why it cannot be recovered.

**m7. Version labels.** The v0.5 results were produced by code labelled `pumpguard 0.4.0`, the same label problem the v0.4 evidence had. The release notes for v0.5.0 must state that the G6 code is `5fc3f8d` (labelled 0.4.0) and that the release adds only reporting code.

**m8. Readers landing on the protocol see "NOT YET EXPERIMENTALLY EXECUTED".** That is correct, because the frozen file must not change. Add a non-hashed pointer, for example in `docs/protocol/README.md` or the `benchmark-protocol.md` link, saying the protocol was executed on 2026-12-10, with the link to the results.

### Recommendations

- **R1.** Resolve M1 (§9.4) before release. That diagnostic is the most informative next look at the data and the natural preamble to amendment 3.
- **R2.** State a **minimum detectable effect** in the limitations. Given the S1 half-width (about 0.14 below V1's point) and the null's 95th percentile (0.659), H1 could pass only if V1 reached roughly 0.66 to 0.67 BA, which means ΔBA of about +0.14 or more. The README rightly says the result "is not evidence against a small real effect". A number makes that concrete.
- **R3.** Add **bearing-level** reporting next to segment BA. With majority vote per bearing (post hoc), V1 detects 3 of 10 damaged bearings (KA04, KA16, KI18) and C0 1 of 10 (KA04); both clear all 5 healthy bearings. The 2 discordant bearings both favour V1, so an exact sign test gives one-sided p = 0.25. That is the honest effective sample size.
- **R4.** Add a short "Reproduce G6" section to the results README: Zenodo download, MD5 check, `pumpguard paderborn cube`, `pumpguard bandselect`, the expected cube hash, and a note that a float cube may not be bit-identical across platforms, with a tolerance-based comparison as the fallback.
- **R5.** For the release, check that the tag holds exactly `main` after the review fixes. Write release notes that lead with the negative result and its limitations. Consider a Zenodo DOI and `CITATION.cff` so the pre-registration and result are citable.
- **R6.** Give amendment 3 (harmonic proximity U7: longer records, narrower peak windows) priority on the real-data track. It is the only registered line of work that targets the cause of the false negatives.
- **R7.** Close U5 and U8 (sensor response, acquisition anti-alias filter). V2 picked 21 to 27 kHz, near the 30 kHz conditioning low-pass and the undocumented anti-alias region. Physical interpretation of any band stays weak until then.
- **R8.** Before v0.6 Phase A starts, publish its definition (scope, data, entry and exit criteria, gates). See section 3.9.

---

## 3. Answers to the nine review questions

**3.1 Scientific validity and protocol compliance. Compliant on every confirmatory element. One registered exploratory output is missing (M1).**
The hypothesis, arms, band sets, δ, folds, seeds, replicate counts, permutation count and decision rules all match the frozen config, whose hash the code verifies at start. There was one run (L10), and the tag predates the run. Gate G3 reproduced R0 exactly, and the run log shows no intermediate outer metrics (L9). Amendment 2.1 changed a gate after the authors saw data. That is acceptable here because the data concerned recording lengths only (no features, no labels, no outcomes), the change is fully disclosed, and the diagnosis that justified it (current-line frequency implying 64 kHz) is sound physical reasoning. The G2 implementation had added an unregistered provenance check, and amendment 2.1 correctly moved it out of the pass/fail list.

**3.2 Data integrity and leakage prevention. Sound as far as the public evidence can show.**
The evidence hashes, the protocol hashes and the export hashes all match. The 1 196 segments from 300 files and 15 bearings match v0.4, and the class counts are 399, 398 and 399. Folds are bearing-disjoint at both levels, and selection and thresholds see training rows only, both by code reading and by the fold records. Limits: the feature values are not public, so feature-level integrity rests on the G3 exact reproduction and the cube hash. The leakage canaries ran on synthetic data (m5).

**3.3 Statistical correctness and reproducibility. Correct and reproducible.**
Every registered statistic reproduces exactly with independent code, and S2 is stable across seeds. The p-value is computed conservatively, with ≥ and (1+k)/(1+N). The statistics are clustered correctly at the bearing level. Caveats m2 and m3 make the intervals if anything slightly too narrow, which only strengthens the negative conclusion. P1, a lower bound compared against a point estimate, is a conservative rule, but it was pre-registered and inherited from v0.4.

**3.4 Interpretation of the negative result. Largely appropriate, with one gap.**
The report uses the exact registered wording, keeps every unfavourable number, separates post-hoc material clearly, refuses to adopt the R1 band or to promote VG, and says the result does not show that band selection is useless. The gaps are the missing §9.4 output (M1), the KA16 mechanism (M2), and the "no leakage" wording (m5). The fair reading is that this experiment could detect only large improvements, about +0.14 BA or more (R2). It found a small point gain that is fragile to one or two bearings and possibly to control-threshold composition. That gain is not distinguishable from zero or from the permutation null.

**3.5 Influence of KA16. Decisive for the point estimate.**
KA16 alone accounts for about 80 % of ΔBA (+0.059 → +0.012). KA16 and KI18 together account for all of it and more (→ −0.020). Only fold 1, which contains KA16, shows a clear per-fold difference (0.75 vs 0.50). The reason C0 misses KA16 may lie as much in C0's unusually high fold-1 threshold as in D0's spectral content (M2). Either way, no band effect should be described as demonstrated by KA16.

**3.6 The high false-negative rate. Real, bearing-level, and the main practical message.**
V1 misses 573 of 797 damaged segments (sensitivity 0.28), and C0 misses 701 (0.12). Seven of ten damaged bearings are missed in ≥ 90 % of segments under V1. The pattern fits a feature in which some healthy bearings show peak ratios as high as most damaged ones at 900 rpm. In the inner scores for bands starting at 12 kHz or higher, 70 of 80 band-fold cells score exactly 0.5 (consistent with the refused-inversion fallback) or below 0.5, and the highest is 0.503. That means there is no positive separation there, and possibly a reversed one. R0's opposite failure (specificity 0.08) shows the same overlap seen from a threshold set on 1 500 rpm data. Threshold placement moves errors between misses and false alarms without separating the classes. The shaft-harmonic proximity at 900 rpm (0.81 Hz, inside the ±3 Hz window) is a credible explanation, and §9.4 was designed to describe it (M1). For an engineering audience the takeaway should be explicit: at 900 rpm this rule, in any tested band, is **not a usable detector** (sensitivity ≤ 0.28 at specificity ≈ 0.89).

**3.7 Are all claims supported? Mostly. Four need correction:**
"no deviation … every registered output exists" (M1); "no leakage" (m5); "independent audit" (m1); and the implicit attribution of the KA16 gain to the band (M2). Everything else I checked is supported, including the run provenance, timings, hashes, the decision, R1, the RQ readings, the per-bearing table and the post-hoc numbers in §8.

**3.8 Software quality and release readiness. Good quality, not yet release-ready.**
The code is clear and well documented. The protocol mapping is explicit, and the checker and tests cover L1 to L13, the δ rule, the tie-break, the pairing, determinism and config hash refusal. The suite passes on Linux at the run tag and in CI on Linux and Windows. Blocking for release: M3 (macOS CI) and M1 (documentation accuracy). Should fix: m4, m6, m7, m8 and R4.

**3.9 Is the move to v0.6 Digital Twin Phase A scientifically justified? As a project-management decision, yes. As a scientific consequence of v0.5, no.**
"v0.6 twin Phase A" is not defined anywhere in the public repository. The decision register (D-31) records only the order: review, release, Phase A. The stated condition was "G6 plus scientific review", not "H1 supported", so proceeding does not contradict the project's own rules. However, v0.5 provides **no evidence** for the twin. The twin and PHDE work is synthetic, and v0.5 shows the envelope rule is unreliable at 900 rpm on real bearings. Phase A is therefore justified only on its own terms. It needs a published scope, entry criteria and gates (R8), and it must not consume real-data envelope-rule detections at low speed as if validated. The real-data bearing question (amendment 3, U5, U8) should stay on the roadmap in parallel, not be displaced.

---

## 4. What would change this verdict to "Accept"

1. M1 resolved: §9.4 produced, or its omission disclosed as a deviation, and the compliance statements corrected.
2. M2 resolved: per-fold C0 thresholds and the alternative KA16 explanation added, with the descriptive cube check if feasible.
3. m1, m4 and m5 wording fixes.
4. For the release specifically: M3 (macOS CI green on the release tag) and m7 (version note).

None of these requires rerunning G6 or changing the methodology. The registered conclusion stays as published.
