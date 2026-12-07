import json
import math
import re

from typing_extensions import override
from comfy_api.latest import ComfyExtension, io

RATIO_MIN = 0.01
RATIO_MAX = 5.0
SIDE_MIN = 1
SIDE_MAX = 10000
MP_MIN = 0.2
MP_MAX = 200.0
MULTIPLE_DEFAULT = 8

MODE_PIXELS = "Pixels"
MODE_FLOAT = "Float ratio"
MODE_SIDES = "Integer ratio"
MODE_REPLICATOR = "Replicator"
MODE_PROMPT = "Prompt JSON"
MODES = [MODE_PIXELS, MODE_FLOAT, MODE_SIDES, MODE_REPLICATOR, MODE_PROMPT]


def _dims(w_ratio: float, h_ratio: float, megapixels: float, multiple: int) -> tuple[int, int]:
    """Total pixels -> width/height snapped to ``multiple``. Pure math, no side effects."""
    multiple = min(max(int(multiple), 8), 128)
    w_ratio = max(float(w_ratio), 1e-9)
    h_ratio = max(float(h_ratio), 1e-9)
    # No MP clamp here: ratio widgets clamp their own values via schema, and
    # machine-supplied mp must reach the math as-is.
    megapixels = float(megapixels)

    scale = math.sqrt(megapixels * 1024 * 1024 / (w_ratio * h_ratio))
    width = max(multiple, round(w_ratio * scale / multiple) * multiple)
    height = max(multiple, round(h_ratio * scale / multiple) * multiple)
    return width, height


def _snap(value: int, multiple: int) -> int:
    """Snap a pixel side to the nearest multiple, never below one multiple."""
    multiple = min(max(int(multiple), 8), 128)
    return max(multiple, round(int(value) / multiple) * multiple)


_JSON_BLOCK = re.compile(r"\{.*?\}", re.S)


def _parse_number(value) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def parse_llm_json(raw: str, fallback_mp: float, multiple: int) -> tuple[int, int, str]:
    """Turn an LLM-style answer into (width, height, note).

    Accepted shapes (top-level keys, extra keys ignored):
      * {"width": W, "height": H}  -> exact pixels, both snapped to multiple
      * {"aspect_ratio": "X:Y"}    -> integer sides + MP budget (X:Y means W:H)
      * {"aspect_ratio": 1.777}    -> single float = W/H ratio + MP budget
      * {"mp": 2.0} or {"MP": 2.0} -> used as-is (machine input, no clamp);
        only the node's fallback field is clamped to guard manual typos
      * "16:9", "1.777", "1920x1080" also accepted as bare payloads.
    The multiple (divider) always applies last, even to exact sizes.
    """
    if raw is None or not str(raw).strip():
        raise ValueError(
            'Prompt JSON mode needs content in the "llm_json" input: either link a '
            'text source or paste the answer. Expected keys: width+height, '
            "aspect_ratio (\"X:Y\" or float), optional mp/MP."
        )
    text = str(raw).strip()
    # strip common LLM decorations: ```json fences and prose around the object
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()

    data = None
    brace = _JSON_BLOCK.search(text)
    candidates = []
    if brace:
        candidates.append(brace.group(0))
    candidates.append(text)  # bare "16:9" / "1.777" handled below
    for cand in candidates:
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                data = parsed
                break
            if isinstance(parsed, (int, float, str)):
                data = {"aspect_ratio": parsed}
                break
        except (json.JSONDecodeError, ValueError):
            continue
    if data is None:
        # tolerate non-JSON shorthands: "16:9", "1.777", "1920x1080"
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:xX]\s*(\d+(?:\.\d+)?)\s*", text)
        if m:
            data = {"aspect_ratio": f"{m.group(1)}:{m.group(2)}"}
        else:
            n = _parse_number(text)
            if n is None:
                raise ValueError(
                    f"Prompt JSON: could not find a JSON object or ratio in {raw!r}. "
                    'Use {"width":W,"height":H}, {"aspect_ratio":"X:Y"} or '
                    '{"aspect_ratio":float}, optionally with "mp".'
                )
            data = {"aspect_ratio": n}

    keys_lower = {str(k).lower(): v for k, v in data.items()}

    mp = keys_lower.get("mp")
    mp_val = _parse_number(mp) if mp is not None else None
    if mp_val is not None:
        if mp_val <= 0:
            raise ValueError(f"Prompt JSON: mp must be positive, got {mp_val}.")
        mp_note = f"mp from JSON: {mp_val:.2f}"
    else:
        # Manual widget only: the 0.2-200 clamp exists to catch UI typos.
        # Machine-supplied mp above, exact sizes, and Replicator dims are
        # honored as-is; only the multiple is applied to them.
        mp_val = min(max(float(fallback_mp), MP_MIN), MP_MAX)
        mp_note = f"mp from node: {mp_val:.2f}"

    w = _parse_number(keys_lower.get("width"))
    h = _parse_number(keys_lower.get("height"))
    if w is not None and h is not None and w >= 1 and h >= 1:
        out = (_snap(round(w), multiple), _snap(round(h), multiple))
        return out[0], out[1], f"exact size from JSON, snapped ({mp_note} unused)"

    ar = keys_lower.get("aspect_ratio")
    if ar is None:
        raise ValueError(
            "Prompt JSON: needs either width+height or aspect_ratio. "
            f"Got keys: {sorted(data.keys())}."
        )

    if isinstance(ar, str):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[:xX]\s*(\d+(?:\.\d+)?)\s*", ar)
        if m:
            wr, hr = float(m.group(1)), float(m.group(2))
            note = f"aspect {m.group(1)}:{m.group(2)}"
        else:
            n = _parse_number(ar)
            if n is None:
                raise ValueError(f"Prompt JSON: bad aspect_ratio {ar!r}, use \"X:Y\" or a float.")
            wr, hr = n, 1.0
            note = f"ratio {n:g} (W/H)"
    else:
        n = _parse_number(ar)
        if n is None:
            raise ValueError(f"Prompt JSON: bad aspect_ratio {ar!r}, use \"X:Y\" or a float.")
        wr, hr = n, 1.0
        note = f"ratio {n:g} (W/H)"

    if not (RATIO_MIN / 1 <= wr / hr <= RATIO_MAX * 10) or wr <= 0 or hr <= 0:
        raise ValueError(f"Prompt JSON: implausible ratio {wr:g}:{hr:g}.")
    width, height = _dims(wr, hr, mp_val, multiple)
    return width, height, f"{note}, {mp_note}"


class ResolutionFloatSelector(io.ComfyNode):
    """Width/height from an arbitrary (possibly irrational) height/width ratio."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ResolutionFloatSelector",
            display_name="Resolution Float Selector",
            category="utilities",
            description="Calculate width and height from a float height/width ratio and a megapixel target.",
            inputs=[
                io.Float.Input(
                    "ratio",
                    default=1.0,
                    min=RATIO_MIN,
                    max=RATIO_MAX,
                    step=0.0001,
                    round=0.0001,
                    tooltip="height / width. 1.0 = square, >1 = portrait, <1 = landscape. Up to 4 decimals.",
                ),
                io.Float.Input(
                    "megapixels",
                    default=1.0,
                    min=MP_MIN,
                    max=MP_MAX,
                    step=0.01,
                    round=0.01,
                    tooltip="Target total megapixels. 1.0 MP ~ 1024x1024 for square.",
                ),
                io.Int.Input(
                    id="multiple",
                    default=MULTIPLE_DEFAULT,
                    min=8,
                    max=128,
                    step=8,
                    tooltip="Round the result to the nearest multiple of this number.",
                    advanced=True,
                ),
            ],
            outputs=[
                io.Int.Output("width", tooltip="Calculated width in pixels."),
                io.Int.Output("height", tooltip="Calculated height in pixels."),
            ],
        )

    @classmethod
    def execute(cls, ratio: float, megapixels: float, multiple: int) -> io.NodeOutput:
        ratio = min(max(float(ratio), RATIO_MIN), RATIO_MAX)
        width, height = _dims(1.0, ratio, megapixels, multiple)
        return io.NodeOutput(width, height)


class ResolutionSidesSelector(io.ComfyNode):
    """Width/height from an integer W:H aspect ratio and a megapixel target."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ResolutionSidesSelector",
            display_name="Resolution Sides Selector",
            category="utilities",
            description="Calculate width and height from integer aspect ratio sides and a megapixel target.",
            inputs=[
                io.Int.Input(
                    "width_ratio",
                    default=1,
                    min=SIDE_MIN,
                    max=SIDE_MAX,
                    step=1,
                    tooltip="Width part of the ratio, e.g. 9 in 9:16.",
                ),
                io.Int.Input(
                    "height_ratio",
                    default=1,
                    min=SIDE_MIN,
                    max=SIDE_MAX,
                    step=1,
                    tooltip="Height part of the ratio, e.g. 16 in 9:16.",
                ),
                io.Float.Input(
                    "megapixels",
                    default=1.0,
                    min=MP_MIN,
                    max=MP_MAX,
                    step=0.01,
                    round=0.01,
                    tooltip="Target total megapixels. 1.0 MP ~ 1024x1024 for square.",
                ),
                io.Int.Input(
                    id="multiple",
                    default=MULTIPLE_DEFAULT,
                    min=8,
                    max=128,
                    step=8,
                    tooltip="Round the result to the nearest multiple of this number.",
                    advanced=True,
                ),
            ],
            outputs=[
                io.Int.Output("width", tooltip="Calculated width in pixels."),
                io.Int.Output("height", tooltip="Calculated height in pixels."),
            ],
        )

    @classmethod
    def execute(cls, width_ratio: int, height_ratio: int, megapixels: float, multiple: int) -> io.NodeOutput:
        width_ratio = min(max(int(width_ratio), SIDE_MIN), SIDE_MAX)
        height_ratio = min(max(int(height_ratio), SIDE_MIN), SIDE_MAX)
        width, height = _dims(width_ratio, height_ratio, megapixels, multiple)
        return io.NodeOutput(width, height)


class ResolutionCustomSelector(io.ComfyNode):
    """Single node, five resolution modes, plain combo + native per-mode widgets.

    Design law: no DynamicCombo. A plain io.Combo holds strings only, so the
    popup can never render an object; mode fields are body widgets toggled by
    visibility in JS. Replicator and Prompt JSON are selectable only while
    their sockets are wired (image, llm_json). Prompt JSON takes the LLM
    answer through the llm_json STRING socket (link-only, no widget).
    Fields per mode: Pixels W,H; Float ratio+MP; Integer ratio W:H+MP;
    Replicator: multiple only; Prompt: multiple+MP (MP used only when the
    JSON carries no mp). Raw sizes are taken as-is, snapped to the multiple.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ResolutionCustomSelector",
            display_name="Resolution Custom Selector",
            category="utilities",
            description=(
                "One node, five ways to set the output size: direct pixels, a float "
                "height/width ratio, an integer W:H ratio, a replica of a wired image, "
                "or a JSON answer streamed into the llm_json socket (width+height, "
                'aspect_ratio "X:Y" or float, optional mp as-is). Every mode snaps '
                "to the global multiple."
            ),
            has_intermediate_output=True,
            inputs=[
                io.Int.Input(
                    "multiple",
                    default=MULTIPLE_DEFAULT,
                    min=8,
                    max=128,
                    step=4,
                    tooltip="Global: snap the result to this multiple. Every mode, always.",
                ),
                io.Combo.Input(
                    "mode",
                    options=MODES,
                    default=MODE_PIXELS,
                    tooltip="Replicator and Prompt JSON appear only while their inputs are wired.",
                ),
                io.Int.Input(
                    "width", default=1024, min=SIDE_MIN, max=SIDE_MAX, step=1,
                    tooltip="Pixels mode: requested width.",
                ),
                io.Int.Input(
                    "height", default=1024, min=SIDE_MIN, max=SIDE_MAX, step=1,
                    tooltip="Pixels mode: requested height.",
                ),
                io.Float.Input(
                    "ratio", default=1.0, min=RATIO_MIN, max=RATIO_MAX,
                    step=0.0001, round=0.0001,
                    tooltip="Float ratio mode: height / width. 1.0 = square, >1 = portrait.",
                ),
                io.Float.Input(
                    "megapixels", default=1.0, min=MP_MIN, max=MP_MAX,
                    step=0.01, round=0.01,
                    tooltip="Ratio modes and Prompt fallback. JSON mp/MP overrides it as-is.",
                ),
                io.Int.Input(
                    "width_ratio", default=1, min=SIDE_MIN, max=SIDE_MAX, step=1,
                    tooltip="Integer ratio mode: width part, e.g. 16 in 16:9.",
                ),
                io.Int.Input(
                    "height_ratio", default=1, min=SIDE_MIN, max=SIDE_MAX, step=1,
                    tooltip="Integer ratio mode: height part, e.g. 9 in 16:9.",
                ),
                io.String.Input(
                    "llm_json",
                    default="",
                    optional=True,
                    force_input=True,
                    tooltip="Prompt JSON mode: link any STRING/JSON output (LLM answer). "
                            'Keys: width+height exact, aspect_ratio "X:Y" or float W/H, '
                            "optional mp/MP used as-is.",
                ),
                io.Image.Input(
                    "image",
                    optional=True,
                    tooltip="Replicator mode: source image; raw size copied, snapped only.",
                ),
            ],
            outputs=[
                io.Int.Output("width", tooltip="Calculated width in pixels."),
                io.Int.Output("height", tooltip="Calculated height in pixels."),
            ],
        )

    @classmethod
    def execute(cls, mode: str, multiple: int, width: int, height: int,
                ratio: float, megapixels: float, width_ratio: int,
                height_ratio: int, llm_json: str = "", image=None) -> io.NodeOutput:
        multiple = min(max(int(multiple), 8), 128)
        raw_width = raw_height = None
        note = ""

        if mode == MODE_PIXELS:
            w = min(max(int(width), SIDE_MIN), SIDE_MAX)
            h = min(max(int(height), SIDE_MIN), SIDE_MAX)
            raw_width, raw_height = w, h
            out_width, out_height = _snap(w, multiple), _snap(h, multiple)
        elif mode == MODE_FLOAT:
            out_width, out_height = _dims(1.0, ratio, megapixels, multiple)
        elif mode == MODE_SIDES:
            out_width, out_height = _dims(width_ratio, height_ratio, megapixels, multiple)
        elif mode == MODE_REPLICATOR:
            if image is None:
                raise ValueError(
                    "Replicator mode needs the image input wired. Connect an image "
                    "or pick another mode."
                )
            if image.ndim == 4:
                raw_height, raw_width = int(image.shape[1]), int(image.shape[2])
            elif image.ndim == 3:
                raw_height, raw_width = int(image.shape[0]), int(image.shape[1])
            else:
                raise ValueError(
                    f"Replicator mode expected an IMAGE tensor, got shape {tuple(image.shape)}."
                )
            out_width, out_height = _snap(raw_width, multiple), _snap(raw_height, multiple)
        elif mode == MODE_PROMPT:
            out_width, out_height, note = parse_llm_json(llm_json, megapixels, multiple)
        else:
            raise ValueError(f"Unknown mode {mode!r}.")

        text = f"{out_width} x {out_height} px ({out_width * out_height / 1048576:.2f} MP)"
        if note:
            text += f" [{note}]"
        ui = {
            "resolution_text": [text],
            "resolution_width": [out_width],
            "resolution_height": [out_height],
        }
        if raw_width is not None and raw_height is not None:
            ui["image_width"] = [raw_width]
            ui["image_height"] = [raw_height]
        return io.NodeOutput(out_width, out_height, ui=ui)


class ResolutionCustomExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [ResolutionFloatSelector, ResolutionSidesSelector, ResolutionCustomSelector]


async def comfy_entrypoint() -> ResolutionCustomExtension:
    return ResolutionCustomExtension()
