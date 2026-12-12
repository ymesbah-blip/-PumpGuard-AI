# v0.6 Phase C, PC-G1: supplementary evidence for the targeted review

> **Synthetic only, development seeds only, evidence class E1.** This supplements and does not
> replace the original PC-G1 run at `77d17b8` ([`../pc-g1/README.md`](../pc-g1/README.md)),
> whose files and hashes are unchanged. No evaluation seed ID was generated and no evaluation
> key was used or requested.

Produced by `python scripts/phasec/pc_g1_supplementary.py` from commit `c75d4a6` (clean tree),
Python 3.13.18, NumPy 2.5.3, SciPy 1.18.1.

## 1. D-H2 F3 verification (review item 1)

The verifier now classifies D-H2 in 50-digit decimal arithmetic
(`decimal_leak_classify` in `scripts/phasec/verify_truthgen.py`):

- `empty_domain`: the delivered flow is negative even at Q_max, so no impeller flow is admissible.
- `no_root`: the domain [lo, Q_max] is nonempty, but G(lo) < 0 (the pump cannot lift at the smallest admissible flow) or G(Q_max) > 0 (the curve end is exceeded).
- `root_exists`: G(lo) ≥ 0 ≥ G(Q_max).
- `undecided`: the bounds straddle 0. This is never classed as F3.

The lower end lo is bracketed by decimal bisection. Each verdict is decided by bounds on G(lo),
using the monotonicity proved in registration §3.4, rather than by a rounded point.

**F3 versus N.** A generator F3 is a physical event only if the verifier confirms it
(`empty_domain` or `no_root` for D-H2, or the end check for D-H1 and D-H3). Otherwise
`truthgen.apply_f3_verification` turns it into outcome N. Such a well is excluded and counted,
and it is never an event or a well with no false alert. A solver failure during simulation is N
in every family (tested for D-H2 by forced non-convergence). No physical threshold or tolerance
was changed.

**Constructed known-answer cases** (`supplementary_summary.json`; also tests in
`tests/test_phasec_truthgen.py`):

| Case | Family | Expected | Generator | Verifier, 50 digits | Verifier, float bisection |
|---|---|---|---|---|---|
| Empty admissible domain (κ = 50) | D-H2 | empty_domain | no operating point | empty_domain | no operating point |
| Pump cannot lift at the smallest admissible flow | D-H2 | no_root | no operating point | no_root | no operating point |
| Interior root | D-H2 | root_exists | root | root_exists | root |
| Root 1e-7 (of the domain) inside the upper end | D-H2 | root_exists | root | root_exists | root |
| Root 1e-7 beyond the upper end | D-H2 | no_root | no operating point | no_root | no operating point |
| Root 1e-7 inside the lower end | D-H2 | root_exists | root | root_exists | root |
| Root below the lower end | D-H2 | no_root | no operating point | no_root | no operating point |
| Head factor 0.3 | D-H1/D-H3 | absence | no operating point | absence confirmed | — |
| Head factor 1.0 | D-H1/D-H3 | root | root | not confirmed (root) | — |

**Result:** 9 of 9 cases agree and match the expected answer. All three rules (confirmed F3
stays F3, unconfirmed F3 becomes N, no verdict becomes N) **PASS**. In the root cases the
generator's root matches the constructed one to a relative 1e-9.

## 2. Truth-randomisation coverage (review item 2)

**Field audit.** Every field of `WellRealisation` is classified, and a test checks that the
two sets are complete and disjoint.

| Held fixed (inputs, identifiers, public settings) | Randomised (hidden truth, event and outcome metadata) |
|---|---|
| `measurements`, `well_seed_id`, `stream_label`, `config`, `measure_until` | `cell`, `status`, `rejections`, `params`, `delta_ref`, `truth`, `event`, `numerical_failure` |

`randomised_truth` now replaces every hidden field, including `status` and
`numerical_failure`.

**Exact dynamic test inventory**

| Where | Pipelines | Base wells | Donors | Days |
|---|---|---|---|---|
| Original package (`77d17b8`) | A-def, A-match, A-0.5, A-2 | 6 per arm | 3 per base | 200 |
| This supplement | A-def, A-match, A-0.5, A-2 | 1 (P2 seed 3) | 3 (see below) | 200 |
| This supplement, positive controls | 1 leaky pipeline per hidden field (8) and the original leaky pipeline | 1 | 3 | 200 |
| CI tests | A-def and A-match: 1 base, 3 donors, 120 days. All 4 arms and 8 per-field controls: 1 base, the 3 extended donors, 120 days | | | |

The three extended donors are:
- P2 seed 4;
- W3 seed 9, with a rejected attempt 0 (another cell, with rejections);
- P2 seed 5 with a constructed numerical-failure outcome.

Each hidden field differs from the base in at least one donor. The other development wells
were **not** truth-randomised.

**Results:**
- All four legitimate arm pipelines are byte-identical across the donors.
- Every per-field positive control is **detected**: `cell`, `delta_ref`, `event`, `numerical_failure`, `params`, `rejections`, `status` and `truth`.
- The original positive control is still detected.

The isolation checks will be repeated when the final evaluation pipeline and exporters exist
(PC-G3 code).

## 3. Regression and verifier re-run

The generator outputs were not changed: the corrections added functions only.

- The full 850-well development export was regenerated from `c75d4a6`. Its decompressed bytes are identical to the original export: SHA-256 `0866e387…84e4` for both. The original `.gz` still hashes to `8bc2c15a…4fee`.
- The updated verifier, re-run on the original export, gives PASS: 850 wells, 6,832,991 checks, 0 failures.

## 4. Documentation corrections (review item 3)

These are in [`../pc-g1/README.md`](../pc-g1/README.md) and in
[`../../../research/v06-phase-c-errata.md`](../../../research/v06-phase-c-errata.md):

- **PHDE growth clip erratum (E-1)**, recorded separately. The frozen registration is unchanged, and there is no engine change.
- The **derived** clip indicator stays labelled as derived.
- **A-orc** is labelled a partial model oracle.
- The absence of F3 and F4 events in the development sample is reported as a **coverage limitation**.
- **W3:** 50 of 57 attempts were accepted, and 50 of 50 wells were generated. The formal decision is deferred to the PC-G2 freeze record, and the distributions are unchanged.
- **Verifier scope:** the verifier does not re-derive the supplied vibration calibration table.

## 5. Files

| File | SHA-256 |
|---|---|
| `supplementary_summary.json` | `91e08ec58b8b0129c6bb2a85819e5ca95712ef9d77ff9e8e620a8074c7b7bd3e` |
| `verifier_rerun_on_original_export.json` | `05016ec3864db69838e6ec95b70d09c372ed39175f37c1666564c2ca8c43a91c` |

## 6. Status

D-44 stays **Proposed**. PC-G1 closes only after owner acceptance, the merge, and Linux,
Windows and arm64 macOS CI on `main`. PC-G2 does not start before then. PC-G3 and PC-G4
remain unauthorised.

**Closure (2026-12-12):** PC-G1 closed under D-44 after owner acceptance, the merge of PR #49
(`33df99f`) and CI run 49016895932 passing on Linux, Windows and arm64 macOS.
