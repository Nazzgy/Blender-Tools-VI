# Raptor Police | Blender vehicle sample

**[Raptor.blend](Raptor.blend)** · [Three ZFTs](fordraptor-zft.zip) · [Source GLB](Source/Raptor.glb) · [Previews](Previews/) · [Textures](Textures/)

Use the standalone scene to study part separation, wheel alignment and four levels of detail in Blender 4.5 LTS. It includes 104 materials and all 80 images. The reference ZIP contains three template-free exports and attribution. Extract it separately from your new export.

## Export without a template

Enable Blender Tools VI 0.14.0 before opening the scene. In Object Mode, press **N** in the 3D Viewport and open **Blender Tools VI → Vehicle Export**.

1. Enable **Build without a template** and keep **Export authored rig and collision** enabled.
2. Set **New folder** to a fresh destination under an existing parent. The exporter creates the final folder after validation.

Click **Check Inputs**, then **Export Vehicle**. Keep the saved shader assignments, High/Mid/Low/Base collections, origin offset, authored armature and collision settings. The hidden collision collection still exports. In **Text Editor**, open **VI Export fordraptor** to inspect the results.

The three output files are `fordraptor_hi.zft` (High), `fordraptor_mid.zft` (Mid and Low) and `fordraptor.zft` (Base), each with embedded textures. **In-game status · not yet tested.**

## Credit and license

[Ford F150 Raptor Police [ 2026 UPDATE ]](https://sketchfab.com/3d-models/ford-f150-raptor-police-2026-update-840ede58ed40499a9cf332e25129f0b2) by **Vehsource | VHS Mods**, published under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).

Nazzgy / Blender Tools VI adapted the rest pose, aligned the origin, grouped moving parts, added rigid weights, built three reduced LODs, refined the materials, extracted the embedded textures and rendered the previews. The original GLB remains unchanged in the sample ZIP. Keep the creator, source link, license and modification notice with redistributions. No endorsement by the creator, manufacturer, police agencies or game publisher is implied. The model license does not itself establish permissions for third-party marks or insignia. The sample contains no resources extracted from a GTA VI installation.

## Open the sample

1. Open **Raptor.blend** and select Material Preview to see the paint and police livery. Blender uses its packed images unless you unpack or reload them.
2. In the Outliner, expand **Raptor**. High starts visible. Use the eye icons to show one level at a time. Use the camera icons to select a level for rendering.
3. Enable overlays, select **Raptor | Rig** and enter Pose Mode. Select a door and press **R, Y, Y** to turn it around local Y. Try -55 degrees on door_dside_f and +55 on door_pside_f. Reset with Alt+R. The hood opens around the bonnet bone. The tailgate uses boot.
4. Save edits under a new name. The original eight animation actions belong to Source/Raptor.glb. The sample uses a rest pose and an editable rig. It includes box and disc colliders. Emergency light logic, suspension constraints and damage behavior are outside the sample.

## Inspect the geometry

The truck faces +Y and uses Z up. The origin lies on the ground halfway between the axles along Y. All figures come from the imported mesh, including bumpers, mirrors, hitch and antennae. They are not manufacturer specifications.

| Measurement | Metres |
| --- | ---: |
| Overall length | 6.258 |
| Overall width | 2.458 |
| Overall height | 2.534 |
| Wheelbase | 3.749 |
| Front track | 1.803 |
| Rear track | 1.803 |

The 17-bone rig includes the chassis, body shell, four seats, four wheels, four doors, hood, tailgate and steering wheel. Each mesh has one rigid owner. The 28 collision shapes are in **Raptor collision**. The right-front and rear hinge placements are estimates. Check panel clearances manually.

Switch between High, Mid, Low and Base using the same view. High preserves the original 657,791 triangles. The reduced levels are automatic drafts. Check the grille, door seams, handles, mirrors, wheel arches and emergency lights before using them in production. Review measurements.json for exact per-level counts, pivots and origin offset.

## Plan a vehicle conversion

A four-door pickup is a better reference than a two-door model. In the local comparison, bison1800 had a wheelbase of 3.6353 m and tracks of 1.7418 and 1.7218 m. The Raptor is about 114 mm longer between axles. With the axle midpoint fixed, the front and rear need about 57 mm of adjustment in opposite directions. Do not scale the entire truck to make one dimension match.

The scene supplies the rest skeleton and collision shapes. In-game use still requires compatible metadata, vehicle registration and runtime testing.

## Rebuild or test

Run these commands from `samples/raptor`. Set your Blender path and choose fresh output directories.

```powershell
$Blender = 'C:\Path\To\blender.exe'
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python build.py -- Source/Raptor.glb output
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python check.py -- output
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python refine_materials.py -- output/Raptor.blend study/Raptor.blend
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python check.py -- study
& $Blender -b --disable-autoexec --python-exit-code 1 --python prepare_export.py -- study/Raptor.blend ready/Raptor.blend
& $Blender -b --disable-autoexec --python-exit-code 1 --python check_export.py -- ready/Raptor.blend
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python preview.py -- ready
```

Use the installed extension for preparation. To check the supplied scene directly, run `check.py` with `.` as its argument. Run `check_export.py` with `Raptor.blend` to verify template-free mode, saved presets and empty paths. Add a fresh output folder and `--export` to verify all three ZFTs.

The builder targets one GLB revision. Compare Get-FileHash output with the source in measurements.json before rebuilding. If it differs, review the new hierarchy and update the part map and measurements together. Do not remove the revision check to force a different file through.

## Game geometry study

For this optional study, use [the repository scripts](https://github.com/Nazzgy/Blender-Tools-VI/tree/main/samples/raptor) with the rebuilt source scene and a new private output folder.
The output consists of four body collections in `Raptor-Game.blend`, corner data
for each level and edge counts. The original collections stay hidden for reference.
Wheels are separate runtime resources. The exchange files are inputs to a private
writer and cannot be loaded by the game directly.

```powershell
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python check_bed.py
& $Blender -b --factory-startup --disable-autoexec output/Raptor.blend --python-exit-code 1 --python game_lods.py -- game-study
```

Derive every level from High. Weld coincident geometric seams within each part
before collapse, keeping UVs on corners until export. Collapsing across already
split edges opened the bed liner. The bed test casts rays from inside, excludes
the opposite face of the outer fender and checks both walls. It does not test
collision or prove the whole truck is watertight. Inspect the window perimeter
separately because collapsing coincident glass faces can tear out a pane.

## Material study

The scene includes the refined materials. In the Shader Editor, select the labelled Principled BSDF to edit the finish. Trim uses a Multiply node so the source vertex colours remain editable. The window material is separate from the emergency lenses. The Text Editor contains a material inventory under `Material study.json`. These settings preview the surfaces in Blender.
