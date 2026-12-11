// Evidence panel: what the condition engine saw for the selected component on the
// playback day, with the readings it used, substituted or excluded.

import { COMPONENT_NAMES, SENSOR_STATUS, STATUS, USE_TEXT } from "./model.js";
import { paintText } from "./painted.js";

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ok = (v) => typeof v === "number" && Number.isFinite(v);
export const f = {
  int: (v) => (ok(v) ? Math.round(v).toLocaleString("en-US") : "–"),
  d1: (v) => (ok(v) ? v.toFixed(1) : "–"),
  d2: (v) => (ok(v) ? v.toFixed(2) : "–"),
  d3: (v) => (ok(v) ? v.toFixed(3) : "–"),
  pct: (v, d = 1) => (ok(v) ? `${(v * 100).toFixed(d)} %` : "–"),
  signed: (v, d = 1) => (ok(v) ? `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(d)}` : "–"),
};

// Evidence layers (docs/twin-timeline-schema.md). Every number the viewer renders sits inside
// an element tagged with its layer, so the page never shows an untagged value (Phase A, A3).
export const LAYER_LABEL = {
  measurement: "measurement",
  physics_prediction: "physics prediction",
  estimate: "estimate",
  uncertainty: "uncertainty",
  illustration: "illustration",
  truth: "simulator truth",
  context: "context: configuration, calendar or bookkeeping",
};
/** Wrap rendered HTML in its evidence layer. */
export const L = (layer, html) => `<span class="ly ly-${layer}" data-layer="${layer}" title="${LAYER_LABEL[layer]}">${html}</span>`;
const M_ = (h) => L("measurement", h);
const P_ = (h) => L("physics_prediction", h);
const E_ = (h) => L("estimate", h);
const U_ = (h) => L("uncertainty", h);
const C_ = (h) => L("context", h);
/** "estimate ± uncertainty" with each part tagged. */
export const pm = (est, sd) => `${E_(est)} ± ${U_(sd)}`;

export function chip(st, extra = "") {
  const s = st || STATUS.unknown;
  return `<span class="chip s-${s.key}"><span class="sym" aria-hidden="true">${s.sym}</span>${esc(s.label)}${extra ? ` · ${extra}` : ""}</span>`;
}

const row = (k, v, note = "") =>
  `<tr><th scope="row">${k}</th><td>${v}${note ? `<span class="note-inline">${note}</span>` : ""}</td></tr>`;

const SENSOR_LABEL = { intake: "intake gauge", discharge: "discharge gauge", flow: "flowmeter" };
const FEATURE_LABEL = {
  env_bpfo_ratio: "BPFO envelope ratio",
  rms: "RMS acceleration",
  kurtosis: "Kurtosis",
  env_bpfi_ratio: "BPFI envelope ratio",
};
const COMPONENT_SENSOR = { discharge_gauge: "discharge", intake_gauge: "intake", flowmeter: "flow" };

/**
 * Render the panel for `comp` on day index `idx`. Returns chart specs to draw once the
 * HTML is in the DOM.
 */
export function renderEvidence(el, comp, M, idx, opts) {
  const v = M.views[idx];
  const d = M.days[idx];
  let html;
  let chart = null;
  if (comp === "pump") [html, chart] = pumpPanel(M, idx, v, d, opts);
  else if (comp === "motor") [html, chart] = motorPanel(M, idx, v, d, opts);
  else if (comp === "flowmeter") [html, chart] = flowPanel(M, idx, v, d);
  else [html, chart] = gaugePanel(M, idx, v, d, COMPONENT_SENSOR[comp]);
  el.querySelector(".ev-body").innerHTML = html + recList(M, comp, d.day, opts);
  el.querySelector(".ev-title").textContent = COMPONENT_NAMES[comp];
  el.querySelector(".ev-kicker").innerHTML = `Evidence · ${C_(`day ${d.day}`)} · ${M.engine === "phde" ? "PHDE" : "Kalman (legacy)"}`;
  const canvas = el.querySelector("canvas.mini");
  if (canvas && chart) drawMini(canvas, chart, M, idx);
}

function notRunning(v) {
  return `<p class="ev-sum">${chip(STATUS.off)} The pump is not running today (${esc(v.status)}). No readings are assessed.</p>`;
}

function legacyNote(M) {
  return `<p class="ev-legacy">⊘ Recorded by an older twin (${M.schema === 1 ? C_("schema 1") : "Kalman estimator"}): only the Kalman estimate was saved. Head, feature and sensor evidence was not recorded for this run.</p>`;
}

// ------------------------------------------------------------------ pump

function pumpPanel(M, idx, v, d, opts) {
  const trip = M.ctx.tripWear;
  const window = { lo: Math.max(0, idx - 119), hi: idx };
  if (!v.running) return [notRunning(v), null];
  if (v.legacy) {
    const html = `
      <p class="ev-sum">${chip(STATUS[v.stage], `SWI ${pm(f.d1(v.swi), f.d1(2 * v.swiSd))}`)}</p>
      ${legacyNote(M)}
      <table class="ev-table">${row("Wear estimate (Kalman)", pm(f.pct((v.swi * trip) / 100), f.pct((2 * v.swiSd * trip) / 100)))}
      ${row("Stage Wear Index", `${E_(f.d1(v.swi))} / ${C_("100")}`, C_("0 = new stages · 100 = underload trip"))}</table>
      <canvas class="mini" height="120" aria-label="Stage wear chart"></canvas>`;
    return [html, { window, kind: "swi", opts }];
  }
  const h = v.hyd || {};
  const cfg = M.raw.phde_config || {};
  const flow = d.measured?.flow_bpd;
  const below = (h.head_residual_m ?? 0) <= 0;
  const subs = Object.entries(h.readings || {}).filter(([, u]) => u === "substituted").map(([k]) => k);
  const excl = Object.entries(h.readings || {}).filter(([, u]) => u === "excluded").map(([k]) => k);
  const parts = [];
  if (ok(h.expected_head_m) && ok(h.measured_head_m)) {
    parts.push(
      `Measured head is <b>${E_(`${f.int(Math.abs(h.head_residual_m))} m (${f.pct(Math.abs(h.head_deficit))})`)} ${below ? "below" : "above"}</b> the catalog curve at the measured ${M_(f.int(flow))} BPD.`
    );
  }
  if (h.status === "insufficient_history") {
    parts.push(
      `<b>Insufficient history:</b> ${E_(h.n_obs ?? 0)} of ${C_(cfg.min_history_obs ?? 14)} valid readings over ${E_(f.int(h.span_days ?? 0))} of ${C_(cfg.min_history_span_days ?? 10)} days since installation. No trend, wear rate or SWI yet.`
    );
  } else if (ok(h.trend_deficit)) {
    parts.push(
      `Robust ${C_(h.window_days ?? cfg.trend_window_days ?? 90)}-day trend: <b>${pm(f.pct(h.trend_deficit), f.pct(2 * h.trend_deficit_sd))}</b>, changing ${E_(f.signed(h.wear_rate_per_day * 3000, 2))} pp per ${C_("30")} days.`
    );
  }
  if (!h.valid_today && h.excluded_reason) parts.push(`Today's reading is not used: ${E_(esc(h.excluded_reason))}.`);
  if (excl.length) parts.push(`The flowmeter is suspect, so the whole hydraulic reading is excluded.`);
  else if (subs.length) {
    parts.push(
      `The ${subs.map((s) => SENSOR_LABEL[s]).join(" and ")} is suspect: PHDE substitutes its well-model value, so the deficit is ${E_(f.pct(h.head_deficit))} instead of ${E_(f.pct(h.head_deficit_raw))} from the raw reading.`
    );
  } else if (h.status === "ok") {
    parts.push(`Flow and both pressure gauges are credible, so the deficit is attributed to the stages.`);
  }
  if ((h.sustained_days ?? 0) > 0) {
    parts.push(
      `The deficit's lower bound has been above the inspection threshold for ${E_(h.sustained_days)} of ${C_(cfg.inspection_persistence_days ?? 7)} required days.`
    );
  }
  const exp = h.expected_head_m;
  const meas = h.measured_head_m;
  const frac = ok(exp) && ok(meas) && exp > 0 ? Math.max(0, Math.min(1.1, meas / exp)) : null;
  const bars = frac == null ? "" : `
    <div class="headbars" role="img" aria-label="Expected head ${f.int(exp)} m, measured head ${f.int(meas)} m">
      <div class="hb"><span>Expected</span><div class="hb-track"><div class="hb-exp"></div></div><b>${P_(`${f.int(exp)} m`)}</b></div>
      <div class="hb"><span>Measured</span><div class="hb-track"><div class="hb-meas" style="width:${(frac * 100) / 1.1}%"></div><div class="hb-ref" style="left:${100 / 1.1}%"></div></div><b>${M_(`${f.int(meas)} m`)}</b></div>
    </div>`;
  const rng = M.site.recommended_flow_bpd;
  const rd = h.readings || {};
  const html = `
    <p class="ev-sum">${chip(STATUS[v.stage], ok(v.swi) ? `SWI ${pm(f.d1(v.swi), f.d1(2 * v.swiSd))}` : "no SWI yet")}</p>
    <p class="ev-text">${parts.join(" ")}</p>
    ${bars}
    <canvas class="mini" height="130" aria-label="Head deficit chart"></canvas>
    <div class="legend">
      <span><i class="sw dot"></i>daily deficit (validated)</span>
      <span><i class="sw dot hollow"></i>raw reading</span>
      <span><i class="sw est"></i>robust trend ±2σ</span>
      <span><i class="sw bench"></i>Kalman benchmark</span>
      ${opts.truth ? '<span><i class="sw truth"></i>truth (simulator only)</span>' : ""}
    </div>
    <table class="ev-table">
      ${row("Head residual", ok(h.head_residual_m) ? E_(`${f.signed(h.head_residual_m, 0)} m`) : "–", "measured − expected")}
      ${row("Head deficit today", E_(f.pct(h.head_deficit)), subs.length ? `raw reading: ${E_(f.pct(h.head_deficit_raw))}` : "")}
      ${row("Trend deficit", ok(h.trend_deficit) ? pm(f.pct(h.trend_deficit), f.pct(2 * h.trend_deficit_sd)) : "–", C_("±2σ"))}
      ${row("Wear rate", ok(h.wear_rate_per_day) ? `${pm(f.signed(h.wear_rate_per_day * 3000, 2), f.d2(2 * h.wear_rate_sd * 3000))} pp / ${C_("30")} d` : "–")}
      ${row("Stage Wear Index", ok(v.swi) ? `${E_(f.d1(v.swi))} / ${C_("100")}` : "–", `${C_("0 = new · 100 = underload trip")} (${P_(f.pct(trip, 0))} head loss)`)}
      ${row("History", `${E_(h.n_obs ?? 0)} readings over ${E_(f.int(h.span_days ?? 0))} d`, `window ${C_(h.window_days ?? cfg.trend_window_days ?? 90)} d`)}
      ${row("Readings", ["flow", "intake", "discharge"].map((k) => `<span class="use u-${rd[k] || "none"}">${SENSOR_LABEL[k]}: ${rd[k] ? rd[k].replace("_", " ") : "–"}</span>`).join(" "))}
      ${row("Operating point", h.in_recommended_range == null ? "–" : h.in_recommended_range ? "inside the recommended range" : "outside the recommended range", rng ? C_(`${f.int(rng[0])}–${f.int(rng[1])} BPD`) : "")}
    </table>
`;
  return [html, { window, kind: "deficit", opts }];
}

// ----------------------------------------------------------------- motor

function motorPanel(M, idx, v, d, opts) {
  const window = { lo: Math.max(0, idx - 119), hi: idx };
  if (!v.running) return [notRunning(v), null];
  if (v.legacy) {
    const html = `
      <p class="ev-sum">${chip(STATUS[v.motor], `BDI ${pm(f.d1(v.bdi), f.d1(2 * v.bdiSd))}`)}</p>
      ${legacyNote(M)}
      <table class="ev-table">${row("BPFO envelope ratio", M_(f.d2(d.measured?.vibration_env_bpfo)))}
      ${row("Bearing damage (Kalman)", pm(f.d3((v.bdi * M.ctx.failSev) / 100), f.d3((2 * v.bdiSd * M.ctx.failSev) / 100)))}</table>
      <canvas class="mini" height="120" aria-label="Bearing damage chart"></canvas>`;
    return [html, { window, kind: "damage", opts }];
  }
  const b = v.bear || {};
  const cfg = M.raw.phde_config || {};
  const lim = M.ref?.bearing_detection_limit;
  const g = b.growth_per_day;
  const textByStatus = {
    insufficient_history: `<b>Insufficient history:</b> ${E_(b.n_readings ?? 0)} vibration readings (needs ${C_(cfg.bearing_min_readings ?? 3)}). The bearing is not assumed healthy.`,
    not_detected: `No bearing defect detected: the fused damage evidence is below the detection limit (${C_(f.d3(lim))}) on fewer than ${C_(cfg.detect_k ?? 3)} of the last ${C_(cfg.detect_of ?? 5)} readings.`,
    detected: `<b>Outer-race defect detected</b>${b.onset_day != null ? ` (onset ≈ day ${E_(b.onset_day)})` : ""}. Damage ${pm(f.d3(b.damage), f.d3(2 * b.damage_sd))} of the failure severity${ok(g) ? `, growing ${E_(f.d1(g * 100))} %/day (${b.growth_source === "trend" ? "trend of readings since onset" : "fleet prior"}), doubling in ≈ ${E_(f.int(Math.log(2) / g))} days` : ""}.`,
    projected: `<b>No vibration reading for ${E_(b.days_since_reading)} day${b.days_since_reading === 1 ? "" : "s"}:</b> damage is projected from the last reading with widened uncertainty. Missing data is not treated as healthy.`,
    unavailable: `<b>No vibration data for ${E_(b.days_since_reading ?? "many")} days</b> (more than ${C_(cfg.unavailable_after_days ?? 14)}): the bearing condition is unavailable. The PHI still carries the last projection.`,
  };
  const feats = M.ref?.vibration_features || {};
  const today = b.features || {};
  const names = Object.keys(feats).length ? Object.keys(feats) : Object.keys(today);
  const ftable = names.length
    ? `<table class="ev-table feat">
        <thead><tr><th>Feature</th><th>Today</th><th>Healthy ref.</th><th>z</th><th>Weight</th></tr></thead>
        <tbody>${names
          .map((k) => {
            const r = feats[k] || {};
            const t = today[k];
            const dec = k === "rms" ? 4 : 2;
            return `<tr class="${r.responsive === false ? "xcheck" : ""}"><th scope="row">${FEATURE_LABEL[k] || k}${r.responsive === false ? '<span class="note-inline">cross-check only</span>' : ""}</th>
              <td>${t ? M_(t.value.toFixed(dec)) : "no reading"}</td>
              <td>${ok(r.ref) ? `${P_(r.ref.toFixed(dec))} ± ${U_(r.ref_sd.toFixed(dec))}` : "–"}</td>
              <td>${t && ok(t.z) ? E_(f.signed(t.z, 1)) : "–"}</td>
              <td>${t && ok(t.contribution) ? E_(`${Math.round(t.contribution * 100)} %`) : "–"}</td></tr>`;
          })
          .join("")}</tbody></table>`
    : "";
  const html = `
    <p class="ev-sum">${chip(STATUS[v.motor], ok(v.bdi) ? `BDI ${pm(f.d1(v.bdi), f.d1(2 * v.bdiSd))}` : "")}</p>
    <p class="ev-text">${textByStatus[b.status] || ""}</p>
    <canvas class="mini" height="130" aria-label="Bearing damage chart"></canvas>
    <div class="legend">
      <span><i class="sw dot"></i>damage from today's features</span>
      <span><i class="sw est"></i>PHDE estimate ±2σ</span>
      <span><i class="sw bench"></i>Kalman benchmark</span>
      <span><i class="sw limit"></i>detection limit</span>
      ${opts.truth ? '<span><i class="sw truth"></i>truth (simulator only)</span>' : ""}
    </div>
    ${ftable}
    ${b.cross_check ? `<p class="ev-note">${E_(esc(b.cross_check))}.</p>` : ""}
    <table class="ev-table">
      ${row("Damage (fused)", ok(b.damage) ? pm(f.d3(b.damage), f.d3(2 * b.damage_sd)) : "–", C_("±2σ, failure at 1.0"))}
      ${row("Bearing Damage Index", ok(v.bdi) ? `${E_(f.d1(v.bdi))} / ${C_("100")}` : "–", C_("0 = none · 100 = modeled failure"))}
      ${row("Detection limit", C_(f.d3(lim)), `${C_(cfg.detect_k ?? 3)} of ${C_(cfg.detect_of ?? 5)} readings above it`)}
      ${row("Last reading", b.days_since_reading == null ? "none" : b.days_since_reading === 0 ? "today" : `${E_(b.days_since_reading)} days ago`, `${E_(b.n_readings ?? 0)} readings on this pump`)}
    </table>
`;
  return [html, { window, kind: "damage", opts }];
}

// ---------------------------------------------------------------- gauges

function gaugePanel(M, idx, v, d, key) {
  const window = { lo: Math.max(0, idx - 119), hi: idx };
  if (!v.running) return [notRunning(v), null];
  const s = v.sensors[key] || {};
  const st = SENSOR_STATUS[s.status] || SENSOR_STATUS.unknown;
  const lim = M.ref?.ewma_limit_sigma;
  const flow = d.measured?.flow_bpd;
  const parts = [];
  const what =
    key === "discharge"
      ? "wellhead pressure + fluid column + tubing friction"
      : "reservoir inflow (productivity index) at the measured rate";
  if (ok(s.model)) {
    parts.push(
      `Reads <b>${M_(`${f.d2(s.measured)} bar`)}</b>; the well model (${what}) expects <b>${P_(`${f.d2(s.model)} bar`)}</b> at the measured ${M_(f.int(flow))} BPD: residual ${E_(`${f.signed(s.residual, 2)} bar`)} (${E_(`${f.signed(s.z, 1)}σ`)} today).`
    );
  }
  if (ok(s.ewma) && ok(lim)) {
    const out = Math.abs(s.ewma) > lim;
    parts.push(
      `The smoothed residual (EWMA) is <b>${E_(`${f.signed(s.ewma, 2)}σ`)}</b>, ${out ? "<b>outside</b>" : "inside"} the ${C_(`±${f.d2(lim)}σ`)} band.`
    );
  }
  if (s.status === "suspect") {
    const other = key === "discharge" ? "intake gauge" : "discharge gauge";
    const m = s.match || {};
    const ranked = Object.entries(m).sort((a, b) => b[1] - a[1]);
    if (ranked.length) {
      parts.push(
        `Flagged on day ${E_(s.flag_day)}. The direction of the disagreement matches a fault in the ${SENSOR_LABEL[ranked[0][0]]} best (match ${E_(f.d2(ranked[0][1]))}), against ${ranked
          .slice(1)
          .map(([k, x]) => `${SENSOR_LABEL[k]} ${E_(f.d2(x))}`)
          .join(", ")}.`
      );
    }
    parts.push(
      `Readings that disagree: this gauge vs the well model; the ${other} and the flowmeter stay consistent with each other.`
    );
    const h = v.hyd || {};
    if (s.use === "substituted") {
      parts.push(
        `PHDE <b>substitutes</b> its well-model value: the head deficit is ${E_(f.pct(h.head_deficit))} validated instead of ${E_(f.pct(h.head_deficit_raw))} from the raw reading, so the drift is not read as stage wear.`
      );
    }
  } else if (s.status === "credible" && !v.legacy) {
    parts.push(`Consistent with the well model: PHDE ${USE_TEXT[s.use] || "uses it"}.`);
  }
  const html = `
    <p class="ev-sum">${chip(st, s.use ? USE_TEXT[s.use] : "")}</p>
    ${v.legacy ? legacyNote(M) : ""}
    <p class="ev-text">${parts.join(" ")}</p>
    <canvas class="mini" height="120" aria-label="Gauge residual chart"></canvas>
    <div class="legend">
      <span><i class="sw dot"></i>daily residual (σ)</span>
      <span><i class="sw est"></i>EWMA</span>
      <span><i class="sw limit"></i>flag limit</span>
      <span><i class="sw subst"></i>substituted</span>
    </div>
    <table class="ev-table">
      ${row("Measured", ok(s.measured) ? M_(`${f.d2(s.measured)} bar`) : "–")}
      ${row("Well model", ok(s.model) ? P_(`${f.d2(s.model)} bar`) : "–")}
      ${row("Residual", ok(s.residual) ? E_(`${f.signed(s.residual, 2)} bar`) : "–", ok(s.z) ? E_(`${f.signed(s.z, 1)}σ`) : "")}
      ${row("EWMA vs limit", ok(s.ewma) ? E_(`${f.signed(s.ewma, 2)}σ`) : "–", ok(lim) ? `limit ${C_(`±${f.d2(lim)}σ`)}` : "")}
      ${row("PHDE use", s.use ? USE_TEXT[s.use] : "–")}
      ${s.flag_day != null ? row("Flagged since", `day ${E_(s.flag_day)}`) : ""}
    </table>
`;
  return [html, { window, kind: "gauge", key, lim }];
}

function flowPanel(M, idx, v, d) {
  const window = { lo: Math.max(0, idx - 119), hi: idx };
  if (!v.running) return [notRunning(v), null];
  const s = v.sensors.flow || {};
  const st = SENSOR_STATUS[s.status] || SENSOR_STATUS.unknown;
  const rng = M.site.recommended_flow_bpd;
  const parts = [
    `Reads <b>${M_(`${f.int(s.measured ?? d.measured?.flow_bpd)} BPD`)}</b> at the separator. There is no independent flow model, so PHDE checks the flowmeter through the pattern of pressure residuals: a flow error moves both gauge residuals together in a known direction.`,
  ];
  if (s.status === "suspect") {
    parts.push(`Flagged on day ${E_(s.flag_day)}: the whole hydraulic reading is <b>excluded</b> (the expected head depends on the flow).`);
  } else if (!v.legacy) {
    parts.push(`No flowmeter fault pattern: PHDE ${USE_TEXT[s.use] || "uses it"}.`);
  }
  const html = `
    <p class="ev-sum">${chip(st, s.use ? USE_TEXT[s.use] : "")}</p>
    ${v.legacy ? legacyNote(M) : ""}
    <p class="ev-text">${parts.join(" ")}</p>
    <canvas class="mini" height="110" aria-label="Flow chart"></canvas>
    <div class="legend"><span><i class="sw dot"></i>measured rate</span><span><i class="sw band"></i>recommended range</span><span><i class="sw limit"></i>underload trip</span></div>
    <table class="ev-table">
      ${row("Measured rate", M_(`${f.int(s.measured ?? d.measured?.flow_bpd)} BPD`))}
      ${rng ? row("Recommended range", C_(`${f.int(rng[0])}–${f.int(rng[1])} BPD`), "affinity-scaled to the drive speed") : ""}
      ${row("Underload trip", C_(`${f.int(M.site.underload_bpd)} BPD`))}
      ${row("PHDE use", s.use ? USE_TEXT[s.use] : "–")}
    </table>
`;
  return [html, { window, kind: "flow" }];
}

function recList(M, comp, day, opts) {
  const list = M.recs.filter((r) => r.component === comp && r.day <= day);
  if (!list.length) return "";
  return `<div class="ev-recs"><h4>Recommendations for this component</h4><ul>${list
    .map((r) => {
      const mine = opts.decisionFor(r);
      const st = mine ? (mine.approved ? "✓ you approved" : "✗ you rejected") : "awaiting your decision";
      return `<li><span class="d">${C_(`day ${r.day}`)}</span> ${C_(esc(opts.kindLabel(r)))} <span class="muted">· ${st}</span> <button class="link" data-rec="${esc(r.id)}">Review</button></li>`;
    })
    .join("")}</ul></div>`;
}

// ------------------------------------------------------------------ chart

const C = {
  grid: "rgba(203,213,225,0.10)",
  axis: "#8b98a8",
  est: "#7cc4e8",
  band: "rgba(124,196,232,0.20)",
  dot: "#d4dbe3",
  bench: "#c4a7e7",
  truth: "rgba(241,245,249,0.85)",
  limit: "#e0a040",
  subst: "rgba(224,160,64,0.16)",
  rng: "rgba(74,163,108,0.16)",
};

export function drawMini(canvas, spec, M, idx) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || 300;
  const h = Number(canvas.getAttribute("height")) || 120;
  canvas.style.height = `${h}px`;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const g = canvas.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const s = M.series;
  const { lo, hi } = spec.window;
  const L = 40, R = 8, T = 8, B = 16;
  const span = Math.max(hi - lo, 30);
  const X = (i) => L + ((i - lo) / span) * (w - L - R);
  const lines = [];
  const bands = [];
  const dots = [];
  const hollow = [];
  const hl = [];
  const shade = [];
  let fmtY = (y) => y.toFixed(0);
  const trip = M.ctx.tripWear;
  if (spec.kind === "deficit" || spec.kind === "swi") {
    const scale = spec.kind === "deficit" ? 100 : 1; // percent of head
    const kw = s.kSwi.map((x) => (x == null ? null : (x * trip) / 100));
    const kwsd = s.kSwiSd.map((x) => (x == null ? null : (x * trip) / 100));
    if (spec.kind === "deficit") {
      dots.push(s.deficit.map((x) => (x == null ? null : x * scale)));
      hollow.push(s.deficitRaw.map((x, i) => (x == null || x === s.deficit[i] ? null : x * scale)));
      bands.push([s.trend.map((x, i) => (x == null ? null : (x - 2 * s.trendSd[i]) * scale)), s.trend.map((x, i) => (x == null ? null : (x + 2 * s.trendSd[i]) * scale))]);
      lines.push({ y: s.trend.map((x) => (x == null ? null : x * scale)), c: C.est, w: 1.8 });
      lines.push({ y: kw.map((x) => (x == null ? null : x * scale)), c: C.bench, w: 1.2, dash: [4, 3] });
      for (const t of M.raw.phde_config?.inspection_thresholds || [0.05, 0.1]) hl.push({ y: t * 100, label: `${t * 100}%` });
      fmtY = (y) => `${Number(y.toFixed(1))}%`;
    } else {
      bands.push([kw.map((x, i) => (x == null ? null : (x - 2 * kwsd[i]) * 100)), kw.map((x, i) => (x == null ? null : (x + 2 * kwsd[i]) * 100))]);
      lines.push({ y: kw.map((x) => (x == null ? null : x * 100)), c: C.est, w: 1.8 });
      fmtY = (y) => `${y.toFixed(0)}%`;
    }
    if (spec.opts?.truth) {
      lines.push({ y: s.tSwi.map((x, i) => (x == null || !M.views[i].running ? null : (x * trip))), c: C.truth, w: 1 });
    }
  } else if (spec.kind === "damage") {
    const fs = M.ctx.failSev;
    const dmg = M.legacy ? s.kBdi.map((x) => (x == null ? null : (x * fs) / 100)) : s.damage;
    const dsd = M.legacy ? s.kBdiSd.map((x) => (x == null ? null : (x * fs) / 100)) : s.damageSd;
    bands.push([dmg.map((x, i) => (x == null ? null : Math.max(0, x - 2 * dsd[i]))), dmg.map((x, i) => (x == null ? null : x + 2 * dsd[i]))]);
    lines.push({ y: dmg, c: C.est, w: 1.8 });
    if (!M.legacy) {
      dots.push(s.damageObs);
      lines.push({ y: s.kBdi.map((x) => (x == null ? null : (x * fs) / 100)), c: C.bench, w: 1.2, dash: [4, 3] });
      // projected stretches (no reading) as a hatched background
      for (let i = lo; i <= hi; i++) {
        const st = M.views[i].bear?.status;
        if (st === "projected" || st === "unavailable") shade.push(i);
      }
    }
    if (M.ref?.bearing_detection_limit) hl.push({ y: M.ref.bearing_detection_limit, label: "limit" });
    if (spec.opts?.truth) lines.push({ y: s.tBdi.map((x, i) => (x == null || !M.views[i].running ? null : (x * fs) / 100)), c: C.truth, w: 1 });
    fmtY = (y) => (Math.abs(y) < 1e-9 ? "0" : y.toFixed(2));
  } else if (spec.kind === "gauge") {
    dots.push(s.z[spec.key]);
    lines.push({ y: s.ewma[spec.key], c: C.est, w: 1.8 });
    if (spec.lim) {
      hl.push({ y: spec.lim, label: `+${spec.lim.toFixed(2)}σ` });
      hl.push({ y: -spec.lim, label: `−${spec.lim.toFixed(2)}σ` });
    }
    for (let i = lo; i <= hi; i++) if (s.use[spec.key][i] === "substituted") shade.push(i);
    fmtY = (y) => `${Number(y.toFixed(1))}σ`;
  } else if (spec.kind === "flow") {
    dots.push(s.flow);
    const r = M.site.recommended_flow_bpd;
    if (r) bands.push([s.flow.map(() => r[0]), s.flow.map(() => r[1]), C.rng]);
    hl.push({ y: M.site.underload_bpd, label: "trip" });
    fmtY = (y) => y.toFixed(0);
  }

  // y range from visible data
  let ymin = Infinity, ymax = -Infinity;
  const scan = (a) => { for (let i = lo; i <= hi; i++) { const y = a[i]; if (y != null && Number.isFinite(y)) { ymin = Math.min(ymin, y); ymax = Math.max(ymax, y); } } };
  dots.forEach(scan); hollow.forEach(scan); lines.forEach((l) => scan(l.y)); bands.forEach(([a, b]) => { scan(a); scan(b); });
  for (const l of hl) { ymin = Math.min(ymin, l.y); ymax = Math.max(ymax, l.y); }
  if (spec.kind === "deficit" || spec.kind === "damage" || spec.kind === "swi") ymin = Math.min(ymin, 0);
  if (!Number.isFinite(ymin)) { ymin = 0; ymax = 1; }
  if (ymax - ymin < 1e-6) ymax = ymin + 1;
  const pad = (ymax - ymin) * 0.08;
  ymin -= pad; ymax += pad;
  const Y = (y) => T + (1 - (y - ymin) / (ymax - ymin)) * (h - T - B);
  const ticks = niceTicks(ymin, ymax);

  g.font = "10px ui-sans-serif, system-ui, sans-serif";
  g.strokeStyle = C.grid;
  g.fillStyle = C.axis;
  for (const yv of ticks) {
    g.beginPath(); g.moveTo(L, Y(yv)); g.lineTo(w - R, Y(yv)); g.stroke();
    paintText(g, fmtY(yv), 2, Y(yv) + 3, "context", "mini");
  }
  // shaded days
  if (shade.length) {
    g.fillStyle = C.subst;
    const dx = (w - L - R) / span;
    for (const i of shade) g.fillRect(X(i) - dx / 2, T, dx + 0.5, h - T - B);
  }
  for (const [a, b, col] of bands) {
    g.fillStyle = col || C.band;
    let seg = [];
    const flush = () => {
      if (seg.length > 1) {
        g.beginPath();
        seg.forEach((i, k) => (k ? g.lineTo(X(i), Y(b[i])) : g.moveTo(X(i), Y(b[i]))));
        for (let k = seg.length - 1; k >= 0; k--) g.lineTo(X(seg[k]), Y(a[seg[k]]));
        g.closePath(); g.fill();
      }
      seg = [];
    };
    for (let i = lo; i <= hi; i++) (a[i] == null || b[i] == null ? flush() : seg.push(i));
    flush();
  }
  for (const l of hl) {
    g.strokeStyle = C.limit; g.setLineDash([4, 3]); g.lineWidth = 1;
    g.beginPath(); g.moveTo(L, Y(l.y)); g.lineTo(w - R, Y(l.y)); g.stroke(); g.setLineDash([]);
    g.fillStyle = C.limit; paintText(g, l.label, w - R - g.measureText(l.label).width, Y(l.y) - 2, "context", "mini");
  }
  for (const a of hollow) {
    g.strokeStyle = "rgba(212,219,227,0.55)"; g.lineWidth = 1;
    for (let i = lo; i <= hi; i++) if (a[i] != null) { g.beginPath(); g.arc(X(i), Y(a[i]), 2, 0, 7); g.stroke(); }
  }
  for (const a of dots) {
    g.fillStyle = C.dot;
    for (let i = lo; i <= hi; i++) if (a[i] != null) { g.beginPath(); g.arc(X(i), Y(a[i]), 1.6, 0, 7); g.fill(); }
  }
  for (const l of lines) {
    g.strokeStyle = l.c; g.lineWidth = l.w; g.setLineDash(l.dash || []);
    let pen = false;
    g.beginPath();
    for (let i = lo; i <= hi; i++) {
      const y = l.y[i];
      if (y == null) { pen = false; continue; }
      pen ? g.lineTo(X(i), Y(y)) : g.moveTo(X(i), Y(y));
      pen = true;
    }
    g.stroke(); g.setLineDash([]);
  }
  g.strokeStyle = "rgba(241,245,249,0.6)"; g.lineWidth = 1;
  g.beginPath(); g.moveTo(X(idx), T); g.lineTo(X(idx), h - B); g.stroke();
  g.fillStyle = C.axis;
  paintText(g, `day ${M.days[lo].day}`, L, h - 3, "context", "mini");
  const t = `day ${M.days[hi].day}`;
  paintText(g, t, Math.min(X(hi), w - R) - g.measureText(t).width, h - 3, "context", "mini");
}

function niceTicks(lo, hi, n = 3) {
  const raw = (hi - lo) / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw) || raw;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.abs(v) < 1e-9 ? 0 : v);
  return out;
}
