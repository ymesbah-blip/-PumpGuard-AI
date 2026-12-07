# ESP digital twin: 3D viewer

A static page (Three.js, no build step) that replays a `pumpguard twin run` timeline in 3D:

- a desert wellsite diorama: wellhead, VSD, transformer, separator, tanks, flare, and a field
  operator walking the site;
- a cut-away of the well showing the casing, tubing, power cable and the ESP string at depth
  (pump stages, intake, seal, motor, downhole sensor), with liquid flowing up the tubing;
- **pump stages coloured by estimated stage health, motor by estimated bearing health**; a
  drifting gauge blinks amber; a workover rig appears while the ESP is being replaced;
- a dashboard with the twin's estimates (Kalman mean ± 2σ, optionally against the hidden
  truth), the readings, the advisor's view and the costs;
- **Approve / Reject**: playback pauses on every recommendation and asks for your decision,
  with your name and an optional comment. Decisions are stored in your browser and can be
  exported as JSON Lines. The replay itself was computed with a simulated operator who
  approved, so your decision is logged but does not change it.

> Everything shown is **synthetic**: invented well, pump curve, degradation and prices. Depth is
> not to scale. See [docs/digital-twin.md](../docs/digital-twin.md).

## Run it

ES modules need a web server (opening `index.html` from disk will not work):

```bash
python -m http.server -d web 8000
```

Then open <http://localhost:8000>. URL options: `?day=224`, `?view=section|esp|surface|worker`,
`?play=1`. Keyboard: space = play/pause, Esc = close a dialog.

## Your own run

```bash
pumpguard twin run --days 365 --seed 3 --drift intake 150 0.03 --out outputs/my_run
```

Then use **Load run…** in the viewer and pick `outputs/my_run/twin_timeline.json`, or copy it to
`web/data/twin_timeline.json` to make it the default.

## Publish it

`.github/workflows/pages.yml` deploys this folder to GitHub Pages on every push to `main` that
touches `web/`. Enable it once in the repository: **Settings → Pages → Build and deployment →
Source: GitHub Actions**.

## Files

| Path | What |
|---|---|
| `index.html`, `css/style.css` | layout and panels |
| `js/scene.js` | the 3D diorama (geometry, materials, animation, camera views) |
| `js/main.js` | data loading, timeline, dashboard, charts, labels, decisions |
| `data/twin_timeline.json` | the demo year (`pumpguard twin run`, seed 7) |
| `vendor/three.bundle.min.js` | Three.js r187 + OrbitControls, bundled and minified with esbuild (MIT, see `three.LICENSE`) |
