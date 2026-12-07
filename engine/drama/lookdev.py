"""Lookdev: Porträt einer Figur (Nahaufnahme) vor weichem Hintergrund.  python lookdev.py <out.png> <pct> <spp> [figur]"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import char as C  # noqa: E402

CAST = {
    'emma': {'skin': (0.86, 0.6, 0.48), 'hair': (0.32, 0.16, 0.07), 'hair_style': 'long', 'eyes': (0.22, 0.42, 0.18),
             'outfit': (0.75, 0.62, 0.52), 'seed': 2},
    'leo': {'skin': (0.78, 0.52, 0.38), 'hair': (0.06, 0.04, 0.03), 'hair_style': 'short', 'eyes': (0.25, 0.15, 0.07),
            'male': True, 'head_scale': (0.1, 0.106, 0.122), 'jaw': 0.3, 'chin': 0.08, 'mouth_w': 0.027, 'height': 1.78,
            'outfit': (0.15, 0.2, 0.32), 'lip_tint': (0.85, 0.65, 0.6), 'seed': 3},
}


def scene_setup(pct, spp):
    sc = bpy.context.scene; r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    cy = sc.cycles; cy.samples = spp; cy.use_denoising = True; cy.device = 'CPU'; cy.max_bounces = 6
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.05, 0.04, 0.035, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 0.6


def area(name, loc, look, energy, size, col):
    l = bpy.data.lights.new(name, 'AREA'); l.energy = energy; l.size = size; l.color = col
    o = C.link(bpy.data.objects.new(name, l)); o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); return o


def backdrop():
    """Warmes Wohnzimmer-Bokeh: Wand + ein paar leuchtende Kugeln (Lichterkette) weit hinten."""
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 3.0, 1.5), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.object; wall.data.materials.append(C.simple_mat('wall', (0.35, 0.22, 0.16), 0.9))
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0)); bpy.context.object.data.materials.append(C.simple_mat('floor', (0.25, 0.15, 0.1), 0.4))
    for i in range(14):
        x = -1.2 + 0.2 * i; z = 2.1 - 0.15 * math.sin(i * 0.8)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.025, location=(x, 2.9, z)); b = bpy.context.object
        m = bpy.data.materials.new(f'bulb{i}'); m.use_nodes = True; P = m.node_tree.nodes['Principled BSDF']
        P.inputs['Emission Color'].default_value = (1.0, 0.62, 0.3, 1); P.inputs['Emission Strength'].default_value = 25
        b.data.materials.append(m)


def main(out, pct=50, spp=64, who='emma', expr=None):
    bpy.ops.wm.read_factory_settings(use_empty=True); scene_setup(pct, spp); backdrop()
    c = C.build(CAST[who], who)
    C.expr(c, **(expr or {'smile': 0.6, 'look': (0.1, 0.05)}))
    hz = CAST[who].get('height', 1.62) - 0.14
    cam = bpy.data.cameras.new('cam'); cam.lens = 85; cam.dof.use_dof = True; cam.dof.aperture_fstop = 2.0
    co = C.link(bpy.data.objects.new('cam', cam)); bpy.context.scene.camera = co
    co.location = (0.15, -1.25, hz + 0.0); tgt = Vector((0, -0.05, hz - 0.08))
    co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler(); cam.dof.focus_distance = (Vector((0.0, -0.09, hz)) - co.location).length
    area('key', (-0.7, -0.9, hz + 0.6), (0, 0, hz), 35, 0.8, (1.0, 0.88, 0.75))
    area('fill', (0.9, -0.7, hz), (0, 0, hz), 8, 1.2, (0.75, 0.85, 1.0))
    area('rim', (0.5, 0.7, hz + 0.4), (0, 0, hz), 30, 0.4, (1.0, 0.8, 0.6))
    bpy.context.scene.render.filepath = out; bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], int(a[1]) if len(a) > 1 else 50, int(a[2]) if len(a) > 2 else 64, a[3] if len(a) > 3 else 'emma')
