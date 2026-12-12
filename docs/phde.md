# PHDE: Pump Health & Degradation Engine

Module: `pumpguard.twin.phde`. Primary condition engine of the [ESP digital twin](digital-twin.md)
since this release; the Kalman filters (`pumpguard.twin.estimator`) remain selectable as a
benchmark (`--estimator kalman`, policy `twin_kalman`). Results: [`docs/results/phde/`](results/phde/).
3D viewer: [`web/`](../web/README.md).

> **Everything here is synthetic.** The well, the pump curve, the degradation physics, the sensor
> noise and every price are invented. PHDE has only ever read simulated measurements. It is a
> research prototype, not calibrated to any real ESP, and must not be used for operational
> decisions.

Each day PHDE answers four questions per assembly: **what changed**, **which measurements
support it**, **how uncertain it is**, and **which maintenance action that evidence justifies**.
Everything it concludes is written into the timeline, so the 3D viewer can show the evidence
behind every number and every recommendation.

| Pump stages selected, stage-wear case (day 98) | Drifting discharge gauge selected, drift case (day 86) |
|---|---|
| ![Pump wear evidence](images/phde_pump_wear.jpg) | ![Sensor drift evidence](images/phde_sensor_drift.jpg) |

## One daily reading, end to end

```text
plant.measure(day)              flow (BPD), intake & discharge pressure (bar), vibration features
   │
   ▼
SensorCheck.update              well-model residuals → EWMA → flag + fault-direction match
   │                            (shared with the Kalman benchmark)
   ▼
PhdeEngine.step                 hydraulics (head deficit, robust trend, SWI)
   │                            bearings (feature fusion, detection, growth, BDI)
   │                            health (PHI, limiting assembly, status, uncertainty)
   │                            findings (sensor check, hydraulic inspection)
   ▼
DegradationBelief               means + uncertainties (+ the window in which a bearing defect
   │                            could have started unseen)
   ▼
WorkoverAdvisor.advise          particle futures → RUL (median, 80 % interval, failure mode),
   │                            economic pull date, workover recommendation
   ▼
run_unit → DecisionLog          recommendations wait for an operator (approve / reject)
   ▼
twin_timeline.json (schema 3)   per day: phde, estimate (legacy), kalman (benchmark), advice.rul
   ▼
web/ (Three.js)                 select a component → its evidence, synced to the playback day
```

## Hydraulics: stage wear from head, in meters

From the validated flow, intake and discharge readings, at the site speed:

| Quantity | Definition |
|---|---|
| expected head `H_exp` | the unworn catalog curve at the **measured** flow (affinity-scaled), m |
| measured head `H_meas` | `(p_discharge − p_intake) / (ρ g)`, m |
| signed head residual | `H_meas − H_exp`, m: kept as evidence |
| relative head deficit | `(H_exp − H_meas) / H_exp`: a *measured* performance difference |

A 10 % head deficit therefore means "the pump delivered 10 % less head than its catalog curve
at the rate we measured", not a model output. At this operating point 1 bar of pressure
difference is about 10.7 m, about 1 % of head; the daily deficit has a noise of about 0.73 %
(no bias) from the flowmeter and gauge noise, propagated to first order.

**Robust trend.** A Theil–Sen slope with a median intercept, evaluated at today, over the last
**90 days** of comparable readings, gives the current deficit and its rate. The scale is
`max(1.4826 · MAD, propagated noise)` and the standard errors are the least-squares ones
inflated by `1/√0.91` (Theil–Sen's efficiency). Stage wear multiplies every stage's head by
`1 − w`, so the trend level *is* the stage-wear estimate.

**Comparable readings.** Pump running, at least 2 days after start (start-up transients are
excluded), fixed drive speed, measured flow inside the curve's catalog flow range. A trend
needs **at least 14 readings spanning at least 10 days**; until then the hydraulic state is
reported as **insufficient history** (no trend, no rate, no SWI, no advice). The viewer shows
this as a hatched grey state, never as healthy.

**Flagged readings.** A flagged gauge is **substituted** by its well-model value at the
measured flow, retroactively from `max(last clear day, day − 90, install day)`, because a drift
starts before it is detected; the interval closes when the gauge is recalibrated. A flagged
flowmeter **excludes** the whole hydraulic reading, because the expected head depends on the
flow. Every day records, per reading, `used`, `substituted`, `excluded` or `not_used`, and the
raw deficit is kept beside the validated one.

**Stage Wear Index (SWI)**, 0–100, its own scale: `100 · deficit / trip_wear`. 0 = new stages;
100 = the wear (42 % head loss here) at which the modeled operating point reaches the underload
trip. Reported with `± 2σ` from the trend.

## Bearings: damage from vibration features

1. **Healthy references.** For each supplied feature, its level and spread at zero damage from
   the calibration of the package's own signal generator (13 severities × 8 seeds).
2. **Responsive features** are those whose mean moves monotonically by at least 3 healthy
   standard deviations between severity 0 and 1: the envelope **BPFO** ratio, and in signal
   mode (`--vibration signal`) also **RMS** and **kurtosis**. Each is inverted through its
   calibration curve to a damage estimate with a standard error.
3. **Fusion** by inverse variance; the weights are reported as each feature's contribution.
4. **BPFI** does not respond to an outer-race defect. It is reported as a **cross-check**: PHDE
   flags an inner-race signature only if BPFI departs from what the estimated outer-race damage
   explains (`|z| > 3` on 3 of the last 5 readings).
5. **Detection**: fused damage above the detection limit (BPFO healthy mean + 3σ, inverted:
   0.037) on **3 of the last 5** readings; detection latches until the pump is replaced.
6. **Damage and growth** after detection: a Theil–Sen fit of `log(damage)` since onset once
   there are 7 points, otherwise the fleet prior's growth rate.

**Missing vibration data is never read as healthy.** Without a reading the last estimate is
**projected** forward with its growth and an uncertainty that widens with the gap; after
**14 days** the bearing is reported **unavailable** (⊘ No data), and the health index still
carries the last projection. Before 3 readings exist it is *insufficient history*.

**Bearing Damage Index (BDI)**, 0–100: `100 · damage / failure_severity`. 0 = no damage;
100 = the modeled failure.

## Health: one index, the limiting assembly, an honest range

**Pump Health Index (PHI)** = `100 − max(SWI, BDI)`; 100 = healthy reference, 0 = a modeled
failure threshold reached. The assembly with the larger index is the **limiting assembly**.
Status: *normal* (PHI ≥ 70), *watch* (40–70), *alert* (< 40).

- **Uncertainty**: `phi_lo`/`phi_hi` from each index ± 2σ, which come from the measurement noise
  (propagated), the calibration spread (bearings) and the trend fit.
- **Incomplete picture**: if one index is unknown, PHI is an *upper bound* (`phi_lo = 0`), the
  status cannot be *normal* (it is reported as *unknown*), and a limiting assembly is named only
  if the known index is already degraded.

## Remaining life and maintenance

PHDE hands the advisor a `DegradationBelief`: wear and wear rate with their standard errors,
bearing damage and growth with theirs, and the **onset window**, the number of days during which
a bearing defect could have started without being seen (since the last vibration reading, or
since installation while the channel lacks history).

The advisor samples 300 particle futures and reports **RUL to the first modeled event**
(underload trip or bearing failure):

- the **median** (none if fewer than half of the futures fail within the horizon),
- an **80 % prediction interval** (10th–90th percentile),
- the **limiting failure mode** (named when at least 20 % of futures fail and one mode holds at
  least 70 % of them; otherwise *mixed*),
- **beyond the horizon** explicitly, with the share of futures still running at 365 days.

**Time to failure is not the workover date.** The economic pull date minimises the expected cost
per day of the pump's life cycle (renewal reward); it is usually well before the RUL median,
because a planned workover is cheaper than an in-hole failure.

**Evidence-linked recommendations**, each with its evidence and the component it concerns:

| Finding | Recommendation | Evidence carried |
|---|---|---|
| a gauge newly flagged by the well-model check | **check / recalibrate the gauge** before trusting a head deficit | reading vs model, residual, EWMA vs limit, fault-pattern match, PHDE use, raw vs validated deficit |
| deficit lower bound `level − 2σ ≥ 5 %` (then 10 %) for 7 consecutive days, with credible sensors (none flagged, both EWMAs in band) | **hydraulic inspection** (well test with reference gauges, step-rate test) to confirm stage wear | trend ± σ, expected and measured head, residual, wear rate, SWI, readings in the trend, EWMAs |
| best pull day within the rig lead time | **workover** | cost rates, RUL median and interval, limiting mode, PHI, SWI, BDI |

Every recommendation waits for an operator's approval or rejection (name, time, comment), as
before. In the simulation an approved inspection is performed the next day at $5 k plus half a
day of lost production, and returns the reference head test (true wear + 0.4 % noise).

## Validation: PHDE vs the Kalman benchmark

`pumpguard twin validate`: four synthetic cases, 20 wells each, 365 days, **evaluation seeds
10000–10019** (reserved; the demos and unit tests use seeds below 1000, so no threshold was tuned
on the scored wells). Both engines read the **same** daily measurements of the same wells;
nothing is repaired during a run. Simulator truth is used **only** to score. Full report:
[`results/phde/phde_vs_kalman.md`](results/phde/phde_vs_kalman.md) (+ JSON and per-assessment CSVs).

| case | engine | wear MAE (pp of head) | bearing MAE after onset | false wear alerts | RUL 80 % PI coverage (n) |
|---|---|---:|---:|---:|---:|
| healthy | PHDE / Kalman | 0.18 / 0.14 | n/a | 0/20 / 0/20 | 100 % (500) / 100 % (500) |
| wear | PHDE / Kalman | 0.15 / 0.11 | n/a | 0/20 / 0/20 | 98 % (500) / 100 % (500) |
| bearing | PHDE / Kalman | 0.18 / 0.15 | 0.008 / 0.008 | 0/20 / 0/20 | **76 % (220) / 71 % (220)** |
| **drift** | PHDE / Kalman | 0.20 / 0.20 | n/a | **0/20 / 0/20** | 100 % (500) / 100 % (500) |
| drift | PHDE without sensor check (ablation) | **2.85** | n/a | **20/20** | n/a |

**What this shows, and what it does not.**

- **Wear vs drift, the key comparison.** A discharge gauge drifting low lowers the apparent
  head exactly like wear. Without the sensor check, the same robust trend raises a false wear
  alert in **20 of 20** drift wells (in the few whose true loss later reached 5 %, a median of
  146 days too early; in the others it never did) and its wear error grows 14-fold. With it, **0 of 20**, and the recommendation is a sensor check instead.
  The Kalman benchmark shares the same sensor check, so it also has 0/20: the protection comes
  from validating the readings, not from the trend method.
- **Wear accuracy: the Kalman filter is slightly better**, by 0.04 pp of head [0.03, 0.06] in the
  wear case. Its constant-rate model is exactly the simulator's wear law; PHDE's robust trend
  assumes less and pays a little variance for it. Both errors are below 0.2 pp.
- **Bearing**: equal after onset (0.008); PHDE's lower overall MAE comes from reporting exactly
  zero before detection, which is a convention, not skill.
- **RUL coverage** is only informative in the bearing case, where events fall inside the
  horizon: PHDE's 80 % interval covers 76 % of 220 assessments, Kalman's 71 %; both are a
  little narrow. In the other cases the true event lies beyond the 365-day horizon and an
  interval open beyond the horizon covers it trivially (hence 98–100 %). Assessments within a
  well are not independent.
- **Wear-alert delay** (wear case): the first alert comes 14 days (median) after the true head
  loss crosses 5 % for PHDE, 12 for Kalman: the 7-day persistence and the 2σ lower bound are
  deliberately conservative.

### Fleet economics

`pumpguard twin evaluate` (30 wells × 3 years, paired, 95 % bootstrap CI;
[`results/phde/fleet/`](results/phde/fleet/twin_policy_report.md)):

| policy | cost / well / year | in-hole failures / well / year | inspections / well / year | PHDE twin saves / well / year (95 % CI) |
|---|---:|---:|---:|---:|
| **twin (PHDE)** | **$811 k** | **0.00** | 1.18 | |
| twin_kalman (benchmark) | $786 k | 0.00 | 0 | **−$25 k [−$33 k, −$20 k]** |
| best calendar in hindsight (180 days) | $929 k | 0.14 | 0 | $118 k [$61 k, $181 k] |
| run to failure | $1,465 k | 0.47 | 0 | $653 k [$521 k, $807 k] |

> **Prior used by these archived results.** They were produced before Phase A item A5, when the
> twin used the simulator's own fleet prior by default (the oracle). Since A5 the default is
> the independent prior tested in A4 (D-35). These archived results were not rerun; see
> [`research/v06-phase-a-report.md`](research/v06-phase-a-report.md).

**The PHDE-driven twin is clearly more expensive than the Kalman twin in this simulator**, by
about $25 k per well per year. The breakdown is the price of its hydraulic inspections: about
1.2 per well-year at $5 k plus half a day of production (≈ $15 k at the placeholder prices),
with the same number of workovers and no in-hole failures for either. In a simulator where the
twin's well model is exact, an inspection can only *confirm* what the twin already knows, so it
cannot pay back here. Its value would come on real wells, where a head deficit can also come
from gas, viscosity, a mis-fitted curve or a bad gauge. That is an untested claim, and the
inspection cost and downtime are parameters (`Economics.inspection_usd`,
`inspection_downtime_days`) to set for a real site. Against the calendar and run to failure the
PHDE twin keeps a clear advantage. With a deliberately wrong fleet prior (`--mismatched-prior`),
the PHDE twin's decisions did not change at all ($811 k, 0 failures; the advice changed but no
pull date did), while the Kalman twin had one in-hole failure in 90 well-years
([`results/phde/fleet-mismatched/`](results/phde/fleet-mismatched/twin_policy_report.md)).

## Regression tests

`tests/test_phde.py` (25 tests) covers, among others: the robust trend; **insufficient
history** (no index, no advice, PHI as an upper bound); the measured head deficit and SWI;
a **drifting gauge** substituted with no wear finding (and the ablation raising one); a
suspect flowmeter excluding the reading; **missing vibration** (projected, then unavailable,
with a wider forecast); signal-mode features and the BPFI cross-check; **pump replacement**
(engine state and in a full run); a **beyond-horizon** forecast and the underload-trip mode;
both acceptance cases; Kalman still selectable; the timeline v2 header; the engine comparison
and its strict JSON. `tests/test_twin.py` checks that every committed viewer file is exactly
what `pumpguard twin run` produces, and `tests/e2e/viewer_replay.cjs` drives the viewer.

## Acceptance demonstration: Python → JSON → Three.js

`tests/e2e/viewer_replay.cjs` generates nothing itself: it serves `web/` and replaces the case
files with timelines just written by the CLI, then, in Chromium:

1. **Stage wear** (`--scenario wear`): plays from day 90; the twin pauses on day 98 with a
   *hydraulic inspection* recommendation (evidence: credible flow and pressure readings, robust
   deficit trend). Clicking the pump **in 3D** opens its panel: measured head 81 m (6.9 %)
   below the catalog curve, trend 6.0 % ± 0.4 %, wear rate +1.93 ± 0.23 pp / 30 days, SWI 14.4,
   lower bound above 5 % for 7 of 7 days, "flow and both pressure gauges are credible". The
   recommendation is approved through the normal workflow.
2. **Gauge drift** (`--scenario drift`): plays from day 80; the twin pauses on day 85 with a
   *check / recalibrate the discharge gauge* recommendation (fault-pattern match: discharge
   gauge 0.97). Clicking the gauge **in 3D** shows: reads 153.74 bar where the well model
   expects 155.05 bar at the measured rate, EWMA −1.52σ outside the ±0.92σ band, the intake
   gauge and flowmeter stay consistent with each other, and PHDE substitutes the reading (head
   deficit 2.4 % validated instead of 3.6 % raw). No hydraulic inspection is raised.

It also checks a 390 px wide screen and a schema-1 file. CI runs it (`viewer-e2e` job) on
fresh CLI output and keeps the screenshots as an artifact.

## Limitations

- **Synthetic only.** PHDE and the benchmark know the simulator's well model, pump curve and
  vibration calibration exactly. Real ESPs bring gas, viscosity, emulsions, scale, reservoir
  depletion, speed changes and curve mismatch, none of which is modelled. Results are an upper
  bound, not a field result.
- **Fixed speed.** The trend compares readings at one drive speed; VSD speed changes would need
  the affinity correction per reading and are not exercised.
- **One wear mode, one bearing mode** (outer race). The inner-race path is only a cross-check.
- **Inspection value is not demonstrated**: see the fleet economics above.
- **RUL intervals are slightly narrow** for bearings (76 % for a nominal 80 %), and coverage in
  the other cases is trivially high because the events are beyond the horizon.
- **Placeholder economics** ($70/bbl, 50 % water cut, $150 k workover, $5 k inspection).

## Reproduce

```bash
pip install -e .
pumpguard twin run --scenario story --out outputs/twin              # the demo year (PHDE)
pumpguard twin run --scenario drift --days 160 --out outputs/drift  # case 2
pumpguard twin run --scenario story --estimator kalman --out outputs/twin_kalman   # benchmark
pumpguard twin run --scenario bearing --vibration signal --vibration-outage 120 134 --days 200
pumpguard twin validate --out docs/results/phde                     # PHDE vs Kalman (~1 min)
pumpguard twin evaluate --out docs/results/phde/fleet               # fleet economics (~2 min)
pumpguard twin evaluate --mismatched-prior --out docs/results/phde/fleet-mismatched
python -m http.server -d web 8000                                   # viewer: http://localhost:8000
```

`twin validate` is deterministic: the same command reproduces the committed report byte for
byte (evaluation seeds 10000–10019).
