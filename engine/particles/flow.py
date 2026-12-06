"""PARTICLES – beruhigende 3D-Mathe-Animationen aus tausenden glänzenden Kugeln (Blender/Cycles), 9:16.
Stil nach Lukas' Vorbild-Profil: Punktwolken formen Flächen (Wellen, Kuppel, Krone, Würfel→Kugel, Tuch auf Sockel),
Farbverlauf nach Höhe, dunkles Studio mit Gitterboden oder blauer Blaupausen-Boden, langsame Kamerafahrt.

  python flow.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b]     (läuft über ad-render auf GitHub)
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark')); sys.path.insert(0, str(HERE))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import scene as S  # noqa: E402
import melody as M  # noqa: E402

FPS = 30
CORE = (0.0, 1.0)   # Würfel-Programm: Drehung + Größe des dunklen Kerns
PALETTES = {   # Farbverlauf (unten -> oben)
    'violet': [(0.18, 0.05, 0.75), (0.45, 0.12, 0.95), (0.85, 0.35, 1.0)],
    'aurora': [(0.05, 0.25, 0.9), (0.05, 0.75, 0.55), (0.45, 0.95, 0.15)],
    'ember': [(0.85, 0.05, 0.03), (1.0, 0.35, 0.02), (1.0, 0.8, 0.1)],
    'candy': [(0.95, 0.2, 0.6), (1.0, 0.55, 0.35), (0.95, 0.9, 0.2)],
    'lime': [(0.1, 0.55, 0.1), (0.45, 0.9, 0.1), (0.95, 0.85, 0.15)],
}


def ease(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def gradient(vals, pal):
    c = np.array(PALETTES[pal]); v = np.clip(vals, 0, 1) * (len(c) - 1)
    i = np.minimum(len(c) - 2, v.astype(int)); f = (v - i)[:, None]
    return c[i] * (1 - f) + c[i + 1] * f


# ---------------------------------------------------------------- Formen (Programme)
def polar_grid(rings=26, step=0.045, rmax=1.0):
    P = [(0.0, 0.0)]
    for i in range(1, rings + 1):
        r = rmax * i / rings; n = max(6, int(2 * math.pi * r / step))
        for k in range(n):
            a = 2 * math.pi * k / n; P.append((r * math.cos(a), r * math.sin(a)))
    return np.array(P)


def square_grid(n=48, half=1.0):
    u = np.linspace(-half, half, n); X, Y = np.meshgrid(u, u); return np.stack([X.ravel(), Y.ravel()], 1)


def prog_crown(t, dur, base):
    """Kuppel -> Krone -> Welle -> Kuppel (nahtlose Schleife)."""
    x, y = base[:, 0], base[:, 1]; r = np.hypot(x, y); phi = np.arctan2(y, x)
    dome = 1.05 * (1 - r ** 2)
    crown = 0.25 + 0.95 * r ** 2 * (0.55 + 0.45 * np.cos(6 * phi)) + 0.5 * (1 - r) ** 3
    ripple = 0.55 + 0.22 * np.sin(9 * r - 7 * t) * np.exp(-1.2 * r)
    u = (t / dur) % 1.0
    keys = [(0.0, dome), (0.28, crown), (0.55, ripple), (0.8, dome), (1.0, dome)]
    for (u0, a), (u1, b) in zip(keys, keys[1:]):
        if u0 <= u <= u1:
            k = ease((u - u0) / (u1 - u0)); z = a * (1 - k) + b * k; break
    z = z + 0.02 * np.sin(4 * r - 2 * t)
    P = np.stack([x * 0.95, y * 0.95, z + 0.32], 1)
    return P, (z - z.min()) / (np.ptp(z) + 1e-6)


def cube_points(n=30):
    u = np.linspace(-1, 1, n); A, B = np.meshgrid(u, u); A, B = A.ravel(), B.ravel(); one = np.ones_like(A)
    faces = [(one, A, B), (-one, A, B), (A, one, B), (A, -one, B), (A, B, one), (A, B, -one)]
    P = np.concatenate([np.stack(f, 1) for f in faces]); N = np.concatenate([np.tile(np.eye(3)[[0, 0, 1, 1, 2, 2][i]] * [1, -1, 1, -1, 1, -1][i], (len(A), 1)) for i in range(6)])
    return P, N


def prog_cube(t, dur, base):
    """Würfel -> Seiten wölben sich und lösen sich -> Kugel -> zurück zum Würfel."""
    P0, N = base
    sph = P0 / np.linalg.norm(P0, axis=1, keepdims=True) * 1.25
    u = (t / dur) % 1.0
    peel = math.sin(math.pi * ease(min(1, u / 0.45))) * 0.45
    bulge = (1 - (P0 ** 2).sum(1) / 3)[:, None]
    cube_peel = P0 + N * (peel + 0.25 * peel * bulge[:, 0:1] * 2)
    k = ease((u - 0.35) / 0.25) if u < 0.75 else 1 - ease((u - 0.8) / 0.18)
    P = cube_peel * (1 - k) + sph * k
    global CORE
    ang = 0.5 * math.pi * u; CORE = (ang, 1 - 0.27 * k); c, s = math.cos(ang), math.sin(ang)
    R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]); P = P @ R.T * 0.62
    P[:, 2] += 1.05
    return P, (P[:, 2] - P[:, 2].min()) / (np.ptp(P[:, 2]) + 1e-6)


def fib_sphere(n=5200):
    i = np.arange(n) + 0.5; phi = np.arccos(1 - 2 * i / n); th = math.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)


def prog_blob(t, dur, base):
    """Wabernde Kugel: Kugelflächen-Wellen wechseln weich (Knoten, Lappen, Herz-Form)."""
    d = base; th = np.arccos(np.clip(d[:, 2], -1, 1)); ph = np.arctan2(d[:, 1], d[:, 0])
    w = 2 * math.pi * t / dur
    f = (0.22 * math.sin(w) * np.sin(3 * th) * np.cos(2 * ph + w)
         + 0.18 * math.sin(w + 2.1) * np.cos(2 * th) + 0.15 * math.sin(2 * w + 1) * np.sin(th) ** 3 * np.cos(3 * ph))
    rr = 1 + f; P = d * rr[:, None] * 0.75; P[:, 2] += 1.1
    return P, (rr - rr.min()) / (np.ptp(rr) + 1e-6)


def prog_sheet(t, dur, base, top=0.42, half=0.62):
    """Tuch fällt auf einen Sockel, legt sich darüber, Wellen klingen ab, hebt sich wieder (Schleife)."""
    x, y = base[:, 0] * 0.95, base[:, 1] * 0.95
    u = (t / dur) % 1.0
    fall = ease(min(1, u / 0.3)); lift = ease((u - 0.82) / 0.18) if u > 0.82 else 0
    hz = 2.2 * (1 - fall) + 2.2 * lift
    dx = np.maximum(0, np.abs(x) - half); dy = np.maximum(0, np.abs(y) - half); out = np.hypot(dx, dy)
    drape = top + 0.035 - (out * 1.35 + out ** 2 * 0.4) * fall * (1 - lift)
    settle = max(0.0, u - 0.3); wob = 0.06 * math.exp(-settle * 9) * np.sin(10 * np.hypot(x, y) - t * 12) * (fall > 0.99)
    z = drape + hz + wob + 0.015 * np.sin(3 * x + t) * np.sin(3 * y - t)
    P = np.stack([x, y, z], 1)
    return P, np.clip((z - (top - 0.6)) / 0.9, 0, 1)


PROGRAMS = {'crown': (prog_crown, lambda: polar_grid()), 'cube': (prog_cube, lambda: cube_points()),
            'blob': (prog_blob, lambda: fib_sphere()), 'sheet': (prog_sheet, lambda: square_grid(46, 1.0))}


# ---------------------------------------------------------------- Programm „drops“: Kugeln fallen auf die Fläche, jeder Aufschlag = ein Ton
class Drops:
    G = 9.4          # Fallbeschleunigung
    R = 0.09         # Kugelradius

    def __init__(self, shot):
        self.paths, self.waves, self.total = M.balls(shot)
        self.z0 = shot.get('sheet_z', 0.95); self.pal = shot.get('palette', 'violet')
        self.base = square_grid(shot.get('grid', 56), shot.get('half', 0.95))
        bm = bpy.data.materials.new('ball'); bm.use_nodes = True; nt = bm.node_tree; P = nt.nodes['Principled BSDF']
        oi = nt.nodes.new('ShaderNodeObjectInfo'); nt.links.new(oi.outputs['Color'], P.inputs['Base Color'])
        nt.links.new(oi.outputs['Color'], P.inputs['Emission Color']); P.inputs['Emission Strength'].default_value = 0.25
        P.inputs['Roughness'].default_value = 0.12; P.inputs['Coat Weight'].default_value = 1.0
        self.balls = []
        for i, _ in enumerate(self.paths):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=self.R, location=(0, 0, 9))
            b = bpy.context.object; b.name = f'ball{i}'; bpy.ops.object.shade_smooth(); b.data.materials.append(bm)
            self.balls.append(b)

    def ball_state(self, p, t):
        """-> (x, y, z, Größe, Farbe, Stauchung) oder None."""
        n = p['notes']; zh = self.z0 + self.R * 0.8
        if t < n[0]['t'] - 0.9 or t > p['end']:
            return None
        if t < n[0]['t']:                                            # fällt von oben auf die erste Note
            dt = n[0]['t'] - t; e = n[0]
            return e['x'], e['y'], zh + 0.5 * self.G * dt * dt, 1.0, e['col'], 0.0
        hops = [(a, b) for a, b in zip(n, n[1:])]
        last = n[-1]; tails = [last['t']] + p['tail']
        for a, b in hops:                                            # springt von Ton zu Ton
            if a['t'] <= t < b['t']:
                T = b['t'] - a['t']; u = (t - a['t']) / T; H = self.G * T * T / 8
                x = a['x'] + (b['x'] - a['x']) * u; y = a['y'] + (b['y'] - a['y']) * u
                col = tuple(np.array(a['col']) * (1 - ease(u)) + np.array(b['col']) * ease(u))
                sq = max(0.0, 1 - min(u, 1 - u) / 0.06) * 0.25          # Stauchung kurz vor/nach Aufschlag
                return x, y, zh + 4 * H * u * (1 - u), 1.0, col, sq
        for t0, t1 in zip(tails, tails[1:]):                         # kleine Nachhüpfer
            if t0 <= t < t1:
                T = t1 - t0; u = (t - t0) / T; H = self.G * T * T / 8
                return last['x'], last['y'], zh + 4 * H * u * (1 - u), 1.0, last['col'], max(0.0, 1 - min(u, 1 - u) / 0.08) * 0.15
        k = (t - tails[-1]) / M.MELT                                 # schmilzt in die Fläche
        return last['x'], last['y'], zh - 0.06 * k, max(0.0, 1 - k) ** 0.7, last['col'], 0.0

    def frame(self, t):
        x, y = self.base[:, 0], self.base[:, 1]
        z = np.zeros(len(x)); flash = np.zeros(len(x)); fcol = np.zeros((len(x), 3))
        for e in self.waves:
            dt = t - e['t']; amp = e['amp']
            if dt < 0 or dt > 14: continue
            r = np.hypot(x - e['x'], y - e['y'])
            if e['paint']:                                           # Farbfleck bleibt eine Weile (Fläche wird bunt)
                wp = 0.45 * np.exp(-(r / 0.26) ** 2) * np.exp(-dt / 5.0) * min(1.0, dt * 3)
                fcol += wp[:, None] * np.array(e['col']); flash += wp
            if dt > 3.2: continue
            front = 0.85 * dt
            pk = np.exp(-((r - front) / 0.22) ** 2)
            z += amp * 0.085 * np.exp(-1.3 * dt) * np.sin(16 * (r - front) + 1.2) * pk / (1 + 2.5 * r)
            z -= amp * 0.07 * np.exp(-dt * 7) * np.exp(-(r / 0.16) ** 2)
            w = amp * np.exp(-((r - front) / 0.14) ** 2) * np.exp(-1.1 * dt) + amp * np.exp(-(r / 0.2) ** 2) * np.exp(-4 * dt)
            fcol += w[:, None] * np.array(e['col']); flash += w
        z += 0.012 * np.sin(2.5 * x + 0.6 * t) * np.sin(2.5 * y - 0.5 * t)
        P = np.stack([x, y, self.z0 + z], 1)
        cols = gradient(0.18 + z * 5, self.pal) * 0.8
        f = np.clip(flash * 1.4, 0, 0.95)[:, None]; fc = fcol / np.maximum(flash, 1e-6)[:, None]
        cols = cols * (1 - f) + np.clip(fc * 1.25, 0, 1) * f
        for p, b in zip(self.paths, self.balls):
            st = self.ball_state(p, t)
            if st is None: b.hide_render = True; continue
            bx, by, bz, sc, col, sq = st
            b.hide_render = False; b.location = (bx, by, bz - self.R * sq * 0.5)
            b.scale = (sc * (1 + sq * 0.5), sc * (1 + sq * 0.5), sc * (1 - sq)); b.color = (*col, 1)
        return P, cols


# ---------------------------------------------------------------- Szene
def particle_object(npts, radius, pal_name):
    me = bpy.data.meshes.new('pts'); me.from_pydata([(0, 0, 0)] * npts, [], []); o = bpy.data.objects.new('particles', me)
    bpy.context.collection.objects.link(o)
    me.attributes.new('col', 'FLOAT_COLOR', 'POINT')
    ng = bpy.data.node_groups.new('pflow', 'GeometryNodeTree')
    ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    gi = ng.nodes.new('NodeGroupInput'); go = ng.nodes.new('NodeGroupOutput')
    m2p = ng.nodes.new('GeometryNodeMeshToPoints')
    sp = ng.nodes.new('GeometryNodeMeshUVSphere'); sp.inputs['Segments'].default_value = 16; sp.inputs['Rings'].default_value = 8; sp.inputs['Radius'].default_value = radius
    ss = ng.nodes.new('GeometryNodeSetShadeSmooth')
    iop = ng.nodes.new('GeometryNodeInstanceOnPoints')
    sm = ng.nodes.new('GeometryNodeSetMaterial')
    L = ng.links
    L.new(gi.outputs[0], m2p.inputs['Mesh']); L.new(m2p.outputs['Points'], iop.inputs['Points'])
    L.new(sp.outputs['Mesh'], ss.inputs['Geometry']); L.new(ss.outputs['Geometry'], iop.inputs['Instance'])
    L.new(iop.outputs['Instances'], sm.inputs['Geometry']); L.new(sm.outputs['Geometry'], go.inputs[0])
    m = bpy.data.materials.new('pmat'); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_type = 'INSTANCER'; at.attribute_name = 'col'
    nt.links.new(at.outputs['Color'], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = 0.3; P.inputs['Coat Weight'].default_value = 0.5; P.inputs['Coat Roughness'].default_value = 0.05
    P.inputs['Specular IOR Level'].default_value = 0.6
    sm.inputs['Material'].default_value = m
    mod = o.modifiers.new('pflow', 'NODES'); mod.node_group = ng
    return o


def update_points(o, P, cols):
    me = o.data; me.vertices.foreach_set('co', P.astype(np.float32).ravel())
    c = np.concatenate([cols, np.ones((len(cols), 1))], 1).astype(np.float32)
    me.attributes['col'].data.foreach_set('color', c.ravel()); me.update()


def studio(floor='studio', plinth=True, plinth_top=0.32, plinth_half=0.72):
    sc = bpy.context.scene
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.004, 0.004, 0.012, 1) if floor == 'studio' else (0.01, 0.04, 0.12, 1); bg.inputs['Strength'].default_value = 1.0
    # Boden mit Gitterlinien
    m = bpy.data.materials.new('floor'); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep.inputs[0])
    def line(axis):
        mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 3.0; nt.links.new(sep.outputs[axis], mul.inputs[0])
        fr = nt.nodes.new('ShaderNodeMath'); fr.operation = 'FRACT'; nt.links.new(mul.outputs[0], fr.inputs[0])
        d = nt.nodes.new('ShaderNodeMath'); d.operation = 'PINGPONG'; d.inputs[1].default_value = 0.5; nt.links.new(fr.outputs[0], d.inputs[0])
        lt = nt.nodes.new('ShaderNodeMath'); lt.operation = 'LESS_THAN'; lt.inputs[1].default_value = 0.012; nt.links.new(d.outputs[0], lt.inputs[0])
        return lt
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; nt.links.new(line('X').outputs[0], mx.inputs[0]); nt.links.new(line('Y').outputs[0], mx.inputs[1])
    base = (0.012, 0.012, 0.016) if floor == 'studio' else (0.01, 0.06, 0.2)
    linec = (0.06, 0.065, 0.08) if floor == 'studio' else (0.12, 0.35, 0.7)
    mixc = nt.nodes.new('ShaderNodeMix'); mixc.data_type = 'RGBA'; mixc.inputs[6].default_value = (*base, 1); mixc.inputs[7].default_value = (*linec, 1)
    nt.links.new(mx.outputs[0], mixc.inputs['Factor']); nt.links.new(mixc.outputs[2], P.inputs['Base Color'])
    if floor != 'studio':
        nt.links.new(mixc.outputs[2], P.inputs['Emission Color']); P.inputs['Emission Strength'].default_value = 0.15
    P.inputs['Roughness'].default_value = 0.55; P.inputs['Specular IOR Level'].default_value = 0.25
    S.cube((0, 0, -0.01), (30, 30, 0.01), m, 'floor')
    if plinth:
        pm = S.mat('plinth', **{'Base Color': (0.09, 0.09, 0.1, 1), 'Roughness': 0.45})
        o = S.cube((0, 0, plinth_top / 2), (plinth_half, plinth_half, plinth_top / 2), pm, 'plinth')
        bv = o.modifiers.new('bevel', 'BEVEL'); bv.width = 0.02; bv.segments = 3
    def area(loc, energy, size, col=(1, 1, 1)):
        L = bpy.data.lights.new('a', 'AREA'); L.energy = energy; L.size = size; L.color = col
        lo = bpy.data.objects.new('a', L); bpy.context.collection.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0.8)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    area((0, 0, 4.5), 420, 2.5)
    area((-3.2, -2.5, 2.2), 160, 2.0, (0.9, 0.95, 1.0))
    area((3.0, 2.5, 2.5), 200, 1.5, (1.0, 0.85, 0.95))


def build(case, shot):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    floor = shot.get('floor', 'studio')
    if shot['program'] == 'drops':
        studio(floor, shot.get('plinth', True), 0.42, 0.62)
        prog = Drops(shot); base = prog.base; npts = len(base)
    else:
        prog, mk = PROGRAMS[shot['program']]
        base = mk(); npts = len(base[0]) if isinstance(base, tuple) else len(base)
        studio(floor, shot.get('plinth', shot['program'] in ('crown', 'sheet')), 0.32 if shot['program'] == 'crown' else 0.42,
               0.72 if shot['program'] == 'crown' else 0.62)
    if shot['program'] == 'cube':
        km = S.mat('core', **{'Base Color': (*gradient(np.array([0.15]), shot.get('palette', 'violet'))[0] * 0.25, 1), 'Roughness': 0.5})
        S.cube((0, 0, 1.05), (0.6, 0.6, 0.6), km, 'core')
    o = particle_object(npts, shot.get('radius', 0.021 if shot['program'] != 'cube' else 0.018), shot.get('palette', 'violet'))
    cam = bpy.data.cameras.new('cam'); cam.lens = shot.get('lens', 50); cam.dof.use_dof = True; cam.dof.aperture_fstop = 5.6
    co = bpy.data.objects.new('cam', cam); bpy.context.collection.objects.link(co); sc.camera = co
    return prog, base, o, co


def place_camera(co, shot, t, dur):
    d = shot.get('dist', 6.4); h = shot.get('height', 3.6); look = Vector((0, 0, shot.get('look_z', 0.75)))
    a = math.radians(-45 + shot.get('orbit', 18) * math.sin(2 * math.pi * t / dur))
    pos = Vector((d * math.sin(a), -d * math.cos(a), h))
    co.location = pos; co.rotation_euler = (look - pos).to_track_quat('-Z', 'Y').to_euler(); co.data.dof.focus_distance = (look - pos).length


def render_shot(case, shot, out, f0, f1, pct, spp):
    prog, base, o, co = build(case, shot)
    sc = bpy.context.scene; r = sc.render
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.04; sc.cycles.max_bounces = 4
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'Medium High Contrast'; sc.view_settings.exposure = shot.get('exposure', -0.3)
    r.image_settings.file_format = 'PNG'
    dur = shot['dur']; n = int(round(dur * FPS))
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in range(f0, min(f1, n) + 1):
        t = (f - 1) / FPS
        if isinstance(prog, Drops):
            P, cols = prog.frame(t); update_points(o, P, cols)
        else:
            P, h = prog(t, shot.get('loop', dur), base)
            update_points(o, P, gradient(h, shot.get('palette', 'violet')))
        core = bpy.data.objects.get('core')
        if core:
            core.rotation_euler[2] = CORE[0]; core.scale = (CORE[1],) * 3
        place_camera(co, shot, t, dur)
        sc.frame_set(f); r.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)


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
