"""Blender material and validation controls for vehicle export."""

import json
import math
import traceback
import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from . import shader_plan as sp
from . import vehicle_export
from . import rig_ui, wheel_preview

ITEMS = [
    (key, title, f"{name}.sps / draw bucket {bucket}")
    for key, (title, name, bucket) in sp.PRESETS.items()
]
AUTO = [("AUTO", "From material", "Infer a supported vehicle preset from the live node graph")] + ITEMS
INPUTS = [
    ("Base Color", "Colour", "sRGB colour and optional alpha"),
    ("Normal", "Normal", "Non-Color tangent-space normal map"),
    ("Roughness", "Surface", "Non-Color. R is metallic, G is roughness"),
    ("Emission Color", "Emission", "sRGB light colours"),
]


class BTVI_Surface(bpy.types.PropertyGroup):
    preset: EnumProperty(name="Shader", items=AUTO, default="AUTO")
    shared_damage: BoolProperty(
        name="Use shared damage textures",
        description="Experimental 1.0.2.1 references for two-layer body paint or window glass. "
                    "Window maps also encode the pane and face side for standard pickup windows",
        default=False,
    )
    part_id: IntProperty(
        name="Surface ID",
        min=0,
        max=255,
        default=2,
        description="Layered vehicle material index in COLOR0 alpha",
    )
    override_fresnel: BoolProperty(name="Set Fresnel", default=False)
    fresnel: FloatProperty(name="Fresnel", default=0)
    layer_uv: FloatProperty(name="Layer 0 UV selector", default=1)


class BTVI_Package(bpy.types.PropertyGroup):
    template_free: BoolProperty(
        name="Build without a template",
        description="Experimental offline export from scene meshes, materials, rig and collision only",
        default=False,
    )
    damage_grid: BoolProperty(
        name="Body deformation grid",
        description="Build an experimental shared cage for the body across all four LODs",
        default=False,
    )
    panel_deformation: BoolProperty(
        name="Deform hinged hood and rear gate",
        description="Build paired panel grids for bonnet and boot meshes on the body grid. "
                    "Requires authored hinge limits. Experimental",
        default=False,
    )
    turn_right_wheels: BoolProperty(
        name="Turn right wheel meshes 180°",
        description="Export outward-facing right rims and tyres with the same local facing as the left wheels. "
                    "Only use for integrated wheel meshes on vehicles that turn the right wheels in game",
        default=False,
    )
    window_maps: BoolProperty(
        name="Generate window shatter maps",
        description="Build experimental per-pane damage maps from glass meshes, matching window bones and glass colliders",
        default=False,
    )
    check_wheel_travel: BoolProperty(
        name="Check steering and suspension",
        description="Check tyre discs against other boxes throughout the selected range in model space",
        default=False,
    )
    steer_limit: FloatProperty(
        name="Steering each way", subtype="ANGLE", unit="ROTATION",
        default=math.radians(30), min=0, max=math.pi / 2,
        description="Front tyre angle around each wheel pivot, measured from straight ahead",
    )
    bump_travel: FloatProperty(
        name="Compression", subtype="DISTANCE", unit="LENGTH", min=0, max=2, default=.075,
        description="Upward travel from the rest pose along the vehicle Z axis",
    )
    droop_travel: FloatProperty(
        name="Droop", subtype="DISTANCE", unit="LENGTH", min=0, max=2, default=.060,
        description="Downward travel from the rest pose along the vehicle Z axis",
    )
    physics_summary: StringProperty(options={"SKIP_SAVE"})
    authored: BoolProperty(name="Export authored rig and collision", default=False)
    armature: PointerProperty(
        name="Armature", type=bpy.types.Object, poll=lambda self, obj: obj.type == "ARMATURE"
    )
    bounds: PointerProperty(name="Collision", type=bpy.types.Collection)
    template_id: StringProperty(
        name="Template ID", description="Source file stem. Empty uses the output ID"
    )
    stem: StringProperty(
        name="Vehicle ID", description="Output ID for ZFT files, internal names and embedded textures"
    )
    prefix: StringProperty(name="Collection prefix", default="Vehicle")
    high: PointerProperty(type=bpy.types.Collection, name="High")
    mid: PointerProperty(type=bpy.types.Collection, name="Mid")
    low: PointerProperty(type=bpy.types.Collection, name="Low")
    base: PointerProperty(type=bpy.types.Collection, name="Base")
    offset: FloatVectorProperty(name="Origin offset", size=3, subtype="TRANSLATION", unit="LENGTH")
    source: StringProperty(
        name="Template", subtype="DIR_PATH", description="Folder with High, Mid and Base ZFT files"
    )
    output: StringProperty(
        name="New folder", subtype="DIR_PATH", description="A new directory under an existing folder"
    )
    mid_limit: IntProperty(name="Mid / Low limit", default=1024, min=4, max=4096)
    base_limit: IntProperty(name="Base limit", default=512, min=4, max=4096)
    message: StringProperty(options={"SKIP_SAVE"})


def selected(context):
    return context.object.active_material if context.object and context.object.type == "MESH" else None


def preview_default(b, preset):
    if preset in sp.EMISSION:
        b.inputs["Emission Strength"].default_value = 1
    if preset == "GLASS":
        b.inputs["Alpha"].default_value = 0.32
        b.inputs["Roughness"].default_value = 0.05
        b.inputs["Base Color"].default_value = (0.06, 0.09, 0.11, 1)
    if preset == "TYRE":
        b.inputs["Base Color"].default_value = (0.025, 0.025, 0.025, 1)
        b.inputs["Roughness"].default_value = 0.78
    if preset in ("BODY", "STANDARD"):
        b.inputs["Roughness"].default_value = 0.3
        b.inputs["Coat Weight"].default_value = 0.75


class BTVI_OT_shader(bpy.types.Operator):
    bl_idname = "btvi.shader"
    bl_label = "Create Vehicle Shader"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Create a new material or convert a copy of the active Principled graph"
    convert: BoolProperty(default=False)
    preset: EnumProperty(name="Shader", items=ITEMS)
    bl_property = "preset"

    @classmethod
    def poll(cls, context):
        return context.object and context.object.type == "MESH" and context.mode == "OBJECT"

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        obj = context.object
        source = selected(context)
        if self.convert:
            try:
                sp.principled(source)
            except ValueError as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            mat = source.copy()
            mat.name = source.name + " | VI"
        else:
            mat = bpy.data.materials.new("VI | " + sp.PRESETS[self.preset][0])
            mat.use_nodes = True
            preview_default(sp.principled(mat), self.preset)
        mat.btvi_surface.preset = self.preset
        sp.principled(mat).label = sp.PRESETS[self.preset][1]
        if self.convert:
            obj.material_slots[obj.active_material_index].link = "OBJECT"
            obj.active_material = mat
        else:
            obj.data.materials.append(mat)
            obj.active_material_index = len(obj.material_slots) - 1
        return {"FINISHED"}


class BTVI_OT_map(bpy.types.Operator):
    bl_idname = "btvi.map"
    bl_label = "Add Shader Texture"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Connect an image texture to an unoccupied input of the vehicle material"
    socket: EnumProperty(items=INPUTS)

    def execute(self, context):
        mat = selected(context)
        b = sp.principled(mat)
        tree = mat.node_tree
        inp = b.inputs[self.socket]
        if inp.is_linked or (self.socket == "Roughness" and b.inputs["Metallic"].is_linked):
            self.report({"ERROR"}, "Disconnect this input in the Shader Editor before replacing it")
            return {"CANCELLED"}
        row = [k[0] for k in INPUTS].index(self.socket)
        n = tree.nodes.new("ShaderNodeTexImage")
        n.label = INPUTS[row][1] + " | VI"
        n.location = (b.location.x - 620, b.location.y - 360 * row)
        if context.object.data.uv_layers:
            uv = tree.nodes.new("ShaderNodeUVMap")
            uv.uv_map = context.object.data.uv_layers.active.name
            uv.location = (n.location.x - 240, n.location.y)
            tree.links.new(uv.outputs[0], n.inputs["Vector"])
        src = n.outputs["Color"]
        if self.socket == "Normal":
            normal = tree.nodes.new("ShaderNodeNormalMap")
            normal.location = (n.location.x + 330, n.location.y)
            tree.links.new(src, normal.inputs["Color"])
            src = normal.outputs["Normal"]
        elif self.socket == "Roughness":
            split = tree.nodes.new("ShaderNodeSeparateColor")
            split.location = (n.location.x + 330, n.location.y)
            tree.links.new(src, split.inputs[0])
            tree.links.new(split.outputs[0], b.inputs["Metallic"])
            src = split.outputs[1]
        elif (
            self.socket == "Base Color"
            and sp.PRESETS[sp.role(mat)][2] in (1, 2, 3)
            and not b.inputs["Alpha"].is_linked
        ):
            tree.links.new(n.outputs["Alpha"], b.inputs["Alpha"])
        tree.links.new(src, inp)
        tree.nodes.active = n
        return {"FINISHED"}


class BTVI_OT_export_vehicle(bpy.types.Operator):
    bl_idname = "btvi.export_vehicle"
    bl_label = "Export Vehicle"
    bl_description = "Write three ZFT models with embedded textures to a new folder"
    validate_only: BoolProperty(default=False, options={"SKIP_SAVE"})

    def execute(self, context):
        cfg = context.scene.btvi_export
        cfg.message = ""
        cfg.physics_summary = ""
        try:
            result = vehicle_export.run(cfg, self.validate_only)
            if not self.validate_only:
                # The output folder is ready for an archive editor. Keep diagnostics in Blender.
                report = bpy.data.texts.new("VI Export " + cfg.stem)
                report.write(json.dumps(result, indent=2, ensure_ascii=False))
                report.cursor_set(0)
            total = sum(result["levels"].values())
            cfg.message = (
                f"Inputs checked. {total:,} triangles"
                if self.validate_only
                else f"Verified {len(result['files'])} files. {total:,} triangles"
            )
            if cfg.template_free:
                cfg.message += " Offline checks only. Runtime support unverified."
            lines = []
            if "damage_grid" in result:
                grid = result["damage_grid"]
                lines.append(f"{grid['nodes']} nodes · {grid['cells']} cells · {grid['regions']} regions")
            if result.get("wheel_clearance"):
                lines.append("Rest clearance")
            for wheel in result.get("wheel_clearance", []):
                gap = wheel["clearance_m"]
                name = wheel["bone"]
                if gap is not None:
                    warning = "! " if gap < 0 else ""
                    lines.append(f"{warning}{name}  {gap*1000:+.1f} mm  {wheel['nearest_shape']}")
                if wheel["pivot_error_m"] > .001:
                    lines.append(f"! {name}  pivot offset {wheel['pivot_error_m']*1000:.1f} mm")
            if "wheel_travel" in result:
                travel = result["wheel_travel"]
                lines.append(
                    f"Travel  ±{travel['steer_limit_deg']:.1f}°  "
                    f"+{travel['compression_m']*1000:.0f} / −{travel['droop_m']*1000:.0f} mm"
                )
                if not travel["wheels"]:
                    lines.append("! No tyre discs on wheel joints")
                for wheel in travel["wheels"]:
                    name = wheel["bone"]
                    if wheel["clearance_m"] is None:
                        lines.append(f"! {name}  no box to check")
                        continue
                    warning = "! " if wheel["lower_bound_m"] <= 0 else ""
                    lines.append(
                        f"{warning}{name}  {wheel['clearance_m']*1000:+.1f} mm  "
                        f"at {wheel['steer_deg']:+.1f}° / {wheel['travel_m']*1000:+.0f} mm"
                    )
                    lines.append(f"    {wheel['nearest_shape']}")
                    if warning and wheel["clearance_m"] >= 0:
                        lines.append("! Contact possible within tolerance")
            cfg.physics_summary = "\n".join(lines)
        except Exception as e:
            traceback.print_exc()
            cfg.message = str(e) or type(e).__name__
            self.report({"ERROR"}, cfg.message)
            return {"CANCELLED"}
        if any(line.startswith("! ") for line in lines):
            self.report({"WARNING"}, "Check wheel clearance and pivot offsets in Vehicle Export")
        else:
            self.report({"INFO"}, cfg.message)
        return {"FINISHED"}


def draw_material(layout, context):
    layout.use_property_split = False
    row = layout.row(align=True)
    row.operator("btvi.shader", text="Create", icon="ADD").convert = False
    if selected(context):
        row.operator("btvi.shader", text="Convert Copy", icon="DUPLICATE").convert = True
    mat = selected(context)
    if not mat:
        layout.label(text="Select a mesh and create a material.")
        return
    layout.template_ID(context.object, "active_material")
    try:
        bs = sp.principled(mat)
        preset = sp.role(mat)
    except ValueError:
        layout.label(text="Use a Principled material", icon="INFO")
        return
    opts = mat.btvi_surface
    layout.prop(opts, "preset")
    _, effect, bucket = sp.PRESETS[preset]
    layout.label(text=effect, icon="MATERIAL")
    layout.label(text=f"0x{sp.joaat(effect):08X}   /   Bucket {bucket}")
    layered = "2lyr" in effect
    labels = {
        "Base Color": "Lyr0DiffuseTex" if layered else "DiffuseTex",
        "Normal": "Lyr0NormalTex" if layered else "BumpTex",
        "Roughness": "Lyr0MaterialATex" if layered else "SpecularTex",
        "Emission Color": "EmissiveTex",
    }
    box = layout.box()
    box.label(text="Texture inputs", icon="TEXTURE")
    seen = set()
    for socket, label, tip in INPUTS:
        inp = bs.inputs[socket]
        if socket == "Emission Color" and preset not in sp.EMISSION and not inp.is_linked:
            continue
        try:
            nodes = list(sp.images(inp))
        except ValueError as e:
            box.label(text=str(e), icon="ERROR")
            continue
        if not nodes:
            if not inp.is_linked:
                row = box.row(align=True)
                if socket != "Normal":
                    row.prop(inp, "default_value", text=label)
                row.operator(
                    "btvi.map", text="Add " + label if socket == "Normal" else "", icon="ADD"
                ).socket = socket
            continue
        for n in nodes:
            if n in seen:
                continue
            seen.add(n)
            box.label(
                text=labels[socket]
                + "  /  "
                + ("Non-Color" if socket in ("Normal", "Roughness") else "sRGB")
            )
            box.template_ID(n, "image", open="image.open")
            if n.image:
                box.prop(n.image.colorspace_settings, "name", text="Colour space")
            vector = n.inputs["Vector"]
            if vector.is_linked and vector.links[0].from_node.type == "UVMAP":
                box.prop_search(
                    vector.links[0].from_node, "uv_map", context.object.data, "uv_layers", text="UV"
                )
                continue
            try:
                idx, scale, bias = sp.texture_uv_binding(context.object.data, n)
                box.label(text="UV · " + context.object.data.uv_layers[idx].name)
            except ValueError as e:
                box.label(text=str(e), icon="ERROR")
    if not bs.inputs["Metallic"].is_linked:
        box.prop(bs.inputs["Metallic"], "default_value", text="Metallic")
    if not bs.inputs["Alpha"].is_linked:
        box.prop(bs.inputs["Alpha"], "default_value", text="Alpha")
    if preset in sp.EMISSION:
        box.prop(bs.inputs["Emission Strength"], "default_value", text="Emission strength")
    if bs.inputs["Normal"].is_linked:
        nd = bs.inputs["Normal"].links[0].from_node
        if nd.type == "NORMAL_MAP":
            box.prop(nd.inputs["Strength"], "default_value", text="Bumpiness")
    if layered:
        layout.prop(opts, "part_id")
        layout.prop(opts, "layer_uv")
    if preset in {"BODY", "GLASS"} or opts.shared_damage:
        layout.prop(opts, "shared_damage")
    layout.prop(opts, "override_fresnel")
    if opts.override_fresnel:
        layout.prop(opts, "fresnel")


class BTVI_PT_shaders(bpy.types.Panel):
    bl_label = "Vehicle Shaders"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Tools VI"
    bl_order = 1

    def draw(self, context):
        draw_material(self.layout, context)


class BTVI_PT_material(bpy.types.Panel):
    bl_label = "Blender Tools VI"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"

    @classmethod
    def poll(cls, context):
        return bool(selected(context))

    def draw(self, context):
        draw_material(self.layout, context)


class BTVI_PT_export(bpy.types.Panel):
    bl_label = "Vehicle Export"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Tools VI"
    bl_order = 3

    def draw(self, context):
        cfg = context.scene.btvi_export
        layout = self.layout
        layout.prop(cfg, "template_free")
        if cfg.template_free:
            layout.label(text="Experimental · offline readback only", icon="ERROR")
            layout.prop(cfg, "authored")
            layout.prop(cfg, "armature")
            layout.prop(cfg, "bounds")
            layout.prop(cfg, "damage_grid")
            if cfg.damage_grid:
                layout.prop(cfg, "panel_deformation")
            layout.prop(cfg, "turn_right_wheels")
            layout.prop(cfg, "window_maps")
        else:
            layout.prop(cfg, "source")
            layout.prop(cfg, "template_id")
        layout.prop(cfg, "stem")
        box = layout.box()
        box.label(text="Rest meshes · rigid bones")
        for key in ("high", "mid", "low", "base"):
            box.prop(cfg, key)
        box.prop(cfg, "offset")
        box.prop(cfg, "mid_limit")
        box.prop(cfg, "base_limit")
        if cfg.authored:
            box = layout.box()
            box.prop(cfg, "check_wheel_travel")
            if cfg.check_wheel_travel:
                box.label(text="Test limits only · vehicle axes")
                box.prop(cfg, "steer_limit")
                box.prop(cfg, "bump_travel")
                box.prop(cfg, "droop_travel")
                wheel_preview.draw(box, cfg)
        layout.label(text="3 ZFT files · embedded textures")
        if not cfg.template_free:
            layout.label(text="Scene rig and collision" if cfg.authored else "Retains template rig and physics")
        layout.prop(cfg, "output")
        layout.operator("btvi.export_vehicle", text="Check Inputs", icon="CHECKMARK").validate_only = True
        layout.operator("btvi.export_vehicle", icon="EXPORT").validate_only = False
        if cfg.message:
            import textwrap

            for line in textwrap.wrap(cfg.message, 42):
                layout.label(text=line)
        if cfg.physics_summary:
            box = layout.box()
            box.label(text="Last physics check", icon="PHYSICS")
            for line in cfg.physics_summary.splitlines():
                row = box.row()
                row.alert = line.startswith("! ")
                row.label(text=line.removeprefix("! "))


CLASSES = (
    BTVI_Surface,
    BTVI_Package,
    BTVI_OT_shader,
    BTVI_OT_map,
    BTVI_OT_export_vehicle,
    BTVI_PT_shaders,
    BTVI_PT_material,
    BTVI_PT_export,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Material.btvi_surface = PointerProperty(type=BTVI_Surface)
    bpy.types.Scene.btvi_export = PointerProperty(type=BTVI_Package)
    rig_ui.register()
    wheel_preview.register()


def unregister():
    wheel_preview.unregister()
    rig_ui.unregister()
    del bpy.types.Scene.btvi_export
    del bpy.types.Material.btvi_surface
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
