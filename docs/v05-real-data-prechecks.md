# v0.5 real-data pre-checks: gates G2 and G3 (runbook)

Authorized by the project owner on 2026-12-10 for G2 and G3 only. **G6 is not part of this
runbook** and needs a separate explicit approval.

> **Status 2026-12-10: G2 PASSED under frozen amendment 2.1** (closure record:
> [`docs/results/paderborn-real3-v0.5/G2/`](results/paderborn-real3-v0.5/G2/README.md)). The first
> run under amendment 2 failed the sample-ratio rule; see
> [amendment 2.1](protocol/amendment-v0.5.1-g2-recording-length.md). **G3 PASSED** on 2026-12-10
> ([`G3/`](results/paderborn-real3-v0.5/G3/README.md)). G6 is not part of this runbook: see
> [`research/g6-readiness.md`](research/g6-readiness.md); it needs the owner's separate approval. The SHA-256 check of `paderborn_verification.json`
> described below is now part of a provenance report that does not affect the verdict.

Neither step computes a V1 outcome or any band other than the v0.4 default D0:

- **G2** (`pumpguard paderborn g2`) reads sample counts of the 900 rpm files only: file count
  (300), 1 s segments (1 196), the vibration ÷ 4 kHz sample ratio (16 ± 0.1 % for force, torque
  and speed), vibration length (4 s ± 10 %), the four registered short files, and the SHA-256 of
  `paderborn_verification.json` in the data folder against the frozen evidence hash.
- **G3** builds a **D0-only** feature cube of all four conditions exactly as v0.4 segmented them
  (`pumpguard paderborn cube --bands d0`), compares file, segment and rejected-file counts with the
  stored v0.4 provenance (1 196 files, 4 765 segments, the same 4 rejected files), then
  (`pumpguard bandselect --g3-only`) checks the five outer folds against v0.4 and that R0
  reproduces 0.4685836297141851 within 1e-9.

## Commands (Windows PowerShell)

Run from the repository folder, with the extracted `real3` `.mat` files in `$DATA` (the folder
used for the v0.4 run, which also holds `paderborn_verification.json`).

```powershell
cd C:\path\to\-PumpGuard-AI
git fetch origin
git checkout main              # after the G2/G3 tooling PR is merged
git pull
py -m pip install -e ".[dev]"

$DATA = "D:\path\to\paderborn\real3"     # folder with the extracted .mat files
$CFG  = "docs\protocol\amendment-v0.5-config.json"

# G2 under amendment 2.1 (exit code 0 = PASS, 1 = FAIL); the output file is never overwritten
pumpguard paderborn g2 $DATA --config $CFG --amendment docs\protocol\amendment-v0.5.1-config.json --out outputs\v05\gate_G2_v051.json

# G3, only if G2 passed
pumpguard paderborn cube $DATA --config $CFG --bands d0 --out outputs\v05\cube_d0
pumpguard bandselect outputs\v05\cube_d0 --config $CFG --g3-only --out outputs\v05
```

Do **not** run `pumpguard paderborn verify` on `$DATA` before G2: it rewrites
`paderborn_verification.json`, whose hash G2 compares with the frozen evidence.

## What to send back

`outputs\v05\gate_G2_v051.json`, `outputs\v05\cube_d0\cube_report.json` and `outputs\v05\gate_G3.json`.
They hold counts, file names, the R0 value and the folds; no signals. Do not commit the cube
(`outputs/` is ignored by Git); it is derived from CC BY-NC 4.0 data.

Any FAIL stops the plan (amendment section 13) and is reported as it is; the frozen protocol is
not changed to make a gate pass.
