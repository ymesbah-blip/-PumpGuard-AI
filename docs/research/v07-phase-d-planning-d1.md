# v0.7 Phase D: D1 development-only planning study (for PD-G0b review)

Status: **PD-G0b not passed** (owner independent review 2026-12-19 20:08Z accepted these negative development-planning results; both D1 and D2 archived without retuning, rerunning or loosening any margin). Synthetic, development wells only (E1/E2). No
KEY-D, reserved evaluation well, registered evaluation or default change. Not evidence about
real pumps.

## 1. What ran

| Step | Detail |
|---|---|
| Code | Freeze 1b `cf14bd1` (hashes in [`../results/phase-d/freeze1/freeze1b-hashes.json`](../results/phase-d/freeze1/freeze1b-hashes.json), recorded before any planning well). Run from a clean checkout of `4b917ca` (same code plus the hash record). |
| Scope | D1 only (owner decision 2026-12-19); D2 returns to definition. |
| Wells | Development entropy: R0 2000–2299, B2 2300–2499, B3 2500–2649; all 650 valid; arms BASE and D1-C. P2 and N2 (2650–2999) not generated. |
| Benchmark | First 10 wells per cell. Projected planning cost **1.09 CPU-h** (ceiling 24). Registered decision (B = 20,000, n = 400): 1.0 CPU-s. |
| Study | Grid n_D1 ∈ {100, 200, 300, 400, 600, 800}, R = 1,000 replicates, B = 2,000, the complete §7–§9 D1 decision. Actual cost 0.27 CPU-h, 5 min wall on 4 cores. |
| Outputs | [`../results/phase-d/planning-d1/`](../results/phase-d/planning-d1/). Raw records are kept outside the repository (12 files, SHA-256 list). |

## 2. Scenario targets (§10.4)

Every transformation was checked against its target on the full planning block.

| Scenario | Cell | Target | Status | Observed (A0) value of the statistic |
|---|---|---|---|---|
| A1-D1 | B2 | Δ finite coverage +0.15 | **infeasible** | +0.553 (already above the target; π would be < 0) |
| T1-D1 / T2 | B2 | +0.10 (margin) | **infeasible** | +0.553 |
| U4 | R0 / B3 | width ratio 1.4 | **infeasible** | 1.82 / 1.97 (already above; r would be < 1) |
| U5 | R0 / B3 | IS ratio − 1 = +0.10 | **infeasible** | +0.85 / +0.84 |
| U6 | R0 / B2 / B3 | availability −0.03 | attained | −0.0300 / −0.0302 / −0.0298 |

These scenarios are infeasible because the observed contrasts are already past their targets,
not because a solver failed.

## 3. Operating characteristics

| Scenario | Every n_D1 (100 to 800) |
|---|---|
| A0 (as observed) | estimated P(rejected) = 1.000 (1,000 of 1,000 replicates; one-sided 95 % Clopper–Pearson lower bound 0.997). This holds for B2-conditional, for B2 and BH in the Holm proxy, and for P(any accepted) = 0.000 |
| U6 | estimated P(rejected) = 1.000 (1,000 of 1,000) |
| A1-D1, T1-D1, T2, U4, U5 | infeasible, not simulated |

These probabilities are **empirical estimates from the planning simulations**: replicates
resample the 650 development planning wells. They are not a statement about the reserved
evaluation data, which do not exist, and not a certainty about any future evaluation. The
BH figures use the unverified B2 proxy (§10.7).

**Checks that could not be computed (recorded explicitly):**

- **Power** for the D1 primary (P(accepted | A1-D1)) is **unavailable**: A1-D1 is infeasible
  because the observed B2 contrast (+0.553) already exceeds the +0.15 target.
- The **type-I check** (§10.5, T1-D1 and T2) is **unavailable**: T1-D1 is infeasible for the
  same reason, so the planned P(accepted) ≤ α_adj + 2 MC-SE comparison was not made.
- **Rejection power** under U4 and U5 is **unavailable**: the observed width ratios and
  interval-score ratios already exceed those scenarios' targets.
- BH power is unavailable empirically in any case (§10.7).
- **Allocation (§10.6):** **no n_D1 qualifies**, because A1-D1 is infeasible.

## 4. Why D1 is rejected (observed point values on the planning blocks)

| Statistic (D1-C − BASE unless stated) | R0 | B2 | B3 | Guard |
|---|---|---|---|---|
| Δ finite coverage | −0.180 | **+0.553** | −0.143 | R0, B3: ≥ −0.03 |
| Interval score, ratio − 1 | +0.851 | −0.322 | +0.837 | ≤ +0.05 |
| Median relative finite width | 1.82 | 1.82 | 1.97 | ≤ 1.25 |
| D1-C finite coverage (absolute) | 0.672 | 0.645 | 0.711 | target 0.70–0.90 |
| Δ open coverage | −0.002 | +0.008 | −0.002 | ≥ −0.03 |
| Δ finite share / Δ availability | +0.004 / 0 | +0.011 / 0 | +0.003 / 0 | ≥ −0.03 / ≥ −0.01 |

- **B2.** D1 behaves as intended. Finite coverage rises by 0.55 and the
  interval score improves by 32 %. Its F-pow form matches B2's degradation family.
- **R0 and B3.** D1 makes intervals about 1.8–2.0 times wider and
  scores worse (+84–85 %), yet covers less (−0.14 to −0.18). That points to misplaced, not
  merely wider, intervals.
- The width guard fails in **all three** cells, B2 included.

So, in the planning simulations, D1 as frozen fails several guards decisively at every sample
size, and no tuning was done.

## 5. Implications for PD-G0b (owner decisions)

1. **D1 as frozen is not a viable evaluation candidate.** A registered run would almost surely
   return "rejected" (a planning estimate, not a certainty). It would cost a key and reserved wells to confirm what development
   wells already show.
2. **Any D1 redesign is a new freeze.** For example: weighting forms by out-of-family fit,
   shrinking toward BASE when the forms disagree, or capping widths. It would be designed on
   development wells 0–999 only, never on these planning wells (now used), and would need a
   new planning block.
3. **Power for B2 cannot be estimated** under the registered A1-D1 transformation, because the
   observed effect exceeds the beneficial target. If a future D1 passed its guards, the
   A1 definition would need restating, for example as a scaled observed effect.
4. KEY-D and the reserved evaluation wells stay ungenerated.

## 6. Implementation deviation: interval quantiles

Registration v3.1 §4.5 item 4 says the D1 outputs use the advisor's `np.percentile`
convention (linear interpolation, RUL_INTERVAL = 0.80) for q10/q90. The D1-C advisor outputs
do use it, because they run through the advisor's own code path. The **scored** q10/q90 in the
planning records (`records.arm_primitives`) instead use Phase C's order statistics of the 300
particle fail days (`interval_from_particles`: the ⌈0.1n⌉-th and ⌈0.9n⌉-th smallest), which
is the PC-G3/PC-G4 scoring convention. This is Freeze 1 choice 1 in
[`v07-phase-d-freeze1.md`](v07-phase-d-freeze1.md) §3. It was fixed before any planning well
and is applied identically to both arms.

Its effect on these results was **not quantified**. The two conventions differ by at most
the gap between adjacent particle fail days at each quantile. It is recorded as an
implementation deviation from the registration (decision register D-61) and applies to any
reuse of this code.

## 7. Archive

- The raw planning archive (the 650 planning records, the 30 benchmark records also
  kept as their own files, manifests and outputs) is kept outside the repository. It has a 12-entry SHA-256 manifest, whose own
  SHA-256 is `38db7913…c6a8`; the full list is in
  [`../results/phase-d/planning-d1/archive_SHA256SUMS.txt`](../results/phase-d/planning-d1/archive_SHA256SUMS.txt).
- It was verified on 2026-12-19 (all 12 OK). The record files also match the SHA-256 values
  in their own manifests (commit `4b917ca`), and the repository copies of the outputs match
  the archive.
- The storage mount does not keep read-only file modes (as noted in D-51), so preservation
  relies on the manifest.
