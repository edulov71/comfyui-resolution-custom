import math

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
MODES = [MODE_PIXELS, MODE_FLOAT, MODE_SIDES, MODE_REPLICATOR]


def _dims(w_ratio: float, h_ratio: float, megapixels: float, multiple: int) -> tuple[int, int]:
    """Total pixels -> width/height snapped to ``multiple``. Pure math, no side effects."""
    multiple = min(max(int(multiple), 8), 128)
    w_ratio = max(float(w_ratio), 1e-9)
    h_ratio = max(float(h_ratio), 1e-9)
    megapixels = min(max(float(megapixels), MP_MIN), MP_MAX)

    scale = math.sqrt(megapixels * 1024 * 1024 / (w_ratio * h_ratio))
    width = max(multiple, round(w_ratio * scale / multiple) * multiple)
    height = max(multiple, round(h_ratio * scale / multiple) * multiple)
    return width, height


def _snap(value: int, multiple: int) -> int:
    """Snap a pixel side to the nearest multiple, never below one multiple."""
    multiple = min(max(int(multiple), 8), 128)
    return max(multiple, round(int(value) / multiple) * multiple)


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
                    step=4,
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
                    step=4,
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
    """Single node with four resolution modes and a shared multiple corrector.

    The frontend (``web/js/resolution_selector.js``) renders one custom panel
    and hides the native widgets, so every mode shares the same node footprint.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ResolutionCustomSelector",
            display_name="Resolution Custom Selector",
            category="utilities",
            description=(
                "One node, four ways to set the output size: direct pixels, a float "
                "height/width ratio with megapixels, an integer W:H ratio with "
                "megapixels, or a replica of an incoming image. Every mode snaps "
                "the result to the shared multiple."
            ),
            # Keep the calculated size on the node across cached runs and reloads.
            has_intermediate_output=True,
            inputs=[
                io.Combo.Input(
                    "mode",
                    options=MODES,
                    default=MODE_PIXELS,
                    tooltip="Pixels: exact W/H. Float ratio: H/W + megapixels. Integer ratio: W:H + megapixels. Replicator: copy a connected image.",
                ),
                io.Int.Input(
                    "multiple",
                    default=MULTIPLE_DEFAULT,
                    min=8,
                    max=128,
                    step=4,
                    tooltip="Snap the result to this multiple of pixels. Available in every mode.",
                ),
                io.Int.Input(
                    "width",
                    default=1024,
                    min=SIDE_MIN,
                    max=SIDE_MAX,
                    step=1,
                    tooltip="Pixels mode: requested width. Snapped to the multiple.",
                ),
                io.Int.Input(
                    "height",
                    default=1024,
                    min=SIDE_MIN,
                    max=SIDE_MAX,
                    step=1,
                    tooltip="Pixels mode: requested height. Snapped to the multiple.",
                ),
                io.Float.Input(
                    "ratio",
                    default=1.0,
                    min=RATIO_MIN,
                    max=RATIO_MAX,
                    step=0.0001,
                    round=0.0001,
                    tooltip="Float ratio mode: height / width. 1.0 = square, >1 = portrait.",
                ),
                io.Float.Input(
                    "megapixels",
                    default=1.0,
                    min=MP_MIN,
                    max=MP_MAX,
                    step=0.01,
                    round=0.01,
                    tooltip="Target total megapixels for the ratio modes.",
                ),
                io.Int.Input(
                    "width_ratio",
                    default=1,
                    min=SIDE_MIN,
                    max=SIDE_MAX,
                    step=1,
                    tooltip="Integer ratio mode: width part, e.g. 9 in 9:16.",
                ),
                io.Int.Input(
                    "height_ratio",
                    default=1,
                    min=SIDE_MIN,
                    max=SIDE_MAX,
                    step=1,
                    tooltip="Integer ratio mode: height part, e.g. 16 in 9:16.",
                ),
                io.Image.Input(
                    "image",
                    optional=True,
                    tooltip="Replicator mode: raw source image. Width and height are copied and snapped to the multiple.",
                ),
            ],
            outputs=[
                io.Int.Output("width", tooltip="Calculated width in pixels."),
                io.Int.Output("height", tooltip="Calculated height in pixels."),
            ],
        )

    @classmethod
    def execute(
        cls,
        mode: str,
        multiple: int,
        width: int,
        height: int,
        ratio: float,
        megapixels: float,
        width_ratio: int,
        height_ratio: int,
        image=None,
    ) -> io.NodeOutput:
        multiple = min(max(int(multiple), 8), 128)
        mode = mode if mode in MODES else MODE_PIXELS
        raw_width = raw_height = None

        if mode == MODE_PIXELS:
            raw_width = min(max(int(width), SIDE_MIN), SIDE_MAX)
            raw_height = min(max(int(height), SIDE_MIN), SIDE_MAX)
            out_width, out_height = _snap(raw_width, multiple), _snap(raw_height, multiple)
        elif mode == MODE_FLOAT:
            out_width, out_height = _dims(1.0, ratio, megapixels, multiple)
        elif mode == MODE_SIDES:
            out_width, out_height = _dims(width_ratio, height_ratio, megapixels, multiple)
        else:
            if image is None:
                raise ValueError(
                    "Replicator mode needs an IMAGE input. Connect an image or pick another mode."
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

        text = f"{out_width} × {out_height} px ({out_width * out_height / 1048576:.2f} MP)"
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