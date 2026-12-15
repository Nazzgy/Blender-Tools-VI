# Evidence and experiments

The wiki lives in `docs/wiki` on the same branch as the reader. Changes to a measurement should land beside the relevant test or analysis tool. A wiki observation is not automatically an export rule.

## Reproduce the local measurements

From the repository root in PowerShell, set the path to your own installation. Use an absolute Blender executable path if needed. The scripts use Blender's bundled Python and NumPy. They do not launch the game, load an existing scene, fetch an external name list or modify archives. Each output path must be new.

```powershell
$env:BTVI_TEST_GAME = "D:\Game"
python -m unittest discover -s tests
python tools/build.py
blender -b --factory-startup --python-exit-code 1 --python tools/vehicle_reference.py -- --all-cars --out .local/car-donors.json --csv .local/car-donors.csv
blender -b --factory-startup --python-exit-code 1 --python tools/fragment_physics.py -- --all-cars --out .local/fragment-physics.json
$env:BTVI_PHYSICS_REPORT = (Resolve-Path .local/fragment-physics.json).Path
python -m unittest discover -s tests -p test_wiki.py
```

Replace `--all-cars` with `--models picador banshee baller2` for a smaller geometry sample. A limited run still reads the shared vehicle lists. It cannot confirm the statistics for 143 cars. Only set `BTVI_PHYSICS_REPORT` for a full report. The optional test checks the published hull rows, mass examples and material counts against that file.

| Finding | Where to look | What could falsify it |
| --- | --- | --- |
| [ID-01 to ID-04](Identity-and-registration.md) | Donor JSON, `overview`, `models[].refs` and `recipes` | Unmatched hashes, a differing ordered recipe or an unresolved mount |
| [RD-01 to RD-04](Rendering-and-LODs.md) | Donor JSON, `models[].levels`, [packaged tests](../../tests/smoke.py) | An additional occupied slot, an invalid weight or a change to the threshold lookup |
| [PH-01 to PH-05](Fragment-physics.md) | Physics JSON, `cars.picador._hi.groups[37]` and `children[45].bound.material_records` | Dangling links, a frame error, out-of-range polygon indices or a changed shape digest |
| [JT-01 and JT-02](Joints-and-damage.md) | Physics JSON, `cars.picador._hi.joints` | A new axis, a version-specific range or a translation record |
| [DM-01 and DM-02](Joints-and-damage.md) | Compare `cars.banshee._hi` with `cars.banshee.base` | A different relationship between summed child scalars and the aggregate |
| [HU-01 and HU-02](Hull-grids.md) | Physics JSON, `hulls.picador.surface_test` and `hulls.wastelander` | Non-bijective grid indices, large residuals, or lower and upper errors becoming indistinguishable |

### What the counters mean

One vehicle contributes three body fragments. A fragment may contain more than one visual level. The physics audit visits every fragment separately. Do not compare a total across 429 files to a total for 143 High files without stating the denominator.

The `observations` counter in the physics summary records structural mismatches. Missing keys mean zero observed mismatches for the checked rows. An empty counter does not prove that the interpretation of a damage field is correct. The angle test and the texture tests use a specific Picador fixture and may require review if a future data layout changes.

## Next experiments, in order

1. **Collision overlay.** Draw the driver door, window, mirror and wheel separately in a disposable scene. Compare transformed points against the visible body in front, side and top view. Rotate the hinge and measure drift. Preserve both the source transform and the editor transform.
2. **Surface identity.** Compare the observed eight-byte records with a named registry. A glass-like correlation is insufficient to identify an exact material or assign its effect.
3. **Damage controls.** Use Banshee as a case where Base differs and Picador as a control. Test one variable at a time only after a reversible writer exists. An edited preview alone cannot settle runtime precedence.
4. **Independent registration.** Follow the [proof plan](../vehicle-reference.md#proof-required-before-a-test-in-game-button). Do not advertise a new vehicle until the original and a distinct test model can coexist.

## Recording a new finding

Use a permanent short ID and state a question. Give the input class, sample size, coordinate frame, field type and offset base. Link to a reproducible check, one positive example and a counterexample if known. State the implication for an artist, the limits of the observation and the next discriminating test. When a claim changes, retain the previous interpretation as superseded and explain the evidence that changed it.

Keep extracted files, full reports, texture pages, local paths and game binaries out of version control. The repository holds reader code, synthetic tests and aggregate observations.

[Wiki home](Home.md)
