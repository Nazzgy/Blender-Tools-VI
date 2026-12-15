# Hull grids

## HU-01 · A regular XY lattice inside hullinfo.zmt

**Measured.** The 143 individual `<vehicle>/hullinfo.zmt` resources contain a regular XY grid linked to a list of positions. The field positions below are relative to PSO records. They are not file offsets. Read them through the region table.

| PSO record or region | What to read | Check |
| --- | --- | --- |
| `0xA8AA3845` | Float step at +00, width and height at +08 and +0C, origin at +10 | Positive spacing and plausible dimensions |
| Region `0x14` | Signed 32-bit entries | Exactly width × height values. −1 marks an empty cell |
| `0xC33A3557` | XYZ floats at +00, stride 0x18 | Occupied cells reference these rows exactly once |
| `0x504D1013` | Three floats at +10, stride 0x30 | Separate direction-like data, tested for unit length |

For each occupied cell at zero-based linear position `i`, use the stored index to select a point. Its measured X and Y should agree with these expressions.

```text
column = i % width
row    = i // width
x      = origin.x + column * step
y      = origin.y + row    * step
```

| Example | Grid | Occupied cells | Spacing | Direction records |
| --- | --- | ---: | ---: | ---: |
| Picador | 12 × 32 | 316 | 0.164814 | 712 |
| Banshee | 14 × 32 | 366 | 0.156331 | 726 |
| Baller2 | 14 × 32 | 354 | 0.168871 | 708 |
| Wastelander | 5 × 12 | 56 | 0.649800 | 63 |

Across 48,700 occupied cells the largest XY error was below 0.000017 model units. All 93,450 direction records were unit length within 0.0001. A fixed grid height of 32 would work for 142 cars and fail on Wastelander.

**Inference.** The sampled grid is a distinct representation from [ZFT collision geometry](Fragment-physics.md). On Picador the index region contains 384 cells, with 68 empty cells. There are 55 fragment collision children. There is no demonstrated one-to-one mapping between them.

## HU-02 · Is the grid closer to the top or bottom of the collision?

**Measured.** For each XY sample the audit casts one ray upwards from below the High model and another downwards from above it. Only type 4 collision triangles participate. The comparison uses the first hit on each side and the absolute difference from the stored Z. Of 48,700 points, 48,573 had hits in each direction. Misses are excluded from medians. 26,677 lower hits and 158 upper hits were within 0.05 units.

| Model | Hits per side | Median lower error | Median upper error |
| --- | ---: | ---: | ---: |
| Picador | 316 | 0.0589 | 0.7191 |
| Banshee | 366 | 0.0545 | 0.7113 |
| Baller2 | 353 | 0.0266 | 1.1461 |
| Sultan | 331 | < 0.0001 | 0.8857 |
| Wastelander | 51 | 0.9222 | 0.6554 |

**Inference.** The median lower error was smaller on 142 of the 143 bodies. The grid appears related to the underside. Wastelander is a counterexample and only 109 of Picador's 316 samples were within 0.05 units of its lower hits. Directly copying the lowest Z of a collision mesh would not reproduce the stored grid reliably.

**Open.** The reader does not establish whether the game uses the grid for water, damage, another effect, or several systems. Compare against rendered underbody geometry and test a different coordinate frame for Wastelander. Do not copy the grid unchanged into a body with different dimensions solely because the bone names match.

[Reproduce HU-01](Evidence-and-experiments.md) · [Wiki home](Home.md)
