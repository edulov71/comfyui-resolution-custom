import { app } from "../../../scripts/app.js";

/*
 * Resolution Custom Selector: per-mode field visibility + link gating.
 *
 * The mode widget is a plain combo of strings; this extension never touches
 * its options array (that fight produced [object Object] labels under
 * DynamicCombo). Fields are native widgets hidden per mode, the technique
 * this pack shipped and validated before. Replicator and Prompt JSON are
 * selectable only while their sockets carry a link; losing the link drops
 * the mode back to the last good one. The bottom line shows the last
 * executed result (replayed from cache via has_intermediate_output).
 */

const NODE = "ResolutionCustomSelector";
const MODE_PROMPT = "Prompt JSON";
const MODE_REP = "Replicator";
const FALLBACK = "Pixels";
const MULTIPLE_DEFAULT = 8;

const MODE_FIELDS = {
  "Pixels": ["width", "height"],
  "Float ratio": ["ratio", "megapixels"],
  "Integer ratio": ["width_ratio", "height_ratio", "megapixels"],
  "Replicator": [],
  "Prompt JSON": ["megapixels"],
};
const ALL_FIELDS = ["width", "height", "ratio", "megapixels", "width_ratio", "height_ratio"];

function slotLinked(node, name) {
  const s = node.inputs?.find((i) => i.name === name);
  return !!s && s.link != null && s.link !== -1;
}

function modeAllowed(node, mode) {
  if (mode === MODE_REP) return slotLinked(node, "image");
  if (mode === MODE_PROMPT) return slotLinked(node, "llm_json");
  return true;
}

function widgetByName(node, name) {
  return node.widgets?.find((x) => x.name === name) ?? null;
}

function migrateLegacy(node, named) {
  // schema order changed (multiple precedes mode): old positional
  // widgets_values arrive swapped; named payloads are authoritative
  const w = widgetByName(node, "mode");
  const m = widgetByName(node, "multiple");
  if (!w) return;
  if (named) {
    for (const [k, v] of Object.entries(named)) {
      const name = k.startsWith("mode.") ? k.slice(5) : k;
      if (name === "mode") {
        if (typeof v === "string" && MODE_FIELDS[v] !== undefined) w.value = v;
        continue;
      }
      const fw = widgetByName(node, name);
      if (fw && typeof v !== "object" && v !== undefined) fw.value = v;
    }
    return;
  }
  if (m && typeof m.value === "string" && MODE_FIELDS[m.value] !== undefined
      && (typeof w.value === "number" || !MODE_FIELDS[w.value])) {
    // positional legacy: mode name landed in multiple, number in mode
    const modeName = m.value;
    m.value = (typeof w.value === "number") ? w.value : MULTIPLE_DEFAULT;
    w.value = modeName;
  }
}

function applyMode(node, named) {
  const w = widgetByName(node, "mode");
  if (!w) return;
  migrateLegacy(node, named);
  if (w.value && typeof w.value === "object") {
    // legacy poisoned value: recover the key if present
    const cand = [w.value.mode, w.value.value, ...Object.values(w.value)]
      .find((v) => typeof v === "string" && MODE_FIELDS[v] !== undefined);
    w.value = cand ?? FALLBACK;
  }
  if (!modeAllowed(node, w.value)) {
    const fb = node.__lastGoodMode && modeAllowed(node, node.__lastGoodMode)
      ? node.__lastGoodMode : FALLBACK;
    w.value = fb;
  }
  node.__lastGoodMode = w.value;

  // plain combo: options.values is a string array we own; filtering it is
  // the original pack's validated behavior (DynamicCombo internals made this
  // unsafe and produced [object Object] labels)
  if (w.options && Array.isArray(w.options.values)) {
    const allowed = Object.keys(MODE_FIELDS).filter((m) => modeAllowed(node, m));
    if (JSON.stringify(w.options.values) !== JSON.stringify(allowed)) {
      w.options.values = allowed;
    }
  }

  const visible = MODE_FIELDS[w.value] ?? [];
  for (const name of ALL_FIELDS) {
    const fw = widgetByName(node, name);
    if (fw) fw.hidden = !visible.includes(name);
  }
  node.setSize?.([node.size[0], node.computeSize()[1]]);
  node.setDirtyCanvas?.(true, true);
}

function attach(nodeType) {
  const origCreate = nodeType.prototype.onNodeCreated;
  nodeType.prototype.onNodeCreated = function () {
    const r = origCreate?.apply(this, arguments);
    const node = this;

    const el = document.createElement("div");
    el.style.cssText =
      "width:100%;text-align:center;font-size:12px;padding:2px 0;font-family:monospace;opacity:.85;white-space:pre-wrap;";
    el.textContent = "— not run yet —";
    this.addDOMWidget("resolution_result", "text", el, { serialize: false });
    this.__setResult = (t) => {
      el.textContent = t;
      this.setSize?.([this.size[0], this.computeSize()[1]]);
      this.setDirtyCanvas?.(true, false);
    };

    const origConn = this.onConnectionsChange;
    this.onConnectionsChange = function (kind, index, connected, slotInfo) {
      const res = origConn?.apply(this, arguments);
      if (kind === 1 || kind === 2) applyMode(this);
      return res;
    };

    const origWidgetChange = this.onWidgetChanged;
    this.onWidgetChanged = function (name, value, old, pos) {
      const res = origWidgetChange?.apply(this, arguments);
      if (name === "mode") applyMode(this);
      return res;
    };

    applyMode(this);
    return r;
  };

  const origConfig = nodeType.prototype.onConfigure;
  nodeType.prototype.onConfigure = function (info) {
    const r = origConfig?.apply(this, arguments);
    const node = this;
    const named = info?.widgets_values_named ?? null;
    setTimeout(() => applyMode(node, named), 0);
    setTimeout(() => applyMode(node, named), 600);
    return r;
  };

  const origExec = nodeType.prototype.onExecuted;
  nodeType.prototype.onExecuted = function (payload) {
    const r = origExec?.apply(this, arguments);
    try {
      const ui = payload?.resolution_text ? payload : (payload?.ui ?? {});
      const texts = ui.resolution_text;
      if (Array.isArray(texts) && this.__setResult) this.__setResult(String(texts[0]));
    } catch (err) {
      console.warn("ResolutionCustomSelector result line:", err);
    }
    return r;
  };
}

app.registerExtension({
  name: "ResolutionSelectors.DynamicGate",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name === NODE) attach(nodeType);
  },
});
