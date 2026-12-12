# PB-G1 supplementary B3 verification: plan (recorded before execution)

**Authorisation.** The owner authorised one supplementary engineering verification run on
2026-12-12 at 14:26Z. It covers all 200 C1 curves and C0.

**What this is.** It verifies the corrected code merged in PR #46 (`4a527f3`). It is **not** a
rerun or replacement of the registered PB-G1 execution (`b712355`, `docs/results/phase-b/g1/`),
which stays as it is. The run happens once. Nothing is tuned after it.

## 1. Execution commit and environment

- **Execution commit:** the commit on `claude/project-thread-t1vn24` that adds this plan and the
  two scripts. Its parent is `main` at `4a527f3` (PR #46 merge). The package code (`src/`) is
  identical to `4a527f3`. The exact SHA is written by the run into `package_summary.json`.
- **Clone:** a fresh clone at that commit, installed with `pip install -e .` into a new virtual
  environment.
- **Clean environment:** `scripts/phaseb/run_clean.sh`. The private folder is hidden and
  checked empty before the run.
- **Output folder:** empty before the run; the script refuses a non-empty folder.
- The Python, NumPy, platform and clean-environment log are written into `package_summary.json`.

## 2. Curves (unchanged)

- **C1:** the 200 registered curves, from `generate_c1(200, 20261213)`, with no parameter
  changed and none regenerated or replaced. The independent side redraws them and checks that
  they equal `docs/results/phase-b/g1/c1_parameters.csv`
  (`registered_parameters_preserved`).
- **C0:** `illustrative_esp_with_power()`.

## 3. Checks

**Grid.** The full 1,000-point evenly spaced reference grid over each curve's domain, at the
reference speed. Each grid flow is scaled by s for the other speeds.

**Speeds.** 40, 50, 60 and 70 Hz, each under both `frequency_ratio` and `rpm_ratio`.
- C1: f_ref = 50 Hz, N_ref = 3,000 rpm.
- C0: f_ref = 60 Hz, N_ref = 3,600 rpm.

**Package side** (`scripts/phaseb/b3_supplementary_package.py`, imports `pumpguard`), for each
curve × speed × basis × grid point:
- **Affinity:** H ∝ s², P ∝ s³, T ∝ s², η unchanged.
- **Density** at 850 vs 1000 kg/m³: brake power and Δp × 0.85.
- **Stages (×250):** head and power × 250, efficiency unchanged.
- **Units**, on every reference-grid value: m³/s ↔ bbl/d, m ↔ ft, Pa ↔ bar, Pa ↔ psi round
  trips, and Δp/(ρg) = H.

**Independent side** (`scripts/phaseb/b3_supplementary_verify.py`, no `pumpguard` import).
Every package value above is recomputed from its own closed forms:
- C1 parameters are redrawn from the seed. C0 uses its own least-squares fit and its own P0.
- Covered: head, power, torque (P/ω), efficiency, power and Δp at 850 kg/m³, 250-stage head,
  power and efficiency, and speeds under both bases.
- Unit conversions are recomputed with its own exact constants, psi from the lbf and inch
  definitions.

## 4. Tolerances (registered, PB-G0a section 7, unchanged)

The comparison rule is |a − b| ≤ atol_q + rtol·max(|a|, |b|).

| Comparison | rtol | atol |
|---|---|---|
| Package-side properties (closed-form class) | 1e-12 | 1e-12 · S_q |
| Independent recomputation vs package values (fitted-value class) | 1e-9 | 1e-9 · S_q |
| Unit conversions vs own constants (closed form) | 1e-12 | 1e-12 · S_q |

S_q is the per-stage reference scale:
- **Head:** H_ref (C1), or the C0 head at Q_r.
- **Power:** P0.
- **Torque:** P0/ω_ref.
- **Pressure:** ρ_ref·g·S_head.
- **Efficiency:** 1.
- **250-stage values:** 250 · S_q.

## 5. Outcome rule and reporting

- **PASS:** every check on both sides passes, with all 201 curves present.
- **Anything else is FAIL.** It is reported with its denominators and first failures, and
  nothing is changed in response.
- **Archived:** both summaries, with every property's checked and failed counts, the largest
  errors and up to 50 failure records each, the run log, hashes and execution metadata.
- **Raw value arrays:** about 0.7 MB per curve. They are kept outside the repository, in project
  storage, and identified by hash.

## 6. Prior script check (disclosed)

A smoke check of both scripts ran before this plan was committed (`--smoke`: C1 curve 0 and C0
only; package 154,000 checks and independent 174,017 checks, 0 failed). Curve 0 and C0 were
already covered on the full grid by the PR #46 supplementary tests. No other curve was evaluated
by these scripts before the run.
