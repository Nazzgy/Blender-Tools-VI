"""Independent game meshes from the Raptor Police High collection. Blender 4.5 background."""
# Connection map: preserve coincident panel seams and separate window seals, door
# perimeters, bed rails and arches. Wheels use independent rotating resources.
# Component zones: retain cab, bed ribs, four doors, fenders, rail, tailgate,
# grille, hood scoop, mirrors, running boards, front bar and emergency lenses from High.
import sys, json, bmesh, bpy
from pathlib import Path
import numpy as np
from mathutils import Vector
from mathutils.geometry import convex_hull_2d

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).parent))
from blender_tools_vi.vehicle_uv import corners, texture_uv_binding
from check_bed import coverage

LEVELS = ('High','Mid','Low','Base')
OUT = Path(sys.argv[sys.argv.index('--')+1]).resolve()
OUT.mkdir(exist_ok=True,parents=True)


def budget(index, label, count, level):
    if label.startswith(('hub_', 'suspension', 'engine_new')):
        return 0
    if level == 3:
        return {7:35,8:290,10:12,11:507,16:72,17:104,20:48,21:29,23:30,
                43:113,47:40,56:73,69:40,78:22,152:52,155:27,
                176:6,177:6,178:6,181:16,183:14}.get(index,0)
    if level == 2 and label.startswith(('Object_', 'radar','steeringwheel','dials','tow_hitch','extra_9')):
        return 0
    if label.startswith(('window_', 'windscreen')):
        return count if not level else int(count*(.62 if level==1 else .19))
    if label.startswith(('bodyshell', 'door_', 'bonnet', 'boot_', 'bumper')):
        ratio = (.235,.138,.043)[level]
        if index in (46,55,68):
            ratio=(.061,.026,.004)[level]
    elif label.startswith('siren_glass'):
        ratio=(.025,.012,.003)[level]
    else:
        ratio=(.094,.045,.014)[level]
    return max(4,int(count*ratio)) if count>30 else count


def pane(bm, points, index, level, material):
    # Collapse of coincident front/back glass tears holes. Use a perimeter
    # sampled on High, independent of trim. Fit the cabin seals at distance.
    axis=1 if index in (181,183) else 0
    sign=1 if index in (177,178,181) else -1
    ring=[points[i] for i in convex_hull_2d([Vector((p[1-axis],p.z)) for p in points])]
    limit=(32,22,14,9)[level]
    while len(ring)>limit:
        ring.pop(min(range(len(ring)),key=lambda i:
            (ring[i]-ring[i-1]).cross(ring[(i+1)%len(ring)]-ring[i]).length))
    center=sum(ring,Vector())/len(ring)
    if (ring[0]-center).cross(ring[1]-center)[axis]*sign<0:
        ring.reverse()
    mid=bm.verts.new(center)
    border=[bm.verts.new(center+(p-center)*(1.02,1.035,1.065,1.12)[level]) for p in ring]
    for i,vert in enumerate(border):
        bm.faces.new([mid,border[i-1],vert]).material_index=material


def reduce_mesh(obj, target, level, index):
    # Weld the geometric seam BEFORE collapse. Keep the UVs on loops and
    # split corners only when encoding the game streams. Never weld moving panels together.
    bm=bmesh.new()
    bm.from_mesh(obj.data)
    glass=[]
    if index in (43,176,177,178,181,183):
        slot=obj.data.materials.find('glass.006')
        assert slot>=0
        faces=[f for f in bm.faces if f.material_index==slot]
        glass=[v.co.copy() for f in faces for v in f.verts]
        bmesh.ops.delete(bm,geom=faces,context='FACES')
        if index!=43:
            pane(bm,glass,index,level,slot)
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
            return (len(obj.data.polygons),0)
    if level==3 and index in (8,43):
        # The far silhouette has no dashboard, speaker or mirror internals.
        def needed(face):
            name=obj.data.materials[face.material_index].name
            if index==8:
                return min(v.co.y for v in face.verts)<-1.16
            return name.startswith(('POLICE |','glass.'))
        bmesh.ops.delete(bm,geom=[f for f in bm.faces if not needed(f)],context='FACES')
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00001)
    if level >= 2:
        # Isolated fasteners can exhaust a distant mesh's budget before collapse.
        unseen=set(bm.faces)
        discard=[]
        while unseen:
            island=[unseen.pop()]
            for f in island:
                for e in f.edges:
                    for other in e.link_faces:
                        if other in unseen:
                            unseen.remove(other)
                            island.append(other)
            if sum(f.calc_area() for f in island)<(.008 if level==3 else .00025):
                discard.extend(island)
        bmesh.ops.delete(bm,geom=discard,context='FACES')
        if not bm.faces:
            bm.free()
            return None
    bmesh.ops.triangulate(bm,faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    if len(obj.data.polygons)>target:
        dec=obj.modifiers.new('High reduction','DECIMATE')
        dec.ratio=target/len(obj.data.polygons)
        dec.use_collapse_triangulate=True
        with bpy.context.temp_override(object=obj,active_object=obj):
            bpy.ops.object.modifier_apply(modifier=dec.name)
    bm=bmesh.new()
    bm.from_mesh(obj.data)
    if glass:
        pane(bm,glass,index,level,slot)
    if index==8 and level>=2:
        # Inside the light recesses and grille. The far mesh omits the lamp internals.
        def sheet(points):
            bm.faces.new([bm.verts.new(p) for p in points]).material_index=obj.data.materials.find('b55.001')
        for side in (-1,1):
            sheet([(side*.95,y,z) for y,z in ((-2.99,.80),(-2.66,.80),(-2.66,1.31),(-2.99,1.31))][::side])
            sheet([(side*x,y,z) for x,y,z in
                   ((.86,2.35,.84),(.69,2.55,.84),(.69,2.55,1.225),(.86,2.35,1.225))][::side])
        sheet([(x,2.50,z) for x,z in ((-.72,.595),(-.72,1.225),(.72,1.225),(.72,.595))])
        if level==3:
            sheet([(x,y,1.423) for x,y in ((-.78,1.28),(.78,1.28),(.78,1.84),(-.78,1.84))])
        bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>3])
    if index in (43,47,56,69):
        # Back the opaque door skins between the sill and window, inside the
        # stock painted surface. Keep each backing with its own moving part.
        side=-1 if index in (43,47) else 1
        rear=index in (47,69)
        ys=(-.92,-.038) if rear else (.021,1.08)
        rim=[bm.verts.new((side*.873,y,z)) for y,z in
             ((ys[0],.60),(ys[1],.60),(ys[1],1.223),(ys[0],1.223))]
        idx=obj.data.materials.find('b55.001')
        if idx<0:
            idx=len(obj.data.materials)
            obj.data.materials.append(bpy.data.materials['b55.001'])
        bm.faces.new(rim[::side]).material_index=idx
        inside=[bm.verts.new(v.co-Vector((.006*side,0,0))) for v in rim]
        bm.faces.new(inside[::-side]).material_index=idx
        for k in range(4):
            j=(k+1)%4
            bm.faces.new([rim[j],rim[k],inside[k],inside[j]][::side]).material_index=idx
        bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>3])
    if index==8 and level==3:
        # Continuous backing under the low-poly ribbed liner, behind the inner
        # sheet and inside the outer fender. Return under the rail and into the floor.
        for side in (-1,1):
            rings=[[bm.verts.new((side*x,y,z)) for x,z in
                    ((.74,.884),(.84,.927),(.84,1.421),(.77,1.435))]
                   for y in (-3.012,-1.18)]
            for j in range(3):
                quad=[rings[0][j],rings[1][j],rings[1][j+1],rings[0][j+1]]
                bm.faces.new(quad[::-side]).material_index=obj.data.materials.find('b55.001')
        bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>3])
    # Open boundaries on visual trim and glass are intentional.
    bmesh.ops.delete(bm,geom=[f for f in bm.faces if f.calc_area()<1e-10],context='FACES_ONLY')
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if not v.link_faces],context='VERTS')
    stats=(sum(e.is_boundary for e in bm.edges),sum(len(e.link_faces)>2 for e in bm.edges))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return stats


def export(o):
    m=o.data
    keys,faces=corners(m)
    verts=[tuple(o.matrix_world@m.vertices[vi].co) for vi,_,_ in keys]
    transforms={}
    for idx,material in enumerate(m.materials):
        if not material.use_nodes:continue
        bs=next((x for x in material.node_tree.nodes if x.type=='BSDF_PRINCIPLED'),None)
        if not bs or not bs.inputs['Base Color'].is_linked:continue
        node=bs.inputs['Base Color'].links[0].from_node
        if node.type=='TEX_IMAGE':
            transforms[idx]=texture_uv_binding(m,node)
    uvs=[]
    for _,idx,uv in keys:
        uv=list(uv)
        if idx in transforms:
            li,scale,offset=transforms[idx]
            uv[li]=tuple(uv[li][k]*scale[k]+offset[k] for k in (0,1))
        uvs.append(uv)
    names=[m.materials[slot].name for _,slot,_ in keys]
    return [o['source_group'],o.name,verts,faces,uvs,names]


def run(level):
    name=LEVELS[level]
    target=bpy.data.collections.new('Game | '+name)
    bpy.context.scene.collection.children.link(target)
    parts=[]
    stats={}
    for src in bpy.data.collections['Raptor | High'].objects:
        if src.type!='MESH' or src['part'].startswith('wheel_'):continue
        label=src['source_group']
        index=int(src.name.rsplit(' ',1)[1])
        desired=budget(index,label,len(src.data.loop_triangles),level)
        if not desired:continue
        obj=src.copy()
        obj.data=src.data.copy()
        obj.modifiers.clear()
        target.objects.link(obj)
        obj.name=src.name.replace('High |','Game '+name+' |')
        stats[index]=reduce_mesh(obj,desired,level,index)
        if stats[index] is None or not len(obj.data.polygons):
            bpy.data.objects.remove(obj,do_unlink=True)
            continue
        row=export(obj)
        if index==8:
            gaps=coverage(row[2],row[3])
            print('BED',name,gaps,flush=True)
            assert gaps==[0,0], "Open cargo liner"
        parts.append(row)
    print(name,len(parts),sum(len(row[3]) for row in parts),sum(len(row[2]) for row in parts),flush=True)
    (OUT/(name+'.json')).write_text(json.dumps(parts,separators=(',',':'),allow_nan=False))
    (OUT/(name+'-edges.json')).write_text(json.dumps(stats))
    return target


if __name__=='__main__':
    levels=sys.argv[sys.argv.index('--')+2:]
    assert bpy.app.background and sum(len(o.data.loop_triangles) for o in bpy.data.collections['Raptor | High'].objects if o.type=='MESH')==657791
    for level in levels or LEVELS:
        c=run(LEVELS.index(level))
        c.hide_render=c.hide_viewport=level!='High'
    if not levels:
        bpy.data.collections['Raptor'].hide_render=bpy.data.collections['Raptor'].hide_viewport=True
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Raptor-Game.blend'),compress=True)
