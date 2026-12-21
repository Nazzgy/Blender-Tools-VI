"""Make an editable Raptor material study. Run in Blender 4.5 background mode."""
import bpy
import sys
import json
import shutil
from pathlib import Path


def family(name):
    key = name.lower()
    if any(word in key for word in ("light", "headlamp", "led |", "emis", "siren", "lasluces", "deng.")):
        return "Lighting"
    if key.startswith("police |"):
        return "Body paint"
    if key.startswith("glass.") or "instrument glass" in key:
        return "Glass"
    if "tyrewall" in key:
        return "Tire"
    if "wheel |" in key or "discbrake" in key:
        return "Wheel"
    if "leather" in key:
        return "Leather"
    if "carpet" in key or key.startswith(("stitch", "st.", "st ")):
        return "Textile"
    if "dashboard" in key:
        return "Dashboard"
    if key.startswith(("crome", "chrome", "metal.", "screw.", "rivet.")):
        return "Metal"
    if "rubber" in key or key.startswith(("goma", "dinghyblack", "teker")):
        return "Rubber"
    if key.startswith(("screen", "cockpit |", "cf54", "console.", "coban", "genesis")):
        return "Instruments"
    if key.startswith(("b55.", "blackish", "11black", "930_plastics", "grill", "base.", "undercarriage")):
        return "Trim"
    return "Detail"


# Artist preview values, independent of game material identifiers.
PRESETS = {
    "Body paint": (0.18, 0.29, 0.86, 0.095),
    "Tire": (0, 0.72, 0, 0.3),
    "Wheel": (0.91, 0.32, 0.18, 0.15),
    "Leather": (0, 0.52, 0.05, 0.35),
    "Textile": (0, 0.83, 0, 0.4),
    "Dashboard": (0, 0.56, 0.04, 0.32),
    "Metal": (0.94, 0.24, 0.08, 0.15),
    "Rubber": (0, 0.65, 0, 0.4),
    "Trim": (0.03, 0.46, 0.08, 0.28),
    "Instruments": (0.04, 0.32, 0.23, 0.19),
}

# Linear tint for untextured trim whose source vertex colour is white.
# Keep the vertex attribute connected to preserve local colour variation.
TINTS = {
    "b55.001": (0.023, 0.027, 0.032),
    "blackish.001": (0.012, 0.015, 0.019),
    "dinghyblack.012": (0.015, 0.018, 0.022),
    "teker.014": (0.023, 0.025, 0.030),
    "bw00a.002": (0.065, 0.070, 0.080),
    "screw.001": (0.18, 0.19, 0.21),
    "magnetic_mic.001": (0.018, 0.022, 0.026),
}


def tune(mat):
    kind = family(mat.name)
    tree = mat.node_tree
    bs = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    if kind == "Lighting":
        return kind
    bs.label = "VI | " + kind
    mat["vi_preview_surface"] = kind
    color = bs.inputs["Base Color"]
    if mat.name in TINTS and color.is_linked and color.links[0].from_node.type == 'VERTEX_COLOR':
        source = color.links[0].from_socket
        tint = tree.nodes.new("ShaderNodeMixRGB")
        tint.label = "VI | Trim tint"
        tint.blend_type = 'MULTIPLY'
        tint.location = (bs.location.x-240, bs.location.y)
        source.node.location.x = min(source.node.location.x, tint.location.x-240)
        tint.inputs[0].default_value = 1.0
        tint.inputs[2].default_value = (*TINTS[mat.name], 1)
        tree.links.new(source, tint.inputs[1])
        tree.links.new(tint.outputs[0], color)
        mat.diffuse_color = (*TINTS[mat.name], 1)
    if kind in PRESETS:
        for name, value in zip(("Metallic", "Roughness", "Coat Weight", "Coat Roughness"), PRESETS[kind]):
            slot = bs.inputs[name]
            if not slot.is_linked:
                slot.default_value = value
    if kind == "Glass":
        bs.inputs["IOR"].default_value = 1.46
        bs.inputs["Roughness"].default_value = 0.04
    if kind in ("Trim", "Rubber", "Leather", "Textile", "Dashboard"):
        bs.inputs["Specular IOR Level"].default_value = 0.32
    if kind == "Textile":
        bs.inputs["Sheen Weight"].default_value = 0.14
    for node in tree.nodes:
        if node.type != 'NORMAL_MAP' or not node.inputs['Color'].is_linked:
            continue
        tex = node.inputs['Color'].links[0].from_node
        if tex.type != 'TEX_IMAGE':
            continue
        vector = tex.inputs['Vector']
        if vector.is_linked and vector.links[0].from_node.type == 'UVMAP':
            node.uv_map = vector.links[0].from_node.uv_map
        if not node.inputs["Strength"].is_linked:
            node.inputs["Strength"].default_value = {
                "Tire": 0.9, "Leather": 0.5, "Dashboard": 0.45, "Textile": 0.65
            }.get(kind, 0.75)
    return kind


def main():
    source, output = map(Path, sys.argv[sys.argv.index("--")+1:])
    if not bpy.app.background or output.exists() or output.suffix != ".blend":
        raise RuntimeError("Run in background with a new .blend output path")
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve(strict=True)), load_ui=False)
    levels = [bpy.data.collections["Raptor | " + lod] for lod in ("High", "Mid", "Low", "Base")]
    meshes = [o for c in levels for o in c.objects if o.type == 'MESH']
    # Preserve the shared material on emergency lenses. Tune a separate window copy.
    glass = bpy.data.materials['glass.006']
    window = glass.copy()
    window.name = "glass.006 | Windows"
    for obj in meshes:
        if obj["source_group"].startswith(("door_", "window_", "windscreen")):
            for slot in obj.material_slots:
                if slot.material == glass:
                    slot.material = window
    mats = {m for obj in meshes for m in obj.data.materials if m}
    report = {}
    for mat in sorted(mats, key=lambda x: x.name):
        kind = "Lens unchanged" if mat == glass else tune(mat)
        report[mat.name] = {"surface": kind, "normal_uv": [n.uv_map for n in mat.node_tree.nodes
                            if n.type == 'NORMAL_MAP'], "images": sorted({n.image.name for n in mat.node_tree.nodes
                            if n.type == 'TEX_IMAGE' and n.image})}
    for obj in meshes:
        for mat in obj.data.materials:
            for uv in report[mat.name]["normal_uv"]:
                if uv and not obj.data.uv_layers.get(uv):
                    raise ValueError(f"{obj.name} lacks {uv} for {mat.name}")
    output.parent.mkdir(exist_ok=True, parents=True)
    if output.parent.resolve() != source.parent.resolve():
        # Save As normally points relative images back to the old sample folder.
        # Keep packed images and their editable copies together after relocation.
        for image in bpy.data.images:
            if not image.packed_file:
                continue
            relative = image.filepath.replace(chr(92), "/")
            if not relative.startswith("//Textures/") or len(relative.split("/")) != 4:
                raise ValueError(f"Unexpected texture path: {relative}")
            target = output.parent / relative[2:]
            target.parent.mkdir(exist_ok=True)
            if target.exists():
                if target.read_bytes() != image.packed_file.data:
                    raise ValueError(f"Different texture already exists: {target}")
            else:
                target.write_bytes(image.packed_file.data)
        for name in ("CREDITS.txt", "measurements.json"):
            target = output.parent / name
            if not target.exists():
                shutil.copyfile(source.parent / name, target)
            elif target.read_bytes() != (source.parent / name).read_bytes():
                raise ValueError(f"Different sample data already exists: {target}")
    bpy.data.texts.new("Material study.json").write(json.dumps(report, indent=2))
    for screen in bpy.data.screens:
        for area in screen.areas:
            for editor in area.spaces:
                # File Browser history can expose local paths even with packed textures.
                if editor.type == 'FILE_BROWSER' and editor.params:
                    editor.params.directory = b"//" + b"./" * (len(editor.params.directory) // 2)
                    editor.params.directory = b"//"
            if area.type == 'VIEW_3D' and screen.name in {'Layout', 'Shading'}:
                area.spaces.active.shading.type = 'MATERIAL'
    bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()), compress=True, relative_remap=False)
    print(f"Checked {len(meshes)} meshes and {len(report)} materials across four levels.")


if __name__ == "__main__":
    main()
