# PC-G4 readiness: development dry runs (development seeds only)

**Not a PC-G4 result.** These are development dry runs of the PC-G4 pipeline on development
seed IDs, made to show that the runner, the decision code and the independent recompute work
end to end at full size. KEY-G4 is sealed and no evaluation seed ID (35000–35699) was
generated. Synthetic E1/E2 evidence only.

Readiness record: [`../../../research/v06-phase-c-pc-g4-readiness.md`](../../../research/v06-phase-c-pc-g4-readiness.md)
(D-53 Proposed). Frozen settings: [`../../../research/v06-phase-c-pc-g4-addendum.md`](../../../research/v06-phase-c-pc-g4-addendum.md).

| Folder | Code | Command | Recompute | Decisions |
|---|---|---|---|---|
| `final/` | `cb1ddb1`, clean clone | `pc_g4_run.py --dev-dry-run --per-cell 100 --dev-offset 800 --n-boot 20000 --workers 4` | PASS, 316 checks | CAND-2 inconclusive, CAND-5 inconclusive |
| `trial/` | `d67d53c` + the readiness code before it was committed; `cb1ddb1`'s decision code reproduces its `decisions.json` exactly from the archived wells | same, `--dev-offset 700` | PASS, 316 checks | CAND-2 inconclusive, CAND-5 inconclusive |

Each run: 7 cells × 100 wells, arms A-def, A-match, A-def+CAND-2, A-def+CAND-5, A-orc, 0
generation or numerical failures, 0 F3 events, 20,000 resamples (seed 20261219).

Files: `manifest.json` (commit, command, configuration, platform, versions, times, SHA-256 of
every archive file), `decisions.json` (both candidates, primary and §10.6 sensitivity, every
guard), `recompute.json` (independent recompute), `environment.json`, `run_status.json`,
`f3_verification.json`. The per-cell well files and `analysis.json` stay in the private
project store (`v06-phase-c/pc-g4-readiness/`, one tar per run; SHA-256 in the readiness
record §6).

Recompute: `python -I scripts/phasec/pc_g4_recompute.py OUT --out OUT/recompute.json`.

## Corrections after the independent review (readiness record §9)

`final/` and `trial/` are unchanged. `corrections/` holds the decision files recomputed by the
corrected decision code from the same archived wells (`*-decisions.json`; identical values, plus
the new wear-day counts), the corrected recompute on those copies (`*-recompute.json`, PASS, 457
checks each), and the corrected recompute on the unmodified final archive
(`final-original-archive-recompute.json`: only the six new count fields are absent).
