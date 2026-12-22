"""Run in factory Blender, optionally with a local unpacked template folder and ID."""

import sys
import tempfile
import json
from pathlib import Path
import bpy
import numpy as np

sys.path.insert(0, str(Path.cwd()))
import blender_tools_vi as addon
from blender_tools_vi import shader_plan as sp, vehicle_writer as wr, textures


def test():
    obj = bpy.context.object
    assert bpy.ops.btvi.shader(convert=False, preset="STANDARD") == {"FINISHED"}
    first = obj.active_material
    assert first.btvi_surface.preset == "STANDARD"
    assert bpy.ops.btvi.shader(convert=True, preset="EMISSION") == {"FINISHED"}
    mat = obj.active_material
    assert mat != first and first.btvi_surface.preset == "STANDARD"
    assert mat.btvi_surface.preset == "EMISSION"
    b = sp.principled(mat)
    b.inputs["Emission Strength"].default_value = 2.75
    b.inputs["Emission Color"].default_value = (1, 0, 0, 1)
    assert bpy.ops.btvi.map(socket="Base Color") == {"FINISHED"}
    node = b.inputs["Base Color"].links[0].from_node
    image = bpy.data.images.new("Unsaved colour", width=16, height=16, alpha=True)
    pixels = np.empty((16, 16, 4), "f")
    pixels[:] = [1, 0, 0, 1]
    image.pixels.foreach_set(pixels.ravel())
    node.image = image
    plan = sp.plan(mat, obj.data)
    pool = sp.ImagePool("example", 1024)
    spec = plan.compile(pool)
    assert spec[0] == 0x5A693BBE and spec[3][sp.joaat("emissivemultiplier")] == (2.75,)
    pixels[:] = [0, 1, 0, 1]
    image.pixels.foreach_set(pixels.ravel())
    edited = sp.ImagePool("example", 1024)
    b.inputs["Emission Strength"].default_value = 3.5
    spec2 = sp.plan(mat, obj.data).compile(edited)
    assert spec2[2][0xC8E8C282] != spec[2][0xC8E8C282]
    assert spec2[2][0x8E0D63EE] == spec[2][0x8E0D63EE]
    assert spec2[3][sp.joaat("emissivemultiplier")] == (3.5,)
    mat.btvi_surface.preset = "AUTO"
    assert sp.suggest(mat) == "EMISSION"
    if "--" not in sys.argv:
        return
    folder, stem = sys.argv[sys.argv.index("--") + 1 :]
    high = wr.read_resource((Path(folder) / (stem + "_hi.zft")).read_bytes())
    specs = []
    for role in sp.PRESETS:
        mat.btvi_surface.preset = role
        b.inputs["Emission Strength"].default_value = 3.5 if role in sp.EMISSION else 0
        mat.btvi_surface.override_fresnel = True
        mat.btvi_surface.fresnel = 0.25
        specs.append(sp.plan(mat, obj.data).compile(edited))
    positions = np.zeros((1, 3, 20))
    positions[0, :, :3] = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    positions[0, :, 3:6] = [0, 0, 1]
    positions[0, :, 6:8] = [[0, 0], [12, 0], [0, 1]]
    for suffix, levels in wr.BODIES:
        groups = [{(i, 2): [positions] for i in range(len(specs))} for level in levels]
        template = (Path(folder) / (stem + suffix)).read_bytes()
        blob, checks = wr.build(template, high, specs, edited.encoded, groups)
        r = wr.read_resource(blob)
        assert wr.verify(r, specs, edited.encoded, groups, checks) == len(levels) * len(specs)
        # A wrong secondary owner can leave the entire rest mesh looking correct.
        first_list = r.ptr(r.ptr(24) + 80)
        first_model = r.ptr(r.ptr(first_list))
        geom = r.ptr(r.ptr(first_model + 8))
        broken = wr.read_resource(bytearray(blob))
        wr.deformation_records(broken, geom)[1, 0] ^= 1
        try:
            wr.verify(broken, specs, edited.encoded, groups, checks)
        except ValueError as exc:
            assert "Deformation owner" in str(exc)
        else:
            raise AssertionError("Mismatched vertex and deformation owners passed validation")
        d = r.ptr(r.ptr(r.ptr(24) + 16) + 8)
        texkey = spec2[2][0xC8E8C282]
        j = sorted(edited.encoded, key=sp.joaat).index(texkey)
        tex = r.ptr(r.ptr(d + 48) + 8 * j)
        off = r.ptr(tex + 24, True)
        w, h, fmt, mips, raw = edited.encoded[texkey]
        # A small image can start inside the shared mip tail.
        levels, _ = textures.layout(w, h, fmt, 1, mips, 0)
        _, _, x, y, unit, ox, oy, n, start = levels[0]
        tile = textures.untile(r.data[off + start : off + start + n], x, y, unit, 1, ox, oy)
        rgb = textures.blocks.decode(tile.reshape(-1, 8), fmt)[0, 0, :3]
        assert list(rgb) == [0, 255, 0], rgb
        bad = bytearray(blob)
        bad[off + 16] ^= 1
        try:
            wr.verify_dictionary(wr.read_resource(bad), edited.encoded)
        except ValueError:
            pass
        else:
            raise AssertionError("Corrupt payload passed validation")
    print("All presets passed in three vehicle templates")
    # Archive assembly belongs outside Blender. Only require and emit the three models.
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "inputs", Path(tmp) / "outputs"
        src.mkdir()
        for suffix, _ in wr.BODIES:
            (src / (stem + suffix)).write_bytes((Path(folder) / (stem + suffix)).read_bytes())
        cfg = bpy.context.scene.btvi_export
        cfg.template_id = stem
        cfg.source, cfg.stem, cfg.output = str(src), "fordraptor", str(dst)
        mat.btvi_surface.preset = "STANDARD"
        b.inputs["Emission Strength"].default_value = 0
        for level in ("high", "mid", "low", "base"):
            group = bpy.data.collections.new(level)
            bpy.context.scene.collection.children.link(group)
            mesh = obj.data.copy()
            mesh.materials.clear()
            mesh.materials.append(mat)
            group.objects.link(bpy.data.objects.new(level, mesh))
            setattr(cfg, level, group)
        assert bpy.ops.btvi.export_vehicle(validate_only=True) == {"FINISHED"}
        assert not dst.exists()
        assert bpy.ops.btvi.export_vehicle() == {"FINISHED"}
        assert {file.name for file in dst.iterdir()} == {cfg.stem + s for s, _ in wr.BODIES}
        report = json.loads(bpy.data.texts["VI Export " + cfg.stem].as_string())
        for suffix, _ in wr.BODIES:
            dest = cfg.stem + suffix
            result = wr.read_resource((dst / dest).read_bytes())
            wr.identity(result, dest[:-4])
            if stem != cfg.stem:
                assert (stem + suffix[:-4] + ".#ft").encode() not in result.data[: result.end]
            assert all(key.startswith(cfg.stem + "_") for key in report["textures"][dest])
        assert len(report["files"]) == 3 and sum(report["levels"].values()) == 48
        # Build a new rig in the empty scene. No imported bone or shape records.
        from tools.fragment_physics import inspect

        cfg.offset = (0, 0, -0.8)
        assert bpy.ops.btvi.new_rig(wheelbase=3.7, track=1.8, radius=0.45) == {"FINISHED"}
        arm = cfg.armature
        assert len(cfg.bounds.objects) == 7
        assert set(arm.data.bones.keys()) == set(
            "chassis_dummy chassis bodyshell wheel_lr chassis_lowlod wheel_lf fuel_tank wheel_rr engine "
            "seat_dside_f wheel_lr_drive overheat dashglow exhaust wheel_lf_drive wheel_rf steeringwheel seat_pside_f".split()
        )
        from blender_tools_vi.rig_ui import capture

        setup = capture(cfg)
        for box, shape in zip(setup.boxes, setup.shapes):
            if shape.kind == 8:
                for other, body in zip(setup.boxes, setup.shapes):
                    if body.kind == 3:
                        assert np.any(box[0] > other[1]) or np.any(box[1] < other[0])
        bpy.ops.object.mode_set(mode="EDIT")
        bone = arm.data.edit_bones.new("rack")
        bone.head = (0.12, 0.6, 1.4)
        bone.tail = (0.24, 0.72, 1.5)
        bone.parent = arm.data.edit_bones["bodyshell"]
        bpy.ops.object.mode_set(mode="OBJECT")
        assert bpy.ops.btvi.new_shape(kind="BOX") == {"FINISHED"}
        shape = bpy.context.object
        shape.btvi_joint = "rack"
        shape.location = (0.22, 0.7, 1.65)
        shape.scale = (0.7, 0.3, 0.2)
        shape.rotation_euler.z = 0.4
        shape.btvi_mass = 12
        for level in ("high", "mid", "low", "base"):
            getattr(cfg, level).objects[0].btvi_joint = "rack"
        stage = Path(tmp) / "scratch"
        cfg.output = str(stage)
        assert bpy.ops.btvi.export_vehicle() == {"FINISHED"}
        for suffix, levels in wr.BODIES:
            result = wr.read_resource((stage / (cfg.stem + suffix)).read_bytes())
            native = result.skeleton(result.ptr(24))
            assert len(native) == 19
            ids = {b[0]: i for i, b in enumerate(native)}
            assert native[ids["rack"]][1] == ids["bodyshell"]
            phys = inspect(result)
            assert not phys["observations"] and len(phys["children"]) == 8
            (rack,) = [c for c in phys["children"] if c["name"] == "rack"]
            assert abs(rack["mass"] - 12) < 0.00001
            np.testing.assert_allclose(rack["world_origin"], [0.22, 0.7, 0.85], atol=0.00001)
            for i in range(len(levels)):
                for shader, (v, t, streams) in result.parts(result.ptr(24), i):
                    assert np.all(streams[20][:, 0] == ids["rack"])
        assert bpy.ops.btvi.new_rig(passengers=3, exhaust_side="BOTH") == {"FINISHED"}
        both = capture(cfg)
        assert {"seat_dside_r", "seat_pside_r", "exhaust", "exhaust_2"} <= both.ids.keys()
        assert (
            both.joints[both.ids["exhaust"]].world[0, 3]
            < 0
            < both.joints[both.ids["exhaust_2"]].world[0, 3]
        )
        assert bpy.ops.btvi.new_rig(passengers=1, exhaust_side="RIGHT") == {"FINISHED"}
        right = capture(cfg)
        assert right.joints[right.ids["exhaust"]].world[0, 3] > 0 and "exhaust_2" not in right.ids
        assert bpy.ops.btvi.new_rig(passengers=0, exhaust_side="NONE") == {"FINISHED"}
        assert not {"seat_pside_f", "exhaust"} & capture(cfg).ids.keys()
        print("PASS: new armature, edited rest pose, rotated collider, all four LODs")


addon.register()
try:
    test()
finally:
    addon.unregister()
print("PASS: shader editor, live pixels, material copy and emission strength")
