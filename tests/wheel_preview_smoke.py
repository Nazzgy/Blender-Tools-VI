"""Factory Blender. Optionally pass the authored Raptor scene after --."""

import math
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path.cwd()))
import blender_tools_vi as addon
from blender_tools_vi import vehicle_export, wheel_preview as wp


def channels(arm):
    return {
        b.name: (b.rotation_mode, tuple(tuple(getattr(b, attr)) for attr in wp.CHANNELS))
        for b in arm.pose.bones
    }


def check_pose(arm, wheel, angle, travel):
    b = arm.pose.bones[wheel]
    rest = arm.matrix_world @ b.bone.matrix_local
    expected = Matrix.Rotation(angle, 4, "Z") @ rest
    expected.translation = rest.translation
    expected.translation.z += travel
    np.testing.assert_allclose(arm.matrix_world @ b.matrix, expected, atol=3e-5, err_msg=wheel)


def assert_rejected():
    try:
        wp.Preview(bpy.context)
    except ValueError:
        return
    raise AssertionError("Unsafe preview was accepted")


def synthetic():
    context = bpy.context
    assert bpy.ops.btvi.new_rig(family="BASIC") == {"FINISHED"}
    cfg = context.scene.btvi_export
    arm = cfg.armature
    assert_rejected()
    cfg.check_wheel_travel = True
    cfg.steer_limit, cfg.bump_travel, cfg.droop_travel = math.radians(25), 0.075, 0.06
    arm.matrix_world = Matrix.Translation((1, 2, -0.5)) @ Matrix.Rotation(0.35, 4, "X")
    bpy.ops.object.mode_set(mode="EDIT")
    for k, parent in (("wheel_lf_inr", "wheel_lf"), ("wheel_lm2", "chassis")):
        b = arm.data.edit_bones.new(k)
        b.head = (-0.5, 1.0 if k.endswith("_inr") else 0.0, 0.35)
        b.tail = b.head + bpy.context.object.data.edit_bones[parent].vector
        b.roll = 0.38
        b.parent = arm.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    static = next(obj for obj in cfg.bounds.all_objects if obj.btvi_joint == "wheel_lf")
    static_location = static.matrix_world.copy()
    arm.pose.bones["wheel_lf"].rotation_mode = "XYZ"
    arm.pose.bones["wheel_lf"].rotation_euler.x = 0.23
    arm.pose.bones["wheel_lf"].location.z = 0.09
    arm.pose.bones["wheel_rf"].rotation_mode = "AXIS_ANGLE"
    arm.pose.bones["wheel_rf"].rotation_axis_angle = (0.25, 0.0, 0.0, 1.0)
    arm.pose.bones["wheel_lm2"].scale = (0.9, 1.1, 1.15)
    arm.pose.bones["wheel_lf_drive"].location.z = -0.1
    arm.pose.bones["bodyshell"].location.z = 0.35
    context.view_layer.update()
    original = channels(arm)
    for cancel in (True, False):
        test = SimpleNamespace(preview=wp.Preview(context), steer=1.0, travel=1.0)
        wp.BTVI_OT_preview_wheels.check(test, context)
        assert test.steer == cfg.steer_limit and test.travel == cfg.bump_travel
        for name in ("wheel_lf", "wheel_rf", "wheel_lf_inr"):
            check_pose(arm, name, test.steer, test.travel)
        for name in ("wheel_lr", "wheel_rr", "wheel_lm2"):
            check_pose(arm, name, 0, test.travel)
        for name in ("bodyshell", "wheel_lf_drive"):
            assert channels(arm)[name] == original[name]
        assert static.matrix_world == static_location
        test.steer = test.travel = -1.0
        wp.BTVI_OT_preview_wheels.check(test, context)
        check_pose(arm, "wheel_lf", -cfg.steer_limit, -cfg.droop_travel)
        check_pose(arm, "wheel_lf_inr", -cfg.steer_limit, -cfg.droop_travel)
        if cancel:
            wp.BTVI_OT_preview_wheels.cancel(test, context)
        else:
            assert wp.BTVI_OT_preview_wheels.execute(test, context) == {"FINISHED"}
        assert channels(arm) == original
        assert not arm.animation_data
    constraint = arm.pose.bones["wheel_lf"].constraints.new("LIMIT_ROTATION")
    assert_rejected()
    arm.pose.bones["wheel_lf"].constraints.remove(constraint)
    arm.animation_data_create().action = bpy.data.actions.new("Existing action")
    assert_rejected()
    arm.animation_data_clear()
    arm.scale.x = 2
    assert_rejected()
    arm.scale.x = 1
    other = bpy.data.objects.new("Other rig", bpy.data.armatures.new("Other rig"))
    context.scene.collection.objects.link(other)
    context.view_layer.objects.active = other
    assert_rejected()
    context.view_layer.objects.active = arm
    arm.data.pose_position = "REST"
    assert_rejected()
    arm.data.pose_position = "POSE"
    cfg.authored = False
    assert_rejected()
    assert channels(arm) == original
    print("PASS wheel preview limits, rest pivots, nested wheels, untouched proxies and pose restoration")


def articulated():
    """Steer the upright while the hub stays independent of tyre rotation."""
    from blender_tools_vi import rig_ui
    from blender_tools_vi.vehicle_travel import sweep

    ctx = bpy.context
    assert bpy.ops.btvi.new_rig(family="BASIC", wheel_controls=True) == {"FINISHED"}
    cfg = ctx.scene.btvi_export
    assert cfg.check_wheel_travel
    arm = cfg.armature
    audit = sweep(rig_ui.capture(cfg), cfg.steer_limit, cfg.bump_travel, cfg.droop_travel)
    assert len(audit) == 4 and min(t["lower_bound_m"] for t in audit) > 0.005, audit
    for suffix in ("lf", "rf", "lr", "rr"):
        bones = arm.data.bones
        assert bones["wheel_" + suffix].parent == bones["hub_" + suffix].parent == bones["camber_" + suffix]
        assert bones["brakedisc_" + suffix].parent == bones["hub_" + suffix]
        assert bones["spacer_wheel_" + suffix].parent == bones["camber_" + suffix]
        spacer = bones["spacer_sus_" + suffix]
        assert spacer.parent.name.startswith("suspension_")
        assert bones["wheel_" + suffix + "_drive"].parent == (spacer if suffix.endswith("f") else spacer.parent)
    assert bones["camber_lf"].parent == bones["wheel_turn_lf"]
    assert bones["camber_rr"].parent.parent == bones["camber_lr"].parent.parent
    proxy = next(o for o in cfg.bounds.all_objects if o.btvi_joint == "wheel_lf")
    original = channels(arm)
    home = proxy.matrix_world.translation.copy()
    preview = wp.Preview(ctx)
    yaw, z = preview.apply(0.4, 0.055)
    for joint in ("wheel_turn_lf", "hub_lf", "camber_lf", "wheel_lf"):
        check_pose(arm, joint, yaw, z)
    for joint in ("hub_rr", "camber_rr", "wheel_rr", "wheel_lf_drive"):
        check_pose(arm, joint, 0, z)
    assert abs(proxy.matrix_world.translation.z - home.z - z) < 1e-5
    preview.restore()
    assert channels(arm) == original
    np.testing.assert_allclose(proxy.matrix_world.translation, home, atol=1e-6)
    print("PASS four drive markers, steering pivots, independent hubs, travel and armature restoration")


def raptor(path):
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
    context = bpy.context
    cfg = context.scene.btvi_export
    cfg.check_wheel_travel = True
    arm = cfg.armature
    mesh = next(obj for obj in cfg.high.all_objects if obj.btvi_joint == "wheel_lf")
    tyre = next(obj for obj in cfg.bounds.all_objects if obj.btvi_joint == "wheel_lf")
    assert tyre.parent_type == "BONE" and tyre.parent_bone == "wheel_lf"
    assert any(m.type == "ARMATURE" and m.object == arm for m in mesh.modifiers)

    def point():
        evaluated = mesh.evaluated_get(context.evaluated_depsgraph_get())
        return evaluated.matrix_world @ evaluated.data.vertices[0].co

    original = channels(arm)
    saved = point(), tyre.matrix_world.copy()
    preview = wp.Preview(context)
    preview.apply(cfg.steer_limit, cfg.bump_travel)
    check_pose(arm, "wheel_lf", cfg.steer_limit, cfg.bump_travel)
    pivot = (arm.matrix_world @ arm.data.bones["wheel_lf"].matrix_local).translation
    expected = Matrix.Rotation(cfg.steer_limit, 3, "Z") @ (saved[0] - pivot) + pivot
    expected.z += cfg.bump_travel
    np.testing.assert_allclose(point(), expected, atol=3e-5)
    assert abs(tyre.matrix_world.translation.z - saved[1].translation.z - cfg.bump_travel) < 3e-5

    def read_rest(*args):
        assert arm.data.pose_position == "REST"
        np.testing.assert_allclose(tyre.matrix_world, saved[1], atol=3e-5)
        np.testing.assert_allclose(point(), saved[0], atol=3e-5)
        return "sampled"

    with (
        patch.object(vehicle_export, "paths", return_value=(None, None)),
        patch.object(vehicle_export, "_export_rest", side_effect=read_rest),
    ):
        assert vehicle_export.run(cfg, validate_only=True) == "sampled"
    np.testing.assert_allclose(point(), expected, atol=3e-5)
    preview.restore()
    assert channels(arm) == original
    np.testing.assert_allclose(point(), saved[0], atol=3e-5)
    np.testing.assert_allclose(tyre.matrix_world, saved[1], atol=3e-5)
    print("PASS authored Raptor armature modifier and bone-parented tyre")


addon.register()
try:
    synthetic()
    articulated()
    if "--" in sys.argv:
        raptor(sys.argv[sys.argv.index("--") + 1])
finally:
    addon.unregister()
