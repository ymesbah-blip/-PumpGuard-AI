# v0.6 Phase C: PC-G2 development freeze record

> **Status: Decided (D-45), 2026-12-12.** The owner accepted the PC-G2 results and D-45 at
> 21:08Z; PR #50 merged as `987d703`; CI run 49028031959 on `main` passed on Linux, Windows and
> arm64 macOS. PC-G3 and PC-G4 remain unauthorised.
>
> **Owner decisions, 2026-12-12 20:58Z** (decision card, "Accept all as recommended"):
> W3 acceptance of 87.7 % accepted with the distributions unchanged; **H5.2-PHDE declared
> descriptive** (reported in full, outside the primary family; the other four primary hypotheses
> keep two-sided 99 % bounds); the implementation choices of §5 accepted; erratum E-2 accepted.
> **Synthetic only, development seeds only.** Every number here comes from development seed IDs
> 0–999 with the public development entropy. No evaluation seed ID (30000–39999) was generated
> and neither evaluation key was requested or read. The registration
> ([`v06-phase-c-registration.md`](v06-phase-c-registration.md), sha256 `9a091c12…5616`) is
> unchanged. Nothing here is evidence of real ESP diagnostic accuracy, field reliability or safe
> industrial operation; all findings are synthetic E1/E2 evidence.

Gate (definition §4): *"Identifiability analysis, with two independent derivative
implementations. Precision report and development freeze record (durations and horizons chosen
on development seeds only) merged before PC-G3 approval."*

Evidence: [`docs/results/phase-c/pc-g2/`](../results/phase-c/pc-g2/README.md), produced from
commit `6bc2ecc` (clean tree, Python 3.13.18, NumPy 2.5.3, SciPy 1.18.1, mpmath 1.4.1). Earlier
runs from `194803b` gave identical results apart from timings.

## 1. Values fixed by this record

| Value ⟨P⟩ | Registered rule | Frozen value | Basis |
|---|---|---|---|
| **T_mon** | Smallest T in {365, 548, 730, 1095} with ≥ 50 % of R0 development wells having an event before T (§3.5) | **548 days** | R0 development wells 0–99: events before T = 38, **50**, 65, 89 of 100. The 50th and 51st event days are 542 and 554. **Fragile:** exactly at the threshold; one well fewer would give 730. The rule is applied as registered. |
| T_truth | Fixed (§3.5) | 2000 days | T_truth ≥ T_mon + 365 = 913 holds |
| F4 intake limit | No rule; registered value | 5 bar | Unchanged |
| S1 schedule | No rule; registered value | 3 days at 0.95 and 3 at 1.05 N_ref every 30 days | Unchanged (CW3 only) |

The value is stored as `pumpguard.phasec.freeze.T_MON_FROZEN`. The PC-G1 default
`GenerationConfig.t_mon = 730` is **not** changed, so the PC-G1 evidence stays reproducible; the
evaluation pipeline must pass `t_mon=548` explicitly. With T_mon = 548, the prediction origins are
days 28, 42, …, 546, and the density ramp reaches its end value on day 548.

## 2. Generation acceptance and numerical failures (§3.5, §3.6)

Every cell at its registered well count on development seed IDs 0..n−1 (the PC-G1 layout: a seed
ID gives common random numbers across cells), generated with T_mon = 548
(`generation_summary.json`).

| Result | Value |
|---|---|
| Generation failures (all 20 attempts rejected) | **0** in every cell (limit 1 %) |
| Numerical failures N | **0** in every cell (limit 1 %) |
| F3 events sent to the independent verifier | 0 (none occurred) |
| Attempt-level acceptance 100 % | 16 of 17 cells |
| **W3 acceptance** | **50 of 57 attempts = 87.7 %, below 90 %.** Rejections: V1 u_PI ≤ −0.8 (4), V1 u_f ≤ −0.8 (2), V2 initial flow below Q_UL (1). Owner decision required (§3.6). The W3 distributions are not changed. |
| Events by T_truth | Degrading cells 49–100 % of wells; N2 6 of 200 (all F2, none before T_mon); N0 0 of 50 |
| F3 and F4 | Did not occur on any development well (coverage limitation, as in PC-G1) |
| Generation time | 0.06–0.09 s per well (D-H1 cells), 0.42 s (H2), 1.4 s (H3, C2: erosion matching) |

## 3. Development precision (§8.1)

R0 and P2 with 100 development wells each, N2 with 200 (seed IDs 0–99 and 0–199), frozen engines
unchanged, T_mon = 548. Runs: R0 A-def, R0 A-match, P2 A-def, N2 A-def (500 well-arm runs, all
valid). Cluster bootstrap with 2,000 resamples, one matrix per cell, development generator
`SeedSequence(DEV_ENTROPY, spawn_key=(0xB0075,))` (not a registered evaluation seed). Values are
development estimates of what PC-G3 can resolve; they are not PC-G3 results.

| Hypothesis | Development estimate | 95 % half-width | 99 % half-width | Can each decision be reached? |
|---|---|---|---|---|
| H1.1-PHDE (P2, A-def), ŵ − d_tot, days ≥ 120 | +0.004 pp; 64 of 100 wells eligible (36 fail d_tot ≥ 0.005) | 0.017 pp | 0.022 pp | Yes (band ±0.5 pp) |
| H1.3-PHDE (N2, A-def), wells with a false alert | 0 of 200 | 0.009 | 0.013 | Yes: 0–2 of 200 gives "not supported"; one-sided 99.5 % upper bound 0.026 |
| H1.3-Kalman (N2, A-def) | 1 of 200 | 0.014 | 0.018 | Yes: upper bound 0.037 |
| H4.1-PHDE, MAE(P2) − MAE(R0), A-def | +4.57 pp (P2 4.74, R0 0.16) | 0.62 pp | 0.80 pp | Yes (margin 0.5 pp) |
| **H5.2-PHDE** (R0, A-match), calibration-in-the-large of p̂_365 | −0.075 (2,823 assessments) | 0.064 | **0.089** | **"Supported" is not reachable:** a 99 % interval 0.18 wide cannot fit in [−0.05, +0.05]. "Not supported" is reachable. |
| H5.2-PHDE, supported bins (observed − mean p̂) | 4 supported bins spanning 2 regions: [.30,.50) −0.092; [.50,.70) −0.083; [.70,.90) +0.052; [.90,1] +0.002 | 0.074 / 0.118 / 0.122 / 0.005 | **0.105 / 0.157 / 0.153** / 0.006 | "Supported" not reachable for 3 of 4 bins (band ±0.10) |

**Precision decision needed (§8.1):** *"If precision is insufficient for a hypothesis, it is
declared descriptive before PC-G3."* H5.2 cannot be decided "supported" with 100 R0 wells. The
recommendation is to declare H5.2-PHDE descriptive (reported in full, outside the primary
family), keep the other four primary hypotheses, and keep their per-hypothesis level
(two-sided 99 %, unchanged; this is conservative). The alternative is an owner amendment of the
R0 well count before PC-G3. Development data suggest at least about 3 times as many wells would be needed
for the CITL interval alone (more if the true miscalibration is not near 0); that is an
estimate, not a computed sample size.

**False-alert rates** (well-level, alert raised while w_ref < 0.05; 0.04 sensitivity in brackets):

| Cell, arm | PHDE | Kalman |
|---|---|---|
| R0 A-def | 0 / 100 (0) | 0 / 100 (0) |
| R0 A-match | 0 / 100 (0) | 0 / 100 (0) |
| P2 A-def | **50 / 100 (46)** | **50 / 100 (46)** |
| N2 A-def | 0 / 200 (0) | 1 / 200 (1) |

One well per degrading run had less than 90 days of exposure; it stays in the denominator.

**Paired contrasts available before PC-G4:**

| Contrast | Development estimate | 95 % half-width | 99 % half-width |
|---|---|---|---|
| N2 false-alert proportion, PHDE − Kalman (Newcombe method 10) | −0.005; table (e, f, g, h) = (0, 0, 1, 199) | 0.021 | 0.034 |
| R0 PHDE MAE(w_ref), A-match − A-def | exactly 0 (PHDE's wear estimate does not use the prior, as in A4) | 0 | 0 |
| R0 PHDE Brier(p̂_365), A-match − A-def | +0.0075 | 0.014 | 0.020 |
| Candidate − baseline (PC-G4) | **NOT VERIFIED:** no candidate exists before the PC-G4 addendum | — | — |

**Compute (§6.3):** 0.46 s per well-arm-year (500 runs, 296 s of engine time, 4 workers;
earlier runs 0.49–0.51 s), against the registered estimate of 0.44 s. PC-G3 projection at
1,300 wells × 5 arms × 1.5 years (T_mon = 548) ≈ 1.3 CPU hours of engine time, plus generation
(about 0.1 CPU hours).

## 4. Identifiability (CW3, §4)

**Implementations.** I-A is `pumpguard.phasec.identifiability` (analytic partial derivatives
evaluated exactly by forward-mode dual numbers, combined by the implicit-function theorem). I-B is
`scripts/phasec/verify_identifiability.py` (no `pumpguard` import; exact C0 cubic and BEP from
the PC-G1 verifier; `mpmath.findroot` at 50 digits; central differences with 5-level Richardson
extrapolation from h = 1e-6; no complex step).

| Check | Result |
|---|---|
| I-A vs I-B, every entry, rtol 1e-7, atol 1e-10·max\|J\| | **PASS:** 4,416 entries (23 points × 4 conditions × 4 outputs × 12 parameters), 0 failures; largest difference 9.8e-8 of its tolerance |
| Richardson convergence (I-B) | largest relative change at the last level 2.3e-40, so the 1e-30 structural tolerance is meaningful |
| Singular or infeasible analysis points | 0 of 23 |

**Ranks** (11 parameters; S2 has 12 with e_P). Structural rank = maximum over the 20 M3 points
in 50-digit arithmetic, relative tolerance 1e-30; every point had the same rank.

| Set | Local rank (I-A, all 23 points) | Structural rank (I-B) | Fisher full rank | Notes |
|---|---|---|---|---|
| S0 | 3 | 3 | 0 of 23 | Every parameter has a component in the null space: none is identifiable jointly |
| S1 | 7 | 7 | 0 of 23 | 3 weak directions at every point (σ_i/σ_1 < 1e-3): ±5 % speed steps separate little |
| S2 | 4 | 4 | 0 of 23 | |
| S3 | 6 (4 at the w = 0 point) | 6 | 0 of 23 | At w = 0 the two epochs coincide |

With the full parameter vector no set gives a full-rank Fisher matrix, so by the registered rule
**no parameter is practically identifiable jointly in any set** and no variance is reported
for any of them. The 3-development-well profile likelihoods (C2 seeds 0–2, expected readings,
every parameter with all others profiled out) are flat for every parameter in S0 and S2 and for
all but one case in S1; in S3 the profile of w is **not** flat (max Δlog L 320–590) only because
its lower grid points reach w ≤ 0, where the two epochs coincide; it is flat over w from 0.025 to
0.15. The Fisher rule still classes w as not identifiable in S3 with the full parameter vector.

**Predictions (§4.4)**, under the operational definitions in §5:

| Prediction | Result | Evidence |
|---|---|---|
| **P3.1** Under S0, the {a_H, w} block has rank 1 | **Confirmed** | Rank 1 at all 23 points (I-A) and structurally (I-B). Also rank 1 under S1 (both act as a uniform head factor at every speed) |
| **P3.2** S3 makes w practically identifiable w.r.t. a_H, but not w.r.t. a static density offset | **Refuted** | w is identifiable w.r.t. a_H at 23 of 23 points (CRLB SD of w/s_w 0.015–0.053, cond 28–42, profiles not flat), **and also w.r.t. g_rho at 23 of 23** (CRLB SD 0.006–0.020, cond 1.9–22). In this static map the commissioning epoch fixes a constant density offset as well as a_H. The registered prediction is not reworded. |
| **P3.3** S1 separates a_H from a_Q; S2 separates D-H2 from D-H1 | **Confirmed** | {a_H, a_Q} rank 2 under S1 and {w, κ} rank 2 under S2 at all 23 points and structurally; both blocks have rank 1 under S0 |

## 5. Implementation choices for owner acceptance

The registration leaves these open; each was fixed before the identifiability results were
computed (they are in the I-A module docstring), but no commit separates the two.

1. **Parameter scales:** dp_r is a static reservoir-pressure offset in bar with scale 6.083 bar
   (M2 depletion half-range over one year); g_rho is a static relative density offset with
   scale 0.05. Others as §4.1.
2. **Random points:** the registration gives M3 ranges only for the mismatch parameters. The 20
   points also draw dp_r = −U(0, 1.5) × 365/30 bar, b_flow ~ N(0, 0.01), b_in, b_dis ~ N(0, 0.5),
   w ~ U(0, 0.15), κ ~ U(0, 0.02), from `default_rng(20261217)` in a fixed order.
3. **Sets:** S1 = 9 + 72 + 9 readings over 90 days; S3 = 14 commissioning readings at w = 0 plus
   90 readings at the analysis w; static offsets equal in both epochs.
4. **Predictions:** "block rank" = numerical rank of the two columns of J̃. P3.2 uses the
   two-parameter Fisher matrix {w, X} with the other parameters at their true values, plus the
   pairwise profile; it is confirmed only if both parts hold at every point.
5. **Profiles** use expected (noise-free) readings of the development wells, at w = 0.05 and
   κ = 0, with the C2 wells' day-90 depletion and density offsets and zero sensor biases.
6. **Development layout:** generation, T_mon and precision use seed IDs 0..n−1 in every cell
   (common random numbers across cells). Between-cell contrasts resample each cell
   independently, as §8.2 registers, which gives the variance of independent evaluation cells.
7. **False alert** = the day an alert *starts* (the rule's state turning on) while
   w_ref < 0.05.

## 6. Erratum E-2 (to a descriptive statement of §8.2)

The registration says the Newcombe interval truncates φ at 0 when it is negative "as Newcombe
specifies" and cites "Table II". The paper does not truncate a negative φ (method 10 only applies
max(eh − fg − n/2, 0) when eh > fg), and its worked limits are in **Table III**. Truncating φ
would fail 4 of the 18 Table III rows; the implementation follows the paper and reproduces all
18 rows to the printed 4 decimals (`tests/test_phasec_pc_g2.py`). Recorded in
[`v06-phase-c-errata.md`](v06-phase-c-errata.md). It affects only the PC-G4 paired contrasts,
none of which has been computed on evaluation data.

## 7. Carried forward

- When the final evaluation pipeline is implemented: F3 verification and N reclassification
  (`apply_f3_verification`) before scoring; truth-isolation controls repeated on the final
  pipeline and exporters.
- PC-G3 and PC-G4 remain unauthorised. KEY-G3 and KEY-G4 stay with the owner.
- 3-OS CI on `main` (Linux, Windows, arm64 macOS) is required after the merge.
