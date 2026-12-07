# Resolution Float Selector / Resolution Sides Selector

Three ComfyUI nodes: two focused selectors and one unified mode-switching node.

Same math: `scale = sqrt(megapixels * 1024 * 1024 / (w_ratio * h_ratio))`, then width and height
are snapped to the nearest `multiple` (default 8).

## Resolution Float Selector (`ResolutionFloatSelector`)

| input | type | range | meaning |
|---|---|---|---|
| `ratio` | FLOAT, step/round `0.0001` | 0.01 .. 5.0 | `height / width`. 1.0 square, 1.43 or 1.618 portrait, 0.618 landscape |
| `megapixels` | FLOAT, step/round `0.01` | 0.2 .. 200.0 | total target megapixels |
| `multiple` | INT (advanced) | 8 .. 128, step 4 | rounding grid |

Outputs: `width`, `height` (INT).

## Resolution Custom Selector (`ResolutionCustomSelector`)

One node with four modes. The mode and the shared `multiple` live in the top row, the mode
fields below, and the calculated size is printed at the bottom of the node.

| mode | fields | behavior |
|---|---|---|
| `Pixels` | W, H | exact pixels, both snapped to `multiple` (on blur and at execution) |
| `Float ratio` | ratio (H/W), megapixels | same math as the float selector |
| `Integer ratio` | W:H, megapixels | same math as the sides selector |
| `Replicator` | optional IMAGE input | copies the incoming raw image size and snaps it to `multiple` |

The Replicator option stays disabled until an image is connected. Disconnecting it falls back
to the previous non-replicator mode. Replicator details are sent back with the execution result,
so the line updates after a run, and cached runs replay it.

The UI lives in `web/js/resolution_selector.js`: native widgets stay in the node (hidden) so the
prompt, workflow JSON, API and undo history keep working unchanged, while one DOM panel draws the
whole interface.

Irrational ratios are truncated by the widget at 4 decimals (e.g. phi 1.6180339887 -> 1.618),
which is the requested precision.

## Resolution Sides Selector (`ResolutionSidesSelector`)

| input | type | range | meaning |
|---|---|---|---|
| `width_ratio` | INT | 1 .. 10000 | width side, e.g. 9 in 9:16 |
| `height_ratio` | INT | 1 .. 10000 | height side, e.g. 16 in 9:16 |
| `megapixels` | FLOAT, step/round `0.01` | 0.2 .. 200.0 | total target megapixels |
| `multiple` | INT (advanced) | 8 .. 128, step 4 | rounding grid |

Outputs: `width`, `height` (INT). Both nodes clamp out-of-range values server-side too.

## Install

```bash
ln -s ~/.openclaw/workspace/projects/comfyui-resolution-custom ~/ComfyUI/custom_nodes/resolution-custom
# restart ComfyUI
```

Both nodes appear under `utilities`.

`ResolutionCustomSelector` is also under `utilities`. Its id is deliberately not `ResolutionSelector`,
because ComfyUI 0.47 ships a core node with that exact id.

## Live preview

The core node uses the `ResolutionPreview` frontend type, which only parses string `"W:H"` combos,
so it cannot read a float or a pair of ints. `web/js/preview.js` re-implements the same live
preview as a small DOM widget (`width x height (MP)`) for both focused nodes. The unified node
draws its own result line.

Extension imports must climb three levels from `web/js/*.js` (`../../../scripts/app.js`) because
the served URL is `/extensions/<pack>/js/file.js`. Two levels resolves to the non-existent
`/extensions/scripts/app.js`.

## Verified results (multiple = 8)

```
float  1.000 @1.0MP  -> 1024 x 1024
float  1.618 @1.0MP  ->  808 x 1304
float  0.618 @1.0MP  -> 1304 x  808
float  1.430 @2.0MP  -> 1208 x 1728
float  0.010 @0.2MP  -> 4576 x   48
float  5.000 @200MP  -> 6480 x 32384
sides  9:16  @1.0MP  ->  768 x 1368
sides 16:9   @1.0MP  -> 1368 x  768
sides 21:9   @2.0MP  -> 2216 x  952
sides  3:2   @0.2MP  ->  560 x  376
```