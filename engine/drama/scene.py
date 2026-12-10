"""DRAMA – Episoden-Renderer: Set + Profi-Figuren (Rain/Snow, CC-BY Blender Foundation) + Mimik/Lippen/Blinzeln/Atmung.

  python scene.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,-1]
Die Falldatei enthält nach `cut.py --timing` pro Shot dur + Sprechzeilen mit Lautstärke-Hüllkurve (für die Lippen).
"""
import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rigs as R  # noqa: E402
import mocap as M  # noqa: E402

FPS = 24


# ---------------------------------------------------------------- Material-Helfer
def nodes(m):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def n_(nd, t, **kw):
    x = nd.new(t)
    for k, v in kw.items(): setattr(x, k, v)
    return x


def pmat(name, col, rough=0.5, metal=0.0, emit=None, estr=0.0, coat=0.0, sheen=0.0, trans=0.0):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = rough
    P.inputs['Metallic'].default_value = metal; P.inputs['Coat Weight'].default_value = coat; P.inputs['Sheen Weight'].default_value = sheen
    P.inputs['Transmission Weight'].default_value = trans
    if emit: P.inputs['Emission Color'].default_value = (*emit, 1); P.inputs['Emission Strength'].default_value = estr
    lk.new(P.outputs[0], out.inputs['Surface']); return m


def wood_mat():
    m = bpy.data.materials.new('wood'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.35; P.inputs['Coat Weight'].default_value = 0.3
    tc = n_(nd, 'ShaderNodeTexCoord'); mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1, 8, 1)
    lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    wv = n_(nd, 'ShaderNodeTexWave'); wv.wave_type = 'RINGS'; wv.inputs['Scale'].default_value = 2.5; wv.inputs['Distortion'].default_value = 6
    wv.inputs['Detail'].default_value = 4; lk.new(mp.outputs[0], wv.inputs['Vector'])
    br = n_(nd, 'ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 1.0; br.inputs['Mortar Size'].default_value = 0.004
    br.offset = 0.37; br.squash = 1.0; mp2 = n_(nd, 'ShaderNodeMapping'); mp2.inputs['Scale'].default_value = (4.5, 0.6, 1)
    lk.new(tc.outputs['Object'], mp2.inputs['Vector']); lk.new(mp2.outputs[0], br.inputs['Vector'])
    br.inputs['Color1'].default_value = (0.32, 0.17, 0.08, 1); br.inputs['Color2'].default_value = (0.26, 0.13, 0.06, 1)
    mx = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mx.inputs['Factor'].default_value = 0.35
    lk.new(br.outputs['Color'], mx.inputs['A']); lk.new(wv.outputs['Color'], mx.inputs['B'])
    lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface']); return m


def box(name, loc, size, mat, bevel=0.02, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); o = bpy.context.object; o.name = name
    o.scale = size; bpy.ops.object.transform_apply(scale=True)
    if bevel:
        b = o.modifiers.new('b', 'BEVEL'); b.width = bevel; b.segments = 4
    for p in o.data.polygons: p.use_smooth = True
    o.data.materials.append(mat); return o


def light(kind, loc, energy, col=(1, 1, 1), size=0.5, look=None, spot=None):
    l = bpy.data.lights.new(kind, kind); l.energy = energy; l.color = col
    if kind == 'AREA': l.size = size
    if kind == 'POINT': l.shadow_soft_size = size
    if kind == 'SPOT': l.spot_size = math.radians(spot or 45); l.spot_blend = 0.6; l.shadow_soft_size = size
    o = bpy.data.objects.new(kind, l); bpy.context.collection.objects.link(o); o.location = loc
    if look: o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


# ---------------------------------------------------------------- Set: Wohnzimmer bei Nacht, Regen draußen
def phone_screen_image(text_from, text, path='/tmp/drama_phone.png'):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 600, 1200; im = Image.new('RGB', (W, H), (12, 12, 16)); d = ImageDraw.Draw(im)
    def F(sz, bold=False):
        for p in ('/usr/share/fonts/opentype/inter/Inter-Bold.otf' if bold else '/usr/share/fonts/opentype/inter/Inter-Regular.otf',
                  '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
            if os.path.exists(p): return ImageFont.truetype(p, sz)
        return ImageFont.load_default()
    d.text((W // 2, 150), '23:47', font=F(120, True), fill=(235, 235, 240), anchor='mm')
    d.text((W // 2, 240), 'Saturday, 14 December', font=F(30), fill=(200, 200, 210), anchor='mm')
    x0, y0, x1, y1 = 30, 440, W - 30, 700
    d.rounded_rectangle((x0, y0, x1, y1), 34, fill=(48, 48, 56))
    d.rounded_rectangle((x0 + 26, y0 + 28, x0 + 76, y0 + 78), 12, fill=(52, 199, 89))
    d.text((x0 + 96, y0 + 52), 'MESSAGES', font=F(24, True), fill=(200, 200, 205), anchor='lm')
    d.text((x1 - 26, y0 + 52), 'now', font=F(24), fill=(170, 170, 178), anchor='rm')
    d.text((x0 + 26, y0 + 118), text_from, font=F(34, True), fill=(250, 250, 252), anchor='lm')
    words = text.split(); lines, cur = [], ''
    for w in words:
        if len(cur + ' ' + w) > 26: lines.append(cur); cur = w
        else: cur = (cur + ' ' + w).strip()
    lines.append(cur)
    for i, ln in enumerate(lines): d.text((x0 + 26, y0 + 170 + i * 44), ln, font=F(32), fill=(232, 232, 238), anchor='lm')
    im.save(path); return path


def set_livingroom(S):
    wood = wood_mat()
    wall = pmat('wall', (0.55, 0.42, 0.33), 0.85)
    bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0)); bpy.context.object.data.materials.append(wood)
    box('backwall', (0, 2.7, 1.4), (8, 0.1, 2.8), wall, 0)
    box('ceiling', (0, 0, 2.85), (8, 8, 0.1), pmat('ceil', (0.6, 0.55, 0.5), 0.9), 0)
    # linke Wand mit Fensteröffnung (x = −2.4)
    box('lwall_a', (-2.4, -1.5, 1.4), (0.1, 4.2, 2.8), wall, 0)
    box('lwall_b', (-2.4, 2.15, 1.4), (0.1, 1.1, 2.8), wall, 0)
    box('lwall_lo', (-2.4, 1.0, 0.45), (0.1, 1.2, 0.9), wall, 0)
    box('lwall_hi', (-2.4, 1.0, 2.5), (0.1, 1.2, 0.6), wall, 0)
    frame = pmat('frame', (0.92, 0.9, 0.86), 0.4)
    for loc, sz in (((-2.4, 1.0, 0.9), (0.16, 1.26, 0.06)), ((-2.4, 1.0, 2.2), (0.16, 1.26, 0.06)),
                    ((-2.4, 0.4, 1.55), (0.16, 0.06, 1.36)), ((-2.4, 1.6, 1.55), (0.16, 0.06, 1.36)), ((-2.4, 1.0, 1.55), (0.12, 0.04, 1.3))):
        box('wframe', loc, sz, frame, 0.005)
    # Fensterglas mit Regentropfen (Voronoi-Normalen) + laufende Rinnsale
    g = bpy.data.materials.new('glass'); nt, nd, lk = nodes(g); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Transmission Weight'].default_value = 1.0; P.inputs['Roughness'].default_value = 0.02
    P.inputs['IOR'].default_value = 1.45
    tc = n_(nd, 'ShaderNodeTexCoord'); mp = n_(nd, 'ShaderNodeMapping'); lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    mp.inputs['Location'].default_value[2] = 0.0
    fc = mp.inputs['Location'].driver_add('default_value', 2); fc.driver.expression = '-frame * 0.004'
    vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 38;
    lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    dr = n_(nd, 'ShaderNodeMapRange'); lk.new(vo.outputs['Distance'], dr.inputs['Value']); dr.inputs['From Min'].default_value = 0.22; dr.inputs['From Max'].default_value = 0.0
    dr.interpolation_type = 'SMOOTHSTEP'
    vo2 = n_(nd, 'ShaderNodeTexVoronoi'); vo2.inputs['Scale'].default_value = 14; lk.new(mp.outputs[0], vo2.inputs['Vector'])
    dr2 = n_(nd, 'ShaderNodeMapRange'); lk.new(vo2.outputs['Distance'], dr2.inputs['Value']); dr2.inputs['From Min'].default_value = 0.12; dr2.inputs['From Max'].default_value = 0.0
    ad = n_(nd, 'ShaderNodeMath', operation='MAXIMUM'); lk.new(dr.outputs[0], ad.inputs[0]); lk.new(dr2.outputs[0], ad.inputs[1])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.3; bp.inputs['Distance'].default_value = 0.001
    lk.new(ad.outputs[0], bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    bpy.ops.mesh.primitive_plane_add(size=1, location=(-2.4, 1.0, 1.55), rotation=(0, math.radians(90), 0))
    gl = bpy.context.object; gl.scale = (1.3, 1.2, 1); gl.data.materials.append(g)
    # Draußen: Nachtstraße als Bokeh (Laternen, Fenster gegenüber), bläuliches Himmelslicht
    for i in range(16):
        rr = random.Random(i)
        loc = (-9 - rr.uniform(0, 14), rr.uniform(-8, 10), rr.uniform(0.5, 7))
        col = rr.choice([(1.0, 0.65, 0.3), (1.0, 0.8, 0.5), (0.6, 0.75, 1.0), (1.0, 0.45, 0.3)])
        bpy.ops.mesh.primitive_uv_sphere_add(radius=rr.uniform(0.08, 0.25), location=loc)
        bpy.context.object.data.materials.append(pmat(f'ext{i}', (0, 0, 0), emit=col, estr=rr.uniform(15, 50)))
    bpy.ops.mesh.primitive_plane_add(size=60, location=(-14, 0, 6), rotation=(0, math.radians(90), 0))
    bpy.context.object.data.materials.append(pmat('night', (0, 0, 0), emit=(0.05, 0.08, 0.16), estr=1.2))
    light('AREA', (-3.4, 0.9, 2.6), 70, (0.45, 0.6, 1.0), 1.0, look=(-1.8, 0.8, 1.4))
    # Sofa
    fab = pmat('sofa', (0.16, 0.24, 0.3), 0.85, sheen=0.8)
    box('sofa_base', (0.2, 1.75, 0.25), (2.2, 0.9, 0.42), fab, 0.08)
    box('sofa_back', (0.2, 2.15, 0.65), (2.2, 0.25, 0.75), fab, 0.1)
    for x in (-0.98, 1.38): box('sofa_arm', (x, 1.75, 0.5), (0.22, 0.9, 0.5), fab, 0.08)
    for i, x in enumerate((-0.4, 0.2, 0.8)):
        box('cushion', (x, 1.65, 0.53), (0.56, 0.7, 0.16), pmat(f'cush{i}', (0.2, 0.28, 0.34), 0.9, sheen=0.8), 0.07)
    box('pillow', (-0.65, 1.95, 0.75), (0.42, 0.14, 0.38), pmat('pillow', (0.75, 0.45, 0.25), 0.9, sheen=0.9), 0.1)
    # Couchtisch + Handy
    box('table', (0.3, 0.75, 0.42), (1.0, 0.55, 0.05), wood, 0.01)
    for x in (-0.15, 0.75):
        for y in (0.52, 0.98): box('leg', (x, y, 0.2), (0.04, 0.04, 0.4), pmat('legm', (0.08, 0.08, 0.08), 0.4, 0.6), 0.005)
    ph = box('phone', (0.45, 0.72, 0.452), (0.075, 0.155, 0.008), pmat('phoneb', (0.03, 0.03, 0.035), 0.25, 0.6, coat=1), 0.004, rot=(0, 0, math.radians(-12)))
    sm = bpy.data.materials.new('screen'); nt, nd, lk = nodes(sm); out = n_(nd, 'ShaderNodeOutputMaterial')
    tx = n_(nd, 'ShaderNodeTexImage', image=bpy.data.images.load(phone_screen_image(*S.get('phone', ('Unknown', '...'))))); em = n_(nd, 'ShaderNodeEmission')
    tcc = n_(nd, 'ShaderNodeTexCoord'); lk.new(tcc.outputs['UV'], tx.inputs[0])
    lk.new(tx.outputs['Color'], em.inputs['Color']); em.inputs['Strength'].default_value = 0.0
    em.inputs['Strength'].keyframe_insert('default_value', frame=1)
    S['screen_strength'] = em.inputs['Strength']
    gls = n_(nd, 'ShaderNodeBsdfGlossy'); gls.inputs['Roughness'].default_value = 0.05; ad = n_(nd, 'ShaderNodeAddShader')
    lk.new(em.outputs[0], ad.inputs[0]); lk.new(gls.outputs[0], ad.inputs[1]); lk.new(ad.outputs[0], out.inputs['Surface'])
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0.45, 0.72, 0.4565), rotation=(0, 0, math.radians(-12)))
    sc_ = bpy.context.object; sc_.scale = (0.068, 0.145, 1); sc_.data.materials.append(sm)
    # Stehlampe (warm), Lichterkette, Bilderrahmen, Pflanze
    box('lamp_pole', (1.7, 2.2, 0.8), (0.03, 0.03, 1.6), pmat('brass', (0.8, 0.6, 0.3), 0.3, 1.0), 0.005)
    bpy.ops.mesh.primitive_cone_add(radius1=0.24, radius2=0.15, depth=0.3, location=(1.7, 2.2, 1.65))
    bpy.context.object.data.materials.append(pmat('shade', (0.95, 0.85, 0.7), 0.8, emit=(1, 0.7, 0.4), estr=3.0))
    light('POINT', (1.7, 2.2, 1.6), 140, (1.0, 0.62, 0.32), 0.15)
    for i in range(22):
        x = -2.0 + 0.19 * i; z = 2.35 - 0.12 * math.sin(i * 0.55) ** 2
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.018, location=(x, 2.62, z))
        bpy.context.object.data.materials.append(pmat(f'fl{i}', (0, 0, 0), emit=(1, 0.66, 0.3), estr=40))
    for i, (x, z, w, h) in enumerate(((-1.2, 1.65, 0.5, 0.65), (-0.5, 1.75, 0.38, 0.38), (0.6, 1.7, 0.7, 0.5))):
        box(f'pic{i}', (x, 2.63, z), (w, 0.03, h), pmat(f'picf{i}', (0.08, 0.06, 0.05), 0.5), 0.005)
        box(f'picc{i}', (x, 2.61, z), (w - 0.06, 0.01, h - 0.06), pmat(f'picc{i}', [(0.6, 0.4, 0.3), (0.3, 0.45, 0.5), (0.7, 0.6, 0.4)][i], 0.8), 0)
    pot = pmat('pot', (0.85, 0.82, 0.78), 0.5)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.16, depth=0.36, location=(-1.6, 2.2, 0.18)); bpy.context.object.data.materials.append(pot)
    leaf = pmat('leaf', (0.08, 0.22, 0.07), 0.5)
    for k in range(14):
        rr = random.Random(100 + k); bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(-1.6 + rr.uniform(-0.25, 0.25), 2.2 + rr.uniform(-0.2, 0.2), 0.5 + rr.uniform(0, 0.7)))
        o = bpy.context.object; o.scale = (0.12, 0.03, 0.2); o.rotation_euler = (rr.uniform(-1, 1), rr.uniform(-1, 1), rr.uniform(0, 6)); o.data.materials.append(leaf)
    # Raumlicht: weiches Fülllicht von oben, warm
    light('AREA', (0.2, -0.5, 2.7), 60, (1.0, 0.85, 0.7), 2.5, look=(0.2, 0.3, 0))
    w = bpy.data.worlds.new('w'); bpy.context.scene.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.025, 0.04, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 1.0


# ---------------------------------------------------------------- Mimik
EXPR = {   # Offsets der Steuerknochen (lokal Y). corner: Mundwinkel, lid: Oberlid, brow: Braue, jaw: Grad
    'neutral': {}, 'smile': {'corner': 0.013}, 'happy': {'corner': 0.018, 'lid': -0.004},
    'sad': {'corner': -0.009, 'lid': -0.003, 'brow': 0.002}, 'hurt': {'corner': -0.011, 'lid': -0.001, 'brow': 0.003},
    'guilty': {'corner': -0.004, 'lid': -0.006}, 'shocked': {'jaw': 9, 'lid': 0.004, 'brow': 0.006},
    'angry': {'corner': -0.007, 'brow': -0.008, 'lid': -0.004}, 'worried': {'corner': -0.006, 'brow': 0.004},
}


def face_bones(ch):
    k = ch['kind']; pb = ch['arm'].pose.bones
    lid = 'ACT-Eyelid_Upper.{s}' if k == 'rain' else 'MSTR-Eyelid_Upper.{s}'
    jaw = 'MSTR-Jaw' if k == 'rain' else 'Jaw'
    return {'corner': [pb[f'ACT-Lips_Corner.{s}'] for s in 'LR'], 'lid': [pb[lid.format(s=s)] for s in 'LR'],
            'brow': [pb[f'MSTR-Eyebrow.{s}'] for s in 'LR'], 'jaw': pb[jaw], 'eyes': pb['TGT-Eyes'],
            'head': pb['FK-Head'], 'neck': pb['FK-Neck'], 'chest': pb['FK-Chest']}


def animate_char(ch, spec, n, lines, who, seed):
    """Grundausdruck (+ Wechsel), Lippen aus Hüllkurve, Blinzeln, Atmung, Kopf-Mikrobewegung, Blick, Drehung."""
    F = face_bones(ch); rng = random.Random(seed)
    for b in [*F['corner'], *F['lid'], *F['brow'], F['jaw'], F['eyes'], F['head'], F['neck'], F['chest']]:
        b.rotation_mode = 'XYZ'
    # Ausdrucks-Zeitplan: [[t, name], ...]
    sched = spec.get('expr_at') or [[0, spec.get('expr', 'neutral')]]
    def expr_at(t):
        cur = sched[0][1]
        for tt, nm in sched:
            if t >= tt: cur = nm
        return EXPR[cur]
    look = spec.get('look_at') or [[0, spec.get('look', [0, 0])]]
    blinks = set(); t = rng.uniform(0.4, 1.6)
    while t < n / FPS:
        f = int(t * FPS); blinks.update(range(f, f + 5)); t += rng.uniform(2.0, 4.2)
    # Sprech-Hüllkurve auf Frames
    env = [0.0] * (n + 2)
    for ln in lines:
        if ln['who'] != who: continue
        f0 = int(round(ln['t0'] * FPS))
        for i, v in enumerate(ln['env']):
            if 0 <= f0 + i < len(env): env[f0 + i] = v
    # Gesten-Hüllkurve: Sprechen geglättet (≈0,7 s), damit Arme sich ruhig bewegen
    import numpy as _np
    ge = _np.convolve(_np.array(env), _np.hanning(17) / _np.hanning(17).sum(), 'same')
    gest_env = [min(1.0, float(x) * 1.6) for x in ge]
    for f in range(1, n + 1):
        t = (f - 1) / FPS
        # Ausdruck weich überblenden (0,6 s, smoothstep) – Mund öffnet/schließt gleichmäßig
        cur_t, cur_n, prev_n = 0.0, sched[0][1], sched[0][1]
        for tt, nm in sched:
            if t >= tt and nm != cur_n: prev_n, cur_n, cur_t = cur_n, nm, tt
        k = min(1.0, max(0.0, (t - cur_t) / 0.6)) if cur_t > 0 else 1.0; k = k * k * (3 - 2 * k)
        def g(key):
            return EXPR[prev_n].get(key, 0.0) * (1 - k) + EXPR[cur_n].get(key, 0.0) * k
        talk = env[f]
        jaw = g('jaw') + 14 * talk
        for b in F['corner']: b.location = (0, g('corner') + (0.003 * talk if g('corner') >= 0 else 0), -0.004 * talk * (1 if f % 7 < 3 else 0))
        bl = 0.0
        if f in blinks:
            k = f - min(x for x in blinks if x <= f and x > f - 5); bl = [0.5, 1.0, 1.0, 0.6, 0.2][min(k, 4)]
        closed = -0.028 if ch['kind'] == 'rain' else -0.032
        for b in F['lid']: b.location = (0, g('lid') + (closed - g('lid')) * bl, 0)
        for b in F['brow']: b.location = (0, g('brow') + 0.0025 * talk, 0)
        F['jaw'].rotation_euler = (math.radians(jaw), 0, 0)
        # Blick
        lx, lz = look[0][1]
        for tt, v in look:
            if t >= tt: lx, lz = v
        F['eyes'].location = (lx * 0.25, 0, lz * 0.25)
        # Kopf: Mikrobewegung + Nicken beim Sprechen + geplante Neigung
        hd = spec.get('head', [0, 0, 0])
        F['head'].rotation_euler = (math.radians(hd[0] + 1.6 * math.sin(t * 0.9 + seed) + 3 * talk), math.radians(hd[1] + 1.2 * math.sin(t * 0.6 + seed * 2)),
                                    math.radians(hd[2] + 2.0 * math.sin(t * 0.45 + seed)))
        F['chest'].rotation_euler = (math.radians(1.2 * math.sin(t * 2 * math.pi / 4.2 + seed)), math.radians(1.0 * math.sin(t * 0.55 + seed * 1.3)), math.radians(1.5 * math.sin(t * 0.38 + seed)))
        if not spec.get('mocap'):
            gest = gest_env[f]
            for s_, sg in (('L', -1), ('R', 1)):
                ph = seed * 1.7 + (0 if s_ == 'L' else 2.1)
                ua = R.rot(ch, 'upperarm', (5 + 7 * gest * (1 if s_ == 'R' else 0.5) + 1.2 * math.sin(t * 0.7 + ph), 0,
                                            sg * (72 - 3 * gest + 1.0 * math.sin(t * 0.5 + ph))), s_)
                fa = R.rot(ch, 'forearm', (18 + 22 * gest * (1 if s_ == 'R' else 0.45) + 3 * math.sin(t * 0.9 + ph), 0, 0), s_)
                for b_ in (ua, fa):
                    if b_ is not None: b_.keyframe_insert('rotation_euler', frame=f)
        for b in [*F['corner'], *F['lid'], *F['brow'], F['eyes']]: b.keyframe_insert('location', frame=f)
        for b in ((F['jaw'],) if spec.get('mocap') else (F['jaw'], F['head'], F['chest'])): b.keyframe_insert('rotation_euler', frame=f)
    # Ganzkörper-Drehung (z. B. wegdrehen)
    if spec.get('turn'):
        t0, t1, deg = spec['turn']; a = ch['arm']
        a.keyframe_insert('rotation_euler', frame=max(1, int(t0 * FPS)))
        a.rotation_euler.z += math.radians(deg); a.keyframe_insert('rotation_euler', frame=int(t1 * FPS))
    if spec.get('walk'):
        t0, t1, dx, dy = spec['walk']; a = ch['arm']
        a.keyframe_insert('location', frame=max(1, int(t0 * FPS)))
        a.location.x += dx; a.location.y += dy; a.keyframe_insert('location', frame=int(t1 * FPS))


def pose_arms(ch, spec):
    """Arme locker hängend (+ optionale Haltung)."""
    a = spec.get('arms', 'down')
    for s, sg in (('L', -1), ('R', 1)):
        R.rot(ch, 'upperarm', (6, 0, sg * 78), s)
        R.rot(ch, 'forearm', (0, 0, 0), s)
        if a == 'crossed':
            R.rot(ch, 'upperarm', (-35, 0, sg * 70), s); R.rot(ch, 'forearm', (0, 0, sg * -100), s)


# ---------------------------------------------------------------- Shot bauen
def build(case, shot, frames=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    S = {'phone': case.get('phone', ('Unknown', '...'))}
    set_livingroom(S)
    cast = case['cast']; chars = {}
    for i, (who, spec) in enumerate(shot.get('chars', {}).items()):
        c = R.load(cast[who]['rig'], who, loc=tuple(spec['pos']), rot_z=math.radians(spec.get('rot', 0)))
        if spec.get('mocap'):
            mc = spec['mocap']; need = sorted({x for f in (frames or range(1, n + 1)) for x in (f - 1, f, f + 1) if 1 <= x <= n})
            M.apply(c, mc['clip'], n, src_start=mc.get('start', 0.0), fps=FPS, yaw=mc.get('yaw', 0.0), frames=need,
                    speed=mc.get('speed', 1.0), keep_root=mc.get('root', False), weights=mc.get('weights'))
        else:
            pose_arms(c, spec)
        animate_char(c, spec, n, shot.get('lines_t', []), who, seed=i + 1); chars[who] = c
    if shot.get('phone_on') is not None:
        s = S['screen_strength']; f = max(1, int(shot['phone_on'] * FPS))
        s.default_value = 0.0; s.keyframe_insert('default_value', frame=f); s.default_value = 3.0; s.keyframe_insert('default_value', frame=f + 2)
    # Kamera
    cm = shot['cam']; cd = bpy.data.cameras.new('cam'); cd.lens = cm.get('lens', 50); cd.sensor_width = 36
    co = bpy.data.objects.new('cam', cd); sc.collection.objects.link(co); sc.camera = co
    tgt = bpy.data.objects.new('tgt', None); sc.collection.objects.link(tgt)
    tr = co.constraints.new('TRACK_TO'); tr.target = tgt; tr.track_axis = 'TRACK_NEGATIVE_Z'; tr.up_axis = 'UP_Y'
    cd.dof.use_dof = True; cd.dof.aperture_fstop = cm.get('fstop', 2.0); cd.dof.focus_object = tgt
    for f, p, l in ((1, cm['pos'], cm['look']), (n, cm.get('pos2', cm['pos']), cm.get('look2', cm['look']))):
        co.location = p; tgt.location = l; co.keyframe_insert('location', frame=f); tgt.keyframe_insert('location', frame=f)
    if cm.get('lens2'):
        cd.keyframe_insert('lens', frame=1); cd.lens = cm['lens2']; cd.keyframe_insert('lens', frame=n)
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = shot.get('exposure', 0.0)
    return n


def render_setup(pct, spp):
    sc = bpy.context.scene; r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    cy = sc.cycles; cy.samples = spp; cy.use_denoising = True; cy.device = 'CPU'; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
    cy.max_bounces = 8; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 6; cy.transparent_max_bounces = 16
    cy.sample_clamp_indirect = 8.0
    r.image_settings.file_format = 'PNG'; r.image_settings.color_depth = '8'
    r.use_motion_blur = True; r.motion_blur_shutter = 0.4


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    n = max(2, round(shot['dur'] * FPS))
    if a.frames or (not a.range and case.get('preview_frames')):
        fr = [int(x) for x in a.frames.split(',')] if a.frames else case['preview_frames']
        frames = [n if f < 0 else min(f, n) for f in fr]
    else:
        f0, f1 = map(int, a.range.split('-')) if a.range else (1, n); frames = list(range(f0, min(f1, n) + 1))
    build(case, shot, frames); render_setup(a.pct, a.spp); sc = bpy.context.scene
    out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
    for f in frames:
        sc.frame_set(f); sc.render.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
