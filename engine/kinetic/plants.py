"""KINETIC – „NEVER touch these 3 plants": Gympie-Gympie (Australien), Riesen-Bärenklau, Manchinelbaum.
Neue Bühne fx.stage (Hex-Kacheln mit Kanten, Lichtleisten, Partikel, Intro-Welle) statt flachem Raster. Schnelles Tempo (~52 s).
  python plants.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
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
import fx  # noqa: E402
from fx import YEL, arrow, emit, measure, pop, text3d  # noqa: E402
from ships import ocean  # noqa: E402
from places import person  # noqa: E402
from trains import FPS, box, cyl, empty, key, light, link, mat, n_, nodes, noisy, render_setup, rod, sky_world, sph, sun, cam_at, smooth  # noqa: E402

RED = (1.0, 0.12, 0.08)


def F_(t): return 1 + int(t * FPS)


def anim(n, fn):
    for f in range(1, n + 1): fn(f, (f - 1) / max(1, n - 1))


def kf(obj, f, loc=None, rot=None, scale=None):
    if loc is not None: obj.location = loc; obj.keyframe_insert('location', frame=f)
    if rot is not None: obj.rotation_euler = rot; obj.keyframe_insert('rotation_euler', frame=f)
    if scale is not None: obj.scale = scale; obj.keyframe_insert('scale', frame=f)


def leaf_mesh(name, w, l, serr=10, cup=0.12):
    """herzförmiges Blatt mit Sägezahnrand, leicht gewölbt"""
    import bmesh
    me = bpy.data.meshes.new(name); bm = bmesh.new(); N = 48; outer = []
    for i in range(N):
        t = i / N * 2 * math.pi
        x = 16 * math.sin(t) ** 3; y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        s = 1 + 0.05 * (1 if (i % 2) else -1) if serr else 1
        outer.append(bm.verts.new((x / 17 * w * s, (y + 5) / 17 * l * s, 0)))
    c = bm.verts.new((0, 0.1 * l, 0))
    for i in range(N): bm.faces.new((c, outer[i], outer[(i + 1) % N]))
    for v in bm.verts: v.co.z = -cup * (v.co.x ** 2) / max(w, 0.01)
    bm.to_mesh(me); bm.free()
    return me


def fuzzy_leaf_mat(name='gleaf'):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.75
    if 'Sheen Weight' in P.inputs: P.inputs['Sheen Weight'].default_value = 1.0; P.inputs['Sheen Tint'].default_value = (0.85, 1.0, 0.85, 1)
    tc = n_(nd, 'ShaderNodeTexCoord'); vn = n_(nd, 'ShaderNodeTexVoronoi'); vn.inputs['Scale'].default_value = 7
    lk.new(tc.outputs['Object'], vn.inputs['Vector'])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.12, 0.32, 0.08, 1); mx.inputs['B'].default_value = (0.25, 0.45, 0.15, 1)
    lk.new(vn.outputs['Distance'], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color'])
    lk.new(P.outputs[0], out.inputs['Surface']); return m


def gympie(loc, s=1.0, seed=1, name='gympie'):
    R = empty(name, loc); rr = random.Random(seed)
    stem = mat('gstem', (0.25, 0.32, 0.15), 0.7); lm = fuzzy_leaf_mat()
    me = leaf_mesh('gleafme', 0.22 * s, 0.3 * s)
    cyl('gtrunk', (loc[0], loc[1], loc[2] + 0.9 * s), 0.035 * s, 1.8 * s, stem, R, verts=10)
    for i in range(16):
        z = loc[2] + rr.uniform(0.6, 1.9) * s; a = rr.uniform(0, 6.28); L = rr.uniform(0.25, 0.45) * s
        p0 = (loc[0], loc[1], z); p1 = (loc[0] + math.cos(a) * L, loc[1] + math.sin(a) * L, z + 0.05 * s)
        rod('petiole', p0, p1, 0.008 * s, stem, R, verts=5)
        o = link(bpy.data.objects.new('gleaf', me)); o.location = p1; o.rotation_euler = (rr.uniform(-0.6, -0.2), 0, a - math.pi / 2)
        sc_ = rr.uniform(0.8, 1.3); o.scale = (sc_, sc_, sc_)
        if not o.data.materials: o.data.materials.append(lm)
        o.parent = R; o.matrix_parent_inverse = R.matrix_world.inverted()
        ps = o.modifiers.new('fuzz', 'PARTICLE_SYSTEM').particle_system.settings
        ps.type = 'HAIR'; ps.count = 260; ps.hair_length = 0.012 * s; ps.render_type = 'PATH'
        if hasattr(ps, 'root_radius'): ps.root_radius = 0.0006; ps.tip_radius = 0.0001
        o.particle_systems[0].seed = i
    return R


def rainforest(n, seed=4):
    sky_world((0.55, 0.65, 0.55), (0.25, 0.4, 0.3), 0.7); s = sun(60, -20, 2.2, (1.0, 0.95, 0.8))
    floor = noisy('litter', (0.12, 0.09, 0.05), (0.22, 0.16, 0.08), 0.6, 0.95)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=60, size=60, location=(0, 10, 0)); g = bpy.context.object
    for v in g.data.vertices: v.co.z = noise.noise(Vector((v.co.x / 6, v.co.y / 6, 1))) * 0.5
    g.data.materials.append(floor)
    rr = random.Random(seed); bark = noisy('rfbark', (0.25, 0.2, 0.15), (0.4, 0.33, 0.25), 3, 0.9)
    canopy = noisy('rfcan', (0.05, 0.15, 0.05), (0.1, 0.25, 0.08), 0.5, 0.8)
    fern_m = mat('fern', (0.1, 0.32, 0.08), 0.7)
    for i in range(26):
        x, y = rr.uniform(-25, 25), rr.uniform(4, 40)
        cyl('trunk', (x, y, 12), rr.uniform(0.35, 0.9), 24, bark, verts=12)
        sph('can', (x, y, 24 + rr.uniform(-2, 4)), (rr.uniform(4, 8), rr.uniform(4, 8), rr.uniform(2, 4)), canopy, seg=12)
        for k in range(3): rod('vine', (x + 0.4, y - 0.3, rr.uniform(4, 20)), (x + rr.uniform(-2, 2), y + rr.uniform(-2, 2), 0), 0.04, fern_m, verts=5)
    me = leaf_mesh('fernme', 0.08, 0.9, serr=0, cup=0.3)
    for i in range(140):
        x, y = rr.uniform(-8, 8), rr.uniform(-2, 18)
        if abs(x) < 1.2 and abs(y) < 1.2: continue
        for k in range(rr.randint(4, 7)):
            o = link(bpy.data.objects.new('frond', me)); o.location = (x, y, 0.05); o.rotation_euler = (rr.uniform(-1.2, -0.6), 0, rr.uniform(0, 6.28))
            if not o.data.materials: o.data.materials.append(fern_m)
    for i in range(5):
        b = box('ray', (rr.uniform(-6, 6), rr.uniform(6, 20), 12), (rr.uniform(0.6, 1.4), 0.05, 26), emit('rfray', (1.0, 0.95, 0.75), 0.35),
                rot=(0, rr.uniform(-0.35, -0.15), rr.uniform(-0.3, 0.3)))
        b.visible_shadow = False; b.visible_diffuse = False


def hogweed(loc, s=1.0, seed=2):
    R = empty('hogweed', loc); rr = random.Random(seed)
    stem = bpy.data.materials.new('hstem'); nt, nd, lk = nodes(stem); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.5
    vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 14; tc = n_(nd, 'ShaderNodeTexCoord'); lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    th = n_(nd, 'ShaderNodeMath'); th.operation = 'LESS_THAN'; th.inputs[1].default_value = 0.18; lk.new(vo.outputs['Distance'], th.inputs[0])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.28, 0.42, 0.14, 1); mx.inputs['B'].default_value = (0.35, 0.05, 0.15, 1)
    lk.new(th.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    white = mat('umbel', (0.95, 0.95, 0.9), 0.6); leaf = mat('hleaf', (0.18, 0.38, 0.1), 0.6)
    H = 5.0 * s
    cyl('hstem', (loc[0], loc[1], loc[2] + H / 2), 0.07 * s, H, stem, R, verts=14)
    top = Vector((loc[0], loc[1], loc[2] + H))
    for i in range(34):
        a = rr.uniform(0, 6.28); r = rr.uniform(0.2, 0.75) * s; p = top + Vector((math.cos(a) * r, math.sin(a) * r, -0.1 * s + (0.75 * s - r) * 0.35))
        rod('ray', top, p, 0.008 * s, leaf, R, verts=4)
        for j in range(6):
            q = p + Vector((rr.uniform(-0.08, 0.08), rr.uniform(-0.08, 0.08), rr.uniform(0, 0.05))) * s
            sph('flw', q, (0.025 * s, 0.025 * s, 0.02 * s), white, R, seg=6)
    me = leaf_mesh('hleafme', 0.6 * s, 0.9 * s, serr=12, cup=0.2)
    for i in range(7):
        z = loc[2] + rr.uniform(0.3, 1.6) * s; a = rr.uniform(0, 6.28)
        o = link(bpy.data.objects.new('hleaf', me)); o.location = (loc[0] + math.cos(a) * 0.15, loc[1] + math.sin(a) * 0.15, z)
        o.rotation_euler = (rr.uniform(-1.2, -0.7), 0, a - math.pi / 2)
        if not o.data.materials: o.data.materials.append(leaf)
        o.parent = R; o.matrix_parent_inverse = R.matrix_world.inverted()
    return R


def meadow(seed=6):
    sky_world((0.78, 0.86, 0.94), (0.28, 0.5, 0.82)); sun(42, -30, 3.4)
    fx.clouds(18, 2, behind=math.pi / 2, rmin=400, rmax=1400, zmin=120, zmax=260)
    gm = noisy('mgrass', (0.15, 0.32, 0.08), (0.28, 0.45, 0.12), 0.2, 0.9)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=80, y_subdivisions=80, size=400, location=(0, 150, 0)); g = bpy.context.object
    for v in g.data.vertices: v.co.z = max(0, (v.co.y - 40) / 260) * 30 * (0.6 + 0.4 * noise.noise(Vector((v.co.x / 60, v.co.y / 60, 1))))
    g.data.materials.append(gm)
    box('river', (0, 22, 0.05), (400, 8, 0.1), mat('riverm', (0.05, 0.15, 0.2), 0.05))
    rr = random.Random(seed)
    for i in range(70):
        x, y = rr.uniform(-60, 60), rr.uniform(30, 120)
        if 18 < y < 26: continue
        sph('tree', (x, y, 4), (rr.uniform(3, 6), rr.uniform(3, 6), rr.uniform(3, 5)), noisy('mtree', (0.1, 0.25, 0.08), (0.18, 0.35, 0.1), 0.5, 0.8), seg=12)
    blade = mat('blade', (0.22, 0.42, 0.1), 0.7)
    bpy.ops.mesh.primitive_grid_add(size=1, location=(0, 4, 0.02)); gp = bpy.context.object; gp.scale = (24, 20, 1)
    ps = gp.modifiers.new('grass', 'PARTICLE_SYSTEM').particle_system.settings
    ps.type = 'HAIR'; ps.count = 9000; ps.hair_length = 0.35; ps.render_type = 'PATH'
    if hasattr(ps, 'root_radius'): ps.root_radius = 0.01; ps.tip_radius = 0.001
    gp.data.materials.append(blade)


def manchineel(loc, s=1.0, seed=3, sign=True):
    R = empty('manchineel', loc); rr = random.Random(seed)
    bark = noisy('mbark', (0.35, 0.3, 0.25), (0.5, 0.45, 0.38), 3, 0.85); band = mat('mband', (0.75, 0.05, 0.03), 0.5)
    can = noisy('mcan', (0.08, 0.3, 0.08), (0.15, 0.42, 0.12), 0.8, 0.7); apple = mat('mapple', (0.55, 0.75, 0.2), 0.35)
    cyl('mtrunk', (loc[0], loc[1], loc[2] + 2.5 * s), 0.35 * s, 5 * s, bark, R, verts=16)
    cyl('mredband', (loc[0], loc[1], loc[2] + 1.4 * s), 0.37 * s, 0.6 * s, band, R, verts=16)
    for i in range(4):
        a = i * 1.6 + 0.3; rod('branch', (loc[0], loc[1], loc[2] + 4.2 * s), (loc[0] + math.cos(a) * 2.2 * s, loc[1] + math.sin(a) * 2.2 * s, loc[2] + 6 * s), 0.14 * s, bark, R, verts=8)
    for i in range(14):
        p = (loc[0] + rr.uniform(-3.4, 3.4) * s, loc[1] + rr.uniform(-3.4, 3.4) * s, loc[2] + rr.uniform(5.8, 7.6) * s)
        sph('mcan', p, (rr.uniform(1.6, 2.6) * s, rr.uniform(1.6, 2.6) * s, rr.uniform(1.1, 1.7) * s), can, R, seg=14)
    apples = []
    for i in range(22):
        a = rr.uniform(0, 6.28); r = rr.uniform(1.0, 3.6) * s
        p = (loc[0] + math.cos(a) * r, loc[1] + math.sin(a) * r, loc[2] + rr.uniform(4.6, 5.4) * s)
        ap = sph('apple', p, (0.12 * s, 0.12 * s, 0.11 * s), apple, R, seg=14); apples.append(ap)
        rod('astem', (p[0], p[1], p[2] + 0.1 * s), (p[0], p[1], p[2] + 0.35 * s), 0.008 * s, bark, R, verts=4)
    if sign:
        box('signpost', (loc[0] + 1.2 * s, loc[1] - 1.6 * s, loc[2] + 0.8 * s), (0.08 * s, 0.08 * s, 1.6 * s), mat('spost', (0.3, 0.25, 0.2), 0.8), R)
        box('signboard', (loc[0] + 1.2 * s, loc[1] - 1.66 * s, loc[2] + 1.6 * s), (1.3 * s, 0.05 * s, 0.75 * s), mat('sboard', (0.95, 0.85, 0.1), 0.5), R)
        t = text3d('DANGER', (loc[0] + 1.2 * s, loc[1] - 1.7 * s, loc[2] + 1.78 * s), 0.24 * s, (0.05, 0.05, 0.05), strength=0.2)
        t2 = text3d('POISON TREE', (loc[0] + 1.2 * s, loc[1] - 1.7 * s, loc[2] + 1.48 * s), 0.14 * s, (0.6, 0.02, 0.02), strength=0.6)
        for tt in (t, t2): tt.parent = R; tt.matrix_parent_inverse = R.matrix_world.inverted()
    return R, apples


def beach(seed=8):
    s = ocean(0.6); fx.clouds(18, 6, behind=math.pi / 2)
    wm = bpy.data.materials.get('water')
    if wm:
        P = wm.node_tree.nodes['Principled BSDF']; P.inputs['Roughness'].default_value = 0.14; P.inputs['Base Color'].default_value = (0.0, 0.2, 0.24, 1)
    sand = noisy('sand', (0.55, 0.45, 0.3), (0.68, 0.57, 0.4), 0.4, 0.95)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=80, y_subdivisions=40, size=1, location=(0, 66, 0)); g = bpy.context.object
    g.scale = (300, 120, 1); bpy.ops.object.transform_apply(scale=True)
    ys = [v.co.y for v in g.data.vertices]; y0, y1 = min(ys), max(ys)
    for v in g.data.vertices: v.co.z = (v.co.y - y0) / (y1 - y0) * 4 - 0.5 + noise.noise(Vector((v.co.x / 10, v.co.y / 10, 1))) * 0.2
    g.location.z = 0; g.data.materials.append(sand)
    rr = random.Random(seed); trunk = mat('palm', (0.45, 0.35, 0.25), 0.8); frond = mat('pfrond', (0.15, 0.4, 0.1), 0.6)
    me = leaf_mesh('pfme', 0.35, 3.2, serr=0, cup=0.2)
    for i in range(12):
        x, y = rr.uniform(-40, 40), rr.uniform(14, 40)
        if abs(x) < 8 and y < 22: continue
        h = rr.uniform(6, 10); lean = rr.uniform(-0.5, 0.5)
        rod('ptrunk', (x, y, 0), (x + lean * 2, y, h), 0.25, trunk, verts=10)
        for k in range(8):
            o = link(bpy.data.objects.new('pfrond', me)); o.location = (x + lean * 2, y, h); o.rotation_euler = (-0.9, 0, k * 0.785)
            if not o.data.materials: o.data.materials.append(frond)
    return s


def rain(n, center, area=8, h=7, seed=3, sap=True):
    rr = random.Random(seed); dm = mat('drop', (0.8, 0.9, 1.0), 0.05); sm = emit('sapdrop', (1.0, 0.8, 0.1), 3.0)
    for i in range(160):
        x = center[0] + rr.uniform(-area, area); y = center[1] + rr.uniform(-area, area)
        is_sap = sap and rr.random() < 0.15
        d = sph('drop', (x, y, h), (0.03, 0.03, 0.12), sm if is_sap else dm, seg=8); d.visible_shadow = False
        t0 = rr.uniform(0, 1.0); per = 0.6
        for c in range(int(n / FPS / per) + 2):
            f0 = F_(t0 + c * per); f1 = F_(t0 + (c + 1) * per)
            d.location = (x, y, center[2] + h); d.keyframe_insert('location', frame=f0)
            d.location = (x, y, center[2] + 0.1); d.keyframe_insert('location', frame=f1 - 1)
        if d.animation_data and d.animation_data.action:
            from trains import _fcurves
            for fc in _fcurves(d.animation_data.action):
                for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'


def skin_block(loc, w=3.0, d=2.0, h=0.8, name='skin'):
    R = empty(name, loc)
    top = box('epi', (loc[0], loc[1], loc[2] + h * 0.85), (w, d, h * 0.3), mat('epim', (0.85, 0.6, 0.5), 0.5), R)
    box('derm', (loc[0], loc[1], loc[2] + h * 0.35), (w, d, h * 0.7), mat('derm', (0.75, 0.35, 0.32), 0.6), R)
    return R, top


def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    k = shot['shot']; T = n / FPS; lens = 28; keys = None

    if k in ('n01', 'e01', 'e02'):
        fx.stage(n, 1.0, 26, ripple_t=0.0 if k == 'n01' else None)
        for x in (-4.2, 0, 4.2): cyl('ped', (x, 0, 0.35), 1.6, 0.7, mat('pedm', (0.06, 0.065, 0.08), 0.25, 0.6), verts=64)
        g = gympie((-4.2, 0, 0.7), 0.9, 1); h = hogweed((0, 0, 0.7), 0.55, 2); m, _ = manchineel((4.2, 0, 0.7), 0.36, 3, sign=False)
        for i, (x, nm) in enumerate(((-4.2, 'GYMPIE-GYMPIE'), (0, 'GIANT HOGWEED'), (4.2, 'MANCHINEEL'))):
            bpy.ops.mesh.primitive_torus_add(major_radius=1.62, minor_radius=0.035, major_segments=64, minor_segments=8, location=(x, 0, 0.7)); ring = bpy.context.object; ring.data.materials.append(emit('ringm', RED, 4.0))
            if k == 'n01':
                for o in (ring,): pop(o, F_(0.5 + i * 0.25), F_(0.8 + i * 0.25))
                t = text3d('DO NOT TOUCH', (x, -1.75, 0.25), 0.26, RED, rot=(math.radians(80), 0, 0), strength=3.5); pop(t, F_(0.7 + i * 0.25), F_(1.0 + i * 0.25))
            else:
                text3d(nm, (x, -1.75, 0.25), 0.24, (1, 1, 1), rot=(math.radians(80), 0, 0), strength=2.0)
        if k == 'n01':
            keys = [[0, (2.5, -22, 4.5), (0, 0, 2.0)], [0.6, (0.5, -15, 3.6), (0, 0, 1.9)], [1, (0, -13, 3.3), (0, 0, 1.9)]]; lens = 30
        else:
            keys = ([[0, (-3, -15, 4.2), (0, 0, 1.9)], [1, (-1, -14, 3.9), (0, 0, 1.9)]] if k == 'e01' else
                    [[0, (-1, -14, 3.9), (0, 0, 1.9)], [1, (2, -12, 3.4), (0, 0, 1.9)]]); lens = 30
    elif k in ('n02', 'n03'):
        rainforest(n); gympie((0, 0, 0), 1.0, 1)
        for i, (x, y) in enumerate(((-2.4, 3), (2.6, 5), (-1.5, 8))): gympie((x, y, 0), 0.8 + 0.1 * i, i + 4)
        if k == 'n02':
            keys = [[0, (-1.5, -6, 1.6), (0, 0, 1.4)], [1, (-0.6, -3.4, 1.5), (0, 0, 1.4)]]; lens = 26
        else:
            keys = [[0, (2.2, -3.6, 2.0), (0, 0, 1.3)], [1, (1.0, -2.0, 1.6), (0, 0, 1.3)]]; lens = 30
    elif k in ('n04', 'n05'):
        fx.stage(n, 1.0, 20)
        me = leaf_mesh('bigleaf', 2.3, 2.9, serr=12, cup=0.05); lf = link(bpy.data.objects.new('bigleaf', me)); lf.data.materials.append(fuzzy_leaf_mat('bl'))
        lf.location = (0, 0, 3.2); lf.rotation_euler = (math.pi, 0, 0)
        sk, top = skin_block((0, 0, 0.3), 5.5, 3.0, 1.2)
        glass = bpy.data.materials.new('silica'); nt, nd, lk = nodes(glass); out = n_(nd, 'ShaderNodeOutputMaterial')
        gb = n_(nd, 'ShaderNodeBsdfGlass') if hasattr(bpy.types, 'ShaderNodeBsdfGlass') else n_(nd, 'ShaderNodeBsdfPrincipled')
        if 'IOR' in gb.inputs: gb.inputs['IOR'].default_value = 1.45
        if 'Roughness' in gb.inputs: gb.inputs['Roughness'].default_value = 0.05
        em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.6, 0.95, 1.0, 1); em.inputs['Strength'].default_value = 3.0
        ad = n_(nd, 'ShaderNodeAddShader'); lk.new(gb.outputs[0], ad.inputs[0]); lk.new(em.outputs[0], ad.inputs[1]); lk.new(ad.outputs[0], out.inputs['Surface'])
        rr = random.Random(5); hairs = empty('hairs', (0, 0, 0))
        for i in range(40):
            x, y = rr.uniform(-2.2, 2.2), rr.uniform(-1.2, 1.2)
            bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.05, radius2=0.002, depth=1.2, location=(x, y, 2.6), rotation=(math.pi, 0, 0))
            c = bpy.context.object; c.data.materials.append(glass); c.parent = hairs
        if k == 'n04':
            anim(n, lambda f, u: kf(hairs, f, loc=(0, 0, -0.9 * smooth(max(0, min(1, (u - 0.45) / 0.35))))))
            anim(n, lambda f, u: kf(lf, f, loc=(0, 0, 3.2 - 0.9 * smooth(max(0, min(1, (u - 0.45) / 0.35))))))
            a = arrow((-3.2, -1.6, 4.4), (-3.2, -1.6, 2.6), (1, 1, 1), 0.08); pop(a, F_(1.6), F_(2.0))
            t = text3d('SILICA HAIRS', (2.6, -1.8, 3.4), 0.3, (0.6, 0.95, 1.0), align='LEFT', strength=2.5); pop(t, F_(1.0), F_(1.4))
            keys = [[0, (-6, -9, 5.5), (0, 0, 2.2)], [1, (-3.5, -7, 3.4), (0, 0, 1.8)]]; lens = 30
        else:
            hairs.location = (0, 0, -0.9); lf.location = (0, 0, 2.3)
            glow = top.data.materials[0]
            gl = light('POINT', (0, -1.2, 1.4), 0, RED, 1.5, name='pain'); key(gl.data, 'energy', [(1, 0), (F_(0.4), 300), (F_(1.0), 80), (F_(1.6), 300), (F_(2.2), 80), (F_(2.8), 300)])
            keys = [[0, (2.5, -6, 2.4), (0, 0, 1.4)], [1, (1.2, -4.8, 1.9), (0, 0, 1.3)]]; lens = 30
    elif k == 'n06':
        meadow(); hogweed((0, 6, 0), 1.0, 2)
        for i, (x, y) in enumerate(((-3.5, 10), (3, 12), (-6, 15), (5, 17))): hogweed((x, y, 0), 0.8 + 0.06 * i, 10 + i)
        p = person((1.6, 5.2, 0), (0.15, 0.25, 0.5)); p.scale = (1.1, 1.1, 1.1)
        measure((-1.0, 5.8, 0), (-1.0, 5.8, 5.0), '5 M', n, 1.4, 0.8, YEL, size=0.6, label_off=(-0.8, 0, 0), thick=0.035)
        keys = [[0, (2.5, -6, 1.2), (0, 6, 3.0)], [1, (1.5, -4.5, 1.0), (0, 6, 3.4)]]; lens = 24
    elif k in ('n07', 'n08'):
        fx.stage(n, 1.0, 18)
        sk, top = skin_block((0, 0, 0.3), 4.0, 2.6, 1.2)
        sap = bpy.data.materials.new('sap'); nt, nd, lk = nodes(sap); out = n_(nd, 'ShaderNodeOutputMaterial')
        P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.02; P.inputs['Base Color'].default_value = (0.9, 1.0, 0.85, 1)
        if 'Transmission Weight' in P.inputs: P.inputs['Transmission Weight'].default_value = 1.0
        lk.new(P.outputs[0], out.inputs['Surface'])
        drops = [sph('sap', (x, y, 1.5), (0.28, 0.28, 0.1), sap, seg=24) for x, y in ((-0.8, -0.2), (0.5, 0.3), (0.1, -0.6))]
        if k == 'n07':
            for o in bpy.data.objects:
                if o.type == 'LIGHT': o.data.energy *= 0.45
            for i, d in enumerate(drops): kf(d, 1, loc=(d.location.x, d.location.y, 4.5)); kf(d, F_(0.5 + i * 0.3), loc=(d.location.x, d.location.y, 1.5))
            keys = [[0, (-3, -6.5, 3.4), (0, 0, 1.3)], [1, (-1.5, -5.4, 2.8), (0, 0, 1.3)]]; lens = 30
        else:
            sunl = light('SPOT', (2, -3, 8), 0, (1.0, 0.9, 0.6), 0.5, look=(0, 0, 1.5), name='uv'); sunl.data.spot_size = math.radians(40)
            key(sunl.data, 'energy', [(1, 0), (F_(0.5), 0), (F_(1.1), 9000)])
            sph('sunball', (3.5, 2, 7.5), (0.8, 0.8, 0.8), emit('sunm', (1.0, 0.85, 0.4), 8))
            for i, (x, y) in enumerate(((-1.4, -0.6), (0, -0.6), (1.4, -0.6))):
                a = arrow((x + 0.9, y + 0.6, 3.6), (x + 0.1, y + 0.05, 1.75), YEL, 0.03); pop(a, F_(0.8 + i * 0.12), F_(1.1 + i * 0.12))
            burns = []
            for i, d in enumerate(drops):
                b = sph('burn', (d.location.x, d.location.y, 1.47), (0.45, 0.45, 0.06), emit('burnm', (1.0, 0.15, 0.05), 2.5), seg=20)
                pop(b, F_(1.8 + i * 0.2), F_(2.4 + i * 0.2))
            keys = [[0, (-1.5, -6.5, 3.6), (0, 0, 1.5)], [1, (-0.5, -5.0, 3.0), (0, 0, 1.4)]]; lens = 30
    elif k in ('n09', 'n10', 'n12', 'n13'):
        beach(); m, apples = manchineel((0, 24, 1.3), 1.0, 3, sign=(k == 'n13'))
        for i, (x, y) in enumerate(((-12, 30), (13, 32))): manchineel((x, y, 1.6), 0.9, 7 + i, sign=False)
        if k == 'n09':
            keys = [[0, (6, -4, 3.0), (0, 24, 5)], [1, (3, 4, 2.6), (0, 24, 5.4)]]; lens = 26
        elif k == 'n10':
            ap = apples[0]; c = ap.matrix_world.translation if False else None
            keys = [[0, (1.8, 18.2, 6.0), (1.2, 21.8, 5.9)], [1, (1.6, 19.6, 5.9), (1.2, 22.2, 5.9)]]; lens = 34
            bpy.context.view_layer.update(); p = apples[0].matrix_world.translation
            keys = [[0, (p.x - 0.4, p.y - 2.6, p.z + 0.4), (p.x, p.y, p.z)], [1, (p.x - 0.2, p.y - 1.4, p.z + 0.2), (p.x, p.y, p.z)]]; lens = 34
        elif k == 'n12':
            rain(n, (0, 24, 0.9), 3.6, 6.2, 3, True)
            p = person((0.8, 22.6, 1.1), (0.15, 0.3, 0.6))
            for o in bpy.data.objects:
                if o.type == 'LIGHT' and o.data.type == 'SUN': o.data.energy = 1.2
            keys = [[0, (4, 14, 2.6), (0, 24, 3.4)], [1, (2.8, 16.5, 2.3), (0, 24, 3.2)]]; lens = 26
        else:
            keys = [[0, (4, 18, 1.8), (1.2, 22.4, 1.6)], [1, (2.8, 19.5, 1.7), (1.2, 22.4, 1.6)]]; lens = 28
    elif k == 'n11':
        fx.stage(n, 1.0, 16)
        apple = sph('bigapple', (0, 0, 1.6), (0.9, 0.9, 0.82), mat('mapple2', (0.35, 0.7, 0.1), 0.3), seg=40)
        cyl('ped2', (0, 0, 0.35), 1.2, 0.7, mat('pedm2', (0.06, 0.065, 0.08), 0.25, 0.6), verts=64)
        anim(n, lambda f, u: kf(apple, f, rot=(0, 0, u * 1.8)))
        t = text3d('DEADLY', (0, -1.2, 3.1), 0.7, RED, rot=(math.radians(85), 0, 0), strength=4.0); pop(t, F_(0.6), F_(0.9))
        gl = light('POINT', (0, -2, 2.4), 0, RED, 1.0, name='redglow'); key(gl.data, 'energy', [(1, 0), (F_(0.6), 0), (F_(0.9), 160)])
        keys = [[0, (0.6, -7.5, 2.6), (0, 0, 2.0)], [1, (0.2, -5.6, 2.4), (0, 0, 2.0)]]; lens = 30
    cd = bpy.data.cameras.new('cam'); cam = link(bpy.data.objects.new('cam', cd)); sc.camera = cam
    cd.lens = lens; cd.clip_start = 0.02; cd.clip_end = 6000; cd.sensor_width = 36
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1); pos, look = cam_at(keys, u)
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
