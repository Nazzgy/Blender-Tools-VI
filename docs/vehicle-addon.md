# Raptor Police from Blender Tools VI to VISE

[Česky](addon-auto-cs.md) · Windows x64 · offline story mode · title 1.0.2.1

The goal is to spawn `fordraptor` as an independent car. **Export requires only the scene and Blender Tools VI.** Registration through stock VISE remains unverified.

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

## 3. Registration requirements

**Keep the files in the export folder for now.** There is no verified `mods` destination for this standalone car. Vehicle Forge runs a separate GLB compilation workflow and is unnecessary for this export.

- The extension still needs to generate compatible `fordraptor_vehicleinfostr.zmt` and vehicle identity data. Independent `fordraptor_handlinginfo.zmt` is optional.
- The runner must expose resources and registration data at startup. Adding a row to the menu index `addons.tsv` cannot register the car.
- Once implemented, use **F4 / Insert → Vehicle Menu → Vehicle Spawner → Installed Add-ons → Check registration**. Look for `fordraptor registered` before **Spawn and enter**. Drive, steer, brake, exit, re-enter and check that a stock vehicle can coexist.

## 4. Check standalone VISE

Download [VISE 1.0.1](https://github.com/letilav0/VISE/releases/tag/v1.0.1). This checks plugin loading only. Raptor will not appear yet.

Extract the entire `VISE-Runner-Bundle-1.0.1-windows-x64.zip` to a temporary directory. Run `Install-VISE.cmd`, select the folder containing the runner EXE and choose **VISE Menu**. Key paths relative to that EXE include the following.

```text
D:\Runners\VODKA\
  vodka.exe
  xinput1_4.dll
  vise.ini
  plugins\vise-menu.asi
  plugins\vise-vfs.asi
  vise.log
```

Leave `mods\stream` untouched for `fordraptor`. After launch look for `matched target image: build='1.0.2.1'` and `loaded plugin 'vise-menu.asi'` in `vise.log`.

RPF9 Explorer's [Handling Editor](shared-workflow.md#explorer-modules) is planned. The 0.3.0 viewer is read-only.

[Studio](https://github.com/zexrox/vehicle-forge/blob/08246b9cc8b062ef3d542cd7403f879e65134fc0/docs/QUICK_START.md) · [Workspace](https://github.com/zexrox/vehicle-forge/blob/08246b9cc8b062ef3d542cd7403f879e65134fc0/docs/WORKSPACE.md) · [VISE 1.0.1](https://github.com/letilav0/VISE/blob/v1.0.1/docs/vehicle-addons.md) · [VFS](https://github.com/letilav0/VISE/blob/v1.0.1/docs/vfs-modding-guide.md)
