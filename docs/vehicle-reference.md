# Preparing a vehicle from a GTA VI reference

See [Raptor Police and VISE](vehicle-addon.md) for registration limits and the [extension README](../README.md#vehicle-shaders-and-vehicle-export) for native ZFT export.

**Historical scope.** The observations and limitations below describe Blender Tools VI 0.8.1 and its native workflow.

**Status in 0.8.1.** You can inspect a stock vehicle in Blender, measure it, test its rig and use the measurements to prepare your own model. The extension cannot yet export a replacement or register a new vehicle. The last section describes how to prove a future add-on works. There is no verified installation procedure for a new car yet.

## Choose a reference

Match the body style, wheelbase, door count, seats, suspension and moving panels before considering the paint. A pickup with a separate tailgate makes a poor starting point for a four-door saloon. All figures below are observations from one local game build. Other builds can change the layout.

| Reference | Bones | Physics groups | High body triangles | Matching recipes |
| --- | ---: | ---: | ---: | ---: |
| Picador | 296 | 47 | 114,308 | 21 |
| Banshee | 337 | 50 | 136,528 | 20 |
| Baller2 | 394 | 59 | 153,409 | 28 |

The scan found 143 distinct car bodies across 16 car archives. Their High meshes range from 101,654 to 206,788 triangles before separate wheels. Skeletons range from 166 to 419 bones and physics groups from 26 to 73. These measurements guide the choice of reference. They do not establish engine limits.

## Prepare the Blender scene

1. Open a clean scene and follow [the import steps](../README.md#try-a-car). For the example choose `picador_hi.zft`, configuration 14. Disable **Auto LOD** while editing.
2. Keep the imported hierarchy untouched. Create a separate collection for your own mesh. Give the candidate a unique working name. Keep the reference collection out of any future distributable file.
3. Match the local coordinate system. On Picador, +Y points forward, +Z points up and the driver side is at negative X. The measured High body spans 1.817 × 5.056 × 1.190 world units in X/Y/Z. The bounds omit the separate wheels. The chassis origin lies above the ground.
4. Align the axle centres first. Check track width and tyre clearance in front, side and top view. Avoid scaling the reference skeleton to fix a mismatched body. Use the actual model's intended proportions and note any differences from the reference.
5. Match the visible panels to bone chains. Keep a rigid panel's vertices fully weighted to its intended moving bone unless the reference uses blended weights. Inspect the extra pivots between the chassis and the door. Test the bonnet, tailgate, steering, mirrors and wheels in Pose Mode, then clear the pose.
6. Build lower detail meshes around the same rest skeleton. Toggle every level at a fixed camera angle. Check panel edges, wheel centres, glass and lighting for jumps. Keep a separate view of distant Batch geometry.
7. For each mesh inspect its shader ID, texture IDs, UV channels, normals and colour attributes. The alpha byte of `_COLOR0` on supported layered surfaces is a part ID. Painting that byte as opacity can move a panel to another material. The generated `VI Paint` and `VI Coat` attributes are Blender preview data.
8. Keep a checklist for collision, mass, breakable parts, window damage, light functions, seats, handling, wheel recipes and optional accessories. The current import does not preserve all of these structures for export.

### Picador reference points

Positions below are rest coordinates relative to the vehicle origin. The local wheelbase is approximately 3.052 units, from the difference between front and rear Y. Use the donor report for the full hierarchy.

| Bone | Parent | X | Y | Z |
| --- | --- | ---: | ---: | ---: |
| chassis | root | 0 | 0 | 0 |
| wheel_lf | camber_lf | −0.708 | 1.530 | −0.360 |
| wheel_rf | camber_rf | 0.708 | 1.530 | −0.360 |
| wheel_lr | camber_lr | −0.740 | −1.522 | −0.360 |
| wheel_rr | camber_rr | 0.745 | −1.522 | −0.360 |
| door_dside_f | door_droop_dside_f | −0.841 | 0.857 | 0.096 |
| door_pside_f | door_droop_pside_f | 0.841 | 0.857 | 0.096 |
| bonnet | chassis | 0 | 0.973 | 0.231 |
| boot | chassis | 0 | −2.742 | −0.182 |
| seat_dside_f | chassis | −0.442 | 0.140 | −0.094 |
| steeringwheel | steeringcolumn | −0.443 | 0.376 | 0.220 |

The packaged Blender test rotates `door_dside_f` by −0.3 radians about local Z. It moved 4,968 body vertices by more than 0.001 units. No vertex with rest X above 0.3 crossed that displacement threshold. Clearing the pose returned the mesh to rest. This tests skinning in Blender, not the physical door motion in the game.

## Reproduce the audit

Run the following from the repository root in PowerShell. Use your Blender path if it is not on PATH. The script runs without opening a window. It refuses to overwrite an existing report or save inside the game directory.

```powershell
$env:BTVI_TEST_GAME = "D:\Game"
blender -b --factory-startup --python-exit-code 1 --python tools/vehicle_reference.py -- --models picador banshee baller2 --out .local/sample.json
blender -b --factory-startup --python-exit-code 1 --python tools/vehicle_reference.py -- --all-cars --csv .local/car-donors.csv --out .local/car-donors.json
```

The report contains model keys, recipe links, skeleton names, parents, tags, pivot coordinates, physics group names, geometry bounds, channel slots, part IDs, shader hashes and triangle counts. The first run reads the shared vehicle lists as well as the requested bodies. The full run examines all matched car bodies. Reports stay local.

Open the semicolon-delimited CSV for a shortlist. Wheelbase uses the difference between average front and rear Y coordinates. Track uses the transverse separation of left and right wheel pivots. On a multi-axle vehicle this covers only the named front and rear axles. Body dimensions are the High mesh bounds in game units. Door counts include the four conventional side-door bone names only. Check the rig before inferring actual seats or doors.

### What stayed consistent across the 143 cars

- Within each car all three ZFTs had equal ordered bone names, parent indices, 16-bit tags, rest pivot positions rounded to six decimals and ordered physics group names. No decoded nonzero skin influence referenced a bone index outside its source rig. This does not prove that every weight is semantically correct.
- Only 29 bone names were common to all 143. A tag alone is ambiguous on 46 cars. For example, two glass bones on Devanity share tag 13947. Use bone name, hierarchy and index together. Preserve tags separately.
- High uses the first model list in `_hi.zft`, Mid and Low use the first two in `_mid.zft`, and Base uses the first in the unqualified ZFT. The separate Batch ZDR had three lists on 132 cars and two on 11, including Bison and Sultan. Do not generate a missing level merely to reach seven.
- Picador High has 34 geometry records. 28 have four UV sets, three have two, one has one and two water stencil records have none. A blanket rule requiring one UV set on every mesh would reject the original.
- Picador configuration 14 links to 154 distinct part records. Seven resolve locally and 147 through the common table. Resolving a record does not fit every accessory. Across 2,053 matching car recipes, 337 contain at least one ID that the local-plus-common lookup does not resolve. This is a reader limitation, not evidence that the game data is broken.

## What makes a separate vehicle

A different colour, wheel set or preset under the same model key is still the same model. A replacement changes what an existing key loads. The intended add-on must make two independent vehicles available at once.

| Evidence in the local data | Implication for future tests |
| --- | --- |
| The `core_vehicle` XML in `common.rpf` lists 52 persistent mounts. All 52 resolve, including the metadata, pickup, shared parts and wheels archives. | Verify that a proposed package is mounted and its records are discovered. An archive entry alone does not demonstrate registration. |
| `packs.rpf/packs/base/data/vehicles/vehicle_metadata.rpf/vehiclecontent.zmt` contains 329 Priority_1 values covering 327 distinct vehicle names. BMX and Sungrazer each occur twice. | Preserve list order and duplicates during investigation. The list's presence does not prove that inserting one hash registers a vehicle. |
| `lights_and_vehicleinfo.zmt` contains references to all 327 model keys. All 3,879 recipe signatures agree with the separate files on model hash, recipe ID, paint and ordered part IDs. | Check both representations. Runtime precedence and the minimal set of edits remain unverified. |
| All 327 names resolve to vehicleinfo, vehicleinfostr, lights and hullinfo. 262 resolve to handlinginfo. The inspected 143 car bodies have all five. | Check dependencies per class, including shared handling references. A file count alone cannot identify a model. |
| Picador's model key is `0x0BF60E4074345147` and its JOAAT is `0x59E0FBF3`. Its Mid and High resources have their own keys. | Check for collisions in both namespaces. Do not replace every occurrence of the donor's hash indiscriminately. |

For the 143 cars, the model's JOAAT matches field `0xEC41BD9C` in structure `0xE59AA857`. Nearby field `0x120E5836` matches only 138. In Bison4 the latter equals the JOAAT of Bison900. The low 64 bits of MurmurHash3 x64 128 over the lower-case stem, seed zero, also appear in `0x78814510/0x9629979A`, in model elements and in the matching vehicleinfostr, hullinfo and handlinginfo records. These are observed links, not a complete schema.

### Proof required before a Test in Game button

1. **Round trip.** Decode an authorised test asset, write to an isolated staging folder and read back with an independent check. Compare geometry, UVs, weights, bind transforms, pivots, tags, bounds, materials, texture references and LODs. A Blender scene alone is insufficient.
2. **Registration experiment.** Use a unique test identity with an unmistakable original mesh. Document every changed reference and its source. Verify the untouched base installation and check whether isolated loading is supported by the target build. If the loader can only replace an entry, report that limitation.
3. **Runtime proof.** In an offline test session resolve the donor and candidate independently. Spawn both side by side, confirm separate keys and distinct geometry, unload and request them again. A menu label, a new preset or an archive listing is insufficient.
4. **Behaviour.** Verify entry and exit, seats, steering, suspension, door pivots, collision, glass, lighting, paint and streaming transitions. Check a fresh launch, then disable the test package and confirm the original still loads.

No new vehicle has passed these runtime checks. PC compatibility, the write path, registration mechanism and final packaging are open questions. The first useful experiment is independent registration of a minimal original test mesh, before spending time on a full custom vehicle.

## Workflow comparison only

The local Sollumz installation reports version 2.2.0. Its [vehicle import](https://github.com/Sollumz/wiki/blob/main/documentation/fragments.yft/vehicle-setup/import-settings.md) and [export](https://github.com/Sollumz/wiki/blob/main/documentation/fragments.yft/vehicle-setup/export-settings.md) controls are examples of how an artist can work with paired files. Its game format is not evidence for GTA VI.

| Artist task | Sollumz workflow observed | Blender Tools VI today |
| --- | --- | --- |
| Inspect related geometry | Load related YFT files and choose detail levels | Read multiple ZFT model lists and Batch ZDR collections |
| Inspect moving parts | Fragment armature, child meshes and group tools | Armatures, weighted meshes and separate wheel instances |
| Review collision and glass | Dedicated collision and vehicle-window import routines | Group names and wheel bounds are available for analysis. Full collision and breakable window editing are missing |
| Validate export | Select export targets | A read-only donor report and pose test. No game writer yet |

For independent context see the GTA VI research on [vehicle metadata](https://kerosene.gg/research/vehicles/vehicle-metadata/), [models and variants](https://kerosene.gg/research/vehicles/models-and-variants/) and [spawning existing models](https://kerosene.gg/research/vehicles/spawning/). The counts above come from the local data and Blender tests.
