"""Prepare the public Raptor study for two-path vehicle export in Blender 4.5.

Run with Blender Tools VI enabled, or specify the directory containing the
unpacked extension package as the final argument. No template data is read.
"""

from pathlib import Path
import sys
import json
import importlib
import bpy
import numpy as np
from mathutils import Vector

LEVELS = ("High", "Mid", "Low", "Base")
GUIDE = """Raptor Police  /  Blender Tools VI 0.14.0

1. Enable Blender Tools VI. In the 3D Viewport press N and open Blender Tools VI.
2. Keep Build without a template and Export authored rig and collision enabled.
   The scene supplies all four levels, the skeleton and collision shapes.
   No template files are required.
3. Set New folder to a fresh destination.
   Choose an existing parent and type a new final folder name, e.g. RaptorOut.
4. Click Check Inputs, then Export Vehicle. The export can take a few minutes.

The exporter writes fordraptor_hi.zft, fordraptor_mid.zft and fordraptor.zft
with embedded textures. Read VI Export fordraptor in the Text Editor for details.
Keep the supplied Vehicle ID, four LODs, origin offset and rig settings.
The collision collection is hidden for editing convenience. It still exports.
The authored rig and collision are experimental. In-game status · not yet tested.
No game files, archive editing, spawning or vehicle registration are included.
"""


def extension(args):
    if len(args) == 3:
        sys.path.insert(0, str(Path(args[2]).resolve()))
        module = importlib.import_module("blender_tools_vi")
        module.register()
        return module
    enabled = [
        a.module for a in bpy.context.preferences.addons if a.module.split(".")[-1] == "blender_tools_vi"
    ]
    if len(enabled) != 1:
        raise RuntimeError("Enable Blender Tools VI before running this script")
    return importlib.import_module(enabled[0])


def prepare_rig(cfg, rig, rig_ui):
    # Use the sample's actual hinges and wheel centres. Keep the 11 moving bones.
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bones = rig.data.edit_bones
        assert len(bones) == 12
        root = bones["chassis"]
        root.tail += -Vector(cfg.offset) - root.head
        root.head = -Vector(cfg.offset)

        def joint(label, pos):
            b = bones.new(label)
            b.parent = root
            b.head = pos
            b.tail = Vector(pos) + Vector((0, 0.16, 0))
            b.use_deform = True

        joint("bodyshell", root.head.copy())
        for side, x in [("dside", -0.46), ("pside", 0.46)]:
            joint("seat_" + side + "_f", (x, 0.21, 1.02))
            joint("seat_" + side + "_r", (x, -0.73, 1.05))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    assert len(rig.data.bones) == 17
    cfg.armature = rig
    col = rig_ui.group(cfg, bpy.context)
    col.name = "Raptor collision"
    for k in ("wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr"):
        radius = 0.47768 if k == "wheel_lf" else 0.477
        rig_ui.shape(
            col, "DISC", "VI_" + k, k, rig.data.bones[k].head_local, (0.22333, radius, radius), 22
        )

    def box(k, bone, lo, hi, mass):
        centre = (Vector(lo) + Vector(hi)) * 0.5
        half = (Vector(hi) - Vector(lo)) * 0.5
        return rig_ui.shape(col, "BOX", "VI_" + k, bone, centre, half, mass)

    box("body", "chassis", (-0.668, -3.06, 0.34), (0.668, 2.77, 0.81), 1120)
    box("cabin", "bodyshell", (-0.81, -1.13, 0.77), (0.81, 0.66, 2.01), 470)
    box("nose", "chassis", (-0.96, 2.42, 0.51), (0.96, 2.85, 1.25), 110)
    box("engine", "chassis", (-0.66, 1.18, 0.72), (0.66, 2.50, 1.28), 320)
    box("bonnet", "bonnet", (-0.95, 1.37, 1.20), (0.95, 2.78, 1.46), 32)
    box("windscreen", "bodyshell", (-0.807, 0.62, 0.9), (0.807, 1.31, 1.67), 35)
    box("boot", "boot", (-0.93, -3.14, 0.80), (0.93, -3.02, 1.43), 44)
    box("bumper", "chassis", (-0.99, -3.165, 0.46), (0.99, -2.87, 0.81), 47)
    box("bed", "chassis", (-0.658, -3.035, 0.74), (0.658, -1.11, 0.817), 76)
    box("upper", "chassis", (-1.00, 1.30, 1.066), (1.00, 2.77, 1.23), 55)
    box("rambar", "chassis", (-0.38, 2.82, 0.655), (0.38, 3.012, 1.17), 28)
    box("roofbar", "bodyshell", (-0.68, 0.125, 2.0), (0.68, 0.39, 2.103), 13)
    for side, x in [("dside", -1), ("pside", 1)]:
        a, b = sorted((x * 0.84, x * 1.04))
        box("bed_" + side, "chassis", (a, -3.125, 1.02), (b, -1.15, 1.44), 38)
        a, b = sorted((x * 0.65, x * 1.04))
        box("bed_end_" + side, "chassis", (a, -3.125, 0.575), (b, -2.405, 1.065), 19)
        box("bed_start_" + side, "chassis", (a, -1.345, 0.645), (b, -1.15, 1.065), 10)
        box("well_" + side, "chassis", (a, -2.43, 0.994), (b, -1.32, 1.055), 8)
        a, b = sorted((x * 0.80, x * 0.985))
        for letter, start, stop in [("f", -0.01, 1.135), ("r", -1.11, -0.012)]:
            k = "door_" + side + "_" + letter
            box(k, k, (a, start, 0.54), (b, stop, 1.89), 43)

    for group in (cfg.high, cfg.mid, cfg.low, cfg.base):
        for obj in group.objects:
            if obj["part"] == "chassis":
                obj.vertex_groups["chassis"].name = "bodyshell"
                obj["part"] = "bodyshell"
            obj.btvi_joint = obj["part"]
            assert obj.btvi_joint in rig.data.bones
    cfg.authored = True
    bpy.context.view_layer.update()
    setup = rig_ui.capture(cfg)
    assert len(setup.shapes) == 28
    for a, c in zip(setup.boxes, setup.shapes):
        if c.kind == 8:
            for b, s in zip(setup.boxes, setup.shapes):
                if s.kind == 3:
                    assert np.any(a[0] > b[1]) or np.any(a[1] < b[0]), (c.name, s.name)
    bpy.context.view_layer.layer_collection.children[col.name].hide_viewport = True


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    src, dest = map(Path, args[:2])
    if not bpy.app.background or dest.exists() or dest.suffix != ".blend":
        raise RuntimeError("Use background Blender and a new destination .blend file")
    addon = extension(args)
    bpy.ops.wm.open_mainfile(filepath=str(src.resolve()), load_ui=True)
    sc = bpy.context.scene
    cfg = sc.btvi_export
    cfg.template_free = True
    cfg.stem = "fordraptor"
    cfg.template_id = ""
    cfg.source = cfg.output = ""
    cfg.prefix = "Raptor"
    cfg.mid_limit = 1024
    cfg.base_limit = 512
    cfg.offset = (0, 0, -0.93)
    for level in LEVELS:
        setattr(cfg, level.lower(), bpy.data.collections["Raptor | " + level])
    assert len(bpy.data.materials) == 104
    sp = addon.shader_ui.sp
    for mat in bpy.data.materials:
        mat.btvi_surface.preset = "EMISSION" if mat.name.startswith("LED | roof") else sp.suggest(mat)
    sp.principled(bpy.data.materials["glass.006 | Windows"]).inputs["Alpha"].default_value = 0.32
    sp.principled(bpy.data.materials["glass.006"]).inputs["Alpha"].default_value = 0.48
    rig = bpy.data.objects["Raptor | Rig"]
    prepare_rig(cfg, rig, addon.shader_ui.rig_ui)
    inventory = bpy.data.texts["Material study.json"]
    report = json.loads(inventory.as_string())
    for mat in bpy.data.materials:
        role = mat.btvi_surface.preset
        _, effect, bucket = sp.PRESETS[role]
        report[mat.name].update(preset=role, effect=effect, bucket=bucket)
    inventory.clear()
    inventory.write(json.dumps(report, indent=2))
    inventory.cursor_set(0)
    note = bpy.data.texts["START HERE"]
    credit = note.as_string().split("\n\n")[0]
    note.clear()
    note.write(
        GUIDE
        + "\n"
        + credit
        + "\nExport configuration, seats, rigid bindings and collision shapes added by Nazzgy / Blender Tools VI.\n"
    )
    note.cursor_set(0)
    for screen in bpy.data.screens:
        for a in screen.areas:
            for s in a.spaces:
                if s.type == "FILE_BROWSER" and s.params:
                    s.params.directory = b"//" + b"./" * (len(s.params.directory) // 2)
                    s.params.directory = b"//"
            if a.type == "TEXT_EDITOR":
                a.spaces.active.text = note
                a.spaces.active.top = 0
            if a.type == "VIEW_3D" and screen.name in ("Layout", "Shading"):
                s = a.spaces.active
                s.shading.type = "MATERIAL"
                s.overlay.show_overlays = False
                s.show_region_ui = True
                s.region_3d.view_location = (0, -0.08, 1.14)
                s.region_3d.view_distance = 8.6
                s.region_3d.view_rotation = Vector((7, -6, -3.3)).to_track_quat("-Z", "Y")
    bpy.ops.object.select_all(action="DESELECT")
    bonnet = next(
        o
        for o in cfg.high.objects
        if o["part"] == "bonnet" and "POLICE | Black White Livery" in o.data.materials
    )
    bonnet.active_material_index = bonnet.data.materials.find("POLICE | Black White Livery")
    bpy.context.view_layer.objects.active = bonnet
    bonnet.select_set(True)
    assert all(im.packed_file for im in bpy.data.images)
    assert not bpy.data.libraries and not sc.btvi_export.source and not sc.btvi_export.output
    dest.parent.mkdir(parents=True, exist_ok=True)
    measurements = json.loads((src.parent / "measurements.json").read_text(encoding="utf8"))
    measurements["pivots_m"] = {b.name: list(b.head_local) for b in rig.data.bones}
    measurements["export"] = {
        "template_id": cfg.template_id,
        "template_free": cfg.template_free,
        "vehicle_id": cfg.stem,
        "offset_m": [0, 0, -0.93],
        "bones": len(rig.data.bones),
        "shapes": len(cfg.bounds.objects),
    }
    for label, content in [
        ("measurements.json", json.dumps(measurements, indent=2)),
        ("materials.json", inventory.as_string()),
        ("CREDITS.txt", note.as_string().split("\n\n")[-1]),
    ]:
        path = dest.parent / label
        if not path.exists():
            path.write_text(content, encoding="utf8")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest.resolve()), compress=True, relative_remap=False)
    if len(args) == 3:
        addon.unregister()


if __name__ == "__main__":
    main()
