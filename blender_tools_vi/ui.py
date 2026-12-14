import bpy


def mesh_summary(obj):
    if obj is None or obj.type != "MESH":
        return "Select a mesh"
    mesh = obj.data
    return f"{len(mesh.vertices)} vertices, {len(mesh.polygons)} polygons"


class BLENDER_TOOLS_VI_PT_models(bpy.types.Panel):
    bl_label = "Model Inspector"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blender Tools VI"

    def draw(self, context):
        obj = context.active_object
        if obj and obj.type == "MESH":
            self.layout.label(text=obj.name, icon="MESH_DATA")
        self.layout.label(text=mesh_summary(obj))
        self.layout.separator()
        self.layout.label(text="GTA VI file support pending", icon="INFO")


def register():
    bpy.utils.register_class(BLENDER_TOOLS_VI_PT_models)


def unregister():
    bpy.utils.unregister_class(BLENDER_TOOLS_VI_PT_models)
