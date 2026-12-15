"""KINETIC – Umgebung & 3D-Infografik-Bausteine (Wolken, Inseln, Hafen, Schlepper, Möwen, Kielwasser,
3D-Texte, Maßlinien, Pfeile, Vergleichsobjekte). Stil: vereinfachte, aber sauber gestaltete 3D-Welt."""
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector, noise

from trains import FPS, box, cyl, empty, key, light, link, mat, n_, nodes, noisy, rod, sph

YEL = (1.0, 0.76, 0.06)
FONT = Path(__file__).resolve().parent / 'fonts' / 'Poppins-Bold.ttf'


def emit(name, col, strength=3.0):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    e = n_(nd, 'ShaderNodeEmission'); e.inputs['Color'].default_value = (*col, 1); e.inputs['Strength'].default_value = strength
    lk.new(e.outputs[0], out.inputs['Surface']); return m


def haze_mat(name, col, dist_col=(0.72, 0.8, 0.88), amount=0.55, rough=0.9):
    """Material, das mit Abstand zur Kamera in Dunst-Farbe übergeht (billiger Luftperspektive-Effekt)."""
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = rough
    cp = n_(nd, 'ShaderNodeCameraData'); mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 200; mr.inputs['From Max'].default_value = 3500
    lk.new(cp.outputs['View Z Depth'], mr.inputs['Value'])
    ml = n_(nd, 'ShaderNodeMath'); ml.operation = 'MULTIPLY'; ml.inputs[1].default_value = amount; lk.new(mr.outputs[0], ml.inputs[0])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (*col, 1); mx.inputs['B'].default_value = (*dist_col, 1)
    lk.new(ml.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color'])
    em = n_(nd, 'ShaderNodeEmission'); lk.new(mx.outputs['Result'], em.inputs['Color']); lk.new(ml.outputs[0], em.inputs['Strength'])
    ad = n_(nd, 'ShaderNodeAddShader'); lk.new(P.outputs[0], ad.inputs[0]); lk.new(em.outputs[0], ad.inputs[1]); lk.new(ad.outputs[0], out.inputs['Surface'])
    return m


# ------------------------------------------------------------------ Umgebung
def clouds(n=26, seed=4, rmin=700, rmax=2600, zmin=180, zmax=420, behind=None):
    rr = random.Random(seed)
    cm = bpy.data.materials.new('cloud'); nt, nd, lk = nodes(cm); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (0.95, 0.96, 0.98, 1); P.inputs['Roughness'].default_value = 1.0
    em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.86, 0.9, 0.96, 1); em.inputs['Strength'].default_value = 0.45
    ad = n_(nd, 'ShaderNodeAddShader'); lk.new(P.outputs[0], ad.inputs[0]); lk.new(em.outputs[0], ad.inputs[1]); lk.new(ad.outputs[0], out.inputs['Surface'])
    for i in range(n):
        a = rr.uniform(0, 2 * math.pi) if behind is None else rr.uniform(behind - 1.1, behind + 1.1)
        r = rr.uniform(rmin, rmax); cx, cy, cz = math.cos(a) * r, math.sin(a) * r, rr.uniform(zmin, zmax)
        s = rr.uniform(50, 120)
        for j in range(rr.randint(5, 9)):
            o = sph('cloud', (cx + rr.uniform(-1.4, 1.4) * s, cy + rr.uniform(-0.5, 0.5) * s, cz + rr.uniform(-0.1, 0.35) * s),
                    (s * rr.uniform(0.5, 0.9), s * rr.uniform(0.4, 0.7), s * rr.uniform(0.25, 0.45)), cm, seg=16)
            o.visible_shadow = False


def islands(n=6, seed=7, rmin=1800, rmax=3200, behind=math.pi / 2, spread=1.2):
    rr = random.Random(seed)
    for i in range(n):
        a = behind + rr.uniform(-spread, spread); r = rr.uniform(rmin, rmax)
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=20, size=1, location=(math.cos(a) * r, math.sin(a) * r, -2))
        g = bpy.context.object; w = rr.uniform(400, 900); d = rr.uniform(150, 300); h = rr.uniform(60, 160)
        g.scale = (w, d, 1); bpy.ops.object.transform_apply(scale=True); g.rotation_euler.z = a + math.pi / 2
        for v in g.data.vertices:
            u = 1 - min(1, (abs(v.co.x) / (w / 2)) ** 2 + (abs(v.co.y) / (d / 2)) ** 2)
            v.co.z = max(0.0, u) ** 0.7 * h * (0.75 + 0.25 * noise.noise(Vector((v.co.x / 120, v.co.y / 120, i)))) - 2
        for p in g.data.polygons: p.use_smooth = True
        g.data.materials.append(haze_mat(f'isle{i}', (0.2, 0.32, 0.18), amount=0.75))


def gulls(n=6, center=(0, 0, 25), radius=30, n_frames=120, seed=2):
    rr = random.Random(seed); m = mat('gull', (0.92, 0.92, 0.9), 0.7)
    for i in range(n):
        g = empty('gull'); a0 = rr.uniform(0, 6.28); r = radius * rr.uniform(0.6, 1.2); h = center[2] + rr.uniform(-6, 8); w = rr.uniform(0.25, 0.45) * (1 if i % 2 else -1)
        for s in (-1, 1): box('wing', (0, s * 0.55, 0), (0.35, 1.1, 0.04), m, g, rot=(s * 0.35, 0, 0))
        box('gbody', (0, 0, 0), (0.6, 0.16, 0.16), m, g)
        for f in range(1, n_frames + 1, 3):
            a = a0 + w * f / FPS
            g.location = (center[0] + math.cos(a) * r, center[1] + math.sin(a) * r, h + math.sin(f * 0.2 + i) * 0.6)
            g.rotation_euler = (math.sin(f * 0.9 + i) * 0.25, 0, a + math.pi / 2 * (1 if w > 0 else -1))
            g.keyframe_insert('location', frame=f); g.keyframe_insert('rotation_euler', frame=f)


def wake(length=180, width=40, loc=(0, 0, 0.05), rot_z=0.0, parent=None, strength=0.9):
    """weiße Kielwasser-Fläche, die nach hinten ausläuft (Objektkoordinate x: 0 = Heck … -1 = Ende)"""
    m = bpy.data.materials.new('wake'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    tr = n_(nd, 'ShaderNodeBsdfTransparent'); P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (0.95, 0.97, 0.98, 1); P.inputs['Roughness'].default_value = 0.6
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 14; nz.inputs['Detail'].default_value = 8; lk.new(tc.outputs['Generated'], nz.inputs['Vector'])
    mx_y = n_(nd, 'ShaderNodeMath'); mx_y.operation = 'SUBTRACT'; mx_y.inputs[1].default_value = 0.5; lk.new(sp.outputs['Y'], mx_y.inputs[0])
    ab = n_(nd, 'ShaderNodeMath'); ab.operation = 'ABSOLUTE'; lk.new(mx_y.outputs[0], ab.inputs[0])
    edge = n_(nd, 'ShaderNodeMapRange'); edge.inputs['From Min'].default_value = 0.5; edge.inputs['From Max'].default_value = 0.1; lk.new(ab.outputs[0], edge.inputs['Value'])
    fade = n_(nd, 'ShaderNodeMath'); fade.operation = 'POWER'; fade.inputs[1].default_value = 1.6; lk.new(sp.outputs['X'], fade.inputs[0])
    m1 = n_(nd, 'ShaderNodeMath'); m1.operation = 'MULTIPLY'; lk.new(edge.outputs[0], m1.inputs[0]); lk.new(fade.outputs[0], m1.inputs[1])
    m2 = n_(nd, 'ShaderNodeMath'); m2.operation = 'MULTIPLY'; lk.new(m1.outputs[0], m2.inputs[0]); lk.new(nz.outputs['Fac'], m2.inputs[1])
    m3 = n_(nd, 'ShaderNodeMath'); m3.operation = 'MULTIPLY'; m3.inputs[1].default_value = strength * 2.2; lk.new(m2.outputs[0], m3.inputs[0])
    cl = n_(nd, 'ShaderNodeClamp'); lk.new(m3.outputs[0], cl.inputs['Value'])
    mix = n_(nd, 'ShaderNodeMixShader'); lk.new(cl.outputs[0], mix.inputs[0]); lk.new(tr.outputs[0], mix.inputs[1]); lk.new(P.outputs[0], mix.inputs[2])
    lk.new(mix.outputs[0], out.inputs['Surface'])
    if hasattr(m, 'blend_method'): m.blend_method = 'BLEND'
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc); o = bpy.context.object; o.name = 'wake'
    o.scale = (length, width, 1); bpy.ops.object.transform_apply(scale=True)
    for v in o.data.vertices: v.co.x -= length / 2
    o.rotation_euler.z = rot_z; o.data.materials.append(m); o.visible_shadow = False
    if parent: o.parent = parent; o.matrix_parent_inverse.identity()   # loc ist relativ zum Schiff
    return o


def buoy(loc, col=(0.75, 0.08, 0.05)):
    m = mat('buoy', col, 0.5); b = empty('buoy', loc)
    cyl('bbody', (loc[0], loc[1], loc[2] + 0.6), 0.9, 1.6, m, b, verts=20)
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.6, depth=1.6, location=(loc[0], loc[1], loc[2] + 2.2)); c = bpy.context.object; c.data.materials.append(m)
    c.parent = b; c.matrix_parent_inverse = b.matrix_world.inverted()
    return b


def tug(name='tug', col=(0.12, 0.2, 0.42)):
    R = empty(name)
    hull = mat('tughull', col, 0.45, coat=0.3); red = mat('tugred', (0.5, 0.07, 0.04), 0.6); white = mat('tugwh', (0.9, 0.9, 0.88), 0.45)
    dark = mat('tugdk', (0.05, 0.05, 0.05), 0.5); glass = mat('tugglass', (0.03, 0.05, 0.08), 0.05); tire = mat('tire', (0.03, 0.03, 0.03), 0.8)
    sph('thull', (0, 0, -0.2), (14, 5.2, 2.8), hull, R, seg=24)
    box('tdeck', (0, 0, 1.6), (25, 9.4, 0.3), mat('tugdeck', (0.35, 0.3, 0.25), 0.8), R)
    box('tbot', (0, 0, -1.4), (27, 9, 1.6), red, R, bevel=0.6)
    box('house', (3, 0, 3.4), (9, 7, 3.4), white, R, bevel=0.15)
    box('wheel', (4, 0, 6.2), (6, 7.6, 2.2), white, R, bevel=0.15)
    box('wwin', (7.05, 0, 6.4), (0.1, 7, 1.0), glass, R); box('wwin2', (4, 3.85, 6.4), (5, 0.1, 1.0), glass, R); box('wwin3', (4, -3.85, 6.4), (5, 0.1, 1.0), glass, R)
    cyl('stack', (-0.5, 0, 6.5), 0.7, 4.0, dark, R, verts=16)
    rod('mast', (5, 0, 7.3), (5, 0, 11.0), 0.08, white, R, verts=6)
    for x in range(-10, 12, 3):
        for s in (-1, 1): cyl('fender', (x, s * 4.9, 1.0), 0.55, 0.5, tire, R, rot=(math.pi / 2, 0, 0), verts=12)
    return R


def harbor(y0=260, x0=-500, x1=500, seed=3):
    """Kai mit Containerstapeln, Containerbrücken, Hallen, Lichtmasten und Hügeln dahinter"""
    rr = random.Random(seed)
    conc = noisy('quay', (0.5, 0.5, 0.48), (0.6, 0.6, 0.58), 0.1, 0.9)
    box('quay', ((x0 + x1) / 2, y0 + 70, 0.5), (x1 - x0, 140, 6), conc)
    box('quayedge', ((x0 + x1) / 2, y0 + 0.5, 2.6), (x1 - x0, 1.2, 0.8), mat('qedge', (0.85, 0.7, 0.1), 0.6))
    cols = [(0.6, 0.15, 0.08), (0.1, 0.25, 0.55), (0.15, 0.45, 0.25), (0.75, 0.55, 0.1), (0.55, 0.55, 0.55), (0.35, 0.1, 0.35)]
    cms = [haze_mat(f'cont{i}', c, amount=0.5, rough=0.7) for i, c in enumerate(cols)]
    for bx in range(int(x0) + 40, int(x1) - 40, 38):
        for by in (y0 + 45, y0 + 75):
            hgt = rr.randint(1, 4)
            for lvl in range(hgt):
                for rowi in range(3):
                    box('cont', (bx + rowi * 0, by + rowi * 2.6 - 2.6, 3.6 + lvl * 2.6 + 1.3), (12.2, 2.45, 2.55), rr.choice(cms))
    crane_m = haze_mat('crane', (0.85, 0.3, 0.06), amount=0.5, rough=0.6)
    for cx in range(int(x0) + 120, int(x1) - 60, 170):
        for dx in (-9, 9):
            for dy in (8, 30): box('cleg', (cx + dx, y0 + dy, 22), (1.6, 1.6, 40), crane_m)
        box('cbeam', (cx, y0 + 19, 43), (20, 26, 2.5), crane_m)
        box('cboom', (cx, y0 - 20, 46), (3, 110, 2.2), crane_m)
        box('ccab', (cx, y0 + 6, 40), (4, 4, 3), haze_mat('ccab', (0.9, 0.9, 0.88), amount=0.5))
    hall = haze_mat('hall', (0.75, 0.74, 0.7), amount=0.5)
    for k in range(6):
        hx = x0 + 60 + k * (x1 - x0 - 120) / 5
        box('hall', (hx, y0 + 125, 10), (rr.uniform(50, 80), 26, rr.uniform(12, 20)), hall)
    lm = haze_mat('lmast', (0.3, 0.3, 0.3), amount=0.5)
    for k in range(8): cyl('lmast', (x0 + 40 + k * (x1 - x0 - 80) / 7, y0 + 100, 17), 0.4, 34, lm, verts=8)
    # Stadt & Hügel dahinter
    bm = [haze_mat(f'bld{i}', c, amount=0.7) for i, c in enumerate(((0.8, 0.78, 0.72), (0.65, 0.66, 0.68), (0.7, 0.6, 0.5)))]
    for k in range(60):
        x = rr.uniform(x0 - 200, x1 + 200); y = rr.uniform(y0 + 170, y0 + 420)
        box('bld', (x, y, 0), (rr.uniform(14, 35), rr.uniform(14, 35), rr.uniform(15, 70) * 2), rr.choice(bm))
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=20, size=1, location=((x0 + x1) / 2, y0 + 900, 0)); g = bpy.context.object
    g.scale = (3000, 900, 1); bpy.ops.object.transform_apply(scale=True)
    for v in g.data.vertices:
        v.co.z = max(0, (v.co.y + 450) / 900) * 200 * (0.6 + 0.4 * noise.noise(Vector((v.co.x / 400, v.co.y / 300, 1))))
    for p in g.data.polygons: p.use_smooth = True
    g.data.materials.append(haze_mat('hills', (0.22, 0.33, 0.18), amount=0.8))


# ------------------------------------------------------------------ Infografik
def text3d(txt, loc, size=2.0, col=YEL, rot=(math.pi / 2, 0, 0), align='CENTER', strength=2.5, extrude=0.0, name='txt', parent=None):
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = txt; cu.size = size; cu.align_x = align; cu.align_y = 'CENTER'; cu.extrude = extrude
    if FONT.exists():
        cu.font = bpy.data.fonts.load(str(FONT), check_existing=True)
    o = link(bpy.data.objects.new(name, cu)); o.location = loc; o.rotation_euler = rot
    o.data.materials.append(emit(name + 'm', col, strength))
    o.visible_shadow = False
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def measure(p0, p1, label, n, t_in=0.0, t_len=0.6, col=YEL, offset=(0, 0, 0), size=None, face_rot=(math.pi / 2, 0, 0), thick=None, label_off=None):
    """Maßlinie von p0 nach p1 mit Endstrichen, wächst ab t_in (Sek.) auf; Beschriftung blendet ein."""
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0; L = d.length
    th = thick or max(0.05, L / 160); m = emit('meas', col, 3.0)
    root = empty('measure', p0)
    line = rod('mline', p0, p1, th, m)
    line.parent = root; line.matrix_parent_inverse = root.matrix_world.inverted()
    side = d.cross(Vector((0, -1, 0))) if abs(d.normalized().y) < 0.9 else d.cross(Vector((1, 0, 0)))
    side = side.normalized() * (L * 0.04 + th * 6)
    for p in (p0, p1):
        t = rod('mtick', p - side, p + side, th, m); t.parent = root; t.matrix_parent_inverse = root.matrix_world.inverted()
    f0 = 1 + int(t_in * FPS); f1 = f0 + int(t_len * FPS)
    root.scale = (0.001, 0.001, 0.001); root.keyframe_insert('scale', frame=1); root.keyframe_insert('scale', frame=f0)
    root.scale = (1, 1, 1); root.keyframe_insert('scale', frame=f1)
    lo = label_off if label_off is not None else (side.normalized() * (L * 0.12 + 1.0))
    tx = text3d(label, (p0 + p1) / 2 + Vector(lo) + Vector(offset), size or max(1.0, L * 0.09), col, face_rot)
    tx.scale = (0.001, 0.001, 0.001); tx.keyframe_insert('scale', frame=1); tx.keyframe_insert('scale', frame=f1 - 2)
    tx.scale = (1, 1, 1); tx.keyframe_insert('scale', frame=f1 + 4)
    return root, tx


def arrow(p0, p1, col=(1, 1, 1), r=None, name='arrow', strength=2.5):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0; L = d.length; r = r or L * 0.06
    m = emit(name + 'm', col, strength); root = empty(name, p0)
    s = rod('ashaft', p0, p0 + d * 0.72, r, m); s.parent = root; s.matrix_parent_inverse = root.matrix_world.inverted()
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=r * 2.6, depth=L * 0.3, location=p0 + d * 0.85); c = bpy.context.object
    c.rotation_mode = 'QUATERNION'; c.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized()); c.data.materials.append(m)
    c.parent = root; c.matrix_parent_inverse = root.matrix_world.inverted()
    for o in (s, c): o.visible_shadow = False
    return root


def pop(obj, f0, f1, f_out=None, f_out_end=None):
    obj.scale = (0.001, 0.001, 0.001); obj.keyframe_insert('scale', frame=1); obj.keyframe_insert('scale', frame=max(1, f0))
    obj.scale = (1, 1, 1); obj.keyframe_insert('scale', frame=f1)
    if f_out:
        obj.keyframe_insert('scale', frame=f_out); obj.scale = (0.001, 0.001, 0.001); obj.keyframe_insert('scale', frame=f_out_end)


def curved_arrow(center, radius, a0, a1, col=YEL, r=0.6, plane='XZ', name='carrow'):
    """Bogen-Pfeil (z. B. 90° Kippen) in der XZ-Ebene um center"""
    pts = []; N = 24
    for i in range(N + 1):
        a = a0 + (a1 - a0) * i / N
        pts.append(Vector((center[0] + math.cos(a) * radius, center[1], center[2] + math.sin(a) * radius)))
    m = emit(name + 'm', col, 3.0); root = empty(name, center)
    for p, q in zip(pts[:-1], pts[1:]):
        o = rod('arc', p, q, r, m, verts=8); o.parent = root; o.matrix_parent_inverse = root.matrix_world.inverted(); o.visible_shadow = False
    d = (pts[-1] - pts[-2]).normalized()
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=r * 3, depth=r * 7, location=pts[-1] + d * r * 3); c = bpy.context.object
    c.rotation_mode = 'QUATERNION'; c.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d); c.data.materials.append(m)
    c.parent = root; c.matrix_parent_inverse = root.matrix_world.inverted(); c.visible_shadow = False
    return root


def skyscraper(loc, w=25, h=93, name='tower'):
    R = empty(name, loc)
    m = mat('tower', (0.55, 0.6, 0.66), 0.3, 0.3); glass = emit('twin', (0.95, 0.85, 0.6), 0.6)
    box('tbody', (loc[0], loc[1], loc[2] + h / 2), (w, w, h), m, R)
    floors = int(h / 3.1)
    for f in range(1, floors):
        box('tfl', (loc[0], loc[1] - w / 2 - 0.05, loc[2] + f * 3.1), (w * 0.9, 0.1, 0.25), mat('tline', (0.25, 0.28, 0.32), 0.5), R)
    box('troof', (loc[0], loc[1], loc[2] + h + 1), (w * 0.6, w * 0.6, 2), mat('troofm', (0.3, 0.32, 0.35), 0.6), R)
    return R


def football_field(loc, rot_z=0.0, parent=None):
    """Fußballfeld 105 x 68 m als Vergleich"""
    R = empty('field', loc); R.rotation_euler.z = rot_z
    g = mat('pitch', (0.12, 0.42, 0.12), 0.8); w = emit('pline', (1, 1, 1), 1.2)
    box('pgrass', loc, (105, 68, 0.3), g, R)
    for (x, y, sx, sy) in ((0, 34, 105, 0.6), (0, -34, 105, 0.6), (52.5, 0, 0.6, 68), (-52.5, 0, 0.6, 68), (0, 0, 0.6, 68)):
        box('pl', (loc[0] + x, loc[1] + y, loc[2] + 0.2), (sx, sy, 0.1), w, R)
    for s in (-1, 1):
        box('pbox', (loc[0] + s * 44, loc[1], loc[2] + 0.2), (0.6, 40, 0.1), w, R)
    if parent: R.parent = parent; R.matrix_parent_inverse = parent.matrix_world.inverted()
    return R


# ------------------------------------------------------------------ Bühne (ersetzt den flachen Rastergrund)
def stage(n_frames=1, scale=1.0, radius=26, ripple_t=None, accent=(0.2, 0.85, 1.0), seed=1):
    """Hochwertige Infografik-Bühne: abgeschrägte Hex-Kacheln (Kanten fangen Licht), glänzend, leuchtende Fugen-Akzente,
    Lichtleisten-Rückwand im Halbkreis, schwebende Partikel. ripple_t = Sekunde einer Welle durch die Kacheln (Intro)."""
    sc = bpy.context.scene
    w = bpy.data.worlds.new('stage'); sc.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground')
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = -0.1; mr.inputs['From Max'].default_value = 0.7; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.035, 0.045, 0.07, 1); cr.color_ramp.elements[1].color = (0.004, 0.005, 0.01, 1)
    lk.new(mr.outputs[0], cr.inputs[0]); lk.new(cr.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs['Surface'])
    root = empty('Plane_stage')
    # Kachel-Material: dunkler Schiefer, glänzend, je Kachel leicht anders (Object Info Random)
    tm = bpy.data.materials.new('hextile'); nt, nd, lk = nodes(tm); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.22; P.inputs['Metallic'].default_value = 0.35
    oi = n_(nd, 'ShaderNodeObjectInfo'); cr2 = n_(nd, 'ShaderNodeValToRGB')
    cr2.color_ramp.elements[0].color = (0.018, 0.022, 0.03, 1); cr2.color_ramp.elements[1].color = (0.05, 0.058, 0.075, 1)
    lk.new(oi.outputs['Random'], cr2.inputs[0]); lk.new(cr2.outputs[0], P.inputs['Base Color'])
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 18; bm = n_(nd, 'ShaderNodeBump'); bm.inputs['Strength'].default_value = 0.08
    lk.new(nz.outputs['Fac'], bm.inputs['Height']); lk.new(bm.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    glow = emit('hexglow', accent, 2.2)
    r = 1.0 * scale; h = 0.3 * scale
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=r * 0.96, depth=h, location=(0, 0, -900))
    proto = bpy.context.object; proto.name = 'hexproto'; proto.data.materials.append(tm)
    bv = proto.modifiers.new('bev', 'BEVEL'); bv.width = 0.07 * scale; bv.segments = 3; bv.limit_method = 'ANGLE'
    coll = bpy.data.collections.new('hexc'); coll.objects.link(proto); sc.collection.objects.unlink(proto); proto.location = (0, 0, -h / 2)
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=r * 0.99, depth=h * 0.6, location=(0, 0, -900))
    gp = bpy.context.object; gp.name = 'hexglowproto'; gp.data.materials.append(glow)
    collg = bpy.data.collections.new('hexg'); collg.objects.link(gp); sc.collection.objects.unlink(gp); gp.location = (0, 0, -h * 0.55)
    rr = random.Random(seed); dx = r * math.sqrt(3); tiles = []
    N = int(radius / (r * 1.5)) + 1
    for q in range(-N * 2, N * 2 + 1):
        for k in range(-N * 2, N * 2 + 1):
            x = dx * (q + k / 2.0); y = 1.5 * r * k
            d = math.hypot(x, y)
            if d > radius * scale: continue
            accent_tile = rr.random() < 0.05 and d > 3 * scale
            o = link(bpy.data.objects.new('hex', None)); o.instance_type = 'COLLECTION'; o.instance_collection = collg if accent_tile else coll
            z = -rr.uniform(0, 0.06) * scale - max(0, d - radius * scale * 0.6) * 0.04
            o.location = (x, y, z); o.parent = root; tiles.append((o, d, z))
    if ripple_t is not None:
        f0 = 1 + int(ripple_t * FPS)
        for o, d, z in tiles:
            if d > 18 * scale: continue
            fd = f0 + int(d / scale * 0.9)
            for f, dz in ((1, 0), (fd - 4, 0), (fd, 0.45 * scale), (fd + 5, -0.05 * scale), (fd + 9, 0)):
                o.location.z = z + dz; o.keyframe_insert('location', index=2, frame=max(1, min(n_frames, f)))
    # Rückwand: Halbkreis aus senkrechten Lichtleisten + dunklen Paneelen
    pm = mat('panel', (0.02, 0.022, 0.03), 0.35, 0.5); strip = emit('strip', (0.85, 0.92, 1.0), 4.0)
    R = radius * scale * 1.15
    for i in range(36):
        a = math.radians(20 + i * (140 / 35))
        x, y = math.cos(a) * R, math.sin(a) * R
        box('panel', (x, y, 7 * scale), (0.2 * scale, R * 0.085, 14 * scale), pm, rot=(0, 0, a))
        if i % 3 == 0: box('strip', (x * 0.995, y * 0.995, 7 * scale), (0.12 * scale, 0.18 * scale, 13 * scale), strip, rot=(0, 0, a))
    # schwebende Partikel
    mm = emit('mote', (0.75, 0.85, 1.0), 1.5)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.025 * scale, location=(0, 0, -900)); mp = bpy.context.object; mp.data.materials.append(mm)
    cm = bpy.data.collections.new('motec'); cm.objects.link(mp); sc.collection.objects.unlink(mp); mp.location = (0, 0, 0)
    for i in range(160):
        o = link(bpy.data.objects.new('mote', None)); o.instance_type = 'COLLECTION'; o.instance_collection = cm
        p = (rr.uniform(-radius, radius) * scale * 0.7, rr.uniform(-radius * 0.5, radius) * scale * 0.7, rr.uniform(0.5, 9) * scale)
        o.location = p; o.keyframe_insert('location', frame=1)
        o.location = (p[0] + rr.uniform(-0.3, 0.3) * scale, p[1], p[2] + rr.uniform(0.2, 0.8) * scale); o.keyframe_insert('location', frame=n_frames)
    # Licht: Key, zwei farbige Kanten-Lichter, weicher Fill
    light('AREA', (-10 * scale, -12 * scale, 16 * scale), 2600 * scale * scale, (1.0, 0.96, 0.9), 10 * scale, look=(0, 0, 1 * scale), name='key')
    light('AREA', (14 * scale, 8 * scale, 5 * scale), 1600 * scale * scale, accent, 8 * scale, look=(0, 0, 1.5 * scale), name='rim')
    light('AREA', (-14 * scale, 10 * scale, 4 * scale), 1100 * scale * scale, (1.0, 0.55, 0.2), 8 * scale, look=(0, 0, 1.5 * scale), name='rim2')
    light('AREA', (0, -22 * scale, 3 * scale), 500 * scale * scale, (1, 1, 1), 14 * scale, look=(0, 0, 2 * scale), name='fill')
    return root
