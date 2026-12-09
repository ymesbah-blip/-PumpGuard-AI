# Engineering progress report: v0.5 validation program

Status date: **2026-12-09**. Update this file whenever a gate, PR or decision changes. Every
status below cites its evidence; when no evidence exists the status is NOT VERIFIED.

Status values: **PASS** (criterion met, evidence cited), **FAIL** (criterion checked and not
met), **BLOCKED** (cannot be checked until a named prerequisite is done), **NOT VERIFIED**
(could be checked but has not been, or the evidence is incomplete).

## 1. Repository state

| Item | Value | Evidence |
|---|---|---|
| `main` | `0ca01b4` (merge of PR #12, 2026-11-22) | `git log origin/main` |
| PR #13 head (`docs/amendment-2-v0.5`) | `760ec5e` | GitHub API |
| This report's branch | `claude/project-thread-cjtw81`, based on `760ec5e` (stacks on PR #13 because the decision register exists only there) | `git log` |
| `pumpguard.bandselect` | Absent on every remote branch. A first synthetic-only version was reported on 2026-12-09 on the unpushed branch `claude/project-thread-t1vn24` (commit `58cd481`); not inspected by this report | `git ls-tree -r` on all 9 remote branches, 2026-12-09; project notes |
| Repository visibility | Private | GitHub API `private: true` |

## 2. Gate status (G0–G6, amendment 2 section 13)

| Gate | Criterion (short) | Status | Evidence or blocker |
|---|---|---|---|
| G0 | Protocol frozen, hashes recorded, checker passes | **PASS on the PR #13 branch**; **BLOCKED on `main`** | SHA-256 of amendment `34fc3dd2…` and config `1d638e67…` equal the freeze record; checker 99 passed, 0 failed (2026-12-09, on `760ec5e`). Roadmap week 1 requires the check on `main`, which needs the PR #13 merge (owner) |
| G1 | `pumpguard.bandselect` implemented, L1–L13 pass, merged | **BLOCKED** | Implementation in progress on an unpushed branch (NOT VERIFIED here); merge depends on G0 on `main` |
| G2 | Real-file counts (300 files, 1 196 segments at 900 rpm) | **BLOCKED** | Needs G1 and owner approval (D-13) |
| G3 | R0 = 0.4685836297141851 ± 1e-9 and v0.4 folds | **BLOCKED** | Needs G1 and owner approval (D-13) |
| G4a/b | Synthetic positive controls | **BLOCKED** | Needs G1 |
| G5 | Synthetic negative control (≤ 3 of 20 at p ≤ 0.05) | **BLOCKED** | Needs G1 |
| G6 | Single confirmatory real-data run | **BLOCKED** | Needs G1–G5 and owner approval (D-14) |

## 3. Roadmap progress (12 weeks from 2026-11-23)

| Week | Planned | Status |
|---|---|---|
| 1 | PR #12 merged; amendment frozen; freeze PR merged | PR #12 merged (PASS); freeze done (PASS); PR #13 merge outstanding (BLOCKED on owner) |
| 2–3 | `bandselect` core, statistics, report writer, L1–L13 | Started 2026-12-09 on an unpushed branch, behind plan by about one and a half weeks; NOT VERIFIED here |
| 4–8 | G1, G4, G5, G2/G3, G6, report, release | BLOCKED by weeks 2–3 |
| 10 | NOTICE, PR #12 follow-ups F1–F4 | F1 (SHA-256 of archives) implemented on this branch for the Python downloader; F2–F4 open; NOTICE handled separately |

Off-plan work: PR #14 (ESP digital twin) and PR #15 (PHDE), both v0.6 synthetic research
previews, not to be merged before v0.5 completes G6 and a scientific review.

## 4. Completed in this work package (2026-12-09)

| Item | Status | Evidence |
|---|---|---|
| Review findings investigated, verified vs hypotheses | Done | [`review-findings-2026-12.md`](review-findings-2026-12.md) |
| Decision register D-19 to D-26 | Added as **Proposed** | [`decision-register.md`](decision-register.md) |
| Cross-platform downloader `pumpguard paderborn fetch` | Implemented and tested offline; live download **NOT VERIFIED** | `src/pumpguard/datasets/paderborn_fetch.py`, `tests/test_paderborn_fetch.py`; network policy of the development container blocks `zenodo.org` |
| This progress report | Created | this file |

## 5. Test results (this branch, 2026-12-09, Python 3.13, Linux)

| Check | Result |
|---|---|
| `pytest` | 301 passed (291 on the PR #13 head + 10 new). The CHANGELOG count of 290 predates the CRLF test added in `760ec5e` |
| Coverage | 97 % total (threshold 85 %); new module 95 % (the untested lines are the live HTTP call) |
| `ruff check`, `ruff format --check` | Pass |
| `mypy --strict` (src) | Pass, 30 files |
| `scripts/protocol/check_amendment2.py` | 99 passed, 0 failed |
| CI on this branch (PR #17) | NOT VERIFIED at the time of writing |
| CI on PR #13 head `760ec5e` | 8 of 9 success; macOS job queued at 2026-12-09 (handled in the PR #13 work item) |

## 6. Scientific evidence on record

| Claim | Status | Evidence |
|---|---|---|
| v0.4 `real3` results (detection 0.766 best baseline; leakage inflation up to +0.48) | PASS (recorded, hashed) | `docs/results/paderborn-real3/`, four SHA-256 values in the freeze record |
| 900 rpm degradation is specific to threshold rules | PASS (from committed JSON) | review findings §2 |
| K001–K003 kurtosis 15–17 | NOT VERIFIED here (reported in the v0.4 README; feature table not committed) | review findings §1 |
| v0.5 hypothesis H1 | NOT VERIFIED (experiment not executed) | `experimentally_executed: false` in the freeze record |
| Any result on real centrifugal pumps or ESPs | **None exists** | Paderborn is a bearing test rig |

## 7. Pull requests

| PR | Content | State | Note |
|---|---|---|---|
| #13 | Frozen amendment 2, roadmap, decision register | Open; GitHub reports mergeable, state "unstable" (a check not yet green) | Owner merge closes G0 on `main` |
| #14 | ESP digital twin (v0.6 synthetic preview) | Open | Do not merge before v0.5 G6 + review |
| #15 | PHDE, stacked on #14 | Open; macOS job cancelled on `d44c466` | Same rule as #14 |
| #17 | Review findings, register D-19–D-26, downloader, this report | Open, stacked on #13 | Pushed with owner approval 2026-12-09; retarget to `main` after #13 merges |

## 8. Dependencies and blockers

1. PR #13 merge (owner) → G0 on `main` → G1 work can merge.
2. `bandselect` implementation (weeks 2–3) → every later gate.
3. Owner approvals: G2/G3 real-file pre-checks (D-13), G6 (D-14).
4. Live test of the downloader needs a machine that can reach `zenodo.org`.

## 9. Long-term requirements (after v0.5; not started)

Completing G6 on Paderborn would show something about bearing-damage signatures on one rig. It
would **not** validate PumpGuard-AI on real pumps or ESP installations.

| Requirement | Current state in the repository | What is missing |
|---|---|---|
| Real centrifugal pump data | None; `docs/lab-rig-plan.md` is a plan | A data set or rig, with licence and grouping unit (roadmap week 11) |
| ESP field data | None; SCADA loader exists (`pumpguard.datasets.scada`) | Field data under a data-sharing agreement |
| Manufacturer pump-curve validation | Hydraulics module uses an invented illustrative curve | Catalog points with source, and measured comparison |
| Well-test validation | None | Well-test records for the operating-point model |
| Physical vibration units | Paderborn `Unit` fields are empty; `rms` is in raw units | Calibrated data (sensor sensitivity, chain gain) |
| Hydraulic-vibration coupling | Mechanism frequencies (`orders.py`), synthetic only | Measured data across flow rates |
| Motor current signature analysis | Paderborn phase currents (64 kHz) exist in the files, unused | A pre-registered MCSA amendment |
| Experimental pump-rig validation | Plan only | Rig, data, protocol |
| Artificial-to-real generalisation | Task defined, not run (D-26) | Pre-registered amendment after v0.5 |
| Uncertainty-aware digital twin | PR #14/#15 synthetic previews | Real data for calibration and validation |

## 10. Decisions requiring the owner

1. Review PR #17 (approved for push and PR on 2026-12-09).
2. Accept, amend or reject D-19 to D-26.
3. D-24: whether to contact the KAt-DataCenter authors about the anti-alias filter (U8).
4. Existing: PR #13 merge; D-13 (G2/G3); D-14 (G6).

## 11. Recommended next action

Merge PR #13 after its review, verify the checker on `main` to close G0, then start
the `pumpguard.bandselect` PR (already started on a separate branch) so G1 can be reviewed.
