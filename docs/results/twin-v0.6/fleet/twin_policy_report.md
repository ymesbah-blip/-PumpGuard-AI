# ESP digital twin: policy comparison (synthetic)

> Synthetic digital-twin run: invented well, invented pump curve, invented costs. Not a measurement, not calibrated to any real ESP, not for operational decisions.

30 simulated wells, 1095 days each (3.0 years). Costs are lost production against a new pump (including downtime) plus workover costs, in US dollars per well per year. Placeholder prices.

| policy | cost / well / year | failures / well / year | twin saves / well / year (95 % CI) | clear? |
|---|---:|---:|---:|:---:|
| twin | 786,093 | 0.00 | n/a |  |
| run_to_failure | 1,464,734 | 0.47 | 678,641 [548,784, 829,852] | yes |
| fixed_180d | 929,142 | 0.14 | 143,050 [88,652, 205,190] | yes |
| fixed_120d | 1,049,766 | 0.04 | 263,674 [230,905, 295,269] | yes |
| fixed_270d | 989,160 | 0.27 | 203,067 [159,689, 246,619] | yes |
| fixed_365d | 1,034,218 | 0.32 | 248,126 [187,535, 306,252] | yes |
| fixed_540d | 1,209,124 | 0.38 | 423,032 [350,007, 496,249] | yes |

Best fixed schedule in hindsight: **fixed_180d** (chosen after seeing the results, which favours the calendar).

"Clear" means the whole 95 % interval of the paired saving is above zero. Edge effects: wells are cut off at the end of the horizon whatever state their pump is in, which affects all policies.
