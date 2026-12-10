# Roadmap

Each milestone ends with something reproducible: code, tests, and a short write-up of what
was learned **and what was not shown**.

## ✅ v0.2: Solid foundation
Installable package, CLI, frequency-domain and envelope features, bearing kinematics, richer
synthetic conditions, leakage-aware dataset builder, CI, community files.

## ✅ v0.3: Local data integration code (not experimentally validated)
- Paderborn KAt loader for local files (no redistribution), dataset card, provenance validation.
- Leakage-safe benchmark of transparent baselines with group-bootstrap intervals and a
  pre-registered protocol.
- Pump/ESP hydraulics: operating point as pump ∩ system curve, orders vs sensor observability,
  typed SCADA loader with time-block splits, lab rig plan.
- **Still open:** first run on the real files (confirm units, channel names, durations), then
  publish `report.md` for `real3` and `artificial_to_real`. Notebook comparing synthetic and
  measured feature behaviour. Fit a `PumpCurve` from real catalog points and validate
  `solve_operating_point` against a measured well test.

## ✅ v0.4: Learned models and honest evaluation (research preview)
- ✅ Optional `[ml]` extra (scikit-learn).
- ✅ Learned models (logistic regression, random forest) on the same transparent features, judged
  against the v0.3 baselines under the unchanged protocol (amendment 1: fixed hyperparameters,
  decision rule against every baseline).
- ✅ Experiment: the same model evaluated with a random split vs a group split
  (`pumpguard leakage`, [write-up](docs/leakage-experiment.md), synthetic result).
- ✅ Run both on the real Paderborn `real3` table and publish the reports
  ([results](docs/results/paderborn-real3/README.md)). Still open: `artificial_to_real`.
- Nested group cross-validation, if tuning is ever needed (inside training folds only).
- Second dataset with a different rig, to test whether conclusions transfer.

## v0.5: Robustness and explainability
- Sensitivity to noise, speed variation and severity (severity sweeps are already
  supported by the generator).
- Kurtogram / spectral-kurtosis band selection for envelope analysis.
- ✅ Training-only demodulation band selection at 900 rpm on Paderborn `real3`, pre-registered as
  [amendment 2](docs/protocol/amendment-v0.5-demodulation-band-selection.md) (G2 criteria:
  amendment 2.1). Run once (G6, 2026-12-10): **H1 not supported** (ΔBA +0.059, 95 % [−0.033,
  +0.173], p = 0.20; sensitivity 0.28 vs 0.12 at specificity 0.89 vs 0.93; no arm reached a usable
  operating point at 900 rpm, a judgment). Independently reviewed twice on 2026-12-10.
  [Results and limitations](docs/results/paderborn-real3-v0.5/README.md). Prepared for release v0.5.0.
- Next on the real-data bearing track (kept in parallel with v0.6, not displaced by it):
  amendment 3, shaft-harmonic proximity at 900 rpm (U7: longer records, narrower peak windows),
  starting from the §9.4 diagnostic; close U5 (sensor response) and U8 (anti-alias filter).
- Compare model attributions with physically expected features (e.g. BPFI ratio for an
  inner-race fault).
- Model card for every published baseline.

## 🚧 v0.6: Digital-twin prototype (research preview, synthetic)
- ✅ ESP plant: stage wear and bearing damage over time on the v0.3 operating-point model,
  noisy daily sensors, injectable sensor drift ([docs](docs/digital-twin.md)).
- ✅ Kalman filter (wear) and extended Kalman filter (bearing damage) with uncertainty.
- ✅ Analytic-redundancy checks against the well model; drifting gauge / flowmeter isolation.
- ✅ Renewal-reward workover advisor; approval log with name and time.
- ✅ Fleet comparison against fixed schedules and run-to-failure, paired, with intervals; a
  mismatched-prior robustness check.
- ✅ Three.js 3D viewer of the wellsite and the ESP string (`web/`).
- ✅ PHDE condition engine: measured head deficit and robust trend (SWI), multi-feature
  bearing damage (BDI), Pump Health Index with the limiting assembly, missing-data states,
  remaining life with intervals, evidence-linked sensor-check and hydraulic-inspection
  recommendations; Kalman kept as a benchmark ([docs](docs/phde.md)).
- ✅ Reproducible PHDE-vs-Kalman validation on reserved seeds (wear, bearing, healthy, gauge drift).
- ✅ Per-component evidence in the 3D viewer, synced to the playback day; end-to-end replay test.
- Show that a hydraulic inspection pays for itself: it cannot in an exact simulator, so this needs
  model mismatch (gas, viscosity, curve error) or real data.
- RUL interval calibration for bearings (76 % coverage for a nominal 80 %).
- Model-mismatch tests: wrong productivity index, reservoir depletion, mis-fitted pump curve.
- VSD speed as a decision (slow down to protect a failing bearing or to stretch a worn pump).
- What-if scenarios: sand events, power-price or oil-price changes.
- Validation on real ESP historian data from an operating well.

## v1.0: Stable API
- Documented, versioned public API with deprecation policy.
- Documentation site (MkDocs) with tutorials.
- Engineering validation report against measured data, including limitations.

## Good first issues

- Add a bearing preset with a cited source (e.g. a 6203 or 6305 bearing).
- Add `--waveform-seconds` to `pumpguard demo`.
- Add a `misalignment` example figure to the docs.
- Add an `rms_velocity` feature (integrate acceleration to velocity in the frequency domain,
  10–1000 Hz band) with an analytic test.
- Translate the README quick start into Arabic or French (`docs/i18n/`).
