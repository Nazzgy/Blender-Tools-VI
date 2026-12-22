"""Render seven local comparison views without saving the staged scene."""
import bpy
import sys
import math
from pathlib import Path
from mathutils import Vector
root=Path(sys.argv[sys.argv.index("--")+1]).resolve(strict=True)
if not bpy.app.background:
    raise RuntimeError("Run as a Blender background job")
bpy.ops.wm.open_mainfile(filepath=str(root/"Raptor.blend"),load_ui=False)
sc=bpy.context.scene
sc.render.engine='CYCLES'
sc.cycles.samples=12
sc.cycles.use_denoising=True
sc.cycles.max_bounces=4
sc.cycles.transparent_max_bounces=8
sc.render.resolution_x=960;sc.render.resolution_y=600;sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG'
# Keep the local .blend path out of the public PNG metadata.
sc.render.use_stamp_filename=False
sc.world=bpy.data.worlds.new("Studio")
sc.world.use_nodes=True
sc.world.node_tree.nodes.get('Background').inputs[0].default_value=(.47,.56,.68,1)
sc.world.node_tree.nodes.get('Background').inputs[1].default_value=.6
sc.view_settings.view_transform="AgX"
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.002))
plane=bpy.context.object
mat=bpy.data.materials.new('Studio | floor');mat.diffuse_color=(.17,.205,.25,1)
plane.data.materials.append(mat)
def point(o,xyz=(0,-.15,1.10)):
 o.rotation_euler=(Vector(xyz)-o.location).to_track_quat('-Z','Y').to_euler()
for loc,power,size,col in [((-4,4,7),1100,5,(1,.89,.76)),((3,-4,5),1450,4,(.68,.8,1)),((4,5,3),470,4,(.9,.95,1))]:
 bpy.ops.object.light_add(type='AREA',location=loc)
 o=bpy.context.object;o.data.energy=power;o.data.shape='DISK';o.data.size=size;o.data.color=col;point(o)
bpy.ops.object.camera_add()
cam=bpy.context.object
sc.camera=cam
cam.data.lens=54
(root/'Previews').mkdir(exist_ok=True)
for title,loc in [('Front',(-8,9,4.85)),('Rear',(8,-9,4.45)),('Side',(-12,-.17,1.98))]:
 cam.location=loc;point(cam)
 sc.render.filepath=str(root/'Previews'/(title+'.png'))
 bpy.ops.render.render(write_still=True)
rig=bpy.data.objects["Raptor | Rig"]
for name,angle in (('door_dside_f',-55),('door_dside_r',-38),('bonnet',46),('boot',61)):
 bone=rig.pose.bones[name]
 bone.rotation_mode='XYZ';bone.rotation_euler.y=math.radians(angle)
cam.location=(-8,9,4.85);point(cam)
sc.render.filepath=str(root/'Previews'/'Open.png')
bpy.ops.render.render(write_still=True)
for b in rig.pose.bones:b.rotation_euler=(0,0,0)
sc.cycles.samples=6
for level in ['Mid','Low','Base']:
 for col in bpy.data.collections['Raptor'].children:col.hide_render=col.name!='Raptor | '+level
 sc.render.filepath=str(root/'Previews'/(level+'.png'))
 bpy.ops.render.render(write_still=True)
for view in ('Front', 'Rear', 'Side', 'Open', 'Mid', 'Low', 'Base'):
 if not (root/'Previews'/(view+'.png')).is_file():
  raise RuntimeError(f'Missing preview in the sample directory: {view}')
