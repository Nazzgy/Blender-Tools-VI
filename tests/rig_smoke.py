"""Factory Blender. Arguments after -- are game root, template folder, template ID and optional Biff virtual output."""

from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import bpy
import numpy as np
from mathutils import Matrix, Vector, Quaternion

sys.path.insert(0, str(Path.cwd()))
import blender_tools_vi as addon
from blender_tools_vi import archive, vehicle_writer as wr, rig_layouts as layouts, rig_ui, lods
from blender_tools_vi.geometry import Resource
from blender_tools_vi.profiles import joaat
from tools.fragment_physics import limits, inspect


def verify(cfg, src):
    arm = cfg.armature
    setup = rig_ui.capture(cfg)
    assert setup.joints[setup.ids["chassis_dummy"]].parent == 0
    rows = src.skeleton(src.ptr(24))
    stock_names = {row[0] for row in rows}
    visible = {b.name for b in arm.data.bones if any(c.is_visible for c in b.collections)}
    important = set(
        "chassis_dummy chassis bodyshell wheel_lr chassis_lowlod wheel_lf fuel_tank wheel_rr engine seat_dside_f wheel_lr_drive overheat dashglow exhaust wheel_lf_drive wheel_rf steeringwheel".split()
    )
    assert (stock_names & important) <= visible
    assert all(
        (k in visible)
        for k in stock_names
        if layouts.SEAT.fullmatch(k) or k in ("exhaust_2", "exhaust_3", "exhaust_4")
    )
    assert not ({"camber_lf", "exhaust_pipe_break", "door_dside_f", "seat_base_lf_mover"} & visible)
    if arm["vi_reference"] == "bison1800":
        assert visible == important | {"seat_pside_f", "seat_dside_r", "seat_pside_r", "exhaust_2"}
    raw = src.ptr(src.ptr(src.ptr(24) + 24) + 40)
    expected = {}
    for i, (name, parent, t, q, s) in enumerate(rows):
        local = Matrix.LocRotScale(Vector(t), Quaternion((q[3], *q[:3])), Vector(s))
        world = expected[rows[parent][0]] @ local if parent >= 0 else local
        expected[name] = world
        if name in setup.ids:
            j = setup.joints[setup.ids[name]]
            assert j.parent == (-1 if parent < 0 else setup.ids[rows[parent][0]])
            # Blender reconstructs local roll when leaving Edit Mode. Near -Y
            # (infernus2 rear camber) measure angular error separately from pivot drift.
            np.testing.assert_allclose(j.world[:3, 3], world.translation, atol=2e-5, err_msg=name)
            assert max(np.linalg.norm(j.world[:3, :3] - np.array(world)[:3, :3], axis=0)) < 0.0002, name
            assert src.u(raw + i * 80 + 28) == joaat(name)
    native = limits(src, src.ptr(24), {joaat(n): n for n in expected})
    for x in native["rotation"]:
        name = x["name"]
        if name not in setup.ids:
            continue
        j = setup.joints[setup.ids[name]]
        np.testing.assert_allclose(j.limits, x["low"] + x["high"], atol=1e-5)
        bone = arm.pose.bones[name]
        axis = int(np.argmax(np.subtract(x["high"], x["low"])))
        sign = 1 if x["high"][axis] > 0 else -1
        limit = x["high" if sign > 0 else "low"][axis]
        if abs(limit) >= 3:
            continue
        bone.rotation_mode = "XYZ"
        bone.rotation_euler[axis] = limit + sign * 0.05
        bpy.context.view_layer.update()
        delta = bone.bone.matrix_local.inverted() @ bone.matrix
        np.testing.assert_allclose(delta, Matrix.Rotation(limit, 4, "XYZ"[axis]), atol=2e-5, err_msg=name)
        bone.rotation_euler[axis] = 0
        bpy.context.view_layer.update()
    for name in ("steeringwheel", "handlebars", "wheel_turn_lf"):
        if name not in setup.ids:
            continue
        bone = arm.pose.bones[name]
        # Exercise a local turn without assuming a steering ratio or a suspension solver.
        bone.rotation_mode = "XYZ"
        axis = "Y" if name == "steeringwheel" else "Z"
        bone.rotation_euler["XYZ".index(axis)] = 0.15
        bpy.context.view_layer.update()
        # Pose matrices are in armature space. Restore the scene export offset first.
        native_pose = Matrix.Translation(cfg.offset) @ arm.matrix_world @ bone.matrix
        np.testing.assert_allclose(
            native_pose, expected[name] @ Matrix.Rotation(0.15, 4, axis), atol=0.0002, err_msg=name
        )
        bone.rotation_euler["XYZ".index(axis)] = 0
        bpy.context.view_layer.update()
    wheels = set(setup.ids) & layouts.WHEELS
    assert wheels == {c.bone for c in setup.shapes if c.kind == 8}
    assert wheels == set(src.wheel_bounds({joaat(k): k for k in wheels}))
    for c in setup.shapes:
        if c.kind == 8:
            np.testing.assert_allclose(c.world[:3, 3], expected[c.bone].translation, atol=1e-5)
    return setup


def test(game, folder, stem, fixture=None):
    cfg = bpy.context.scene.btvi_export
    assert bpy.ops.btvi.shader(convert=False, preset="STANDARD") == {"FINISHED"}
    cube = bpy.context.object
    for level in ("high", "mid", "low", "base"):
        group = bpy.data.collections.new(level)
        bpy.context.scene.collection.children.link(group)
        group.objects.link(bpy.data.objects.new(level, cube.data.copy()))
        setattr(cfg, level, group)
    cfg.source, cfg.template_id, cfg.stem = folder, stem, "rigtest"
    cfg.offset = (0, 0, -0.8)
    lib = archive.library(Path(game))
    for name, layout in layouts.LAYOUTS.items():
        print("Testing", name, flush=True)
        args = dict(game=game, family=layout.family, reference=name)
        assert bpy.ops.btvi.new_rig(**args) == {"FINISHED"}
        src = Resource(*lib.read(layout.archive, name + "_hi", "zft"))
        setup = verify(cfg, src)
        if name == "bison1800":
            # Move only the selected marker. Captured transforms must survive all three files.
            arm = cfg.armature
            moved = {"seat_pside_r": (0.03, -0.05, 0.07), "exhaust_2": (0.06, 0.02, -0.03)}
            for key, delta in moved.items():
                assert bpy.ops.btvi.edit_marker(bone=key) == {"FINISHED"}
                assert [b.name for b in bpy.context.selected_editable_bones] == [key]
                arm.data.edit_bones.active.translate(Vector(delta))
            bpy.ops.object.mode_set(mode="OBJECT")
            edited = rig_ui.capture(cfg)
            for j in edited.joints:
                before = setup.joints[setup.ids[j.name]]
                np.testing.assert_allclose(
                    j.world[:3, 3], before.world[:3, 3] + moved.get(j.name, np.zeros(3)), atol=2e-5
                )
            setup = edited
        target = next(
            (
                k
                for k in (
                    "door_dside_r",
                    "door_dside_f",
                    "wheel_lm1",
                    "handlebars",
                    "steeringwheel",
                    "wheel_lr",
                )
                if k in setup.ids
            ),
            "bodyshell",
        )
        for level in ("high", "mid", "low", "base"):
            getattr(cfg, level).objects[0].btvi_joint = target
        with tempfile.TemporaryDirectory() as output:
            # The exporter owns creation of a fresh destination.
            output = Path(output) / "export"
            cfg.output = str(output)
            assert bpy.ops.btvi.export_vehicle() == {"FINISHED"}
            for suffix, levels in wr.BODIES:
                r = wr.read_resource((Path(output) / (cfg.stem + suffix)).read_bytes())
                setup.verify(r)
                assert not inspect(r)["observations"]
                for i in range(len(levels)):
                    for _, (_, _, streams) in r.parts(r.ptr(24), i):
                        assert np.all(streams[20][:, 0] == setup.ids[target])
                if name == "biff" and suffix == "_hi.zft" and fixture:
                    with Path(fixture).open("xb") as f:
                        f.write(r.data[: r.end])
    # Check the alternative input route without keeping any extracted resources.
    with tempfile.TemporaryDirectory() as loose:
        loc = layouts.LAYOUTS["bison1800"].archive
        for suffix, _ in wr.BODIES:
            filename = "bison1800" + suffix
            data, end = lib.read(loc, filename[:-4], "zft")
            (Path(loose) / filename).write_bytes(wr.resource_bytes(data[:end], data[end:], 0x1F00))
        stock = layouts.generate(loose, "bison1800")
        assert "door_dside_r" in stock.ids
        try:
            layouts.generate(loose, "bison1800", seats=5)
        except ValueError as exc:
            assert "Seat count" in str(exc)
        else:
            raise AssertionError("Invented an extra seat")
    assert bpy.ops.btvi.new_rig(
        game=game,
        family="PICKUP",
        reference="bison1800",
        rear_doors=False,
        bonnet=False,
        seats=2,
        wheel_span=3.7,
        track_width=1.82,
    ) == {"FINISHED"}
    rig = rig_ui.capture(cfg)
    assert "door_dside_r" not in rig.ids and "bonnet" not in rig.ids and "seat_pside_r" not in rig.ids
    assert "door_dside_f" in rig.ids and "seat_pside_f" in rig.ids
    assert bpy.ops.btvi.new_rig(
        game=game, family="PICKUP", reference="bison1800", passengers=0, exhaust_side="LEFT"
    ) == {"FINISHED"}
    reduced = rig_ui.capture(cfg)
    assert {"seat_dside_f", "exhaust", "exhaust_pipe_break"} <= reduced.ids.keys()
    assert not {"seat_pside_f", "seat_dside_r", "exhaust_2", "exhaust_pipe_break_1"} & reduced.ids.keys()
    right = layouts.generate(game, "bison1800", exhaust_side="RIGHT")
    assert "exhaust" not in right.ids and "exhaust_2" in right.ids
    assert right.joints[right.ids["exhaust_2"]].world[0, 3] > 0
    assert {"exhaust", "exhaust_2", "exhaust_3", "exhaust_4"} <= layouts.generate(
        game, "windsor2", exhaust_side="BOTH"
    ).ids.keys()
    assert (
        abs(
            rig.joints[rig.ids["wheel_rf"]].world[0, 3]
            - rig.joints[rig.ids["wheel_lf"]].world[0, 3]
            - 1.82
        )
        < 1e-4
    )
    assert (
        abs(
            rig.joints[rig.ids["wheel_lf"]].world[1, 3]
            - rig.joints[rig.ids["wheel_lr"]].world[1, 3]
            - 3.7
        )
        < 1e-4
    )
    # Import the actual truck and check each mounted tyre against its generated disc.
    truck = layouts.generate(game, "biff")
    mounts = {c.bone for c in truck.shapes if c.kind == 8}
    assert len(mounts) == 10
    session = SimpleNamespace(
        stack=[layouts.LAYOUTS["biff"].archive],
        root=Path(game),
        term="",
        rows=[SimpleNamespace(path="biff_hi.zft")],
    )
    car = lods.load(bpy.context, session, SimpleNamespace(index=0, config_index=0))
    for level in ("High", "Mid", "Low", "Base"):
        col = next(c for c in car.children if c["lod"] == level)
        tyres = [ob.parent_bone for ob in col.objects if ob.name.startswith("tyre_")]
        assert len(tyres) == 10 and set(tyres) == mounts, (level, tyres)
    print(
        "PASS", len(layouts.LAYOUTS), "rig presets, poses, native exports, custom layout and Biff wheels"
    )


addon.register()
try:
    test(*sys.argv[sys.argv.index("--") + 1 :])
finally:
    addon.unregister()
