# ESP digital twin: 3D viewer

A static page (Three.js, no build step) that replays a `pumpguard twin run` timeline in 3D,
with the evidence of the condition engine (PHDE, see [docs/phde.md](../docs/phde.md)) for each
component you select.

- **A desert wellsite and a cut-away of the well**: wellhead, VSD, transformer, flowline
  flowmeter, separator, tanks, flare; casing, tubing, cable and the ESP string at depth (pump
  stages, intake, seal, motor, intake gauge) with liquid flowing up the tubing.
- **Select a component** by clicking it in 3D, its label, or its row in the dashboard. The
  camera moves to it, brackets highlight it, and the evidence panel shows what PHDE saw that
  day:
  - **pump stages**: expected vs measured head (m), head residual and deficit, the 90-day
    robust trend ± 2σ, wear rate, Stage Wear Index, which readings were used, substituted or
    excluded, and a chart of the daily deficit against the trend, the inspection thresholds
    and the Kalman benchmark;
  - **motor & bearings**: each vibration feature against its healthy reference (z-score and
    weight in the fused estimate), the BPFI cross-check, damage ± 2σ and its growth, the
    detection limit, and a chart where days without a vibration reading are shaded;
  - **discharge gauge, intake gauge, flowmeter**: the reading against the well model at the
    measured rate, the smoothed residual against its flag band, which readings disagree, the
    fault-pattern match, and whether PHDE used, substituted or excluded the reading.
- **Dashboard, synced to the playback day**: Pump Health Index with its range, the limiting
  assembly, remaining life (median and 80 % prediction interval, failure mode, or "beyond the
  horizon"), the current recommendation, every assembly and sensor with its status, and the
  SWI / BDI histories with the Kalman benchmark and (optionally) the simulator's truth.
- **Status is never colour alone**: ● Normal, ▲ Watch, ■ Alert, ◌ Insufficient history,
  ⊘ No data. "No data" and "insufficient history" are hatched grey, in the panel and in 3D,
  so a missing reading can never look healthy.
- **Approve / Reject**: playback pauses on every recommendation (sensor check, hydraulic
  inspection, workover), selects the component it concerns and asks for your decision, with
  your name and an optional comment. Decisions are stored in your browser and can be exported
  as JSON Lines. The replay was computed with a simulated operator who approved, so your
  decision is logged but does not change it.

- **Evidence layers (v0.6 Phase A, A3)**: every number on the page is tagged with its layer
  (measurement, physics prediction, estimate, uncertainty, illustration, context, or simulator
  truth): a thin underline in the layer's colour, the layer's name in the tooltip, and a legend
  in the dashboard. Simulator truth appears only with the *hidden truth* toggle on (off by
  default). A permanent **Limits** line in the header says what the viewer is not, with
  *What this does not show* for the full list; the 3D motion is labelled illustrative (the
  rotor spins at a constant rate, the fluid particles follow the flowmeter reading).

> Everything shown is **synthetic**: invented well, pump curve, degradation and prices. Depth is
> not to scale. See [docs/digital-twin.md](../docs/digital-twin.md).

![Pump stages selected in the stage-wear case](../docs/images/phde_pump_wear.jpg)

## Run it

ES modules need a web server (opening `index.html` from disk will not work):

```bash
python -m http.server -d web 8000
```

Then open <http://localhost:8000>. URL options: `?run=story|case_wear|case_drift|case_bearing`,
`?day=98`, `?select=pump|motor|discharge_gauge|intake_gauge|flowmeter`,
`?view=section|esp|surface|worker`, `?play=1`. Keyboard: space = play/pause, Esc = close.

The **Run** selector switches between the committed runs:

| Run | File | What to look at |
|---|---|---|
| Story | `data/twin_timeline.json` | one year, two pumps: gauge drift, hydraulic inspection, bearing defect, workover |
| Case 1 · stage wear | `data/case_wear.json` | day 98: sustained head deficit with credible gauges → hydraulic inspection |
| Case 2 · discharge-gauge drift | `data/case_drift.json` | day 85: the gauge disagrees with the well model → sensor check, no wear finding |
| Case 3 · bearing + vibration outage | `data/case_bearing.json` | signal-mode features (BPFO, RMS, kurtosis, BPFI); days 120-134 without vibration data |

## Your own run

```bash
pumpguard twin run --scenario drift --days 160 --out outputs/my_run
```

Then use **Load run…** and pick `outputs/my_run/twin_timeline.json`. Timelines written by earlier
versions (schema 1, Kalman only) still open: the viewer labels them *legacy* and says which
evidence was not recorded.

## Test it

`tests/e2e/viewer_replay.cjs` replays the two acceptance cases through the real path
(CLI → JSON → viewer), selects the pump and the drifting gauge by clicking them in 3D, and
checks the panels, the recommendations, a narrow (390 px) screen and a legacy file. For A3 it
also opens three runs twice, once as committed and once with every simulator-truth value
randomised, and with the truth toggle off compares the panels' HTML (text, tooltips, inline
styles), the chart pixels, the 3D scene's state and labels, the approval dialogs and the info
panels across about 40 page states per run: they must be identical. With the toggle on, the
same comparison must find a difference (a control that the test can fail). It also checks that
no rendered number or tooltip lacks a layer tag (including text painted into the 3D scene and
the charts, recorded by `web/js/painted.js`; the 3D depth marks must be tagged illustration and
say so) and that the limits line is on screen in every
camera view. It needs
Playwright for Node (`npm install --no-save playwright && npx playwright install chromium`):

```bash
pumpguard twin run --scenario wear  --days 200 --out outputs/e2e/wear  --no-plot
pumpguard twin run --scenario drift --days 160 --out outputs/e2e/drift --no-plot
node tests/e2e/viewer_replay.cjs --wear outputs/e2e/wear/twin_timeline.json \
     --drift outputs/e2e/drift/twin_timeline.json --out outputs/e2e/shots
```

## Publish it

Publishing is off by default. `.github/workflows/pages.yml` runs only when started by hand
(**Actions → 3D viewer (GitHub Pages) → Run workflow**), because a GitHub Pages site can be
public even when the repository is private. Before the first run, enable Pages once:
**Settings → Pages → Build and deployment → Source: GitHub Actions**.

## Files

| Path | What |
|---|---|
| `index.html`, `css/style.css` | layout and panels (desktop and narrow screens) |
| `js/scene.js` | the 3D diorama: geometry, materials, selection brackets, camera views and focus |
| `js/model.js` | timeline adapter: schema 3, schema 2 (PHDE or Kalman) and schema 1 (legacy) into one view model; `splitTruth` keeps simulator truth apart (see `docs/twin-timeline-schema.md`) |
| `js/evidence.js` | the per-component evidence panel and its charts |
| `js/main.js` | runs, playback, dashboard, labels, selection, decisions |
| `data/*.json` | the committed runs (`pumpguard twin run`, seed 7, twin using the independent default prior since A5; checked by `tests/test_twin.py`) |
| `vendor/three.bundle.min.js` | Three.js r187 + OrbitControls, bundled and minified with esbuild (MIT, see `three.LICENSE`) |
