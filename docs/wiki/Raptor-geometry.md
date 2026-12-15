# Raptor geometry trial

The [Blender sample](../../samples/raptor/README.md) provides the source and attribution. This private runtime experiment used a simplified body from its Base collection, scaled for a smaller donor. It reused the donor suspension, wheels, materials, collision and test identity. No game fragments are distributed here.

## What the camera established

| Test | Engine check | Observed shape |
| --- | --- | --- |
| Custom High and Mid streams under the added vehicle name | Kerosene created `btvipic` and the occupied handle matched | The original two-door Picador remained visible. |
| Additional runtime overrides of `picador_hi.zft` and `picador_mid.zft` | VISE reported both intercepts at mount. The requested and occupied entity still matched. | A four-door Raptor cab, push bar and bed appeared. Door panels and roof surfaces were missing. |
| Same stream names, revised meshlet data and geometry placement | Both mount intercepts and the occupied entity were confirmed again. | The visible front and rear door panels and roof rendered. Front, side and rear views still show donor wheels and placeholder materials. |

The second run also used a reduced mesh for the farther Mid slot. The two nearest slots retained the same 30,630 source triangles. The runs establish that a custom shape can render. They do not isolate the lookup field or prove independent geometry for a new model name. A stock Picador can also change appearance in the override session.

The third run changed several variables together. It wrote a half-precision 8.0 at byte 2 of each populated 16-byte meshlet record, cleared the last two bytes, regrouped the front driver door and filled larger general-purpose geometry buffers first. This was a diagnostic experiment. The individual effects and exact meaning of those fields remain open. A passing position and index comparison alone missed the visible holes in the previous run. Always inspect the rendered panels from multiple angles and test tighter bounds before using this approach in an exporter.

## Checks for future experiments

1. Keep the donor and all generated fragments outside the original installation. Record the hashes of the files staged for each run.
2. Count unique local references, global vertices and triangles separately. A meshlet may run out of local references before it runs out of triangle space. Fail the build if any source triangles remain in the queue. Decode the written positions and indices and compare every triangle with its transformed input.
3. Check both the requested key and the occupied entity handle. Capture the side, roof and front after streaming settles. The label in the HUD can still refer to the donor.
4. For an independent vehicle test, remove both stock overrides, restart and spawn both vehicles in the same scene. Require distinct shapes at multiple distances. Keep the mesh constant while varying one metadata reference at a time.
