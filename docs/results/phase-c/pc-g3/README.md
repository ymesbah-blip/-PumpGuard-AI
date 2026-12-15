# PC-G3 evaluation results (registered run, executed once)

**Synthetic evidence only (classes E1/E2). These are not field ESP results and not real-pump validation.**

## Run record

| Item | Value |
|---|---|
| Approval | D-48, owner decision card 2026-12-15 17:47:37Z (separate from D-46 readiness) |
| Outcome | D-49 Decided 2026-12-15 21:23Z: PC-G3 closed; owner verified the private archive (24 files OK, 0 mismatches). Never rerun |
| Frozen code commit | `289182fe4ce3eac14449aa67a220e4bc6c39c3ab` |
| Execution checkout | `cb0e8b3` = `289182f` + **two** approval-only commits, `3bf37af` (approval) and `cb0e8b3` (ledger path correction), each changing only the approval record, register and readiness record |
| Command | `python scripts/phasec/pc_g3_run.py --registered --approval D-48 --out /home/user/pcg3-run/out --ledger /mnt/attach/project-files/v06-phase-c/pc-g3-ledger --workers 4` |
| Started / ended | ledger 2026-12-15 18:01:24Z / run status `complete` 18:21Z, exit 0 (total 1,209 s: generation 73 s, engines 999 s, analysis 136 s) |
| Environment | Linux x86_64, Python 3.13.18, numpy 2.5.5, scipy 1.18.1, mpmath 1.4.1, package path `/home/user/pcg3-exec/src/pumpguard/__init__.py` (`environment.json`) |
| Key | KEY-G3 SHA-256 matched the registration (`f4e78c6d…445f`); runner check PASS; the key copy and the upload were deleted after the run |
| Wells | 1,300 registered evaluation wells in 17 cells; 0 generation failures, 0 numerical failures, all valid (`analysis_summary.json` → `status`) |
| F3 | 0 provisional F3 events in 1,300 wells, so the verifier received no wells (`f3_verification.json`) |
| Independent recompute | `scripts/phasec/pc_g3_recompute.py` (no `pumpguard` import): **PASS, 772 checks, 0 failures** (`recompute.json`) |
| CI | Linux and Windows on `289182f` (run 49366049455) and on `main` `17c75a6` (run 49602303282), 1,092 tests each; macOS **NOT VERIFIED** (D-47) |

## Primary hypotheses (registration, confirmatory table)

| Hypothesis | Cells, arm | Result | Decision |
|---|---|---|---|
| H1.1-PHDE: wear-estimate bias vs d_tot, days ≥ 120 | P2, A-def | mean −0.006 pp; 99 % interval [−0.025, +0.014] pp, inside ±0.5 pp (58 eligible of 100 valid wells; 42 ineligible by the d_tot ≥ 0.005 rule, counted) | **supported** |
| H1.3-PHDE: wells with ≥ 1 false wear alert | N2, A-def | 0 / 200; upper 99.5 % bound 2.6 % < 5 % | **not supported** (false-alert rate below 5 %) |
| H1.3-Kalman: same, Kalman benchmark | N2, A-def | 0 / 200; upper 99.5 % bound 2.6 % < 5 % | **not supported** (false-alert rate below 5 %) |
| H4.1-PHDE: MAE(P2) − MAE(R0) of (ŵ − w_ref) | P2 vs R0, A-def | +4.17 pp; 99 % interval [3.40, 5.02] pp, lower bound > 0.5 pp | **supported** |

H1.3 is worded so that "supported" means a false-alert rate above 5 %. Both sensitivity imputations agree with the complete-case decision. 20,000 bootstrap resamples were used for the confirmatory intervals; Monte-Carlo standard errors are in the file. Secondary and descriptive analyses (H1.2, H2.1, H2.2, H5.1, arm contrasts) are in `analysis_summary.json` and are not confirmatory. H5.2-PHDE is descriptive (D-45).

Limitations carried from readiness: Kalman `growth_source` NOT VERIFIED (0 of 191,805 assessments); PHDE `growth_source` partial (24,285 of 177,099); cause-specific forecasts unavailable for F3 and F4.

## Files

| File | Content |
|---|---|
| `manifest.json` | the runner's manifest: commit, command, configuration, seed ranges, timings, SHA-256 of every archive file |
| `environment.json` | platform, interpreter, package path, every installed distribution |
| `analysis_summary.json` | `analysis.json` without the 2.7 MB per-cell descriptive block |
| `recompute.json` | independent recomputation: PASS, 772 checks |
| `f3_verification.json` | key-free F3 verifier record (no wells) |
| `run_status.json` | `complete` |
| `ledger_PC-G3.initiated.json` | copy of the single-run ledger record |
| `archive_sha256.txt` | SHA-256 of the 24 files of the full 275 MB archive |

The full archive (per-well files, first pass, full analysis) is kept outside the repository in owner-controlled private storage, also as a single tar file (`pc-g3-archive.tar`, 287,918,080 bytes, SHA-256 `67ae823c7642918b98d4fb1528d2a6ad0bd22aeee8b9b98eb9a2fac7624708ce`) with a Windows verification script. No raw evaluation file is published here.

## Deviations and notes

Recorded in the decision register before merge (registration §13): D-50, D-51 and D-52.


1. After approval and before any key was handled, the approval record's ledger path was changed to the resolved path `/mnt/attach/project-files/…`. `/mnt/project-files` is a symbolic link to it, and the runner compares resolved paths. It is the same directory (commit `cb0e8b3`; readiness record §13).
2. The ledger file was created with O_EXCL and mode 0444. The network mount reports it as 0644, so read-only protection there depends on the mount. The ledger remains an operational safeguard only.
3. `environment.json` lists `pumpguard-ai==0.5.0` twice (an editable install seen through two metadata paths). This is cosmetic.
4. macOS NOT VERIFIED for this version (D-47).

Never rerun. PC-G4 is not authorised; KEY-G4 remains sealed.
