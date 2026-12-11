# A4: oracle prior (O) vs independent prior (I), synthetic

> Synthetic digital-twin run: invented well, invented pump curve, invented costs. Not a measurement, not calibrated to any real ESP, not for operational decisions.

20 wells per scenario, 365 days, seeds 20000+ (cases) and 21000+ (fleet). Measurement identity across arms: PASS. Intervals: 95 % percentile bootstrap over wells (2000 resamples, seed 20261211), descriptive; no tests.

| scenario | engine | metric | O [95 % CI] | I [95 % CI] | I − O [95 % CI] | note |
|---|---|---|---|---|---|---|
| fleet | phde | M1 wear MAE | 0.192 [0.166, 0.228] | 0.192 [0.166, 0.228] | 0.000 [0.000, 0.000] |  |
| fleet | phde | M2 bearing MAE after onset | 0.007 [0.006, 0.008] | 0.007 [0.006, 0.008] | -0.000 [-0.000, 0.000] |  |
| fleet | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| fleet | phde | M4 RUL 80 % PI coverage | 0.940 [0.910, 0.966] | 0.938 [0.909, 0.965] | -0.002 [-0.012, 0.007] |  |
| fleet | kalman | M1 wear MAE | 0.130 [0.111, 0.150] | 0.142 [0.120, 0.165] | 0.011 [0.005, 0.017] |  |
| fleet | kalman | M2 bearing MAE after onset | 0.008 [0.007, 0.009] | 0.008 [0.007, 0.009] | 0.000 [0.000, 0.000] |  |
| fleet | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| fleet | kalman | M4 RUL 80 % PI coverage | 0.899 [0.844, 0.943] | 0.837 [0.768, 0.899] | -0.062 [-0.089, -0.037] |  |
| healthy | phde | M1 wear MAE | 0.180 [0.168, 0.191] | 0.180 [0.168, 0.191] | 0.000 [0.000, 0.000] |  |
| healthy | phde | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| healthy | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| healthy | phde | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |
| healthy | kalman | M1 wear MAE | 0.142 [0.127, 0.159] | 0.144 [0.131, 0.159] | 0.002 [-0.002, 0.006] |  |
| healthy | kalman | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| healthy | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| healthy | kalman | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |
| wear | phde | M1 wear MAE | 0.181 [0.164, 0.199] | 0.181 [0.164, 0.199] | 0.000 [0.000, 0.000] |  |
| wear | phde | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| wear | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| wear | phde | M4 RUL 80 % PI coverage | 0.984 [0.960, 1.000] | 0.984 [0.960, 1.000] | 0.000 [0.000, 0.000] |  |
| wear | kalman | M1 wear MAE | 0.113 [0.100, 0.127] | 0.120 [0.110, 0.131] | 0.007 [-0.001, 0.015] |  |
| wear | kalman | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| wear | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| wear | kalman | M4 RUL 80 % PI coverage | 0.987 [0.960, 1.000] | 0.992 [0.977, 1.000] | 0.006 [0.000, 0.017] |  |
| bearing | phde | M1 wear MAE | 0.192 [0.169, 0.218] | 0.192 [0.169, 0.218] | 0.000 [0.000, 0.000] |  |
| bearing | phde | M2 bearing MAE after onset | 0.009 [0.008, 0.010] | 0.009 [0.008, 0.010] | -0.000 [-0.000, 0.000] |  |
| bearing | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| bearing | phde | M4 RUL 80 % PI coverage | 0.667 [0.589, 0.740] | 0.667 [0.589, 0.740] | 0.000 [0.000, 0.000] |  |
| bearing | kalman | M1 wear MAE | 0.169 [0.142, 0.199] | 0.180 [0.155, 0.207] | 0.011 [0.006, 0.016] |  |
| bearing | kalman | M2 bearing MAE after onset | 0.009 [0.008, 0.010] | 0.009 [0.008, 0.010] | 0.000 [0.000, 0.000] |  |
| bearing | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| bearing | kalman | M4 RUL 80 % PI coverage | 0.674 [0.609, 0.737] | 0.661 [0.602, 0.718] | -0.014 [-0.033, 0.010] |  |
| drift | phde | M1 wear MAE | 0.197 [0.181, 0.216] | 0.197 [0.181, 0.216] | 0.000 [0.000, 0.000] |  |
| drift | phde | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| drift | phde | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| drift | phde | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |
| drift | kalman | M1 wear MAE | 0.198 [0.180, 0.218] | 0.192 [0.175, 0.210] | -0.006 [-0.010, -0.002] |  |
| drift | kalman | M2 bearing MAE after onset | n/a [n/a, n/a] | n/a [n/a, n/a] | n/a [n/a, n/a] | no eligible day |
| drift | kalman | M3 false wear alerts (wells) | 0 [0, 0] | 0 [0, 0] | 0 [0, 0] |  |
| drift | kalman | M4 RUL 80 % PI coverage | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |  |

M1 in percentage points of head; M2 on the 0-1 severity scale; counts of eligible, available, missing and paired days and of due, scorable and unscorable assessments are in `a4_results.json`.
