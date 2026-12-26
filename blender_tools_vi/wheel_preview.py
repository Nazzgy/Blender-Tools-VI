"""Transient wheel poses for authored vehicles. No mesh edits or animation keys."""

import math
import bpy
from bpy.props import FloatProperty
from mathutils import Matrix

from .rig_layouts import WHEELS
from .vehicle_travel import FRONT, steering_pivot
from .vehicle_writer import require


CHANNELS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")


def _animated(owner):
    anim = owner.animation_data
    return anim and (anim.action or anim.drivers or anim.nla_tracks)


class Preview:
    """Keep the original channels, including inactive rotation representations."""

    def __init__(self, context):
        cfg = context.scene.btvi_export
        arm = cfg.armature
        self.layer = context.view_layer
        require(cfg.check_wheel_travel and cfg.authored, "Enable wheel travel on an authored rig")
        require(
            arm and arm.type == "ARMATURE" and self.layer.objects.get(arm.name) == arm and arm.is_editable,
            "Choose an editable vehicle armature in this view layer",
        )
        require(
            context.mode == "OBJECT" or (context.mode == "POSE" and context.object == arm),
            "Use Object Mode or pose the selected vehicle rig",
        )
        active = context.object
        if active and active.type != "ARMATURE":
            active = active.find_armature()
        require(not active or active == arm, "Select the vehicle rig configured for export")
        require(arm.data.pose_position == "POSE", "Switch the armature to Pose Position")
        require(not context.screen or not context.screen.is_animation_playing, "Stop animation playback")
        require(not _animated(arm) and not _animated(arm.data), "Use an unanimated vehicle rig")
        require(not arm.constraints, "Use a rig without object constraints")
        require(context.scene.unit_settings.scale_length == 1, "Use a one-metre unit scale")
        self.layer.update()
        scale = arm.matrix_world.to_scale()
        require(
            min(scale) > 1e-6
            and max(scale) - min(scale) < 1e-5
            and arm.matrix_world.to_3x3().is_orthogonal_axis_vectors,
            "Apply non-uniform armature scale before previewing steering",
        )
        wheels = [b for b in arm.pose.bones if b.name in WHEELS]
        require(wheels, "No wheel joints found on this armature")
        self.groups = {}
        self.saved = {}
        self.arm = arm
        self.axes = {}
        self.limits = cfg.steer_limit, cfg.bump_travel, cfg.droop_travel
        for b in wheels:
            chain = b.parent_recursive
            require(chain and chain[-1].name == "chassis", f"{b.name} needs a chassis root")
            require(not b.bone.use_connect, f"Disconnect {b.name} from its parent to preview travel")
            require(not any(j.constraints for j in [b, *chain]), f"Constrained wheel chain at {b.name}")
            axis = steering_pivot(b.name, [j.name for j in chain]) if b.name in FRONT else None
            self.axes[b.name] = axis
            if axis:
                self.axes[axis] = axis
            for helper in chain:
                if helper.bone.get("vi_vertical_travel"):
                    self.axes[helper.name] = None
        for name in self.axes:
            b = arm.pose.bones[name]
            require(not b.bone.use_connect, f"Disconnect {name} to preview travel")
            self.groups.setdefault(len(b.parent_recursive), []).append(b)
            self.saved[name] = [tuple(getattr(b, attr)) for attr in CHANNELS]

    def apply(self, steer, travel):
        """Set an absolute pose from rest, including nested inner wheels."""
        limit, bump, droop = self.limits
        steer = max(-limit, min(limit, steer))
        travel = max(-droop, min(bump, travel))
        world = self.arm.matrix_world.copy()
        inverse = world.inverted()
        yaw = Matrix.Rotation(steer, 4, "Z")
        for depth in sorted(self.groups):
            for b in self.groups[depth]:
                rest = world @ b.bone.matrix_local
                axis = self.axes[b.name]
                target = rest.copy()
                if axis:
                    pivot = (world @ self.arm.data.bones[axis].matrix_local).translation
                    target = yaw @ rest
                    target.translation = pivot + yaw.to_3x3() @ (rest.translation - pivot)
                target.translation.z += travel
                b.matrix = inverse @ target
            # A nested wheel must see its parent's new pose before conversion.
            self.layer.update()
        return steer, travel

    def restore(self):
        for name, channels in self.saved.items():
            bone = self.arm.pose.bones[name]
            for attr, values in zip(CHANNELS, channels):
                setattr(bone, attr, values)
        self.layer.update()


class BTVI_OT_preview_wheels(bpy.types.Operator):
    bl_idname = "btvi.preview_wheels"
    bl_label = "Preview Wheel Travel"
    bl_description = "Pose wheel joints and bound meshes until you close the dialog"
    preview = None
    steer: FloatProperty(name="Steering", subtype="ANGLE", unit="ROTATION", options={"SKIP_SAVE"})
    travel: FloatProperty(name="Travel", subtype="DISTANCE", unit="LENGTH", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        try:
            self.preview = Preview(context)
            self.steer = self.preview.limits[0]
            self.check(context)
            result = context.window_manager.invoke_props_dialog(self, width=350, confirm_text="Restore Pose")
            if "RUNNING_MODAL" not in result:
                self.cancel(context)
            return result
        except (ValueError, RuntimeError, TypeError) as error:
            self.cancel(context)
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

    def check(self, context):
        if self.preview is None:
            return False
        previous = self.steer, self.travel
        self.steer, self.travel = self.preview.apply(*previous)
        if context.area:
            context.area.tag_redraw()
        return previous != (self.steer, self.travel)

    def draw(self, context):
        ui = self.layout
        angle, bump, droop = self.preview.limits
        ui.label(text=self.preview.arm.name, icon="ARMATURE_DATA")
        ui.prop(self, "steer")
        ui.label(text=f"Left + / right −    ±{math.degrees(angle):g}°")
        ui.prop(self, "travel")
        ui.label(text=f"Droop −{droop:.3f} m    Compression +{bump:.3f} m")
        ui.label(text="Closing restores the original pose.", icon="INFO")

    def cancel(self, context):
        if self.preview is not None:
            self.preview.restore()
            self.preview = None

    def execute(self, context):
        BTVI_OT_preview_wheels.cancel(self, context)
        return {"FINISHED"}


def draw(layout, cfg):
    if cfg.authored and cfg.check_wheel_travel:
        row = layout.row()
        row.enabled = cfg.armature is not None
        row.operator("btvi.preview_wheels", icon="ARMATURE_DATA")
        layout.label(text="Only bones and bound meshes move.")
        layout.label(text="Unbound collision shapes stay fixed.")


def register():
    bpy.utils.register_class(BTVI_OT_preview_wheels)


def unregister():
    bpy.utils.unregister_class(BTVI_OT_preview_wheels)
