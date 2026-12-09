# v0.5 demodulation band selection: results

> **Synthetic data.** These numbers validate the implementation only. They are not evidence about the Paderborn data or any machine.

Protocol: amendment 2 (frozen), config SHA-256 `1d638e670cac6568a84ee1d41ee240f6d2528d1c0cf8ff78c8bad64cc63ef9fd`, amendment SHA-256 `34fc3dd2522d429c404d7ea5150df18f8631853a0535a646164ebedad1730f0a`.
Code: pumpguard 0.4.0, commit `977139c7d80bd4a4729c14ad9635bad1c2c4d126`. Feature cube SHA-256 `3e5306c27f8b8c0dd70fc6e5eb74943d25eea783f5007d494c18d8b7b87b3538`.

## Conclusion (section 10.3 wording)

**H1 not supported: no meaningful improvement at the pre-registered criteria.**

| Criterion | Statistic | Holds |
|---|---|---|
| P1 | lower S1 bound of BA(V1) 0.917 > BA(C0) 0.975 | no |
| P3 | S2 lower bound of ΔBA 0.000 > 0 | no |
| P2 | S3 p = 0.0005 ≤ 0.05 (precondition, not evidence of V1 > C0) | yes |

ΔBA = BA(V1) − BA(C0) = 0.000, S2 95 % interval [0.000, 0.000] (10000 replicates, seed 0). S2 holds the fitted bands and thresholds fixed; it does not include selection variability (amendment section 15, limitation 9).

S3: seed 12345, 9999 of 9999 permutations completed, k = 4, p = 0.0005, Clopper–Pearson 95 % interval for k/N [0.0001, 0.0010].

R1 (reproducible band): 5 of 5 folds overlap the modal band 6.4-25.6 kHz by ≥ 50 %: holds.

## Detection at N09_M07_F10 (outer-test bearings, pooled over folds)

| Arm | BA | S1 95 % interval | Selected band per outer fold |
|---|---|---|---|
| V1 | 0.975 | [0.917, 1.000] | 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz |
| C0 | 0.975 | [0.917, 1.000] | 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz |
| V1-45 | 0.975 | [0.917, 1.000] | 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz, 6.4-25.6 kHz |
| V2 | 1.000 | [1.000, 1.000] | 7-9 kHz, 7-9 kHz, 7-9 kHz, 7-9 kHz, 7-9 kHz |
| V1_delta0 | 0.985 | [0.950, 1.000] | 5-13 kHz, 7-9 kHz, 5-13 kHz, 5-9 kHz, 1-9 kHz |

Not run (cube holds one condition only): R0, VG.

V1_delta0 is the δ = 0 sensitivity analysis; it cannot change the primary conclusion. All secondary results are descriptive only.


## Diagnosis at N09_M07_F10 (descriptive, decision U2)

- V1: BA 0.967 [0.889, 1.000]
- C0: BA 0.967 [0.889, 1.000]

## Other secondary results (descriptive)

- Inner-to-outer optimism of V1 (mean inner S[b*] − outer BA): -0.003
- V1-45 selected a band containing 16 kHz in 5 of 5 folds

## Run log

- 2026-12-09T23:17:30+00:00 run started
- 2026-12-09T23:17:30+00:00 config verified
- 2026-12-09T23:17:30+00:00 outer folds built
- 2026-12-09T23:17:30+00:00 arms started
- 2026-12-09T23:17:31+00:00 arms finished
- 2026-12-09T23:17:31+00:00 statistics started
- 2026-12-09T23:17:32+00:00 permutation test started
- 2026-12-09T23:25:12+00:00 permutation test finished
- 2026-12-09T23:25:12+00:00 statistics finished
- 2026-12-09T23:25:12+00:00 decision applied
- 2026-12-09T23:25:12+00:00 run finished
