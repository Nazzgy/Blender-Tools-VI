# Blender Tools VI

A Blender extension for artists preparing for the upcoming PC release of **Grand Theft Auto VI**.
Browse RPF9 archives, bring a vehicle into Blender, inspect its materials and compare levels of detail.
**PC compatibility is unverified.** File formats and the external readers may change.

| Component | Support |
| --- | --- |
| RPF9 Explorer | Browse nested archives, search by name or hash, extract individual entries |
| Vehicle import | Matching High, Mid and Base ZFTs, plus a separate Batch ZDR when present |
| Internal Low | Second model list inside the Mid fragment, via the optional helper or configured import |
| Model Inspector | Manual level selection, camera preview and alternate distance profiles |
| Configured Vehicle | Optional SixNG integration for vehicle presets, fitted parts, paint and surface data |

The extension reads local files. It does not write game archives, install mods or start the game.
Export back to the game and **Test in Game** are future work.

## Install from source

Tested with Blender 4.5 LTS on Windows. Use Python 3.11 or newer for the build.

1. Clone this repository and open a terminal in its root.
2. Run `python tools/build.py`. Set `BLENDER_EXE` to Blender's full executable path if Blender is not on PATH or in the default Steam location.
3. In Blender, open **Edit → Preferences → Add-ons → Install from Disk**. Select `dist/blender_tools_vi-0.6.0.zip` and enable **Blender Tools VI**.
4. Download the [vicerpf CLI](https://github.com/0x000NULL/vicerpf/releases/tag/v0.3.4) separately. In the extension preferences, select its executable and the game folder. Use only trusted executables.
5. In the 3D Viewport press **N** and open the **Blender Tools VI** tab.

For the local development layout, place vicerpf in `.local/vicerpf/vicerpf.exe`.
A compatible `names.txt` next to it supplies readable names. Unresolved entries appear as hashes.
See [vicerpf's name and index documentation](https://github.com/0x000NULL/vicerpf/blob/v0.3.4/docs/REFERENCE.md)
for creating a name list and search index. The extension never downloads a name database.

## Find and import a car

1. In **RPF9 Explorer**, select the game folder and click **Scan folder**.
2. Enter `picador` and click **Search all archives**. Typing alone filters the current list.
3. Select `picador_hi.zft`. Choose **Show in archive** to inspect its siblings or **Import All LODs** to import directly.
4. Use **Model Inspector** to switch levels. Move the vehicle's **Origin** empty to reposition all collections together.

Sort by name, type, path or size. Global results omit file sizes. Use **Extract selected** inside an archive to save a single decoded file to an existing folder outside the game. Existing files are never overwritten.

### Optional extended reader

Run `python tools/build_lod_helper.py` with Git and a working Rust toolchain.
It builds `btvi-model.exe` from a pinned vicerpf source checkout under `.local/`.
Keep the executable and its license beside vicerpf. The helper also reads a second
model list in supported car fragments and exports per-shader texture bindings.
The standard reader remains usable without the helper.

### Optional configured vehicles

For a complete vehicle preset, use [SixNG 0.49.0](https://github.com/holdmysocks/SixNG/releases/tag/v0.49.0)
and a separate local work folder. Prepare the indexes once. Replace the example paths with your own.

```powershell
sixng index --game "D:\Game" --work "D:\VI-work" data packs levels
sixng vehicles --game "D:\Game" --work "D:\VI-work" -o "D:\VI-work"
sixng vehicle picador --game "D:\Game" --work "D:\VI-work" --data "D:\VI-work\vehicles\vehicles.json" --list
```

Set **SixNG executable** and **SixNG work folder** in the add-on preferences.
The work folder must contain `index/vehicle_parts.json`, the archive indexes and
`vehicles/vehicles.json` from the same installation. Enable **Configured Vehicle**
on a car body and enter a zero-based configuration number. Picador configuration
14 is one tested example. The preset determines the fitted parts and colours.
Import can take a while and temporarily blocks the UI. A complete four-level export
is required for this mode. If unavailable, turn it off for standard fragment import.

## What the material preview represents

Use **Material Preview** or **Rendered** shading. The extension packs the images
into Blender so the temporary conversion directory can be removed.

- On supported two-layer vehicle surfaces, the vertex part ID selects the metalness,
  roughness and coat records. Red and green in `Lyr0MaterialATex` interpolate between
  the corresponding low and high values. SixNG supplies the vehicle colours and parts.
- On selected single-layer materials `SpecularTex` provides a preview of metalness
  and roughness. Glass uses the green channel for roughness and stays dielectric.
  These assignments are approximations. Channel meanings vary by shader.
- Wiper and water-stencil geometry remains editable but is transparent in the preview.
  Lighting, weather, wear, broken glass, reflections and runtime effects can differ from the game.

## Auto LOD

The extension reads the vehicle profile and shared `assetlods.zmt` when importing.
Enable **Auto LOD** in Object Mode. **Viewport** uses the largest 3D view in the window.
**Scene Camera** uses the active camera. **From game** restores the vehicle's own profile.
The following example distances are in metres at unit scale.

| Profile | High | Mid | Low | Base |
| --- | --- | --- | --- | --- |
| Car Small | < 8 | 8–25 | 25–65 | ≥ 65 |
| Car Large | < 10 | 10–30 | 30–75 | ≥ 75 |

At a boundary the next level becomes active. **Batch** is manual. Clicking any
level disables automatic switching. The preview uses nominal thresholds and does
not reproduce game-side scaling or streaming. It pauses outside Object Mode and
during renders. Missing metadata or geometry leaves manual controls available.

## Development and credits

Run `python -m unittest discover -s tests` for standalone tests. The build also
tests the packaged extension in background Blender. For local Picador integration
tests set `BTVI_TEST_GAME` and `BTVI_CLI` with the extended reader installed.
Set `BTVI_SIXNG` and `BTVI_WORK` to include the configured preset test.

Keep local tools and indexes in `.local/` and personal samples in `local-assets/`.
Use synthetic test fixtures. Confirm the checkout with `git rev-parse --show-toplevel`
and `git status -sb` before editing or building.

- [vicerpf](https://github.com/0x000NULL/vicerpf) by Ethan Aldrich, MIT. The optional helper extends its model reader.
- [SixNG](https://github.com/holdmysocks/SixNG) provides the optional vehicle export. Its [vehicle material research](https://github.com/holdmysocks/SixNG/blob/master/crates/sixng-core/src/vehcolour.rs) informed the surface preview.

Blender Tools VI is an independent project. It is not affiliated with Rockstar Games
or Take-Two Interactive. Use assets you are authorised to work with. No game files,
name lists, extracted vehicles or third-party executables are distributed here.

The Blender extension is licensed under [GPL-3.0-or-later](LICENSE).
