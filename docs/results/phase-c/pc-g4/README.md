# PC-G4 evaluation results (registered run, executed once)

**Synthetic evidence only (classes E1/E2). These are not field ESP results and not real-pump
validation. Defaults are unchanged whatever the outcome (registration §10.8).**

## Run record

| Item | Value |
|---|---|
| Approval | D-54, owner decision card 2026-12-16 21:36:55Z (separate from D-53 readiness); owner review of `bc9a6ca` 21:52Z |
| Outcome | D-55 **Decided** 2026-12-17 17:43Z: both candidates accepted as inconclusive; owner verified the private archive on Windows (tar OK, 14 files OK, 0 mismatches). **PC-G4 closed.** Never rerun |
| Frozen code commit | `13693f07eb0b9baac0bd9cebf297a921ba8bff95` (PR 57 merge) |
| Execution checkout | `bc9a6ca` = `13693f0` + the D-53 record (PR 58, `27f3fc0`) + one approval-only commit; together they change only the approval record, the register and the readiness record (runner preflight PASS) |
| Command | `python scripts/phasec/pc_g4_run.py --registered --approval D-54 --out /home/user/pcg4-run/out --ledger /mnt/project-files/v06-phase-c/pc-g4-ledger --workers 4` (the ledger path resolves to the approval record's `/mnt/attach/project-files/…`) |
| Started / ended | ledger 2026-12-16 21:54:02Z; run status `complete`, exit 0; total 756 s (generation 64 s, engines 606 s, analysis and decisions 85 s) |
| Environment | Linux x86_64, Python 3.13.18, numpy 2.5.5, scipy 1.18.1, mpmath 1.4.1, package path `/home/user/pcg4-exec/src/pumpguard/__init__.py`, clean tree (`environment.json`) |
| Key | KEY-G4 SHA-256 matched the registration (`88abe126…976f`) before use; runner check PASS; the working copy and the project-files upload copy were deleted after the run (see D-56 for the chat upload) |
| Wells | 700 registered evaluation wells (seed IDs 35000–35699, 7 cells × 100); 0 generation failures, 0 numerical failures, all valid |
| F3 | 0 provisional F3 events, so the verifier received no wells |
| Independent recompute | `scripts/phasec/pc_g4_recompute.py` (no `pumpguard` import), run with `python -I`: **PASS, 458 checks, 0 failures** (`recompute.json`) |
| CI | Linux and Windows on `13693f0` (main run 49811191888) and `27f3fc0` (main run 49816666916); macOS **NOT VERIFIED** (D-47) |

## Decisions (registration §10.4–10.6, addendum)

k_c = 2: improvement at one-sided 97.5 %; R0 guards at one-sided 95 %, intersection-union;
20,000 resamples, seed 20261219. The §10.6 missing-prediction sensitivity gives the same result
for both candidates (no candidate-missing / baseline-available assessment or wear day).

| Candidate | Target | Improvement, point [decisive bound] vs margin | R0 guards not passing | Decision |
|---|---|---|---|---|
| CAND-2 (commissioning offset) | P2 wear MAE vs w_ref | −3.41 pp [upper −2.93 pp] vs −1.0 pp: **beyond margin** | **false-alert wells** undetermined: table (both, cand only, base only, neither) = (0, 2, 0, 98), upper +0.059 > 0.03, lower −0.010; **over-coverage** fragile: candidate finite coverage 0.874, upper 0.8996 vs 0.90, within 2 MC-SE (0.00027) | **inconclusive** |
| CAND-5 (bearing acceleration) | B2 finite coverage | +0.100 [lower +0.074] vs +0.03: **beyond margin** | **interval score** undetermined: +2.8 %, upper +6.3 % > 5 %, lower +0.2 % | **inconclusive** |

No guard failed and no improvement fell short, so neither candidate is rejected. Every other guard
passed (`decisions.json`). Neither candidate is accepted. The defaults stay as they are.

The outcome is one of those described in the readiness record (§4–§5):
- CAND-2's two R0 wells that alert under CAND-2 only are consistent with the unpropagated
  offset uncertainty in the alert-rule SD (readiness choice 12).
- CAND-2's over-coverage bound is close to the absolute 0.90 limit, as development suggested.
- CAND-5's interval-score guard behaved as in the final dry run.

## Files

| File | Content |
|---|---|
| `manifest.json` | the runner's manifest: commit, command, configuration, seed ranges, timings, SHA-256 of every archive file |
| `decisions.json` | both candidates: improvement, all twelve guards, primary and sensitivity, counts |
| `recompute.json` | independent recomputation: PASS, 458 checks |
| `analysis_summary.json` | `analysis.json` without the 1.2 MB per-cell descriptive block |
| `environment.json` | platform, interpreter, package path, installed distributions |
| `f3_verification.json` | key-free F3 verifier record (no wells) |
| `run_status.json` | `complete` |
| `ledger_PC-G4.initiated.json` | copy of the single-run ledger record |
| `archive_sha256.txt` | SHA-256 of the 14 files of the full archive |

The full archive (per-well files, first pass, full analysis) is kept outside the repository in
owner-controlled private storage, also as one tar file (`pc-g4-archive.tar`, 148,398,080 bytes,
SHA-256 `ab6b10091b9f0d681f5ac177b97ad68920dfdc90432d863051e232dfcc695cff`) with a Windows
verification script. No raw evaluation file is published here.

## Deviations and notes

Recorded in the decision register before merge (registration §13): D-56 (Decided).

1. The ledger file was created with O_EXCL and mode 0444. The network mount reports it as 0644,
   as for PC-G3 (D-51).
2. `environment.json` lists `pumpguard-ai==0.5.0` twice. This is cosmetic, as for PC-G3 (D-52).
3. The chat copy of the KEY-G4 upload is on a read-only mount that this environment cannot
   delete. The owner removes it from the chat or Library. The working copy and the project-files
   copy were deleted.
4. macOS NOT VERIFIED for this version (D-47).

Never rerun PC-G4 or PC-G3.
