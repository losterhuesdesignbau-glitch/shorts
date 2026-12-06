"""SAGA – Kino-Geschichten mit Block-Figuren (Roblox-ähnlich, R6-Proportionen) in Blender/Cycles, 9:16.
Look nach Lukas' Vorbild (06.12.): Ich-Erzähler, Akademie-Arena mit Säulen, Zukunfts-Stadt, große Menschenmengen,
leuchtende Effekte. Eigene Figuren/Story (keine fremden Marken).

  python saga.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b]     (über ad-render auf GitHub)
  python saga.py lookdev <out.png> [set]
Animation, Gesichter, Kamera und Licht kommen aus engine/town (gleiche Shot-Felder: actors, cam, time …).
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'town')); sys.path.insert(0, str(HERE.parent / 'afterdark'))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import scene as S  # noqa: E402
import town as T  # noqa: E402

FPS = 30
SKINS = [(0.45, 0.28, 0.17), (0.62, 0.42, 0.28), (0.78, 0.58, 0.42), (0.35, 0.21, 0.13), (0.86, 0.69, 0.55)]
HAIRS = [(0.03, 0.025, 0.02), (0.12, 0.07, 0.04), (0.25, 0.15, 0.07), (0.02, 0.02, 0.02)]
UNIFORM = [(0.9, 0.86, 0.76), (0.86, 0.82, 0.72), (0.05, 0.06, 0.1)]
_M = {}


def mat(name, col, rough=0.55, **kw):
    key = (name, tuple(round(c, 3) for c in col), rough, tuple(sorted(kw.items())))
    if key not in _M: _M[key] = T.pmat(name, col, rough, **kw)
    return _M[key]


_MESH = {}


def _mesh(kind, size=(1, 1, 1), bevel=0.0):
    """Gecachte Meshes (schnell auch bei 100+ Figuren): 'box' mit Kantenfase, 'sphere'."""
    import bmesh
    key = (kind, tuple(round(v, 4) for v in size), round(bevel, 4))
    if key in _MESH: return _MESH[key]
    bm = bmesh.new()
    if kind == 'box':
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts: v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        if bevel > 0:
            bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bevel, segments=2, affect='EDGES', profile=0.5)
    else:
        bmesh.ops.create_uvsphere(bm, u_segments=size[0], v_segments=size[1], radius=1.0)
        for f in bm.faces: f.smooth = True
    me = bpy.data.meshes.new(kind); bm.to_mesh(me); bm.free()
    if kind == 'box' and bevel > 0:
        for p_ in me.polygons: p_.use_smooth = False
    me.materials.append(None)
    _MESH[key] = me
    return me


def _obj(me, name, m, loc, parent=None, scale=None):
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o); o.location = loc
    if scale: o.scale = scale
    if m is not None:
        o.material_slots[0].link = 'OBJECT'; o.material_slots[0].material = m
    if parent: o.parent = parent
    return o


def ubox(loc, half, m, name, parent=None, bevel=0.0):
    """Würfel mit Einheits-Objektkoordinaten (für die Gesichts-Projektion), Größe über scale."""
    return _obj(_mesh('box', (2, 2, 2), bevel), name, m, loc, parent, half)


def block(loc, size, m, name, parent=None, bevel=0.025):
    return _obj(_mesh('box', size, min(bevel, min(size) * 0.45)), name, m, loc, parent)


def fsphere(loc, scale, m, name, parent=None, seg=(16, 8)):
    return _obj(_mesh('sphere', seg), name, m, loc, parent, scale)


# ---------------------------------------------------------------- Block-Figur (R6)
def character(cid, cfg):
    """Gelenke wie town.character (root, hip, chest, neck, armL/R, elbowL/R, legL/R, kneeL/R, mat), damit
    town.animate_actor (Gesten, Laufen, Blinzeln, Mund) direkt funktioniert. Ellbogen/Knie sind ohne Geometrie
    (Block-Arme bleiben gerade wie bei R6)."""
    k = cfg.get('scale', 1.0)
    root = T.empty(cid); root.scale = (k, k, k)
    hip = T.empty(cid + '_hip', (0, 0, 0.56), root)
    chest = T.empty(cid + '_chest', (0, 0, 0.0), hip)
    skin = tuple(cfg.get('skin', SKINS[0])); shirt = tuple(cfg.get('shirt', UNIFORM[0])); pants = tuple(cfg.get('pants', (0.07, 0.07, 0.09)))
    ms, mp, mk = mat('shirt', shirt, 0.7), mat('pants', pants, 0.7), mat('skin', skin, 0.5)
    block((0, 0, 0.28), (0.5, 0.26, 0.56), ms, cid + '_torso', chest)
    if cfg.get('sash', True):
        sm = mat('sash', tuple(cfg.get('sash_col', (0.42, 0.24, 0.1))), 0.6)
        s_ = block((0, -0.135, 0.3), (0.09, 0.02, 0.72), sm, cid + '_sash', chest, 0.0); s_.rotation_euler.y = math.radians(38)
        s2 = block((0, 0.135, 0.3), (0.09, 0.02, 0.72), sm, cid + '_sash2', chest, 0.0); s2.rotation_euler.y = math.radians(-38)
    if cfg.get('belt', True):
        block((0, 0, 0.035), (0.52, 0.28, 0.07), mat('belt', (0.05, 0.04, 0.035), 0.4), cid + '_belt', chest, 0.0)
    if cfg.get('robe'):   # langer Umhang/Tunika bis zu den Knien
        r = block((0, 0.02, -0.12), (0.54, 0.3, 0.3), mat('robe', tuple(cfg['robe']), 0.75), cid + '_robe', chest)
    neck = T.empty(cid + '_neck', (0, 0, 0.56), chest)
    hk = ('head', skin, cfg.get('glasses_tag', ''))
    if cfg.get('shared_head') and hk in _M: hm = _M[hk]
    else:
        hm = T.head_mat(cid + '_head', skin, cfg.get('glasses_tag', ''))
        if cfg.get('shared_head'): _M[hk] = hm
    head = ubox((0, 0, 0.17), (0.17, 0.16, 0.16), hm, cid + '_headmesh', neck, bevel=0.22)
    hair = cfg.get('hair', 'short')
    if hair:
        hc = mat('hair', tuple(cfg.get('hair_col', HAIRS[0])), 0.85)
        block((0, 0.02, 0.33), (0.36, 0.35, 0.05), hc, cid + '_hairtop', neck, 0.015)
        block((0, 0.16, 0.2), (0.36, 0.05, 0.28), hc, cid + '_hairback', neck, 0.015)
        for sx in (-1, 1): block((sx * 0.175, 0.07, 0.26), (0.03, 0.2, 0.14), hc, cid + '_hairside', neck, 0.01)
        if hair == 'spiky':
            for i in range(5):
                sp = block((-0.14 + i * 0.07, -0.02 + 0.03 * (i % 2), 0.37), (0.06, 0.18, 0.08), hc, cid + '_spike', neck, 0.01); sp.rotation_euler.x = math.radians(-20)
        if hair == 'fringe':
            block((0.02, -0.155, 0.29), (0.3, 0.04, 0.07), hc, cid + '_fringe', neck, 0.01)
        if hair == 'long':
            block((0, 0.17, 0.02), (0.36, 0.05, 0.36), hc, cid + '_hairlong', neck, 0.015)
    J = {'root': root, 'hip': hip, 'chest': chest, 'neck': neck, 'head': head, 'mat': hm}
    arm_m = ms if cfg.get('sleeves', True) else mk
    for side, sx in (('L', 1), ('R', -1)):
        sh = T.empty(f'{cid}_arm{side}', (sx * 0.375, 0, 0.5), chest)
        block((0, 0, -0.22), (0.24, 0.24, 0.56), arm_m, f'{cid}_armm{side}', sh)
        block((0, 0, -0.475), (0.235, 0.235, 0.06), mk, f'{cid}_hand{side}', sh, 0.02)
        el = T.empty(f'{cid}_elbow{side}', (0, 0, -0.28), sh)
        hp = T.empty(f'{cid}_leg{side}', (sx * 0.125, 0, 0.0), hip)
        block((0, 0, -0.28), (0.245, 0.26, 0.56), mp, f'{cid}_legm{side}', hp)
        block((0, -0.01, -0.53), (0.25, 0.28, 0.06), mat('shoe', (0.03, 0.03, 0.03), 0.5), f'{cid}_shoe{side}', hp, 0.01)
        kn = T.empty(f'{cid}_knee{side}', (0, 0, -0.28), hp)
        J['arm' + side] = sh; J['elbow' + side] = el; J['leg' + side] = hp; J['knee' + side] = kn
    if cfg.get('wings'): J['wings'] = wings(cid, chest, cfg['wings'])
    T.rest_pose(J)
    return J


def wings(cid, chest, w):
    """Leuchtende Flügel aus Federn (Fächer), an der Brust hinten. w: size, color, glow."""
    col = tuple(w.get('color', (0.6, 0.85, 1.0))); glow = w.get('glow', 3.0)
    fm = T.pmat(cid + '_feather', col, 0.4, emit=col, emit_s=glow * 0.3)
    fm.node_tree.nodes['Principled BSDF'].inputs['Alpha'].default_value = w.get('alpha', 0.9)
    base = T.empty(cid + '_wings', (0, 0.15, 0.42), chest)
    fm2 = T.pmat(cid + '_feather2', tuple(min(1, c * 0.85 + 0.1) for c in col), 0.4, emit=col, emit_s=glow * 0.2)
    sides = {}
    for side, sx in (('L', 1), ('R', -1)):
        e = T.empty(f'{cid}_wing{side}', (sx * 0.05, 0, 0), base)
        # drei Federlagen: lange Schwungfedern, mittlere, kurze Deckfedern
        for li, (ln0, n, wd, z0, m_) in enumerate(((1.0, 10, 0.06, 0.0, fm), (0.68, 9, 0.075, 0.08, fm2), (0.4, 8, 0.085, 0.14, fm2))):
            for i in range(n):
                a = math.radians(-50 + i * (115 / (n - 1)))
                ln = ln0 * (0.75 + 0.25 * math.sin(math.pi * (i + 1) / (n + 1)))
                c = (sx * (0.12 + math.cos(a) * ln * 0.5), 0.015 * li, z0 + 0.15 + math.sin(a) * ln * 0.5)
                f = fsphere(c, (ln * 0.5, 0.01, wd), m_, f'{cid}_f', e)
                f.rotation_euler.y = -sx * a; f.visible_shadow = False
        sides[side] = e
    s = w.get('size', 1.0); base.scale = (s, s, s)
    return {'base': base, 'L': sides['L'], 'R': sides['R'], 'mat': fm, 'size': s}


def animate_wings(W, a, n):
    """grow: [t0, t1] (Anteile) wächst von 0 auf size; flap: Flügelschlag; spread: Öffnung in Grad."""
    grow = a.get('grow'); flap = a.get('flap', 0.0); s = W['size']; sp = a.get('spread', 25)
    for f in range(1, n + 2, 2):
        u = (f - 1) / max(1, n)
        k = 1.0
        if grow: k = T_ease((u - grow[0]) / max(1e-6, grow[1] - grow[0]))
        sc = max(0.001, s * k); W['base'].scale = (sc, sc, sc); T.K(W['base'], f, 'scale')
        ang = sp + flap * math.sin(f / FPS * a.get('flap_speed', 6.0))
        W['L'].rotation_euler = (0, 0, math.radians(ang)); W['R'].rotation_euler = (0, 0, math.radians(-ang))
        T.K(W['L'], f); T.K(W['R'], f)


def T_ease(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- Sets
def marble_mat(name='marble', col=(0.9, 0.88, 0.84), scale=1.5):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = 6
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (*[c * 0.88 for c in col], 1); cr.color_ramp.elements[1].color = (*col, 1)
    nt.links.new(nz.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = 0.25; P.inputs['Coat Weight'].default_value = 0.3
    return m


def window_mat(name, base, lit, density=6.0, glow=0.0):
    """Fassade mit Fensterraster (Objektkoordinaten), optional leuchtend."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep.inputs[0])
    def grid(axis, k, w):
        mu = nt.nodes.new('ShaderNodeMath'); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = k; nt.links.new(sep.outputs[axis], mu.inputs[0])
        fr = nt.nodes.new('ShaderNodeMath'); fr.operation = 'FRACT'; nt.links.new(mu.outputs[0], fr.inputs[0])
        gt = nt.nodes.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = w; nt.links.new(fr.outputs[0], gt.inputs[0])
        return gt
    hx = nt.nodes.new('ShaderNodeMath'); hx.operation = 'ADD'
    nt.links.new(sep.outputs['X'], hx.inputs[0]); nt.links.new(sep.outputs['Y'], hx.inputs[1])
    mu = nt.nodes.new('ShaderNodeMath'); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = density * 0.5; nt.links.new(hx.outputs[0], mu.inputs[0])
    fr = nt.nodes.new('ShaderNodeMath'); fr.operation = 'FRACT'; nt.links.new(mu.outputs[0], fr.inputs[0])
    gx = nt.nodes.new('ShaderNodeMath'); gx.operation = 'GREATER_THAN'; gx.inputs[1].default_value = 0.35; nt.links.new(fr.outputs[0], gx.inputs[0])
    gz = grid('Z', density * 0.55, 0.4)
    win = nt.nodes.new('ShaderNodeMath'); win.operation = 'MULTIPLY'; nt.links.new(gx.outputs[0], win.inputs[0]); nt.links.new(gz.outputs[0], win.inputs[1])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs[6].default_value = (*base, 1); mx.inputs[7].default_value = (*lit, 1)
    nt.links.new(win.outputs[0], mx.inputs['Factor']); nt.links.new(mx.outputs[2], P.inputs['Base Color'])
    rr = nt.nodes.new('ShaderNodeMapRange'); rr.inputs[3].default_value = 0.6; rr.inputs[4].default_value = 0.08
    nt.links.new(win.outputs[0], rr.inputs[0]); nt.links.new(rr.outputs[0], P.inputs['Roughness'])
    if glow:
        nt.links.new(mx.outputs[2], P.inputs['Emission Color'])
        em = nt.nodes.new('ShaderNodeMath'); em.operation = 'MULTIPLY'; em.inputs[1].default_value = glow; nt.links.new(win.outputs[0], em.inputs[0])
        nt.links.new(em.outputs[0], P.inputs['Emission Strength'])
    P.inputs['Metallic'].default_value = 0.2
    return m


def tower(x, y, w, h, rnd, M, dome=False):
    m = M['tower'][rnd.randrange(len(M['tower']))]
    block((x, y, h / 2), (w, w, h), m, 'tower', None, 0.0)
    block((x, y, h + 0.3), (w * 1.06, w * 1.06, 0.6), M['trim'], 'towercap', None, 0.0)
    if dome:
        d = T.sphere((x, y, h + 0.6), (w * 0.42, w * 0.42, w * 0.5), M['dome'], 32, 16, 'dome')
        S.cyl((x, y, h + 0.6 + w * 0.55), 0.06, 1.6, M['trim'], 8)
    elif rnd.random() < 0.5:
        block((x, y, h + 1.2 + w * 0.2), (w * 0.55, w * 0.55, 1.8 + w * 0.4), m, 'towertop', None, 0.0)
        S.cyl((x, y, h + 3.0 + w * 0.6), 0.05, 2.5, M['trim'], 6)


def skyline(rnd, M, cx=0, cy=0, r0=40, r1=140, n=70, hmin=18, hmax=95):
    for i in range(n):
        a = rnd.uniform(0, 2 * math.pi); r = rnd.uniform(r0, r1)
        tower(cx + r * math.sin(a), cy + r * math.cos(a), rnd.uniform(5, 12), rnd.uniform(hmin, hmax), rnd, M, dome=rnd.random() < 0.12)


def make_mats(night=False):
    M = {}
    M['marble'] = marble_mat()
    M['gold'] = T.pmat('gold', (0.95, 0.68, 0.25), 0.3, metal=1.0)
    M['trim'] = T.pmat('trim', (0.93, 0.9, 0.84), 0.45)
    M['dome'] = T.pmat('domem', (0.12, 0.25, 0.62), 0.25, metal=0.4)
    g = 0.0 if not night else 0.8
    M['tower'] = [window_mat('tw1', (0.86, 0.84, 0.8), (0.25, 0.32, 0.4), 0.9, g), window_mat('tw2', (0.7, 0.66, 0.6), (0.95, 0.75, 0.45), 0.7, g + 0.6),
                  window_mat('tw3', (0.92, 0.91, 0.88), (0.2, 0.27, 0.36), 1.1, g), window_mat('tw4', (0.55, 0.52, 0.5), (1.0, 0.82, 0.55), 0.8, g + 0.6)]
    return M


def academy(opt):
    """Akademie-Hof: runder Marmorboden mit Goldringen, Säulenkranz mit Gebälk, dahinter Türme und eine Kuppelhalle."""
    rnd = random.Random(opt.get('seed', 3)); M = make_mats(opt.get('night'))
    S.cube((0, 0, -0.05), (300, 300, 0.05), T.pmat('ground', (0.78, 0.76, 0.72), 0.7), 'ground')
    S.cyl((0, 0, 0.0), 16.5, 0.06, M['marble'], 96)
    for r, w in ((5.0, 0.12), (9.0, 0.1), (13.0, 0.14)):
        o = bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=w, location=(0, 0, 0.0)); o = bpy.context.object; o.scale.z = 0.25; S.assign(o, M['gold'])
    S.cyl((0, 0, 0.02), 2.2, 0.06, T.pmat('dais', (0.82, 0.8, 0.76), 0.3), 64)
    ncol = 36; R = 17.2
    for i in range(ncol):
        a = 2 * math.pi * i / ncol; x, y = R * math.sin(a), R * math.cos(a)
        S.cyl((x, y, 4.2), 0.55, 8.4, M['trim'], 24); block((x, y, 0.25), (1.5, 1.5, 0.5), M['trim'], 'base', None, 0.02)
        block((x, y, 8.6), (1.5, 1.5, 0.4), M['trim'], 'capital', None, 0.02)
    ring = bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=R + 1.0, depth=1.4, location=(0, 0, 9.5)); ring = bpy.context.object
    inner = bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=R - 1.0, depth=2.0, location=(0, 0, 9.5)); inner = bpy.context.object
    bo = ring.modifiers.new('b', 'BOOLEAN'); bo.object = inner; bo.operation = 'DIFFERENCE'
    bpy.context.view_layer.objects.active = ring; bpy.ops.object.modifier_apply(modifier='b'); bpy.data.objects.remove(inner)
    S.assign(ring, M['trim'])
    # Kuppelhalle hinter dem Hof (+Y) und Türme
    hall_y = opt.get('hall_y', 34)
    block((0, hall_y, 7), (30, 14, 14), M['trim'], 'hall', None, 0.0)
    for i in range(12): S.cyl((-13.5 + i * 2.45, hall_y - 7.6, 6.2), 0.45, 12.4, M['trim'], 20)
    block((0, hall_y - 7.6, 12.9), (30, 1.4, 1.2), M['trim'], 'arch', None, 0.0)
    T.sphere((0, hall_y, 14), (9, 9, 9), M['dome'], 64, 32, 'bigdome'); S.cyl((0, hall_y, 23.5), 0.15, 3, M['gold'], 8)
    skyline(rnd, M, 0, 0, 38, 150, opt.get('towers', 80))
    return M


def city(opt):
    """Zukunfts-Stadt von oben: dichte Türme, Plattformen, fliegende Schiffe; Akademie im Zentrum."""
    rnd = random.Random(opt.get('seed', 7)); M = academy(dict(opt, towers=0))
    skyline(rnd, M, 0, 0, 30, 220, opt.get('towers', 190), 20, 120)
    return M


SHIPS = []


def ships(shot, n):
    """Raumschiffe/Flug-Gleiter: Liste {at, to, z, size}. Gerade Linie über die Shot-Dauer."""
    hull = T.pmat('hull', (0.8, 0.82, 0.86), 0.3, metal=0.6); glow = T.pmat('engine', (0.5, 0.8, 1.0), 0.3, emit=(0.5, 0.8, 1.0), emit_s=25)
    for k, s in enumerate(shot.get('ships', [])):
        e = T.empty(f'ship{k}'); sz = s.get('size', 1.0); e.scale = (sz, sz, sz)
        b = T.sphere((0, 0, 0), (0.7, 2.6, 0.45), hull, 32, 16, 'shipb'); b.parent = e
        for sx in (-1, 1):
            w = block((sx * 1.3, 0.6, 0), (2.0, 1.2, 0.08), hull, 'wing', e, 0.02); w.rotation_euler.y = math.radians(sx * 8)
            g = T.sphere((sx * 0.4, 2.55, 0), (0.22, 0.12, 0.22), glow, 16, 8, 'eng'); g.parent = e
        a, b_ = Vector(s['at']), Vector(s['to']); d = b_ - a
        e.rotation_euler = (0, 0, math.atan2(-d.x, d.y))
        e.location = a; T.K(e, 1, 'location'); e.location = b_; T.K(e, n, 'location')
        fc = T._fcurve_of(e, 'location')


# ---------------------------------------------------------------- Effekte
def fx(shot, n, Js):
    for f in shot.get('fx', []):
        kind = f['type']
        if kind == 'beam':   # Lichtsäule von oben
            m = T.pmat('beam', (1.0, 0.95, 0.8), 0.5, emit=(1.0, 0.93, 0.75), emit_s=f.get('glow', 6))
            P = m.node_tree.nodes['Principled BSDF']; P.inputs['Alpha'].default_value = f.get('alpha', 0.25)
            o = S.cyl((f['at'][0], f['at'][1], 15), f.get('r', 1.2), 30, m, 48); o.visible_shadow = False
            t0, t1 = f.get('t', [0, 0.2])
            o.scale = (0.01, 0.01, 1); T.K(o, max(1, int(t0 * n)), 'scale'); o.scale = (1, 1, 1); T.K(o, max(2, int(t1 * n)), 'scale')
        elif kind == 'sparkles':   # kleine Funken um einen Punkt
            rnd = random.Random(3); m = T.pmat('spark', (1, 0.9, 0.6), 0.4, emit=tuple(f.get('color', (1.0, 0.85, 0.5))), emit_s=20)
            for i in range(f.get('count', 40)):
                c = Vector(f['at']) + Vector((rnd.uniform(-0.6, 0.6), rnd.uniform(-0.4, 0.4), rnd.uniform(0.2, 1.8)))
                o = T.sphere(c, (0.02, 0.02, 0.02), m, 8, 4, 'spark'); o.visible_shadow = False
                o.location = c; T.K(o, 1, 'location'); o.location = c + Vector((0, 0, rnd.uniform(0.6, 1.5))); T.K(o, n, 'location')
        elif kind == 'light':   # Punktlicht (z. B. Glühen der Flügel)
            L = bpy.data.lights.new('fxl', 'POINT'); L.energy = f.get('energy', 800); L.color = tuple(f.get('color', (0.6, 0.8, 1.0))); L.shadow_soft_size = 1.0
            o = bpy.data.objects.new('fxl', L); bpy.context.collection.objects.link(o); o.location = tuple(f['at'])
            if f.get('t'):
                t0, t1 = f['t']; e0 = L.energy
                L.energy = 0; L.keyframe_insert('energy', frame=max(1, int(t0 * n))); L.energy = e0; L.keyframe_insert('energy', frame=max(2, int(t1 * n)))
        elif kind == 'puddle':   # Pfütze am Boden
            m = T.pmat('puddle', (0.12, 0.22, 0.32), 0.03, coat=1.0)
            o = S.cyl((f['at'][0], f['at'][1], 0.012), f.get('r', 0.5), 0.01, m, 40); o.scale.y = 0.7
        elif kind == 'dust':   # Staub/Glitzer in der Luft
            rnd = random.Random(9); m = T.pmat('dust', (1, 1, 1), 0.4, emit=(1.0, 0.95, 0.85), emit_s=3)
            c0 = Vector(f.get('at', (0, 0, 2)))
            for i in range(f.get('count', 150)):
                c = c0 + Vector((rnd.uniform(-6, 6), rnd.uniform(-6, 6), rnd.uniform(-1.5, 4)))
                o = T.sphere(c, (0.012, 0.012, 0.012), m, 6, 3, 'dust'); o.visible_shadow = False


def lighting(time):
    sc = bpy.context.scene
    if time == 'day': T.world_sky(32, 150, 0.12); T.sun_light(35, -40, 3.2)
    elif time == 'golden': T.world_sky(6, 200, 0.16); T.sun_light(8, -150, 2.6, (1.0, 0.72, 0.45))
    elif time == 'dark':   # Himmel verdunkelt sich (Sturm)
        w = bpy.data.worlds.new('dark'); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes['Background']
        bg.inputs['Color'].default_value = (0.02, 0.025, 0.06, 1); bg.inputs['Strength'].default_value = 1.0
        T.sun_light(30, 160, 0.35, (0.55, 0.6, 1.0))
    elif time == 'darkening':   # vom Tag zur Dunkelheit während des Shots
        sk = T.world_sky(32, 150, 0.12); sun = T.sun_light(35, -40, 3.2)
        bg = sc.world.node_tree.nodes['Background']; n = int(sc.frame_end)
        return ('darkening', bg, sun)


def build_shot(case, shot):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS; _M.clear(); _MESH.clear()
    so = dict(case.get('setOpts', {})); so.update(shot.get('setOpts', {}))
    st = shot.get('set', 'academy')
    if st == 'city': city(so)
    else: academy(so)
    n = int(round(shot['dur'] * FPS)) + 2
    time = shot.get('time', 'day'); lt = lighting(time)
    if time == 'darkening':
        _, bg, sun = lt; t0, t1 = shot.get('dark_t', [0.1, 0.6])
        for f, s_, e_ in ((max(1, int(t0 * n)), 0.12, 3.2), (max(2, int(t1 * n)), 0.006, 0.25)):
            bg.inputs['Strength'].default_value = s_; bg.inputs['Strength'].keyframe_insert('default_value', frame=f)
            sun.data.energy = e_; sun.data.keyframe_insert('energy', frame=f)
    rnd = random.Random(hash(shot['shot']) % 9999)
    cast = case['cast']; Js = {}
    for a in shot.get('actors', []):
        cfg = dict(cast[a['id']]); cfg.update(a.get('cfg', {}))
        if a.get('wings'): cfg['wings'] = a['wings']
        J = character(a['id'] + '_' + shot['shot'], cfg); Js[a['id']] = J
        T.animate_actor(J, a, n, rnd)
        if 'wings' in J: animate_wings(J['wings'], a['wings'], n)
        extra_motion(J, a, n)
    for c in shot.get('crowds', []): crowd(c, n, shot['shot'])
    ships(shot, n); fx(shot, n, Js)
    cam = shot['cam']; co = T.camera(tuple(cam['pos']), tuple(cam['look']), cam.get('lens', 35), cam.get('fstop', 4.0))
    p2 = cam.get('pos2'); l2 = cam.get('look2', cam['look'])
    for f in range(1, n + 1):
        k = (f - 1) / max(1, n - 1); e = k * k * (3 - 2 * k) if cam.get('ease', True) else k
        pos = Vector(cam['pos']).lerp(Vector(p2 or cam['pos']), e); lk = Vector(cam['look']).lerp(Vector(l2), e)
        sh = cam.get('shake', 0.012)
        pos += Vector((sh * math.sin(f * 0.21), sh * 0.5 * math.sin(f * 0.17 + 1), sh * math.sin(f * 0.13 + 2)))
        prev = co.rotation_euler.copy() if f > 1 else None
        q = (lk - pos).to_track_quat('-Z', 'Y')
        co.location = pos; co.rotation_euler = q.to_euler('XYZ', prev) if prev else q.to_euler('XYZ'); co.data.dof.focus_distance = (lk - pos).length
        T.K(co, f, 'location'); T.K(co, f); co.data.keyframe_insert('dof.focus_distance', frame=f)
    return n


def extra_motion(J, a, n):
    """fly: [t0, t1, höhe] steigt auf; fall: [t0, t1] kippt nach vorn um (liegt dann); jump: [t0, t1, höhe] kleiner Sprung."""
    root = J['root']; z0 = a.get('z', 0.0)
    for f in range(1, n + 2):
        u = (f - 1) / max(1, n); changed = False
        if a.get('fly'):
            t0, t1, h = a['fly']; k = T_ease((u - t0) / max(1e-6, t1 - t0))
            if u >= t0: root.location.z = z0 + h * k + 0.05 * math.sin(f * 0.15) * k; changed = True
        if a.get('jump'):
            t0, t1, h = a['jump']
            if t0 <= u <= t1:
                v = (u - t0) / (t1 - t0); root.location.z = z0 + 4 * h * v * (1 - v); changed = True
        if a.get('fall'):
            t0, t1 = a['fall']; k = T_ease((u - t0) / max(1e-6, t1 - t0))
            if u >= t0:
                root.rotation_euler.x = math.radians(a.get('fall_dir', -1) * 84 * k); root.location.z = z0 + 0.14 * k; changed = True
        if changed: T.K(root, f, 'location'); T.K(root, f)


def crowd(c, n, sid):
    """Menschenmenge in Reihen: rows, cols, at (Mitte vorne), spacing, face, do (Geste), eyes, mouth, wings (Anteil mit Flügeln)."""
    rnd = random.Random(c.get('seed', 11))
    rows, cols, sp = c.get('rows', 4), c.get('cols', 8), c.get('spacing', 0.85)
    ax, ay = c['at']; face = c.get('face', 0); a = math.radians(face)
    fwd = Vector((math.sin(a), -math.cos(a))); side = Vector((math.cos(a), math.sin(a)))   # Blickrichtung / seitlich
    i = 0
    for r in range(rows):
        for q in range(cols):
            off = side * ((q - (cols - 1) / 2) * sp + rnd.uniform(-0.12, 0.12) + (sp / 2 if r % 2 else 0)) - fwd * (r * sp * 1.1 + rnd.uniform(-0.1, 0.1))
            cfg = {'skin': rnd.choice(SKINS), 'shirt': rnd.choice(c.get('shirts', UNIFORM[:2])), 'hair_col': rnd.choice(HAIRS),
                   'hair': rnd.choice(['short', 'short', 'spiky', 'fringe', 'long']), 'pants': (0.06, 0.06, 0.08), 'shared_head': True}
            if c.get('wings') and rnd.random() < c['wings']:
                cfg['wings'] = {'size': rnd.uniform(0.7, 1.1), 'color': rnd.choice([(0.55, 0.8, 1.0), (1.0, 0.75, 0.35), (0.6, 1.0, 0.7), (0.9, 0.6, 1.0)]), 'glow': 2.5}
            J = character(f'cr{sid}_{i}', cfg); i += 1
            J['root'].location = (ax + off.x, ay + off.y, 0); J['root'].rotation_euler.z = math.radians(face + rnd.uniform(-12, 12))
            do = c.get('do', 'idle')
            if isinstance(do, list): do = rnd.choice(do)
            T.gesture(J, do, 1, rnd.uniform(0, 5))
            T.set_face(J, c.get('eyes', 'neutral'), c.get('mouth', 'neutral'), 1)
            # leichtes Wippen/Kopfdrehen (wenige Keys, weich interpoliert)
            ph = rnd.uniform(0, 6)
            for f in range(1, n + 2, 12):
                J['neck'].rotation_euler = (0, 0, math.radians(c.get('head_turn', 0) + 8 * math.sin(f / FPS * 0.9 + ph))); T.K(J['neck'], f)
                if do in ('cheer', 'point', 'wave'):
                    T.gesture(J, do, f, f / FPS + ph)
            if c.get('laugh'):
                for f in range(1, n + 2, 4):
                    T.set_face(J, 'happy', 'grin' if (f // 4 + i) % 2 else 'open', f)
                    J['chest'].rotation_euler.x = math.radians(6 * abs(math.sin(f / FPS * 9 + ph))); T.K(J['chest'], f)


def render_shot(case, shot, out, f0, f1, pct, spp):
    n = build_shot(case, shot)
    T.render_setup(pct, spp, shot.get('exposure', -0.5)); sc = bpy.context.scene
    sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.4; sc.render.use_persistent_data = True
    sc.view_settings.look = 'Medium High Contrast'
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in range(f0, min(f1, n) + 1):
        sc.frame_set(f); sc.render.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range')
    a = ap.parse_args()
    case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, f1 = (map(int, a.range.split('-')) if a.range else (1, 99999))
    render_shot(case, shot, Path(a.out) / a.shot, f0, f1, a.pct, a.spp)


if __name__ == '__main__':
    main()
