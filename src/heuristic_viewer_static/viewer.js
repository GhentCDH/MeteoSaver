// MeteoSaver detection viewer (served by src/heuristic_viewer.py).
// Every change of a setting runs the detection again on the server (debounced); the result is drawn as SVG over the image.
"use strict";

const RUN_DELAY_MS = 250;
const LAYER_CACHE_SIZE = 8;
const SVG_NS = "http://www.w3.org/2000/svg";

const TABLE_LAYERS = [
  ["original", "Original"],
  ["binarized", "Black and white (step 1)"],
  ["lines", "Ruled lines found (step 4)"],
  ["without_lines", "Without ruled lines (step 4)"],
  ["text_only", "Handwriting only, noise removed"],
  ["blobs", "Blobs: cell candidates (step 5)"],
];
const SHEET_LAYERS = [
  ["sheet:original", "Original"],
  ["sheet:binarized", "Black and white (step 1)"],
];
const OVERLAYS = {
  table: [
    ["boxes", "Detected cells", "var(--kept)", true],
    ["rejected", "Rejected blobs (size filter)", "var(--rejected)", true],
    ["rows", "Rows (as the transcription groups them)", "linear-gradient(90deg,#e5484d,#e0a800,#12a150,#2f6fde)", false],
  ],
  sheet: [
    ["region", "Table crop (crop_* settings)", "var(--table)", true, "Drag borders to change table crop (whole sheet shown)"],
    ["outline", "Detected table outline", "var(--outline)", true],
  ],
};

// ---------------------------------------------------------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------------------------------------------------------

const $ = (selector) => document.querySelector(selector);
const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
const client = Math.random().toString(36).slice(2);  // this page, for the server to drop its outdated requests

async function api(method, params = {}) {
  const response = await fetch(`api/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Viewer-Token": token },
    body: JSON.stringify(params),
  });
  const body = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
  if (!response.ok || body.error) throw new Error(body.error || `HTTP ${response.status}`);
  return body.result;
}

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const child of children.flat()) if (child != null) el.append(child);
  return el;
}

function svg(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  for (const child of children) el.append(child);
  return el;
}

function debounce(fn, ms) {
  let timer;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); };
}

let toastTimer;
function toast(text, ms = 4000) {
  const el = $("#toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), ms);
}

function setStatus(text, error = false) {
  const el = $("#status");
  el.textContent = text;
  el.classList.toggle("error", error);
}

// ---------------------------------------------------------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------------------------------------------------------

const state = {
  info: null,
  detector: null,     // the detector description from the server
  values: {},         // current values
  fileValues: {},     // values in the opened table settings
  configuration: null, // the opened table settings: {name, path, detectors: {name: {values, unused}}}
  sheets: [],
  sheetId: null,
  view: "sheet",
  layer: { table: "original", sheet: "sheet:original" },
  overlays: {},
  generation: 0,
  result: null,       // last detection result for the current sheet
  resultKey: null,
  imageKey: null,     // key of the image that is shown
  imageSize: null,
  layerCache: new Map(),
  dragging: false,    // an edge of the table crop is being dragged
};
for (const list of Object.values(OVERLAYS)) for (const [key, , , on] of list) state.overlays[key] = on;

const valuesKey = () => JSON.stringify(state.values);
const currentLayer = () => state.layer[state.view];

// ---------------------------------------------------------------------------------------------------------------------------
// Zoom and pan: one <g> with a transform, the image and the overlay in image pixels
// ---------------------------------------------------------------------------------------------------------------------------

const view = { scale: 1, x: 0, y: 0 };

function applyTransform() {
  $("#world").setAttribute("transform", `matrix(${view.scale} 0 0 ${view.scale} ${view.x} ${view.y})`);
  drawScaleBar();
  drawMeasure();
}

// Scale bar: a round number of image pixels (1, 2 or 5 × 10ⁿ) that is 60–150 screen pixels long
function drawScaleBar() {
  const target = 100 / view.scale;
  const power = 10 ** Math.floor(Math.log10(target));
  const length = [1, 2, 5, 10].map((m) => m * power).find((l) => l * view.scale >= 60) || 10 * power;
  $("#scale-bar").style.width = `${length * view.scale}px`;
  $("#scale-text").textContent = `${length.toLocaleString("en")} px`;
}

// Measuring (shift + drag): a line and its bounding box, in image pixels; stays until the next click
let measure = null;

function drawMeasure() {
  const group = $("#measure");
  group.replaceChildren();
  if (!measure) return;
  const [x1, y1] = measure.from, [x2, y2] = measure.to;
  const sx = (x) => x * view.scale + view.x, sy = (y) => y * view.scale + view.y;
  const dx = Math.abs(x2 - x1), dy = Math.abs(y2 - y1);
  group.append(
    svg("rect", { class: "measure-box", x: sx(Math.min(x1, x2)), y: sy(Math.min(y1, y2)), width: dx * view.scale, height: dy * view.scale }),
    svg("line", { class: "measure-line", x1: sx(x1), y1: sy(y1), x2: sx(x2), y2: sy(y2) }),
  );
  const label = svg("text", { x: sx(x2) + 10, y: sy(y2) - 10 });
  label.textContent = `${Math.round(Math.hypot(dx, dy))} px  (Δx ${Math.round(dx)}, Δy ${Math.round(dy)})`;
  group.append(label);
}

function showCursor(clientX, clientY) {
  if (!state.imageSize) return;
  const [x, y] = toImage(clientX, clientY);
  const inside = x >= 0 && y >= 0 && x < state.imageSize.width && y < state.imageSize.height;
  $("#cursor-pos").textContent = inside ? `x ${Math.floor(x)}, y ${Math.floor(y)}` : "";
}

function fit() {
  if (!state.imageSize) return;
  const box = $("#canvas").getBoundingClientRect();
  const pad = 0.04;
  const { width, height } = state.imageSize;
  view.scale = Math.min((box.width * (1 - 2 * pad)) / width, (box.height * (1 - 2 * pad)) / height);
  view.x = (box.width - width * view.scale) / 2;
  view.y = (box.height - height * view.scale) / 2;
  applyTransform();
}

function zoomAt(clientX, clientY, factor) {
  const box = $("#canvas").getBoundingClientRect();
  const px = clientX - box.left, py = clientY - box.top;
  const scale = Math.min(40, Math.max(0.01, view.scale * factor));
  factor = scale / view.scale;
  view.x = px - (px - view.x) * factor;
  view.y = py - (py - view.y) * factor;
  view.scale = scale;
  applyTransform();
}

function setupViewer() {
  const canvas = $("#canvas");
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const lines = e.deltaMode === 1 ? 20 : 1;
    zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * lines * 0.0015));
  }, { passive: false });
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    if (e.shiftKey) {
      const point = toImage(e.clientX, e.clientY);
      drag = { measuring: true };
      measure = { from: point, to: point };
      canvas.classList.add("measuring");
      drawMeasure();
      return;
    }
    if (measure) { measure = null; drawMeasure(); }
    drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
    canvas.classList.add("panning");
  });
  canvas.addEventListener("pointermove", (e) => {
    showCursor(e.clientX, e.clientY);
    if (!drag) return;
    if (drag.measuring) {
      measure.to = toImage(e.clientX, e.clientY);
      drawMeasure();
      return;
    }
    view.x = drag.vx + e.clientX - drag.x;
    view.y = drag.vy + e.clientY - drag.y;
    applyTransform();
  });
  canvas.addEventListener("pointerleave", () => { if (!drag) $("#cursor-pos").textContent = ""; });
  const end = () => { drag = null; canvas.classList.remove("panning", "measuring"); };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  new ResizeObserver(() => fit()).observe(canvas);
}

// ---------------------------------------------------------------------------------------------------------------------------
// Controls
// ---------------------------------------------------------------------------------------------------------------------------

function buildDetectorSelect() {
  const select = $("#detector");
  select.replaceChildren(...state.info.detectors.map((d) => h("option", { value: d.name }, d.label)));
  select.disabled = state.info.detectors.length < 2;
  select.addEventListener("change", () => selectDetector(select.value));
}

function selectDetector(name) {
  state.detector = state.info.detectors.find((x) => x.name === name);
  state.fileValues = { ...state.configuration.detectors[name].values };
  state.values = { ...state.fileValues };
  buildParams();
  buildUnused();
  scheduleRun();
}

// ---------------------------------------------------------------------------------------------------------------------------
// Table settings: the default (never changed) and the ones saved in configurations/table_settings/
// ---------------------------------------------------------------------------------------------------------------------------

// Settings for the shown sheet only (not saved), e.g. a rotation tried by hand
const transientKeys = () => new Set(state.detector.params.filter((p) => p.transient).map((p) => p.key));
const isDirty = () => { const t = transientKeys(); return Object.keys(state.values).some((k) => !t.has(k) && state.values[k] !== state.fileValues[k]); };

function buildConfigurationSelect() {
  const select = $("#configuration");
  const base = state.info.base_name;
  const saved = state.info.configurations.filter((n) => n !== base);
  select.replaceChildren(
    h("option", { value: base }, `${base}.ini (default, never changed)`),
    saved.length ? h("optgroup", { label: "Saved" }, saved.map((n) => h("option", { value: n }, `${n}.ini`))) : null,
  );
  select.value = state.configuration.name;
  $("#config-path").textContent = state.configuration.path;
}

async function openConfiguration(name) {
  if (isDirty() && !confirm("The current values have not been saved. Open the other table settings anyway?")) {
    $("#configuration").value = state.configuration.name;
    return;
  }
  try {
    state.configuration = await api("open_configuration", { name });
  } catch (error) {
    toast(`Cannot open the table settings: ${error.message}`);
    $("#configuration").value = state.configuration.name;
    return;
  }
  buildConfigurationSelect();
  selectDetector(state.detector.name);
}

// Help texts: one fixed element above everything, so that it is not cut off by the scrolling sidebar
function showTooltip(target, text) {
  const tip = $("#tooltip");
  tip.textContent = text;
  tip.hidden = false;
  const r = target.getBoundingClientRect();
  const width = tip.offsetWidth, height = tip.offsetHeight;
  const left = r.right + 8 + width < innerWidth ? r.right + 8 : Math.max(8, r.left - 8 - width);
  tip.style.left = `${left}px`;
  tip.style.top = `${Math.min(Math.max(8, r.top - 6), innerHeight - height - 8)}px`;
}

function hideTooltip() {
  $("#tooltip").hidden = true;
}

function buildSheetSelect() {
  const select = $("#sheet");
  const groups = new Map();
  for (const s of state.sheets) {
    if (!groups.has(s.group)) groups.set(s.group, h("optgroup", { label: s.group }));
    groups.get(s.group).append(h("option", { value: s.id }, s.name));
  }
  select.replaceChildren(...groups.values());
  if (state.sheetId) select.value = state.sheetId;
}

function selectSheet(id) {
  if (!id || id === state.sheetId) return;
  state.sheetId = id;
  measure = null;
  drawMeasure();
  $("#sheet").value = id;
  // A rotation tried by hand belongs to the previous sheet
  for (const p of state.detector.params.filter((q) => q.transient && state.values[q.key] != null)) {
    state.values[p.key] = null;
    document.querySelector(`.param[data-key="${p.key}"]`)?.sync();
    document.querySelector(`.param[data-key="${p.key}"]`)?.classList.remove("changed");
  }
  state.result = null;
  state.resultKey = null;
  state.imageKey = null;
  state.imageSize = null;
  $("#overlay").replaceChildren();
  $("#background").removeAttribute("href");
  $("#stats").replaceChildren();
  runNow();
}

function stepSheet(delta) {
  const i = state.sheets.findIndex((s) => s.id === state.sheetId);
  const next = state.sheets[i + delta];
  if (next) selectSheet(next.id);
}

function buildViewControls() {
  for (const button of document.querySelectorAll("#view button")) {
    button.addEventListener("click", () => setView(button.dataset.view));
  }
  $("#layer").addEventListener("change", (e) => {
    state.layer[state.view] = e.target.value;
    showLayer();
  });
  renderViewControls();
}

function setView(name) {
  state.view = name;
  state.imageSize = null;
  measure = null;
  drawMeasure();
  renderViewControls();
  focusGroups();
  showLayer();
  drawOverlay();
}

// Open the setting groups that act on what is shown and collapse those of the other display (groups for both keep their state)
function focusGroups() {
  for (const details of document.querySelectorAll("#params .group[data-view]")) details.open = details.dataset.view === state.view;
}

function renderViewControls() {
  for (const button of document.querySelectorAll("#view button")) button.classList.toggle("on", button.dataset.view === state.view);
  const layers = state.view === "table" ? TABLE_LAYERS : SHEET_LAYERS;
  $("#layer").replaceChildren(...layers.map(([value, label]) => h("option", { value }, label)));
  $("#layer").value = currentLayer();
  $("#overlays").replaceChildren(...OVERLAYS[state.view].map(([key, label, color, , hint]) => h("label", hint ? { title: hint } : {},
    h("input", { type: "checkbox", checked: state.overlays[key], onchange: (e) => { state.overlays[key] = e.target.checked; drawOverlay(); } }),
    h("span", { class: "swatch", style: `background:${color}` }),
    label,
  )));
}

function buildParams() {
  const d = state.detector;
  const container = $("#params");
  container.replaceChildren(h("h2", { class: "params-title" }, "Detection settings, step by step"));
  d.groups.forEach((group) => {
    const params = d.params.filter((p) => p.group === group.name);
    const details = h("details", { class: "group", open: true, "data-view": group.view || null },
      h("summary", {}, group.title || group.name),
      group.tip ? h("div", { class: "tip muted" }, group.tip) : null,
      params.map(buildParam),
    );
    container.append(details);
  });
  focusGroups();
}

function buildParam(p) {
  const wrap = h("div", { class: "param", "data-key": p.key });
  const reset = h("button", { class: "reset", title: "Back to the value of the opened table settings", onclick: () => setValue(p, state.fileValues[p.key]) }, "↺");
  const help = h("span", { class: "help", tabindex: "0",
    onmouseenter: (e) => showTooltip(e.currentTarget, p.help), onmouseleave: hideTooltip,
    onfocus: (e) => showTooltip(e.currentTarget, p.help), onblur: hideTooltip }, "?");
  if (p.kind === "choice") {
    const select = h("select", { onchange: (e) => setValue(p, e.target.value) }, p.choices.map((c) => h("option", { value: c }, c)));
    wrap.append(h("div", { class: "head" }, h("span", { class: "name" }, p.key), help, reset), select);
    wrap.sync = () => (select.value = state.values[p.key]);
  } else if (p.transient) {
    // Off (null) until switched on; then a slider like the others. Not saved, and reset for another sheet.
    const toggle = h("input", { type: "checkbox", title: "Use this for the shown sheet" });
    const number = h("input", { type: "number", min: p.min, max: p.max, step: p.step });
    const range = h("input", { type: "range", min: p.min, max: p.max, step: p.step });
    toggle.addEventListener("change", () => setValue(p, toggle.checked ? (state.result?.sheet?.deskew_angle ?? 0) : null));
    range.addEventListener("input", () => setValue(p, Number(range.value)));
    number.addEventListener("change", () => setValue(p, Number(number.value)));
    wrap.classList.add("transient");
    wrap.append(h("div", { class: "head" }, toggle, h("span", { class: "name" }, p.key), help, number), range,
      h("div", { class: "muted" }, "this sheet only, not saved"));
    wrap.sync = () => {
      const on = state.values[p.key] != null;
      toggle.checked = on;
      number.disabled = range.disabled = !on;
      number.value = range.value = on ? state.values[p.key] : 0;
    };
  } else {
    const number = h("input", { type: "number", min: p.min, max: p.max, step: p.step });
    const range = h("input", { type: "range", min: p.min, max: p.max, step: p.step });
    // The slider runs the detection while it is dragged (debounced); the number box when it is changed
    range.addEventListener("input", () => setValue(p, Number(range.value)));
    number.addEventListener("change", () => setValue(p, Number(number.value)));
    wrap.append(h("div", { class: "head" }, h("span", { class: "name" }, p.key), help, number, reset), range);
    wrap.sync = () => { number.value = state.values[p.key]; range.value = state.values[p.key]; };
  }
  wrap.sync();
  wrap.classList.toggle("changed", state.values[p.key] !== state.fileValues[p.key]);
  return wrap;
}

function setValue(p, value) {
  if (value === null && p.transient) {
    // switched off
  } else if (p.kind === "int") {
    value = Math.round(Math.min(p.max, Math.max(p.min, Number(value))));
    if (p.odd && value % 2 === 0) value += 1;
    if (!Number.isFinite(value)) return;
  } else if (p.kind === "float") {
    value = Math.round(Math.min(p.max, Math.max(p.min, Number(value))) * 10000) / 10000;
    if (!Number.isFinite(value)) return;
  }
  state.values[p.key] = value;
  const wrap = document.querySelector(`.param[data-key="${p.key}"]`);
  wrap.sync();
  wrap.classList.toggle("changed", value !== state.fileValues[p.key]);
  scheduleRun();
}

function buildUnused() {
  const list = state.configuration.detectors[state.detector.name].unused;
  $("#unused").hidden = !list.length;
  $("#unused-list").replaceChildren(...list.map((u) => h("div", {},
    h("code", {}, `${u.key} = ${u.value}`), h("div", { class: "muted" }, u.reason))));
}

// ---------------------------------------------------------------------------------------------------------------------------
// Running the detection and showing the images
// ---------------------------------------------------------------------------------------------------------------------------

const scheduleRun = debounce(runNow, RUN_DELAY_MS);

async function runNow() {
  if (!state.sheetId || !state.detector) return;
  const generation = ++state.generation;
  const sheetId = state.sheetId;
  const key = valuesKey();
  const layer = currentLayer();
  $("#overlay").classList.add("outdated");
  setStatus("Detecting…");
  try {
    const result = await api("run", { client, id: sheetId, detector: state.detector.name, generation, values: state.values, layer });
    if (result.stale || generation !== state.generation || sheetId !== state.sheetId) return;  // a newer request is on its way
    state.result = result;
    state.resultKey = key;
    if (result.layer) cacheLayer(sheetId, key, result.layer.name, result.layer);
    $("#overlay").classList.remove("outdated");
    if (result.error) setStatus(result.error, true);
    else setStatus(`${result.stats.kept} cells · ${result.seconds} s`);
    showLayer();
    drawOverlay();
    drawStats();
  } catch (error) {
    if (generation === state.generation) setStatus(error.message, true);
  }
}

function layerCacheKey(sheetId, key, layer) {
  // Every image belongs to one detection result (the sheet too: it is shown as rotated by the deskewing)
  return `${sheetId}|${layer}|${key}`;
}

function cacheLayer(sheetId, key, layer, image) {
  const cache = state.layerCache;
  cache.set(layerCacheKey(sheetId, key, layer), image);
  while (cache.size > LAYER_CACHE_SIZE) cache.delete(cache.keys().next().value);
}

async function showLayer() {
  if (!state.sheetId) return;
  const sheetId = state.sheetId;
  const layer = currentLayer();
  // The images belong to a detection result: show the ones of the last result, and fetch them if needed
  const key = state.resultKey;
  if (!state.result || (state.view === "table" && !state.result.table)) return;
  const cacheKey = layerCacheKey(sheetId, key, layer);
  let image = state.layerCache.get(cacheKey);
  if (!image) {
    $("#background").classList.add("outdated");
    try {
      image = await api("layer", { id: sheetId, detector: state.detector.name, values: JSON.parse(key), layer });
    } catch (error) {
      setStatus(error.message, true);
      return;
    }
    if (sheetId !== state.sheetId || layer !== currentLayer()) return;
    if (!image) return;
    cacheLayer(sheetId, key, layer, image);
  }
  $("#background").classList.remove("outdated");
  if (state.imageKey === cacheKey) return;
  state.imageKey = cacheKey;
  const background = $("#background");
  background.setAttribute("href", image.url);
  background.setAttribute("width", image.width);
  background.setAttribute("height", image.height);
  const sizeChanged = !state.imageSize || state.imageSize.width !== image.width || state.imageSize.height !== image.height;
  state.imageSize = { width: image.width, height: image.height };
  if (sizeChanged) fit();
}

// ---------------------------------------------------------------------------------------------------------------------------
// Overlay and statistics
// ---------------------------------------------------------------------------------------------------------------------------

function rect([x, y, w, h], cls, title, color) {
  const el = svg("rect", { x, y, width: w, height: h, class: cls });
  if (color) el.style.stroke = color;
  if (title) el.append(svg("title", {}, document.createTextNode(title)));
  return el;
}

function rowColor(i) {
  return `hsl(${(i * 137.5) % 360} 75% 42%)`;
}

// ---------------------------------------------------------------------------------------------------------------------------
// Dragging the edges of the table crop (whole sheet shown): the crop values follow, the detection runs on release
// ---------------------------------------------------------------------------------------------------------------------------

const CROP_EDGES = { top: "crop_top", bottom: "crop_bottom", left: "crop_left", right: "crop_right" };

function toImage(clientX, clientY) {
  const box = $("#canvas").getBoundingClientRect();
  return [(clientX - box.left - view.x) / view.scale, (clientY - box.top - view.y) / view.scale];
}

// The crop from the outline and the crop values, as the detection computes it (table_and_cell_detection)
function cropRegion([ox, oy, ow, oh], v) {
  return [ox + v.crop_left, oy + v.crop_top, ow - v.crop_left - v.crop_right, oh - v.crop_top - v.crop_bottom];
}

function placeCrop(overlay, region) {
  const [x, y, w, h] = region;
  const el = overlay.querySelector(".table-region");
  el.setAttribute("x", x); el.setAttribute("y", y); el.setAttribute("width", w); el.setAttribute("height", h);
  const ends = { top: [x, y, x + w, y], bottom: [x, y + h, x + w, y + h], left: [x, y, x, y + h], right: [x + w, y, x + w, y + h] };
  for (const [edge, [x1, y1, x2, y2]] of Object.entries(ends)) {
    const line = overlay.querySelector(`.crop-handle[data-edge="${edge}"]`);
    if (line) { line.setAttribute("x1", x1); line.setAttribute("y1", y1); line.setAttribute("x2", x2); line.setAttribute("y2", y2); }
  }
  const label = overlay.querySelector(".region-label");
  if (label) { label.setAttribute("x", x + 10); label.setAttribute("y", y - Number(label.getAttribute("font-size")) / 2); }
}

function addCropHandles(overlay, outline) {
  for (const edge of Object.keys(CROP_EDGES)) {
    const line = svg("line", { class: "crop-handle", "data-edge": edge });
    line.append(svg("title", {}, document.createTextNode(`Drag borders to change table crop (${CROP_EDGES[edge]})`)));
    line.addEventListener("pointerdown", (e) => startCropDrag(e, edge, outline));
    overlay.append(line);
  }
  placeCrop(overlay, cropRegion(outline, state.values));
}

function startCropDrag(event, edge, outline) {
  event.stopPropagation();  // not a pan of the view
  event.preventDefault();
  const handle = event.currentTarget;
  handle.setPointerCapture(event.pointerId);
  const key = CROP_EDGES[edge];
  const p = state.detector.params.find((q) => q.key === key);
  const wrap = document.querySelector(`.param[data-key="${key}"]`);
  const [ox, oy, ow, oh] = outline;
  const start = state.values[key];
  state.dragging = true;
  const move = (e) => {
    const [ix, iy] = toImage(e.clientX, e.clientY);
    const raw = { top: iy - oy, bottom: oy + oh - iy, left: ix - ox, right: ox + ow - ix }[edge];
    state.values[key] = Math.round(Math.min(p.max, Math.max(p.min, raw)));
    wrap.sync();
    placeCrop($("#overlay"), cropRegion(outline, state.values));
  };
  const end = () => {
    handle.removeEventListener("pointermove", move);
    handle.removeEventListener("pointerup", end);
    handle.removeEventListener("pointercancel", end);
    state.dragging = false;
    const value = state.values[key];
    state.values[key] = start;
    setValue(p, value);  // marks it as changed and runs the detection
  };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", end);
  handle.addEventListener("pointercancel", end);
}

function drawOverlay() {
  if (state.dragging) return;  // a result that arrives during a drag is drawn after it
  const overlay = $("#overlay");
  overlay.replaceChildren();
  const r = state.result;
  if (!r) return;
  if (state.view === "sheet") {
    const s = r.sheet;
    const names = { auto: "detected", too_large: "outline larger than max table size: fixed crop", not_found: "no outline found: fixed crop" };
    if (state.overlays.outline && s.largest_contour_box) {
      overlay.append(rect(s.largest_contour_box, "table-outline", "Largest outline on the sheet"));
    }
    if (state.overlays.region && s.table_region) {
      const [x, y] = s.table_region;
      // The crop values only apply to a detected outline (not to the fixed crops)
      const hint = s.table_detection === "auto" ? "Drag borders to change table crop" : "Fixed crop: no outline was detected to crop from";
      overlay.append(rect(s.table_region, "table-region", hint));
      const size = Math.round(s.width / 70);  // readable when the whole sheet is in view
      overlay.append(svg("text", { x: x + 10, y: y - size / 2, class: "region-label", fill: "var(--table)", "font-size": size },
        document.createTextNode(`Table crop (${names[s.table_detection] || s.table_detection})`), svg("title", {}, document.createTextNode(hint))));
      if (s.table_detection === "auto" && s.largest_contour_box) addCropHandles(overlay, s.largest_contour_box);
    }
    return;
  }
  if (!r.table) return;
  if (state.overlays.rejected) {
    for (const b of r.rejected) overlay.append(rect(b, "box-rejected", `rejected: ${b[2]} × ${b[3]} px`));
  }
  if (state.overlays.rows && r.rows.length) {
    r.rows.forEach((row, i) => {
      if (!row) return;
      const color = rowColor(i);
      for (const b of row) overlay.append(rect(b, b[4] ? "box-kept box-added" : "box-kept", `row ${i + 1}: ${b[2]} × ${b[3]} px${b[4] ? " (added in a gap)" : ""}`, color));
      const first = row[0];
      overlay.append(svg("text", { x: first[0] - 8, y: first[1] + first[3] / 2 + 8, "text-anchor": "end", class: "row-label", fill: color },
        document.createTextNode(String(i + 1))));
    });
  } else if (state.overlays.boxes) {
    for (const b of r.boxes) overlay.append(rect(b, "box-kept", `${b[2]} × ${b[3]} px`));
  }
}

function histogram(values, lo, hi, title) {
  const w = 240, ht = 60, bins = 40;
  const max = Math.max(hi * 1.6, lo + 10);
  const counts = new Array(bins).fill(0);
  for (const v of values) counts[Math.min(bins - 1, Math.floor((v / max) * bins))]++;
  const top = Math.max(1, ...counts);
  const bw = w / bins;
  const g = svg("svg", { viewBox: `0 0 ${w} ${ht + 14}` });
  counts.forEach((c, i) => {
    const centre = ((i + 0.5) / bins) * max;
    const inside = centre >= lo && centre <= hi;
    const bh = (c / top) * ht;
    g.append(svg("rect", { x: i * bw + 0.5, y: ht - bh, width: bw - 1, height: bh, fill: inside ? "#12a150" : "#c9c9c4" }));
  });
  for (const v of [lo, hi]) {
    const x = (v / max) * w;
    g.append(svg("line", { x1: x, x2: x, y1: 0, y2: ht, stroke: "#e5484d", "stroke-width": 1.5 }));
    g.append(svg("text", { x, y: ht + 12, "text-anchor": "middle", "font-size": 10, fill: "#6b6f76" }, document.createTextNode(v)));
  }
  return [h("h3", {}, title), g];
}

function drawStats() {
  const r = state.result;
  const el = $("#stats");
  if (!r || !r.stats) { el.replaceChildren(); return; }
  const s = r.stats;
  const detection = { auto: "detected", too_large: "fixed crop (too large)", not_found: "fixed crop (no outline)" };
  const deskew = { auto: "auto", fixed: "fixed", manual: "by hand, this sheet", off: "off", unreliable: "no clear angle: start angle" };
  const angle = `${s.deskew_angle > 0 ? "+" : ""}${s.deskew_angle}°`;
  const rows = [
    ["Rotation (deskew)", s.deskew === "off" ? "off" : `${angle} (${deskew[s.deskew] || s.deskew})`],
    ["Table", detection[s.table_detection] || s.table_detection],
  ];
  if (!r.table) {
    el.replaceChildren(h("table", {}, rows.map(([k, val]) => h("tr", {}, h("td", {}, k), h("td", {}, String(val))))));
    return;
  }
  rows.push(["Table size", s.table_size], ["Blobs found", s.blobs], ["Cells kept", s.kept], ["Rejected by size", s.rejected]);
  if (s.expected_rows != null) {
    rows.push(["Rows (expected)", `${s.rows} (${s.expected_rows})`]);
    rows.push(["Full rows (24 cells)", s.full_rows]);
    rows.push(["Boxes added in gaps", s.added_boxes]);
  }
  rows.push(["Time", `${r.seconds} s`]);
  const v = state.values;
  el.replaceChildren(
    h("table", {}, rows.map(([k, val]) => h("tr", {}, h("td", {}, k), h("td", {}, String(val))))),
    ...histogram(r.sizes.map((x) => x[0]), v.min_cell_width_threshold, v.max_cell_width_threshold, "Blob widths (px)"),
    ...histogram(r.sizes.map((x) => x[1]), v.min_cell_height_threshold, v.max_cell_height_threshold, "Blob heights (px)"),
  );
}

// ---------------------------------------------------------------------------------------------------------------------------
// Images, saving, keys
// ---------------------------------------------------------------------------------------------------------------------------

async function addFiles(files) {
  let last = null;
  for (const file of files) {
    if (!file.type.startsWith("image/")) continue;
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
    try {
      last = await api("add_image", { name: file.name, data });
      state.sheets.push(last);
    } catch (error) {
      toast(`${file.name}: ${error.message}`);
    }
  }
  if (last) {
    buildSheetSelect();
    selectSheet(last.id);
  }
}

function setupFiles() {
  const input = $("#file-input");
  $("#add-images").addEventListener("click", () => input.click());
  input.addEventListener("change", () => { addFiles([...input.files]); input.value = ""; });
  const hint = $("#drop-hint");
  let depth = 0;
  document.addEventListener("dragenter", (e) => { e.preventDefault(); depth++; hint.hidden = false; });
  document.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; hint.hidden = true; } });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    depth = 0;
    hint.hidden = true;
    addFiles([...e.dataTransfer.files]);
  });
}

async function save() {
  // Saved as configurations/table_settings/<name>.ini; the default is never changed. There is no default name: one has to be given.
  const input = $("#config-name");
  const name = input.value.trim();
  if (!name) {
    input.classList.add("invalid");
    input.focus();
    toast("⚠ Give the table settings a name before saving them (they are saved as configurations/table_settings/<name>.ini).");
    return;
  }
  const request = { detector: state.detector.name, values: state.values, name, source: state.configuration.name };
  try {
    let result = await api("save", request);
    if (result.exists) {
      if (!confirm(`Table settings named "${result.name}" already exist:\n${result.path}\n\nReplace it?`)) return;
      result = await api("save", { ...request, overwrite: true });
    }
    state.info.configurations = result.configurations;
    state.configuration = await api("open_configuration", { name: result.name });
    buildConfigurationSelect();
    state.fileValues = { ...state.configuration.detectors[state.detector.name].values };
    for (const wrap of document.querySelectorAll(".param")) wrap.classList.toggle("changed", state.values[wrap.dataset.key] !== state.fileValues[wrap.dataset.key]);
    toast(`Saved: ${result.path}`);
  } catch (error) {
    toast(`Not saved: ${error.message}`);
  }
}

function resetAll() {
  state.values = { ...state.fileValues };
  buildParams();
  scheduleRun();
}

function setupKeys() {
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input:not([type=checkbox]), select, textarea")) return;
    if (e.key === "Escape" && measure) { measure = null; drawMeasure(); }
    else if (e.key === "f") fit();
    else if (e.key === "t") setView(state.view === "table" ? "sheet" : "table");
    else if (e.key === "ArrowLeft") stepSheet(-1);
    else if (e.key === "ArrowRight") stepSheet(1);
  });
}

async function start() {
  if (!token) {
    setStatus("No token: open the link that was printed in the terminal.", true);
    return;
  }
  try {
    state.info = await api("load");
  } catch (error) {
    setStatus(error.message, true);
    return;
  }
  state.configuration = state.info.configuration;
  state.sheets = state.info.sheets;
  buildConfigurationSelect();
  buildDetectorSelect();
  buildSheetSelect();
  buildViewControls();
  setupViewer();
  setupFiles();
  setupKeys();
  $("#sheet").addEventListener("change", (e) => selectSheet(e.target.value));
  $("#prev").addEventListener("click", () => stepSheet(-1));
  $("#next").addEventListener("click", () => stepSheet(1));
  $("#save").addEventListener("click", save);
  $("#configuration").addEventListener("change", (e) => openConfiguration(e.target.value));
  $("#config-name").addEventListener("input", (e) => e.target.classList.remove("invalid"));
  $("#config-name").addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
  $("#params").addEventListener("scroll", hideTooltip);
  $("#reset").addEventListener("click", resetAll);
  for (const message of state.info.messages || []) console.info(message);
  selectDetector(state.info.detectors[0].name);
  if (state.sheets.length) selectSheet(state.sheets[0].id);
  else setStatus("No images found in full_datadir: add images with the button or drop them here.");
}

start();
