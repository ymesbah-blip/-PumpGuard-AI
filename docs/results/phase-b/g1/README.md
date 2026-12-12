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

Development runs before this one (disclosed): a 20-curve trial of the suite and verifier while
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
| B5 independent verifier agrees (category, count, flags, position, cross residuals) | PASS | `verifier_report.json`: 65 groups, 42,169 checks, 0 failed |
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

**Operating points** (C1 × 3 synthetic wells × 4 frequencies = 2,400 searches): 2,200 `unique`,
200 `none_pump_head_below_system` (well W2 at 40 Hz, every curve). No `multiple`, tangent,
boundary or cluster outcome occurred on C1; those behaviours are exercised by the registered C2
cases R1–R14, where package, verifier and the registered outcomes agree in all 15 cases.

**C0.** Synthetic power law: P0 = 86.080 W per stage, efficiency maximum 0.60 at
Q = 2.0985e-3 m³/s (x = 0.95035 of Q_r), interior. This is an output of the synthetic curve,
not a BEP.

## 4. Implementation choices (for owner review)

1. **Synthetic wells for the C1 operating points** were not registered. Chosen before the
   200-curve run and kept: required head A0 + A1·Q + A2·Q² with A0 = 2, 5, 8 m, A1 = 0.5 m per
   1e-3 m³/s, A2 = 0.5 m per (1e-3 m³/s)², built as `WellSystem` objects (reservoir head 100 m).
2. **Domain cap:** the search domain is capped where the intake pressure would reach zero,
   as `solve_operating_point` does.
3. **near_miss** is recorded at every critical point with e < |r| ≤ 1e-6 m, including those
   between two resolved roots (R3, R4, R7). It never changes the outcome.
4. **unresolved_cluster** carries the cluster interval and a root-count range (resolved roots
   outside the cluster, up to that plus the critical points inside it plus one, capped at the
   degree).
5. **V2** is rejected by the existing catalog-head check, which now raises `InvalidCurveError`
   (a subclass of `ValueError`, so existing callers are unaffected).
6. C1 curves are handed to `PumpCurve` as 11 exact points (head degree 2, power degree 1).
7. The verifier uses `numpy.random` only, to redraw the registered C1 parameters.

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
