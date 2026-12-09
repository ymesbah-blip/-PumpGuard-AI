# v0.5 synthetic controls: gates G4a, G4b, G5

> **Synthetic data.** These runs check that `pumpguard.bandselect` behaves as the frozen
> protocol (amendment 2, section 13.1) requires. They are not evidence about the Paderborn data,
> about pumps or about any real machine. The v0.5 hypothesis H1 is tested only by the single
> real-data run G6.

Run on 2026-12-09 (UTC) from commit `977139c`, with `src/pumpguard/bandselect` unchanged since
the G1 merge `54226a8`. Runner: `scripts/protocol/run_synthetic_controls.py`. Every gate was run
once; nothing was rerun or tuned. Each folder has `gate.json` with the criterion, the verdict,
timestamps, commit and library versions.

| Gate | Set-up | Result | Frozen criterion | Verdict |
|---|---|---|---|---|
| **G4a** | 3 kHz resonance (outside D0), data seed 2026, 9 999 permutations | V1 selected 1–9 kHz in 5 of 5 folds; BA V1 1.000, C0 0.523; ΔBA 0.478, S2 95 % [0.393, 0.558] | ≥ 4 folds non-D0 band containing 3 kHz; ΔBA ≥ 0.20; S2 lower bound > 0 | **PASS** |
| **G4b** | 8 kHz resonance (inside D0), data seed 2026, 9 999 permutations | V1 kept D0 in 5 of 5 folds; BA V1 = C0 = 0.975; ΔBA 0.000 [0.000, 0.000] | ≥ 4 folds D0 or a band containing 8 kHz; ΔBA ≥ −0.05 | **PASS** |
| **G5** | 20 data sets of healthy signals, labels shuffled 5/5/5, data seeds 2026–2045 (decision D-28), 200 permutations each | 0 of 20 reached p ≤ 0.05 (smallest p 0.065; V1 BA 0.430–0.565) | at most 3 of 20 with p ≤ 0.05 | **PASS** |

## How to read these results

- **G4a** shows the selection can find a resonance that the default band misses, on unseen
  machines, with the nested procedure. The synthetic faults are strong (severity 0.5–1.5), so the
  size of ΔBA says nothing about the size of any effect on real bearings.
- **G4b** shows that, when the default band already works, the δ rule keeps it and selection does
  no harm.
- **G5 is a smoke test, not a calibration proof** (amendment section 13.1). A calibrated test
  expects about 1 significant data set in 20; 0 is within what chance gives (probability about
  0.36 for a calibrated test). It may also hint that S3 is somewhat conservative on this design;
  20 data sets cannot tell these apart. It does rule out gross false-positive inflation.
- The synthetic generator uses one impact resonance, white noise and no electrical interference.
  Real vibration has several resonances, sensor and mounting effects and the 16 kHz inverter
  content, so passing these gates does not predict the G6 outcome.
