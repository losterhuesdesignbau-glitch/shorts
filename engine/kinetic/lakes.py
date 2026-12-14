"""KINETIC – „These 3 lakes can kill you": Lake Natron (Tansania), Lake Nyos (Kamerun, 1986), Lake Kivu (Ruanda/DR Kongo).
Stil nach STIL.md: reiche Welten + 3D-Infografiken. Bausteine aus trains.py / fx.py / ships.py / places.py.
  python lakes.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
import bmesh  # noqa: E402  (nach bpy)
from mathutils import Vector, noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fx  # noqa: E402
from fx import YEL, arrow, emit, measure, pop, text3d  # noqa: E402
from places import F_, anim, kf, lab_big, plume  # noqa: E402
from ships import glass_tank  # noqa: E402
from trains import (FPS, box, cyl, empty, key, light, link, mat, n_, nodes, noisy, render_setup, rod, sky_world, smooth,  # noqa: E402
                    sph, sun, cam_at)


def sstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def nz(x, y, s, o=0.0): return noise.noise(Vector((x / s + o, y / s - o, o * 0.37)))


def face(p, cam):
    """Drehung für text3d, damit die Schrift zur Kamera zeigt"""
    return (math.pi / 2, 0, math.atan2(cam[0] - p[0], -(cam[1] - p[1])))


# ------------------------------------------------------------------ Materialien
def land_mat(name, g1, g2, rock, slope=(0.7, 0.85), scale=0.004, beach=None, beach_z=(0.5, 3.0), top=None, stripes=None):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.92
    tc = n_(nd, 'ShaderNodeTexCoord'); geo = n_(nd, 'ShaderNodeNewGeometry')
    t1 = n_(nd, 'ShaderNodeTexNoise'); t1.inputs['Scale'].default_value = scale; t1.inputs['Detail'].default_value = 8; lk.new(tc.outputs['Object'], t1.inputs['Vector'])
    gm = n_(nd, 'ShaderNodeMix'); gm.data_type = 'RGBA'; gm.inputs['A'].default_value = (*g1, 1); gm.inputs['B'].default_value = (*g2, 1)
    lk.new(t1.outputs['Fac'], gm.inputs['Factor']); col = gm.outputs['Result']
    if stripes:
        wv = n_(nd, 'ShaderNodeTexWave'); wv.inputs['Scale'].default_value = stripes[0]; wv.inputs['Distortion'].default_value = 3; wv.bands_direction = 'Z'
        lk.new(tc.outputs['Object'], wv.inputs['Vector'])
        sm = n_(nd, 'ShaderNodeMix'); sm.data_type = 'RGBA'; sm.inputs['B'].default_value = (*stripes[1], 1)
        f = n_(nd, 'ShaderNodeMath'); f.operation = 'MULTIPLY'; f.inputs[1].default_value = 0.55; lk.new(wv.outputs['Fac'], f.inputs[0])
        lk.new(f.outputs[0], sm.inputs['Factor']); lk.new(col, sm.inputs['A']); col = sm.outputs['Result']
    sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(geo.outputs['Normal'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = slope[0]; mr.inputs['From Max'].default_value = slope[1]; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    rm = n_(nd, 'ShaderNodeMix'); rm.data_type = 'RGBA'; rm.inputs['A'].default_value = (*rock, 1); lk.new(col, rm.inputs['B']); lk.new(mr.outputs[0], rm.inputs['Factor'])
    col = rm.outputs['Result']
    pz = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(geo.outputs['Position'], pz.inputs[0])
    if beach:
        br = n_(nd, 'ShaderNodeMapRange'); br.inputs['From Min'].default_value = beach_z[1]; br.inputs['From Max'].default_value = beach_z[0]; lk.new(pz.outputs['Z'], br.inputs['Value'])
        bm_ = n_(nd, 'ShaderNodeMix'); bm_.data_type = 'RGBA'; bm_.inputs['B'].default_value = (*beach, 1); lk.new(col, bm_.inputs['A']); lk.new(br.outputs[0], bm_.inputs['Factor'])
        col = bm_.outputs['Result']
    if top:
        tr = n_(nd, 'ShaderNodeMapRange'); tr.inputs['From Min'].default_value = top[0]; tr.inputs['From Max'].default_value = top[1]; lk.new(pz.outputs['Z'], tr.inputs['Value'])
        tn = n_(nd, 'ShaderNodeTexNoise'); tn.inputs['Scale'].default_value = 0.02; lk.new(tc.outputs['Object'], tn.inputs['Vector'])
        tm = n_(nd, 'ShaderNodeMath'); tm.operation = 'MULTIPLY'; lk.new(tr.outputs[0], tm.inputs[0]); lk.new(tn.outputs['Fac'], tm.inputs[1])
        tm2 = n_(nd, 'ShaderNodeMath'); tm2.operation = 'MULTIPLY'; tm2.inputs[1].default_value = 1.8; tm2.use_clamp = True; lk.new(tm.outputs[0], tm2.inputs[0])
        tp = n_(nd, 'ShaderNodeMix'); tp.data_type = 'RGBA'; tp.inputs['B'].default_value = (*top[2], 1); lk.new(col, tp.inputs['A']); lk.new(tm2.outputs[0], tp.inputs['Factor'])
        col = tp.outputs['Result']
    lk.new(col, P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def water_mat(name, c1, c2=None, rough=0.05, bump=0.15, nscale=0.01, ripple=0.4, crust=None, crust_scale=0.003, crust_amt=0.56, emitk=0.0):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = rough
    if 'Specular IOR Level' in P.inputs: P.inputs['Specular IOR Level'].default_value = 0.6
    tc = n_(nd, 'ShaderNodeTexCoord')
    t1 = n_(nd, 'ShaderNodeTexNoise'); t1.inputs['Scale'].default_value = nscale; t1.inputs['Detail'].default_value = 6; lk.new(tc.outputs['Object'], t1.inputs['Vector'])
    gm = n_(nd, 'ShaderNodeMix'); gm.data_type = 'RGBA'; gm.inputs['A'].default_value = (*c1, 1); gm.inputs['B'].default_value = (*(c2 or c1), 1)
    lk.new(t1.outputs['Fac'], gm.inputs['Factor']); col = gm.outputs['Result']
    if crust:
        t2 = n_(nd, 'ShaderNodeTexNoise'); t2.inputs['Scale'].default_value = crust_scale; t2.inputs['Detail'].default_value = 10; t2.inputs['Roughness'].default_value = 0.65
        lk.new(tc.outputs['Object'], t2.inputs['Vector'])
        cr = n_(nd, 'ShaderNodeMapRange'); cr.inputs['From Min'].default_value = crust_amt; cr.inputs['From Max'].default_value = crust_amt + 0.03; lk.new(t2.outputs['Fac'], cr.inputs['Value'])
        cm = n_(nd, 'ShaderNodeMix'); cm.data_type = 'RGBA'; cm.inputs['B'].default_value = (*crust, 1); lk.new(col, cm.inputs['A']); lk.new(cr.outputs[0], cm.inputs['Factor'])
        col = cm.outputs['Result']
        rr = n_(nd, 'ShaderNodeMapRange'); rr.inputs['To Min'].default_value = rough; rr.inputs['To Max'].default_value = 0.85
        lk.new(cr.outputs[0], rr.inputs['Value']); lk.new(rr.outputs[0], P.inputs['Roughness'])
    lk.new(col, P.inputs['Base Color'])
    if emitk:
        lk.new(col, P.inputs['Emission Color']); P.inputs['Emission Strength'].default_value = emitk
    t3 = n_(nd, 'ShaderNodeTexNoise'); t3.inputs['Scale'].default_value = ripple; t3.inputs['Detail'].default_value = 4; lk.new(tc.outputs['Object'], t3.inputs['Vector'])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = 0.3
    lk.new(t3.outputs['Fac'], bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def glow_mat(name, col, strength=1.2, alpha=0.25):
    """halbtransparent leuchtend (Gas, Röntgen-Schichten)"""
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (*col, 1); em.inputs['Strength'].default_value = strength
    mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = alpha; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    return m


# ------------------------------------------------------------------ Gelände & Welten
def field(name, sx, sy, rx, ry, hf, m, center=(0, 0)):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=rx, y_subdivisions=ry, size=1, location=(center[0], center[1], 0)); g = bpy.context.object; g.name = name
    g.scale = (sx, sy, 1); bpy.ops.object.transform_apply(scale=True)   # wendet auch die Position an → v.co = Weltkoordinaten
    for v in g.data.vertices: v.co.z = hf(v.co.x, v.co.y)
    for p in g.data.polygons: p.use_smooth = True
    g.data.materials.append(m); return g


def disc(name, rx, ry, z, m, center=(0, 0), verts=96):
    bpy.ops.mesh.primitive_circle_add(vertices=verts, radius=1, fill_type='NGON', location=(center[0], center[1], z)); d = bpy.context.object; d.name = name
    d.scale = (rx, ry, 1); bpy.ops.object.transform_apply(scale=True); d.data.materials.append(m); return d


def plane(name, sx, sy, z, m, center=(0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(center[0], center[1], z)); p = bpy.context.object; p.name = name
    p.scale = (sx, sy, 1); bpy.ops.object.transform_apply(scale=True); p.data.materials.append(m); return p


def gz(obj, x, y):
    ok, loc, *_ = obj.ray_cast(Vector((x, y, 5000)), Vector((0, 0, -1)))
    return loc.z if ok else -999


def big_clouds(n, seed, k, behind=math.pi / 2, zk=None):
    fx.clouds(n, seed, behind=behind)
    for o in bpy.data.objects:
        if o.name.startswith('cloud'):
            o.location = Vector((o.location.x * k, o.location.y * k, o.location.z * (zk or k))); o.scale = Vector(o.scale) * k


def night_world(moon=1.1):
    w = bpy.data.worlds.new('night'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground')
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.0; mr.inputs['From Max'].default_value = 0.6; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.05, 0.07, 0.14, 1); cr.color_ramp.elements[1].color = (0.006, 0.01, 0.03, 1)
    lk.new(mr.outputs[0], cr.inputs[0])
    st = n_(nd, 'ShaderNodeTexVoronoi'); st.inputs['Scale'].default_value = 260; lk.new(tc.outputs['Generated'], st.inputs['Vector'])
    sm = n_(nd, 'ShaderNodeMapRange'); sm.inputs['From Min'].default_value = 0.06; sm.inputs['From Max'].default_value = 0.0; lk.new(st.outputs['Distance'], sm.inputs['Value'])
    sm2 = n_(nd, 'ShaderNodeMath'); sm2.operation = 'MULTIPLY'; sm2.inputs[1].default_value = 1.4; lk.new(sm.outputs[0], sm2.inputs[0])
    pw = n_(nd, 'ShaderNodeMath'); pw.operation = 'POWER'; pw.inputs[1].default_value = 6; lk.new(sm2.outputs[0], pw.inputs[0])
    ad = n_(nd, 'ShaderNodeMix'); ad.data_type = 'RGBA'; ad.blend_type = 'ADD'; ad.inputs['Factor'].default_value = 1.0
    lk.new(cr.outputs[0], ad.inputs['A']); lk.new(pw.outputs[0], ad.inputs['B'])
    lk.new(ad.outputs['Result'], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs['Surface'])
    light('SUN', (0, 0, 50), moon, (0.6, 0.72, 1.0), 1.0, rot=(math.radians(58), 0, math.radians(200)), name='moonlight')


def dusk_world():
    sky_world((0.98, 0.55, 0.32), (0.16, 0.13, 0.32), 0.9)
    light('SUN', (0, 0, 50), 2.6, (1.0, 0.55, 0.3), 1.5, rot=(math.radians(82), 0, math.radians(-60)), name='duskSun')


# ------------------------------------------------------------------ Modelle (Prototypen als Collection-Instanzen)
def proto(name, objs):
    c = bpy.data.collections.new(name)
    for o in objs: c.objects.link(o); bpy.context.scene.collection.objects.unlink(o)
    return c


def inst(coll, loc, rz=0.0, s=1.0, name='i'):
    o = link(bpy.data.objects.new(name, None)); o.instance_type = 'COLLECTION'; o.instance_collection = coll
    o.location = loc; o.rotation_euler.z = rz; o.scale = (s, s, s); return o


def flamingo_parts(pref='f', pink=None):
    pink = pink or mat('fpink', (0.95, 0.42, 0.48), 0.65); dark = mat('fdark', (0.04, 0.03, 0.03), 0.5); legm = mat('fleg', (0.9, 0.4, 0.45), 0.6)
    ob = [sph(pref + 'body', (0, 0, 1.0), (0.33, 0.15, 0.17), pink, seg=14), sph(pref + 'tail', (-0.3, 0, 1.03), (0.12, 0.09, 0.06), dark, seg=8)]
    cu = bpy.data.curves.new(pref + 'neck', 'CURVE'); cu.dimensions = '3D'; spl = cu.splines.new('BEZIER'); pts = [(0.25, 0, 1.08), (0.36, 0, 1.3), (0.27, 0, 1.5), (0.35, 0, 1.68)]
    spl.bezier_points.add(len(pts) - 1)
    for bp, p in zip(spl.bezier_points, pts): bp.co = p; bp.handle_left_type = bp.handle_right_type = 'AUTO'
    cu.bevel_depth = 0.035; cu.bevel_resolution = 2; cu.materials.append(pink); ob.append(link(bpy.data.objects.new(pref + 'neck', cu)))
    ob.append(sph(pref + 'head', (0.38, 0, 1.7), (0.065, 0.045, 0.05), pink, seg=10))
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.028, depth=0.13, location=(0.44, 0, 1.64), rotation=(0, 2.3, 0)); b = bpy.context.object; b.data.materials.append(dark); ob.append(b)
    for s in (-1, 1): ob.append(rod(pref + 'leg', (0.0, s * 0.05, 0.93), (0.03, s * 0.05, 0.0), 0.012, legm, verts=6))
    return ob


def flamingo_proto():
    return proto('flamc', flamingo_parts())


def dot_proto(col=(0.95, 0.45, 0.5), size=1.0):
    return proto('dotc', [sph('dot', (0, 0, 0), (size, size * 0.5, size * 0.5), mat('dotm', col, 0.6), seg=8)])


def tree_proto(kind='round', col=(0.12, 0.3, 0.09)):
    leaf = noisy('leaf' + kind, col, (col[0] * 1.6, col[1] * 1.4, col[2] * 1.3), 2.0, 0.85); bark = mat('bark' + kind, (0.25, 0.18, 0.12), 0.9)
    if kind == 'acacia':
        ob = [rod('atr', (0, 0, 0), (0.6, 0, 4.5), 0.22, bark, verts=6), sph('acr', (0.6, 0, 5.2), (4.2, 3.6, 1.0), leaf, seg=12)]
    else:
        ob = [cyl('rtr', (0, 0, 2.0), 0.3, 4.0, bark, verts=6), sph('rcr', (0, 0, 5.6), (3.0, 3.0, 2.8), leaf, seg=12), sph('rcr2', (1.0, 0.6, 4.6), (2.0, 2.0, 1.8), leaf, seg=10)]
    return proto('tree' + kind, ob)


def house_protos(lit=False, roofs=((0.62, 0.64, 0.66), (0.45, 0.2, 0.12)), walls=((0.78, 0.6, 0.4), (0.86, 0.82, 0.74), (0.66, 0.45, 0.3))):
    out = []; win = emit('winlit', (1.0, 0.72, 0.38), 10.0) if lit else mat('windark', (0.05, 0.05, 0.06), 0.3)
    for i, (w, d, h) in enumerate(((7, 6, 3.2), (9, 6, 3.4), (6, 6, 3.0))):
        wall = mat(f'hw{i}', walls[i % len(walls)], 0.85); roof = mat(f'hr{i}', roofs[i % len(roofs)], 0.45, 0.4 if i % 2 == 0 else 0.0)
        ob = [box(f'hwall{i}', (0, 0, h / 2), (w, d, h), wall)]
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=max(w, d) * 0.78, depth=h * 0.65, location=(0, 0, h + h * 0.32), rotation=(0, 0, math.pi / 4))
        r = bpy.context.object; r.scale = (w / max(w, d), d / max(w, d), 1); r.data.materials.append(roof); ob.append(r)
        for x in (-w * 0.25, w * 0.25): ob.append(box(f'hwin{i}', (x, -d / 2 - 0.03, h * 0.5), (1.0, 0.1, 0.9), win))
        ob.append(box(f'hdoor{i}', (0, d / 2 + 0.03, h * 0.35), (1.0, 0.1, 1.9), mat('door', (0.2, 0.12, 0.08), 0.7)))
        if lit:
            ld = bpy.data.lights.new(f'hl{i}', 'POINT'); ld.energy = 900; ld.color = (1.0, 0.7, 0.4); ld.shadow_soft_size = 1.0
            lo = link(bpy.data.objects.new(f'hl{i}', ld)); lo.location = (0, -d / 2 - 2.5, h * 0.7); ob.append(lo)
        out.append(proto(f'house{i}{int(lit)}', ob))
    return out


def scatter(colls, n, area, ground, ok, seed=1, s=(0.8, 1.2), zoff=-0.2, maxtry=40000):
    rr = random.Random(seed); k = 0; t = 0; placed = []
    while k < n and t < maxtry:
        t += 1; x, y = rr.uniform(area[0], area[1]), rr.uniform(area[2], area[3]); z = gz(ground, x, y)
        if not ok(x, y, z): continue
        inst(rr.choice(colls), (x, y, z + zoff), rr.uniform(0, 6.3), rr.uniform(*s)); k += 1; placed.append((x, y, z))
    return placed


def cows(n, area, ground, ok, seed=4):
    rr = random.Random(seed); hide = [mat('cow1', (0.35, 0.2, 0.12), 0.8), mat('cow2', (0.85, 0.82, 0.75), 0.8), mat('cow3', (0.1, 0.08, 0.07), 0.8)]
    cs = []
    for i, m in enumerate(hide):
        cs.append(proto(f'cow{i}', [box('cbody', (0, 0, 1.0), (2.0, 0.7, 0.8), m, bevel=0.15), box('chead', (1.15, 0, 1.25), (0.5, 0.4, 0.45), m, bevel=0.08)] +
                        [cyl('cleg', (x, y, 0.35), 0.08, 0.7, m, verts=6) for x in (-0.7, 0.7) for y in (-0.22, 0.22)]))
    return scatter(cs, n, area, ground, ok, seed, (0.9, 1.1), 0.0)


def flyer(loc, seed, n):
    pink = mat('fypink', (0.95, 0.42, 0.48), 0.65); dark = mat('fydark', (0.04, 0.03, 0.03), 0.5)
    R = empty('flyer', loc); x, y, z = loc
    parts = [sph('fyb', (x, y, z), (0.35, 0.15, 0.15), pink, seg=12), rod('fyn', (x + 0.3, y, z + 0.05), (x + 1.2, y, z + 0.1), 0.035, pink, verts=6),
             sph('fyh', (x + 1.25, y, z + 0.1), (0.07, 0.05, 0.05), pink, seg=8), rod('fyl', (x - 0.3, y, z - 0.03), (x - 1.3, y, z - 0.08), 0.015, pink, verts=6)]
    for p in parts: p.parent = R; p.matrix_parent_inverse = R.matrix_world.inverted()
    for sd in (-1, 1):
        W = empty('wingp', (x, y + sd * 0.1, z)); W.parent = R; W.matrix_parent_inverse = R.matrix_world.inverted()
        w = box('fyw', (x, y + sd * 0.75, z), (0.42, 1.4, 0.03), pink); w.parent = W; w.matrix_parent_inverse = W.matrix_world.inverted()
        t = box('fywt', (x - 0.05, y + sd * 1.25, z), (0.3, 0.45, 0.031), dark); t.parent = W; t.matrix_parent_inverse = W.matrix_world.inverted()
        for f in range(1, n + 1, 2): kf(W, f, rot=(sd * 0.55 * math.sin(f * 0.75 + seed), 0, 0))
    return R


def bird(loc, s, m, name='bird', rz=0.0):
    """kleiner Vogel (ca. 30 cm), stehend; alle Teile mit Material m"""
    R = empty(name, loc); parts = []
    parts.append(sph('bbody', (0, 0, 0.12), (0.13, 0.065, 0.07), m, seg=18))
    parts.append(sph('bhead', (0.12, 0, 0.2), (0.045, 0.04, 0.042), m, seg=14))
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.014, depth=0.05, location=(0.175, 0, 0.195), rotation=(0, math.pi / 2 + 0.2, 0)); b = bpy.context.object; b.data.materials.append(m); parts.append(b)
    parts.append(box('btail', (-0.16, 0, 0.12), (0.12, 0.06, 0.012), m, rot=(0, -0.35, 0)))
    for sd in (-1, 1):
        parts.append(sph('bwing', (-0.02, sd * 0.055, 0.13), (0.11, 0.018, 0.05), m, seg=12))
        parts.append(rod('bleg', (0.0, sd * 0.025, 0.07), (0.01, sd * 0.03, 0.0), 0.006, m, verts=6))
    for p in parts:
        p.location = Vector(p.location) * s + Vector(loc); p.scale = Vector(p.scale) * s
        p.parent = R; p.matrix_parent_inverse = R.matrix_world.inverted()
    R.rotation_euler.z = rz
    return R


def stone_mat(name, feather, stone, t0, t1):
    """Federn → Kalkstein (Faktor wird animiert)"""
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord')
    A = n_(nd, 'ShaderNodeBsdfPrincipled'); A.inputs['Roughness'].default_value = 0.6
    fn = n_(nd, 'ShaderNodeTexNoise'); fn.inputs['Scale'].default_value = 40; lk.new(tc.outputs['Object'], fn.inputs['Vector'])
    fm = n_(nd, 'ShaderNodeMix'); fm.data_type = 'RGBA'; fm.inputs['A'].default_value = (*feather[0], 1); fm.inputs['B'].default_value = (*feather[1], 1)
    lk.new(fn.outputs['Fac'], fm.inputs['Factor']); lk.new(fm.outputs['Result'], A.inputs['Base Color'])
    B = n_(nd, 'ShaderNodeBsdfPrincipled'); B.inputs['Roughness'].default_value = 0.95
    sn = n_(nd, 'ShaderNodeTexNoise'); sn.inputs['Scale'].default_value = 90; sn.inputs['Detail'].default_value = 10; lk.new(tc.outputs['Object'], sn.inputs['Vector'])
    sm = n_(nd, 'ShaderNodeMix'); sm.data_type = 'RGBA'; sm.inputs['A'].default_value = (*stone, 1); sm.inputs['B'].default_value = (stone[0] * 0.75, stone[1] * 0.72, stone[2] * 0.68, 1)
    lk.new(sn.outputs['Fac'], sm.inputs['Factor']); lk.new(sm.outputs['Result'], B.inputs['Base Color'])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.6; bp.inputs['Distance'].default_value = 0.01; lk.new(sn.outputs['Fac'], bp.inputs['Height']); lk.new(bp.outputs['Normal'], B.inputs['Normal'])
    mx = n_(nd, 'ShaderNodeMixShader'); lk.new(A.outputs[0], mx.inputs[1]); lk.new(B.outputs[0], mx.inputs[2]); lk.new(mx.outputs[0], out.inputs['Surface'])
    # Übergang wandert von unten nach oben über den Körper (Position Z + Rauschen)
    geo = n_(nd, 'ShaderNodeNewGeometry'); pz = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], pz.inputs[0])
    ad = n_(nd, 'ShaderNodeMath'); ad.operation = 'ADD'; lk.new(pz.outputs['Z'], ad.inputs[0])
    n2 = n_(nd, 'ShaderNodeMath'); n2.operation = 'MULTIPLY'; n2.inputs[1].default_value = 0.06; lk.new(sn.outputs['Fac'], n2.inputs[0]); lk.new(n2.outputs[0], ad.inputs[1])
    th = n_(nd, 'ShaderNodeMath'); th.operation = 'LESS_THAN'; lk.new(ad.outputs[0], th.inputs[0]); lk.new(th.outputs[0], mx.inputs[0])
    lvl = th.inputs[1]
    lvl.default_value = -0.1; lvl.keyframe_insert('default_value', frame=1); lvl.keyframe_insert('default_value', frame=F_(t0))
    lvl.default_value = 0.16; lvl.keyframe_insert('default_value', frame=F_(t1))
    return m


def gas_puffs(path, n_frames, t0, t1, count=60, size=(30, 70), seed=3, col=(0.45, 0.95, 1.0), alpha=0.2, strength=1.4, flat=0.4, spread=60):
    """halbtransparente Gaswolke, die einem Pfad folgt (Puffs starten gestaffelt, wachsen, laufen bis zum Ende)"""
    rr = random.Random(seed); m = glow_mat('gas', col, strength, alpha); P = [Vector(p) for p in path]
    L = [0.0]
    for a, b in zip(P, P[1:]): L.append(L[-1] + (b - a).length)

    def at(d):
        d = max(0.0, min(L[-1], d))
        for i in range(len(P) - 1):
            if d <= L[i + 1]: return P[i].lerp(P[i + 1], (d - L[i]) / max(1e-6, L[i + 1] - L[i]))
        return P[-1]
    T = n_frames / FPS
    for i in range(count):
        o = sph('gas', P[0], (1, 1, flat), m, seg=12); o.visible_shadow = False
        ts = t0 + (t1 - t0) * i / count * rr.uniform(0.7, 1.0); s1 = rr.uniform(*size); off = Vector((rr.uniform(-spread, spread), rr.uniform(-spread, spread) * 0.4, rr.uniform(-0.2, 0.4) * s1))
        f0 = F_(ts); speed = L[-1] / max(0.5, (T - t0) * rr.uniform(0.9, 1.3))
        kf(o, 1, scale=(0.01, 0.01, 0.01)); kf(o, f0, loc=P[0], scale=(0.01, 0.01, 0.01))
        for f in range(f0 + 4, n_frames + 1, 4):
            d = speed * (f - f0) / FPS; g = min(1.0, (f - f0) / (FPS * 0.8))
            kf(o, f, loc=at(d) + off * g, scale=(s1 * g, s1 * g * 0.9, s1 * g * flat))
    return m


def fountain(loc, H, n, t0, t_rise, seed=2, night=True):
    foam = noisy('foam', (0.82, 0.86, 0.9), (0.97, 0.98, 1.0), 0.15, 0.8)
    if night:
        P = foam.node_tree.nodes['Principled BSDF']; P.inputs['Emission Color'].default_value = (0.7, 0.82, 1.0, 1); P.inputs['Emission Strength'].default_value = 0.7
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=26, radius2=7, depth=H, location=(loc[0], loc[1], loc[2] + H / 2)); c = bpy.context.object; c.data.materials.append(foam)
    for v in c.data.vertices: v.co.z += H / 2; v.co.x += noise.noise(Vector((v.co.x / 9, v.co.y / 9, v.co.z / 9))) * 8; v.co.y += noise.noise(Vector((v.co.y / 9, v.co.z / 9, 1))) * 8
    c.location.z = loc[2]
    kf(c, 1, scale=(0.4, 0.4, 0.001)); kf(c, F_(t0), scale=(0.4, 0.4, 0.001)); kf(c, F_(t0 + t_rise), scale=(1, 1, 1))
    anim(n, lambda f, u: kf(c, f, rot=(0, 0, f * 0.05)) if f > F_(t0) else None)
    plume(loc, n, t0, H * 1.15, seed, False, 0.7)
    if night:
        st_ = bpy.data.materials.get('steam')
        if st_:
            P2 = st_.node_tree.nodes['Principled BSDF']; P2.inputs['Emission Color'].default_value = (0.7, 0.82, 1.0, 1); P2.inputs['Emission Strength'].default_value = 0.45
    # Welle auf dem See
    bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=0.03, major_segments=64, minor_segments=8, location=(loc[0], loc[1], 0.5)); w = bpy.context.object
    w.data.materials.append(foam); kf(w, 1, scale=(0.01, 0.01, 0.01)); kf(w, F_(t0 + 0.2), scale=(20, 20, 40)); kf(w, n, scale=(420, 420, 60))
    return c


def section(prof, y0, y1, zb, rock_front, top_mat):
    """Querschnitts-Block aus Profil [(x, z)] in y von y0 bis y1"""
    me = bpy.data.meshes.new('section'); bm = bmesh.new()
    poly = list(prof) + [(prof[-1][0], zb), (prof[0][0], zb)]
    F = [bm.verts.new((x, y0, z)) for x, z in poly]; B = [bm.verts.new((x, y1, z)) for x, z in poly]
    bm.faces.new(F); bm.faces.new(list(reversed(B)))
    k = len(poly)
    for i in range(k): bm.faces.new((F[i], B[i], B[(i + 1) % k], F[(i + 1) % k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new('section', me))
    o.data.materials.append(rock_front); o.data.materials.append(top_mat)
    for p in o.data.polygons:
        p.material_index = 1 if p.normal.z > 0.3 else 0
    return o


def region(prof, z_top, z_bot, step=1.0):
    """Wasserfläche (x, z) zwischen Profil und z_top, unten bei z_bot abgeschnitten"""
    xs = []; x = prof[0][0]
    while x <= prof[-1][0]: xs.append(x); x += step

    def g(x):
        for (a, za), (b, zb_) in zip(prof, prof[1:]):
            if a <= x <= b: return za + (zb_ - za) * (x - a) / (b - a)
        return prof[-1][1]
    cols = [(x, max(g(x), z_bot)) for x in xs if g(x) < z_top - 0.05]
    top = [(x, z_top) for x, _ in cols]; bot = [(x, z) for x, z in reversed(cols)]
    return top + bot


def prism(name, poly, y0, y1, m):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    F = [bm.verts.new((x, y0, z)) for x, z in poly]; B = [bm.verts.new((x, y1, z)) for x, z in poly]
    bm.faces.new(F); bm.faces.new(list(reversed(B))); k = len(poly)
    for i in range(k): bm.faces.new((F[i], B[i], B[(i + 1) % k], F[(i + 1) % k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free(); o = link(bpy.data.objects.new(name, me)); o.data.materials.append(m); return o


def strata_mat():
    m = bpy.data.materials.new('strata'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.9
    tc = n_(nd, 'ShaderNodeTexCoord'); wv = n_(nd, 'ShaderNodeTexWave'); wv.bands_direction = 'Z'; wv.inputs['Scale'].default_value = 0.035; wv.inputs['Distortion'].default_value = 6
    lk.new(tc.outputs['Object'], wv.inputs['Vector'])
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.2, 0.13, 0.08, 1); cr.color_ramp.elements[1].color = (0.42, 0.3, 0.2, 1)
    lk.new(wv.outputs['Fac'], cr.inputs[0]); lk.new(cr.outputs[0], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def bubbles(region_box, n_frames, n=60, r=(0.4, 1.0), seed=5, col=(0.85, 0.75, 1.0), t0=0.0, rise=(6, 14)):
    rr = random.Random(seed); m = glow_mat('bub', col, 2.0, 0.6)
    x0, x1, y0, y1, z0, z1 = region_box
    for i in range(n):
        x, y, z = rr.uniform(x0, x1), rr.uniform(y0, y1), rr.uniform(z0, z1); s = rr.uniform(*r)
        o = sph('bub', (x, y, z), (s, s, s), m, seg=8); o.visible_shadow = False
        v = rr.uniform(*rise); ts = t0 + rr.uniform(0, 1.0)
        kf(o, 1, loc=(x, y, z), scale=(0.01, 0.01, 0.01)); kf(o, F_(ts), loc=(x, y, z), scale=(0.01, 0.01, 0.01))
        kf(o, F_(ts + 0.25), scale=(1, 1, 1)); kf(o, n_frames, loc=(x, y, min(z1, z + v * (n_frames / FPS - ts))))


def raft(loc, H=45, n=120, seed=1, s=1.0):
    """Entgasungsrohr: Floß + Fontäne"""
    grey = mat('raftg', (0.55, 0.57, 0.6), 0.5, 0.3); orange = mat('rafto', (0.9, 0.4, 0.06), 0.5); dark = mat('raftd', (0.1, 0.1, 0.11), 0.5, 0.5)
    x, y, z = loc
    box('raft', (x, y, 0.4 * s), (14 * s, 14 * s, 0.8 * s), grey)
    for dx in (-6, 6):
        for dy in (-6, 6): cyl('float', (x + dx * s, y + dy * s, 0.3 * s), 1.2 * s, 1.2 * s, orange, verts=16)
    cyl('pipe', (x, y, 3 * s), 0.9 * s, 6 * s, dark, verts=20)
    for dx in (-6.5, 6.5): rod('rail', (x + dx * s, y - 6.5 * s, 1.6 * s), (x + dx * s, y + 6.5 * s, 1.6 * s), 0.08 * s, orange, verts=6)
    jet = noisy('jet', (0.8, 0.86, 0.92), (0.97, 0.98, 1.0), 0.6, 0.6)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1.0 * s, radius2=3.5 * s, depth=H * s, location=(x, y, 6 * s + H * s / 2)); c = bpy.context.object; c.data.materials.append(jet)
    for v in c.data.vertices: v.co.x += noise.noise(Vector((v.co.x, v.co.y, v.co.z / 3))) * 0.8 * s; v.co.y += noise.noise(Vector((v.co.y, v.co.z / 3, 2))) * 0.8 * s
    rr = random.Random(seed)
    anim(n, lambda f, u: kf(c, f, scale=(1 + 0.08 * math.sin(f * 0.9), 1 + 0.08 * math.cos(f * 0.7), 1 + 0.05 * math.sin(f * 0.5)), rot=(0, 0, f * 0.1)))
    sprm = noisy('spray', (0.85, 0.9, 0.95), (1, 1, 1), 0.3, 0.8)
    for i in range(18):
        a = rr.uniform(0, 6.28); r0 = rr.uniform(2, 7) * s; h = (6 + H) * s; sp_ = sph('spray', (x, y, h), (1, 1, 1), sprm, seg=10); sp_.visible_shadow = False
        ph = rr.uniform(0, 1)
        for f in range(1, n + 1, 3):
            u = ((f / FPS) * 0.6 + ph) % 1.0; sc_ = (1.5 + 3 * u) * s
            kf(sp_, f, loc=(x + math.cos(a) * r0 * u * 2, y + math.sin(a) * r0 * u * 2, h + 4 * s - u * u * (h - 1)), scale=(sc_, sc_, sc_))
    return c


def boat(loc, rz, s=1.0):
    """Trimaran-Fischerboot (Kivu)"""
    R = empty('boat', loc); wood = mat('bwood', (0.45, 0.3, 0.18), 0.8); pole = mat('bpole', (0.6, 0.5, 0.35), 0.8)
    for dy in (-3, 0, 3): box('bh', (0, dy, 0.4), (11, 1.1, 0.9), wood, R, bevel=0.3)
    for dx in (-3, 3): box('bx', (dx, 0, 0.95), (0.3, 7.5, 0.2), wood, R)
    for sd in (-1, 1): rod('bp', (-5, sd * 0.5, 1.0), (7, sd * 3.5, 9), 0.12, pole, R, verts=6)
    R.rotation_euler.z = rz; R.scale = (s, s, s)
    return R


def pylon(loc, h=38, m=None):
    m = m or mat('pylon', (0.55, 0.57, 0.6), 0.4, 0.7); x, y, z = loc
    for sx in (-1, 1):
        for sy in (-1, 1): rod('pl', (x + sx * 4, y + sy * 4, z), (x + sx * 0.8, y + sy * 0.8, z + h), 0.35, m, verts=4)
    for zz in (h * 0.55, h * 0.85): box('parm', (x, y, z + zz), (16, 0.6, 0.6), m)
    return (x - 7.5, y, z + h * 0.85 - 0.5), (x + 7.5, y, z + h * 0.85 - 0.5)


def wire(a, b, sag, m, r=0.12, seg=6):
    a, b = Vector(a), Vector(b)
    pts = [a.lerp(b, i / seg) - Vector((0, 0, sag * 4 * (i / seg) * (1 - i / seg))) for i in range(seg + 1)]
    for p, q in zip(pts, pts[1:]): rod('wire', p, q, r, m, verts=4)


def barge(loc):
    x, y, z = loc
    hull = mat('bgh', (0.2, 0.3, 0.45), 0.5); white = mat('bgw', (0.88, 0.88, 0.86), 0.45); yel = mat('bgy', (0.9, 0.7, 0.1), 0.5); steel = mat('bgs', (0.6, 0.62, 0.65), 0.35, 0.8)
    box('bgdeck', (x, y, 1.5), (70, 34, 4), hull)
    box('bgtop', (x, y, 3.7), (70, 34, 0.4), mat('bgtopm', (0.35, 0.36, 0.38), 0.7))
    for i, dx in enumerate((-22, -10, 2)): cyl('bgtower', (x + dx, y + 6, 3.9 + 11), 2.6, 22, white, verts=24)
    for dx in (14, 24): cyl('bgtank', (x + dx, y - 6, 3.9 + 4), 4.5, 8, white, verts=24)
    box('bghouse', (x - 24, y - 9, 8), (14, 12, 8), white, bevel=0.2)
    for k in range(5): rod('bgpipe', (x - 26 + k * 10, y + 2, 4.5), (x - 26 + k * 10 + 6, y - 4, 4.5), 0.5, yel, verts=8)
    rod('bgpipeL', (x - 30, y + 1, 5), (x + 28, y + 1, 5), 0.7, steel, verts=10)
    cyl('riser', (x + 30, y + 14, -20), 1.2, 44, mat('riser', (0.15, 0.15, 0.16), 0.5, 0.5), verts=16)
    rod('flare', (x + 30, y - 12, 3.9), (x + 30, y - 12, 34), 0.8, steel, verts=8)
    return (x + 34, y, 4)


# ------------------------------------------------------------------ Höhenfunktionen
def hf_natron(x, y):
    ex, ey = x / 1700, (y - 700) / 1300; e = math.hypot(ex, ey) + nz(x, y, 600, 3) * 0.22
    z = -1.5 + sstep(0.95, 1.12, e) * 3.0 + sstep(1.1, 2.0, e) * 25 + nz(x, y, 90, 1) * 0.5
    z += sstep(2200, 2700, y + nz(x, y, 800, 2) * 300) * (330 + nz(x, y, 300, 5) * 60)
    d = math.hypot(x + 700, y - 2700); z += max(0.0, 1 - d / 780) ** 1.35 * 1050 - (max(0.0, 1 - d / 60) * 40)
    z += sstep(2300, 3600, abs(x)) * 180 * (0.6 + 0.4 * nz(x, y, 500, 7))
    return z + (nz(x, y, 25, 4) * 1.2 if e > 1.1 else 0)


def hf_nyos(x, y):
    ex, ey = x / 1000, y / 620; e = math.hypot(ex, ey) + nz(x, y, 500, 2) * 0.07
    gap = math.exp(-(x / 260) ** 2) * sstep(0.1, 0.9, y / 620)
    rim = sstep(0.97, 1.22, e) * (95 - 70 * gap) * (1 - sstep(1.3, 2.0, e))
    base = -75 * sstep(1.25, 2.4, e)
    vall = math.exp(-(x / 380) ** 2) * sstep(600, 1300, y)
    hills = (nz(x, y, 900, 3) * 0.5 + 0.6) * 210 * sstep(1.5, 3.2, e) * (1 - vall)
    det = nz(x, y, 110, 6) * 7 + nz(x, y, 35, 8) * 1.5
    z = rim + base + hills + det
    if e < 1.0: z = min(z, -6 - (1 - e) * 60)
    return z


def kivu_shore(x): return -150 + nz(x, 0, 520, 4) * 260 + nz(x, 0, 160, 9) * 60


def hf_kivu(x, y):
    s = kivu_shore(x) - y   # > 0 = Land (Süden)
    z = -14 + sstep(-50, 70, s) * 22 + sstep(0, 1600, s) * (60 + 260 * (0.55 + 0.45 * nz(x, y, 700, 2)))
    isl = max(0.0, nz(x, y, 420, 6) - 0.28) * 520 * sstep(300, 700, y) * (1 - sstep(2600, 3200, y))
    z += isl
    z += sstep(3400, 4600, y) * (280 + nz(x, y, 600, 3) * 120)
    z += nz(x, y, 90, 7) * 6 * sstep(-40, 40, s)
    return z


# ------------------------------------------------------------------ Sets
def natron_set(n, flam=True, trees=True):
    sky_world((0.86, 0.82, 0.76), (0.3, 0.48, 0.75)); sun(40, -35, 3.8, (1.0, 0.93, 0.82))
    lm = land_mat('savanna', (0.5, 0.42, 0.28), (0.36, 0.33, 0.2), (0.3, 0.27, 0.24), scale=0.002, beach=(0.88, 0.84, 0.78), beach_z=(0.0, 2.6), top=(520, 900, (0.92, 0.9, 0.86)))
    g = field('natron', 10000, 9000, 300, 270, hf_natron, lm, center=(0, 1700))
    wm = water_mat('natronw', (0.3, 0.02, 0.015), (0.62, 0.1, 0.03), rough=0.32, nscale=0.0015, crust=(0.95, 0.86, 0.82), crust_scale=0.0035, crust_amt=0.555, ripple=0.05, bump=0.05)
    plane('natronwater', 9000, 7000, 0.0, wm, center=(0, 1200))
    big_clouds(26, 6, 2.4)
    bpy.context.view_layer.update()
    if flam:
        dp = dot_proto((0.98, 0.5, 0.55), 3.2); rr = random.Random(3)
        for i in range(700):
            a = rr.uniform(-2.4, 0.4); r = rr.uniform(0.78, 0.97); x = math.cos(a) * 1700 * r; y = 700 + math.sin(a) * 1300 * r
            if gz(g, x, y) < -0.2: inst(dp, (x + rr.uniform(-40, 40), y + rr.uniform(-40, 40), 0.6), rr.uniform(0, 6.3), rr.uniform(0.8, 1.2))
    if trees:
        ac = tree_proto('acacia', (0.25, 0.32, 0.1))
        scatter([ac], 260, (-2600, 2600, -1500, 1800), g, lambda x, y, z: 2.0 < z < 30, 7, (1.6, 2.6), -0.5)
    return g


def nyos_set(n, night=False, lit=False, trees=True, village=True, cows_=True):
    if night: night_world()
    else: sky_world((0.8, 0.86, 0.92), (0.25, 0.45, 0.78)); sun(42, -30, 3.6)
    lm = land_mat('nyosland', (0.16, 0.32, 0.08), (0.28, 0.4, 0.12), (0.32, 0.28, 0.24), slope=(0.6, 0.8), scale=0.003)
    g = field('nyos', 7200, 7600, 260, 270, hf_nyos, lm, center=(0, 1000))
    wm = water_mat('nyosw', (0.02, 0.1, 0.09), (0.03, 0.14, 0.12), rough=0.04, nscale=0.004, ripple=0.06, bump=0.06)
    disc('nyoswater', 1000 * 1.1, 620 * 1.1, 0.0, wm)
    if not night: big_clouds(24, 3, 2.2)
    bpy.context.view_layer.update()
    houses = house_protos(lit)
    if village:
        scatter(houses, 60, (-420, 420, 1150, 2700), g, lambda x, y, z: -90 < z < -40, 11, (0.9, 1.3), -0.3)
        scatter(houses, 30, (-1400, 1400, -1700, -800), g, lambda x, y, z: z > 0, 12, (0.9, 1.3), -0.3)
    if trees:
        tp = tree_proto('round', (0.1, 0.26, 0.07))
        scatter([tp], 1100, (-3000, 3000, -2600, 3800), g, lambda x, y, z: z > -80 and (x / 1000) ** 2 + (y / 620) ** 2 > 1.35, 5, (1.5, 2.6), -0.6)
    if cows_ and not night:
        cows(30, (-900, 900, -1500, -800), g, lambda x, y, z: z > 0, 4)
    return g


def kivu_set(n, dusk=False, lit=False, n_houses=320, boats=True, town=None):
    if dusk: dusk_world()
    else: sky_world((0.82, 0.86, 0.9), (0.27, 0.46, 0.78)); sun(40, -40, 3.5)
    lm = land_mat('kivuland', (0.18, 0.36, 0.1), (0.3, 0.44, 0.13), (0.4, 0.3, 0.2), slope=(0.6, 0.8), scale=0.003, beach=(0.45, 0.32, 0.2), beach_z=(0.0, 3.0),
                  stripes=(0.06, (0.42, 0.42, 0.14)))
    g = field('kivu', 9000, 9000, 300, 300, hf_kivu, lm, center=(0, 1500))
    wm = water_mat('kivuw', (0.02, 0.1, 0.16), (0.03, 0.15, 0.2), rough=0.05, nscale=0.002, ripple=0.08, bump=0.08)
    plane('kivuwater', 12000, 12000, 0.0, wm, center=(0, 1500))
    big_clouds(26, 5, 2.4)
    bpy.context.view_layer.update()
    houses = house_protos(lit, roofs=((0.6, 0.62, 0.64), (0.55, 0.25, 0.12), (0.7, 0.7, 0.72)))
    hs = scatter(houses, n_houses, (-1800, 1800, -1300, 300), g, lambda x, y, z: 3 < z < 90, 21, (1.4, 2.0), -0.4)
    if town: hs = scatter(houses, town[4], town[:4], g, lambda x, y, z: 2 < z < 80, 22, (1.4, 2.0), -0.4) + hs
    tp = tree_proto('round', (0.1, 0.28, 0.07))
    scatter([tp], 700, (-2600, 2600, -1900, 3000), g, lambda x, y, z: z > 4, 6, (1.8, 3.0), -0.6)
    if boats:
        rr = random.Random(8)
        for i in range(12):
            x = rr.uniform(-900, 1100); y = kivu_shore(x) + rr.uniform(60, 600)
            if gz(g, x, y) < -2: b = boat((x, y, 0), rr.uniform(0, 6.3), 1.6); fx.wake(40, 10, (-8, 0, 0.1), 0, b)
    return g, hs


# ------------------------------------------------------------------ Shots
def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    k = shot['shot']; T = n / FPS; lens = 26; keys = None

    if k in ('l01', 'e01'):
        lab_big(1)
        ped = mat('ped', (0.12, 0.13, 0.12), 0.4, 0.3)
        CN, CY, CK = (-4.4, -1.4), (0.0, 4.6), (4.4, -1.4)
        for (x, y) in (CN, CY, CK): cyl('ped', (x, y, 0.15), 3.0, 0.3, ped, verts=48)
        # Natron: rot, Salzkruste, Flamingos, Vulkan
        cx, cy = CN
        mn = field('mininatron', 5.4, 5.4, 90, 90, lambda x, y: (0.05 + sstep(1.6, 2.4, math.hypot(x - cx, y - cy)) * 0.25 + max(0, 1 - math.hypot(x - cx + 1.0, y - cy - 1.5) / 0.9) * 1.4) * (1 if math.hypot(x - cx, y - cy) < 2.7 else -5),
                   land_mat('mnl', (0.55, 0.46, 0.3), (0.42, 0.37, 0.24), (0.35, 0.3, 0.26), scale=1.0, top=(0.9, 1.4, (0.92, 0.9, 0.86))), center=CN)
        mn.location.z = 0.3
        disc('mnw', 2.0, 1.6, 0.42, water_mat('mnwm', (0.4, 0.03, 0.02), (0.7, 0.12, 0.04), 0.3, 0.05, 1.5, 3.0, (0.95, 0.86, 0.82), 2.0, 0.55), center=(cx + 0.2, cy - 0.2), verts=48)
        fp = flamingo_proto(); rr = random.Random(2)
        for i in range(10): inst(fp, (cx + 0.2 + rr.uniform(-1.3, 1.3), cy - 0.6 + rr.uniform(-0.6, 0.5), 0.36), rr.uniform(0, 6.3), 0.24)
        # Nyos: grüner Krater
        cx2, cy2 = CY
        my = field('mininyos', 5.4, 5.4, 90, 90, lambda x, y: (0.1 + sstep(1.2, 1.7, math.hypot(x - cx2, (y - cy2) * 1.2)) * 0.9 * (1 - sstep(2.0, 2.6, math.hypot(x - cx2, y - cy2))) + nz(x, y, 0.6, 1) * 0.05) * (1 if math.hypot(x - cx2, y - cy2) < 2.7 else -5),
                   land_mat('myl', (0.16, 0.34, 0.08), (0.26, 0.42, 0.12), (0.3, 0.26, 0.22), scale=1.0), center=CY)
        my.location.z = 0.3
        disc('myw', 1.45, 1.2, 0.62, water_mat('mywm', (0.02, 0.12, 0.1), (0.04, 0.17, 0.14), 0.04, 0.05, 1.5, 3.0), center=CY, verts=48)
        hp = house_protos(False); tpm = tree_proto('round', (0.1, 0.26, 0.07))
        for i, (x, y) in enumerate(((1.6, -1.4), (1.9, -1.0), (-1.8, -1.3), (-1.5, -1.7))): inst(hp[i % 3], (cx2 + x, cy2 + y, 0.75), i * 0.7, 0.06)
        for i in range(14):
            a_ = i / 14 * 6.28; inst(tpm, (cx2 + math.cos(a_) * 2.05, cy2 + math.sin(a_) * 1.85, 1.05), a_, 0.07)
        # Kivu: Hügel + großer See + Insel
        cx3, cy3 = CK
        mk = field('minikivu', 5.4, 5.4, 90, 90, lambda x, y: (0.05 + max(0, (-(y - cy3) - 0.4 + nz(x - cx3, y, 0.8, 2) * 0.6)) * 0.8 + max(0, nz(x - cx3, y - cy3, 0.7, 5) - 0.3) * 2.2 * (y > cy3)) * (1 if math.hypot(x - cx3, y - cy3) < 2.7 else -5),
                   land_mat('mkl', (0.16, 0.36, 0.1), (0.3, 0.44, 0.13), (0.4, 0.3, 0.2), scale=1.0, stripes=(2.0, (0.42, 0.42, 0.14))), center=CK)
        mk.location.z = 0.3
        disc('mkw', 2.55, 2.55, 0.42, water_mat('mkwm', (0.02, 0.12, 0.2), (0.04, 0.18, 0.25), 0.05, 0.05, 1.5, 3.0), center=CK, verts=64)
        for i, (x, y) in enumerate(((-1.4, -1.8), (-0.8, -2.0), (1.0, -1.6), (0.3, -2.1), (-0.2, -1.5))): inst(hp[i % 3], (cx3 + x, cy3 + y, 0.62), i * 0.9, 0.05)
        stripe = bpy.data.materials.new('stripe'); nt, nd, lk = nodes(stripe); out = n_(nd, 'ShaderNodeOutputMaterial')
        P = n_(nd, 'ShaderNodeBsdfPrincipled'); tc = n_(nd, 'ShaderNodeTexCoord'); wv = n_(nd, 'ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 2.5
        lk.new(tc.outputs['Object'], wv.inputs['Vector']); st = n_(nd, 'ShaderNodeMath'); st.operation = 'GREATER_THAN'; st.inputs[1].default_value = 0.5; lk.new(wv.outputs['Fac'], st.inputs[0])
        mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.05, 0.05, 0.05, 1); mx.inputs['B'].default_value = (0.95, 0.7, 0.05, 1)
        lk.new(st.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
        signm = mat('sign', (0.95, 0.72, 0.05), 0.4)
        for i, (x, y) in enumerate((CN, CY, CK)):
            yb = y - 3.3
            bar = empty('barrier', (x, yb, 0)); box('bar', (x, yb, 0.95), (4.4, 0.15, 0.32), stripe, bar)
            for dx in (-1.9, 1.9): box('bpost', (x + dx, yb, 0.5), (0.15, 0.15, 1.0), mat('bpost', (0.15, 0.15, 0.15), 0.5), bar)
            bpy.ops.mesh.primitive_cone_add(vertices=3, radius1=0.62, depth=0.08, location=(x, yb - 0.15, 1.75), rotation=(math.pi / 2, 0, 0)); tri = bpy.context.object
            tri.data.materials.append(signm)
            ex = text3d('!', (x, yb - 0.21, 1.66), 0.62, (0.02, 0.02, 0.02), rot=(math.pi / 2, 0, 0), strength=0.0)
            for o in (tri, ex): o.parent = bar; o.matrix_parent_inverse = bar.matrix_world.inverted()
            if k == 'l01': pop(bar, F_(0.3 + i * 0.3), F_(0.6 + i * 0.3))
        if k == 'l01':
            keys = [[0, (-1.5, -22, 13.5), (0, 1.0, 0.6)], [1, (0, -18.5, 11.2), (0, 1.2, 0.6)]]; lens = 26
        else:
            for (x, y), nm in ((CN, 'NATRON'), (CY, 'NYOS'), (CK, 'KIVU')):
                text3d(nm, (x, y - 3.1, 2.75), 0.75, (1, 1, 1), rot=(math.radians(70), 0, 0), strength=2.0)
            keys = [[0, (1.5, -18.5, 11.2), (0, 1.2, 0.8)], [1, (-1, -20.5, 12.4), (0, 1.2, 0.8)]]; lens = 26
    elif k == 'l02':
        g = nyos_set(n, night=True, lit=True, cows_=False)
        moon = sph('moon', (-900, -5200, 1500), (120, 120, 120), emit('moonm', (0.9, 0.93, 1.0), 6.0), seg=24)
        gas_puffs([(0, 300, 12), (0, 700, 10), (0, 1100, -20)], n, 0.2, 2.5, 25, (60, 120), 4, (0.55, 0.85, 1.0), 0.07, 0.6, 0.35, 150)
        keys = [[0, (170, 2750, -22), (0, 1250, 20)], [1, (100, 2520, -28), (0, 1150, 20)]]; lens = 24
    elif k == 'l03':
        g = natron_set(n)
        keys = [[0, (-420, -1500, 820), (-250, 1150, 40)], [1, (-260, -1200, 640), (-300, 1250, 60)]]; lens = 24
    elif k == 'l04':
        lab_big(1)
        glass_tank((-1.4, 0, 0.3), (3.0, 2.0, 2.2), 'tank')
        red = glow_mat('redw', (0.75, 0.08, 0.04), 1.0, 0.55)
        box('redwater', (-1.4, 0, 0.3 + 0.9), (2.9, 1.9, 1.8), red)
        bubbles((-2.7, -0.1, -0.8, 0.8, 0.4, 1.95), n, 30, (0.03, 0.07), 3, (1.0, 0.75, 0.6), 0.3, (0.3, 0.7))
        # Thermometer
        gl = glow_mat('tglass', (0.75, 0.9, 1.0), 0.6, 0.12)
        cyl('ttube', (1.5, 0, 2.0), 0.2, 3.4, gl, verts=24); sph('tbulb', (1.5, 0, 0.35), (0.34, 0.34, 0.34), emit('tred', (1.0, 0.12, 0.05), 3.0), seg=20)
        liq = cyl('tliq', (1.5, 0, 0.5), 0.11, 1.0, emit('tred2', (1.0, 0.12, 0.05), 3.0), verts=16)
        for v in liq.data.vertices: v.co.z += 0.5
        kf(liq, 1, scale=(1, 1, 0.3)); kf(liq, F_(0.4), scale=(1, 1, 0.3)); kf(liq, F_(2.0), scale=(1, 1, 2.8))
        for i in range(9): box('ttick', (1.26, -0.05, 0.9 + i * 0.33), (0.16, 0.03, 0.03), emit('tt', (1, 1, 1), 2.0))
        t60 = text3d('60 °C', (1.95, -0.1, 3.3), 0.5, YEL, align='LEFT', rot=(math.pi / 2, 0, 0), strength=3.0); pop(t60, F_(1.8), F_(2.1))
        # pH-Skala
        cols = [(0.85, 0.08, 0.05), (0.9, 0.3, 0.05), (0.95, 0.6, 0.05), (0.95, 0.85, 0.1), (0.7, 0.85, 0.1), (0.35, 0.8, 0.15), (0.15, 0.7, 0.2),
                (0.1, 0.65, 0.4), (0.1, 0.6, 0.6), (0.1, 0.45, 0.75), (0.15, 0.3, 0.8), (0.25, 0.2, 0.8), (0.4, 0.15, 0.75), (0.5, 0.1, 0.65), (0.55, 0.08, 0.5)]
        X = lambda ph: -3.0 + ph * 6.0 / 14
        Z0 = 1.4
        box('phback', (0, 2.75, 3.0 + Z0), (6.9, 0.12, 1.7), mat('phbk', (0.06, 0.065, 0.07), 0.5))
        for st_ in (-3.0, 3.0): rod('phpost', (st_, 2.8, 0), (st_, 2.8, 2.2 + Z0), 0.05, mat('phpm', (0.3, 0.3, 0.32), 0.4, 0.7))
        for i, c in enumerate(cols): box('ph', (X(i * 14 / 14), 2.6, 3.25 + Z0), (6.0 / 14 * 0.94, 0.2, 0.42), emit(f'ph{i}', c, 1.6))
        for v in (0, 7, 14): text3d(str(v), (X(v), 2.55, 2.72 + Z0), 0.32, (1, 1, 1), rot=(math.pi / 2, 0, 0), strength=2.0)
        am = text3d('AMMONIA', (X(11.6), 2.55, 2.4 + Z0), 0.24, (0.8, 0.85, 0.9), rot=(math.pi / 2, 0, 0), strength=1.6)
        ptr = empty('ptr', (X(7), 2.6, 3.9 + Z0))
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=0.22, depth=0.42, location=(X(7), 2.6, 3.75 + Z0), rotation=(math.pi, 0, 0)); cn = bpy.context.object; cn.data.materials.append(emit('ptrm', YEL, 3.0))
        tp = text3d('PH 10.5', (X(7), 2.6, 4.3 + Z0), 0.45, YEL, rot=(math.pi / 2, 0, 0), strength=3.0)
        for o in (cn, tp): o.parent = ptr; o.matrix_parent_inverse = ptr.matrix_world.inverted()
        kf(ptr, 1, loc=(X(7), 2.6, 3.9 + Z0)); kf(ptr, F_(2.3), loc=(X(7), 2.6, 3.9 + Z0)); kf(ptr, F_(3.4), loc=(X(10.5), 2.6, 3.9 + Z0))
        pop(ptr, F_(2.0), F_(2.3))
        keys = [[0, (-0.7, -11.2, 4.8), (0, 0.8, 2.9)], [1, (0.6, -9.8, 4.4), (0, 0.9, 2.9)]]; lens = 30
    elif k == 'l05':
        sky_world((0.86, 0.82, 0.76), (0.3, 0.48, 0.75)); sun(30, -50, 4.0, (1.0, 0.92, 0.8))
        crust = bpy.data.materials.new('crust'); nt, nd, lk = nodes(crust); out = n_(nd, 'ShaderNodeOutputMaterial')
        P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.85; tc = n_(nd, 'ShaderNodeTexCoord')
        vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.feature = 'DISTANCE_TO_EDGE'; vo.inputs['Scale'].default_value = 7; lk.new(tc.outputs['Object'], vo.inputs['Vector'])
        mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.0; mr.inputs['From Max'].default_value = 0.05; lk.new(vo.outputs['Distance'], mr.inputs['Value'])
        nn = n_(nd, 'ShaderNodeTexNoise'); nn.inputs['Scale'].default_value = 3; lk.new(tc.outputs['Object'], nn.inputs['Vector'])
        cm = n_(nd, 'ShaderNodeMix'); cm.data_type = 'RGBA'; cm.inputs['A'].default_value = (0.92, 0.86, 0.8, 1); cm.inputs['B'].default_value = (0.98, 0.78, 0.72, 1); lk.new(nn.outputs['Fac'], cm.inputs['Factor'])
        lm_ = n_(nd, 'ShaderNodeMix'); lm_.data_type = 'RGBA'; lm_.inputs['A'].default_value = (0.45, 0.2, 0.15, 1); lk.new(cm.outputs['Result'], lm_.inputs['B']); lk.new(mr.outputs[0], lm_.inputs['Factor'])
        lk.new(lm_.outputs['Result'], P.inputs['Base Color'])
        bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.4; bp.inputs['Distance'].default_value = 0.01; lk.new(mr.outputs[0], bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
        lk.new(P.outputs[0], out.inputs['Surface'])
        field('crust', 14, 14, 140, 140, lambda x, y: (0.015 + nz(x, y, 0.5, 2) * 0.02) - sstep(1.4, 2.4, y + nz(x, y, 1.2, 3) * 0.6) * 0.12, crust, center=(0, 5))
        plane('redlake', 3000, 3000, -0.04, water_mat('l5w', (0.3, 0.02, 0.015), (0.62, 0.1, 0.03), 0.35, 0.05, 0.2, 2.0, (0.95, 0.86, 0.82), 0.05, 0.56), center=(0, 1500))
        field('far', 3000, 600, 120, 30, lambda x, y: sstep(900, 1100, y) * 50 + max(0, 1 - math.hypot(x + 450, y - 1300) / 380) ** 1.3 * 170 + nz(x, y, 120, 2) * 8,
              fx.haze_mat('farm', (0.5, 0.4, 0.28), (0.8, 0.78, 0.76), 0.55), center=(0, 1300))
        sm = stone_mat('stone', ((0.32, 0.2, 0.12), (0.55, 0.4, 0.28)), (0.95, 0.92, 0.88), 0.7, 3.2)
        bird((0, 0, 0.02), 1.0, sm, 'bird1', rz=0.5)
        bird((-0.55, 0.75, 0.0), 1.0, stone_mat('stone2', ((0.9, 0.88, 0.85), (0.9, 0.88, 0.85)), (0.92, 0.89, 0.85), 0.0, 0.01), 'bird2', rz=-0.7)
        rr = random.Random(4); cm2 = mat('cryst', (0.97, 0.95, 0.93), 0.3)
        for i in range(30):
            x, y = rr.uniform(-0.35, 0.35), rr.uniform(-0.05, 0.45); s = rr.uniform(0.006, 0.018)
            c = box('cryst', (x, y, 0.02 + s / 2), (s, s, s), cm2, rot=(rr.uniform(0, 1), rr.uniform(0, 1), rr.uniform(0, 1))); t = rr.uniform(0.8, 3.0); pop(c, F_(t), F_(t + 0.3))
        keys = [[0, (0.34, -0.82, 0.24), (0, 0.08, 0.12)], [1, (0.02, -0.64, 0.19), (-0.04, 0.1, 0.13)]]; lens = 40
    elif k == 'l06':
        sky_world((0.86, 0.82, 0.76), (0.3, 0.48, 0.75)); sun(38, -40, 3.8, (1.0, 0.93, 0.82))
        plane('shallow', 4000, 4000, 0.0, water_mat('l6w', (0.5, 0.08, 0.04), (0.72, 0.2, 0.07), 0.08, 0.1, 0.05, 0.8, (0.93, 0.82, 0.78), 0.02, 0.62), center=(0, 1500))
        mud = land_mat('mud', (0.32, 0.22, 0.15), (0.42, 0.3, 0.2), (0.3, 0.22, 0.16), scale=0.3)
        rr = random.Random(6)
        field('mudflats', 120, 120, 160, 160, lambda x, y: -0.3 + (max(-0.3, nz(x, y, 14, 4) * 1.2 - 0.25) + 0.3) * sstep(6, 14, y) + nz(x, y, 2, 1) * 0.05, mud, center=(0, 40))
        mf = bpy.data.objects['mudflats']; bpy.context.view_layer.update(); k_ = 0
        for i in range(400):
            x, y = rr.uniform(-25, 25), rr.uniform(5, 60); z = gz(mf, x, y)
            if z < 0.08 or k_ > 70: continue
            k_ += 1; bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.45, radius2=0.25, depth=0.35, location=(x, y, z + 0.12)); bpy.context.object.data.materials.append(mud)
        field('far6', 4000, 900, 120, 40, lambda x, y: sstep(1500, 1800, y) * 140 + max(0, 1 - math.hypot(x + 500, y - 1700) / 520) ** 1.3 * 420 + nz(x, y, 160, 2) * 12,
              fx.haze_mat('far6m', (0.55, 0.46, 0.32), (0.85, 0.82, 0.78), 0.9), center=(0, 1800))
        fp = flamingo_proto(); walkers = []
        for i in range(300):
            y = rr.uniform(-2, 45) ** 1.0; x = rr.uniform(-6 - y * 0.6, 8 + y * 0.6)
            if math.hypot(x + 5, y + 10) < 9: continue
            o = inst(fp, (x, y, -0.2), rr.uniform(0, 6.3), rr.uniform(0.85, 1.1))
            if i % 5 == 0: walkers.append(o)
        for i, o in enumerate(walkers):
            p0 = Vector(o.location); d = Vector((math.cos(o.rotation_euler.z), math.sin(o.rotation_euler.z), 0)) * 0.35
            kf(o, 1, loc=p0); kf(o, n, loc=p0 + d * T)
        # fliegende Flamingos
        for i in range(7):
            y0 = rr.uniform(10, 24); z0 = rr.uniform(4.5, 8); x0 = rr.uniform(-24, -10)
            R = flyer((x0, y0, z0), i, n)
            kf(R, 1, loc=(x0, y0, z0)); kf(R, n, loc=(x0 + 6 * T, y0 + 1.0 * T, z0 + 0.4 * T))
        keys = [[0, (-6, -11, 1.9), (2, 7, 1.4)], [1, (-2.5, -9.5, 1.7), (3, 8, 1.4)]]; lens = 32
    elif k == 'l07':
        g = nyos_set(n)
        fx.gulls(6, (-120, -900, 160), 80, n)
        keys = [[0, (330, -1250, 400), (0, 350, -30)], [1, (180, -1080, 350), (0, 380, -30)]]; lens = 26
    elif k == 'l08':
        lab_big(10, -85)
        prof = [(-190, -24), (-150, -14), (-125, 26), (-108, 20), (-100, 0), (-85, -18), (-60, -40), (-30, -56), (0, -62.4), (30, -57), (60, -42), (85, -20), (100, 0),
                (108, 14), (118, 10), (140, -14), (190, -30)]
        section(prof, -55, 55, -85, strata_mat(), land_mat('sectop', (0.16, 0.34, 0.08), (0.26, 0.42, 0.12), (0.3, 0.26, 0.22), scale=0.05))
        top = glow_mat('wtop', (0.25, 0.6, 0.9), 0.9, 0.22); deep = glow_mat('wdeep', (0.55, 0.25, 1.0), 1.3, 0.55)
        prism('wtop', region(prof, 0, -22), -54.8, 54.8, top); prism('wdeep', region(prof, -22, -70), -54.8, 54.8, deep)
        kf_deep = bpy.data.objects['wdeep']
        bubbles((-55, 55, -50, 50, -58, -24), n, 90, (0.5, 1.2), 7, (0.85, 0.75, 1.0), 0.6, (1.0, 3.0))
        measure((0, -60, 0), (0, -60, -62.4), '208 M', n, 0.6, 1.0, YEL, size=14, thick=0.9, label_off=(-30, -2, 0))
        co = text3d('CO2', (34, -58, -44), 16, (0.9, 0.8, 1.0), strength=2.5); pop(co, F_(1.6), F_(2.0))
        tp = tree_proto('round', (0.1, 0.26, 0.07)); rr = random.Random(3)
        for i in range(40):
            x = rr.choice((rr.uniform(-185, -102), rr.uniform(102, 185))); y = rr.uniform(-50, 50)
            gzv = next(za + (zb_ - za) * (x - a) / (b - a) for (a, za), (b, zb_) in zip(prof, prof[1:]) if a <= x <= b)
            inst(tp, (x, y, gzv), rr.uniform(0, 6), rr.uniform(0.3, 0.45))
        keys = [[0, (-235, -290, 55), (10, 0, -22)], [1, (-170, -265, 38), (12, 0, -26)]]; lens = 28
    elif k == 'l09':
        g = nyos_set(n, night=True, lit=True, trees=True)
        bpy.data.objects['moonlight'].data.energy = 2.2
        fountain((0, 0, 0), 100, n, 0.5, 1.5)
        cam0 = (-270, -430, 115)
        measure((150, 0, 0), (150, 0, 100), '100 M', n, 1.8, 0.8, YEL, size=26, face_rot=face((150, 0, 50), cam0), thick=2.0, label_off=(0, 0, 66))
        keys = [[0, cam0, (0, 0, 55)], [1, (-200, -340, 100), (0, 0, 60)]]; lens = 26
    elif k == 'l10':
        g = nyos_set(n, night=True, lit=True)
        bpy.data.objects['moonlight'].data.energy = 2.0
        path = [(0, 500, 30), (0, 900, -10), (20, 1300, -45), (-20, 1800, -60), (10, 2400, -70), (0, 3000, -75)]
        gas_puffs(path, n, 0.0, 3.5, 90, (50, 110), 3, (0.45, 0.95, 1.0), 0.09, 0.8, 0.35, 160)
        for i, (p, q) in enumerate(((path[1], path[2]), (path[2], path[3]), (path[3], path[4]))):
            a = arrow(Vector(p) + Vector((0, 0, 70)), Vector(q) + Vector((0, 0, 70)), YEL, 6, 'gasarrow', 3.0); pop(a, F_(0.4 + i * 0.5), F_(0.8 + i * 0.5))
        cam0 = (-330, 250, 360)
        co = text3d('CO2', (60, 1250, 120), 90, YEL, rot=face((60, 1250, 120), cam0), strength=3.0); pop(co, F_(1.0), F_(1.4))
        keys = [[0, cam0, (0, 1700, -60)], [1, (-260, 520, 300), (0, 2000, -70)]]; lens = 26
    elif k == 'l11':
        lab_big(1)
        tile = field('maptile', 22, 22, 160, 160, lambda x, y: 0.25 + (nz(x, y, 3.5, 2) * 0.5 + 0.5) * 0.9 * sstep(0.9, 2.5, math.hypot(x, y))
                     + max(0, 1 - math.hypot(x, y) / 1.2) * 0.6 - max(0, 1 - math.hypot(x / 0.5, y / 0.32)) * 0.6,
                     land_mat('tilem', (0.18, 0.34, 0.1), (0.3, 0.42, 0.14), (0.35, 0.3, 0.25), slope=(0.85, 0.95), scale=0.5))
        box('tileb', (0, 0, 0.0), (22, 22, 0.4), mat('tileside', (0.25, 0.2, 0.15), 0.8))
        disc('mapw', 0.42, 0.27, 0.55, water_mat('mapwm', (0.05, 0.25, 0.4), (0.08, 0.32, 0.45), 0.05, 0.02, 3, 10), verts=48)
        lake_lbl = text3d('NYOS', (0, -0.9, 1.5), 0.7, (1, 1, 1), rot=(math.radians(55), 0, 0), strength=2.5)
        bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=0.012, major_segments=96, minor_segments=8, location=(0, 0, 1.3)); ring = bpy.context.object
        ring.data.materials.append(emit('ringm', YEL, 4.0)); ring.scale = (1, 1, 6)
        t0, t1 = 0.5, 3.2; kf(ring, 1, scale=(0.4, 0.4, 6)); kf(ring, F_(t0), scale=(0.4, 0.4, 6)); kf(ring, F_(t1), scale=(10, 10, 6))
        gas = disc('gasdisc', 1, 1, 0.7, glow_mat('gasd', (0.45, 0.95, 1.0), 0.8, 0.18), verts=64)
        kf(gas, 1, scale=(0.4, 0.4, 1)); kf(gas, F_(t0), scale=(0.4, 0.4, 1)); kf(gas, F_(t1), scale=(10, 10, 1))
        rr = random.Random(9); white = mat('pinw', (0.95, 0.95, 0.95), 0.4); redm = emit('pinr', (1.0, 0.1, 0.06), 3.0)
        for i in range(11):
            a = rr.uniform(0, 6.28); r = rr.uniform(1.6, 9.4) if i else 2.2; x, y = math.cos(a) * r, math.sin(a) * r
            if i == 0: x, y = 0.3, 2.2
            pw = empty('pinw', (x, y, 0)); rod('pinstick', (x, y, 0.4), (x, y, 1.4), 0.04, white, pw); sph('pinhead', (x, y, 1.5), (0.2, 0.2, 0.2), white, pw, seg=12)
            pr = sph('pinred', (x, y, 1.5), (0.26, 0.26, 0.26), redm, seg=12)
            tr_ = t0 + (r - 0.4) / 9.6 * (t1 - t0); pop(pr, F_(tr_), F_(tr_ + 0.15))
        measure((0, 0, 1.25), (10, 0, 1.25), '25 KM', n, 3.2, 0.6, YEL, size=1.5, face_rot=(math.radians(60), 0, 0), thick=0.06, label_off=(0, -0.2, 0.9))
        keys = [[0, (-5, -24, 19), (0, 0.5, 0)], [1, (-1.5, -21, 17), (0, 0.5, 0)]]; lens = 30
    elif k == 'l12':
        g = nyos_set(n, cows_=False)
        raft((0, -120, 0), 45, n, 1); raft((320, 160, 0), 38, n, 2, 0.8); raft((-300, 220, 0), 40, n, 3, 0.8)
        a = arrow((22, -120, 8), (22, -120, 40), YEL, 1.5, 'uparrow', 3.0); pop(a, F_(0.8), F_(1.2))
        cam0 = (-100, -235, 32)
        co = text3d('CO2', (30, -120, 47), 7, YEL, rot=face((30, -120, 47), cam0), strength=3.0); pop(co, F_(1.0), F_(1.4))
        keys = [[0, cam0, (0, -110, 24)], [1, (50, -245, 28), (0, -110, 24)]]; lens = 28
    elif k == 'l13':
        g, hs = kivu_set(n)
        fx.gulls(6, (0, -200, 90), 60, n)
        keys = [[0, (-500, -1150, 420), (250, 900, -20)], [1, (-330, -900, 340), (300, 1000, -20)]]; lens = 26
    elif k == 'l14':
        lab_big(20)
        nyw = glow_mat('nyw', (0.25, 0.7, 1.0), 2.0, 0.9)
        disc('nyosd', 1.0, 0.6, 0.05, nyw, verts=48)
        tn = text3d('NYOS', (0, -1.3, 0.6), 0.5, (1, 1, 1), rot=(math.radians(60), 0, 0), strength=2.5)
        rr = random.Random(3); pts = []
        for i in range(120):
            a = i / 120 * 2 * math.pi; ry = 44.5; rx = 17 + 5 * math.sin(a * 3 + 1) + 6 * nz(math.cos(a) * 2, math.sin(a) * 2, 0.5, 2) + 2.5 * math.sin(a * 11)
            pts.append((30 + math.cos(a) * rx, 52 + math.sin(a) * ry * (1 + 0.04 * math.sin(a * 7))))
        me = bpy.data.meshes.new('kivud'); bm = bmesh.new(); vs = [bm.verts.new((x, y, 0.05)) for x, y in pts]; bm.faces.new(vs); bm.to_mesh(me); bm.free()
        kd = link(bpy.data.objects.new('kivud', me)); kd.data.materials.append(glow_mat('kvw', (0.2, 0.55, 1.0), 1.6, 0.85))
        for p, q in zip(pts, pts[1:] + pts[:1]): rod('kvedge', (p[0], p[1], 0.1), (q[0], q[1], 0.1), 0.25, emit('kve', (1, 1, 1), 2.0), verts=4)
        tk = text3d('KIVU', (30, 52, 4), 12, (1, 1, 1), rot=(math.radians(50), 0, 0), strength=2.0); pop(tk, F_(1.0), F_(1.5))
        keys = [[0, (-1.5, -6.5, 4.5), (0, 0, 0)], [0.3, (-4, -16, 12), (3, 6, 0)], [1, (-18, -50, 74), (24, 44, 0)]]; lens = 30
    elif k == 'l15':
        lab_big(10, -105)
        prof = [(-200, -20), (-160, 30), (-130, 22), (-110, 0), (-90, -40), (-50, -75), (0, -90), (60, -86), (100, -50), (115, 0), (135, 26), (170, 34), (200, 10)]
        section(prof, -55, 55, -105, strata_mat(), land_mat('sectop2', (0.18, 0.36, 0.1), (0.3, 0.44, 0.13), (0.4, 0.3, 0.2), scale=0.05, stripes=(0.15, (0.42, 0.42, 0.14))))
        prism('ktop', region(prof, 0, -15), -54.8, 54.8, glow_mat('ktopm', (0.25, 0.6, 0.9), 0.9, 0.22))
        prism('kdeep', region(prof, -15, -110), -54.8, 54.8, glow_mat('kdeepm', (0.95, 0.45, 0.85), 1.2, 0.5))
        bubbles((-80, 90, -50, 50, -85, -18), n, 120, (0.5, 1.3), 9, (1.0, 0.8, 0.95), 0.4, (1.0, 3.0))
        t1 = text3d('CH4', (-22, -58, -50), 20, YEL, strength=3.0); pop(t1, F_(0.8), F_(1.2))
        t2 = text3d('+ CO2', (48, -58, -50), 14, (0.95, 0.85, 1.0), strength=2.5); pop(t2, F_(1.4), F_(1.8))
        hp = house_protos(False); rr = random.Random(5)
        for i in range(70):
            x = rr.choice((rr.uniform(-195, -115), rr.uniform(118, 195))); y = rr.uniform(-50, 50)
            gzv = next(za + (zb_ - za) * (x - a) / (b - a) for (a, za), (b, zb_) in zip(prof, prof[1:]) if a <= x <= b)
            inst(hp[i % 3], (x, y, gzv - 0.2), rr.uniform(0, 6), 0.55)
        for i in range(5): boat((rr.uniform(-70, 80), rr.uniform(-40, 40), 0.2), rr.uniform(0, 6), 0.45)
        keys = [[0, (210, -250, 40), (-5, 0, -35)], [1, (150, -225, 28), (-5, 0, -38)]]; lens = 28
    elif k == 'l16':
        g, hs = kivu_set(n, dusk=True, lit=True, n_houses=200, town=(-500, 600, -520, -90, 420))
        sl = emit('stl', (1.0, 0.75, 0.4), 30.0); rr = random.Random(2)
        for (x, y, z) in hs[:160]: sph('stlamp', (x + rr.uniform(-12, 12), y + rr.uniform(-12, 12), z + 7), (0.6, 0.6, 0.6), sl, seg=6)
        keys = [[0, (-560, -420, 75), (300, -150, 5)], [1, (-430, -470, 68), (420, -200, 5)]]; lens = 26
    elif k == 'l17':
        g, hs = kivu_set(n, n_houses=360, boats=False)
        boat((150, 520, 0), 0.4, 1.6); boat((620, 300, 0), 2.0, 1.6)
        bx = (300, 380); end = barge((bx[0], bx[1], 0))
        shore = (560, kivu_shore(560) - 60); sz = gz(g, *shore)
        box('plant', (shore[0], shore[1], sz + 8), (40, 26, 16), mat('plantm', (0.8, 0.8, 0.78), 0.5), bevel=0.3)
        cyl('stack', (shore[0] + 12, shore[1], sz + 26), 2.0, 24, mat('stackm', (0.6, 0.6, 0.62), 0.5), verts=16)
        buoy_m = mat('buoyo', (0.95, 0.45, 0.05), 0.5)
        A = Vector(end); B = Vector((shore[0], shore[1] + 14, 0.6))
        for i in range(14): p = A.lerp(B, i / 13); sph('pbuoy', (p.x, p.y, 0.6), (1.1, 1.1, 0.8), buoy_m, seg=10)
        rod('pipeline', (A.x, A.y, 0.7), (B.x, B.y, 0.7), 0.5, mat('pipeb', (0.1, 0.1, 0.1), 0.5), verts=8)
        a1 = arrow(A + Vector((0, 0, 14)), A.lerp(B, 0.6) + Vector((0, 0, 14)), YEL, 2.2, 'gasarr', 3.0); pop(a1, F_(0.5), F_(0.9))
        cam0 = (140, 660, 300)
        tg = text3d('GAS', tuple(A.lerp(B, 0.35) + Vector((0, 0, 40))), 38, YEL, rot=face(tuple(A.lerp(B, 0.3)), cam0), strength=3.0); pop(tg, F_(0.7), F_(1.1))
        pm = mat('pylon', (0.55, 0.57, 0.6), 0.4, 0.7); wm_ = mat('wirem', (0.15, 0.15, 0.15), 0.5)
        prev = None; tops = []
        for i in range(5):
            x = shore[0] - 60 - i * 110; y = shore[1] - 120 - i * 40; z = gz(g, x, y)
            L_, R_ = pylon((x, y, z), 38, pm); tops.append(Vector(R_))
            if prev:
                for a_, b_ in zip(prev, (L_, R_)): wire(a_, b_, 6, wm_, 0.15)
            prev = (L_, R_)
        a2 = arrow(tops[0] + Vector((0, 0, 14)), tops[2] + Vector((0, 0, 14)), YEL, 2.2, 'pwarr', 3.0); pop(a2, F_(2.0), F_(2.4))
        tw = text3d('POWER', tuple(tops[1] + Vector((0, 0, 48))), 38, YEL, rot=face(tuple(tops[1]), cam0), strength=3.0); pop(tw, F_(2.2), F_(2.6))
        win = bpy.data.materials.get('winlit') or emit('winlit2', (1.0, 0.72, 0.38), 10.0)
        keys = [[0, cam0, (460, -120, 0)], [1, (210, 630, 275), (500, -160, 0)]]; lens = 26
    # Kamera
    cd = bpy.data.cameras.new('cam'); cam = link(bpy.data.objects.new('cam', cd)); sc.camera = cam
    cd.lens = lens; cd.clip_start = 0.05; cd.clip_end = 30000; cd.sensor_width = 36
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
