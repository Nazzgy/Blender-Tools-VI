# Raptor Police from Blender Tools VI to VISE

[Česky](addon-auto-cs.md) · Windows x64 · offline story mode · title 1.0.2.1

**Raptor Police v13 works as an independent vehicle in the Raptor-01 test profile.** VISE streams nine files and the local launcher sets up registration for `fordraptor`. This profile uses neither Vehicle Forge nor `addons.tsv`.

**The public GitHub sample predates v13.** It contains the scene and three reference ZFTs. Stock VISE with this ZIP alone cannot register the car. Steps 1 and 2 cover template-free model export. If you already have the prepared v13 profile, skip to step 5.

## 1. Prepare the scene

1. In Blender 4.5 LTS use **Edit → Preferences → Add-ons → Install from Disk** and enable [Blender Tools VI 0.14.0](https://github.com/Nazzgy/Blender-Tools-VI/releases/download/v0.14.0/blender_tools_vi-0.14.0-with-names.zip).
2. Open [Raptor.blend](../samples/raptor/Raptor.blend) from [samples/raptor](../samples/raptor/README.md). All 80 textures are packed. Save a working copy. Keep moving parts separate and preserve bone assignments, materials and collision shapes. Apply body changes across all four LODs.
3. For comparison, extract the [three reference ZFTs](../samples/raptor/fordraptor-zft.zip) into a separate folder.

## 2. Export fordraptor

In Object Mode open **N → Blender Tools VI → Vehicle Export**. Keep **Build without a template** and **Export authored rig and collision** enabled. Keep the saved ID `fordraptor`. Set only **New folder** to `D:\Cars\RaptorOut`. The parent must exist. Let the exporter create RaptorOut.

Click **Check Inputs → Export Vehicle**. Open **VI Export fordraptor** in the Text Editor and verify all three files with embedded textures.

```text
D:\Cars\RaptorOut\fordraptor_hi.zft
D:\Cars\RaptorOut\fordraptor_mid.zft
D:\Cars\RaptorOut\fordraptor.zft
```

## 3. File layout in the v13 profile

Close the game before making changes. For a clean installation, download [VISE 1.0.1](https://github.com/letilav0/VISE/releases/tag/v1.0.1), extract `VISE-Runner-Bundle-1.0.1-windows-x64.zip` and run `Install-VISE.cmd`. Select the folder containing the active `vodka.exe`. This sets up VISE. Skip installation on an already prepared profile.

These are the relevant paths in the test installation. V13 uses the `Standalone-19` export and the `Independent-15` package. The contents of its `addon` folder belong directly under `bin\mods\stream\fordraptor\addon\`. Avoid a second nested `addon` folder.

```text
Trials\Raptor-01\
  bin\
    vodka.exe
    xinput1_4.dll
    vise_core.dll
    vise.ini
    vise-vfs.ini
    profiles\1.0.2.1.json
    profiles\natives.1.0.2.1.json
    plugins\vise-vfs.asi
    ViceHook.dll
    plugins\Kerosene.asi
    plugins\RaptorPolice.asi
    mods\stream\fordraptor\addon\
      fordraptor.zft
      fordraptor_mid.zft
      fordraptor_hi.zft
      fordraptor_vehicleinfostr.zmt
      fordraptor_handlinginfo.zmt
      fordraptor_hullinfo.zmt
      fordraptor_interior_bounds.zmt
      fordraptor_batchlod.zdr
      fordraptor_pickup_batchlod.zdr
    overlay\
  game\data.rpf
```

The three ZFTs contain the model, collision and textures. A local packaging tool adds four ZMTs and two ZDRs. Keep Blender scenes, old files, scripts and `report.json` outside the stream directory.

The v13 profile uses these [VISE VFS](https://github.com/letilav0/VISE/blob/v1.0.1/docs/vfs-modding-guide.md) settings in `bin\vise-vfs.ini`.

```ini
[vfs]
enabled = true
mods_dir = mods
enable_stream_overrides = true
stream_dir = mods/stream
log_first_hits = true
allow_rpf_overrides = false
```

## 4. How the game recognizes the new ID

The local launcher sets `BTVI_OVERLAY` to `bin\overlay`. Its 81 files cover four tables for build 1.0.2.1, namely `data/vehiclehandling`, `vehicles_cars_pickup`, `vehiclecontent` and `lights_and_vehicleinfo`. This depends on the specific runner. Standard `vise-vfs.ini` settings cannot enable it.

The profile also uses a private copy of `game\data.rpf` with one modified handling page. `header\handling.page.zlib` is an input for building that copy. Keep it out of the stream folder and never overwrite the original archive with it. **The public ZIP excludes the registration data, custom runner and private game data.**

After editing the model, export all three ZFTs to a fresh folder. Rebuild the package for this profile and regenerate the checksums in `report.json`. Replacing only the ZFTs causes the launcher to reject the mismatched files. Changing the ID also requires new registration data.

## 5. Check and launch a prepared profile

1. With the game closed, open PowerShell in the test installation root alongside `Trials`. Run `.\Play-Raptor-Police.cmd --check`. Look for `Trial verified` and paths under `Trials\Raptor-01`. The launcher depends on a local Python installation and `trial_start.py`. Copying the CMD alone to another PC will fail.
2. Run `.\Play-Raptor-Police.cmd` and load the test save. The separate `Play-Vodka-Mods.cmd` profile excludes the Raptor.
3. Enter `fordraptor` in Kerosene or stay on foot for about 70 seconds. The `RaptorPolice.asi` helper handles automatic transfer to the vehicle. It skips spawning a duplicate if you are already in the Raptor.
4. Check `Trials\Raptor-01\bin\vise.log` for `initial stream scan: 9 stream asset(s)` and nine `stream:registered_addon` entries for `fordraptor`. If the car is missing, also check the profile and registration in step 4.

The v13 log confirmed nine streamed assets and an occupied manually spawned Raptor. Glass and damage behaviour require separate testing.
