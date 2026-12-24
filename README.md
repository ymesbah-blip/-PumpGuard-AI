# PumpGuard AI

**An open-source, educational toolkit for centrifugal-pump vibration monitoring: transparent
synthetic signals, physically meaningful features, and leakage-aware data tools, built as a
reproducible foundation for predictive-maintenance and digital-twin research.**

![Python](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-pre--alpha-orange)
![Typed](https://img.shields.io/badge/typing-mypy%20strict-informational)

> **Status:** early research prototype. PumpGuard AI does **not** diagnose real equipment and
> is not intended for operational or safety decisions. All bundled signals are **synthetic**.

![Overview of a synthetic inner-race defect: waveform, spectrum and envelope spectrum](docs/images/bearing_inner_overview.png)

*Synthetic inner-race defect. The envelope spectrum (bottom) peaks at BPFI with ±1x sidebands,
the classic signature of a defect rotating through the load zone.*

## What's included

- **Synthetic generator** with six conditions (`healthy`, `imbalance`, `misalignment`,
  `bearing_outer`, `bearing_inner`, `cavitation_like`), a vane-pass tone, adjustable severity,
  noise, speed, vane count, resonance and slip. Fully seeded and documented in
  [docs/synthetic-model.md](docs/synthetic-model.md).
- **Bearing kinematics:** BPFO, BPFI, FTF and BSF from geometry (6205 preset included).
- **Features:**
  - *time domain:* RMS, peak, crest factor, kurtosis, skewness, shape/impulse/clearance factors;
  - *frequency domain:* 1x/2x/3x and vane-pass amplitudes, spectral centroid, high-frequency
    energy ratio;
  - *envelope analysis:* peak ratios at BPFO and BPFI.
- **Leakage-aware datasets:** labelled feature tables built from "virtual machines", plus a
  group-based train/test split.
- **Works on your own data:** analyse any `time_s, vibration` CSV from the command line.
- **Real measurements, opt-in (v0.3):** loader for the Paderborn KAt bearing dataset (files you
  download yourself; never bundled), validated provenance records, and a leakage-safe benchmark
  of transparent baselines with bearing-level confidence intervals.
- **Pump hydraulics and ESP operating point (v0.3):** SI unit conversions, typed operating
  point, multistage pump curve with affinity laws, well system curve (IPR + lift + friction),
  operating point as the intersection of the two, shaft and vane-pass orders kept separate from
  sensor observability checks, and a typed SCADA loader with time-block splits.
- **Learned models and a leakage experiment (v0.4 research preview, optional `[ml]` extra):** logistic
  regression and a random forest with fixed hyperparameters, judged against the baselines on the
  same folds with a pre-registered decision rule, plus an experiment that measures how much a
  random segment split overstates the group-split score.
- **ESP digital twin (v0.6 research preview, synthetic):** Kalman filters estimate stage wear
  and bearing damage from daily rate, pressures and vibration; the well model catches a drifting
  gauge or flowmeter; an advisor works out when a workover pays for itself; every recommendation
  waits for an operator's approval, logged with a name and a time. A Three.js viewer in
  [`web/`](web/) replays the year in 3D. Details: [docs/digital-twin.md](docs/digital-twin.md).
- **Provenance:** every synthetic file gets a JSON sidecar with `"synthetic": true` and the full
  generator configuration.
- **Engineering hygiene:** automated tests (analytic checks, not just smoke tests), CI on
  Linux and Windows for Python 3.10–3.13 (macOS NOT VERIFIED for the current version; D-47), ruff, strict mypy, pre-commit.

## Quick start

```bash
git clone https://github.com/ymesbah-blip/PumpGuard-AI.git pumpguard-ai
cd pumpguard-ai
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e .            # core; add ".[ml]" for the learned models (scikit-learn)
pumpguard demo --condition bearing_outer
```

This prints the features and writes `outputs/bearing_outer_signal.{csv,json,png}`. The
older form `python -m pumpguard.demo --condition healthy` still works.

## Command line

```bash
pumpguard demo --condition misalignment --rpm 2950 --severity 0.7 --seed 1
pumpguard features path/to/recording.csv --rpm 1480 --bearing 6205   # your own data
pumpguard dataset --machines 4 --segments 5 --out outputs/features.csv
pumpguard bearing --rpm 1800                                         # BPFO, BPFI, FTF, BSF
pumpguard bearing --rpm 1800 --n-elements 8 --ball-mm 7.1 --pitch-mm 33.5
pumpguard benchmark --synthetic                                      # pipeline dry run
pumpguard benchmark --synthetic --learned                            # + learned models ([ml])
pumpguard leakage --synthetic                                        # random vs group split
pumpguard twin run --out outputs/twin                                # ESP digital twin, 1 year
pumpguard twin run --scenario drift --days 160 --out outputs/drift  # gauge drift case (PHDE)
pumpguard twin validate                                              # PHDE vs Kalman benchmark
pumpguard twin evaluate                                              # twin vs calendar vs run-to-failure
pumpguard --help
```

`features` reads a CSV with columns `time_s` and `vibration`. It takes the sampling rate from
`--fs`, then the JSON sidecar, then the time column. Without `--rpm`, shaft-order and bearing
features are skipped.

## Python API

```python
from pumpguard import SignalConfig, simulate, extract_all_features
from pumpguard.dataset import make_synthetic_dataset, group_train_test_split

sig = simulate(SignalConfig(condition="bearing_inner", rpm=1800, severity=0.8, seed=7))
feats = extract_all_features(sig.x, sig.fs, rpm=1800, n_vanes=5, bearing=sig.config.bearing)
print(round(feats["env_bpfi_ratio"], 1), sig.metadata()["synthetic"])

df = make_synthetic_dataset(machines_per_condition=4, segments_per_machine=5, seed=0)
train, test = group_train_test_split(df, test_fraction=0.25)  # no machine in both sets
```

## ESP digital twin (v0.6 research preview)

> **Synthetic preview, outside the v0.5 evidence.** This section was merged before the v0.5
> validation gates (G0–G6) were complete. Nothing in it is a v0.5 result, nothing in it uses
> real data, and none of its numbers should be quoted as field performance (decision D-27).

*What if an ESP could tell you when it is worth pulling?* The twin reads ordinary daily
measurements, estimates what no gauge shows (stage wear from sand, bearing damage), checks every
pressure gauge against the well model, and recommends a workover only when it pays for itself.
A person approves or rejects each recommendation.

Its condition engine is **PHDE** (Pump Health & Degradation Engine, [docs/phde.md](docs/phde.md)):
expected vs measured head in meters and a robust 90-day trend of the head deficit (Stage Wear
Index), vibration features fused against their healthy references (Bearing Damage Index), a Pump
Health Index that names the limiting assembly, remaining life with an 80 % interval, and
evidence-linked recommendations (sensor check, hydraulic inspection, workover). Missing data and
short histories are reported as such, never as healthy. The Kalman filters stay as a benchmark.

![ESP digital twin: one synthetic year](docs/images/twin_run.png)

**Results (synthetic, [docs/phde.md](docs/phde.md)).** On 20 wells whose discharge gauge drifts
low (which looks exactly like lost head), PHDE raised **0/20** false wear alerts and asked for a
sensor check instead; the same trend without the sensor check raised 20/20. On bearing defects its
80 % remaining-life interval covered 76 % of assessments (Kalman: 71 %). The Kalman benchmark is
slightly more accurate on wear (by 0.04 pp of head), because its model is the simulator's own wear
law. On a simulated fleet (30 wells × 3 years, paired, 95 % CI) the PHDE-driven twin saved
**$118 k per well per year [$61 k, $181 k]** against the best calendar schedule (chosen in
hindsight) with no in-hole failure, but cost **$25 k per well per year more than the Kalman twin**:
the price of its hydraulic inspections, which can only confirm what an exact simulator already
knows. **Caveats:** everything is synthetic, both engines know the simulator's physics exactly,
and prices are placeholders, so this is an upper bound, not a field result. Read
[docs/phde.md](docs/phde.md) and [docs/digital-twin.md](docs/digital-twin.md) before quoting any
number.

![3D viewer of the synthetic ESP wellsite](docs/images/twin_3d_viewer.jpg)

**3D viewer.** `web/index.html` shows the wellsite and a cut-away of the well with the ESP
string at depth and replays a run day by day. Click the pump, the motor, a gauge or the
flowmeter: the camera moves to it and a panel shows PHDE's evidence for that day (expected vs
measured head, feature vs healthy reference, reading vs well model, and whether the reading was
used, substituted or excluded). The dashboard keeps PHI, the limiting assembly, the remaining-life
range and the current recommendation together, and you approve or reject each recommendation.
Serve it locally with `python -m http.server -d web 8000` and open <http://localhost:8000>
(see [web/README.md](web/README.md)).

## Real measurements: Paderborn bearing data (opt-in)

PumpGuard does not ship third-party data. To evaluate on real measurements, download the
[Paderborn KAt bearing data](https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter)
yourself (CC BY-NC 4.0: non-commercial use, citation required), extract the archives, then:

```bash
pumpguard paderborn index   data/paderborn                    # coverage per bearing/condition
pumpguard paderborn verify  data/paderborn --archives data/paderborn/archives   # MD5s + completeness
pumpguard paderborn inspect data/paderborn/K001/N15_M07_F10_K001_1.mat
pumpguard paderborn features data/paderborn --task real3 --out outputs/pu_real3.csv
pumpguard benchmark outputs/pu_real3.csv --out outputs/bench_real3
```

The benchmark splits by **physical bearing**, compares transparent baselines (majority class,
single-feature threshold, envelope physics rule, nearest centroid), reports 95 % intervals from
a bootstrap over bearings, lists the bearings and operating conditions that fail, and shows how
much a leaky random split would inflate the score. The protocol was fixed before any real
result: [docs/benchmark-protocol.md](docs/benchmark-protocol.md). Dataset facts and caveats:
[dataset card](docs/datasets/paderborn-kat.md).

If the university server is unreachable, the same archives are mirrored on
[Zenodo](https://zenodo.org/records/15845309) (all bearings except KA08). On Windows,
`scripts/paderborn/fetch_real3.ps1` downloads the 15 `real3` archives from there, checks their
MD5s and extracts them. The mirror is labelled CC BY 4.0, but the original licence (CC BY-NC
4.0) still applies.

> This is a **bearing test rig**, not a centrifugal pump. Results on it do not validate pump
> diagnosis.

### v0.5 pre-registered experiment: band selection at 900 rpm (negative result)

The v0.4 envelope rule fails at 900 rpm (balanced accuracy 0.469). v0.5 tested, once and under a
[frozen protocol](docs/protocol/amendment-v0.5-demodulation-band-selection.md), whether choosing
the demodulation band on training bearings only fixes this. **It did not meet the pre-registered
criteria:** selected band 0.584 vs default band 0.525, difference +0.059 with a 95 % interval of
[−0.033, +0.173] and permutation p = 0.20, so **H1 is not supported**. Behind the balanced
accuracies are sensitivities of 0.28 (selected band) and 0.12 (default band) at specificities of
0.89 and 0.93; no arm reached a usable operating point at 900 rpm (best balance: sensitivity 0.49 at specificity
0.78, the secondary all-condition arm). That is an engineering judgment, not a registered criterion. The small
gain rests mainly on one bearing, and may partly reflect the default arm's threshold in one fold
rather than the band. An independent review reproduced every statistic; one registered
exploratory output (protocol §9.4) was not produced by the run and is recorded as a deviation.
Full results, audits, figures, post-hoc analyses and limitations:
[docs/results/paderborn-real3-v0.5](docs/results/paderborn-real3-v0.5/README.md).

## Learned models and the leakage experiment

```bash
pip install -e ".[ml]"
pumpguard benchmark outputs/pu_real3.csv --learned --out outputs/bench_real3
pumpguard leakage   outputs/pu_real3.csv --out outputs/leak_real3
```

`--learned` adds logistic regression and a random forest to the benchmark. They see the same
eight features and the same folds as the baselines, their hyperparameters are fixed in the
protocol (no tuning), and the report states whether each beats **every** baseline by the
protocol's rule. Model cards: [docs/model-cards/](docs/model-cards/).

**First real result (Paderborn `real3`, 15 bearings, unseen-bearing balanced accuracy):**
detection 0.766 [0.60, 0.92] for the best baseline, diagnosis 0.583 [0.44, 0.73] for the envelope
physics rule. Neither learned model beats every baseline. A random forest that scores 0.994 on a
random segment split drops to 0.512 on bearings it never saw.
Details, failure modes and caveats: [docs/results/paderborn-real3/](docs/results/paderborn-real3/README.md).

![Paderborn real3 results](docs/images/paderborn_real3.png)

`pumpguard leakage` runs the same model with a group split and a random segment split over
several fold seeds and reports the gap.

![Synthetic leakage experiment](docs/images/leakage_vs_severity.png)

On synthetic machines with subtle faults, a random forest scores 0.53–0.62 on a random split
and below chance on unseen machines. That gap is the cost of a leaky protocol. The numbers
depend on the generator and are not an estimate for real data:
[docs/leakage-experiment.md](docs/leakage-experiment.md).

## Pump operating point (ESP focus)

![Synthetic ESP operating points: pump curves at 45-60 Hz, system curve, intersections and naive projections](docs/images/esp_operating_regime.png)

At each drive frequency the operating point is where the speed-scaled pump curve meets the
well's system curve. Projecting one measured point with "Q ∝ f, Δp ∝ f²" (orange) gives points
the well cannot sustain, because the static lift does not scale with speed. Details, units,
limits and what one-minute SCADA vibration can and cannot show:
[docs/esp-operating-point.md](docs/esp-operating-point.md). Plan for collecting real data
safely: [docs/lab-rig-plan.md](docs/lab-rig-plan.md). Invented pump and well; not field data.

**Reference pump.** One real stage is kept as a reference, not as a model: the published
data of the Baker Hughes Centrilift 538FLEXPump15 (BEP 1,650 bbl/d, 55.8 ft per stage at
3,500 rpm). `pumpguard.references.compare_curve_to_spec` checks a model curve against it. See
[docs/references/centrilift-538flexpump15.md](docs/references/centrilift-538flexpump15.md).

## Which feature reveals which condition?

![Strip charts of six features across the six synthetic conditions](docs/images/feature_separation.png)

On this synthetic data, RMS (the basis of the toy health score) flags imbalance and
misalignment but barely moves for bearing defects. Kurtosis and the envelope ratios catch the
bearing defects, and the 2x amplitude singles out misalignment. Reproduce the figure with
`python examples/compare_conditions.py`. The signals were designed to show these patterns, so
this is a teaching result, not evidence of real-world performance.

| Condition | Main synthetic signature | Most telling features |
|---|---|---|
| imbalance | strong 1x | `amp_1x`, `rms` |
| misalignment | 2x larger than 1x | `amp_2x` |
| bearing_outer | impacts at BPFO | `env_bpfo_ratio`, `kurtosis` |
| bearing_inner | impacts at BPFI, modulated at 1x | `env_bpfi_ratio` |
| cavitation_like | bursty broadband 2–5 kHz | `hf_energy_ratio` |

## Project structure

```text
pumpguard-ai/
├── src/pumpguard/          # the package (see docs/architecture.md)
├── tests/                  # pytest suite
├── examples/               # runnable scripts
├── docs/                   # model description, architecture, dataset/model card templates
├── data/                   # local datasets (not committed)
├── notebooks/              # exploratory work
├── .github/                # CI, release workflow, issue/PR templates
├── pyproject.toml          # metadata, dependencies, tool configuration
├── CHANGELOG.md  ROADMAP.md  CONTRIBUTING.md  CODE_OF_CONDUCT.md  SECURITY.md  CITATION.cff
└── LICENSE
```

## Data and reproducibility

The included generator is **synthetic** and no substitute for measured machine data. Every
random draw is seeded, and identical configurations give identical signals (tested). When you
use real datasets, fill in a [dataset card](docs/dataset-card-template.md): source, license,
machine configuration, sampling rate, sensor location and labelling method. Always split by
machine or recording (`group_id`), never by segment, or reported accuracy will be inflated.

## Roadmap

v0.3 groundwork added the Paderborn loader, provenance validation and the leakage-safe
baseline benchmark. v0.4.0 adds: learned models judged against those baselines and
the random-vs-group split experiment. Still open after v0.4.0: independent real-data validation and a second
dataset. v0.5 ran one pre-registered real-data experiment (band selection at 900 rpm;
H1 not supported). Then v0.5 robustness
and explainability, v0.6 a digital-twin prototype. Details and good first
issues are in [ROADMAP.md](ROADMAP.md).

## Research questions

- Which vibration features distinguish operating conditions in a centrifugal-pump dataset?
- How do the features and baselines behave as noise, speed and fault severity vary?
- Can a lightweight digital twin combine measured signals with a simplified physical model?
- How much do data leakage and class imbalance inflate reported diagnostic performance?

## Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). In short:
include reproducible examples and tests, state your engineering assumptions, and make no claim
of real-world accuracy without validation.

## How this project is built

AI assistants wrote much of the code, tests and documentation, working under the project owner's
direction. Claude (Anthropic) did most of this work. Codex (OpenAI) reviewed the Phase D readiness
diagnostics and wrote some of their fixes and tests. The owner sets the goals, takes the decisions
in the [decision register](docs/research/decision-register.md) and approves what is merged.
AI-assisted commits normally carry a `Co-Authored-By` line. Some merges on `main`, for example pull
requests 66, 67 and 68, do not show it, so a missing line does not mean that no AI was used.

## Citation

If you use PumpGuard AI in research, please cite it using [CITATION.cff](CITATION.cff).

## License

Code: MIT. See [LICENSE](LICENSE).

The Paderborn `real3` results and figure (`docs/results/paderborn-real3/`,
`docs/images/paderborn_real3.png`) derive from CC BY-NC 4.0 data and are not covered by the MIT
License. See [NOTICE](NOTICE) for attribution and terms.
