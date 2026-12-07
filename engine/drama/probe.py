"""Öffnet ein Blender-Studio-Rig (ohne eingebettete Skripte auszuführen), listet den Aufbau und rendert ein Porträt.
python probe.py <blend> <out.png>"""
import sys

import bpy
from mathutils import Vector

blend, out = sys.argv[1:3]
bpy.ops.wm.open_mainfile(filepath=blend)
print('SCENES', [s.name for s in bpy.data.scenes])
print('COLLS', [c.name for c in bpy.data.collections][:60])
arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
print('ARMATURES', [(a.name, len(a.data.bones)) for a in arms])
for a in arms[:2]:
    print('BONES', a.name, [b.name for b in a.data.bones if not b.name.startswith(('ORG', 'MCH', 'DEF'))][:300])
print('ACTIONS', [ac.name for ac in bpy.data.actions][:80])
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
print('MESHES', [(m.name, len(m.data.vertices)) for m in meshes][:80])
sc = bpy.context.scene
print('CAMS', [o.name for o in sc.objects if o.type == 'CAMERA'], 'LIGHTS', [o.name for o in sc.objects if o.type == 'LIGHT'], 'ENGINE', sc.render.engine)
vis = [m for m in sc.objects if m.type == 'MESH' and m.visible_get()]
heads = [m for m in vis if 'head' in m.name.lower()] or vis
bb = [m.matrix_world @ Vector(c) for m in heads for c in m.bound_box]
lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
print('HEADBOX', heads[0].name if heads else None, lo, hi)
c = (lo + hi) / 2; h = max(0.05, (hi - lo).z)
cam = bpy.data.cameras.new('pc'); cam.lens = 85; co = bpy.data.objects.new('pc', cam); sc.collection.objects.link(co); sc.camera = co
co.location = c + Vector((0.25 * h, -4.5 * h, 0.1 * h)); co.rotation_euler = (c - co.location).to_track_quat('-Z', 'Y').to_euler()
cam.dof.use_dof = True; cam.dof.focus_distance = (c - co.location).length; cam.dof.aperture_fstop = 2.8
for nm, loc, e, col in (('k', (-1.5, -2, 1.2), 400, (1, .9, .8)), ('f', (2, -1.5, 0.2), 120, (.8, .9, 1)), ('r', (1, 2, 1.5), 300, (1, .85, .7))):
    l = bpy.data.lights.new(nm, 'AREA'); l.energy = e * h * h * 4; l.size = h * 2; l.color = col
    o = bpy.data.objects.new(nm, l); sc.collection.objects.link(o); o.location = c + Vector(loc) * h * 3
    o.rotation_euler = (c - o.location).to_track_quat('-Z', 'Y').to_euler()
r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = 50
sc.cycles.samples = 64; sc.cycles.use_denoising = True; sc.view_settings.view_transform = 'AgX'
r.filepath = out; r.image_settings.file_format = 'PNG'; bpy.ops.render.render(write_still=True)
co.location = c + Vector((0.4 * h, -14 * h, -2.5 * h)); co.rotation_euler = ((c - Vector((0, 0, 3 * h))) - co.location).to_track_quat('-Z', 'Y').to_euler()
cam.lens = 50; cam.dof.use_dof = False; r.filepath = out.replace('.png', '_full.png'); bpy.ops.render.render(write_still=True)
