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

## Material and UV trial

The initial geometry writer used the active material of each object. It also zeroed UV slots 28 through 31 and wrote zero in the fourth byte of slot 24. A readback of all five populated High buffers confirmed one UV pair per channel and one surface index. The driver door in the Blender Base collection alone has 16 material slots. Looking up one material per object loses those assignments.

The revised study reads the material of each loop triangle. A vertex shared by different UV coordinates or materials must split at the boundary. The 30,630 selected near triangles use 81 source materials, including 8,114 triangles assigned to the police livery. These counts exclude the separate wheels and omitted mechanical parts.

The [UV helpers](../../blender_tools_vi/vehicle_uv.py) invert the existing reader. A four-byte UV pair stores signed 16-bit components with 8192 units per tile. The eight-byte form uses two floats. Both convert Blender V to 1 minus V. Reject values that exceed the measured format. For this preview, oversized tiled coordinates were shifted by whole tiles and, when necessary, scaled per material and layer. This changes repeat density. The livery coordinates needed no range adjustment.

The preview maps materials to six donor surface IDs and uses separate donor glass attributes. This is a visual approximation. The original shader references still point to donor textures. Carrying UV coordinates alone cannot load the livery. A separate texture binding test must verify which image and UV channel the shader actually samples. Do not treat the donor's indices as a general vehicle material table.

In the fourth in-game run, the body reflected like chrome, the doors showed an unrelated pattern and the glass was red. The model was occupied and its key matched. Several inputs changed at once, so the screenshot cannot identify a single controlling channel. This is a failed appearance match.

For the High fragment, donor shader slots 0 and 1 both used shader key `4aa38282`. Parameter `346394ea` pointed to different texture keys, `791610a0630895eb` and `162c3ae44608ae28`. The two glass slots 22 and 26 also differed. Their parameter `c8e8c282` referenced `f42beb6f610978af` and `70fdc96dc6b44b63`. These are observations from one donor. Verify each binding separately with a recognizable test pattern before assigning final textures.

## Checks for future experiments

1. Keep the donor and all generated fragments outside the original installation. Record the hashes of the files staged for each run.
2. Count unique local references, global vertices and triangles separately. A meshlet may run out of local references before it runs out of triangle space. Fail the build if any source triangles remain in the queue. Decode the written positions and indices and compare every triangle with its transformed input.
3. Check both the requested key and the occupied entity handle. Capture the side, roof and front after streaming settles. The label in the HUD can still refer to the donor.
4. For an independent vehicle test, remove both stock overrides, restart and spawn both vehicles in the same scene. Require distinct shapes at multiple distances. Keep the mesh constant while varying one metadata reference at a time.
