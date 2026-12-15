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

## Custom texture experiment

The Picador High and Mid fragments used shader key `5a693bbe` at slot 10. Its parameters `c8e8c282` and `8e0d63ee` both referenced texture key `be13fa1ed9b9e90d`. Decoding that entry revealed dashboard instruments. This made it a useful local test for a recognisable colour image. It is not a dedicated vehicle paint shader.

The [BC1 encoder](../../blender_tools_vi/vehicle_texture.py) accepts opaque, top-down image bytes. The local test used a 1024 × 1024 texture, format 72, tile mode 2, nine mip levels and three non-tail levels. The four independently compressed chunks decoded to 12,288, 32,768, 131,072 and 524,288 bytes in storage order. All nine mip levels together matched the encoded payload byte for byte after reading the private database back.

The first run with this binding showed the black bed and white roof but lost the doors. Moving the painted faces to two buffers in the first drawable model and assigning the same UVs to the available channels restored the doors with a visible badge and lettering. This combination worked. It does not isolate a particular UV channel or prove that every buffer accepts this shader. In another run the roof bar returned after changing buffer order, and the lettering became easier to read with higher texture detail and upscaler quality.

The best appearance trial used a 1024 × 1024 atlas. It reserved the top 768 rows for enlarged door islands and packed the original livery, lamp, emergency light and dashboard tiles along the bottom. The passenger door lettering was legible, the glass showed the occupant and the light bar showed two colours. The lights are static. Remaining trim, wheels and accessory meshes can still come from the donor.

This experiment replaced an existing texture **only in an isolated copy**. A second car showed the police atlas on its dashboard. That is a confirmed shared-key collision. Never ship this database or bind a public vehicle to that dashboard key.

### Independent key experiments

The experimental `append_bc1` helper builds a separate in-memory RDS5 image. It requires space in both indices and a key above the last existing hash. A synthetic test checks old and new pixels. On the local vehicle pool the output reopened with all 776 prior rows unchanged and a new 777th entry. All original compressed payloads matched the input. The auxiliary eight bytes per entry have no verified interpretation.

**Runtime result was negative.** With both shader references pointed at the appended key, the painted surfaces were black. A second private build inserted the hash of `raptorpol_livery` in sorted order and also rendered black. These results rule out using offline decode alone as an acceptance test. They do not establish which lookup or streaming step failed. Keep the helper out of the installation workflow until a unique test image appears on the target and a second vehicle retains its dashboard.

When adapting a glass sample, keep its UV convention explicit. A value from the Blender-facing reader needs one V flip to reach storage. Supplying that V directly as a stored value selected an opaque part of the window texture in the test data.

### Isolating the dashboard collision

Changing the final byte of the key in the dictionary and both fragment references left the body black even with the original chunk locations. Redirecting the original dashboard key to newly appended chunks displayed the artwork again. This separates chunk placement from key resolution. It does not explain the engine's full lookup procedure.

The private trial then scanned the virtual data of 25,885 entries in the 16 car archives for literal little-endian 64-bit references. The dashboard key appeared in 13 entries and a proposed detail map appeared in 20,264. Both would affect unrelated assets. A narrower key, `5bd8be4178ff7f9d`, appeared in 11 entries. Two were Picador High and Mid fragments. The other nine were three levels each of its tailgate and front fender badges. This census excludes other archives and indirect references.

The preview reused that key and its associated 32-bit value in both material references. Both front doors displayed the livery. The original dashboard decoded identically. The donor badges remained visible, so their geometry needed a separate test. This is a private donor override, not independent vehicle registration.

The Python function `rebind_bc1` returns a new database image. It uses a measured BC1 template for dimensions and mip layout, appends the image in new chunks and redirects one existing descriptor. Before staging, compare the complete key list and all non-target rows with the input. Verify the original payload region byte for byte and decode the image after writing. A successful test does not make the chosen key safe for other builds.

### Keeping the texture visible

The pickup archive's section 4 lists the same 11 consumers found by the literal reference scan. Replacing the nine badge drawables with loose files that contained degenerate triangles produced a black body with both 2048 and 1024 atlases. Their virtual sections were unchanged. In a separate run the badges stayed in the archive and the runner supplied only the nine edited geometry chunks through its local overlay. The 2048 atlas appeared on both sides, the window glass showed the occupant and the large tailgate lettering disappeared. This suggests that how a resource is streamed affects texture availability. The experiment did not establish the precise loading mechanism.

The final private database retained all 776 keys, 775 unmodified descriptors and every original compressed payload byte. All nine instrument mips decoded identically to the original. The redirected badge key decoded to ten levels starting at 2048 × 2048. The game returned the same occupied vehicle handle in 31 checks. Compare both doors and the rear after each streaming change. A working spawn with a black body must fail the visual check.

The test still uses the donor's vehicle streams. Optional props, wheels and the seated pose can differ from the source model. The static light bar and baked colour atlas do not validate flashing lights, a full interior material conversion or a native standalone texture registration.

## Material study

The [optional Blender study](../../samples/raptor/README.md#optional-material-study) keeps a separate window material so adjusting the glass does not change the emergency lenses. The material inventory is embedded in the scene. The study keeps connected roughness, metallic and normal maps. The constants for unconnected inputs are authoring choices.

The test asset uses UV layers 0, 3 and 5 for image nodes. Its dashboard and seat materials use different UV sets on different objects. Resolve each named layer against the mesh before dropping channels or combining UV islands. For tangent-space normal maps, use the same layer for the texture and the normal node. One detail image has an additional axis-aligned Point mapping. The [UV resolver](../../blender_tools_vi/vehicle_uv.py) returns its scale and offset so they can be applied before the V flip. Reject unsupported transforms rather than silently selecting the first UV.

The revised 2048 × 2048 game atlas reserves the top half for the front doors, four rows of detail tiles in the next quarter and four larger tiles in the bottom quarter. The private test packed 41 additional colour images, including upholstery, instruments and floor materials. Densely repeated patterns are filtered into small tiles, which costs fine detail. The carrier shader samples colour. The Blender roughness and normal inputs do not automatically become individual game maps.

The near geometry readback counted 22,828 atlas triangles, 6,115 donor-surface triangles and 1,687 glass triangles. The reduced slot counted 4,377, 1,228 and 338 respectively. On this donor, surface 2 made the bed and wheel arches appear metallic. Switching the untextured bed trim to 126 removed that reflection. Do not copy these numbers to a different donor without checking its surface table.

## Checks for future experiments

1. Keep the donor and all generated fragments outside the original installation. Record the hashes of the files staged for each run.
2. Count unique local references, global vertices and triangles separately. A meshlet may run out of local references before it runs out of triangle space. Fail the build if any source triangles remain in the queue. Decode the written positions and indices and compare every triangle with its transformed input.
3. Check both the requested key and the occupied entity handle. Capture the side, roof and front after streaming settles. The label in the HUD can still refer to the donor.
4. For an independent vehicle test, remove both stock overrides, restart and spawn both vehicles in the same scene. Require distinct shapes at multiple distances. Keep the mesh constant while varying one metadata reference at a time.
