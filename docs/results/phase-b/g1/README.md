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
first curves of the same seed. Nothing registered was changed after them.

## 2. PB-G1 criteria

| Criterion | Status | Evidence |
|---|---|---|
| Generic B1 implemented (power, efficiency, torque, Δp, density, stages, speed basis, validity) | PASS | `hydraulics.py`; `tests/test_phaseb_curves.py` |
| B3 properties on all 200 C1 curves and C0 | PASS | §3; 0 of 36,392 property checks failed |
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
| 3 | `near_miss` recorded at every critical point with e < r ≤ 1e-6 m, including between two resolved roots (R3, R4, R7). It never changes the outcome | diagnostics only |
| 4 | `unresolved_cluster` carries the merged interval(s) and a root-count range: from the resolved roots outside the cluster, up to those plus the critical points inside plus one, capped at the degree. For R8 the interval is a single point, 0.29999999999999993 | R8 diagnostic fields |
| 5 | Rule 7 is applied to tangent roots (only they carry a resolution width) | none observed |
| 6 | Degree-1 residual: boundary rule first, then the closed-form root | R1, R9, R11, R13 |
| 7 | **Deviation from the registration text.** Package critical points are polished by a guarded Newton on r′ (at most 8 steps; a step is kept only if it stays in (−1, 1) and lowers r′). The registration says the polish uses "the same safeguarded iteration", which is bracketed and has a bisection fallback. Every outcome agrees with the verifier, which does not use this code. Proposed fix after the PB-G1 decision, with its own test and note; not applied, because the registered evidence came from `b712355` | package critical points |
| 8 | V2 is rejected by the existing catalog-head check, which now raises `InvalidCurveError` (a `ValueError` subclass) | V2 |
| 9 | **Changed existing behaviour.** `n_stages=True` was accepted as 1 stage and is now rejected. The registered case S2 requires this | S2 |
| 10 | C1 curves go to `PumpCurve` as 11 evenly spaced exact points (head degree 2, power degree 1, `require_monotonic=False`) | all C1 package values |
| 11 | Validity and efficiency-maximum candidates use eigenvalue roots with Im ≤ 1e-12 | validity, η_max |
| 12 | B3 probes are 4 grid flows (indices 0, 333, 666, 999) per curve, frequency and basis. Validity and fit use the full 1,000-point grid. The verifier's value file has 5 flows per curve and frequency | B3 counts |
| 13 | The stage check (×250) runs on C1 curve 0 and on C0 only | S1 |
| 14 | The reported "max error" in the property table is a = b/max(a, b, S). Pass/fail uses the registered rule | reporting only |
| 15 | B4 examples: C0 (250 stages) in `illustrative_well()` at 50/60/70 Hz (60 Hz = 3,600 rpm basis). Three limit sets: none; synthetic 60 kW, 200 N·m, 300 bar working pressure plus the C0 operating range; burst 600 bar only. These are invented values, not equipment | B4 examples |
| 16 | Verifier: a quadratic is a double root when the discriminant ≤ 8u(b² + 4ac); a critical point of a polynomial with p ≤ e counts as a touching root during isolation | verifier R8, R5 |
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
