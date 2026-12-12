# PC-G3 readiness corrections: development dry run

**Development seeds only; not a Phase C result.** Supplementary evidence for the corrections
made after the owner's conditional readiness review (2026-12-12 22:31Z); the first readiness
evidence in [`../pc-g3-readiness/`](../pc-g3-readiness/README.md) is kept unchanged.

Run: `scripts/phasec/pc_g3_run.py --dev-dry-run` at commit `40a5f3f`, 17 cells × development seed
IDs 0–9, 5 arms, 20,000 resamples, 4 workers. No evaluation seed ID was generated and no key
was used. Decisions are deliberately not reproduced: at 10 development wells per cell they mean
nothing.

| File | Content |
|---|---|
| `dev_dry_run_manifest.json` | the runner's manifest (commit, command, configuration, versions, timings, SHA-256 of every archive file) |
| `dev_dry_run_environment.json` | the runner's environment record (platform, interpreter, package path, every installed distribution) |
| `dev_dry_run_status.json` | per-cell counts and the growth/stage field-availability report |
| `dev_dry_run_recompute.json` | `scripts/phasec/pc_g3_recompute.py` (no `pumpguard` import): PASS, 771 checks, 0 failures; its scope is stated in the file |

The full 40 MB archive is kept outside the repository (tarball sha256 `6fbafc03…e545`).
Reproduce with:

    python scripts/phasec/pc_g3_run.py --dev-dry-run --per-cell 10 --out OUT --workers 4 --n-boot 20000
    python -I scripts/phasec/pc_g3_recompute.py OUT --out OUT/recompute.json

See §6–§10 of [`../../../research/v06-phase-c-pc-g3-readiness.md`](../../../research/v06-phase-c-pc-g3-readiness.md).
