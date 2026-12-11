# A4 results: oracle prior (O) vs independent prior (I), synthetic twin

> Synthetic digital-twin run: invented wells, invented pump curve. Not a measurement, not
> calibrated to any real ESP, not for operational decisions.

The registered A4 experiment of v0.6 Phase A, run **once**, as registered in
[`docs/research/v06-a4-preregistration.md`](../../../research/v06-a4-preregistration.md) (D-35).
Every registered result is reported here, including those that favour neither arm.

## 0. Contents of this results package

| Item | Where |
|---|---|
| Registered protocol (D-35) | [`docs/research/v06-a4-preregistration.md`](../../../research/v06-a4-preregistration.md) |
| macOS decoupling (D-36) | [`docs/research/v06-d36-macos-decoupling.md`](../../../research/v06-d36-macos-decoupling.md) |
| Execution approval (D-37), deviations D1–D5 | [`docs/research/decision-register.md`](../../../research/decision-register.md); section 4 below |
| M1–M4, every scenario, engine and arm; paired differences and intervals | section 2.1; `a4_results.md`, `a4_results.json` |
| Missing estimates, censoring, scoring denominators | section 2.2; `a4_results.json`; erratum in section 2.5 |
| Independent recomputation of every value, interval and count | `scripts/twin/a4_verify.py`; section 2.5 |
| Finite vs open-ended interval coverage | section 2.3; `derived/coverage_finite_vs_open.csv` |
| Per-well results and measurement identity | `a4_wells.csv` (per well, arm and engine: seed, event day, censoring, alerts, measurement SHA-256, identity flag) |
| Per-assessment results | `a4_assessments.csv` |
| Daily outputs | `daily/a4_daily_<scenario>.csv.gz` |
| Manifest and SHA-256 | `a4_manifest.json`; section 1 |
| Run record | `run-record/` |

## 1. Run record

| Item | Value |
|---|---|
| Command | `pumpguard twin a4 --registered --out docs/results/twin-v0.6/a4` |
| Commit | `b27673d14572c1ff990c0441b4f2c8fa4f2f84b2` (fresh clone, detached, clean tree) |
| Started / finished (UTC) | 2026-12-11 21:30:48 / 21:32:16 (exit code 0) |
| Platform | Linux-6.18.44-x86_64-with-glibc2.39 |
| Python | 3.13.18, `/usr/local/bin/python` |
| Packages | pumpguard-ai 0.5.0 (installed metadata and imported module agree; module path inside the clone), numpy 2.5.3, pandas 3.0.5, scipy 1.18.1; installed-package hash `9616e81b…0e17` |
| Measurement identity across arms | **PASS** for all 100 wells (5 scenarios × 20), both engines (`a4_wells.csv`, column `identical_measurements`) |
| Executions | **1**. No repeat, no seed replacement, no parameter change |

`run-record/` holds the pre-run checks (`prerun_checks.txt`), the full console output
(`run_log.txt`) and `pip_freeze.txt`.

### Approvals

- Design: D-35, registration merged 2026-12-11 (PR #39).
- Execution: owner approval 2026-12-11 19:49Z, with conditions (decision register **D-37**).
- macOS pre-run condition lifted for this run by **D-36** (owner, 21:03Z; PR #41). PA-G1 stays
  BLOCKED until macOS CI passes on `main`.

### Files and SHA-256

| File | SHA-256 |
|---|---|
| `a4_results.json` | `5f0f103c4907c1230db2101a6de817b4d8cf7dfda7c72befed312a6f79f30e65` |
| `a4_results.md` | `dce5ef4831915924063dee925bb8ec50bdecc15340ee6fa0d13c40a47224452f` |
| `a4_wells.csv` | `4196db5846f2e479f6833658f2e16aa38a29d90b5cb14e8224a3ee9fb41a5b14` |
| `a4_assessments.csv` | `67538fa5aa1a3f58f227e54ef0c82d521f8525de7f3b44ed02cf6046b30348b7` |
| `daily/a4_daily_fleet.csv.gz` | `35746c6e587e9fc59499a3f7a2bd30aa8ea8c2ce509b4a176ecb2db333114849` |
| `daily/a4_daily_healthy.csv.gz` | `b319ce08931b212cb4b14ffd1b4a50a9eaf599d177264d36d0a3281e26030c07` |
| `daily/a4_daily_wear.csv.gz` | `2ef8b67309a672c1d3b60f6255d81a548f21ad4e189ed6bf59cb4ed5795bfcbb` |
| `daily/a4_daily_bearing.csv.gz` | `0dfba29eb5a7624608ef0b184581bc03d5457e4a61edbeb9d98c0058409dbe74` |
| `daily/a4_daily_drift.csv.gz` | `f2640f15388576e6171bbbb9f1e9df15135a289ebaa372a47849271542696aa7` |
| `a4_manifest.json` (lists the hashes above) | `b96911f27207eb8d04a8ff41062d5fdb445006426ee59f6fdd921d5ef3998023` |

| `run-record/prerun_checks.txt` | `a0264b9d85a1d17b3d906253edd8875be3404e50c96ce510c8a709c75d97fdbd` |
| `run-record/run_log.txt` | `df69b8303db2eca9105128a655e885c8c32b9fd13d4e1d98bde59aaf6a0070a3` |
| `run-record/pip_freeze.txt` | `192fb74bcefdbdecb92cc5df006dbeb41104e9933c5839d4003b102d20adb0c1` |

The output files and run record are committed exactly as written (the run record is excluded
from the pre-commit whitespace fixers so its bytes stay unchanged).

## 2. Results

### 2.1 All registered results (M1–M4, both arms, paired differences)

Copied from [`a4_results.md`](a4_results.md), the file the run wrote. Intervals are 95 %
percentile bootstrap intervals over wells (2000 resamples, seed 20261211). One resample matrix
per scenario × engine is shared by both arms and all metrics. They are descriptive; no tests.
Units: M1 in percentage points of head, M2 on the 0–1 severity scale, M3 in wells out of 20, M4
as coverage of the 80 % RUL interval. Machine-readable values and every count are in
[`a4_results.json`](a4_results.json).

| scenario | engine | metric | O [95 % CI] | I [95 % CI] | I − O [95 % CI] | note |
|---|---|---|---|---|---|---|
| fleet | phde | M1 wear MAE | 0.192 [0.166, 0.228] | 0.192 [0.166, 0.228] | 0.000 [0.000, 0.000] |  |
| fleet | phde | M2 bearing MAE after onset | 0.007 [0.006, 0.008] | 0.007 [0.006, 0.008] | -0.000 [-0.000, 0.000] |  |
| fleet | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| fleet | phde | M4 RUL 80 % PI coverage | 0.940 [0.910, 0.966] | 0.938 [0.909, 0.965] | -0.002 [-0.012, 0.007] |  |
| fleet | kalman | M1 wear MAE | 0.130 [0.111, 0.150] | 0.142 [0.120, 0.165] | 0.011 [0.005, 0.017] |  |
| fleet | kalman | M2 bearing MAE after onset | 0.008 [0.007, 0.009] | 0.008 [0.007, 0.009] | 0.000 [0.000, 0.000] |  |
| fleet | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| fleet | kalman | M4 RUL 80 % PI coverage | 0.899 [0.844, 0.943] | 0.837 [0.768, 0.899] | -0.062 [-0.089, -0.037] |  |
| healthy | phde | M1 wear MAE | 0.180 [0.168, 0.191] | 0.180 [0.168, 0.191] | 0.000 [0.000, 0.000] |  |
| healthy | phde | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| healthy | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| healthy | phde | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |
| healthy | kalman | M1 wear MAE | 0.142 [0.127, 0.159] | 0.144 [0.131, 0.159] | 0.002 [-0.002, 0.006] |  |
| healthy | kalman | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| healthy | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| healthy | kalman | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |
| wear | phde | M1 wear MAE | 0.181 [0.164, 0.199] | 0.181 [0.164, 0.199] | 0.000 [0.000, 0.000] |  |
| wear | phde | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| wear | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| wear | phde | M4 RUL 80 % PI coverage | 0.984 [0.960, 1.000] | 0.984 [0.960, 1.000] | 0.000 [0.000, 0.000] |  |
| wear | kalman | M1 wear MAE | 0.113 [0.100, 0.127] | 0.120 [0.110, 0.131] | 0.007 [-0.001, 0.015] |  |
| wear | kalman | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| wear | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| wear | kalman | M4 RUL 80 % PI coverage | 0.987 [0.960, 1.000] | 0.992 [0.977, 1.000] | 0.006 [0.000, 0.017] |  |
| bearing | phde | M1 wear MAE | 0.192 [0.169, 0.218] | 0.192 [0.169, 0.218] | 0.000 [0.000, 0.000] |  |
| bearing | phde | M2 bearing MAE after onset | 0.009 [0.008, 0.010] | 0.009 [0.008, 0.010] | -0.000 [-0.000, 0.000] |  |
| bearing | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| bearing | phde | M4 RUL 80 % PI coverage | 0.667 [0.589, 0.740] | 0.667 [0.589, 0.740] | 0.000 [0.000, 0.000] |  |
| bearing | kalman | M1 wear MAE | 0.169 [0.142, 0.199] | 0.180 [0.155, 0.207] | 0.011 [0.006, 0.016] |  |
| bearing | kalman | M2 bearing MAE after onset | 0.009 [0.008, 0.010] | 0.009 [0.008, 0.010] | 0.000 [0.000, 0.000] |  |
| bearing | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| bearing | kalman | M4 RUL 80 % PI coverage | 0.674 [0.609, 0.737] | 0.661 [0.602, 0.718] | -0.014 [-0.033, 0.010] |  |
| drift | phde | M1 wear MAE | 0.197 [0.181, 0.216] | 0.197 [0.181, 0.216] | 0.000 [0.000, 0.000] |  |
| drift | phde | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| drift | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| drift | phde | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |
| drift | kalman | M1 wear MAE | 0.198 [0.180, 0.218] | 0.192 [0.175, 0.210] | -0.006 [-0.010, -0.002] |  |
| drift | kalman | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| drift | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| drift | kalman | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |

### 2.2 Missing estimates, censoring and scoring denominators (per arm; identical in both arms)

Day counts are counted from the archived daily table by `scripts/twin/a4_verify.py`
(`derived/day_counts_recomputed.csv`). For fleet and bearing they **differ from the
eligible and missing day counts in `a4_results.json`**, which are overstated. See the erratum
in section 2.5. Every other count, every value and every interval is confirmed.

| Scenario | Engine | M1 eligible / available / missing days | M2 eligible / available / missing days | Censored wells | M4 due / available / missing | Covered only via open interval (O / I) |
|---|---|---|---|---|---|---|
| fleet | phde | 6452 / 6152 / 300 | 1146 / 1146 / 0 | 0 | 455 / 435 / 20 | 343 / 342 |
| fleet | kalman | 6452 / 6452 / 0 | 1146 / 1146 / 0 | 0 | 455 / 455 / 0 | 331 / 305 |
| healthy | phde | 7300 / 7000 / 300 | n/a (no eligible day) | 20 | 520 / 500 / 20 | 500 / 500 |
| healthy | kalman | 7300 / 7300 / 0 | n/a (no eligible day) | 20 | 520 / 520 / 0 | 520 / 520 |
| wear | phde | 7300 / 7000 / 300 | n/a (no eligible day) | 0 | 520 / 500 / 20 | 484 / 484 |
| wear | kalman | 7300 / 7300 / 0 | n/a (no eligible day) | 0 | 520 / 520 / 0 | 501 / 503 |
| bearing | phde | 3228 / 2928 / 300 | 1956 / 1956 / 0 | 0 | 221 / 201 / 20 | 27 / 27 |
| bearing | kalman | 3228 / 3228 / 0 | 1956 / 1956 / 0 | 0 | 221 / 221 / 0 | 13 / 9 |
| drift | phde | 7300 / 7000 / 300 | n/a (no eligible day) | 20 | 520 / 500 / 20 | 500 / 500 |
| drift | kalman | 7300 / 7300 / 0 | n/a (no eligible day) | 20 | 520 / 520 / 0 | 520 / 520 |

- Every available day was paired: availability was the same in both arms.
- No assessment was unscorable. All available assessments were jointly scorable.
- M2 is n/a where no well had bearing damage (healthy, wear, drift), as registered.
- In the fleet scenario, M2 has paired days in 11 of the 20 wells.

### 2.3 Finite versus open-ended RUL intervals (post-hoc, descriptive)

Derived from the archived `a4_assessments.csv` by
[`scripts/twin/a4_coverage_breakdown.py`](../../../../scripts/twin/a4_coverage_breakdown.py).
Nothing was re-simulated. This split is **not** a registered metric. It breaks the registered M4
denominator into intervals with a finite upper end and intervals whose upper end lies beyond the
365-day advisor horizon (open-ended). Output: [`derived/coverage_finite_vs_open.csv`](derived/coverage_finite_vs_open.csv).
The "all" column reproduces the registered M4 values.

| Scenario | Engine | Arm | Scorable | Finite: n / covered / coverage | Open-ended: n / covered / coverage | All (M4) |
|---|---|---|---|---|---|---|
| fleet | phde | O | 435 | 74 / 66 / 0.892 | 361 / 343 / 0.950 | 0.940 |
| fleet | phde | I | 435 | 74 / 66 / 0.892 | 361 / 342 / 0.947 | 0.938 |
| fleet | kalman | O | 455 | 79 / 78 / 0.987 | 376 / 331 / 0.880 | 0.899 |
| fleet | kalman | I | 455 | 76 / 76 / 1.000 | 379 / 305 / 0.805 | 0.837 |
| healthy | phde | O and I | 500 | 0 / – / n/a | 500 / 500 / 1.000 | 1.000 |
| healthy | kalman | O and I | 520 | 0 / – / n/a | 520 / 520 / 1.000 | 1.000 |
| wear | phde | O and I | 500 | 16 / 8 / 0.500 | 484 / 484 / 1.000 | 0.984 |
| wear | kalman | O | 520 | 19 / 12 / 0.632 | 501 / 501 / 1.000 | 0.987 |
| wear | kalman | I | 520 | 17 / 13 / 0.765 | 503 / 503 / 1.000 | 0.992 |
| bearing | phde | O and I | 201 | 131 / 107 / 0.817 | 70 / 27 / 0.386 | 0.667 |
| bearing | kalman | O | 221 | 139 / 136 / 0.978 | 82 / 13 / 0.159 | 0.674 |
| bearing | kalman | I | 221 | 138 / 137 / 0.993 | 83 / 9 / 0.108 | 0.661 |
| drift | phde | O and I | 500 | 0 / – / n/a | 500 / 500 / 1.000 | 1.000 |
| drift | kalman | O and I | 520 | 0 / – / n/a | 520 / 520 / 1.000 | 1.000 |

"O and I" rows: both arms have identical counts. An open-ended interval misses only when the
well fails before the interval's lower end. Finite-interval coverage is computed on a subset
chosen by the engine's own output, so it is not an unbiased calibration estimate. Counts are
small (wear: 16–19 finite intervals).

### 2.4 Interpretation

Everything here is synthetic validation inside the simulator that generated the data. Both
engines know its well model and pump curve exactly. None of it is evidence about real ESPs.

- **PHDE and the prior.** PHDE's wear-trend estimator does **not** use the fleet prior. M1 is
  therefore identical in both arms by construction, and A4 cannot measure prior sensitivity
  for PHDE wear estimates. The prior enters PHDE only through the bearing estimate and the
  advisor. There, the differences were at most 0.002 (M2, M4). This is limited prior
  sensitivity under one alternative prior on synthetic wells. It is **not** evidence that PHDE
  is robust in general.
- **Kalman benchmark and the prior.** The Kalman benchmark does use the prior, and it is worse
  with the independent prior on the fleet scenario: coverage −0.062 [−0.089, −0.037], wear error
  +0.011 [0.005, 0.017]. The coverage loss comes from open-ended intervals (0.880 → 0.805). This
  is the clearest sign in A4 that the oracle prior was helping an estimator.
- **Bearing coverage of about 67 % against the nominal 80 %.** Both engines under-cover in the
  bearing scenario, in both arms. The shortfall is in open-ended intervals: their lower end lies
  beyond the true failure day in 43 of 70 PHDE cases and 69–74 of 82–83 Kalman cases. In those
  assessments the advisor predicts survival past the horizon for pumps that fail earlier, which
  is an **optimistic** error. Finite intervals cover at 0.82 (PHDE) and 0.98–0.99 (Kalman). The
  prior is not the cause, since the shortfall is the same in both arms. The likely cause is how
  the advisor projects bearing damage growth. That is a finding to report and investigate later,
  not to tune in Phase A.
- **Healthy and drift coverage of 100 %.** All 20 wells in each scenario are right-censored (no
  modeled failure by day 2000), and every scorable interval is open-ended. Every assessment is
  "covered" because the open interval cannot be contradicted by a censored well. This shows
  **no** calibration. It only shows that the advisor did not predict an early failure where none
  occurred.
- **Wear scenario.** The few finite PHDE intervals covered 8 of 16. M4 = 0.984 is carried by
  open-ended intervals.
- **No false wear alerts** in any well, scenario, engine or arm (M3 = 0/20 everywhere).

### 2.5 Erratum: overstated eligible and missing day counts (D-38, accepted by the owner 2026-12-11)

**Finding.** The independent recomputation (`scripts/twin/a4_verify.py`, which does not import the
harness) reproduces all 34 checked cells: every M1–M4 value, every interval, every M3 count,
every M4 score, denominator, censoring count and joint count, the per-well measurement
identity and all manifest hashes. It finds one defect. In `a4_results.json`, the M1 and M2
**eligible-day and missing-day counts** for the fleet and bearing scenarios are overstated:

| Cell | Reported eligible / missing (O = I) | Counted eligible / missing (O = I) |
|---|---|---|
| fleet phde M1 | 7300 / 1148 | 6452 / 300 |
| fleet kalman M1 | 7300 / 848 | 6452 / 0 |
| fleet phde and kalman M2 | 3696 / 2550 | 1146 / 0 |
| bearing phde M1 | 4980 / 2052 | 3228 / 300 |
| bearing kalman M1 | 4980 / 1752 | 3228 / 0 |
| bearing phde and kalman M2 | 4380 / 2424 | 1956 / 0 |

**Cause.** The harness counts days with `pivot_table(..., dropna=False)`. That builds every
(well, day) combination, including days after a well's first modeled failure, which are not
observed. Only fleet and bearing have failures within 365 days, so only they are affected.

**Effect.** Reporting only. The available and paired day counts, and therefore every M1 and M2
value and interval, use only observed days and are correct. M3 and M4 do not use these counts.

**Handling.** `a4_results.json` and `a4_results.md` stay exactly as the run wrote them (hashes
unchanged). Section 2.2 shows the counted values. The harness fix and a regression test go into
the A5 PR. A4 is not rerun.

## 3. PA-G3 criteria (registration section 8)

| # | Criterion | Status |
|---|---|---|
| 1 | Separate execution approval after the registration was merged | PASS (19:49Z, D-37; D-36 for the macOS condition) |
| 2 | Clean, recorded commit; registered command | PASS (b27673d; `run-record/`) |
| 3 | Manifest with commit, command, configuration, Python, platform, versions, package hash, start and end times | PASS (`a4_manifest.json`) |
| 4 | Measurement identity for every well | PASS |
| 5 | Every cell with counts and intervals; n/a with its reason | PASS, with an erratum: eligible and missing day counts corrected from the archived data (section 2.5, D-38) |
| 6 | Files archived with SHA-256 in this folder | PASS |
| 7 | No value in sections 2–7 changed; deviations recorded in the register before merge | PASS (D-37 lists D1–D5 and D-36) |

PA-G3 is **PASS** on these criteria, subject to the owner's review of this PR.

## 4. Deviations (accepted by the owner 2026-12-11 19:49Z)

- **D1.** One extra full-size timing run on non-reserved seeds 900–919 before the registered run.
  No metric was read; its outputs were deleted.
- **D2.** The smoke run wrote to `/tmp/a4_smoke` instead of `outputs/a4_smoke`.
- **D3.** The daily table is stored as one gzip per scenario (`daily/`), in addition to the
  section 8 files, to stay under the repository's 1 MB file limit.
- **D4.** PRs #39 and #40 were merged by Claude on the owner's instruction.
- **D5.** Stale installed package metadata (0.4.0) before reinstalling. Resolved for the run:
  metadata and imported module both report 0.5.0.
- **D-36.** The run started without macOS CI passing on `main`, by owner decision. PA-G1 remains
  BLOCKED.

## 5. Limitations

- Synthetic wells. Both engines know the simulator's well model and pump curve exactly.
- One independent prior, chosen procedurally by an author who could see the truth prior.
  Independence is procedural, not externally established.
- The PHDE wear-trend estimator does not use the fleet prior, so A4 cannot show prior sensitivity
  there.
- Section 2.3 is post-hoc and descriptive, derived from the archived outputs.
- Open-ended intervals are scored by the convention of registration 6.2. Healthy and drift
  coverage comes entirely from open intervals.
- Intervals are descriptive. 20 wells per scenario.
- One platform (Linux x86_64). Results on other platforms may differ in the last bits.
