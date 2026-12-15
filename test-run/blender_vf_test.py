import os
os.makedirs('/home/runner/work/shorts/shorts/out', exist_ok=True)
import bpy, math, random
from mathutils import Vector

# Isolated 10-second vertical cinematic test scene.
random.seed(14)
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine='BLENDER_EEVEE_NEXT'
scene.render.resolution_x=1080; scene.render.resolution_y=1920
scene.render.resolution_percentage=100
scene.render.fps=24; scene.frame_start=1; scene.frame_end=240
scene.render.image_settings.file_format='FFMPEG'
scene.render.ffmpeg.format='MPEG4'; scene.render.ffmpeg.codec='H264'
scene.render.ffmpeg.constant_rate_factor='HIGH'
scene.render.filepath='/home/runner/work/shorts/shorts/out/test_gas_station.mp4'
scene.world.color=(0.008,0.012,0.025)
scene.view_settings.view_transform='AgX'

def mat(name, color, metallic=0.0, rough=0.5, emission=None, strength=0.0):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Metallic'].default_value=metallic; p.inputs['Roughness'].default_value=rough
    if emission:
        p.inputs['Emission Color'].default_value=(*emission,1); p.inputs['Emission Strength'].default_value=strength
    return m

asphalt=mat('Wet dark asphalt',(0.018,0.025,0.034),0.25,0.18)
concrete=mat('Weathered concrete',(0.19,0.20,0.19),0.05,0.82)
metal=mat('Oxidised steel',(0.055,0.075,0.085),0.82,0.32)
white=mat('Faded paint',(0.62,0.62,0.53),0.05,0.7)
red=mat('Old petrol red',(0.48,0.025,0.018),0.35,0.3)
glass=mat('Dirty dark glass',(0.012,0.03,0.045),0.65,0.12)
neon=mat('Neon cyan',(0.02,0.16,0.2),0.1,0.25,(0.03,0.65,1.0),5)
warm=mat('Sodium light',(0.25,0.12,0.035),0.0,0.4,(1.0,0.34,0.08),3)

def cube(name, loc, scale, material, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o=bpy.context.object; o.name=name
    o.dimensions=scale; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(material)
    if bevel:
        mod=o.modifiers.new('Worn rounded edges','BEVEL'); mod.width=bevel; mod.segments=3
        o.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
    return o
def cyl(name, loc, radius, depth, material):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=loc)
    o=bpy.context.object; o.name=name; o.data.materials.append(material); return o
def area(name, loc, target, power, color, size):
    bpy.ops.object.light_add(type='AREA', location=loc); l=bpy.context.object; l.name=name
    l.data.energy=power; l.data.color=color; l.data.shape='DISK'; l.data.size=size
    l.rotation_euler=(Vector(target)-l.location).to_track_quat('-Z','Y').to_euler()
def text_obj(body, loc, size, material):
    cu=bpy.data.curves.new('Sign lettering','FONT'); cu.body=body; cu.extrude=0.006; cu.bevel_depth=0.002
    o=bpy.data.objects.new(body,cu); bpy.context.collection.objects.link(o); o.location=loc; o.rotation_euler=(math.radians(90),0,0); o.data.size=size; o.data.materials.append(material); return o

# Broad wet forecourt with puddles and painted lane marks.
cube('Asphalt forecourt',(0,1,-0.22),(22,32,0.4),asphalt)
for i in range(13):
    x=random.uniform(-8,8); y=random.uniform(-8,11)
    puddle=cube('Shallow reflective puddle',(x,y,-0.005),(random.uniform(.5,2.4),random.uniform(.25,1.0),.012),glass,0.08)
    puddle.rotation_euler.z=random.uniform(-.3,.3)
for x in [-5.4,5.4]:
    cube('Faded parking stripe',(x,-3,0.0),(.09,7,.012),white)

# Main service building, grimy facade, windows and door.
cube('Station building',(0,7,2.2),(11,5.8,4.4),concrete,0.12)
cube('Front fascia',(0,4.04,3.8),(10.8,.18,.7),metal,.04)
for x in [-3.6,0,3.6]:
    cube('Dark shop window',(x,4.0,2.35),(2.65,.08,2.0),glass,.035)
    for dx in [-1.34,1.34]: cube('Window frame',(x+dx,3.92,2.35),(.07,.12,2.1),metal)
cube('Entrance door',(0,3.91,1.5),(1.15,.12,2.8),metal,.03)
cube('Door glass',(0,3.83,1.95),(.85,.025,1.6),glass)
text_obj('24 HOURS',(-2.2,3.82,3.65),.32,neon)

# Canopy and corroded supports.
cube('Canopy roof',(0,0.2,5.1),(12,5.2,.35),metal,.12)
cube('Canopy underside',(0,0.2,4.88),(11.8,5.0,.12),concrete,.04)
for x in [-5.1,5.1]:
    cube('Canopy pillar',(x,.3,2.45),(.22,.25,4.9),metal,.04)
cube('Canopy red trim',(0,-2.42,5.0),(12,.12,.28),red,.03)
for x in [-3.5,0,3.5]:
    cube('Ceiling light',(x,-.1,4.79),(1.3,.55,.035),warm,.04)

# Three old fuel pumps with hoses and display panels.
for x in [-3.4,0,3.4]:
    cube('Pump plinth',(x,-.5,.18),(1.35,1.0,.36),concrete,.08)
    cube('Fuel pump body',(x,-.5,1.35),(1.0,.72,2.0),white,.12)
    cube('Red pump crown',(x,-.5,2.27),(1.03,.75,.22),red,.06)
    cube('Digital display',(x,-.875,1.72),(.68,.025,.32),glass,.025)
    cube('Display glow',(x,-.895,1.72),(.46,.012,.12),neon,.01)
    # Flexible black hose as a curve.
    c=bpy.data.curves.new('Fuel hose','CURVE'); c.dimensions='3D'; c.bevel_depth=.035; c.bevel_resolution=4
    s=c.splines.new('BEZIER'); s.bezier_points.add(2)
    for bp,co in zip(s.bezier_points,[(x+.48,-.5,1.9),(x+.95,-.58,1.25),(x+.62,-.72,.65)]):
        bp.co=co; bp.handle_left_type='AUTO'; bp.handle_right_type='AUTO'
    ob=bpy.data.objects.new('Hanging fuel hose',c); bpy.context.collection.objects.link(ob); c.materials.append(metal)

# Roadside sign and distant utility poles.
cube('Roadside sign post',(7,4,2.1),(.18,.18,4.2),metal)
cube('Roadside sign',(7,4,3.65),(1.6,.18,.85),red,.06)
text_obj('GAS',(6.55,3.88,3.53),.38,neon)
for x in [-9,9]:
    cube('Distant wall',(x,10,3),(0.3,18,6),metal)

# Ground mist as softly lit translucent volume-like planes.
fogmat=bpy.data.materials.new('Low drifting mist'); fogmat.use_nodes=True
nt=fogmat.node_tree; nt.nodes.clear(); out=nt.nodes.new('ShaderNodeOutputMaterial')
vol=nt.nodes.new('ShaderNodeVolumePrincipled'); vol.inputs['Color'].default_value=(.42,.52,.62,1); vol.inputs['Density'].default_value=.018
nt.links.new(vol.outputs['Volume'],out.inputs['Volume'])
cube('Mist bank', (0,-1,.38),(18,20,.75),fogmat)

area('Cold moon key',(-7,-1,11),(0,2,0),1700,(.32,.48,1.0),8)
area('Warm canopy pool',(0,-1,4.6),(0,-1,0),900,(1.0,.38,.12),5)
area('Blue rim',(7,7,7),(0,3,2),1300,(.12,.32,1.0),6)

# Subtle neon flicker.
for frame,energy in [(1,5),(48,3.5),(52,5),(117,4.1),(121,5),(180,3.8),(185,5),(240,5)]:
    neon.node_tree.nodes.get('Principled BSDF').inputs['Emission Strength'].default_value=energy
    neon.node_tree.nodes.get('Principled BSDF').inputs['Emission Strength'].keyframe_insert(data_path='default_value',frame=frame)

# Slow cinematic camera push-in with a slight lateral drift.
bpy.ops.object.camera_add(location=(8,-15,3.2)); cam=bpy.context.object; scene.camera=cam
cam.data.lens=42
target=Vector((0,1.3,2.2))
for frame,loc in [(1,(8,-15,3.2)),(240,(5.6,-10.5,3.0))]:
    cam.location=loc; cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.keyframe_insert(data_path='location',frame=frame); cam.keyframe_insert(data_path='rotation_euler',frame=frame)
for fc in cam.animation_data.action.fcurves:
    for key in fc.keyframe_points: key.interpolation='BEZIER'
scene.camera.data.dof.use_dof=True
scene.camera.data.dof.focus_distance=18; scene.camera.data.dof.aperture_fstop=4.5
scene.render.image_settings.color_mode='RGB'
scene.eevee.taa_render_samples=64
scene.render.filepath='/home/runner/work/shorts/shorts/out/test_gas_station.mp4'
scene.render.resolution_percentage=100
bpy.ops.wm.save_as_mainfile(filepath='/tmp/blender_test.blend')
bpy.ops.render.render(animation=True)
