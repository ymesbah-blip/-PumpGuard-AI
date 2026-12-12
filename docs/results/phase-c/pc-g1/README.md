# v0.6 Phase C, PC-G1: truth generator evidence package

> **Synthetic only, development seeds only.** Everything here comes from the Phase C truth
> generator run on development seed IDs 0–49 with the public development entropy
> (`0x5048415345430000`). No evaluation seed ID (30000–39999) was generated and no evaluation key
> was read. This is evidence about the **generator and its controls** (evidence class E1). It is
> not evidence of real ESP diagnostic accuracy, field reliability or safe industrial operation.

Registration: [`v06-phase-c-registration.md`](../../../research/v06-phase-c-registration.md)
(D-43). Gate criterion (definition §4): *"Truth generator. Physics-consistency checks,
isolation and leakage tests (including deliberate positive leakage controls) and
byte-identity of defaults and history all pass. Independent verifier agrees. 3-OS CI on
`main`."*

## 1. What was built

| Part | Where | Registration |
|---|---|---|
| Seeds, keys, substreams | `src/pumpguard/phasec/streams.py` | §5 |
| Nominal model, as-installed curves, physical validity | `src/pumpguard/phasec/model.py` | §2, §3.1 |
| Truth generator (CW1 mismatch, D-H1–H3, D-M1–M3, F1–F4, V1/V2, N) | `src/pumpguard/phasec/truthgen.py` | §3 |
| Engine runner on measurements only, instrumentation, S3 baseline | `src/pumpguard/phasec/harness.py` | §6, §7.4, §4.1 |
| A-orc site from truth (the only bridge) | `src/pumpguard/phasec/oracle.py` | §6.1 |
| Truth-randomisation identity, static import check | `src/pumpguard/phasec/controls.py` | §11 |
| Independent verifier (no `pumpguard` import) | `scripts/phasec/verify_truthgen.py` | §2, §3.4 |
| Deliberately leaky test-only engine (positive control) | `tests/phasec_leaky_engine.py` | §11 |
| Tests | `tests/test_phasec_truthgen.py`, `tests/test_phasec_isolation.py` | §2–§5, §11 |
| This package | `scripts/phasec/pc_g1_package.py` | — |

No engine, advisor, default scenario, timeline, historical result, protocol document,
`bandselect/` file or frozen protocol script was changed.

## 2. Criteria

| Criterion | Result | Evidence |
|---|---|---|
| Synthetic BEP and Q_ref recomputed by the independent verifier, rel 1e-9 | **PASS** | Generator 1140.418907990135 / 1108.7406049904089 bbl/d; verifier (exact least-squares cubic, 50-digit decimal) 1140.4189079901348 / 1108.7406049904089 bbl/d |
| Independent verifier agrees on every development well | **PASS** | 850 wells (17 cells × 50), 6,832,991 checks, 0 failures, 0 threshold ties; largest relative difference 1.2e-12 (`verifier_summary.json`). Scope: the verifier does **not** re-derive the vibration calibration table; it takes that table from the export as data |
| Physical validity of every truth curve (V1) and at every simulated operating point | **PASS** | 630,358 operating days: 0 violations of H > 0, P > 0, 0 ≤ η < 1; bounding curves (±3σ) valid; negative control flagged |
| Exact identity d_tot = w + δ_op − w·δ_op (D-H1, D-H3) | **PASS** | max abs error 3.9e-16 |
| Severity matching (D-H2 r_L, D-H3 k_e) | **PASS** | max abs error of w(365) − r_w·365: 1.0e-12 (D-H2), 9.2e-13 (D-H3) |
| D-M2 fails on D-M1's day | **PASS** | 47 of 47 bearing failures on the same day (same seed, R0 vs B2) |
| Non-degrading population (N0, N2) | **PASS** | 100 wells: w, b and w_ref identically 0 |
| Daily order: no measurement on the event day; monitoring stops | **PASS** | 0 wells with a measurement on or after the event day; 0 wrong counts |
| Rejection (V1/V2, 20 attempts), generation failure, numerical failure N never an event | **PASS** | unit tests; N is excluded and never counted as an event or as "no false alert" |
| Import-graph isolation (engines, advisor, exporters, harness) | **PASS** | no `pumpguard.twin` module imports `phasec`; the harness has no truth import, name or attribute; only `oracle.py` and `controls.py` import the generator |
| Truth randomisation gives byte identity (H6.1, E1) | **PASS** | exact inventory: arms A-def, A-match, A-0.5 and A-2, 6 base wells each (the first wells of P2, W2, F2 and R0 with ≥ 200 measured days), 3 donors per well, first 200 days. The other development wells were **not** truth-randomised. Extended to every hidden field in the [supplementary evidence](../pc-g1-supplementary/README.md) |
| Positive leakage controls are detected | **PASS** | static check reports the leaky engine's truth import and `.params` read; dynamic check: outputs differ under truth randomisation |
| Oracle confinement | **PASS** | truth reaches an engine only through `oracle.oracle_site` (A-orc); all other arms use the nominal site |
| Read-only instrumentation (§7.4) | **PASS** | 6 of 6 wells byte-identical with and without; captured particles reproduce the advisor's p̂(365) exactly |
| Commissioning causality (§4.1) | **PASS** | baseline identical after perturbing every reading from day 16; perturbing day 5 changes it (positive control) |
| Key hygiene | **PASS** | key checked against its commitment before use; no key, hex form or entropy integer in any repr, error, log, stdout/stderr or export (test with a throwaway key on a development seed ID) |
| Development-key output pinning (NumPy recorded) | **PASS** | `test_development_key_outputs_are_pinned`, `test_pinned_development_well`; NumPy 2.5.3 |
| Byte identity of defaults and history | **PASS** | 159 files (viewer data, `docs/results/`, `docs/protocol/`, `bandselect/`, frozen protocol scripts) match `main` at `3d0e2b8`; the committed default timeline still equals a fresh run (`tests/test_twin.py`); tags `v0.5.0` = `d5f8965`, `v0.5-g6-run` = `5fc3f8d` |
| Full test suite, lint, types | **PASS** (local, Linux) | 988 tests before the last added test; `ruff`, `ruff format`, `mypy` clean |
| 3-OS CI on `main` (Linux, Windows, arm64 macOS) | **NOT VERIFIED** | only after the merge; macOS does not run on pull requests. D-36 is not extended |

## 3. Findings recorded in PC-G1

1. **Negative wear is clipped by both frozen engines** (registration §7.2). PHDE reports
   `max(trend level, 0)` (`phde.py`, `_hydraulic`), and the Kalman filter clamps its wear state
   at 0 (`estimator.py`, `WearFilter`). On P2 wells with an apparent negative deficit
   (a_H > 0) both report exactly 0. PHDE's wear-rate slope is not clipped; the Kalman wear-rate
   state is not clipped and was negative in 77 assessments of the 6-well sample. Signed-bias
   analyses must account for this truncation.
2. **PHDE's bearing-growth clip uses fixed bounds** [1e-4, 0.2] per day (`phde.py`,
   `_bearing_trend`), not the prior's growth range as registration §7.4 states. This is an
   erratum in a descriptive sentence; no procedure changes. It is recorded separately in
   [`v06-phase-c-errata.md`](../../../research/v06-phase-c-errata.md) (E-1); the frozen
   registration is unchanged. The harness records
   `growth_clipped_derived` = (source is "trend" and the value equals one of these bounds),
   labelled *derived*, because the frozen code exposes no clip flag. 0 of 21 trend assessments
   in the sample were clipped.
3. **A-orc is a partial model oracle.** The frozen engines take one site at construction. A-orc
   therefore uses the true as-installed curve with the day-0 well and the day-0 density; later
   depletion and density changes are not given to it.
4. **Coverage limitation: F3 and F4 did not occur** in the 850 development wells (events were F1
   and F2 only). The F3 logic and the verifier's 50-digit checks are exercised by constructed
   known-answer cases only. At `77d17b8` the 50-digit check covered the uniform-wear families
   only; the D-H2 check was added in the targeted corrections (supplementary evidence).
5. **Preliminary acceptance rates** (descriptive; the PC-G2 freeze record is the registered
   report): every cell accepted 50 of 50 attempts except W3, which accepted **50 of 57
   attempts** (0.877; 7 V1 rejections on u_PI or u_f). Successful well generation was **50 of
   50 wells** in every cell, W3 included (no generation failure). The formal W3 acceptance
   decision is deferred to the PC-G2 freeze record; the W3 distributions are not changed.

## 4. Implementation choices (for review)

Where the registration leaves a detail open, these choices were made. None changes a
registered value.

| # | Choice |
|---|---|
| I1 | Substream 1 draws, always all and always in this order: z_H, z_Q, u_eP, z_PI, u_rd, z_f, u_ρ, u_rw, standard exponential for onset, u_λ. Grades scale the standard draws, so one seed ID gives common random numbers across cells. a_Q = σ_Q(0.5 z_H + √0.75 z_Q). |
| I2 | Substreams 2–4 are drawn as whole blocks (wear noise, three gauges, vibration) of length T_truth; day d uses row d − 1, independent of when the event happens. Substream 5 (S1 schedule) is defined but unused: PC-G3 runs S0 only. |
| I3 | D-H3 matching runs the deterministic path on the nominal pump and nominal well (the "M0 trajectory") for every cell, including C2. D-H3 and D-M3 use the previous day's operating point (explicit Euler). |
| I4 | In the matching bisections, a bracket value where w_ref(365) is not evaluable (D-H2) or the path loses its operating point (D-H3) counts as "too much degradation"; matching fails (V1) if the converged value is not evaluable or there is no root. |
| I5 | The operating point is sought on the curve domain [0, Q_max,inst]. A pump head above the system head at the curve end, or below it at zero flow, is "no admissible root" (F3). The system curve is not truncated at zero intake pressure; an intake below 5 bar is F4. |
| I6 | D-H1 and D-H3 operating points use the end-sign test and Brent (relative 1e-12): G is strictly decreasing, so the end test decides existence. The 2,001-point grid is used for D-H2, as registered. |
| I7 | δ_op and d_tot are "not evaluable" (null) when Q_op lies beyond the nominal curve's domain; no extrapolation. |
| I8 | Bearing onset is the first day d ≥ 1 with d ≥ T_on; D-M2 is evaluated in closed form at integer τ, with b = ∞ (failure) when the base is ≤ 0. |
| I9 | Truth runs to T_truth = 2,000 d or the event; measurements to T_mon = 730 d (both ⟨P⟩, fixed in PC-G2). Q_UL is the registered 469.7 bbl/d (the nominal 0.4 × 1,174.257 = 469.703). |
| I10 | Instrumentation reads the particle outcomes by wrapping the advisor instance's `sample_futures_with_modes`, which returns the same arrays; no engine or advisor code changes. |
| I11 | The S3 commissioning baseline used for the causality test is the mean of the routine readings of days 2–15 and their mean apparent head deficit against the nominal curve. CW3 (PC-G2) may refine it; the causality test applies to any version. |

## 5. Files

| File | SHA-256 |
|---|---|
| `package_summary.json` | `5cfb8b4f788eb77855a065d5d1960f14599a1826a043cd45f42d7a9230b254ef` |
| `verifier_summary.json` | `1491db77aa1e83cd99b91fd9b2d90e2df9c0b3847a0ba6bbb58107d12ab48c0f` |
| `run_log.txt` | `b373b4ec8825acfeacae5caf57d42ee72b02501041046964fd62dbdb7021c645` |
| `pc_g1_export.json.gz` (full truth export, 65.7 MB, kept outside the repository) | `8bc2c15a88a5949b703219105eb2a670add564f99334c125f1e0fb7df4cb4fee` |

Produced by `python scripts/phasec/pc_g1_package.py --wells 50 --iso-wells 6` from commit
`77d17b8` (clean tree), Python 3.13.18, NumPy 2.5.3, SciPy 1.18.1, Linux x86-64, runtime 314 s.
The verifier test for constructed F3 cases was added after the run; no generator code changed.

## 6. Targeted corrections (owner review 2026-12-12 18:54Z)

The original run above (commit `77d17b8`, hashes in section 5) is preserved unchanged. The
corrections and their evidence are separate: [`../pc-g1-supplementary/README.md`](../pc-g1-supplementary/README.md).
Text in sections 2 and 3 was relabelled as the owner asked (verifier scope, randomisation
inventory, partial model oracle, coverage limitation, W3 attempts versus wells, erratum).

## 7. Status

PC-G1 closes only by the owner, after this PR is merged and Linux, Windows and arm64 macOS CI
pass on `main`. PC-G2 (identifiability, precision and the development freeze record) has not
started. PC-G3 and PC-G4 are not authorised; KEY-G3 and KEY-G4 stay with the owner. Phase B
stays open and manufacturer-dependent work stays BLOCKED.

**Closure (2026-12-12):** PC-G1 closed under D-44 after owner acceptance, the merge of PR #49
(`33df99f`) and CI run 49016895932 passing on Linux, Windows and arm64 macOS.
