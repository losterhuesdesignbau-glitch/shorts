"""TOWN – Kugelkopf-Strichfiguren in einer sonnigen Mittelmeer-Stadt (Blender/Cycles), Look nach Lukas' Vorbild-Video.

Figuren: große helle Kugelköpfe mit 2D-Gesichtern (Mimik + Mund), Kapsel-Körper in Kleidungsfarbe, schwarze
Strich-Glieder, weiße Kugelhände, schwarze Füße, schwarze Konturen. Welt: Piazza mit bunten Häusern, Fensterläden,
Ziegeldächern, Glockenturm, Palmen, gemustertem Pflaster, Lichterketten, Meer, physikalischer Himmel.

  python town.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b]   (wie AFTER DARK, läuft auf GitHub)
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import bpy  # noqa: E402
from mathutils import Vector, Euler, Matrix  # noqa: E402
import scene as S  # noqa: E402

FACES = HERE / 'faces'
EYES = ['neutral', 'happy', 'smug', 'surprised', 'angry', 'sad', 'sleepy', 'wink', 'look_l', 'look_r', 'worried', 'closed']
MOUTHS = ['smile', 'neutral', 'frown', 'smirk', 'open', 'talk_a', 'talk_b', 'grin', 'oh']
FPS = 30
_IMG = {}


# ---------------------------------------------------------------- Materialien
def pmat(name, col, rough=0.55, spec=0.3, emit=None, emit_s=0.0, metal=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; P = m.node_tree.nodes['Principled BSDF']
    P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = rough
    P.inputs['Specular IOR Level'].default_value = spec; P.inputs['Metallic'].default_value = metal
    P.inputs['Coat Weight'].default_value = coat
    if emit:
        P.inputs['Emission Color'].default_value = (*emit, 1); P.inputs['Emission Strength'].default_value = emit_s
    return m


def ink_mat():
    """Kontur-Material (Inverted Hull): nur Rückseiten schwarz, Vorderseiten durchsichtig."""
    if 'ink' in bpy.data.materials: return bpy.data.materials['ink']
    m = bpy.data.materials.new('ink'); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); mix = nt.nodes.new('ShaderNodeMixShader')
    geo = nt.nodes.new('ShaderNodeNewGeometry'); tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (0.01, 0.01, 0.012, 1); em.inputs['Strength'].default_value = 1.0
    lp = nt.nodes.new('ShaderNodeLightPath'); inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    nt.links.new(lp.outputs['Is Camera Ray'], inv.inputs[1])
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; nt.links.new(geo.outputs['Backfacing'], mx.inputs[0]); nt.links.new(inv.outputs[0], mx.inputs[1])
    nt.links.new(mx.outputs[0], mix.inputs['Fac']); nt.links.new(em.outputs[0], mix.inputs[1]); nt.links.new(tr.outputs[0], mix.inputs[2])   # Schatten/Licht gehen durch die Kontur
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    return m


def outline(o, t=0.012):
    o.data.materials.append(ink_mat())
    sd = o.modifiers.new('outline', 'SOLIDIFY'); sd.thickness = t; sd.offset = 1.0; sd.use_flip_normals = True
    sd.material_offset = len(o.data.materials) - 1; sd.use_rim = False
    o.visible_shadow = True
    return o


def sphere(loc, scale, m, seg=40, ring=20, name='s'):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=1, location=loc); o = bpy.context.object
    o.scale = scale; o.name = name
    if m: S.assign(o, m)
    bpy.ops.object.shade_smooth(); return o


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None); bpy.context.collection.objects.link(e); e.location = loc
    if parent: e.parent = parent
    e.rotation_mode = 'XYZ'; return e


def _img(path):
    if path not in _IMG:
        _IMG[path] = bpy.data.images.load(str(path), check_existing=True)
    return _IMG[path]


def head_mat(name, col, glasses_tag=''):
    """Kopf-Material: Grundfarbe + Augen-Ebene + Mund-Ebene, frontal projiziert. Auswahl über zwei Value-Knoten
    (eyes, mouth), die je Frame per Keyframe umgeschaltet werden (Mimik, Mundbewegung)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    P.inputs['Roughness'].default_value = 0.5; P.inputs['Specular IOR Level'].default_value = 0.25
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep.inputs[0])
    mu = nt.nodes.new('ShaderNodeMath'); mu.operation = 'MULTIPLY_ADD'; mu.inputs[1].default_value = 0.5; mu.inputs[2].default_value = 0.5
    mv = nt.nodes.new('ShaderNodeMath'); mv.operation = 'MULTIPLY_ADD'; mv.inputs[1].default_value = 0.5; mv.inputs[2].default_value = 0.5
    nt.links.new(sep.outputs['X'], mu.inputs[0]); nt.links.new(sep.outputs['Z'], mv.inputs[0])
    uv = nt.nodes.new('ShaderNodeCombineXYZ'); nt.links.new(mu.outputs[0], uv.inputs['X']); nt.links.new(mv.outputs[0], uv.inputs['Y'])
    front = nt.nodes.new('ShaderNodeMath'); front.operation = 'LESS_THAN'; front.inputs[1].default_value = -0.2
    nt.links.new(sep.outputs['Y'], front.inputs[0])

    def layer(files, valname):
        val = nt.nodes.new('ShaderNodeValue'); val.name = valname; val.label = valname; val.outputs[0].default_value = 0.0
        col_acc, a_acc = None, None
        for i, f in enumerate(files):
            it = nt.nodes.new('ShaderNodeTexImage'); it.image = _img(f); it.extension = 'CLIP'; it.interpolation = 'Linear'
            nt.links.new(uv.outputs[0], it.inputs['Vector'])
            eq = nt.nodes.new('ShaderNodeMath'); eq.operation = 'COMPARE'; eq.inputs[1].default_value = float(i); eq.inputs[2].default_value = 0.4
            nt.links.new(val.outputs[0], eq.inputs[0])
            a = nt.nodes.new('ShaderNodeMath'); a.operation = 'MULTIPLY'; nt.links.new(it.outputs['Alpha'], a.inputs[0]); nt.links.new(eq.outputs[0], a.inputs[1])
            if a_acc is None: a_acc = a; col_acc = it
            else:
                ad = nt.nodes.new('ShaderNodeMath'); ad.operation = 'ADD'; nt.links.new(a_acc.outputs[0], ad.inputs[0]); nt.links.new(a.outputs[0], ad.inputs[1])
                mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
                nt.links.new(a.outputs[0], mx.inputs['Factor']); nt.links.new(col_acc.outputs[0] if col_acc.bl_idname != 'ShaderNodeMix' else col_acc.outputs[2], mx.inputs[6]); nt.links.new(it.outputs['Color'], mx.inputs[7])
                a_acc = ad; col_acc = mx
        return (col_acc.outputs[2] if col_acc.bl_idname == 'ShaderNodeMix' else col_acc.outputs[0]), a_acc.outputs[0]

    ec, ea = layer([FACES / f'eyes_{k}{glasses_tag}.png' for k in EYES], 'eyes')
    mc, ma = layer([FACES / f'mouth_{k}.png' for k in MOUTHS], 'mouth')
    base = nt.nodes.new('ShaderNodeRGB'); base.outputs[0].default_value = (*col, 1)
    def mixc(c1, c2, fac):
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
        f = nt.nodes.new('ShaderNodeMath'); f.operation = 'MULTIPLY'; nt.links.new(fac, f.inputs[0]); nt.links.new(front.outputs[0], f.inputs[1])
        nt.links.new(f.outputs[0], mx.inputs['Factor']); nt.links.new(c1, mx.inputs[6]); nt.links.new(c2, mx.inputs[7]); return mx.outputs[2]
    c = mixc(base.outputs[0], ec, ea); c = mixc(c, mc, ma)
    nt.links.new(c, P.inputs['Base Color'])
    return m


# ---------------------------------------------------------------- Figur
SKIN = (0.86, 0.87, 0.9)


def character(cid, cfg):
    """Baut eine Figur, gibt ein Dict mit den Gelenken zurück (root, hip, chest, neck, armL/R, elbowL/R, legL/R, kneeL/R)."""
    k = cfg.get('scale', 1.0)
    root = empty(cid); root.scale = (k, k, k)
    hip = empty(cid + '_hip', (0, 0, 0.56), root)
    chest = empty(cid + '_chest', (0, 0, 0.0), hip)
    outfit = pmat(cid + '_cloth', tuple(cfg.get('shirt', (0.2, 0.3, 0.7))), 0.6)
    body = sphere((0, 0, 0.23), (0.165, 0.135, 0.24), outfit, name=cid + '_body'); body.parent = chest; outline(body, 0.022)
    neck = empty(cid + '_neck', (0, 0, 0.44), chest)
    hcol = tuple(cfg.get('skin', SKIN)); gt = cfg.get('glasses_tag', '')
    hm = head_mat(cid + '_head', hcol, gt)
    head = sphere((0, 0, 0.29), (0.3, 0.3, 0.3), hm, 48, 24, cid + '_headmesh'); head.parent = neck; outline(head, 0.03)
    ink = pmat(cid + '_stick', (0.015, 0.015, 0.018), 0.5)
    white = pmat(cid + '_hand', tuple(cfg.get('hands', (0.95, 0.95, 0.96))), 0.45)
    J = {'root': root, 'hip': hip, 'chest': chest, 'neck': neck, 'head': head, 'mat': hm}
    for side, sx in (('L', 1), ('R', -1)):
        sh = empty(f'{cid}_arm{side}', (sx * 0.155, 0, 0.36), chest)
        up = S.cyl((0, 0, -0.12), 0.017, 0.24, ink, 10); up.parent = sh
        el = empty(f'{cid}_elbow{side}', (0, 0, -0.24), sh)
        lo = S.cyl((0, 0, -0.11), 0.016, 0.22, ink, 10); lo.parent = el
        hd = sphere((0, 0, -0.245), (0.048, 0.048, 0.048), white, 20, 10, f'{cid}_hand{side}'); hd.parent = el; outline(hd, 0.012)
        hp = empty(f'{cid}_leg{side}', (sx * 0.07, 0, 0.02), hip)
        th = S.cyl((0, 0, -0.14), 0.019, 0.28, ink, 10); th.parent = hp
        kn = empty(f'{cid}_knee{side}', (0, 0, -0.28), hp)
        sn = S.cyl((0, 0, -0.13), 0.018, 0.26, ink, 10); sn.parent = kn
        ft = sphere((0, -0.035, -0.27), (0.05, 0.085, 0.035), ink, 20, 10, f'{cid}_foot{side}'); ft.parent = kn
        J['arm' + side] = sh; J['elbow' + side] = el; J['leg' + side] = hp; J['knee' + side] = kn; J['hand' + side] = hd
    accessories(cid, cfg, J)
    rest_pose(J)
    return J


def accessories(cid, cfg, J):
    neck, chest = J['neck'], J['chest']
    hat = cfg.get('hat')
    if hat == 'cap':    # Polizeimütze
        navy = pmat(cid + '_cap', (0.04, 0.06, 0.16), 0.5)
        c = S.cyl((0, 0.0, 0.5), 0.25, 0.12, navy, 40); c.parent = neck; c.rotation_euler.x = math.radians(-8); outline(c, 0.008)
        t = S.cyl((0, 0.01, 0.57), 0.29, 0.04, navy, 40); t.parent = neck; t.rotation_euler.x = math.radians(-8); outline(t, 0.008)
        v = sphere((0, -0.2, 0.45), (0.17, 0.12, 0.02), pmat(cid + '_visor', (0.01, 0.01, 0.01), 0.25), name=cid + '_visor'); v.parent = neck; v.rotation_euler.x = math.radians(15)
        b = sphere((0, -0.245, 0.52), (0.035, 0.01, 0.035), pmat(cid + '_badge', (1.0, 0.75, 0.2), 0.3, metal=1.0), name=cid + '_badgeh'); b.parent = neck
    elif hat == 'chef':
        wm = pmat(cid + '_chef', (0.97, 0.97, 0.97), 0.7)
        c = S.cyl((0, 0, 0.5), 0.2, 0.2, wm, 40); c.parent = neck; outline(c, 0.008)
        p = sphere((0, 0, 0.66), (0.26, 0.26, 0.16), wm, name=cid + '_puff'); p.parent = neck; outline(p, 0.008)
    elif hat == 'tophat':
        bm = pmat(cid + '_top', (0.02, 0.02, 0.025), 0.35)
        c = S.cyl((0, 0, 0.62), 0.17, 0.36, bm, 40); c.parent = neck; outline(c, 0.008)
        r = S.cyl((0, 0, 0.47), 0.27, 0.025, bm, 40); r.parent = neck; outline(r, 0.006)
        band = S.cyl((0, 0, 0.5), 0.172, 0.05, pmat(cid + '_band', (0.6, 0.05, 0.08), 0.5), 40); band.parent = neck
    elif hat == 'sunhat':
        st = pmat(cid + '_straw', (0.85, 0.68, 0.38), 0.8)
        r = S.cyl((0, 0, 0.45), 0.42, 0.02, st, 48); r.parent = neck; outline(r, 0.006)
        c = sphere((0, 0, 0.47), (0.2, 0.2, 0.12), st, name=cid + '_crown'); c.parent = neck
        band = S.cyl((0, 0, 0.5), 0.205, 0.04, pmat(cid + '_hb', tuple(cfg.get('band', (0.9, 0.3, 0.3))), 0.5), 40); band.parent = neck
    if cfg.get('bun'):
        g = pmat(cid + '_bun', tuple(cfg.get('hair', (0.62, 0.64, 0.7))), 0.6)
        b = sphere((0, 0.04, 0.56), (0.12, 0.12, 0.1), g, name=cid + '_bunm'); b.parent = neck; outline(b, 0.008)
        cap = sphere((0, 0.02, 0.36), (0.305, 0.305, 0.24), g, name=cid + '_hairc'); cap.parent = neck
        cap.data.transform(Matrix.Translation((0, 0, 0)))
    if cfg.get('hair_top'):   # Haarkappe (oben/hinten)
        g = pmat(cid + '_hair', tuple(cfg['hair_top']), 0.6)
        cap = sphere((0, 0.035, 0.33), (0.305, 0.3, 0.25), g, name=cid + '_hairm'); cap.parent = neck; outline(cap, 0.01)
    if cfg.get('mustache'):
        mm = pmat(cid + '_must', tuple(cfg.get('mustache_col', (0.95, 0.95, 0.95))), 0.6)
        for sx in (-1, 1):
            o = sphere((sx * 0.06, -0.275, 0.21), (0.065, 0.025, 0.03), mm, name=cid + '_mu'); o.parent = neck; o.rotation_euler.y = math.radians(sx * 12); outline(o, 0.005)
    if cfg.get('apron'):
        a = sphere((0, -0.07, 0.17), (0.13, 0.09, 0.17), pmat(cid + '_apron', tuple(cfg['apron']), 0.7), name=cid + '_apronm'); a.parent = chest
    if cfg.get('buttons'):
        for z in (0.12, 0.22, 0.32):
            b = sphere((0, -0.133, z), (0.018, 0.01, 0.018), pmat(cid + '_btn', (1, 0.78, 0.25), 0.3, metal=1.0), 10, 6, cid + '_b'); b.parent = chest
    if cfg.get('sash'):
        s_ = S.cyl((0, -0.01, 0.24), 0.17, 0.06, pmat(cid + '_sash', tuple(cfg['sash']), 0.5), 40); s_.parent = chest
        s_.rotation_euler = (0, math.radians(35), 0); s_.scale = (1.0, 0.85, 1.0)
    if cfg.get('tie'):
        t = sphere((0, -0.132, 0.27), (0.03, 0.01, 0.09), pmat(cid + '_tie', tuple(cfg['tie']), 0.5), 12, 8, cid + '_tiem'); t.parent = chest
    if cfg.get('belt'):
        b = S.cyl((0, 0, 0.08), 0.158, 0.035, pmat(cid + '_belt', (0.02, 0.02, 0.02), 0.4), 40); b.parent = chest; b.scale = (1.0, 0.85, 1.0)


def rest_pose(J):
    for side, sx in (('L', 1), ('R', -1)):
        J['arm' + side].rotation_euler = (0, math.radians(sx * 10), 0)
        J['elbow' + side].rotation_euler = (math.radians(-10), 0, 0)


def set_face(J, eyes, mouth, f):
    nt = J['mat'].node_tree
    for nm, val, lst in (('eyes', eyes, EYES), ('mouth', mouth, MOUTHS)):
        n = nt.nodes[nm]; n.outputs[0].default_value = float(lst.index(val) if isinstance(val, str) else val)
        n.outputs[0].keyframe_insert('default_value', frame=f)
        fc = _fcurve_of(nt, f'nodes["{nm}"].outputs[0].default_value')
        if fc:
            for kp in fc.keyframe_points: kp.interpolation = 'CONSTANT'


def _fcurve_of(idblock, path):
    ad = idblock.animation_data
    if not ad or not ad.action: return None
    try:
        for fc in ad.action.fcurves:
            if fc.data_path == path: return fc
    except AttributeError:   # Blender 5: Slots/Layers
        for layer in ad.action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    for fc in cb.fcurves:
                        if fc.data_path == path: return fc
    return None


# ---------------------------------------------------------------- Welt: Piazza
PASTEL = [(0.93, 0.52, 0.36), (0.45, 0.78, 0.74), (0.96, 0.78, 0.33), (0.93, 0.6, 0.66), (0.62, 0.8, 0.93),
          (0.96, 0.9, 0.76), (0.96, 0.62, 0.28), (0.7, 0.85, 0.55), (0.98, 0.84, 0.62)]
SHUTTER = [(0.08, 0.2, 0.55), (0.1, 0.45, 0.35), (0.85, 0.55, 0.1), (0.15, 0.35, 0.65)]


def brick_mat(name, c1, c2, mortar, scale=2.0, rough=0.8, row=0.25, w=0.5, vertical=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); br = nt.nodes.new('ShaderNodeTexBrick')
    if vertical:   # Wände: waagrechte Fugen (x+y, z)
        sp = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sp.inputs[0])
        ad = nt.nodes.new('ShaderNodeMath'); ad.operation = 'ADD'; nt.links.new(sp.outputs['X'], ad.inputs[0]); nt.links.new(sp.outputs['Y'], ad.inputs[1])
        cb = nt.nodes.new('ShaderNodeCombineXYZ'); nt.links.new(ad.outputs[0], cb.inputs['X']); nt.links.new(sp.outputs['Z'], cb.inputs['Y'])
        tc = type('o', (), {'outputs': {'Object': cb.outputs[0]}})()
    br.inputs['Color1'].default_value = (*c1, 1); br.inputs['Color2'].default_value = (*c2, 1); br.inputs['Mortar'].default_value = (*mortar, 1)
    br.inputs['Scale'].default_value = scale; br.inputs['Mortar Size'].default_value = 0.015; br.inputs['Row Height'].default_value = row
    br.inputs['Brick Width'].default_value = w
    nt.links.new(tc.outputs['Object'], br.inputs['Vector']); nt.links.new(br.outputs['Color'], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = rough
    bb = nt.nodes.new('ShaderNodeBump'); bb.inputs['Strength'].default_value = 0.25; nt.links.new(br.outputs['Fac'], bb.inputs['Height']); nt.links.new(bb.outputs['Normal'], P.inputs['Normal'])
    return m


def box(loc, size, m, name='b', rot_z=0):
    o = S.cube(loc, tuple(s / 2 for s in size), m, name); o.rotation_euler.z = math.radians(rot_z); return o


def hip_roof(cx, cy, z, w, d, h, m):
    bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=1, radius2=0, depth=1, location=(cx, cy, z + h / 2)); o = bpy.context.object
    o.rotation_euler.z = math.radians(45); o.scale = (w * 0.74, d * 0.74, h); S.assign(o, m)
    return o


def building(x, y, w, d, h, rot, rnd, mats, shop=None, face_dir=-1):
    """Haus mit Fenstern, Läden, Gesims, Ziegeldach; Vorderseite zeigt zur Platzmitte (lokal -Y)."""
    col = rnd.choice(PASTEL); wall = pmat(f'wall{x:.0f}{y:.0f}', col, 0.85)
    e = empty('bld', (x, y, 0)); e.rotation_euler.z = math.radians(rot)
    def child(o): o.parent = e; return o
    child(box((0, 0, h / 2), (w, d, h), wall))
    child(box((0, 0, h + 0.15), (w + 0.4, d + 0.4, 0.3), mats['cornice']))
    child(hip_roof(0, 0, h + 0.3, w + 0.6, d + 0.6, 1.8, mats['roof']))
    sh = pmat(f'sh{x:.0f}{y:.0f}', rnd.choice(SHUTTER), 0.6)
    floors = max(1, int((h - 3.4) // 3.0) + 1)
    nx = max(1, int(w // 2.4))
    for fl in range(floors):
        zc = 4.6 + fl * 3.0
        if zc > h - 1.2: break
        for i in range(nx):
            xc = -w / 2 + (i + 0.5) * w / nx
            child(box((xc, -d / 2 - 0.02, zc), (0.95, 0.05, 1.45), mats['glass']))
            child(box((xc, -d / 2 - 0.05, zc - 0.78), (1.25, 0.18, 0.12), mats['cornice']))
            for sx in (-1, 1):
                s_ = child(box((xc + sx * 0.75, -d / 2 - 0.06, zc), (0.5, 0.06, 1.5), sh))
            if rnd.random() < 0.35:   # Balkon
                child(box((xc, -d / 2 - 0.45, zc - 0.85), (1.6, 0.8, 0.08), mats['cornice']))
                for k in range(9): child(box((xc - 0.75 + k * 0.19, -d / 2 - 0.82, zc - 0.5), (0.03, 0.03, 0.65), mats['iron']))
                child(box((xc, -d / 2 - 0.82, zc - 0.18), (1.6, 0.04, 0.04), mats['iron']))
    # Erdgeschoss: Türen / Laden
    for i in range(nx):
        xc = -w / 2 + (i + 0.5) * w / nx
        if shop and i == nx // 2:
            child(box((xc, -d / 2 - 0.02, 1.4), (2.0, 0.06, 2.6), mats['glass']))
            aw = pmat('awning' + shop, (0.85, 0.18, 0.15), 0.7)
            a = child(box((xc, -d / 2 - 0.7, 2.95), (2.6, 1.4, 0.06), aw)); a.rotation_euler.x = math.radians(-18)
            sign = child(box((xc, -d / 2 - 0.08, 3.55), (2.6, 0.08, 0.6), mats['signboard']))
            t = S.text3d(shop, (0, 0, 0), 0.42, mats['signtext']); t.parent = e; t.location = (xc, -d / 2 - 0.13, 3.55); t.rotation_euler = (math.radians(90), 0, 0)
        elif rnd.random() < 0.6:
            child(box((xc, -d / 2 - 0.02, 1.15), (1.1, 0.06, 2.3), pmat(f'door{x:.0f}{i}', rnd.choice(SHUTTER), 0.5)))
        else:
            child(box((xc, -d / 2 - 0.02, 1.6), (1.0, 0.05, 1.3), mats['glass']))
    return e


def palm(x, y, h, rnd, mats):
    e = empty('palm', (x, y, 0)); lean = rnd.uniform(-8, 8); e.rotation_euler = (math.radians(lean), math.radians(rnd.uniform(-6, 6)), 0)
    n = 9
    for k in range(n):
        o = S.cyl((0, 0, (k + 0.5) * h / n), 0.2 - k * 0.008, h / n * 1.02, mats['trunk'], 12); o.parent = e
        r = S.cyl((0, 0, (k + 1) * h / n), 0.21 - k * 0.008, 0.06, mats['trunkring'], 12); r.parent = e
    for k in range(9):
        a = k * 2 * math.pi / 9 + rnd.uniform(-0.2, 0.2)
        lf = sphere((0, 0, 0), (0.28, 1.9, 0.03), mats['leaf'], 16, 8, 'leaf'); lf.parent = e
        lf.location = (math.cos(a) * 1.5, math.sin(a) * 1.5, h - 0.25)
        lf.rotation_euler = (math.radians(rnd.uniform(18, 32)), 0, a - math.pi / 2)
        lf.rotation_mode = 'XYZ'
    sphere((0, 0, h), (0.35, 0.35, 0.3), mats['trunk'], name='palmtop').parent = e
    return e


def lamp_post(x, y, mats):
    S.cyl((x, y, 1.6), 0.06, 3.2, mats['iron'], 12)
    S.cyl((x, y, 0.1), 0.15, 0.2, mats['iron'], 12)
    sphere((x, y, 3.4), (0.22, 0.22, 0.22), mats['globe'], 20, 10, 'globe')


def fairy_lights(p0, p1, sag, mats, n=22):
    a, b = Vector(p0), Vector(p1)
    cols = [mats['bulb_r'], mats['bulb_g'], mats['bulb_b'], mats['bulb_y'], mats['bulb_p']]
    pts = [a.lerp(b, i / n) - Vector((0, 0, sag * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]
    for i, (u, v) in enumerate(zip(pts, pts[1:])):
        d = v - u; o = S.cyl(tuple((u + v) / 2), 0.008, d.length, mats['iron'], 6)
        o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = d.to_track_quat('Z', 'Y')
        sphere(tuple(u - Vector((0, 0, 0.08))), (0.06, 0.06, 0.08), cols[i % 5], 10, 6, 'bulb')


def world_sky(elev=35, rot=200, strength=1.0):
    sc = bpy.context.scene; w = bpy.data.worlds.new('sky'); sc.world = w; w.use_nodes = True; nt = w.node_tree
    bg = nt.nodes['Background']; sk = nt.nodes.new('ShaderNodeTexSky'); sk.sky_type = 'MULTIPLE_SCATTERING'
    sk.sun_elevation = math.radians(elev); sk.sun_rotation = math.radians(rot); sk.sun_disc = False
    nt.links.new(sk.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = strength
    return sk


def sun_light(elev=38, az=-35, energy=3.2, color=(1.0, 0.95, 0.86)):
    """Sonne: az=0 kommt von -Y (Kameraseite), +90 von +X."""
    L = bpy.data.lights.new('sun', 'SUN'); L.energy = energy; L.color = color; L.angle = math.radians(3)
    o = bpy.data.objects.new('sun', L); bpy.context.collection.objects.link(o)
    e, a = math.radians(elev), math.radians(az)
    src = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    o.rotation_euler = (-src).to_track_quat('-Z', 'Y').to_euler()
    return o


def make_mats():
    M = {}
    M['roof'] = pmat('roof', (0.78, 0.3, 0.14), 0.75)
    M['cornice'] = pmat('cornice', (0.96, 0.95, 0.92), 0.7)
    M['glass'] = pmat('glass', (0.03, 0.06, 0.14), 0.15, 0.6)
    M['iron'] = pmat('iron', (0.03, 0.03, 0.035), 0.4, metal=0.5)
    M['trunk'] = pmat('trunk', (0.45, 0.32, 0.2), 0.85)
    M['trunkring'] = pmat('trunkring', (0.33, 0.22, 0.13), 0.85)
    M['leaf'] = pmat('leaf', (0.08, 0.42, 0.12), 0.6)
    M['globe'] = pmat('globe', (1, 1, 1), 0.3, emit=(1.0, 0.92, 0.75), emit_s=0.0)
    M['signboard'] = pmat('signboard', (0.96, 0.93, 0.85), 0.6)
    M['signtext'] = pmat('signtext', (0.55, 0.12, 0.1), 0.5)
    for k, c in (('r', (1, 0.2, 0.25)), ('g', (0.2, 1, 0.4)), ('b', (0.25, 0.6, 1)), ('y', (1, 0.85, 0.2)), ('p', (1, 0.35, 0.85))):
        M['bulb_' + k] = pmat('bulb_' + k, c, 0.3, emit=c, emit_s=2.0)
    M['stone'] = brick_mat('stone', (0.74, 0.65, 0.5), (0.66, 0.57, 0.43), (0.5, 0.44, 0.35), 1.2, 0.85, 0.3, 0.55, vertical=True)
    return M


def plaza(opt=None):
    """Piazza (Mitte bei 0,0). Häuser an drei Seiten, Glockenturm hinten, Meer im Süden (-Y)."""
    opt = opt or {}; rnd = random.Random(opt.get('seed', 7)); M = make_mats()
    # Pflaster: Sandstein-Ziegel + blaues Kachelband (Kreis) + weiße Linie
    ground = box((0, 0, -0.05), (90, 90, 0.1), brick_mat('paving', (0.78, 0.66, 0.5), (0.72, 0.6, 0.45), (0.55, 0.46, 0.35), 1.6, 0.8, 0.5, 0.5), 'ground')
    tiles = brick_mat('bluetile', (0.18, 0.32, 0.62), (0.24, 0.4, 0.72), (0.85, 0.87, 0.9), 3.0, 0.35, 0.5, 0.5)
    for r_in, r_out, m in ((5.0, 9.0, tiles),):
        bpy.ops.mesh.primitive_circle_add(vertices=96, radius=r_out, fill_type='NGON', location=(0, 2, 0.002)); disc = bpy.context.object; S.assign(disc, m)
        bpy.ops.mesh.primitive_circle_add(vertices=96, radius=r_in, fill_type='NGON', location=(0, 2, 0.004)); inner = bpy.context.object
        S.assign(inner, brick_mat('paving2', (0.82, 0.72, 0.56), (0.76, 0.65, 0.5), (0.58, 0.5, 0.38), 2.2, 0.8, 0.5, 0.5))
    bpy.ops.mesh.primitive_torus_add(major_radius=9.15, minor_radius=0.08, location=(0, 2, 0.0)); ring = bpy.context.object; ring.scale.z = 0.1
    S.assign(ring, pmat('whiteline', (0.97, 0.97, 0.97), 0.4))
    # Häuserzeilen
    for i, x in enumerate(range(-24, 25, 8)):
        if abs(x) < 5: continue
        building(x, 26, rnd.choice((7.2, 7.6)), 8, rnd.choice((8.2, 9.4, 11.2)), 0, rnd, M, shop=None)
    for side in (-1, 1):
        for j, y in enumerate(range(-6, 25, 8)):
            shop = opt.get('shop') if (side == 1 and j == 1) else None
            building(side * 20, y, 7.6, 8, rnd.choice((8.2, 9.4, 11.2)), -90 * side, rnd, M, shop=shop)
    # Glockenturm
    tx, ty = opt.get('tower', (0.0, 22.0))
    box((tx, ty, 11), (4, 4, 22), M['stone'], 'tower')
    for z in (6, 12, 18): box((tx, ty, z), (4.3, 4.3, 0.25), M['cornice'])
    box((tx, ty - 2.03, 19.5), (1.4, 0.05, 2.2), M['glass'])
    hip_roof(tx, ty, 22, 4.8, 4.8, 4.5, M['roof'])
    # Palmen, Laternen, Bänke, Lichterketten
    for (x, y) in ((-11, 8), (11, 9), (-12, -4), (12.5, -3), (-6, 17), (7, 17.5)): palm(x, y, rnd.uniform(6.5, 8.5), rnd, M)
    for (x, y) in ((-8, 0), (8, 0), (-8, 12), (8, 12)): lamp_post(x, y, M)
    for (x, y, r) in ((-6, 6, 90), (6, 6, -90)):
        b = box((x, y, 0.45), (2.2, 0.55, 0.08), pmat('bench', (0.55, 0.32, 0.16), 0.7)); b.rotation_euler.z = math.radians(r)
    fairy_lights((-16, 14, 6.5), (16, 14, 6.5), 1.6, M); fairy_lights((-16, 4, 6.2), (16, 4, 6.2), 1.4, M)
    # Meer + ferne Hügel
    sea = box((0, -80, -0.3), (400, 100, 0.1), pmat('sea', (0.02, 0.22, 0.36), 0.05, 0.8), 'sea')
    box((0, -32.5, 0.4), (90, 1.0, 0.9), pmat('wall', (0.93, 0.9, 0.82), 0.8), 'seawall')
    return M


# ---------------------------------------------------------------- Kamera + Render
def camera(pos, look, lens=35, fstop=4.0):
    cam = bpy.data.cameras.new('cam'); cam.lens = lens; cam.dof.use_dof = True; cam.dof.aperture_fstop = fstop
    co = bpy.data.objects.new('cam', cam); bpy.context.collection.objects.link(co); bpy.context.scene.camera = co
    co.location = pos; d = Vector(look) - Vector(pos); co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.dof.focus_distance = d.length
    return co



# ---------------------------------------------------------------- Requisiten
def prop(p, M):
    t = p['type']; at = p.get('at', (0, 0, 0)); at = (at[0], at[1], at[2] if len(at) > 2 else 0.0); rz = math.radians(p.get('rot', 0))
    if t == 'sign':     # Schild auf Pfosten mit Text (Zeilen mit \n)
        e = empty('sign', at); e.rotation_euler.z = rz
        post = S.cyl((0, 0.05, 0.9), 0.04, 1.8, M['iron'], 10); post.parent = e
        bd = box((0, 0, 1.75), (1.6, 0.06, 1.0), pmat('signbd', (0.97, 0.94, 0.86), 0.6)); bd.parent = e; outline(bd, 0.02)
        fr = box((0, 0.01, 1.75), (1.7, 0.05, 1.1), pmat('signfr', (0.5, 0.3, 0.12), 0.6)); fr.parent = e
        lines = p['text'].split('\n'); n = len(lines)
        for i, ln in enumerate(lines):
            tx = S.text3d(ln, (0, 0, 0), 0.2 if i == 0 else 0.13, pmat('signink', tuple(p.get('color', (0.6, 0.08, 0.08))), 0.5)); tx.parent = e
            tx.location = (0, -0.04, 1.75 + (n - 1) * 0.13 - i * 0.27); tx.rotation_euler = (math.radians(90), 0, 0)
    elif t == 'counter':   # Verkaufstresen vor der Bäckerei mit Brot/Croissants
        e = empty('counter', at); e.rotation_euler.z = rz
        b = box((0, 0, 0.38), (2.4, 0.7, 0.76), pmat('ctr', (0.55, 0.32, 0.16), 0.6)); b.parent = e
        top = box((0, 0, 0.78), (2.5, 0.8, 0.05), M['cornice']); top.parent = e
        bread = pmat('bread', (0.72, 0.42, 0.16), 0.6); crois = pmat('crois', (0.85, 0.55, 0.2), 0.5)
        for k in range(5):
            o = sphere((-0.9 + k * 0.42, 0.05, 0.86), (0.16, 0.08, 0.07), bread if k % 2 else crois, 16, 8, 'loaf'); o.parent = e; o.rotation_euler.z = 0.3 * k
    elif t == 'openSign':   # Schild OPEN/CLOSED (mit 'closed_at' Anteil umschaltbar über zwei Objekte)
        e = empty('opensign', at); e.rotation_euler.z = rz
        for label, col in (('OPEN', (0.1, 0.55, 0.2)), ('CLOSED', (0.75, 0.08, 0.08))):
            bd = box((0, 0, 0), (0.9, 0.04, 0.35), pmat('os' + label, col, 0.5)); bd.parent = e; bd.name = 'os_' + label
            tx = S.text3d(label, (0, 0, 0), 0.16, pmat('osink', (0.98, 0.98, 0.98), 0.4)); tx.parent = e; tx.location = (0, -0.03, -0.06)
            tx.rotation_euler = (math.radians(90), 0, 0); tx.name = 'ost_' + label
    elif t == 'chair':
        e = empty('chair', at); e.rotation_euler.z = rz
        m = pmat('chairm', tuple(p.get('color', (0.25, 0.6, 0.65))), 0.5)
        box((0, 0, 0.45), (0.45, 0.42, 0.04), m).parent = e; box((0, 0.2, 0.75), (0.45, 0.04, 0.55), m).parent = e
        for dx in (-0.2, 0.2):
            for dy in (-0.18, 0.18): box((dx, dy, 0.22), (0.03, 0.03, 0.44), M['iron']).parent = e
    elif t == 'snow':   # Schneedecke + Schneehauben
        box((0, 0, 0.02), (90, 90, 0.04), pmat('snowg', (0.92, 0.94, 0.98), 0.7), 'snowground')
    return None


# ---------------------------------------------------------------- Animation
def K(o, f, path='rotation_euler'):
    o.keyframe_insert(path, frame=f)


def pose_arm(J, side, up, fwd=0.0, bend=10.0, twist=0.0):
    """up: Grad seitlich hoch (0 = hängt), fwd: Grad nach vorn (Richtung -Y), bend: Ellbogen."""
    sx = 1 if side == 'L' else -1
    J['arm' + side].rotation_euler = (math.radians(-fwd), math.radians(sx * (10 + up)), math.radians(twist))
    J['elbow' + side].rotation_euler = (math.radians(-bend), 0, 0)


GESTURE = {   # (linker Arm up, fwd, bend), (rechter Arm ...)
    'idle': ((0, 0, 10), (0, 0, 10)), 'talk': ((5, 25, 50), (5, 30, 55)), 'point': ((0, 0, 10), (5, 85, 5)),
    'wave': ((0, 0, 10), (140, 0, 40)), 'shrug': ((60, 30, 90), (60, 30, 90)), 'cheer': ((150, 0, 15), (150, 0, 15)),
    'cross': ((15, 50, 125), (15, 50, 125)), 'hold': ((0, 0, 10), (5, 55, 70)), 'stopwatch': ((0, 0, 10), (10, 70, 95)),
    'think': ((10, 40, 120), (5, 75, 150)), 'facepalm': ((0, 0, 10), (5, 100, 150)), 'beg': ((20, 60, 70), (20, 60, 70)),
    'present': ((45, 40, 20), (45, 40, 20)), 'sleep': ((0, 20, 60), (0, 20, 60)), 'look': ((0, 0, 10), (0, 0, 10)),
}


def gesture(J, kind, f, t, wobble=0.0):
    g = GESTURE.get(kind, GESTURE['idle'])
    for side, (up, fwd, bend) in zip(('L', 'R'), g):
        w = 0.0
        if kind == 'wave' and side == 'R': w = 25 * math.sin(t * 9)
        if kind == 'talk': w = 10 * math.sin(t * 4.3 + (0 if side == 'L' else 1.7))
        if kind == 'cheer': w = 10 * math.sin(t * 8)
        pose_arm(J, side, up + w * (0.3 if kind == 'talk' else 0), fwd + w, bend)
        K(J['arm' + side], f); K(J['elbow' + side], f)


def walk_cycle(J, f, phase, amp=1.0):
    s = math.sin(phase); c = math.cos(phase)
    for side, sg in (('L', 1), ('R', -1)):
        J['leg' + side].rotation_euler = (math.radians(sg * 26 * s * amp), 0, 0)
        J['knee' + side].rotation_euler = (math.radians(max(0, -sg * 38 * c) * amp + 4), 0, 0)
        K(J['leg' + side], f); K(J['knee' + side], f)
        pose_arm(J, side, 0, -sg * 28 * s * amp, 18); K(J['arm' + side], f); K(J['elbow' + side], f)
    J['hip'].location.z = 0.56 + 0.022 * abs(c) * amp; K(J['hip'], f, 'location')


def legs_rest(J, f, sit=False):
    for side in ('L', 'R'):
        J['leg' + side].rotation_euler = (math.radians(-88 if sit else 0), 0, 0)
        J['knee' + side].rotation_euler = (math.radians(88 if sit else 0), 0, 0)
        K(J['leg' + side], f); K(J['knee' + side], f)


def animate_actor(J, a, n, rnd, words_t=None):
    """Keyframes für eine Figur über n Frames. a: at, to, face, do (oder [[do,t0,t1],...]), eyes, mouth, talk, sit, look_at."""
    at = a.get('at', (0, 0)); to = a.get('to'); face = a.get('face', 0)
    root = J['root']; root.rotation_mode = 'XYZ'
    acts = a.get('do', 'idle'); acts = acts if isinstance(acts, list) else [[acts, 0, 1]]
    sit = a.get('sit', False) or any(x[0] in ('sit', 'sleep') for x in acts)
    walk_span = a.get('move', [0.0, 0.85]) if to else None
    blink0 = rnd.uniform(0.5, 2.5)
    mouth_rest = a.get('mouth', 'smile'); eyes = a.get('eyes', 'neutral')
    talk_span = a.get('talk')   # true oder [t0, t1]
    if talk_span is True: talk_span = [0.0, 1.0]
    syl = rnd.uniform(0, 6)
    for f in range(0, n + 1, 1):
        t = f / FPS; u = f / max(1, n)
        # Position / Laufen
        if to and walk_span[0] <= u <= walk_span[1]:
            k = (u - walk_span[0]) / max(1e-6, walk_span[1] - walk_span[0])
            x = at[0] + (to[0] - at[0]) * k; y = at[1] + (to[1] - at[1]) * k
            dx, dy = to[0] - at[0], to[1] - at[1]
            yaw = math.degrees(math.atan2(dx, -dy))
            root.location = (x, y, a.get('z', 0.0)); root.rotation_euler = (0, 0, math.radians(yaw))
            dist = math.hypot(dx, dy) * k
            walk_cycle(J, f + 1, dist / 0.55 * math.pi, 1.0 if not a.get('run') else 1.4)
        else:
            p = to if (to and u > walk_span[1]) else at
            root.location = (p[0], p[1], a.get('z', 0.0)); root.rotation_euler = (0, 0, math.radians(face))
            cur = next((x[0] for x in acts if x[1] <= u <= x[2]), acts[-1][0])
            if cur in ('sit', 'sleep'): legs_rest(J, f + 1, True); J['hip'].location.z = a.get('seat', 0.48) + 0.004 * math.sin(t * 2)
            else:
                legs_rest(J, f + 1, False); J['hip'].location.z = 0.56 + 0.006 * math.sin(t * 2.2)
            K(J['hip'], f + 1, 'location')
            gesture(J, 'idle' if cur in ('sit', 'walk', 'run') else cur, f + 1, t)
            hop = a.get('hop') and cur == 'cheer'
            if hop: root.location.z = a.get('z', 0.0) + abs(math.sin(t * 7)) * 0.18
        K(root, f + 1, 'location'); K(root, f + 1)
        # Kopf: leichtes Nicken/Neigen, beim Reden lebendiger
        talking = talk_span and talk_span[0] <= u <= talk_span[1]
        J['neck'].rotation_euler = (math.radians((4 * math.sin(t * 5.1) if talking else 1.5 * math.sin(t * 1.3)) + a.get('nod', 0)),
                                    math.radians(3 * math.sin(t * 0.9 + syl)), math.radians(a.get('head_turn', 0) + (22 * math.sin(t * 8) if a.get('shake') else 0)))
        K(J['neck'], f + 1)
        # Gesicht: Mimik je Abschnitt, Blinzeln, Mund
        e_now = eyes
        for x in a.get('eyes_seq', []):
            if x[1] <= u <= x[2]: e_now = x[0]
        if e_now not in ('happy', 'sleepy', 'closed', 'wink') and ((t + blink0) % 3.1) < 0.1: e_now = 'closed'
        if any(x[0] == 'sleep' and x[1] <= u <= x[2] for x in acts): e_now = 'closed'
        if talking:
            ph = (t * 9.0 + syl); v = 0.5 + 0.5 * math.sin(ph) * math.sin(ph * 0.37 + 1)
            m_now = 'talk_b' if v > 0.62 else ('talk_a' if v > 0.25 else mouth_rest if mouth_rest in ('smile', 'neutral', 'smirk', 'frown') else 'neutral')
        else:
            m_now = mouth_rest
            for x in a.get('mouth_seq', []):
                if x[1] <= u <= x[2]: m_now = x[0]
        set_face(J, e_now, m_now, f + 1)


# ---------------------------------------------------------------- Zeit/Licht
def lighting(time, M):
    sc = bpy.context.scene
    if time == 'day': world_sky(38, 160, 0.12); sun_light(40, -35, 3.0)
    elif time == 'midnight': world_sky(7, 200, 0.07); sun_light(7, -60, 2.2, (1.0, 0.78, 0.5))
    elif time == 'sunset': world_sky(2.0, 190, 0.22); sun_light(3, 180, 2.2, (1.0, 0.55, 0.3))
    elif time in ('night', 'winter'):
        w = bpy.data.worlds.new('night'); sc.world = w; w.use_nodes = True
        w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.02, 0.035, 0.09, 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0
        sun_light(35, 140, 0.25, (0.6, 0.7, 1.0))
        M['globe'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 25.0
        M['glass'].node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (1.0, 0.7, 0.35, 1)
        M['glass'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 1.2
        for o in [o for o in bpy.data.objects if o.name.startswith('globe')]:
            L = bpy.data.lights.new('lampL', 'POINT'); L.energy = 120; L.color = (1.0, 0.8, 0.5); L.shadow_soft_size = 0.3
            lo = bpy.data.objects.new('lampL', L); bpy.context.collection.objects.link(lo); lo.location = o.location
        for k in ('bulb_r', 'bulb_g', 'bulb_b', 'bulb_y', 'bulb_p'):
            M[k].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 12.0


def snow_fall(n, count=3500, seed=5):
    rnd = random.Random(seed); V, F = [], []; fall = 0.55 * n / FPS + 1
    for _ in range(count):
        x, y, z = rnd.uniform(-14, 14), rnd.uniform(-6, 22), rnd.uniform(0, 8 + fall); r = rnd.uniform(0.012, 0.025); b = len(V)
        V += [(x - r, y, z), (x + r, y, z), (x + r, y, z + 2 * r), (x - r, y, z + 2 * r)]; F.append((b, b + 1, b + 2, b + 3))
    me = bpy.data.meshes.new('snow'); me.from_pydata(V, [], F); o = bpy.data.objects.new('snowfall', me); bpy.context.collection.objects.link(o)
    S.assign(o, pmat('snowflake', (1, 1, 1), 0.6, emit=(0.9, 0.93, 1.0), emit_s=0.6)); o.visible_shadow = False
    o.location.z = 0; K(o, 1, 'location'); o.location.z = -fall + 1; K(o, n, 'location')
    fc = _fcurve_of(o, 'location')
    return o


# ---------------------------------------------------------------- Shot bauen + rendern
def build_shot(case, shot):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    so = dict(case.get('setOpts', {})); so.update(shot.get('setOpts', {}))
    M = plaza(so)
    time = shot.get('time', 'day'); lighting(time, M)
    for p in shot.get('props', []): prop(p, M)
    if time == 'winter':
        prop({'type': 'snow'}, M)
        for o in [o for o in bpy.data.objects if o.name.startswith('Cone')]:
            S.assign(o, pmat('snowroof', (0.93, 0.95, 0.99), 0.7))
    n = int(round(shot['dur'] * FPS)) + 2
    rnd = random.Random(hash(shot['shot']) % 9999)
    cast = case['cast']; Js = {}
    for a in shot.get('actors', []):
        J = character(a['id'] + '_' + shot['shot'], cast[a['id']]); Js[a['id']] = J
        animate_actor(J, a, n, rnd)
    if time == 'winter': snow_fall(n)
    cam = shot['cam']; co = camera(tuple(cam['pos']), tuple(cam['look']), cam.get('lens', 35), cam.get('fstop', 4.0))
    p2 = cam.get('pos2'); l2 = cam.get('look2', cam['look'])
    for f in range(1, n + 1):
        k = (f - 1) / max(1, n - 1); e = k * k * (3 - 2 * k) if cam.get('ease', True) else k
        pos = Vector(cam['pos']).lerp(Vector(p2 or cam['pos']), e); lk = Vector(cam['look']).lerp(Vector(l2), e)
        sh = cam.get('shake', 0.012)
        pos += Vector((sh * math.sin(f * 0.21), sh * 0.5 * math.sin(f * 0.17 + 1), sh * math.sin(f * 0.13 + 2)))
        prev = co.rotation_euler.copy() if f > 1 else None
        q = (lk - pos).to_track_quat('-Z', 'Y')
        co.location = pos; co.rotation_euler = q.to_euler('XYZ', prev) if prev else q.to_euler('XYZ'); co.data.dof.focus_distance = (lk - pos).length   # stetige Winkel (sonst Dreh-Unschärfe)
        K(co, f, 'location'); K(co, f); co.data.keyframe_insert('dof.focus_distance', frame=f)
    for o in bpy.data.objects:   # OPEN/CLOSED-Schild
        if o.name.startswith(('os_', 'ost_')):
            closed = o.name.endswith('CLOSED'); sw = shot.get('closed_at', 2.0 if not shot.get('closed') else -1)
            for f in (1, max(1, int(sw * n)), max(1, int(sw * n)) + 1, n):
                vis = (f / n >= sw) == closed
                o.hide_render = not vis; o.keyframe_insert('hide_render', frame=f)
    return n


def render_shot(case, shot, out, f0, f1, pct, spp):
    n = build_shot(case, shot)
    render_setup(pct, spp); sc = bpy.context.scene
    sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.4; sc.render.use_persistent_data = True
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


def lookdev(out):
    S.reset(); sc = bpy.context.scene
    plaza({'shop': 'BAKERY'})
    world_sky(38, 160, 0.12); sun_light(40, -35, 3.0)
    cast = {
        'baker': {'shirt': (0.97, 0.97, 0.97), 'hat': 'chef', 'apron': (0.95, 0.93, 0.88), 'mustache': True, 'mustache_col': (0.35, 0.22, 0.12)},
        'cop': {'shirt': (0.06, 0.1, 0.28), 'hat': 'cap', 'buttons': True, 'belt': True},
        'mayor': {'shirt': (0.12, 0.12, 0.16), 'hat': 'tophat', 'sash': (0.8, 0.1, 0.12), 'mustache': True},
        'gran': {'shirt': (0.45, 0.25, 0.6), 'bun': True, 'glasses_tag': '_g1e1e22'},
    }
    xs = [-1.5, -0.5, 0.5, 1.5]; faces = [('happy', 'grin'), ('angry', 'frown'), ('smug', 'smirk'), ('surprised', 'oh')]
    for (cid, cfg), x, fc in zip(cast.items(), xs, faces):
        J = character(cid, cfg); J['root'].location = (x, 3, 0); J['root'].rotation_euler.z = math.radians(-x * 8)
        set_face(J, fc[0], fc[1], 1)
    J['armR'].rotation_euler = (math.radians(-70), 0, math.radians(-20))
    camera((0.6, -2.6, 1.35), (0, 3, 1.2), 32, 5.6)
    render(Path(out), 40, 32)


def render_setup(pct=67, spp=32, exposure=-0.6, still=True):
    sc = bpy.context.scene; r = sc.render
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.04
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'; sc.cycles.max_bounces = 5; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 2
    sc.cycles.transparent_max_bounces = 12
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'Medium High Contrast'; sc.view_settings.exposure = exposure
    r.image_settings.file_format = 'PNG'


def render(out, pct=67, spp=32, exposure=-0.6):
    render_setup(pct, spp, exposure); sc = bpy.context.scene
    sc.render.filepath = str(out); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    if sys.argv[1] == 'lookdev':
        lookdev(sys.argv[2])
    else:
        main()
