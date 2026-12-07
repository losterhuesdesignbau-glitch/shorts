"""ONE VALLEY – 2000 YEARS: dasselbe Tal als schwebendes Miniatur-Diorama, vom Wald (Jahr 1000) über Dorf, Burg,
Industrie und Großstadt bis zum Verfall – und zurück zum Wald (Jahr 3000). Blender/Cycles, 9:16.

  python engine/valley/valley.py v01 <out> <pct> <spp> --case engine/valley/cases/valley_001.json --range 1-30
  python engine/valley/valley.py stills <out> <pct> <spp> --case … --frames 1,60,120   (Vorschau-Standbilder)
  python engine/valley/valley.py events x --case …     Ereigniszeiten für den Ton in die Falldatei schreiben (nach jeder Änderung!)

Die Welt ist vollständig deterministisch (Seed + feste Rauschfunktion), jeder Cloud-Job baut dieselbe Welt und rendert
nur seinen Bildbereich. Alle Zustände (Auftauchen, Verfall, Fensterlicht, Tageszeit, Kamera) werden je Bild direkt
gesetzt – keine Keyframes, keine Physik.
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
from mathutils import Vector, noise  # noqa: E402
import scene as S  # noqa: E402

FPS = 30
HALF = 2.0            # Diorama 4 x 4
BOTTOM = -0.7         # Unterkante des Erdblocks
POP, OUT = 8, 7       # Bilder für Auftauchen / Verschwinden
CENTER = (0.62, -0.5)  # Dorf- und später Stadtzentrum (rechtes Ufer)
WEST = (-0.78, -0.62)  # erste Siedlung (linkes Ufer)
CASTLE = (1.3, 0.82)
ROAD_EW_Y = -0.42
ROAD_NS_X = 1.0
ROAD_W_X = -0.72
RAIL_Y = -1.5


# ---------------------------------------------------------------- Zeit
class Clock:
    """Jahr <-> Bild (stückweise linear aus der Falldatei)."""
    def __init__(self, keys):
        self.k = [(float(f), float(y)) for f, y in keys]

    def year(self, f):
        k = self.k
        if f <= k[0][0]: return k[0][1]
        for (f0, y0), (f1, y1) in zip(k, k[1:]):
            if f <= f1: return y0 + (y1 - y0) * (f - f0) / (f1 - f0)
        return k[-1][1]

    def frame(self, y):
        k = self.k
        if y <= k[0][1]: return k[0][0]
        for (f0, y0), (f1, y1) in zip(k, k[1:]):
            if y <= y1: return f0 + (f1 - f0) * (y - y0) / max(1e-9, y1 - y0)
        return k[-1][0]


def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def lerp(a, b, t):
    if isinstance(a, (tuple, list)): return tuple(lerp(x, y, t) for x, y in zip(a, b))
    return a + (b - a) * t


# ---------------------------------------------------------------- Gelände
def river_x(y):
    return 0.26 * math.sin(1.2 * y + 0.7) - 0.18


def river_d(x, y):
    return abs(x - river_x(y))


def ground(x, y):
    n = noise.noise(Vector((x * 1.6 + 3.1, y * 1.6 - 2.2, 0.37)))
    n2 = noise.noise(Vector((x * 5.1 + 0.7, y * 5.1 + 1.9, 1.73)))
    h = 0.04 + 0.018 * n + 0.006 * n2
    h += 0.6 * math.exp(-((x - CASTLE[0]) ** 2 / 0.26 + (y - CASTLE[1]) ** 2 / 0.4))       # Burgberg
    h += 0.42 * smooth(-0.98, -1.98, x) * (0.8 + 0.2 * math.sin(2.3 * y + 1.0))             # Höhenzug im Westen
    h += 0.16 * math.exp(-((x - 1.75) ** 2 / 0.12 + (y + 1.95) ** 2 / 0.25))                # Hügel vorne rechts
    c = smooth(0.12, 0.33, river_d(x, y))
    return -0.075 * (1 - c) + h * c


def buildable(x, y, slope=0.05, maxh=0.12, river=0.36):
    if abs(x) > HALF - 0.12 or abs(y) > HALF - 0.12: return False
    if river_d(x, y) < river: return False
    hs = [ground(x + dx, y + dy) for dx, dy in ((0.06, 0), (-0.06, 0), (0, 0.06), (0, -0.06))]
    return max(hs) - min(hs) < slope and max(hs) < maxh


# ---------------------------------------------------------------- Mesh-Bausteine
class MB:
    """Kleiner Mesh-Baukasten: Teile sammeln (mit Materialindex), dann ein Mesh."""
    def __init__(self):
        self.v, self.f, self.m = [], [], []

    def _add(self, verts, faces, mi):
        o = len(self.v); self.v += verts
        for fc in faces: self.f.append([o + i for i in fc]); self.m.append(mi)

    def box(self, cx, cy, z0, w, d, h, mi=0, rz=0.0):
        c, s = math.cos(rz), math.sin(rz); pts = []
        for z in (z0, z0 + h):
            for px, py in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)):
                pts.append((cx + px * c - py * s, cy + px * s + py * c, z))
        self._add(pts, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mi)

    def gable(self, cx, cy, z0, w, d, h, mi=0):
        """Satteldach: First entlang x."""
        pts = [(cx - w / 2, cy - d / 2, z0), (cx + w / 2, cy - d / 2, z0), (cx + w / 2, cy + d / 2, z0), (cx - w / 2, cy + d / 2, z0),
               (cx - w / 2, cy, z0 + h), (cx + w / 2, cy, z0 + h)]
        self._add(pts, [(0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4)], mi)

    def pyramid(self, cx, cy, z0, w, d, h, mi=0):
        pts = [(cx - w / 2, cy - d / 2, z0), (cx + w / 2, cy - d / 2, z0), (cx + w / 2, cy + d / 2, z0), (cx - w / 2, cy + d / 2, z0), (cx, cy, z0 + h)]
        self._add(pts, [(0, 3, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], mi)

    def cyl(self, cx, cy, z0, r, h, n=10, mi=0, r2=None):
        r2 = r if r2 is None else r2; pts = []
        for z, rr in ((z0, r), (z0 + h, r2)):
            for k in range(n):
                a = 2 * math.pi * k / n; pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
        fs = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
        for k in range(n): fs.append((k, (k + 1) % n, n + (k + 1) % n, n + k))
        self._add(pts, fs, mi)

    def cone(self, cx, cy, z0, r, h, n=10, mi=0):
        pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), z0) for k in range(n)] + [(cx, cy, z0 + h)]
        fs = [tuple(range(n - 1, -1, -1))] + [(k, (k + 1) % n, n) for k in range(n)]
        self._add(pts, fs, mi)

    def sphere(self, cx, cy, cz, r, seg=8, rings=6, mi=0, sz=1.0):
        pts = [(cx, cy, cz - r * sz)]
        for i in range(1, rings):
            th = math.pi * i / rings - math.pi / 2
            for k in range(seg):
                a = 2 * math.pi * k / seg + (0.5 * math.pi / seg if i % 2 else 0)
                pts.append((cx + r * math.cos(th) * math.cos(a), cy + r * math.cos(th) * math.sin(a), cz + r * sz * math.sin(th)))
        pts.append((cx, cy, cz + r * sz)); top = len(pts) - 1; fs = []
        for k in range(seg): fs.append((0, 1 + (k + 1) % seg, 1 + k))
        for i in range(rings - 2):
            a0, a1 = 1 + i * seg, 1 + (i + 1) * seg
            for k in range(seg): fs.append((a0 + k, a0 + (k + 1) % seg, a1 + (k + 1) % seg, a1 + k))
        a0 = 1 + (rings - 2) * seg
        for k in range(seg): fs.append((a0 + k, a0 + (k + 1) % seg, top))
        self._add(pts, fs, mi)

    def mesh(self, name, mats, smooth_=False):
        me = bpy.data.meshes.new(name); me.from_pydata(self.v, [], self.f); me.update()
        for m in mats: me.materials.append(m)
        me.polygons.foreach_set('material_index', self.m)
        if smooth_: me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        return me


# ---------------------------------------------------------------- Materialien
def _nodes(m):
    nt = m.node_tree; return nt, nt.nodes['Principled BSDF']


def _obj_info(nt):
    return nt.nodes.new('ShaderNodeObjectInfo')


def _moss(nt, P, base_socket_out):
    """Grundfarbe -> Moos (Objektfarbe Blau = Moosmenge, Rauschen macht es fleckig)."""
    oi = _obj_info(nt); sep = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(oi.outputs['Color'], sep.inputs['Color'])
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 9.0
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.use_clamp = True
    add = nt.nodes.new('ShaderNodeMath'); add.operation = 'MULTIPLY_ADD'; add.inputs[1].default_value = 1.4; add.inputs[2].default_value = -0.25
    nt.links.new(nz.outputs['Fac'], add.inputs[0])
    m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'; nt.links.new(sep.outputs['Blue'], m2.inputs[0]); m2.inputs[1].default_value = 1.6
    nt.links.new(m2.outputs[0], mul.inputs[0]); nt.links.new(add.outputs[0], mul.inputs[1])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    nt.links.new(mul.outputs[0], mix.inputs['Factor']); nt.links.new(base_socket_out, mix.inputs['A'])
    mix.inputs['B'].default_value = (0.09, 0.2, 0.035, 1)
    nt.links.new(mix.outputs['Result'], P.inputs['Base Color'])


def solid(name, col, rough=0.75, moss=False, var=0.0, metal=0.0):
    """Einfarbig, optional mit Zufallsvariation je Objekt (var) und Moos."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt, P = _nodes(m)
    P.inputs['Roughness'].default_value = rough; P.inputs['Metallic'].default_value = metal
    if var > 0:
        oi = _obj_info(nt); ramp = nt.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color = tuple(max(0, c * (1 - var)) for c in col) + (1,)
        ramp.color_ramp.elements[1].color = tuple(min(1, c * (1 + var)) for c in col) + (1,)
        nt.links.new(oi.outputs['Random'], ramp.inputs['Fac']); out = ramp.outputs['Color']
    else:
        rgb = nt.nodes.new('ShaderNodeRGB'); rgb.outputs[0].default_value = (*col, 1); out = rgb.outputs[0]
    if moss: _moss(nt, P, out)
    else: nt.links.new(out, P.inputs['Base Color'])
    return m


def palette(name, cols, rough=0.7, moss=False):
    """Farbe je Objekt zufällig aus einer Palette (konstante Rampe)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt, P = _nodes(m)
    P.inputs['Roughness'].default_value = rough
    oi = _obj_info(nt); ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.interpolation = 'CONSTANT'
    els = ramp.color_ramp.elements
    while len(els) < len(cols): els.new(0.5)
    for k, c in enumerate(cols): els[k].position = k / len(cols); els[k].color = (*c, 1)
    nt.links.new(oi.outputs['Random'], ramp.inputs['Fac'])
    if moss: _moss(nt, P, ramp.outputs['Color'])
    else: nt.links.new(ramp.outputs['Color'], P.inputs['Base Color'])
    return m


def windows_mat(name, walls, glass=(0.035, 0.045, 0.06), cols=4.0, rows=5.0, mortar=0.38, light=(1.0, 0.72, 0.38), lit=0.62, strength=9.0):
    """Gebäude: Fensterraster (Objektkoordinaten, je Wand), Fenster leuchten nachts (Objektfarbe Rot), Moos (Blau)."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt, P = _nodes(m); L = nt.links.new
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sp = nt.nodes.new('ShaderNodeSeparateXYZ'); L(tc.outputs['Object'], sp.inputs[0])
    sn = nt.nodes.new('ShaderNodeSeparateXYZ'); L(tc.outputs['Normal'], sn.inputs[0])

    def math_(op, a, b=None, clamp=False):
        n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L(v, n.inputs[i])
        return n.outputs[0]
    u = math_('ADD', math_('MULTIPLY', sp.outputs['X'], math_('ABSOLUTE', sn.outputs['Y'])),
              math_('MULTIPLY', sp.outputs['Y'], math_('ABSOLUTE', sn.outputs['X'])))
    cmb = nt.nodes.new('ShaderNodeCombineXYZ'); L(math_('MULTIPLY', u, cols * 10), cmb.inputs['X']); L(math_('MULTIPLY', sp.outputs['Z'], rows * 10), cmb.inputs['Y'])
    br = nt.nodes.new('ShaderNodeTexBrick'); L(cmb.outputs[0], br.inputs['Vector'])
    br.offset = 0.0; br.squash = 1.0
    br.inputs['Scale'].default_value = 1.0; br.inputs['Brick Width'].default_value = 1.0; br.inputs['Row Height'].default_value = 1.0
    br.inputs['Mortar Size'].default_value = mortar; br.inputs['Mortar Smooth'].default_value = 0.0
    br.inputs['Color1'].default_value = (0, 0, 0, 1); br.inputs['Color2'].default_value = (1, 1, 1, 1); br.inputs['Mortar'].default_value = (0, 0, 0, 1)
    br.inputs['Bias'].default_value = 0.0
    side = math_('LESS_THAN', math_('ABSOLUTE', sn.outputs['Z']), 0.5)
    win = math_('MULTIPLY', math_('SUBTRACT', 1.0, br.outputs['Fac']), side)            # 1 = Fenster
    on = math_('GREATER_THAN', math_('MULTIPLY', br.outputs['Color'], 1.0), 1.0 - lit)  # zufällig erleuchtete Fenster
    oi = _obj_info(nt); sc = nt.nodes.new('ShaderNodeSeparateColor'); L(oi.outputs['Color'], sc.inputs['Color'])
    em = math_('MULTIPLY', math_('MULTIPLY', win, on), sc.outputs['Red'])
    # Wandfarbe je Objekt
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.interpolation = 'CONSTANT'; els = ramp.color_ramp.elements
    while len(els) < len(walls): els.new(0.5)
    for k, c in enumerate(walls): els[k].position = k / len(walls); els[k].color = (*c, 1)
    L(oi.outputs['Random'], ramp.inputs['Fac'])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; L(win, mix.inputs['Factor']); L(ramp.outputs['Color'], mix.inputs['A'])
    mix.inputs['B'].default_value = (*glass, 1)
    _moss(nt, P, mix.outputs['Result'])
    rr = nt.nodes.new('ShaderNodeMapRange'); L(win, rr.inputs['Value']); rr.inputs['To Min'].default_value = 0.75; rr.inputs['To Max'].default_value = 0.12
    L(rr.outputs['Result'], P.inputs['Roughness'])
    P.inputs['Emission Color'].default_value = (*light, 1); L(math_('MULTIPLY', em, strength), P.inputs['Emission Strength'])
    return m


def grass_mat():
    m = bpy.data.materials.new('grass'); m.use_nodes = True; nt, P = _nodes(m); L = nt.links.new
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 2.2; nz.inputs['Detail'].default_value = 6
    L(tc.outputs['Object'], nz.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[0].color = (0.07, 0.15, 0.03, 1)
    ramp.color_ramp.elements[1].position = 0.7; ramp.color_ramp.elements[1].color = (0.2, 0.3, 0.07, 1)
    L(nz.outputs['Fac'], ramp.inputs['Fac'])
    # nasse dunkle Uferzone + Fels an steilen Stellen
    sp = nt.nodes.new('ShaderNodeSeparateXYZ'); L(tc.outputs['Object'], sp.inputs[0])
    bank = nt.nodes.new('ShaderNodeMapRange'); L(sp.outputs['Z'], bank.inputs['Value']); bank.inputs['From Min'].default_value = -0.01; bank.inputs['From Max'].default_value = 0.03
    bank.inputs['To Min'].default_value = 1.0; bank.inputs['To Max'].default_value = 0.0
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; L(bank.outputs['Result'], mx.inputs['Factor']); L(ramp.outputs['Color'], mx.inputs['A'])
    mx.inputs['B'].default_value = (0.11, 0.09, 0.05, 1)
    geo = nt.nodes.new('ShaderNodeNewGeometry'); sn = nt.nodes.new('ShaderNodeSeparateXYZ'); L(geo.outputs['Normal'], sn.inputs[0])
    st = nt.nodes.new('ShaderNodeMapRange'); L(sn.outputs['Z'], st.inputs['Value']); st.inputs['From Min'].default_value = 0.8; st.inputs['From Max'].default_value = 0.92
    st.inputs['To Min'].default_value = 1.0; st.inputs['To Max'].default_value = 0.0
    mx2 = nt.nodes.new('ShaderNodeMix'); mx2.data_type = 'RGBA'; L(st.outputs['Result'], mx2.inputs['Factor']); L(mx.outputs['Result'], mx2.inputs['A'])
    mx2.inputs['B'].default_value = (0.26, 0.24, 0.2, 1)
    L(mx2.outputs['Result'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.92
    return m


def soil_mat():
    m = bpy.data.materials.new('soil'); m.use_nodes = True; nt, P = _nodes(m); L = nt.links.new
    tc = nt.nodes.new('ShaderNodeTexCoord'); wv = nt.nodes.new('ShaderNodeTexWave'); wv.bands_direction = 'Z'
    wv.inputs['Scale'].default_value = 4.5; wv.inputs['Distortion'].default_value = 2.5; wv.inputs['Detail'].default_value = 4
    L(tc.outputs['Object'], wv.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.075, 0.048, 0.03, 1); ramp.color_ramp.elements[1].color = (0.15, 0.1, 0.06, 1)
    L(wv.outputs['Fac'], ramp.inputs['Fac'])
    sp = nt.nodes.new('ShaderNodeSeparateXYZ'); L(tc.outputs['Object'], sp.inputs[0])
    top = nt.nodes.new('ShaderNodeMapRange'); L(sp.outputs['Z'], top.inputs['Value']); top.inputs['From Min'].default_value = -0.06; top.inputs['From Max'].default_value = -0.02
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; L(top.outputs['Result'], mx.inputs['Factor']); L(ramp.outputs['Color'], mx.inputs['A'])
    mx.inputs['B'].default_value = (0.08, 0.13, 0.03, 1)
    L(mx.outputs['Result'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.95
    return m


def water_mat():
    m = bpy.data.materials.new('water'); m.use_nodes = True; nt, P = _nodes(m); L = nt.links.new
    P.inputs['Base Color'].default_value = (0.015, 0.07, 0.085, 1); P.inputs['Roughness'].default_value = 0.05
    P.inputs['Coat Weight'].default_value = 0.6
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.name = 'flow'
    L(tc.outputs['Object'], mp.inputs['Vector']); mp.inputs['Scale'].default_value = (14, 5, 14)
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.0; L(mp.outputs['Vector'], nz.inputs['Vector'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.25; L(nz.outputs['Fac'], bp.inputs['Height']); L(bp.outputs['Normal'], P.inputs['Normal'])
    return m


def field_mat():
    m = bpy.data.materials.new('field'); m.use_nodes = True; nt, P = _nodes(m); L = nt.links.new
    oi = _obj_info(nt); ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.interpolation = 'CONSTANT'; els = ramp.color_ramp.elements
    cols = [(0.62, 0.45, 0.1), (0.3, 0.42, 0.08), (0.42, 0.26, 0.1), (0.72, 0.58, 0.18), (0.18, 0.33, 0.06)]
    while len(els) < len(cols): els.new(0.5)
    for k, c in enumerate(cols): els[k].position = k / len(cols); els[k].color = (*c, 1)
    L(oi.outputs['Random'], ramp.inputs['Fac'])
    tc = nt.nodes.new('ShaderNodeTexCoord'); wv = nt.nodes.new('ShaderNodeTexWave'); wv.bands_direction = 'X'; wv.inputs['Scale'].default_value = 14
    L(tc.outputs['Object'], wv.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
    mr = nt.nodes.new('ShaderNodeMapRange'); L(wv.outputs['Fac'], mr.inputs['Value']); mr.inputs['To Min'].default_value = 0.0; mr.inputs['To Max'].default_value = 0.3
    L(mr.outputs['Result'], mx.inputs['Factor']); L(ramp.outputs['Color'], mx.inputs['A']); mx.inputs['B'].default_value = (0.45, 0.4, 0.3, 1)
    L(mx.outputs['Result'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.95
    return m


def smoke_mat():
    m = bpy.data.materials.new('smoke'); m.use_nodes = True; nt, P = _nodes(m); L = nt.links.new
    P.inputs['Base Color'].default_value = (0.75, 0.74, 0.72, 1); P.inputs['Roughness'].default_value = 1.0
    out = nt.nodes['Material Output']; tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mix = nt.nodes.new('ShaderNodeMixShader')
    oi = _obj_info(nt); sc = nt.nodes.new('ShaderNodeSeparateColor'); L(oi.outputs['Color'], sc.inputs['Color'])
    L(sc.outputs['Green'], mix.inputs['Fac']); L(tr.outputs[0], mix.inputs[1]); L(P.outputs[0], mix.inputs[2]); L(mix.outputs[0], out.inputs['Surface'])
    return m


# ---------------------------------------------------------------- Welt
class World:
    def __init__(self, case):
        self.case = case; self.clk = Clock(case['years']); self.rnd = random.Random(case.get('seed', 7))
        self.items = []           # dicts: o, kind, base_loc, on, off, …
        self.smoke = []           # (objs, src, on, off, phase)
        self.train = []
        self.F = self.clk.frame

    # ---- Objekte
    def add(self, mesh, loc, on=-1e9, off=1e9, rz=0.0, kind='pop', **kw):
        o = bpy.data.objects.new(mesh.name, mesh); bpy.context.scene.collection.objects.link(o)
        o.location = loc; o.rotation_euler = (0, 0, rz); o.color = (0, 1, 0, 1)
        it = dict(o=o, kind=kind, loc=Vector(loc), rz=rz, on=on, off=off, **kw); self.items.append(it); return it

    def build(self):
        c = self.case; r = self.rnd; F = self.F
        M = self.M = {
            'grass': grass_mat(), 'soil': soil_mat(), 'water': water_mat(), 'field': field_mat(), 'smoke': smoke_mat(),
            'trunk': solid('trunk', (0.16, 0.09, 0.05), 0.9),
            'leaf': palette('leaf', [(0.06, 0.2, 0.04), (0.1, 0.26, 0.05), (0.16, 0.3, 0.06), (0.05, 0.16, 0.05), (0.24, 0.3, 0.07)], 0.85),
            'pine': palette('pine', [(0.03, 0.12, 0.05), (0.04, 0.15, 0.06), (0.06, 0.17, 0.05)], 0.85),
            'hutwall': solid('hutwall', (0.3, 0.19, 0.1), 0.9, var=0.15), 'straw': solid('straw', (0.62, 0.47, 0.2), 0.95, var=0.12),
            'plaster': palette('plaster', [(0.82, 0.76, 0.64), (0.78, 0.7, 0.55), (0.86, 0.82, 0.74), (0.7, 0.6, 0.45)], 0.85),
            'tiles': palette('tiles', [(0.45, 0.13, 0.06), (0.36, 0.1, 0.05), (0.52, 0.2, 0.08), (0.3, 0.12, 0.08)], 0.7),
            'stone': solid('stone', (0.48, 0.46, 0.42), 0.85, moss=True, var=0.08), 'slate': solid('slate', (0.13, 0.15, 0.19), 0.6, moss=True),
            'wood': solid('wood', (0.33, 0.2, 0.1), 0.85), 'brick': solid('brick', (0.42, 0.14, 0.08), 0.85, moss=True, var=0.1),
            'dirt': solid('dirt', (0.32, 0.24, 0.13), 0.95), 'asphalt': solid('asphalt', (0.05, 0.05, 0.055), 0.6, moss=True),
            'concrete': solid('concrete', (0.42, 0.42, 0.41), 0.8, moss=True, var=0.06),
            'steel': solid('steel', (0.2, 0.21, 0.23), 0.4, metal=0.8), 'loco': solid('loco', (0.08, 0.08, 0.09), 0.4),
            'wagon': palette('wagon', [(0.4, 0.07, 0.05), (0.15, 0.22, 0.32), (0.3, 0.25, 0.18)], 0.6),
            'city': windows_mat('city', [(0.6, 0.58, 0.54), (0.45, 0.42, 0.38), (0.66, 0.5, 0.36), (0.36, 0.38, 0.4), (0.72, 0.7, 0.66), (0.5, 0.3, 0.22)], cols=3.2, rows=4.2, strength=6.0),
            'tower': windows_mat('tower', [(0.13, 0.18, 0.24), (0.2, 0.24, 0.3), (0.32, 0.36, 0.4)], glass=(0.05, 0.09, 0.14), cols=4.5, rows=6.0, mortar=0.2,
                                 light=(1.0, 0.78, 0.5), lit=0.42, strength=1.6),
            'lamp': solid('lamp', (1, 0.8, 0.45), 0.5),
        }
        self.terrain(); self.layout(); self.light_rig()

    def terrain(self):
        M = self.M; N = 120; st = 2 * HALF / N; vs, fs, mi = [], [], []
        for j in range(N + 1):
            for i in range(N + 1):
                x, y = -HALF + i * st, -HALF + j * st; vs.append((x, y, ground(x, y)))
        for j in range(N):
            for i in range(N):
                a = j * (N + 1) + i; fs.append((a, a + 1, a + N + 2, a + N + 1)); mi.append(0)
        loop = [(i, 0) for i in range(N)] + [(N, j) for j in range(N)] + [(i, N) for i in range(N, 0, -1)] + [(0, j) for j in range(N, 0, -1)]
        base = len(vs)
        for i, j in loop:
            x, y, _ = vs[j * (N + 1) + i]; vs.append((x, y, BOTTOM))
        L = len(loop)
        for k in range(L):
            i0, j0 = loop[k]; i1, j1 = loop[(k + 1) % L]
            fs.append((base + k, base + (k + 1) % L, j1 * (N + 1) + i1, j0 * (N + 1) + i0)); mi.append(1)
        fs.append(tuple(range(base + L - 1, base - 1, -1))); mi.append(1)
        me = bpy.data.meshes.new('terrain'); me.from_pydata(vs, [], fs); me.update()
        me.materials.append(M['grass']); me.materials.append(M['soil']); me.polygons.foreach_set('material_index', mi)
        me.polygons.foreach_set('use_smooth', [m == 0 for m in mi])
        o = bpy.data.objects.new('terrain', me); bpy.context.scene.collection.objects.link(o); o.color = (0, 1, 0, 1)
        # Wasser (Fluss): flacher Block, an der Seite des Dioramas sichtbar
        mb = MB(); mb.box(0, 0, BOTTOM + 0.45, 2 * HALF - 0.006, 2 * HALF - 0.006, -0.008 - BOTTOM - 0.45)
        w = bpy.data.objects.new('water', mb.mesh('water', [M['water']])); bpy.context.scene.collection.objects.link(w); w.color = (0, 1, 0, 1)
        self.water = w

    # ---- Meshes (Vorlagen)
    def tree_meshes(self):
        M = self.M; out = []
        for k in range(3):
            mb = MB(); mb.cyl(0, 0, -0.02, 0.011, 0.07, 6, 0)
            mb.cone(0, 0, 0.03, 0.062, 0.13, 8, 1); mb.cone(0, 0, 0.1, 0.046, 0.12 + 0.02 * k, 8, 1)
            out.append(('pine', mb.mesh(f'pine{k}', [M['trunk'], M['pine']])))
        for k in range(3):
            mb = MB(); mb.cyl(0, 0, -0.02, 0.012, 0.09, 6, 0)
            mb.sphere(0, 0, 0.115 + 0.01 * k, 0.062 + 0.008 * k, 7, 5, 1, 0.95)
            if k == 2: mb.sphere(0.03, 0.02, 0.09, 0.04, 6, 4, 1)
            out.append(('leaf', mb.mesh(f'oak{k}', [M['trunk'], M['leaf']])))
        return out

    def layout(self):
        M, F, r = self.M, self.F, self.rnd
        trees = self.tree_meshes()
        # -- Wald (Poisson-artig)
        pts = []
        for _ in range(9000):
            x, y = r.uniform(-HALF + 0.07, HALF - 0.07), r.uniform(-HALF + 0.07, HALF - 0.07)
            if river_d(x, y) < 0.27: continue
            if all((x - a) ** 2 + (y - b) ** 2 > 0.095 ** 2 for a, b in pts): pts.append((x, y))
            if len(pts) > 1150: break
        self.trees = []
        for x, y in pts:
            kind, me = trees[r.randrange(6) if ground(x, y) < 0.2 else r.randrange(3)]
            it = self.add(me, (x, y, ground(x, y) - 0.005), rz=r.uniform(0, 6.28), kind='tree', s0=r.uniform(0.8, 1.2))
            it['regrow'] = None; self.trees.append(it)

        def clear(x, y, rad, frame):
            """Bäume im Umkreis verschwinden kurz vor dem Bau."""
            for t in self.trees:
                if (t['loc'].x - x) ** 2 + (t['loc'].y - y) ** 2 < rad ** 2:
                    t['off'] = min(t['off'], frame - r.uniform(2, 7))

        def at(x, y, dz=0.0): return (x, y, ground(x, y) + dz)
        self.clear = clear
        # -- erste Siedlung (Hütten + Lagerfeuer), linkes Ufer
        huts = []
        for k, (dx, dy) in enumerate(((0.02, 0.1), (0.15, 0.04), (-0.11, 0.12), (0.08, -0.12), (-0.15, -0.06), (0.2, -0.1), (-0.04, -0.19))):
            x, y = WEST[0] + dx, WEST[1] + dy; on = F(1004 + k * 12)
            mb = MB(); mb.cyl(0, 0, -0.02, 0.045, 0.065, 9, 0); mb.cone(0, 0, 0.045, 0.065, 0.075, 9, 1)
            it = self.add(mb.mesh('hut', [M['hutwall'], M['straw']]), at(x, y), on=on, off=F(1300 + 40 * k)); huts.append(it)
            clear(x, y, 0.1, on)
        clear(WEST[0], WEST[1], 0.32, F(1002))
        self.smoke_src((WEST[0] + 0.03, WEST[1] + 0.02, ground(*WEST) + 0.01), F(1003), F(1260), size=1.0)
        # -- Felder
        fields = []
        zones = [((0.95, 1.85), (-1.85, -0.95)), ((-0.98, -0.5), (0.35, 1.85)), ((0.3, 0.8), (0.4, 1.8)), ((-0.98, -0.5), (-1.85, -1.0))]
        for zi, ((x0, x1), (y0, y1)) in enumerate(zones):
            y = y0
            while y < y1 - 0.12:
                x = x0; h = r.uniform(0.17, 0.26)
                while x < x1 - 0.12:
                    w = r.uniform(0.2, 0.3); cx, cy = x + w / 2, y + h / 2
                    if buildable(cx, cy, 0.06, 0.16, 0.33):
                        on = F(1050 + zi * 90 + r.uniform(0, 300))
                        mb = MB(); mb.box(0, 0, -0.03, w - 0.03, h - 0.03, 0.036)
                        it = self.add(mb.mesh('field', [M['field']]), at(cx, cy), on=on, off=F(r.uniform(1860, 1960)), rz=r.uniform(-0.08, 0.08))
                        fields.append(it); clear(cx, cy, 0.16, on)
                    x += w
                y += h
        # -- Straßen (Feldweg -> Asphalt)
        def road(points, on_dirt, on_asph, width=0.06, off=None):
            segs = []
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                L = math.hypot(bx - ax, by - ay); n = max(1, int(L / 0.1))
                for k in range(n):
                    x0, y0 = ax + (bx - ax) * k / n, ay + (by - ay) * k / n; x1, y1 = ax + (bx - ax) * (k + 1) / n, ay + (by - ay) * (k + 1) / n
                    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                    if river_d(cx, cy) < 0.3: continue
                    segs.append((cx, cy, math.hypot(x1 - x0, y1 - y0), math.atan2(y1 - y0, x1 - x0)))
            for cx, cy, L, ang in segs:
                d = math.hypot(cx - CENTER[0], cy - CENTER[1])
                mb = MB(); mb.box(0, 0, -0.03, L + 0.012, width, 0.036)
                t = self.add(mb.mesh('dirt', [M['dirt']]), at(cx, cy), on=on_dirt + d * 25, off=on_asph + d * 20, rz=ang)
                clear(cx, cy, 0.07, t['on'])
                mb = MB(); mb.box(0, 0, -0.03, L + 0.012, width * 1.25, 0.039)
                self.add(mb.mesh('asph', [M['asphalt']]), at(cx, cy), on=on_asph + d * 20, off=(off or F(2330)) + r.uniform(0, 40), rz=ang, kind='decay',
                         moss=(F(2135), F(2300)), sink=0.05)
        road([(-0.95, ROAD_EW_Y), (1.92, ROAD_EW_Y)], F(1085), F(1935))
        road([(ROAD_NS_X, -1.92), (ROAD_NS_X, 0.05)], F(1280), F(1945))
        road([(ROAD_W_X, -1.92), (ROAD_W_X, 1.9)], F(1330), F(1950))
        # -- Brücken (Holz -> Stein -> modern, zweite moderne Brücke)
        def bridge(y, kind, on, off, dz=0.07):
            rx = river_x(y); mb = MB()
            if kind == 'wood':
                mb.box(0, 0, dz - 0.012, 0.64, 0.07, 0.014, 0)
                for px in (-0.12, 0.0, 0.12): mb.box(px, 0, -0.08, 0.016, 0.016, dz + 0.07, 0)
                me = mb.mesh('bridge_w', [M['wood']])
            elif kind == 'stone':
                mb.box(0, 0, dz - 0.02, 0.66, 0.085, 0.03, 0)
                for px in (-0.15, 0.0, 0.15): mb.box(px, 0, -0.08, 0.05, 0.085, dz + 0.06, 0)
                me = mb.mesh('bridge_s', [M['stone']])
            else:
                mb.box(0, 0, dz, 0.72, 0.1, 0.02, 0)
                for px in (-0.18, 0.18): mb.box(px, 0, -0.08, 0.035, 0.07, dz + 0.08, 1)
                for px in (-0.18, 0.18): mb.box(px, 0, dz, 0.012, 0.012, 0.16, 1)
                me = mb.mesh('bridge_m', [M['concrete'], M['steel']])
            return self.add(me, (rx, y, 0.0), on=on, off=off, rz=0.0, kind='decay' if kind == 'modern' else 'pop',
                            **({'moss': (F(2140), F(2280)), 'tilt': (F(2200), F(2330), 0.35), 'sink': 0.12} if kind == 'modern' else {}))
        bridge(ROAD_EW_Y, 'wood', F(1080), F(1560))
        bridge(ROAD_EW_Y, 'stone', F(1560), F(1958))
        bridge(ROAD_EW_Y, 'modern', F(1958), F(2380), 0.09)
        bridge(0.85, 'modern', F(1995), F(2420), 0.09)
        # -- Mühle am Fluss
        mx = river_x(0.35) + 0.3
        mb = MB(); mb.box(0, 0, -0.03, 0.12, 0.1, 0.11, 0); mb.gable(0, 0, 0.08, 0.12, 0.12, 0.06, 1)
        mb.cyl(-0.075, 0, 0.04, 0.055, 0.02, 12, 2)
        mill = self.add(mb.mesh('mill', [M['plaster'], M['tiles'], M['wood']]), at(mx, 0.35), on=F(1130), off=F(1900), rz=math.pi / 2)
        clear(mx, 0.35, 0.12, mill['on'])
        # -- Kirche
        cx, cy = CENTER[0] - 0.02, CENTER[1] - 0.2
        mb = MB(); mb.box(0, 0, -0.04, 0.2, 0.11, 0.15, 0); mb.gable(0, 0, 0.11, 0.2, 0.12, 0.07, 1)
        mb.box(-0.12, 0, -0.04, 0.07, 0.07, 0.3, 0); mb.pyramid(-0.12, 0, 0.26, 0.075, 0.075, 0.14, 1)
        church = self.add(mb.mesh('church', [M['stone'], M['slate']]), at(cx, cy), on=F(1195), off=F(2520), kind='decay',
                          moss=(F(2140), F(2320)), tilt=(F(2250), F(2480), 0.12), sink=0.2)
        clear(cx, cy, 0.17, church['on']); self.church = (cx, cy)
        # -- Burg auf dem Hügel
        bx, by = CASTLE; gz = ground(bx, by)
        parts = []
        mb = MB(); mb.box(0, 0, -0.06, 0.16, 0.16, 0.3, 0); mb.box(0, 0, 0.24, 0.18, 0.18, 0.02, 0)
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)): mb.box(sx * 0.07, sy * 0.07, 0.26, 0.04, 0.04, 0.035, 0)
        parts.append((mb.mesh('keep', [M['stone']]), (bx, by, gz), F(1240), 'keep'))
        for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
            tx, ty = bx + sx * 0.24, by + sy * 0.22
            mb = MB(); mb.cyl(0, 0, -0.12, 0.045, 0.32, 12, 0); mb.cone(0, 0, 0.2, 0.06, 0.12, 12, 1)
            parts.append((mb.mesh('tower', [M['stone'], M['slate']]), (tx, ty, ground(tx, ty)), F(1275 + 10 * k), 'tower'))
        for k, ((ax, ay), (cx2, cy2)) in enumerate(zip(((-1, -1), (1, -1), (1, 1), (-1, 1)), ((1, -1), (1, 1), (-1, 1), (-1, -1)))):
            x0, y0, x1, y1 = bx + ax * 0.24, by + ay * 0.22, bx + cx2 * 0.24, by + cy2 * 0.22
            L = math.hypot(x1 - x0, y1 - y0); mx_, my_ = (x0 + x1) / 2, (y0 + y1) / 2
            mb = MB(); mb.box(0, 0, -0.14, L, 0.03, 0.27, 0)
            for q in range(-4, 5): mb.box(q * L / 9, 0, 0.13, L / 20, 0.032, 0.025, 0)
            parts.append((mb.mesh('wall', [M['stone']]), (mx_, my_, min(ground(x0, y0), ground(x1, y1), ground(mx_, my_)) + 0.02), F(1320 + 10 * k), ('wall', math.atan2(y1 - y0, x1 - x0))))
        for me, loc, on, tag in parts:
            rz = tag[1] if isinstance(tag, tuple) else 0.0
            keep = tag == 'keep'
            self.add(me, loc, on=on, off=1e9 if keep else F(2450 + r.uniform(0, 300)), rz=rz, kind='decay',
                     moss=(F(2140), F(2330)), tilt=(F(2200), F(2600), 0.0 if keep else r.uniform(0.1, 0.3)), sink=0.18 if keep else 0.5, ruin=keep)
        clear(bx, by, 0.45, F(1235))
        # -- Dorfhäuser (wachsen von innen nach außen), Stadtmauer-artige Verdichtung
        houses = []
        for zone, n, y0, y1, rad in ((CENTER, 46, 1150, 1780, 0.75), (WEST, 18, 1230, 1800, 0.45), ((0.55, 1.0), 10, 1450, 1820, 0.4)):
            tries = 0
            while n > 0 and tries < 4000:
                tries += 1
                a = r.uniform(0, 6.28); d = rad * math.sqrt(r.uniform(0, 1)); x, y = zone[0] + d * math.cos(a), zone[1] + d * math.sin(a)
                if not buildable(x, y, 0.05, 0.13, 0.33): continue
                if abs(y - ROAD_EW_Y) < 0.07 or abs(x - ROAD_NS_X) < 0.07 or abs(x - ROAD_W_X) < 0.07 or abs(y - RAIL_Y) < 0.1: continue
                if math.hypot(x - self.church[0], y - self.church[1]) < 0.18: continue
                if any((x - h['loc'].x) ** 2 + (y - h['loc'].y) ** 2 < 0.105 ** 2 for h in houses): continue
                w, dd, hh = r.uniform(0.07, 0.11), r.uniform(0.055, 0.075), r.uniform(0.045, 0.075)
                mb = MB(); mb.box(0, 0, -0.04, w, dd, hh + 0.04, 0); mb.gable(0, 0, hh, w + 0.012, dd + 0.014, r.uniform(0.03, 0.045), 1)
                on = F(y0 + (y1 - y0) * (d / rad) ** 1.3 + r.uniform(-30, 30))
                it = self.add(mb.mesh('house', [M['plaster'], M['tiles']]), at(x, y), on=on, off=1e9, rz=r.choice((0.0, math.pi / 2)) + r.uniform(-0.15, 0.15))
                houses.append(it); clear(x, y, 0.09, on); n -= 1
        self.houses = houses
        # -- Eisenbahn (Damm + Gleis) mit Tunnelportal im Westen und Zug
        x = -1.18; segs = []
        while x < HALF - 0.02:
            segs.append(x); x += 0.12
        rail_on = F(1868)
        for k, x in enumerate(segs):
            gz = ground(x, RAIL_Y); top = max(gz, 0.06) + 0.012
            mb = MB(); mb.box(0, 0, -0.1, 0.125, 0.07, top + 0.1 - 0.012, 0); mb.box(0, -0.014, top - 0.012, 0.125, 0.006, 0.008, 1); mb.box(0, 0.014, top - 0.012, 0.125, 0.006, 0.008, 1)
            mats = [M['stone'] if river_d(x, RAIL_Y) < 0.33 else M['dirt'], M['steel']]
            self.add(mb.mesh('rail', mats), (x, RAIL_Y, 0.0), on=rail_on + k * 0.8, off=F(2360) + r.uniform(0, 40), kind='decay', sink=0.1, moss=(F(2140), F(2300)))
            clear(x, RAIL_Y, 0.09, rail_on + k * 0.8)
        mb = MB(); mb.box(0, 0, -0.1, 0.05, 0.16, 0.22, 0); mb.box(0.03, 0, 0.0, 0.012, 0.075, 0.08, 1)
        self.add(mb.mesh('portal', [M['stone'], M['loco']]), (-1.2, RAIL_Y, ground(-1.2, RAIL_Y)), on=rail_on - 3, off=F(2500), kind='decay', moss=(F(2140), F(2300)), sink=0.1)
        self.rail_z = lambda x: max(ground(x, RAIL_Y), 0.06) + 0.012
        cars = []
        for k in range(4):
            mb = MB()
            if k == 0:
                mb.box(0, 0, 0.0, 0.13, 0.05, 0.05, 0); mb.cyl(0.04, 0, 0.05, 0.012, 0.03, 8, 0); me = mb.mesh('loco', [M['loco']])
            else:
                mb.box(0, 0, 0.0, 0.12, 0.05, 0.045, 0); me = mb.mesh('wagon', [M['wagon']])
            o = bpy.data.objects.new(me.name, me); bpy.context.scene.collection.objects.link(o); o.color = (0, 1, 0, 1); cars.append(o)
        self.train = dict(cars=cars, on=F(1872), off=F(2015))
        self.train_smoke = self.smoke_src((0, 0, 0), F(1872), F(1960), size=0.5, n=6, period=18)
        # -- Fabriken mit Schornsteinen
        self.factories = []
        for k, (x, y) in enumerate(((-0.72, 1.05), (-0.74, 1.55), (0.62, 1.45))):
            gz = ground(x, y); on = F(1840 + 18 * k)
            mb = MB(); mb.box(0, 0, -0.05, 0.3, 0.2, 0.13, 0)
            for q in range(4): mb.gable(-0.1125 + q * 0.075, 0, 0.08, 0.075, 0.2, 0.04, 0)
            for q, (cx_, cy_) in enumerate(((0.1, 0.13), (-0.04, 0.13))): mb.cyl(cx_, cy_, -0.03, 0.022, 0.38 - 0.06 * q, 10, 0, 0.017)
            it = self.add(mb.mesh('factory', [M['brick']]), (x, y, gz), on=on, off=F(1990 + 10 * k), kind='pop')
            clear(x, y, 0.27, on); self.factories.append(it)
            for q, (cx_, cy_) in enumerate(((0.1, 0.13), (-0.04, 0.13))):
                self.smoke_src((x + cx_, y + cy_, gz + 0.35 - 0.06 * q), on + 6, F(1985 + 10 * k), size=1.2, n=9, period=34)
        # -- Stadt: Raster auf beiden Ufern, innen zuerst; innerste Plätze -> Hochhäuser
        cells = []
        for gx in [0.32 + 0.255 * k for k in range(7)]:
            for gy in [-1.84 + 0.255 * k for k in range(8)]:
                cells.append((gx + r.uniform(-0.015, 0.015), gy + r.uniform(-0.015, 0.015)))
        for gx in (-0.95, -0.52):
            for gy in [-1.84 + 0.255 * k for k in range(15)]:
                cells.append((gx, gy))
        city = []
        for x, y in cells:
            if not buildable(x, y, 0.07, 0.15, 0.4): continue
            if abs(y - ROAD_EW_Y) < 0.13 or abs(x - ROAD_NS_X) < 0.12 or abs(x - ROAD_W_X) < 0.11 or abs(y - RAIL_Y) < 0.15: continue
            if math.hypot(x - self.church[0], y - self.church[1]) < 0.2: continue
            if math.hypot(x - CASTLE[0], y - CASTLE[1]) < 0.5: continue
            city.append((math.hypot(x - CENTER[0], y - CENTER[1] - 0.1), x, y))
        city.sort()
        n_sky = 9; self.city = []
        self.ruin = None
        for k, (d, x, y) in enumerate(city):
            gz = ground(x, y)
            w, dd = r.uniform(0.15, 0.2), r.uniform(0.14, 0.19)
            on = F(1925 + 110 * min(1.0, d / 1.9) + r.uniform(-8, 8))
            if k < n_sky:
                h = [1.35, 1.1, 0.95, 0.9, 0.8, 0.72, 0.68, 0.6, 0.55][k] * r.uniform(0.95, 1.05)
                mid_h = r.uniform(0.22, 0.32)
                mb = MB(); mb.box(0, 0, -0.06, w, dd, mid_h + 0.06, 0); mb.box(0, 0, mid_h, w * 0.4, dd * 0.4, 0.025, 1)
                mid = self.add(mb.mesh('mid', [M['city'], M['concrete']]), (x, y, gz), on=on, off=F(2030 + 6 * k), kind='pop', win=True)
                sw, sd = w * r.uniform(0.75, 0.9), dd * r.uniform(0.75, 0.9)
                mb = MB(); mb.box(0, 0, -0.06, sw, sd, h + 0.06, 0)
                if k % 3 == 0: mb.box(0, 0, h, sw * 0.6, sd * 0.6, 0.06, 0); mb.cyl(0, 0, h + 0.06, 0.006, 0.12, 6, 1)
                elif k % 3 == 1: mb.pyramid(0, 0, h, sw, sd, 0.08, 0)
                else: mb.box(0, 0, h, sw * 1.04, sd * 1.04, 0.015, 1)
                ruin = (k == 0)
                it = self.add(mb.mesh('sky', [M['tower'], M['steel']]), (x, y, gz), on=F(2032 + 7 * k), off=1e9 if ruin else F(2300 + r.uniform(0, 420)), kind='decay', win=True,
                              moss=(F(2135 + r.uniform(0, 30)), F(2400)), tilt=(F(2160 + r.uniform(0, 60)), F(2520), r.uniform(0.06, 0.16) if not ruin else 0.13),
                              sink=0.42 if ruin else r.uniform(0.3, 0.6), ruin=ruin, h=h)
                if ruin: self.ruin = (x, y)
                self.city.append(it); self.city.append(mid)
            else:
                h = r.uniform(0.1, 0.42) * (1.2 - 0.5 * min(1, d / 1.6))
                mb = MB(); mb.box(0, 0, -0.06, w, dd, h + 0.06, 0)
                if r.random() < 0.6: mb.box(r.uniform(-0.03, 0.03), r.uniform(-0.03, 0.03), h, 0.05, 0.04, 0.03, 1)
                it = self.add(mb.mesh('mid', [M['city'], M['concrete']]), (x, y, gz), on=on, off=F(2260 + r.uniform(0, 400)), kind='decay', win=True,
                              moss=(F(2135 + r.uniform(0, 40)), F(2380)), tilt=(F(2150 + r.uniform(0, 80)), F(2450), r.uniform(0.04, 0.14)), sink=r.uniform(0.4, 0.8), h=h)
                self.city.append(it)
            # Häuser/Felder/Bäume auf diesem Platz verschwinden vorher
            for hs in self.houses:
                if abs(hs['loc'].x - x) < w / 2 + 0.06 and abs(hs['loc'].y - y) < dd / 2 + 0.06: hs['off'] = min(hs['off'], on - r.uniform(3, 10))
            for fl in fields:
                if abs(fl['loc'].x - x) < 0.26 and abs(fl['loc'].y - y) < 0.24: fl['off'] = min(fl['off'], on - 4)
            clear(x, y, 0.16, on)
        # übrige Fachwerkhäuser verschwinden spätestens mit der Moderne
        for hs in self.houses:
            if hs['off'] > 1e8: hs['off'] = F(r.uniform(1940, 2010))
        # Lichter aus: Gebäude für Gebäude (Welle von außen nach innen), kurzes Flackern
        lo0, lo1 = F(2110.5), F(2122)
        for it in self.items:
            if it.get('win'):
                d = math.hypot(it['loc'].x - CENTER[0], it['loc'].y - CENTER[1])
                it['lights_out'] = lo0 + (lo1 - lo0) * (1 - min(1.0, d / 2.0)) ** 1.2 + r.uniform(-2, 2)
                if it.get('ruin'): it['lights_out'] = lo1 + 3
        # Natur kehrt zurück: alle gerodeten Bäume wachsen wieder (von außen nach innen), nicht auf den Ruinen
        g0, g1 = F(2190), F(2900)
        keepouts = [self.ruin, CASTLE]
        for t in self.trees:
            if t['off'] < 1e8:
                d = math.hypot(t['loc'].x - CENTER[0], t['loc'].y - CENTER[1])
                if any(k and math.hypot(t['loc'].x - k[0], t['loc'].y - k[1]) < 0.13 for k in keepouts): continue
                t['regrow'] = max(t['off'] + 10, g0 + (g1 - g0) * (1 - min(1.0, d / 2.4)) + r.uniform(-25, 25))
        # Stadtlichter am Boden (Straßenlaternen als kleine Punkte) – nur nachts sichtbar
        self.lamps = []
        for it in self.items:
            if it['o'].data.name.startswith('asph') and r.random() < 0.45:
                mb = MB(); mb.sphere(0, 0, 0.03, 0.008, 5, 3, 0)
                lp = self.add(mb.mesh('lamp', [M['lamp']]), (it['loc'].x, it['loc'].y + 0.045, it['loc'].z), on=it['on'], off=F(2118) + r.uniform(-3, 3), kind='lamp')
                self.lamps.append(lp)
        self.lamp_mat = M['lamp']; P = M['lamp'].node_tree.nodes['Principled BSDF']; P.inputs['Emission Color'].default_value = (1, 0.75, 0.4, 1)

    def smoke_src(self, src, on, off, size=1.0, n=7, period=30):
        objs = []
        for k in range(n):
            mb = MB(); mb.sphere(0, 0, 0, 0.02, 7, 5, 0)
            o = bpy.data.objects.new('puff', mb.mesh('puff', [self.M['smoke']])); bpy.context.scene.collection.objects.link(o)
            o.color = (0, 0, 0, 1); o.visible_shadow = False; objs.append(o)
        rec = dict(objs=objs, src=Vector(src), on=on, off=off, size=size, period=period); self.smoke.append(rec); return rec

    # ---- Licht / Kamera
    def light_rig(self):
        sc = bpy.context.scene
        self.sun = S.light('SUN', (0, 0, 5), 4.0, (1, 0.85, 0.65), name='sun'); self.sun.data.angle = math.radians(3.5)
        self.moon = S.light('SUN', (0, 0, 5), 0.0, (0.55, 0.65, 1.0), name='moon'); self.moon.data.angle = math.radians(2)
        self.moon.rotation_euler = (math.radians(50), 0, math.radians(140))
        w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree; L = nt.links.new
        bg_amb = nt.nodes['Background']
        bg_cam = nt.nodes.new('ShaderNodeBackground'); lp = nt.nodes.new('ShaderNodeLightPath'); mix = nt.nodes.new('ShaderNodeMixShader')
        tc = nt.nodes.new('ShaderNodeTexCoord'); sp = nt.nodes.new('ShaderNodeSeparateXYZ'); L(tc.outputs['Window'], sp.inputs[0])
        ramp = nt.nodes.new('ShaderNodeValToRGB'); L(sp.outputs['Y'], ramp.inputs['Fac']); L(ramp.outputs['Color'], bg_cam.inputs['Color'])
        L(lp.outputs['Is Camera Ray'], mix.inputs['Fac']); L(bg_amb.outputs[0], mix.inputs[1]); L(bg_cam.outputs[0], mix.inputs[2])
        L(mix.outputs[0], nt.nodes['World Output'].inputs['Surface'])
        self.bg_amb, self.bg_ramp = bg_amb, ramp
        cam = bpy.data.cameras.new('cam'); cam.lens = self.case.get('lens', 30); cam.dof.use_dof = True; cam.dof.aperture_fstop = self.case.get('fstop', 2.2)
        cam.sensor_fit = 'VERTICAL'; cam.sensor_height = 36
        self.cam = S.link(bpy.data.objects.new('cam', cam)); sc.camera = self.cam

    def tod(self, f):
        """Tageszeit: 0 = goldener Nachmittag, 1 = Nacht (aus der Falldatei: [[bild, nacht], …])."""
        k = self.case['night']
        if f <= k[0][0]: return k[0][1]
        for (f0, a), (f1, b) in zip(k, k[1:]):
            if f <= f1: t = (f - f0) / (f1 - f0); t = t * t * (3 - 2 * t); return a + (b - a) * t
        return k[-1][1]

    def loco_x(self, f):
        return -1.2 + ((f - self.train['on']) * 0.065) % 3.6

    # ---- Zustand je Bild
    def apply(self, f):
        F = self.F; n = self.tod(f); r = random.Random(int(f) * 7919)
        # Licht
        dusk = math.sin(math.pi * min(1.0, n / 0.75)) if n < 0.75 else 0.0
        elev = lerp(30.0, -4.0, min(1.0, n / 0.8))
        az = self.case.get('sun_az', -50.0)
        self.sun.rotation_euler = (math.radians(90 - elev), 0, math.radians(az))
        self.sun.data.energy = 5.6 * (1 - smooth(0.55, 0.85, n)) * (1 - 0.35 * dusk)
        self.sun.data.color = lerp((1.0, 0.8, 0.56), (1.0, 0.42, 0.18), min(1.0, dusk * 1.3 + 0.0))
        self.moon.data.energy = 2.2 * smooth(0.5, 1.0, n)
        amb = lerp(lerp((0.2, 0.25, 0.32), (0.32, 0.2, 0.2), dusk), (0.03, 0.045, 0.09), smooth(0.4, 1.0, n))
        self.bg_amb.inputs['Color'].default_value = (*amb, 1); self.bg_amb.inputs['Strength'].default_value = 0.36
        top = lerp(lerp((0.018, 0.03, 0.045), (0.06, 0.04, 0.07), dusk), (0.004, 0.006, 0.016), smooth(0.4, 1.0, n))
        bot = lerp(lerp((0.11, 0.1, 0.095), (0.42, 0.17, 0.08), dusk), (0.018, 0.024, 0.05), smooth(0.4, 1.0, n))
        els = self.bg_ramp.color_ramp.elements; els[0].position = 0.0; els[0].color = (*bot, 1); els[1].position = 1.0; els[1].color = (*top, 1)
        self.water.data.materials[0].node_tree.nodes['flow'].inputs['Location'].default_value = (0, -f * 0.004, 0)
        night_win = smooth(0.25, 0.85, n)
        P = self.lamp_mat.node_tree.nodes['Principled BSDF']; P.inputs['Emission Strength'].default_value = 25 * night_win
        # Objekte
        for it in self.items:
            o = it['o']; s = 1.0; loc = it['loc'].copy(); rot = [0.0, 0.0, it['rz']]; moss = 0.0; light = 0.0
            if it['kind'] == 'tree':
                s0 = it['s0']
                if f >= it['off'] and not (it['regrow'] and f >= it['regrow']):
                    k = (f - it['off']) / OUT; s = max(0.0, 1 - k) ** 1.5
                elif it['regrow'] and f >= it['regrow']:
                    s = pop((f - it['regrow']) / (POP + 4))
                s *= s0
            else:
                if f < it['on']: s = 0.0
                else: s = pop((f - it['on']) / POP)
                if f >= it['off']:
                    k = (f - it['off']) / (OUT * (3 if it['kind'] == 'decay' else 1))
                    if it['kind'] == 'decay':
                        s *= max(0.0, 1 - k) ** 0.7; loc.z -= 0.15 * min(1, k)
                    else:
                        s *= max(0.0, 1 - k) ** 2
                if 'moss' in it: moss = smooth(it['moss'][0], it['moss'][1], f)
                if 'tilt' in it:
                    t0, t1, ang = it['tilt']; k = smooth(t0, t1, f)
                    ax = 1 if int(abs(it['loc'].x) * 1000) % 2 else -1
                    rot[0] += ang * k * ax; rot[1] += ang * 0.6 * k
                    loc.z -= it.get('sink', 0.1) * it.get('h', 0.25) * k
                if it.get('win'):
                    lo = it.get('lights_out', 1e9)
                    if f < lo - 5: light = night_win
                    elif f < lo: light = night_win * (1.0 if r.random() < 0.45 else 0.0)
                    else: light = 0.0
                if it['kind'] == 'lamp': s = 1.0 if (it['on'] <= f < it['off'] and night_win > 0.05) else 0.0
            vis = s > 0.003
            o.hide_render = not vis
            if vis:
                o.scale = (s, s, s); o.location = loc; o.rotation_euler = rot; o.color = (light, 1, moss, 1)
        # Zug
        tr = self.train; tr['pos'] = None
        act = tr['on'] <= f < tr['off']
        for k, o in enumerate(tr['cars']):
            x = self.loco_x(f) - k * 0.135
            show = act and -1.16 < x < HALF - 0.08
            o.hide_render = not show
            if show:
                o.location = (x, RAIL_Y, self.rail_z(x)); o.color = (0, 1, 0, 1)
                if k == 0: tr['pos'] = Vector((x + 0.04, RAIL_Y, self.rail_z(x) + 0.08))
        # Rauch
        for rec in self.smoke:
            src = rec['src']; is_train = rec is self.train_smoke
            act = smooth(rec['on'], rec['on'] + 10, f) * (1 - smooth(rec['off'] - 10, rec['off'], f))
            for k, o in enumerate(rec['objs']):
                ph = ((f / rec['period']) + k / len(rec['objs'])) % 1.0
                a = math.sin(math.pi * ph) * 0.85 * act
                if is_train:
                    fe = f - ph * rec['period']; xe = self.loco_x(fe) + 0.04
                    if not (self.train['on'] <= fe < self.train['off'] and -1.12 < xe < HALF - 0.1): a = 0.0
                    src = Vector((xe, RAIL_Y, self.rail_z(xe) + 0.08))
                o.hide_render = a < 0.02
                if not o.hide_render:
                    sz = rec['size'] * (0.6 + 2.6 * ph)
                    o.location = (src.x + 0.12 * ph * rec['size'] + 0.01 * math.sin(k * 2.1), src.y + 0.04 * ph, src.z + 0.3 * ph * rec['size'] + 0.01)
                    o.scale = (sz, sz, sz); o.color = (0, a, 0, 1)
        # Kamera: langsamer Orbit + Heranfahren
        c = self.case['camera']; n_all = self.case['shots'][0]['dur'] * FPS; u = min(1.0, max(0.0, (f - 1) / n_all)); e = u * u * (3 - 2 * u)
        a = math.radians(lerp(c['az'][0], c['az'][1], e)); rad = lerp(c['dist'][0], c['dist'][1], e); hz = lerp(c['height'][0], c['height'][1], e)
        tz = lerp(c['target_z'][0], c['target_z'][1], e)
        pos = Vector((rad * math.sin(a), -rad * math.cos(a), hz)); tgt = Vector((c.get('target_x', 0.0), c.get('target_y', 0.0), tz))
        self.cam.location = pos; self.cam.rotation_euler = (tgt - pos).to_track_quat('-Z', 'Y').to_euler()
        self.cam.data.dof.focus_distance = (tgt - pos).length


def pop(k):
    if k <= 0: return 0.0
    if k >= 1: return 1.0
    c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (k - 1) ** 3 + c1 * (k - 1) ** 2


def render_frames(case, out, frames, pct, spp):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    W_ = World(case); W_.build()
    sc.render.use_persistent_data = True
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in frames:
        sc.frame_set(f); W_.apply(f)
        S.render(out / f'{f:04d}.png', pct, spp, exposure=case.get('exposure', 0.0))
    return W_


def export_events(case_path):
    """Zeitpunkte für den Ton (Endschnitt läuft ohne Blender): Auftauchen von Bauten, Lichter aus, Zug, Kirche, Nachwuchs."""
    case = json.loads(Path(case_path).read_text(encoding='utf-8'))
    S.reset(); W_ = World(case); W_.build(); F = W_.F
    pops = []
    for it in W_.items:
        nm = it['o'].data.name
        if it['kind'] in ('tree', 'lamp') or nm.startswith(('dirt', 'asph', 'rail')): continue
        if 1 <= it['on'] < 640: pops.append([round(it['on'], 1), nm.rstrip('.0123456789')])
    regrow = sorted(round(t['regrow'], 1) for t in W_.trees if t.get('regrow'))
    out = sorted(round(it['lights_out'], 1) for it in W_.items if it.get('lights_out'))
    case['events'] = {'pops': sorted(pops), 'regrow': regrow, 'lights_out': out,
                      'train': [round(W_.train['on'], 1), round(W_.train['off'], 1)], 'church': round(F(1195), 1),
                      'factories': [round(F(1840 + 18 * k), 1) for k in range(3)], 'bridge_fall': round(F(2200), 1)}
    Path(case_path).write_text(json.dumps(case, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('events:', len(pops), 'pops,', len(regrow), 'regrow,', len(out), 'lights')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', nargs='?', type=int, default=67)
    ap.add_argument('spp', nargs='?', type=int, default=24)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args()
    if a.shot == 'events': return export_events(a.case)
    case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    n = math.ceil(case['shots'][0]['dur'] * FPS) + 1
    if a.frames:
        frames = [int(x) for x in a.frames.split(',')]
    else:
        f0, f1 = (map(int, a.range.split('-')) if a.range else (1, n))
        frames = list(range(f0, min(f1, n) + 1))
    shot = case['shots'][0]['shot'] if a.shot == 'stills' else a.shot
    render_frames(case, Path(a.out) / shot, frames, a.pct, a.spp)


if __name__ == '__main__':
    main()
