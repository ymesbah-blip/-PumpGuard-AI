# PB-G1 evidence: generic B1/B3 and synthetic-only B4/B5 (v0.6 Phase B)

Registered run of the PB-G0a synthetic suite ([`v06-phase-b-g0a.md`](../../../research/v06-phase-b-g0a.md),
D-41). Synthetic curves only. No manufacturer data was used, opened or available. Code
description: [`docs/stage-model.md`](../../../stage-model.md).

## 1. Run record

| Item | Value |
|---|---|
| Commit | `b712355` (implementation commit; fresh clone, clean status) |
| Install | new virtual environment, `pip install -e .`; pumpguard 0.5.0 from the clone's `src/` |
| Python, NumPy | 3.13.18, 2.5.5 (Linux x86_64) |
| Clean environment | `scripts/phaseb/run_clean.sh`: private folder replaced by an empty tmpfs, checked before the run (`entries=0`, 2026-12-12 12:09:28Z) |
| Output folder | empty before the run |
| Commands | `run_generic_suite.py --out …` (exit 0), then `verify_generic.py … --fixture tests/data/phaseb_reference_values.json` (exit 0) |
| Seed, curves | PCG64 20261213, 200 C1 curves, plus C0 and the C2 cases |

Development runs before this one (disclosed): a 20-curve trial of the suite (12:01:09Z) and verifier while
the code was written, and the 12-curve and 4-curve runs inside the test suite. They use the
first curves of the same seed. This is **prior exposure**: the first 20 of the 200 registered
curves were seen before the registered execution, so the suite is not an untouched evaluation
set (section 4.0).

## 2. PB-G1 criteria

| Criterion | Status | Evidence |
|---|---|---|
| Generic B1 implemented (power, efficiency, torque, Δp, density, stages, speed basis, validity) | PASS | `hydraulics.py`; `tests/test_phaseb_curves.py` |
| B3 properties on all 200 C1 curves and C0 | PASS on what was checked; coverage incomplete | §3; 0 of 36,392 property checks failed. Gaps against registration section 5 (stages on 199 curves, units, grid density, verifier `rpm_ratio`) in 4.5 |
| Complete root search, registered cases R1–R14, N1, N2 | PASS | `tests/test_phaseb_roots.py`; verifier `root_cases:*` |
| Full-system C0 at 3,600 and 3,000 rpm agrees with `solve_operating_point` | PASS | 2.3088889e-3 and 1.3773090e-3 m³/s; differences 1.2e-17 and 1.7e-17 m³/s |
| Validity cases V1–V3 give `invalid_curve` | PASS | V1 η ≥ 1; V2 head ≤ 0; V3 power ≤ 0 |
| D1–D2, S1–S3, B1–B5 | PASS | tests and verifier |
| Synthetic-only B4 (separate PASS / FAIL / NOT VERIFIED, burst ≠ limit) | PASS | `tests/test_phaseb_domains.py`; `domains_b4` in `suite.json.gz` |
| B5 independent verifier agrees (category, count, flags, position, cross residuals) | PASS | `verifier_report.json`: 65 groups, 42,169 checks, 0 failed. Of these, the `op:*` groups (16,200 checks) are exploratory supplementary (section 4.1), and three groups are not independent (section 4.3) |
| Verifier does not import `pumpguard`, no eigenvalue / polynomial code | PASS | `tests/test_phaseb_isolation.py` (AST) |
| Verifier fails on a tampered suite (negative controls) | PASS | 3 tamper tests |
| Runtime file guard (audit hook) | PASS | `tests/test_phaseb_isolation.py` |
| No restricted identifier in tracked files or commit messages (hashes) | PASS | `tests/test_phaseb_isolation.py` |
| Existing tests unchanged; full suite passes | PASS | 846 passed in the clean environment (Linux, local); no existing test edited |
| Checker | PASS | 99/99 |
| CI on Linux, Windows and **macOS on `main`** | NOT VERIFIED | needs the PR CI and then CI on `main` after merge; no D-36 extension |

PB-G1 can close only after the owner's review and macOS on `main`.

## 3. Results

**C1 suite.** 200 curves, none rejected. `eta_max_at_boundary`: 0 of 200 (every efficiency
maximum is interior). Fitted versus analytic values on the 1,000-point grid: largest relative
error 5.1e-15 (power), tolerance 1e-9. Efficiency maximum from the fitted curve versus the
registered η_max: largest difference 6.7e-16.

**B3 properties** (all PASS; closed-form tolerance 1e-12 relative):

| Property | Checks | Largest error |
|---|---|---|
| Affinity head, power, torque, efficiency (40, 50, 60, 70 Hz, both bases) | 4 × 6,432 | 1.0e-15 |
| Torque definition T = P/ω | 6,432 | 0 |
| Density: power and Δp × 0.85, Δp = ρgH | 3 × 804 | 1.6e-16 |
| Stages × 250 (C1 curve 0 and C0) | 16 | 0 |
| Validity on the grid and analytic (H > 0, P > 0, 0 ≤ η < 1) | 4 × 201 | none violated |

**Operating points (exploratory supplementary, see 4.1)** (C1 × 3 synthetic wells × 4 frequencies = 2,400 searches): 2,200 `unique`,
200 `none_pump_head_below_system` (well W2 at 40 Hz, every curve). No `multiple`, tangent,
boundary or cluster outcome occurred on C1; those behaviours are exercised by the registered C2
cases R1–R14, where package, verifier and the registered outcomes agree in all 15 cases.

**C0.** Synthetic power law: P0 = 86.080 W per stage, efficiency maximum 0.60 at
Q = 2.0985e-3 m³/s (x = 0.95035 of Q_r), interior. This is an output of the synthetic curve,
not a BEP.

## 4. Implementation decisions not covered by the registration

Added 2026-12-12 at the owner's request, after the registered run. Nothing was rerun or retuned.
These are **pre-execution implementation decisions** (all were in the code at commit `b712355`,
which produced the registered outputs). They are not retrospectively preregistered cases.

### 4.0 Development trial before the registered execution (prior exposure)

- **What:** a 20-curve run of `run_generic_suite.py --n 20` at 12:01:09Z, and the first run of
  the verifier on its outputs (12:02:59Z, PASS). Outputs were kept outside the repository and
  are not evidence. Smaller runs (12 and 4 curves) also happen inside the test suite.
- **Exposure:** the first 20 of the 200 registered C1 curves, their B3 property results and
  their 240 operating-point outcomes were seen before the registered execution. The verifier
  was **written after** the trial's suite outputs existed.
- **What changed between the trial and `b712355`.** There is no code snapshot of the trial,
  so this is shown from outputs and from the edit history of the session:
  - **Outputs:** the trial's C1 parameters, C1 value table, registered C2 cases, C0 values,
    B4 examples, well definitions and all 240 operating-point records are **identical** to the
    first 20 curves of the registered run. The trial produced the same set of property names and
    the same 65 verifier check groups.
  - **Edits made after the trial:**
    - a counter of verifier outcomes (reporting only);
    - the run record: the private-folder listing was replaced by the clean-environment log line,
      and the platform string was shortened;
    - lint and format changes (`zip(strict=…)`, line wrapping, typing of two root loops in
      `hydraulics.py`);
    - all tests.
  - **No change was made** to the generator, the root search, the validity rules, the
    tolerances, the wells, the frequencies or any pass/fail criterion.
- **Consequence:** the registered run is **not an untouched evaluation suite**. The 2,400
  operating-point results are exploratory (4.1). All other results are reported as registered
  but with this disclosed exposure of curves 0–19.

### 4.1 Synthetic wells for the C1 operating points (W0, W1, W2)

**Equations.** Each well is a `WellSystem` with ρ = 1000 kg/m³, g = 9.80665 m/s², wellhead
pressure 0, intake offset 0. Its required head is exactly quadratic,
H_sys(Q) = A0 + A1·Q + A2·Q² (m, Q in m³/s), with:

| Parameter | W0 | W1 | W2 | Unit |
|---|---|---|---|---|
| A0 (static head) | 2.0 | 5.0 | 8.0 | m |
| A1 = 0.5 / Q_ref | 500 | 500 | 500 | m per (m³/s) |
| A2 = 0.5 / Q_ref² | 5.0e5 | 5.0e5 | 5.0e5 | m per (m³/s)² |
| Reservoir pressure ρg·100 m | 980,665 | 980,665 | 980,665 | Pa |
| Lift height 100 m + A0 | 102 | 105 | 108 | m |
| Productivity index 1/(A1·ρg) | 2.0394e-7 | 2.0394e-7 | 2.0394e-7 | m³/s per Pa |
| Friction coefficient A2·ρg | 4.9033e9 | 4.9033e9 | 4.9033e9 | Pa per (m³/s)² |
| Zero-intake flow PI·p_r | 0.2 | 0.2 | 0.2 | m³/s (far above every domain, so the cap never binds) |

**Rationale.** A0 at 0.2, 0.5 and 0.8 of H_ref brackets the shut-off head of a single C1 stage
(H_ref·s², from 6.4 m at 40 Hz to 19.6 m at 70 Hz). A1 and A2 give a gently rising system
curve: 0.5 m per Q_ref and 0.5 m per Q_ref², small compared with H_ref. The values are round
fractions of the registered reference scales. Static head is expressed through lift height and
reservoir pressure, because `WellSystem` has no direct A0 field.

**When they were fixed, and evidence.**
- The well definitions were written into `scripts/phaseb/run_generic_suite.py` before any run of
  the suite.
- A 20-curve development trial of that script ran at 12:01:09Z (outputs kept outside the
  repository). Its `systems` block is **byte-identical** to the registered run's.
- The wells were not changed after the trial. But the first commit containing them is
  `b712355` at 12:09:07Z, which came **after** that trial. The registered run started at
  12:09:28Z.
- So there is **no commit or timestamp evidence from before any C1 output was seen.** The trial
  showed the first 20 curves of the registered seed giving 220 `unique` and 20
  `none_pump_head_below_system` outcomes. I did not change the wells because of it, but this
  cannot be shown from the record.

**Classification.** Independence of the wells from observed results cannot be established.
Under the owner's rule, every result that depends on them is classified as **exploratory
supplementary evidence**, not registered PB-G1 evidence:
- the 2,400 C1 operating-point outcomes, and their package-vs-verifier agreement (verifier
  groups `op:*`, 16,200 checks);
- the outcome counts in section 3.

No other result depends on the wells.

**Decomposition of the 2,400 cases.** 200 C1 curves × 3 wells × 4 frequencies (40, 50, 60,
70 Hz). Speed is N = 3000·f/50 rpm (`frequency_ratio` basis), one stage, reference density.

| Well | 40 Hz | 50 Hz | 60 Hz | 70 Hz | Total |
|---|---|---|---|---|---|
| W0 (A0 = 2 m) | 200 unique | 200 unique | 200 unique | 200 unique | 800 |
| W1 (A0 = 5 m) | 200 unique | 200 unique | 200 unique | 200 unique | 800 |
| W2 (A0 = 8 m) | 200 none_pump_head_below_system | 200 unique | 200 unique | 200 unique | 800 |

No `multiple`, `tangent`, `at_boundary`, `near_miss` or `unresolved_cluster` outcome occurred.
The verifier agreed on category, count, flags and position in all 2,400 cases.

### 4.2 Other decisions not covered by the registration

| # | Decision | Affects |
|---|---|---|
| 1 | Operating-point domain capped at 0.999999999 × the zero-intake flow, as `solve_operating_point` does | `find_operating_points`; never binding for W0–W2 |
| 2 | Operating-point frequencies 40/50/60/70 Hz with one stage | 4.1 only (exploratory) |
| 3 | `near_miss` recorded at every critical point with e < \|r\| ≤ 1e-6 m, including between two resolved roots (R3, R4, R7). It never changes the outcome | diagnostics only |
| 4 | `unresolved_cluster` carries the merged interval(s) and a root-count range: from the resolved roots outside the cluster, up to those plus the critical points inside plus one, capped at the degree. For R8 the interval is a single point, 0.29999999999999993 | R8 diagnostic fields |
| 5 | Rule 7 is applied to tangent roots (only they carry a resolution width) | none observed |
| 6 | Degree-1 residual: boundary rule first, then the closed-form root | R1, R9, R11, R13 |
| 7 | **Deviation from the registration text.** Package critical points are polished by a guarded Newton on r′ (at most 8 steps; a step is kept only if it stays in (−1, 1) and lowers \|r′\|). The registration says the polish uses "the same safeguarded iteration", which is bracketed and has a bisection fallback. Every registered outcome agrees with the verifier, which does not use this code (a supplementary disagreement is reported in 4.4). Proposed fix after the PB-G1 decision, with its own test and note; not applied, because the registered evidence came from `b712355` | package critical points |
| 8 | V2 is rejected by the existing catalog-head check, which now raises `InvalidCurveError` (a `ValueError` subclass) | V2 |
| 9 | **Compatibility change (accepted by the owner 2026-12-12 as an intentional input-validation correction required by S2).** `PumpCurve(n_stages=True)` was accepted as 1 stage before this PR and now raises `ValueError`. `n_stages=1`, `1.0` and other positive integers or integral floats behave as before. Recorded in the CHANGELOG | S2 |
| 10 | C1 curves go to `PumpCurve` as 11 evenly spaced exact points (head degree 2, power degree 1, `require_monotonic=False`) | all C1 package values |
| 11 | Validity and efficiency-maximum candidates use eigenvalue roots with \|Im\| ≤ 1e-12 | validity, η_max |
| 12 | B3 probes are 4 grid flows (indices 0, 333, 666, 999) per curve, frequency and basis. Validity and fit use the full 1,000-point grid. The verifier's value file has 5 flows per curve and frequency | B3 counts |
| 13 | The stage check (×250) runs on C1 curve 0 and on C0 only | S1 |
| 14 | The reported "max error" in the property table is the normalised difference \|a − b\| / max(\|a\|, \|b\|, S_q) (efficiency: \|a − b\|). Pass/fail uses the registered rule \|a − b\| ≤ atol_q + rtol·max(\|a\|, \|b\|). (Corrected 2026-12-12: the earlier text lost its absolute-value bars) | reporting only |
| 15 | B4 examples: C0 (250 stages) in `illustrative_well()` at 50/60/70 Hz (60 Hz = 3,600 rpm basis). Three limit sets: none; synthetic 60 kW, 200 N·m, 300 bar working pressure plus the C0 operating range; burst 600 bar only. These are invented values, not equipment | B4 examples |
| 16 | Verifier: a quadratic c0 + c1·t + c2·t² is treated as a double root when \|c1² − 4·c2·c0\| ≤ 8u·(c1² + 4·\|c2·c0\|); during isolation of r′, a critical point c with \|p(c)\| ≤ e_p(c) counts as a touching root of p. Reviewed in section 4.4 | verifier R8, R5 |
| 17 | Verifier uses `numpy.random` only, to redraw the C1 parameters | B5 |
| 18 | Input errors (density, speed, stage count) raise a plain `ValueError`, which the suite reports as `invalid_input`. `find_operating_points` returns `invalid_input` for a bad speed | D2, S2, B4 |
| 19 | Clean-environment wrapper mounts a read-only 1 MB tmpfs over the private folder and records the entry count | run record |

### 4.3 What the verifier takes from the package outputs

The verifier never takes an expected answer from the package. Its references are:
- the registered outcome table R1–R14 (hard-coded from section 6.1);
- the decimal fixture, which is made without `pumpguard`;
- exact rational arithmetic;
- its own redraw of the C1 parameters;
- its own formulas and fits.

It does read these **inputs** from the package's outputs:
- the R1–R14 coefficient lists (the isolation test re-states them independently and gets the
  same outcomes);
- the well parameters W0–W2;
- the C0 catalog points, which it also checks against its own hard-coded copy.

Three verifier groups only restate the package's own self-assessment and are **not
independent**:
- `package_properties_all_pass`, which re-reads the B3 property table;
- `c0_full_system:vs_solve_operating_point`;
- the `D1`, `S2`, `S3`, `B1`–`B4` groups, which compare package-reported results with registered
  expected values (independent references, package-computed values).

B3 is checked independently by the verifier's own `values:*` groups: head, power, power at
850 kg/m³, efficiency, torque and pressure, at 4,000 points each.

**Split of the 42,169 verifier checks.** Not all of them are independent.

| Category | Checks | Groups |
|---|---|---|
| Exploratory supplementary (wells, 4.1) | 16,200 | `op:*` |
| Independent recomputation compared with a package value | 25,229 | `c1:draws_identical`, `c1:b`, `c1:x_hat`, `c1:s_max`, `c1:p0`, `c1:flag`, `values:*` (24,000), `root_cases:package_vs_verifier`, `c0:x_hat`, `c0:p0`, `c0_full_system:*` except `unique` and `vs_solve_operating_point` |
| Registered expected answer compared with a package value | 97 | `root_cases:package_vs_registered`, `positions`, `count`, `flags`, `package_residual`; `R6`, `N1`, `N2`; `V1`–`V3:package_invalid_curve`; `regression:package_x_hat`; `D1`, `D2`, `S2`, `S3`, `B1`–`B4`; `b4:*` |
| Verifier-internal (no package value involved) | 639 | `fixture_rational`, `root_cases:verifier_vs_registered`, `root_cases:verifier_residual`, `V1`–`V3:defect_exact`, `regression:x_hat`, `c1:b_nonnegative`, `c1:h_end`, `c1:eta_range`, `c0_full_system:unique` |
| Package self-assessment (not independent) | 3 | `package_properties_all_pass`, `c0_full_system:vs_solve_operating_point` |
| Input consistency | 1 | `c0:points_identical` |

### 4.4 Review of decision 16 (verifier double roots), done after the registered run

Read against the verifier code (`real_roots`, `search`):
- **Negative discriminant.** A negative discriminant is treated as a double root only when its
  magnitude is within the rounding bound 8u·(c1² + 4·\|c2·c0\|). The test is relative to the
  coefficients, so it is scale-invariant. Any larger negative value gives no real root.
- **Where a false double root can go.** `real_roots` is only applied to r′ and its derivatives.
  So a spurious double root can only add a **critical point** of r. It can never add a root of r
  directly. Every critical point then goes through rule 3 on r itself:
  - \|r(t_c)\| > e(t_c): not a root, at most a `near_miss`;
  - otherwise tangent or cluster, according to r″.
  A near-miss critical point therefore cannot become a tangent root. The one exception is
  \|r(t_c)\| ≤ e(t_c), which is exactly the registered tangent condition.
- **Supplementary probes** (not part of the registered run). Package and verifier agree on:
  - **(t − 0.3)² + ε:** for ε = 1e-6 … 1e-15, `none_pump_head_above_system` with `near_miss`;
    for ε ≤ 1e-16 (below e(0.3) ≈ 6.4e-16), `tangent`. That is the registered rule.
  - **(t − 0.3)²(t + 0.5) ± ε:** one simple root, or three roots.
  - **Pairs of close critical points** (separation 1e-3 to 1e-9): multiple roots, or a cluster.
- **Confirmed disagreement (supplementary).** For r = t³ − 0.9t² + (0.27 + δ)t + c, r′ has a
  complex pair with \|Im\| ≈ √(δ/3). At δ = 1e-14:
  - the package keeps the pair as critical points, because the registered \|Im\| ≤ 1e-7
    filter lets them through, and reports `unresolved_cluster`;
  - the verifier's closed form correctly finds no real critical point and reports `unique`.

  This does not affect any registered output: no registered case is near this region. It is a
  numerical consistency gap of the registered package rule, carried to the corrective PR.

### 4.5 B3 coverage against the merged registration (section 5) and decisions 12 and 13

| Registered B3 property | Covered in the registered run | Gap |
|---|---|---|
| Validity, every C1 curve and C0 | Analytic and full 1,000-point grid, 201 curves | none |
| Affinity at 40/50/60/70 Hz, both bases | Package: 4 grid flows per curve, frequency and basis. Verifier: 5 flows, `frequency_ratio` only | **partial**: not on the 1,000-point grid (registration section 4); the verifier does not cover `rpm_ratio` |
| Torque T ∝ s² | As affinity | **partial**, as above |
| Density ρ/ρ_ref | Package: 4 flows per curve at the reference speed. Verifier: power only, 5 flows × 4 speeds | **partial**: not on the grid; Δp density scaling not independently recomputed |
| Stages: n-stage head and power = n × stage | **C1 curve 0 and C0 only** (decision 13) | **missing for 199 C1 curves**, and not checked under both speed bases |
| Units: SI consistency, conversion round trips | Not in the suite. Existing unit tests cover conversions in general | **missing** as a registered B3 property |

These gaps are carried to the corrective PR as targeted and supplementary tests. Running the
added checks on all 200 curves would be a new pass over the registered suite, so it needs
separate owner authorisation.

## 5. Files

| File | SHA-256 |
|---|---|
| `c1_parameters.csv` | `f2d38b4c585fb6e816883be3cee1319740ed6c1f8c1c632924afea9eab07e7c6` |
| `c1_values.csv.gz` (gzip -n of `c1_values.csv`, sha `2d0c0b51…60da7`) | `8f1fed463271f094231c6d4154ee7a850e62094982f2c085a36b0863edb59d8d` |
| `suite.json.gz` (gzip -n of `suite.json`, sha `0fbf78f4…d755`) | `640996d3e85665dbac42f6d1ed731c056d3feeea03dde56b90c940d965e68dbd` |
| `verifier_report.json` | `b8b1add9d292e6f7177bc108d0c6332e4badbc70bb8ca47437973a64a8ebde3c` |
| `run_record.json` | `e94cb607ee4c6dcce76328802db9c9bfa2145f94af736df9f555c68995ef6837` |
| `run_log.txt` | `d1680f426e630546e18b70c93612f9da37ac90ecef7257961cdd9f5fc27eee9e` |

**Limitations.** Synthetic curves only. The equations are exact, but they only approximate real
equipment. Agreement with synthetic curves is not physical validation. B2, PB-G2 to PB-G4 and
all manufacturer-dependent work remain BLOCKED (D-41).
