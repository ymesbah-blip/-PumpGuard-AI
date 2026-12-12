# v0.6 Phase C: robustness, identifiability and uncertainty of the synthetic ESP twin (definition v2)

> Concise public specification. The registration
> ([`v06-phase-c-registration.md`](v06-phase-c-registration.md)) holds every equation, cell,
> seed, metric and decision rule.

**Status:** Decided (D-43, 2026-12-12). PC-G0 closes when this document and the registration merge.
**Baseline:** PB-G1 closed (D-42, `f5cc03f`); Phase A closed (D-40).
**Phase B:** stays open. PB-G0b, PB-G2, PB-G3 and manufacturer-dependent PB-G4 are BLOCKED, and
PB-G5 is deferred.

## 0. Objective and what this is not

Phase C studies how the twin's condition estimates and remaining-life (RUL) predictions behave
when the simulated well is **not** the model the engines assume. Until now, the simulator and
the engines shared the same pump curve, well model and degradation laws.

Phase C is synthetic. Its conclusions hold only for the registered truth families, sensor models
and evaluation design. It is **not** evidence about:
- real ESP diagnostic accuracy;
- field reliability;
- safe industrial operation.

## 1. Evidence classes

Every Phase C result carries one of these labels.

| Class | Meaning | Phase C |
|---|---|---|
| E1 | Mathematical and numerical verification | In scope |
| E2 | Synthetic experimental evidence | In scope |
| E3 | Manufacturer catalog calibration | BLOCKED |
| E4 | Real-world experimental validation | Out of scope |

## 2. Workstreams

| # | Workstream | Output class |
|---|---|---|
| CW1 | Physically consistent model mismatch (pump, well, fluid), with valid power and efficiency over the whole domain | E1 generator checks, E2 experiments |
| CW2 | Hydraulic and mechanical degradation families (three each) | E1, E2 |
| CW3 | Observability and identifiability (local, structural, practical) | E1, E2 |
| CW4 | PHDE and Kalman robustness: frozen engines first, then registered opt-in candidates | E2 |
| CW5 | RUL and uncertainty calibration with censoring-aware scoring | E2 |
| CW6 | Synthetic truth generated separately from the engines, with no oracle leakage | E1 |

## 3. Fixed rules

1. **Truth stays out of the engines.** The truth generator is separate from the engines, the
   advisor and the exporters. Engines see only measurements, registered known controls and
   permitted commissioning observations. Oracle inputs are used only in labelled research arms.
2. **Seeds and datasets are separated.**
   - Development seeds: 0–999.
   - Frozen-engine evaluation (PC-G3): 30000–34999.
   - Candidate evaluation (PC-G4): 35000–39999. These are new wells, never PC-G3 wells.
   - Each evaluation uses its own owner-held key, KEY-G3 or KEY-G4, committed by SHA-256 before
     the PC-G0 merge.
   - Evaluation realisations are not generated or inspected before the key is released and the
     run is approved.
   - The keys protect against inspecting evaluation realisations. They do not make
     population-level choices independent of the generator's author.
3. **Comparisons are paired within each evaluation.**
   - Arms that differ only in what the engine is given (engine type, prior, candidate) use the
     identical wells and measurements.
   - Comparisons involving a different physical control schedule are labelled
     common-random-number comparisons, not measurement-identical ones.
4. **Each evaluation runs once.**
   - PC-G3 and PC-G4 each need a separate owner execution approval.
   - Every result is reported.
   - Nothing is tuned on evaluation data.
5. **Defaults are unchanged.**
   - Engine and advisor changes are opt-in options. Changing a default needs a separate owner
     decision.
   - The default scenario, committed timelines, all historical evidence and both tags stay
     unchanged.
   - `bandselect/` and the frozen protocol scripts are not touched.
6. **CI.** Linux, Windows and arm64 macOS CI must pass on `main` for every gate. D-36 is not
   extended.
7. **Excluded:** manufacturer data, new geometry, 3D or viewer features, real-data claims, free
   gas, viscosity, thermal and motor-electrical models.

## 4. Gates

| Gate | Criterion | Closed by |
|---|---|---|
| PC-G0 | This definition, the registration (`v06-phase-c-registration.md`) and D-43 merged before any Phase C code | Owner |
| PC-G1 | Truth generator. Physics-consistency checks, isolation and leakage tests (including deliberate positive leakage controls) and byte-identity of defaults and history all pass. Independent verifier agrees. 3-OS CI on `main`. | Owner |
| PC-G2 | Identifiability analysis, with two independent derivative implementations. Precision report and development freeze record (durations and horizons chosen on development seeds only) merged before PC-G3 approval. | Owner |
| PC-G3 | Frozen-engine evaluation, run once after approval. Complete results package with independent recomputation. | Owner |
| PC-G4 | Candidate registration addendum merged; candidates frozen; one approved evaluation batch on new wells, with the frozen baseline in the same batch. | Owner |
| PC-G5 | RUL and uncertainty calibration assessment from the PC-G3 and PC-G4 outputs | Owner |
| PC-G6 | Final report with evidence labels, deviations and limitations. Tests not weakened. History and tags unchanged. 3-OS CI. | Owner |

**Validity versus outcome.** A gate is passed by a valid, fully reported experiment, not by
favourable results. Confirmatory support for a hypothesis is reported separately from gate
completion. Unsupported hypotheses and rejected candidates are results.

## 5. Order of work

PC-G0 → PC-G1 → PC-G2 → PC-G3 → PC-G4 → PC-G5 → PC-G6.

No Phase C implementation starts before PC-G0 is merged.
