"""Exercise the actual ZIP in a fresh Blender process."""

import importlib
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bpy


archive = Path(sys.argv[sys.argv.index("--") + 1])
with TemporaryDirectory() as root:
    with ZipFile(archive) as package:
        with package.open("blender_manifest.toml") as stream:
            manifest = tomllib.load(stream)
        assert manifest["id"] == "blender_tools_vi"
        assert manifest["name"] == "Blender Tools VI"
        package.extractall(Path(root) / "blender_tools_vi")
    sys.path.insert(0, root)
    addon = importlib.import_module("blender_tools_vi")
    assert Path(addon.__file__).is_relative_to(root)
    assert addon.ui.BLENDER_TOOLS_VI_PT_models.bl_category == manifest["name"]
    objects = set(bpy.context.scene.objects)
    assert addon.ui.mesh_summary(None) == "Select a mesh"
    cube = bpy.context.active_object
    assert addon.ui.mesh_summary(cube) == "8 vertices, 6 polygons"
    assert addon.ui.mesh_summary(bpy.context.scene.camera) == "Select a mesh"
    for _ in range(2):
        addon.register()
        try:
            assert bpy.types.BLENDER_TOOLS_VI_PT_models is addon.ui.BLENDER_TOOLS_VI_PT_models
        finally:
            addon.unregister()
        assert not hasattr(bpy.types, "BLENDER_TOOLS_VI_PT_models")
        assert set(bpy.context.scene.objects) == objects
print("Blender Tools VI smoke test passed")
