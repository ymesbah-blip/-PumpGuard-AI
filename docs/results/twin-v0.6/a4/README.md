# A4 results: oracle prior (O) vs independent prior (I), synthetic twin

> Synthetic digital-twin run: invented wells, invented pump curve. Not a measurement, not
> calibrated to any real ESP, not for operational decisions.

The registered A4 experiment of v0.6 Phase A, run **once**, as registered in
[`docs/research/v06-a4-preregistration.md`](../../../research/v06-a4-preregistration.md) (D-35).
Every registered result is reported here, including those that favour neither arm.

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

All 40 cells (5 scenarios × 2 engines × 4 metrics) with both arms, the paired difference I − O
and 95 % percentile bootstrap intervals over wells (2000 resamples, seed 20261211;
descriptive, no tests) are in [`a4_results.md`](a4_results.md). Machine-readable values and all
counts are in [`a4_results.json`](a4_results.json). M1 is in percentage points of head; M2 is on
the 0–1 severity scale; M3 counts wells out of 20; M4 is coverage of the 80 % RUL interval.

### 2.1 What the numbers show

- **PHDE (primary engine): the prior makes almost no difference.**
  - M1 is identical in both arms in every scenario (difference 0.000).
  - M2 and M4 differ by at most 0.002 (fleet M4: 0.940 vs 0.938, difference −0.002
    [−0.012, 0.007]).
  - The PHDE wear trend does not use the fleet prior, so M1 cannot change. This also means A4
    does not test the prior's effect on PHDE wear estimates.
- **Kalman benchmark: the independent prior is worse on the fleet scenario.**
  - M4 coverage: 0.899 (O) vs 0.837 (I), difference **−0.062 [−0.089, −0.037]**.
  - M1: 0.130 vs 0.142, difference **+0.011 [0.005, 0.017]** (higher error with I).
  - Bearing scenario M1: +0.011 [0.006, 0.016]. Drift scenario M1: −0.006 [−0.010, −0.002]
    (lower error with I). The other differences have intervals that include 0 or are 0.
- **M3:** no false wear alert in any well, scenario, engine or arm.
- **Bearing scenario M4:** both engines cover only about two thirds of assessments in both arms
  (PHDE 0.667; Kalman 0.674 vs 0.661). This is low against the nominal 80 %, whatever the prior.
- **Healthy and drift M4 (1.000):** every well is censored and every scorable assessment is
  covered **only because its interval is open** (500/500 PHDE, 520/520 Kalman, both arms). This
  coverage says nothing about calibration.

### 2.2 Missing estimates and censored observations (per arm; identical in both arms)

| Scenario | Engine | M1 eligible / available / missing days | M2 eligible / available / missing days | Censored wells | M4 due / available / missing | Covered only via open interval (O / I) |
|---|---|---|---|---|---|---|
| fleet | phde | 7300 / 6152 / 1148 | 3696 / 1146 / 2550 | 0 | 455 / 435 / 20 | 343 / 342 |
| fleet | kalman | 7300 / 6452 / 848 | 3696 / 1146 / 2550 | 0 | 455 / 455 / 0 | 331 / 305 |
| healthy | phde | 7300 / 7000 / 300 | n/a (no eligible day) | 20 | 520 / 500 / 20 | 500 / 500 |
| healthy | kalman | 7300 / 7300 / 0 | n/a (no eligible day) | 20 | 520 / 520 / 0 | 520 / 520 |
| wear | phde | 7300 / 7000 / 300 | n/a (no eligible day) | 0 | 520 / 500 / 20 | 484 / 484 |
| wear | kalman | 7300 / 7300 / 0 | n/a (no eligible day) | 0 | 520 / 520 / 0 | 501 / 503 |
| bearing | phde | 4980 / 2928 / 2052 | 4380 / 1956 / 2424 | 0 | 221 / 201 / 20 | 27 / 27 |
| bearing | kalman | 4980 / 3228 / 1752 | 4380 / 1956 / 2424 | 0 | 221 / 221 / 0 | 13 / 9 |
| drift | phde | 7300 / 7000 / 300 | n/a (no eligible day) | 20 | 520 / 500 / 20 | 500 / 500 |
| drift | kalman | 7300 / 7300 / 0 | n/a (no eligible day) | 20 | 520 / 520 / 0 | 520 / 520 |

- Every available day was paired: availability was the same in both arms.
- No assessment was unscorable. All available assessments were jointly scorable.
- M2 is n/a where no well had bearing damage (healthy, wear, drift), as registered.
- In the fleet scenario, M2 has paired days in 11 of the 20 wells.

## 3. PA-G3 criteria (registration section 8)

| # | Criterion | Status |
|---|---|---|
| 1 | Separate execution approval after the registration was merged | PASS (19:49Z, D-37; D-36 for the macOS condition) |
| 2 | Clean, recorded commit; registered command | PASS (b27673d; `run-record/`) |
| 3 | Manifest with commit, command, configuration, Python, platform, versions, package hash, start and end times | PASS (`a4_manifest.json`) |
| 4 | Measurement identity for every well | PASS |
| 5 | Every cell with counts and intervals; n/a with its reason | PASS |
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
- The PHDE wear estimate does not use the fleet prior, so A4 cannot show prior sensitivity there.
- Open-ended intervals are scored by the convention of registration 6.2. Healthy and drift
  coverage comes entirely from open intervals.
- Intervals are descriptive. 20 wells per scenario.
- One platform (Linux x86_64). Results on other platforms may differ in the last bits.
