# v0.7 Phase D: harness hardening (R-2)

> **Status: development tooling, 2026-12-22.** Roadmap item R-2 from the Phase D closure
> ([`v07-phase-d-report.md`](v07-phase-d-report.md), D-64 Decided). Existing development
> fixture wells only (IDs 102 R0 and 101 P2, already used by earlier Phase D tests and the
> D-63 diagnosis). No new experiment, well, key, rerun, retuning or default change. Nothing in
> any engine, option, evaluator, decision rule or registered guard changes.

## What was added

`pumpguard.phased.readiness` (opt-in diagnostics; tests in `tests/test_phased_readiness.py`):

| Lesson | Function | What it reports |
|---|---|---|
| L3 dry-run summaries | `dry_run_summary(out)` | Sensor-flag days and first flag day, credible days (in total, share, and from the first flag on), alert days, missing wear days, available assessments; for D2A the identified days and fallback reasons |
| L1 consumer-level checks | `compare_consumers(a, b)` | Two runs of one well compared at every consumer: wear level, wear SD, sensor flag, credibility, alert, bearing and each advisor output (identity, number of differing days, first differing day, largest numeric difference) |
| L2 BASE invariance | `base_invariance(measurements, prior, speeds=…, reference=…)` | BASE on the input path an option run would use against BASE on a reference input, consumer by consumer, with both dry-run summaries |
| L4 guard informativeness | `guard_informativeness(arm_a, arm_b)` | A descriptive label (`no_events`, `no_discordance`, `discordant`) with the paired counts. It is reported next to the registered guard outcome and never replaces it; zero discordance alone does not invalidate a non-inferiority result |
| L5 path-consistent fixtures | `dh1_wear_path(z, rate)`, `path_window(path, end, length)` | Fixture wear from the generator's D-H1 law (tested equal to the generator's truth path on well 102), and windows taken from the path itself without shifting or clipping |
| L7b numerical stability | `threshold_stability(statistic, x, threshold)` | The statistic under rounding-level relative input noise (default 1e-13, 30 trials): min, median, max, pass count, and `knife_edge` when a pass coexists with a failure or an evaluation error |

### Input rules (added 2026-12-23 after the engineering review)

A diagnostic must not pass because it had nothing to check. No registered threshold, guard or
archived result changes. The committed dry run predates the `attempts` and `nonfinite` counts.

- `base_invariance` accepts `option=None` and passes it explicitly to both arms. Any other option,
  and `d1_variant`, raises `ValueError` before either arm runs.
- `threshold_stability` counts a NaN or infinite statistic, and an overflow, as a **failed
  evaluation**: it can never pass. `attempts = evaluations + errors`, and `nonfinite` is the part
  of `errors` that returned NaN or an infinity. An empty, non-finite or all-zero `x`, a non-finite
  threshold, a `rel` below machine epsilon and `trials < 1` raise `ValueError`. If `errors` is not
  0, a false `knife_edge` does not show stability; read the error count first.
- Every yes/no value (credibility, sensor flag, alert, advisor availability, D2A identification,
  the result of the `passes` function) must be True, False, 1 or 0. Anything else, such as NaN,
  `None` or the text `"False"`, raises `ValueError`, because Python reads NaN and any non-empty
  text as true.
- `guard_informativeness` refuses undefined events (`None`, NaN) and empty arms. Before, a NaN
  counted as an event and `None` as no event.
- `dry_run_summary` counts a NaN or infinite wear level as missing. `compare_consumers` refuses
  runs without days.
- `path_window` returns a copy, and `threshold_stability` protects the caller's array.
- `readiness_dry_run.py` refuses to write over an existing file, also when another process creates
  that file while the diagnostics are running.

## Dry run on the fixture wells

`scripts/phased/readiness_dry_run.py` → [`../results/phase-d/r2-readiness/dry_run.json`](../results/phase-d/r2-readiness/dry_run.json)
(SHA-256 `6bd1bc4c…bb2e`, Linux, Python 3.13).

| Check | R0 well 102 | P2 well 101 |
|---|---|---|
| BASE at constant speed | 0 flag days; 400 of 400 days credible; first alert day 153 | 0 flag days; 400 of 400 credible; first alert day 63 |
| BASE invariance (D4 well with P-2(a) against constant speed) | **Not invariant.** First flag day 5; 2 credible days, none from the first flag on; no alert | **Not invariant.** First flag day 8; 4 credible days, none from the first flag on; no alert |
| D2A on the D4 well | 365 identified days; fallback: commissioning 29, window 6 | 365 identified days; fallback: commissioning 29, window 6 |
| IC-2 gradient norm under 1e-13 flow perturbations (threshold 1e-6) | 9.8e-13 to 1.2e-6; 29 of 31 pass; **knife-edge** | 1.0e-12 to 8.2e-9; 31 of 31 pass |

Readings:
- Had these checks been readiness items, the D-63 setup defect would have shown before the
  freeze: BASE was not invariant and no day was credible after the first flag.
- IC-2's numerical spread covers several orders of magnitude on both wells. Where the 1e-6
  threshold falls in it depends on the platform (one CI platform failed IC-2 on well 102
  unperturbed). The JSON values are from one machine and are not expected to match others bit
  for bit; the tests assert only the spread, not the pass count.

## Proposed use (for a future definition; nothing authorised)

A future readiness package would include, on already-used fixture wells:
1. a BASE-invariance result for every option that changes BASE's input, with any difference
   quantified and accepted before freeze;
2. a consumer comparison for every input transformation;
3. dry-run summaries for every arm;
4. a guard-informativeness label next to every registered guard outcome;
5. path-consistent E1 fixtures;
6. a threshold-stability result for every numerical acceptance threshold.
