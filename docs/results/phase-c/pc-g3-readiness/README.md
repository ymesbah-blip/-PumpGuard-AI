# PC-G3 readiness: development dry run

**Development seeds only; not a Phase C result.** A pipeline exercise of
`scripts/phasec/pc_g3_run.py --dev-dry-run` (commit `2107997`): 17 cells × development seed IDs
0–9, 5 arms, 20,000 bootstrap resamples, 4 workers. No evaluation seed ID was generated and no key
was used. Decisions are deliberately not reproduced here: at 10 development wells per cell they
mean nothing.

| File | Content |
|---|---|
| `dev_dry_run_manifest.json` | the runner's manifest (commit, command, configuration, versions, timings, SHA-256 of every archive file) |
| `dev_dry_run_status.json` | per-cell generated, generation failures, N and valid counts |
| `dev_dry_run_recompute.json` | `scripts/phasec/pc_g3_recompute.py` (no `pumpguard` import): PASS, 255 checks, 0 failures |

The full 41 MB archive is kept outside the repository (tarball sha256
`cd5db190…1b20`). Reproduce with:

    python scripts/phasec/pc_g3_run.py --dev-dry-run --per-cell 10 --out OUT --workers 4 --n-boot 20000
    python -I scripts/phasec/pc_g3_recompute.py OUT --out OUT/recompute.json

See [`../../../research/v06-phase-c-pc-g3-readiness.md`](../../../research/v06-phase-c-pc-g3-readiness.md).
