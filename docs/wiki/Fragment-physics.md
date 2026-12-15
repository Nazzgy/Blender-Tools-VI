# Fragment physics

**Question.** How does an editor find the shape that belongs to a moving part? Follow the group, the child record and the composite bound. Selecting by render mesh number, a similar name or a single 16-bit tag can give the wrong shape.

Offsets are hexadecimal relative to the **decoded** object. This page covers 143 car bodies in one local data set. The layout candidates come from [fragment research](https://github.com/holdmysocks/SixNG/blob/e78164c64b51d4f181111f82b998549ff60f6aae/crates/sixng-core/src/fragphys.rs) and [bound research](https://github.com/holdmysocks/SixNG/blob/e78164c64b51d4f181111f82b998549ff60f6aae/crates/sixng-core/src/bounds.rs). The [reader](../../tools/fragment_physics.py) independently checks them using local game data in Blender.

## PH-01 · Following a door through three index spaces

**Measured on Picador High.** All indices start at zero.

```mermaid
flowchart LR
    A["Bone 39 · door_droop_dside_f"] --> B["Bone 40 · door_dside_f"]
    A --> C["Group 8"]
    B --> D["Group 37"]
    C --> E["Child 16 · box"]
    D --> F["Child 45 · geometry"]
    D --> G["Group 38 · mirror_l"]
    D --> H["Group 39 · window_lf"]
    F --> I["Bound 45 · 51 vertices · 94 triangles"]
    H --> J["Child 47 · 18 vertices · 16 triangles"]
```

Group 37 owns the half-open record range [45, 46). Groups 38 and 39 have separate records. The group linking the door to its auxiliary pivot has a small box. Merging this whole chain into one collider would erase these distinctions.

| Object | Field | Measured interpretation |
| --- | --- | --- |
| Fragment | +10, +18 | Archetype pointer and main drawable pointer |
| Fragment | +20, +28 | Start of groups and child records |
| Fragment | +34, +36 | Group and child counts, unsigned 16-bit |
| Group, stride 70 | +08, +10 | Bone-name hash and bone index |
| Group | +14, +16, +18 | First direct subgroup, parent group, direct subgroup count |
| Group | +1A, +1C | First child record and exclusive end. +1E and +20 repeat the end in this sample |
| Child, stride 50 | +10, +2C | Local offset and mass-like scalar |
| Child | +30, +48, +4A | Bound pointer, owning group index, composite child index |
| Archetype | +20 | Root bound, observed type 6 |
| Composite | +70, +78, +98 | Child pointer array, transform array, count |
| Bound | +10, +20, +2C, +30 | Type byte, maximum XYZ, margin, minimum XYZ |

In all 429 body fragments each live child linked back to a group that covered its row. The direct bound pointer agreed with the composite array lookup. All 23,934 rows had a live index. The reader distinguishes `0xffff` from a live index, although this sample contained no spare rows.

## PH-02 · Where the shape goes

**Measured.** The accumulated rest-bone matrix applied to the child's local offset predicted the stored composite translation within 0.001 model units for every checked row. Translation starts at +30 of each 64-byte transform. The fourth lane can contain unrelated values. Do not treat it as an ordinary homogeneous coordinate.

**Measured.** The child quaternion at +00 is stored in XYZW order. Multiplying the bone's rest basis by its local quaternion matrix matched the three stored basis columns within 0.0001 per element across 23,934 rows. There were 25 High child rotations with absolute W below 0.99999, so testing identity rotations alone would miss meaningful cases.

**Authoring consequence.** Keep child coordinates local. Transform them once into the appropriate bone frame. Check for double translation after parenting and for swapped quaternion components.

## PH-03 · What the bounds contain

The High column counts each car once. The second counts High, Mid and Base separately.

| Type | 143 High fragments | 429 fragments | Picador High |
| --- | ---: | ---: | ---: |
| 3 · box | 546 | 1,638 | 3 |
| 4 · geometry | 6,281 | 18,843 | 44 |
| 8 · disc | 1,151 | 3,453 | 8 |
| Total | 7,978 | 23,934 | 55 |

Picador has 47 groups. The chassis owns six child records. Its three boxes map to `chassis_dummy` and the two front door auxiliary pivots. The eight discs cover four wheels and four brake discs. Do not identify a wheel by shape type alone.

For a type 4 record the audit reads a polygon pointer at +88, XYZ scale at +90, local centre at +A0, a signed 16-bit vertex array at +B0 and two 32-bit counts at +D0 and +D4. Decode each axis with `coordinate = centre + integer × scale`. Byte 3 of each 16-byte polygon was zero. Its three 16-bit indices start at +04 and use the lower 15 bits. Preserve the top bit for later work.

**Measured.** The 143 High bodies yielded 333,719 collision triangles. Across all three fragments the reader checked 1,001,157 triangle records. Every referenced index was in range. No decoded vertex fell outside its local bounding box at tolerance 0.0001. Every type 4 child in this sample had a material index array at +118, with indices below the slot count at +120. Picador's door uses two slots, with 71 and 23 triangles. Slot indices alone do not identify surface behaviour.

## PH-04 · Which data can be shared?

**Measured.** For each car, the audited bound fields, local vertex and polygon data, position scale, centres, child origins and rotations matched across all three files. In all 6,281 High geometry records we could also read the assignment bytes and the table at +F0 using an eight-byte stride. Their digests matched their counterparts in Mid and Base. The audit does not hash the entire bound.

**Inference.** One shared geometry preview is reasonable when the corresponding records have matched. Keep tuning and mass per fragment. [The Banshee counterexample](Joints-and-damage.md) explains why.

**Open.** Check how detached pieces behave in the game. A rest-pose match cannot answer that question.

## PH-05 · What a collision material slot tells us

**Measured.** The High sample contains 48 distinct eight-byte material records. The table counts a record once per type 4 child that lists it. It does not count triangles or individual cars. Bytes are in file order. The first two bytes form the little-endian value shown separately.

| Record | First u16 | Children | Examples |
| --- | --- | ---: | --- |
| `5630000000000000` | `3056` | 3,114 | Chassis, doors and bonnet |
| `416f000000000000` | `6F41` | 1,153 | Chassis, steering wheel and doors |
| `4f36008400000000` | `364F` | 830 | Left front window 138 times, right front window 138 times |
| `cc5d008400000000` | `5DCC` | 155 | Windscreen 137 times, rear windscreen five times |

Picador's left and right doors share the first two records with identical triangle counts of 71 and 23. Its front windscreen uses the fourth record. Both front side windows and the rear screen use the third.

**Inference.** The last two records are plausible glass-related categories. They are not exclusive to those groups. For example, five chassis children also list the third record. Neither a bone name nor a slot number alone proves the physical surface type. Preserve the full eight bytes and the triangle-to-slot mapping separately from render materials.

**Open.** Determine whether the shared fourth byte `84` describes a property of the surface or a separate flag. Check a known surface registry and test one material change at a time before assigning editable labels.

[Reproduce these measurements](Evidence-and-experiments.md) · [Wiki home](Home.md)
