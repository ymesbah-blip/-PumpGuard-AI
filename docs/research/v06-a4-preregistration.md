# v0.6 Phase A, A4: honest default prior, preregistration

Status: **design approved by the owner on 2026-12-11, with the clarifications below folded in;
decision D-35. Not run.** This registration authorises the experimental design only. The
registered run happens **once**, and only after a separate owner approval to execute it (PA-G3).
Until then, the harness may run only on non-reserved seeds (section 9).

Synthetic only. A4 produces no evidence about real pumps or ESPs.

## 1. Question

How much do the twin's condition estimates and remaining-life intervals depend on the twin
knowing the simulator's own fleet prior?

On `main`, the twin is given the prior that generates the pump lives unless a scenario says
otherwise (`twin_prior = None` falls back to the truth prior). A4 runs the same wells twice. The
two arms differ **only** in the prior given to the twin's engines and advisor:

| Arm | Twin prior | Role |
|---|---|---|
| **O** (oracle) | the simulator's truth prior, `FleetPrior()`, passed **explicitly** | research reference, the situation on `main` today |
| **I** (independent) | `A4_INDEPENDENT_PRIOR` (section 3) | the honest default after A4 |

Nothing is tuned and no hypothesis is tested. The result is an estimate of the difference
between the arms, reported in full whatever its sign. PA-G3 has no performance threshold.

## 2. Truth prior (generates the wells; unchanged)

`FleetPrior()` as on `main` (`src/pumpguard/twin/plant.py`):

| Parameter | Value |
|---|---|
| `wear_rate_range` | (0.0001, 0.0005) fraction of head per day |
| `wear_noise_per_day` | 0.0001 |
| `onset_mean_days` | 500 |
| `growth_range` | (0.015, 0.045) severity per day |
| `initial_severity` | 0.05 |
| `failure_severity` | 1.0 |

## 3. Independent prior

### 3.1 Values (absolute; approved, fixed)

| Parameter | Independent prior I | Offset from truth (descriptive only) |
|---|---|---|
| `wear_rate_range` | (0.00005, 0.0008) | midpoint +42 %, width ×1.9 |
| `wear_noise_per_day` | 0.0002 | ×2 |
| `onset_mean_days` | 800 | +60 % |
| `growth_range` | (0.01, 0.06) | midpoint +17 %, width ×1.7 |
| `initial_severity` | 0.05 | equal: a model definition (severity at onset) |
| `failure_severity` | 1.0 | equal: defines "failure" on the severity scale |

### 3.2 Independence is procedural

This is a synthetic study, and the author of the values in 3.1 could see the truth prior.
Independence is therefore **procedural, not externally established**: the values do not come
from field data or a source outside this project. What makes them independent is the
following procedure, and each step can be checked:

1. The values are absolute numbers, registered here before any A4 run. They are not computed
   in code from `FleetPrior()`, from the truth block or from anything derived from either. The
   offsets in 3.1 are computed only for the report.
2. `A4_INDEPENDENT_PRIOR` is a module constant. Tests check that its values equal 3.1 exactly
   and that the module defining it does not read the truth prior. The check inspects the
   module's source with an AST, as the A2 tests do.
3. No value changes after any A4 output has been seen. A different prior would need a new
   registration, and its results would be reported next to these ones, never instead of them.

The choice of a single independent prior can affect the result, in either direction. That
choice is a limitation of A4 and is reported in A5.

### 3.3 Oracle prior only in the research comparison

The truth prior reaches the twin only in arm O of this comparison, where the A4 harness passes
it explicitly. After a valid, fully reported run (section 8), two changes are made in the same
PR as the result, **whatever the numbers show** (owner decision 4):

- `TwinScenario()` uses `A4_INDEPENDENT_PRIOR` by default;
- the implicit fallback from `twin_prior = None` to the truth prior is removed, so an oracle
  prior is only ever an explicit argument.

The committed viewer timelines are regenerated with the same commands, and A5 lists every
changed number.

## 4. Scenarios and reserved seeds (approved)

All seeds below are disjoint from 10000–10019 (the PHDE vs Kalman report) and from seeds below
1000 (demos, tests, smoke runs).

| Scenario | Wells | First pump's life | Plant seeds | Plant `unit` |
|---|---|---|---|---|
| `fleet` | 20 | drawn from the **truth prior**, `FleetPrior().sample(np.random.default_rng([seed, 4, 99]))`; no sensor drift | 21000–21019 | 4 |
| `healthy` | 20 | `case_well("healthy", w, seed_base=20000)` | 20000–20019 | 0 |
| `wear` | 20 | `case_well("wear", w, 20000)` | 20000–20019 | 1 |
| `bearing` | 20 | `case_well("bearing", w, 20000)` | 20000–20019 | 2 |
| `drift` | 20 | `case_well("drift", w, 20000)`, discharge gauge drifting low | 20000–20019 | 3 |

- **Observation.** Each well is observed for days 1–365, with nothing repaired. Observation
  stops after the first modeled failure; days after it are not eligible (they are not counted
  as missing).
- **True event time.** This is the day of the first modeled failure of the same well left
  untouched, followed up to the **truth window of 2000 days**.
- **Same measurements in both arms.** Each arm builds its own plant from the same arguments.
  Before scoring, the harness compares the SHA-256 of each well's daily measurement stream in
  arm O and arm I. If any pair differs, the run is void and reported as a deviation.

## 5. Engines and settings (unchanged from `main`)

- **PHDE** is the primary engine, run with `PhdeConfig()`. The **Kalman benchmark**
  (`TwinEstimator`) is the second engine. Both receive the arm's prior.
- **Advisor:** `WorkoverAdvisor` with `AdvisorConfig(n_particles=300)`, horizon 365 days and
  seed 0, so it is deterministic. It also receives the arm's prior.
- **Assessments** are made on every day divisible by 14 while the well is observed, using an
  80 % prediction interval (`RUL_INTERVAL`).
- **Wear-alert rule:** `level - 2 sd >= 5 %` for 7 consecutive days with credible sensors, as
  in `validation.py`.

## 6. Metrics (registered; the only primary outputs)

Each metric is computed per scenario (5) × engine (2) × arm (2).

### 6.1 Days and estimates

| Term | Meaning, for one well and one engine |
|---|---|
| eligible day | an observed day (1–365, before the first modeled failure); for M2, also with true bearing damage > 0 |
| available | the arm's engine reports an estimate that day (PHDE reports no wear trend during its minimum history and no bearing estimate while the bearing status is "insufficient history") |
| missing | eligible but not available |
| paired | available in **both** arms |

### 6.2 Assessments and censoring (M4)

- **Assessment.** An assessment is due on each eligible day divisible by 14. It is
  **available** in an arm if that arm's advisor produced an interval, which requires the engine
  to have a belief. A due assessment that is not available is **missing**.
- **Reported interval → scored interval.** The advisor reports `low` and `high`, either of
  which may be open:

  | Reported | Scored interval |
  |---|---|
  | `low` and `high` both given | [`low`, `high`] |
  | `high` open (the 90th percentile is beyond the 365-day horizon) | [`low`, ∞) |
  | `low` also open | (365, ∞) |

  This open-ended convention is part of the registration. The number of assessments counted
  as covered *only because* the upper end is open is reported for each cell.
- **True remaining life.** At an assessment on day *t*:
  - if the well's first modeled failure falls on day *E* ≤ 2000, the true remaining life is
    T = *E* − *t* (**observed**);
  - otherwise the event is **right-censored** at C = 2000 − *t*: all that is known is T > C.
    The end of the truth window is **never** treated as a failure.
- **Scoring.**

  | True remaining life | Scored interval | Result |
  |---|---|---|
  | observed T | [lo, hi] | covered if lo ≤ T ≤ hi, otherwise a miss |
  | censored (T > C) | finite hi ≤ C | miss, since T > C ≥ hi |
  | censored | open hi, lo ≤ C | covered, since T > C ≥ lo |
  | censored | finite hi > C, or open hi with lo > C | **unscorable**: excluded from the denominator and counted |

### 6.3 The four metrics

| # | Metric | Definition |
|---|---|---|
| M1 | Wear MAE | mean \|estimated − true stage wear\|, in percentage points of head, over **paired** eligible days |
| M2 | Bearing MAE after onset | mean \|estimated − true bearing damage\| (severity scale 0–1), over **paired** eligible days with true damage > 0 |
| M3 | False wear alerts | number of wells, out of 20, where the wear-alert rule first fired while true wear was < 5 % |
| M4 | RUL 80 % interval coverage | covered ÷ scorable assessments |

**Aggregation and weighting.**

- **M1 and M2.** For each well, compute its MAE over its paired days. The arm's value is the
  **unweighted mean over wells** that have at least one paired day, so every well counts
  equally whatever its number of days. Wells without a paired day are excluded from that
  metric and counted.
- **M3.** A count of wells.
- **M4 per arm.** Pooled over all scorable assessments of the arm (a ratio estimator), so each
  well is weighted by its number of scorable assessments.
- **M4 paired.** The arms are compared on **jointly scorable** assessments: the same well and
  day, scorable in both arms. The joint coverage of each arm and their difference are reported
  on this set.

### 6.4 Counts reported for every cell

| Metric | Counts |
|---|---|
| M1, M2 | eligible, available, missing and paired days per arm; wells with ≥ 1 paired day |
| M4 | due, available, missing, scorable, unscorable and jointly scorable assessments per arm; censored wells (no modeled failure by day 2000); assessments covered only because the interval is open |

A cell that cannot be computed is reported as **n/a with the reason**. For example, M2 is n/a
in `healthy`, where no defect occurs.

## 7. Statistical methods (approved)

- **Unit of resampling: the well.** Days and assessments within a well are not independent.
- **Bootstrap.**
  - For each scenario × engine, one matrix of resampled well indices (2000 resamples × 20
    wells, drawn with replacement) comes from `np.random.default_rng([20261211,
    scenario_index, engine_index])`. Scenario order is fleet, healthy, wear, bearing, drift;
    engine order is phde, kalman.
  - The **same** resampled wells are applied to both arms and to every metric of that cell, so
    paired well identities are kept.
  - Each resample recomputes the metric exactly as in 6.3: the well-level means for M1 and M2,
    the count for M3, the pooled ratio for M4.
- **Intervals reported.** For each metric: the value and the 95 % percentile interval for arm
  O, for arm I, and for the paired difference I − O. For M1 and M2 the difference is the mean
  over wells with a paired day in both arms of (well MAE in I − well MAE in O). For M3 it is the
  count in I minus the count in O. For M4 it is joint coverage in I minus joint coverage in O. A
  resample with no eligible well for a metric gives no value for that metric; the number of
  resamples that did give a value is reported.
- **Descriptive only.** There are no p-values and no significance tests. Because nothing is
  confirmatory, no multiplicity correction is applied, and the report says so.

## 8. Acceptance criteria (PA-G3)

PA-G3 **passes** when all of the following hold, **whatever the numbers**:

1. The owner gave a separate approval to execute, after this registration was merged.
2. The run started from a clean, recorded commit, using the registered command (section 9).
3. The manifest records:
   - the commit;
   - the command;
   - the configuration (every value in sections 2–7);
   - the Python version, the platform, and the versions of numpy, pandas and pumpguard;
   - a SHA-256 of the installed package list;
   - start and end times (UTC).
4. The measurement-identity check (section 4) passed for every well.
5. Every cell of scenario × engine × arm × metric is reported, together with the counts of 6.4
   and the intervals of section 7. A cell that cannot be computed is reported as n/a with its
   reason.
6. The result files (JSON, Markdown, per-well and per-assessment CSVs, manifest) are archived
   with their SHA-256 values in `docs/results/twin-v0.6/a4/`.
7. No value in sections 2–7 was changed after any A4 output was seen. Any deviation is recorded
   in the decision register **before** the report is merged.

PA-G3 is **FAIL** if the run is incomplete or a criterion is broken, and **BLOCKED** while the
execution approval is not given. No seed is replaced and no result is withheld.

## 9. Harness, commands and pre-run checks

- **Registered command:** `pumpguard twin a4 --registered --out docs/results/twin-v0.6/a4`.
  - It runs only the seeds of section 4.
  - It refuses to start if the git working tree is not clean.
  - It refuses to start if the output folder already holds a result.
- **Smoke command:** `pumpguard twin a4 --smoke --out outputs/a4_smoke`.
  - It uses seeds 900–902 for every scenario, as three wells per scenario.
  - Its outputs are discarded and never reported.
- **Other runs.** Without `--registered`, the harness refuses any seed at or above 1000.
- **Before the execution approval** (non-reserved seeds only):
  - unit tests of the harness, the independence checks (3.2), the measurement-identity check,
    the censoring and interval rules (6.2) and the paired bootstrap (7);
  - CI on Linux and Windows, and macOS on `main`;
  - one smoke run, to measure run time and check the output format.

  The results of these checks are given to the owner in a pre-run verification report, with
  the request for execution approval.

## 10. Reporting (A5)

The A5 report contains:

- every metric for both arms, with the paired differences, intervals and counts;
- the prior offsets (3.1);
- the changes the new default makes to the demo timelines.

Limits stated in the report:

- synthetic wells;
- both engines know the simulator's well model and pump curve exactly;
- a single independent prior, chosen procedurally by an author who could see the truth prior;
- open-ended intervals scored by the convention of 6.2.

If arm I makes PHDE look worse, that is reported as it is.
