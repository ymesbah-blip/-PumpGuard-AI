// End-to-end replay of the two acceptance cases through the real path:
//   `pumpguard twin run` (Python) -> twin_timeline.json -> 3D viewer (Three.js).
//
// Case 1 (stage wear): play the wear case until the twin raises its recommendation,
//   select the pump by clicking it in the 3D view, and check the panel shows a
//   sustained head deficit with credible gauges and a hydraulic-inspection recommendation.
// Case 2 (gauge drift): play the drift case, select the drifting discharge gauge in 3D,
//   and check the panel explains why it is suspect, that PHDE substituted it, and that
//   the recommendation is a sensor check (and no hydraulic inspection is raised).
// Also: narrow (320-414 px), tablet and desktop layouts, a schema-1 (legacy) timeline, and a
// timeline with the simulator truth removed.
//
// Usage (Playwright for Node must be installed):
//   pumpguard twin run --scenario wear  --days 200 --out outputs/e2e/wear  --no-plot
//   pumpguard twin run --scenario drift --days 160 --out outputs/e2e/drift --no-plot
//   node tests/e2e/viewer_replay.cjs --wear outputs/e2e/wear/twin_timeline.json \
//        --drift outputs/e2e/drift/twin_timeline.json --out outputs/e2e/shots
// Without --wear/--drift the committed web/data case files are replayed.
// --only narrow,truthInvariance runs only those steps (while debugging; CI runs all).

const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, all) => (a.startsWith("--") ? [...acc, [a.slice(2), all[i + 1]]] : acc), [])
);
const ROOT = path.resolve(__dirname, "..", "..");
const WEB = path.join(ROOT, "web");
const OUT = path.resolve(args.out || path.join(ROOT, "outputs", "e2e", "shots"));
const LEGACY = path.resolve(args.legacy || path.join(__dirname, "fixtures", "timeline_schema1.json"));
const SCALE = Number(args.scale || 2);
fs.mkdirSync(OUT, { recursive: true });

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".png": "image/png" };
function serve() {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    const file = path.join(WEB, url === "/" ? "index.html" : url);
    if (!file.startsWith(WEB) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.writeHead(404);
      return res.end("not found");
    }
    res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

let failures = 0;
function check(cond, msg) {
  console.log(`${cond ? "  ok  " : "  FAIL"} ${msg}`);
  if (!cond) failures++;
}
const text = async (page, sel) => ((await page.textContent(sel)) || "").replace(/\s+/g, " ").trim();

async function openPage(browser, base, query, viewport = { width: 1440, height: 900 }, scale = SCALE) {
  const page = await browser.newPage({ viewport, deviceScaleFactor: scale });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  // serve fresh CLI timelines in place of the committed case files
  for (const [id, file] of [["case_wear", args.wear], ["case_drift", args.drift]]) {
    if (file) await page.route(`**/data/${id}.json`, (route) => route.fulfill({ path: path.resolve(file), contentType: "application/json" }));
  }
  await page.goto(`${base}/index.html?${query}`);
  await page.waitForSelector("#loading.hidden", { state: "attached", timeout: 60000 });
  return { page, errors };
}

/** Play until the twin pauses on its next recommendation; return the modal text. */
async function playToRecommendation(page) {
  await page.selectOption("#speed", "5");
  await page.check("#pauseOnRec");
  await page.click("#play");
  await page.waitForSelector("#modal:not(.hidden)", { timeout: 90000 });
  return {
    kicker: await text(page, "#mKicker"),
    title: await text(page, "#mTitle"),
    evidence: await text(page, "#mEvidence"),
  };
}

/** Select a component by clicking its mesh in the 3D view (labels hidden). */
async function pickIn3D(page, component) {
  await page.uncheck("#showLabels");
  await page.waitForTimeout(3500); // let the camera finish its move
  const p = await page.evaluate((c) => window.pumpguardViewer.screenOf(c), component);
  await page.mouse.click(p.x, p.y);
  await page.waitForSelector("#evidence:not(.hidden)", { timeout: 5000 });
  const state = await page.evaluate(() => window.pumpguardViewer.state());
  check(state.selected === component, `3D click at (${Math.round(p.x)}, ${Math.round(p.y)}) selects ${component} (got ${state.selected})`);
  await page.check("#showLabels");
}

async function caseWear(browser, base) {
  console.log("Case 1: stage wear -> pump selected -> hydraulic inspection");
  const { page, errors } = await openPage(browser, base, "run=case_wear&day=90");
  const modal = await playToRecommendation(page);
  check(/Hydraulic inspection/.test(modal.title), `recommendation is a hydraulic inspection (${modal.title})`);
  check(/Flow and pressure readings credible\s*yes/.test(modal.evidence), "evidence: flow and pressure readings credible");
  check(/Head deficit \(robust trend\)/.test(modal.evidence), "evidence: robust head-deficit trend");
  await page.click("#mLater");
  await page.click("#evClose");
  await pickIn3D(page, "pump");
  const ev = await text(page, "#evidence");
  check(/Pump stages/.test(ev), "panel title: Pump stages");
  check(/Measured head is \d+ m \([\d.]+ %\) below the catalog curve/.test(ev), "expected vs measured head shown as a measured difference");
  check(/credible, so the deficit is attributed to the stages/.test(ev), "gauges credible: deficit attributed to the stages");
  check(/Wear rate\s*\+[\d.]+ ± [\d.]+ pp \/ 30 d/.test(ev), "wear rate with uncertainty");
  check(/Stage Wear Index\s*[\d.]+ \/ 100/.test(ev), "Stage Wear Index on its own 0-100 scale");
  check(/lower bound has been above the inspection threshold for 7 of 7/.test(ev), "deficit sustained for the full persistence window");
  check(/Recommendations for this component.*Hydraulic inspection/.test(ev), "linked recommendation listed in the panel");
  const now = await text(page, ".now");
  check(/Limiting\s*Pump stages/.test(now), "dashboard: limiting component = pump stages");
  check(/Remaining life/.test(now) && /PHI \/ 100/.test(now), "dashboard: PHI and remaining life together");
  // approve through the normal workflow
  await page.click('#evidence [data-rec]');
  await page.fill("#mName", "E2E operator");
  await page.click("#mApprove");
  check((await text(page, "#myCount")) === "1", "approval recorded in My decisions");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: path.join(OUT, "phde_pump_wear.jpg"), type: "jpeg", quality: 82 });
  check(errors.length === 0, `no page errors (${errors.join(" | ") || "none"})`);
  await page.close();
}

async function caseDrift(browser, base) {
  console.log("Case 2: discharge-gauge drift -> gauge selected -> sensor check");
  const { page, errors } = await openPage(browser, base, "run=case_drift&day=80");
  const modal = await playToRecommendation(page);
  check(/recalibrate the discharge gauge/.test(modal.title), `recommendation is a sensor check (${modal.title})`);
  check(/Fault pattern match\s*discharge gauge 0\.\d+/.test(modal.evidence), "evidence: fault pattern points at the discharge gauge");
  check(/PHDE use of the reading\s*substituted/.test(modal.evidence), "evidence: PHDE substituted the reading");
  await page.click("#mLater");
  await page.click("#evClose");
  // one day later the drift is clearly visible in the raw reading
  await page.fill("#slider", "86");
  await page.dispatchEvent("#slider", "input");
  await pickIn3D(page, "discharge_gauge");
  const ev = await text(page, "#evidence");
  check(/Discharge gauge/.test(ev) && /Suspect/.test(ev), "panel: discharge gauge marked Suspect (symbol + text)");
  check(/expects [\d.]+ bar at the measured/.test(ev), "reading compared with the well model at the measured rate");
  check(/outside the ±[\d.]+σ band/.test(ev), "smoothed residual outside the flag band");
  check(/Readings that disagree: this gauge vs the well model; the intake gauge and the flowmeter stay consistent/.test(ev), "which readings disagree");
  check(/PHDE substitutes its well-model value/.test(ev), "PHDE substituted the reading");
  check(/Recommendations for this component.*recalibrate the discharge gauge/.test(ev), "sensor-check recommendation listed");
  const feed = await text(page, "#events");
  check(!/Hydraulic inspection/.test(feed), "no hydraulic inspection raised during the drift");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: path.join(OUT, "phde_sensor_drift.jpg"), type: "jpeg", quality: 82 });
  // the pump view on the same day explains the substitution instead of reporting wear
  await page.click('.asm[data-select="pump"]');
  const pump = await text(page, "#evidence");
  check(/discharge gauge is suspect: PHDE substitutes/.test(pump), "pump panel: deficit uses the validated reading");
  check(errors.length === 0, `no page errors (${errors.join(" | ") || "none"})`);
  await page.close();
}

const DRIFT_SEL = "run=case_drift&day=86&select=discharge_gauge";
const WEAR_DASH = "run=case_wear&day=100";
const boxOf = (page) => async (sel) => page.locator(sel).boundingBox();
const overlaps = (a, b) => !(a.x + a.width <= b.x + 1 || b.x + b.width <= a.x + 1 || a.y + a.height <= b.y + 1 || b.y + b.height <= a.y + 1);

async function narrow(browser, base) {
  console.log("Narrow screens (320 to 414 px wide)");
  const runs = [
    [DRIFT_SEL, "narrow_drift", { width: 390, height: 844 }],
    [WEAR_DASH, "narrow_dashboard", { width: 390, height: 844 }],
    [WEAR_DASH, "narrow_360", { width: 360, height: 740 }],
    [DRIFT_SEL, "narrow_320_drift", { width: 320, height: 568 }],
    [WEAR_DASH, "narrow_320", { width: 320, height: 568 }],
    [DRIFT_SEL, "narrow_375_drift", { width: 375, height: 667 }],
    [WEAR_DASH, "narrow_375", { width: 375, height: 812 }],
    [DRIFT_SEL, "narrow_414_drift", { width: 414, height: 896 }],
    [WEAR_DASH, "narrow_414", { width: 414, height: 896 }],
  ];
  for (const [q, name, viewport] of runs) {
    const { page, errors } = await openPage(browser, base, q, viewport);
    await page.waitForTimeout(3000);
    const box = boxOf(page);
    const player = await box(".player");
    const sheet = (await page.isVisible("#evidence")) ? await box("#evidence") : await box(".side");
    const header = await box(".header");
    const views = await box(".views");
    check(sheet.y + sheet.height <= player.y + 1, `${name}: sheet does not overlap the player`);
    check(sheet.x >= 0 && sheet.x + sheet.width <= viewport.width, `${name}: sheet fits the width`);
    check(header.y + header.height <= views.y + 1, `${name}: header does not overlap the view buttons`);
    check(views.y + views.height <= sheet.y + 1, `${name}: view buttons stay above the sheet`);
    const now = await text(page, ".side");
    if (!name.endsWith("drift")) check(/PHI \/ 100.*Limiting.*Remaining life.*Recommendation/.test(now), `${name}: PHI, limiting, RUL and recommendation together`);
    await page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: "jpeg", quality: 82 });
    check(errors.length === 0, `${name}: no page errors`);
    await page.close();
  }
}

async function tabletAndDesktop(browser, base) {
  console.log("Tablet and desktop screens (768 to 1440 px wide)");
  const sizes = [[768, 1024], [820, 1180], [1024, 768], [1280, 800], [1440, 900]];
  for (const [width, height] of sizes) {
    for (const [q, kind] of [[DRIFT_SEL, "evidence"], [WEAR_DASH, "dashboard"]]) {
      const name = `wide_${width}_${kind}`;
      const { page, errors } = await openPage(browser, base, q, { width, height }, 1);
      await page.waitForTimeout(2000);
      const box = boxOf(page);
      const header = await box(".header");
      const views = await box(".views");
      const side = await box(".side");
      check(header.y + header.height <= views.y + 1, `${name}: header does not overlap the view buttons`);
      check(!overlaps(views, side), `${name}: view buttons do not run under the dashboard`);
      check(!overlaps(header, side), `${name}: header does not run under the dashboard`);
      if (kind === "evidence") {
        const ev = await box("#evidence");
        check(views.y + views.height <= ev.y + 1, `${name}: view buttons stay above the evidence panel`);
        check(!overlaps(ev, side), `${name}: evidence panel does not run under the dashboard`);
      }
      if (width === 1440 || width === 768) await page.screenshot({ path: path.join(OUT, `${name}.jpg`), type: "jpeg", quality: 82 });
      check(errors.length === 0, `${name}: no page errors`);
      await page.close();
    }
  }
}

async function legacy(browser, base) {
  console.log("Legacy schema-1 timeline");
  const { page, errors } = await openPage(browser, base, "", { width: 1440, height: 900 }, 1);
  await page.setInputFiles("#fileInput", LEGACY);
  await page.waitForTimeout(500);
  await page.fill("#slider", "120");
  await page.dispatchEvent("#slider", "input");
  await page.click('.asm[data-select="pump"]');
  const label = await page.$eval("#runSel", (s) => s.options[s.selectedIndex].text);
  check(/legacy/.test(label), `run selector marks the file as legacy (${label})`);
  check(/Legacy run: indices come from the Kalman estimate/.test(await text(page, ".now")), "dashboard explains the legacy indices");
  check(/Recorded by an older twin/.test(await text(page, "#evidence")), "evidence panel states what was not recorded");
  check(errors.length === 0, `no page errors (${errors.join(" | ") || "none"})`);
  await page.close();
}

/** A timeline with every `truth` field removed, as a real-data run would have: the viewer must
 *  render the dashboard, the 3D state and the evidence from measurements and PHDE alone. */
async function noTruth(browser, base) {
  console.log("Timeline without simulator truth");
  const src = path.resolve(args.wear || path.join(WEB, "data", "case_wear.json"));
  const doc = JSON.parse(fs.readFileSync(src, "utf8"));
  delete doc.truth; // schema 3: all simulator truth lives here
  for (const d of doc.days) delete d.truth; // older schemas
  const file = path.join(OUT, "no_truth_timeline.json");
  fs.writeFileSync(file, JSON.stringify(doc));
  const { page, errors } = await openPage(browser, base, "", { width: 1440, height: 900 }, 1);
  await page.setInputFiles("#fileInput", file);
  await page.waitForTimeout(500);
  await page.fill("#slider", "98");
  await page.dispatchEvent("#slider", "input");
  await page.click('.asm[data-select="pump"]');
  check(/Head residual/.test(await text(page, "#evidence")), "pump evidence renders without truth");
  await page.check("#showTruth");
  check((await text(page, "#cLost")).trim() === "–", "no lost production shown without truth");
  check(errors.length === 0, `no page errors (${errors.join(" | ") || "none"})`);
  await page.close();
  fs.unlinkSync(file);
}

/** True lost production is simulator truth (A1): hidden until the truth toggle is on. */
async function truthToggle(browser, base) {
  console.log("Lost production follows the truth toggle");
  const { page, errors } = await openPage(browser, base, "", { width: 1440, height: 900 }, 1);
  await page.fill("#slider", "150");
  await page.dispatchEvent("#slider", "input");
  check((await text(page, "#cLost")).trim() === "–", "lost production hidden with truth off");
  await page.check("#showTruth");
  check(/^\$[\d,]+k$/.test((await text(page, "#cLost")).trim()), "lost production shown with truth on");
  check(errors.length === 0, `no page errors (${errors.join(" | ") || "none"})`);
  await page.close();
}

// ------------------------------------------------------------------ A3: no indirect truth leakage

/** A copy of a schema-3 timeline with every simulator-truth value replaced by a random one. */
function randomiseTruth(doc, seed = 12345) {
  let x = seed;
  const rnd = () => ((x = (x * 1103515245 + 12345) % 2147483648) / 2147483648);
  const out = JSON.parse(JSON.stringify(doc));
  const scramble = (o) => {
    if (Array.isArray(o)) return o.map(scramble);
    if (o && typeof o === "object") return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, k === "day" ? v : scramble(v)]));
    return typeof o === "number" ? o * (0.2 + 3 * rnd()) + rnd() : o;
  };
  out.truth = { ...out.truth, days: scramble(out.truth.days), summary: scramble(out.truth.summary), scenario: scramble(out.truth.scenario) };
  return out;
}

/** Text nodes and tooltips that show a digit outside any element tagged with an evidence layer. */
async function untaggedNumbers(page) {
  return page.evaluate(() => {
    const bad = [];
    // "3D" and "2σ" are names (of the view and of the band), not values
    const hasNumber = (t) => /\d/.test(t.replace(/3D|±?2σ/g, ""));
    const visible = (el) => !el.closest(".hidden") && getComputedStyle(el).display !== "none" && el.getClientRects().length > 0;
    const skip = (el) => el.closest("script,style,select,option,canvas,noscript");
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walker.nextNode())) {
      const el = n.parentElement;
      if (!hasNumber(n.textContent) || skip(el) || !visible(el)) continue;
      if (!el.closest("[data-layer]")) bad.push(`text in ${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""}: "${n.textContent.trim().slice(0, 50)}"`);
    }
    // text painted into canvases (3D sprites, chart axes) is recorded with its layer by paintText()
    const LAYERS = ["measurement", "physics_prediction", "estimate", "uncertainty", "illustration", "context", "truth"];
    for (const p of window.pumpguardViewer.paintedText()) {
      if (hasNumber(p.text) && !LAYERS.includes(p.layer)) bad.push(`painted in ${p.where}: "${p.text}"`);
    }
    for (const el of document.querySelectorAll("[title]")) {
      if (!hasNumber(el.title) || skip(el) || !visible(el)) continue;
      if (!el.closest("[data-layer]")) bad.push(`tooltip on ${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""}: "${el.title.slice(0, 50)}"`);
    }
    return bad;
  });
}

/** Everything the page shows that could carry a value: panel HTML (text, tooltips, inline
 *  styles), the 2D chart pixels, the 3D scene's state, and the 3D labels. */
async function grab(page) {
  return page.evaluate(() => ({
    html: ["header", ".views", ".side", "#evidence", ".feed", ".player", "#info", "#modal", "#mine"].map((sel) => document.querySelector(sel)?.outerHTML ?? null),
    charts: [...document.querySelectorAll("canvas#chartSwi, canvas#chartBdi, canvas.mini")].map((c) => c.toDataURL()),
    scene: window.pumpguardViewer.sceneState(),
    labels: [...document.querySelectorAll("#labels .lbl")].map((l) => [l.textContent, l.title, l.className]),
  }));
}

async function walkRun(browser, base, file, doc, { truthOn = false, untagged = null, quick = false } = {}) {
  const { page, errors } = await openPage(browser, base, "", { width: 1440, height: 900 }, 1);
  await page.setInputFiles("#fileInput", file);
  await page.waitForTimeout(400);
  if (truthOn) await page.check("#showTruth");
  const n = doc.days.length;
  const recs = (doc.decisions || []).filter((r) => r.type === "recommendation");
  const days = quick ? [Math.floor(n / 2), n] : [...new Set([1, 20, Math.floor(n / 2), n, ...recs.map((r) => r.day)])].sort((a, b) => a - b);
  const snaps = [];
  const note = async (label) => {
    snaps.push({ label, ...(await grab(page)) });
    if (untagged) for (const b of await untaggedNumbers(page)) untagged.add(`${b} [${label}]`);
  };
  for (const day of days) {
    await page.fill("#slider", String(day));
    await page.dispatchEvent("#slider", "input");
    if (!(await page.isHidden("#evidence"))) await page.click("#evClose");
    await note(`day ${day}`);
    for (const comp of quick ? ["pump", "motor"] : ["pump", "motor", "discharge_gauge", "intake_gauge", "flowmeter"]) {
      await page.click(`.asm[data-select="${comp}"]`);
      await note(`day ${day} ${comp}`);
    }
  }
  for (const r of quick ? [] : recs) {
    await page.evaluate((id) => document.querySelector(`#events button[data-rec="${id}"]`).click(), r.id);
    await note(`approval dialog ${r.id}`);
    await page.evaluate(() => document.getElementById("mLater").click());
  }
  for (const lbl of ["VSD", "Reservoir"]) {
    await page.evaluate((t) => [...document.querySelectorAll("#labels .lbl")].find((l) => l.textContent === t)?.click(), lbl);
    await note(`info ${lbl}`);
  }
  await page.evaluate(() => document.getElementById("limitsMore").click());
  await note("limits");
  await page.evaluate(() => document.getElementById("myDecisionsBtn").click());
  await note("my decisions");
  await page.evaluate(() => document.getElementById("mineClose").click());
  await page.close();
  return { snaps, errors };
}

function firstDifference(a, b) {
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    for (const key of ["html", "charts", "scene", "labels"]) {
      if (JSON.stringify(a[i]?.[key]) !== JSON.stringify(b[i]?.[key])) return `${a[i]?.label ?? b[i]?.label}: ${key}`;
    }
  }
  return null;
}

/** With the truth toggle off, the page must not change in any way when only the truth changes. */
async function truthInvariance(browser, base) {
  console.log("A3: truth toggle off, the page is identical with a randomised truth block");
  const untagged = new Set();
  for (const name of args.runs ? args.runs.split(",") : ["case_drift.json", "case_bearing.json", "twin_timeline.json"]) {
    const doc = JSON.parse(fs.readFileSync(path.join(WEB, "data", name), "utf8"));
    const fileA = path.join(OUT, `a3_${name}`);
    const fileB = path.join(OUT, `a3_random_${name}`);
    fs.writeFileSync(fileA, JSON.stringify(doc));
    fs.writeFileSync(fileB, JSON.stringify(randomiseTruth(doc)));
    const a = await walkRun(browser, base, fileA, doc, { untagged });
    const b = await walkRun(browser, base, fileB, doc);
    const diff = firstDifference(a.snaps, b.snaps);
    check(a.snaps.length > 15 && a.snaps.length === b.snaps.length, `${name}: ${a.snaps.length} page states compared`);
    check(diff === null, `${name}: no difference with the truth toggle off${diff ? ` (first: ${diff})` : ""}`);
    // the same comparison with the toggle on must see the randomised truth (the test can fail)
    const aOn = await walkRun(browser, base, fileA, doc, { truthOn: true, untagged, quick: true });
    const bOn = await walkRun(browser, base, fileB, doc, { truthOn: true, quick: true });
    check(firstDifference(aOn.snaps, bOn.snaps) !== null, `${name}: with the toggle on, the randomised truth is visible (control)`);
    const errs = [...a.errors, ...b.errors, ...aOn.errors, ...bOn.errors];
    check(errs.length === 0, `${name}: no page errors (${errs.join(" | ") || "none"})`);
    fs.unlinkSync(fileA);
    fs.unlinkSync(fileB);
  }
  const list = [...untagged];
  const kinds = [...new Set(list.map((x) => x.replace(/ \[[^\]]*\]$/, "")))];
  for (const k of kinds) console.log(`        untagged: ${k}`);
  check(list.length === 0, `no untagged number rendered (${list.length}${list.length ? `: ${list.slice(0, 8).join("; ")}` : ""})`);
}

/** Numbers painted inside canvases: the 3D depth marks are tagged illustration and say so on
 *  the label, the chart axes are tagged context, and nothing paints text outside paintText(). */
async function paintedNumbers(browser, base) {
  console.log("A3: numbers painted in the 3D scene and the charts");
  const direct = [];
  for (const f of fs.readdirSync(path.join(WEB, "js"))) {
    if (!f.endsWith(".js") || f === "painted.js") continue;
    const src = fs.readFileSync(path.join(WEB, "js", f), "utf8");
    if (/\.(fillText|strokeText)\s*\(/.test(src) || /TextGeometry/.test(src)) direct.push(f);
  }
  check(direct.length === 0, `all canvas text goes through paintText() (${direct.join(", ") || "no direct calls"})`);
  const { page, errors } = await openPage(browser, base, "?select=pump", { width: 1440, height: 900 }, 1);
  await page.waitForTimeout(500);
  const painted = await page.evaluate(() => window.pumpguardViewer.paintedText());
  const depth = painted.filter((p) => p.where === "3d" && /\d/.test(p.text));
  check(depth.length >= 4, `3D depth marks recorded (${depth.map((p) => p.text).join(" | ")})`);
  check(depth.every((p) => p.layer === "illustration" && /illustrative/.test(p.text)), "every 3D number is tagged illustration and labelled illustrative");
  const charts = painted.filter((p) => p.where !== "3d" && /\d/.test(p.text));
  check(charts.length > 0 && charts.every((p) => p.layer === "context"), `chart axis numbers tagged context (${charts.length})`);
  check(/depth marks/.test(await text(page, "#layerLegend")), "legend explains the depth marks");
  check(errors.length === 0, `no page errors (${errors.join(" | ") || "none"})`);
  await page.close();
}

/** The limits panel stays on screen in every camera view, on a desktop and on a phone. */
async function limitsEverywhere(browser, base) {
  console.log("A3: limits panel in every view");
  for (const vp of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
    const { page, errors } = await openPage(browser, base, "", vp, 1);
    for (const view of ["site", "section", "esp", "surface", "worker"]) {
      await page.click(`[data-view="${view}"]`);
      await page.waitForTimeout(150);
      const box = await page.locator("#limits").boundingBox();
      const inside = box && box.width > 0 && box.height > 0 && box.y >= 0 && box.y + box.height <= vp.height;
      check(Boolean(inside), `${vp.width}px ${view}: limits panel visible`);
    }
    await page.click('.asm[data-select="pump"]');
    const box = await page.locator("#limits").boundingBox();
    check(Boolean(box && box.height > 0), `${vp.width}px with evidence open: limits panel visible`);
    check(errors.length === 0, `${vp.width}px: no page errors (${errors.join(" | ") || "none"})`);
    await page.close();
  }
}

(async () => {
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"] });
  try {
    const steps = { caseWear, caseDrift, narrow, tabletAndDesktop, legacy, noTruth, truthToggle, truthInvariance, paintedNumbers, limitsEverywhere };
    const only = args.only ? args.only.split(",") : Object.keys(steps);
    for (const name of only) await steps[name](browser, base);
  } finally {
    await browser.close();
    server.close();
  }
  console.log(failures ? `${failures} check(s) failed` : `all checks passed; screenshots in ${OUT}`);
  process.exit(failures ? 1 : 0);
})();
