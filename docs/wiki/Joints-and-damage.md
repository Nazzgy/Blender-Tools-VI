# Joints and damage

## JT-01 · Picador has six rotation records

**Measured.** The main drawable's +90 pointer leads to a table with a rotation count at +28 and records through +30. Translation uses +38 and +40. Each 0x30-byte record carries two XYZ vectors at +00 and +10 and a bone-name hash at +20. The numbers below are the stored extrema converted from radians to degrees, rounded for readability. All other components are zero on these six rows.

| Bone | Local component | Minimum | Maximum |
| --- | --- | ---: | ---: |
| bonnet | X | 0° | 72° |
| boot | X | −90° | 0° |
| door_dside_f | Z | −72° | 0° |
| door_pside_f | Z | 0° | 72° |
| door_droop_dside_f | X | 0° | 5° |
| door_droop_pside_f | X | 0° | 5° |

**Blender.** The [pose regression](../../tests/smoke.py) exercised the driver door at −0.3 radian. It checked the opposite side and restoration of the rest pose. No constraint was applied to the user's scene. This verifies the rig on that example, not the in-game interpretation of the end stops.

## JT-02 · Why a generic left-door constraint is unsafe

**Measured.** The 143 High bodies have 1,064 rotation records. Across 429 files all 3,192 rotation hashes resolved to bones. The recorded limits matched across all three fragments of each car. No translation entries were observed in the inspected table. This does not imply that the game never translates seats or windows through other systems.

140 High bodies have an exact `door_dside_f` entry. Of these, 121 have a rounded Z range of −72° to 0°. Windsor2 and Outlaw have positive Z travel. Infernus2 uses X from −60° to 0°. Preserve axis, sign, rest frame and parent chain. The auxiliary joint must not be merged into the panel pivot.

**Open.** Test the authored rotations against observed maximum travel for a conventional door, a reversed door and an upward-opening door. Record the bone-local matrix and the rendered panel's direction separately.

## DM-01 · Mass is not a safe copy between files

**Measured.** The float at archetype +4C matches the sum of child +2C values across 429 files within relative tolerance 0.00001 or absolute tolerance 0.0001. Multiplying it by the +5C value produced approximately one within 0.00001. These observations support the mass and inverse-mass interpretation. They do not establish the vehicle's handling mass in kilograms.

| Car | High | Mid | Base |
| --- | ---: | ---: | ---: |
| Picador | 8379.543 | 8379.543 | 8379.543 |
| Banshee | 8942.479 | 8942.479 | 1565.000 |
| Baller2 | 14950.704 | 14950.704 | 14950.704 |
| Sultan | 8452.644 | 8452.644 | 1404.804 |
| Bandito | 4645.735 | 4645.735 | 960.000 |

The same 18 cars show Base differences in the measured aggregate mass, centre, group records and child mass values. Banshee's bonnet changes from 118.345 to 25, the left front wheel from 38.106 to 5 and the driver door from 33.632 to 24.331. See `summary.differing_base` in the [audit output](Evidence-and-experiments.md).

**Authoring consequence.** Preserve all source fragments and their individual tuning. Do not copy the High fragment wholesale into Base, normalise the totals or derive handling from this number.

## DM-02 · Preserve opaque fields before assigning names

**Measured.** The reader retains the first eight bytes and the 72 bytes beginning at +28 for every group as raw hex. The first eight bytes are zero in all 7,589 High groups. The Base sample has 241 nonzero records. Bison4 differs in other data even though these eight bytes stay zero. One flag cannot explain the full change.

**Open.** Treat the 36 possible half-float slots as hypotheses. Compare corresponding door, window and wheel groups across builds and model variants before labelling any slot as damage, strength or break force. A slot can be named only once a change to that value predicts a repeatable, isolated response. The reader does not write these records.

[Fragment physics](Fragment-physics.md) · [Wiki home](Home.md)
