# Blender Tools VI

Blender Tools VI is a Blender 4.5 LTS extension for **Grand Theft Auto VI** vehicle work.
Browse RPF9 archives, compare levels of detail, edit vehicle materials and export
three ZFT model files with embedded textures.

> **0.14.0 · Experimental vehicle export**
> Blender poses and ZFT readback have been checked. The public sample and
> generated rigs still need in-game testing. [Known limitations](#known-limitations)

**[Download with RPF9 names (recommended)](https://github.com/Nazzgy/Blender-Tools-VI/releases/download/v0.14.0/blender_tools_vi-0.14.0-with-names.zip)** · [Smaller ZIP without the vocabulary](https://github.com/Nazzgy/Blender-Tools-VI/releases/download/v0.14.0/blender_tools_vi-0.14.0.zip) · [Release notes](https://github.com/Nazzgy/Blender-Tools-VI/releases/tag/v0.14.0)

[How Blender Tools VI and RPF9 Explorer work together](docs/shared-workflow.md) covers the planned drag-and-drop workflow for vehicles, buildings, characters, clothing and animations.

## Raptor Police in Blender Tools VI

[Export fordraptor and check VISE prerequisites](docs/vehicle-addon.md) · [Český návod](docs/addon-auto-cs.md)

The extension exports three native ZFTs from Raptor.blend. Independent registration
with stock VISE remains unverified. The [Handling Editor](docs/shared-workflow.md#explorer-modules)
is planned for RPF9 Explorer.

## What changed in 0.14.0

Use [Build without a template](#template-free-offline-export) to export an
authored rig, collision shapes and four levels of detail. Preview steering
and suspension travel before export. Set the test limits to match your
vehicle's handling and check the smallest gap at full lock and compression.

**Re-export all three ZFTs together.** Earlier experimental exports can contain
incorrect skeleton counts or missing physics and deformation bindings that
contribute to in-game crashes. [Full changelog](CHANGELOG.md)

## Known limitations

- **Damage and physics.** A separate in-game Raptor test showed severe damage after contact.
  Another test showed stretched front geometry after repeated impacts with the
  experimental body grid enabled. Leave the grid off for a rigid baseline.
  Check the collision boxes, mass, wheel centres and suspension
  on your own model. The generator does not recreate suspension solvers, breakable glass
  or a complete damage model.
- **Paint and lights.** The material preview approximates the game. Vehicle colour tables
  can override paint. A Blender clear coat does not automatically transfer to the game.
  Custom liveries and working emergency lights still need vehicle-specific setup.
- **Rigging.** Export uses one rigid bone per mesh. Test doors, hood and tailgate movement
  at every LOD. Sliding doors, aircraft, rail vehicles and tracked layouts need manual work.
  Automatic mesh binding and general weighted skin export remain open.
- **Validation and file support.** Check Inputs covers the current vehicle workflow.
  The full Model Validator and native import and export across all eight model types
  are planned. The extension supports compatible vehicle templates and
  experimental [template-free offline export](#template-free-offline-export).
  PC compatibility is unverified.

Re-export all four LODs if you are upgrading from before 0.12.3. That release
corrected deformation records that could stretch moving panels. Installing the
extension leaves previously exported files unchanged.

| I want to… | Start here |
| --- | --- |
| Find models by name or hash | [RPF9 names and cache](#rpf9-names-and-cache) |
| Import an existing vehicle | [Try a car](#try-a-car) |
| Edit shaders and export a model | [Vehicle Shaders and Vehicle Export](#vehicle-shaders-and-vehicle-export) |
| Build a new rig and collision shapes | [Author a rig and collision from scratch](#author-a-rig-and-collision-from-scratch) |

**[Vehicle research wiki](docs/wiki/Home.md)** · [Collision shapes](docs/wiki/Fragment-physics.md) · [Joints and damage](docs/wiki/Joints-and-damage.md) · [Hull grids](docs/wiki/Hull-grids.md)

Preparing your own car? Start with [the donor measurement and rig guide](docs/vehicle-reference.md).
It includes a repeatable comparison across stock cars and the checks still needed
before a separate in-game vehicle can be considered working.

## Raptor Police sample

**[Raptor.blend](samples/raptor/Raptor.blend)** · [Three reference ZFTs](samples/raptor/fordraptor-zft.zip) · [Pose and rebuild guide](samples/raptor/README.md)

Open the scene in Blender 4.5 LTS with Blender Tools VI 0.14.0 enabled. The sample
has 104 materials with assigned shaders, 80 packed images, four LODs, 17 bones and 28
collision shapes. The sample folder also includes the original GLB, separate textures,
studio previews and build scripts.

In **N → Blender Tools VI → Vehicle Export**, enable **Build without a template**
and keep **Export authored rig and collision** enabled. Only **New folder** is needed.
The scene includes all four LODs, the armature and the collision collection.
Choose an existing parent and a fresh destination such as `RaptorOut`.

Click **Check Inputs**, then **Export Vehicle**. The output ID is `fordraptor`.
The public sample uses its own 17-bone rig and opaque livery. It is separate from
the in-game Raptor test and has not yet been tested in game.

Model by [Vehsource | VHS Mods](https://sketchfab.com/3d-models/ford-f150-raptor-police-2026-update-840ede58ed40499a9cf332e25129f0b2)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Nazzgy adapted
the rig, levels of detail and materials. The sample contains no GTA VI resources.

## Standalone extension

Version 0.14.0 runs entirely inside Blender. The standard ZIP contains only Python
modules and the extension manifest. It uses Blender's bundled Python, NumPy,
mathutils and bpy. No helper programs, native plugins, downloaded indexes,
external Python environment or model converters are needed.

You need your own compatible game installation. The extension opens its archives,
texture stores and the local game's executable as read-only data. It does not
execute the game, download data, modify the installation or install a mod.
The archive layout is build-specific. An unsupported installation may fail to open.

## Install

1. Use Blender 4.5 LTS. In **Edit → Preferences → Add-ons**, open the menu
   and choose **Install from Disk**.
2. Select **one** ZIP and enable **Blender Tools VI**. Use
   `blender_tools_vi-0.14.0-with-names.zip` for the bundled vocabulary or
   `blender_tools_vi-0.14.0.zip` for the smaller installation.
   To make the ZIP from source, see [Build and test](#build-and-test).
3. In the 3D Viewport press **N** and open the **Blender Tools VI** tab.
   To browse archives, choose the game installation root in **RPF9 Explorer** and click **Scan folder**.

The GitHub repository ZIP is a source checkout. Blender needs the extension
manifest at the root of its installation ZIP.

## RPF9 names and cache

Both packages use built-in names and local metadata. **-with-names** also includes
[OpenRage's vocabulary](https://github.com/ragetools/openrage/blob/5f5c0d5dd4e38c6938434a289377b9694ededafc/assets/gta6_names/vocabulary.txt)
with 1,008,789 candidate names, including vehicle and audio entries. Click **Scan folder**
to load it. The ZIP includes the [source credits and licence notice](tools/openrage-vocabulary-notice.txt).
With either build, you can select a local [OpenRage vocabulary.txt](https://github.com/ragetools/openrage/blob/main/assets/gta6_names/vocabulary.txt)
in **Preferences → Add-ons → Blender Tools VI → RPF9 vocabulary**. This overrides
the bundled list. Clear the path to use the default again, then click **Scan folder**.
The file is UTF-8 with one candidate per line. Blank lines and `//` comments are ignored.

The first scan indexes names in the background. The panel shows the vocabulary
size and **cache built**. Subsequent scans show **cached**. Blender keeps
`rpf9-names.bin` in the extension's user directory, outside the game. A changed
list or damaged cache triggers a rebuild. **Memory only** means the names are
available for this session and the index could not be saved. If the list is
unavailable, the built-in names and vehicle metadata still work.

Each label requires a matching 64-bit archive key. Existing names take priority.
Unmatched entries keep their hexadecimal keys. The vocabulary size counts
candidates across archives, not matches in the open folder.

## Try a car

1. Type `picador` and click **Search known entries**. Select `picador_hi.zft`.
   Use **Show in archive** to inspect related entries.
2. Set **Configuration** to a zero-based vehicle recipe. Picador configuration
   `14` is a tested example. Click **Import All LODs**.
3. Switch to **Material Preview** and press **Numpad .** to frame the selection.
4. Use **Model Inspector** to switch collections. Move the vehicle's **Origin**
   empty to move all levels together.

Typing alone filters the current list. Use **Open archive** and **Back** to
navigate nested containers. Names are recovered from local metadata or verified
against archive hashes. **Search known entries** covers the top level of each
archive, the built-in nested archives and any nested archives you opened since
the last scan. Open a newly named archive once to include its contents in searches.
**Extract selected** saves one decoded entry to an existing folder outside the
game installation without overwriting files. The in-memory entry limit is 512 MiB.

## Offline stock copy

**Model Inspector → Prepare Stock Copy** packages the original three car
fragments under a new candidate identity and verifies a temporary class registry
in memory. This reads the original files again and excludes edits made in Blender.
Keep the resulting pack private. It contains game data. No installation or spawn
is performed. Read the [stock copy experiment](docs/wiki/Stock-copy-experiment.md)
before using any third-party installer, especially its donor redirect warning.

## Level of detail

Each available level has a separate collection. The reader decodes both model
lists of the Mid fragment and up to four lists in a matching Batch drawable.
The tested Picador has seven collections.

| Level | Picador body triangles | Car Small | Car Large |
| --- | ---: | --- | --- |
| High | 114,308 | below 8 m | below 10 m |
| Mid | 64,841 | 8 to 25 m | 10 to 30 m |
| Low | 17,592 | 25 to 65 m | 30 to 75 m |
| Base | 2,444 | from 65 m | from 75 m |
| Batch / Batch 2 / Batch 3 | 588 / 294 / 147 | manual | manual |

Counts exclude separately fitted wheels. Names describe the observed geometry.
The game-side scheduling of Batch meshes is unverified.

**Auto LOD** reads the vehicle's reference and shared distance tables directly
from PSO metadata. **From game** uses the original profile. Select **Car Small**
or **Car Large** to preview another profile without modifying game data.
At a boundary the next level becomes active. **Viewport** uses the largest 3D view
in the current window. **Scene Camera** uses the active scene camera.
Selecting a level manually disables automatic switching.

The preview uses scene unit scale and distance to the vehicle origin. It pauses
outside Object Mode and during renders. It does not simulate game streaming,
dynamic scaling or frame-by-frame render visibility.

## Materials and scope

- The reader builds meshes, UVs, custom normals, colour attributes, armatures,
  skin weights and wheel instances directly from ZFT and ZDR data.
- Vehicle recipes supply paint, rim and tyre selections. Part IDs select palette
  and surface records. The shader preview uses layer-0 red and green to interpolate
  metalness and roughness ranges, with a separate coat layer.
- The Python decoder reads raw, zlib and BCPack pages from RDS5 texture stores.
  Supported BCPack modes are BC1, BC3, BC4, BC5, BC6H and BC7. Mip selection,
  arrays, cube faces and supported volume slices are decoded in memory. The
  material preview uses the largest mip and reconstructs Z for BC5 normals.
- The green channel of Lyr0DiffuseTex selects a tone in the vehicle palette
  for palette-driven parts. Direct paint colours remain unchanged. The shared
  0x7BACE7BD texture is retained as a reference without an inferred shader role.
- The single-layer and glass interpretations of SpecularTex are approximations.
  Wiper masks and auxiliary stencils remain editable but render transparently.
- Not every texture codec, accessory, body-kit switch, livery, damage state or
  runtime shader is supported. The inspector reports unresolved texture IDs.
  For example, a shared wheel tint palette is absent from the tested texture stores.
  A selected recipe is a preview, not a guaranteed match for a spawned car.
- The current focus is car bodies. Arbitrary props, characters, triangle collision editing,
  archive changes, vehicle registration and launching the game are outside this release.

## Vehicle Shaders and Vehicle Export

[Which vehicle shader should I use?](docs/wiki/Vehicle-shaders.md) compares all 13 presets and shows how to connect textures for paint, glass, lights and other surfaces.

Open **N → Blender Tools VI → Vehicle Shaders** or use Material Properties. **Create**
adds a material slot. Assign it to the desired faces in Edit Mode. **Convert Copy**
keeps the node graph and applies a preset to an independent material in the active slot.
Select the shader, set the images and channels, then check the material in Material Preview.
The Principled preview approximates the in-game effect.

**Vehicle Export** is experimental. The default mode requires a compatible unpacked RSC8 car
template and four editable collections. Set the source Template ID, the output Vehicle ID, the three-file
template directory, High, Mid, Low, Base and the origin offset in metres. Choose a
new folder under an existing parent. Use **Check Inputs** and **Export Vehicle**.
The exporter reads the rest meshes and live images. Apply modelling modifiers
before export. Each object uses one **Rigid bone**. The exporter falls back to
the `btvi_bone` or `part` property, then the body shell for unrecognised parts.
By default the template supplies the skeleton, physics and original shader layouts.

Rigid export writes a direct joint reference for every vertex in the deformation
stream. The rigid joint, meshlet joint and deformation owner must agree, even
when the mesh looks correct at rest. The deformation record stores a tagged joint
and three 16-bit coordinates in model space (±4 m). Do not copy the packed
position stream into this field. This mode does not reproduce panel crumpling.
For comparison, [Vehicle Forge's deformation sampler](https://github.com/zexrox/vehicle-forge/blob/ba029dae92505c8f6546119f5084c7fa04cec050/compiler/donor_deformation.py)
transfers records from corresponding donor parts.

Each exported model embeds its own texture dictionary. The destination contains
only these three files.

| Output | Editable collections |
| --- | --- |
| `<id>_hi.zft` | High |
| `<id>_mid.zft` | Mid and Low |
| `<id>.zft` | Base |

Blender stores the readback report in a **VI Export** text block. Changing Vehicle ID relocates the fragment,
archetype and drawable names, and namespaces the new embedded textures. A new ID
still requires separate registration in the game. This exporter writes no archive,
shared texture database or registration table. See [Raptor and VISE](docs/vehicle-addon.md)
for the remaining registration requirements.

- Use power-of-two images up to 4096 pixels per side. The writer uses BC1 for
  opaque colour and surface data, BC3 for alpha and BC5 for tangent normals.
- Colour and emission use sRGB. Use Non-Color for normals and packed surface
  inputs (red metallic, green roughness). A material needs a common UV set.
  Bake procedural, driven or rotated inputs and incompatible UV mappings first.
- The exporter rebuilds the visible mesh data. A change to overall dimensions
  may require separate updates to collision, bounds and distant silhouettes.
  Passing offline checks does not establish runtime compatibility.

### Author a rig and collision from scratch

Version 0.14.0 includes [29 reference layouts across 11 vehicle types](docs/wiki/Vehicle-rig-generator.md).
Choose **Basic** for the dimension-only workflow below. For an editable stock
layout, choose a vehicle type, a reference and the game or extracted ZFT folder.
Set **Passengers** separately from the driver and choose the **Exhaust** side.
Click a marker name in **Vehicle Rig & Collision** and press **G** to position it.
Panel hinges, helper chains and collision proxies are hidden initially and stay in the export.

1. In Object Mode open **Vehicle Rig & Collision → New Vehicle Rig**. Set the
   wheelbase, track, tyre dimensions and body dimensions. This creates a separate
   editable armature and wireframe collection. Alternatively choose your own
   armature and collection with **Export authored rig and collision** enabled.
2. Keep one root called `chassis` and a bone called `bodyshell`. Add or move
   bones in Edit Mode. Bone names use ASCII letters, digits and underscores.
   Apply scale on the armature. Set the rigid bone of each moving render mesh
   at every LOD. Shapes and render meshes are independent objects.
3. Use **Box** or **Tyre disc** with a mesh selected to fit its bounds, or
   deselect everything and add a primitive at the cursor. Set the mass and
   rigid bone. The disc axle is local X. Keep Y and Z radii equal and keep
   at least one collider on `chassis`. Use multiple boxes for compound shapes.
4. Run **Check Inputs** and **Export Vehicle**. The authoring mode writes a new
   hierarchy, rest and inverse matrices, name lookup tables, physical children,
   transforms, inertia and collision BVH for each ZFT. In template mode the
   source supplies the vehicle shell and shader definitions. The writer does not generate suspension
   constraints, breakable glass, multibone weights or vehicle registration.
   The authored layout is experimental. Keep its files separate from a known
   working profile until tested. Disable the option to retain template physics.

#### Collision surfaces in development builds

Select an authored collision object and use **Vehicle Rig & Collision → Collision surface**.
**Automatic** keeps the previous values, 0x317B for wheel discs and zero for other
shapes. Use **Body panel** for a metal exterior, **Side glass** for a side window
or **Windscreen** for the front glass. Assign separate shapes where surfaces
meet. A box has one contact ID even if the visible mesh uses several shaders.
The export report lists each shape and its numeric ID.

The presets use IDs observed on vehicle parts in build 1.0.2.1. Primitive
contact IDs alone do not describe triangle flags, glass breakage or projectile
penetration. Test impact effects on the intended game build.

#### Experimental vehicle windows

[Shatter maps · English](docs/shatter-maps.md) · [Shatter mapy · Česky](docs/shatter-maps-cs.md)

In a development build, enable **Generate window shatter maps** under
**Build without a template**. Give each pane a separate bone and collision
box. Use `windscreen` and `windscreen_r` under the chassis, and a `window_*`
bone under each door. Select **Windscreen** on the front box and **Side glass**
on the other panes. The visible pane must use one **Window glass** material
on its own bone in each LOD. Leave the option off for older rigs with glass
merged into the chassis or doors.

The exporter projects each pane onto its own plane and packs the silhouette
into an HWGV table. Each window links a collision child to the corresponding
glass geometry. The Raptor v15 test used **Triangulate collision box** on
all six panes and **Use shared damage textures** on the window material.
All four side windows and the rear window broke in game. The windshield
showed bullet holes and then disappeared. Door panels still lacked persistent
bullet marks. Those marks are separate from window shatter maps.

### Template-free offline export

Blender Tools VI can create a vehicle from scene data alone.
Choose **Basic** or use an original armature and collision collection. In
**Vehicle Export**, enable **Build without a template** and **Export authored rig
and collision**. Choose the armature, collision collection, four LOD collections,
vehicle ID and a new output folder. Run **Check Inputs** and **Export Vehicle**.
The source directory and template ID are ignored in this mode.

**Check Inputs** reports the nearest box and signed clearance for each authored
tyre disc. A negative value means overlap in the rest pose. Check the wheel
pivot as well. Suspension travel and steering can reduce the measured gap.
For a pickup, build the bed floor around the rear wheel tubs. A single full-width
box can pass through both tyres even when its top matches the visible floor.

#### Steering and wheel travel

If the right rims show their inner faces in game, try **Turn right wheel meshes 180°**
in template-free mode. Use it only when integrated wheels face outward on both
sides in Blender and the game turns the right wheels again. It rotates render
geometry and normals about each right wheel's local Z axis during export.
The source mesh, hubs, brake calipers and tyre collisions stay in place.
Leave it off for meshes already authored with a common facing.

Choose **Steering and suspension controls** under **New Vehicle Rig → Basic**.
This option creates front steering pivots, independent front travel controls,
a common rear carrier, camber joints, brake discs, spacers and four drive markers. Bind a rolling
tyre to `wheel_lf` and its brake caliper to `hub_lf`, for example. Both follow
steering and compression. Only the tyre follows wheel spin. Keep the steering
axis vertical for this preview. The initial axis passes through the wheel
centre. Move `wheel_turn_lf` or `wheel_turn_rf` in Edit Mode to adjust it.

In **Vehicle Export**, enable **Check steering and suspension**. Set the steering
limit for each front wheel, compression and droop. **Preview Wheel Travel** poses
the bound meshes until you close the dialog. **Check Inputs** reports the closest
box, angle and height for each tyre. It checks the full intervals, including
intermediate poses. The export report includes a conservative lower bound and
flags possible contact even if the nearest sampled pose has a small positive gap.

The test uses finite tyre cylinders, stationary boxes and vertical wheel travel.
It does not check the visible mesh, other tyres, body roll or mechanical linkages.
The limits are scene settings for the preview and checks. They do not set game
handling, spring rates or damping.

#### Deformation grid

Blender writes three loose ZFTs and reads back geometry, material bindings,
embedded images, bone hierarchy, physical properties and the collision tree.
Each material uses its complete effect layout. Repeated images share one
encoded payload, but every sampler owns a separate handle and name record.
The loader updates those references in place when it loads a fragment.
Changing a rig invalidates old deformation bindings. The default rigid export
discards them. Enable **Body deformation grid** to generate one experimental
cage for the authored chassis and body shell. Base owns the cage. Vertex
records in every LOD reference it, while moving panels and wheels keep their
direct joint bindings. The first moving joint in a chain also needs a valid cell at its pivot.
The exporter creates this anchor and checks it on readback. Export the entire set together after each edit.

**Development builds after 0.14.0** also offer **Deform hinged hood and rear gate**
when the body grid is enabled. Use a `bonnet` or `boot` pivot directly under
`chassis`, with local rotation limits. Keep the collision shape on the pivot.
Assign the render meshes to the pivot or a direct child named `bonnet_mesh`
or `boot_mesh`. Include the same parts in all four levels. The exporter fits
a pair of passive grids to each panel and connects them to the shared body.
This option is experimental and off by default. Verify the closed pose,
opening clearance and impact behaviour separately.

To check a folder with Python and NumPy, run
`python tools/check_vehicle_deformation.py <folder> <vehicle_id>`.
The development tool reads the serialized Base grid, checks the render map
and reconstructs body and panel vertices at each level. It also moves the
front nodes by 50 mm in memory to measure how far the body, panels, engine
and tank markers follow them. The displacement is a geometry probe.
It does not predict the result of an in-game collision.

**Use a separate test profile.** On build 1.0.2.1, two instances of an
independently registered pickup spawned together. The driver transferred
between them, and the second pickup remained driveable after several
collisions. This test used separate registration tables and sidecars outside
Blender. The public sample uses a different rig. The three ZFTs alone do
not install a vehicle. General stability and handling remain unverified.
The six impact regions, compression curves, box distance samples and solver
coefficients remain experimental. The writer distributes authored mass evenly
across the grid. Several resource flags and shader fields remain unknown.

## Build and test

For the development workflow, run these commands from the repository root with
Python 3.11+ and Blender 4.5 LTS. Alternatively, zip the **contents** of
`blender_tools_vi/` without generated caches.

```powershell
python -m unittest discover -s tests
python tools/build.py
```

There are two additional Blender checks that need no game files.
The first exercises a complete four-level export from synthetic scene data.
The second checks wheel controls, preview limits and pose restoration.

```powershell
blender --background --factory-startup --python-exit-code 1 --python tests/standalone_smoke.py
blender --background --factory-startup --python-exit-code 1 --python tests/wheel_preview_smoke.py
```

To reproduce the **-with-names** release, download the
[pinned vocabulary](https://raw.githubusercontent.com/ragetools/openrage/5f5c0d5dd4e38c6938434a289377b9694ededafc/assets/gta6_names/vocabulary.txt)
into `local-assets/` and run `python tools/build.py --vocabulary local-assets/vocabulary.txt`.
The builder checks the file digest before including the OpenRage notice.
Other lists produce private builds. Keep the vocabulary outside the source package.

Set `BLENDER_EXE` to Blender's executable path if it is not on PATH or in the
default Steam location. The build tests the ZIP in a fresh background Blender
process. Set `BTVI_TEST_GAME` to a compatible installation root for the optional
Picador integration test. The test checks archive navigation, extraction, geometry,
materials, rigging, camera thresholds and profile overrides. It rejects external
process launches, GLB input and reads from the local development cache.

For a material check in a clean Blender session, run
`blender --background --factory-startup --python-exit-code 1 --python tests/shader_smoke.py`.
Append `-- "<local template directory>" <source ID>` with a compatible vehicle
to exercise every preset, edit unsaved image pixels, round-trip a longer name,
and verify that only the three model files reach the destination.

For an installed extension, check registration with `addon_utils.check(module)[1]`
and verify **Scan folder** in a second Blender process. A factory startup with
`--addons` can register the extension for that session without adding it to
`bpy.context.preferences.addons`. Check saved enablement using the normal profile.

For the optional wiki checks, set `BTVI_PHYSICS_REPORT` to an all-car report
from the current `tools/fragment_physics.py -- --all-cars`. Check that its
`summary` includes both `validated_hulls` and `smaller_lower_median` before
reusing an older report. The car count alone cannot identify a complete audit.

Keep personal samples in `local-assets/` and temporary analysis in `.local/`.
Before announcing a release, verify both installation ZIPs and both sample downloads
with `gh release view --json tagName,isDraft,assets | python tools/check_release.py`.
Use synthetic resources for committed tests. Check `git rev-parse --show-toplevel`
and `git status -sb` before editing or building.

## References and licence

Format research and comparisons used the [RPF9 format notes](https://github.com/0x000NULL/vicerpf/blob/v0.3.4/docs/FORMAT.md)
and [vehicle surface research](https://github.com/holdmysocks/SixNG/blob/master/crates/sixng-core/src/vehcolour.rs).
The BC7 decoder uses the partition masks and anchors defined in the
[Khronos BPTC specification](https://registry.khronos.org/OpenGL/extensions/ARB/ARB_texture_compression_bptc.txt).
The Python BCPack module adapts [bcpack-rs by Ahmet Dedeler](https://github.com/Ahmet-Dedeler/bcpack-rs/tree/95da8ca0e27cba836b1d87df919f654d7476692a)
and [gta6x by HolyRoses](https://github.com/HolyRoses/gta6-explorer/tree/5f883c5046e72bae369210fd5745f2c777bde09f).
Its entropy tables derive from [Microsoft silicon-rans](https://github.com/microsoft/silicon-rans).
The HDR layout and decoder derive from bcdec by Sergii Kudlai. See the bundled
[licences and notices](blender_tools_vi/bcpack/notices.py).
No separate installation of these projects is required.

Blender Tools VI is an independent project with no affiliation to Rockstar Games
or Take-Two Interactive. Only use assets you are authorised to work with.
This repository contains no game assets, extracted models or executable binaries.

[GPL-3.0-or-later](LICENSE).
