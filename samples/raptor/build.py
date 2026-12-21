"""Build the Ford Raptor authoring study from the attributed source GLB."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

UID="840ede58ed40499a9cf332e25129f0b2"
DIGEST="b08a9d50820dd9b2bba27b5c7213e167e2fe361ac02703ba2c482411965a542b"
ATTRIBUTION=("Ford F150 Raptor Police [ 2026 UPDATE ] by Vehsource | VHS Mods\n"
             "https://sketchfab.com/3d-models/ford-f150-raptor-police-2026-update-"+UID+
             "\nCC BY 4.0  https://creativecommons.org/licenses/by/4.0/\n"
             "Adaptation by Nazzgy / Blender Tools VI. Rest pose, hierarchy, rigid rig, "
             "LOD drafts and measurements added. No endorsement implied.")
WHEELS={"[wheel_59":"wheel_rr","[wheel_l_58":"wheel_rf","[wheel_lf]_49":"wheel_lr",
        "[wheel_lf_57.001":"wheel_lf"}
GROUPS={"bonnet_22":"bonnet","boot_21":"boot","steeringwheel_35":"steeringwheel",
        "door_dside_f_28":"door_dside_f","door_pside_f_23":"door_pside_f",
        "door_dside_r_31":"door_dside_r","door_pside_r_26":"door_pside_r",
        "window_lf_30":"door_dside_f","window_rf_25":"door_pside_f",
        "window_lr_32":"door_dside_r","window_rr_27":"door_pside_r",**WHEELS}


def coords(obj):
    points=np.empty(len(obj.data.vertices)*3,dtype=np.float32)
    obj.data.vertices.foreach_get("co",points)
    m=np.asarray(obj.matrix_world)
    return points.reshape(-1,3)@m[:3,:3].T+m[:3,3]


def extents(objects):
    pts=np.vstack([coords(o) for o in objects])
    if not np.isfinite(pts).all():
        raise ValueError("Nonfinite coordinates")
    lo,hi=pts.min(axis=0),pts.max(axis=0)
    return lo,hi


def rig_for(collection,pivots):
    data=bpy.data.armatures.new("Raptor | Rig")
    rig=bpy.data.objects.new(data.name,data)
    collection.objects.link(rig)
    rig.show_in_front=False
    data.display_type="STICK"
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name,p in pivots.items():
        bone=data.edit_bones.new(name)
        bone.head=Vector(p)
        axis=(0,0,.2)
        if name.startswith("wheel") or name in ("bonnet","boot"):
            axis=(.2,0,0)
        if name=="steeringwheel":
            axis=(0,.18,-.07)
        bone.tail=bone.head+Vector(axis)
        if name!="chassis":
            bone.parent=data.edit_bones["chassis"]
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    return rig


def simplify(obj,ratio):
    if ratio==1 or len(obj.data.polygons)<32:
        return
    group=obj["source_group"]
    # Small window meshes need their perimeter. Removing a few dozen faces
    # here broke reflections along the seals in the three-quarter view.
    if group.startswith(("window_","windscreen")):
        return
    if any(slot.name.startswith("POLICE |") for slot in obj.material_slots):
        ratio={.40:.68,.16:.32,.055:.13}[ratio]
    dec=obj.modifiers.new("LOD draft","DECIMATE")
    dec.ratio=ratio
    dec.use_collapse_triangulate=True
    with bpy.context.temp_override(object=obj,active_object=obj):
        bpy.ops.object.modifier_apply(modifier=dec.name)
    # Collapse can leave isolated vertices far outside the original bounds.
    # Preserve the source High mesh. Clean only generated levels.
    bm=bmesh.new()
    try:
        bm.from_mesh(obj.data)
        loose=[v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm,geom=loose,context="VERTS")
            bm.to_mesh(obj.data)
            obj.data.update()
    finally:
        bm.free()
    if not obj.data.polygons:
        raise ValueError("Empty simplified mesh: "+obj.name)


def build(source,folder):
    if not bpy.app.background:
        raise RuntimeError("Run as a background job in a fresh Blender process")
    if folder.exists():
        raise FileExistsError("Choose a new output directory")
    if hashlib.sha256(source.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("Different GLB revision. Review the part map before building.")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source),import_pack_images=True)
    scene=bpy.context.scene
    scene.frame_set(0)
    objects=[o for o in scene.objects if o.type=="MESH"]
    assert len(objects)==185 and sum(len(o.data.loop_triangles) for o in objects)==657791
    lo,hi=extents(objects)
    centers={}
    for group,name in WHEELS.items():
        low,high=extents([o for o in objects if o.parent and o.parent.name==group])
        centers[name]=(low+high)*.5
        x,y,z=centers[name]
        if (x<0)!=(name[-2]=="l") or (y>0)!=(name[-1]=="f"):
            raise ValueError("Wheel position and assignment disagree: "+name)
    lf,rf,lr,rr=[centers["wheel_"+s] for s in ("lf","rf","lr","rr")]
    base=(lf[1]+rf[1]-lr[1]-rr[1])/2
    origin=np.array([0,(lf[1]+rf[1]+lr[1]+rr[1])/4,lo[2]])
    # Authoring pivots. The two rear hinges are estimated from the leading door edges.
    hinges={"bonnet":(0,1.47849,.83455),"boot":(0,-3.05787,.20041),
            "door_dside_f":(-.91683,1.09218,.43354),"door_pside_f":(.91683,1.09218,.43354),
            "door_dside_r":(-.952,-.075,.434),"door_pside_r":(.952,-.075,.434),
            "steeringwheel":(-.4523,.6772,.7849)}
    pivots={"chassis":(0,0,float(-origin[2]))}
    pivots.update({name:tuple(Vector(p)-Vector(origin)) for name,p in {**centers,**hinges}.items()})
    records=[(o,o.parent.name if o.parent else o.name,o.matrix_world.copy(),o.name) for o in objects]
    bpy.ops.object.select_all(action="DESELECT")
    for obj,group,matrix,name in records:
        obj.animation_data_clear()
        obj.parent=None
        if obj.data.users>1:
            obj.data=obj.data.copy()
        obj.data.transform(Matrix.Translation(-Vector(origin))@matrix)
        obj.matrix_world=Matrix.Identity(4)
        obj["source_node"]=name
        obj["source_group"]=group
        obj["part"]=GROUPS.get(group,"chassis")
        for coll in list(obj.users_collection):
            coll.objects.unlink(obj)
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    parent=bpy.data.collections.new("Raptor")
    scene.collection.children.link(parent)
    scene.unit_settings.system="METRIC"
    rig=rig_for(parent,pivots)
    counts={}
    for level,ratio in (("High",1),("Mid",.40),("Low",.16),("Base",.055)):
        child=bpy.data.collections.new("Raptor | "+level)
        child.color_tag={"High":"COLOR_04","Mid":"COLOR_05","Low":"COLOR_03","Base":"COLOR_02"}[level]
        parent.children.link(child)
        for i,(obj,group,matrix,original_name) in enumerate(records):
            if ratio==1:
                target=obj
            else:
                target=bpy.data.objects.new(original_name,obj.data.copy())
                for k in ("source_group","source_node","part"):
                    target[k]=obj[k]
            child.objects.link(target)
            target.name=f"{level} | {group} | {i:03}"
            target.data.name=target.name
            simplify(target,ratio)
            # A copied mesh inherits its source deform groups and weights.
            target.vertex_groups.clear()
            vg=target.vertex_groups.new(name=target["part"])
            vg.add(list(range(len(target.data.vertices))),1.0,"REPLACE")
            modifier=target.modifiers.new("Rig","ARMATURE")
            modifier.object=rig
            target.parent=rig
        counts[level]=sum(len(o.data.loop_triangles) for o in child.objects)
        low,high=extents(child.objects)
        if max(np.max(abs(low-(lo-origin))),np.max(abs(high-(hi-origin))))>.08:
            raise ValueError(f"{level} extents differ from the source by more than 8 cm")
        print(level,counts[level],flush=True)
        bpy.context.view_layer.update()
        bpy.context.view_layer.layer_collection.children[parent.name].children[child.name].hide_viewport=ratio!=1
        child.hide_render=ratio!=1
    # Keep scene units and world transforms independent of the source file path.
    folder.mkdir(parents=True)
    (folder/"Textures").mkdir()
    for i,image in enumerate(bpy.data.images):
        if image.packed_file:
            ext={"PNG":"png","JPEG":"jpg"}[image.file_format]
            leaf=f"{i:02}_{bpy.path.clean_name(image.name)}.{ext}"
            (folder/"Textures"/leaf).write_bytes(image.packed_file.data)
            image.filepath_raw="//Textures/"+leaf
            image.packed_files[0].filepath=image.filepath_raw
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            for editor in area.spaces:
                # Packed images do not clear saved File Browser directories.
                if editor.type == 'FILE_BROWSER' and editor.params:
                    editor.params.directory = b"//" + b"./" * (len(editor.params.directory) // 2)
                    editor.params.directory = b"//"
            if area.type=="VIEW_3D":
                space=area.spaces.active
                space.overlay.show_overlays=False
                space.shading.type='SOLID'
                space.shading.color_type='MATERIAL'
                space.region_3d.view_distance=8.8
                space.region_3d.view_location=(0,0,1.12)
                space.region_3d.view_rotation=Vector((8,-9,-3.5)).to_track_quat('-Z','Y')
    notes=bpy.data.texts.new("START HERE")
    notes.write(ATTRIBUTION+"\n\nUse Material Preview for the police livery. Enable overlays for bones.\n"
                "Use the Outliner eye controls to show one LOD. Camera icons control render visibility.\n"
                "Use local Y rotation in Pose Mode for wheel, door, hood and tailgate hinges.\n"
                "This is an authoring rig. It has no native physics, emergency logic or game registration.\n")
    report=dict(source_id=UID,source_sha256=DIGEST,forward="+Y",up="+Z",units="m",
                wheelbase_m=base,track_front_m=rf[0]-lf[0],track_rear_m=rr[0]-lr[0],
                overall_size_m=list(hi-lo),reference_offset_m=list(origin),pivots_m=pivots,
                triangles=counts,packed_images=sum(bool(i.packed_file) for i in bpy.data.images))
    (folder/"measurements.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (folder/"CREDITS.txt").write_text(ATTRIBUTION+"\n",encoding="utf-8")
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"Raptor.blend"),compress=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("glb",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    build(args.glb.resolve(strict=True),args.output.resolve())
