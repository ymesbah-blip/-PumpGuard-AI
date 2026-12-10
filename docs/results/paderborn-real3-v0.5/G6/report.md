# v0.5 demodulation band selection: results

Protocol: amendment 2 (frozen), config SHA-256 `1d638e670cac6568a84ee1d41ee240f6d2528d1c0cf8ff78c8bad64cc63ef9fd`, amendment SHA-256 `34fc3dd2522d429c404d7ea5150df18f8631853a0535a646164ebedad1730f0a`.
Code: pumpguard 0.4.0, commit `5fc3f8d910d4614cf7274815ccba82bd1a473778`. Feature cube SHA-256 `e567874200a157fbcb8381584f0cbbd4b5ce718bedf75797544952bc2120324f`.

## Conclusion (section 10.3 wording)

**H1 not supported: no meaningful improvement at the pre-registered criteria.**

| Criterion | Statistic | Holds |
|---|---|---|
| P1 | lower S1 bound of BA(V1) 0.440 > BA(C0) 0.525 | no |
| P3 | S2 lower bound of ΔBA -0.033 > 0 | no |
| P2 | S3 p = 0.2006 ≤ 0.05 (precondition, not evidence of V1 > C0) | no |

ΔBA = BA(V1) − BA(C0) = 0.059, S2 95 % interval [-0.033, 0.173] (10000 replicates, seed 0). S2 holds the fitted bands and thresholds fixed; it does not include selection variability (amendment section 15, limitation 9).

S3: seed 12345, 9999 of 9999 permutations completed, k = 2005, p = 0.2006, Clopper–Pearson 95 % interval for k/N [0.1927, 0.2085].

R1 (reproducible band): 4 of 5 folds overlap the modal band 1-5 kHz by ≥ 50 %: holds.

## Detection at N09_M07_F10 (outer-test bearings, pooled over folds)

| Arm | BA | S1 95 % interval | Selected band per outer fold |
|---|---|---|---|
| V1 | 0.584 | [0.440, 0.722] | 1-5 kHz, 1-3 kHz, 1-5 kHz, 9-11 kHz, 2-4 kHz |
| C0 | 0.525 | [0.444, 0.630] | 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz |
| R0 | 0.469 | [0.398, 0.531] | 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz |
| V1-45 | 0.584 | [0.440, 0.722] | 1-5 kHz, 1-3 kHz, 1-5 kHz, 9-11 kHz, 2-4 kHz |
| V2 | 0.421 | [0.199, 0.581] | 23-27 kHz, 23-27 kHz, 21-25 kHz, 23-27 kHz, 21-25 kHz |
| VG | 0.636 | [0.474, 0.784] | 2-4 kHz, 1-3 kHz, 2-4 kHz, 2-4 kHz, 1-3 kHz |
| V1_delta0 | 0.584 | [0.440, 0.722] | 1-5 kHz, 1-3 kHz, 1-5 kHz, 9-11 kHz, 2-4 kHz |

V1_delta0 is the δ = 0 sensitivity analysis; it cannot change the primary conclusion. All secondary results are descriptive only.

R0 per condition: N09_M07_F10: 0.469, N15_M01_F10: 0.771, N15_M07_F04: 0.762, N15_M07_F10: 0.764; all conditions: 0.691.
VG per condition: N09_M07_F10: 0.636, N15_M01_F10: 0.603, N15_M07_F04: 0.828, N15_M07_F10: 0.620; all conditions: 0.671.

Gate G3: folds match v0.4: True; R0 = 0.4685836297141851 vs expected 0.4685836297141851 (tolerance 1e-09): pass.

## Diagnosis at N09_M07_F10 (descriptive, decision U2)

- V1: BA 0.478 [0.305, 0.664]
- C0: BA 0.384 [0.298, 0.533]

## Other secondary results (descriptive)

- Inner-to-outer optimism of V1 (mean inner S[b*] − outer BA): 0.075
- V1-45 selected a band containing 16 kHz in 0 of 5 folds

## Run log

- 2026-12-10T17:16:45+00:00 run started
- 2026-12-10T17:16:45+00:00 config verified
- 2026-12-10T17:16:45+00:00 outer folds built
- 2026-12-10T17:16:45+00:00 gate G3 checked
- 2026-12-10T17:16:45+00:00 arms started
- 2026-12-10T17:16:47+00:00 arms finished
- 2026-12-10T17:16:47+00:00 statistics started
- 2026-12-10T17:17:05+00:00 permutation test started
- 2026-12-10T18:33:49+00:00 permutation test finished
- 2026-12-10T18:33:49+00:00 statistics finished
- 2026-12-10T18:33:49+00:00 decision applied
- 2026-12-10T18:33:49+00:00 run finished
