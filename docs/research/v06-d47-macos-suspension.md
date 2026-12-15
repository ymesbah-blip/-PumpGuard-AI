# D-47: macOS verification suspended; Linux and Windows are the mandatory platforms

Status: **Decided** by the owner, 2026-12-15 17:01Z.

## Decision (owner's words, summarised)

- Suspend all macOS verification until the owner personally has access to an Apple Silicon Mac.
- Cancel all active and scheduled macOS jobs.
- Remove macOS from mandatory CI and from development gates. Linux and Windows are the only
  mandatory platforms.
- No CircleCI, self-hosted runners or other alternative macOS services.
- Preserve historical evidence and existing tests.
- Document macOS as **NOT VERIFIED** for the current version.
- PC-G3 execution still requires a separate owner approval before KEY-G3 is released.

## Why

GitHub-hosted arm64 macOS runners were not acquired for any of the six jobs started for frozen
commit `289182f` between 2026-12-14 18:55Z and 2026-12-15 16:13Z:

| Workflow | Label | Job id | Result |
|---|---|---|---|
| CI (push to `main`) | `macos-latest` | 151925887687 | cancelled, not acquired |
| CI, rerun 2 | `macos-latest` | 151937339968 | cancelled, not acquired |
| CI, rerun 3 (off-peak, 06:00Z) | `macos-latest` | 152306365814 | cancelled, not acquired |
| CI, rerun 4 (owner-requested) | `macos-latest` | 152485210054 | cancelled, not acquired |
| isolated verification of `289182f` | `macos-15` (arm64) | 152679127345 | cancelled, not acquired |
| isolated verification of `289182f` | `macos-26` (arm64) | 152679128001 | cancelled, not acquired |

Each job carried GitHub's annotation "The job was not acquired by Runner of type hosted even after
multiple attempts" and "Due to capacity constraints, jobs targeting macOS arm64 runners may
experience longer queue times". No macOS job ever started, so no macOS test failed. A seventh
attempt (run 49595952070 on `macos-15`, `macos-26` and `xcode-27`) and a self-hosted job (run
49588452118) were cancelled by us before any runner took them. The owner has no Apple Silicon Mac.
The isolated verification workflows existed only on a development branch and were never merged.

## What changes

- `.github/workflows/ci.yml`: the `test-macos` job and the weekly schedule that existed only for
  macOS coverage are removed. The Linux (Python 3.10–3.13) and Windows (Python 3.12) test jobs,
  lint and type-check, wheel build, the no-ML job and the viewer replay are unchanged. Their
  commands are the same as the removed macOS job's.
- `.github/workflows/release.yml`: comment only. It still calls the whole CI workflow.
- Gates: wherever a gate or decision required "Linux, Windows and arm64 macOS CI on `main`",
  the requirement from 2026-12-15 is Linux and Windows CI on `main`; macOS is reported as
  **NOT VERIFIED**. This applies to D-46 (PC-G3 readiness) and to later gates. It does not reopen
  or change gates closed earlier: PA-G1 (D-39), PB-G1 (D-42), PC-G1 (D-44) and PC-G2 (D-45) were
  closed with macOS passing, and that evidence stays as recorded.
- No test, scientific code, registration, registered setting, threshold, tag or historical
  evidence is changed. D-36 is not extended; it remains specific to A4.

## Status of macOS for the current version

**NOT VERIFIED.** The last macOS pass was the weekly scheduled run on `776da09`
(2026-12-14 08:08–08:13Z, job 151483271513). The code added after it (PR #52, the PC-G3
evaluation pipeline, and PR #53, its verifier follow-up) has never run on macOS. Phase C results
are synthetic and platform-independent by design, but no claim of macOS support is made for them.

## Reinstating macOS

When the owner has access to an Apple Silicon Mac, a new decision restores the macOS job (the
removed job is in the git history of `ci.yml` before this change) and records the first
verification.
