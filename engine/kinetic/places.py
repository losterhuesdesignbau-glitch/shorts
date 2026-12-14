"""KINETIC – „You are NOT allowed to visit these 3 places": Snake Island (Brasilien), Surtsey (Island, 1963), Svalbard Global Seed Vault.
Stil nach STIL.md: reiche Welten + 3D-Infografiken. Bausteine aus trains.py / fx.py / ships.py.
  python places.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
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
from ships import ocean, small_ship, water_slab  # noqa: E402
from trains import (FPS, box, cyl, empty, key, light, link, mat, n_, nodes, noisy, render_setup, rod, set_lab, sky_world, smooth,  # noqa: E402
                    sph, sun, cam_at)


def F_(t): return 1 + int(t * FPS)


def anim(n, fn):
    for f in range(1, n + 1): fn(f, (f - 1) / max(1, n - 1))


def kf(obj, f, loc=None, rot=None, scale=None):
    if loc is not None: obj.location = loc; obj.keyframe_insert('location', frame=f)
    if rot is not None: obj.rotation_euler = rot; obj.keyframe_insert('rotation_euler', frame=f)
    if scale is not None: obj.scale = scale; obj.keyframe_insert('scale', frame=f)


def lab_big(mult=8, floor_z=0.0):
    set_lab()
    for o in bpy.data.objects:
        if o.name.startswith('Plane'): o.location.z = floor_z
        if o.type == 'LIGHT': o.data.energy *= mult * mult; o.data.size *= mult; o.location = Vector(o.location) * mult


# ------------------------------------------------------------------ Snake Island
def island(name='snakeisle', R=300, H=115, seed=2, forest=True, base_col=(0.28, 0.24, 0.2), green=(0.16, 0.3, 0.1), hz0=3.0, hz1=12.0):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=120, y_subdivisions=120, size=R * 2.4, location=(0, 0, -6)); g = bpy.context.object; g.name = name
    for v in g.data.vertices:
        r = math.hypot(v.co.x * 1.0, v.co.y * 1.6) / R
        n1 = noise.noise(Vector((v.co.x / 70 + seed, v.co.y / 70, 0))); n2 = noise.noise(Vector((v.co.x / 18, v.co.y / 18 + seed, 1)))
        h = max(0.0, 1 - r + n1 * 0.18) ** 1.4 * H + n2 * 4.0 * max(0, 1 - r)
        v.co.z = h - 8 * (1 if r > 1.05 else 0)
    for p in g.data.polygons: p.use_smooth = True
    m = bpy.data.materials.new(name + 'm'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.9
    geo = n_(nd, 'ShaderNodeNewGeometry'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(geo.outputs['Normal'], sp.inputs[0])
    pos = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(geo.outputs['Position'], pos.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.42; mr.inputs['From Max'].default_value = 0.62; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    hz = n_(nd, 'ShaderNodeMapRange'); hz.inputs['From Min'].default_value = hz0; hz.inputs['From Max'].default_value = hz1; lk.new(pos.outputs['Z'], hz.inputs['Value'])
    mm = n_(nd, 'ShaderNodeMath'); mm.operation = 'MULTIPLY'; lk.new(mr.outputs[0], mm.inputs[0]); lk.new(hz.outputs[0], mm.inputs[1])
    if not forest: mm.inputs[1].default_value = 0.3
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.08; tc = n_(nd, 'ShaderNodeTexCoord'); lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    gm = n_(nd, 'ShaderNodeMix'); gm.data_type = 'RGBA'; gm.inputs['A'].default_value = (*green, 1); gm.inputs['B'].default_value = (green[0] * 1.6, green[1] * 1.4, green[2] * 1.2, 1)
    lk.new(nz.outputs['Fac'], gm.inputs['Factor'])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (*base_col, 1); lk.new(gm.outputs['Result'], mx.inputs['B'])
    lk.new(mm.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    g.data.materials.append(m)
    return g


def ground_z(obj, x, y):
    ok, loc, *_ = obj.ray_cast(Vector((x, y, 900)) - obj.location, Vector((0, 0, -1)))
    return (loc.z + obj.location.z) if ok else -100


def jungle(isle, n=500, seed=3, R=230):
    rr = random.Random(seed); leaf = noisy('leaf', (0.08, 0.22, 0.06), (0.16, 0.35, 0.1), 2.0, 0.8); bark = mat('pbark', (0.25, 0.18, 0.12), 0.9)
    coll = bpy.data.collections.new('treec')
    t = cyl('trunk', (0, 0, 3), 0.35, 6, bark, verts=8); c1 = sph('crown', (0, 0, 7.5), (3.6, 3.6, 2.6), leaf, seg=12); c2 = sph('crown2', (1.2, 0.8, 6.8), (2.4, 2.4, 1.9), leaf, seg=10)
    for ob in (t, c1, c2): coll.objects.link(ob); bpy.context.scene.collection.objects.unlink(ob)
    k = 0
    while k < n:
        x, y = rr.uniform(-R, R), rr.uniform(-R / 1.6, R / 1.6); z = ground_z(isle, x, y)
        if z < 10: continue
        o = link(bpy.data.objects.new('tree', None)); o.instance_type = 'COLLECTION'; o.instance_collection = coll
        s = rr.uniform(0.7, 1.4); o.location = (x, y, z - 0.5); o.scale = (s, s, s); o.rotation_euler.z = rr.uniform(0, 6.3); k += 1


def lighthouse(loc, name='lighthouse'):
    R = empty(name, loc); white = mat('lhw', (0.92, 0.92, 0.9), 0.4); red = mat('lhr', (0.6, 0.06, 0.04), 0.45)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=2.6, radius2=1.8, depth=16, location=(loc[0], loc[1], loc[2] + 8)); c = bpy.context.object; c.data.materials.append(white)
    c.parent = R; c.matrix_parent_inverse = R.matrix_world.inverted()
    for z in (4, 10): cyl('band', (loc[0], loc[1], loc[2] + z), 2.45 - z * 0.05, 1.6, red, R, verts=24)
    cyl('gallery', (loc[0], loc[1], loc[2] + 16.2), 2.4, 0.3, mat('lhd', (0.1, 0.1, 0.1), 0.5), R, verts=24)
    lamp = cyl('lamp', (loc[0], loc[1], loc[2] + 17.4), 1.3, 2.0, emit('lhlamp', (1.0, 0.9, 0.6), 12), R, verts=16)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1.6, depth=1.4, location=(loc[0], loc[1], loc[2] + 19.1)); c2 = bpy.context.object; c2.data.materials.append(red)
    c2.parent = R; c2.matrix_parent_inverse = R.matrix_world.inverted()
    beam = bpy.data.lights.new('lhbeam', 'SPOT'); beam.energy = 60000; beam.spot_size = math.radians(9); beam.color = (1, 0.92, 0.7)
    bo = link(bpy.data.objects.new('lhbeam', beam)); bo.location = (loc[0], loc[1], loc[2] + 17.4)
    return R, bo


def snake(loc, length=1.1, seed=0, col=(0.82, 0.62, 0.15), name='snake', scale=1.0):
    rr = random.Random(seed)
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; sp = cu.splines.new('BEZIER'); N = 11; length *= 1.5
    sp.bezier_points.add(N - 1); a = rr.uniform(0, 6.28)
    for i, bp in enumerate(sp.bezier_points):
        t = i / (N - 1); x = math.cos(a) * t * length - math.sin(a) * math.sin(t * 14 + seed) * 0.2; y = math.sin(a) * t * length + math.cos(a) * math.sin(t * 14 + seed) * 0.2
        z = 0.05 + (0.18 if i == N - 1 else 0)
        bp.co = (x * scale, y * scale, z * scale); bp.handle_left_type = bp.handle_right_type = 'AUTO'
    cu.bevel_depth = 0.026 * scale; cu.bevel_resolution = 3
    pts = sp.bezier_points
    for i, bp in enumerate(pts): bp.radius = 0.5 + 0.8 * math.sin(math.pi * min(1, i / (N - 1) * 1.1 + 0.05))
    o = link(bpy.data.objects.new(name, cu)); o.location = loc
    m = bpy.data.materials.new('scales'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.35
    vo = n_(nd, 'ShaderNodeTexWave'); vo.inputs['Scale'].default_value = 30; vo.inputs['Distortion'].default_value = 4; tc = n_(nd, 'ShaderNodeTexCoord'); lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (col[0] * 0.5, col[1] * 0.45, col[2] * 0.3, 1); mx.inputs['B'].default_value = (*col, 1)
    lk.new(vo.outputs['Fac'], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    cu.materials.append(m)
    head = sph(name + 'h', (pts[-1].co.x + loc[0], pts[-1].co.y + loc[1], pts[-1].co.z + loc[2]), (0.07 * scale, 0.05 * scale, 0.035 * scale), m, seg=10)
    head.parent = o; head.matrix_parent_inverse = o.matrix_world.inverted()
    return o


def navy_ship(name='navy'):
    R = empty(name); grey = mat('navyg', (0.42, 0.45, 0.48), 0.45, 0.2); dark = mat('navyd', (0.12, 0.13, 0.14), 0.5); glass = mat('navygl', (0.03, 0.04, 0.06), 0.06)
    sph('nhull', (0, 0, 0), (28, 5.5, 3.8), grey, R, seg=24); box('ndeck', (0, 0, 2.6), (50, 9.5, 0.3), dark, R)
    box('nsup', (-4, 0, 6), (16, 7, 6.5), grey, R, bevel=0.3); box('nbridge', (0, 0, 10), (8, 8, 2.6), grey, R, bevel=0.2)
    box('nwin', (4.05, 0, 10.2), (0.1, 7, 1.0), glass, R); rod('nmast', (-2, 0, 11), (-2, 0, 19), 0.25, grey, R, verts=8)
    box('nradar', (-2, 0, 17), (0.4, 4, 0.5), dark, R); box('nnum', (20, 5.55, 1.5), (5, 0.05, 2), mat('nnum', (0.95, 0.95, 0.95), 0.5), R)
    return R


# ------------------------------------------------------------------ Surtsey
def plume(center, n, t0=0.0, rise=220, seed=4, dark=True, scale=1.0):
    rr = random.Random(seed)
    m = noisy('ash', (0.08, 0.08, 0.08), (0.2, 0.19, 0.18), 0.05, 1.0) if dark else noisy('steam', (0.85, 0.86, 0.88), (0.95, 0.95, 0.96), 0.05, 1.0)
    for i in range(40):
        o = sph('puff', center, (1, 1, 1), m, seg=14); o.visible_shadow = dark
        ts = t0 + rr.uniform(0, 1.2); h = rr.uniform(0.2, 1.0) * rise * scale; s1 = rr.uniform(14, 40) * scale
        dx, dy = rr.uniform(-25, 25) * scale, rr.uniform(-25, 25) * scale
        kf(o, 1, loc=center, scale=(0.01, 0.01, 0.01)); kf(o, F_(ts), loc=center, scale=(0.01, 0.01, 0.01))
        kf(o, n, loc=(center[0] + dx + h * 0.15, center[1] + dy, center[2] + h), scale=(s1, s1, s1 * 0.9))


def surtsey(name='surtsey'):
    g = island(name, R=180, H=75, seed=7, forest=False, base_col=(0.06, 0.055, 0.05), green=(0.25, 0.32, 0.12), hz0=5, hz1=25)
    return g


def hut(loc):
    R = empty('hut', loc)
    box('hutb', (loc[0], loc[1], loc[2] + 1.5), (6, 4, 3), mat('hutw', (0.85, 0.4, 0.15), 0.6), R)
    box('hutr', (loc[0], loc[1], loc[2] + 3.15), (6.6, 4.6, 0.3), mat('hutroof', (0.15, 0.15, 0.15), 0.6), R)
    box('hutwin', (loc[0], loc[1] - 2.02, loc[2] + 1.8), (1.4, 0.05, 1.0), mat('hutgl', (0.03, 0.04, 0.05), 0.06), R)
    return R


def person(loc, coat=(0.85, 0.35, 0.05), name='pax'):
    R = empty(name, loc)
    cyl('pbody', (loc[0], loc[1], loc[2] + 0.75), 0.25, 1.2, mat('pc', coat, 0.7), R, verts=10)
    sph('phead', (loc[0], loc[1], loc[2] + 1.55), (0.16, 0.16, 0.18), mat('pskin', (0.75, 0.55, 0.42), 0.6), R, seg=10)
    return R


# ------------------------------------------------------------------ Seed Vault
def polar_world(aurora=True):
    w = bpy.data.worlds.new('polar'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground')
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Max'].default_value = 0.6; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.12, 0.16, 0.3, 1); cr.color_ramp.elements[1].color = (0.01, 0.015, 0.05, 1)
    lk.new(mr.outputs[0], cr.inputs[0]); lk.new(cr.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs['Surface'])
    light('SUN', (0, 0, 50), 2.2, (0.55, 0.7, 1.0), 2, rot=(math.radians(60), 0, math.radians(30)), name='moon')
    if aurora:
        am = bpy.data.materials.new('aurora'); nt, nd, lk = nodes(am); out = n_(nd, 'ShaderNodeOutputMaterial')
        tr = n_(nd, 'ShaderNodeBsdfTransparent'); em = n_(nd, 'ShaderNodeEmission'); em.inputs['Strength'].default_value = 3.0
        tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
        cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.1, 1.0, 0.45, 1); cr.color_ramp.elements[1].color = (0.45, 0.2, 0.9, 1)
        lk.new(sp.outputs['Z'], cr.inputs[0]); lk.new(cr.outputs[0], em.inputs['Color'])
        fade = n_(nd, 'ShaderNodeMath'); fade.operation = 'MULTIPLY'; lk.new(sp.outputs['Z'], fade.inputs[0])
        inv = n_(nd, 'ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0; lk.new(sp.outputs['Z'], inv.inputs[1])
        lk.new(inv.outputs[0], fade.inputs[1])
        nz = n_(nd, 'ShaderNodeTexWave'); nz.inputs['Scale'].default_value = 3.0; nz.inputs['Distortion'].default_value = 6; lk.new(tc.outputs['Generated'], nz.inputs['Vector'])
        f2 = n_(nd, 'ShaderNodeMath'); f2.operation = 'MULTIPLY'; lk.new(fade.outputs[0], f2.inputs[0]); lk.new(nz.outputs['Fac'], f2.inputs[1])
        f3 = n_(nd, 'ShaderNodeMath'); f3.operation = 'MULTIPLY'; f3.inputs[1].default_value = 3.0; lk.new(f2.outputs[0], f3.inputs[0])
        mx = n_(nd, 'ShaderNodeMixShader'); lk.new(f3.outputs[0], mx.inputs[0]); lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
        lk.new(mx.outputs[0], out.inputs['Surface'])
        for i, (x, y, rz) in enumerate(((-200, 600, 0.2), (200, 750, -0.3), (0, 900, 0.05))):
            bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=4, size=1, location=(x, y, 400)); a = bpy.context.object
            a.scale = (1600, 1, 380); a.rotation_euler = (math.pi / 2, 0, rz); bpy.ops.object.transform_apply(scale=True)
            for v in a.data.vertices: v.co.y += math.sin(v.co.x / 180 + i) * 90
            a.data.materials.append(am); a.visible_shadow = False


def snow_mountain(name='plato', W=900, H=260, seed=5):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=70, size=1, location=(0, 0, 0)); g = bpy.context.object; g.name = name
    g.scale = (W * 2, W, 1); bpy.ops.object.transform_apply(scale=True)
    for v in g.data.vertices:
        u = (v.co.y + W / 2) / W   # 0 vorn … 1 hinten
        rise = max(0.0, min(1.0, (u - 0.32) / 0.18)); rise = rise * rise * (3 - 2 * rise)
        v.co.z = rise * H + noise.noise(Vector((v.co.x / 90, v.co.y / 90, seed))) * 14 + noise.noise(Vector((v.co.x / 20, v.co.y / 20, 2))) * 2.5
    for p in g.data.polygons: p.use_smooth = True
    sm = bpy.data.materials.new('snow'); nt, nd, lk = nodes(sm); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.6
    geo = n_(nd, 'ShaderNodeNewGeometry'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(geo.outputs['Normal'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.55; mr.inputs['From Max'].default_value = 0.75; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.18, 0.17, 0.17, 1); mx.inputs['B'].default_value = (0.88, 0.92, 1.0, 1)
    lk.new(mr.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    g.data.materials.append(sm)
    return g


def vault_entrance(loc=(0, -40, 0), rot_z=0.0):
    """keilförmiger Betoneingang mit leuchtendem Kunstwerk oben"""
    R = empty('vault', loc); R.rotation_euler.z = rot_z
    conc = noisy('vconc', (0.55, 0.55, 0.55), (0.65, 0.65, 0.64), 0.6, 0.7)
    import bmesh
    me = bpy.data.meshes.new('wedge'); bm = bmesh.new()
    L, Wd, Hh = 26, 7, 11
    pts = [(-Wd / 2, 0, 0), (Wd / 2, 0, 0), (Wd / 2, L, 0), (-Wd / 2, L, 0), (-Wd / 2, 0, Hh * 0.55), (Wd / 2, 0, Hh * 0.55), (Wd / 2, L, Hh), (-Wd / 2, L, Hh)]
    vs = [bm.verts.new(p) for p in pts]
    for f in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)): bm.faces.new([vs[i] for i in f])
    bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('wedge', me)); o.data.materials.append(conc)
    o.parent = R
    glow = emit('vglow', (0.35, 0.95, 0.9), 6)
    for i in range(7):
        b = box('art', (0, 0.3, Hh * 0.55 - 0.1 - i * 0.5), (Wd - 0.6, 0.08, 0.22), glow, None); b.parent = R
    box('vdoor', (0, -0.05, 2.6), (3.2, 0.12, 5.2), mat('vdoorm', (0.2, 0.22, 0.24), 0.35, 0.8), None).parent = R
    lt = light('AREA', (0, -6, Hh), 2500, (0.4, 1.0, 0.95), 6, look=(0, 0, 4), name='vglowlight'); lt.parent = R
    return R


def shelves(n_rows=5, length=24, seed=6):
    rr = random.Random(seed); steel = mat('shelf', (0.6, 0.62, 0.65), 0.35, 0.8)
    cols = [(0.15, 0.25, 0.6), (0.2, 0.2, 0.22), (0.55, 0.12, 0.1), (0.1, 0.4, 0.2), (0.55, 0.45, 0.15)]
    for r in range(n_rows):
        y = -10 + r * 5
        for lvl in range(5): box('shelfb', (0, y, 0.3 + lvl * 1.1), (length, 1.6, 0.06), steel)
        for x in range(-int(length / 2) + 1, int(length / 2), 3): box('shelfp', (x, y, 2.7), (0.08, 1.6, 5.4), steel)
        for lvl in range(5):
            x = -length / 2 + 0.8
            while x < length / 2 - 0.8:
                w = rr.uniform(0.5, 0.75)
                if rr.random() < 0.85: box('crate', (x, y, 0.3 + lvl * 1.1 + 0.3), (w, 0.55, 0.55), mat(f'cr{r}{lvl}{int(x*10)}', rr.choice(cols), 0.7))
                x += w + 0.08


# ------------------------------------------------------------------ Shots
def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    k = shot['shot']; T = n / FPS; lens = 26; keys = None; follow = None

    def sea_isle():
        ocean(0.9); fx.clouds(24, 3, behind=math.pi / 2); fx.islands(5, 9, behind=math.pi / 2, rmin=2600, rmax=3800)
        isle = island(); bpy.context.view_layer.update(); jungle(isle, 900, R=300)
        lh, beam = lighthouse((60, -40, ground_z(isle, 60, -40) - 0.5))
        return isle, lh, beam

    if k in ('p01', 'e01', 'e02'):
        lab_big(1)
        ped = mat('ped', (0.12, 0.13, 0.12), 0.4, 0.3)
        for x in (-8, 0, 8): cyl('ped', (x, 0, 0.15), 3.2, 0.3, ped, verts=48)
        # Miniatur 1: Schlangeninsel
        mi = island('miniisle', R=2.6, H=1.6, seed=2, hz0=0.05, hz1=0.25); mi.location = (-8, 0, 0.35)
        water_slab((5.5, 5.5), 0.3, 0.45, (-8, 0))
        for i in range(5): snake((-8 + random.Random(i).uniform(-1.2, 1.2), random.Random(i + 9).uniform(-0.8, 0.4), 1.4), 0.9, i, scale=0.6)
        # Miniatur 2: Vulkaninsel mit Rauch
        sv = island('minisurt', R=2.6, H=1.4, seed=7, forest=False, base_col=(0.06, 0.055, 0.05), hz0=0.05, hz1=0.25); sv.location = (0, 0, 0.35)
        water_slab((5.5, 5.5), 0.3, 0.45, (0, 0)); plume((0, 0, 1.9), n, 0.0, 6, 3, True, 0.06)
        # Miniatur 3: Berg mit Tresoreingang
        mm = snow_mountain('minimtn', W=6, H=2.2); mm.location = (8, 1.6, 0.3); mm.scale = (0.6, 1, 1)
        v = vault_entrance((8, -0.6, 0.3)); v.scale = (0.09, 0.09, 0.09)
        # Absperrung „NO ENTRY"
        stripe = bpy.data.materials.new('stripe'); nt, nd, lk = nodes(stripe); out = n_(nd, 'ShaderNodeOutputMaterial')
        P = n_(nd, 'ShaderNodeBsdfPrincipled'); tc = n_(nd, 'ShaderNodeTexCoord'); wv = n_(nd, 'ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 2.5
        lk.new(tc.outputs['Object'], wv.inputs['Vector']); st = n_(nd, 'ShaderNodeMath'); st.operation = 'GREATER_THAN'; st.inputs[1].default_value = 0.5; lk.new(wv.outputs['Fac'], st.inputs[0])
        mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.95, 0.95, 0.95, 1); mx.inputs['B'].default_value = (0.8, 0.05, 0.03, 1)
        lk.new(st.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
        for i, x in enumerate((-8, 0, 8)):
            bar = empty('barrier', (x, -3.9, 0)); box('bar', (x, -3.9, 1.0), (5.0, 0.15, 0.35), stripe, bar, rot=(0, 0.04 * (i - 1), 0))
            for dx in (-2.2, 2.2): box('bpost', (x + dx, -3.9, 0.55), (0.15, 0.15, 1.1), mat('bpost', (0.15, 0.15, 0.15), 0.5), bar)
            tx = text3d('NO ENTRY', (x, -4.05, 1.6), 0.55, (1.0, 0.15, 0.1), rot=(math.radians(80), 0, 0), strength=3.0)
            if k == 'p01': pop(bar, F_(0.6 + i * 0.25), F_(0.9 + i * 0.25)); pop(tx, F_(0.8 + i * 0.25), F_(1.1 + i * 0.25))
        if k == 'p01':
            keys = [[0, (-2, -28, 9), (0, 0, 1.4)], [1, (0, -22, 6.5), (0, 0, 1.3)]]; lens = 30
        else:
            for x, nm in ((-8, 'SNAKE ISLAND'), (0, 'SURTSEY'), (8, 'SEED VAULT')):
                text3d(nm, (x, -3.5, 2.6), 0.62, (1, 1, 1), rot=(math.radians(80), 0, 0), strength=2.0)
            keys = ([[0, (-4, -27, 8), (0, 0, 1.4)], [1, (-1, -26, 7.6), (0, 0, 1.4)]] if k == 'e01' else
                    [[0, (-1, -26, 7.6), (0, 0, 1.4)], [1, (3, -23, 6.8), (0, 0, 1.4)]]); lens = 30
    elif k in ('p02', 'p03', 'p05', 'p06'):
        isle, lh, beam = sea_isle()
        if k == 'p02':
            keys = [[0, (-40, -700, 14), (0, 0, 60)], [1, (-20, -420, 10), (0, 0, 55)]]; lens = 30
            beam.rotation_euler = (math.radians(90), 0, 0)
        elif k == 'p03':
            fx.gulls(6, (0, -150, 60), 60, n)
            nv = navy_ship(); nv.location = (-150, -300, 0); nv.rotation_euler.z = 0.3
            r, tx = measure((0, 220, 20), (0, 2700, 20), '33 KM', n, 1.6, 0.9, YEL, size=170, face_rot=(math.radians(90), 0, math.radians(0)), thick=7.0, label_off=(0, 0, 190))
            keys = [[0, (160, -560, 250), (0, 700, 20)], [1, (110, -500, 220), (0, 900, 20)]]; lens = 26
        elif k == 'p05':
            nv = navy_ship(); fx.wake(70, 10, (-27, 0, 0.06), 0, nv); kf(nv, 1, loc=(-170, -190, 0), rot=(0, 0, 0.5)); kf(nv, n, loc=(-170 + 4 * T * math.cos(0.5), -190 + 4 * T * math.sin(0.5), 0))
            for i in range(3): person((48 + i * 1.6, -62, ground_z(isle, 48 + i * 1.6, -62) - 0.1), (0.9, 0.9, 0.85) if i else (0.2, 0.3, 0.2))
            keys = [[0, (-260, -330, 40), (-120, -150, 10)], [1, (-230, -320, 34), (-90, -120, 12)]]; lens = 26
        else:
            anim(n, lambda f, u: kf(beam, f, rot=(math.radians(88), 0, u * 2.4 * math.pi)))
            for o in bpy.data.objects:
                if o.type == 'LIGHT' and o.data.type == 'SUN': o.data.energy = 1.4; o.data.color = (1.0, 0.7, 0.45); o.rotation_euler.x = math.radians(80)
            z = lh.location.z
            keys = [[0, (95, -75, z + 10), (60, -40, z + 14)], [1, (85, -82, z + 22), (60, -40, z + 15)]]; lens = 28
    elif k == 'p04':
        lab = None
        sky_world((0.74, 0.83, 0.93), (0.2, 0.4, 0.74)); sun(45, -30, 3.4)
        rock = noisy('prock', (0.3, 0.26, 0.2), (0.45, 0.4, 0.32), 0.6, 0.9)
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=80, y_subdivisions=80, size=30, location=(0, 0, 0)); g = bpy.context.object
        for v in g.data.vertices: v.co.z = noise.noise(Vector((v.co.x / 3, v.co.y / 3, 1))) * 0.6 + noise.noise(Vector((v.co.x / 0.8, v.co.y / 0.8, 2))) * 0.08
        g.data.materials.append(rock)
        leaf = noisy('leaf2', (0.08, 0.22, 0.06), (0.16, 0.35, 0.1), 2.0, 0.8); rr = random.Random(2)
        for i in range(40): sph('bush', (rr.uniform(-12, 12), rr.uniform(2, 14), 0.4), (rr.uniform(0.8, 2.2), rr.uniform(0.8, 2.2), rr.uniform(0.6, 1.6)), leaf, seg=12)
        for i in range(14): sph('boulder', (rr.uniform(-8, 8), rr.uniform(-3, 6), 0.2), (rr.uniform(0.4, 1.2), rr.uniform(0.4, 1.0), rr.uniform(0.3, 0.7)), rock, seg=10)
        snakes = []
        for i in range(34):
            x, y = rr.uniform(-6, 6), rr.uniform(-4, 6); s = snake((x, y, noise.noise(Vector((x / 3, y / 3, 1))) * 0.6 + 0.05), rr.uniform(0.9, 1.3), i, scale=1.0); snakes.append(s)
            s.rotation_euler.z = rr.uniform(0, 6.3)
            anim(n, lambda f, u, s=s, i=i, x=x, y=y: kf(s, f, loc=(x + math.sin(f * 0.05 + i) * 0.15, y + math.cos(f * 0.04 + i) * 0.15, s.location.z)))
        keys = [[0, (-1.5, -9, 2.4), (0, 1, 0.3)], [1, (1.0, -7, 1.8), (0, 1, 0.3)]]; lens = 30
    elif k in ('p07', 'p09'):
        ocean(1.2 if k == 'p07' else 0.8); fx.clouds(20, 5, behind=math.pi / 2); fx.islands(4, 11, behind=math.pi / 2, rmin=2800, rmax=3800)
        if k == 'p07':
            plume((0, 0, 0), n, 0.0, 380, 4, True, 1.5); plume((20, -10, 0), n, 0.1, 160, 8, False, 1.3); plume((-25, 10, 0), n, 0.5, 120, 12, False, 1.0)
            fb = bpy.data.objects.new('fb', None)
            sh = small_ship('trawler'); sh.scale = (0.4, 0.4, 0.4); sh.location = (-180, -260, 0); sh.rotation_euler.z = 0.4
            keys = [[0, (-150, -330, 22), (0, 0, 70)], [1, (-120, -290, 18), (0, 0, 110)]]; lens = 24
        else:
            s = surtsey(); bpy.context.view_layer.update()
            hz_ = ground_z(s, -40, -30); hut((-40, -30, hz_ - 0.3))
            for i in range(3): person((-34 + i * 2, -38, ground_z(s, -34 + i * 2, -38) - 0.1), (0.9, 0.4, 0.05))
            fx.gulls(8, (-30, -40, hz_ + 25), 30, n)
            keys = [[0, (-120, -260, 55), (-30, -20, hz_ + 2)], [1, (-90, -215, 45), (-35, -28, hz_ + 2)]]; lens = 26
    elif k == 'p08':
        lab_big(12, -140)
        water_slab((360, 60), -130, 0)
        seab = box('seabed', (0, 0, -136), (360, 60, 12), noisy('sbed', (0.22, 0.18, 0.14), (0.32, 0.27, 0.2), 0.1, 0.9))
        bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=150, radius2=12, depth=150, location=(0, 0, -130 + 75)); v = bpy.context.object
        v.data.materials.append(noisy('volc', (0.06, 0.055, 0.05), (0.14, 0.12, 0.1), 0.2, 0.9))
        lava = cyl('lava', (0, 0, -55), 10, 150, emit('lavam', (1.0, 0.35, 0.05), 6), verts=24)
        def grow(f, u):
            w = smooth(min(1, u / 0.75)); kf(v, f, loc=(0, 0, -130 + 75 * w - 75 * (1 - w)), scale=(0.3 + 0.7 * w, 0.3 + 0.7 * w, max(0.01, w)))
            kf(lava, f, loc=(0, 0, -130 + 70 * w), scale=(1, 1, max(0.01, w)))
        anim(n, grow)
        plume((0, 0, 20), n, T * 0.62, 160, 6, True, 0.8)
        measure((95, -31, -130), (95, -31, 0), '130 M', n, 0.6, 1.0, YEL, size=16, label_off=(40, 0, 0), thick=1.2)
        keys = [[0, (-50, -360, -45), (0, 0, -60)], [1, (-25, -320, -35), (0, 0, -50)]]; lens = 24
    elif k == 'p10':
        lab_big(1)
        seed = sph('seed', (0, 0, 1.25), (0.5, 0.32, 0.3), mat('seedm', (0.55, 0.38, 0.18), 0.5), seg=24)
        cyl('sped', (0, 0, 0.4), 1.0, 0.8, mat('pedm', (0.15, 0.15, 0.15), 0.4, 0.4), verts=40)
        anim(n, lambda f, u: kf(seed, f, rot=(0, 0, u * 2.2)))
        xm = emit('xred', (1.0, 0.08, 0.05), 4)
        x1 = box('x1', (0, -0.75, 1.25), (1.3, 0.05, 0.12), xm, rot=(0, math.radians(45), 0)); x2 = box('x2', (0, -0.75, 1.25), (1.3, 0.05, 0.12), xm, rot=(0, math.radians(-45), 0))
        for o in (x1, x2): pop(o, F_(1.1), F_(1.4))
        keys = [[0, (0.6, -5.5, 1.6), (0, 0, 1.2)], [1, (0.2, -4.2, 1.4), (0, 0, 1.2)]]; lens = 34
    elif k == 'p11':
        polar_world(True); m = snow_mountain(); v = vault_entrance((0, -200 + 12, 0))
        lp = light('AREA', (40, -260, 60), 9000, (0.6, 0.75, 1.0), 40, look=(0, -180, 5), name='fillpolar')
        for i in range(6): cyl('pole', (-30 + i * 12, -215, 2), 0.08, 4, mat('polem', (0.1, 0.1, 0.1), 0.5), verts=6)
        keys = [[0, (-40, -300, 12), (0, -190, 55)], [1, (-18, -262, 8), (0, -190, 48)]]; lens = 22
    elif k == 'p12':
        lab_big(10, -2)
        xm = bpy.data.materials.new('rockx'); nt, nd, lk = nodes(xm); out = n_(nd, 'ShaderNodeOutputMaterial')
        tr = n_(nd, 'ShaderNodeBsdfTransparent'); pb = n_(nd, 'ShaderNodeBsdfPrincipled'); pb.inputs['Base Color'].default_value = (0.3, 0.28, 0.26, 1)
        mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.4; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(pb.outputs[0], mx.inputs[2]); lk.new(mx.outputs[0], out.inputs['Surface'])
        rb = box('rockcut', (0, 90, 45), (80, 180, 90), xm)
        wf = rb.copy(); wf.data = rb.data.copy(); link(wf); wf.data.materials.clear(); wm = wf.modifiers.new('w', 'WIREFRAME'); wm.thickness = 0.4
        wf.data.materials.append(emit('rockline', (0.75, 0.9, 1.0), 1.5))
        box('snowtop', (0, 90, 91), (80, 180, 2.5), mat('snowt', (0.9, 0.93, 1.0), 0.6))
        vault_entrance((0, -26, 0))
        tun = box('tunnel', (0, 0, 3), (5, 120, 5), emit('tunm', (0.4, 0.9, 1.0), 2.0))
        for vv in tun.data.vertices: vv.co.y += 60
        kf(tun, 1, scale=(1, 0.01, 1)); kf(tun, F_(0.4), scale=(1, 0.01, 1)); kf(tun, F_(2.2), scale=(1, 1, 1))
        room = box('room', (0, 128, 3.5), (26, 14, 7), emit('roomm', (0.4, 0.9, 1.0), 1.2)); pop(room, F_(2.2), F_(2.6))
        measure((-16, 0, 14), (-16, 120, 14), '120 M', n, 0.8, 1.2, YEL, size=11, face_rot=(math.radians(90), 0, 0), thick=0.7, label_off=(0, 0, 10))
        keys = [[0, (-190, -80, 80), (0, 60, 10)], [1, (-165, -50, 65), (0, 60, 8)]]; lens = 28
    elif k == 'p13':
        world = bpy.data.worlds.new('dark'); bpy.context.scene.world = world; world.use_nodes = True
        world.node_tree.nodes['Background'].inputs['Color'].default_value = (0, 0, 0, 1)
        frost = noisy('frost', (0.55, 0.6, 0.65), (0.75, 0.8, 0.85), 2.0, 0.5)
        box('tfloor', (0, 50, -0.1), (5, 120, 0.2), mat('tfl', (0.3, 0.3, 0.32), 0.4)); box('tceil', (0, 50, 4.6), (5, 120, 0.2), frost)
        for s in (-1, 1): box('twall', (s * 2.6, 50, 2.2), (0.2, 120, 4.6), frost)
        for i in range(20): light('POINT', (0, i * 6, 4.2), 120, (0.75, 0.88, 1.0), 0.5, name='tl')
        for i in range(20): box('tlamp', (0, i * 6, 4.45), (0.8, 0.3, 0.08), emit('tlm', (0.8, 0.9, 1.0), 6))
        doors = []
        for i, y in enumerate((14, 34, 54, 74)):
            d = empty('door', (-2.4, y, 0)); box('dleaf', (-1.2, y, 2.1), (2.4, 0.15, 4.2), mat('dsteel', (0.5, 0.52, 0.55), 0.3, 0.9), d); doors.append(d)
            d2 = empty('door2', (2.4, y, 0)); box('dleaf2', (1.2, y, 2.1), (2.4, 0.15, 4.2), mat('dsteel2', (0.5, 0.52, 0.55), 0.3, 0.9), d2); doors.append(d2)
            ta = 0.25 + i * 0.45
            for dd, sgn in ((d, -1), (d2, 1)):
                kf(dd, 1, rot=(0, 0, 0)); kf(dd, F_(ta), rot=(0, 0, 0)); kf(dd, F_(ta + 0.35), rot=(0, 0, sgn * math.radians(-95)))
            tx = text3d(str(i + 1), (0, y - 0.12, 3.4), 0.6, YEL, strength=3.0)
        anim(n, lambda f, u: None)
        keys = [[0, (0, -4, 1.8), (0, 30, 1.8)], [1, (0, 70, 1.8), (0, 110, 1.8)]]; lens = 22
    elif k == 'p14':
        world = bpy.data.worlds.new('dark2'); bpy.context.scene.world = world; world.use_nodes = True
        world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.01, 0.015, 0.025, 1)
        frost = noisy('frost2', (0.6, 0.65, 0.7), (0.8, 0.85, 0.9), 2.0, 0.5)
        box('vfloor', (0, 0, -0.1), (30, 30, 0.2), mat('vfl', (0.35, 0.36, 0.38), 0.4)); box('vceil', (0, 0, 7), (30, 30, 0.2), frost)
        for s in (-1, 1): box('vwall', (s * 13, 0, 3.5), (0.2, 30, 7), frost); box('vwall2', (0, s * 13, 3.5), (30, 0.2, 7), frost)
        shelves(5, 20)
        for i in range(6): light('AREA', (-8 + (i % 3) * 8, -6 + (i // 3) * 12, 6.6), 500, (0.7, 0.85, 1.0), 4, look=((-8 + (i % 3) * 8), -6 + (i // 3) * 12, 0), name='vl')
        t = text3d('-18 °C', (0, 12.8, 5.2), 1.4, (0.6, 0.9, 1.0), rot=(math.radians(90), 0, math.radians(180)), strength=3.0)
        keys = [[0, (-11.5, -7.5, 2.6), (8, -6.8, 1.8)], [1, (-5, -7.5, 2.2), (10, -6.5, 1.8)]]; lens = 20
    elif k == 'p15':
        lab_big(3)
        rr = random.Random(5); fields = []
        cols = [(0.75, 0.6, 0.15), (0.25, 0.5, 0.12), (0.55, 0.42, 0.1), (0.35, 0.55, 0.15)]
        for i in range(6):
            for j in range(4):
                f = box('field', (-10 + i * 4, -4 + j * 4, 0.3), (3.8, 3.8, 0.3), noisy(f'fld{i}{j}', rr.choice(cols), (0.3, 0.45, 0.1), 3, 0.9)); fields.append(f)
                kf(f, 1, scale=(1, 1, 1)); kf(f, F_(0.4 + (i + j) * 0.12), scale=(1, 1, 1)); kf(f, F_(0.8 + (i + j) * 0.12), scale=(0.001, 0.001, 0.001))
        crate = box('backup', (0, 0, 1.0), (2.2, 1.6, 1.6), mat('crateb', (0.15, 0.25, 0.6), 0.6), bevel=0.05)
        pop(crate, F_(2.6), F_(3.1)); gl = light('POINT', (0, -2, 3), 0, (0.4, 0.9, 1.0), 1, name='cglow')
        key(gl.data, 'energy', [(1, 0), (F_(2.6), 0), (F_(3.2), 400)])
        tb = text3d('BACKUP', (0, -1.0, 2.6), 0.7, YEL, rot=(math.radians(75), 0, 0), strength=3.0); pop(tb, F_(3.0), F_(3.4))
        keys = [[0, (-6, -22, 12), (0, 0, 0.5)], [1, (-2, -16, 8), (0, 0, 0.8)]]; lens = 30
    # Kamera
    cd = bpy.data.cameras.new('cam'); cam = link(bpy.data.objects.new('cam', cd)); sc.camera = cam
    cd.lens = lens; cd.clip_start = 0.05; cd.clip_end = 9000; cd.sensor_width = 36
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
