# Stock copy experiment

**Status in 0.9.0.** Offline packaging and a class registry simulation passed for Picador. The game has not loaded this candidate. No loader, runtime registration or spawn is part of the export.

## SC-01 · Isolate the identity change

1. Scan the local game folder. Import `picador_hi.zft` with configuration 14.
2. In **Model Inspector** select **Prepare Stock Copy** under the imported vehicle. Use a new stem such as `btvipic` and an empty directory outside the installation.
3. Keep the two outputs together. The `.o6veh` is an experimental stock-body pack. The `.btvi-clone.json` is the verification report. The pack contains original game resources. Keep it private.
4. Compare the report with the donor before any runtime experiment. Read `registry_trial`, `metadata_plan`, `planned_lod_order` and `bodies`. A successful dry run still has `installed=false` and `spawned=false`.

The button intentionally re-reads the decoded stock body data. Mesh changes in Blender are excluded. This isolates loading and registration from geometry conversion. The test does not bake configuration 14 onto the car. Wheels and other fitted parts must follow the selected vehicle recipe. The pack does not contain a separate Batch drawable.

| Value | Donor | Candidate |
| --- | --- | --- |
| Stem | `picador` | `btvipic` |
| 64-bit model key | `0BF60E4074345147` | `057143E075F87F7A` |
| 32-bit JOAAT | `59E0FBF3` | `CABBE3F9` |
| Class | `cars_pickup` | `cars_pickup` |

## SC-02 · What the offline check proves

**Measured.** The pickup registry is the non-resource PSIN entry with key `77DFEA8304EA6A34` in the pickup archive. The extension resolves its stem as `vehicles_cars_pickup` and reports type `zmt`. Other readers may display a PSIN suffix. It is separate from the individual car fragments.

The simulated copy adds a vehicle record (type `06B510A2`) and a fragment archetype (`35113883`) to the root's reference list. The copied LOD set (`A73568B2`) references the candidate High, Mid and Base keys. The simulation changes the root reference count from 2,507 to 2,509. Those are references to multiple record types, not vehicle counts. Both names resolve independently after serialisation and checksum validation. Existing block payloads are compared with the source, allowing only the two root count fields to change in the original records.

The donor's three decoded ZFT payloads and page flags are preserved. The package manifest uses donor entry names for lookup. The new name and each suffix give the intended target entry names. The in-memory PSIN is discarded and is not installed or bundled as a replacement.

**Measured across 143 cars.** All 16 class registries resolved the checked bodies with the order High, Mid, Base. The metadata dependency list in `E59AA857/42A27F04` resolved to the three paths below for every checked car. Each dependency contains one occurrence of its donor model key. The report plans corresponding candidate paths without modifying those resources.

| Donor dependency | Current JOAAT | Planned JOAAT |
| --- | --- | --- |
| `picador/vehicleinfostr` | `3876EA1F` | `484D7133` |
| `picador/hullinfo` | `4DFFB7D6` | `D4A24177` |
| `picador/handlinginfo` | `80CDBB3A` | `EC523180` |

**Open.** The game still needs a working mount and model registration, independent metadata references, the correct handling and part associations and a tested loading path. The simulation does not establish that the game will accept the new resources.

## SC-03 · What to require from a mod menu

- Verify that the runtime supports additional assets and metadata. A spawn menu may only request existing models. Check that the loader actually registers a new model key.
- Confirm that the original donor is not redirected. The reviewed installer has a donor redirect setting that defaults to enabled. This setting lives outside the vehicle pack. Do not rely on the pack alone to protect the donor.
- Request the donor and candidate separately by their full keys. Read back the actual entity keys. Two identical cars with the same returned key are a failed test. Verify which fragment each key resolved to, since both bodies intentionally have the same bytes.
- Apply the same recipe using its parts and paint, not only an ordinal. Compare wheel and tyre selection, door travel, occupants, lights, glass and collision. Repeat after streaming out and back and after a cold launch.
- Use repeated runs with the same route, input, weather and load to compare acceleration, braking and steering against donor-to-donor variation. A visually identical model alone cannot prove handling parity.
- Verify rollback in an isolated offline session before touching personal saves. The candidate must disappear after removal and the donor must still load.

## Sources

The [Python staging code](../../blender_tools_vi/stock_clone.py) reads local files without calling another program. The candidate container and field layout were checked against the public [OpenSix pack and installer code](https://github.com/mybugga/OpenSix/blob/d2c87dcc3768c18d158501aa0ba6ef2baee0d870/src/OpenSix.Core/Formats/Gta6/Port/Gta6VehiclePort.cs), [class registry](https://github.com/mybugga/OpenSix/blob/d2c87dcc3768c18d158501aa0ba6ef2baee0d870/src/OpenSix.Core/Formats/Gta6/Port/Gta6VehicleRegistry.cs) and [metadata handling](https://github.com/mybugga/OpenSix/blob/d2c87dcc3768c18d158501aa0ba6ef2baee0d870/src/OpenSix.Core/Formats/Gta6/Port/Gta6VehicleMetadata.cs). Compatibility with a particular release is untested. See also [identity and registration](Identity-and-registration.md).

[Wiki home](Home.md)
