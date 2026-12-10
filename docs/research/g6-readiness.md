# v0.5 G6 readiness report

Date: 2026-12-10. **Owner decision: G6 approved on 2026-12-10, 16:09 UTC (decision D-14), including implementation choices 1–12. G6 was executed once on 2026-12-10 (17:16–18:33 UTC); result: H1 not supported (D-30, [`results/paderborn-real3-v0.5/README.md`](../results/paderborn-real3-v0.5/README.md)).** Base: `main` at `486d305` plus this branch (gate records and documentation
only; no code, protocol or config change). Prepared before any G6 computation. **G6 has not
been run.** It runs once, only after the project owner's separate explicit approval (decision
D-14).

## 1. Verdict

**READY for the owner's decision**, subject to three steps before the run (section 8):

1. merge the pull request that carries this report (it completes the amendment 2 section 14
   documentation items and the G3 record);
2. tag the merged commit for the run (amendment section 12, "one commit tagged for the run");
3. the owner's explicit approval of G6, which also accepts implementation choices 1–12 of
   [`docs/bandselect-implementation.md`](../bandselect-implementation.md) (accepted so far only
   implicitly, by the G1 merge).

No item is FAIL or BLOCKED. Items marked NOT VERIFIED are listed in section 7.

## 2. Gates G0–G5

| Gate | Requirement (amendment 2 §13; G2 per amendment 2.1) | Status | Evidence |
|---|---|---|---|
| G0 | Evidence on GitHub, PR #12 merged, checker, owner decisions, FROZEN, then hashes | **PASS** (2026-11-22; re-checked 2026-12-09) | `amendment-v0.5-freeze-record.json`; checker 99/99 today |
| G1 | Implementation and tests merged (L1–L13, band sets, tie-break, δ, S2 pairing, determinism) | **PASS** (PR #16, `54226a8`) | `tests/test_bandselect.py`; leakage and determinism tests pass today (section 5) |
| G2 | 300 files, 1 196 segments; G2.3–G2.6 | **PASS** (2026-12-10, amendment 2.1; first run under amendment 2 FAILED, kept on record) | [`results/paderborn-real3-v0.5/G2/`](../results/paderborn-real3-v0.5/G2/README.md) |
| G3 | R0 = 0.4685836297141851 ± 1e-9; v0.4 folds | **PASS** (2026-12-10; difference 0.0; folds identical; 1 196 files, 4 765 segments, same 4 rejected files as v0.4) | [`results/paderborn-real3-v0.5/G3/`](../results/paderborn-real3-v0.5/G3/README.md) |
| G4 | Synthetic positive control: G4a (3 kHz) and G4b (8 kHz) | **PASS** (2026-12-09, `977139c`) | [`results/paderborn-real3-v0.5/synthetic/`](../results/paderborn-real3-v0.5/synthetic/README.md) |
| G5 | Synthetic negative control, ≤ 3 of 20 significant | **PASS** (0 of 20; seeds 2026–2045, D-28) | same |

The analysis code that G6 runs (`_selection`, `_stats`, `_run`, `_report`, `_features` apart from a
CSV round-trip fix in `BandCube.load`) is byte-identical to the code that passed G4 and G5
(`git diff 977139c main` on `src/pumpguard/bandselect/`; the other changes since are the G2
check, the G2 amendment loader and the cube builder used for G3).

## 3. Frozen artefacts (SHA-256 recomputed on this branch)

| File | Recorded | Recomputed |
|---|---|---|
| `amendment-v0.5-demodulation-band-selection.md` | `34fc3dd2…0f0a` | match |
| `amendment-v0.5-config.json` | `1d638e67…f9fd` | match |
| `amendment-v0.5.1-g2-recording-length.md` | `59b99a54…43d1` | match |
| `amendment-v0.5.1-config.json` | `301c3bc5…f5ac` | match |
| `benchmark_results.json` (v0.4) | `8a5049e4…bf01` | match |
| `leakage_results.json` (v0.4) | `dbd31fce…a250` | match |
| `feature_table_provenance.json` (v0.4) | `0bd2d22d…2f20` | match |
| `paderborn_verification.json` (v0.4) | `77ad5819…97aa` | match |

`scripts/protocol/check_amendment2.py`: 99 passed, 0 failed. `load_frozen_protocol()` and
`load_g2_amendment()` both verify their files against the freeze records and `CHANGELOG.md` at
run time and refuse to run otherwise (L8).

## 4. What G6 tests (all frozen, read from the config at run time)

- **H1 (confirmatory):** at `N09_M07_F10`, arm V1 (band chosen per outer fold by nested inner CV
  on training bearings only, 35 eligible bands, D0 fallback, δ = 0.05) detects damage on unseen
  bearings better than C0 (D0, same threshold fitting). **H0:** ΔBA = BA(V1) − BA(C0) ≤ 0.
- **Folds:** outer `stratified_group_kfold`, k = 5, seed 0 (the v0.4 folds, confirmed by G3);
  inner k = 4, seeds 1000 + k, training bearings only; tie-break wider band, then lower f_lo.
- **Statistics:** S1 bearing bootstrap (1 000, seed 0); S2 class-stratified paired bootstrap
  (10 000, seed 0, 5 draws per class); S3 permutation (9 999, seed 12345, p = (1 + k)/10 000, with
  Clopper–Pearson interval).
- **Decision:** H1 supported only if P1 (S1 lower bound of BA(V1) > BA(C0)), P3 (S2 lower bound of
  ΔBA > 0) and P2 (S3 p ≤ 0.05) all hold. A "reproducible band" claim also needs R1.
- **Secondary, descriptive only:** R0, V1-45, V2, VG, RQ5 diagnosis, R1 stability, δ = 0
  sensitivity, inner-to-outer optimism. None can change the H1 conclusion.

## 5. Leakage prevention (amendment §11)

All L1–L13 tests, the band-set test, the p-value formula test and the determinism test pass on
this branch (30 tests, `pytest tests/test_bandselect.py -k "L1 or … or determinism"`). Mapping:
L1/L3 `test_L1_L3_outer_test_rows_never_reach_selection_or_threshold`; L2/L4
`test_L2_L4_inner_and_outer_folds_are_bearing_disjoint`; L5 `test_L5_…` and gate G3 on the real
files; L6 `test_L6_…`; L7 `test_L7_…`; L8 `test_L8_*` (4 tests); L9 `test_L9_run_log_holds_phases_only`;
L10 `test_L10_…` and refusal to overwrite results; L11 `test_L11_…`; L12 `test_L12_…`; L13
`test_L13_…`. In the run itself, gate G3 is checked again on the 45-band cube before any V1
computation, and the run stops if it fails.

No held-out result has been seen: G2 and G3 computed only counts, folds and R0 (the frozen v0.4
value), and no band other than D0 has been computed on real data.

## 6. Reproducibility (amendment §12) and documentation (§14)

| Item | Status |
|---|---|
| One tagged commit for the run; commit and package version stored | Tag to be created before the run (section 8); the results record the commit and flag a dirty tree |
| v0.4 verification file and list of files used | Frozen file hash matches; the cube stores the file list |
| Frozen config with band lists, δ, seeds, tie-break, evidence hashes | Verified (section 3) |
| 45-band cube for all conditions, with SHA-256 | Built in step 1 of the run; its hash goes into the results |
| Outputs: inner scores, selections, outer predictions, metrics, S2 replicates, permutation null, Markdown and JSON | Written by `write_results` (checked on G4a/G4b/G5) |
| Environment versions in the results | Yes (Python, NumPy, SciPy, pandas, platform) |
| Determinism | Tested on synthetic data |
| §14 docs: pointer in `benchmark-protocol.md`, `ROADMAP.md` item, dataset card (inverter, pole pairs, filter order) | Added on this branch |
| §14: results in `docs/results/paderborn-real3-v0.5/` with report, JSON, figure, README | After the run; listed in `NOTICE` |

## 7. Known limits to disclose (none blocks G6)

- **NOT VERIFIED:** run time on the owner's computer. Step 1 does about 45 times the filtering of
  the G3 cube; the synthetic G4a run (one condition, 9 999 permutations) took 8.5 minutes on Linux.
- **NOT VERIFIED:** the 45-band features have never been computed on the real files (by design).
  If a band yields a non-finite feature in a training row, the run stops with an error
  (implementation choice 8) before any outcome is computed; that would be reported, not patched.
- Amendment 2 section 6 states the vibration ÷ 4 kHz ratio is ≈ 16 in every used file; G2 showed
  33 files where it is not. Amendment 2.1 corrects the gate; the frozen text is not edited.
- Open items carried into the report: U5 (accelerometer response) and U8 (acquisition anti-alias
  filter) are undocumented; the D-24 email has not been sent. D-19: the report must note that V2's
  label-free band can be influenced by impulsive healthy bearings (K001–K003). D-23: KI04 and KI14
  (multiple damage) are flagged in per-bearing tables.
- Paderborn is a bearing test rig. No G6 outcome is evidence about centrifugal pumps or ESPs.

## 8. G6 commands (Windows PowerShell, Python 3.12 virtual environment)

Run once, after the pull request is merged and the owner has approved G6.

```powershell
cd C:\Users\Utilisateur\Documents\PumpGuard-AI
git checkout main
git pull
git status            # must say: nothing to commit, working tree clean
$PG   = ".\.venv\Scripts\pumpguard.exe"
$DATA = "C:\Users\Utilisateur\Downloads\pumpguard-ai\pumpguard-ai\data\paderborn"
$CFG  = "docs\protocol\amendment-v0.5-config.json"
& .\.venv\Scripts\python.exe -c "import pumpguard; print(pumpguard.__file__)"   # must be under ...\PumpGuard-AI\src

# Tag the exact code of the run (amendment section 12)
git tag -a v0.5-g6-run -m "Code for the single v0.5 G6 run"
git push origin v0.5-g6-run

# Step 1: 45-band cube, all four conditions. Expect "as v0.4: True" and exit code 0.
& $PG paderborn cube $DATA --config $CFG --bands full --out outputs\v05\cube_full
"Exit code: $LASTEXITCODE"

# Step 2: only if step 1 printed "as v0.4: True". The single confirmatory run.
# It re-checks G3, then runs every arm and 9 999 permutations, then writes the report.
& $PG bandselect outputs\v05\cube_full --config $CFG --out outputs\v05\g6
"Exit code: $LASTEXITCODE"

# Package the outputs to send back (the cube itself stays local: CC BY-NC data)
Compress-Archive -Path outputs\v05\g6\*, outputs\v05\cube_full\cube_report.json -DestinationPath outputs\v05\g6_results.zip
```

Rules for the run:

- Do not stop, edit or rerun step 2 after seeing any output. If it is interrupted (crash, power
  loss), keep everything as it is and report it: any rerun is reported as a rerun (L10).
- If step 1 fails or does not print "as v0.4: True", do not run step 2.
- Step 2 exits with code 0 whatever the scientific outcome; a non-zero code means it stopped
  with an error (for example, G3 failing on the 45-band cube) and no outcome was produced.

## 9. Possible outcomes (wording fixed by amendment §10.3)

| Outcome | Conditions | Reported conclusion | What it means |
|---|---|---|---|
| Supported | P1, P3, P2 | "Training-only band selection improved 900 rpm detection on unseen bearings under the pre-registered criteria." | Band choice explains part of the 900 rpm failure of the envelope rule on this rig. A band becomes a recommended default only with R1 and a further amendment |
| Inconclusive | P1, P3; P2 fails | "Inconclusive: V1 beats the control, but its score is not distinguishable from the empirical permutation null." | V1 beats C0 but is not separable from chance under bearing-label exchange; no claim |
| Not supported (below threshold) | P3; P1 fails | "H1 not supported under the project's decision rule. The paired difference favours V1 (ΔBA = … [lo, hi]) but is below the pre-registered threshold for a meaningful difference." | A direction, not a result; any follow-up needs a new registered protocol |
| Not supported (no difference) | P1; P3 fails | "H1 not supported: the paired difference is not distinguishable from zero." | |
| Not supported | neither, ΔBA ≥ 0 | "H1 not supported: no meaningful improvement at the pre-registered criteria." | |
| Not supported (harm) | ΔBA < 0 | "H1 not supported: band selection did not help and may have hurt." | Band selection overfits the 12 training bearings, or D0 was already adequate |

A negative or inconclusive result is a valid, publishable outcome. It is reported in full, in the
same place and format as a positive one. With 15 bearings, the experiment has limited power: a
real but small improvement can fail P1 or P3, and the report must say that the data cannot rule
it out, not that it is absent. In every case, the frozen protocol, the code and the data stay
unchanged; no threshold, band set, seed or criterion is revised after the result, and no second
run replaces the first. Secondary questions (RQ2–RQ7) are reported descriptively whatever H1's
outcome.

## 10. After the run

The owner sends `g6_results.zip`. Claude checks it against the frozen protocol, writes the README
in `docs/results/paderborn-real3-v0.5/` (with the D-19 and D-23 notes), lists the files in
`NOTICE`, and opens a pull request for the owner's review. Post-G6 work already decided: D-19
kurtosis check, D-21 speed provenance, D-24 roll-off analysis.
