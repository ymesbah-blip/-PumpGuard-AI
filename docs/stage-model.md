# Generic ESP stage model (v0.6 Phase B, B1, B3, B4, B5)

Registered in [`research/v06-phase-b.md`](research/v06-phase-b.md) (definition) and
[`research/v06-phase-b-g0a.md`](research/v06-phase-b-g0a.md) (PB-G0a, generic registration,
D-41). This page describes the code. It uses synthetic curves only: no manufacturer curve is
used, calibrated or distributed. Catalog calibration (B2) and everything that depends on it
stay **BLOCKED** (D-41).

**These equations are implemented exactly, but they only approximate real equipment.**
Affinity scaling ignores Reynolds-number, clearance and efficiency scale effects; density
scaling assumes constant efficiency; viscosity, free gas, temperature, motor electrical
behaviour, manufacturing variation and mechanical loading are not modelled. Agreement with a
synthetic curve is not physical validation, and an operating envelope does not establish safe
operation.

## B1: stage model (`pumpguard.hydraulics`)

`PumpCurve` is extended, not replaced. All new fields are optional; an existing curve behaves
exactly as before.

| Quantity | Code | Relation |
|---|---|---|
| Head per stage | `stage_head_m(Q, N)` | fitted H(Q) at N_ref, affinity Q ∝ s, H ∝ s² |
| Brake power per stage | `stage_power_w(Q, N, rho)` | fitted P(Q), P ∝ s³ · rho/rho_ref |
| Efficiency | `efficiency(Q, N)` | η = rho_ref g Q H / P (independent of density) |
| Shaft torque | `torque_nm(Q, N, rho)` | T = P / ω, ω = 2πN/60, so T ∝ s² |
| Pressure rise | `pressure_rise_pa(Q, N, rho)` | Δp = rho g H, differential, not a housing pressure |
| Efficiency maximum | `efficiency_maximum()` | global maximum over the domain; not called a BEP |

- `power_w_per_stage` (with `power_degree`, `reference_density_kg_m3`) adds brake power.
  The power fit uses the same flow domain as the head fit.
- `require_monotonic=False` relaxes the existing falling-head check (opt-in only).
- **Validity** (raised as `InvalidCurveError`, never clipped or repaired): H > 0, P > 0 and
  0 ≤ η < 1 with η = 0 only at Q = 0, checked at the analytic critical points and on a
  1,000-point grid. Invalid density, speed, frequency or stage count raises a plain
  `ValueError` (`invalid_input`).
- **Speed basis:** `speed_ratio("rpm_ratio", N1, N2)` or `speed_ratio("frequency_ratio", f1,
  f2)` (N ∝ f, slip ignored); `speed_from_frequency`. `frequency_status(f)` returns
  `catalog` (50 or 60 Hz), `unvalidated_extension` (40–70 Hz, an affinity-only modelling
  range, not a verified envelope) or `outside_model`.
- No extrapolation outside the speed-scaled flow domain.

## Operating points (`find_operating_points`, `pumpguard.operating_roots`)

`find_operating_points(pump, system, N)` reports every intersection of the pump curve with the
`WellSystem` curve on the speed-scaled domain (capped where the intake pressure would reach
zero, as in `solve_operating_point`). It uses the registered complete root search of PB-G0a
section 6: monotonic pieces between critical points, safeguarded Newton with bisection
fallback, a running Horner error bound, explicit `tangent`, `at_boundary` and `near_miss`
handling, and the outcomes `unique`, `multiple`, `coincident`, `unresolved_cluster`,
`none_pump_head_below_system`, `none_pump_head_above_system`, `invalid_input`, `invalid_curve`,
`root_search_inconsistent`. No root outside the domain is reported or inferred. The existing
`solve_operating_point` is unchanged.

## Synthetic curves (`pumpguard.synthetic_curves`)

- **C1:** 200 curves from `numpy.random.Generator(PCG64(20261213))`, drawn in the registered
  order (x_max, a, c, η_max); b from the endpoint rule h(x_max) = 0.1; P0 from the global
  maximum of s(x) = x·h/(1 + c·x). No curve is rejected or redrawn.
- **C0:** the existing invented stage `illustrative_esp()` with a synthetic power law
  P = P0 (1 + Q/Q_r), Q_r = 1,200 bbl/d (a reference flow, not a BEP), η_max = 0.60:
  `illustrative_esp_with_power()`. The default stage and scenario are unchanged.

## B4: domains and limits (`pumpguard.stage_domains`, synthetic only)

`assess_operating_point` reports one operating point against the curve domain, the frequency
status, the recommended range, and scenario limits (motor rated output, shaft torque, rated
working pressure), each separately as PASS, FAIL or NOT VERIFIED. A missing limit is NOT
VERIFIED and listed in `unknown_constraints`; nothing is invented. A burst pressure is recorded
but is never used as a working-pressure limit.

## B5: independent verifier and the registered suite

- `scripts/phaseb/run_generic_suite.py --out DIR` runs the package on C0, C1 and the registered
  adversarial cases and writes machine-readable outputs.
- `scripts/phaseb/verify_generic.py DIR --fixture tests/data/phaseb_reference_values.json`
  checks them **without importing `pumpguard`**: its own polynomials, error bound, recursive
  derivative isolation, Brent's method and least-squares fit (numpy only for the registered
  RNG draws). It compares outcome, root count, flags, positions (1e-6) and each side's roots in
  the other side's residual (|r| ≤ 1e-6 m).
- `tests/data/phaseb_reference_values.json` holds the hand-calculated reference values,
  computed in decimal arithmetic at 40 digits by `scripts/phaseb/make_reference_values.py`.

The registered run and its evidence are in
[`results/phase-b/g1/`](results/phase-b/g1/README.md).

## Corrective changes after the registered PB-G1 execution

The registered execution ran at commit `b712355`. Its outputs in `docs/results/phase-b/g1/`
are preserved unchanged. The owner's evidence review (2026-12-12) found these issues; they were
corrected afterwards, and the registered outputs were not regenerated:

1. **Critical-point polish (registration conformance).** The package now polishes each
   eigenvalue candidate for a critical point with the registered safeguarded iteration
   (`polish_root`: bracketed, bisection fallback) on the nearest sign change of r′. Signs count
   only where |r′| > e′. A candidate without a resolved sign change is kept only if
   |r′(t)| ≤ e′(t), which means a zero of r′ at double precision. Otherwise it is dropped: a
   near-real complex pair is not a critical point. The registered version used an unbracketed,
   guarded Newton step.
2. **Verifier double-root rule (decision 16).** The verifier treats a quadratic as having a
   double root when its vertex value is within its own evaluation bound, which is the same
   double-precision criterion that the specification uses everywhere else. The old discriminant
   bound is no longer used. With changes 1 and 2, package and verifier agree on all 1,500 seeded
   near-degenerate test polynomials and on an inflection sweep. Before these changes, a
   constructed near-degenerate sweep produced disagreements (about 6 in 5,000).
3. **B3 coverage.** The suite now checks stage scaling on every curve, under both speed bases
   and at every frequency. It also checks SI unit round trips. The verifier recomputes the
   250-stage values, the Δp density scaling and both speed bases. Supplementary tests check
   affinity, torque, density and stages on the full 1,000-point grid for C1 curves 0, 1, 100
   and 199 and for C0. They are labelled supplementary: they are not part of the registered
   execution, and the 200-curve suite has not been rerun with them.
