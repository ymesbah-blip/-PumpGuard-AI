# PB-G1 supplementary B3 verification: results

**Outcome: PASS.** Both sides passed every check on all 201 curves (200 C1 + C0), with 0 failures.

| Side | Script | Checks | Failed | Exit code |
|---|---|---:|---:|---:|
| Package (imports `pumpguard`) | `scripts/phaseb/b3_supplementary_package.py` | 15,477,000 | 0 | 0 |
| Independent (no `pumpguard` import) | `scripts/phaseb/b3_supplementary_verify.py` | 17,488,609 | 0 | 0 |

This is a supplementary engineering verification of the corrected code merged in PR #46
(`4a527f3`). The owner authorised it on 2026-12-12 at 14:26Z. It is **not** a rerun or a
replacement of the registered PB-G1 execution (`b712355`, [`../g1/`](../g1/README.md)), which is
unchanged. It ran once. No code or tolerance was changed after it.

The plan, tolerances and outcome rule were committed before execution in [`PLAN.md`](PLAN.md).

## 1. Execution metadata

| Item | Value |
|---|---|
| Execution commit | `e54bb3c8fb2cac312eba70e5398935bca28ec8b8` (parent `4a527f3`; `src/` identical to `4a527f3`) |
| Checkout | fresh clone at that commit, `pip install -e .` into a new virtual environment |
| pumpguard | 0.5.0 (from the clone) |
| Python / NumPy | 3.13.18 / 2.5.5 |
| Platform | Linux x86_64 |
| Clean environment | `scripts/phaseb/run_clean.sh`; log `clean-env: /mnt/attach/project-files entries=0 at 2026-12-12T14:30:10Z` |
| Output folder | empty before the run |
| Seed / curves | C1 `generate_c1(200, 20261213)`, unchanged and not regenerated with other parameters; C0 `illustrative_esp_with_power()` |
| Grid | full 1,000-point reference grid per curve |
| Speeds and bases | 40, 50, 60, 70 Hz × `frequency_ratio` and `rpm_ratio` |

The independent side redrew the 200 C1 curves from the seed and found them equal to the registered
`../g1/c1_parameters.csv` (`registered_parameters_preserved`: PASS, largest difference 0.0).

## 2. Package side (tolerance rtol 1e-12, atol 1e-12 · S_q)

Denominators per property:
- Affinity, density and stage properties: 201 curves × 4 speeds × 2 bases × 1,000 points = 1,608,000.
- Unit properties: 201 curves × 1,000 reference-grid points = 201,000.

| Property | Checked | Failed | Largest normalised error | Status |
|---|---:|---:|---:|---|
| `units_flow_bpd_round_trip` | 201,000 | 0 | 2.28e-16 | PASS |
| `units_head_ft_round_trip` | 201,000 | 0 | 1.82e-16 | PASS |
| `units_pressure_bar_round_trip` | 201,000 | 0 | 1.46e-16 | PASS |
| `units_pressure_psi_round_trip` | 201,000 | 0 | 1.32e-16 | PASS |
| `units_head_pressure_consistency` | 201,000 | 0 | 9.33e-17 | PASS |
| `affinity_head` | 1,608,000 | 0 | 1.42e-15 | PASS |
| `affinity_power` | 1,608,000 | 0 | 5.43e-16 | PASS |
| `affinity_torque` | 1,608,000 | 0 | 6.56e-16 | PASS |
| `affinity_efficiency` | 1,608,000 | 0 | 8.60e-16 | PASS |
| `density_power` | 1,608,000 | 0 | 2.61e-16 | PASS |
| `density_pressure` | 1,608,000 | 0 | 2.61e-16 | PASS |
| `stages_head` | 1,608,000 | 0 | 0.00e+00 | PASS |
| `stages_power` | 1,608,000 | 0 | 0.00e+00 | PASS |
| `stages_efficiency` | 1,608,000 | 0 | 0.00e+00 | PASS |

## 3. Independent side

Tolerances:
- Recomputed values against package values: fitted-value class, rtol 1e-9, atol 1e-9 · S_q.
- Unit conversions against its own exact constants: rtol 1e-12, atol 1e-12 · S_q.

Denominators:
- Speed: 201 curves × 4 speeds × 2 bases = 1,608.
- Parameter-preservation check: 1.

| Property | Checked | Failed | Largest absolute difference | Status |
|---|---:|---:|---:|---|
| `registered_parameters_preserved` | 1 | 0 | 0.00e+00 | PASS |
| `ref_head` | 201,000 | 0 | 1.78e-14 | PASS |
| `ref_power` | 201,000 | 0 | 5.68e-13 | PASS |
| `units_bpd` | 201,000 | 0 | 0.00e+00 | PASS |
| `units_ft` | 201,000 | 0 | 0.00e+00 | PASS |
| `units_bar` | 201,000 | 0 | 0.00e+00 | PASS |
| `units_psi` | 201,000 | 0 | 0.00e+00 | PASS |
| `units_bpd_round_trip_own` | 201,000 | 0 | 4.34e-19 | PASS |
| `speed` | 1,608 | 0 | 0.00e+00 | PASS |
| `head` | 1,608,000 | 0 | 3.55e-14 | PASS |
| `power` | 1,608,000 | 0 | 1.59e-12 | PASS |
| `torque` | 1,608,000 | 0 | 4.00e-15 | PASS |
| `efficiency` | 1,608,000 | 0 | 2.25e-15 | PASS |
| `power_rho850` | 1,608,000 | 0 | 1.36e-12 | PASS |
| `pressure` | 1,608,000 | 0 | 3.49e-10 | PASS |
| `pressure_rho850` | 1,608,000 | 0 | 2.91e-10 | PASS |
| `head_250_stages` | 1,608,000 | 0 | 9.09e-12 | PASS |
| `power_250_stages` | 1,608,000 | 0 | 4.07e-10 | PASS |
| `efficiency_250_stages` | 1,608,000 | 0 | 2.25e-15 | PASS |

The largest absolute differences are in SI units (m, W, N·m, Pa); 250-stage values are 250
times larger. Every difference is within its tolerance (0 failures).

## 4. Failures

None. Both summaries list every property with an empty `failures` list. Each summary would have
recorded up to 50 failures per property.

## 5. Files and hashes (SHA-256)

| File | SHA-256 |
|---|---|
| `PLAN.md` (committed before execution) | `78bd696ba1a6f87a6eb3300bf528d2ad149412e7fc6796d4fc71cc6a354ad636` |
| `package_summary.json` | `f51aa4b784fa847e769886406bfa2bb98bb618e37b265148c8175f3100ab3428` |
| `verifier_summary.json` | `001ce28f5f89fb9c4409b00a6fbe31787ddeef607cf77e8a95bb90f43ede38e0` |
| `run_log.txt` | `d2e373d4a4a311d17c63eb93103d1da0f93311e1fa9a9240cfdcf62d2f113196` |
| `arrays_manifest.sha256` | `ff9d09c117ce7aa99e596d4227a51dc1b389d21885a0e8b7010504888c766fc7` |

**Raw arrays.** The value arrays (201 `.npz` files, 133 MB) are kept outside the repository, in
project storage, as the plan says. `arrays_manifest.sha256` lists the SHA-256 of each one. The
stored copies were checked against the manifest after copying.

## 6. What this does not cover

- No real or manufacturer data. PB-G0b and all manufacturer-dependent work remain BLOCKED.
- The registered PB-G1 run at `b712355`, its 2,400 exploratory operating-point results and its
  archived files are unchanged.
