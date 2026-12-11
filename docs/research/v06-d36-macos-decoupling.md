# D-36: run A4 without waiting for macOS CI

Status: **Decided** by the owner, 2026-12-11 21:03Z (decision card: "Approve D-36 and the macOS
probe"). Proposed the same day at 20:4xZ. A4 had not been executed when D-36 was decided.

## 1. What D-36 changes, and what it does not

D-36 changes one **pre-run condition**. The A4 registration (D-35, section 9) and the owner's
execution approval of 2026-12-11 19:49Z both require macOS CI to pass on `main` before the
registered run. D-36 removes only that requirement **for starting the A4 run**.

D-36 does **not** change:

- the D-35 protocol: wells, seeds 20000–20019 and 21000–21019, priors, engines, settings,
  metrics M1–M4, censoring, aggregation, bootstrap, acceptance criteria (sections 2–8);
- the registered command `pumpguard twin a4 --registered --out docs/results/twin-v0.6/a4`, run
  once;
- the execution reference: commit **b27673d**;
- PA-G1, which stays **BLOCKED** until macOS CI passes on `main`;
- the CI policy (Linux and Windows on PRs; macOS on `main`, weekly, manual, and before a
  release). No test, job or runner requirement is disabled, skipped or weakened;
- Phase A closure, which still needs macOS CI to pass;
- the tags v0.5.0 (d5f8965) and v0.5-g6-run (5fc3f8d), and all frozen evidence.

## 2. Evidence: repeated runner cancellations

Source: GitHub Actions API, every attempt of every `ci.yml` run up to run 110 (2026-12-11
20:35Z). Full list: [`evidence/macos-ci-jobs-2026-12-11.csv`](evidence/macos-ci-jobs-2026-12-11.csv).

| macOS job outcome (all runs, all attempts) | Count |
|---|---|
| success | 26 |
| cancelled, annotation "The job was not acquired by Runner of type hosted even after multiple attempts" | 37 |
| cancelled, annotation "Canceling since a higher priority waiting request … exists" (superseded by a newer push) | 11 |
| failure (a test or step failed) | **0** |
| skipped (pull requests, by policy) | 40 |

- Every "not acquired" job has no runner name and no executed step. Each was cancelled about
  15 minutes after queueing. The second annotation on each reads "Due to capacity constraints,
  jobs targeting macOS arm64 runners may experience longer queue times."
- From run 29 (2026-12-07 12:45Z) to run 110, 37 of the 38 macOS jobs that were not superseded
  were cancelled this way. The one success was the off-peak dispatch on v0.5.0 (run 93, d5f8965, 2026-12-11 06:00Z, 3 min).
- On **b27673d**: run 110 attempt 1 (19:31–19:46Z) and attempt 2, the owner's manual retry
  (20:20–20:35Z), were both "not acquired". All nine other jobs of run 110 passed.
- Other projects report the same message for `macos-latest` arm64 since November 2026
  ([community discussion 211885](https://github.com/orgs/community/discussions/211885)).
- No macOS test has ever failed in this repository.

The blocker is runner capacity, not the code.

## 3. Why A4 can run on a verified Linux environment

1. **A4 is a pure numerical computation.** The harness uses NumPy, pandas and the standard
   library. Its only platform-dependent calls (`platform.platform()`, `git`) record the
   environment in the manifest. No thread pool, network or filesystem ordering affects a number.
2. **The result is defined by the recorded run.** Section 8 requires the commit, command,
   configuration, Python version, platform, library versions and a hash of the installed
   packages, and archives the outputs with their SHA-256 values. A4 compares two arms run in the
   same process on identical measurements (SHA-256 checked per well). Neither registered
   quantity depends on the operating system.
3. **The code is verified on Linux at b27673d.** Ubuntu CI passed on Python 3.10, 3.11, 3.12 and
   3.13; Windows passed on 3.12; the viewer replay and wheel build passed. The run environment
   (Linux x86_64, glibc 2.39, Python 3.13.18, NumPy 2.5.3, pandas 3.0.5) uses a Python version
   CI tests. The full local suite gives 538 passed and the protocol checker 99/99 at b27673d.
4. **macOS CI checks portability, not this result.** A later macOS failure would show a
   portability defect to fix. It would not change the numbers of a run made and recorded on
   Linux. Floating-point results can differ in the last bits between platforms and BLAS builds,
   which is why the environment is recorded and the run is not repeated elsewhere.

## 4. Alternative macOS validation (proposal; nothing changed yet)

Standard GitHub-hosted macOS labels for public repositories (GitHub docs, "Supported runners
and hardware resources"):

| Label | Architecture | Note |
|---|---|---|
| `macos-latest` (used now) | arm64 | maps to macOS 26 arm64 |
| `macos-26` | arm64 | same image and pool as `macos-latest`; unlikely to help |
| `macos-15` | arm64 | older arm64 image; possibly a different queue |
| `macos-15-intel`, `macos-26-intel` | x64 | different (Intel) hardware pool |

Steps (step 1 approved with D-36; the others need the owner's approval):

1. **Probe** (no change to `main`; started 2026-12-11): a branch `ci/macos-probe` whose tree is b27673d plus one
   push-triggered workflow file that runs the unchanged macOS test job on `macos-15`,
   `macos-26`, `macos-15-intel` and `macos-26-intel` (fail-fast off). The code under test is
   byte-identical to b27673d. Result recorded as evidence; the branch is deleted afterwards.
2. **If a label is acquired and passes**, the owner decides whether that run satisfies PA-G1's
   macOS requirement (proposal: an arm64 label counts; an Intel-only pass is reported as
   partial).
3. **Otherwise**, one off-peak `workflow_dispatch` of the unchanged `ci.yml` on `main` around
   06:00 UTC, the only time a macOS job was acquired since 2026-12-07.
4. `ci.yml` keeps `macos-latest`. Any change to the label in `ci.yml` is a separate PR and
   decision.

## 5. Conditions if D-36 is approved

- D-36 is recorded in the decision register and merged **before** the run.
- The run uses a fresh clone pinned to b27673d. That clone is in the same state as `main` at
  b27673d: the D-36 merge only adds documents.
- The package is reinstalled from that clone. Before the run, record and check: the Git commit,
  the installed pumpguard version (0.5.0), the Python executable, the imported module path
  (inside the clone), the dependency versions, an empty output folder, and that the reserved
  seeds are unused.
- The registered command runs once. A failure is preserved and reported, with no second attempt
  without approval.
- The results PR records D-36, the 19:49Z execution approval (separately from D-35) and
  preparation deviations D1–D5, and states that PA-G1 is BLOCKED at the time of the run.
