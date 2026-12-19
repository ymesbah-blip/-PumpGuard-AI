# v0.7 Phase D: Freeze 1 record

Status: **Freeze 1 committed** (PD-G0a v3.1 §10.1 step 2). Synthetic evidence only (E1/E2).

The owner accepted the PD-G0a v3.1 registration and the Phase D definition v2.3 on
2026-12-18 (15:18Z). Both are kept outside the repository until PD-G0b, when the planning
outputs, the chosen sample sizes and the BH assumption are frozen and published.

This record lists what Freeze 1 contains, the implementation choices made where the
registration is silent, and how the frozen state is identified. The commit hash and the
SHA-256 of every Freeze 1 file are recorded in
[`../results/phase-d/freeze1/freeze1-hashes.json`](../results/phase-d/freeze1/freeze1-hashes.json)
**before any planning well (seed IDs 2000–2999) is generated**.

Nothing in Freeze 1 changes a default, a margin, a frozen result, a registration or a tag.
No KEY-D exists, no reserved evaluation well has been generated and no registered
evaluation has run.

## 1. Contents

| Registration section | Files |
|---|---|
| §1 arms (BASE, D1-C, D2-C; PHDE + advisor only) | `src/pumpguard/phased/harness.py` |
| §4 D1 growth-form mixture | `src/pumpguard/phased/d1.py` |
| §6 D2 offset with propagated SD | `src/pumpguard/phased/d2.py` |
| §5, §7.3, §8 derived quantities | `src/pumpguard/phased/scoring.py` |
| §7–§9 decisions | `src/pumpguard/phased/decision.py` |
| §10.2 planning wells | `src/pumpguard/phased/streams.py` |
| §10.3 records (truth side) | `src/pumpguard/phased/records.py` |
| §10.3–§10.7 planning study | `src/pumpguard/phased/planning.py`, `scripts/phased/planning_records.py`, `scripts/phased/planning_study.py` |
| §10.8 benchmark | `scripts/phased/benchmark.py` |
| §4.6 independent forecast verifier | `scripts/phased/verify_d1_forecast.py` (no `pumpguard` import) |
| §6 E1 tests | `tests/test_phased_d2.py`, `scripts/phased/e1_d2_montecarlo.py` |
| §4 E1 tests | `tests/test_phased_d1.py` |
| Identity and isolation | `tests/test_phased_identity.py` |
| Planning and decision code | `tests/test_phased_planning.py` |

## 2. Identity guarantees (tested)

- With no option, every PHDE field and every advisor output equals
  `pumpguard.phasec.harness.run_engines` and the frozen Phase C fixture
  `tests/data/phasec_pc_g4_frozen_baseline.json.gz` (rel 1e-9).
- D1-C leaves daily wear, SD, alerts and flags unchanged. The advisor's hydraulic draws
  (stream 17) and underload-trip days are byte-identical to BASE. Where D1 is ineligible
  the advisor output is byte-identical to BASE.
- D2-C leaves the advisor unchanged and reproduces the CAND-2 point estimate exactly.
- Engines, the advisor, `harness`, `d1`, `d2` and `streams` never import the truth
  generator. Only `records` imports it (import-graph test). Randomising the truth leaves
  every operational output unchanged.
- Planning wells are refused outside seed IDs 2000–2999.

## 3. Implementation choices where the registration is silent

These were fixed at Freeze 1, before any planning well existed. None was chosen on a
planning outcome.

1. **Interval quantiles** (recorded as implementation deviation D-61 from registration v3.1
   §4.5, which names the advisor's `np.percentile` convention; the advisor outputs keep it,
   only the scored q10/q90 differ). q10/q90 are the Phase C order statistics of the 300 particle fail
   days (`interval_from_particles`: the ⌈0.1n⌉-th and ⌈0.9n⌉-th smallest; 366 = no
   failure within the horizon). Finite means q90 ≤ 365.
2. **Invalid F-pow draws.** A draw outside the bounds or with a log argument ≤ 0 at the
   assessment day is redrawn up to 20 times, then clipped to the bounds. If the clipped
   draw's argument is still ≤ 0, the damage has passed the form's finite-time singularity,
   so the particle's bearing day is 0. Every case is counted. All comparisons are made in
   log space, so the handling is deterministic and finite (tested).
3. **q10 exceedance** (PC-G4 convention): among jointly available assessments with an
   observed outcome or censoring at ≥ 365 d, the share with outcome < q10.
4. **Interval score** (α = 0.2) on finite intervals with an observed outcome. The guard is
   the ratio of the arms' mean interval scores minus 1.
5. **Median relative finite width.** Per well, the mean of width_c / width_b over jointly
   finite assessments (widths floored at 1 d). The statistic is the well-weighted median of
   that per-well value over wells that have one.
6. **False alert** (§7.3): an alert start on a day with w_ref < 0.05. Detection is the first
   alert start in [t*, t* + H − 1]; a miss has delay H = 180.
7. **Wear days**: days ≥ 30 up to the last measured day, min(T_mon, e − 1).
8. **A1-D1/T1-D1** edit only assessments with an observed outcome (a censored miss has no
   outcome to move a bound to); π is solved on the expected unit sums.
9. **U1/U2** edit k = ⌈max(target − c0, 0)·n⌉ wells, where c0 is the observed contrast. This
   equals the registered ⌈0.05n⌉ when c0 = 0 and attains the target otherwise.
10. **U3** uses the smallest whole-day shift s ≥ 30 whose restricted-delay contrast reaches
    +30 d (the registered +30 d shift when that suffices).
11. **A1-D2/T1-D2 and U4/U5** are applied to the target cell(s) named in §10.4 only.
12. **Target attainment.** Every solved scenario constant is checked on the full planning
    block. Deterministic edits must attain the target within the bisection tolerance.
    Random edits must have a mean statistic over 200 transformation draws within
    0.005 + 2 MC-SE of the target. Otherwise the scenario is reported as **infeasible** for
    that cell, with the reason, and is not simulated.
13. **BH proxy.** In the planning study the BH cell is the B2 planning block under RNG cell
    index 5. It is an unverified proxy, labelled as such in every output, and is not
    evidence of power on the held-out family. The B2-conditional result (B2 at Holm level
    0.00625, BH-specific guards assumed to pass) is reported alongside.
14. **Bootstrap weights** are multinomial counts drawn as `integers` + `bincount`
    (equivalent distribution to `multinomial`, faster).
15. **Candidate failures.** A numerical failure in a Phase D option makes that option's
    outputs missing from that day on (D2: wear and SD; D1: assessments). The well stays in
    the analysis with missing values, handled by the §7.5 missingness rules.

## 4. E1 tests

The registered E1 tests (PD-G0a v3.1 §6 table and the D1 tolerances) are run from the
Freeze 1 commit. The pytest tests run in CI. The D2 Monte Carlo tests run once with
`scripts/phased/e1_d2_montecarlo.py` (10,000 series per setting, fixture entropy
`bytes(range(132, 164))`), and their output is stored in
[`../results/phase-d/freeze1/`](../results/phase-d/freeze1/).

Per §10.1 the planning study runs only if every E1 test passes and the projected cost is at
most 24 CPU-hours. Otherwise the owner decides.

## 5. E1 outcome (run 2026-12-18 from cce1a92)

All D1 E1 tests and all deterministic D2 E1 tests pass (pytest, CI). The D2 Monte Carlo
tests **do not all pass**: 8 of 21 pass, 13 fail
([`e1_d2_montecarlo.txt`](../results/phase-d/freeze1/e1_d2_montecarlo.txt)).

| Test | Result (MC-SE ≈ 0.007 for ratios, ≤ 0.005 for coverage) | Band |
|---|---|---|
| Contrast variance, iid, d = 60 / 120 / 300 | 0.949 / 0.938 / 0.935 | [0.95, 1.05] FAIL |
| Contrast variance, AR(1) ρ = 0.3 | 1.055 / 1.087 / 1.084 | [0.90, 1.10] PASS |
| Contrast variance, AR(1) ρ = 0.6 | 1.211 / 1.204 / 1.228 | [0.90, 1.10] FAIL |
| Contrast variance, AR(1) ρ = 0.9 | 1.824 / 1.909 / 1.892 | [0.90, 1.10] FAIL |
| Theil–Sen vs surrogate, iid | 0.940 / 0.949 / 0.949 | [0.90, 1.10] PASS |
| Pre-test coverage, z_true = 0 / 1 / 2 / 3 / 4 / 6 | 0.961 / 0.714 / 0.522 / 0.634 / 0.834 / 0.967 | [0.93, 0.97] FAIL at 1–4 |

Diagnosis (development fixture only; nothing tuned):

- The quadratic-form variance is exact when the true ρ and σ are plugged in (ratio ≈ 1.00 in
  a development check). The failures come from the **plug-in estimates** from 28
  calibration residuals: the lag-1 residual autocorrelation is biased low and the OLS
  residual scale s_C underestimates σ under positive autocorrelation, so V1 is too small
  when ρ ≥ 0.6. Under iid noise the predicted SD is slightly too large (ratio 0.94).
- The pre-test failures at z_true 1–4 are a **bias**, not a variance, problem. When the
  3-SE rule does not fire, the point estimate keeps the whole true offset, which the
  mixture variance (weight π̂ on Ô²) does not cover. This is a property of the CAND-2 point
  estimate, which the registration keeps unchanged.

Per §10.1 the planning study does **not** run. The timing benchmark on planning wells is
also held, so that any revised Freeze 1 can still be recorded before any planning well is
generated. The owner decides how to proceed.

## 6. Freeze 1b: D1 only (owner decision 2026-12-19)

After the D2 revision analysis (D2 variance fixable with a joint AR(1) REML estimate, but no
pre-test variant meets every registered requirement, and D2 wear-SD coverage on development
P2 wells is about 0.72 against the 0.85 guard), the owner decided on 2026-12-19 (13:11Z):
**D1 proceeds now; D2 returns to definition.**

Freeze 1b changes only the planning scope. The D1, D2, decision and scoring code is
unchanged:

- `planning.WORK_PACKAGES = ("D1",)`. Only D1 scenarios are solved and simulated.
- Planning wells are generated for R0 (2000–2299), B2 (2300–2499) and B3 (2500–2649) only,
  with arms BASE and D1-C. The P2 and N2 blocks (2650–2999) are not generated; they stay
  reserved for a future D2 plan.
- Grid n_D1 ∈ {100, 200, 300, 400, 600, 800}, with n_D2 = 0 in the RNG key and
  n(R0) = n_D1 (§10.6 item 2 with no D2).
- Allocation (`planning.allocate_d1`): the smallest n_D1 with P(accepted | A1-D1) ≥ 0.80
  (B2, conditional on the BH-specific guards) and P(rejected | U_k) ≥ 0.80 for every feasible
  U4, U5 and U6. If A1-D1 is infeasible, no size qualifies; this is reported and the owner
  decides.
- The type-I check covers T1-D1 only.

The D2 code stays in the package as committed at Freeze 1, unused by the planning study.
The Freeze 1b commit and file hashes are recorded in
[`../results/phase-d/freeze1/freeze1b-hashes.json`](../results/phase-d/freeze1/freeze1b-hashes.json)
before any planning well is generated.

## 7. PD-G0b outcome (owner, 2026-12-19 20:08Z)

The owner's independent review accepted the negative development-planning results.
**PD-G0b does not pass** for the current D1 and D2 candidates (D-60). Both are archived
without retuning, rerunning or loosening any margin. Next steps:

- a prospective D1 redesign, designed on development wells 0–999 only, followed by a new
  freeze and a fresh planning block;
- a separate D2 definition revision.

No KEY-D, reserved evaluation wells, default changes or registered execution.
