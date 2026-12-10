# Outputs produced after G6 (descriptive only)

> **Bearing test rig, not a pump.** Derived from the Paderborn KAt-DataCenter recordings
> (Lessmeier et al. 2016), CC BY-NC 4.0; see `NOTICE`.

Two read-only scripts, run once by the owner on the machine that holds the data. Neither refits
a threshold, reselects a band or changes a G6 number. **No decision depends on either output.**
They do not change the registered conclusion, "H1 not supported". Results and how to read them:
[results page, section 8.7](../README.md#87-outputs-produced-after-g6).

| Output | Status | Script |
|---|---|---|
| `diagnostic_94/` | **Registered exploratory output (amendment 2 §9.4), produced after G6** (deviation D-32) | `scripts/protocol/diagnostic_94.py` |
| `c0_check/` | **Post hoc** (independent review finding M2) | `scripts/protocol/c0_threshold_check.py` |
| `report/` | Tables built from the two outputs | `scripts/protocol/post_g6_report.py` |

## Provenance

| Item | Value |
|---|---|
| Archive received from the owner | `post_g6_outputs.zip`, SHA-256 `a8437fa7ef1609b9b1d507664740460692a370ceedf56ff44298c0738a166a95`, 9 files |
| Code commit | `29673c501b6431d1704682cae846576bdb04cff6`, clean working tree (`git_dirty: false`) |
| Run time | 2026-12-10, `diagnostic_94.json` created 21:54:44 UTC |
| Script hashes as recorded | `diagnostic_94.py` `c1f4a895…`, `c0_threshold_check.py` `fa84cebf…`. Both equal the files at `29673c5` with Windows (CRLF) line endings, as Git checks them out on Windows; with LF endings they hash to `1e63b9e8…` and `4b0879c9…` |
| Frozen config hash | `1d638e67…` (amendment 2), as frozen |
| Feature cube | SHA-256 `e5678742…`, equal to the G6 cube (`cube_matches_g6: true`) |
| Recordings | 300 of 300 selected files used, 0 rejected, 15 bearings, condition `N09_M07_F10` |
| Bands | D0 6.4–25.6 kHz and the six bands selected in G6 (1–3, 1–5, 2–4, 9–11, 21–25, 23–27 kHz) |

## Checks made on receipt

| Check | Result |
|---|---|
| §9.4 1 s peak values against the G6 cube (`--cube`) | **PASS**: 16 744 values over 8 372 segment rows, maximum relative difference 0.0 (rtol 1e-9) |
| C0 self-consistency: each bearing's share above its own fold's threshold equals C0's G6 outcome in `G6/outer_predictions.csv` | **PASS**, 15 of 15 bearings |
| C0 thresholds in the output equal `G6/selected_bands.csv` | **PASS**, all 5 folds to full precision |
| `diagnostic_94_summary.csv` recomputed from the 10 472 rows of `diagnostic_94_records.csv` with separate code (counts, medians, shares) | **PASS**, largest difference 9e-16 |
| `report/*.md` regenerated here from the two outputs | **PASS**, identical apart from line endings |

## Files

Stored byte for byte as received, except as noted.

| File | SHA-256 |
|---|---|
| `diagnostic_94/diagnostic_94.json` | `7a536ae700bbdf2bebf224246e000df8edccc7d326e50e766ac49bff856da12b` |
| `diagnostic_94/diagnostic_94_summary.csv` | `ba71cf856bf04aa02b8e566ac7fcc264db92ad3c164587042726287673b74fde` |
| `diagnostic_94/diagnostic_94_per_bearing.csv` | `f5d074eed2e8908aae82edbb3eea2bbb4044377316f9568be9dfa1ce9e16e8dc` |
| `c0_check/c0_threshold_check.json` | `2f4fe49957845a8b17841a70e5a52421d40d8187408cebac6ab7eb7826b6d8ba` |
| `c0_check/c0_threshold_check.csv` | `03b84ac10af4239e9f6a2e5f2d53ba67deaeecaf20f1b5edbdd84953968752eb` |
| `report/diagnostic_94.md` | `554a8c3d10e589b24634e30a0c77b1243c884e7562e9a88b2198a94f923f11bb` |
| `report/c0_threshold_check.md` | `e2ce856e8c5d4818227126fb3be9b2c9d7628a0ffd4f72a415c1963676ba4031` |

Not committed: `diagnostic_94/diagnostic_94_records.csv` (one row per record or segment and
band, 3.3 MB), SHA-256 `7fc5bf8789ad610ce993df764545520fdaadbece6e2d132f21fde755495cefd7`. It is
kept in the archive and can be regenerated from the recordings.

`../figures/fig9_diagnostic_94.png` is not the archive's copy. It was regenerated from these
files by `post_g6_report.py` after a layout fix (the legend was cut off and the title said "4 s"
for records that include four 3 s records). The plotted values are unchanged. The archive's copy
has SHA-256 `6dc9d46acba1a9a09e877ccd24d000dbfdcfa3f139efbf87b9a3c06acf89732c`.

## Column names

`resolution = record_4s` means the full record: every whole 1 s segment of the recording joined
together. That is 4 s (0.25 Hz bins) for 296 records and 3 s (0.333 Hz bins) for 4 records that
are shorter than 4 s (K002 no. 6, KA15 no. 8, KA22 no. 10, KI21 no. 2). These are the same
records that give those four bearings 79 rather than 80 segments in G6. `segment_1s` rows use
1 Hz bins.
