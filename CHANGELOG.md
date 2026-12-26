# Changelog

## [0.14.0](https://github.com/Nazzgy/Blender-Tools-VI/releases/tag/v0.14.0) · 2026-12-26

### Vehicle export and physics

- Export an authored vehicle from Blender without a source ZFT. The output contains three model files, four levels of detail and embedded textures. Game registration remains a separate step.
- Preview steering, suspension and tyre clearance on a four-wheel rig. Match the preview angle and travel to your handling settings.
- Optionally turn integrated right wheel meshes during export for models that use the same local wheel facing on both sides.
- Build an optional shared deformation grid and verify its cells, rigid panel bindings and joint anchors across the exported set.
- Fix independent sampler handles, joint storage, skeleton metadata counts and physics array headers. Preserve unrelated template data when replacing a skeleton.
- Re-export old development builds before testing. Damage, suspension response, paint and emergency lights remain experimental. The public Raptor sample still uses two paths and has not yet been tested in game.

## [0.13.1](https://github.com/Nazzgy/Blender-Tools-VI/releases/tag/v0.13.1) · 2026-12-22

### Vehicle rigging

- Generate an editable rig from 29 measured layouts across 11 vehicle types. Select a game folder or three unpacked reference ZFTs. Basic mode remains available without reference files.
- Set passenger markers separately from the driver. Choose exhaust outlets by physical side and select individual markers in the sidebar for positioning in Edit Mode.
- Keep the original parent chains and local rotation limits for selected joints. Toggle panel hinges, helpers and collision proxies without removing them from the export.
- Compare stock rigs with [the inventory tool](tools/vehicle_rig_audit.py). The [vehicle rig guide](docs/wiki/Vehicle-rig-generator.md) documents the 327-model audit, exceptions and checks.

### Fixes and checks

- Recognise numbered middle axles, inner wheels and narrow bicycle tyres in the importer.
- Write the chassis collision group first even when another mesh sorts before it. Check joint IDs, flags and rotation limits on ZFT readback.
- Refresh the Raptor Police sample instructions and omit the local scene filename from preview metadata. Both sample downloads use the same 17-bone teaching scene.

The generated rigs and public sample are experimental. See [known limitations](README.md#known-limitations) for damage, lighting, paint, rigging and file support.

## [0.12.3](https://github.com/Nazzgy/Blender-Tools-VI/releases/tag/v0.12.3)

- Write and verify a deformation record for every vertex to prevent stretching across moving panels. Re-export all four LODs from the original scene when upgrading from earlier builds.
- Added the prepared Raptor Police scene and complete sample archive to the release downloads.
