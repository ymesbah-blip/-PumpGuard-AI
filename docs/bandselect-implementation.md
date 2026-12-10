# `pumpguard.bandselect`: implementation notes for gate G1

Implements the frozen protocol amendment 2 (v0.5),
[`docs/protocol/amendment-v0.5-demodulation-band-selection.md`](protocol/amendment-v0.5-demodulation-band-selection.md).
The protocol and its config are not changed. Every registered value (bands, δ, folds, seeds,
replicate counts) is read from the config after its SHA-256 has been checked against the freeze
record and `CHANGELOG.md` (`load_frozen_protocol`, check L8).

**Status:** implemented and tested on synthetic data only. No Paderborn file has been read. The
real-data steps (G2, G3, G6) still need the project owner's approval.

## Map from the amendment to the code

| Amendment | Code |
|---|---|
| 8.1 band sets | `candidate_bands()` (no data argument) |
| 6, 7, 9.3 features per band | `segment_band_features`, `band_feature_cube`, `BandCube` |
| 9.2 inner selection, δ rule, tie-break | `select_band_nested`, `apply_delta_rule`, `pick_band` |
| 7 arms V1, C0, R0, V1-45, V2, VG | `run_arm` (`ARMS`) |
| 10.2 S1, S2, S3 | `marginal_interval`, `paired_bootstrap_delta`, `permutation_test`, `clopper_pearson` |
| 10.3 P1, P3, P2, wording, R1 | `decide`, `CONCLUSIONS`, `reproducible_band` |
| 12 outputs | `run_band_selection`, `write_results` |
| 13 G3 | `check_gate_g3`; `run_band_selection(require_g3=True)` stops before any V1 computation |
| 13.1 G4a, G4b, G5 | `synthetic_cube`, `evaluate_g4`, `evaluate_g5` |
| 14 CLI | `pumpguard bandselect FEATURES_DIR --config docs/protocol/amendment-v0.5-config.json --out DIR` |
| 11 L1–L13 | `tests/test_bandselect.py` (test names carry the L number) |

`FEATURES_DIR` holds `cube.npz` (bands × segments arrays of BPFO ratio, BPFI ratio and spectral
kurtosis), `segments.csv` (`sample_id`, `group_id`, `label`, `operating_condition`, ...) and
`cube_sha256.txt`. The D0 values are computed with the same steps as v0.4 and a test checks they
equal `spectral_features` exactly, which G3 needs.

## Choices the amendment does not fix (please review)

These are implementation decisions made for this first version. None changes a registered value,
but each affects the exact numbers, so the owner should accept or change them before G1.

1. **Score ties and the δ rule** use an absolute tolerance of 1e-12. Without it, 0.55 − 0.50
   evaluates below 0.05 in floating point and a band that meets the rule exactly would be refused.
2. **Decision table overlaps (10.3).** Rows are applied in this order: all three hold; P1 and P3;
   ΔBA < 0; P3 only; P1 only; otherwise "no meaningful improvement".
3. **S3 permutation mechanics.** One `default_rng(12345)`; each permutation calls
   `rng.permutation(15)` over the bearings sorted by code and gives bearing *i* the label of
   bearing `order[i]`. Folds are then rebuilt with `stratified_group_kfold(seed=0)`.
4. **S2 draw order.** Per replicate, classes in sorted order (healthy, inner, outer), 5 draws with
   `rng.integers` each, from one `default_rng(0)`.
5. **R1 modal band.** If two bands are selected equally often, the modal band is chosen with the
   selection tie-break (wider, then lower f_lo).
6. **Diagnosis (RQ5).** V1's diagnosis uses each fold's detection-selected band b*, with the v0.4
   3-class `EnvelopeRule` fitted on that fold's training rows.
7. **V1-45** may rank D0 best among its 45 candidates; it then keeps D0 (the δ rule cannot pass).
8. **Non-finite features.** If any band gives a non-finite ratio in a training row, the run stops
   with an error. The amendment does not say how to handle this; v0.4 dropped 0 rows at D0.
9. **Per-condition values for R0 and VG** are point values without intervals, as in v0.4; the
   primary-condition values have S1 intervals.
10. **Synthetic generator.** Per machine: noise, then severity, then per segment a seed and the
    speed drift, all from one `default_rng(2026)` (the order of `make_synthetic_dataset`, without
    its per-machine speed). For G5, the 5/5/5 labels are shuffled to machines with the same
    generator before any signal is drawn. Seeds of the 20 G5 data sets: **2026 + i for data set
    i = 0 … 19 (2026 to 2045)**, approved by the owner on 2026-12-09 and registered as decision
    D-28 before any G5 run.
11. **Permutation count override.** `run_band_selection(permutations=...)` exists for tests and the
    synthetic controls; any override is written into the results as a deviation. The CLI has no
    override and always uses the registered 9 999.
12. **Reruns.** The CLI and `write_results` refuse to overwrite an existing results folder (L10).

## Not in this version

- ~~Building the cube from the Paderborn `.mat` files~~: added for G2/G3 as
  `build_paderborn_cube` and `pumpguard paderborn cube` (see `docs/v05-real-data-prechecks.md`).
  G2 compares the vibration length with each 4 kHz channel (force, torque, speed); the amendment
  says "the 4 kHz channel", so all three are required to agree.
- **The section 9.4 diagnostic** (exploratory, needs the raw 4 s records).
- **Scripted G4a/G4b/G5 runs** and `docs/results/paderborn-real3-v0.5/synthetic/` (week 4).
- Documentation updates listed in section 14 (benchmark-protocol pointer, ROADMAP, dataset card).

## Synthetic dry runs (informational, not the G4 gate decision)

Run once on 2026-12-09 with the registered synthetic set-up (data seed 2026, 5 machines per class,
20 segments per machine) but **200 permutations instead of 9 999** to save time:

| Control | Selected band (5 folds) | BA V1 | BA C0 | ΔBA [S2 95 %] | Frozen criterion |
|---|---|---|---|---|---|
| G4a, 3 kHz resonance | 1–9 kHz in 5 of 5 | 1.000 | 0.523 | 0.478 [0.393, 0.558] | met |
| G4b, 8 kHz resonance | D0 in 5 of 5 | 0.975 | 0.975 | 0.000 [0.000, 0.000] | met |

The formal G4 runs belong to week 4, after G1, and must be repeated from the merged commit.
