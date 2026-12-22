# Blender Tools VI research wiki

A working notebook for vehicle authors. Each page separates the bytes we read, what Blender demonstrated and what still needs an in-game experiment. Results refer to the local data set measured here. No PC compatibility claim follows from them.

| Question | Start here |
| --- | --- |
| What should I measure before fitting my own car? | [Choosing a donor](https://github.com/Nazzgy/Blender-Tools-VI/blob/main/docs/vehicle-reference.md) |
| What makes a model distinct from a recipe? | [Identity and registration](Identity-and-registration.md) |
| How are external RPF archives declared? | [Archive mounts](Archive-mounts.md) |
| Can we stage an unchanged car with a new key? | [Stock copy experiment](Stock-copy-experiment.md) |
| Did the spawned car actually use our mesh? | [Raptor geometry trial](Raptor-geometry.md) |
| How do bones, fragment groups and collision shapes relate? | [Fragment physics](Fragment-physics.md) |
| Which stock layouts can I use to build an editable rig? | [Vehicle rig generator](Vehicle-rig-generator.md) |
| Which moving parts have explicit limits? | [Joints and damage](Joints-and-damage.md) |
| Is hullinfo the same as the fragment collision? | [Hull grids](Hull-grids.md) |
| Which shader should I use for paint, glass, lights or trim? | [Vehicle shader guide](Vehicle-shaders.md) |
| Which surfaces and LODs should survive an import? | [Rendering and LODs](Rendering-and-LODs.md) |
| How do we check and extend these findings? | [Evidence and experiments](Evidence-and-experiments.md) |

## Reading a finding

- **Measured** means a named test or a binary field was checked against local GTA VI data.
- **Blender** means a result was observed in the editor or in background Blender.
- **Inference** means the data fits an explanation that still has alternatives.
- **Open** gives the next experiment and the observation that would distinguish those alternatives.

Counts are examples and regression baselines. Do not turn them into universal export requirements. A change passes the independent-vehicle test only when the original and the new vehicle can both be requested and distinguished in a clean session.

[Source code](https://github.com/Nazzgy/Blender-Tools-VI) · [Versioned research pages](https://github.com/Nazzgy/Blender-Tools-VI/tree/main/docs/wiki)
