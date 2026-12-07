// PumpGuard ESP digital twin viewer: replays a `pumpguard twin run` timeline in 3D.

import { createScene, healthColor, HEALTH_COLORS } from "./scene.js";

const $ = (id) => document.getElementById(id);
const STORE_KEY = "pumpguard.twin.decisions";

const PARTS = {
  wellhead: ["Wellhead & christmas tree", "Valves that control the well at surface. The wing valve sends the produced liquid into the flowline."],
  vsd: ["Variable speed drive (VSD)", "Powers the ESP motor and sets its speed ({rpm} rpm). It trips the pump on underload. The screen shows the twin's estimated health."],
  transformer: ["Step-up transformer", "Raises the drive voltage for the long power cable down to the motor."],
  junction: ["Junction (vent) box", "Where the surface and downhole power cables meet. It lets gas that migrates up the cable escape safely."],
  cable: ["ESP power cable", "Strapped to the tubing all the way down to the motor."],
  flowline: ["Flowline", "Carries the produced liquid (oil and water) to the separator."],
  separator: ["Separator", "Splits gas, oil and water. Its flowmeter gives the daily liquid rate the twin uses: {flow} BPD today."],
  tank: ["Storage tanks", "Oil storage before export."],
  casing: ["Casing", "Steel pipe cemented in the hole. Drawn transparent so you can see the string inside."],
  tubing: ["Production tubing", "The pump lifts the well's liquid to surface inside it. True rate today: {trueflow} BPD."],
  discharge: ["Discharge head", "Top of the pump, where the tubing starts."],
  discharge_gauge: ["Discharge pressure gauge", "Reads {pout} bar today. The twin checks it against the tubing model (wellhead + hydrostatic + friction). A drifting gauge blinks amber."],
  pump: ["Multistage centrifugal pump", "{stages} stages in the model (14 drawn). Each stage adds head; sand wears them. Colour = stage health. Twin estimate: {wear} of head lost."],
  intake: ["Pump intake", "Well fluid enters the pump here. Intake pressure today: {pin} bar."],
  seal: ["Seal section (protector)", "Keeps well fluid out of the motor oil and carries the pump's thrust."],
  motor: ["Motor and bearings", "Colour = bearing health. The twin's extended Kalman filter reads the vibration channel: estimated damage {bear} (fails at 1.0)."],
  sensor: ["Downhole sensor", "Measures intake and discharge pressure and vibration at the pump. Intake reading: {pin} bar."],
  esp: ["ESP string", "Electric submersible pump: pump, intake, seal and motor, hung on the tubing."],
  worker: ["Field operator", "In this demo you play the operator: every recommendation from the twin waits for your decision."],
};

const LABELS = [
  ["wellhead", "Wellhead"],
  ["vsd", "VSD"],
  ["transformer", "Transformer"],
  ["separator", "Separator"],
  ["discharge_gauge", "Discharge gauge"],
  ["pump", "Pump stages"],
  ["motor", "Motor & bearings"],
  ["sensor", "Downhole sensor"],
  ["reservoir", "Reservoir"],
];

const fmt = {
  int: (v) => (v == null || Number.isNaN(v) ? "-" : Math.round(v).toLocaleString("en-US")),
  f1: (v) => (v == null ? "-" : v.toFixed(1)),
  pct: (v) => (v == null ? "-" : `${Math.round(v * 100)}%`),
  usd: (v) => (v == null ? "-" : `$${(v / 1000).toLocaleString("en-US", { maximumFractionDigits: 0 })}k`),
};

let doc = null;
let days = [];
let recs = [];
let dayF = 1;
let playing = false;
let lastShown = -1;
let handledRecs = new Set();
let scene = null;
let selectedPart = null;
let yMax = { wear: 0.1, bearing: 1 };

// ------------------------------------------------------------------ data

async function loadDefault() {
  const res = await fetch("data/twin_timeline.json");
  if (!res.ok) throw new Error(`could not load data/twin_timeline.json (${res.status})`);
  return res.json();
}

function init(data) {
  if (!data || data.synthetic !== true || !Array.isArray(data.days)) {
    alert("This file is not a PumpGuard twin timeline (expected 'synthetic: true' and 'days').");
    return;
  }
  doc = data;
  days = data.days;
  recs = (data.decisions || []).filter((r) => r.type === "recommendation");
  handledRecs = new Set();
  dayF = 1;
  lastShown = -1;
  playing = false;
  $("play").textContent = "▶";
  const slider = $("slider");
  slider.max = String(days.length);
  slider.value = "1";

  const est = days.filter((d) => d.estimate);
  const top = (k, sd) =>
    Math.max(...est.map((d) => Math.max(d.truth[k], d.estimate[k] + 2 * d.estimate[sd])), 0.01);
  yMax = { wear: top("wear", "wear_sd") * 1.1, bearing: Math.max(1, top("bearing", "bearing_sd")) * 1.05 };

  const marks = $("marks");
  marks.innerHTML = "";
  for (const ev of data.events) {
    if (!["failure", "planned_workover", "sensor_flag", "workover_approved"].includes(ev.event)) continue;
    const i = document.createElement("i");
    i.className = ev.event;
    i.style.left = `${((ev.day - 1) / Math.max(days.length - 1, 1)) * 100}%`;
    i.title = `day ${ev.day}: ${ev.event.replace(/_/g, " ")}`;
    marks.appendChild(i);
  }
  $("disclaimer").textContent = data.disclaimer;
  render(true);
}

// ---------------------------------------------------------------- render

function currentIndex() {
  return Math.max(0, Math.min(days.length - 1, Math.floor(dayF) - 1));
}

function lastWith(idx, key) {
  for (let i = idx; i >= 0; i--) {
    if (days[i][key]) return days[i];
    if (days[i].status !== "running") return null;
  }
  return null;
}

function render(force = false) {
  if (!doc) return;
  const idx = currentIndex();
  if (idx === lastShown && !force) return;
  lastShown = idx;
  const d = days[idx];
  $("slider").value = String(idx + 1);

  $("date").textContent = new Date(`${d.date}T00:00:00Z`).toLocaleDateString("en-US", {
    year: "numeric", month: "short", day: "numeric", timeZone: "UTC",
  });
  $("dayinfo").textContent = `Day ${d.day} of ${days.length} · ESP #${d.pump + 1} · age ${Math.max(d.age_days, 0)} d`;
  const status = $("status");
  status.textContent = { running: "Running", workover: "Workover", pulled: "Pulled", failed: "Failed" }[d.status] || d.status;
  status.className = `pill ${d.status}`;

  const e = d.estimate;
  const m = d.measured;
  const health = e ? e.health : null;
  $("healthPct").textContent = health == null ? "-" : `${Math.round(health * 100)}%`;
  const ring = $("ring");
  ring.style.strokeDashoffset = String(314.16 * (1 - (health ?? 0)));
  ring.style.stroke = health == null ? "#64748b" : `#${healthColor(health).getHexString()}`;
  setBar("stageBar", "stageTxt", e?.hydraulic_health);
  setBar("bearBar", "bearTxt", e?.bearing_health);

  $("kFlow").textContent = fmt.int(m?.flow_bpd);
  $("kVib").textContent = fmt.f1(m?.vibration_env_bpfo);
  $("kIn").textContent = fmt.f1(m?.intake_bar);
  $("kOut").textContent = fmt.f1(m?.discharge_bar);
  const flagged = e?.flagged || [];
  $("kpiIn").classList.toggle("flag", flagged.includes("intake"));
  $("kpiOut").classList.toggle("flag", flagged.includes("discharge"));

  $("cLost").textContent = fmt.usd(d.cost_usd.lost_production);
  $("cWo").textContent = fmt.usd(d.cost_usd.interventions);

  const adv = lastWith(idx, "advice")?.advice;
  const recToday = recs.find((r) => r.day === d.day);
  const box = $("advisor");
  box.classList.toggle("alert", Boolean(adv?.recommend_workover) || recToday?.kind === "workover");
  if (d.status !== "running") {
    $("adviceText").textContent = d.status === "failed" ? "The ESP failed in the hole. Waiting for a rig." : "Workover in progress: pulling the old ESP and running a new one.";
  } else if (adv) {
    const risk = `${Math.round(adv.failure_prob_30d * 100)}%`;
    $("adviceText").innerHTML = adv.recommend_workover
      ? `<b>Recommend a workover now.</b> Expected cost $${fmt.int(adv.rate_now_usd_day)}/day if pulled now vs $${fmt.int(adv.rate_run_to_failure_usd_day)}/day if run to failure. Failure risk within 30 days: <b>${risk}</b>.`
      : `Keep running. Best time to pull: in about <b>${adv.best_pull_in_days} days</b>. Failure risk within 30 days: ${risk}.`;
  } else {
    $("adviceText").textContent = "Waiting for the first assessment.";
  }

  const trueFlow = d.truth.flow_bpd;
  scene.setState({
    running: d.status === "running",
    status: d.status,
    flowFrac: trueFlow / (doc.site.new_flow_bpd || 1),
    stageHealth: e ? e.hydraulic_health : 1,
    bearingHealth: e ? e.bearing_health : 1,
    gaugeFlag: flagged.find((s) => s !== "flow") || null,
  });

  renderFeed(d.day);
  drawChart("chartWear", "wear", "wear_sd", idx, yMax.wear, (v) => `${(v * 100).toFixed(0)}%`);
  drawChart("chartBear", "bearing", "bearing_sd", idx, yMax.bearing, (v) => v.toFixed(1), 1.0);
  if (selectedPart) showInfo(selectedPart);
}

function setBar(barId, txtId, v) {
  const bar = $(barId);
  bar.style.width = `${Math.round((v ?? 0) * 100)}%`;
  bar.style.background = v == null ? "#64748b" : `#${healthColor(v).getHexString()}`;
  $(txtId).textContent = v == null ? "-" : `${Math.round(v * 100)}%`;
}

function renderFeed(day) {
  const items = [];
  for (const ev of doc.events) {
    if (ev.day > day) continue;
    const text = {
      install: `ESP #${(ev.pump ?? 0) + 1} installed`,
      failure: `ESP failed: ${ev.reason}`,
      planned_workover: `Planned workover, ESP pulled at ${ev.age_days} days`,
      sensor_flag: `${cap(ev.sensor)} reading disagrees with the well model`,
      sensor_recalibrated: `${cap(ev.sensor)} recalibrated`,
      workover_approved: `Workover approved, rig on day ${ev.pull_day}`,
    }[ev.event] || ev.event;
    const cls = { failure: "failure", sensor_flag: "flag", workover_approved: "rec" }[ev.event] || "";
    items.push({ day: ev.day, text, cls });
  }
  for (const r of recs) {
    if (r.day > day) continue;
    const mine = myDecisions().find((x) => x.recommendation_id === r.id && x.run === runKey());
    const tail = mine ? ` · you ${mine.approved ? "approved" : "rejected"}` : "";
    items.push({ day: r.day, text: `${r.id}: ${r.kind === "workover" ? "workover" : `recalibrate ${r.target}`} recommended${tail}`, cls: "rec" });
  }
  items.sort((a, b) => b.day - a.day);
  $("events").innerHTML = items
    .map((it) => `<li class="${it.cls}"><span class="d">day ${it.day}</span><span>${it.text}</span></li>`)
    .join("");
}

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

function drawChart(id, key, sdKey, idx, ymax, tick, limit = null) {
  const c = $(id);
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth;
  const h = 92;
  if (c.width !== Math.round(w * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
  }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const L = 30, R = 6, T = 6, B = 14;
  const X = (i) => L + (i / Math.max(days.length - 1, 1)) * (w - L - R);
  const Y = (v) => T + (1 - v / ymax) * (h - T - B);

  g.strokeStyle = "rgba(255,255,255,0.07)";
  g.fillStyle = "#94a3b8";
  g.font = "10px Inter, system-ui, sans-serif";
  for (const f of [0, 0.5, 1]) {
    const y = Y(f * ymax);
    g.beginPath(); g.moveTo(L, y); g.lineTo(w - R, y); g.stroke();
    g.fillText(tick(f * ymax), 2, y + 3);
  }
  if (limit != null && limit <= ymax) {
    g.strokeStyle = "rgba(248,113,113,0.6)";
    g.setLineDash([4, 3]);
    g.beginPath(); g.moveTo(L, Y(limit)); g.lineTo(w - R, Y(limit)); g.stroke();
    g.setLineDash([]);
  }

  const segs = [];
  let cur = [];
  for (let i = 0; i <= idx; i++) {
    if (days[i].estimate) cur.push(i);
    else if (cur.length) { segs.push(cur); cur = []; }
  }
  if (cur.length) segs.push(cur);

  for (const s of segs) {
    g.fillStyle = "rgba(56,189,248,0.22)";
    g.beginPath();
    s.forEach((i, k) => {
      const e = days[i].estimate;
      const y = Y(Math.min(ymax, e[key] + 2 * e[sdKey]));
      k ? g.lineTo(X(i), y) : g.moveTo(X(i), y);
    });
    for (let k = s.length - 1; k >= 0; k--) {
      const e = days[s[k]].estimate;
      g.lineTo(X(s[k]), Y(Math.max(0, e[key] - 2 * e[sdKey])));
    }
    g.closePath();
    g.fill();
    if ($("showTruth").checked) {
      g.strokeStyle = "rgba(226,232,240,0.75)";
      g.lineWidth = 1.2;
      g.beginPath();
      s.forEach((i, k) => (k ? g.lineTo(X(i), Y(days[i].truth[key])) : g.moveTo(X(i), Y(days[i].truth[key]))));
      g.stroke();
    }
    g.strokeStyle = "#38bdf8";
    g.lineWidth = 1.8;
    g.beginPath();
    s.forEach((i, k) => (k ? g.lineTo(X(i), Y(days[i].estimate[key])) : g.moveTo(X(i), Y(days[i].estimate[key]))));
    g.stroke();
  }
  g.strokeStyle = "rgba(255,255,255,0.5)";
  g.beginPath(); g.moveTo(X(idx), T); g.lineTo(X(idx), h - B); g.stroke();
  g.fillStyle = "#94a3b8";
  g.fillText("day 1", L, h - 2);
  const endTxt = `day ${days.length}`;
  g.fillText(endTxt, w - R - g.measureText(endTxt).width, h - 2);
}

// ---------------------------------------------------------------- labels

const labelEls = {};
function buildLabels() {
  const layer = $("labels");
  for (const [part, text] of LABELS) {
    const el = document.createElement("div");
    el.className = "lbl";
    el.innerHTML = `${part === "pump" || part === "motor" ? '<span class="dot"></span>' : ""}${text}`;
    el.addEventListener("click", () => showInfo(part));
    layer.appendChild(el);
    labelEls[part] = el;
  }
}

function placeLabels() {
  for (const [part] of LABELS) {
    const el = labelEls[part];
    const p = scene.project(part);
    if (!p) { el.style.display = "none"; continue; }
    el.style.display = "";
    el.style.left = `${p.x}px`;
    el.style.top = `${p.y}px`;
  }
  const d = doc && days[currentIndex()];
  const e = d?.estimate;
  if (e) {
    labelEls.pump.querySelector(".dot").style.background = `#${healthColor(e.hydraulic_health).getHexString()}`;
    labelEls.motor.querySelector(".dot").style.background = `#${healthColor(e.bearing_health).getHexString()}`;
  }
  requestAnimationFrame(placeLabels);
}

function showInfo(part) {
  const entry = PARTS[part === "reservoir" ? "tubing" : part];
  if (!entry || !doc) return;
  selectedPart = part;
  const d = days[currentIndex()];
  const e = d.estimate || {};
  const m = d.measured || {};
  const vals = {
    rpm: fmt.int(doc.site.speed_rpm),
    stages: doc.site.n_stages,
    flow: fmt.int(m.flow_bpd),
    trueflow: fmt.int(d.truth.flow_bpd),
    pout: fmt.f1(m.discharge_bar),
    pin: fmt.f1(m.intake_bar),
    wear: e.wear == null ? "-" : `${(e.wear * 100).toFixed(1)}% ± ${(2 * e.wear_sd * 100).toFixed(1)}%`,
    bear: e.bearing == null ? "-" : `${e.bearing.toFixed(2)} ± ${(2 * e.bearing_sd).toFixed(2)}`,
  };
  const title = part === "reservoir" ? "Reservoir" : entry[0];
  const body = part === "reservoir"
    ? "Oil-bearing sandstone at about 1,500 m (depth not to scale). Liquid flows in through the perforations; the more the pump draws down the intake pressure, the more the well delivers."
    : entry[1].replace(/\{(\w+)\}/g, (_, k) => vals[k] ?? "-");
  $("infoTitle").textContent = title;
  $("infoBody").textContent = body;
  $("info").classList.remove("hidden");
}

// ------------------------------------------------------------- decisions

const runKey = () => (doc ? `${doc.policy}:${doc.scenario?.seed}:${doc.days.length}` : "");

function myDecisions() {
  try { return JSON.parse(localStorage.getItem(STORE_KEY) || "[]"); } catch { return []; }
}
function saveDecision(rec) {
  const all = myDecisions().filter((x) => !(x.recommendation_id === rec.recommendation_id && x.run === rec.run));
  all.push(rec);
  localStorage.setItem(STORE_KEY, JSON.stringify(all));
  $("myCount").textContent = String(all.length);
}

let openRec = null;
function openDecision(rec) {
  openRec = rec;
  playing = false;
  $("play").textContent = "▶";
  $("mKicker").textContent = `Recommendation ${rec.id} · day ${rec.day}`;
  $("mTitle").textContent = rec.kind === "workover" ? `Pull ${rec.target} (workover)` : `Recalibrate the ${rec.target} sensor`;
  $("mMsg").textContent = cap(rec.message) + ".";
  const names = {
    failure_prob_30d: ["Failure risk within 30 days", (v) => `${Math.round(v * 100)}%`],
    rate_now_usd_day: ["Expected cost if pulled now", (v) => `$${fmt.int(v)}/day`],
    rate_run_to_failure_usd_day: ["Expected cost if run to failure", (v) => `$${fmt.int(v)}/day`],
    estimated_wear: ["Estimated stage wear", (v) => `${(v * 100).toFixed(1)}%`],
    estimated_bearing: ["Estimated bearing damage", (v) => v.toFixed(2)],
    estimated_bias: ["Estimated drift", (v) => `${v.toFixed(2)} bar`],
    true_bias: ["True drift (simulator only)", (v) => `${v.toFixed(2)} bar`],
  };
  $("mEvidence").innerHTML = Object.entries(rec.evidence || {})
    .map(([k, v]) => {
      const [label, f] = names[k] || [k, (x) => String(x)];
      return `<tr><td>${label}</td><td>${f(v)}</td></tr>`;
    })
    .join("");
  $("mName").value = localStorage.getItem("pumpguard.operator") || "";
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
  localStorage.setItem("pumpguard.operator", name);
  saveDecision({
    recommendation_id: openRec.id,
    approved,
    operator: name,
    decided_at: new Date().toISOString(),
    comment: $("mComment").value.trim(),
    run: runKey(),
    kind: openRec.kind,
    target: openRec.target,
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
        .map((x) => `<li><b>${x.approved ? "Approved" : "Rejected"}</b> ${x.recommendation_id} (${x.kind} ${x.target}, day ${x.day}) by ${escapeHtml(x.operator)} at ${x.decided_at.replace("T", " ").slice(0, 16)} UTC${x.comment ? `: “${escapeHtml(x.comment)}”` : ""}</li>`)
        .join("")
    : "<li>No decisions yet. Play the timeline: the twin will ask you.</li>";
  $("mine").classList.remove("hidden");
}
const escapeHtml = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function exportMine() {
  const lines = myDecisions().map((x) => JSON.stringify({ type: "decision", ...x })).join("\n");
  const blob = new Blob([lines + "\n"], { type: "application/x-ndjson" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "my_decisions.jsonl";
  a.click();
  URL.revokeObjectURL(a.href);
}

// ------------------------------------------------------------------ loop

let lastT = performance.now();
function tick(t) {
  const dt = Math.min((t - lastT) / 1000, 0.1);
  lastT = t;
  if (playing && doc) {
    const before = Math.floor(dayF);
    dayF = Math.min(days.length, dayF + dt * Number($("speed").value));
    const after = Math.floor(dayF);
    if ($("pauseOnRec").checked) {
      const hit = recs.find((r) => r.day > before && r.day <= after && !handledRecs.has(r.id));
      if (hit) {
        dayF = hit.day;
        handledRecs.add(hit.id);
        render();
        openDecision(hit);
      }
    }
    if (dayF >= days.length) {
      playing = false;
      $("play").textContent = "↺";
    }
  }
  render();
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------ wire

function wire() {
  $("play").addEventListener("click", () => {
    if (dayF >= days.length) { dayF = 1; handledRecs = new Set(); }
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
  $("showLabels").addEventListener("change", (ev) => $("labels").classList.toggle("off", !ev.target.checked));
  $("showTruth").addEventListener("change", () => render(true));
  $("infoClose").addEventListener("click", () => { $("info").classList.add("hidden"); selectedPart = null; });
  $("mApprove").addEventListener("click", () => decide(true));
  $("mReject").addEventListener("click", () => decide(false));
  $("mLater").addEventListener("click", closeDecision);
  $("myDecisionsBtn").addEventListener("click", showMine);
  $("mineClose").addEventListener("click", () => $("mine").classList.add("hidden"));
  $("mineExport").addEventListener("click", exportMine);
  $("mineClear").addEventListener("click", () => {
    localStorage.removeItem(STORE_KEY);
    $("myCount").textContent = "0";
    showMine();
    render(true);
  });
  $("fileInput").addEventListener("change", (ev) => {
    const f = ev.target.files?.[0];
    if (!f) return;
    f.text().then((txt) => init(JSON.parse(txt))).catch((err) => alert(`Could not read ${f.name}: ${err.message}`));
  });
  window.addEventListener("keydown", (ev) => {
    if (ev.target instanceof HTMLInputElement && ev.target.type !== "range") return;
    if (ev.code === "Space") { ev.preventDefault(); $("play").click(); }
    if (ev.key === "Escape") { closeDecision(); $("mine").classList.add("hidden"); }
  });
  scene.renderer.domElement.addEventListener("click", (ev) => {
    const part = scene.pick(ev.clientX, ev.clientY);
    if (part) showInfo(part);
  });
  $("myCount").textContent = String(myDecisions().length);
}

async function main() {
  scene = createScene($("viewport"));
  buildLabels();
  wire();
  requestAnimationFrame(placeLabels);
  try {
    init(await loadDefault());
  } catch (err) {
    $("loading").textContent = `${err.message}. Serve this folder over HTTP (python -m http.server -d web) or use "Load run…".`;
    return;
  }
  $("loading").classList.add("hidden");
  const params = new URLSearchParams(location.search);
  if (params.has("day")) { dayF = Number(params.get("day")); render(true); }
  if (params.has("view")) document.querySelector(`[data-view="${params.get("view")}"]`)?.click();
  if (params.has("play")) $("play").click();
  requestAnimationFrame(tick);
}

main();
export { HEALTH_COLORS };
