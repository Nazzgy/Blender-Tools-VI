# Choosing a vehicle shader

In **Object Mode**, select a mesh and open **N → Blender Tools VI → Vehicle Shaders**. Choose **Create** for a bare mesh or **Convert Copy** to keep an existing Principled node graph in a separate material. For a mesh with several materials, select the faces in **Edit Mode**, choose the material slot and click **Assign**.

**For a solid-colour door, start with Paint / opaque colour.** Set **Colour** to the paint colour and leave **Alpha** at 1. You can also use a colour texture. Choose **Body / two layers** when the vehicle template uses a layered finish on that panel.

## Preset guide

The names match the **Shader** menu in Blender Tools VI 0.12.3. Pick a preset for each surface. A single part, such as a headlight, can need several materials.

| Shader | When to use it | Setup tip |
| --- | --- | --- |
| **Paint / opaque colour** | Use for solid paint or an opaque colour texture on a body panel, bumper or mirror cap. | Start with a colour swatch or Base Color image. Keep Alpha unlinked at 1. |
| **Body / two layers** | Use for painted bodywork that follows the template's two-layer material setup. | Check the panel's Surface ID and layer 0 settings against the template. |
| **Trim / metal** | Use for opaque trim such as a chrome badge, brushed metal rim or plastic grille surround. | Set Metallic and Roughness for the finish. The preset leaves these values for you to set. |
| **Rubber / tyre** | Use for tyre sidewalls, tread and rubber seals. | Start with the dark, rough preview. Add a normal map for fine tread detail. |
| **Window glass** | Use for the windscreen, side windows and rear window. | Adjust tint and Alpha. A new material starts at 0.32 Alpha. |
| **Lens / transparent** | Use for a clear or tinted cover over a lamp or instrument. | Lower Alpha or supply an alpha channel. Give the glowing element behind the cover its own material. |
| **Cutout** | Use for hard-edged holes in an otherwise opaque surface, such as a perforated grille. | Supply a mask in the colour image's alpha channel. Use a transparent preset for a translucent cover. |
| **Lamps / displays** | Use for a glowing bulb, dashboard screen or illuminated instrument face. | Set Emission and Emission strength. Keep Alpha unlinked at 1. |
| **Emissive cutout** | Use for glowing shapes with transparent gaps, such as illuminated lettering on a flat card. | The colour image's alpha defines the silhouette. Emission defines which areas glow. |
| **Emissive bones** | Use for an emissive part whose template uses the animated-bones lighting effect. | Check the matching effect and the mesh's rigid bone. The preset creates no bones or animation. |
| **Reflector** | Use for a passive reflector such as a rear bumper insert that catches external light. | Match the layered surface settings. Choose Lamps / displays for a powered light source. |
| **Two-layer decal** | Use for a separate graphic or badge overlay on a layered surface. | Use alpha to shape the overlay. A stripe already painted into the panel texture can stay in the paint material. |
| **Two-layer cutout** | Use for a masked surface that also needs the template's layered material setup. | Match Surface ID and supply an alpha mask. Choose Cutout for a simple single-layer grille. |

**From material** is an automatic suggestion based on the current node graph, material name and preview tags. Check its choice, especially for layered surfaces, decals, reflectors and animated lights.

## Example — a rear light

Assign **Lens / transparent** to the tinted outer cover, **Lamps / displays** to the illuminated face behind it and **Reflector** to the passive strip below it. If the LED pattern has clear gaps cut out of a flat mesh, use **Emissive cutout** for that mesh. The emission preview shows a glowing surface. Brake and indicator behaviour still needs separate verification in game.

## Texture inputs

Under **Texture inputs**, click **+** or **Add Normal**, open the image and check **Colour space**. A flat colour or numeric value can replace an image. An unconnected Normal input exports a flat normal.

| Input | Single-layer slot | Layered slot | Image setup |
| --- | --- | --- | --- |
| Colour | `DiffuseTex` | `Lyr0DiffuseTex` | sRGB base colour. Use the image's alpha for opacity when needed. |
| Normal | `BumpTex` | `Lyr0NormalTex` | Non-Color tangent-space normal map. **Bumpiness** controls strength. |
| Surface | `SpecularTex` | `Lyr0MaterialATex` | Non-Color packed map. Red carries metallic and green carries roughness in this exporter. |
| Emission | `EmissiveTex` | — | sRGB glow colour for the three emissive presets. Set a constant **Emission strength**. |

- **Separate metallic and roughness files.** In the Shader Editor, load both as Non-Color images of the same dimensions. For each greyscale image, use **Separate Color → Red** to feed its scalar value into the corresponding Principled **Metallic** or **Roughness** socket. The exporter packs the two channels. For an ORM image with occlusion in red, roughness in green and metallic in blue, wire green to Roughness and blue to Metallic manually.
- **Opacity.** When adding a Colour image to a glass, transparent, decal or cutout material, the add-on connects the image alpha if the Alpha socket is free. If the image is fully opaque and you want a constant tint opacity, disconnect that link and set Alpha manually.
- **Layered materials.** The panel exposes layer 0 textures. The exporter writes **Surface ID** into the first vertex colour's alpha channel and **Layer 0 UV selector** into the shader settings. Match a known template before changing them. The preset alone does not build a second set of texture nodes.

## Before export

1. Check the faces in **Material Preview**. New Paint and Body materials start with a glossy preview. Paint, Trim and Rubber share the `standard_vehicle` effect, so the colour, metallic and roughness you supply matter. **Convert Copy** preserves the existing graph and its values.
2. Keep **Principled BSDF** connected directly to **Material Output**. Use one UV set per material. Each image dimension must be a power of two, up to 4096 pixels. Bake procedural inputs and rotated mappings first.
3. In **Vehicle Export**, run **Check Inputs**. If it reports a missing effect, check the named ZFT in the template. Confirm that the template supports the chosen preset at that LOD.
4. Run **Export Vehicle** to compile the textures. Inspect the **VI Export** report in Blender's Text Editor for each material's effect, source images and embedded maps.

These are authoring recommendations. Blender's preview approximates the game materials. For measured behaviour and remaining uncertainties, see [Rendering and LODs](Rendering-and-LODs.md).

[Vehicle export guide](../../README.md#vehicle-shaders-and-vehicle-export) · [Wiki home](Home.md)
