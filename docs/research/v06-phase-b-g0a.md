# PB-G0a generic registration and decision D-41 (v0.6 Phase B), v3 (final)

Status: **v3, final**, 2026-12-12. The owner conditionally approved v2 at 11:25Z (Algiers 12:25),
subject to eight targeted numerical corrections. Those corrections are made in sections 3.3, 6
and 6.1. This public text contains no manufacturer data and nothing derived from it. It is
committed as this file **in one PR together with the Phase B definition
([`v06-phase-b.md`](v06-phase-b.md), v4) and D-41**. No Phase B code is written, and the registered curve suite is not generated,
before that PR is merged.

## 1. Decision D-41 (register text, revised)

| ID | Decision | Status | Owner | Evidence or reason | Where recorded |
|---|---|---|---|---|---|
| D-41 | PB-G0 is split. **PB-G0a** (this registration) authorises only: (1) generic B1, (2) generic B3, (3) synthetic-only B4 domain logic, (4) synthetic-only B5 independent verifier. These run on the independently generated curves of section 3 and nothing else. **Blocked:** B2, PB-G2, PB-G3, manufacturer-dependent B4 and B5, B6 calibration uncertainty, manufacturer-derived calibration and any further digitisation. **PB-G0b** (private manufacturer-data registration) stays blocked until written permission covers the use. Synthetic curves must not be reconstructed from, tuned to, or checked against restricted data. Anonymisation is not a substitute for permission. Development and CI for PB-G0a run without access to private files (section 9). The default scenario, Phase A evidence and both tags are unchanged | **Decided 2026-12-12 11:25Z (owner)**, effective on the merge of the registration PR | Owner | Rights for even private calibration NOT VERIFIED; permission request sent 2026-12-12 | `v06-phase-b.md`, `v06-phase-b-g0a.md` |

## 2. Units, constants and validity rules

- SI internally. g = 9.80665 m/s² (exact, standard gravity). Synthetic reference density
  ρ_ref = 1000.0 kg/m³ (class A, a generic value).
- **Inputs:** density, speed and frequency must be finite and > 0, and the stage count a positive
  integer. Anything else returns `invalid_input` and produces no value.
- **Curve validity** over the domain: H > 0, P > 0, and 0 ≤ η < 1 with η = 0 only at Q = 0.
  An invalid curve raises a distinct error category (`invalid_curve`) at construction. It is
  never clipped or repaired.
- **How validity is checked:**
  - analytically at the critical points, where the family allows it (sections 3 and 5);
  - additionally on a 1,000-point grid.
- **Pressure rise** Δp = ρgH is differential, not an absolute housing pressure.
- **Density scaling** (constant-efficiency assumption, class A): H does not depend on ρ, and
  hydraulic and brake power scale as ρ/ρ_ref. Viscosity effects are out of scope.
- **Speed scaling** for a ratio s:
  - affinity: Q ∝ s, H ∝ s², P ∝ s³;
  - torque T = P/ω with ω = 2πN/60, so T ∝ s².
- **Speed basis:** each calculation records `rpm_ratio` or `frequency_ratio`. With
  `frequency_ratio`, N ∝ f and slip is ignored.
- These equations are implemented exactly, but they only approximate real equipment. That
  statement appears in the documentation.

## 3. Synthetic reference curves

### 3.1 C1: parametric family (corrected generator)

Dimensionless flow x = Q/Q_ref on the domain x ∈ [0, x_max]. Reference scales (arbitrary,
generic): Q_ref = 1.0e-3 m³/s, H_ref = 10.0 m, N_ref = 3,000 rpm, f_ref = 50 Hz.

- **Head:** H(x) = H_ref · h(x), with h(x) = 1 + a·x − b·x².
- **Brake power:** P(x) = P0 · (1 + c·x).
- **Efficiency:** η(x) = K · s(x), where s(x) = x·h(x) / (1 + c·x) and K = ρ_ref·g·Q_ref·H_ref / P0.
  P0 sets only the magnitude of η, never the location of its maximum.

**Generation of curve i, for i = 0 … 199, in this exact order:**

1. RNG: `numpy.random.Generator(numpy.random.PCG64(20261213))`, created once for the whole
   suite. Each draw is a single scalar `rng.uniform(low, high)`. The NumPy version is recorded.
2. Draw, in this order: x_max ~ U(1.5, 3.0); a ~ U(−0.3, 0.3); c ~ U(0.2, 2.0); η_max ~ U(0.30, 0.80).
3. **Endpoint rule** (derives b): h(x_max) = 0.1, so b = (0.9 + a·x_max) / x_max². Over the
   ranges, b ≥ 0, so h is concave or linear and its minimum on [0, x_max] is at an endpoint:
   h(0) = 1 and h(x_max) = 0.1. Hence H > 0 on the whole domain, analytically.
4. **Global maximum of s.** We have s(0) = 0, s > 0 on (0, x_max], and s′ = 0 if and only if
   p(x) = 1 + 2a·x + (a·c − 3b)·x² − 2b·c·x³ = 0. The candidates are the real roots of p in
   (0, x_max) together with x_max. Roots are computed as companion-matrix eigenvalues and kept if
   |Im| ≤ 1e-12 and 0 < x < x_max. s is evaluated at every candidate, and x̂ is the one giving the
   largest value, s_max = s(x̂). If x̂ = x_max, the curve carries the flag `eta_max_at_boundary`.
5. **Power scale:** P0 = ρ_ref·g·Q_ref·H_ref · s_max / η_max. Then η(x) = η_max · s(x)/s_max, so
   0 ≤ η ≤ η_max < 1 on the whole domain, analytically, with η = 0 only at x = 0. Also P > 0
   because c > 0.
6. No curve is rejected, replaced, redrawn or tuned. Flags are counted and reported.

There is no independently drawn x* (the error in v1). The location of the efficiency maximum is
an output. Before PB-G0a merges, the suite is not generated with seed 20261213.

**Regression case (from the owner's review):** a = 0, x_max = 2, b = 0.225, c = 1. The v1 rule
(η set to 0.80 at x* = 1.6) gives η(1) = 1.18808962264151 > 1. The corrected rule puts the
maximum at the real root of p near x ≈ 0.95199, with η ≤ 0.80 everywhere. Both facts become
tests.

### 3.2 C0: existing illustrative stage

- **Provenance (verified 2026-12-12):** `pumpguard.regime.illustrative_esp()` came in commit
  84c58d0 (PR #4), on 2026-11-21 13:17 +01:00. It is documented as "invented for PumpGuard
  examples; not a catalog curve". `regime.py` has had no other commit since. The first
  manufacturer datasheet entered the project on 2026-12-09.
- **Head:** the existing `PumpCurve` fit, degree 3, of its 8 points, at 3,600 rpm over
  0–2,000 bbl/d. There is no power data.
- **Reference flow:** Q_r = 1,200 bbl/d = 2.208156874e-3 m³/s. This is a **synthetic reference
  flow**, not a BEP. The existing attribute `bep_flow_m3_s` is a label and does not establish an
  efficiency maximum.
- **Power law (defined here):** P(Q) = P0 · (1 + 1.0 · Q/Q_r), with ρ_ref = 1000 kg/m³. P0 is set
  by the rule of 3.1 step 5 with η_max = 0.60. The global maximum of s is found from the real
  roots of the degree-4 numerator (h + x·h′)(1 + x) − x·h, with x = Q/Q_r, plus the end of the
  domain. The location of the maximum is reported as an output and is not called a BEP.

### 3.3 C2: adversarial and operating-point cases

The operating-point cases are given directly as residual polynomials r(t) = H_pump − H_sys (in
m), on the scaled domain t ∈ [−1, 1]. The exact inputs and expected outcomes are in section 6.1.
Curve-validity cases:

| Case | Input | Expected |
|---|---|---|
| V1 efficiency above 1 | C1-type curve with a = 0, x_max = 2, c = 1, and P0 set by the v1 rule (η(1.6) = 0.8) | `invalid_curve` (η(1) = 2015/1696) |
| V2 head ≤ 0 in the domain | h(x) = 1 − 0.6x, x_max = 2 | `invalid_curve` |
| V3 power ≤ 0 | P(x) = P0·(1 − 0.8x), x_max = 2 | `invalid_curve` |

## 4. Fits, normalisation and coefficient basis

- **Coordinates:** fits use the `numpy.polynomial.Polynomial.fit` convention. Flow is mapped
  linearly to t ∈ [−1, 1] over the domain [Q_lo, Q_hi].
- **Stored form:** each fit is stored as a triple (basis = power series in t; domain in m³/s;
  coefficients in m for head, W for power).
- **Coefficients** are compared only as complete triples.
- **Acceptance comparisons** are made on **function values** on the 1,000-point evenly spaced
  grid over the domain.
- **Relative residuals** use fixed reference scales (section 7), never the local value.

## 5. Consistency properties tested (B3)

Applied to every C1 curve and to C0:
- **Validity:** the section 2 rules, checked analytically at the critical points and on the grid.
- **Affinity:** exact (section 7 tolerance), at 40, 50, 60 and 70 Hz under both bases.
- **Torque:** speed scaling T ∝ s² holds.
- **Density:** scaling by ρ/ρ_ref holds.
- **Stages:** n-stage head and power equal n times the stage values.
- **Units:** SI dimensional consistency; unit-conversion round trips.

## 6. Operating points: complete root search

The supported families are a pump head polynomial in flow (degree ≤ 6, after speed and stage
scaling) and the `WellSystem` required head, which is exactly quadratic in flow:
H_sys(Q) = A0 + A1·Q + A2·Q². The residual r(Q) = H_pump(Q) − H_sys(Q) is a polynomial on the
domain [Q_lo, Q_hi], with Q_lo and Q_hi scaled by the speed ratio. All work is done in the scaled
coordinate t ∈ [−1, 1].

**Numerical resolution.**
- **Unit roundoff:** u = 2⁻⁵³.
- **Evaluation-error bound of r at t:** e(t) = 8·n·u·Σ|a_i|·|t|^i, where n is the degree and
  a_i the coefficients of r in t. This is the standard running bound for Horner's scheme, times a
  safety factor of 4.
- The same rule gives e′ and e″ for r′ and r″.

**Degenerate cases first.**
- Leading coefficients with |a_i| ≤ 8·u·Σ|a_j| are dropped, and the degree is reduced.
- **Coincident curves:** if every coefficient of r satisfies |a_i| ≤ 8·u·(Σ|p_i| + Σ|s_i|),
  where p and s are the pump and system coefficients in t, the outcome is `coincident`
  (infinitely many operating points). No point is chosen.
- **Degree 0**, a non-zero constant: `none_pump_head_above_system` or
  `none_pump_head_below_system`, depending on its sign.
- **Degree 1:** a closed-form root, if it lies in the domain.

**Structure of the search** (package and verifier).
1. Find the critical points of r in (−1, 1), meaning the real roots of r′. They split [−1, 1]
   into monotonic pieces.
2. **Simple roots:** each piece whose end values have strictly opposite signs, each value being
   larger than its error bound, contains exactly one root. That root is located by safeguarded
   iteration inside the piece. A piece end with |r| ≤ e is handled by rules 3 and 4.
3. **Critical point t_c, three cases:**
   - |r(t_c)| > e(t_c): **not a root**. If additionally |r(t_c)| ≤ ε_H = 1e-6 m, a `near_miss`
     diagnostic is recorded with the value of r(t_c). This is the case r = t² + 1e-8.
   - |r(t_c)| ≤ e(t_c) and |r″(t_c)| > e″(t_c): a **tangent** root (multiplicity 2 at double
     precision). It carries `resolution_width` δ_c = 2·√(e(t_c) / (|r″(t_c)|/2)), the width
     within which two distinct roots could not be told apart.
   - |r(t_c)| ≤ e(t_c) and |r″(t_c)| ≤ e″(t_c): **unresolved_cluster**, an explicit outcome
     carrying the interval and the root-count range that remain possible.
4. **Boundary:** an end with |r(±1)| ≤ e(±1) is a root with flag `at_boundary`.
5. **Distinct roots are never merged by a separation tolerance.** Two roots are reported
   separately whenever a critical point with |r(t_c)| > e(t_c) and the opposite sign lies
   between them. This holds however close they are. The old deduplication tolerance (1e-6 in t)
   is retired.
6. **Two critical points closer than 64·u·max(1, |t|):** they are not resolvable, and the
   region is reported as `unresolved_cluster`.
7. **Overlap:** if a tangent root or a simple root lies within the `resolution_width` of
   another root or critical point, they form one `unresolved_cluster`. This is the case of
   triple roots, such as R8.
8. **Acceptance check on every reported root:** |r| ≤ ε_H = 1e-6 m. It must hold at the
   reported t; failing it is `root_search_inconsistent`, reported and never hidden.

**Safeguarded iteration (package).**
- Newton's method in t, restricted to the bracketing piece [lo, hi].
- If r′ = 0, or the Newton step leaves [lo, hi], or |r| does not decrease, take a bisection step
  instead, and keep the bracket.
- At most 200 iterations. Stop when |Δt| ≤ 4·u·max(1, |t|) or r = 0.
- No iterate ever leaves the domain.

**Package versus verifier.**
- The package finds the critical points as companion-matrix eigenvalues of r′, with real parts
  kept when |Im| ≤ 1e-7 and polished by the same safeguarded iteration on r′.
- The verifier finds them by recursive derivative isolation down to closed-form linear and
  quadratic cases. It locates roots with its own Brent's method and implements e(t) itself. It
  uses no eigenvalues and no `numpy.polynomial`.
- The outcome definitions and resolution rules above are shared as **specification**, not as
  code.

**Outcomes:** `unique`, `multiple`, `coincident`, `unresolved_cluster`,
`none_pump_head_below_system`, `none_pump_head_above_system`, `invalid_input`, `invalid_curve`,
`root_search_inconsistent`.
- Each root carries t, Q, H, its flags (`tangent`, `at_boundary`) and its `resolution_width`
  where it applies.
- No root outside the domain is reported or inferred.
- `none_above_shutoff` is retired.

**Agreement criteria (package vs verifier):**
1. The category, the root count and the flags must match exactly.
2. Root positions must agree within the operating-point tolerance of section 7.
3. Each side's roots must pass the other side's residual check, |r| ≤ ε_H, evaluated with that
   side's own polynomial. This check is independent of position agreement.

### 6.1 Registered test inputs

**Root search.** Coefficients are in increasing powers of t; r is in m.

| ID | r(t) | Expected outcome |
|---|---|---|
| R1 | 0.5 − t | `unique`, t = 0.5 |
| R2 | −(t − 0.2)(t + 0.4) | `multiple`, t = −0.4 and 0.2 |
| R3 | −(t − 0.1)(t − 0.1002) | `multiple`, 2 roots |
| R4 | −(t − 0.1)(t − 0.1000005) | `multiple`, 2 roots. Separation 5e-7 is below the retired 1e-6 tolerance (item 1 regression) |
| R5 | (t − 0.3)² | `unique`, flag `tangent`, t = 0.3 |
| R6 | t² + 1e-8 | `none_pump_head_above_system`, with `near_miss` diagnostic r = 1e-8 m (no real root) |
| R7 | t² − 1e-8 | `multiple`, t = ±1e-4 |
| R8 | (t − 0.3)³ | `unresolved_cluster` around t = 0.3 |
| R9 | t + 1 and 1 − t | `unique`, flag `at_boundary`, t = −1 and t = +1 |
| R10 | −1 − t² | `none_pump_head_below_system` |
| R11 | 2 + t | `none_pump_head_above_system` (the root at t = −2 lies outside the domain and is not inferred) |
| R12 | pump coefficients equal to system coefficients, e.g. p = s = (3, −1, 0.5) | `coincident` |
| R13 | (0.5, −1, 0, 0), with zero leading coefficients | same as R1 |
| R14 | constant 0.7 | `none_pump_head_above_system` |

**Polisher.**

| ID | Input | Expected |
|---|---|---|
| N1 | t³ − t, started at t = 1/√3, where r′ = 0 | converges, by the bisection fallback, to the root in the start's piece |
| N2 | t³ − 2t + 2 on a test domain [−2, 0], plain Newton started at t = 0, which cycles 0 → 1 → 0 | the safeguard converges to t = −1.7692923542386314 |

**Full system.** C0 (`illustrative_esp()`, 250 stages) on `illustrative_well()`, at 3,600 and
3,000 rpm. The new search must give `unique` and agree with the existing `solve_operating_point`
within the operating-point tolerance. This is a regression on existing behaviour.

**Density.**

| ID | Input | Expected |
|---|---|---|
| D1 | ρ = 1000 vs ρ = 850, on C0 and on C1 curve 0 | H unchanged; P and Δp × 0.85; η unchanged (closed-form tolerance) |
| D2 | ρ = 0, −1, NaN, +∞ | `invalid_input` |

**Stage count.**

| ID | Input | Expected |
|---|---|---|
| S1 | n = 1 vs n = 250 | head and power × 250; η unchanged |
| S2 | n = 0, −3, 2.5, NaN, True | `invalid_input` |
| S3 | n = 250.0 | accepted as 250, as `PumpCurve` does today |

**Speed basis.**

| ID | Input | Expected |
|---|---|---|
| B1 `frequency_ratio` | f from 60 to 50 Hz | s = 5/6 exactly; N = N_ref·f/f_ref |
| B2 `rpm_ratio` | N from 3,600 to 2,950 rpm | s = 2950/3600 = 0.81944444444444444444 |
| B3 | f = 40 and f = 70 Hz | computed, flag `unvalidated_extension` |
| B4 | f = 0 or N = 0, negative, NaN | `invalid_input` |
| B5 | torque under both bases | T ∝ s², closed-form tolerance |

## 7. Numerical comparison rule and tolerances

**Rule:** values a and b agree if |a − b| ≤ atol_q + rtol · max(|a|, |b|). The rule is symmetric.
Near zero, atol_q governs.

| Quantity (unit) | Reference scale S_q |
|---|---|
| Flow (m³/s) | Q_ref (C1) or Q_r (C0) |
| Head (m) | H_ref (C1), or C0 head at Q_r |
| Power (W) | P0 |
| Torque (N·m) | P0 / ω_ref |
| Pressure (Pa) | ρ_ref · g · H_ref |
| Efficiency (–) | 1 |

| Class | rtol | atol_q |
|---|---|---|
| Closed form (affinity, power, torque, efficiency, conversions) | 1e-12 | 1e-12 · S_q |
| Fitted values on the grid | 1e-9 | 1e-9 · S_q |
| Operating points (retained from v1) | 1e-6 | flow 1e-6 m³/s; head 1e-3 m |

**Reference values** are computed in decimal arithmetic at 40 significant digits from exact
constant definitions, and stored in a JSON fixture with 20 significant digits. Tests never use
the rounded values printed in this document as exact references.

## 8. Hand-calculated cases (generic constants only; full precision in the fixture)

| # | Case | Value (20 significant digits) |
|---|---|---|
| 1 | ρgQH, ρ = 1000, Q = 1e-3 m³/s, H = 10 m | 98.066500000000000000 W (exact) |
| 2 | η with P = 150 W | 0.65377666666666666667 |
| 3 | Affinity 5/6: Q, H, P factors | 0.83333333333333333333; 0.69444444444444444444; 0.57870370370370370370 |
| 4 | ω at 3,000 rpm; T at 150 W | 314.15926535897932385 rad/s; 0.47746482927568600731 N·m |
| 5 | Torque factor at s = 5/6 | 0.69444444444444444444 |
| 6 | Density scaling, ρ 850 vs 1000, constant η | 0.85 (exact) |
| 7 | Δp for ρ = 1000, H = 10 m | 98066.5 Pa (exact) |
| 8 | Q_r = 1,200 bbl/d (1 bbl = 0.158987294928 m³) | 2.2081568740000000000e-3 m³/s (exact) |
| 9 | Owner's counterexample under the v1 rule, η(1) | 2015/1696 = 1.1880896226415094340 (exact; regression) |

## 9. Clean environment and confidentiality controls

1. **CI** on GitHub-hosted runners, which have no private files, is the authoritative test
   evidence. That includes macOS on `main` for PB-G1, with no D-36 extension.
2. **Local development and tests** run in a mount namespace where the private project-files
   folder is replaced by an empty filesystem (`unshare -rm` plus a tmpfs over it). Each run
   first checks and logs that the folder is empty. If it is not, the run stops.
3. **Dynamic file-access guard:** during the Phase B test session, a Python audit hook records
   every file `open`. A test fails if any path lies outside the repository, the Python
   installation or the temp directory. This adds a runtime check to the static import-path
   check.
4. **History guard:** a test holds SHA-256 hashes, not plain text, of restricted identifiers.
   It fails if any repository word matches. Private registration material is never committed.
   The git history was checked on 2026-12-12: no restricted identifier has ever been committed.
5. Phase B source code, fixtures and logs contain no restricted numbers. Generic hand cases use
   only constants and synthetic values.
6. **Before the registration PR and the implementation PR are opened:**
   - search the PR diff, fixtures and logs for restricted identifiers and for distinctive
     restricted numbers;
   - check the full git history of the branch again;
   - report the result in the PR.

## 10. Authorised after merge

B1 and B3 (generic); B4 domain logic and the B5 verifier on synthetic curves only. Then PB-G1.
Everything else stays as in D-41.
