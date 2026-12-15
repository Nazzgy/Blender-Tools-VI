# How external archives are declared

**Measured on one installation.** The game data has explicit device and archive declarations. Whether the engine also discovers an unlisted pack at startup is open. An entry in a spawn menu alone cannot establish that the engine saw a new archive.

## AM-01 · Find the archive before interpreting its contents

The `data/dlclist.xml` entry in `common.rpf` has an empty `SMandatoryPacksData/Packs` element. The tested level-specific key `data/levels/americas/dlclist.xml` was absent from the same directory. The nearby `data/levels/americas/fallback_heightmap.dat` key matched. This distinguishes the two paths and leaves other levels open.

The PSIN entry `336373B5566693F1` inside `appdata0.rpf` contains 14 folder rows and 21 archive rows. Resolving the device aliases accounts for 11 other root archives and all 10 external archives in nine folders. The only physical RPF outside these declarations was the containing `appdata0.rpf` itself. Preserve repeated devices. Both `story000.rpf` and `story000_script.rpf` map to `story000:/`. Nine external archives contain a readable `setup2.xml`. The script archive has no matching setup key.

| Layer | Example |
| --- | --- |
| Folder device | `story000_GC:/` points to `%ROOT%/pack/story000/` |
| Archive device | `story000:/` points to `story000_GC:/story000.rpf` |
| Content declaration | `setup2.xml` names `content.xml`, which includes change sets |
| Vehicle registration | [Vehicle lists and class records](Identity-and-registration.md) have their own keys |

RDR2 is a useful comparison. [SteamDB lists a separate pack depot](https://steamdb.info/depot/1174185/) with paths such as `x64/dlcpacks/mp001/dlc.rpf`. [OpenIV describes RPF8 support](https://openiv.com/). The data measured here is RPF9. Neither the RDR2 path nor its loading rules were assumed in the audit.

## AM-02 · Where the Picador files enter the picture

In `common.rpf`, group `INIT_LEVEL_WITH_MAP_UNLOADED_PRE` names `core_vehicle`. The associated `changesets/ccs_core_vehicle.meta` lists 52 archives. All 52 resolve, including the pickup bodies in `levels.rpf` and vehicle metadata in `packs.rpf`. The separate `INIT_LEVEL_WITH_MAP_UNLOADED` group names `core_vehicle_nonrpf`, including handling and tyre data.

Scanning 1,823 directories including the ten external roots found 63 ZFT entries. The declared paths place 53 under `props/cvar/am_cvar` and ten under `props/minigame/td`. No ZFT key matched the stock stems or tested suffixes. No ZMT key matched the stock vehicleinfo paths or vehiclecontent. This search cannot rule out unknown names or other record formats.

The external `core_bvh4.rpf` contains `levels/americas/vehicles/vehicles_cars_pickup_bvh.rpf` with `picador.zbft`, `picador_mid.zbft` and `picador_hi.zbft`. These companions share model keys. Their necessity for a renamed vehicle and their effect on physics remain untested.

## AM-03 · Offline device table experiment

Run from the repository root with `BTVI_TEST_GAME` set explicitly to an isolated test installation. Keep the active play installation separate. Both commands print JSON and leave the game directory untouched.

```sh
python tools/pack_audit.py
python tools/mount_trial.py
```

The trial checks the original PSIN round trip byte for byte. It uses two experimental IDs for a folder and an archive, appends them to the group containing the story pack, rebuilds the checksum and reads the result again. All 50 original map entries survived. The map grew to 52 entries and the selected list grew from 22 to 24. The offline resolver returned `pack/btvi/btvi.rpf` for `btvi:/`. Group selection and IDs are experimental. The trial writes no RPF and does not demonstrate engine acceptance.

**Next test.** On an isolated copy, compare baseline startup, a valid unlisted archive and a declared archive. Record a game-side open and a unique resource lookup separately. A directory listing or a launcher scan is insufficient. Verify the donor still resolves, then test the new vehicle key, spawn both vehicles and compare the same configuration. See the [stock copy controls](Stock-copy-experiment.md).

## AM-04 · Undeclared archive during story startup

A byte-identical copy of the 5,632-byte story BVH pack was placed at `pack/btvi/btvi.rpf`. The optional ASI probe read its four-entry header from a script callback. Python resolved the setup, content and two change sets. The title trace included all 22 stock archive paths, including three requests for the original story BVH archive, and zero requests for the new path. This tests discovery of an unlisted duplicate only. The internal device name remained unchanged. No engine mount was demonstrated.

Use an isolated copy of the warm cache and save profile. Record the test process and the absolute lab path. When handing a running test to a player, keep the session open until the player exits or explicitly asks to stop it. Clean up only the verified test artifacts after exit.

## AM-05 · Renamed Picador in the plugin registry

The [loader preview](https://github.com/Nazzgy/RPF-Loader-VI/releases/tag/v0.1.0-alpha.1) served three local body payloads under the new keys. The Kerosene test read 714,768 bytes for base, 6,327,904 for mid and 7,152,944 for high. The original key returned vehicle kind 1. The candidate key returned unknown kind -1. After a six-second request timeout the spawn returned code 2 with no entity. No candidate was added to the menu list.

Only the plugin held the renamed bodies. The engine class registry simulation stayed offline. This result establishes that plugin lookup alone was insufficient. It cannot establish whether the same bodies would render correctly after native registration. Keep the donor as a positive control and require a distinct entity handle before testing physics.

## AM-06 · Check the engine catalog separately

The second trial added a plugin-local copy of the pickup registry (2,507 to 2,509 root entries) and renamed vehicleinfostr, hullinfo and handlinginfo payloads. Both generated archives matched independent readback. The trial did not supply a new engine model-info record, change the merged vehicle definitions or mount the registry in the game.

| Model | IS_MODEL_IN_CDIMAGE | IS_MODEL_VALID | IS_MODEL_A_VEHICLE |
| --- | --- | --- | --- |
| picador | 1 | 1 | 1 |
| btvipic | 0 | 0 | 0 |

Two readings 15 seconds apart bracketed the Kerosene spawn attempt. The results were unchanged. The clone was rejected with code 2 and no entity. A future registration test should first demonstrate a positive engine catalog result without editing the menu list, then verify resource streaming and the spawned entity's model key.

## AM-07 · Loose story manifest and archive control

The title queried `pack/story000/data/content.xml` even when it was absent. A temporary copy referring to the stock VFX change set under a unique name led to three requests for that name. Changing the drawable archive path in this copy to `btvi_control.rpf` led to six title-side requests for that path and none for the original drawable path. With the original 26,464-byte nested archive copied intact, startup reached story scripts. This demonstrates manifest precedence and an alternate archive path. It does not prove a specific drawable was rendered or a new vehicle registered.

**Regression guard.** Directly listing the plugin's synthetic two-column sample as RPF_FILE caused startup to terminate after the archive requests. Never use plugin samples as engine archives. The run did not isolate which part of the archive failed.

## AM-08 · Candidate model definition

A separate definition renamed 413 local identifiers, kept 21 configurations and referenced the three renamed metadata companions. The plugin-side vehiclecontent image listed `btvi_pic_info` after the two stock definitions. The game did not recognize the new key. In a separate trial a VEHICLE_METADATA_FILE entry for `$(target)/btvi_catalog` in the story VFX change set produced no observed title-side request for the catalog. Startup reached story scripts. The experiment therefore did not test whether the engine would accept the definition itself. The vehicle registration phase and required container format remain open.

## AM-09 · Does a story group reach base vehicle initialization?

A local story manifest assigned separate stock RPF controls and separate metadata paths to three change sets. Each definition path appeared three times. The control in GROUP_DEFAULT appeared six times. Neither control in INIT_LEVEL_WITH_MAP_UNLOADED_PRE or INIT_LEVEL_WITH_MAP_UNLOADED appeared. None of the three catalog paths appeared. These groups belong to a different pack from the original core_vehicle and core_vehicle_nonrpf groups. Matching a group name alone did not reproduce core startup in this test.

A second run kept the original VFX entries and appended six lookup-only references under data/vehicles. The title requested the stock ptfxassetinfo.zmt control. No title path was logged for VEHICLE_METADATA_FILE with explicit .meta or .zmt, VEHICLE_VARIATION_FILE, STREAMING_FILE with .zmt or .zft, or MODEL_INDICES_FILE. The test did not supply files at the six paths. The trace covers host path requests only. A lookup served entirely within the engine would be invisible here.

Both runs reached story scripts. The stock donor remained a vehicle, the candidate remained unknown, and the spawn returned 2 with no entity. Further registration research needs evidence of a consumer for new vehicle definitions before another body-format trial.

## AM-10 · The merged model list can change native catalog answers

The launcher's file overlay delivered an external, same-size lights_and_vehicleinfo resource. A paired test added two definitions based on the same Picador record. One key already existed as a fragment in the stock pickup archive. The other existed only in the plugin. No menu aliases were added.

| Key | Stock catalog | With the merged resource only |
| --- | --- | --- |
| picador | Vehicle | Vehicle |
| picador_hi | Unknown | Vehicle |
| picador_mid | Unknown | Unknown |
| btvipic | Unknown | Unknown |

Vehicle means the engine returned true for all three model checks. The High control also returned vehicle kind 1 in Kerosene with all three tables supplied. An attempted High spawn ended in a crash before an entity could be verified. Keep this control read-only. Distinguish the model directory, the streaming resource and the assembled car in all future tests.

## AM-11 · Separate missing configuration from a failed spawn

The first High definition had no matching preset, configuration or variation. The next one had a matching preset, 21 configurations and 15 variations. Every configuration used the same ordered part list as its donor and reached the donor's chassis. The engine reported that the High model loaded, yet creation still terminated the session. A donor-only Kerosene run created a vehicle with the exact original Picador key. The spawn test itself therefore works for a stock car.

Check that the requested model key occupies the Base position of its own LOD set and that all three fragment keys resolve in native streaming. The High control failed the first check. The independent btvipic LOD test passed the first and failed the second. Neither should be presented as a verified new vehicle.

## AM-12 · Timing of loose ZFT registration

The private comparison used a separate copy of the same launcher, [VISE VFS 0.6.0](https://github.com/letilav0/VISE/tree/v0.6.0/plugins/vise-vfs), the same three renamed bodies and the same external metadata overlay. No original archive was edited. Keep the donor and new key distinct throughout the test.

| Immediate parent of the three ZFTs | Observation |
| --- | --- |
| `btvipic` | All three files were discovered. Registration appeared after the script bridge started. The engine rejected the candidate key. |
| `addon` | The three new streaming entries were registered before the launcher delivered lights_and_vehicleinfo. Both native samples reported btvipic in the catalog, valid and a vehicle. Picador also passed. |

[The upstream path test](https://github.com/letilav0/VISE/blob/v0.6.0/plugins/vise-vfs/src/stream_index.hpp#L290-L304) looks at the immediate parent directory. Use `mods/stream/btvipic/addon/`. Changing only the grandparent does not select early registration. The staging test checks the exact directory and three filenames.

Collect the VFS registration messages, the launcher's metadata delivery, native model queries, streaming result, Kerosene spawn result and GET_ENTITY_MODEL separately. Compare the current process ID with the loader log. Copied profile folders can contain logs from older runs.

## AM-13 · Confirmed additional Picador spawn

The early VFS run with the independent LOD and chassis overlay loaded the original and the new model. The next run used Kerosene's addon API to request the new key. The creation returned success, a nonzero handle and the requested model on that handle.

| Check | Measured result |
| --- | --- |
| Existing Picador | `0BF60E4074345147`, still recognized as a vehicle |
| Requested btvipic | `057143E075F87F7A`, recognized as a vehicle |
| Loose assets | Base, Mid and High all registered as new type-3 files |
| Kerosene | `spawn result=0 created=1` |
| GET_ENTITY_MODEL | `057143E075F87F7A matches_request=1 is_btvipic=1` |

This is a stock-body identity experiment using VISE VFS with Gimzzy. It does not show that the engine mounts plugin RPF files directly. The overlay supplies working copies of metadata, and the VFS registers three loose ZFT files. No menu alias, edited stock archive or replacement of Picador is required. Handling parity, damage, save persistence and importing arbitrary new meshes require separate tests.

## AM-14 · Resolve the placeholder and verify exit

The first successful spawn showed a coarse placeholder despite a valid entity key. A subsequent run used three separate ZMT companions for vehicleinfostr, hullinfo and handlinginfo. The cloned definition referenced the new flat stems while retaining the original handling ID. All six loose files were registered before the merged table load. The car showed detailed bodywork, bed, wheels, glass and interior. The experiment changed all three companion references together, so it does not isolate a single required file.

The player occupied the same handle returned by Kerosene. The player then exited via ordinary game input. Nine on-foot checks still found the same handle and key. This confirms short-term persistence only. See the [reproduction guide](https://github.com/Nazzgy/RPF-Loader-VI/blob/main/docs/Picador-trial.md).
