# v0.5 gate G2: closure record

> **Real data, pre-check only.** G2 counts files, samples and segments of the Paderborn KAt
> `real3` recordings at `N09_M07_F10` (900 rpm). It computes no features, no labels beyond the
> bearing code in the file name, and no V1 outcome. It is not evidence about H1, about pumps or
> about any real pump. Paderborn data and these derived files are CC BY-NC 4.0 (see `NOTICE`).

**Verdict: G2 PASS under amendment 2.1 (v0.5.1), 2026-12-10. G2 is closed.** G3 may now run, as
authorized by the project owner on 2026-12-10. G6 still requires the owner's separate approval.

## History

| Date (2026-12-10) | Run | Criteria | Verdict | Record |
|---|---|---|---|---|
| 1st run | `pumpguard paderborn g2` (amendment 2 criteria) | amendment 2, section 13 | **FAIL**: sample ratio outside 16 ± 0.1 % in 33 of 300 files (16.016–17.324); every other amendment 2 criterion passed. A data-folder copy of `paderborn_verification.json` was also absent; that check was an implementation addition, not a frozen criterion | [`gate_G2.json`](gate_G2.json) (see "First run, archived" below); numbers also in amendment 2.1, section 1 |
| Diagnosis | `scripts/protocol/diagnose_g2.py` (read-only) | none (diagnosis) | The 33 files have 64 kHz recordings of 4.004–4.331 s and 4 kHz channels of 4.000–4.002 s; implied 64 kHz rate from the motor current 63 969–64 026 Hz. The ratio rule's equal-length premise is false; the data and code are not at fault | [`diagnose_g2_summary.json`](diagnose_g2_summary.json) |
| Amendment | [amendment 2.1](../../../protocol/amendment-v0.5.1-g2-recording-length.md), decision D-29 | replaces the ratio rule with G2.3 and G2.4 | Signed off and frozen by the owner; merged as PR #25 (`6c86524`) | `amendment-v0.5.1-freeze-record.json` |
| 2nd run | `pumpguard paderborn g2 ... --amendment docs\protocol\amendment-v0.5.1-config.json` | amendment 2.1, G2.1–G2.6 | **PASS** | [`gate_G2_v051.json`](gate_G2_v051.json) |

The amendment authors saw the first run's output and the diagnosis before drafting (amendment 2.1,
section 2). Neither run computed any V1 outcome, and no file was excluded, relabelled or
regenerated between them.

## Second run, checked against the report

Run by the owner on Windows, Python 3.12, data folder unchanged from the first run. Every value
below was re-read from `gate_G2_v051.json` and recomputed from its `per_file` rows.

| Criterion | Requirement | Observed | Verdict |
|---|---|---|---|
| G2.1 | 300 files | 300 files, 15 bearings × 20 | PASS |
| G2.2 | 1 196 segments of 1 s | 1 196 | PASS |
| G2.3 | force, torque, speed equally long, 16 000 ± 0.1 % (15 984–16 016) | equal in all 300 files; 16 000–16 008 | PASS |
| G2.4 | phase currents as long as `vibration_1` | equal in all 300 files | PASS |
| G2.5 | vibration 4 s ± 10 % | 255 997–277 202 samples (3.9999–4.331 s) | PASS |
| G2.6 | the four registered short files are the only ones below 256 000 | K002_6, KA15_8, KA22_10, KI21_2 | PASS |

Config hashes recorded in the report, both equal to the frozen values:

- amendment 2 config `1d638e670cac6568a84ee1d41ee240f6d2528d1c0cf8ff78c8bad64cc63ef9fd`
- amendment 2.1 config `301c3bc522da291b34a2dc8b1411f9cd730eada067e8b48ce1fd294cb79ff5ac`
- amendment 2.1 text `59b99a54795aa40ac417da9aad94abfc053be799a03a82879890ae23da2a43d1`

Evidence, not criteria:

- Implied 64 kHz sampling rate from the motor-current fundamental: median 64 001.05 Hz, range
  63 949.5–64 093.5 Hz over 300 files. The 33 files the ratio rule flagged are in this range.
- Provenance (not a gate): local inventory complete and equal to the frozen inventory; the frozen
  `paderborn_verification.json` in the repository has the evidence hash `77ad5819…97aa`; no copy in
  the data folder. Inventory equality is not byte identity: the empirical link to the v0.4
  evidence is G3.

## Limits

- The report does not record the Git commit or library versions of the run. The amendment hashes
  in it show that the frozen amendment 2.1 config was used; the code version is NOT VERIFIED beyond
  the owner's statement that `main` was pulled after PR #25.
- The report was written on Windows with CRLF line endings and is stored byte for byte as received.

## First run, archived

The first run's `gate_G2.json` (amendment 2 criteria, FAIL) was recovered by the owner and
received on 2026-12-10, after G6. It is stored byte for byte as received: 82 210 bytes, SHA-256
`56b9a9a6a185ac0480ef94ab3830f8d66de323d22b5b3c3d15a74b892463aec0`, equal to the hash the owner
stated. It was not regenerated or edited. Checked against its own `per_file` rows and the other
G2 records:

| Item in the report | Value | Agrees with |
|---|---|---|
| `passed` | **false** | the FAIL recorded above and in amendment 2.1, section 1 |
| files | 300 (15 bearings × 20); passed | second run |
| segments | 1 196; passed | second run |
| sample ratio 16 ± 0.1 % | **failed**: 33 files outside, the same 33 found when recomputed from `per_file`; ratio 15.998–17.324 overall, 16.016–17.324 in the 33 | `diagnose_g2_summary.json`; amendment 2.1, section 1 |
| vibration length | 255 997–277 202 samples; passed | second run (per-file vibration sample counts identical in all 300 files) |
| short files | K002_6, KA15_8, KA22_10, KI21_2; passed | second run |
| `archive_verification_file` | **failed**: `paderborn_verification.json` not found in the data folder | the note in the history table: an implementation addition, not a frozen criterion |

Like the second run's report, it records no Git commit or library versions. It contains no
feature, label beyond the bearing code, or V1 outcome.

## Files

| File | SHA-256 |
|---|---|
| `gate_G2.json` (first run, amendment 2 criteria, FAIL) | `56b9a9a6a185ac0480ef94ab3830f8d66de323d22b5b3c3d15a74b892463aec0` |
| `gate_G2_v051.json` (second run, amendment 2.1, PASS) | `7450bc2e5d6db00f1e530f8bb55c777bf5c8b11f88064961d8a6643851f206a8` |
| `diagnose_g2_summary.json` | `70032e0b3ed90ee905e8c8104ae674c6cd0a1060fa35b1fcb86fa85288bd72f9` |
