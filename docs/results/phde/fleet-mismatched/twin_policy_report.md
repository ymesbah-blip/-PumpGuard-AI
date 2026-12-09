# ESP digital twin: policy comparison (synthetic)

> Synthetic digital-twin run: invented well, invented pump curve, invented costs. Not a measurement, not calibrated to any real ESP, not for operational decisions.

30 simulated wells, 1095 days each (3.0 years). Costs are lost production against a new pump (including downtime) plus workover costs, in US dollars per well per year. Placeholder prices.

The twin's fleet prior is **wrong on purpose** (too optimistic about bearings and wear), to see how much of the advantage survives.

| policy | cost / well / year | failures / well / year | inspections / well / year | twin saves / well / year (95 % CI) | clear? |
|---|---:|---:|---:|---:|:---:|
| twin | 811,287 | 0.00 | 1.18 | n/a |  |
| twin_kalman | 788,474 | 0.01 | 0.00 | -22,813 [-34,770, -7,668] | worse |
| run_to_failure | 1,464,734 | 0.47 | 0.00 | 653,446 [520,591, 806,570] | yes |
| fixed_180d | 929,142 | 0.14 | 0.00 | 117,855 [60,853, 180,858] | yes |
| fixed_120d | 1,049,766 | 0.04 | 0.00 | 238,479 [203,900, 271,474] | yes |
| fixed_270d | 989,160 | 0.27 | 0.00 | 177,873 [131,702, 222,637] | yes |
| fixed_365d | 1,034,218 | 0.32 | 0.00 | 222,931 [163,417, 281,165] | yes |
| fixed_540d | 1,209,124 | 0.38 | 0.00 | 397,837 [324,168, 471,311] | yes |

Best fixed schedule in hindsight: **fixed_180d** (chosen after seeing the results, which favours the calendar).

`twin` uses PHDE as its condition engine (with hydraulic inspections); `twin_kalman` uses the Kalman benchmark (no inspection findings).

"Clear" means the whole 95 % interval of the paired saving is above zero. Edge effects: wells are cut off at the end of the horizon whatever state their pump is in, which affects all policies.
