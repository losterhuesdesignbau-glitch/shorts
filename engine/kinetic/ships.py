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


def marlin(name='marlin'):
    R = empty(name)
    hull = mat('mhull', (0.06, 0.08, 0.12), 0.45, coat=0.2); red = mat('mred', (0.42, 0.06, 0.04), 0.6)
    deck = noisy('mdeck', (0.32, 0.22, 0.16), (0.42, 0.3, 0.2), 0.3, 0.8); white = mat('mwhite', (0.88, 0.88, 0.85), 0.45)
    glass = mat('mglass', (0.02, 0.03, 0.05), 0.08); funnel = mat('mfun', (0.75, 0.35, 0.05), 0.5)
    box('hull', (0, 0, -2.0), (224, 50, 10.6), hull, R)
    box('antifoul', (0, 0, -9.0), (224.2, 50.2, 4.0), red, R)
    box('deck', (0, 0, 3.4), (224, 50, 0.2), deck, R)
    box('bowtip', (113, 0, -2.0), (6, 46, 10.6), hull, R, bevel=2.0)
    box('accom', (98, 0, 14.0), (22, 40, 21), white, R, bevel=0.3)
    for z in (8, 12, 16, 20):
        for sgn in (-1, 1): box('wrow', (98, sgn * 20.05, z), (18, 0.2, 1.4), glass, R)
        box('wfront', (86.95, 0, z), (0.2, 34, 1.4), glass, R)
    box('bridge', (96, 0, 26.0), (14, 48, 3.0), white, R, bevel=0.2)
    box('bwin', (88.9, 0, 26.2), (0.2, 44, 1.6), glass, R)
    box('funnel', (104, 12, 30), (5, 4, 7), funnel, R)
    box('casing', (-104, 19, 12.0), (12, 8, 17), white, R, bevel=0.2)
    box('casing2', (-104, -19, 9.0), (10, 6, 11), white, R, bevel=0.2)
    for x in range(-100, 80, 20): box('bollard', (x, 24, 4.0), (0.8, 0.8, 1.0), white, R)
    return R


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


def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    k = shot['shot']; T = n / FPS
    cam = None; lens = 26; keys = None; follow = None; fstop = None

    def kf(obj, f, loc=None, rot=None):
        if loc is not None: obj.location = loc; obj.keyframe_insert('location', frame=f)
        if rot is not None: obj.rotation_euler = rot; obj.keyframe_insert('rotation_euler', frame=f)

    if k in ('a01', 'a06', 'a07x'):
        ocean(); F = flip(); F.rotation_euler = (0, -math.pi / 2, 0)
        anim_per_frame(n, lambda f, u: kf(F, f, rot=(math.sin(f * 0.09) * 0.012, -math.pi / 2 + math.sin(f * 0.07) * 0.01, 0)))
        if k == 'a01':
            keys = [[0, (40, -46, 3.0), (0, 0, 9)], [1, (24, -50, 2.2), (0, 0, 10)]]; lens = 24
        else:
            sh = small_ship(); sh.rotation_euler.z = 0.15
            kf(sh, 1, loc=(-150, 140, 0)); kf(sh, n, loc=(-150 + 7 * T, 140 + 1.0 * T, 0))
            keys = [[0, (30, -40, 4), (-60, 80, 6)], [1, (26, -38, 4.2), (-50, 80, 7)]]; lens = 26
    elif k == 'a02':
        ocean(); M = marlin(); P = platform(); M.location = (0, 0, 0); P.location = (-10, 0, 3.5); P.parent = M
        kf(M, 1, loc=(0, 0, 0)); kf(M, n, loc=(4 * T, 0, 0))
        keys = [[0, (-210, -230, 120), (0, 0, 20)], [1, (-180, -240, 105), (12, 0, 20)]]; lens = 30
    elif k in ('a03', 'a04'):
        ocean(); F = flip()
        if k == 'a03':
            kf(F, 1, loc=(0, 0, 0.3)); kf(F, n, loc=(2.0 * T, 0, 0.3))
            anim_per_frame(n, lambda f, u: kf(F, f, rot=(math.sin(f * 0.1) * 0.01, math.sin(f * 0.08) * 0.006, 0)))
            keys = [[0, (40, -27, 9), (-18, 0, 0.5)], [1, (35, -31, 8), (-12, 0, 0.5)]]; lens = 26
        else:
            def tip(f, u):
                w = smooth(max(0, min(1, (u - 0.12) / 0.8)))
                kf(F, f, loc=(0, 0, 0.3 * (1 - w)), rot=(0, -math.pi / 2 * w, 0))
            anim_per_frame(n, tip)
            keys = [[0, (42, -50, 7), (-15, 0, 3)], [1, (36, -46, 6), (0, 0, 8)]]; lens = 24
    elif k == 'a05':
        set_lab(); F = flip(); F.rotation_euler = (0, -math.pi / 2, 0)
        water_slab((40, 40), -96, 0)
        for o in bpy.data.objects:
            if o.name.startswith('Plane'): o.location.z = -100
        keys = [[0, (-30, -170, -30), (0, 0, -38)], [1, (-10, -165, -35), (0, 0, -38)]]; lens = 30
        for o in bpy.data.objects:
            if o.type == 'LIGHT' and o.name.startswith(('key', 'rim', 'fill')): o.data.energy *= 14; o.data.size = 60; o.location = Vector(o.location) * 6
    elif k == 'a07':
        set_lab(); M = mop(); water_slab((3, 3), -0.8, 0.0)
        anim_per_frame(n, lambda f, u: kf(M, f, loc=(0, 0, math.sin(f * 0.18) * 0.03), rot=(math.sin(f * 0.11) * 0.05, math.sin(f * 0.13) * 0.04, 0)))
        keys = [[0, (-1.4, -3.4, 0.35), (0, 0, 0.05)], [1, (-0.6, -3.2, 0.25), (0, 0, 0.05)]]; lens = 30
    elif k == 'b01':
        ocean(); Tr, lo = trieste(); kf(Tr, 1, loc=(0, 0, -0.3)); kf(Tr, n, loc=(0.6 * T, 0, -0.3))
        anim_per_frame(n, lambda f, u: kf(Tr, f, rot=(math.sin(f * 0.1) * 0.02, math.sin(f * 0.08) * 0.015, 0)))
        keys = [[0, (14, -15, 2.2), (0, 0, 0.6)], [1, (10, -14, 1.8), (0, 0, 0.8)]]; lens = 26
    elif k in ('b02', 'b04', 'b05', 'b06'):
        depth = {'b02': 0.15, 'b04': 0.7, 'b05': 0.95, 'b06': 1.0}[k]
        z0 = {'b02': -15, 'b04': -400, 'b05': -800, 'b06': -1200}[k]
        Tr, lo = trieste(); v = 0.9
        underwater(depth, True, (0, 0, z0 - 4), (50, 50, 40))
        if k == 'b06':
            sea_floor = noisy('silt', (0.18, 0.16, 0.13), (0.28, 0.25, 0.2), 0.4, 0.95)
            bpy.ops.mesh.primitive_grid_add(x_subdivisions=80, y_subdivisions=80, size=120, location=(0, 0, z0 - 9.5)); g = bpy.context.object
            for vv in g.data.vertices: vv.co.z = noise.noise(Vector((vv.co.x / 8, vv.co.y / 8, 0))) * 0.8
            g.data.materials.append(sea_floor)
            kf(Tr, 1, loc=(0, 0, z0)); kf(Tr, n, loc=(0.3, 0, z0 - 4.2))
            light('POINT', (-6, -6, z0 - 6), 1500, (0.7, 0.85, 1.0), 3.0, name='fill'); light('POINT', (6, 4, z0 - 6), 900, (0.6, 0.8, 1.0), 3.0, name='fill2')
        else:
            kf(Tr, 1, loc=(0, 0, z0)); kf(Tr, n, loc=(0.4, 0, z0 - v * T))
        lo.data.energy = 0 if depth < 0.3 else 2500
        if depth >= 0.3:
            light('POINT', (2, -4, 1), 12, (0.8, 0.9, 1.0), 0.5, name='rimlight').parent = Tr
            light('AREA', (-4, -9, 3), 900 if k != 'b06' else 1400, (0.55, 0.75, 1.0), 6, look=(0, 0, -1), name='keyu').parent = Tr
            light('POINT', (0, 0, 4), 300, (0.6, 0.8, 1.0), 2, name='top').parent = Tr
        follow = Tr
        if k == 'b02': keys = [[0, (-6, -14, 1.5), (0, 0, -1)], [1, (2, -15, -0.5), (0, 0, -1.5)]]; lens = 24
        elif k == 'b04': keys = [[0, (8, -12, -5), (0, 0, -2)], [1, (5, -13, -3), (0, 0, -2)]]; lens = 24
        elif k == 'b05': keys = [[0, (-9, -9, 2), (0, 0, -2.5)], [1, (-7, -11, 0), (0, 0, -2.5)]]; lens = 26
        else: keys = [[0, (10, -10, -2.5), (0, 0, -3.5)], [1, (7, -9, -3.5), (0, 0, -4.5)]]; lens = 24
    elif k == 'b03':
        set_lab(); Tr, lo = trieste('trx', xray=True, crew=True); Tr.location = (0, 0, 6)
        keys = [[0, (-10, -17, 7), (0, 0, 4.4)], [1, (-5, -12, 5), (0, 0, 3.6)]]; lens = 30
    elif k in ('c01', 'c02', 'c03', 'c04', 'c05'):
        ocean(); M = marlin()
        if k == 'c01':
            kf(M, 1, loc=(0, 0, 0)); kf(M, n, loc=(5 * T, 0, 0))
            keys = [[0, (180, -170, 40), (20, 0, 6)], [1, (150, -185, 34), (30, 0, 6)]]; lens = 26
        elif k == 'c02':
            anim_per_frame(n, lambda f, u: kf(M, f, loc=(0, 0, -13 * smooth(max(0, min(1, (u - 0.08) / 0.85))))))
            keys = [[0, (-150, -160, 30), (0, 0, 0)], [1, (-135, -165, 26), (0, 0, -2)]]; lens = 26
        else:
            P = platform()
            if k == 'c03':
                M.location = (0, 0, -13)
                anim_per_frame(n, lambda f, u: kf(P, f, loc=(-230 + 220 * smooth(u), 0, -8)))
                keys = [[0, (-260, -230, 110), (-60, 0, 10)], [1, (-220, -240, 100), (-20, 0, 10)]]; lens = 26
            elif k == 'c04':
                def rise(f, u):
                    z = -13 * (1 - smooth(max(0, min(1, (u - 0.05) / 0.9)))); kf(M, f, loc=(0, 0, z)); kf(P, f, loc=(-10, 0, max(-8, z + 3.5)))
                anim_per_frame(n, rise)
                keys = [[0, (170, -190, 30), (0, 0, 15)], [1, (150, -200, 26), (0, 0, 18)]]; lens = 24
            else:
                P.parent = M; P.location = (-10, 0, 3.5)
                kf(M, 1, loc=(0, 0, 0)); kf(M, n, loc=(6 * T, 0, 0))
                keys = [[0, (-320, -300, 230), (0, 0, 10)], [1, (-280, -320, 200), (20, 0, 10)]]; lens = 26
    elif k in ('e01', 'e02'):
        set_lab()
        F = flip('flipm'); F.rotation_euler = (0, -math.pi / 2, 0); F.scale = (0.09, 0.09, 0.09); F.location = (-7.5, 3, 8.3)
        water_slab((2.4, 2.4), 0, 8.2, (-7.5, 3))
        Tr, lo = trieste('trm'); Tr.location = (0, -1, 5.5); Tr.scale = (0.55, 0.55, 0.55); Tr.rotation_euler.z = 0.4
        M = marlin('mm'); M.scale = (0.045, 0.045, 0.045); M.location = (8.0, 3, 0.5); M.rotation_euler.z = -0.5
        P = platform('pm'); P.parent = M; P.location = (-10, 0, 3.5)
        keys = ([[0, (-5, -34, 6), (0, 1, 4.0)], [1, (0, -33, 5.6), (0, 1, 4.0)]] if k == 'e01'
                else [[0, (0, -33, 5.6), (0, 1, 4.0)], [1, (5, -30, 5.2), (0, 1, 4.0)]]); lens = 30
    # Kamera
    cd = bpy.data.cameras.new('cam'); cam = link(bpy.data.objects.new('cam', cd)); sc.camera = cam
    cd.lens = lens; cd.clip_start = 0.05; cd.clip_end = 5000; cd.sensor_width = 36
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
