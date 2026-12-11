// Text painted into a canvas (the 3D scene's sprites and the 2D charts' axes) is not in the
// page's DOM, so it cannot carry a `data-layer` attribute. Every such text goes through
// paintText(), which draws it and records it with its evidence layer; the replay test reads
// the record (window.pumpguardViewer.paintedText) and checks that no painted number is
// untagged. tests/e2e checks that no other code calls fillText / strokeText.

const LAYERS = new Set(["measurement", "physics_prediction", "estimate", "uncertainty", "illustration", "context", "truth"]);
const record = new Map();

export function paintText(g, text, x, y, layer, where) {
  if (!LAYERS.has(layer)) throw new Error(`paintText: unknown layer ${layer} for "${text}"`);
  g.fillText(text, x, y);
  const key = `${where}\u0000${text}`;
  if (!record.has(key)) record.set(key, { text: String(text), layer, where });
}

/** Several lines painted as one label; recorded as one text (lines joined by " / "). */
export function paintLines(g, lines, x, y0, lineHeight, layer, where) {
  if (!LAYERS.has(layer)) throw new Error(`paintLines: unknown layer ${layer} for "${lines.join(" / ")}"`);
  lines.forEach((line, i) => g.fillText(line, x, y0 + i * lineHeight));
  const text = lines.join(" / ");
  const key = `${where}\u0000${text}`;
  if (!record.has(key)) record.set(key, { text, layer, where });
}

export function paintedText() {
  return [...record.values()];
}
