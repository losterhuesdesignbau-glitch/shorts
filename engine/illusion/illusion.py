"""IMPOSSIBLE – echte 3D-Illusionen, die sich erst durch eine Kamerafahrt auflösen (Blender/Cycles), 9:16.

Lab-Format ab 07.12.2026. Jede Folge: 2 Illusionen à ~7 s, Hook = unmögliches Objekt in Sekunde 0, dann die Auflösung.
  i01  Penrose-Dreieck: drei Balken als offener Pfad; nur aus genau einer Richtung (orthografisch entlang (1,1,1))
       schließt es sich. Der vordere Balken wird entlang der Blickrichtung beschnitten, damit der hintere „davor“ liegt.
  i02  Mehrdeutiger Zylinder (Prinzip nach Sugihara): Rand so berechnet, dass er von vorn als Quadrat und im Spiegel
       (Blick von hinten, gleicher Winkel) als Kreis erscheint. Drehteller dreht ihn um 180° -> die Formen tauschen.

  python illusion.py i01 out 67 32 --case cases/impossible_001.json --range 1-30
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Vector, Matrix  # noqa: E402
import scene as S  # noqa: E402

FPS = 30


def ease(u):
    u = max(0.0, min(1.0, u)); return u * u * (3 - 2 * u)


def ease_io(u):
    """weicher als smoothstep (Kamerafahrten)."""
    u = max(0.0, min(1.0, u)); return 0.5 - 0.5 * math.cos(math.pi * u)


def seg(f, f0, f1):
    return (f - f0) / max(1, f1 - f0)


# ---------------------------------------------------------------- Materialien
def face_mat(name, cx, cy, cz, rough=0.55, coat=0.15):
    """Farbe nach Objekt-Normale (wie Isometrie-Illustration): jede Seitenrichtung hat ihre Pastellfarbe."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Normal'], sep.inputs[0])
    acc = None
    for ax, col in zip(('X', 'Y', 'Z'), (cx, cy, cz)):
        sq = nt.nodes.new('ShaderNodeMath'); sq.operation = 'MULTIPLY'
        nt.links.new(sep.outputs[ax], sq.inputs[0]); nt.links.new(sep.outputs[ax], sq.inputs[1])
        sc = nt.nodes.new('ShaderNodeVectorMath'); sc.operation = 'SCALE'; sc.inputs[0].default_value = col
        nt.links.new(sq.outputs[0], sc.inputs['Scale'])
        if acc is None: acc = sc
        else:
            ad = nt.nodes.new('ShaderNodeVectorMath'); ad.operation = 'ADD'
            nt.links.new(acc.outputs[0], ad.inputs[0]); nt.links.new(sc.outputs[0], ad.inputs[1]); acc = ad
    nt.links.new(acc.outputs[0], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = rough; P.inputs['Coat Weight'].default_value = coat
    return m


def gradient_world(top, bottom):
    """Bildschirmfester Verlauf (Fenster-Koordinaten) – bleibt beim Drehen gleich."""
    w = bpy.data.worlds.new('w'); bpy.context.scene.world = w; w.use_nodes = True; nt = w.node_tree
    bg = nt.nodes['Background']; tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Window'], sep.inputs[0])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (*bottom, 1); ramp.color_ramp.elements[1].color = (*top, 1)
    nt.links.new(sep.outputs['Y'], ramp.inputs['Fac'])
    # Kamera sieht den Verlauf, Licht kommt aus einer festen, weichen Farbe
    lp = nt.nodes.new('ShaderNodeLightPath'); mix = nt.nodes.new('ShaderNodeMixRGB')
    mix.inputs['Color1'].default_value = (0.32, 0.30, 0.33, 1)
    nt.links.new(lp.outputs['Is Camera Ray'], mix.inputs['Fac']); nt.links.new(ramp.outputs['Color'], mix.inputs['Color2'])
    nt.links.new(mix.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0
    return w


def ortho_cam(scale):
    cam = bpy.data.cameras.new('cam'); cam.type = 'ORTHO'; cam.ortho_scale = scale; cam.clip_start = 0.1; cam.clip_end = 200
    co = S.link(bpy.data.objects.new('cam', cam)); bpy.context.scene.camera = co
    return co


def aim(co, pos, forward, up):
    f = Vector(forward).normalized(); u = Vector(up); u = (u - u.dot(f) * f).normalized(); r = f.cross(u)
    M = Matrix(((r.x, u.x, -f.x), (r.y, u.y, -f.y), (r.z, u.z, -f.z)))
    co.matrix_world = Matrix.Translation(Vector(pos)) @ M.to_4x4()


def box(name, mn, mx, m=None):
    bpy.ops.mesh.primitive_cube_add(); o = bpy.context.object; o.name = name
    o.scale = [(b - a) / 2 for a, b in zip(mn, mx)]; o.location = [(a + b) / 2 for a, b in zip(mn, mx)]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if m: S.assign(o, m)
    return o


def hull(name, pts):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    for p in pts: bm.verts.new(p)
    res = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    bmesh.ops.delete(bm, geom=[v for v in res['geom_interior'] if isinstance(v, bmesh.types.BMVert)], context='VERTS')
    bm.to_mesh(me); bm.free()
    return S.link(bpy.data.objects.new(name, me))


def cut(target, cutter):
    md = target.modifiers.new('cut', 'BOOLEAN'); md.operation = 'DIFFERENCE'; md.object = cutter; md.solver = 'EXACT'
    bpy.context.view_layer.objects.active = target; target.select_set(True)
    bpy.ops.object.modifier_apply(modifier='cut'); target.select_set(False)
    bpy.data.objects.remove(cutter, do_unlink=True)


def render(out, pct, spp, exposure=0.0, view='Standard'):
    """Wie S.render, aber mit wählbarer Farbdarstellung (Standard = klare Grafik-Pastelltöne)."""
    sc = bpy.context.scene; r = sc.render
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 8; sc.cycles.glossy_bounces = 6; sc.cycles.diffuse_bounces = 3; sc.cycles.transmission_bounces = 4
    sc.view_settings.view_transform = view if view != 'Punchy' else 'AgX'
    if view == 'Punchy': sc.view_settings.look = 'AgX - Punchy'
    sc.view_settings.exposure = exposure
    r.filepath = str(out); r.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------- i01 Penrose-Dreieck
L_, W_ = 5.0, 1.0
D = Vector((1, 1, 1)).normalized()


def build_penrose(case):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    cfg = case['penrose']
    gradient_world(tuple(cfg['bg_top']), tuple(cfg['bg_bottom']))
    m = face_mat('beams', tuple(cfg['col_x']), tuple(cfg['col_y']), tuple(cfg['col_z']))
    L, w = L_, W_
    A = box('A', (0, 0, 0), (L, w, w), m)
    B = box('B', (L - w, w, 0), (L, L, w), m)
    C = box('C', (L - w, L - w, w), (L, L, L), m)
    # Teil von C entfernen, der (in Blickrichtung) vor dem Körper von A liegt -> A erscheint an der falschen Ecke vorn
    body = [Vector((x, y, z)) for x in (w, L) for y in (0, w) for z in (0, w)]
    cutter = hull('sweep', body + [p + D * 60 for p in body])
    cut(C, cutter)
    # Drehpunkt: Schwerpunkt der drei Eckwürfel
    c3 = (Vector((w / 2, w / 2, w / 2)) + Vector((L - w / 2, w / 2, w / 2)) + Vector((L - w / 2, L - w / 2, w / 2))) / 3
    piv = S.link(bpy.data.objects.new('piv', None)); piv.location = c3
    for o in (A, B, C):
        o.parent = piv; o.matrix_parent_inverse = Matrix.Translation(-c3)
    # Licht: Sonne genau aus Blickrichtung (Schatten fallen unsichtbar nach hinten) + weiches Fülllicht
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 2.2; sun.angle = math.radians(0.5); sun.use_shadow = False
    so = S.link(bpy.data.objects.new('sun', sun)); so.rotation_euler = (-D).to_track_quat('-Z', 'Y').to_euler()
    co = ortho_cam(cfg['ortho'])
    up = Vector((1, -1, 0)).normalized()     # Spitze des Dreiecks nach oben
    if cfg.get('apex_down'): up = -up
    return {'piv': piv, 'cam': co, 'center': c3, 'up': up, 'cfg': cfg}


def _cam_q(fwd, up):
    f = Vector(fwd).normalized(); u = Vector(up); u = (u - u.dot(f) * f).normalized(); r = f.cross(u)
    return Matrix(((r.x, u.x, -f.x), (r.y, u.y, -f.y), (r.z, u.z, -f.z))).to_quaternion()


def key_penrose(st, f):
    """Kamera-Schlüssel [Frame, Blickrichtung, Oben, Zielpunkt, Zoom]: 'magic' = exakt entlang -D (Dreieck geschlossen)."""
    cfg = st['cfg']; co = st['cam']
    keys = []
    for fr, fwd, up, tgt, zm in cfg['cam']:
        if fwd == 'magic': fwd, up, tgt = -D, st['up'], st['center']
        keys.append((fr, _cam_q(fwd, up), Vector(tgt), zm))
    k0 = keys[0]; k1 = keys[0]
    for k in keys:
        if f >= k[0]: k0 = k
    nxt = [k for k in keys if k[0] > k0[0]]; k1 = nxt[0] if nxt else k0
    u = ease_io(seg(f, k0[0], k1[0])) if k1 is not k0 else 0.0
    q = k0[1].slerp(k1[1], u); tgt = k0[2].lerp(k1[2], u); zm = k0[3] + (k1[3] - k0[3]) * u
    fwd = q @ Vector((0, 0, -1))
    co.matrix_world = Matrix.Translation(tgt - fwd * 40) @ q.to_matrix().to_4x4()
    co.data.ortho_scale = cfg['ortho'] * zm
    co.keyframe_insert('location', frame=f); co.keyframe_insert('rotation_euler', frame=f); co.data.keyframe_insert('ortho_scale', frame=f)


# ---------------------------------------------------------------- i02 Mehrdeutiger Zylinder vor einem Spiegel
def rim_points(alpha, n=240, m=40):
    """Geschlossene Randkurve: von vorn (Blick +y, Neigung alpha) Quadrat [-1,1]², von hinten (Spiegel) Kreis r=1."""
    sa, ca = math.sin(alpha), math.cos(alpha)
    F, N = [], []
    for k in range(n + 1):
        x = -1 + 2 * k / n; s = math.sqrt(max(0.0, 1 - x * x))
        F.append((x, (1 + s) / (2 * sa), (1 - s) / (2 * ca)))
        N.append((x, -(1 + s) / (2 * sa), (s - 1) / (2 * ca)))
    def endseg(x):   # gerades Stück am Ende: von N nach F
        return [(x, (-1 + 2 * t / m) / (2 * sa), (-1 + 2 * t / m) / (2 * ca)) for t in range(1, m)]
    return F + endseg(1)[::-1] + N[::-1] + endseg(-1)


def ambiguous_object(alpha, z_base, m_out, thick=0.06):
    pts = rim_points(alpha)
    me = bpy.data.meshes.new('amb'); bm = bmesh.new()
    top = [bm.verts.new(p) for p in pts]; bot = [bm.verts.new((p[0], p[1], z_base)) for p in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((top[i], top[j], bot[j], bot[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me); bm.free()
    o = S.link(bpy.data.objects.new('amb', me)); S.assign(o, m_out)
    sd = o.modifiers.new('sd', 'SOLIDIFY'); sd.thickness = thick; sd.offset = 0.0
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.modifier_apply(modifier='sd'); o.select_set(False)
    return o


def build_mirror(case):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    cfg = case['mirror']; alpha = math.radians(cfg['alpha']); zb = cfg['z_base']; ym = cfg['mirror_y']
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (*cfg['world'], 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.6
    floor = S.mat('floor', **{'Base Color': (*cfg['floor'], 1), 'Roughness': 0.6})
    wall = S.mat('wall', **{'Base Color': (*cfg['wall'], 1), 'Roughness': 0.8})
    frame = S.mat('frame', **{'Base Color': (*cfg['frame'], 1), 'Roughness': 0.35, 'Coat Weight': 0.4})
    mirror = S.mat('mirror', **{'Base Color': (0.93, 0.94, 0.95, 1), 'Metallic': 1.0, 'Roughness': 0.0})
    disc = S.mat('disc', **{'Base Color': (*cfg['disc'], 1), 'Roughness': 0.4, 'Coat Weight': 0.3})
    obj = S.mat('obj', **{'Base Color': (*cfg['object'], 1), 'Roughness': 0.38, 'Coat Weight': 0.5, 'Coat Roughness': 0.1})
    S.cube((0, -10, zb - 0.05), (40, 40, 0.05), floor, 'floor')
    S.cube((0, ym + 0.12, zb + 8), (40, 0.05, 8), wall, 'wall')
    hw, top = cfg['mirror_halfwidth'], cfg['mirror_top']
    S.cube((0, ym + 0.02, (zb + top) / 2 + 0.06), (hw, 0.02, (top - zb) / 2), mirror, 'mirror')
    fw = 0.12
    S.cube((0, ym, top + fw / 2 + 0.06), (hw + fw, 0.06, fw / 2), frame, 'ftop')
    for sx in (-1, 1): S.cube((sx * (hw + fw / 2), ym - 0.004, (zb + top) / 2 + 0.06), (fw / 2 - 0.002, 0.058, (top - zb) / 2 - 0.002), frame, f'fs{sx}')
    S.cube((0, ym, zb + 0.06), (hw + fw, 0.07, 0.06), frame, 'fbot')
    turn = S.cyl((0, 0, zb + 0.03), cfg['disc_r'], 0.06, disc, 96); turn.name = 'turn'
    piv = S.link(bpy.data.objects.new('piv', None)); piv.location = (0, 0, 0)
    a = ambiguous_object(alpha, zb + 0.06, obj)
    a.parent = piv
    for k, (x, y, z, e, col) in enumerate(cfg['lights']):
        S.light('AREA', (x, y, z), e, tuple(col), rot=(0, 0, 0), size=3.0, name=f'L{k}')
        lo = bpy.data.objects[f'L{k}']; lo.rotation_euler = (Vector((0, 0, 0)) - Vector((x, y, z))).to_track_quat('-Z', 'Y').to_euler()
    co = ortho_cam(cfg['ortho'])
    return {'piv': piv, 'cam': co, 'turn': turn, 'cfg': cfg, 'alpha': alpha}


def key_mirror(st, f):
    cfg = st['cfg']; piv, co = st['piv'], st['cam']
    rot = 0.0
    for a0, a1, f0, f1 in cfg['turns']:
        if f >= f0: rot = a0 + (a1 - a0) * ease_io(seg(f, f0, f1))
    piv.rotation_euler = (0, 0, math.radians(rot)); st['turn'].rotation_euler = (0, 0, math.radians(rot))
    yaw, el = 0.0, cfg['alpha']
    for y0, y1, e0, e1, f0, f1 in cfg['cam_moves']:   # Kamera um die Hochachse + Neigung
        if f >= f0:
            u = ease_io(seg(f, f0, f1)); yaw = y0 + (y1 - y0) * u; el = e0 + (e1 - e0) * u
    ya, ea = math.radians(yaw), math.radians(el)
    fwd = Vector((math.sin(ya) * math.cos(ea), math.cos(ya) * math.cos(ea), -math.sin(ea)))
    tgt = Vector(cfg['target'])
    z0, z1 = cfg['zoom']
    co.data.ortho_scale = cfg['ortho'] * (z0 + (z1 - z0) * ease(f / cfg['frames']))
    aim(co, tgt - fwd * 30, fwd, (0, 0, 1))
    for o, p in ((piv, 'rotation_euler'), (st['turn'], 'rotation_euler'), (co, 'location'), (co, 'rotation_euler')):
        o.keyframe_insert(p, frame=f)
    co.data.keyframe_insert('ortho_scale', frame=f)


# ---------------------------------------------------------------- Render
BUILD = {'i01': (build_penrose, key_penrose), 'i02': (build_mirror, key_mirror)}


def render_range(case, shot, out, f0, f1, pct, spp):
    build, key = BUILD[shot]
    st = build(case)
    for f in range(max(1, f0 - 1), f1 + 2): key(st, f)
    sc = bpy.context.scene; sc.render.use_persistent_data = True
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        cfg = case['penrose' if shot == 'i01' else 'mirror']
        render(out / f'{f:04d}.png', pct, spp, cfg.get('exposure', 0.0), cfg.get('view', 'Standard'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', nargs='?', type=int, default=67)
    ap.add_argument('spp', nargs='?', type=int, default=32)
    ap.add_argument('--case', required=True); ap.add_argument('--range')
    a = ap.parse_args()
    case = json.loads(Path(a.case).read_text())
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    n = math.ceil(shot['dur'] * FPS) + 1
    f0, f1 = (map(int, a.range.split('-')) if a.range else (1, n))
    render_range(case, a.shot, Path(a.out) / a.shot, f0, min(f1, n), a.pct, a.spp)


if __name__ == '__main__':
    main()
