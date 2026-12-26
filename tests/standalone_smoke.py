"""Run with factory Blender and no game installation or source ZFTs."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path.cwd()))
import blender_tools_vi as addon
from blender_tools_vi import vehicle_export as ve, vehicle_writer as wr


def test():
    scene = bpy.context.scene
    cfg = scene.btvi_export
    cube = bpy.context.object
    cube.data.materials.clear()
    assert bpy.ops.btvi.shader(convert=False, preset="STANDARD") == {"FINISHED"}
    for level in ("high", "mid", "low", "base"):
        col = bpy.data.collections.new(level)
        scene.collection.children.link(col)
        col.objects.link(cube.copy())
        setattr(cfg, level, col)
    cfg.stem = "author_test"
    cfg.offset = (0, 0, -0.5)
    assert bpy.ops.btvi.new_rig(family="BASIC") == {"FINISHED"}
    cfg.template_free = True
    with TemporaryDirectory() as temp:
        dst = Path(temp) / "export"
        cfg.output = str(dst)
        # A stale saved path must never be opened, even when it is invalid.
        cfg.source = str(Path(temp) / "missing")
        cfg.template_id = "INVALID"
        cfg.authored = False
        try:
            ve.paths(cfg)
        except ValueError as exc:
            assert "authored" in str(exc)
        else:
            raise AssertionError("Missing rig silently fell back to a source file")
        cfg.authored = True
        # A collision object can follow a panel during posing. Its exported
        # transform must still agree with the rest mesh and rest skeleton.
        arm = cfg.armature
        proxy = next(o for o in cfg.bounds.objects if o.btvi_joint == "chassis")
        proxy.btvi_collision_surface = "BODY"
        rest = proxy.matrix_world.copy()
        proxy.parent = arm
        proxy.parent_type = "BONE"
        proxy.parent_bone = "chassis"
        root = arm.data.bones["chassis"]
        proxy.matrix_parent_inverse = (root.matrix_local @ Matrix.Translation((0, root.length, 0))).inverted()
        proxy.matrix_world = rest
        arm.pose.bones["chassis"].location.z = 0.3
        bpy.context.view_layer.update()
        posed = proxy.matrix_world.copy()
        assert (posed.translation - rest.translation).length > 0.29
        with patch.object(wr.archive, "library", side_effect=AssertionError("Archive access")), patch.object(
            wr, "build", side_effect=AssertionError("Template fallback")
        ):
            assert bpy.ops.btvi.export_vehicle(validate_only=True) == {"FINISHED"}
            assert not dst.exists()
            assert bpy.ops.btvi.export_vehicle() == {"FINISHED"}
        report = json.loads(bpy.data.texts["VI Export author_test"].as_string())
        assert report["template_free"] and len(report["levels"]) == 4
        assert set(report["levels"].values()) == {12}
        assert set(report["files"]) == {p.name for p in dst.iterdir()} == {
            "author_test" + suffix for suffix, _ in wr.BODIES
        }
        assert all(report["textures"].values()) and report["collision"]
        assert arm.data.pose_position == "POSE" and proxy.matrix_world == posed
        blob = wr.read_resource((dst / "author_test.zft").read_bytes())
        index = next(i for i, shape in enumerate(report["collision"]) if shape["name"] == proxy.name)
        assert report["collision"][index]["surface_id"] == 0x3056
        for filename in report["files"]:
            fragment = wr.read_resource((dst / filename).read_bytes())
            bound = fragment.ptr(fragment.ptr(40) + 80 * index + 48)
            assert fragment.u(bound + 76) == 0x3056
        transforms = blob.ptr(blob.ptr(blob.ptr(16) + 32) + 120)
        z = blob.u(transforms + index * 64 + 56, "f")
        assert abs(z - rest.translation.z - cfg.offset.z) < 1e-5, (z, rest.translation.z)
        assert "Offline" in cfg.message
        print("PASS: Blender exported all four LODs without source files or a game installation")
        # Exercise the optional cage with the same posed armature and invalid source.
        dst = Path(temp) / "grid"
        cfg.output = str(dst)
        cfg.damage_grid = True
        cfg.check_wheel_travel = True
        with patch.object(wr.archive, "library", side_effect=AssertionError("Archive access")), patch.object(
            wr, "build", side_effect=AssertionError("Template fallback")
        ):
            assert bpy.ops.btvi.export_vehicle(validate_only=True) == {"FINISHED"}
            assert not dst.exists()
            assert "nodes" in cfg.physics_summary and "wheel_lf" in cfg.physics_summary
            assert "Travel" in cfg.physics_summary
            assert bpy.ops.btvi.export_vehicle() == {"FINISHED"}
        grid_report = json.loads(bpy.data.texts["VI Export author_test.001"].as_string())
        assert len(grid_report["wheel_clearance"]) == 4
        travel = grid_report["wheel_travel"]["wheels"]
        assert len(travel) == 4 and any(w["clearance_m"] < 0 for w in travel)
        stats = grid_report["damage_grid"]["files"]
        for suffix, _ in wr.BODIES:
            file = "author_test" + suffix
            fragment = wr.read_resource((dst / file).read_bytes())
            assert bool(fragment.u(160, "Q")) == (suffix == ".zft")
            assert stats[file]["cell_vertices"] > 0 and stats[file]["max_error_m"] < 0.00005
        assert proxy.matrix_world == posed and arm.data.pose_position == "POSE"
        print("PASS: Blender checked wheel contacts and encoded the shared body grid")
        # Native pickups can use the same local wheel facing on both sides.
        # Only right wheel render meshes turn. No mesh or rest bone is edited.
        assert not cfg.turn_right_wheels
        cfg.damage_grid = False
        cfg.turn_right_wheels = True
        cfg.output = str(Path(temp) / "wheels")
        parts = []
        for label in ("high", "mid", "low", "base"):
            part = getattr(cfg, label).objects[0]
            part.btvi_joint = "wheel_rf"
            parts.append(part)
        original = parts[0].matrix_world.copy()
        assert bpy.ops.btvi.export_vehicle() == {"FINISHED"}
        new = wr.read_resource((Path(cfg.output) / "author_test.zft").read_bytes())
        axes = new.ptr(new.ptr(24) + 24)
        idx = next(i for i, b in enumerate(new.skeleton(new.ptr(24))) if b[0] == "wheel_rf")
        pivot = new.array(new.ptr(axes + 48) + idx * 64 + 48, "f", 3)
        _, (v, _, _) = next(iter(new.parts(new.ptr(24), 0)))
        np.testing.assert_allclose((v.max(0) + v.min(0))[:2] * .5, -2 * pivot[:2], atol=0.0001)
        assert parts[0].matrix_world == original
        print("PASS: right wheel turns about its own pivot only in the export")


addon.register()
try:
    test()
finally:
    addon.unregister()
