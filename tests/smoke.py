"""Exercise the actual ZIP in a fresh Blender process."""

import ast
import hashlib
import json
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


def check_door(high):
    """Pose a donor in memory and verify the opposite side stays at rest."""
    import numpy as np
    arm = next(o for o in high.objects if o.type == "ARMATURE")
    door = arm.pose.bones["door_dside_f"]
    assert door.parent.name == "door_droop_dside_f"
    assert arm.data.bones["wheel_lf"].head_local.y > 0
    assert arm.data.bones["wheel_lr"].head_local.y < 0
    meshes = [o for o in high.objects if o.type == "MESH" and o.name.startswith("picador")]

    def coords():
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        result = []
        for obj in meshes:
            data = obj.evaluated_get(graph).data
            xyz = np.empty(3 * len(data.vertices), np.float32)
            data.vertices.foreach_get("co", xyz)
            result.append(xyz.reshape(-1, 3))
        return np.concatenate(result)

    rest = coords()
    initial = door.matrix_basis.copy()
    try:
        from mathutils import Matrix
        door.matrix_basis = Matrix.Rotation(-0.3, 4, "Z")
        moved = np.linalg.norm(coords() - rest, axis=1) > 0.001
        print("Door probe", int(moved.sum()), "vertices moved")
        assert moved.sum() > 100
        assert not moved[rest[:, 0] > 0.3].any()
    finally:
        door.matrix_basis = initial
    assert np.allclose(rest, coords(), atol=1e-5)


def live_test(folder):
    state.game = folder
    browse("SCAN")
    choose(lambda row: row.path == "levels.rpf")
    browse("OPEN")
    state.query = "vehicles_cars_pickup"
    browse("OPEN")
    assert len(state.rows)==7474
    state.query = "picador_mid.zft"
    choose(lambda row: row.path=="picador_mid.zft")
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
    state.config_index = 14
    assert bpy.ops.btvi.import_lods() == {"FINISHED"}, state.message
    parent = bpy.context.scene.collection.children["picador"]
    assert parent["btvi_configuration"] == 14 and parent["btvi_variants"] == 21
    with TemporaryDirectory() as output:
        assert bpy.ops.btvi.stock_clone(donor=parent["btvi_donor"], target="btvipic",
                                        directory=output) == {"FINISHED"}
        report = json.loads((Path(output) / "btvipic.btvi-clone.json").read_text())
        assert report["model_key"] == "057143e075f87f7a"
        assert report["planned_lod_order"] == ["btvipic_hi", "btvipic_mid", "btvipic"]
        assert report["registry_trial"]["donor_preserved"]
        assert report["registry_trial"]["candidate_resolved"]
        assert not report["installed"] and not report["spawned"]
        assert len(report["metadata_plan"]) == 3
        with ZipFile(Path(output) / "btvipic.o6veh") as pack:
            assert pack.testzip() is None
            for entry in report["bodies"]:
                raw = pack.read(entry["source"] + ".bin")
                assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
        print("Verified offline stock copy and independent class registry lookups")
    expected = [("High",114308),("Mid",64841),("Low",17592),("Base",2444),
                ("Batch",588),("Batch 2",294),("Batch 3",147)]
    assert [c["lod"] for c in parent.children] == [label for label,_ in expected]
    for i, coll in enumerate(parent.children):
        assert coll.hide_viewport == coll.hide_render == bool(i)
        meshes = [o for o in coll.objects if o.type=="MESH" and o.name.startswith("picador")]
        count = sum(len(o.data.polygons) for o in meshes)
        assert count == expected[i][1], (coll.name, count)
        for obj in meshes:
            # Apply the packed stream scale and offset before permuting axes.
            assert all(abs(v) < 3.2 for corner in obj.bound_box for v in corner), obj.name
        if not i:
            assert max(obj.dimensions.y for obj in meshes) > 4.7
        if i < 4:
            assert len([o for o in coll.objects if o.name.startswith("tyre_")]) == 4
            assert any(o.type=="ARMATURE" and len(o.data.bones)==296 for o in coll.objects)
            # Only water stencil passes omit UVs on the three detailed levels.
            no_uv = [o.data.materials[0]["btvi_shader"] for o in meshes if not o.data.uv_layers]
            assert no_uv == (["fc34f08b"]*2 if i < 3 else []), no_uv
        print("Native", coll.name, count)
    high = parent.children[0]
    check_door(high)
    mats = {m for obj in high.objects if obj.type=="MESH" for m in obj.data.materials}
    nodes = [n for m in mats for n in m.node_tree.nodes]
    assert all(n.image and n.image.packed_file for n in nodes if n.type=="TEX_IMAGE")
    assert any(n.label=="SpecularTex" and n.outputs["Color"].is_linked for n in nodes)
    assert addon.browser.lods.profiles.joaat("lyr0normaltex") == 0x84C69350
    # Single-mip constants start at zero, even when they could fit in a shared tail.
    from blender_tools_vi.textures import layout
    assert layout(4,4,71,1,1,0)[0][0][5:7] == (0,0)
    assert layout(4,4,71,1,2,0)[0][0][5:7] == (16,0)
    maps = {n.label: n for n in nodes if n.type == "TEX_IMAGE" and n.image}
    assert any(n.type=="TEX_IMAGE" and n.label=="Lyr0DiffuseTex" and tuple(n.image.size)==(2048,2048)
               and n.outputs["Color"].is_linked for n in nodes)
    assert tuple(maps["0x7BACE7BD (reference)"].image.size)==(1024,1024)
    assert "Vehicle palette" in maps
    import numpy as np
    from blender_tools_vi.textures import Textures
    stores = Textures(addon.browser.rpf.archive.library(Path(folder)))
    constant = stores.pixels(0x7FD6C9A44A32F22C)
    assert constant.shape == (4,4,4) and constant[0,0].tolist() == [129,125,255,255]
    samples = {}
    for store in stores.stores:
        codecs = (store.words[:-1] >> 26) & 15
        lengths = np.diff(store.pages)
        for codec in (1,3,4,5,6,7):
            matches = np.flatnonzero(codecs == codec)
            if matches.size:
                j = int(matches[np.argmin(lengths[matches])])
                if codec not in samples or samples[codec][0] > lengths[j]:
                    samples[codec] = (int(lengths[j]), store, j)
    assert set(samples) == {1,3,4,5,6,7}
    for size,store,j in samples.values():
        assert len(store.chunk(j)) == size*4096
    print("Verified BCPack page types", sorted(samples))
    print("Verified packed BC7 maps, palette and texture references",parent.get("btvi_missing_textures"))
    assert any(n.label=="Part surface range" for n in nodes)
    assert any(n.type=="NORMAL_MAP" and n.outputs["Normal"].is_linked for n in nodes)
    assert tuple(parent["btvi_limits"]) == (8,25,65)
    assert not parent["btvi_notes"]
    assert sum(o.name.startswith("rim_muscle_003") for o in high.objects)==4
    for coll in list(parent.children)[:4]:
        bpy.ops.btvi.show_lod(model=parent.name, level=coll.name)
        bpy.context.view_layer.update()
        for o in coll.objects:
            if o.name.startswith("tyre_"):
                assert abs(o.matrix_world.translation.y)>1.4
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


def isolated(event, args):
    if event in ("subprocess.Popen", "os.system", "os.startfile", "os.exec", "os.posix_spawn"):
        raise AssertionError(f"Unexpected child process in packaged add-on: {event}")
    if event == "open" and isinstance(args[0], (str, bytes)):
        path = Path(os.fsdecode(args[0]))
        if ".local" in path.parts or path.suffix.lower() in (".glb", ".ttpf.json"):
            raise AssertionError(f"Unexpected external cache: {path}")


sys.addaudithook(isolated)
archive = Path(sys.argv[sys.argv.index("--") + 1])
with TemporaryDirectory() as root:
    with ZipFile(archive) as package:
        data_files = {f for f in package.namelist() if not f.endswith((".py", ".toml"))}
        assert not data_files or data_files == {"vocabulary.txt", "vocabulary-notice.txt"}
        with package.open("blender_manifest.toml") as stream:
            manifest = tomllib.load(stream)
        assert manifest["id"] == "blender_tools_vi"
        assert manifest["name"] == "Blender Tools VI"
        package.extractall(Path(root) / "blender_tools_vi")
    sys.path.insert(0, root)
    addon = importlib.import_module("blender_tools_vi")
    from blender_tools_vi import browser, ui
    assert Path(addon.__file__).is_relative_to(root)
    source, _ = browser.name_paths(None)
    assert bool(source) == bool(data_files)
    empty = Path(root) / "empty"
    empty.mkdir()
    if source:
        assert source == Path(addon.__file__).with_name("vocabulary.txt")
        # Isolate both runs from the real Blender profile and force a cold then a warm scan.
        cache = Path(root) / "profile" / "names.bin"
        browser.name_paths = lambda prefs: (source, cache)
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
            state.game = str(empty)
            browse("SCAN")
            assert not state.rows
            if source:
                status = browser.session.name_status
                assert ("cached" if cycle else "cache built") in status, status
                print("Verified", status)
            else:
                assert not browser.session.name_status
            if cycle == 0 and os.getenv("BTVI_TEST_GAME"):
                live_test(os.environ["BTVI_TEST_GAME"])
            assert bpy.types.BLENDER_TOOLS_VI_PT_models is addon.ui.BLENDER_TOOLS_VI_PT_models
        finally:
            addon.unregister()
        assert not hasattr(bpy.types, "BLENDER_TOOLS_VI_PT_models")
        assert set(bpy.context.scene.objects) == objects
print("Blender Tools VI smoke test passed")
