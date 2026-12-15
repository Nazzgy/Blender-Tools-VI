"""Exercise the actual ZIP in a fresh Blender process."""

import ast
import importlib
import inspect
import sys
import os
import time
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import bpy


def browse(action):
    assert bpy.ops.btvi.browse(action=action) == {"FINISHED"}
    bpy.app.timers.unregister(addon.browser.poll_job)
    deadline = time.monotonic() + 200
    while addon.browser.poll_job() is not None:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert not state.message.startswith("Error:"), state.message
    print(action, state.message)


def choose(predicate):
    state.index = next(i for i, row in enumerate(addon.browser.session.rows) if predicate(row))


def live_test(folder):
    state.game = folder
    browse("SCAN")
    choose(lambda row: row.path == "levels.rpf")
    browse("OPEN")
    choose(lambda row: row.digest == "002d6f243043259c")
    browse("OPEN")
    state.query = ".ZDR"
    assert state.rows and all(item.kind == "zdr" for item in state.rows)
    choose(lambda row: row.kind == "zdr")
    row = addon.browser.session.rows[state.index]
    with TemporaryDirectory() as output:
        state.output = output
        browse("EXTRACT")
        assert (Path(output) / Path(row.path).name).stat().st_size == row.size > 0
    browse("BACK")
    assert addon.browser.session.stack == ["levels.rpf"]
    state.order = "SIZE"
    state.reverse = True
    assert state.rows[0].size_text
    assert addon.browser.session.rows[0].size == max(r.size for r in addon.browser.session.entries)
    state.reverse = False
    state.order = "NAME"
    state.query = "picador"
    browse("FIND")
    assert state.rows[0].name == "picador_hi.zft", state.rows[0].name
    before = set(bpy.data.objects)
    collections = set(bpy.data.collections)
    assert bpy.ops.btvi.import_lods() == {"FINISHED"}, state.message
    parent = bpy.context.scene.collection.children["picador"]
    assert [c["lod"] for c in parent.children] == ["High", "Mid", "Low", "Base", "Batch"]
    counts = []
    for i, coll in enumerate(parent.children):
        assert coll.hide_viewport == coll.hide_render == bool(i)
        meshes = [o for o in coll.all_objects if o.type == "MESH" and o.name.startswith("picador")]
        assert meshes and 4.8 < max(o.dimensions.y for o in meshes) < 5.2
        if coll["lod"] != "Batch":  # Distant ZDR can contain positions and normals only.
            assert all(o.data.uv_layers for o in meshes)
        else:
            assert not any(o.data.uv_layers for o in meshes)
        counts.append(sum(len(o.data.loop_triangles) for o in meshes))
        print("LOD", coll.name, counts[-1], [tuple(round(x, 2) for x in o.dimensions) for o in meshes[:2]])
        if coll["lod"] == "High":
            mats = {m for obj in meshes for m in obj.data.materials if m and m.use_nodes}
            normals = [node for mat in mats for node in mat.node_tree.nodes
                       if node.type == "NORMAL_MAP" and node.outputs["Normal"].is_linked]
            assert normals, "No BC5 normal maps attached"
            maps = {n.inputs["Color"].links[0].from_node.image for n in normals}
            assert {tuple(img.size) for img in maps} >= {(1024, 1024), (512, 256)}
            assert all(img.packed_file and img.colorspace_settings.name == "Non-Color" for img in maps)
            assert all(max(img.pixels[:4096][2::4]) > 0.6 for img in maps)
            spec = [n for m in mats for n in m.node_tree.nodes if n.label.startswith("SpecularTex")]
            assert spec and all(n.image.packed_file for n in spec)
            assert any(n.outputs["Color"].is_linked for n in spec)
            for mat in mats:
                if mat.get("btvi_shader") in addon.browser.lods.materials.MASKS:
                    assert any(n.type == "BSDF_TRANSPARENT" for n in mat.node_tree.nodes)
            print("Verified packed map bindings", len(normals), len(spec))
        if coll["lod"] == "Low":
            # Count only the fragment, excluding the separately supplied wheels.
            body = [o for o in meshes if o.name.startswith("picador_mid.zft_0")]
            assert sum(len(o.data.loop_triangles) for o in body) == 17592
            assert len(meshes) == 10
            assert any(n.image and n.image.packed_file for o in body for m in o.data.materials
                       if m and m.use_nodes for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
        if i < 4:
            assert any(o.type == "ARMATURE" for o in coll.all_objects)
    assert counts[0] > counts[1] > counts[2] > counts[3] > counts[4] > 0
    assert parent["btvi_profile"] == "lod_dist_car_small", parent.get("btvi_error")
    assert tuple(parent["btvi_limits"]) == (8, 25, 65)
    camera = bpy.context.scene.camera
    saved = camera.location.copy()
    parent.btvi_source = "CAMERA"
    parent.btvi_auto = True
    for distance, label in [(7, "High"), (8, "Mid"), (25, "Low"), (65, "Base"), (4, "High")]:
        camera.location = (distance, 0, 0)
        bpy.context.view_layer.update()
        addon.ui.refresh()
        assert [c["lod"] for c in parent.children if not c.hide_viewport] == [label]
        assert [c["lod"] for c in parent.children if not c.hide_render] == [label]
    for choice, expected in (("LARGE", "High"), ("SMALL", "Mid"), ("GAME", "Mid")):
        camera.location = (9, 0, 0)
        bpy.context.view_layer.update()
        parent.btvi_override = choice
        addon.ui.refresh()
        assert [c["lod"] for c in parent.children if not c.hide_viewport] == [expected]
        assert tuple(parent["btvi_limits"]) == (8, 25, 65)
    print("Verified profile override at 9 m")
    camera.location = (4, 0, 0)
    parent.btvi_anchor.location.x = 40
    bpy.context.view_layer.update()
    addon.ui.refresh()
    assert [c["lod"] for c in parent.children if not c.hide_viewport] == ["Low"]
    camera.location = saved
    print("Verified Picador profile, camera thresholds and translated origin")
    for target in parent.children:
        assert bpy.ops.btvi.show_lod(model=parent.name, level=target.name) == {"FINISHED"}
        assert not parent.btvi_auto
        assert [c for c in parent.children if not c.hide_viewport] == [target]
        assert [c for c in parent.children if not c.hide_render] == [target]
    assert before <= set(bpy.data.objects)
    bpy.data.batch_remove(ids=list((set(bpy.data.objects)-before) | (set(bpy.data.collections)-collections)))
    browse("LOCATE")
    assert state.rows[state.index].name == "picador_hi.zft"
    assert addon.browser.session.stack[-1].endswith("vehicles_cars_pickup.rpf")
    print("Located", state.rows[state.index].name)
    if os.getenv("BTVI_SIXNG") and os.getenv("BTVI_WORK"):
        options = (Path(os.environ["BTVI_SIXNG"]), Path(os.environ["BTVI_WORK"]), 14)
        parent = addon.browser.lods.load(bpy.context, addon.browser.session, state, addon.browser.rpf.DEFAULT, options)
        assert parent["btvi_configuration"] == 14
        assert [c["lod"] for c in parent.children] == ["High", "Mid", "Low", "Base", "Batch"]
        high = parent.children[0]
        assert high["btvi_surfaces"] > 0
        mats = {m for obj in high.all_objects if obj.type == "MESH" for m in obj.data.materials if m}
        assert any("VI Low" in o.data.attributes for o in high.all_objects if o.type == "MESH")
        assert any(n.label == "Part surface range" for m in mats for n in m.node_tree.nodes)
        assert any(n.label == "SpecularTex" and n.outputs["Color"].is_linked
                   for m in mats for n in m.node_tree.nodes)
        assert all(n.image.packed_file for m in mats for n in m.node_tree.nodes
                   if n.type == "TEX_IMAGE" and n.image)
        print("Verified configured Picador and packed shader maps", high["btvi_surfaces"])
        bpy.data.batch_remove(ids=list((set(bpy.data.objects)-before) | (set(bpy.data.collections)-collections)))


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
    # Background Blender does not draw panels. Check UI calls against its actual RNA.
    for node in ast.walk(ast.parse(inspect.getsource(addon.browser))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "template_list":
                params = bpy.types.UILayout.bl_rna.functions["template_list"].parameters
                assert all(kw.arg in params for kw in node.keywords)
    objects = set(bpy.context.scene.objects)
    assert addon.ui.mesh_summary(None) == "Select a mesh"
    cube = bpy.context.active_object
    assert addon.ui.mesh_summary(cube) == "8 vertices, 6 polygons"
    assert addon.ui.mesh_summary(bpy.context.scene.camera) == "Select a mesh"
    for cycle in range(2):
        addon.register()
        try:
            state = bpy.context.window_manager.btvi_browser
            state.game = root
            browse("SCAN")
            assert not state.rows
            if cycle == 0 and os.getenv("BTVI_TEST_GAME"):
                live_test(os.environ["BTVI_TEST_GAME"])
            assert bpy.types.BLENDER_TOOLS_VI_PT_models is addon.ui.BLENDER_TOOLS_VI_PT_models
        finally:
            addon.unregister()
        assert not hasattr(bpy.types, "BLENDER_TOOLS_VI_PT_models")
        assert set(bpy.context.scene.objects) == objects
print("Blender Tools VI smoke test passed")
