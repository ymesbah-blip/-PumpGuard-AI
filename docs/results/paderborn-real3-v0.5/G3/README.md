# v0.5 gate G3: closure record

> **Real data, pre-check only.** G3 builds a feature cube with the v0.4 default band D0 only and
> recomputes the frozen v0.4 reference R0. It computes no selected band and no V1, C0, V1-45, V2
> or VG outcome. It is not evidence about H1, about pumps or about any real pump. Paderborn data
> and these derived files are CC BY-NC 4.0 (see `NOTICE`).

**Verdict: G3 PASS, 2026-12-10. G3 is closed.** With G0–G5 passed, the only remaining gate is
G6, the single confirmatory run, which needs the project owner's separate explicit approval
(decision D-14).

## Run

- Run by the project owner on Windows, Python 3.12, from commit
  `6c8652410423ee0b163996c34065d3d99ab435c6` (PR #25 merge; owner's statement, the reports do not
  record the commit). `pumpguard.bandselect` and `pumpguard.datasets.paderborn` are the same at
  that commit and at the G2 closure merge `486d305` (only documentation changed in between).
- Data folder: the same one used for G2 (closed, see [`../G2/`](../G2/README.md)).
- Commands: `pumpguard paderborn cube DATA --config docs\protocol\amendment-v0.5-config.json
  --bands d0 --out outputs\v05\cube_d0`, then `pumpguard bandselect outputs\v05\cube_d0 --config
  ... --g3-only --out outputs\v05\g3`.

## Checked against the frozen protocol

Every value below was re-read from the two reports and compared with the frozen config
(`gates.G3`, SHA-256 `1d638e67…f9fd`) and the frozen v0.4 provenance
(`docs/results/paderborn-real3/feature_table_provenance.json`, SHA-256 `0bd2d22d…2f20`).

| Requirement | Frozen value | Observed | Verdict |
|---|---|---|---|
| R0, detection BA at `N09_M07_F10`, envelope rule, all four conditions for the threshold (amendment §13, G3) | 0.4685836297141851 ± 1e-9 | 0.4685836297141851 (difference 0.0) | PASS |
| Outer folds equal v0.4 (§13, G3; leakage check L5) | 0 {K003, KA04, KI21}, 1 {K005, KA16, KI14}, 2 {K004, KA22, KI16}, 3 {K001, KA30, KI04}, 4 {K002, KA15, KI18} | identical | PASS |
| Same segmentation as v0.4 (precondition for R0; `cube_report.json`) | 1 200 files selected, 1 196 used, 4 765 segments, 4 conditions | 1 200, 1 196, 4 765, 4 | match |
| Same rejected files as v0.4 | N15_M01_F10_K002_10, N15_M01_F10_KI16_4, N15_M07_F04_KI16_1, N15_M07_F04_KI16_16 (4.49–4.67 s) | identical, same lengths | match |
| Band | D0 = 6 400–25 600 Hz only | [[6400, 25600]] | match |

Bearings: 15 (K001–K005, KA04, KA15, KA16, KA22, KA30, KI04, KI14, KI16, KI18, KI21). None of the
rejected files is at 900 rpm, so the 900 rpm set is the 300 files and 1 196 segments of G2.

Together with G2's provenance report (local inventory equal to the frozen inventory), the exact
reproduction of R0, the folds and the file and segment counts is the empirical link between the
local files and the v0.4 evidence that amendment 2.1 section 4 requires.

## Limits

- The reports do not record the commit or library versions; the commit is the owner's statement.
- The D0 cube itself (`cube_sha256` `a4dc8e9b…d0ee`) stays on the owner's machine. It is derived
  from CC BY-NC 4.0 data and is not committed.
- The reports were written on Windows with CRLF line endings and are stored byte for byte.

## Files

| File | SHA-256 |
|---|---|
| `gate_G3.json` | `e6f047801d1be82b2d4108109e27d08c47373d137063e2fa8a4cc72ad7fbe8e3` |
| `cube_report.json` | `501ec8bbbd449e129aa2c1399b4bfdcc424c6dc6aa8974471672bd4b30a6b10d` |
