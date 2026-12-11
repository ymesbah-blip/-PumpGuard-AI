# ESP digital twin (v0.6 research preview)

Module: `pumpguard.twin`. Command: `pumpguard twin run | evaluate | validate`. 3D viewer:
[`web/`](../web/README.md). Condition engine: **PHDE**, see [phde.md](phde.md). The Kalman filters
described in section 2 are kept as the benchmark (`--estimator kalman`, policy `twin_kalman`).

> **Everything here is synthetic.** The well, the pump curve, the degradation physics, the
> sensor noise and every price are invented. The twin runs on a simulator and has never seen a
> real ESP. It is a research prototype and must not be used for operational decisions.

**What if an ESP could tell you when it is worth pulling?**

A downhole pump degrades in two ways that no single gauge shows directly. Sand wears the
stages, so the pump makes less head and the well produces less every day. A bearing defect,
once it starts, grows until the pump fails in the hole, which is the expensive outcome: an
unplanned workover, a longer wait for a rig and damage to fish out. The usual answer is a
calendar (pull every N months) or running it to failure. The twin estimates the hidden state
from ordinary measurements and recommends the workover when it pays for itself. A person
approves or rejects every recommendation.

![One synthetic year: truth vs twin estimate](images/twin_run.png)

*One synthetic year (`pumpguard twin run`). Gray: hidden truth. Blue: PHDE estimate with a
±2σ band (it starts after its minimum history of about two weeks); dashed: the Kalman benchmark.
The discharge gauge starts drifting on day 90 and is flagged on day 119, then recalibrated. The
head deficit stays above 5 % for a week with credible gauges on day 161: a hydraulic inspection
confirms it the next day. A bearing defect starts on day 150; the twin recommends a workover on
day 222 and the ESP is pulled on day 225. Run to failure, the same pump fails on day 257.*

## How it works

```text
          hidden truth                     what the control room sees
 ┌──────────────────────────┐      ┌────────────────────────────────────┐
 │ stage wear w (sand)      │ ───► │ flowmeter, intake & discharge      │
 │ bearing damage b         │      │ gauges, downhole vibration channel │
 └──────────────────────────┘      └─────────────────┬──────────────────┘
                                                     ▼
                       ┌───────────────────────────────────────────────┐
                       │ TwinEstimator                                 │
                       │  · Kalman filter: wear and wear rate          │
                       │  · extended KF: bearing damage, growth rate   │
                       │  · well-model residuals: drifting sensor?     │
                       └─────────────────┬─────────────────────────────┘
                                         ▼
                       ┌───────────────────────────────────────────────┐
                       │ WorkoverAdvisor: renewal-reward cost rate     │
                       └─────────────────┬─────────────────────────────┘
                                         ▼
                       DecisionLog: recommendation → operator decides
                       (name, time, comment) → action
```

### 1. Plant (`twin.plant`): the synthetic well

- **Operating point.** Your v0.3 hydraulics: `illustrative_esp()` (250 stages) on
  `illustrative_well()` at 3,500 rpm gives about 1,174 BPD when new. Stage wear `w` multiplies
  every stage's head by `1 − w` and the operating point is re-solved on the system curve (a
  table over `w` is built once).
- **Stage wear** grows at a pump-specific rate (0.01–0.05 % of head per day) plus small noise.
- **Bearing damage** `b` is zero until a random onset day (exponential, mean 500 days), then
  starts at 0.05 and grows exponentially (1.5–4.5 % per day). The ESP fails at `b = 1`.
- **Underload trip.** If wear drops the rate below 40 % of the new pump's rate, the drive trips.
- **Sensors.** Surface flowmeter (1.5 % noise), downhole intake and discharge gauges (0.3 bar),
  and a vibration channel reported as the envelope BPFO peak ratio. That channel comes from the
  package's own `simulate()` + `extract_all_features()`: a calibration table (13 severities × 8
  seeds) drives a fast surrogate, and `--vibration signal` runs the full waveform every day.
- **Drift.** Any sensor can drift linearly (`--drift discharge 90 0.02` = +0.02 bar/day from day
  90). Recalibrating it, or pulling the ESP for the downhole gauges, ends the drift.
- **Common random numbers.** Randomness is keyed by `(seed, unit, pump, day)`, so every policy
  sees the same pump lives and the same sensor noise.

### 2. Estimator (`twin.estimator`): seeing what sensors cannot

> Since the PHDE release the primary engine is [`twin.phde`](phde.md), which estimates wear from
> a robust trend of the measured head deficit and bearing damage from fused vibration features,
> and reports evidence, uncertainty and missing data explicitly. The Kalman filters below are
> the benchmark; the sensor check is shared by both.

| Hidden quantity | Model | Measurement |
|---|---|---|
| Stage wear `w`, rate `ẇ` | Kalman filter, constant rate | `w_obs = 1 − H_measured / H_new(Q_measured)`, with `H_measured = (p_dis − p_int)/(ρg)` and the noise propagated to first order |
| Bearing damage `b`, growth `λ` | Extended KF, `b ← b·exp(λ)` | envelope BPFO ratio through the calibration curve |

**Sensor drift by analytic redundancy.** The well itself links the sensors. The inflow model
says what the intake pressure should be at the measured rate (`p_r − Q/PI`), and the tubing
model says what the discharge pressure should be (`p_wh + ρgL + kQ²`). The twin standardises
the two residuals and smooths them with an EWMA (λ = 0.1, limit 4σ, 3 days of persistence).
When one leaves its band, the twin compares the pair of EWMAs with each sensor's *fault
direction* (a gauge bias moves only its own residual; a flowmeter bias moves both in a ratio
set by the model slopes) and flags the closest. A flagged gauge is replaced by its model value
in the wear filter until someone approves a recalibration.

In 10 seeded runs per case (drift from day 120): discharge drift (0.02 bar/day) was isolated
10/10, intake drift (0.03 bar/day) 9/10, flowmeter drift (0.05 %/day) 7/10, and there was no
false alarm in 10 clean years. Intake and flowmeter faults are hard to separate: at this
operating point their fault directions are only about 28° apart.

### 3. Advisor (`twin.advisor`): when does a workover pay?

One pump life is a cycle. It costs the production lost to wear while running, plus one
workover at the end: $150 k and 5 days of lost production if planned, $250 k and 20 days if the
pump failed. Following the classic renewal-reward argument, the best moment to pull minimises
the expected **cost per day of cycle**. The advisor samples 300 futures from the twin's current
belief (Kalman means and uncertainties, plus the fleet's onset rate for a bearing that has not
started to fail), evaluates every candidate pull day over the next 365 days, and recommends a
workover when the best day is within the rig lead time (3 days).

Each recommendation carries its evidence: 30-day failure probability, expected cost rate now
vs run to failure, estimated wear and bearing damage.

### 4. People in charge (`twin.decisions`)

Nothing happens without a decision. Every recommendation (workover or recalibration) goes to a
`DecisionLog` and waits for an operator's approval or rejection, recorded with a name, an ISO
time and a comment, and saved as JSON Lines (`decision_log.jsonl`). In simulations a
`SimulatedOperator` approves, labelled as such. In the 3D viewer, you decide.

## Results on a simulated fleet

> **Updated with PHDE**: the PHDE-driven twin costs $811 k per well per year, $118 k [$61 k,
> $181 k] less than the best calendar and $25 k [$20 k, $33 k] more than this Kalman twin, the
> price of its hydraulic inspections; see [phde.md](phde.md#fleet-economics) and
> [`results/phde/fleet/`](results/phde/fleet/twin_policy_report.md). The table below is the
> v0.6 Kalman twin, unchanged (policy `twin_kalman`).

> **Prior used by these archived results.** They were produced before Phase A item A5, when the
> twin used the simulator's own fleet prior by default (the oracle). Since A5 the default is
> the independent prior tested in A4 (D-35). These archived results were not rerun; see
> [`research/v06-phase-a-report.md`](research/v06-phase-a-report.md).

`pumpguard twin evaluate`: 30 wells drawn from the fleet prior, 3 years each, every policy on
the same wells, paired differences, 95 % bootstrap intervals over wells. Full reports:
[`docs/results/twin-v0.6/`](results/twin-v0.6/).

| policy | cost / well / year | in-hole failures / well / year | twin saves / well / year (95 % CI) |
|---|---:|---:|---:|
| **twin (Kalman, v0.6)** | **$786 k** | **0.00** | |
| best calendar in hindsight (every 180 days) | $929 k | 0.14 | $143 k [$89 k, $205 k] |
| every 365 days | $1,034 k | 0.32 | $248 k [$188 k, $306 k] |
| run to failure | $1,465 k | 0.47 | $679 k [$549 k, $830 k] |

**To be fair to the calendar.** The 180-day interval was picked *after* seeing the results,
which a real site cannot do, and it already captures most of the gain over run-to-failure. The
twin's real advantage is that it finds the interval on its own for each pump: pull early when
a bearing starts to go, leave a healthy pump in the hole longer.

**Robustness.** With a deliberately wrong, over-optimistic fleet prior
(`--mismatched-prior`: bearing defects assumed to start twice as late and grow about twice as
slowly, stages assumed to wear half as fast), the saving against the best calendar is $141 k [$89 k, $198 k] with one in-hole
failure in 90 well-years. The Kalman filters learn each pump's actual growth from the data, so
the prior matters little here.

## What it is not (yet)

- **The twin knows the simulator's physics exactly.** Same well model, same pump curve, same
  vibration calibration. That is the biggest reason these results are an upper bound. A wrong
  productivity index, reservoir pressure depletion, gas, viscosity or a mis-fitted pump curve
  have not been tested.
- **No real data.** The next milestone is validation on real ESP historian data (daily rates,
  intake/discharge pressures, motor current, vibration) from an operating well.
- **Placeholder economics.** $70/bbl, 50 % water cut, $150 k workover, $100 k failure extra.
  Change `Economics` to your own numbers; conclusions can change with them.
- **Simplified degradation.** One wear mode, one bearing mode, no motor or cable failures, no
  scale, no gas lock. Speed changes with the VSD (to slow wear or protect a failing bearing)
  are a natural next step and are not modelled.
- **Edge effects.** Wells are cut off at the end of the horizon whatever state their pump is in.

## Reproduce

```bash
pip install -e .
pumpguard twin run --out outputs/twin                    # one year, writes the timeline + figure
pumpguard twin run --drift flow 60 0.0005 --days 200     # try another faulty sensor
pumpguard twin evaluate --out outputs/twin_evaluation    # fleet comparison (~1 min)
pumpguard twin evaluate --mismatched-prior               # robustness check
pumpguard twin validate --out outputs/phde_validation    # PHDE vs Kalman benchmark
```

```python
from pumpguard.twin.simulation import Policy, TwinScenario, run_unit, write_timeline

scenario = TwinScenario.story(days=365)
result = run_unit(scenario, Policy("twin"), record=True)
print(result.summary())
write_timeline(scenario, result, "outputs/twin/twin_timeline.json")  # feeds the 3D viewer
```
