"""Resolution Float Selector / Resolution Sides Selector / Resolution Custom Selector.

Custom-node package for ComfyUI. Drop (or symlink) this folder into
``ComfyUI/custom_nodes/`` and restart.
"""

from .nodes import (
    ResolutionCustomExtension,
    ResolutionCustomSelector,
    ResolutionFloatSelector,
    ResolutionSidesSelector,
    comfy_entrypoint,
)

WEB_DIRECTORY = "./web"

__all__ = [
    "ResolutionCustomExtension",
    "ResolutionCustomSelector",
    "ResolutionFloatSelector",
    "ResolutionSidesSelector",
    "comfy_entrypoint",
    "WEB_DIRECTORY",
]