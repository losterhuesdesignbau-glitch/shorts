"""KINETIC – „These 3 ships sink on purpose": FLIP (1962), Bathyscaphe Trieste (1960), Blue Marlin (Schwerlastschiff, Thunder-Horse-Transport 2004).
Gleicher Stil wie trains.py (helle Welten, Röntgen-Schnitt auf Rastergrund). Bausteine kommen aus trains.py.
  python ships.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fx
from fx import YEL, arrow, curved_arrow, measure, pop, text3d
from trains import (FPS, box, cyl, empty, key, light, link, mat, n_, nodes, noisy, render_setup, rod, set_lab, sky_world, smooth,  # noqa: E402
                    sph, sun)


# ------------------------------------------------------------------ Welten
def ocean(choppy=0.5, size=12):
    sky_world((0.74, 0.83, 0.93), (0.2, 0.4, 0.74)); s = sun(36, -40, 3.6)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0)); sea = bpy.context.object; sea.name = 'sea'
    oc = sea.modifiers.new('ocean', 'OCEAN'); oc.geometry_mode = 'GENERATE'; oc.resolution = size
    oc.spatial_size = 80; oc.repeat_x = 14; oc.repeat_y = 14; oc.wave_scale = choppy; oc.choppiness = 1.0; oc.wind_velocity = 14; oc.depth = 200
    key(oc, 'time', [(1, 0.0), (600, 25.0)], interp='LINEAR')
    for p in sea.data.polygons: p.use_smooth = True
    sea.location = (-560, -560, 0)
    wm = mat('water', (0.01, 0.09, 0.13), 0.05)
    P = wm.node_tree.nodes['Principled BSDF']
    if 'Specular IOR Level' in P.inputs: P.inputs['Specular IOR Level'].default_value = 0.6
    sea.data.materials.append(wm)
    bpy.ops.mesh.primitive_plane_add(size=30000, location=(0, 0, -0.15)); far = bpy.context.object; far.name = 'farsea'; far.data.materials.append(wm)
    return s


def underwater(depth=0.0, snow=True, center=(0, 0, 0), span=(60, 60, 140), seed=3):
    """depth 0 = hell (nahe Oberfläche) … 1 = tiefschwarz"""
    w = bpy.data.worlds.new('deep'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground')
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = -0.4; mr.inputs['From Max'].default_value = 0.9; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    k = 1 - depth
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.002 * k, 0.012 * k + 0.001, 0.025 * k + 0.002, 1)
    cr.color_ramp.elements[1].color = (0.02 * k + 0.001, 0.16 * k + 0.004, 0.28 * k + 0.008, 1)
    lk.new(mr.outputs[0], cr.inputs[0]); lk.new(cr.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs['Surface'])
    if depth < 0.5:
        light('SUN', (0, 0, 50), 2.2 * k, (0.6, 0.85, 1.0), 6, rot=(math.radians(12), 0, 0), name='sunw')
        rm = bpy.data.materials.new('ray'); nt, nd, lk = nodes(rm); out = n_(nd, 'ShaderNodeOutputMaterial')
        tr = n_(nd, 'ShaderNodeBsdfTransparent'); em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.5, 0.8, 1.0, 1)
        em.inputs['Strength'].default_value = 0.35 * k
        gr = n_(nd, 'ShaderNodeTexGradient'); gr.gradient_type = 'LINEAR'; tcc = n_(nd, 'ShaderNodeTexCoord'); lk.new(tcc.outputs['Generated'], gr.inputs['Vector'])
        mx = n_(nd, 'ShaderNodeMixShader'); lk.new(gr.outputs['Fac'], mx.inputs[0]); lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
        add = n_(nd, 'ShaderNodeAddShader'); lk.new(mx.outputs[0], add.inputs[0]); lk.new(tr.outputs[0], add.inputs[1])
        lk.new(mx.outputs[0], out.inputs['Surface'])
        rr = random.Random(seed)
        for i in range(0):   # Lichtstrahlen-Flächen sahen wie Balken aus → aus
            x = center[0] + rr.uniform(-40, 40); y = center[1] + rr.uniform(5, 60)
            o = box('ray', (x, y, center[2] + 20), (rr.uniform(1.5, 4), 0.05, 90), rm, rot=(0, rr.uniform(-0.25, 0.25), rr.uniform(-0.5, 0.5)))
            o.visible_shadow = False
    if snow:
        sm = mat('snow', (0.8, 0.85, 0.85), 0.8)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.035, location=(0, 0, -9000)); proto = bpy.context.object; proto.data.materials.append(sm)
        coll = bpy.data.collections.new('snowc'); coll.objects.link(proto); bpy.context.scene.collection.objects.unlink(proto); proto.location = (0, 0, 0)
        rr = random.Random(seed + 1)
        for i in range(900):
            o = link(bpy.data.objects.new('mote', None)); o.instance_type = 'COLLECTION'; o.instance_collection = coll
            o.location = (center[0] + rr.uniform(-span[0] / 2, span[0] / 2), center[1] + rr.uniform(-span[1] / 2, span[1] / 2), center[2] + rr.uniform(-span[2] / 2, span[2] / 2))
            s = rr.uniform(0.5, 1.6); o.scale = (s, s, s)


# ------------------------------------------------------------------ Schiffe
def flip(name='flip'):
    R = empty(name)
    white = mat('fwhite', (0.85, 0.85, 0.82), 0.45, coat=0.2); grey = mat('fgrey', (0.36, 0.38, 0.4), 0.5, 0.2)
    red = mat('fred', (0.45, 0.07, 0.05), 0.55); dark = mat('fdark', (0.05, 0.05, 0.06), 0.4, 0.5); glass = mat('fglass', (0.02, 0.03, 0.05), 0.08)
    box('bow', (8.5, 0, 0.6), (17, 7.9, 7.2), white, R, bevel=0.15)
    box('bowtip', (17.6, 0, 0.6), (1.6, 5.6, 6.0), white, R, bevel=0.3)
    for k in range(4):
        box('port', (3 + k * 3.6, 3.97, 1.6), (1.0, 0.06, 0.9), glass, R); box('port', (3 + k * 3.6, -3.97, 1.6), (1.0, 0.06, 0.9), glass, R)
        box('portv', (17.0 + 1.0 * (k % 2), -1.6 + k * 1.0, 3.3), (0.3, 0.6, 0.5), glass, R) if k < 3 else None
    box('cabin', (12, 0, 5.2), (6, 5, 2.4), white, R, bevel=0.08)
    for x in (2.0, 9.0):
        box('boomroot', (x, -4.2, 0.6), (1.0, 0.6, 1.0), grey, R)
        b = box('boom', (x, -4.2 - 9, 0.6), (0.45, 18, 0.45), grey, R)
        for t in range(9): rod('lattice', (x, -4.5 - t * 2, 0.6), (x, -5.5 - t * 2, 1.1), 0.04, grey, R, verts=4)
    cyl('mast', (17.5, 0, 6.2), 0.12, 5.0, dark, R, rot=(0, 0, 0), verts=8)
    rod('antenna', (18.5, 0, 1.0), (24.0, 0, 1.0), 0.06, dark, R, verts=6)
    # Rumpf-Röhre (dicker am Ende, das nach unten zeigt)
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=2.0, radius2=3.9, depth=91, location=(-45.5, 0, 0), rotation=(0, -math.pi / 2, 0))
    t = bpy.context.object; t.name = 'tube'
    for p in t.data.polygons: p.use_smooth = True
    t.data.materials.append(grey); t.parent = R
    cyl('band', (-88, 0, 0), 3.85, 6.0, red, R, rot=(0, math.pi / 2, 0), verts=48)
    sph('endcap', (-91, 0, 0), (0.9, 3.9, 3.9), red, R)
    return R


def trieste(name='trieste', xray=False, crew=False):
    R = empty(name)
    hull = mat('thull', (0.72, 0.7, 0.62), 0.45, coat=0.2); dark = mat('tdark', (0.05, 0.05, 0.06), 0.4, 0.6)
    steel = mat('tsteel', (0.3, 0.31, 0.33), 0.35, 0.8); glass = mat('tglass', (0.05, 0.2, 0.3), 0.05)
    if xray:
        xm = bpy.data.materials.new('txray'); nt, nd, lk = nodes(xm); out = n_(nd, 'ShaderNodeOutputMaterial')
        tr = n_(nd, 'ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (0.95, 0.97, 1.0, 1)
        lk.new(tr.outputs[0], out.inputs['Surface']); hull_m = xm
    else:
        hull_m = hull
    body = cyl('float', (0, 0, 0), 1.9, 11.0, hull_m, R, rot=(0, math.pi / 2, 0), verts=40)
    sph('nose', (5.5, 0, 0), (2.6, 1.9, 1.9), hull_m, R); sph('tail', (-5.5, 0, 0), (3.2, 1.9, 1.9), hull_m, R)
    box('deck', (0, 0, 1.95), (12, 1.6, 0.15), steel if not xray else hull_m, R)
    box('tower', (0.6, 0, 2.9), (1.6, 1.3, 1.8), hull_m, R, bevel=0.1)
    for x in (-1.6, 1.6):
        cyl('shottub', (x, 0, -2.2), 0.45, 1.6, dark, R, verts=20)
    sph_m = steel
    s = sph('sphere', (0, 0, -3.3), (1.08, 1.08, 1.08), sph_m if not xray else hull_m, R, seg=32)
    if xray:
        for nm, ob in (('floatw', body), ('spherew', s)):
            wf = ob.copy(); wf.data = ob.data.copy(); link(wf); wf.name = nm; wf.data.materials.clear()
            wm = wf.modifiers.new('wire', 'WIREFRAME'); wm.thickness = 0.02
            em = bpy.data.materials.new('tline'); nt, nd, lk = nodes(em); out = n_(nd, 'ShaderNodeOutputMaterial')
            e = n_(nd, 'ShaderNodeEmission'); e.inputs['Color'].default_value = (0.75, 0.9, 1.0, 1); e.inputs['Strength'].default_value = 2.5
            lk.new(e.outputs[0], out.inputs['Surface']); wf.data.materials.append(em)
        gas = mat('gas', (0.9, 0.62, 0.1), 0.3)
        cyl('gasoline', (0, 0, -0.1), 1.7, 10.4, gas, R, rot=(0, math.pi / 2, 0), verts=32)
        box('gaslabel', (0, 0, 0), (0.1, 0.1, 0.1), gas, R).hide_render = True
    cyl('porthole', (1.07, 0, -3.3), 0.13, 0.1, glass, R, rot=(0, math.pi / 2, 0), verts=16)
    cyl('shaft', (0, 0, -2.0), 0.35, 1.2, steel if not xray else hull_m, R, verts=16)
    if crew:
        skin = mat('tskin', (0.75, 0.55, 0.42), 0.6); suit = mat('tsuit', (0.15, 0.2, 0.32), 0.7)
        for dx in (-0.38, 0.38):
            cyl('crewbody', (dx, 0.1, -3.55), 0.22, 0.7, suit, R, rot=(0.3, 0, 0), verts=10)
            sph('crewhead', (dx, 0.2, -3.05), (0.14, 0.14, 0.16), skin, R, seg=12)
    lamp = bpy.data.lights.new('tlamp', 'SPOT'); lamp.energy = 0; lamp.spot_size = math.radians(70); lamp.color = (1.0, 0.95, 0.85)
    lo = link(bpy.data.objects.new('tlamp', lamp)); lo.location = (1.3, 0, -3.6); lo.rotation_euler = (0, math.radians(125), 0); lo.parent = R
    return R, lo


def marlin(name='marlin', xray=False, B=63):
    R = empty(name)
    hull = mat('mhull', (0.06, 0.08, 0.12), 0.45, coat=0.2); red = mat('mred', (0.42, 0.06, 0.04), 0.6)
    deck = noisy('mdeck', (0.32, 0.22, 0.16), (0.42, 0.3, 0.2), 0.3, 0.8); white = mat('mwhite', (0.88, 0.88, 0.85), 0.45)
    glass = mat('mglass', (0.02, 0.03, 0.05), 0.08); funnel = mat('mfun', (0.75, 0.35, 0.05), 0.5); orange = mat('mlife', (0.95, 0.4, 0.05), 0.5)
    rail = mat('mrail', (0.85, 0.85, 0.82), 0.5)
    if xray:
        xm = bpy.data.materials.new('mxray'); nt, nd, lk = nodes(xm); out = n_(nd, 'ShaderNodeOutputMaterial')
        tr = n_(nd, 'ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (0.85, 0.9, 0.95, 1)
        pb = n_(nd, 'ShaderNodeBsdfPrincipled'); pb.inputs['Base Color'].default_value = (0.06, 0.08, 0.12, 1)
        mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.25; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(pb.outputs[0], mx.inputs[2])
        lk.new(mx.outputs[0], out.inputs['Surface']); hull = red = xm
    h = box('hull', (0, 0, -2.0), (224, B, 10.6), hull, R)
    box('antifoul', (0, 0, -9.0), (224.2, B + 0.2, 4.0), red, R)
    box('deck', (0, 0, 3.4), (224, B, 0.2), deck, R)
    box('bowtip', (113, 0, -2.0), (6, B - 4, 10.6), hull, R, bevel=2.0)
    if xray:
        wf = h.copy(); wf.data = h.data.copy(); link(wf); wf.data.materials.clear(); wf.parent = R
        wm = wf.modifiers.new('sub', 'SUBSURF'); wm.subdivision_type = 'SIMPLE'; wm.levels = wm.render_levels = 3
        wr = wf.modifiers.new('wire', 'WIREFRAME'); wr.thickness = 0.12
        wf.data.materials.append(emit_line())
        for x in range(-100, 101, 25): box('bulkhead', (x, 0, -2.0), (0.4, B - 1, 10.4), mat('bh', (0.3, 0.32, 0.35), 0.5), R)
    box('accom', (98, 0, 14.0), (22, 40, 21), white, R, bevel=0.3)
    for z in (8, 12, 16, 20):
        for sgn in (-1, 1): box('wrow', (98, sgn * 20.05, z), (18, 0.2, 1.4), glass, R)
        box('wfront', (86.95, 0, z), (0.2, 34, 1.4), glass, R)
    box('bridge', (96, 0, 26.0), (14, 52, 3.0), white, R, bevel=0.2)
    box('bwin', (88.9, 0, 26.2), (0.2, 48, 1.6), glass, R)
    box('funnel', (104, 12, 30), (5, 4, 7), funnel, R)
    rod('rmast', (100, 0, 27.5), (100, 0, 36), 0.25, white, R, verts=8); box('radar', (100, 0, 34), (0.6, 5, 0.4), white, R)
    sph('lifeboat', (108.5, -16, 9.5), (4.5, 1.6, 1.4), orange, R)
    box('casing', (-104, B / 2 - 6, 12.0), (12, 8, 17), white, R, bevel=0.2)
    box('casing2', (-104, -(B / 2 - 5), 9.0), (10, 6, 11), white, R, bevel=0.2)
    for x in range(-110, 86, 6):
        for sgn in (-1, 1): rod('rp', (x, sgn * (B / 2 - 0.3), 3.5), (x, sgn * (B / 2 - 0.3), 4.6), 0.06, rail, R, verts=4)
    for sgn in (-1, 1): rod('rtop', (-110, sgn * (B / 2 - 0.3), 4.6), (86, sgn * (B / 2 - 0.3), 4.6), 0.07, rail, R, verts=4)
    for x in range(-100, 80, 20): box('bollard', (x, B / 2 - 2, 4.0), (0.8, 0.8, 1.0), white, R)
    return R


def emit_line(col=(0.75, 0.9, 1.0), s=2.5):
    em = bpy.data.materials.new('xline'); nt, nd, lk = nodes(em); out = n_(nd, 'ShaderNodeOutputMaterial')
    e = n_(nd, 'ShaderNodeEmission'); e.inputs['Color'].default_value = (*col, 1); e.inputs['Strength'].default_value = s
    lk.new(e.outputs[0], out.inputs['Surface']); return em


def platform(name='rig'):
    R = empty(name)
    yel = mat('ryel', (0.85, 0.55, 0.08), 0.5); grey = mat('rgrey', (0.45, 0.46, 0.47), 0.5, 0.4)
    orange = mat('ror', (0.8, 0.3, 0.05), 0.5); white = mat('rwhite', (0.85, 0.85, 0.82), 0.5); green = mat('rgreen', (0.15, 0.4, 0.2), 0.6)
    for y in (-34, 34): box('pontoon', (0, y, 4.5), (100, 16, 9), yel, R, bevel=1.0)
    for x in (-38, 38):
        for y in (-34, 34): box('column', (x, y, 22), (16, 16, 26), yel, R, bevel=1.0)
    box('rdeck', (0, 0, 40), (100, 90, 10), grey, R)
    rr = random.Random(4)
    for k in range(12):
        x = rr.uniform(-40, 40); y = rr.uniform(-35, 35); m = rr.choice((orange, white, grey, green))
        box('module', (x, y, 45 + rr.uniform(0, 3)), (rr.uniform(8, 18), rr.uniform(8, 16), rr.uniform(4, 9)), m, R)
    # Bohrturm (Gitter)
    for sx in (-1, 1):
        for sy in (-1, 1): rod('derrick', (10 + sx * 5, -5 + sy * 5, 45), (10 + sx * 1.2, -5 + sy * 1.2, 95), 0.35, white, R, verts=6)
    for z in range(50, 95, 6):
        w = 5 - (z - 45) / 50 * 3.8
        for (a, b) in (((-w, -w), (w, -w)), ((w, -w), (w, w)), ((w, w), (-w, w)), ((-w, w), (-w, -w))):
            rod('dl', (10 + a[0], -5 + a[1], z), (10 + b[0], -5 + b[1], z), 0.18, white, R, verts=4)
    cyl('helideck', (-42, 38, 52), 11, 0.6, green, R, verts=32)
    rod('crane', (30, 35, 47), (58, 45, 70), 0.6, orange, R, verts=6)
    rod('flare', (-48, -40, 46), (-85, -60, 70), 0.8, grey, R, verts=6)
    return R


def small_ship(name='freighter'):
    R = empty(name)
    hull = mat('shull', (0.35, 0.08, 0.06), 0.5); white = mat('swhite', (0.88, 0.88, 0.85), 0.5); deck = mat('sdeck', (0.25, 0.3, 0.28), 0.6)
    box('hull', (0, 0, 0.5), (70, 12, 7), hull, R, bevel=0.5); box('bow', (36, 0, 0.5), (6, 8, 7), hull, R, bevel=2.5)
    box('deck', (0, 0, 4.1), (70, 12, 0.2), deck, R); box('bridge', (-28, 0, 8), (9, 11, 8), white, R, bevel=0.2)
    rr = random.Random(2)
    for k in range(6):
        box('cont', (-14 + k * 8.5, 0, 6.2), (7.5, 10, 4), mat(f'cont{k}', rr.choice(((0.1, 0.25, 0.5), (0.7, 0.3, 0.05), (0.15, 0.4, 0.2))), 0.7), R)
    return R


def mop(name='mop'):
    R = empty(name)
    wood = mat('mwood', (0.55, 0.38, 0.2), 0.6); cotton = mat('mcotton', (0.85, 0.83, 0.75), 0.9)
    cyl('handle', (0, 0, 0.8), 0.035, 1.5, wood, R, verts=12)
    cyl('cap', (0, 0, 0.06), 0.09, 0.1, mat('mclip', (0.1, 0.25, 0.6), 0.4), R, verts=16)
    rr = random.Random(5)
    for k in range(90):
        a = rr.uniform(0, 6.28); r = rr.uniform(0.04, 0.2); l = rr.uniform(0.4, 0.6)
        rod('strand', (math.cos(a) * 0.04, math.sin(a) * 0.04, 0.08), (math.cos(a) * (r + 0.08), math.sin(a) * (r + 0.08), 0.08 - l), 0.012, cotton, R, verts=5)
    return R


def water_slab(size, z0, z1, center=(0, 0)):
    wm = bpy.data.materials.new('xwater'); nt, nd, lk = nodes(wm); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (0.55, 0.82, 0.95, 1)
    em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.1, 0.45, 0.6, 1); em.inputs['Strength'].default_value = 0.6
    mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.18; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    box('xwater', (center[0], center[1], (z0 + z1) / 2), (size[0], size[1], z1 - z0), wm)
    lm = mat('waterline', (0.6, 0.9, 1.0)); box('wl', (center[0], center[1] - size[1] / 2 - 0.01, z1), (size[0], 0.03, max(0.05, size[0] / 400)), lm)


# ------------------------------------------------------------------ Shots
def anim_per_frame(n, fn):
    for f in range(1, n + 1): fn(f, (f - 1) / max(1, n - 1))


def sea_env(n, behind=math.pi / 2, gull_c=None, isl=True):
    s = ocean(0.8)
    fx.clouds(24, 4, behind=behind)
    if isl: fx.islands(6, 7, behind=behind)
    if gull_c: fx.gulls(5, gull_c, 35, n)
    return s


def glass_tank(loc, size, name='tank'):
    gm = bpy.data.materials.new('tankglass'); nt, nd, lk = nodes(gm); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); fr = n_(nd, 'ShaderNodeLayerWeight'); fr.inputs['Blend'].default_value = 0.2
    gl = n_(nd, 'ShaderNodeBsdfPrincipled'); gl.inputs['Roughness'].default_value = 0.05; gl.inputs['Base Color'].default_value = (1, 1, 1, 1)
    mx = n_(nd, 'ShaderNodeMixShader'); lk.new(fr.outputs['Fresnel'], mx.inputs[0]); lk.new(tr.outputs[0], mx.inputs[1]); lk.new(gl.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    box(name, (loc[0], loc[1], loc[2] + size[2] / 2), size, gm)
    box(name + 'base', (loc[0], loc[1], loc[2] - 0.05), (size[0] + 0.2, size[1] + 0.2, 0.1), mat('tankb', (0.1, 0.1, 0.1), 0.4, 0.5))


def silt(center, n_frames, t0, seed=5):
    rr = random.Random(seed); m = bpy.data.materials.new('silt'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); pb = n_(nd, 'ShaderNodeBsdfPrincipled'); pb.inputs['Base Color'].default_value = (0.4, 0.35, 0.28, 1)
    mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.15; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(pb.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    f0 = 1 + int(t0 * FPS)
    for i in range(36):
        a = rr.uniform(0, 6.28); r = rr.uniform(2, 7)
        o = sph('silt', center, (1, 1, 0.6), m, seg=12); o.visible_shadow = False
        o.scale = (0.01, 0.01, 0.01); o.keyframe_insert('scale', frame=1); o.keyframe_insert('scale', frame=f0)
        s = rr.uniform(0.4, 1.1); o.location = center; o.keyframe_insert('location', frame=f0)
        o.scale = (s, s, s * 0.6); o.keyframe_insert('scale', frame=n_frames)
        o.location = (center[0] + math.cos(a) * r, center[1] + math.sin(a) * r, center[2] + rr.uniform(0.3, 2.5)); o.keyframe_insert('location', frame=n_frames)


def spray(parent, x0, x1, side, z, n_frames, t0, t1):
    """Wasserstrahlen beim Auspumpen (Partikel) an einer Rumpfseite"""
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, side, z)); em = bpy.context.object; em.name = 'spray_em'
    em.scale = (x1 - x0, 0.1, 1.0); em.rotation_euler.x = math.pi / 2 * (1 if side < 0 else -1)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.35, location=(0, 0, -900)); drop = bpy.context.object
    drop.data.materials.append(mat('spraym', (0.9, 0.95, 1.0), 0.2))
    ps = em.modifiers.new('sp', 'PARTICLE_SYSTEM').particle_system.settings
    ps.count = 2500; ps.frame_start = 1 + int(t0 * FPS); ps.frame_end = 1 + int(t1 * FPS); ps.lifetime = 30; ps.normal_factor = 9; ps.factor_random = 2
    ps.render_type = 'OBJECT'; ps.instance_object = drop; ps.particle_size = 1.0; ps.size_random = 0.6
    em.show_instancer_for_render = False
    em.parent = parent; em.matrix_parent_inverse = parent.matrix_world.inverted()


def trench(scale=100.0):
    """Ozean-Querschnitt mit Marianengraben; 1 Einheit = scale Meter. Oberfläche z=0."""
    rock = noisy('trock', (0.24, 0.2, 0.16), (0.36, 0.3, 0.24), 0.08, 0.9)
    prof = [(-160, -40), (-60, -42), (-38, -55), (-22, -80), (-8, -104), (0, -109.2), (6, -104), (20, -78), (34, -58), (58, -45), (160, -44)]
    import bmesh
    me = bpy.data.meshes.new('seafloor'); bm = bmesh.new(); vs_f, vs_b = [], []
    for x, z in prof:
        vs_f.append(bm.verts.new((x, -6, z))); vs_b.append(bm.verts.new((x, 6, z)))
    bot_f = bm.verts.new((160, -6, -140)); bot_f2 = bm.verts.new((-160, -6, -140)); bot_b = bm.verts.new((160, 6, -140)); bot_b2 = bm.verts.new((-160, 6, -140))
    bm.faces.new(vs_f + [bot_f, bot_f2]); bm.faces.new(list(reversed(vs_b)) + [bot_b2, bot_b])
    for i in range(len(prof) - 1): bm.faces.new((vs_f[i], vs_f[i + 1], vs_b[i + 1], vs_b[i]))
    bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('seafloor', me)); o.data.materials.append(rock)
    wm = bpy.data.materials.new('twater'); nt, nd, lk = nodes(wm); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (0.5, 0.75, 0.95, 1)
    em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.05, 0.3, 0.5, 1); em.inputs['Strength'].default_value = 0.5
    mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.22; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    box('twater', (0, 0, -55), (320, 11.8, 110), wm)
    box('surface', (0, -6.0, 0), (320, 0.2, 0.4), fx.emit('surf', (0.6, 0.9, 1.0), 3))
    for d in range(0, 11001, 2000):
        z = -d / scale
        box('tick', (27, -6.1, z), (4, 0.2, 0.3), fx.emit('tick', (1, 1, 1), 2))
        if d: text3d(f'{d:,} M', (30, -6.2, z), 2.4, (1, 1, 1), align='LEFT', strength=2.0)
    return o


def mountain(base_z, height, name='everest'):
    gm = bpy.data.materials.new('ghost'); nt, nd, lk = nodes(gm); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.9, 0.92, 0.95, 1); em.inputs['Strength'].default_value = 0.7
    mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.22; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=height * 0.32, depth=height, location=(0, 2, base_z + height / 2)); c = bpy.context.object; c.name = name
    for v in c.data.vertices:
        if v.co.z < height / 2 - 1: v.co.x += noise.noise(Vector((v.co.x / 10, v.co.y / 10, 3))) * height * 0.08
    c.scale = (1, 0.12, 1); c.data.materials.append(gm)
    return c


def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    k = shot['shot']; T = n / FPS
    lens = 26; keys = None; follow = None

    def kf(obj, f, loc=None, rot=None):
        if loc is not None: obj.location = loc; obj.keyframe_insert('location', frame=f)
        if rot is not None: obj.rotation_euler = rot; obj.keyframe_insert('rotation_euler', frame=f)

    def bob(obj, f, base, amp=0.01, z=0.0):
        kf(obj, f, rot=(base[0] + math.sin(f * 0.09) * amp, base[1] + math.sin(f * 0.07) * amp, base[2]))

    def F_(t): return 1 + int(t * FPS)

    if k in ('a01', 'a06'):
        sea_env(n, math.pi / 2, (0, 0, 22) if k == 'a01' else None)
        F = flip(); F.rotation_euler = (0, -math.pi / 2, 0)
        anim_per_frame(n, lambda f, u: bob(F, f, (0, -math.pi / 2, 0), 0.01))
        t = fx.tug(); t.location = (-38, 30, 0); t.rotation_euler.z = 0.6
        fx.buoy((26, -14, 0)); fx.buoy((-60, -40, 0), (0.1, 0.5, 0.15))
        if k == 'a01':
            keys = [[0, (52, -44, 3.5), (0, 0, 9)], [0.5, (44, -52, 3.0), (0, 0, 9.5)], [1, (32, -58, 2.6), (0, 0, 10)]]; lens = 24
        else:
            sh = small_ship(); fx.wake(90, 14, (-36, 0, 0.06), 0, sh)
            kf(sh, 1, loc=(-60, -75, 0)); kf(sh, n, loc=(-60 + 6 * T, -75, 0))
            follow = sh
            keys = [[0, (-12, 3.5, 8.8), (60, 75, 7)], [1, (-10, 3.8, 8.6), (56, 75, 8)]]; lens = 26
    elif k == 'a02':
        sea_env(n, math.pi / 2, None)
        M = marlin(); P = platform(); P.parent = M; P.location = (-10, 0, 3.5)
        fx.wake(320, 70, (-112, 0, 0.06), 0, M)
        t = fx.tug(); t.location = (40, -70, 0); fx.wake(60, 10, (-13, 0, 0.06), 0, t)
        for o, x0 in ((M, 0), (t, 40)): kf(o, 1, loc=(x0, o.location.y, 0)); kf(o, n, loc=(x0 + 5 * T, o.location.y, 0))
        keys = [[0, (-230, -260, 140), (0, 0, 20)], [1, (-190, -270, 120), (14, 0, 20)]]; lens = 30
    elif k in ('a03', 'a04'):
        sea_env(n, math.pi / 2, (0, 20, 18))
        F = flip()
        if k == 'a03':
            t = fx.tug(); fx.wake(70, 12, (-13, 0, 0.06), 0, t); fx.wake(130, 16, (-91, 0, 0.06), 0, F)
            line = rod('towline', (19, 0, 1.5), (46, 0, 2.0), 0.08, mat('rope', (0.85, 0.8, 0.6), 0.8))
            for o, x0 in ((F, 0), (t, 60), (line, 0)):
                kf(o, 1, loc=(x0, 0, 0.3 if o is F else 0)); kf(o, n, loc=(x0 + 3 * T, 0, 0.3 if o is F else 0))
            anim_per_frame(n, lambda f, u: bob(F, f, (0, 0, 0), 0.008))
            keys = [[0, (75, -36, 11), (-10, 0, 1)], [1, (62, -42, 9), (-2, 0, 1)]]; lens = 26
        else:
            def tip(f, u):
                w = smooth(max(0, min(1, (u - 0.12) / 0.8)))
                kf(F, f, loc=(0, 0, 0.3 * (1 - w)), rot=(0, -math.pi / 2 * w, 0))
            anim_per_frame(n, tip)
            ca = curved_arrow((0, -12, 0), 32, 0.05, math.pi / 2 - 0.08, fx.YEL, 0.5); pop(ca, F_(0.4), F_(0.9))
            tx = text3d('90°', (25, -12, 26), 7, fx.YEL); pop(tx, F_(1.0), F_(1.4))
            t = fx.tug(); t.location = (-30, 45, 0); t.rotation_euler.z = 2.4
            keys = [[0, (30, -120, 18), (5, 0, 8)], [1, (22, -112, 14), (5, 0, 10)]]; lens = 28
    elif k == 'a05':
        set_lab(); F = flip(); F.rotation_euler = (0, -math.pi / 2, 0)
        water_slab((40, 40), -96, 0)
        for o in bpy.data.objects:
            if o.name.startswith('Plane'): o.location.z = -100
            if o.type == 'LIGHT': o.data.energy *= 14; o.data.size = 60; o.location = Vector(o.location) * 6
        measure((24, -21, 0), (24, -21, 18.5), '17 M', n, 0.3, 0.6, fx.YEL, size=13, label_off=(22, 0, 0))
        measure((24, -21, -91), (24, -21, 0), '91 M', n, 1.9, 0.9, (1, 1, 1), size=15, label_off=(24, 0, 0))
        tw = fx.skyscraper((-55, 0, -100), 24, 93); pop(tw, F_(2.9), F_(3.6))
        tt = text3d('30 FLOORS', (-55, -13, -2), 8.0, (1, 1, 1), strength=1.6); pop(tt, F_(3.2), F_(3.8))
        keys = [[0, (-25, -235, -25), (-10, 0, -42)], [1, (-12, -225, -32), (-10, 0, -42)]]; lens = 28
    elif k == 'a07':
        set_lab(); M = mop()
        glass_tank((-0.9, 0, 0), (1.3, 1.3, 1.6), 'tank1'); glass_tank((0.9, 0, 0), (1.3, 1.3, 1.6), 'tank2')
        water_slab((1.2, 1.2), 0.0, 1.0, (-0.9, 0)); water_slab((1.2, 1.2), 0.0, 1.0, (0.9, 0))
        M.location = (-0.9, 0, 0.95); M.scale = (0.8, 0.8, 0.8)
        Fm = flip('fmini'); Fm.rotation_euler = (0, -math.pi / 2, 0); Fm.scale = (0.009, 0.009, 0.009); Fm.location = (0.9, 0, 0.92)
        anim_per_frame(n, lambda f, u: (kf(M, f, rot=(math.sin(f * 0.11) * 0.04, math.sin(f * 0.13) * 0.03, 0)), kf(Fm, f, rot=(math.sin(f * 0.1 + 1) * 0.03, -math.pi / 2 + math.sin(f * 0.12) * 0.02, 0))))
        t1 = text3d('MOP', (-0.9, -0.8, 2.05), 0.22, (1, 1, 1)); t2 = text3d('FLIP', (0.9, -0.8, 2.05), 0.22, fx.YEL)
        pop(t1, F_(0.5), F_(0.9)); pop(t2, F_(1.4), F_(1.8))
        keys = [[0, (-1.4, -6.4, 2.3), (0, 0, 1.0)], [1, (-0.4, -5.6, 2.0), (0, 0, 1.05)]]; lens = 30
    elif k == 'b01':
        sea_env(n, math.pi / 2, (0, 0, 20))
        Tr, lo = trieste(); kf(Tr, 1, loc=(0, 0, -0.3)); kf(Tr, n, loc=(0.6 * T, 0, -0.3))
        anim_per_frame(n, lambda f, u: bob(Tr, f, (0, 0, 0), 0.02))
        sh = small_ship(); sh.location = (-110, 190, 0); sh.rotation_euler.z = 0.3
        t = fx.tug(); t.location = (40, 35, 0); t.rotation_euler.z = -0.5
        keys = [[0, (16, -16, 2.4), (0, 0, 1.0)], [1, (12, -15, 2.0), (0, 0, 1.2)]]; lens = 26
    elif k in ('b02', 'b06'):
        z0 = -15 if k == 'b02' else -1200
        Tr, lo = trieste(xray=(k == 'b02'))
        underwater(0.15 if k == 'b02' else 1.0, True, (0, 0, z0 - 4), (50, 50, 40))
        if k == 'b02':
            kf(Tr, 1, loc=(0, 0, z0)); kf(Tr, n, loc=(0.4, 0, z0 - 0.9 * T))
            for i, x in enumerate((-3.5, 0, 3.5)):
                a = arrow((x, -2.4, 2.4), (x, -2.4, 6.2), (1, 1, 1), 0.18); a.parent = Tr; a.location = (x, -2.4, 2.4)
                pop(a, F_(2.2 + i * 0.15), F_(2.6 + i * 0.15))
            follow = Tr; keys = [[0, (-7, -15, 2.0), (0, 0, 0)], [1, (2, -16, 0.5), (0, 0, -0.5)]]; lens = 24
        else:
            floor = noisy('silt', (0.18, 0.16, 0.13), (0.28, 0.25, 0.2), 0.4, 0.95)
            bpy.ops.mesh.primitive_grid_add(x_subdivisions=80, y_subdivisions=80, size=120, location=(0, 0, z0 - 9.5)); g = bpy.context.object
            for vv in g.data.vertices: vv.co.z = noise.noise(Vector((vv.co.x / 8, vv.co.y / 8, 0))) * 0.8
            g.data.materials.append(floor)
            rr = random.Random(3)
            for i in range(25): sph('rock', (rr.uniform(-30, 30), rr.uniform(-10, 40), z0 - 9.4), (rr.uniform(0.4, 2.0), rr.uniform(0.4, 1.6), rr.uniform(0.2, 0.8)), noisy('rk', (0.15, 0.13, 0.11), (0.25, 0.22, 0.18), 2, 0.9), seg=10)
            anim_per_frame(n, lambda f, u: kf(Tr, f, loc=(0.3 * u, 0, z0 - 4.6 * smooth(min(1, u / 0.7)))))
            silt((0, 0, z0 - 9.3), n, T * 0.62)
            lo.data.energy = 2500
            light('POINT', (-6, -6, z0 - 6), 1500, (0.7, 0.85, 1.0), 3.0, name='fill'); light('POINT', (6, 4, z0 - 6), 900, (0.6, 0.8, 1.0), 3.0, name='fill2')
            light('AREA', (-4, -9, 3), 1400, (0.55, 0.75, 1.0), 6, look=(0, 0, -1), name='keyu').parent = Tr
            keys = [[0, (12, -13, -3), (0, 0, -5.5)], [1, (8, -11, -5.5), (0, 0, -7.0)]]; lens = 24
            follow = None
            keys = [[u, (p[0], p[1], p[2] + z0), (l[0], l[1], l[2] + z0)] for u, p, l in keys]
    elif k == 'b03':
        set_lab(); Tr, lo = trieste('trx', xray=True, crew=True); Tr.location = (0, 0, 6)
        measure((-1.08, -1.6, 2.7), (1.08, -1.6, 2.7), '2 M', n, 1.0, 0.5, fx.YEL, size=0.45, label_off=(0, 0, -0.55), thick=0.03)
        tx = text3d('12.7 CM STEEL WALL', (2.6, -1.4, 2.0), 0.32, (1, 1, 1), align='LEFT', strength=1.6); pop(tx, F_(2.2), F_(2.6))
        keys = [[0, (-8, -15, 6.5), (0, 0, 4.2)], [0.55, (-3, -8, 3.6), (0, 0, 3.0)], [1, (-1.6, -6.2, 3.0), (0, 0, 2.8)]]; lens = 30
    elif k in ('b04', 'b05'):
        set_lab()
        for o in bpy.data.objects:
            if o.name.startswith('Plane'): o.location.z = -145
            if o.type == 'LIGHT': o.data.energy *= 30; o.data.size = 80; o.location = Vector(o.location) * 8
        trench()
        Tm, _ = trieste('tmini'); Tm.scale = (0.45, 0.45, 0.45); Tm.location = (0, -6.5, 0)
        sh = small_ship('mship'); sh.scale = (0.12, 0.12, 0.12); sh.location = (-14, 0, 0.3)
        if k == 'b04':
            anim_per_frame(n, lambda f, u: kf(Tm, f, loc=(0, -6.5, -2 - 55 * smooth(u))))
            keys = [[0, (-20, -110, -8), (0, 0, -20)], [1, (-12, -120, -30), (0, 0, -40)]]; lens = 30
        else:
            anim_per_frame(n, lambda f, u: kf(Tm, f, loc=(0, -6.5, -57 - 50 * smooth(min(1, u / 0.85)))))
            ev = mountain(-109.2, 88.5); pop(ev, F_(2.0), F_(2.6))
            et = text3d('EVEREST 8,849 M', (0, -6.6, -16), 3.6, (1, 1, 1), strength=1.8); pop(et, F_(2.4), F_(2.9))
            keys = [[0, (-12, -120, -40), (0, 0, -60)], [1, (-6, -150, -55), (0, 0, -62)]]; lens = 30
    elif k in ('c01', 'c02', 'c03', 'c04', 'c05'):
        if k == 'c01':
            sea_env(n, math.pi / 2, (20, 40, 30), isl=False); fx.harbor(70, -420, 420)
            M = marlin(); kf(M, 1, loc=(0, 0, 0)); kf(M, n, loc=(2 * T, 0, 0))
            for x, y, rz in ((130, -20, 0.3), (-135, 10, 3.0), (60, -70, 0.1)):
                t = fx.tug(); t.location = (x, y, 0); t.rotation_euler.z = rz
            for i, x in enumerate((-55, 52)):
                fld = fx.football_field((x, 0, 3.7), 0, M); pop(fld, F_(2.2 + i * 0.25), F_(2.6 + i * 0.25))
            tx = text3d('2 FOOTBALL FIELDS', (0, -40, 18), 9, (1, 1, 1), strength=2.0); pop(tx, F_(2.8), F_(3.2))
            keys = [[0, (-250, -170, 95), (10, 0, 0)], [1, (-215, -175, 80), (15, 0, 0)]]; lens = 26
        elif k == 'c02':
            set_lab()
            for o in bpy.data.objects:
                if o.name.startswith('Plane'): o.location.z = -32
                if o.type == 'LIGHT': o.data.energy *= 40; o.data.size = 120; o.location = Vector(o.location) * 14
            water_slab((250, 90), -31, 0)
            M = marlin(xray=True)
            bw = box('ballast', (0, 0, -7.2), (222, 60, 0.4), fx.emit('ballastm', (0.1, 0.45, 0.75), 0.8), M)
            def sink(f, u):
                w = smooth(max(0, min(1, (u - 0.08) / 0.85)))
                kf(M, f, loc=(0, 0, -13 * w)); kf(bw, f, loc=(0, 0, -7.2 + 4.8 * w))
                bw.scale = (1, 1, 1 + 23 * w); bw.keyframe_insert('scale', frame=f)
            anim_per_frame(n, sink)
            for i, x in enumerate((-60, 0, 60)):
                a = arrow((x, -50, 45), (x, -50, 20), (1, 1, 1), 1.5); pop(a, F_(0.4 + i * 0.12), F_(0.8 + i * 0.12))
            keys = [[0, (230, -260, 70), (0, 0, -6)], [1, (200, -240, 55), (0, 0, -8)]]; lens = 26
        else:
            sea_env(n, math.pi / 2)
            M = marlin(); P = platform()
            if k == 'c03':
                M.location = (0, 0, -13)
                anim_per_frame(n, lambda f, u: kf(P, f, loc=(-230 + 220 * smooth(u), 0, -8)))
                ts = []
                for y in (-25, 25):
                    t = fx.tug(); ts.append(t)
                    anim_per_frame(n, lambda f, u, t=t, y=y: kf(t, f, loc=(-140 + 220 * smooth(u), y, 0)))
                    fx.wake(60, 10, (-13, 0, 0.06), 0, t)
                keys = [[0, (-300, -250, 120), (-60, 0, 10)], [1, (-240, -260, 105), (-20, 0, 10)]]; lens = 26
            elif k == 'c04':
                def rise(f, u):
                    z = -13 * (1 - smooth(max(0, min(1, (u - 0.05) / 0.9)))); kf(M, f, loc=(0, 0, z)); kf(P, f, loc=(-10, 0, max(-8, z + 3.5)))
                anim_per_frame(n, rise)
                for i, x in enumerate((-40, 40)):
                    a = arrow((x, -36, 8), (x, -36, 40), fx.YEL, 1.6); pop(a, F_(0.5 + i * 0.15), F_(0.9 + i * 0.15))
                keys = [[0, (190, -200, 36), (0, 0, 14)], [1, (165, -210, 30), (0, 0, 16)]]; lens = 24
            else:
                P.parent = M; P.location = (-10, 0, 3.5)
                fx.wake(360, 75, (-112, 0, 0.06), 0, M); fx.gulls(6, (60, 0, 70), 50, n)
                t = fx.tug(); t.location = (150, -60, 0); fx.wake(70, 12, (-13, 0, 0.06), 0, t)
                for o, x0 in ((M, 0), (t, 150)): kf(o, 1, loc=(x0, o.location.y, 0)); kf(o, n, loc=(x0 + 6 * T, o.location.y, 0))
                for o in bpy.data.objects:
                    if o.type == 'LIGHT' and o.data.type == 'SUN': o.data.color = (1.0, 0.82, 0.6); o.rotation_euler.x = math.radians(68)
                keys = [[0, (-260, -260, 150), (0, 0, 10)], [1, (-330, -340, 230), (25, 0, 10)]]; lens = 26
    elif k in ('e01', 'e02'):
        set_lab()
        ped = mat('ped', (0.12, 0.13, 0.12), 0.4, 0.3)
        for x in (-8, 0, 8): cyl('ped', (x, 0, 0.15), 3.2, 0.3, ped, verts=48)
        F = flip('flipm'); F.rotation_euler = (0, -math.pi / 2, 0); F.scale = (0.08, 0.08, 0.08); F.location = (-8, 0, 7.6)
        water_slab((2.2, 2.2), 0.3, 7.5, (-8, 0))
        Tr, lo = trieste('trm'); Tr.location = (0, 0, 3.4); Tr.scale = (0.45, 0.45, 0.45); Tr.rotation_euler.z = 0.4
        M = marlin('mm'); M.scale = (0.03, 0.03, 0.03); M.location = (8, 0, 0.62); M.rotation_euler.z = -0.6
        P = platform('pm'); P.parent = M; P.location = (-10, 0, 3.5)
        for x, nm, val in ((-8, 'FLIP', '108 M'), (0, 'TRIESTE', '10,916 M'), (8, 'BLUE MARLIN', '224 M')):
            a = text3d(nm, (x, -3.8, 1.9), 1.05, (1, 1, 1), rot=(math.radians(80), 0, 0), strength=2.0)
            b = text3d(val, (x, -3.8, 0.85), 0.85, fx.YEL, rot=(math.radians(80), 0, 0), strength=2.5)
        keys = ([[0, (-7, -42, 11), (0, 0, 3.4)], [1, (-2, -41, 10.5), (0, 0, 3.4)]] if k == 'e01'
                else [[0, (-2, -41, 10.5), (0, 0, 3.4)], [1, (3, -38, 9.5), (0, 0, 3.4)]]); lens = 30
    # Kamera
    cd = bpy.data.cameras.new('cam'); cam = link(bpy.data.objects.new('cam', cd)); sc.camera = cam
    cd.lens = lens; cd.clip_start = 0.05; cd.clip_end = 8000; cd.sensor_width = 36
    from trains import cam_at
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1); pos, look = cam_at(keys, u)
        if follow is not None:
            sc.frame_set(f); off = follow.matrix_world.translation.copy(); pos = pos + off; look = look + off
        cam.location = pos; cam.rotation_euler = (look - pos).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
    return 1, n


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, n = build(case, shot); render_setup(a.pct, a.spp); sc = bpy.context.scene
    out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
    if a.frames:
        local = [n if int(f) < 0 else (n // 2 if int(f) == 0 else min(int(f), n)) for f in a.frames.split(',')]
    else:
        l0, l1 = map(int, a.range.split('-')) if a.range else (1, n); local = range(l0, min(l1, n) + 1)
    for lf in local:
        sc.frame_set(lf); sc.render.filepath = str(out / f'{lf:04d}.png'); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
