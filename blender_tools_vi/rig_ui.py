"""Blender authoring controls for rigid vehicle bones and collision primitives."""

# Basic mode: the chassis is at the resource origin. The shell shares its
# pivot, wheel centres sit one radius above ground. Axle ends and disc pivots
# coincide. The editable cabin proxy overlaps the lower body by 2 cm.
# Details: draw wire box edges and two 32-sided rim rings. No render surfaces.
import math
import struct
import bpy
import numpy as np
from mathutils import Matrix, Vector
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from . import browser
from .rig_layouts import (
    BODY,
    CONTROLS,
    DOOR,
    EXHAUST,
    LAYOUTS,
    MECHANICAL,
    OUTLET_SIDES,
    SEAT,
    WHEELS,
    generate,
)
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
        joints.append(capture_joint(arm, b, parent, world))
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
                ob.btvi_collision_surface,
                ob.btvi_shape == "BOX" and ob.btvi_triangle_box,
            )
        )
    return Chassis(joints, colliders, window_maps=cfg.template_free and cfg.window_maps)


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


LIMIT_NAME = "VI Joint Limits"


def capture_joint(arm, b, parent, world):
    constraint = arm.pose.bones[b.name].constraints.get(LIMIT_NAME)
    angles = None
    if constraint and not constraint.mute:
        require(
            constraint.type == "LIMIT_ROTATION"
            and constraint.owner_space == "LOCAL"
            and constraint.influence == 1
            and all(getattr(constraint, "use_limit_" + axis) for axis in "xyz"),
            f"{b.name}: use local XYZ limits on all axes or mute the constraint",
        )
        angles = tuple(getattr(constraint, end + "_" + axis) for end in ("min", "max") for axis in "xyz")
    return Joint(b.name, parent, world, angles, b.get("vi_flags", 0xC077), b.get("vi_metadata", 3))


# Bone collections affect visibility only. capture() always walks the whole rest hierarchy.
GROUPS = ("VI Main", "VI Equipment", "VI Seats", "VI Exhaust", "VI Panels", "VI Helpers")
BASIC_SEATS = ("seat_dside_f", "seat_pside_f", "seat_dside_r", "seat_pside_r")


def marker_group(name):
    if name in BODY or name in WHEELS or name in CONTROLS:
        return GROUPS[0]
    if name in MECHANICAL:
        return GROUPS[1]
    if SEAT.fullmatch(name):
        return GROUPS[2]
    if name in EXHAUST:
        return GROUPS[3]
    if DOOR.fullmatch(name) or name in ("bonnet", "boot"):
        return GROUPS[4]
    return GROUPS[5]


def finish_rig(context, cfg, ob, col):
    data = ob.data
    groups = {}
    for b in data.bones:
        label = marker_group(b.name)
        if label not in groups:
            groups[label] = data.collections.new(label)
        for previous in list(b.collections):
            previous.unassign(b)
        groups[label].assign(b)
        if label in GROUPS[1:4]:
            b.color.palette = {GROUPS[1]: "THEME09", GROUPS[2]: "THEME04", GROUPS[3]: "THEME03"}[label]
    for label in GROUPS[4:]:
        if label in groups:
            groups[label].is_visible = False
    data.collections.active = groups[GROUPS[0]]
    ob["vi_marker_rig"] = True
    cfg.armature = ob
    cfg.authored = True
    context.view_layer.update()
    # Hide the wire proxies in this view layer after their world matrices are up to date.
    layer = context.view_layer.layer_collection.children.get(col.name)
    if layer:
        layer.hide_viewport = True


class BTVI_OT_edit_marker(bpy.types.Operator):
    bl_idname = "btvi.edit_marker"
    bl_label = "Position Rig Marker"
    bl_description = "Select this whole bone in Edit Mode. Press G to position it"
    bl_options = {"UNDO"}
    bone: StringProperty()

    @classmethod
    def poll(cls, context):
        arm = context.scene.btvi_export.armature
        return (
            arm is not None
            and arm.type == "ARMATURE"
            and (
                context.mode == "OBJECT"
                or (
                    context.mode == "EDIT_ARMATURE"
                    and context.object == arm
                    and len(context.objects_in_mode) == 1
                )
            )
        )

    def execute(self, context):
        arm = context.scene.btvi_export.armature
        if arm.name not in context.view_layer.objects or not arm.visible_get() or arm.hide_select:
            self.report({"ERROR"}, "Make the rig visible and selectable first")
            return {"CANCELLED"}
        data = arm.data
        bones = data.edit_bones if data.is_editmode else data.bones
        if self.bone not in bones:
            self.report({"ERROR"}, "Marker no longer exists")
            return {"CANCELLED"}
        if not data.is_editmode:
            select(context, arm)
            bpy.ops.object.mode_set(mode="EDIT")
        b = data.edit_bones[self.bone]
        for c in b.collections:
            c.is_visible = True
        for other in data.edit_bones:
            other.select = other.select_head = other.select_tail = False
        b.hide = False
        b.select = b.select_head = b.select_tail = True
        data.edit_bones.active = b
        return {"FINISHED"}


def draw_markers(ui, context, arm):
    data = arm.data
    box = ui.box()
    box.label(text="Select a marker, then press G to move")
    bones = data.edit_bones if data.is_editmode else data.bones
    for label in GROUPS:
        group = data.collections.get(label)
        if not group:
            continue
        row = box.row(align=True)
        row.prop(
            group,
            "is_visible",
            text=label[3:],
            toggle=True,
            icon="HIDE_OFF" if group.is_visible else "HIDE_ON",
        )
        if not group.is_visible or label == GROUPS[-1]:
            continue
        grid = box.grid_flow(
            columns=2 if context.region.width > 350 else 1, even_columns=True, align=True
        )
        for b in bones:
            if group.name not in b.collections:
                continue
            grid.operator("btvi.edit_marker", text=b.name, translate=False).bone = b.name
    if context.mode == "EDIT_ARMATURE" and context.object == arm:
        box.operator("object.mode_set", text="Finish Positioning").mode = "OBJECT"


# Enum items live at module scope so Blender can retain the strings safely.
SIDE_ITEMS = [
    ("AUTO", "Original", "Keep every outlet in the reference", 0),
    ("NONE", "None", "Omit exhaust markers", 1),
    ("LEFT", "Left", "Outlets on the negative X side", 2),
    ("RIGHT", "Right", "Outlets on the positive X side", 3),
    ("BOTH", "Left + right", "Use both sides", 4),
]
BASIC_SIDES = [("LEFT", "Left", "One left outlet", 0), SIDE_ITEMS[1], SIDE_ITEMS[3], SIDE_ITEMS[4]]


def side_items(self, context):
    if self.family == "BASIC":
        return BASIC_SIDES
    layout = LAYOUTS.get(self.reference)
    return [
        item
        for item in SIDE_ITEMS
        if item[0] == "AUTO" or (layout and set(OUTLET_SIDES[item[0]]) <= set(layout.outlets))
    ]


def create_reference(context, cfg, reference, setup):
    label = "VI | " + reference
    data = bpy.data.armatures.new(label)
    ob = bpy.data.objects.new(label, data)
    context.scene.collection.objects.link(ob)
    ob.show_in_front = True
    data.display_type = "STICK"
    ob["vi_reference"] = reference
    select(context, ob)
    bpy.ops.object.mode_set(mode="EDIT")
    created = []
    try:
        for j in setup.joints:
            bone = data.edit_bones.new(j.name)
            bone.head = Vector(j.world[:3, 3]) - Vector(cfg.offset)
            bone.tail = bone.head + Vector(j.world[:3, 1]) * 0.10
            bone.align_roll(Vector(j.world[:3, 2]))
            if j.parent >= 0:
                bone.parent = created[j.parent]
            created.append(bone)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    for j in setup.joints:
        b = data.bones[j.name]
        b["vi_flags"] = j.flags
        b["vi_metadata"] = j.metadata
        if j.limits is not None:
            pb = ob.pose.bones[j.name]
            pb.rotation_mode = "XYZ"
            c = pb.constraints.new("LIMIT_ROTATION")
            c.name = LIMIT_NAME
            c.owner_space = "LOCAL"
            for i, axis in enumerate("xyz"):
                setattr(c, "use_limit_" + axis, True)
                setattr(c, "min_" + axis, j.limits[i])
                setattr(c, "max_" + axis, j.limits[i + 3])
    cfg.bounds = None
    col = group(cfg, context)
    for c in setup.shapes:
        proxy = shape(
            col,
            "DISC" if c.kind == 8 else "BOX",
            c.name,
            c.bone,
            Vector(c.world[:3, 3]) - Vector(cfg.offset),
            c.half,
            c.mass,
        )
        proxy.rotation_mode = "QUATERNION"
        proxy.btvi_collision_surface = c.surface
        proxy.rotation_quaternion = Matrix(c.world.tolist()).to_quaternion()
    finish_rig(context, cfg, ob, col)


FAMILIES = [("BASIC", "Basic", "Build from dimensions without any reference files")]
REFERENCES = {}
for key, layout in LAYOUTS.items():
    if layout.family not in REFERENCES:
        label = layout.family if layout.family == "SUV" else layout.family.title()
        FAMILIES.append((layout.family, label, "Read measured joint chains from a stock vehicle"))
        REFERENCES[layout.family] = []
    items = REFERENCES[layout.family]
    items.append(
        (
            key,
            f"{key}  |  {layout.axles} axle{'s' if layout.axles != 1 else ''}, {layout.doors} door{'s' if layout.doors != 1 else ''}, {layout.seats} seat{'s' if layout.seats != 1 else ''}",
            "Read " + key + " High, Mid and Base ZFTs",
            len(items),
        )
    )


def references(self, context):
    return REFERENCES.get(self.family, REFERENCES["CAR"])


def reset_layout(self, context):
    self.seats = -1
    self.passengers = 1 if self.family == "BASIC" else max(0, LAYOUTS[self.reference].seats - 1)
    self.exhaust_side = "LEFT" if self.family == "BASIC" else "AUTO"
    self.front_doors = self.rear_doors = self.bonnet = self.boot = True
    self.wheel_span = self.track_width = 0


def reset_family(self, context):
    self.reference = references(self, context)[0][0]
    reset_layout(self, context)


def wheel_helpers(data):
    """Give four independent tyres non-spinning hubs and centred steering axes.

    Called in Edit Mode for the dimension-only chassis. Rest transforms of
    existing wheels stay unchanged. These controls don't prescribe spring rates.
    """
    bones = data.edit_bones
    body = bones["chassis"]
    corners = ("lf", "rf", "lr", "rr")
    wheels = {s: bones["wheel_" + s] for s in corners}
    require(all(b.parent == body and not b.use_connect for b in wheels.values()),
            "Expected four independent chassis wheels")
    require(not any(k.startswith(("suspension_", "camber_", "hub_", "wheel_turn_")) for k in bones.keys()),
            "Rig already has wheel controls")

    def helper(name, pos, parent, length=.12):
        bone = bones.new(name)
        bone.head = pos
        bone.tail = Vector(pos) + Vector((0, length, 0))
        bone.parent = parent
        return bone

    rear = helper("suspension_r", (wheels["lr"].head + wheels["rr"].head) / 2, body)
    rear["vi_vertical_travel"] = True
    for suffix, wheel in wheels.items():
        pivot = wheel.head.copy()
        if suffix.endswith("f"):
            carrier = helper("suspension_" + suffix, pivot, body, .24)
            carrier["vi_vertical_travel"] = True
            upright = helper("wheel_turn_" + suffix, pivot, carrier, .21)
        else:
            carrier = upright = rear
        camber = helper("camber_" + suffix, pivot, upright, .15)
        hub = helper("hub_" + suffix, pivot, camber, .09)
        wheel.parent = camber
        name = wheel.name + "_drive"
        drive = bones.get(name) or helper(name, pivot, carrier)
        drive.parent = carrier
        for bone in (drive, wheel):
            bone["vi_metadata"] = 7
        for bone in (hub, camber):
            bone["vi_flags"] = 0xC007
    wheel_anchors(data)


def wheel_anchors(data):
    """Create the remaining wheel-map joints on a four-corner control rig."""
    bones = data.edit_bones
    corners = ("lf", "rf", "lr", "rr")
    for suffix in corners:
        for prefix in ("spacer_sus_", "spacer_wheel_", "brakedisc_"):
            require(prefix + suffix not in bones, "Wheel map already exists")
        for key in ("wheel_", "camber_", "hub_"):
            require(key + suffix in bones, f"Missing {key}{suffix}")

    def marker(name, parent, pivot, length, flags, metadata):
        joint = bones.new(name)
        joint.head = pivot
        joint.tail = pivot + Vector((0, length, 0))
        joint.parent = parent
        joint["vi_flags"] = flags
        joint["vi_metadata"] = metadata
        return joint

    for suffix in corners:
        pivot = bones["wheel_" + suffix].head.copy()
        camber = bones["camber_" + suffix]
        front = suffix.endswith("f")
        mount = bones["wheel_turn_" + suffix] if front else camber
        spacer = marker("spacer_sus_" + suffix, mount.parent, pivot, .25, 0xC077, 3)
        mount.parent = spacer
        if front:
            mount["vi_flags"] = 0xC007
            mount["vi_metadata"] = 7
            bones["wheel_" + suffix + "_drive"].parent = spacer
        marker("spacer_wheel_" + suffix, camber, pivot, .105, 0xC077, 7)
        marker("brakedisc_" + suffix, bones["hub_" + suffix], pivot, .075, 0xC007, 3)


class BTVI_OT_new_rig(bpy.types.Operator):
    bl_idname = "btvi.new_rig"
    bl_label = "New Vehicle Rig"
    bl_description = "Create an editable vehicle rig from dimensions or a measured stock layout"
    bl_options = {"REGISTER", "UNDO"}
    family: EnumProperty(name="Vehicle type", items=FAMILIES, default="BASIC", update=reset_family)
    reference: EnumProperty(name="Layout", items=references, update=reset_layout)
    passengers: IntProperty(
        name="Passengers",
        min=0,
        max=9,
        default=1,
        description="Passenger markers in addition to the driver",
    )
    exhaust_side: EnumProperty(name="Exhaust", items=side_items)
    advanced: BoolProperty(name="Panel and dimension options", default=False)
    wheel_controls: BoolProperty(
        name="Steering and suspension controls",
        description="Add front steering pivots, four hubs, camber and drive markers, and rear axle travel",
        default=False,
    )
    game: StringProperty(
        name="Game or ZFT folder",
        subtype="DIR_PATH",
        description="Game root or folder with all three extracted reference ZFTs",
    )
    front_doors: BoolProperty(name="Front doors", default=True)
    rear_doors: BoolProperty(name="Rear doors", default=True)
    bonnet: BoolProperty(name="Bonnet", default=True)
    boot: BoolProperty(name="Boot / tailgate", default=True)
    seats: IntProperty(
        options={"HIDDEN", "SKIP_SAVE"},
        name="Seat markers",
        min=-1,
        max=10,
        default=-1,
        description="Use -1 for all markers, 0 to omit them, or keep the first N starting at the front",
    )
    wheel_span: FloatProperty(
        name="Wheelbase",
        unit="LENGTH",
        min=0,
        description="Distance from first to last axle. Zero keeps native placement",
    )
    track_width: FloatProperty(
        name="Front track",
        unit="LENGTH",
        min=0,
        description="Scale lateral positions by the leading axle track. Zero keeps native placement",
    )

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
        prefs = browser.preferences(context)
        self.game = context.window_manager.btvi_browser.game or (prefs.game if prefs else "") or self.game
        return context.window_manager.invoke_props_dialog(self, width=510)

    def draw(self, context):
        ui = self.layout
        ui.use_property_split = True
        ui.prop(self, "family")
        if self.family == "BASIC":
            row = ui.row()
            row.alert = self.passengers > 3
            row.prop(self, "passengers", text="Passengers (0–3)")
            ui.prop(self, "exhaust_side")
            ui.prop(self, "wheel_controls")
            for key in ("wheelbase", "track"):
                ui.prop(self, key)
            ui.prop(self, "advanced", text="Body and tyre dimensions")
            if self.advanced:
                for key in ("length", "width", "height", "radius", "tyre"):
                    ui.prop(self, key)
            return
        ui.prop(self, "reference")
        ui.prop(self, "game")
        layout = LAYOUTS[self.reference]
        if layout.seats > 1:
            row = ui.row()
            row.alert = self.passengers >= layout.seats
            row.prop(self, "passengers", text=f"Passengers (0–{layout.seats - 1})")
        if layout.outlets:
            ui.prop(self, "exhaust_side")
        ui.label(text="Edit seats and exhaust markers after creation.", icon="INFO")
        ui.prop(self, "advanced")
        if not self.advanced:
            return
        panels = [
            label
            for label, enabled in (("bonnet", layout.bonnet), ("boot / tailgate", layout.boot))
            if enabled
        ]
        ui.label(text=f"Steering: {layout.controls}   |   Panels: {', '.join(panels) or 'none'}")
        if layout.doors and self.reference != "blade500":
            ui.prop(self, "front_doors")
        if layout.doors > 2 or self.reference == "blade500":
            ui.prop(self, "rear_doors")
        if layout.bonnet:
            ui.prop(self, "bonnet")
        if layout.boot:
            ui.prop(self, "boot")
        if layout.axles:
            ui.label(text="Zero keeps stock dimensions. Adjust pivots in Edit Mode.", icon="INFO")
            if layout.axles > 1:
                ui.prop(self, "wheel_span")
            if self.family not in ("BICYCLE", "MOTORBIKE"):
                ui.prop(self, "track_width")
        ui.label(text="Review box proxies and assign meshes before export.")

    def execute(self, context):
        cfg = context.scene.btvi_export
        if self.family != "BASIC":
            try:
                require(
                    self.reference in LAYOUTS and LAYOUTS[self.reference].family == self.family,
                    "Choose a matching layout",
                )
                # Existing scripts may still pass the original total seat count.
                seats = self.seats
                if seats == -1 and self.properties.is_property_set("passengers"):
                    seats = self.passengers + int(LAYOUTS[self.reference].seats > 0)
                setup = generate(
                    bpy.path.abspath(self.game),
                    self.reference,
                    front_doors=self.front_doors,
                    rear_doors=self.rear_doors,
                    bonnet=self.bonnet,
                    boot=self.boot,
                    seats=seats,
                    exhaust_side=self.exhaust_side,
                    wheel_span=self.wheel_span,
                    track_width=self.track_width,
                )
            except (OSError, ValueError, KeyError, IndexError, struct.error) as error:
                self.report({"ERROR"}, f"{self.reference}: {error}")
                return {"CANCELLED"}
            create_reference(context, cfg, self.reference, setup)
            self.report(
                {"INFO"},
                f"{self.reference}: {len(setup.joints)} bones, {len(setup.shapes)} editable collision proxies",
            )
            return {"FINISHED"}
        if self.passengers > 3:
            self.report({"ERROR"}, "Basic supports up to three passengers plus the driver")
            return {"CANCELLED"}
        if (
            self.wheelbase >= self.length
            or self.radius * 2 + 0.12 >= self.height
            or self.track <= self.tyre + 0.1
            or self.wheelbase <= self.radius * 2
        ):
            self.report({"ERROR"}, "Check wheelbase, track, tyre dimensions and roof height")
            return {"CANCELLED"}
        # Make room for the entire rotating disc at the axle. Its maximum
        # lateral extent can occur before full lock.
        reach = self.tyre * .5
        top = self.radius * 2 + .035
        if self.wheel_controls:
            angle = min(cfg.steer_limit, math.atan2(self.radius, reach))
            reach = reach * math.cos(angle) + self.radius * math.sin(angle)
            top += cfg.bump_travel
        frame_width = min(self.width, self.track - 2*reach - .06)
        sill = max(self.height * .65, top + .04)
        if frame_width <= .01 or sill + .01 >= self.height:
            self.report({"ERROR"}, "Increase track or roof height, or reduce steering and travel")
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
            bone("chassis_dummy", -Vector(cfg.offset), root)
            bone("bodyshell", -Vector(cfg.offset), root)
            bone("chassis_lowlod", -Vector(cfg.offset), root)
            for x, side in [(-1, "l"), (1, "r")]:
                for y, axle in [(1, "f"), (-1, "r")]:
                    key = "wheel_" + side + axle
                    wheels[key] = (x * self.track / 2, y * self.wheelbase / 2, self.radius)
                    bone(key, wheels[key], root)
            for key in ("wheel_lf", "wheel_lr"):
                bone(key + "_drive", wheels[key], root)
            for i, key in enumerate(BASIC_SEATS[: 1 + self.passengers]):
                x = self.width * 0.21 * (1 if i % 2 else -1)
                y = self.length * (0.04 if i < 2 else -0.13)
                bone(key, (x, y, self.height * 0.42), root)
            # Approximate handles for starting a new model. Stock mode reads actual transforms.
            bone("engine", (0, self.wheelbase * 0.5, self.height * 0.54), root)
            bone("fuel_tank", (-self.width * 0.15, -self.length * 0.08, self.radius), root)
            bone("overheat", (self.width * 0.15, self.length * 0.46, self.height * 0.5), root)
            bone("dashglow", (-self.width * 0.21, self.length * 0.18, self.height * 0.66), root)
            sides = OUTLET_SIDES[self.exhaust_side]
            for key, side in zip(EXHAUST, sides):
                bone(
                    key,
                    (self.width * (0.29 if side == "R" else -0.29), -self.length * 0.49, self.radius),
                    root,
                )
            bone("steeringwheel", (-self.width * 0.21, 0.12 * self.length, self.height * 0.65), root)
            if self.wheel_controls:
                wheel_helpers(data)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
        cfg.armature = ob
        cfg.bounds = None
        col = group(cfg, context)
        floor = self.radius * 0.58
        # A full-width floor through the wheel discs clips the tyres. Put the
        # lower frame between the wheels and the full-width box above them.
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
            tyre = shape(col, "DISC", "VI_" + k, k, pos, (self.tyre * 0.5, self.radius, self.radius), 22)
            if self.wheel_controls:
                tyre.parent = ob
                tyre.parent_type = "BONE"
                tyre.parent_bone = k
                b = data.bones[k]
                tyre.matrix_parent_inverse = (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()
        cfg.check_wheel_travel = self.wheel_controls
        finish_rig(context, cfg, ob, col)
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
        col = group(cfg, context)
        layer = context.view_layer.layer_collection.children.get(col.name)
        if layer and layer.hide_viewport:
            layer.hide_viewport = False
            context.view_layer.update()
        proxy = shape(col, self.kind, "VI_" + self.kind, name, center, half, 10)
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
        layout = self.layout
        layout.operator("btvi.new_rig", icon="ARMATURE_DATA")
        layout.prop(cfg, "authored")
        if not cfg.authored:
            return
        layout.prop(cfg, "armature")
        if cfg.armature and cfg.armature.type == "ARMATURE" and cfg.armature.get("vi_marker_rig"):
            draw_markers(layout, context, cfg.armature)
        layout.prop(cfg, "bounds")
        if cfg.bounds:
            layer = context.view_layer.layer_collection.children.get(cfg.bounds.name)
            if layer:
                layout.prop(layer, "hide_viewport", text="Show collision", invert_checkbox=True)
        row = layout.row(align=True)
        for kind, name in [("BOX", "Box"), ("DISC", "Tyre disc")]:
            row.operator("btvi.new_shape", text=name, icon="ADD").kind = kind
        obj = context.object
        if obj:
            if cfg.armature and cfg.armature.type == "ARMATURE":
                layout.prop_search(obj, "btvi_joint", cfg.armature.data, "bones", text="Rigid bone")
            if obj.type == "MESH" and cfg.bounds and obj.name in cfg.bounds.all_objects:
                layout.prop(obj, "btvi_shape")
                layout.prop(obj, "btvi_mass")
                layout.prop(obj, "btvi_collision_surface")
                if obj.btvi_shape == "BOX" and (
                    obj.btvi_triangle_box or obj.btvi_joint.startswith(("door_", "window_"))
                    or obj.btvi_joint in {"windscreen", "windscreen_r"}
                ):
                    layout.prop(obj, "btvi_triangle_box")
                layout.label(text="Local bounding box · X is the axle")
        layout.label(text="Experimental · no suspension solver", icon="INFO")


classes = (BTVI_OT_new_rig, BTVI_OT_edit_marker, BTVI_OT_new_shape, BTVI_PT_vehicle_rig)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Object.btvi_joint = StringProperty(name="Rigid bone")
    bpy.types.Object.btvi_shape = EnumProperty(
        name="Shape", items=[("NONE", "None", ""), ("BOX", "Box", ""), ("DISC", "Disc", "")]
    )
    bpy.types.Object.btvi_mass = FloatProperty(name="Mass (kg)", default=10, min=0.001, max=100000)
    bpy.types.Object.btvi_triangle_box = BoolProperty(
        name="Triangulate collision box",
        description="Experimental rigid 12-triangle collision for a door or pane with an explicit surface. "
                    "The proxy does not bend with the body cage",
        default=False,
    )
    bpy.types.Object.btvi_collision_surface = EnumProperty(
        name="Collision surface",
        description="Experimental physical contact ID for this primitive, independent of the visible material",
        items=[
            ("AUTO", "Automatic", "Tyre for wheel discs, default for other shapes"),
            ("DEFAULT", "Default · 0000", "Leave this contact unassigned"),
            ("BODY", "Body panel · 3056", "Surface observed on vehicle doors, hoods and exterior panels"),
            ("SIDE_GLASS", "Side glass · 364F", "Surface observed on side windows. Does not create breakable glass"),
            ("WINDSCREEN", "Windscreen · 5DCC", "Surface observed on windscreens. Does not create breakable glass"),
            ("TYRE", "Tyre · 317B", "Surface observed on pickup wheel discs"),
        ],
        default="AUTO",
    )


def unregister():
    for prop in ("btvi_joint", "btvi_shape", "btvi_mass", "btvi_collision_surface", "btvi_triangle_box"):
        delattr(bpy.types.Object, prop)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
