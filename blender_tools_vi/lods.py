"""Import fragments and wheel instances into ordinary Blender data blocks."""
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from . import archive, geometry, materials, profiles, rpf, textures, vehicle


def rig(context, child, bones, anchor):
    if not bones:
        return None, {}
    arm = bpy.data.armatures.new(child.name)
    obj = bpy.data.objects.new(child.name+" | Rig", arm)
    obj.parent = anchor
    child.objects.link(obj)
    context.view_layer.objects.active = obj
    obj.select_set(True)
    arm.display_type = "STICK"
    matrices, edits, positions = [], [], {}
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for i,(name, parent, translation, rotation, scale) in enumerate(bones):
            x,y,z,w = rotation
            local = Matrix.LocRotScale(Vector(translation), Quaternion((w,x,y,z)), Vector(scale))
            if 0 <= parent < i:
                local = matrices[parent] @ local
            matrices.append(local)
            bone = arm.edit_bones.new(name)
            bone.tail = (0,.055,0)
            bone.matrix = local
            if 0 <= parent < i:
                bone.parent = edits[parent]
            edits.append(bone)
            positions[name] = local.translation.copy()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    obj.select_set(False)
    return obj, positions


def skin(obj, arm, streams):
    if not arm or 20 not in streams:
        return
    groups = {}
    for channel in (20,21):
        if channel not in streams:
            continue
        ids = streams[channel]
        weights = streams.get(channel-4)
        if weights is None:
            weights = np.full((len(ids),1),255,dtype=np.uint8)
        for column in range(min(ids.shape[1],weights.shape[1])):
            for idx in np.unique(ids[:,column]):
                if idx>=len(arm.data.bones):
                    continue
                mask = ids[:,column]==idx
                for weight in np.unique(weights[mask,column]):
                    if not weight:
                        continue
                    if idx not in groups:
                        groups[idx] = obj.vertex_groups.new(name=arm.data.bones[int(idx)].name)
                    verts = np.flatnonzero(mask & (weights[:,column]==weight))
                    groups[idx].add(verts.tolist(),int(weight)/255,"REPLACE")
    obj.modifiers.new("Vehicle rig","ARMATURE").object = arm


def make_mesh(child, name, data, mat, parts, parent, arm=None):
    points, faces, streams = data
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co",points.astype(np.float32).ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index",faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start",np.arange(0,faces.size,3,dtype=np.int32))
    mesh.update(calc_edges=True)
    for slot in (28,29,30,31):
        if slot in streams:
            layer = mesh.uv_layers.new(name=f"UV{slot-28}",do_init=False)
            layer.data.foreach_set("uv",streams[slot][faces.ravel()].ravel())
    if 4 in streams:
        mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype=bool))
        mesh.normals_split_custom_set_from_vertices(streams[4].tolist())
    materials.attributes(mesh,streams,parts)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name,mesh)
    child.objects.link(obj)
    obj.parent = parent
    skin(obj,arm,streams)
    return obj


def wheels(child, car, suffix, positions, anchor, arm, bounds):
    for kind in car.wheels:
        try:
            name,raw = car.wheel(kind,suffix)
            model = geometry.Resource(*raw)
            off = next(model.drawables())
            shaders = model.shaders(off)
            pieces = list(model.parts(off,0))
        except (KeyError,StopIteration,ValueError):
            car.warnings.append("Missing "+kind)
            continue
        extent = max(np.abs(data[0][:,1:]).max() for _,data in pieces)
        half = max(np.abs(data[0][:,0]).max() for _,data in pieces)
        if extent <= 0 or half <= 0:
            continue
        for j,(si,data) in enumerate(pieces):
            mat = materials.create(car,*shaders[si],name)
            original = None
            for key,point in positions.items():
                if key not in ("wheel_lf","wheel_rf","wheel_lr","wheel_rr","wheel_lm","wheel_rm"):
                    continue
                label = f"{name} | {key} | {j}"
                if original is None:
                    original = make_mesh(child,label,data,mat,[],anchor)
                    obj = original
                else:
                    obj = bpy.data.objects.new(label,original.data)
                    child.objects.link(obj)
                    obj.parent = anchor
                width,base = bounds.get(key,(.1,.3))
                radius = (car.radius or base) * (car.ratio if kind=="rim" else 1)
                obj.scale = (width/half,radius/extent,radius/extent)
                if point.x > 0:
                    obj.rotation_euler.z = np.pi
                obj.location = point
                if arm:
                    obj.parent = arm
                    obj.parent_type = "BONE"
                    obj.parent_bone = key
                    bone = arm.data.bones[key]
                    obj.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0,bone.length,0))).inverted_safe()


def import_level(context, parent, car, model, slot, level, source, suffix):
    child = None
    for off in model.drawables():
        pieces = list(model.parts(off,slot))
        if not pieces:
            continue
        if child is None:
            child = bpy.data.collections.new(f"{parent.name} | {level}")
            parent.children.link(child)
            child["lod"],child["rpf_path"],child["model_slot"] = level,source,slot
        arm,positions = rig(context,child,model.skeleton(off),parent.btvi_anchor)
        shaders = model.shaders(off)
        cache = {}
        for j,(index,data) in enumerate(pieces):
            if index not in cache:
                effect,bindings = shaders[index] if index<len(shaders) else (0,{})
                cache[index] = materials.create(car,effect,bindings,f"{level} {index:02}")
            make_mesh(child,f"{car.stem}{suffix} | {j:02}",data,cache[index],car.parts,parent.btvi_anchor,arm)
        if not level.startswith("Batch"):
            bounds = model.wheel_bounds({profiles.joaat(k):k for k in positions if k.startswith("wheel_")})
            wheels(child,car,suffix,positions,parent.btvi_anchor,arm,bounds)
    if child:
        child.hide_viewport = child.hide_render = child != parent.children[0]
    return child


def load(context, session, state):
    lib = archive.library(session.root)
    selected = session.rows[state.index].path
    if session.term:
        stack, selected = rpf.split_result(selected)
        location = "/".join(stack)
    else:
        location = "/".join(session.stack)
    stem = selected[:-4].removesuffix("_hi").removesuffix("_mid")
    if len(stem)==16 and all(c in "0123456789abcdef" for c in stem):
        raw,virtual = lib.read(location,stem,"zft")
        recovered = vehicle.model_name(raw[:virtual],int(stem,16))
        if recovered:
            stem = recovered.removesuffix("_hi").removesuffix("_mid")
            lib.add_car(stem)
    car = vehicle.Vehicle(lib,stem,state.config_index,textures.Textures(lib))
    original = context.view_layer.objects.active
    selected_before = list(context.selected_objects)
    bpy.ops.object.select_all(action="DESELECT")
    parent = bpy.data.collections.new(stem)
    context.scene.collection.children.link(parent)
    try:
        anchor = bpy.data.objects.new(parent.name+" | Origin",None)
        anchor.empty_display_size = .25
        parent.objects.link(anchor)
        parent.btvi_anchor = anchor
        parent["btvi_model"] = True
        parent["btvi_donor"] = stem
        if car.variants:
            parent["btvi_configuration"] = car.config
            parent["btvi_variants"] = car.variants
        if car.profile:
            parent["btvi_profile"],parent["btvi_limits"],options = car.profile
            for key,limits in options.items():
                parent["btvi_"+key] = limits
        else:
            parent["btvi_error"] = "No profile"
        for suffix,labels in [("_hi",["High"]),("_mid",["Mid","Low"]),("",["Base"])]:
            try:
                model = geometry.Resource(*lib.read(location,stem+suffix,"zft"))
            except KeyError:
                continue
            for slot,label in enumerate(labels):
                import_level(context,parent,car,model,slot,label,location+"/"+stem+suffix+".zft",suffix)
        if not parent.children:
            raise ValueError("No compatible fragment geometry")
        batch = "levels.rpf/"+archive.BATCH+".rpf"
        try:
            model = geometry.Resource(*lib.read(batch,stem+"_batchlod","zdr"))
        except (KeyError,FileNotFoundError):
            model = None
        if model:
            for slot,label in enumerate(("Batch","Batch 2","Batch 3","Batch 4")):
                import_level(context,parent,car,model,slot,label,batch+"/"+stem+"_batchlod.zdr","_batchlod")
        if car.textures.missing:
            parent["btvi_missing_textures"] = ", ".join(f"{h:016x}" for h in sorted(car.textures.missing))
        parent["btvi_notes"] = ", ".join(sorted(set(car.warnings)))
        context.view_layer.update()
        meshes = [o for o in parent.children[0].objects if o.type=="MESH"]
        for obj in meshes:
            obj.select_set(True)
        context.view_layer.objects.active = max(meshes,key=lambda obj:len(obj.data.vertices))
        return parent
    except Exception:
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.data.batch_remove(ids=[*parent.all_objects,*parent.children,parent])
        context.view_layer.objects.active = original
        for obj in selected_before:
            obj.select_set(True)
        raise
