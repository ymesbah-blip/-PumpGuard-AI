# PA-G1 macOS validation record (2026-12-11)

PA-G1 requires CI on Linux and Windows, and macOS on `main`. The owner accepted the run below
as meeting the macOS requirement and closed PA-G1 on 2026-12-11 23:00Z (decision register D-39).

## Accepted run (arm64)

| Item | Value |
|---|---|
| Workflow run | CI #110, run id 48859104531, attempt 3 (re-run of the failed job only) |
| Link | https://github.com/ymesbah-blip/-PumpGuard-AI/actions/runs/48859104531 |
| Commit | `b27673d14572c1ff990c0441b4f2c8fa4f2f84b2` (`main`; the A4 execution reference) |
| Job | `Tests (py3.12, macos-latest)`, job id 150324266627, conclusion **success** |
| Runner image | `macos-26-arm64`, image version 20261207.0551.1 |
| Time (UTC) | 2026-12-11 21:53:01 – 21:56:15 |
| Python | 3.12.10 (darwin, arm64) |
| Tests | `538 passed, 48 warnings in 138.70s` |
| Other steps | all CLI and example steps of the job succeeded (benchmark, twin run, twin validate, leakage) |
| Code or CI change for the retry | none (same commit, same workflow file) |

The other nine jobs of run 110 had passed in attempt 1 (19:31Z).

## Earlier attempts on the same commit

| Attempt | Time (UTC) | Result | Annotation |
|---|---|---|---|
| 1 | 19:31–19:46 | cancelled, no step run | "The job was not acquired by Runner of type hosted even after multiple attempts" |
| 2 (owner's manual retry) | 20:20–20:35 | cancelled, no step run | same |
| 3 | 21:53–21:56 | **success** | none |

The full history of macOS jobs (37 "not acquired" cancellations, 0 test failures) is in
[`macos-ci-jobs-2026-12-11.csv`](macos-ci-jobs-2026-12-11.csv) and D-36.

## Partial evidence only: Intel labels (D-36 probe)

The D-36 probe ran the unchanged macOS job on code identical to b27673d (branch
`ci/macos-probe`, commit 8bbe15f = b27673d plus the probe workflow file; run 48875335872). The
owner decided on 2026-12-11 21:35Z that an Intel-only pass counts as **partial** evidence.

| Label | Result |
|---|---|
| `macos-26-intel` | success (21:04–21:14Z) |
| `macos-15-intel` | success (21:16–21:29Z) |
| `macos-15` (arm64) | cancelled, not acquired |
| `macos-26` (arm64) | cancelled, not acquired |
