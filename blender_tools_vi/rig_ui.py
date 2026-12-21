"""Blender authoring controls for rigid vehicle bones and collision primitives."""

# Connection map: the chassis is at the resource origin. The shell shares its
# pivot, wheel centres sit one radius above ground. Axle ends and disc pivots
# coincide. The editable cabin proxy overlaps the lower body by 2 cm.
# Details: draw wire box edges and two 32-sided rim rings. No render surfaces.
import math
import bpy
import numpy as np
from mathutils import Vector
from bpy.props import EnumProperty, FloatProperty, StringProperty
from .vehicle_rig import Chassis, Joint, Collider
from .vehicle_writer import require


def capture(cfg):
    arm = cfg.armature
    shapes = cfg.bounds
    require(arm and arm.type == "ARMATURE" and shapes, "Choose an armature and a collider collection")
    roots = [b for b in arm.data.bones if not b.parent]
    require(len(roots) == 1 and roots[0].name == "chassis", "Use a single root named chassis")
    joints = []

    def walk(b, parent):
        idx = len(joints)
        world = np.array(arm.matrix_world @ b.matrix_local)
        world[:3, 3] += cfg.offset
        joints.append(Joint(b.name, parent, world))
        for child in b.children:
            walk(child, idx)

    walk(roots[0], -1)
    colliders = []
    for ob in sorted(shapes.all_objects, key=lambda x: x.name):
        require(ob.type == "MESH" and ob.btvi_shape != "NONE", f"{ob.name}: select a collision primitive")
        require(len(ob.data.vertices) > 0, f"Empty shape {ob.name}")
        box = np.array(ob.bound_box, dtype=float)
        m = np.array(ob.matrix_world)
        # Rotation belongs to the physical shape. Bake object scale into its dimensions.
        scale = np.linalg.norm(m[:3, :3], axis=0)
        require(np.min(scale) > 1e-7, f"{ob.name}: zero scale")
        m[:3, 3] += m[:3, :3] @ ((box.min(0) + box.max(0)) / 2) + np.array(cfg.offset)
        m[:3, :3] /= scale
        colliders.append(
            Collider(
                ob.name,
                ob.btvi_joint or "chassis",
                3 if ob.btvi_shape == "BOX" else 8,
                m,
                tuple(np.ptp(box, axis=0) * scale * 0.5),
                ob.btvi_mass,
            )
        )
    return Chassis(joints, colliders)


def group(cfg, context):
    if not cfg.bounds:
        col = bpy.data.collections.new("VI | Collision")
        context.scene.collection.children.link(col)
        col.hide_render = True
        col.color_tag = "COLOR_02"
        cfg.bounds = col
    return cfg.bounds


def shape(collection, kind, name, bone, center, half, mass):
    points = []
    faces = []
    if kind == "BOX":
        for i in range(8):
            points.append(tuple(half[k] if i & (1 << k) else -half[k] for k in range(3)))
        faces = [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
    else:
        for sign in (-1, 1):
            for i in range(32):
                phi = i * math.pi / 16
                points.append((sign * half[0], half[1] * math.cos(phi), half[2] * math.sin(phi)))
        faces = [[i, (i + 1) % 32, 32 + (i + 1) % 32, 32 + i] for i in range(32)]
        faces.extend([list(range(31, -1, -1)), list(range(32, 64))])
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    ob = bpy.data.objects.new(name, data)
    collection.objects.link(ob)
    ob.location = center
    ob.display_type = "WIRE"
    ob.show_in_front = True
    ob.hide_render = True
    ob.color = (1, 0.38, 0.04, 1) if kind == "BOX" else (0.04, 0.63, 1, 1)
    ob.btvi_shape = kind
    ob.btvi_joint = bone
    ob.btvi_mass = mass
    return ob


def select(context, ob):
    bpy.ops.object.select_all(action="DESELECT")
    context.view_layer.objects.active = ob
    ob.select_set(True)


class BTVI_OT_new_rig(bpy.types.Operator):
    bl_idname = "btvi.new_rig"
    bl_label = "New Vehicle Rig"
    bl_description = "Create independent editable rest bones, body boxes and tyre discs from dimensions"
    bl_options = {"REGISTER", "UNDO"}
    length: FloatProperty(name="Body length", unit="LENGTH", default=4.8, min=0.5)
    width: FloatProperty(name="Body width", unit="LENGTH", default=1.9, min=0.5)
    height: FloatProperty(name="Roof height", unit="LENGTH", default=1.65, min=0.4)
    wheelbase: FloatProperty(name="Wheelbase", unit="LENGTH", default=2.9, min=0.1)
    track: FloatProperty(name="Track", unit="LENGTH", default=1.6, min=0.1)
    radius: FloatProperty(name="Tyre radius", unit="LENGTH", default=0.36, min=0.05)
    tyre: FloatProperty(name="Tyre width", unit="LENGTH", default=0.24, min=0.04)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        cfg = context.scene.btvi_export
        if (
            self.wheelbase >= self.length
            or self.radius * 2 + 0.12 >= self.height
            or self.track <= self.tyre + 0.1
            or self.wheelbase <= self.radius * 2
        ):
            self.report({"ERROR"}, "Check wheelbase, track, tyre dimensions and roof height")
            return {"CANCELLED"}
        data = bpy.data.armatures.new("VI | Vehicle")
        ob = bpy.data.objects.new("VI | Vehicle", data)
        context.scene.collection.objects.link(ob)
        ob.show_in_front = True
        data.display_type = "STICK"
        select(context, ob)
        bpy.ops.object.mode_set(mode="EDIT")

        def bone(label, point, parent=None):
            b = data.edit_bones.new(label)
            b.head = point
            b.tail = Vector(point) + Vector((0, 0.18, 0))
            b.parent = parent
            return b

        wheels = {}
        try:
            root = bone("chassis", -Vector(cfg.offset))
            bone("bodyshell", -Vector(cfg.offset), root)
            for x, side in [(-1, "l"), (1, "r")]:
                for y, axle in [(1, "f"), (-1, "r")]:
                    key = "wheel_" + side + axle
                    wheels[key] = (x * self.track / 2, y * self.wheelbase / 2, self.radius)
                    bone(key, wheels[key], root)
                bone(
                    "seat_" + ("dside" if side == "l" else "pside") + "_f",
                    (x * self.width * 0.21, 0.04 * self.length, self.height * 0.42),
                    root,
                )
            bone("steeringwheel", (-self.width * 0.21, 0.12 * self.length, self.height * 0.65), root)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
        cfg.armature = ob
        cfg.bounds = None
        col = group(cfg, context)
        floor = self.radius * 0.58
        # A full-width floor through the wheel discs clips the tyres. Put the
        # lower frame between the wheels and the full-width box above them.
        top = self.radius * 2 + 0.035
        sill = max(self.height * 0.65, top + 0.04)
        frame_width = min(self.width, self.track - self.tyre - 0.06)
        shape(
            col,
            "BOX",
            "VI_body",
            "chassis",
            (0, 0, (floor + top) * 0.5),
            (frame_width * 0.5, self.length * 0.5, (top - floor) * 0.5 + 0.01),
            850,
        )
        shape(
            col,
            "BOX",
            "VI_upper",
            "chassis",
            (0, 0, (top + sill) * 0.5),
            (self.width * 0.5, self.length * 0.5, (sill - top) * 0.5),
            250,
        )
        shape(
            col,
            "BOX",
            "VI_cabin",
            "bodyshell",
            (0, 0, (sill + self.height) * 0.5 - 0.01),
            (self.width * 0.41, self.length * 0.22, (self.height - sill) * 0.5 + 0.01),
            280,
        )
        for k, pos in wheels.items():
            shape(col, "DISC", "VI_" + k, k, pos, (self.tyre * 0.5, self.radius, self.radius), 22)
        cfg.authored = True
        context.view_layer.update()
        self.report({"INFO"}, "New rest rig and editable collision collection created")
        return {"FINISHED"}


class BTVI_OT_new_shape(bpy.types.Operator):
    bl_idname = "btvi.new_shape"
    bl_label = "Add Collision Shape"
    bl_options = {"REGISTER", "UNDO"}
    kind: EnumProperty(items=[("BOX", "Box", "Oriented box"), ("DISC", "Disc", "Tyre along local X")])

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        cfg = context.scene.btvi_export
        target = context.object if context.object and context.object.select_get() else None
        name = target.btvi_joint if target else ""
        center = context.scene.cursor.location.copy()
        half = Vector((0.25, 0.25, 0.25))
        if target and target.type == "MESH" and target.data.vertices:
            a = np.array([tuple(target.matrix_world @ Vector(p)) for p in target.bound_box])
            half = np.ptp(a, axis=0) / 2
            center = (a.max(0) + a.min(0)) / 2
            half = np.maximum(0.005, half)
            name = name or target.get("part", "")
        if not cfg.armature or name not in cfg.armature.data.bones:
            name = "chassis"
        if self.kind == "DISC":
            r = max(half[1], half[2])
            half = (half[0], r, r)
        proxy = shape(group(cfg, context), self.kind, "VI_" + self.kind, name, center, half, 10)
        select(context, proxy)
        cfg.authored = True
        return {"FINISHED"}


class BTVI_PT_vehicle_rig(bpy.types.Panel):
    bl_label = "Vehicle Rig & Collision"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Tools VI"
    bl_order = 2

    def draw(self, context):
        cfg = context.scene.btvi_export
        l = self.layout
        l.operator("btvi.new_rig", icon="ARMATURE_DATA")
        l.prop(cfg, "authored")
        if not cfg.authored:
            return
        l.prop(cfg, "armature")
        l.prop(cfg, "bounds")
        row = l.row(align=True)
        for kind, name in [("BOX", "Box"), ("DISC", "Tyre disc")]:
            row.operator("btvi.new_shape", text=name, icon="ADD").kind = kind
        obj = context.object
        if obj:
            if cfg.armature and cfg.armature.type == "ARMATURE":
                l.prop_search(obj, "btvi_joint", cfg.armature.data, "bones", text="Rigid bone")
            if obj.type == "MESH" and cfg.bounds and obj.name in cfg.bounds.all_objects:
                l.prop(obj, "btvi_shape")
                l.prop(obj, "btvi_mass")
                l.label(text="Local bounding box · X is the axle")
        l.label(text="Experimental · no suspension solver", icon="INFO")


classes = (BTVI_OT_new_rig, BTVI_OT_new_shape, BTVI_PT_vehicle_rig)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Object.btvi_joint = StringProperty(name="Rigid bone")
    bpy.types.Object.btvi_shape = EnumProperty(
        name="Shape", items=[("NONE", "None", ""), ("BOX", "Box", ""), ("DISC", "Disc", "")]
    )
    bpy.types.Object.btvi_mass = FloatProperty(name="Mass (kg)", default=10, min=0.001, max=100000)


def unregister():
    for prop in ("btvi_joint", "btvi_shape", "btvi_mass"):
        delattr(bpy.types.Object, prop)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
