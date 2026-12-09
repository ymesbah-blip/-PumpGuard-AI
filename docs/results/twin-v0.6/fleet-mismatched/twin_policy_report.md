# ESP digital twin: policy comparison (synthetic)

> Synthetic digital-twin run: invented well, invented pump curve, invented costs. Not a measurement, not calibrated to any real ESP, not for operational decisions.

30 simulated wells, 1095 days each (3.0 years). Costs are lost production against a new pump (including downtime) plus workover costs, in US dollars per well per year. Placeholder prices.

The twin's fleet prior is **wrong on purpose** (too optimistic about bearings and wear), to see how much of the advantage survives.

| policy | cost / well / year | failures / well / year | twin saves / well / year (95 % CI) | clear? |
|---|---:|---:|---:|:---:|
| twin | 788,474 | 0.01 | n/a |  |
| run_to_failure | 1,464,734 | 0.47 | 676,260 [541,695, 832,264] | yes |
| fixed_180d | 929,142 | 0.14 | 140,668 [89,067, 197,598] | yes |
| fixed_120d | 1,049,766 | 0.04 | 261,292 [227,143, 294,665] | yes |
| fixed_270d | 989,160 | 0.27 | 200,686 [160,092, 241,611] | yes |
| fixed_365d | 1,034,218 | 0.32 | 245,745 [187,140, 303,385] | yes |
| fixed_540d | 1,209,124 | 0.38 | 420,650 [341,479, 499,058] | yes |

Best fixed schedule in hindsight: **fixed_180d** (chosen after seeing the results, which favours the calendar).

"Clear" means the whole 95 % interval of the paired saving is above zero. Edge effects: wells are cut off at the end of the horizon whatever state their pump is in, which affects all policies.
