"""Reopen the local result in a clean Blender process and test the authoring contract."""
from pathlib import Path
import json
import sys
import bpy
import numpy as np
from mathutils import Vector

path=Path(sys.argv[sys.argv.index("--")+1])
bpy.ops.wm.open_mainfile(filepath=str(path/"Raptor.blend"),load_ui=False)
report=json.loads((path/"measurements.json").read_text(encoding="utf-8"))
rig=bpy.data.objects["Raptor | Rig"]
study = bpy.data.texts.get("Material study.json")
if study:
    inventory = json.loads(study.as_string())
    assert inventory["glass.006"]["surface"] == "Lens unchanged"
    assert inventory["glass.006 | Windows"]["surface"] == "Glass"
    for label in ("b55.001", "blackish.001"):
        assert any(n.label == "VI | Trim tint" for n in bpy.data.materials[label].node_tree.nodes)
    for label, item in inventory.items():
        mat = bpy.data.materials[label]
        for node in mat.node_tree.nodes:
            if node.type == "NORMAL_MAP" and node.inputs["Color"].is_linked:
                source = node.inputs["Color"].links[0].from_node
                if source.type == "TEX_IMAGE" and source.inputs["Vector"].is_linked:
                    coord = source.inputs["Vector"].links[0].from_node
                    if coord.type == "UVMAP" and item["surface"] != "Lighting":
                        assert node.uv_map == coord.uv_map, label
    print("PASS: verified the material study, window separation, trim and normal map UVs.")
if "export" in report:
    assert len(rig.data.bones)==report["export"]["bones"]==17
    assert len(bpy.data.collections["Raptor collision"].objects)==report["export"]["shapes"]==28
    assert report["export"]["vehicle_id"]=="fordraptor"
    assert len(inventory)==104 and all(m["preset"]!="AUTO" for m in inventory.values())
else:
    assert len(rig.data.bones)==12
assert report["triangles"]["High"]==657791
counts=[]
for level in ("High","Mid","Low","Base"):
    collection=bpy.data.collections["Raptor | "+level]
    meshes=list(collection.objects)
    assert len(meshes)==185 and all(o.type=="MESH" for o in meshes)
    assert all(o.modifiers.get("Rig") and o.modifiers["Rig"].object==rig for o in meshes)
    assert all(len(o.vertex_groups)==1 and o.vertex_groups[0].name in rig.data.bones for o in meshes)
    for obj in meshes:
        xyz=np.empty(3*len(obj.data.vertices),dtype="f")
        obj.data.vertices.foreach_get("co",xyz)
        assert np.isfinite(xyz).all() and np.abs(xyz).max()<4, obj.name
        if level!="High" and len(obj.data.vertices):
            used=np.empty(len(obj.data.loops),dtype="i")
            obj.data.loops.foreach_get("vertex_index",used)
            assert len(np.unique(used))==len(obj.data.vertices), obj.name
    counts.append(sum(len(o.data.loop_triangles) for o in meshes))
    assert counts[-1]==report["triangles"][level]
assert all(a>b for a,b in zip(counts,counts[1:]))
assert len([i for i in bpy.data.images if i.packed_file])==80
for image in bpy.data.images:
    if image.packed_file:
        assert image.size[0]>0
        # Blender saves platform-specific separators after the relative // prefix.
        assert image.filepath.replace(chr(92),"/").startswith("//Textures/")
        assert Path(bpy.path.abspath(image.filepath)).read_bytes()==image.packed_file.data
assert 3.73<report["wheelbase_m"]<3.77
assert {c.name for c in bpy.context.view_layer.layer_collection.children["Raptor"].children if not c.hide_viewport}=={"Raptor | High"}
assert "CC BY 4.0" in bpy.data.texts["START HERE"].as_string()
layer=bpy.context.view_layer.layer_collection.children["Raptor"]
for child in layer.children:
    child.hide_viewport=False
bpy.context.view_layer.update()
graph=bpy.context.evaluated_depsgraph_get()
for bone in rig.pose.bones:
    if bone.name in ("chassis", "bodyshell") or bone.name.startswith("seat_"):
        continue
    probes=[]
    for level in layer.children:
        meshes=[obj for obj in level.collection.objects if obj["part"]==bone.name]
        assert meshes, (bone.name,level.name)
        obj=max(meshes,key=lambda o:len(o.data.vertices))
        pivot=Vector(report["pivots_m"][bone.name])
        axis=bone.bone.vector.normalized()
        vertex=max(obj.data.vertices,key=lambda v:(v.co-pivot).cross(axis).length)
        probes.append((obj,vertex.index,vertex.co.copy()))
    bone.rotation_mode="XYZ"
    bone.rotation_euler.y=0.25
    bpy.context.view_layer.update()
    for obj,i,rest in probes:
        moved=obj.evaluated_get(graph).data.vertices[i].co.copy()
        assert (moved-rest).length>0.005, (bone.name,obj.name)
        assert abs((moved-pivot).length-(rest-pivot).length)<0.0001
    bone.rotation_euler.y=0
    bpy.context.view_layer.update()
print("PASS: verified the rig, levels, source triangle count, axle measurements, packed images and credits.")
