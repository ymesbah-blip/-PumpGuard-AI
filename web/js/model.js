// Timeline adapter. Turns any twin timeline into one view model for the viewer:
//   * schema 3: simulator truth only in the top-level `truth` block (v0.6 Phase A, A1),
//   * schema 2 written with the PHDE engine (per-day `phde` block),
//   * schema 2 written with the Kalman estimator (per-day `estimate` only),
//   * schema 1 files from earlier releases (no schema_version, `estimate` only).
// Older files open with a "legacy" flag: their indices come from the Kalman estimate
// and head-based evidence is reported as not recorded instead of being invented.
//
// Truth isolation: `splitTruth` is the only place that reads simulator truth. It returns an
// operational copy of the file (no `truth`, no true lost production, no run summary, no hidden
// pump life or drifts, no `true_*` evidence) and the truth separately. The model exposes the
// truth only as `M.truth`; everything else, including `M.raw`, is the operational copy.

export const STATUS = {
  normal: { label: "Normal", sym: "●", key: "normal" },
  watch: { label: "Watch", sym: "▲", key: "watch" },
  alert: { label: "Alert", sym: "■", key: "alert" },
  unknown: { label: "Insufficient history", sym: "◌", key: "none" },
  unavailable: { label: "No data", sym: "⊘", key: "none" },
  off: { label: "Not running", sym: "–", key: "none" },
};

export const SENSOR_STATUS = {
  credible: { label: "Credible", sym: "●", key: "normal" },
  suspect: { label: "Suspect", sym: "▲", key: "watch" },
  off: { label: "Not running", sym: "–", key: "none" },
  unknown: { label: "Not recorded", sym: "◌", key: "none" },
};

export const USE_TEXT = {
  used: "used as read",
  substituted: "substituted by its well-model value",
  excluded: "excluded",
  not_used: "not used today",
};

export const LIMITING = {
  pump_stages: "Pump stages",
  motor_bearings: "Motor & bearings",
};

export const COMPONENTS = ["pump", "motor", "discharge_gauge", "intake_gauge", "flowmeter"];
export const COMPONENT_NAMES = {
  pump: "Pump stages",
  motor: "Motor & bearings",
  discharge_gauge: "Discharge gauge",
  intake_gauge: "Intake gauge",
  flowmeter: "Flowmeter",
};
/** Scene part (what a click hits) -> selectable component. */
export const PART_TO_COMPONENT = {
  pump: "pump",
  motor: "motor",
  seal: "motor",
  discharge_gauge: "discharge_gauge",
  sensor: "intake_gauge",
  flowmeter: "flowmeter",
};
/** Recommendation target (sensor name) -> component, for files without `component`. */
const SENSOR_COMPONENT = { discharge: "discharge_gauge", intake: "intake_gauge", flow: "flowmeter" };

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

export function load(raw) {
  if (!raw || raw.synthetic !== true || !Array.isArray(raw.days) || !raw.days.length) {
    throw new Error("not a PumpGuard twin timeline (expected 'synthetic: true' and 'days')");
  }
  const schema = raw.schema_version ?? 1;
  const split = splitTruth(raw);
  raw = split.operational;
  const site = raw.site || {};
  const cfg = raw.phde_config || {};
  const ctx = {
    tripWear: site.trip_wear ?? 0.42,
    failSev: site.failure_severity ?? 1.0,
    watchBelow: cfg.watch_below ?? 70,
    alertBelow: cfg.alert_below ?? 40,
  };
  const days = raw.days;
  const views = days.map((d) => dayView(d, ctx));
  const hasPhde = views.some((v) => v.engine === "phde");
  const recs = (raw.decisions || [])
    .filter((r) => r.type === "recommendation")
    .map((r) => ({ ...r, component: recComponent(r) }));
  return {
    raw,
    schema,
    legacy: !hasPhde,
    engine: hasPhde ? "phde" : raw.estimator || "kalman",
    scenarioName: raw.scenario?.name || (schema === 1 ? "story (schema 1)" : "custom"),
    ctx,
    days,
    views,
    recs,
    events: raw.events || [],
    truth: split.truth,
    series: buildSeries(days, views, ctx, split.truth),
    ref: raw.phde_reference || null,
    site,
  };
}

const TRUTH_WORDS = ["truth", "true_"];
const isTruthKey = (k) => TRUTH_WORDS.some((w) => k.includes(w));

/**
 * Split a timeline into its operational part and the simulator truth.
 * Schema 3 files keep truth in `raw.truth`; older files carry it inside the day records,
 * the run summary, the scenario and (schema 2 before Phase A) recommendation evidence.
 * Returns { operational, truth } where truth = { days: [per-day truth aligned with days],
 * summary, scenario } or null when the file has none. The input is not modified.
 */
export function splitTruth(raw) {
  const op = { ...raw };
  delete op.truth;
  delete op.summary;
  if (raw.scenario) {
    op.scenario = { ...raw.scenario };
    for (const k of ["first_life", "drifts", "twin_prior_differs_from_truth"]) delete op.scenario[k];
  }
  const legacyDays = [];
  op.days = raw.days.map((d) => {
    const c = { ...d };
    const t = c.truth ? { ...c.truth } : {};
    delete c.truth;
    if (c.cost_usd && "lost_production" in c.cost_usd) {
      c.cost_usd = { ...c.cost_usd };
      t.lost_production_usd = c.cost_usd.lost_production;
      delete c.cost_usd.lost_production;
    }
    legacyDays.push(Object.keys(t).length ? { day: d.day, ...t } : null);
    return c;
  });
  op.decisions = (raw.decisions || []).map((r) => {
    if (!r.evidence || !Object.keys(r.evidence).some(isTruthKey)) return r;
    const ev = Object.fromEntries(Object.entries(r.evidence).filter(([k]) => !isTruthKey(k)));
    return { ...r, evidence: ev };
  });
  let truth = null;
  if (raw.truth && Array.isArray(raw.truth.days)) {
    const byDay = new Map(raw.truth.days.map((t) => [t.day, t]));
    truth = { days: op.days.map((d) => byDay.get(d.day) || null), summary: raw.truth.summary || null, scenario: raw.truth.scenario || null };
  } else if (legacyDays.some((t) => t)) {
    truth = { days: legacyDays, summary: raw.summary || null, scenario: null };
  }
  return { operational: op, truth };
}

function recComponent(r) {
  if (r.evidence?.component) return r.evidence.component;
  if (r.kind === "recalibrate") return SENSOR_COMPONENT[r.target] || null;
  if (r.kind === "hydraulic_inspection") return "pump";
  if (r.kind === "workover") {
    const e = r.evidence || {};
    return (e.estimated_bearing ?? 0) >= (e.estimated_wear ?? 0) / 0.42 ? "motor" : "pump";
  }
  return null;
}

export function classify(health, ctx) {
  if (health == null) return "unknown";
  return health < ctx.alertBelow ? "alert" : health < ctx.watchBelow ? "watch" : "normal";
}

function dayView(d, ctx) {
  const v = {
    day: d.day,
    running: d.status === "running",
    status: d.status,
    engine: null,
    legacy: false,
    phi: null,
    phiLo: null,
    phiHi: null,
    phiStatus: d.status === "running" ? "unknown" : "off",
    complete: false,
    note: null,
    limiting: null,
    swi: null,
    swiSd: null,
    bdi: null,
    bdiSd: null,
    stage: d.status === "running" ? "unknown" : "off",
    motor: d.status === "running" ? "unknown" : "off",
    hyd: null,
    bear: null,
    sensors: {},
    flagged: [],
  };
  const p = d.phde;
  if (p) {
    const h = p.hydraulic || {};
    const b = p.bearing || {};
    const hl = p.health || {};
    Object.assign(v, {
      engine: "phde",
      phi: num(hl.phi),
      phiLo: num(hl.phi_lo),
      phiHi: num(hl.phi_hi),
      phiStatus: hl.status || "unknown",
      complete: Boolean(hl.complete),
      note: hl.note || null,
      limiting: hl.limiting || null,
      hyd: h,
      bear: b,
      sensors: p.sensors || {},
      swi: num(h.swi),
      swiSd: num(h.swi_sd),
      bdi: num(b.bdi),
      bdiSd: num(b.bdi_sd),
    });
    v.stage = v.swi == null ? "unknown" : classify(100 - v.swi, ctx);
    v.motor =
      b.status === "unavailable" ? "unavailable" : v.bdi == null ? "unknown" : classify(100 - v.bdi, ctx);
    v.flagged = Object.entries(v.sensors)
      .filter(([, s]) => s.status === "suspect")
      .map(([k]) => k);
  } else if (d.estimate) {
    // Kalman estimate (schema 1, or a run recorded with --estimator kalman)
    const e = d.estimate;
    const swi = 100 * (1 - e.hydraulic_health);
    const bdi = 100 * (1 - e.bearing_health);
    Object.assign(v, {
      engine: "kalman",
      legacy: true,
      phi: 100 * e.health,
      phiLo: Math.max(0, 100 - Math.max(swi + 200 * e.wear_sd / ctx.tripWear, bdi + 200 * e.bearing_sd / ctx.failSev)),
      phiHi: Math.min(100, 100 - Math.max(swi - 200 * e.wear_sd / ctx.tripWear, bdi - 200 * e.bearing_sd / ctx.failSev, 0)),
      complete: true,
      swi,
      swiSd: (100 * e.wear_sd) / ctx.tripWear,
      bdi,
      bdiSd: (100 * e.bearing_sd) / ctx.failSev,
      limiting: swi >= bdi ? "pump_stages" : "motor_bearings",
      flagged: e.flagged || [],
    });
    v.phiStatus = classify(v.phi, ctx);
    v.stage = classify(100 - swi, ctx);
    v.motor = classify(100 - bdi, ctx);
    const m = d.measured || {};
    v.sensors = {
      flow: { status: v.flagged.includes("flow") ? "suspect" : "credible", measured: m.flow_bpd },
      intake: { status: v.flagged.includes("intake") ? "suspect" : "credible", measured: m.intake_bar, ewma: e.ewma_intake },
      discharge: { status: v.flagged.includes("discharge") ? "suspect" : "credible", measured: m.discharge_bar, ewma: e.ewma_discharge },
    };
  }
  return v;
}

function buildSeries(days, views, ctx, truth) {
  const n = days.length;
  const arr = () => new Array(n).fill(null);
  const s = {
    swi: arr(), swiSd: arr(), bdi: arr(), bdiSd: arr(), phi: arr(),
    kSwi: arr(), kSwiSd: arr(), kBdi: arr(), kBdiSd: arr(),
    tSwi: arr(), tBdi: arr(),
    deficit: arr(), deficitRaw: arr(), trend: arr(), trendSd: arr(),
    damage: arr(), damageSd: arr(), damageObs: arr(),
    flow: arr(),
    z: { intake: arr(), discharge: arr() },
    ewma: { intake: arr(), discharge: arr() },
    use: { intake: arr(), discharge: arr(), flow: arr() },
  };
  for (let i = 0; i < n; i++) {
    const d = days[i];
    const v = views[i];
    const t = truth?.days[i];
    if (t && t.wear != null) {
      s.tSwi[i] = (100 * t.wear) / ctx.tripWear;
      s.tBdi[i] = (100 * t.bearing) / ctx.failSev;
    }
    if (!v.running) continue;
    s.swi[i] = v.swi;
    s.swiSd[i] = v.swiSd;
    s.bdi[i] = v.bdi;
    s.bdiSd[i] = v.bdiSd;
    s.phi[i] = v.phi;
    s.flow[i] = num(d.measured?.flow_bpd);
    if (Array.isArray(d.kalman)) {
      const [w, wsd, b, bsd] = d.kalman;
      s.kSwi[i] = (100 * w) / ctx.tripWear;
      s.kSwiSd[i] = (100 * wsd) / ctx.tripWear;
      s.kBdi[i] = (100 * b) / ctx.failSev;
      s.kBdiSd[i] = (100 * bsd) / ctx.failSev;
    } else if (v.engine === "kalman") {
      s.kSwi[i] = v.swi;
      s.kSwiSd[i] = v.swiSd;
      s.kBdi[i] = v.bdi;
      s.kBdiSd[i] = v.bdiSd;
    }
    if (v.hyd) {
      if (v.hyd.valid_today) {
        s.deficit[i] = num(v.hyd.head_deficit);
        s.deficitRaw[i] = num(v.hyd.head_deficit_raw);
      }
      s.trend[i] = num(v.hyd.trend_deficit);
      s.trendSd[i] = num(v.hyd.trend_deficit_sd);
    }
    if (v.bear) {
      s.damage[i] = num(v.bear.damage);
      s.damageSd[i] = num(v.bear.damage_sd);
      s.damageObs[i] = v.bear.days_since_reading === 0 ? num(v.bear.damage_obs) : null;
    }
    for (const k of ["intake", "discharge"]) {
      const sn = v.sensors[k];
      if (!sn) continue;
      s.z[k][i] = num(sn.z);
      s.ewma[k][i] = num(sn.ewma);
      s.use[k][i] = sn.use || null;
    }
    s.use.flow[i] = v.sensors.flow?.use || null;
  }
  return s;
}

/** Latest record at or before `idx` that carries `key`, within the current pump run. */
export function lastWith(days, idx, key) {
  for (let i = idx; i >= 0; i--) {
    if (days[i][key]) return { rec: days[i], i };
    if (days[i].status !== "running") return null;
  }
  return null;
}
