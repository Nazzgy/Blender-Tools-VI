# Identity and registration

## ID-01 · The vehicle list is not a unique-key table

**Measured.** The PSIN resource `packs.rpf/packs/base/data/vehicles/vehicle_metadata.rpf/vehiclecontent.zmt` contains a `Priority_1` array of 329 JOAAT values. Its 327 unique values match the vehicle names recovered from the separate metadata entries. BMX and Sungrazer each occur twice. The named content list also recovered a vehicle whose individual record had a printable byte adjacent to its name.

**How to check.** Run the [donor audit](https://github.com/Nazzgy/Blender-Tools-VI/blob/main/tools/vehicle_reference.py) and compare `overview.priority_items`, `priority_distinct`, `unmatched_priorities` and `unmatched_names`. The current parser checks the last PSIN region on the measured layout. Revalidate it when that layout changes.

**Authoring consequence.** Preserve list order and repetitions. The model name, metadata path and model key are separate identities. Picador's JOAAT is `59E0FBF3`. Its model key is `0BF60E4074345147`. The typed archive entry for `picador/vehicleinfo` is keyed by `CE631C0FE7D5D6E7`. A global search-and-replace of one hash cannot update all three.

## ID-02 · Separate and merged records agree on specific fields

**Measured.** The same archive contains `lights_and_vehicleinfo.zmt`. Its structure `0x78814510`, member `0x9629979A`, contains all 327 model keys. The multiset of 3,879 recipe signatures matches the per-vehicle files, including repeated signatures. A signature compares the model key reached through the preset, handling hash, recipe ID, paint and the ordered part hashes. Other fields were not compared.

The field IDs match case-sensitive hashes of `modelName` (+8), `txdName` (+40), `handlingId` (+172) and `gameName` (+176). All 327 handling IDs resolve to HandlingName in data/vehiclehandling. Every configuration joins a preset through +16 and its 64-bit model key. Only 3,723 of 3,879 configuration handling hashes match the model stem. Filtering by handling alone therefore loses 156 associations. Preserve a valid handling link when naming a copy. Verify the target model by the preset key, independently of its handling.

**Open.** Runtime precedence is unknown. A controlled future test should vary one harmless visible field in one representation at a time in an isolated test package. Record which value survives a cold reload. Never infer registration from a successful file conversion.

## ID-03 · Resolving a recipe does not assemble every part

**Measured.** Picador configuration 14 has ID `75514302`. Its 154 distinct part references resolve to seven local and 147 shared records. Configuration 20 leaves `CA5AB4B4` unresolved by that same lookup. Across 2,053 car recipes, 337 have at least one such gap. This counts lookup gaps, not broken vehicles.

**Open.** Check the remaining IDs against additional namespaces, the light records and alternate part sets. Track a reference through slot, element, attachment bone and selected geometry before treating the selection as complete.

## ID-04 · A mount, an entry and a spawn are different observations

**Measured.** The `core_vehicle` XML in `common.rpf` (entry `CF77D2A1AB6A84B1`) lists 52 persistent mounts, all resolved locally. Among them are the vehicle metadata, shared parts, wheels and body archives. Nothing in that observation demonstrates that adding one archive entry makes a new model spawnable.

**Open.** Require a distinct model key, lookup and a side-by-side spawn with the original before claiming add-on support. A second paint recipe under the same key fails that test.

For external context see [vehicle metadata research](https://kerosene.gg/research/vehicles/vehicle-metadata/) and [spawning existing models](https://kerosene.gg/research/vehicles/spawning/). The counts above were measured locally.

[Wiki home](Home.md)
