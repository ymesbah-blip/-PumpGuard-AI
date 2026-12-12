# v0.6 Phase C: PC-G0 research registration

> **Status:** final text. The owner signed it off on 2026-12-12 (17:28Z) and approved the merge
> (17:35Z) under D-43. It is **frozen at its merge, which closes PC-G0.** It is self-contained: reproducing the
> registered experiments needs no other Phase C document.
>
> **Values marked ⟨P⟩** are fixed later by a rule registered here, applied to development seeds
> only and recorded in the PC-G2 freeze record. They may also be amended by the owner before that
> freeze.
>
> **Evidence class** of each part is shown as [E1] or [E2].

## 1. Scope

This registration fixes the following before any Phase C code exists:
- synthetic truth: equations, distributions, units, correlations, bounds and invalid-state
  handling;
- events and censoring;
- identifiability analysis;
- seeds and blinding;
- cells and arms;
- metrics and scoring;
- statistics and hypotheses;
- the PC-G4 candidate framework;
- archive contents.

It authorises no implementation. The following stay unchanged and untouched:
- the default scenario, committed timelines, A4, G6 and PB-G1 evidence, and both tags;
- `src/pumpguard/bandselect/` and the frozen protocol scripts;
- manufacturer data (none is used).

All magnitudes here are illustrative assumptions. None is derived from a manufacturer or from
field data.

**Hypothesis support versus gate completion.** A gate is completed by a valid, fully reported
experiment. Confirmatory support for a hypothesis is a separate outcome. "Not supported" and
"inconclusive" results complete a gate just as "supported" ones do.

## 2. Nominal model (what the engines assume) [E1]

| Component | Value |
|---|---|
| Pump stage | `illustrative_esp_with_power()`: 250 stages; cubic head fit through the 8 invented points; reference 3600 rpm; per-stage brake power P_nom(Q) = P0 · (1 + Q/Q_r) with Q_r = 1200 bbl/d, P0 = 86.080 W, ρ_ref = 1000 kg/m³ |
| Efficiency | η_nom(Q) = ρ_ref g Q H_nom(Q) / P_nom(Q). Defined on the whole domain, including η = 0 at Q = 0, where brake power is P0 > 0 |
| Synthetic BEP | Q_η,nom = argmax η_nom = **1140.42 bbl/d at 3600 rpm**, where η = 0.60 by construction (PB-G0a). This is a synthetic efficiency maximum. The historical 1200 bbl/d is a reference flow, **not** a verified BEP. |
| Drive speed | N_ref = 3500 rpm |
| Well | `illustrative_well()`: p_r 90 bar, PI 30 bbl/d/bar, p_wh 10 bar, lift 1500 m, ρ 950 kg/m³, friction 4 bar at 1000 bbl/d |
| Sensor noise | Flow 1.5 % (relative); each gauge 0.3 bar; vibration from the existing calibration |

**Per-stage and total quantities.**
- The curve gives per-stage head H_s(Q, N) and per-stage brake power P_s(Q, N) at ρ_ref.
- With n_s = 250 stages: total head H = n_s · H_s and total brake power P = n_s · P_s · ρ/ρ_ref.
- **Density scaling of shaft power is the Phase B rule:** brake power is proportional to ρ,
  and head (in metres) does not depend on ρ.
- Efficiency is the same per stage and in total.
- The ratios w_ref, δ_ref, δ_op and d_tot do not depend on n_s. Unless "per stage" is stated, H
  and P below are totals.

**Affinity at speed N.**
- Q scales with N/3600, H with (N/3600)², P with (N/3600)³.
- Speed-normalised flow: x = Q · 3600 / N.
- Speed-scaled BEP: Q_η(N) = Q_η · N / 3600.

**Reference condition for the degradation target.**
- Q_ref = Q_η,nom(N_ref) = **1108.74 bbl/d** at N_ref.
- This lies inside the nominal operating range at N_ref (875–1458 bbl/d).
- **PC-G1 check:** the synthetic BEP and Q_ref are recomputed by the independent verifier, which
  does not import the package. They must agree to a relative 1e-9 before any further Phase C
  step.

## 3. Synthetic truth [E1 for the generator, E2 for experiments]

### 3.1 Curves, targets and offsets

**As-installed truth (mismatch, section 3.3):**

    H_inst(Q, N) = (1 + a_H) · H_nom(Q / (1 + a_Q), N)
    P_inst(Q, N) = (1 + a_H)(1 + a_Q)(1 + e_P) · P_nom(Q / (1 + a_Q), N)
    η_inst(Q, N) = η_nom(Q / (1 + a_Q), N) / (1 + e_P)

where e_P ≥ 0 is the brake-power excess (efficiency loss).

**Properties.** These follow directly from the equations:
- P_inst(0) > 0.
- η_inst = 0 at shutoff.
- η_inst ≤ η_nom,max / (1 + e_P) < 1.
- The as-installed BEP is Q_η,inst = (1 + a_Q) · Q_η,nom, scaled with N.

**Hydraulic degradation target:**

    w_ref(t) = 1 − H_deg(Q_ref, N_ref, t) / H_inst(Q_ref, N_ref)

**Initial offset** (manufacturing or model, constant):

    δ_ref = 1 − H_inst(Q_ref, N_ref) / H_nom(Q_ref, N_ref)

**Operating-flow offset**, with Q_op(t) the true delivered flow:

    δ_op(t) = 1 − H_inst(Q_op(t), N) / H_nom(Q_op(t), N)

**Total apparent deficit** (what the frozen engines estimate):

    d_tot(t) = 1 − H_deg(Q_op(t), N, t) / H_nom(Q_op(t), N)

**Exact identity under uniform wear (D-H1, D-H3):**

    d_tot = w + δ_op − w · δ_op

- **Primary wear estimand:** w_ref.
- **Secondary:** d_tot.

**Bearing target (all mechanical families):** b(t) ∈ [0, 1], the existing generator's
`bearing_outer` severity:
- b = 0 before onset;
- b = b0 = 0.05 at onset;
- failure when b ≥ 1.

**Physical validity vs B4 flags.**
- *Physical validity* is a hard requirement. Every truth curve on its applicable domain must have
  finite values, H > 0 on [0, Q_max), P > 0, 0 ≤ η < 1, and must pass the affinity identities.
- *B4 flags* are recorded and are not grounds for rejection: operating outside the recommended
  range, and limits that are unknown (NOT VERIFIED).

### 3.2 Reference population (M0, D-H1, D-M1), reconciled with the historical code

| Parameter | Historical implementation (`FleetPrior()`, `EspPlant.advance`) | Phase C M0 |
|---|---|---|
| Wear rate r_w | U(0.0001, 0.0005) per day | Same |
| Daily wear noise | step = r_w + **0.0001** · ε, ε ~ N(0, 1); w += max(step, 0); w ≤ 0.59 | Same law and constants |
| Onset T_on | Exp(mean 500 d); b = b0 on the first day with age ≥ T_on | Same |
| Growth | b ← b · exp(λ) daily, λ ~ U(0.015, 0.045) | Same (D-M1) |
| Underload | Q < 0.4 · Q_op on day 0 of the site table (469.7 bbl/d at the nominal site) | Fixed threshold Q_UL = **469.7 bbl/d** for all wells (section 3.5) |
| Event check order | Bearing, then underload | Section 3.5 |
| Random streams | `default_rng([seed, unit, index, age, 3])` etc. | New registered substreams (section 5). M0 is **distributionally** equivalent, not bit-identical. |

**Note.** The truth wear noise is **0.0001**, the historical truth-prior value. The 0.0002 value
belongs to the engines' independent prior (`A4_INDEPENDENT_PRIOR`).

**Non-degrading control population** (cells N0 and N2):
- w ≡ 0 and no bearing onset at any time.
- Only the mismatch processes act.
- So w_ref(t) = 0 throughout, and every wear alert is false by construction.

### 3.3 Mismatch families (CW1), by grade M0–M3

All parameters are drawn once per well. a_H and a_Q are bivariate normal with correlation 0.5.
Everything else is independent.

| Source | Parameter | M0 | M1 | M2 | M3 | Bound |
|---|---|---|---|---|---|---|
| Pump head | a_H ~ N(0, σ) | 0 | 0.02 | 0.05 | 0.10 | \|a_H\| ≤ 3σ |
| Pump flow | a_Q ~ N(0, σ) | 0 | 0.03 | 0.06 | 0.12 | \|a_Q\| ≤ 3σ |
| Brake-power excess | e_P ~ U(0, e) | 0 | 0.015 | 0.05 | 0.10 | — |
| Productivity | PI = PI_nom · (1 + u_PI), u_PI ~ N(0, σ) | 0 | 0.10 | 0.25 | 0.50 | u_PI > −0.8 |
| Depletion | p_r(t) = max(p_r,nom − r_d · t/30, 50 bar), r_d ~ U(0, d) bar per 30 d | d = 0 | 0.5 | 1.0 | 1.5 | Floor 50 bar |
| Friction | k = k_nom · (1 + u_f), u_f ~ N(0, σ) | 0 | 0.10 | 0.20 | 0.40 | u_f > −0.8 |
| Density | ρ(t) = ρ_nom · (1 + g_ρ · min(t, T_mon)/T_mon), g_ρ ~ U(−g, g) | g = 0 | 0.02 | 0.05 | 0.10 | Held constant after T_mon |

Bounds are applied by rejection (section 3.6). There is no stage-to-stage variation; that is a
stated limitation.

### 3.4 Degradation families (CW2)

**D-H1 (uniform).**
- H_deg = (1 − w) · H_inst, with w from the section 3.2 law.
- Brake power is unchanged at the same flow: P_deg(Q) = P_inst(Q). So η_deg = (1 − w) · η_inst.
- w_ref = w.

**D-H2 (clearance leakage).**
- Unknown: the impeller flow Q_imp ∈ [0, Q_max,inst(N)).
- Leakage: L(Q_imp) = κ(t) · Q_η,inst(N) · √( H_inst(Q_imp, N) / H_inst(Q_η,inst(N), N) ).
- Delivered flow: Q = Q_imp − L(Q_imp). Head: H = H_inst(Q_imp, N). Brake power:
  P = P_inst(Q_imp, N). Efficiency: η = ρ g Q H / P.
- The operating point solves G(Q_imp) = H_inst(Q_imp) − H_sys(Q_imp − L(Q_imp)) = 0 on
  {Q_imp : Q_imp − L(Q_imp) ≥ 0}.
- **Root selection:**
  - Day 0: the root with dG/dQ_imp < 0 (stable crossing). If several, the one with the largest
    delivered flow.
  - Later days: the root nearest the previous day's Q_imp.
  - If no admissible root exists, the result is the physical event V3 ("no operating point").
- **Solver:** bracketing on a 2,001-point grid, then Brent's method to a relative tolerance of
  1e-12.
- **w_ref under D-H2:**
  - Solve Q_imp at delivered Q_ref from Q_imp − L(Q_imp) = Q_ref.
  - Then w_ref = 1 − H_inst(Q_imp) / H_inst(Q_ref).
- **Uniqueness.** Validity requires H_inst to be strictly decreasing on its domain; a curve that
  is not is rejected under V1.
  - Then L decreases with Q_imp, so Q_imp − L(Q_imp) is strictly increasing. The Q_ref equation
    has at most one root.
  - The required system head rises with delivered flow, so G is strictly decreasing and has at
    most one root.
  - The root-selection rule above is kept as a safeguard and is checked by test.
- **Existence is separate from uniqueness.** A root exists only if G changes sign on the
  admissible domain. G is evaluated at both ends of the domain, and at every grid point, in
  double precision. The independent verifier confirms the ends in 50-digit arithmetic.
  - **Demonstrated absence:** no sign change, all evaluations finite, and the verifier agrees. This
    is the physical event F3.
  - **Numerical failure:** a sign change but no convergence, a non-finite value, or verifier
    disagreement. This is outcome N, never F3.
- **w_ref availability.**
  - w_ref(t) is "not evaluable" on any day on which the degraded curve cannot deliver Q_ref at
    N_ref. This happens under D-H2 when no admissible Q_imp gives a delivered flow of Q_ref.
  - Such days are **missing** for wear metrics. They are counted, and no value is substituted.
  - Under D-H1 and D-H3, w_ref = w is always evaluable.
- **κ(t) = r_L · t,** where r_L is matched per well so that w_ref(365) equals the **deterministic**
  value r_w · 365. This is the well's D-H1 mean path, not its stochastic trajectory.
- **Matching is a generation-time parameter calculation** at the fixed reference condition. It
  runs no event checks, so a physical event before day 365 in the actual run does not affect it.
- **If matching fails, the draw is rejected under V1** (counted; section 3.6). Failure means: no
  root in the bracket r_L ∈ [0, 0.01] per day, w_ref(365) not evaluable, or no bisection
  convergence. A severity value is never invented or substituted.
- D-H2 is noise-free in its degradation.

**D-H3 (erosive, coupled to the operating point).**
- dw/dt = k_e · (x_op(t) / x_η,inst)³, using speed-normalised flows (x = Q · 3600/N).
- Daily explicit Euler step, Δt = 1 d. The same cap w ≤ 0.59 applies.
- H and P follow D-H1 with this w.
- k_e is matched per well so that the deterministic M0 trajectory reaches w(365) = r_w · 365.
  It is solved by bisection to 1e-12.
- The matching path runs on the nominal well with no event checks.
- **If matching fails, the draw is rejected under V1.** Failure means: the path loses its
  operating point before day 365, there is no root in k_e ∈ [0, 0.01] per day, or there is no
  convergence.
- D-H3 is noise-free.

**D-M1 (exponential, historical).** b_{n+1} = b_n · exp(λ) from the onset day.

**D-M2 (power law).**
- db/dt = C · b^m, with m = 1.5.
- Closed form: b(τ) = (b0^(1−m) − C(m − 1)τ)^(1/(1−m)), where τ = days since onset.
- **Failure-time matching (confirmed):** C = λ · (b0^(1−m) − 1) / ((m − 1) · ln(1/b0)). This gives
  continuous time to failure τ_f = ln(1/b0)/λ, the same as D-M1's continuous τ_f.
- Evaluated daily, so the failure day is the first integer day with b ≥ 1, which is
  ceil(τ_f). That is the same day as D-M1's discrete b_n = b0 · e^(λn), up to floating-point
  ties at integer τ_f, which are counted.
- No direction of advisor error is assumed.

**D-M3 (load-coupled).**
- λ_eff(t) = λ · (1 + β · (x_op(t)/x_η,inst − 1)²), with β = 4.
- Daily: b_{n+1} = b_n · exp(λ_eff,n).

### 3.5 Events, censoring and numerical failures

**Daily order for day d:**
1. Advance degradation from d − 1 to d.
2. Solve the operating point.
3. Check events.
4. If there is no event, generate the day-d measurement.

There is no measurement on an event day. The last measurement is from day d − 1.

**Physical events:**

| Code | Cause | Condition |
|---|---|---|
| F1 | Bearing | b ≥ 1 |
| F2 | Underload trip | Q_op < Q_UL = 469.7 bbl/d (fixed, the same for all wells) |
| F3 | No operating point | No admissible root (D-H2 or system), or delivered flow < 0 |
| F4 | Low intake pressure | Intake pressure < 5 bar ⟨P⟩, a registered pump-off limit |

**Simultaneous events.**
- If several conditions hold on day d, the event day is d and **all** causes that hold are
  recorded.
- All-cause analyses use day d.
- Cause-specific analyses count each cause that holds, and report the simultaneous cases
  separately.
- Precedence for single-cause tables only: F3 > F1 > F4 > F2.

**Administrative censoring (C):** no event by T_truth.

**Numerical failure (N):** a solver that does not converge, a non-finite value, or disagreement
with the verifier on absence of a root (section 3.4).
- It is **not** a physical event.
- The well is flagged, excluded from the analysis and counted per cell, with the day and
  diagnostic archived.
- It is never replaced.
- It is **never classed as an event and never as a well with no false alerts.**
- **Acceptable rate:** at most 1 % of a cell's generated wells, with the generated wells as the
  denominator. Above that, every hypothesis that uses the cell is **inconclusive**, unless the
  missing-outcome sensitivity analysis (section 7.5) leaves its decision unchanged.

**Wells and timing.**
- Only the first pump life is evaluated; monitoring stops at the event.
- Timing ⟨P⟩: T_mon = 730 d, T_truth = 2000 d. The PC-G2 freeze record fixes T_mon by this
  rule, applied to development seeds only: the smallest value in {365, 548, 730, 1095} for which
  at least 50 % of R0 development wells have an event before T_mon.
- T_truth ≥ T_mon + 365 always holds.
- Follow-up is never extended after evaluation data are seen.

### 3.6 Generation validity and rejection

| Code | Meaning | Handling |
|---|---|---|
| V1 | A parameter outside its bound, or a curve failing physical validity (3.1) | Rejected at generation |
| V2 | Valid plant whose initial state is infeasible: no admissible day-0 operating point, initial Q_op < Q_UL, initial intake pressure < 5 bar, or Q_ref outside the as-installed curve's domain | Rejected at generation (counted separately) |
| After generation | Any F event or N outcome | **Kept.** Never replaced. |

**Rejection sampling (V1 and V2 only).**
- Attempts a = 0 … 19 use spawn key (…, a). After 20 failures the well is a "generation
  failure": excluded, counted, never replaced from outside its sequence.
- **Target population:** the hyper-distribution conditioned on passing V1 and V2. Each cell's
  acceptance rate, measured on development seeds, is reported in the PC-G2 freeze record. If any
  cell is below 90 %, the owner decides before PC-G3.
- **Acceptable generation-failure rate:** at most 1 % of a cell's wells (wells that fail all 20
  attempts). Above that, the cell's hypotheses are inconclusive. Both rates use the cell's
  registered well count as the denominator.

## 4. Identifiability (CW3) [E1, with E2 for practical identifiability]

### 4.1 Setup

**Parameters θ:**
- pump: a_H, a_Q, e_P (e_P only with S2);
- well: u_PI, u_f, p_r offset;
- fluid: ρ offset;
- sensor biases: flowmeter, intake gauge, discharge gauge;
- degradation: w (D-H1), κ (D-H2).

**Normalisation:** θ_i / s_i. Here s_i is the M2 standard deviation, or the half-range of a
uniform draw. Exceptions: flow bias 1 %, gauge biases 0.5 bar, w 0.05, κ 0.01.

**Noise:** Σ = diag((0.015 Q)², 0.3², 0.3²) per daily reading, independent between days. S2 adds
shaft power with a 2 % relative SD.

**Operating points.**
- w ∈ {0, 0.05, 0.15} at the M0 site.
- 20 points drawn from the M3 ranges with development seed 20261217.
- **Singular points** (|∂F/∂Q| < 1e-9 · |∂H/∂Q| scale, i.e. tangency) and infeasible points are
  excluded and reported.

**Sensor and excitation sets:**

| Set | Content |
|---|---|
| S0 | Flow, intake pressure, discharge pressure at N_ref |
| S1 | S0 at N_ref × {0.95, 1.00, 1.05}. Speed is a known control. Schedule ⟨P⟩: 3 days at each off-nominal speed every 30 days. |
| S2 | S0 plus synthetic shaft power (CW3 only, never an engine input) |
| S3 | S0 plus a commissioning baseline |

**S3 commissioning baseline.**
- Uses only the routine noisy measurements of days 2–15. It never uses the truth curve or the
  hidden state.
- Predictions start on day 16.
- A causality test perturbs all measurements from day 16 onward and requires an identical
  baseline.
- Wear accrued during days 2–15 is part of the baseline, and that expected bias is reported.

### 4.2 Three kinds of analysis

**Local sensitivity rank.**
- J̃ = Σ^(−1/2) · ∂y/∂θ · diag(s).
- Rank = #{σ_i > 1e-8 · σ_1}.
- Reported: all singular values, the null-space bases, and "weak" directions (σ_i/σ_1 < 1e-3).

**Structural (generic local) identifiability of the static measurement map.**
- The maximum rank over the 20 random points, computed in 50-digit arithmetic (mpmath) with
  relative tolerance 1e-30.
- This is not a differential-algebra proof; that limitation is stated.

**Practical identifiability.**
- Fisher information F over 90 daily readings, and over the commissioning window for S3.
- **If F is rank-deficient:** the null space is reported. Parameters with a component in it are
  "not identifiable". **No variance is reported for them, and no pseudoinverse is used.**
- **If F is full rank:** a parameter is practically identifiable if its Cramér–Rao SD ≤ 0.5 × its
  M2 prior SD **and** cond(F) < 1e8.
- **Profile likelihoods** on 3 development wells per set. A flat profile (Δlog L < 1.92 over the
  prior ±2 SD range) means "not practically identifiable", whatever the CRLB says.

### 4.3 Two independent derivative implementations

- **I-A:** analytic derivatives through the implicit-function theorem, in the package (NumPy).
- **I-B:** a separate verifier that does not import the package. It re-solves the operating point
  with `mpmath.findroot` at 50 digits and differentiates by central differences with Richardson
  extrapolation.
- **Agreement on every entry:**

      |J_A − J_B| ≤ atol + rtol · max(|J_A|, |J_B|)

  with rtol = 1e-7 and atol = 1e-10 · max|J| for that matrix.
- **No complex-step differentiation.** Root selection, max(·, 0), bounds and truncation are not
  analytic.

### 4.4 Predictions (hypotheses, decided by E1 computation and frozen in PC-G2)

- **P3.1** Under S0 at fixed speed, a_H and D-H1 wear are locally confounded: the {a_H, w} block
  has rank 1.
- **P3.2** S3 makes w practically identifiable with respect to a_H, but not with respect to a
  static density offset.
- **P3.3** S1 separates a_H from a_Q. S2 separates D-H2 from D-H1.

Each is recorded as confirmed or refuted.

## 5. Seeds, keys and substreams

**Reserved ranges:**

| Purpose | Range |
|---|---|
| Development and tests | 0–999 |
| PC-G3 evaluation | 30000–34999 |
| PC-G4 evaluation | 35000–39999 |
| CW3 random points | 20261217 |
| PC-G3 bootstrap | 20261218 |
| PC-G4 bootstrap | 20261219 |
| D-calibration randomisation | 20261220 |

**Prior-use check (2026-12-12).** No Python source, test, script or Markdown document on `main`
uses any number in 30000–39999 as a seed, and the literal 30000 occurs in no `.py` history.

**Evaluation keys.** They are named **KEY-G3** and **KEY-G4**; candidates are named CAND-1 … 5.

**Key protocol.**

1. The owner generates each key on their own computer as 32 raw random bytes:

       python -c "import secrets,hashlib,sys; k=secrets.token_bytes(32); open(sys.argv[1],'wb').write(k); print(hashlib.sha256(k).hexdigest())" key_g3.bin

   (and the same with `key_g4.bin`). The owner sends only the printed SHA-256 of the **raw 32 bytes**,
   in lowercase hex. The two hashes are written into this registration before it is merged:

   | Key | SHA-256 of the raw 32 bytes |
   |---|---|
   | KEY-G3 | `f4e78c6da3ac7d5a7fd728023563d4ea68a7cae4296a83482bdbf7aac9ec445f` |
   | KEY-G4 | `88abe12699a938376e84cf3823e03ce08e98d3f17e87c565fb1912badb55976f` |

   The private keys stay with the owner, outside the repository. The owner supplied both commitments on 2026-12-12 at 17:34Z.
2. **KEY-G3** is released only with the PC-G3 execution approval, after the PC-G3 code commit is
   frozen.
3. **KEY-G4** is released only with the PC-G4 execution approval, after every candidate commit and
   the PC-G4 addendum are frozen.
4. The run reads the key from a file path outside the repository, given in the environment
   variable `PUMPGUARD_EVAL_KEY_FILE`. It checks the SHA-256 before generating anything. The key
   never appears in the repository, its history, logs or outputs. Only the hash check result is
   logged.

**Entropy and RNG.**
- Entropy: `int.from_bytes(key, "big")`.
- Each well uses:

      numpy.random.SeedSequence(entropy=that integer, spawn_key=(well_seed_id, substream, attempt))

  driving `numpy.random.Generator(numpy.random.PCG64(...))`.
- The NumPy version is recorded. PC-G1 includes a test that pins known outputs for a development
  key.
- **Substreams:**
  - 1: truth parameters (with an attempt index);
  - 2: degradation noise;
  - 3: sensor noise;
  - 4: vibration;
  - 5: S1 speed schedule.

  The attempt index is 0 for every substream except 1.
- **Development wells** use the same scheme with public entropy `0x5048415345430000` and
  well_seed_id in 0–999.
- **Engine-internal randomness** (the advisor's particles: `default_rng([cfg.seed, day, 17])`) is
  unchanged and never reads a key.

**Cell-to-seed mapping.** The PC-G3 mapping is the inventory table in section 6.1. For PC-G4:

**PC-G4:**

| Cell | Seed IDs |
|---|---|
| R0 | 35000–35099 |
| P2 | 35100–35199 |
| W2 | 35200–35299 |
| F2 | 35300–35399 |
| N2 | 35400–35499 |
| H3 | 35500–35599 |
| B2 | 35600–35699 |
| Addendum cells | from 35700 |

**What the keys do and do not protect.** They protect against seeing or tuning to evaluation
**realisations**. They do not make population-level choices independent of the generator's
author. Reports say so.

## 6. Cells and arms

### 6.1 PC-G3 (frozen engines, S0; 1,300 wells)

Abbreviations:
- **P/W/F:** the pump, well and fluid mismatch grade (section 3.3).
- **Reference population:** section 3.2, with wear and bearing degradation.
- **Non-degrading population:** w ≡ 0 and no bearing onset (section 3.2).

| Cell | P / W / F | Hydraulic | Mechanical | Population | Wells | Seed IDs | Role |
|---|---|---|---|---|---|---|---|
| R0 | M0 / M0 / M0 | D-H1 | D-M1 | reference | 100 | 30000–30099 | Primary |
| P2 | M2 / M0 / M0 | D-H1 | D-M1 | reference | 100 | 30100–30199 | Primary |
| W2 | M0 / M2 / M0 | D-H1 | D-M1 | reference | 100 | 30200–30299 | Primary |
| F2 | M0 / M0 / M2 | D-H1 | D-M1 | reference | 100 | 30300–30399 | Primary |
| N2 | M2 / M2 / M2 | none | none | non-degrading | **200** | **30400–30499 and 31200–31299** | Primary (H1.3) |
| H3 | M0 / M0 / M0 | D-H3 | D-M1 | reference | 100 | 30500–30599 | Primary |
| B2 | M0 / M0 / M0 | D-H1 | D-M2 | reference | 100 | 30600–30699 | Primary |
| P1 | M1 / M0 / M0 | D-H1 | D-M1 | reference | 50 | 30700–30749 | Secondary |
| P3 | M3 / M0 / M0 | D-H1 | D-M1 | reference | 50 | 30750–30799 | Secondary |
| W1 | M0 / M1 / M0 | D-H1 | D-M1 | reference | 50 | 30800–30849 | Secondary |
| W3 | M0 / M3 / M0 | D-H1 | D-M1 | reference | 50 | 30850–30899 | Secondary |
| F1 | M0 / M0 / M1 | D-H1 | D-M1 | reference | 50 | 30900–30949 | Secondary |
| F3 | M0 / M0 / M3 | D-H1 | D-M1 | reference | 50 | 30950–30999 | Secondary |
| H2 | M0 / M0 / M0 | D-H2 | D-M1 | reference | 50 | 31000–31049 | Secondary |
| B3 | M0 / M0 / M0 | D-H1 | D-M3 | reference | 50 | 31050–31099 | Secondary |
| C2 | M2 / M2 / M2 | D-H3 | D-M3 | reference | 50 | 31100–31149 | Secondary (combined stress) |
| N0 | M0 / M0 / M0 | none | none | non-degrading | 50 | 31150–31199 | Secondary (negative-control baseline) |

**Total PC-G3: 1,300 wells.** That is 6 × 100 primary cells, N2 with 200, and 10 × 50 secondary
cells. Rejected generation attempts reuse the well's seed ID with a new attempt index, so they
add no seed IDs.

**Information arms.** All arms see identical measurements. Each runs PHDE, the Kalman benchmark
and the advisor.

| Arm | Prior | Model | Role |
|---|---|---|---|
| A-def | `A4_INDEPENDENT_PRIOR` (operational default) | Nominal | Frozen configuration; prior–population mismatch |
| A-match | `FleetPrior()` = the full R0 truth distributions (wear rate U(0.0001, 0.0005), noise 0.0001, onset Exp(500), growth U(0.015, 0.045), b0 0.05) | Nominal | Matched prior at population level (not per well) |
| A-0.5, A-2 | A-match with the wear-rate and growth-rate ranges scaled by f (both ends × f) and the onset mean ÷ f. Noise, b0 and failure severity unchanged. | Nominal | Prior grid. A-1 ≡ A-match. |
| A-orc | A-def prior | True as-installed curve, true well and true density on every day | **Labelled oracle research arm** |

**A-orc implementation.** The oracle arm is built in the evaluation harness by constructing the
engine's site from truth. No frozen engine code changes. If a frozen engine cannot accept
day-varying site parameters, A-orc uses the as-installed curve and the day-0 well and density.
That limitation is recorded in PC-G1.

**The three settings of H5.2 and the calibration questions:**
- **(i) Matched:** A-match in R0. Prior and population match, and the physics match.
- **(ii) Prior–population mismatch:** A-def in R0.
- **(iii) Physical model mismatch:** A-match in P2, W2 and F2.

S1 and S3 are not used in PC-G3: the frozen engines take no speed input and have no
commissioning option.

### 6.2 PC-G4

- **Wells:** 700 **new** wells. No PC-G3 well is reused.

| Cell | Definition | Wells | Seed IDs |
|---|---|---|---|
| R0 | As in PC-G3 | 100 | 35000–35099 |
| P2 | As in PC-G3 | 100 | 35100–35199 |
| W2 | As in PC-G3 | 100 | 35200–35299 |
| F2 | As in PC-G3 | 100 | 35300–35399 |
| N2 | As in PC-G3 | 100 | 35400–35499 |
| H3 | As in PC-G3 | 100 | 35500–35599 |
| B2 | As in PC-G3 | 100 | 35600–35699 |

**Base design total:** 2,000 wells (1,300 PC-G3 + 700 PC-G4). Not counted: development wells,
rejected attempts and any addendum cells.
- **Arms on identical measurements:** frozen baseline (A-def and A-match) + each frozen
  candidate + A-orc.
- **Addendum cells.** The addendum may add cells where a candidate targets a degradation family
  not in that list (seed IDs from 35700). Their well counts are justified there.
- **S1-based candidates** would use CRN-paired extra wells, labelled as such. None is proposed
  now.

### 6.3 Compute estimate

A4 ran at about 0.44 s per well-arm-year.
- PC-G3: 1,300 × 5 arms × 2 years × 0.44 s ≈ 1.6 CPU h. Estimated **2–4 CPU hours** in total.
- PC-G4: 700 × up to 8 arms × 2 years × 0.44 s ≈ 1.4 CPU h. Estimated **2–3 CPU hours** in total.

Measured times go in the PC-G2 freeze record.

## 7. Metrics and scoring [E2]

### 7.1 Assessments, availability and denominators

- **Origins:** s = 28, 42, … every 14 days, up to the earlier of T_mon and the event.
- **Missing prediction:** "insufficient history" or no output. Counted per arm, cell and origin.
  Never imputed.
- **Joint denominator:** for every between-arm contrast, the assessments available in **all**
  compared arms.
- **Every table** reports eligible, available, jointly available and scored counts.

### 7.2 Wear, bearing and alerts

**Wear.**
- **Primary:** per-well MAE of (ŵ − w_ref) in pp over days ≥ 30, then averaged over wells with
  equal well weight.
- **Also reported:** RMSE; per-well |bias|; and signed bias, only beside MAE or RMSE and stratified
  by the sign of δ_ref and of each mismatch draw.
- **The same set against d_tot.**
- **Clipping:** whether each frozen engine clips negative wear estimates is checked and recorded
  in PC-G1.

**Bearing:** MAE after onset, and detection delay.

**False wear alert, decided at the time of the alert.**
- An alert raised on day d by the unchanged `WearAlertRule` (threshold 0.05, persistence 7 days)
  is **false if w_ref(d) < 0.05.** A sensitivity version uses 0.04.
- In N0 and N2 every alert is false.
- **Alert observation period:** days 1 to min(T_mon, event day − 1). The alert rule needs
  comparable readings and its 7-day persistence. A physical event ends exposure on its day.
- **Every well's exposure in days is archived.** Wells with less than 90 days of exposure are
  counted and reported separately. They stay in the denominator.
- **Well-level outcome:** at least one false alert within the observation period.
- **Denominator:** the cell's *valid* wells, meaning generated wells minus generation failures
  minus numerically failed wells. A numerically failed well is excluded, never counted as having
  no false alert. Both exclusions are counted.

**False sensor flag:** a flag raised on a well with no sensor drift (no drift is simulated in
Phase C cells).

### 7.3 RUL forecasts

**Forecast distribution.**
- The advisor's 300 particles give integer event days T_i, or "no event within 365".
- Ŝ(t) = #{T_i > t}/300 for t = 0 … 365. It is a right-continuous step function, and ties are
  allowed.
- Mass beyond the horizon: Ŝ(365).
- p̂_h = 1 − Ŝ(h) for h ∈ {90, 180, 365}.
- **Cause-specific forecast:** the share of particles failing within h by each cause, using the
  advisor's per-particle failure mode.

**Outcomes.** T_truth ≥ T_mon + 365, so every fixed-horizon outcome is fully observed. No
censoring correction is needed. This assumption holds by design, and only the first pump life is
used.

**All-cause and cause-specific estimands.**
- Primary: all-cause event by s + h.
- Secondary: cause-specific cumulative incidence by s + h. Simultaneous causes count for each
  cause.

**Brier score and reliability.**
- Brier score per h, as the mean over assessments.
- Murphy decomposition on the fixed bins [0, .05), [.05, .15), [.15, .30), [.30, .50),
  [.50, .70), [.70, .90), [.90, 1], using bin-mean forecasts. The within-bin variance and
  covariance terms (Stephenson et al. 2008) are reported, so the components sum exactly to the
  Brier score.
- **Bin support:** a bin is *supported* with ≥ 30 assessments from ≥ 10 distinct wells. Empty or
  unsupported bins are listed and never used in decisions.

**D-calibration (Haider et al. 2020), discrete version.** For each assessment:
- **Event observed at integer t ≤ 365:** randomised PIT u ~ U(Ŝ(t), Ŝ(t − 1)), with seed
  20261220. The randomisation handles ties and discreteness.
- **Event after 365:** treated as censored at c = 365.
  - Weight Ŝ(c)/Ŝ(c) = 1 is spread uniformly over [0, Ŝ(c)]. Each of the 10 bins [a, b) receives
    (min(b, Ŝ(c)) − min(a, Ŝ(c))) / Ŝ(c).
  - If Ŝ(c) = 0, the forecast said "certain failure by c" and the well survived. The unit mass
    goes to bin [0, 0.1) and is reported separately as a "certainty violation".
- Reported: the 10 bin proportions, max |p − 0.1| and the certainty-violation count.
  **Descriptive only.**

**Intervals (80 %, q10 to q90).**
- Coverage, reported **separately** for finite intervals and for open-ended intervals (where
  q90 > 365). Open-ended intervals are scored by the A4 registration 6.2 rule.
- **Width:** mean finite width.
- **Lower-quantile exceedance:** whether the event day is < q10, where q10 is the 30th smallest of
  the 300 particle days (lower order statistic). Valid for every assessment with observed
  follow-up.
- **Ties.** Particle days are discrete, so the forecast's own mass strictly below q10,
  m10 = #{T_i < q10}/300, can be below 0.10. The reference value is therefore the mean of m10 over
  the scored assessments, not 0.10. Both values are reported.
- **Interval score** (Gneiting and Raftery 2007, α = 0.2): a **conditional descriptive** metric
  for finite intervals only. It is never applied to an open upper end.
- **Coverage vs sharpness:** coverage above nominal is "over-coverage". It is not success unless
  sharpness (width, interval score) is also reported.

**Outcome ascertainment.** A fixed-horizon outcome counts as observed only if truth follow-up
succeeded up to min(event, s + h). A well with a numerical failure before that point has a
missing outcome for that assessment.

### 7.5 Missing outcomes: sensitivity

For every primary hypothesis, two bounding analyses are run:
- **Event imputation:** every missing binary outcome is set to "event". Missing wells count as
  alerting in H1.3.
- **No-event imputation:** every missing binary outcome is set to "no event". Missing wells count
  as not alerting.

If the decision differs between the two, it is **inconclusive**. The missing counts are always
reported.

**Stage strata.** Every RUL metric is also reported by truth stage: pre-onset, post-onset before
detection, and post-detection.

### 7.4 Archive requirements for growth (H5.1)

For every assessment and arm, the archive keeps:
- the engine's bearing growth estimate, its SE, the source (trend or prior), and whether it was
  clipped to the prior range (PHDE clips the trend slope to the prior growth range);
- the onset-window terms;
- the true λ (or λ_eff), the true b, and the true onset day.

**These must be the quantities the advisor actually used.**
- They are read in the evaluation harness from the `DegradationBelief` object passed to the
  advisor, and from the advisor's returned particle outcomes. No engine or advisor code changes.
- A PC-G1 test shows that every frozen-engine numerical output is byte-identical with and
  without this read-only instrumentation. The instrumentation is documented separately.
- Any quantity that cannot be read without changing the frozen code is recorded as **NOT
  VERIFIED**, never reconstructed.

## 8. Statistics

### 8.1 Precision (statement, not a guarantee)

**Independent-binomial half-widths** at coverage 0.80:

| Wells | 20 | 50 | 100 | 200 | 246 |
|---|---|---|---|---|---|
| Half-width (95 %) | ±0.175 | ±0.111 | ±0.078 | ±0.055 | ±0.050 |

**This design does not claim ±0.05.** Within-well correlation makes the effective sample size
somewhere between N and N·m.

**Before PC-G3 approval,** the PC-G2 freeze record reports, from development wells only (R0 and P2,
100 development wells each, and N2 with 200), the expected 95 % and 99 % half-widths and the
false-alert rates of:
- every primary statistic;
- every paired contrast.

The well counts stay as registered unless the owner amends them. If precision is insufficient for a
hypothesis, it is declared descriptive before PC-G3.

### 8.2 Intervals, bootstrap and edge cases

**Continuous or assessment-pooled statistics.**
- Well-level cluster bootstrap within each cell, percentile intervals.
- **20,000 resamples for confirmatory decisions; 2,000 for descriptive analyses.** The descriptive
  set is the first 2,000 rows of the same matrix.
- Seeds: PC-G3 20261218, PC-G4 20261219. Each cell's matrix is drawn in cell-table order from one
  generator.
- One resample matrix per cell, shared across arms and metrics.
- Between-cell contrasts resample each cell independently.

**Rare well-level binary outcomes** (false-alert wells, false-flag wells). Wells are independent
within a cell, so the bootstrap is not used:
- **Single proportions:** exact Clopper–Pearson bounds from the beta quantiles. They are valid
  with 0 or n events.
- **Paired candidate-minus-baseline differences:** the Newcombe (1998) paired hybrid-score
  interval, method 10. It is **score-based, not exact.**
  - **Construction:** Wilson score limits for each marginal proportion, combined using the
    correlation φ estimated from the 2×2 paired table (a, b, c, d).
  - **Edge cases:**
    - φ is set to 0 when any marginal total is 0.
    - φ is truncated at 0 when negative, as Newcombe specifies.
    - With no discordant pairs (b = c = 0), the interval is still computed from the Wilson
      limits.
  - **Implementation:** our own code, tested against the worked examples in Newcombe (1998),
    Table II.

**Zero-denominator resamples.**
- A resample in which a statistic's denominator is 0 is "undefined".
- Undefined resamples are counted and excluded.
- If more than 1 % of resamples are undefined, the interval is "not estimable" and any hypothesis
  depending on it is **inconclusive**.

**Monte Carlo error.** The Monte Carlo SE at each percentile end is reported. A decision whose
bound lies within 2 MC-SE of its margin is **fragile, and a fragile decision is inconclusive.**

**Conventions.** "Two-sided level L" means the (1 − L)/2 and (1 + L)/2 percentiles. "One-sided
level L" means only the L percentile, or only the 1 − L percentile, in the stated direction.

### 8.3 Multiplicity

- **PC-G3 primary family:** five hypotheses (section 9.1). Bonferroni: each decision uses
  two-sided 99 % bounds, so α = 0.01 per hypothesis, split 0.005 per tail. Within H5.2, the
  extra split of section 9.1 applies.
- **Everything else** is descriptive at 95 %, with no multiplicity claim.
- **PC-G4:** section 10.

## 9. Hypotheses

### 9.1 Primary hypotheses (PC-G3)

| ID | Cell and arm | Estimand and weighting | Supported | Not supported | Otherwise |
|---|---|---|---|---|---|
| **H1.1-PHDE** | P2, A-def | Mean over eligible wells of the per-well mean of (ŵ − d_tot) on days ≥ 120. **Eligible wells:** d_tot ≥ 0.005 on every analysed day, so no clipping region. | 99 % interval ⊂ [−0.5, +0.5] pp | Interval disjoint from [−0.5, +0.5] | Inconclusive |
| **H1.3-PHDE** | N2, A-def | Proportion of wells with ≥ 1 false wear alert (Clopper–Pearson) | Lower 99.5 % one-sided bound > 0.05 | Upper 99.5 % one-sided bound < 0.05 | Inconclusive |
| **H1.3-Kalman** | N2, A-def | As above, for the Kalman benchmark | As above | As above | Inconclusive |
| **H4.1-PHDE** | P2 vs R0, A-def | MAE(P2) − MAE(R0) of (ŵ − w_ref), well-weighted | Lower 99.5 % bound > 0.5 pp | Upper 99.5 % bound < 0.5 pp | Inconclusive |
| **H5.2-PHDE** | R0, **A-match** (setting i) | p̂_365, assessment-pooled | **All** hold: ≥ 3 supported bins spanning ≥ 2 of [0, .15), [.15, .50), [.50, 1]; 99 % interval of calibration-in-the-large ⊂ [−0.05, +0.05]; every supported bin's 99 % interval of (observed − mean p̂) ⊂ [−0.10, +0.10] | Calibration-in-the-large interval or any supported bin's interval entirely outside its band | Inconclusive, including "insufficient support" |

**Why H1.1 uses d_tot.** Under uniform wear, d_tot = w + δ_op − w·δ_op holds exactly. H1.1 therefore
tests **estimator behaviour** (lag, noise, clipping) against the quantity the engine can observe.
The physical part, ŵ − w_ref = (ŵ − d_tot) + δ_op · (1 − w), is reported separately and
descriptively. Wells excluded by the d_tot ≥ 0.005 rule are reported with their count and their
results.

**H1.3 attainability (owner decision 2026-12-12).** N2 has 200 wells and the threshold stays at
0.05. One-sided 99.5 % Clopper–Pearson upper bounds at N = 200, checked independently:

| False-alert wells | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Upper bound | 0.026144 | 0.036559 | 0.045534 | 0.053803 |

"Not supported" is therefore reachable with at most 2 false-alert wells **among 200 valid
wells.** With fewer valid wells, the bounds are recomputed on the actual denominator. The
threshold is not changed to make a decision easier.

**H5.2 composite decision and error control.**
- **"Supported"** needs every component claim to hold: calibration-in-the-large, every supported
  bin, and the support condition. That is an intersection-union rule, so requiring all
  components adds no error.
- **"Not supported"** is a union over components. To control its error, each component's
  "outside" claim is decided at level 0.01/(1 + number of supported bins), Bonferroni within
  H5.2.
- **Insufficient support** (fewer than 3 supported bins, or fewer than 2 probability regions)
  gives **inconclusive.**
- **Scope of error control.** The family-wise statement covers only the five primary decisions.
  It is approximate, because the bootstrap intervals are approximate. Nothing more is claimed.

### 9.2 Secondary (descriptive, 95 %)

- **H1.2** Well mismatch: false sensor flags appear before wear bias, and the flag rate is
  monotonic over W0–W3.
- **H2.1** Under D-H3, Kalman's M0 wear-MAE advantage shrinks or reverses.
- **H2.2** Under D-M2, the advisor's lower-quantile exceedance error by life stage is reported
  with both signs. No direction is assumed.
- **H5.1** is a separate, measurable hypothesis, not established by A4.
  - **Restricted to the exponential reference family D-M1**, where the true instantaneous growth
    rate is the constant λ. Applicable cells: R0, P2, W2, F2 and H3. D-M2 and D-M3 have no
    comparable constant rate, so they are excluded.
  - **Statistic:** post-detection z = (λ_true − λ̂)/SE(λ̂) for PHDE, excluding assessments whose
    growth source is "prior". Zero, non-finite or clipped SEs are counted and excluded, never
    replaced.
  - λ̂ and SE(λ̂) must be the values the advisor actually received (section 7.4). Otherwise H5.1
    stays NOT VERIFIED.
  - **Claim:** SD(z) > 1.25. Supported if the lower 95 % bound > 1.25.
  - **Reported alongside:** the share of clipped slopes and the post-detection finite coverage.
- **H5.2-ii and H5.2-iii:** the same statistics as H5.2 for settings (ii) and (iii).
- **Prior grid:** f ∈ {0.5, 1, 2}. **Oracle arm:** the error removed by the true model.
- **H6.1** Truth randomisation gives byte identity. This is decided in PC-G1 as an E1 test.

### 9.3 M0 control

R0 under A-def and A-match is compared descriptively with the historical `twin validate` and A4
values. **A difference is investigated and reported. It is not taken as proof of a defect, and
agreement is not taken as proof that the code is correct.**

## 10. PC-G4 candidate framework

1. Candidates CAND-1 … 5 are opt-in options. They are developed on development seeds only, after
   PC-G3 has run.
2. **Selection.** A candidate enters PC-G4 if, on development seeds:
   - its target-improvement point estimate meets its margin;
   - no guard point estimate fails;
   - its availability is not lower than the baseline's.

   At most 5. All developed candidates are reported, including those dropped.
3. **The addendum** (merged before KEY-G4 release) fixes, for each candidate: commit,
   configuration, target cell, target metric, improvement margin and direction.
4. **Decision for candidate k** (k_c = number of candidates):
   - **Improvement:** the one-sided bound at level 1 − 0.05/k_c must lie beyond the margin, in the
     favourable direction.
   - **Guards on R0** must all pass at one-sided 95 %, as an intersection-union test (no
     adjustment).
   - **Accepted** if both hold.
   - **Rejected** if the improvement's opposite one-sided bound (same level) lies short of the
     margin, or any guard's opposite one-sided 95 % bound lies beyond its margin.
   - **Inconclusive** otherwise.
5. **Guards on R0** (candidate minus baseline, jointly available assessments):

   | Guard | Margin |
   |---|---|
   | Wear MAE | ≤ +0.10 pp |
   | False-alert wells (Newcombe) | ≤ +0.03 |
   | Brier score (365 d) | ≤ +0.01 |
   | Lower-quantile exceedance, \|·−0.10\| | ≤ +0.03 |
   | False-flag wells | ≤ +0.03 |
   | **Availability** (share of eligible assessments with a forecast) | ≥ −0.01 |
   | **Under-coverage** | Finite and open-ended coverage each ≥ −0.03 |
   | **Over-coverage** | Finite coverage ≤ 0.90 |
   | **Width** | Finite-interval mean width ≤ +10 %, unless the baseline's finite coverage is below 0.75 |
   | **Open-ended share** | Share of open-ended intervals ≤ +0.05 |
   | Interval score (finite, conditional) | ≤ +5 % |

6. **Missing-prediction protection.**
   - Improvement contrasts use joint availability.
   - A sensitivity analysis counts a candidate-missing / baseline-available assessment as a miss
     for coverage and as the baseline's error for MAE.
   - If the decision changes under that sensitivity, it is "inconclusive".
7. **Candidate-specific guard details** may be added in the addendum, frozen before KEY-G4 is
   released. The guards above cannot be removed or loosened.
8. **Defaults are unchanged** whatever the outcome. Rejecting every candidate is a valid result.

## 11. Truth isolation and controls [E1]

- **Import-graph isolation:** engines, the advisor and exporters cannot import the truth
  generator.
- **Truth randomisation:** byte-identical outputs when truth is re-randomised and measurements are
  held fixed.
- **Positive leakage control:** a test-only engine that reads truth is detected.
- **Commissioning causality** test (section 4.1).
- **Oracle confinement:** truth inputs reach only A-orc.
- **Key hygiene:** tests check that no key or key-derived integer is written to logs or outputs.
- **Byte identity** of the default scenario, `web/data/twin_timeline.json`, historical result
  hashes and both tags.

## 12. Archive (per evaluation)

- **Manifest:** commit, command, configuration, key-hash check result, platform, Python, NumPy,
  times.
- **Per well:** truth parameters, rejection attempts with reasons, event day and every cause,
  numerical-failure flags.
- **Per day:** truth, every arm's estimates, measurement hash and identity flag.
- **Per assessment and arm:**
  - p̂ and cause-specific p̂;
  - Ŝ on days 0–365;
  - q05–q95;
  - interval type;
  - the section 7.4 growth fields;
  - stage and availability.
- **Independent recomputation script** that does not import the harness.
- **SHA-256** of every file.

## 13. Deviations

Every deviation is recorded in the decision register, with its reason, before the results are
merged. Nothing is changed after evaluation data are seen.
