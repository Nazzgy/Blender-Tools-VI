# Blender Tools VI

Blender tools for artists preparing for the upcoming PC release of **Grand Theft Auto VI**.
Explore RPF9 archives, import car models and compare their levels of detail.
**PC compatibility is unverified.** Resource layouts can change between builds.

**[Vehicle research wiki](docs/wiki/Home.md)** · [Collision shapes](docs/wiki/Fragment-physics.md) · [Joints and damage](docs/wiki/Joints-and-damage.md) · [Hull grids](docs/wiki/Hull-grids.md)

Preparing your own car? Start with [the donor measurement and rig guide](docs/vehicle-reference.md).
It includes a repeatable comparison across stock cars and the checks still needed
before a separate in-game vehicle can be considered working.

Try the [Raptor Police Blender sample](samples/raptor/README.md) to compare four levels of detail and pose a vehicle rig.

## Standalone extension

Version 0.9.0 runs entirely inside Blender. The install ZIP contains only Python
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
2. Select `blender_tools_vi-0.9.0.zip` and enable **Blender Tools VI**.
   To make the ZIP from source, see [Build and test](#build-and-test).
3. In the 3D Viewport press **N** and open the **Blender Tools VI** tab.
   Choose the game installation root in **RPF9 Explorer** and click **Scan folder**.

The GitHub repository ZIP is a source checkout. Blender needs the extension
manifest at the root of its installation ZIP.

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
against archive hashes. Unknown entries remain accessible by hash. Search covers
the top level and recognised nested archives, not every unnamed archive.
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
- The current focus is car bodies. Arbitrary props, characters, collision editing,
  writing game archives, exporting modified cars and launching the game are outside
  this release.

## Build and test

For the development workflow, run these commands from the repository root with
Python 3.11+ and Blender 4.5 LTS. Alternatively, zip the **contents** of
`blender_tools_vi/` without generated caches.

```powershell
python -m unittest discover -s tests
python tools/build.py
```

Set `BLENDER_EXE` to Blender's executable path if it is not on PATH or in the
default Steam location. The build tests the ZIP in a fresh background Blender
process. Set `BTVI_TEST_GAME` to a compatible installation root for the optional
Picador integration test. The test checks archive navigation, extraction, geometry,
materials, rigging, camera thresholds and profile overrides. It rejects external
process launches, GLB input and reads from the local development cache.

Keep personal samples in `local-assets/` and temporary analysis in `.local/`.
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
