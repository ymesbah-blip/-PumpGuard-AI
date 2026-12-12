# v0.6 Phase A: final engineering report (A5)

Status: **Phase A closed** on the merge of this report. The owner conditionally approved it on
2026-12-12 09:53Z, subject to green CI and the final verification in section 6.1 (D-40).

Phase A was about evidence integrity in the synthetic ESP twin. It added no new physics. Scope
and gates: [`v06-phase-a.md`](v06-phase-a.md) (D-33). Everything here is synthetic validation
inside the simulator that generated the data. None of it is evidence about real ESPs.

## 1. What Phase A delivered

| Item | What changed | PR |
|---|---|---|
| A2 | Simulator truth isolated by architecture: `pumpguard.twin.truth` is the only writer of truth; engines, advisor and exporters cannot reach it (import-graph test); `true_bias` removed from evidence | #36 |
| A1 | Timeline schema 3: every value tagged with layer, unit, source and timestamp; truth only in the top-level `truth` block; validator and migration; `context` as non-evidential metadata (D-34) | #37 |
| A3 | Viewer: every rendered number tagged with its layer, including numbers painted in canvases; layer legend; permanent limits line; truth behind a toggle, off by default; replay test shows no difference when truth is randomised | #38 |
| A4 | Registered comparison of the oracle prior (O) and the independent prior (I) on the same wells, seeds and measurements; executed once | #39 (registration, D-35), #40 (harness), #41 (D-36), #42 (results, D-37, D-38) |
| A5 | The independent prior is the operational default; no implicit fallback to the simulator's prior; viewer timelines regenerated; this report | this PR |

## 2. A4 in brief

Full results, counts, deviations and limitations:
[`../results/twin-v0.6/a4/README.md`](../results/twin-v0.6/a4/README.md).

- One execution, 2026-12-11 21:30:48–21:32:16Z, from a fresh clone of b27673d. Exit 0.
  Measurement identity held for every well. Every value and interval was reproduced by an
  independent recomputation.
- **PHDE:** its wear-trend estimator does not use the fleet prior, so M1 is identical by
  construction. Elsewhere the differences are at most 0.002. This is limited sensitivity to one
  alternative prior, not general robustness.
- **Kalman benchmark, fleet scenario:** with the independent prior, RUL coverage falls from
  0.899 to 0.837 (−0.062 [−0.089, −0.037]) and wear error rises by +0.011 [0.005, 0.017].
- **Bearing scenario:** coverage is about 0.67 against the nominal 0.80, in both arms. The
  shortfall comes from open-ended intervals whose lower end is later than the actual failure,
  an optimistic error. The prior is not the cause. This is left for later investigation, not
  tuned.
- **Healthy and drift scenarios:** coverage of 1.000 comes only from open-ended intervals on
  censored wells. It is not calibration.
- **Erratum D-38:** the M1/M2 eligible and missing day counts of the fleet and bearing scenarios
  in the archived JSON were overstated. The corrected counts are in the A4 README; the harness is
  fixed in this PR.

## 3. A5 code changes

Registered in D-35 section 3.3, made after a valid and fully reported A4 run.

| Change | Where |
|---|---|
| `TwinScenario.twin_prior` defaults to `A4_INDEPENDENT_PRIOR` | `src/pumpguard/twin/simulation.py` |
| The implicit fallback from `twin_prior = None` to the simulator's prior is removed. `TwinScenario(twin_prior=None)` raises `TypeError`. The oracle prior is only ever an explicit argument (`twin_prior=scenario.prior`) | `simulation.py` |
| `pumpguard twin validate` (`evaluate_engines`) used the plant's own prior for both engines and the advisor; it now takes `prior=A4_INDEPENDENT_PRIOR` by default | `src/pumpguard/twin/validation.py` |
| `pumpguard twin evaluate` reports which prior the twin used: oracle, independent, mismatched or custom (new `twin_prior` field; `twin_prior_matches_truth` kept) | `src/pumpguard/twin/evaluation.py` |
| The truth block's `twin_prior_differs_from_truth` compares the priors instead of testing for `None` | `src/pumpguard/twin/truth.py` |
| Harness day counts use only observed days (erratum D-38), with a regression test | `src/pumpguard/twin/a4.py`, `tests/test_a4.py` |
| The explicit oracle-prior research comparison is kept: the A4 harness still passes `FleetPrior()` as arm O | `src/pumpguard/twin/a4.py` (unchanged) |

Tests added: the default is the independent prior for every named scenario; the oracle prior is
reachable only explicitly; `None` is rejected; day-count regression. One existing assertion
(`TwinScenario().assumed_prior == FleetPrior()`) was replaced, because it asserted the old
default that D-35 section 3.3 removes. No test was skipped or weakened.

## 4. Every number that moved

### 4.1 Viewer timelines (`web/data/`)

The four committed timelines were regenerated with the same commands as before
(`pumpguard twin run`, seed 7):

- story, 365 days;
- wear, 200 days;
- drift, 160 days;
- bearing, 200 days with signal vibration and an outage on days 120–134.

**Control:** the same commands with the oracle prior passed explicitly reproduce the previous
committed files byte for byte. So every change below comes from the prior alone.

The full list of changed values is in [`../results/twin-v0.6/a5/timeline_changes.csv`](../results/twin-v0.6/a5/timeline_changes.csv)
(2,968 values), with a summary in
[`timeline_changes_summary.json`](../results/twin-v0.6/a5/timeline_changes_summary.json). Tool:
`scripts/twin/a5_timeline_diff.py`.

| Timeline | Changed values | Kalman fields | Advisor fields | PHDE fields | Displayed estimate | Decisions | Truth block |
|---|---|---|---|---|---|---|---|
| story (`twin_timeline.json`) | 1153 | 840 | 285 | 19 | 8 | 0 | 1 |
| wear (`case_wear.json`) | 668 | 411 | 253 | 0 | 0 | 3 | 1 |
| drift (`case_drift.json`) | 474 | 325 | 148 | 0 | 0 | 0 | 1 |
| bearing (`case_bearing.json`) | 673 | 549 | 97 | 17 | 9 | 0 | 1 |

What did **not** change in any timeline:

- events (installs, findings, inspections, workovers and their days);
- recommendation days and kinds;
- the cost and production summary;
- all measurements;
- the PHDE wear estimates.

What changed:

- **Kalman benchmark fields** (`days/*/kalman/*`): its states start from the prior, so its
  estimates and uncertainties differ throughout.
- **Advisor fields** (`days/*/advice/*`): RUL interval ends, median, mode shares, cost rates and
  the best pull day. The decision outcomes are the same.
- **PHDE bearing fields** for a few days after bearing onset (story days 152–155, bearing case
  days 64–66). The prior growth mean moves from 0.030 to 0.035 per day and its SD from 0.0087 to
  0.0144, until the data take over. Bearing damage changes by at most 0.0006.
- **Wear case, recommendation R0002 (day 168):**
  - run-to-failure cost rate in the evidence and message: $6,202/day → $6,211/day;
  - `rul_low_days`: 129 → 123.
  
  The recommendation itself, pull the pump, is unchanged.
- **Truth block:** `twin_prior_differs_from_truth` is now `true`.

All four regenerated timelines pass the schema validator: 100 % of values tagged, 0 truth paths
outside the truth block, 0 context violations.

### 4.2 Commands whose output changes from now on

`pumpguard twin run`, `twin validate` and `twin evaluate` now use the independent prior by
default. Archived results produced earlier are **not** rerun and keep their numbers:

- `docs/results/twin-v0.6/fleet/` and `fleet-mismatched/`;
- `docs/results/phde/`;
- `docs/results/twin-v0.6/story/` (historical schema 1).

`docs/digital-twin.md` and `docs/phde.md` now say that these were produced with the oracle prior.

## 5. Phase A acceptance table

| Gate | Criterion (v06-phase-a.md section 5) | Status | Evidence |
|---|---|---|---|
| PA-G0 | Definition merged; A4 design in the register before any A4 code runs | **PASS** | Definition PR #35 merged 15:18Z (D-33). D-35 committed 18:35Z (PR #39), merged 19:02Z. Between those times only harness unit tests and the smoke run, on non-reserved seeds, ran. The registered run was at 21:30Z |
| PA-G1 | Schema validator 100 % tagged; byte-identical non-truth output with truth deleted or randomised; 0 truth fields outside the truth block; 0 import paths to truth; CI on Linux, Windows and macOS on `main` | **PASS** (closed by the owner 2026-12-11 23:00Z, D-39) | Validator on all committed timelines (also after A5 regeneration); truth-isolation and schema tests in CI; arm64 macOS on b27673d ([evidence](evidence/pa-g1-macos-validation-2026-12-11.md)); Intel probe recorded as partial |
| PA-G2 | Replay test: 0 differences with randomised truth (toggle off); limits panel in every view; 0 untagged numbers | **PASS** | `tests/e2e/viewer_replay.cjs` in CI on PR #38 and again on the regenerated timelines in this PR (local run and CI) |
| PA-G3 | A4 run once, from a clean recorded commit, after separate approval; all metrics for both priors with registered intervals; nothing changed after the run | **PASS**, with erratum D-38 (reporting counts only) | `docs/results/twin-v0.6/a4/`; D-37; independent recomputation |
| PA-G4 | Write-up merged; no test skipped or weakened; checker 99/99; v0.5 evidence unchanged | **PASS** on the merge of this PR (owner approval 2026-12-12 09:53Z, D-40) | Section 6.1 |

## 6. Integrity checks on this PR

- Full test suite: listed in the PR checklist.
- Viewer replay test on the regenerated timelines: listed in the PR checklist.
- Protocol checker: 99/99.
- No change to `docs/protocol/`, `docs/results/paderborn-real3-v0.5/`, `src/pumpguard/bandselect/`
  or `scripts/protocol/` since v0.5.0 (d5f8965).
- Tags unchanged: v0.5.0 → d5f8965, v0.5-g6-run → 5fc3f8d.
- A4 archive unchanged; its manifest hashes are checked by `tests/test_a4_archive.py`.

### 6.1 Final acceptance verification (2026-12-12, commit cbc806b)

| Check | Result | How |
|---|---|---|
| D-38 is a reporting-count erratum only | **PASS** | The fixed `summarise()` applied to the archived daily, assessment and well tables (no simulation, nothing written to the repository) changes exactly 24 count cells (eligible and missing days, fleet and bearing, M1/M2) to the values in A4 README section 2.2. The other 1,360 compared cells (values, intervals, M3, M4) match `a4_results.json` to its stored rounding |
| A4 not rerun; registered settings unchanged | **PASS** | Archive files last changed in the run commit 7fc10c6. Since b27673d, the only change in `a4.py` is the three-line counting fix; `a4_prior.py` is unchanged |
| Independent prior is the default; oracle only explicit | **PASS** | `test_independent_prior_is_the_default_and_oracle_only_explicit`; truth flag `twin_prior_differs_from_truth` is true in all four timelines |
| Four regenerated timelines: schema and truth isolation | **PASS** | Validator: 100 % tagged (31,924, 17,132, 13,858 and 20,420 values), 0 truth paths outside the truth block, 0 errors, 0 context violations. `test_truth_isolation.py` and `test_timeline_schema.py` pass. Viewer replay passes in CI |
| Test suite and checker | **PASS** | 544 passed; checker 99/99; ruff, format, mypy clean; CI green on Linux and Windows |
| No test removed, skipped or weakened | **PASS** | 391 test functions before, 393 after (2 added, 0 removed); skip/xfail markers 70 before and after. One assertion replaced: `TwinScenario().assumed_prior == FleetPrior()` asserted the old oracle default, which D-35 section 3.3 retires; the new test asserts the independent default, the explicit oracle path and the no-fallback error |
| Tags and frozen evidence | **PASS** | v0.5.0 → d5f8965, v0.5-g6-run → 5fc3f8d. No byte changed since d5f8965 in `docs/protocol/`, `docs/results/paderborn-real3-v0.5/`, `src/pumpguard/bandselect/`, `scripts/protocol/`; 5 recorded SHA-256 hashes in the v0.5 results recomputed equal |

## 7. Deviations in Phase A

Preparation deviations D1–D5 (A4 README section 4), D-36 (A4 started without waiting for
macOS), D-38 (count erratum). One sequencing deviation: D-35 section 3.3 asked for the default
switch "in the same PR as the result"; the owner asked for the results PR to be merged first
and A5 to follow. This PR makes the switch.

## 8. Limitations

- Synthetic wells only. Both engines know the simulator's well model and pump curve exactly.
- One independent prior, chosen procedurally by an author who could see the truth prior.
  Independence is procedural, not externally established.
- PHDE's wear estimate does not use the prior, so its prior sensitivity there is untested.
- The bearing scenario shows optimistic open-ended RUL intervals (coverage about 0.67 against
  0.80). This is not addressed in Phase A.
- Healthy and drift coverage says nothing about calibration.
- The independent prior is now the default because the registration says so whatever the
  numbers. It is not validated as a better description of any real fleet.

## 9. What comes next

With Phase A closed, a separate Phase B proposal
(physics-based ESP modelling and manufacturer-curve calibration) is prepared for approval. No
Phase B work starts before that approval.
