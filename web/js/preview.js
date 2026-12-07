import { app } from "../../../scripts/app.js";

const K = 1024 * 1024;

function snap(ratio, scale, mult) {
  return Math.max(mult, Math.round((ratio * scale) / mult) * mult);
}

function dims(wr, hr, mp, mult) {
  mult = Math.max(1, Math.round(Number(mult) || 8));
  mp = Math.min(200, Math.max(0.2, Number(mp) || 1));
  wr = Math.max(1e-9, Number(wr) || 1);
  hr = Math.max(1e-9, Number(hr) || 1);
  const scale = Math.sqrt((mp * K) / (wr * hr));
  return [snap(wr, scale, mult), snap(hr, scale, mult)];
}

const SPECS = {
  ResolutionFloatSelector: (get) => [1, get("ratio")],
  ResolutionSidesSelector: (get) => [get("width_ratio"), get("height_ratio")],
};

function attachPreview(nodeType, nodeName) {
  const spec = SPECS[nodeName];
  const onNodeCreated = nodeType.prototype.onNodeCreated;
  const onWidgetChanged = nodeType.prototype.onWidgetChanged;

  nodeType.prototype.onNodeCreated = function () {
    const r = onNodeCreated?.apply(this, arguments);
    const node = this;
    const el = document.createElement("div");
    el.style.cssText =
      "width:100%;text-align:center;font-size:12px;padding:2px 0;font-family:monospace;opacity:.85;";
    node.addDOMWidget("resolution_preview", "preview", el, { serialize: false });

    const get = (name) => {
      const w = node.widgets?.find((x) => x.name === name);
      return w ? Number(w.value) : NaN;
    };

    let last = "";
    const update = () => {
      const [wr, hr] = spec(get);
      const [w, h] = dims(wr, hr, get("megapixels"), get("multiple"));
      const text = Number.isFinite(w) && Number.isFinite(h)
        ? `${w} × ${h}  (${((w * h) / K).toFixed(2)} MP)`
        : " — ";
      if (text !== last) {
        last = text;
        el.textContent = text;
        node.setSize?.([node.size[0], node.computeSize()[1]]);
      }
    };

    node.__resPreview = update;
    update();
    return r;
  };

  nodeType.prototype.onWidgetChanged = function () {
    const r = onWidgetChanged?.apply(this, arguments);
    this.__resPreview?.();
    return r;
  };
}

app.registerExtension({
  name: "ResolutionSelectors.Preview",
  beforeRegisterNodeDef(nodeType, nodeData) {
    if (SPECS[nodeData.name]) attachPreview(nodeType, nodeData.name);
  },
});