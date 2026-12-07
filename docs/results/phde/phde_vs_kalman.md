# PHDE vs Kalman benchmark (synthetic)

> Synthetic digital-twin run: invented well, invented pump curve, invented costs. Not a measurement, not calibrated to any real ESP, not for operational decisions.

20 simulated wells per case, 365 days each, evaluation seeds 10000-10019 (reserved for scoring). Both engines read the same daily measurements; nothing is repaired during a run. Simulator ground truth is used only to score.

| case | engine | wear MAE (pp of head) | wear P90 abs err | bearing MAE | bearing MAE after onset | false wear alerts (wells) | first wear alert, days after truth crosses 5 % | RUL 80% PI coverage |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| healthy | phde | 0.18 | 0.38 | 0.000 | n/a | 0/20 | +22 | 100% (500/500) |
| healthy | kalman | 0.14 | 0.29 | 0.004 | n/a | 0/20 | +20 | 100% (500/500) |
| healthy | phde_raw | 0.18 | 0.38 | n/a | n/a | 0/20 | +22 | n/a |
| wear | phde | 0.15 | 0.32 | 0.000 | n/a | 0/20 | +14 | 98% (490/500) |
| wear | kalman | 0.11 | 0.25 | 0.004 | n/a | 0/20 | +12 | 100% (500/500) |
| wear | phde_raw | 0.15 | 0.32 | n/a | n/a | 0/20 | +14 | n/a |
| bearing | phde | 0.18 | 0.37 | 0.005 | 0.008 | 0/20 | n/a | 76% (168/220) |
| bearing | kalman | 0.15 | 0.30 | 0.007 | 0.008 | 0/20 | n/a | 71% (156/220) |
| bearing | phde_raw | 0.18 | 0.37 | n/a | n/a | 0/20 | n/a | n/a |
| drift | phde | 0.20 | 0.41 | 0.000 | n/a | 0/20 | n/a | 100% (500/500) |
| drift | kalman | 0.20 | 0.39 | 0.004 | n/a | 0/20 | n/a | 100% (500/500) |
| drift | phde_raw | 2.85 | 6.67 | n/a | n/a | 20/20 | -146 | n/a |

## Paired differences (PHDE minus Kalman, mean over wells, 95 % bootstrap CI)

Negative = PHDE has the smaller error.

| case | metric | mean difference | 95 % CI |
|---|---|---:|---:|
| healthy | wear MAE | +0.040 pp | [+0.025, +0.056] |
| healthy | bearing MAE | -0.004 | [-0.004, -0.004] |
| wear | wear MAE | +0.043 pp | [+0.031, +0.055] |
| wear | bearing MAE | -0.004 | [-0.004, -0.004] |
| bearing | wear MAE | +0.037 pp | [+0.011, +0.060] |
| bearing | bearing MAE | -0.002 | [-0.002, -0.001] |
| drift | wear MAE | +0.003 pp | [-0.018, +0.024] |
| drift | bearing MAE | -0.004 | [-0.004, -0.004] |

How to read it:

- *Wear error* compares each engine's head-loss estimate with the simulator's stage wear on the days both report one (PHDE reports none during its minimum history).
- *False wear alerts*: wells where the wear-alert rule fired while the true head loss was below 5 %. The drift case is the critical one: a gauge drifting low lowers the apparent head exactly like wear.
- *phde_raw* is an ablation, not an engine: PHDE with the sensor check switched off (drifting readings used as they are). It has no RUL rows.
- *RUL coverage*: a well-calibrated 80 % interval covers about 80 % of the assessments. Assessments are not independent within a well.
- Both engines know the simulator's well model and pump curve exactly; real data would be harder.
