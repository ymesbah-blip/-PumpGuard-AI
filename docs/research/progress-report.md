# Engineering progress report: v0.5 validation program

Status date: **2026-12-10**. Update this file whenever a gate, PR or decision changes. Every
status below cites its evidence; when no evidence exists the status is NOT VERIFIED.

Status values: **PASS** (criterion met, evidence cited), **FAIL** (criterion checked and not
met), **BLOCKED** (cannot be checked until a named prerequisite is done), **NOT VERIFIED**
(could be checked but has not been, or the evidence is incomplete).

## 1. Repository state

| Item | Value | Evidence |
|---|---|---|
| `main` | `dae305d` (merge of PR #28, G6 results, 2026-12-10 19:54 UTC); tag `v0.5-g6-run` = `5fc3f8d` | `git log origin/main`; GitHub tag API |
| Frozen amendment 2 and config | Unchanged: SHA-256 `34fc3dd2…` and `1d638e67…` equal the freeze record | `sha256sum` and `check_amendment2.py`, 2026-12-10 |
| Frozen amendment 2.1 (G2 criteria, D-29) | Frozen 2026-12-10: `59b99a54…` and `301c3bc5…`, merged in PR #25 (`6c86524`) | `amendment-v0.5.1-freeze-record.json` |
| `pumpguard.bandselect` | On `main` since the PR #16 merge `54226a8` | GitHub API; `src/pumpguard/bandselect/` |
| This report's branch | `claude/project-thread-t1vn24`, from `dae305d` | `git log` |
| Repository visibility | **Public** | GitHub API `private: false`, 2026-12-10 |

## 2. Gate status (G0–G6, amendment 2 section 13)

| Gate | Criterion (short) | Status | Evidence or blocker |
|---|---|---|---|
| G0 | Protocol frozen, hashes recorded, checker passes on `main` | **PASS** | PR #13 merged as `14bdeb5` (2026-12-09); checker 99 passed, 0 failed on `14bdeb5` and again on `01f63a9` |
| G1 | `pumpguard.bandselect` implemented, L1–L13 pass, merged | **PASS** | PR #16 merged by the owner as `54226a8` (2026-12-09 21:15 UTC); on `01f63a9`: 56 bandselect tests pass, 415 tests in total, ruff and `mypy --strict` clean |
| G4a | Synthetic positive control, 3 kHz resonance | **PASS** (synthetic only) | `docs/results/paderborn-real3-v0.5/synthetic/G4a/gate.json`; ΔBA 0.478, S2 95 % [0.393, 0.558], 1–9 kHz selected in 5 of 5 folds |
| G4b | Synthetic positive control, 8 kHz resonance | **PASS** (synthetic only) | `…/synthetic/G4b/gate.json`; D0 kept in 5 of 5 folds, ΔBA 0.000 |
| G5 | Synthetic negative control, ≤ 3 of 20 at p ≤ 0.05 | **PASS** (synthetic only) | `…/synthetic/G5/gate.json`; 0 of 20 (smallest p 0.065); seeds registered beforehand (D-28) |
| G2 | Real-file counts (300 files, 1 196 segments at 900 rpm) | **PASS** (2026-12-10, under amendment 2.1) | First run under amendment 2 **FAILED** the sample-ratio rule (33 of 300 files; false premise, D-29); rerun under frozen amendment 2.1 passed G2.1–G2.6. Both on record: `docs/results/paderborn-real3-v0.5/G2/` (PR #26) |
| G3 | R0 = 0.4685836297141851 ± 1e-9 and v0.4 folds | **PASS** (2026-12-10) | R0 difference 0.0; folds identical; 1 196 files, 4 765 segments, same 4 rejected files as v0.4. `docs/results/paderborn-real3-v0.5/G3/` |
| G6 | Single confirmatory real-data run | **Executed once, 2026-12-10 (complete). H1 NOT SUPPORTED** | Registered conclusion "no meaningful improvement": ΔBA +0.059 [−0.033, +0.173], p = 0.2006; sensitivity 0.281 (V1) vs 0.120 (C0); every statistic recomputed, and reproduced by the independent review with separate code. Deviation found afterwards: §9.4 diagnostic not produced (D-32). `docs/results/paderborn-real3-v0.5/README.md` (D-30) |

The synthetic gates show that the implementation behaves as the protocol requires on generated
signals. They are not evidence about Paderborn, pumps or any real machine.

## 3. Roadmap progress (12 weeks from 2026-11-23)

| Week | Planned | Status |
|---|---|---|
| 1 | PR #12 merged; amendment frozen; freeze PR merged | PASS, PR #13 merged 2026-12-09, about two weeks late |
| 2–3 | `bandselect` core, statistics, report writer, L1–L13 | PASS (merged with G1) |
| 4 | G1 review; G4a/G4b | PASS |
| 5 | G5; G2/G3 scripts and approval request | G5 PASS; G2 PASS (after amendment 2.1) and G3 PASS, 2026-12-10 |
| 6 | G6 | Done 2026-12-10 (about three weeks early): executed once, H1 not supported |
| 7–8 | Report, independent review, release | Report merged (PR #28). Independent review done 2026-12-10: 0 critical, 3 major (M1 §9.4 diagnostic missing, M2 KA16 alternative explanation, M3 macOS CI), all addressed in the report (PR #29). Follow-up review: Accept with minor revisions (0 critical, 0 major); its wording fixes in the next PR. §9.4 and the C0 threshold check still need the owner's run. Tag `v0.5.0` on `f7971e5`; release BLOCKED until macOS CI succeeds on the tag (hosted macOS runner not acquired so far) |
| 10 | NOTICE, PR #12 follow-ups F1–F4 | NOTICE merged (PR #19, D-15); F1 done for the Python downloader (PR #17); F2–F4 open |

Off-plan work: PR #14 (ESP digital twin) and PR #15 (PHDE) were merged into `main` by the owner
before G6 (`9057700`, `42684ea`). The owner kept them and placed them outside the v0.5 evidence
(D-27). They are synthetic research previews and validate nothing on real machines.

## 4. Owner decisions recorded on 2026-12-10

All eight review-finding proposals were decided by the owner; D-24 to D-26 carry conditions. The
binding wording is in [`decision-register.md`](decision-register.md); evidence is in
[`review-findings-2026-12.md`](review-findings-2026-12.md).

| ID | Subject | Decision | Work it creates, and when |
|---|---|---|---|
| D-19 | K001–K003 high kurtosis | Accepted | Note in the v0.5 report on V2; descriptive investigation **after G6** |
| D-20 | 900 rpm degradation | Accepted | None before G6; later work only under a registered amendment |
| D-21 | Measured-speed extraction | Accepted | Speed min, max, median and variability in provenance **after G6** |
| D-22 | Order tracking | Accepted | Future requirement for variable-speed pumps and ESPs, with numerical and experimental validation |
| D-23 | KI04/KI14 multiple damage | Accepted | Flag both in every per-bearing result; tolerant scoring only pre-registered and alongside |
| D-24 | U8 anti-alias filter | Accepted with conditions | Email to the KAt researchers drafted, **not sent**, awaiting the owner; roll-off analysis **after G6** |
| D-25 | Python downloader | Accepted with conditions | Five separate statuses (section 5); PowerShell script kept |
| D-26 | `artificial_to_real` | Accepted with conditions | Separate work package after the v0.5 report, with its own registered protocol first |

## 5. Data-acquisition tooling (D-25)

| Item | Status | Evidence |
|---|---|---|
| Implementation (`pumpguard paderborn fetch`) | **PASS** (completed, merged) | PR #17, `fc9cfeb` |
| Offline automated tests | **PASS** | `tests/test_paderborn_fetch.py`, 10 tests, pass on `01f63a9` |
| Live dataset download | **NOT VERIFIED** | The development container cannot reach `zenodo.org` |
| Archive integrity check on real downloaded files | **NOT VERIFIED** (pending) | Needs a live download |
| Safe RAR extraction (follow-up F2) | **BLOCKED** (open, not implemented) | Standard library cannot read RAR; design not started |
| PowerShell script `fetch_real3.ps1` | Kept, unchanged | `scripts/paderborn/` |

The complete acquisition workflow (download, verify, extract, inventory) is **not validated**
until it has been run against the actual dataset.

## 6. Test results (this branch, 2026-12-10, Python 3.13, Linux)

| Check | Result |
|---|---|
| `pytest` | 428 passed |
| `ruff check` | Pass |
| `mypy --strict` (src) | Pass, 49 files |
| `scripts/protocol/check_amendment2.py` | 99 passed, 0 failed |
| CI on PRs #25 and #26 | 9 of 9 Linux and Windows jobs success; macOS skipped on PRs by policy (PR #18) |

## 7. Scientific evidence on record

| Claim | Status | Evidence |
|---|---|---|
| v0.4 `real3` results (best baseline detection 0.766; leakage inflation up to +0.48) | PASS (recorded, hashed) | `docs/results/paderborn-real3/`; four SHA-256 values in the freeze record |
| 900 rpm degradation is specific to threshold rules | PASS (from committed JSON) | review findings §2 |
| K001–K003 kurtosis 15–17 | NOT VERIFIED here (reported in the v0.4 README; feature table not committed) | review findings §1 |
| `bandselect` behaves as specified on synthetic signals | PASS (synthetic only) | G4a, G4b, G5 |
| Local Paderborn files reproduce the v0.4 evidence | PASS (counts, folds, R0 exact) | G2 and G3 records |
| v0.5 hypothesis H1 on Paderborn | **NOT SUPPORTED** (G6 executed once; P1, P3, P2 false) | `docs/results/paderborn-real3-v0.5/`; D-30. The frozen freeze record still says `experimentally_executed: false` because it describes the freeze and is not edited |
| A 1–5 kHz band as a new default | NOT SUPPORTED (R1 holds, but H1 does not; no band adopted) | results README §5 |
| VG better at 900 rpm | Descriptive only (0.636 [0.474, 0.784]; lower at two 1 500 rpm conditions) | results README §7 |
| Aliasing of inverter harmonics in the vibration channel | NOT VERIFIED (conditional on U8) | amendment 2 §5; D-24 |
| Any result on real centrifugal pumps or ESPs | **None exists** | Paderborn is a bearing test rig |

## 8. Pull requests

| PR | Content | State |
|---|---|---|
| #13 | Frozen amendment 2, roadmap, register | Merged 2026-12-09 (`14bdeb5`), closed G0 |
| #14 | ESP digital twin (v0.6, synthetic preview) | Merged 2026-12-09 before G6 (`9057700`); label `synthetic-preview`; outside the v0.5 evidence (D-27) |
| #15 | PHDE (v0.6, synthetic preview) | Merged 2026-12-09 before G6 (`42684ea`); label `synthetic-preview`; D-27 |
| #16 | `pumpguard.bandselect`, L1–L13 | Merged 2026-12-09 (`54226a8`), G1 |
| #17 | Review findings, register D-19–D-26, Python downloader | Merged 2026-12-09 (`fc9cfeb`) |
| #18, #20 | CI: macOS on `main`/weekly/manual; release requires full CI | Merged 2026-12-09 |
| #19 | NOTICE for CC BY-NC 4.0 results (D-15) | Merged 2026-12-09 |
| #21 | PR #15 follow-ups (D-27) | Merged 2026-12-09 |
| #22 | Synthetic controls G4a, G4b, G5 | Merged 2026-12-09 (`01f63a9`) |
| #23 | G2 check and D0 cube builder for G3 (code only; no real-data run) | Merged 2026-12-10 |
| #24 | Owner decisions D-19–D-26, this report | Open; its commits are included in the G3 closure PR |
| #25 | Amendment 2.1 (G2 criteria), frozen | Merged 2026-12-10 (`6c86524`) |
| #26 | G2 closure record | Merged 2026-12-10 (`486d305`) |
| #27 | G3 closure, G6 readiness report, §14 documentation (included #24) | Merged 2026-12-10 (`5fc3f8d`) |
| #28 | G6 results, audit, figures, post-hoc analyses, documentation | Merged 2026-12-10 (`dae305d`) |
| this branch | Independent-review corrections (D-32), §9.4 and C0-threshold scripts, v0.5.0 preparation | Open PR |

The #14 and #15 merges changed no file under `docs/protocol`, `src/pumpguard/bandselect`,
`src/pumpguard/datasets`, `docs/results/paderborn-real3`, `scripts/protocol` or `NOTICE`
(checked on `01f63a9` in the bandselect work item).

## 9. Dependencies and blockers

1. v0.5.0 release: needs a successful macOS CI job on the release tag. On 2026-12-10 GitHub did not
   acquire a hosted macOS runner for `main` ("not acquired … after multiple attempts").
2. D-24: the owner's review of the email draft and the recipient address.
3. Live downloader test: a machine that can reach `zenodo.org`.

## 10. Long-term requirements (after v0.5; not started)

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
| Order tracking (D-22) | Not implemented | Variable-speed data and numerical validation |
| Experimental pump-rig validation | Plan only | Rig, data, protocol |
| Artificial-to-real generalisation | Task defined, not run (D-26) | Registered protocol after the v0.5 report |
| Uncertainty-aware digital twin | ESP twin and PHDE on `main`, synthetic only (D-27) | Real data for calibration and validation |

## 11. Decisions requiring the owner

1. Done 2026-12-10: the §9.4 output (D-32) and the C0 threshold check (review M2) were run by the
   owner and are archived and reported (results page, section 8.7).
2. Publish the v0.5.0 release once macOS CI succeeds on the tag (D-31 order: review done, release,
   then v0.6 twin Phase A).
3. Phase A needs a public definition (scope, data, entry and exit criteria, gates) before it
   starts (review R8).
4. D-24: review the email draft to the KAt researchers and supply the recipient address.
5. Done 2026-12-10: the first-run `gate_G2.json` (amendment 2, FAIL) is archived unchanged (G2 record).

## 12. Recommended next action

Merge the PR with the post-G6 records, tag that commit as v0.5.0 (owner's approval needed to move
the tag), and publish once macOS CI is green on the tag. Keep amendment 3 (U7) and U5/U8 on the real-data track in parallel
with v0.6. G6 is not rerun.
