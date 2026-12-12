# v0.6 Phase B: physics-based ESP stage model and catalog calibration (definition)

Status: **accepted by the owner 2026-12-12 11:25Z** (definition v4), together with D-41 and
the generic registration [`v06-phase-b-g0a.md`](v06-phase-b-g0a.md). A confidentiality audit was
done: this text contains no source identity, no source URL and no number derived from a
restricted source. Those details are kept only in the private PB-G0b registration.

Phase A is closed (D-40, decided 2026-12-12 09:53Z, effective on the merge of PR #43). This
phase does not change any Phase A evidence, the default scenario, the committed timelines, the
estimator, the advisor or the tags.

## 0. Objective and what this is not

The objective is an original, physically defensible ESP stage model that can later be
calibrated to a published manufacturer catalog curve and checked by an independent
implementation.

It is **not** a manufacturer-certified replica, a field-validated industrial system, or
evidence of safe operation. Catalog curves describe an average stage in water at stated
conditions, not a tested unit. Agreement with a catalog curve is catalog consistency, not
physical validation. The affinity laws are implemented exactly as equations, but they only
approximate real equipment: Reynolds-number, clearance and efficiency scale effects are not
modelled.

## 1. Scope

| ID | Work item | Delivered | Status |
|---|---|---|---|
| B1 | Physics-based stage model | Head H(Q) and brake power P(Q) at a reference shaft speed. Efficiency is derived as η = ρgQH/P. Includes affinity scaling with a registered speed basis, n-stage scaling, density scaling, pressure rise and torque. SI units internally. Built by **extending** `PumpCurve`, `WellSystem` and `solve_operating_point`; no parallel physics engine | Generic part authorised by PB-G0a |
| B2 | Catalog calibration | Fit to digitised points of one licensed catalog curve | **Blocked** (rights) |
| B3 | Consistency properties | Analytical and grid checks over the applicable domain | Generic part authorised by PB-G0a |
| B4 | Operating domains | Domains and limits reported separately for each operating point | Synthetic-only part authorised by PB-G0a; manufacturer-dependent part blocked |
| B5 | Independent verification | A verifier that does not import `pumpguard` | Synthetic-only part authorised by PB-G0a; manufacturer-dependent part blocked |
| B6 | Uncertainty and limitations | Calibration uncertainty by registered Monte Carlo; limitations stated | Calibration part **blocked**; limitations always stated |

The calibrated pump, if it ever exists, enters the twin only as a separate named scenario. The
illustrative scenario remains the default. Any change of default needs its own decision.

## 2. Calibration source and rights

- One published manufacturer catalog curve was selected as the candidate (owner, 2026-12-12).
  Its identity, provenance, hash and discrepancy register are kept in a private registration
  (PB-G0b).
- The candidate document is copyright with all rights reserved, and the publisher's terms grant
  only a personal licence. Whether even private calibration is permitted is **NOT VERIFIED**.
  A permission request was sent to the rights holder on 2026-12-12.
- **Until written permission covers it**, all of the following stay blocked: manufacturer-derived
  calibration, further digitisation, PB-G0b, B2, PB-G2, PB-G3, and the manufacturer-dependent parts
  of B4, B5 and B6. Existing private material stays untouched and unused.
- **Anonymisation is not a substitute for permission.** No source document, digitised point,
  fitted coefficient or derived numerical example from the source is published without rights.
- **Reproducibility disclosure:** while calibration data are withheld, outside readers can
  reproduce the model code, the property tests, the verifier and the generic hand-calculated
  cases. They cannot reproduce calibration results.
- Openly licensed alternatives are being sought. Any adopted alternative needs its own
  registration.

## 3. Quantities and terms

- **Electrical frequency** f (Hz) and **shaft speed** N (rpm) are separate quantities. Every
  scaling records its basis: `rpm_ratio` (from stated speeds) or `frequency_ratio` (assumes N ∝ f,
  slip ignored).
- Catalog reference frequencies: 50 Hz and 60 Hz. A 40–70 Hz affinity-only extension is always
  labelled "unvalidated modelling range". It is not a verified or manufacturer-approved envelope.
- **Power terms are never mixed:**
  - hydraulic power ρgQH;
  - pump brake (shaft) power P;
  - motor rated mechanical output (nameplate, per scenario);
  - shaft torque T = P/ω, with ω = 2πN/60;
  - electrical input power, which is **out of scope**.
- **Pressure rise** Δp = ρgH is differential. It is not an absolute housing pressure. Housing
  pressure would be compared only against a rated working pressure. **Burst pressure is not a
  working-pressure limit.** Without a rated working pressure, compliance is reported as NOT
  VERIFIED.
- **Unknown limits stay unknown.** No limit is invented; a check without a source limit is NOT
  VERIFIED.

## 4. Known source discrepancies

The private registration records the candidate source's internal discrepancies. They concern
a power unit label, the speed basis of the second frequency, and the printed versus plotted BEP
head. All are preserved as printed and none is resolved without evidence. Their numbers are not
given here.

## 5. Physics requirements (all phases of B1/B3)

- Domain: extrapolation outside the registered flow domain, after speed normalisation, is
  rejected. "Outside the recommended range" is a reportable condition; "outside the model
  domain" means no value is produced.
- Operating points: a complete root search with explicit outcome categories (PB-G0a section 6).
  No intersection is inferred outside the model domain.
- Validity: 0 ≤ η < 1 (η = 0 only at Q = 0); P > 0; H > 0 over the domain; density, speed and
  frequency finite and > 0; stage count a positive integer. Checked analytically at critical
  points where possible, and on a grid.
- No unsupported monotonicity constraint. The existing `PumpCurve` monotonic check stays the
  default for existing curves; the relaxed behaviour is opt-in.

## 6. Operating domains (B4)

Each operating point is reported against each of these separately:
- the catalog or synthetic curve domain;
- the recommended flow range (standard and any special configurations, kept apart);
- the affinity-only extension;
- scenario mechanical limits;
- constraints that are unknown or unverified (NOT VERIFIED).

The envelope does not establish safe industrial operation.

## 7. Second-frequency comparison (PB-G3)

Both candidate curves have already been inspected, so the comparison is **not an unseen holdout**.
It is classified as **catalog consistency verification**, not independent physical validation.
Its method and PASS/FAIL rules are registered privately in PB-G0b before any execution. It runs
once, after separate owner approval. Every result is reported.

## 8. Uncertainty and limitations (B6)

Calibration uncertainty (digitisation and fitted parameters) is registered in PB-G0b. Model-form
uncertainty and real equipment variability are stated, not quantified. Bands are not field
prediction intervals.

Limitations stated in every report: viscosity, free gas, temperature, motor electrical
behaviour, manufacturing variation, and mechanical loading (thrust, vibration, shaft
deflection).

## 9. Gates

| Gate | Criterion | Who closes it |
|---|---|---|
| PB-G0a | Generic registration (`v06-phase-b-g0a.md`) and D-41, merged **in one PR with this definition**, before any Phase B code | Owner |
| PB-G0b | Private manufacturer-data registration, merged (public part only) after written permission; **BLOCKED** | Owner |
| PB-G1 | Generic B1 and B3, plus synthetic-only B4 and B5, implemented and passing on the PB-G0a curves. Existing tests unchanged. CI on Linux, Windows and **macOS on `main`**, with no extension of D-36 | Owner |
| PB-G2 | Calibration meets the registered tolerances. **BLOCKED** until PB-G0b | Owner |
| PB-G3 | Catalog consistency comparison, run once after separate approval. **BLOCKED** until PB-G0b | Owner |
| PB-G4 | Manufacturer-dependent B4, B5 and B6 complete. **BLOCKED** until PB-G0b | Owner |
| PB-G5 | Write-up merged; no test skipped or weakened; checker 99/99; v0.5 and Phase A evidence and both tags unchanged | Owner |

If no calibration source becomes usable, PB-G2 to PB-G4 are reported as BLOCKED. Closing Phase B
on the generic model alone would need a separate owner decision.

## 10. Out of scope

Electrical input power; viscosity; free gas; thermal models; cable, seal and protector;
manufacturing variation as a model; real field data; Paderborn and bearing-vibration work (a
separate workstream); new geometry, 3D or visualisation; PHDE, estimator or advisor changes;
default-scenario changes; rerunning A4; unrelated roadmap tasks.

## 11. Order of work

1. This definition, PB-G0a and D-41 are added in one registration PR.
2. Generic B1/B3 and synthetic-only B4/B5, developed and tested where no private file is
   available (PB-G0a section 9). Then PB-G1.
3. In parallel: wait for permission and look for open sources. Any calibration source needs its
   own merged registration before use.

Standing rules: nothing is tuned after it is seen; every result is reported; historical evidence
and both tags are not modified.
