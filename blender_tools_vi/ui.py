import bpy

from . import profiles


def distance_to(context, parent):
    anchor = parent.btvi_anchor
    if not anchor:
        return None
    if parent.btvi_source == "CAMERA":
        camera = context.scene.camera
        if not camera:
            return None
        eye = camera.matrix_world.translation
    else:
        if not context.screen:
            return None
        views = [area for area in context.screen.areas if area.type == "VIEW_3D"]
        if not views:
            return None
        space = max(views, key=lambda a: a.width * a.height).spaces.active
        region = space.region_3d
        if region.view_perspective == "CAMERA" and space.camera:
            eye = space.camera.matrix_world.translation
        else:
            eye = region.view_matrix.inverted_safe().translation
    return (eye - anchor.matrix_world.translation).length * context.scene.unit_settings.scale_length


def thresholds(parent):
    return parent.get("btvi_" + parent.btvi_override, parent["btvi_limits"])


def complete(parent):
    return "btvi_limits" in parent and all(
        any(c.get("lod") == label for c in parent.children) for label in profiles.LEVELS)


def show(parent, target):
    for child in parent.children:
        if child.get("lod"):
            hidden = child != target
            if child.hide_viewport != hidden:
                child.hide_viewport = hidden
            if child.hide_render != hidden:
                child.hide_render = hidden


def refresh():
    # A timer also catches navigation, which does not update the dependency graph.
    context = bpy.context
    if (not context.scene or context.mode != "OBJECT" or bpy.app.is_job_running("RENDER")):
        return 0.25
    active = False
    for parent in context.scene.collection.children:
        if not parent.btvi_auto or not parent.get("btvi_model") or not complete(parent):
            continue
        distance = distance_to(context, parent)
        if distance is None:
            continue
        active = True
        label = profiles.choose(distance, thresholds(parent))
        target = next(c for c in parent.children if c.get("lod") == label)
        show(parent, target)
    return 0.1 if active else 0.3



def mesh_summary(obj):
    if obj is None or obj.type != "MESH":
        return "Select a mesh"
    mesh = obj.data
    return f"{len(mesh.vertices)} vertices, {len(mesh.polygons)} polygons"


class BTVI_OT_show_lod(bpy.types.Operator):
    bl_idname = "btvi.show_lod"
    bl_label = "Show only this LOD in viewport and render"
    bl_options = {"UNDO"}
    model: bpy.props.StringProperty()
    level: bpy.props.StringProperty()

    def execute(self, context):
        parent = context.scene.collection.children.get(self.model)
        if not parent or not parent.get("btvi_model") or self.level not in parent.children:
            return {"CANCELLED"}
        parent.btvi_auto = False
        show(parent, parent.children[self.level])
        context.view_layer.update()
        meshes = [o for o in parent.children[self.level].all_objects
                  if o.type == "MESH" and o.visible_get()]
        if meshes and context.mode == "OBJECT":
            for obj in context.selected_objects:
                obj.select_set(False)
            for obj in meshes:
                obj.select_set(True)
            context.view_layer.objects.active = max(meshes, key=lambda o: len(o.data.vertices))
        return {"FINISHED"}


class BLENDER_TOOLS_VI_PT_models(bpy.types.Panel):
    bl_label = "Model Inspector"
    bl_order = 0
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Tools VI"

    def draw(self, context):
        obj = context.active_object
        if obj and obj.type == "MESH":
            self.layout.label(text=obj.name, icon="MESH_DATA")
        self.layout.label(text=mesh_summary(obj))
        for parent in context.scene.collection.children:
            if not parent.get("btvi_model"):
                continue
            box = self.layout.box()
            box.label(text=parent.name, icon="OUTLINER_COLLECTION")
            if "btvi_configuration" in parent:
                box.label(text=f"Vehicle configuration {parent['btvi_configuration']}")
            if parent.get("btvi_missing_textures"):
                count = len(parent["btvi_missing_textures"].split(", "))
                box.label(text=f"Unresolved texture IDs: {count}", icon="INFO")
            if parent.get("btvi_notes"):
                box.label(text=parent["btvi_notes"],icon="INFO")
            if "btvi_limits" in parent:
                a, b, c = thresholds(parent)
                box.label(text="Game: " + parent["btvi_profile"])
                if "btvi_SMALL" in parent and "btvi_LARGE" in parent:
                    box.prop(parent, "btvi_override", text="Profile")
                box.label(text=f"High < {a} m   Mid < {b} m   Low < {c} m")
                box.label(text=f"Base from {c} m   |   Batch is manual")
                if complete(parent) and parent.btvi_anchor:
                    box.prop(parent, "btvi_auto", text="Auto LOD")
                    box.prop(parent, "btvi_source", expand=True)
                    distance = distance_to(context, parent)
                    if distance is not None:
                        box.label(text=f"Distance: {distance:.2f} m")
                    else:
                        box.label(text="No camera or viewport available", icon="INFO")
                    if parent.btvi_auto and context.mode != "OBJECT":
                        box.label(text="Paused outside Object Mode", icon="INFO")
                else:
                    box.label(text="Missing LOD or origin: manual only", icon="INFO")
            elif parent.get("btvi_error"):
                box.label(text="No vehicle LOD profile: manual only", icon="INFO")
            row = box.row(align=True)
            for child in parent.children:
                if child.get("lod") == "Batch":
                    row = box.row(align=True)
                if child.get("lod"):
                    op = row.operator("btvi.show_lod", text=child["lod"], depress=not child.hide_viewport)
                    op.model = parent.name
                    op.level = child.name
            if parent.get("btvi_donor") and parent.get("btvi_variants"):
                op = box.operator("btvi.stock_clone", icon="EXPORT")
                op.donor = parent["btvi_donor"]


def register():
    bpy.types.Collection.btvi_anchor = bpy.props.PointerProperty(type=bpy.types.Object)
    bpy.types.Collection.btvi_auto = bpy.props.BoolProperty(
        name="Auto LOD", default=False,
        description="Preview vehicle distances in Object Mode. Selecting any level returns to manual mode")
    bpy.types.Collection.btvi_override = bpy.props.EnumProperty(
        name="LOD profile", items=[
            ("GAME", "From game", "Use the vehicle's configured profile"),
            ("SMALL", "Car Small", "Preview the small car profile from assetlods"),
            ("LARGE", "Car Large", "Preview the large car profile from assetlods")])
    bpy.types.Collection.btvi_source = bpy.props.EnumProperty(
        name="Distance source", items=[
            ("VIEW", "Viewport", "Use the largest 3D viewport in this window"),
            ("CAMERA", "Scene Camera", "Use the active scene camera")])
    bpy.app.timers.register(refresh, first_interval=0.3, persistent=True)
    bpy.utils.register_class(BTVI_OT_show_lod)
    bpy.utils.register_class(BLENDER_TOOLS_VI_PT_models)


def unregister():
    if bpy.app.timers.is_registered(refresh):
        bpy.app.timers.unregister(refresh)
    del bpy.types.Collection.btvi_auto
    del bpy.types.Collection.btvi_override
    del bpy.types.Collection.btvi_source
    del bpy.types.Collection.btvi_anchor
    bpy.utils.unregister_class(BLENDER_TOOLS_VI_PT_models)
    bpy.utils.unregister_class(BTVI_OT_show_lod)
