// 3D wellsite diorama: a block of desert ground with the surface equipment on top and a
// slot cut into the front face that reveals the well and the ESP string at depth.
// Depth is NOT to scale: 70 scene units stand for ~1,600 m.

import * as THREE from "../vendor/three.bundle.min.js";
import { paintLines } from "./painted.js";

const { OrbitControls } = THREE;

export const HEALTH_COLORS = { good: "#16a34a", watch: "#f59e0b", bad: "#dc2626" };
/** Neutral colour for "no data / insufficient history": never a health colour. */
export const NO_DATA_COLOR = "#7c8794";
/** Discrete assembly colours, one per status, so the 3D colour always matches the text. */
export const STATUS_COLORS = {
  normal: "#3b8f5c",
  watch: "#d08a1e",
  alert: "#c03a2f",
  none: NO_DATA_COLOR,
};

export function healthColor(h) {
  // 1 -> green, 0.6 -> amber, 0.25 -> red (smooth in between)
  const g = new THREE.Color(HEALTH_COLORS.good);
  const a = new THREE.Color(HEALTH_COLORS.watch);
  const r = new THREE.Color(HEALTH_COLORS.bad);
  if (h >= 0.6) return a.clone().lerp(g, Math.min(1, (h - 0.6) / 0.3));
  return r.clone().lerp(a, Math.max(0, (h - 0.25) / 0.35));
}

/**
 * Selection brackets: a ring at each end of a vertical cylinder plus short corner ticks,
 * drawn on top of everything so the selected assembly is obvious from any angle.
 */
function selectionCage(radius, height) {
  const pts = [];
  const seg = 48;
  for (const y of [-height / 2, height / 2]) {
    for (let i = 0; i < seg; i++) {
      const a0 = (i / seg) * Math.PI * 2;
      const a1 = ((i + 1) / seg) * Math.PI * 2;
      pts.push(Math.cos(a0) * radius, y, Math.sin(a0) * radius, Math.cos(a1) * radius, y, Math.sin(a1) * radius);
    }
    const tick = Math.min(height * 0.22, 0.6) * (y < 0 ? 1 : -1);
    for (let k = 0; k < 4; k++) {
      const a = (k / 4) * Math.PI * 2 + Math.PI / 4;
      pts.push(Math.cos(a) * radius, y, Math.sin(a) * radius, Math.cos(a) * radius, y + tick, Math.sin(a) * radius);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  const lines = new THREE.LineSegments(
    geo,
    new THREE.LineBasicMaterial({ color: "#a9dcf3", transparent: true, opacity: 0.9, depthTest: false })
  );
  lines.renderOrder = 5;
  lines.raycast = () => {};
  return lines;
}

const SEE_THROUGH = new Set(["casing"]);

const BLOCK = { xMin: -42, xMax: 42, zMin: -34, zMax: 16, depth: 70, slot: 9 };
const ESP = { top: -53.5 };

function mat(color, opts = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.75, metalness: 0.1, ...opts });
}

function mesh(geo, material, { cast = true, receive = true, part = null } = {}) {
  const m = new THREE.Mesh(geo, material);
  m.castShadow = cast;
  m.receiveShadow = receive;
  if (part) m.userData.part = part;
  return m;
}

function cyl(r, h, material, opts) {
  return mesh(new THREE.CylinderGeometry(r, r, h, 28), material, opts);
}

function box(w, h, d, material, opts) {
  return mesh(new THREE.BoxGeometry(w, h, d), material, opts);
}

// ------------------------------------------------------------- textures

function strataTexture() {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 1024;
  const g = c.getContext("2d");
  // top (y=0) is canvas row 0. Bands: [fraction from top, color, label]
  const bands = [
    [0.0, "#d9b47c"],
    [0.06, "#c99a5b"],
    [0.18, "#b98a55"],
    [0.32, "#9c7a5c"],
    [0.46, "#857262"],
    [0.6, "#7b6a5d"],
    [0.74, "#6d5d52"],
    [0.86, "#4a3b33"], // reservoir
    [0.97, "#3c3029"],
  ];
  for (let i = 0; i < bands.length; i++) {
    const y0 = bands[i][0] * c.height;
    const y1 = (bands[i + 1]?.[0] ?? 1) * c.height;
    g.fillStyle = bands[i][1];
    g.fillRect(0, y0, c.width, y1 - y0);
  }
  // grain
  const rand = mulberry32(7);
  for (let i = 0; i < 9000; i++) {
    const x = rand() * c.width;
    const y = rand() * c.height;
    g.fillStyle = `rgba(${rand() > 0.5 ? "255,240,220" : "40,25,15"},${0.05 + rand() * 0.08})`;
    g.fillRect(x, y, 1 + rand() * 2, 1);
  }
  // oil-bearing reservoir speckles
  for (let i = 0; i < 700; i++) {
    g.fillStyle = `rgba(20,14,10,${0.25 + rand() * 0.4})`;
    g.beginPath();
    g.arc(rand() * c.width, (0.86 + rand() * 0.11) * c.height, 1 + rand() * 2, 0, Math.PI * 2);
    g.fill();
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = THREE.RepeatWrapping;
  return t;
}

function sandTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 512;
  const g = c.getContext("2d");
  g.fillStyle = "#e3c38f";
  g.fillRect(0, 0, 512, 512);
  const rand = mulberry32(3);
  for (let i = 0; i < 26000; i++) {
    const v = rand();
    g.fillStyle = v > 0.5 ? `rgba(255,248,230,${0.08 + rand() * 0.12})` : `rgba(150,110,60,${0.06 + rand() * 0.1})`;
    g.fillRect(rand() * 512, rand() * 512, 1 + rand() * 2, 1 + rand() * 1.5);
  }
  // wind ripples
  g.strokeStyle = "rgba(170,125,70,0.10)";
  for (let k = 0; k < 40; k++) {
    g.beginPath();
    const y = k * 13 + rand() * 6;
    for (let x = 0; x <= 512; x += 8) g.lineTo(x, y + Math.sin(x / 40 + k) * 3);
    g.stroke();
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(5, 4);
  return t;
}

function skyTexture() {
  const c = document.createElement("canvas");
  c.width = 4;
  c.height = 512;
  const g = c.getContext("2d");
  const grad = g.createLinearGradient(0, 0, 0, 512);
  grad.addColorStop(0, "#6fa7d6");
  grad.addColorStop(0.55, "#cfe3ee");
  grad.addColorStop(1, "#f3e6cf");
  g.fillStyle = grad;
  g.fillRect(0, 0, 4, 512);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function mulberry32(a) {
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// --------------------------------------------------------------- terrain

function buildTerrain(root) {
  const strata = strataTexture();
  const sand = sandTexture();
  const side = mat("#ffffff", { map: strata, roughness: 0.95 });
  const top = mat("#ffffff", { map: sand, roughness: 1 });
  const bottom = mat("#2c241f");
  const { xMin, xMax, zMin, zMax, depth, slot } = BLOCK;

  // BoxGeometry material order: +x, -x, +y, -y, +z, -z
  const addBlock = (x0, x1, z0, z1) => {
    const b = box(x1 - x0, depth, z1 - z0, [side, side, top, bottom, side, side], { cast: false });
    b.position.set((x0 + x1) / 2, -depth / 2, (z0 + z1) / 2);
    b.userData.part = "ground";
    root.add(b);
  };
  addBlock(xMin, xMax, zMin, 0); // back block; its +z face is the section through the well
  addBlock(xMin, -slot, 0, zMax); // front-left
  addBlock(slot, xMax, 0, zMax); // front-right

  // steel grating bridge over the slot so the wellhead has something to stand on
  const grating = box(slot * 2, 0.25, 3.2, mat("#7c8790", { metalness: 0.6, roughness: 0.5 }));
  grating.position.set(0, -0.12, 1.6);
  root.add(grating);
  for (const x of [-slot + 0.15, slot - 0.15]) {
    const rail = box(0.12, 1.1, 3.2, mat("#f2b705"));
    rail.position.set(x, 0.55, 1.6);
    root.add(rail);
  }

  // concrete pad around the wellhead
  const pad = box(16, 0.2, 12, mat("#c9c4bb", { roughness: 0.9 }));
  pad.position.set(0, 0.1, -6);
  root.add(pad);

  // depth labels on the section face: illustrative geometry (depth is not to scale), not
  // measured or validated depths; the label says so and the legend explains it
  const labels = [
    [0, "surface"],
    [-17.5, "≈ 400 m\nillustrative"],
    [-35, "≈ 800 m\nillustrative"],
    [-52.5, "≈ 1,200 m\nillustrative"],
    [-62, "≈ 1,500 m\nillustrative"],
  ];
  for (const [y, text] of labels) {
    const s = textSprite(text, { size: 22, color: "#fff7ea", bg: "rgba(30,20,12,0.55)", layer: "illustration" });
    s.position.set(-slot + 3.4, y - 1.2, 0.05);
    s.scale.multiplyScalar(1.6);
    if (y !== 0) root.add(s);
  }
}

function textSprite(text, { size = 28, color = "#fff", bg = null, layer } = {}) {
  const c = document.createElement("canvas");
  const g = c.getContext("2d");
  g.font = `600 ${size}px Inter, system-ui, sans-serif`;
  const lines = String(text).split("\n");
  const lh = size + 4;
  const w = Math.ceil(Math.max(...lines.map((l) => g.measureText(l).width))) + 20;
  c.width = w;
  c.height = lines.length * lh + 12;
  g.font = `600 ${size}px Inter, system-ui, sans-serif`;
  if (bg) {
    g.fillStyle = bg;
    g.beginPath();
    g.roundRect(0, 0, c.width, c.height, 8);
    g.fill();
  }
  g.fillStyle = color;
  g.textBaseline = "middle";
  paintLines(g, lines, 10, 6 + lh / 2 + 1, lh, layer, "3d");
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Mesh(
    new THREE.PlaneGeometry(c.width / 40, c.height / 40),
    new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false })
  );
  return sprite;
}

// ------------------------------------------------------------- wellbore

function buildWell(root, refs) {
  const steel = mat("#9aa3ab", { metalness: 0.7, roughness: 0.35 });
  const darkSteel = mat("#5b646c", { metalness: 0.7, roughness: 0.4 });

  // casing: transparent so the string inside is visible
  const casing = mesh(
    new THREE.CylinderGeometry(1.05, 1.05, 69, 40, 1, true),
    new THREE.MeshStandardMaterial({
      color: "#b8c2cc",
      metalness: 0.6,
      roughness: 0.3,
      transparent: true,
      opacity: 0.22,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
    { cast: false, part: "casing" }
  );
  casing.position.y = -34.5;
  root.add(casing);
  // cement sheath edges
  for (const y of [-0.3, -68.6]) {
    const ring = mesh(new THREE.TorusGeometry(1.08, 0.08, 8, 40), darkSteel);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = y;
    root.add(ring);
  }

  // production tubing
  const tubing = cyl(0.32, -ESP.top, steel, { part: "tubing" });
  tubing.position.y = ESP.top / 2;
  root.add(tubing);

  // power cable strapped along the tubing
  const cablePts = [
    new THREE.Vector3(-0.2, 1.2, 0.55),
    new THREE.Vector3(-0.1, 0, 0.5),
    new THREE.Vector3(0, -20, 0.48),
    new THREE.Vector3(0, ESP.top - 2, 0.62),
    new THREE.Vector3(0, ESP.top - 9.2, 0.62),
  ];
  const cable = mesh(
    new THREE.TubeGeometry(new THREE.CatmullRomCurve3(cablePts), 80, 0.09, 8),
    mat("#1f2933", { roughness: 0.6 }),
    { part: "cable" }
  );
  root.add(cable);

  // ESP string (top to bottom)
  const esp = new THREE.Group();
  esp.userData.part = "esp";
  root.add(esp);
  let y = ESP.top;
  const add = (obj, h) => {
    obj.position.y = y - h / 2;
    esp.add(obj);
    y -= h;
    return obj;
  };

  const dischargeHead = add(cyl(0.55, 0.7, steel, { part: "discharge" }), 0.7);
  const gaugeD = box(0.28, 0.4, 0.22, mat("#e5e7eb", { emissive: "#000000" }), { part: "discharge_gauge" });
  gaugeD.position.set(0, dischargeHead.position.y, 0.62);
  esp.add(gaugeD);

  const stageMat = mat(HEALTH_COLORS.good, { metalness: 0.35, roughness: 0.4, emissive: "#000000" });
  const pump = new THREE.Group();
  pump.userData.part = "pump";
  const nStages = 14;
  const stageH = 0.42;
  for (let i = 0; i < nStages; i++) {
    const ring = cyl(0.62, stageH * 0.82, stageMat, { part: "pump" });
    ring.position.y = -i * stageH - stageH / 2;
    pump.add(ring);
    // vane marks so rotation is visible
    for (let k = 0; k < 3; k++) {
      const mark = box(0.1, stageH * 0.7, 0.04, mat("#0f172a"), { cast: false, part: "pump" });
      const a = (k / 3) * Math.PI * 2 + i * 0.5;
      mark.position.set(Math.cos(a) * 0.62, ring.position.y, Math.sin(a) * 0.62);
      mark.rotation.y = -a;
      pump.add(mark);
    }
  }
  const pumpShell = mesh(
    new THREE.CylinderGeometry(0.66, 0.66, nStages * stageH, 32, 1, true),
    new THREE.MeshStandardMaterial({ color: "#d6dde3", transparent: true, opacity: 0.18, depthWrite: false, side: THREE.DoubleSide }),
    { cast: false, part: "pump" }
  );
  pumpShell.position.y = -(nStages * stageH) / 2;
  pump.add(pumpShell);
  pump.position.y = y;
  esp.add(pump);
  y -= nStages * stageH;

  const intake = add(cyl(0.5, 0.8, darkSteel, { part: "intake" }), 0.8);
  for (let k = 0; k < 8; k++) {
    const slotM = box(0.08, 0.5, 0.06, mat("#111827"), { cast: false, part: "intake" });
    const a = (k / 8) * Math.PI * 2;
    slotM.position.set(Math.cos(a) * 0.5, intake.position.y, Math.sin(a) * 0.5);
    slotM.rotation.y = -a;
    esp.add(slotM);
  }
  const seal = add(cyl(0.5, 1.6, steel, { part: "seal" }), 1.6);
  for (let k = 0; k < 3; k++) {
    const band = cyl(0.53, 0.08, darkSteel, { part: "seal" });
    band.position.y = seal.position.y - 0.6 + k * 0.6;
    esp.add(band);
  }
  const motorMat = mat(HEALTH_COLORS.good, { metalness: 0.4, roughness: 0.45, emissive: "#000000" });
  const motor = add(cyl(0.56, 4.0, motorMat, { part: "motor" }), 4.0);
  for (let k = 0; k < 5; k++) {
    const band = cyl(0.59, 0.07, darkSteel, { part: "motor" });
    band.position.y = motor.position.y - 1.8 + k * 0.9;
    esp.add(band);
  }
  const sensorMat = mat("#e5e7eb", { emissive: "#000000" });
  const sensor = add(cyl(0.42, 0.7, sensorMat, { part: "sensor" }), 0.7);
  const nose = mesh(new THREE.ConeGeometry(0.42, 0.5, 24), darkSteel, { part: "sensor" });
  nose.rotation.x = Math.PI;
  nose.position.y = y - 0.25;
  esp.add(nose);

  // perforations into the reservoir
  const perfMat = mat("#f97316", { emissive: "#7c2d12" });
  for (let i = 0; i < 6; i++) {
    for (const side of [-1, 1]) {
      const p = mesh(new THREE.ConeGeometry(0.12, 1.2, 10), perfMat, { cast: false });
      p.rotation.z = (side * Math.PI) / 2;
      p.position.set(side * 1.6, -63.2 - i * 0.9, 0.2);
      root.add(p);
    }
  }

  // fluid: particles flowing up the tubing and in from the perforations
  const nUp = 220;
  const upGeo = new THREE.BufferGeometry();
  const upPos = new Float32Array(nUp * 3);
  const rand = mulberry32(11);
  for (let i = 0; i < nUp; i++) {
    const a = rand() * Math.PI * 2;
    const r = rand() * 0.2;
    upPos[i * 3] = Math.cos(a) * r;
    upPos[i * 3 + 1] = ESP.top + rand() * -ESP.top;
    upPos[i * 3 + 2] = Math.sin(a) * r + 0.35; // just in front of the tubing axis
  }
  upGeo.setAttribute("position", new THREE.BufferAttribute(upPos, 3));
  const fluid = new THREE.Points(
    upGeo,
    new THREE.PointsMaterial({ color: "#2b2118", size: 0.22, sizeAttenuation: true })
  );
  root.add(fluid);

  const nIn = 80;
  const inGeo = new THREE.BufferGeometry();
  const inPos = new Float32Array(nIn * 3);
  const inSeed = new Float32Array(nIn);
  for (let i = 0; i < nIn; i++) {
    inSeed[i] = rand();
    inPos[i * 3 + 1] = -63 - rand() * 5;
    inPos[i * 3 + 2] = 0.3;
  }
  inGeo.setAttribute("position", new THREE.BufferAttribute(inPos, 3));
  const inflow = new THREE.Points(
    inGeo,
    new THREE.PointsMaterial({ color: "#1c140e", size: 0.25 })
  );
  root.add(inflow);

  Object.assign(refs, {
    esp, pump, stageMat, motorMat, gaugeD, sensorMat, fluid, upPos, inflow, inPos, inSeed,
    motorMesh: motor, sensorMesh: sensor,
  });
  // halos: a soft outline around each selectable assembly (shown when selected)
  const haloMat = () =>
    new THREE.MeshBasicMaterial({
      color: "#7cc4e8", transparent: true, opacity: 0.0, side: THREE.BackSide, depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
  const halo = (geo, y, z = 0) => {
    const g = new THREE.Group();
    const m = new THREE.Mesh(geo, haloMat());
    m.renderOrder = 2;
    m.raycast = () => {}; // never intercept clicks
    g.add(m);
    const p = geo.parameters;
    const r = p.radiusTop ?? Math.max(p.width, p.depth) * 0.75;
    g.add(selectionCage(r + 0.08, (p.height ?? 1) + 0.1));
    g.position.set(0, y, z);
    g.visible = false;
    esp.add(g);
    return g;
  };
  const pumpTop = ESP.top - 0.7;
  const pumpLen = nStages * stageH;
  refs.halos = {
    pump: halo(new THREE.CylinderGeometry(0.86, 0.86, pumpLen + 0.3, 32, 1, true), pumpTop - pumpLen / 2),
    motor: halo(new THREE.CylinderGeometry(0.8, 0.8, 4.4 + 1.6, 32, 1, true), motor.position.y + 0.8),
    discharge_gauge: halo(new THREE.BoxGeometry(0.55, 0.7, 0.5), dischargeHead.position.y, 0.62),
    intake_gauge: halo(new THREE.CylinderGeometry(0.66, 0.66, 1.3, 28, 1, true), sensor.position.y - 0.15),
  };
  refs.focus = {
    pump: { target: [0, pumpTop - pumpLen / 2, 0], pos: [6.5, pumpTop - pumpLen / 2 + 2.2, 12.5] },
    motor: { target: [0, motor.position.y + 0.6, 0], pos: [6.5, motor.position.y + 2.4, 12.5] },
    discharge_gauge: { target: [0, dischargeHead.position.y - 0.4, 0.5], pos: [3.6, dischargeHead.position.y + 1.4, 6.8] },
    intake_gauge: { target: [0, sensor.position.y + 0.2, 0.3], pos: [3.6, sensor.position.y + 1.6, 6.8] },
  };
  refs.anchors = {
    pump: new THREE.Vector3(0.7, ESP.top - 3.5, 0.5),
    motor: new THREE.Vector3(0.7, ESP.top - 11.5, 0.5),
    sensor: new THREE.Vector3(0.6, ESP.top - 13.7, 0.5),
    discharge_gauge: new THREE.Vector3(0.6, ESP.top - 0.35, 0.8),
    reservoir: new THREE.Vector3(5.2, -67.5, 0.3),
    tubing: new THREE.Vector3(0.4, -26, 0.4),
  };
}

// ------------------------------------------------------- surface equipment

function buildSurface(root, refs) {
  const steel = mat("#a3acb5", { metalness: 0.65, roughness: 0.35 });
  const red = mat("#c0392b", { roughness: 0.5 });
  const white = mat("#eef0f2", { roughness: 0.6 });
  const yellow = mat("#f2b705", { roughness: 0.6 });

  // christmas tree on the wellhead
  const tree = new THREE.Group();
  tree.userData.part = "wellhead";
  let y = 0;
  const stack = (r, h, m) => {
    const c = cyl(r, h, m, { part: "wellhead" });
    c.position.y = y + h / 2;
    tree.add(c);
    y += h;
    return c;
  };
  stack(1.15, 0.5, steel);
  stack(0.9, 0.35, mat("#8a949d", { metalness: 0.6 }));
  stack(0.7, 0.5, steel);
  const master = stack(0.45, 0.9, red);
  const wheel = mesh(new THREE.TorusGeometry(0.45, 0.06, 8, 24), mat("#1f2933"), { part: "wellhead" });
  wheel.position.set(0, master.position.y, 0.75);
  tree.add(wheel);
  const cross = stack(0.5, 0.6, steel);
  const wing = cyl(0.28, 2.2, steel, { part: "wellhead" });
  wing.rotation.z = Math.PI / 2;
  wing.position.set(1.4, cross.position.y, 0);
  tree.add(wing);
  const wingValve = cyl(0.36, 0.6, red, { part: "wellhead" });
  wingValve.position.set(1.4, cross.position.y + 0.45, 0);
  tree.add(wingValve);
  stack(0.4, 0.7, red);
  stack(0.3, 0.3, steel);
  const gaugeTop = mesh(new THREE.SphereGeometry(0.22, 16, 12), white, { part: "wellhead" });
  gaugeTop.position.y = y + 0.15;
  tree.add(gaugeTop);
  root.add(tree);

  // flowline to a horizontal separator
  const flowPts = [
    new THREE.Vector3(2.5, 2.4, 0),
    new THREE.Vector3(5, 2.4, 0),
    new THREE.Vector3(6, 1.0, -1.5),
    new THREE.Vector3(12, 0.8, -6),
    new THREE.Vector3(18, 1.6, -12),
  ];
  const flowCurve = new THREE.CatmullRomCurve3(flowPts);
  const flowline = mesh(new THREE.TubeGeometry(flowCurve, 60, 0.22, 10), steel, { part: "flowline" });
  root.add(flowline);

  // Coriolis-style flowmeter spool with flanges and a transmitter head (the surface
  // flowmeter whose daily liquid rate the twin uses)
  const meter = new THREE.Group();
  meter.userData.part = "flowmeter";
  const mp = flowCurve.getPointAt(0.66);
  const tangent = flowCurve.getTangentAt(0.66);
  meter.position.copy(mp);
  meter.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent.clone().normalize());
  const meterBlue = mat("#2b5d8a", { metalness: 0.3, roughness: 0.5 });
  const spool = cyl(0.42, 1.6, meterBlue, { part: "flowmeter" });
  meter.add(spool);
  for (const y of [-0.85, 0.85]) {
    const flange = cyl(0.5, 0.12, mat("#8a949d", { metalness: 0.6 }), { part: "flowmeter" });
    flange.position.y = y;
    meter.add(flange);
  }
  root.add(meter);
  const head = new THREE.Group();
  head.position.copy(mp).add(new THREE.Vector3(0, 0.75, 0));
  const headBox = box(0.55, 0.45, 0.45, mat("#d9dde1"), { part: "flowmeter" });
  head.add(headBox);
  const meterScreenMat = new THREE.MeshBasicMaterial({ color: "#1f2937" });
  const meterScreen = box(0.32, 0.2, 0.02, meterScreenMat, { cast: false, part: "flowmeter" });
  meterScreen.position.set(0, 0.04, 0.235);
  head.add(meterScreen);
  const neck = cyl(0.08, 0.35, mat("#9ca3af"), { part: "flowmeter" });
  neck.position.y = -0.38;
  head.add(neck);
  head.userData.part = "flowmeter";
  root.add(head);
  const meterHalo = new THREE.Group();
  const meterShell = new THREE.Mesh(
    new THREE.SphereGeometry(1.25, 24, 16),
    new THREE.MeshBasicMaterial({ color: "#7cc4e8", transparent: true, opacity: 0, side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending })
  );
  meterShell.raycast = () => {};
  meterHalo.add(meterShell);
  const meterCage = selectionCage(0.72, 2.1);
  meterCage.quaternion.copy(meter.quaternion);
  meterHalo.add(meterCage);
  meterHalo.position.copy(mp).add(new THREE.Vector3(0, 0.25, 0));
  meterCage.position.y = -0.25;
  meterHalo.visible = false;
  root.add(meterHalo);
  const sep = cyl(1.2, 6, white, { part: "separator" });
  sep.rotation.z = Math.PI / 2;
  sep.position.set(21, 2.1, -13);
  root.add(sep);
  for (const x of [19, 23]) {
    const saddle = box(0.4, 1.1, 1.6, mat("#6b7280"));
    saddle.position.set(x, 0.55, -13);
    root.add(saddle);
  }
  // storage tanks
  for (const [x, z] of [[30, -24], [34.5, -18]]) {
    const tank = cyl(3, 6.5, mat("#e7e1d7", { roughness: 0.7 }), { part: "tank" });
    tank.position.set(x, 3.25, z);
    root.add(tank);
    const roof = mesh(new THREE.ConeGeometry(3.05, 0.8, 32), mat("#d1c9bc"), { part: "tank" });
    roof.position.set(x, 6.9, z);
    root.add(roof);
    const ring = cyl(3.05, 0.15, mat("#b45309"));
    ring.position.set(x, 4.5, z);
    root.add(ring);
  }

  // VSD (variable speed drive) cabinet with sun shade and a status display
  const vsd = new THREE.Group();
  vsd.position.set(-13, 0, -9);
  const cab = box(3.4, 2.4, 1.2, white, { part: "vsd" });
  cab.position.y = 1.4;
  vsd.add(cab);
  const plinth = box(3.6, 0.2, 1.4, mat("#6b7280"));
  plinth.position.y = 0.1;
  vsd.add(plinth);
  for (const x of [-0.85, 0.85]) {
    const door = box(1.6, 2.2, 0.04, mat("#d9dde1"), { part: "vsd" });
    door.position.set(x, 1.4, 0.62);
    vsd.add(door);
  }
  const screenMat = new THREE.MeshBasicMaterial({ color: HEALTH_COLORS.good });
  const screen = box(0.7, 0.4, 0.05, screenMat, { cast: false, part: "vsd" });
  screen.position.set(-0.85, 1.9, 0.66);
  vsd.add(screen);
  const shade = box(4.4, 0.12, 2.6, mat("#94a3b8", { metalness: 0.4 }));
  shade.position.set(0, 3.4, 0.3);
  vsd.add(shade);
  for (const [x, z] of [[-2, -0.8], [2, -0.8], [-2, 1.4], [2, 1.4]]) {
    const post = box(0.12, 3.4, 0.12, mat("#64748b"));
    post.position.set(x, 1.7, z);
    vsd.add(post);
  }
  root.add(vsd);

  // step-up transformer with cooling fins and bushings
  const tx = new THREE.Group();
  tx.position.set(-20, 0, -1.5);
  const tank = box(2.4, 2.2, 1.8, mat("#7d8b78", { roughness: 0.6 }), { part: "transformer" });
  tank.position.y = 1.3;
  tx.add(tank);
  for (let i = 0; i < 8; i++) {
    const fin = box(0.06, 1.8, 0.6, mat("#6c7a68"), { part: "transformer" });
    fin.position.set(-1.0 + i * 0.28, 1.25, 1.2);
    tx.add(fin);
  }
  for (let i = 0; i < 3; i++) {
    const b = cyl(0.12, 0.8, mat("#8b5e3c", { roughness: 0.4 }), { part: "transformer" });
    b.position.set(-0.6 + i * 0.6, 2.8, 0);
    tx.add(b);
  }
  root.add(tx);

  // junction (vent) box and surface cable
  const jb = box(0.8, 0.9, 0.5, mat("#9ca3af"), { part: "junction" });
  jb.position.set(-5.5, 1.3, -3);
  root.add(jb);
  const jbPost = box(0.12, 0.9, 0.12, mat("#64748b"));
  jbPost.position.set(-5.5, 0.45, -3);
  root.add(jbPost);
  const cablePts = [
    new THREE.Vector3(-11.3, 0.3, -8.4),
    new THREE.Vector3(-8, 0.25, -6),
    new THREE.Vector3(-5.5, 0.9, -3),
    new THREE.Vector3(-2.5, 0.35, -1.2),
    new THREE.Vector3(-0.6, 0.8, 0.2),
  ];
  root.add(
    mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(cablePts), 40, 0.1, 6), mat("#1f2933"), {
      part: "cable",
    })
  );

  // flare stack
  const flare = cyl(0.35, 12, mat("#9ca3af", { metalness: 0.5 }));
  flare.position.set(36, 6, 8);
  root.add(flare);
  const flame = mesh(
    new THREE.ConeGeometry(0.7, 2.4, 16),
    new THREE.MeshBasicMaterial({ color: "#ff8a1f", transparent: true, opacity: 0.85 }),
    { cast: false }
  );
  flame.position.set(36, 13.2, 8);
  root.add(flame);

  // safety barriers around the slot edge
  for (const x of [-12.5, -10.5, 10.5, 12.5]) {
    const post = cyl(0.12, 1.1, yellow);
    post.position.set(x, 0.55, 0.6);
    root.add(post);
  }

  // workover rig (shown only while the ESP is being pulled)
  const rig = new THREE.Group();
  const lattice = mat("#e3a008", { metalness: 0.3 });
  const H = 18;
  for (const [x, z] of [[-1.6, -1.6], [1.6, -1.6], [-1.6, 1.6], [1.6, 1.6]]) {
    const leg = box(0.18, H, 0.18, lattice);
    leg.position.set(x * 0.75, H / 2, z * 0.75);
    leg.rotation.z = x * -0.025;
    leg.rotation.x = z * 0.025;
    rig.add(leg);
  }
  for (let i = 1; i < 9; i++) {
    const w = 2.4 * (1 - i / 22);
    const ringA = box(w, 0.1, 0.1, lattice);
    ringA.position.set(0, i * 2, 1.2 * (1 - i / 22));
    rig.add(ringA);
    const ringB = ringA.clone();
    ringB.position.z *= -1;
    rig.add(ringB);
  }
  const crown = box(1.6, 0.6, 1.6, mat("#b45309"));
  crown.position.y = H + 0.3;
  rig.add(crown);
  const truck = box(3, 2, 9, mat("#334155"));
  truck.position.set(0, 1, -7);
  rig.add(truck);
  rig.position.set(0, 0, -0.5);
  rig.visible = false;
  root.add(rig);

  Object.assign(refs, { screenMat, flame, rig, tree, meterScreenMat, headBox, meter });
  refs.halos.flowmeter = meterHalo;
  refs.focus.flowmeter = {
    target: [mp.x, mp.y + 0.3, mp.z],
    pos: [mp.x + 5.5, mp.y + 3.6, mp.z + 7.5],
  };
  Object.assign(refs.anchors, {
    flowmeter: mp.clone().add(new THREE.Vector3(0, 1.45, 0)),
    wellhead: new THREE.Vector3(0, 4.6, 0),
    vsd: new THREE.Vector3(-13, 4.2, -9),
    transformer: new THREE.Vector3(-20, 3.6, -1.5),
    separator: new THREE.Vector3(21, 3.6, -13),
  });
}

// ------------------------------------------------------------------ worker

function buildWorker(root, refs) {
  const worker = new THREE.Group();
  worker.userData.part = "worker";
  const coverall = mat("#1e3a8a");
  const vest = mat("#f97316", { roughness: 0.5 });
  const reflect = mat("#e5e7eb", { emissive: "#666666" });
  const skin = mat("#c68642");
  const hat = mat("#f8fafc", { roughness: 0.3 });

  const legs = [];
  for (const x of [-0.13, 0.13]) {
    const hip = new THREE.Group();
    hip.position.set(x, 0.9, 0);
    const leg = cyl(0.1, 0.85, coverall, { part: "worker" });
    leg.position.y = -0.43;
    hip.add(leg);
    const boot = box(0.18, 0.12, 0.3, mat("#3f2a1d"), { part: "worker" });
    boot.position.set(0, -0.86, 0.05);
    hip.add(boot);
    worker.add(hip);
    legs.push(hip);
  }
  const torso = box(0.48, 0.62, 0.28, vest, { part: "worker" });
  torso.position.y = 1.22;
  worker.add(torso);
  for (const yy of [1.08, 1.32]) {
    const stripe = box(0.5, 0.05, 0.3, reflect, { part: "worker" });
    stripe.position.y = yy;
    worker.add(stripe);
  }
  const arms = [];
  for (const x of [-0.31, 0.31]) {
    const sh = new THREE.Group();
    sh.position.set(x, 1.48, 0);
    const arm = cyl(0.07, 0.6, coverall, { part: "worker" });
    arm.position.y = -0.3;
    sh.add(arm);
    worker.add(sh);
    arms.push(sh);
  }
  const head = mesh(new THREE.SphereGeometry(0.14, 16, 12), skin, { part: "worker" });
  head.position.y = 1.7;
  worker.add(head);
  const dome = mesh(new THREE.SphereGeometry(0.17, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), hat, { part: "worker" });
  dome.position.y = 1.76;
  worker.add(dome);
  const brim = cyl(0.21, 0.025, hat, { part: "worker" });
  brim.position.y = 1.77;
  worker.add(brim);
  worker.scale.setScalar(1.15);
  root.add(worker);

  // patrol loop between the equipment
  const path = new THREE.CatmullRomCurve3(
    [
      new THREE.Vector3(-3, 0.2, -4),
      new THREE.Vector3(-9, 0.2, -5.5),
      new THREE.Vector3(-13, 0.2, -6.8), // in front of the VSD
      new THREE.Vector3(-16.5, 0.2, -6.5),
      new THREE.Vector3(-9, 0.2, -13),
      new THREE.Vector3(2, 0.2, -12),
      new THREE.Vector3(12, 0.2, -9.5),
      new THREE.Vector3(17, 0.2, -10),
      new THREE.Vector3(9, 0.2, -3),
      new THREE.Vector3(3, 0.2, -2.6),
    ],
    true
  );
  Object.assign(refs, { worker, legs, arms, path, walkT: 0 });
}

// -------------------------------------------------------------------- API

export function createScene(container) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(container.clientWidth, container.clientHeight);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = skyTexture();
  scene.fog = new THREE.Fog("#efe3cc", 160, 360);

  const camera = new THREE.PerspectiveCamera(42, container.clientWidth / container.clientHeight, 0.1, 1000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxDistance = 220;
  controls.minDistance = 4;

  scene.add(new THREE.HemisphereLight("#cfe8ff", "#b08a5a", 1.1));
  const sun = new THREE.DirectionalLight("#fff4e0", 2.4);
  sun.position.set(45, 70, 35);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -50, right: 50, top: 50, bottom: -50, near: 1, far: 220 });
  sun.shadow.bias = -0.0005;
  scene.add(sun);
  // fill light for the section face
  const fill = new THREE.DirectionalLight("#ffe9cf", 0.7);
  fill.position.set(-20, -10, 60);
  scene.add(fill);

  const root = new THREE.Group();
  scene.add(root);
  const refs = {};
  buildTerrain(root);
  buildWell(root, refs);
  buildSurface(root, refs);
  buildWorker(root, refs);

  const presets = {
    site: { pos: [72, 52, 92], target: [0, -14, -4] },
    section: { pos: [0, -46, 50], target: [0, -51, 0] },
    esp: { pos: [6, -55, 14], target: [0, -60, 0] },
    surface: { pos: [-26, 12, 20], target: [-6, 1, -6] },
  };
  let tween = null;
  function setView(name, instant = false) {
    const p = presets[name];
    if (!p) return;
    const to = { pos: new THREE.Vector3(...p.pos), target: new THREE.Vector3(...p.target) };
    if (instant) {
      camera.position.copy(to.pos);
      controls.target.copy(to.target);
      controls.update();
      return;
    }
    tween = { t: 0, from: { pos: camera.position.clone(), target: controls.target.clone() }, to };
  }
  setView("site", true);

  // Assembly states are status keys (normal / watch / alert / none). "none" = no data
  // or insufficient history: drawn neutral grey, never green.
  const state = {
    running: true,
    flowFrac: 1,
    stage: "none",
    motor: "none",
    overall: "none",
    gaugeFlag: null,
    flowFlag: false,
    status: "running",
    selected: null,
  };
  const colorFor = (k) => new THREE.Color(STATUS_COLORS[k] || NO_DATA_COLOR);
  function setState(s) {
    Object.assign(state, s);
    refs.stageMat.color.copy(colorFor(state.stage));
    refs.motorMat.color.copy(colorFor(state.motor));
    refs.screenMat.color.copy(state.running ? colorFor(state.overall) : new THREE.Color("#64748b"));
    refs.rig.visible = state.status === "workover" || state.status === "pulled" || state.status === "failed";
    refs.esp.visible = !(state.status === "workover");
    for (const [name, h] of Object.entries(refs.halos)) h.visible = state.selected === name;
  }

  function focus(name) {
    const f = refs.focus[name];
    if (!f) return false;
    followWorker = false;
    tween = {
      t: 0,
      from: { pos: camera.position.clone(), target: controls.target.clone() },
      to: { pos: new THREE.Vector3(...f.pos), target: new THREE.Vector3(...f.target) },
    };
    return true;
  }

  const raycaster = new THREE.Raycaster();
  function pick(clientX, clientY) {
    const rect = renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1
    );
    raycaster.setFromCamera(ndc, camera);
    const hits = raycaster.intersectObjects(root.children, true);
    // The casing is drawn see-through: a click passes through it to the parts inside
    // and only selects the casing when nothing else is behind it.
    let seeThrough = null;
    for (const h of hits) {
      if (!h.object.visible) continue;
      let o = h.object;
      while (o && !o.userData.part) o = o.parent;
      if (!o || !o.userData.part) continue;
      const part = o.userData.part;
      if (part === "ground") return seeThrough;
      if (SEE_THROUGH.has(part)) {
        seeThrough ??= part;
        continue;
      }
      return part;
    }
    return seeThrough;
  }

  /** Screen position of a selectable component's centre (used by the replay tests). */
  function screenOf(name) {
    const obj = {
      pump: refs.pump, motor: refs.motorMesh, discharge_gauge: refs.gaugeD,
      intake_gauge: refs.sensorMesh, flowmeter: refs.meter,
    }[name];
    if (!obj) return null;
    const c = new THREE.Box3().setFromObject(obj).getCenter(new THREE.Vector3()).project(camera);
    const r = renderer.domElement.getBoundingClientRect();
    return { x: r.left + ((c.x + 1) / 2) * r.width, y: r.top + ((1 - c.y) / 2) * r.height };
  }

  function project(anchorName) {
    const a = refs.anchors[anchorName];
    if (!a) return null;
    // underground parts are only labelled when the camera looks into the cut-away
    if (a.y < 0 && (camera.position.y > 2 || camera.position.z < 0)) return null;
    const v = a.clone().project(camera);
    if (v.z > 1) return null;
    return {
      x: ((v.x + 1) / 2) * renderer.domElement.clientWidth,
      y: ((1 - v.y) / 2) * renderer.domElement.clientHeight,
    };
  }

  const timer = new THREE.Timer();
  let followWorker = false;
  function frame(now) {
    timer.update(now);
    const rawDt = timer.getDelta();
    const dt = Number.isFinite(rawDt) ? Math.min(Math.max(rawDt, 0), 0.05) : 0;
    const t = Number.isFinite(timer.getElapsed()) ? timer.getElapsed() : 0;

    if (tween) {
      tween.t = Math.min(1, tween.t + dt / 1.2);
      const e = tween.t < 0.5 ? 2 * tween.t * tween.t : 1 - Math.pow(-2 * tween.t + 2, 2) / 2;
      camera.position.lerpVectors(tween.from.pos, tween.to.pos, e);
      controls.target.lerpVectors(tween.from.target, tween.to.target, e);
      if (tween.t >= 1) tween = null;
    }

    // pump rotation and fluid motion follow the state
    const spin = state.running ? 6 : 0;
    refs.pump.rotation.y += spin * dt;
    const speed = state.running ? 9 * state.flowFrac : 0;
    for (let i = 0; i < refs.upPos.length / 3; i++) {
      let y = refs.upPos[i * 3 + 1] + speed * dt * (0.8 + ((i * 37) % 10) / 25);
      if (y > 0) y = ESP.top;
      refs.upPos[i * 3 + 1] = y;
    }
    refs.fluid.geometry.attributes.position.needsUpdate = true;
    refs.fluid.visible = state.running;
    for (let i = 0; i < refs.inSeed.length; i++) {
      const side = i % 2 ? 1 : -1;
      let p = (refs.inSeed[i] + t * 0.25 * (state.running ? state.flowFrac : 0)) % 1;
      refs.inPos[i * 3] = side * (6 - p * 5.2);
      refs.inPos[i * 3 + 1] = -63 - (refs.inSeed[i] * 5);
    }
    refs.inflow.geometry.attributes.position.needsUpdate = true;

    // flagged gauge blinks amber
    const blink = Math.sin(t * 8) > 0 ? 1 : 0;
    const flagged = state.gaugeFlag;
    refs.gaugeD.material.emissive.set(flagged === "discharge" && blink ? "#f59e0b" : "#000000");
    refs.sensorMat.emissive.set(flagged === "intake" && blink ? "#f59e0b" : "#000000");
    refs.meterScreenMat.color.set(state.flowFlag && blink ? "#f59e0b" : "#1f2937");
    refs.motorMat.emissive.set(state.motor === "alert" && blink ? "#7f1d1d" : "#000000");
    const pulse = 0.45 + 0.2 * Math.sin(t * 3.2);
    for (const h of Object.values(refs.halos)) {
      if (!h.visible) continue;
      h.traverse((o) => {
        if (!o.material) return;
        o.material.opacity = o.isLineSegments ? 0.75 + 0.25 * Math.sin(t * 3.2) : pulse;
      });
    }

    // flare flicker
    refs.flame.scale.set(1 + Math.sin(t * 13) * 0.08, 1 + Math.sin(t * 7.3) * 0.15, 1);

    // worker patrol
    refs.walkT = (refs.walkT + dt * 0.012) % 1;
    const p = refs.path.getPointAt(refs.walkT);
    const ahead = refs.path.getPointAt((refs.walkT + 0.002) % 1);
    refs.worker.position.copy(p);
    refs.worker.lookAt(ahead.x, p.y, ahead.z);
    const swing = Math.sin(t * 6) * 0.5;
    refs.legs[0].rotation.x = swing;
    refs.legs[1].rotation.x = -swing;
    refs.arms[0].rotation.x = -swing * 0.8;
    refs.arms[1].rotation.x = swing * 0.8;
    if (followWorker) {
      const back = p.clone().sub(ahead).setY(0).normalize().multiplyScalar(9);
      const want = p.clone().add(back).add(new THREE.Vector3(0, 5, 0));
      camera.position.lerp(want, 0.05);
      controls.target.lerp(p.clone().add(new THREE.Vector3(0, 1.4, 0)), 0.1);
    }

    controls.update();
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  function resize() {
    const w = container.clientWidth;
    const h = container.clientHeight;
    camera.aspect = w / h;
    // On narrow screens the dashboard is a bottom sheet over the lower half of the view:
    // move the optical centre up so the focused part stays in the visible strip.
    if (w <= 760) camera.setViewOffset(w, h, 0, Math.round(h * 0.24), w, h);
    else camera.clearViewOffset();
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }
  resize();
  window.addEventListener("resize", resize);

  return {
    setState,
    focus,
    setView: (name) => {
      followWorker = name === "worker";
      if (!followWorker) setView(name);
    },
    pick,
    project,
    screenOf,
    renderer,
  };
}
