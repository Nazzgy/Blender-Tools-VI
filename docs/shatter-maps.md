# Creating vehicle window shatter maps

[Česky](shatter-maps-cs.md) · [Vehicle installation guide](vehicle-addon.md)

**Model the pane and give it a bone, a glass shader and a collision box. Blender Tools VI generates the mask during export.** The mask describes the outline of the pane and its edge falloff. The game draws the actual break pattern when a hit occurs. A separate crack image is unnecessary for mask generation.

These controls belong to the development build and the template-free export path. Older release packages may lack them.

## What the exporter writes

![Decoded left front pane with row 13 plotted on the right](images/shatter-map-window-lf.svg)

This is the `window_lf` mask decoded from `fordraptor_hi.zft`. It was identical in the v14 and v15 Raptor tests. It contains **37 × 26 samples**. The orange line marks the row plotted on the right. Row 13 starts at 0, rises through 27, 56 and 93, reaches 255 at column 9, stays there through column 30 and falls back to 0 at the far edge.

| Sample | Meaning in the generated mask |
|---|---|
| 0 | Outside the projected pane or inside a cutout |
| 1 to 254 | Transition near the edge |
| 255 | Interior beyond the transition |

These values do not specify glass strength or the number of hits it can take.

## Author a pane in Blender

**Before you start**, open **N → Blender Tools VI → Vehicle Export** in Object Mode. Enable **Build without a template** and **Export authored rig and collision**. Select the vehicle armature and the collision collection. The rig panel needs these settings to show the bone picker and collision controls.

1. In Edit Mode select only the glass faces and use **P → Selection** if they share an object with the door. Keep trim and rubber seals separate. Repeat for High, Mid, Low and Base. Check face orientation on the outside and inside.
2. Add a dedicated bone. For the left front pane, parent `window_lf` to `door_dside_f`. In Object Mode select the visible pane and set **N → Blender Tools VI → Vehicle Rig & Collision → Rigid bone** to `window_lf` in every LOD. Naming the object alone does not bind it to a bone.
3. In **Vehicle Shaders** choose **Window glass**. Use one glass material per pane per LOD. You may reuse a material across panes. For the experimental Raptor setup enable **Use shared damage textures**. This links the shared game textures and, with window maps enabled, sets vertex channels for the supported pane names and face orientations.
4. In **Vehicle Rig & Collision** add a **Box** to the collision collection. Fit its local axes to the glass. Check from the side and above that the box stays close to the pane without extending deep into the cabin. Assign the same **Rigid bone** as the visible pane and choose the **Collision surface** below. Use exactly one box per pane. Enable **Triangulate collision box** to export a rigid eight-corner, twelve-triangle proxy. Each full dimension must exceed 2 mm. Triangulating the render mesh alone leaves this setting unchanged.
5. In **Vehicle Export** enable **Generate window shatter maps**. **Body deformation grid** controls body deformation separately.
6. Choose a new output directory under an existing parent. Run **Check Inputs** and then **Export Vehicle**. Only the full export rasterizes, writes and reads back the maps.

| Pane | Rigid bone | Raptor parent | Collision surface | COLOR0.R |
|---|---|---|---|---:|
| Windshield | `windscreen` | `chassis` | Windscreen | 93 |
| Rear window | `windscreen_r` | `chassis` | Side glass | 97 |
| Left front | `window_lf` | `door_dside_f` | Side glass | 101 |
| Left rear | `window_lr` | `door_dside_r` | Side glass | 103 |
| Right front | `window_rf` | `door_pside_f` | Side glass | 105 |
| Right rear | `window_rr` | `door_pside_r` | Side glass | 107 |

The vehicle faces +Y. Left and right follow the direction of travel. The exporter writes the listed `COLOR0.R` values only when both **Generate window shatter maps** and **Use shared damage textures** are enabled. Leave the separate layered paint **Surface ID** control alone.

The Raptor test package maps these six slots to glass surfaces in `fordraptor_vehicleinfostr.zmt`. Preparing that metadata and registering the vehicle take place outside Blender. An older installation can still assign paint to these slots even after replacing all three ZFTs.

## From triangles to a ZFT

1. The writer fits a plane to the visible glass triangle corners in the rest pose and projects them onto it. Texture UVs remain independent. Both projected dimensions must exceed 1 cm. Nearly horizontal panes are unsupported.
2. Each projected dimension uses `max(3, ceil(span_in_metres × 40) + 1)` samples, with a limit of 255 per axis. A 0.90 m span yields 37 samples.
3. A 3 × 3 sampling grid per pixel covers the union of projected triangles. Shared edges disappear and uncovered holes remain. The writer computes `round(min(255, distance_to_exterior_in_pixels × 54))`. The density and falloff are experimental authoring choices.
4. A directory of little-endian 16-bit offsets points into packed row data. A row stores one or two inclusive runs. Omitted exterior pixels decode to 0. A gap between runs decodes to 255. This example packs 962 samples into **561 bytes** excluding the header and alignment.
5. Each ZFT contains an `HWGV` directory. Each `CWGV` record has a 112-byte header linking the projection, collision child, geometry ordinal, dimensions and payload size. The packed mask follows the header, then padding to a 16-byte boundary. The exporter writes no separate PNG or ZTD for the mask.

## Verify the result

Open **Text Editor → VI Export fordraptor** or the equivalent text for your vehicle ID. Look under `windows` for `bone`, `child`, `geometry`, `width`, `height` and `bytes`. Expect one entry per pane in each file. Geometry and child indices can change when object order changes.

| File | Source for the mask |
|---|---|
| `fordraptor_hi.zft` | High |
| `fordraptor_mid.zft` | Mid. The exporter also checks the glass assignment in Low. |
| `fordraptor.zft` | Base |

### Troubleshooting

| Symptom | What to check |
|---|---|
| **Triangulate collision box** is missing | Select a Box in the collision collection, assign a supported bone and check the add-on version. |
| `expected one glass material` | Inspect each LOD for missing glass, two glass materials on one pane or a pane still bound to the door bone. |
| `glass must fit in the first model` | Simplify the pane or adjust the export order. Each pane must fit a single geometry in the first model with an index below 255. |
| Maps pass validation but hits have no effect | Check whether a door collider covers the glass. Verify the pane bone, collision type, shader references and vehicle surface table. Test each pane on an undamaged vehicle. |

## Raptor Police in-game results

The v15 test used the same six masks as v14. The exporter changed the remaining four windows from primitive boxes to rigid triangulated boxes. The table shows the mask dimensions and packed payload sizes read from the **High** fragment. These are measurements of this vehicle, not required sizes for other vehicles.

| Pane | Mask | Payload | Observed in v15 |
|---|---:|---:|---|
| Left front | 37 × 26 | 561 B | Broke on impact |
| Left rear | 33 × 22 | 468 B | Broke on impact |
| Right front | 37 × 25 | 555 B | Broke on impact |
| Right rear | 33 × 22 | 468 B | Broke on impact |
| Rear window | 65 × 19 | 672 B | Broke on impact |
| Windshield | 69 × 40 | 1,280 B | Bullet holes appeared, then the entire pane disappeared |

In v13 the two left windows already had triangulated collision and still ignored hits. Both broke in v14 after changes to vertex channels, surface assignments and shared textures. Those changes were tested together, so the individual contribution of each remains unknown.

**Open issues.** The cause of the windshield disappearing is unconfirmed. Its collision and the rear window collision remain rigid during body deformation. Door panels still showed no persistent bullet marks in v15. Shatter maps only describe glass.

See [projection and bindings](../blender_tools_vi/vehicle_windows.py), [rasterization and encoding](../blender_tools_vi/vehicle_shatter.py), [vertex channels](../blender_tools_vi/vehicle_window_colors.py) and [round-trip tests](../tests/test_vehicle_windows.py).
