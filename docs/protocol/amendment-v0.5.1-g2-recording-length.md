# Protocol amendment 2.1 (v0.5.1): gate G2 recording-length criterion

| | |
|---|---|
| Amends | Gate G2 of amendment 2, [`amendment-v0.5-demodulation-band-selection.md`](amendment-v0.5-demodulation-band-selection.md), section 13 (and the G2 statement in section 6) |
| Draft dates | Draft 1: 2026-12-10 |
| Frozen on | 2026-12-10, after owner sign-off (decision card) |
| Status | **FROZEN** on 2026-12-10. SHA-256 of this file and of its config are recorded in `CHANGELOG.md` and `amendment-v0.5.1-freeze-record.json` |
| Machine-readable configuration | [`amendment-v0.5.1-config.json`](amendment-v0.5.1-config.json) |
| Numbering | Named 2.1, not 3, because decision D-12 reserves "amendment 3" for the harmonic-proximity question (U7) |

**What this amendment does not change.** The two frozen amendment 2 files stay byte-identical,
and their hashes in `CHANGELOG.md` and `amendment-v0.5-freeze-record.json` stay valid.
Hypotheses, arms, band sets, δ, folds, seeds, replicate and permutation counts, statistics,
decision rules and gates G0, G1 and G3 to G6 are unchanged. No file is excluded, and no label
or segment is changed.

---

## 1. Why: gate G2 failed on a false premise

Amendment 2 requires, under G2: "Every used file has a vibration ÷ 4 kHz-channel sample ratio of
16 (± 0.1 %)". Section 6 justified this from typical files (256 004 / 16 001 = 15.999) and
generalised it to "every used file". The premise behind it is that the 64 kHz channels and the
4 kHz channels are recorded for the same length of time.

**G2 run, 2026-12-10, on the owner's computer** (`pumpguard paderborn g2`, the 300 files at
`N09_M07_F10`):

| G2 check (amendment 2) | Result |
|---|---|
| 300 files | PASS |
| 1 196 one-second segments | PASS |
| Sample ratio 16 ± 0.1 % in every file | **FAIL**: 33 of 300 files outside; ratio 15.998–17.324 |
| Vibration length 4 s ± 10 % | PASS |
| Only the 4 registered files below 256 000 samples | PASS |

The G2 implementation also failed an "archive verification file" check. That check is **not** a
G2 criterion of amendment 2; it was added by the implementation, and section 4 below moves it out
of the pass/fail list.

**Read-only diagnosis, 2026-12-10** (`scripts/protocol/diagnose_g2.py`, same 300 files). Sample
counts alone allow two explanations: (a) the 64 kHz recording ran longer than the 4 kHz
recording, at the documented rate; (b) the 64 kHz channels were sampled faster than documented.
The motor-current fundamental, f_el = p · f_r with p = 4 and f_r from the measured speed channel,
distinguishes them, because (b) shifts every frequency read at 64 kHz by the factor ratio / 16.

| | 33 files outside the ratio tolerance | 267 files within it |
|---|---|---|
| Sample ratio | 16.016–17.324 | 15.998–16.011 |
| 64 kHz recording length (vibration = both phase currents, equal sample counts) | 4.004–4.331 s | 4.000–4.004 s |
| 4 kHz recording length (force = torque = speed, equal sample counts) | 4.000–4.002 s | 4.000–4.002 s |
| Sampling rate implied by the current line, read at 64 kHz | 63 969–64 026 Hz (median 64 003) | 63 950–64 094 Hz (median 64 001) |
| Rate that explanation (b) would require | 64 066–69 296 Hz | — |

Explanation (b) is rejected: for the largest ratio it predicts 69 296 Hz, while the current line
gives at most 64 026 Hz. The two acquisition systems (64 kHz "HostService" and 4 kHz "Mech_4kHz")
simply stopped at different times in some recordings. The data are consistent with the documented
rates, and the v0.5 analysis is unaffected: it uses the first whole 1 s segments of vibration_1
(still 4 per file, 1 196 in total) and only the median of the speed channel.

The scatter of the implied rate (about ± 0.15 % in both groups) reflects the line estimate and the
speed-channel median, not a rate error; it moves BPFO at 900 rpm by less than 0.07 Hz.

## 2. Disclosure

The authors of this draft have seen the G2 output and the diagnosis above: sample counts, channel
lengths, Raster strings, the measured speed and the current-line frequency of the 300 files at
900 rpm. No envelope feature, no band other than none at all, no label-dependent quantity and no
outcome of any arm has been computed on real data. G2 contains no outcome data, so changing its
criterion cannot bias H1. The new criterion is chosen after seeing these numbers; it is stated
here so that the reader can judge that.

## 3. New G2 criteria (replace the G2 row of amendment 2, section 13)

Measured on the files at `N09_M07_F10`, not assumed. All must hold:

| # | Criterion | Status vs amendment 2 |
|---|---|---|
| G2.1 | 300 files | unchanged |
| G2.2 | 1 196 non-overlapping 1 s segments of `vibration_1` | unchanged |
| G2.3 | In every file, force, torque and speed have the same number of samples, and that number is 16 000 within ± 0.1 % (4 s at 4 kHz; 15 984–16 016 samples) | **replaces** the vibration ÷ 4 kHz ratio rule; same tolerance, applied to the recording it describes |
| G2.4 | In every file, `phase_current_1` and `phase_current_2` have exactly as many samples as `vibration_1` | **new**: the 64 kHz channels form one recording |
| G2.5 | Vibration length within ± 10 % of 4 s | unchanged |
| G2.6 | The four registered short files (255 997–255 999 samples) are the only ones below 256 000 | unchanged |

Why this is not a relaxation:

- The ratio rule tested two things at once: that the documented sampling rates hold, and that both
  systems record equally long. The second is false in the data and irrelevant to the analysis.
  The first is what matters, and section 1 answered it directly and more sharply than a sample
  ratio can.
- G2.3 keeps the registered ± 0.1 % and applies it to the 4 kHz recording, which is the one whose
  length the ratio assumed. G2.5 keeps bounding the vibration length. G2.4 adds a check.
- The implied-rate measurement of section 1 is recorded as evidence in the G2 output; it is not
  made a pass/fail criterion, because any tolerance on it would be chosen after seeing it.

Any deviation from G2.1–G2.6 still stops the run and requires a further amendment.

## 4. Provenance report (separate from G2, not a gate)

The G2 implementation compared the SHA-256 of a `paderborn_verification.json` in the data folder
with the frozen evidence hash. That is not an amendment 2 criterion, and the data folder no longer
holds that file (the frozen copy is in `docs/results/paderborn-real3/`, hash confirmed).

Copying the frozen file into the data folder is **not** a valid repair: it would state that a
verification was done on that folder. Instead the G2 output carries a provenance report, computed
read-only:

- the extracted-file inventory of the data folder, compared with the inventory in the frozen
  verification file (on 2026-12-10: identical, 15 bearings × 4 conditions × 20 files);
- if the original `.rar` archives are available, their MD5s compared with the frozen values;
- whether a verification file exists in the data folder, and its hash if so.

Inventory equality is not byte identity. The empirical link between the local files and the v0.4
evidence remains gate G3: exact reproduction of the v0.4 file and segment counts, the rejected
files and R0 = 0.4685836297141851 within 1e-9.

## 5. Implementation

`pumpguard.bandselect.check_gate_g2` evaluates either the amendment 2 criteria (kept, so that the
failed run stays reproducible) or, given this amendment's config, G2.1–G2.6. The provenance report
is produced in both cases and never affects the verdict. The config is refused unless its
`protocol_status` is `FROZEN` and its SHA-256 matches its freeze record, except with an explicit
draft flag that marks the output "DRAFT, not a gate result".

## 6. Registered parameters

See [`amendment-v0.5.1-config.json`](amendment-v0.5.1-config.json): `files_N09` 300,
`segments_N09` 1 196, `four_khz_channels` [force, torque, speed], `four_khz_expected_samples`
16 000, `four_khz_tolerance` 0.001, `vibration_length_tolerance` 0.1, `nominal_seconds` 4.0,
`short_file_threshold_samples` 256 000 and the four short files (all as in amendment 2 except
the three `four_khz_*` values and `same_length_channels`).

## 7. Next steps after sign-off

1. Owner sign-off in section 8; status to FROZEN in this file and the config; SHA-256 of both
   recorded in `CHANGELOG.md` and `amendment-v0.5.1-freeze-record.json`.
2. G2 rerun once under this amendment on the owner's computer; output committed.
3. Only if G2 passes: G3, as already authorized. G6 still needs its own approval.

## 8. Sign-off

| Role | Name | Decision | Date |
|---|---|---|---|
| Project owner | ymesbah-blip | Drafting approved (decision card); text signed off, freeze authorized (decision card, "Sign off, freeze it") | 2026-12-10 |

---

**PROTOCOL STATUS: FROZEN (2026-12-10).**
