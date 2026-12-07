import { app } from "../../../scripts/app.js";

/*
 * Resolution Selector UI.
 *
 * The backend node owns all real widgets; this extension hides them and draws
 * one HTML panel instead. Keeping the native widgets alive (hidden) means the
 * prompt, workflow JSON, undo history and API all keep working unchanged.
 */

const MODE_PIXELS = "Pixels";
const MODE_FLOAT = "Float ratio";
const MODE_SIDES = "Integer ratio";
const MODE_REP = "Replicator";
const MODES = [MODE_PIXELS, MODE_FLOAT, MODE_SIDES, MODE_REP];

const HIDDEN_WIDGETS = [
  "mode",
  "multiple",
  "width",
  "height",
  "ratio",
  "megapixels",
  "width_ratio",
  "height_ratio",
];

const K = 1024 * 1024;
const PANEL_HEIGHT = 120;
const STYLE_ID = "resolution-selector-panel-style";

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

function toInt(v, fallback) {
  const n = Number(v);
  return Number.isFinite(n) ? Math.round(n) : fallback;
}

function toFloat(v, fallback) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

/* Python's round() breaks exact .5 ties toward the even neighbour. */
function roundHalfEven(x) {
  const floor = Math.floor(x);
  const diff = x - floor;
  if (diff > 0.5) return floor + 1;
  if (diff < 0.5) return floor;
  return floor % 2 === 0 ? floor : floor + 1;
}

function snap(value, multiple) {
  const m = clamp(toInt(multiple, 8), 8, 128);
  return Math.max(m, roundHalfEven(toInt(value, m) / m) * m);
}

function dims(wRatio, hRatio, megapixels, multiple) {
  const m = clamp(toInt(multiple, 8), 8, 128);
  const mp = clamp(toFloat(megapixels, 1), 0.2, 200);
  const wr = Math.max(1e-9, toFloat(wRatio, 1));
  const hr = Math.max(1e-9, toFloat(hRatio, 1));
  const scale = Math.sqrt((mp * K) / (wr * hr));
  return [snap(wr * scale, m), snap(hr * scale, m)];
}

function normalizeMode(value) {
  const mode = String(value ?? MODE_PIXELS);
  return MODES.includes(mode) ? mode : MODE_PIXELS;
}

function formatSize(width, height) {
  return `${width} × ${height} px (${((width * height) / K).toFixed(2)} MP)`;
}

function ensureStyle() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = `
.rcp, .rcp * { box-sizing: border-box; }
.rcp {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 6px;
  color: var(--input-text, #ddd);
  font: 11px/1.2 system-ui, -apple-system, "Segoe UI", sans-serif;
  overflow: hidden;
}
.rcp input[type="number"], .rcp select {
  background: var(--comfy-input-bg, #222);
  color: var(--input-text, #ddd);
  border: 1px solid var(--border-color, #555);
  border-radius: 4px;
  padding: 1px 4px;
  height: 22px;
  font: inherit;
  min-width: 0;
}
.rcp input[type="number"]::-webkit-inner-spin-button,
.rcp input[type="number"]::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
.rcp input[type="number"] { -moz-appearance: textfield; appearance: textfield; }
.rcp input:focus, .rcp select:focus { outline: 1px solid var(--border-color, #888); outline-offset: 0; }
.rcp-head { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
.rcp-mult { flex: 0 0 auto; width: 74px; }
.rcp-mult input { flex: 1; width: 40px; }
.rcp-select { flex: 1 1 auto; }
.rcp-body { display: flex; flex-direction: column; gap: 4px; flex: 1 1 auto; min-height: 46px; }
.rcp-mode { display: flex; flex-direction: column; gap: 4px; }
.rcp-mode[hidden] { display: none; }
.rcp-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; align-items: center; }
.rcp-grid3 { display: grid; grid-template-columns: 1fr auto 1fr; gap: 4px; align-items: center; }
.rcp-colon { opacity: 0.6; text-align: center; }
.rcp-field { display: flex; align-items: center; gap: 4px; min-width: 0; }
.rcp-field input { flex: 1 1 auto; width: 100%; }
.rcp-tag { font-size: 9px; letter-spacing: 0.04em; opacity: 0.7; white-space: nowrap; }
.rcp-hint { font-size: 9px; line-height: 12px; opacity: 0.55; }
.rcp-rep {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  opacity: 0.8;
}
.rcp-result {
  flex: 0 0 auto;
  text-align: center;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
  padding-top: 4px;
  border-top: 1px solid rgba(127, 127, 127, 0.25);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0.9;
}
`;
  document.head.appendChild(style);
}

function mk(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

function makeInput(options) {
  const input = mk("input", "rcp-num");
  input.type = "number";
  input.inputMode = "decimal";
  if (options.min != null) input.min = String(options.min);
  if (options.max != null) input.max = String(options.max);
  if (options.step != null) input.step = String(options.step);
  input.title = options.title ?? "";
  return input;
}

function makeField(tagText, input, className) {
  const wrap = mk("div", `rcp-field${className ? ` ${className}` : ""}`);
  wrap.append(mk("span", "rcp-tag", tagText), input);
  return wrap;
}

function setup(node) {
  if (node.__rcpSelector || typeof node.addDOMWidget !== "function") return;

  const widgets = {};
  for (const name of HIDDEN_WIDGETS) {
    const widget = node.widgets?.find((w) => w.name === name);
    if (widget) widgets[name] = widget;
  }
  if (!widgets.mode || !widgets.multiple) return;

  node.__rcpSelector = true;
  ensureStyle();

  for (const widget of Object.values(widgets)) widget.hidden = true;

  const valueOf = (name, fallback) => {
    const widget = widgets[name];
    return widget ? toFloat(widget.value, fallback) : fallback;
  };
  const put = (name, value) => {
    const widget = widgets[name];
    if (!widget) return;
    if (widget.value !== value) widget.value = value;
  };

  /* ---------- panel markup ---------- */

  const panel = mk("div", "rcp");

  const head = mk("div", "rcp-head");
  const multipleInput = makeInput({ min: 8, max: 128, step: 4, title: "Snap width and height to this multiple. Applies to every mode." });
  head.append(
    makeField("MULT", multipleInput, "rcp-mult"),
  );

  const modeSelect = mk("select", "rcp-select");
  modeSelect.title = "Resolution mode.";
  for (const mode of MODES) {
    const option = document.createElement("option");
    option.value = mode;
    option.textContent = mode;
    modeSelect.append(option);
  }
  head.append(modeSelect);

  const body = mk("div", "rcp-body");

  const pixelsBlock = mk("div", "rcp-mode");
  const pixelsW = makeInput({ min: 1, max: 10000, step: 1, title: "Requested width in pixels." });
  const pixelsH = makeInput({ min: 1, max: 10000, step: 1, title: "Requested height in pixels." });
  const pixelsGrid = mk("div", "rcp-grid");
  pixelsGrid.append(makeField("W", pixelsW), makeField("H", pixelsH));
  pixelsBlock.append(pixelsGrid, mk("div", "rcp-hint", "Entered sides are corrected to the multiple."));

  const floatBlock = mk("div", "rcp-mode");
  const ratioInput = makeInput({ min: 0.01, max: 5, step: 0.0001, title: "height / width. 1.0 = square, >1 = portrait." });
  const floatMp = makeInput({ min: 0.2, max: 200, step: 0.01, title: "Target total megapixels." });
  const floatGrid = mk("div", "rcp-grid");
  floatGrid.append(makeField("RATIO", ratioInput), makeField("MP", floatMp));
  floatBlock.append(floatGrid, mk("div", "rcp-hint", "ratio = height / width; 1.0 is square."));

  const sidesBlock = mk("div", "rcp-mode");
  const sidesW = makeInput({ min: 1, max: 10000, step: 1, title: "Width part of the ratio, e.g. 9 in 9:16." });
  const sidesH = makeInput({ min: 1, max: 10000, step: 1, title: "Height part of the ratio, e.g. 16 in 9:16." });
  const sidesGrid = mk("div", "rcp-grid3");
  sidesGrid.append(
    makeField("W", sidesW),
    mk("span", "rcp-colon", ":"),
    makeField("H", sidesH),
  );
  const sidesMp = makeInput({ min: 0.2, max: 200, step: 0.01, title: "Target total megapixels." });
  sidesBlock.append(sidesGrid, makeField("MP", sidesMp));

  const repBlock = mk("div", "rcp-mode rcp-rep");
  repBlock.textContent = "Replicator";

  body.append(pixelsBlock, floatBlock, sidesBlock, repBlock);

  const result = mk("div", "rcp-result", "—");
  result.title = "Calculated output resolution.";

  panel.append(head, body, result);

  /* ---------- helpers bound to this node ---------- */

  let syncing = false;
  let lastImage = null;
  let lastNonReplicator = normalizeMode(widgets.mode.value);

  const imageSlot = () => {
    const index = node.inputs?.findIndex((input) => input.name === "image") ?? -1;
    return index >= 0 ? index : -1;
  };

  const imageConnected = () => {
    const index = imageSlot();
    if (index < 0) return false;
    if (typeof node.isInputConnected === "function") {
      try {
        return node.isInputConnected(index) === true;
      } catch {
        /* fall through to the raw link */
      }
    }
    return node.inputs[index].link != null;
  };

  const applyMode = () => {
    const mode = normalizeMode(widgets.mode.value);
    pixelsBlock.hidden = mode !== MODE_PIXELS;
    floatBlock.hidden = mode !== MODE_FLOAT;
    sidesBlock.hidden = mode !== MODE_SIDES;
    repBlock.hidden = mode !== MODE_REP;

    const repOption = Array.from(modeSelect.options).find((option) => option.value === MODE_REP);
    if (repOption) repOption.disabled = !imageConnected();
  };

  const updateResult = () => {
    const mode = normalizeMode(widgets.mode.value);
    const multiple = multipleInput.value;
    let text;

    if (mode === MODE_PIXELS) {
      const m = clamp(toInt(multiple, 8), 8, 128);
      const width = snap(clamp(toInt(pixelsW.value, toInt(valueOf("width", 1024), 1024)), 1, 10000), m);
      const height = snap(clamp(toInt(pixelsH.value, toInt(valueOf("height", 1024), 1024)), 1, 10000), m);
      text = formatSize(width, height);
    } else if (mode === MODE_FLOAT) {
      const [width, height] = dims(1, ratioInput.value, floatMp.value, multiple);
      text = formatSize(width, height);
    } else if (mode === MODE_SIDES) {
      const [width, height] = dims(sidesW.value, sidesH.value, sidesMp.value, multiple);
      text = formatSize(width, height);
    } else if (!imageConnected()) {
      text = "connect an image";
    } else if (lastImage) {
      const m = clamp(toInt(multiple, 8), 8, 128);
      text = formatSize(snap(lastImage.width, m), snap(lastImage.height, m));
    } else {
      text = "run to read image";
    }

    result.textContent = text;
  };

  const setControl = (input, value) => {
    if (document.activeElement === input) return;
    const next = String(value);
    if (input.value !== next) input.value = next;
  };

  const refreshFromNode = () => {
    syncing = true;
    setControl(multipleInput, clamp(toInt(valueOf("multiple", 8), 8), 8, 128));
    setControl(pixelsW, clamp(toInt(valueOf("width", 1024), 1024), 1, 10000));
    setControl(pixelsH, clamp(toInt(valueOf("height", 1024), 1024), 1, 10000));
    setControl(ratioInput, clamp(toFloat(valueOf("ratio", 1), 1), 0.01, 5));
    const mp = clamp(toFloat(valueOf("megapixels", 1), 1), 0.2, 200);
    setControl(floatMp, mp);
    setControl(sidesMp, mp);
    setControl(sidesW, clamp(toInt(valueOf("width_ratio", 1), 1), 1, 10000));
    setControl(sidesH, clamp(toInt(valueOf("height_ratio", 1), 1), 1, 10000));
    setControl(modeSelect, normalizeMode(widgets.mode.value));
    syncing = false;
    applyMode();
    updateResult();
  };

  const setMode = (mode) => {
    mode = normalizeMode(mode);
    if (mode === MODE_REP && !imageConnected()) mode = lastNonReplicator;
    if (mode !== MODE_REP) lastNonReplicator = mode;
    put("mode", mode);
    modeSelect.value = mode;
    applyMode();
    updateResult();
  };

  const syncConnectionState = () => {
    const connected = imageConnected();
    if (!connected) lastImage = null;
    const repOption = Array.from(modeSelect.options).find((option) => option.value === MODE_REP);
    if (repOption) repOption.disabled = !connected;
    if (!connected && normalizeMode(widgets.mode.value) === MODE_REP) {
      setMode(lastNonReplicator);
      return;
    }
    applyMode();
    updateResult();
  };

  /* ---------- field events ---------- */

  const bind = (input, name, spec) => {
    input.addEventListener("input", () => {
      if (syncing) return;
      const raw = input.value;
      if (raw === "" || raw === "-" || raw === ".") return;
      const value = Number(raw);
      if (!Number.isFinite(value)) return;
      put(name, spec.integer ? Math.round(value) : value);
      updateResult();
    });

    input.addEventListener("blur", () => {
      let value = Number(input.value);
      if (!Number.isFinite(value)) value = spec.fallback;
      value = clamp(value, spec.min, spec.max);
      if (spec.integer) value = Math.round(value);
      else {
        const factor = 10 ** (spec.decimals ?? 4);
        value = Math.round(value * factor) / factor;
      }
      if (spec.integer && spec.snapped) value = snap(value, multipleInput.value);
      input.value = String(value);
      put(name, value);
      updateResult();
    });
  };

  bind(multipleInput, "multiple", { min: 8, max: 128, integer: true, fallback: 8 });
  bind(pixelsW, "width", { min: 1, max: 10000, integer: true, snapped: true, fallback: 1024 });
  bind(pixelsH, "height", { min: 1, max: 10000, integer: true, snapped: true, fallback: 1024 });
  bind(ratioInput, "ratio", { min: 0.01, max: 5, integer: false, fallback: 1 });
  bind(floatMp, "megapixels", { min: 0.2, max: 200, integer: false, decimals: 2, fallback: 1 });
  bind(sidesW, "width_ratio", { min: 1, max: 10000, integer: true, fallback: 1 });
  bind(sidesH, "height_ratio", { min: 1, max: 10000, integer: true, fallback: 1 });
  bind(sidesMp, "megapixels", { min: 0.2, max: 200, integer: false, decimals: 2, fallback: 1 });

  /* A new multiple must rewrite the pixel fields, not just the preview line. */
  multipleInput.addEventListener("blur", () => {
    if (normalizeMode(widgets.mode.value) !== MODE_PIXELS) return;
    const multiple = clamp(toInt(multipleInput.value, 8), 8, 128);
    for (const [input, name, fallback] of [
      [pixelsW, "width", 1024],
      [pixelsH, "height", 1024],
    ]) {
      const value = snap(clamp(toInt(input.value, fallback), 1, 10000), multiple);
      input.value = String(value);
      put(name, value);
    }
    updateResult();
  });

  modeSelect.addEventListener("change", () => {
    const mode = normalizeMode(modeSelect.value);
    if (mode === MODE_REP && !imageConnected()) {
      modeSelect.value = normalizeMode(widgets.mode.value);
      return;
    }
    if (mode !== MODE_REP) lastNonReplicator = mode;
    put("mode", mode);
    applyMode();
    updateResult();
  });

  panel.addEventListener("pointerenter", refreshFromNode);

  /* ---------- the DOM widget ---------- */

  const domWidget = node.addDOMWidget("resolution_ui", "resolution_ui", panel, {
    serialize: false,
    getMinHeight: () => PANEL_HEIGHT,
    getMaxHeight: () => PANEL_HEIGHT,
    getHeight: () => PANEL_HEIGHT,
  });
  domWidget.serialize = false;
  domWidget.options.serialize = false;
  domWidget.computeSize = () => [0, PANEL_HEIGHT];

  /* ---------- execution + graph lifecycle ---------- */

  const previousExecuted = node.onExecuted;
  node.onExecuted = function (message) {
    const returned = previousExecuted?.apply(this, arguments);
    const pick = (key) => {
      const value = message?.[key];
      return Array.isArray(value) ? value[0] : value;
    };
    const width = Number(pick("image_width"));
    const height = Number(pick("image_height"));
    if (Number.isFinite(width) && Number.isFinite(height) && width > 0 && height > 0) {
      lastImage = { width, height };
    }
    updateResult();
    return returned;
  };

  const previousConfigure = node.onConfigure;
  node.onConfigure = function () {
    const result = previousConfigure?.apply(this, arguments);
    setTimeout(() => {
      refreshFromNode();
      syncConnectionState();
    }, 0);
    return result;
  };

  const previousConnectionsChange = node.onConnectionsChange;
  node.onConnectionsChange = function (type, index, connected, linkInfo, inputInfo) {
    const result = previousConnectionsChange?.apply(this, arguments);
    const name = inputInfo?.name ?? node.inputs?.[index]?.name;
    if (name === "image") syncConnectionState();
    return result;
  };

  refreshFromNode();
  syncConnectionState();

  /* New nodes otherwise keep the editor's default height and show dead space. */
  try {
    const computed = node.computeSize?.();
    if (computed && Number.isFinite(computed[1])) {
      node.setSize([node.size?.[0] ?? computed[0], computed[1]]);
    }
  } catch {
    /* sizing is cosmetic; never block node creation */
  }
}

app.registerExtension({
  name: "ResolutionSelector.Panel",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "ResolutionCustomSelector") return;
    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const result = onNodeCreated?.apply(this, arguments);
      setup(this);
      return result;
    };
  },
});