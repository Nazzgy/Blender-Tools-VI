# Rendering and LODs

## RD-01 · Four body levels in three fragments

**Measured.** The 143 bodies all carry one model list in High, two in Mid and one in Base. A separate Batch drawable has three more lists for 132 cars and two for 11. Bison and Sultan are examples of the shorter layout. The [donor guide](../vehicle-reference.md) lists the Blender workflow. These labels describe the reader's mapping.

| Picador source | Model list offset in the drawable | Body triangles | Blender level |
| --- | --- | ---: | --- |
| `picador_hi.zft` | +50 | 114,308 | High |
| `picador_mid.zft` | +50 | 64,841 | Mid |
| `picador_mid.zft` | +58 | 17,592 | Low |
| `picador.zft` | +50 | 2,444 | Base |
| `picador_batchlod.zdr` | +50 / +58 / +60 | 588 / 294 / 147 | Batch, Batch 2, Batch 3 |

**Why the second Mid list is visual.** It contains 31 geometry records. 29 have UVs and two use the auxiliary water stencil shader. It has its own triangle streams and shader assignments. Collision follows a separate pointer chain through the archetype. The Picador door's collision geometry has 94 triangles, independent of which render level is selected. Treating the second Mid list as the collision model would discard a visual level.

**Open.** Confirm Batch selection in the running engine. File order and mesh complexity alone do not establish when the game requests each list.

## RD-02 · Nominal LOD profiles

**Measured.** A reference at `0xE59AA857/0xAE0171D0` in the vehicle metadata selects an entry of `_common/assetlods.zmt`. The distances are signed 32-bit integers in groups of lengths 1, 2 and 1. The reader matches the following names by JOAAT. Capitalisation is not recoverable from the hash.

| Matched profile | Hash | Groups | Car count |
| --- | --- | --- | ---: |
| `lod_dist_car_small` | `030CDE2C` | [8], [25, 65], [−1] | 97 |
| `lod_dist_car_large` | `7413FE72` | [10], [30, 75], [−1] | 46 |

**Blender.** At 9 m Picador shows Mid with its own profile, High under Car Large, then Mid again after restoring From game. A value exactly on a threshold selects the next level. The final −1 is treated as an open-ended range. Batch remains manual. This is a preview using scene scale, not a measurement of runtime switch distances.

## RD-03 · Preserve shader-specific streams

**Measured.** Picador High contains 34 geometry records. Their UV set counts range from zero to four. The two records without UVs have shader `FC34F08B`. On layered surfaces, the alpha byte of the first vertex colour stream indexes a part table. Losing it changes which colour and surface settings the editor can recover.

**Blender.** Part-specific low and high values are interpolated using red and green in `Lyr0MaterialATex`. Where the colour comes from a palette, green in `Lyr0DiffuseTex` supplies its horizontal coordinate. The verified hash for `lyr0normaltex` is `84C69350`. A different shared texture in that socket produced distorted highlights in an earlier preview.

**Open.** The single-layer and glass interpretations of `SpecularTex` are approximations. For configuration 14 the wheel tint reference `584F3A883128C1A4` was unresolved in the tested stores. Keep the ID. Do not silently substitute a body texture. Verify the effects of alternate paint, glass damage, dirt and wear separately.

## RD-04 · Distinguish an archive read from a working material

The [reader](../../blender_tools_vi/textures.py) resolves texture references, reads compressed pages, untangles tile order and decodes pixel blocks. The [Blender test](../../tests/smoke.py) checks representative BCPack pages for six modes, two packed Picador images and a single-mip constant. Successful decompression does not validate the shader's use of the image. Compare the same camera and light across revisions.

[Evidence and experiments](Evidence-and-experiments.md) · [Wiki home](Home.md)
