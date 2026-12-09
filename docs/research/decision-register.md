# Scientific decision register

One row per decision that shapes what PumpGuard-AI claims. Status values: **Decided** (in force),
**Pending** (needs the owner), **Open** (known unknown, does not block), **Proposed** (engineer's
recommendation, not yet accepted). Last update: 2026-12-09 (review findings D-19 to D-26 added as
proposals; evidence in [`review-findings-2026-12.md`](review-findings-2026-12.md)).

| ID | Decision | Status | Owner of the decision | Evidence or reason | Where recorded |
|---|---|---|---|---|---|
| D-01 | Primary evaluation is stratified group k-fold by bearing; a random segment split is never the primary result | Decided | Owner | v0.4 leakage experiment shows random splits inflate scores | `docs/benchmark-protocol.md`, `leakage_results.json` |
| D-02 | Paderborn data from the Zenodo mirror, treated as CC BY-NC 4.0; raw files stay outside Git | Decided | Owner | Mirror cannot relax the original licence; KA08 missing from the mirror | `docs/datasets/paderborn-kat.md`, PR #12 |
| D-03 | Historical result JSON files are never edited, including the `"0.3.0"` version label | Decided | Owner | Editing breaks the four evidence hashes | Amendment 2, section 2.1 |
| D-04 | v0.5 candidate set: 44 grid bands, 9 containing 16 kHz excluded, 35 eligible, D0 as control and fallback | Decided (review 2) | Owner | Inverter switching at 16 kHz, aliasing at fs = 64 kHz | Amendment 2, section 8 |
| D-05 | δ = 0.05 margin before leaving D0; δ = 0 reported as sensitivity only | Decided (U1) | Owner | Coarse inner scores with 12 training bearings | Amendment 2, section 9.2 |
| D-06 | Direct test of H1 is the class-stratified paired bearing bootstrap (S2, 10 000 replicates) | Decided (review 2) | Owner | Review 1 finding 4 | Amendment 2, section 10.2 |
| D-07 | S3 permutation count: **9 999** (p = (1 + k) / 10 000) | Decided 2026-11-22 | Owner | Monte Carlo SE ≈ 0.002 near p = 0.05 (≈ 0.007 with 1 000); ≈ 83 min of compute, once | Amendment 2, sections 10.2, 12, 15 (D-perm), 18; config |
| D-08 | H1 supported only if P1, P3 and P2 hold; R1 needed for a reproducible-band claim | Decided 2026-11-22 (owner sign-off) | Owner | Section 10.3 | Amendment 2, sections 10.3 and 16 |
| D-09 | G3 reference is 0.4685836297141851 within 1e-9, plus the five v0.4 outer folds | Decided 2026-11-22 (Draft 5 approved) | Owner | Value read from `benchmark_results.json`; folds recomputed from stored labels | Amendment 2, section 13; config `gates.G3` |
| D-10 | Freeze only after PR #12 is merged (G0 a′) | Decided and done 2026-11-22 (merge `0ca01b4`, then freeze) | Owner | Frozen protocol must point at evidence on `main` | Amendment 2, section 13 |
| D-11 | Acquisition-system anti-alias filter is not documented (U8) | Open | — | Only the 30 kHz charge-amplifier low-pass is documented | Amendment 2, sections 5, 6, 15 |
| D-12 | Harmonic proximity (BPFO/BPFI near 3× and 5× f_r at 900 rpm) handled by a separate amendment 3 | Decided (U7) | Owner | 0.81 Hz separation at 1 s segments | Amendment 2, section 15 |
| D-13 | Running G2 and G3 on the real files (no V1 outcome) needs explicit approval | Proposed | Owner | Real-data access rule | Roadmap week 5 |
| D-14 | The confirmatory real-data run (G6) needs explicit approval and runs once | Decided (master instructions) | Owner | Pre-registration | Amendment 2, section 13; roadmap week 6 |
| D-15 | Add a NOTICE stating that derived results and figures come from CC BY-NC 4.0 data | Proposed | Owner | MIT covers code only | PR #12 review |
| D-16 | Publish branch `docs/amendment-2-v0.5` | Approved 2026-11-22 | Owner | Public upload needs approval | This session |
| D-17 | Draft 5 Markdown and config approved; freeze authorized once PR #12 is merged and G0 passes | Decided 2026-11-22; **frozen** the same day | Owner | Freeze-readiness report | Amendment 2, section 16; `CHANGELOG.md`; `amendment-v0.5-freeze-record.json` |
| D-18 | Follow-ups F1–F4 (download script) and the data NOTICE are documented in the PR #12 review comment; creating GitHub issues for them was not in the approved list | Open | Owner | PR #12 review | PR #12 comment |
| D-19 | K001–K003 high kurtosis (reported, 15–17 vs ≤ 10 for damaged): keep all bearings and labels; note in the v0.5 report that V2's label-free band can be influenced by impulsive healthy bearings; after G6, descriptive check of fact-sheet run-in data and re-derived per-bearing kurtosis | Proposed | Owner | Kurtosis values reported in the v0.4 README, not re-derived (feature table not committed); per-bearing accuracies verified in `benchmark_results.json`; causes are hypotheses | `review-findings-2026-12.md` §1 |
| D-20 | 900 rpm degradation: verified and specific to threshold rules (envelope 0.469, logistic regression 0.753); already the subject of amendment 2; no new work before G6 | Proposed | Owner | `benchmark_results.json` `per_condition` | `review-findings-2026-12.md` §2; amendment 2 §2 |
| D-21 | Measured-speed feature extraction is already implemented (per-file median of the `speed` channel, all `real3` files); no change before G6; per-file speed min/max in provenance afterwards | Proposed | Owner | `paderborn.py` `read_measurement`; provenance `speed_notes` empty | `review-findings-2026-12.md` §3 |
| D-22 | Order tracking: no Paderborn amendment (speed spread shifts BPFO/BPFI by ≤ 0.16 Hz against 1 Hz bins; does not address the U7 harmonic proximity); keep as a requirement for variable-speed pumps and ESPs | Proposed | Owner | Computation from geometry and recorded speed spreads | `review-findings-2026-12.md` §4 |
| D-23 | KI04/KI14 multiple damage: keep `inner` labels; flag both in per-bearing tables; any tolerant scoring only pre-registered and reported beside the primary result | Proposed | Owner | Fact sheets; KI16 (single damage) is diagnosed worse than KI04, so multiple damage does not explain the confusion alone | `review-findings-2026-12.md` §5; amendment 2 §15 item 6 |
| D-24 | U8 (extends D-11): owner asks the KAt authors for the acquisition anti-alias filter; after G6, label-free check of spectral roll-off between 25 and 32 kHz; frozen 16 kHz exclusion unchanged | Proposed | Owner | Gap verified in amendment 2 §§5, 6, 15; no public source found 2026-12-09 | `review-findings-2026-12.md` §6 |
| D-25 | Cross-platform Python downloader `pumpguard paderborn fetch` (resume, size + MD5, SHA-256 = follow-up F1); extraction (F2) stays open | Proposed (implemented on branch `claude/project-thread-cjtw81`, not merged) | Owner | 10 offline tests; live download not verified (network policy) | `review-findings-2026-12.md` §7; CHANGELOG |
| D-26 | `artificial_to_real`: run only under its own pre-registered amendment after the v0.5 report; it must fix the KA08 gap (12 downloadable archives), the K001–K003 / K004–K006 healthy split, metric and decision rule first | Proposed | Owner | Task definition in `pumpguard.datasets.paderborn.TASKS`; no result in `docs/results/` | `review-findings-2026-12.md` §9 |
