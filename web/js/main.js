// PumpGuard ESP digital twin viewer: replays a `pumpguard twin run` timeline in 3D,
// with the PHDE condition engine's evidence for each selectable component.

import { createScene, STATUS_COLORS } from "./scene.js";
import {
  COMPONENTS, COMPONENT_NAMES, LIMITING, PART_TO_COMPONENT, SENSOR_STATUS, STATUS, USE_TEXT,
  lastWith, load,
} from "./model.js";
import { L, chip, f, pm, renderEvidence } from "./evidence.js";
import { paintText, paintedText } from "./painted.js";

const $ = (id) => document.getElementById(id);
const STORE_KEY = "pumpguard.twin.decisions";

const RUNS = [
  { id: "story", file: "data/twin_timeline.json", label: "Story · 1 year, two pumps" },
  { id: "case_wear", file: "data/case_wear.json", label: "Case 1 · stage wear" },
  { id: "case_drift", file: "data/case_drift.json", label: "Case 2 · discharge-gauge drift" },
  { id: "case_bearing", file: "data/case_bearing.json", label: "Case 3 · bearing + vibration outage" },
];

const PARTS = {
  wellhead: ["Wellhead & christmas tree", "Valves that control the well at surface. The wing valve sends the produced liquid into the flowline."],
  vsd: ["Variable speed drive (VSD)", "Powers the ESP motor and sets its speed ({rpm} rpm). It trips the pump on underload. Its screen shows the twin's health status."],
  transformer: ["Step-up transformer", "Raises the drive voltage for the long power cable down to the motor."],
  junction: ["Junction (vent) box", "Where the surface and downhole power cables meet. It lets gas that migrates up the cable escape safely."],
  cable: ["ESP power cable", "Strapped to the tubing all the way down to the motor."],
  flowline: ["Flowline", "Carries the produced liquid (oil and water) through the flowmeter to the separator."],
  separator: ["Separator", "Splits gas, oil and water before storage. The liquid rate is measured upstream, on the flowline flowmeter."],
  tank: ["Storage tanks", "Oil storage before export."],
  casing: ["Casing", "Steel pipe cemented in the hole. Drawn transparent so you can see the string inside."],
  tubing: ["Production tubing", "The pump lifts the well's liquid to surface inside it. Flowmeter reading today: {flow} BPD."],
  discharge: ["Discharge head", "Top of the pump, where the tubing starts. The discharge gauge sits on it."],
  intake: ["Pump intake", "Well fluid enters the pump here. Intake pressure today: {pin} bar."],
  esp: ["ESP string", "Electric submersible pump: pump, intake, seal and motor, hung on the tubing."],
  worker: ["Field operator", "In this demo you play the operator: every recommendation from the twin waits for your decision."],
};

// What the viewer does not show (Phase A, A3: permanent limits panel; details on demand).
const LIMITS = [
  "Every number comes from a simulation: the well, the pump curve, the reservoir and the costs are invented. Nothing here is validated on a real ESP.",
  "The estimates (PHDE, Kalman benchmark, remaining life, advice) are model outputs with the uncertainty shown, not ground truth.",
  "The simulator's hidden truth (true wear, bearing damage, true flow, sensor drift, lost production) is never used by the twin and is shown only with the hidden-truth toggle on.",
  "3D motion is illustrative: the rotor spins at a constant rate whenever the pump runs, and the fluid particles move with the flowmeter reading as recorded. Depths and sizes are not to scale.",
  "Not modelled: temperature, gas, viscosity, power and current, cable or seal faults, and a speed-control strategy. The replay's operator is simulated; your decisions do not change it.",
];

const LABELS = [
  ["wellhead", "Wellhead"],
  ["vsd", "VSD"],
  ["transformer", "Transformer"],
  ["flowmeter", "Flowmeter", "flowmeter"],
  ["discharge_gauge", "Discharge gauge", "discharge_gauge"],
  ["pump", "Pump stages", "pump"],
  ["motor", "Motor & bearings", "motor"],
  ["sensor", "Intake gauge", "intake_gauge"],
  ["reservoir", "Reservoir"],
];

const SENSOR_NAME = { intake: "intake gauge", discharge: "discharge gauge", flow: "flowmeter" };
const KIND_LABEL = {
  workover: (r) => `Workover: pull ${r.target}`,
  recalibrate: (r) => `Check / recalibrate the ${SENSOR_NAME[r.target] || r.target}`,
  hydraulic_inspection: (r) => `Hydraulic inspection of the ${r.target}`,
};
const C_ = (h) => L("context", h);
const E_ = (h) => L("estimate", h);
const U_ = (h) => L("uncertainty", h);
const M_ = (h) => L("measurement", h);

const kindLabel = (r) => (KIND_LABEL[r.kind] || ((x) => `${x.kind} ${x.target}`))(r);

let M = null;
let runId = "story";
let dayF = 1;
let playing = false;
let lastShown = -1;
let handledRecs = new Set();
let scene = null;
let selected = null; // component key or null
let infoPart = null;
let lastSceneState = null; // what the 3D scene was last told (animation and colour inputs)

// ---------------------------------------------------------------- storage

const memStore = {};
const store = {
  get(k) {
    try { return localStorage.getItem(k); } catch { return memStore[k] ?? null; }
  },
  set(k, v) {
    try { localStorage.setItem(k, v); } catch { memStore[k] = v; }
  },
  remove(k) {
    try { localStorage.removeItem(k); } catch { delete memStore[k]; }
  },
};

function toast(msg, ms = 4000) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.add("hidden"), ms);
}

// ------------------------------------------------------------------ data

async function fetchRun(id) {
  const run = RUNS.find((r) => r.id === id) || RUNS[0];
  const res = await fetch(run.file);
  if (!res.ok) throw new Error(`could not load ${run.file} (${res.status})`);
  return [run.id, await res.json()];
}

function init(raw, id) {
  let model;
  try {
    model = load(raw);
  } catch (err) {
    toast(`This file is ${err.message}.`);
    return false;
  }
  M = model;
  runId = id;
  const sel = $("runSel");
  if (!RUNS.some((r) => r.id === id)) {
    let opt = sel.querySelector('option[value="custom"]');
    if (!opt) {
      opt = document.createElement("option");
      opt.value = "custom";
      sel.appendChild(opt);
    }
    opt.textContent = `Loaded file · ${M.scenarioName}${M.legacy ? " (legacy)" : ""}`;
  }
  sel.value = RUNS.some((r) => r.id === id) ? id : "custom";
  handledRecs = new Set();
  dayF = 1;
  lastShown = -1;
  playing = false;
  $("play").textContent = "▶";
  const slider = $("slider");
  slider.max = String(M.days.length);
  slider.value = "1";
  $("engineName").textContent = M.engine === "phde" ? "PHDE" : "Kalman";
  $("benchLegend").classList.toggle("hidden", M.engine !== "phde");
  document.querySelector(".badge").title = raw.disclaimer || "";

  const marks = $("marks");
  marks.innerHTML = "";
  const markEvents = ["failure", "planned_workover", "sensor_flag", "workover_approved", "hydraulic_finding", "hydraulic_inspection"];
  for (const ev of M.events) {
    if (!markEvents.includes(ev.event)) continue;
    const i = document.createElement("i");
    i.className = ev.event;
    i.style.left = `${((ev.day - 1) / Math.max(M.days.length - 1, 1)) * 100}%`;
    i.title = `day ${ev.day}: ${ev.event.replace(/_/g, " ")}`;
    marks.appendChild(i);
  }
  buildAssemblies();
  render(true);
  return true;
}

// ---------------------------------------------------------------- render

const currentIndex = () => Math.max(0, Math.min(M.days.length - 1, Math.floor(dayF) - 1));

function render(force = false) {
  if (!M) return;
  const idx = currentIndex();
  if (idx === lastShown && !force) return;
  lastShown = idx;
  const d = M.days[idx];
  const v = M.views[idx];
  $("slider").value = String(idx + 1);

  $("date").textContent = new Date(`${d.date}T00:00:00Z`).toLocaleDateString("en-US", {
    year: "numeric", month: "short", day: "numeric", timeZone: "UTC",
  });
  $("dayinfo").innerHTML = C_(`Day ${d.day} of ${M.days.length} · ESP #${d.pump + 1} · age ${Math.max(d.age_days, 0)} d`);
  const status = $("status");
  status.textContent = { running: "Running", workover: "Workover", pulled: "Pulled", failed: "Failed" }[d.status] || d.status;
  status.className = `pill ${d.status}`;

  renderNow(idx, d, v);
  renderAssemblies(idx, d, v);

  // True lost production is simulator truth (A1): shown only when the truth toggle is on.
  $("cLost").textContent = $("showTruth").checked ? usd(M.truth?.days[idx]?.lost_production_usd) : "–";
  $("cWo").textContent = usd(d.cost_usd.interventions);

  const flaggedGauge = v.flagged.find((s) => s !== "flow") || null;
  lastSceneState = {
    running: v.running,
    status: d.status,
    flowFrac: flowFraction(d),
    stage: (STATUS[v.stage] || STATUS.unknown).key,
    motor: (STATUS[v.motor] || STATUS.unknown).key,
    overall: (STATUS[v.phiStatus] || STATUS.unknown).key,
    gaugeFlag: flaggedGauge,
    flowFlag: v.flagged.includes("flow"),
    selected,
  };
  scene.setState(lastSceneState);

  renderFeed(d.day);
  drawIndexChart("chartSwi", "swi", idx);
  drawIndexChart("chartBdi", "bdi", idx);
  if (selected) renderEvidence($("evidence"), selected, M, idx, evidenceOpts());
  if (infoPart) showInfo(infoPart);
}

const usd = (v) => (v == null ? "–" : `$${(v / 1000).toLocaleString("en-US", { maximumFractionDigits: 0 })}k`);

// Speed of the illustrative fluid particles, as a fraction of a new pump's rate. It follows the
// flowmeter reading as recorded (a flagged meter still blinks in 3D), never the simulator's
// hidden truth, so a real-data timeline without a `truth` field animates the same way.
// A day without a reading shows no flow rather than a guessed one.
function flowFraction(d) {
  const q = Number(d.measured?.flow_bpd);
  const ref = Number(M.site?.new_flow_bpd);
  if (!Number.isFinite(q) || !(ref > 0)) return 0;
  return Math.max(0, q / ref);
}

function evidenceOpts() {
  return { truth: $("showTruth").checked, decisionFor: myDecisionFor, kindLabel };
}

function renderNow(idx, d, v) {
  const st = STATUS[v.phiStatus] || STATUS.unknown;
  const col = STATUS_COLORS[st.key];
  const C = 314.16;
  const ring = $("ring");
  const unc = $("ringUnc");
  if (v.phi == null) {
    $("phiVal").textContent = "–";
    ring.style.strokeDashoffset = String(C);
    unc.style.strokeDasharray = `0 ${C}`;
  } else {
    $("phiVal").textContent = Math.round(v.phi);
    ring.style.strokeDashoffset = String(C * (1 - v.phi / 100));
    const lo = v.phiLo ?? v.phi;
    const hi = v.phiHi ?? v.phi;
    unc.style.strokeDasharray = `${(C * Math.max(hi - lo, 0)) / 100} ${C}`;
    unc.style.strokeDashoffset = String(-(C * lo) / 100);
  }
  ring.style.stroke = col;
  unc.style.stroke = col;
  $("phiStatus").innerHTML =
    chip(st) + (v.phi != null && v.phiLo != null ? ` <span class="muted">range ${U_(`${Math.round(v.phiLo)}–${Math.round(v.phiHi)}`)}</span>` : "");

  const lim = $("limiting");
  if (v.limiting) {
    const comp = v.limiting === "pump_stages" ? "pump" : "motor";
    const val = comp === "pump" ? `SWI ${E_(f.d1(v.swi))}` : `BDI ${E_(f.d1(v.bdi))}`;
    lim.innerHTML = `<button class="link strong" data-select="${comp}">${LIMITING[v.limiting]}</button> <span class="muted">${val}</span>`;
  } else {
    lim.innerHTML = v.running
      ? `<span class="muted">not named: ${v.phi == null ? "insufficient history" : "one assembly still unknown"}</span>`
      : `<span class="muted">–</span>`;
  }

  // remaining life: latest advisor run for this pump
  const adv = lastWith(M.days, idx, "advice");
  const rulEl = $("rul");
  const rul = adv?.rec.advice.rul;
  if (!v.running) rulEl.innerHTML = `<span class="muted">pump not running</span>`;
  else if (!adv) rulEl.innerHTML = `<span class="muted">${v.phi == null || v.phiStatus === "unknown" ? "insufficient history" : "awaiting the first assessment"}</span>`;
  else if (!rul) rulEl.innerHTML = `<span class="muted">not recorded (legacy run)</span>`;
  else {
    const when = adv.i === idx ? "" : ` <span class="muted">· assessed ${C_(`day ${adv.rec.day}`)}</span>`;
    if (rul.beyond_horizon || rul.median_days == null) {
      rulEl.innerHTML = `<b>Beyond ${C_(`${rul.horizon_days} d`)}</b> <span class="muted">${E_(`${Math.round((rul.operational_at_horizon ?? 0) * 100)} %`)} still running at the horizon</span>${when}`;
    } else {
      rulEl.innerHTML = `<b>${E_(`${rul.median_days} d`)}</b> <span class="muted">${C_(`${Math.round(rul.interval * 100)} %`)} PI ${U_(`${rul.low_days ?? "?"}–${rul.high_days ?? `>${rul.horizon_days}`} d`)} · ${rul.limiting_mode || "mixed modes"}</span>${when}`;
    }
  }

  // recommendation: the newest one in the last 3 weeks of this pump, else the advisor line
  const box = $("advisor");
  const recent = [...M.recs].reverse().find((r) => r.day <= d.day && d.day - r.day <= 21 && sameLife(r.day, idx));
  let alert = false;
  if (!v.running) {
    $("advKicker").textContent = "Status";
    $("adviceText").textContent = d.status === "failed" ? "The ESP failed in the hole. Waiting for a rig." : "Workover in progress: pulling the old ESP and running a new one.";
  } else if (recent) {
    const mine = myDecisionFor(recent);
    $("advKicker").innerHTML = C_(`Recommendation ${esc(recent.id)} · day ${recent.day}`);
    $("adviceText").innerHTML = `<b>${C_(`${esc(kindLabel(recent))}.`)}</b> <span class="muted">${mine ? (mine.approved ? "✓ you approved" : "✗ you rejected") : "awaiting your decision"}</span> <button class="link" data-rec="${esc(recent.id)}">Review evidence</button>`;
    alert = true;
  } else if (adv) {
    const a = adv.rec.advice;
    $("advKicker").textContent = "Advisor";
    $("adviceText").innerHTML = a.recommend_workover
      ? `<b>Pull now:</b> ${E_(`$${f.int(a.rate_now_usd_day)}/day`)} vs ${E_(`$${f.int(a.rate_run_to_failure_usd_day)}/day`)} if run to failure.`
      : `Keep running. Best time to pull: in about <b>${E_(`${a.best_pull_in_days} days`)}</b>. Failure risk within ${C_("30")} days: ${E_(`${Math.round(a.failure_prob_30d * 100)} %`)}.`;
    alert = a.recommend_workover;
  } else {
    $("advKicker").textContent = "Advisor";
    $("adviceText").textContent = "No recommendation until the engine has enough history.";
  }
  box.classList.toggle("alert", alert);
  $("phiNote").textContent = v.legacy
    ? "Legacy run: indices come from the Kalman estimate; per-component evidence was not recorded."
    : v.note ? cap(v.note) + "." : "";
}

function sameLife(day, idx) {
  for (let i = idx; i >= 0; i--) {
    if (M.days[i].day < day) return true;
    if (M.days[i].status !== "running") return M.days[i].day < day;
  }
  return true;
}

function buildAssemblies() {
  const ul = $("assemblies");
  ul.innerHTML = COMPONENTS.map(
    (c) => `<li><button class="asm" data-select="${c}" aria-pressed="false"><span class="asm-name">${COMPONENT_NAMES[c]}</span><span class="asm-val" id="val_${c}">–</span><span class="asm-st" id="st_${c}"></span></button></li>`
  ).join("");
}

function componentState(c, d, v) {
  // [status entry, value text]
  if (!v.running) return [STATUS.off, "–"];
  const m = d.measured || {};
  if (c === "pump") {
    const h = v.hyd;
    const val = v.swi != null ? `SWI ${pm(f.d1(v.swi), f.d1(2 * v.swiSd))}` : h ? `${E_(h.n_obs ?? 0)}/${C_(M.raw.phde_config?.min_history_obs ?? 14)} readings` : "–";
    return [STATUS[v.stage], val];
  }
  if (c === "motor") {
    const b = v.bear;
    let val = v.bdi != null ? `BDI ${pm(f.d1(v.bdi), f.d1(2 * v.bdiSd))}` : "–";
    if (b?.status === "projected") val += " · projected";
    if (b?.status === "unavailable") val = `no reading for ${E_(b.days_since_reading)} d`;
    return [STATUS[v.motor], val];
  }
  const key = { discharge_gauge: "discharge", intake_gauge: "intake", flowmeter: "flow" }[c];
  const s = v.sensors[key] || {};
  const st = SENSOR_STATUS[s.status] || SENSOR_STATUS.unknown;
  const reading = M_(key === "flow" ? `${f.int(m.flow_bpd)} BPD` : `${f.d1(key === "intake" ? m.intake_bar : m.discharge_bar)} bar`);
  const use = s.use && s.use !== "used" ? ` · ${s.use.replace("_", " ")}` : "";
  return [st, reading + use];
}

function renderAssemblies(idx, d, v) {
  for (const c of COMPONENTS) {
    const [st, val] = componentState(c, d, v);
    $(`val_${c}`).innerHTML = val;
    $(`st_${c}`).innerHTML = chip(st);
    const btn = document.querySelector(`.asm[data-select="${c}"]`);
    btn.setAttribute("aria-pressed", String(selected === c));
    btn.classList.toggle("sel", selected === c);
  }
}

function renderFeed(day) {
  const items = [];
  for (const ev of M.events) {
    if (ev.day > day) continue;
    const text = {
      install: `ESP ${C_(`#${(ev.pump ?? 0) + 1}`)} installed`,
      failure: `ESP failed: ${esc(ev.reason)}`,
      planned_workover: `Planned workover, ESP pulled at ${C_(`${ev.age_days} days`)}`,
      sensor_flag: `${esc(cap(SENSOR_NAME[ev.sensor] || ev.sensor))} disagrees with the well model`,
      sensor_recalibrated: `${esc(cap(SENSOR_NAME[ev.sensor] || ev.sensor))} recalibrated`,
      workover_approved: `Workover approved, rig on ${C_(`day ${ev.pull_day}`)}`,
      hydraulic_finding: `Head deficit above ${C_(`${Math.round((ev.threshold ?? 0) * 100)} %`)} for a week, sensors credible`,
      hydraulic_inspection: `Reference test: ${M_(f.pct(ev.reference_head_deficit))} deficit (twin ${E_(f.pct(ev.twin_head_deficit))}): ${E_(esc(ev.finding))}`,
    }[ev.event] || esc(ev.event.replace(/_/g, " "));
    const cls = { failure: "failure", sensor_flag: "flag", workover_approved: "rec", hydraulic_finding: "flag", hydraulic_inspection: "rec" }[ev.event] || "";
    items.push({ day: ev.day, html: text, cls });
  }
  for (const r of M.recs) {
    if (r.day > day) continue;
    const mine = myDecisionFor(r);
    const tail = mine ? ` · you ${mine.approved ? "approved" : "rejected"}` : "";
    items.push({ day: r.day, html: `${C_(`${esc(r.id)}: ${esc(kindLabel(r))}`)}${tail} <button class="link" data-rec="${esc(r.id)}">review</button>`, cls: "rec" });
  }
  items.sort((a, b) => b.day - a.day);
  $("events").innerHTML = items
    .map((it) => `<li class="${it.cls}"><span class="d">${C_(`day ${it.day}`)}</span><span>${it.html}</span></li>`)
    .join("");
}

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function drawIndexChart(id, key, idx) {
  const c = $(id);
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth || 300;
  const h = 88;
  if (c.width !== Math.round(w * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
  }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const s = M.series;
  const val = s[key];
  const sd = s[`${key}Sd`];
  const bench = key === "swi" ? s.kSwi : s.kBdi;
  const truth = key === "swi" ? s.tSwi : s.tBdi;
  const showBench = $("showBench").checked && M.engine === "phde";
  const showTruth = $("showTruth").checked;
  let top = 10;
  for (let i = 0; i < M.days.length; i++) {
    if (val[i] != null) top = Math.max(top, val[i] + 2 * (sd[i] ?? 0));
    if (showBench && bench[i] != null) top = Math.max(top, bench[i]);
    if (showTruth && truth[i] != null && M.views[i].running) top = Math.max(top, truth[i]);
  }
  const ymax = Math.min(100, top * 1.12);
  const L = 28, R = 6, T = 6, B = 14;
  const n = M.days.length;
  const X = (i) => L + (i / Math.max(n - 1, 1)) * (w - L - R);
  const Y = (v) => T + (1 - Math.min(v, ymax) / ymax) * (h - T - B);
  g.font = "10px ui-sans-serif, system-ui, sans-serif";
  g.strokeStyle = "rgba(203,213,225,0.10)";
  g.fillStyle = "#8b98a8";
  for (const fr of [0, 0.5, 1]) {
    const y = Y(fr * ymax);
    g.beginPath(); g.moveTo(L, y); g.lineTo(w - R, y); g.stroke();
    paintText(g, (fr * ymax).toFixed(0), 2, y + 3, "context", id);
  }
  // watch / alert levels of the component index (health = 100 - index)
  const cfg = M.ctx;
  for (const [lvl, col, lab] of [[100 - cfg.watchBelow, "rgba(224,160,64,0.6)", "watch"], [100 - cfg.alertBelow, "rgba(220,80,70,0.7)", "alert"]]) {
    if (lvl > ymax) continue;
    g.strokeStyle = col; g.setLineDash([3, 3]);
    g.beginPath(); g.moveTo(L, Y(lvl)); g.lineTo(w - R, Y(lvl)); g.stroke(); g.setLineDash([]);
    g.fillStyle = col; paintText(g, lab, w - R - g.measureText(lab).width, Y(lvl) - 2, "context", id);
  }
  // PHDE band and line, segment by segment (gaps = no index)
  let seg = [];
  const segs = [];
  for (let i = 0; i <= idx; i++) {
    if (val[i] != null) seg.push(i);
    else if (seg.length) { segs.push(seg); seg = []; }
  }
  if (seg.length) segs.push(seg);
  for (const sg of segs) {
    g.fillStyle = "rgba(124,196,232,0.20)";
    g.beginPath();
    sg.forEach((i, k) => (k ? g.lineTo(X(i), Y(val[i] + 2 * sd[i])) : g.moveTo(X(i), Y(val[i] + 2 * sd[i]))));
    for (let k = sg.length - 1; k >= 0; k--) g.lineTo(X(sg[k]), Y(Math.max(0, val[sg[k]] - 2 * sd[sg[k]])));
    g.closePath(); g.fill();
  }
  const line = (arr, col, wd, dash, ok = () => true) => {
    g.strokeStyle = col; g.lineWidth = wd; g.setLineDash(dash);
    g.beginPath();
    let pen = false;
    for (let i = 0; i <= idx; i++) {
      if (arr[i] == null || !ok(i)) { pen = false; continue; }
      pen ? g.lineTo(X(i), Y(arr[i])) : g.moveTo(X(i), Y(arr[i]));
      pen = true;
    }
    g.stroke(); g.setLineDash([]);
  };
  if (showTruth) line(truth, "rgba(241,245,249,0.8)", 1, [], (i) => M.views[i].running);
  if (showBench) line(bench, "#c4a7e7", 1.2, [4, 3]);
  line(val, "#7cc4e8", 1.8, []);
  g.strokeStyle = "rgba(241,245,249,0.55)"; g.lineWidth = 1;
  g.beginPath(); g.moveTo(X(idx), T); g.lineTo(X(idx), h - B); g.stroke();
  g.fillStyle = "#8b98a8";
  paintText(g, "day 1", L, h - 2, "context", id);
  const endTxt = `day ${n}`;
  paintText(g, endTxt, w - R - g.measureText(endTxt).width, h - 2, "context", id);
}

// ------------------------------------------------------------- selection

function select(comp, { focus = true } = {}) {
  if (!COMPONENTS.includes(comp)) return;
  selected = comp;
  infoPart = null;
  $("info").classList.add("hidden");
  $("evidence").classList.remove("hidden");
  document.body.classList.add("has-sel");
  if (focus) {
    scene.focus(comp);
    document.querySelectorAll("[data-view]").forEach((x) => x.classList.remove("active"));
  }
  render(true);
}

function clearSelection() {
  selected = null;
  $("evidence").classList.add("hidden");
  document.body.classList.remove("has-sel");
  render(true);
}

// ---------------------------------------------------------------- labels

const labelEls = {};
function buildLabels() {
  const layer = $("labels");
  for (const [anchor, text, comp] of LABELS) {
    const el = document.createElement(comp ? "button" : "div");
    el.className = `lbl${comp ? " comp" : ""}`;
    el.innerHTML = `${comp ? '<span class="sym" aria-hidden="true"></span>' : ""}${text}`;
    if (comp) el.setAttribute("aria-label", `Select ${text}`);
    el.addEventListener("click", () => (comp ? select(comp) : showInfo(anchor)));
    layer.appendChild(el);
    labelEls[anchor] = { el, comp };
  }
}

function placeLabels() {
  const idx = M ? currentIndex() : 0;
  for (const [anchor] of LABELS) {
    const { el, comp } = labelEls[anchor];
    // status first, so a label that is off-screen never keeps a stale status
    if (comp && M) {
      const [st] = componentState(comp, M.days[idx], M.views[idx]);
      const sym = el.querySelector(".sym");
      sym.textContent = st.sym;
      sym.className = `sym s-${st.key}`;
      el.title = st.label;
      el.classList.toggle("sel", selected === comp);
    }
    const p = scene.project(anchor);
    if (!p) { el.style.display = "none"; continue; }
    el.style.display = "";
    el.style.left = `${p.x}px`;
    el.style.top = `${p.y}px`;
  }
  requestAnimationFrame(placeLabels);
}

function showInfo(part) {
  if (part === "limits") {
    infoPart = part;
    $("infoTitle").textContent = "What this viewer does not show";
    $("infoBody").innerHTML = LIMITS.map((x) => `• ${esc(x)}`).join("<br />");
    $("info").classList.remove("hidden");
    return;
  }
  const entry = PARTS[part === "reservoir" ? "tubing" : part];
  if (!entry || !M) return;
  infoPart = part;
  const d = M.days[currentIndex()];
  const m = d.measured || {};
  const vals = {
    rpm: C_(f.int(M.site.speed_rpm)),
    flow: M_(f.int(m.flow_bpd)),
    pin: M_(f.d1(m.intake_bar)),
  };
  const title = part === "reservoir" ? "Reservoir" : entry[0];
  const body = part === "reservoir"
    ? `Oil-bearing sandstone at about ${C_("1,500 m")} (depth not to scale). Liquid flows in through the perforations; the more the pump draws down the intake pressure, the more the well delivers.`
    : esc(entry[1]).replace(/\{(\w+)\}/g, (_, k) => vals[k] ?? "–");
  $("infoTitle").textContent = title;
  $("infoBody").innerHTML = body;
  $("info").classList.remove("hidden");
}

// ------------------------------------------------------------- decisions

const runKey = () => (M ? `${M.scenarioName}:${M.raw.policy}:${M.raw.scenario?.seed}:${M.days.length}` : "");

function myDecisions() {
  try { return JSON.parse(store.get(STORE_KEY) || "[]"); } catch { return []; }
}
function myDecisionFor(r) {
  return myDecisions().find((x) => x.recommendation_id === r.id && x.run === runKey()) || null;
}
function saveDecision(rec) {
  const all = myDecisions().filter((x) => !(x.recommendation_id === rec.recommendation_id && x.run === rec.run));
  all.push(rec);
  store.set(STORE_KEY, JSON.stringify(all));
  $("myCount").textContent = String(all.length);
}

const pct = (v) => `${(v * 100).toFixed(1)} %`;
const EVIDENCE_NAMES = {
  engine: ["Condition engine", (v) => (v === "phde" ? "PHDE" : "Kalman benchmark")],
  failure_prob_30d: ["Failure risk within 30 days", (v) => `${Math.round(v * 100)} %`],
  rate_now_usd_day: ["Expected cost if pulled now", (v) => `$${f.int(v)}/day`],
  rate_run_to_failure_usd_day: ["Expected cost if run to failure", (v) => `$${f.int(v)}/day`],
  rul_median_days: ["Remaining life (median)", (v) => `${v} days`],
  limiting_mode: ["Limiting failure mode", (v) => v],
  phi: ["Pump Health Index", (v) => `${v} / 100`],
  swi: ["Stage Wear Index", (v) => `${v} / 100`],
  bdi: ["Bearing Damage Index", (v) => `${v} / 100`],
  estimated_wear: ["Estimated stage wear (head loss)", pct],
  estimated_bearing: ["Estimated bearing damage", (v) => v.toFixed(3)],
  estimated_bias: ["Estimated gauge drift", (v) => `${v.toFixed(2)} bar`],
  measured_bar: ["Gauge reading", (v) => `${v.toFixed(2)} bar`],
  well_model_bar: ["Well model at the measured rate", (v) => `${v.toFixed(2)} bar`],
  residual_bar: ["Residual", (v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)} bar`],
  ewma_sigma: ["Smoothed residual (EWMA)", (v) => `${v.toFixed(2)}σ`],
  limit_sigma: ["Flag limit", (v) => `±${v.toFixed(2)}σ`],
  fault_match: ["Fault pattern match", (o) => Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, x]) => `${SENSOR_NAME[k] || k} ${x.toFixed(2)}`).join(" · ")],
  phde_use: ["PHDE use of the reading", (v) => USE_TEXT[v] || v],
  head_deficit_raw: ["Head deficit from the raw reading", pct],
  head_deficit_validated: ["Head deficit, validated", pct],
  threshold: ["Inspection threshold", pct],
  sustained_days: ["Days with the lower bound above it", (v) => String(v)],
  head_deficit_trend: ["Head deficit (robust trend)", pct],
  head_deficit_trend_sd: ["Trend uncertainty (1σ)", pct],
  expected_head_m: ["Expected head at the measured rate", (v) => `${f.int(v)} m`],
  measured_head_m: ["Measured head", (v) => `${f.int(v)} m`],
  head_residual_m: ["Head residual", (v) => `${v >= 0 ? "+" : "−"}${f.int(Math.abs(v))} m`],
  wear_rate_per_day: ["Wear rate", (v) => `${(v * 3000).toFixed(2)} pp / 30 d`],
  trend_readings: ["Readings in the trend", (v) => String(v)],
  sensors_credible: ["Flow and pressure readings credible", (v) => (v ? "yes" : "no")],
  ewma_intake_sigma: ["Intake gauge EWMA", (v) => `${v.toFixed(2)}σ`],
  ewma_discharge_sigma: ["Discharge gauge EWMA", (v) => `${v.toFixed(2)}σ`],
};
// `true_bias` is simulator truth that timelines written before v0.6 Phase A put in a sensor
// recommendation's evidence. It is never shown in the approval dialog.
const HIDDEN_EVIDENCE = new Set(["component", "rul_low_days", "rul_high_days", "rul_interval", "true_bias"]);

// Layer of a recommendation's evidence value, as tagged in docs/twin-timeline-schema.md
// (decisions/*/evidence/*).
function evidenceLayer(k) {
  if (k === "measured_bar" || k === "measured_head_m") return "measurement";
  if (k === "well_model_bar" || k === "expected_head_m") return "physics_prediction";
  if (k.endsWith("_sd") || k === "rul_low_days" || k === "rul_high_days") return "uncertainty";
  if (["threshold", "limit_sigma", "rul_interval", "engine", "component"].includes(k)) return "context";
  return "estimate";
}

let openRec = null;
function openDecision(rec) {
  openRec = rec;
  playing = false;
  $("play").textContent = "▶";
  $("mKicker").innerHTML = C_(`Recommendation ${esc(rec.id)} · day ${rec.day}`);
  $("mTitle").innerHTML = C_(esc(kindLabel(rec)));
  $("mMsg").innerHTML = E_(esc(cap(rec.message) + "."));
  const ev = rec.evidence || {};
  const rows = [];
  for (const [k, v] of Object.entries(ev)) {
    if (HIDDEN_EVIDENCE.has(k) || v == null) continue;
    const [label, fn] = EVIDENCE_NAMES[k] || [k.replace(/_/g, " "), (x) => (typeof x === "object" ? JSON.stringify(x) : String(x))];
    rows.push(`<tr><td>${C_(esc(label))}</td><td>${L(evidenceLayer(k), esc(fn(v)))}</td></tr>`);
    if (k === "rul_median_days" && ev.rul_low_days != null) {
      rows.push(`<tr><td>${C_(`${Math.round((ev.rul_interval ?? 0.8) * 100)} %`)} prediction interval</td><td>${U_(`${ev.rul_low_days}–${ev.rul_high_days ?? "?"} days`)}</td></tr>`);
    }
  }
  $("mEvidence").innerHTML = rows.join("");
  $("mShow").classList.toggle("hidden", !rec.component);
  $("mShow").textContent = rec.component ? `Show the ${COMPONENT_NAMES[rec.component].toLowerCase()} evidence on the 3D model →` : "";
  $("mName").value = store.get("pumpguard.operator") || "";
  $("mComment").value = "";
  $("modal").classList.remove("hidden");
  $("mName").focus();
}

function decide(approved) {
  const name = $("mName").value.trim();
  if (!name) {
    $("mName").focus();
    $("mName").placeholder = "a decision needs your name";
    return;
  }
  store.set("pumpguard.operator", name);
  saveDecision({
    recommendation_id: openRec.id,
    approved,
    operator: name,
    decided_at: new Date().toISOString(),
    comment: $("mComment").value.trim(),
    run: runKey(),
    kind: openRec.kind,
    target: openRec.target,
    component: openRec.component,
    day: openRec.day,
  });
  closeDecision();
  render(true);
}
function closeDecision() {
  $("modal").classList.add("hidden");
  openRec = null;
}

function showMine() {
  const list = myDecisions();
  $("mineList").innerHTML = list.length
    ? list
        .map((x) => `<li>${C_(`<b>${x.approved ? "Approved" : "Rejected"}</b> ${esc(x.recommendation_id)} (${esc(x.kind)} ${esc(x.target)}, day ${x.day}) by ${esc(x.operator)} at ${esc(x.decided_at.replace("T", " ").slice(0, 16))} UTC${x.comment ? `: “${esc(x.comment)}”` : ""}`)}</li>`)
        .join("")
    : "<li>No decisions yet. Play the timeline: the twin will ask you.</li>";
  $("mine").classList.remove("hidden");
}

function exportMine() {
  const lines = myDecisions().map((x) => JSON.stringify({ type: "decision", ...x })).join("\n") + "\n";
  try {
    const blob = new Blob([lines], { type: "application/x-ndjson" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "my_decisions.jsonl";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  } catch {
    navigator.clipboard?.writeText(lines).then(() => toast("Decisions copied to the clipboard as JSONL."));
  }
}

// ------------------------------------------------------------------ loop

let lastT = performance.now();
function tick(t) {
  const dt = Math.min((t - lastT) / 1000, 0.1);
  lastT = t;
  if (playing && M) {
    const before = Math.floor(dayF);
    dayF = Math.min(M.days.length, dayF + dt * Number($("speed").value));
    const after = Math.floor(dayF);
    if ($("pauseOnRec").checked) {
      const hit = M.recs.find((r) => r.day > before && r.day <= after && !handledRecs.has(r.id));
      if (hit) {
        dayF = hit.day;
        handledRecs.add(hit.id);
        if (hit.component) select(hit.component);
        render();
        openDecision(hit);
      }
    }
    if (dayF >= M.days.length) {
      playing = false;
      $("play").textContent = "↺";
    }
  }
  render();
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------ wire

async function switchRun(id) {
  try {
    const [rid, raw] = await fetchRun(id);
    const keep = selected;
    if (init(raw, rid) && keep) select(keep, { focus: false });
  } catch (err) {
    toast(`${err.message}. Serve this folder over HTTP (python -m http.server -d web).`);
  }
}

function wire() {
  $("runSel").innerHTML = RUNS.map((r) => `<option value="${r.id}">${esc(r.label)}</option>`).join("");
  $("runSel").addEventListener("change", (ev) => {
    if (ev.target.value !== "custom") switchRun(ev.target.value);
  });
  $("play").addEventListener("click", () => {
    if (dayF >= M.days.length) { dayF = 1; handledRecs = new Set(); }
    playing = !playing;
    $("play").textContent = playing ? "❚❚" : "▶";
    $("play").setAttribute("aria-label", playing ? "Pause" : "Play");
  });
  $("slider").addEventListener("input", (ev) => {
    dayF = Number(ev.target.value);
    render(true);
  });
  for (const b of document.querySelectorAll("[data-view]")) {
    b.addEventListener("click", () => {
      document.querySelectorAll("[data-view]").forEach((x) => x.classList.toggle("active", x === b));
      scene.setView(b.dataset.view);
    });
  }
  // delegated: any [data-select] selects a component, any [data-rec] opens a decision
  document.body.addEventListener("click", (ev) => {
    const s = ev.target.closest("[data-select]");
    if (s) { select(s.dataset.select); return; }
    const r = ev.target.closest("[data-rec]");
    if (r) {
      const rec = M?.recs.find((x) => x.id === r.dataset.rec);
      if (rec) openDecision(rec);
    }
  });
  $("showLabels").addEventListener("change", (ev) => $("labels").classList.toggle("off", !ev.target.checked));
  $("showTruth").addEventListener("change", () => render(true));
  $("showBench").addEventListener("change", () => render(true));
  $("infoClose").addEventListener("click", () => { $("info").classList.add("hidden"); infoPart = null; });
  $("evClose").addEventListener("click", clearSelection);
  $("mApprove").addEventListener("click", () => decide(true));
  $("mReject").addEventListener("click", () => decide(false));
  $("mLater").addEventListener("click", closeDecision);
  $("mShow").addEventListener("click", () => {
    const comp = openRec?.component;
    closeDecision();
    if (comp) select(comp);
  });
  $("myDecisionsBtn").addEventListener("click", showMine);
  $("limitsMore").addEventListener("click", () => showInfo("limits"));
  $("mineClose").addEventListener("click", () => $("mine").classList.add("hidden"));
  $("mineExport").addEventListener("click", exportMine);
  $("mineClear").addEventListener("click", () => {
    store.remove(STORE_KEY);
    $("myCount").textContent = "0";
    showMine();
    render(true);
  });
  $("fileInput").addEventListener("change", (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    file
      .text()
      .then((txt) => {
        if (init(JSON.parse(txt), "custom") && selected) select(selected, { focus: false });
      })
      .catch((err) => toast(`Could not read ${file.name}: ${err.message}`));
    ev.target.value = "";
  });
  window.addEventListener("keydown", (ev) => {
    if (ev.target instanceof HTMLInputElement && ev.target.type !== "range") return;
    if (ev.target instanceof HTMLSelectElement) return;
    if (ev.code === "Space") { ev.preventDefault(); $("play").click(); }
    if (ev.key === "Escape") {
      if (!$("modal").classList.contains("hidden")) closeDecision();
      else if (!$("mine").classList.contains("hidden")) $("mine").classList.add("hidden");
      else if (selected) clearSelection();
    }
  });
  scene.renderer.domElement.addEventListener("click", (ev) => {
    const part = scene.pick(ev.clientX, ev.clientY);
    if (!part) return;
    const comp = PART_TO_COMPONENT[part];
    if (comp) select(comp);
    else showInfo(part);
  });
  window.addEventListener("resize", () => render(true));
  $("myCount").textContent = String(myDecisions().length);
  keepViewsBelowHeader();
}

/**
 * The header and the view buttons are separate fixed panels, and the header wraps differently
 * with each font and width. Keep the view buttons just below the header, and the left-hand
 * evidence panel just below the view buttons (wide screens; on phones it is a bottom sheet).
 */
function keepViewsBelowHeader() {
  const header = document.querySelector(".header");
  const views = document.querySelector(".views");
  const root = document.documentElement.style;
  const place = () => {
    root.setProperty("--views-top", `${Math.ceil(header.getBoundingClientRect().bottom) + 8}px`);
    root.setProperty("--left-top", `${Math.ceil(views.getBoundingClientRect().bottom) + 6}px`);
  };
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(place);
    ro.observe(header);
    ro.observe(views);
  }
  window.addEventListener("resize", place);
  place();
}

async function main() {
  scene = createScene($("viewport"));
  // read-only hook for the end-to-end replay test (tests/e2e) and for debugging
  window.pumpguardViewer = {
    screenOf: (c) => scene.screenOf(c),
    pick: (x, y) => scene.pick(x, y),
    state: () => ({ run: runId, day: M ? M.days[currentIndex()].day : null, selected }),
    sceneState: () => (lastSceneState ? { ...lastSceneState } : null),
    paintedText,
  };
  buildLabels();
  wire();
  requestAnimationFrame(placeLabels);
  const params = new URLSearchParams(location.search);
  try {
    const [rid, raw] = await fetchRun(params.get("run") || "story");
    if (!init(raw, rid)) throw new Error("unreadable timeline");
  } catch (err) {
    $("loading").textContent = `${err.message}. Serve this folder over HTTP (python -m http.server -d web) or use "Load run…".`;
    return;
  }
  $("loading").classList.add("hidden");
  if (params.has("day")) { dayF = Number(params.get("day")); render(true); }
  if (params.has("view")) document.querySelector(`[data-view="${params.get("view")}"]`)?.click();
  if (params.has("select")) select(params.get("select"));
  if (params.has("play")) $("play").click();
  requestAnimationFrame(tick);
}

main();
