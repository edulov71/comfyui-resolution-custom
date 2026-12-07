# Resolution Float / Sides / Custom Selector nodes

Three ComfyUI nodes: two focused selectors and one unified mode-switching node with a native
DynamicCombo selector and a Prompt JSON mode.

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

One node, five modes, plain string combo + native widgets. The global `multiple` sits above the mode selector as the first field. The mode selector is an
ordinary COMBO (never DynamicCombo on this frontend generation: its popup rendered
serialized object values as `[object Object]` entries and its option widgets failed to
materialize on legacy loads). Fields are body widgets shown per mode by
`web/js/resolution_selector.js`.

| mode | visible fields | behavior |
|---|---|---|
| `Pixels` | multiple, W, H | exact pixels, snapped to the multiple |
| `Float ratio` | multiple, ratio (H/W), megapixels | same math as the float selector |
| `Integer ratio` | multiple, W:H, megapixels | same math as the sides selector |
| `Replicator` | multiple only | copies the wired image's raw size, snapped |
| `Prompt JSON` | multiple, megapixels | parses the `llm_json` socket; megapixels used only when the JSON has no mp |

### Prompt wire

`llm_json` is a socket-only STRING input (`force_input=True`): no widget, paste is not
the path, a wired producer is. Any STRING/JSON output works (StringConstant, LLM nodes).
Accepted payloads (extra keys ignored, fences/prose stripped):

| payload | meaning |
|---|---|
| `{"width":1500,"height":700}` | exact pixels; both snapped to `multiple` |
| `{"aspect_ratio":"16:9"}` | integer W:H sides + megapixel budget |
| `{"aspect_ratio":1.777}` | float W/H ratio + megapixel budget |
| `{"mp":2}` / `{"MP":2}` | used **as-is**, overriding the (clamped) `megapixels` field |
| `"16:9"`, `"1.777"` bare | same interpretations, no braces needed |

`multiple` is always respected, even for exact sizes. Machine values are trusted: JSON
width/height and `mp` are never clamped, only snapped; the 0.2-200 MP limit guards the manual
widget only, as does the Pixels-mode side clamp. Rounding is Python even-round
(`500 @ 8 -> 496`), identical to every other mode.

#### What to ask the LLM to emit

The parser is forgiving about packaging (markdown code fences, surrounding prose) but
strict about shape. Instruct the model to answer with exactly one of:

```json
{"width": 1536, "height": 1024}
```

```json
{"aspect_ratio": "3:2", "mp": 1.5}
```

```json
{"aspect_ratio": 1.5}
```

```json
16:9
```

Rules the LLM output must satisfy:

| rule | detail |
|---|---|
| exact pair | `width` AND `height` as integers >= 1; wins over any `aspect_ratio` present |
| ratio string | `"W:H"` with positive numbers (decimals allowed: `"2.39:1"` works) |
| ratio float | a single number means W/H (`1.777`), never H/W |
| megapixels | optional `mp` or `MP`, positive float, used as-is; omit it to use the node's field |
| unknown keys | ignored silently |
| nothing parseable | execution fails with a message listing the accepted shapes |

Ready-made instruction line for an LLM node system prompt:
"Reply with a single JSON object describing the target image size: either
`{\"width\": <px>, \"height\": <px>}` or `{\"aspect_ratio\": \"W:H\", \"mp\": <megapixels>}`.
No other text."

### Gating and migration (`web/js/resolution_selector.js`)

`Replicator` and `Prompt JSON` appear in the dropdown only while their sockets carry a
link; losing the link drops the mode back to the last good one. A poisoned mode value
(an object, from older broken saves) is sanitized to `Pixels` on load. Legacy workflows
load unchanged: the widget order matches the historical 8-slot `widgets_values` array
position for position. The bottom line shows the last executed result, fed by the
`executed` event payload (the ui dict arrives as the payload itself, per
`execution.py`), replayed from cache via `has_intermediate_output`.

Verified end to end (isolated instance, multiple = 8): all five modes execute
(`1234x566 -> 1232`, `1.43@2MP -> 1208`, `21:9@2MP -> 2216`, wired `2000x1333 -> 2000`,
wired `{"width":1500,"height":700} -> 1504` with live result line); JSON `mp:250` ->
`16192` as-is; empty/unwired prompt raises descriptive errors; poisoned MOSS-style saves
sanitize clean; zero `[object Object]` anywhere in either renderer.

## Resolution Sides Selector (`ResolutionSidesSelector`)

| input | type | range | meaning |
|---|---|---|---|
| `width_ratio` | INT | 1 .. 10000 | width side, e.g. 9 in 9:16 |
| `height_ratio` | INT | 1 .. 10000 | height side, e.g. 16 in 9:16 |
| `megapixels` | FLOAT, step/round `0.01` | 0.2 .. 200.0 | total target megapixels |
| `multiple` | INT (advanced) | 8 .. 128, step 4 | rounding grid |

Outputs: `width`, `height` (INT). Both nodes clamp out-of-range values server-side too.

## Install

No dependencies beyond ComfyUI itself (Python stdlib only). Needs a ComfyUI release
with V3 API node support (the 0.4+ line).

**Option A: ComfyUI-Manager.** This pack is not in the Manager registry yet, so a name
search will not find it; use the URL path: Manager menu → *Install via URL* → paste
`https://github.com/edulov71/comfyui-resolution-custom.git` → restart ComfyUI.

**Option B: Git.** From your ComfyUI root folder, wherever it lives:

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/edulov71/comfyui-resolution-custom.git
```

Windows portable installs: the same directory is
`ComfyUI_windows_portable\ComfyUI\custom_nodes`.

**Option C: ZIP.** Download the ZIP from this repository and unpack it into
`custom_nodes/` so the final layout is exactly

```
ComfyUI/custom_nodes/comfyui-resolution-custom/__init__.py
```

If the extracted folder carries a suffix like `-main`, rename it.

Restart ComfyUI in every case: custom nodes load at startup.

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