"""AFTER DARK – Blender-Szenenbaukasten (Cycles).

Bausteine: Regengasse, Hotel-Fassade, Fenster/Tür-Sets, Mensch (MakeHuman hm08, CC0) als Hauptfigur
oder Silhouette, Requisiten (Hut, Taschenuhr, Schirm). Assets: engine/afterdark/assets/ (fetch_assets.py).
"""
import json
import math
import random
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Matrix, Quaternion

ASSETS = Path(__file__).parent / 'assets'
CAMSEG = []     # [(f0, f1, Kamera)] – Schnitte zwischen Kameras innerhalb einer Szene
STEPS = []      # Schritt-Ereignisse der aktuellen Szene (für synchrone Schrittgeräusche)
RAIN3D = []     # 3D-Regen-Objekte, die pro Frame fallen


# ---------------------------------------------------------------- Grundlagen
def reset():
    STEPS.clear(); RAIN3D.clear(); CAMSEG.clear()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def link(o):
    bpy.context.scene.collection.objects.link(o)
    return o


def mat(name, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    for k, v in kw.items():
        p.inputs[k].default_value = v
    return m


def assign(o, m):
    o.data.materials.clear(); o.data.materials.append(m); return o


def cube(loc, scale, m=None, name='cube'):
    bpy.ops.mesh.primitive_cube_add(location=loc); o = bpy.context.object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)   # nur Größe übernehmen, Ursprung bleibt (Drehungen um die Mitte)
    if m: assign(o, m)
    return o


def cyl(loc, r, d, m=None, v=32, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d, location=loc, rotation=rot); o = bpy.context.object
    if m: assign(o, m)
    bpy.ops.object.shade_smooth()
    return o


def bump_noise(m, scale, strength, distance=0.02):
    nt = m.node_tree; P = nt.nodes['Principled BSDF']
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = 8
    b = nt.nodes.new('ShaderNodeBump'); b.inputs['Strength'].default_value = strength; b.inputs['Distance'].default_value = distance
    nt.links.new(nz.outputs['Fac'], b.inputs['Height']); nt.links.new(b.outputs['Normal'], P.inputs['Normal'])
    return m


class M:
    """Materialbibliothek (einmal pro Szene)."""

    def __init__(self):
        self.iron = mat('iron', **{'Base Color': (0.012, 0.012, 0.012, 1), 'Metallic': 1, 'Roughness': 0.35})
        self.warm = mat('window_warm', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (1.0, 0.55, 0.22, 1), 'Emission Strength': 6})
        self.glass = mat('glass_dark', **{'Base Color': (0.008, 0.01, 0.013, 1), 'Roughness': 0.04, 'Specular IOR Level': 0.8})
        self.neon = mat('neon', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (0.1, 0.85, 1.0, 1), 'Emission Strength': 25})
        self.neon_red = mat('neon_red', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (1.0, 0.12, 0.08, 1), 'Emission Strength': 18})
        self.lantern = mat('lantern', **{'Base Color': (1, 0.8, 0.5, 1), 'Emission Color': (1.0, 0.72, 0.4, 1), 'Emission Strength': 30})
        self.wood = bump_noise(mat('wood', **{'Base Color': (0.05, 0.03, 0.018, 1), 'Roughness': 0.5}), 60, 0.3)
        self.stone = bump_noise(mat('stone', **{'Base Color': (0.06, 0.058, 0.055, 1), 'Roughness': 0.6}), 30, 0.4)
        self.brick = self._brick()
        self.cobble = self._cobble()

    def _brick(self):
        m = bpy.data.materials.new('brick'); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
        tc = nt.nodes.new('ShaderNodeTexCoord'); bt = nt.nodes.new('ShaderNodeTexBrick')
        bt.inputs['Scale'].default_value = 2.4; bt.inputs['Mortar Size'].default_value = 0.014; bt.inputs['Bias'].default_value = 0.1
        bt.inputs['Color1'].default_value = (0.11, 0.055, 0.035, 1); bt.inputs['Color2'].default_value = (0.065, 0.035, 0.028, 1)
        bt.inputs['Mortar'].default_value = (0.045, 0.043, 0.04, 1)
        nt.links.new(tc.outputs['Object'], bt.inputs['Vector'])
        dirt = nt.nodes.new('ShaderNodeTexNoise'); dirt.inputs['Scale'].default_value = 1.6; dirt.inputs['Detail'].default_value = 6
        nt.links.new(tc.outputs['Object'], dirt.inputs['Vector'])
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs['Factor'].default_value = 0.7
        nt.links.new(bt.outputs['Color'], mix.inputs['A']); nt.links.new(dirt.outputs['Color'], mix.inputs['B'])
        nt.links.new(mix.outputs['Result'], P.inputs['Base Color'])
        P.inputs['Roughness'].default_value = 0.42   # regennass
        fine = nt.nodes.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 90; fine.inputs['Detail'].default_value = 10
        nt.links.new(tc.outputs['Object'], fine.inputs['Vector'])
        add = nt.nodes.new('ShaderNodeMath'); add.operation = 'MULTIPLY_ADD'; add.inputs[1].default_value = 0.15
        nt.links.new(fine.outputs['Fac'], add.inputs[0]); nt.links.new(bt.outputs['Fac'], add.inputs[2])
        bb = nt.nodes.new('ShaderNodeBump'); bb.inputs['Strength'].default_value = 0.8; bb.inputs['Distance'].default_value = 0.015
        nt.links.new(add.outputs['Value'], bb.inputs['Height']); nt.links.new(bb.outputs['Normal'], P.inputs['Normal'])
        return m

    def _cobble(self):
        m = bpy.data.materials.new('cobble'); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
        tc = nt.nodes.new('ShaderNodeTexCoord')
        vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.feature = 'DISTANCE_TO_EDGE'; vor.inputs['Scale'].default_value = 7.5
        nt.links.new(tc.outputs['Object'], vor.inputs['Vector'])
        mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Max'].default_value = 0.07
        nt.links.new(vor.outputs['Distance'], mr.inputs['Value'])
        pud = nt.nodes.new('ShaderNodeTexNoise'); pud.inputs['Scale'].default_value = 0.35; pud.inputs['Detail'].default_value = 4
        nt.links.new(tc.outputs['Object'], pud.inputs['Vector'])
        pm = nt.nodes.new('ShaderNodeMapRange'); pm.inputs['From Min'].default_value = 0.52; pm.inputs['From Max'].default_value = 0.555
        nt.links.new(pud.outputs['Fac'], pm.inputs['Value'])
        var = nt.nodes.new('ShaderNodeTexNoise'); var.inputs['Scale'].default_value = 25
        nt.links.new(tc.outputs['Object'], var.inputs['Vector'])
        col = nt.nodes.new('ShaderNodeMix'); col.data_type = 'RGBA'
        col.inputs['A'].default_value = (0.012, 0.012, 0.014, 1); col.inputs['B'].default_value = (0.055, 0.052, 0.05, 1)
        nt.links.new(var.outputs['Fac'], col.inputs['Factor']); nt.links.new(col.outputs['Result'], P.inputs['Base Color'])
        rough = nt.nodes.new('ShaderNodeMix'); rough.data_type = 'FLOAT'
        rough.inputs['A'].default_value = 0.3; rough.inputs['B'].default_value = 0.02
        nt.links.new(pm.outputs['Result'], rough.inputs['Factor']); nt.links.new(rough.outputs['Result'], P.inputs['Roughness'])
        bh = nt.nodes.new('ShaderNodeMix'); bh.data_type = 'FLOAT'; bh.inputs['B'].default_value = 1.0
        nt.links.new(pm.outputs['Result'], bh.inputs['Factor']); nt.links.new(mr.outputs['Result'], bh.inputs['A'])
        bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.7; bump.inputs['Distance'].default_value = 0.02
        nt.links.new(bh.outputs['Result'], bump.inputs['Height']); nt.links.new(bump.outputs['Normal'], P.inputs['Normal'])
        return m


# ---------------------------------------------------------------- Welt
def world(color=(0.004, 0.006, 0.012)):
    w = bpy.data.worlds.new('night'); bpy.context.scene.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (*color, 1)


def light(kind, loc, energy, color, rot=(0, 0, 0), size=0.2, spot=None, name='l'):
    L = bpy.data.lights.new(name, kind); L.energy = energy; L.color = color
    if kind == 'AREA': L.size = size
    else: L.shadow_soft_size = size
    if spot: L.spot_size = math.radians(spot); L.spot_blend = 0.6
    o = link(bpy.data.objects.new(name, L)); o.location = loc; o.rotation_euler = [math.radians(a) for a in rot]
    return o


def fog(loc, scale, density=0.01, color=(0.8, 0.85, 1.0)):
    o = cube(loc, scale, name='fog'); o.display_type = 'WIRE'
    m = bpy.data.materials.new('fog'); m.use_nodes = True; nt = m.node_tree
    nt.nodes.remove(nt.nodes['Principled BSDF'])
    v = nt.nodes.new('ShaderNodeVolumePrincipled'); v.inputs['Density'].default_value = density
    v.inputs['Anisotropy'].default_value = 0.55; v.inputs['Color'].default_value = (*color, 1)
    nt.links.new(v.outputs['Volume'], nt.nodes['Material Output'].inputs['Volume']); assign(o, m)
    return o


def street_lamp(mm, x, y, energy=2600, name='lamp'):
    cyl((x, y, 1.8), 0.06, 3.6, mm.iron, 16)
    cyl((x, y, 0.12), 0.12, 0.24, mm.iron, 16)
    lan = mm.lantern.copy(); lan.name = f'{name}_lantern'
    cyl((x, y, 3.85), 0.2, 0.42, lan, 6)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.28, depth=0.2, location=(x, y, 4.15)); assign(bpy.context.object, mm.iron)
    light('SPOT', (x, y, 3.7), energy, (1.0, 0.72, 0.42), rot=(14, -12, 0), size=0.15, spot=95, name=name)
    light('POINT', (x, y, 3.85), 180, (1.0, 0.7, 0.4), size=0.2, name=f'{name}_glow')


def alley(mm, seed=3, hotel_y=11.0, lit=0.22, lamp=(-1.25, 6.5), fog_density=0.01, far_lights=True, dress=True):
    """Regengasse entlang +Y, Wände bei x=±3.75. Rechts bei hotel_y das Hotel (nur 1 Fenster hell: Managerbüro)."""
    rnd = random.Random(seed)
    st = cube((0, 20, -0.05), (3.8, 30, 0.05), mm.cobble, 'street')
    for side in (-1, 1):
        for k in range(9):
            y0 = -2 + k * 6.5; h = rnd.uniform(9, 14)
            hotel = side == 1 and abs(y0 - hotel_y) < 3.3
            cube((side * 5.75, y0, h / 2), (2, 3.2, h / 2), mm.brick, 'house')
            cube((side * 3.78, y0 - 3.2, h / 2), (0.08, 0.12, h / 2), mm.stone)       # Hauskante / Fallrohr-Ecke
            for fl in range(1, int(h // 3)):
                for wy in (-1.6, 0, 1.6):
                    on = (hotel and fl == 2 and wy == 0) if hotel else rnd.random() < lit
                    cube((side * 3.74, y0 + wy, fl * 3.1 + 0.6), (0.03, 0.45, 0.75), mm.warm if on else mm.glass, 'window')
                    cube((side * 3.70, y0 + wy, fl * 3.1 - 0.17), (0.08, 0.55, 0.04), mm.stone)   # Fensterbank
            if not hotel:
                cube((side * 3.74, y0 + 2.6, 1.15), (0.05, 0.55, 1.15), mm.warm if rnd.random() < 0.3 else mm.wood, 'door')
            else:
                hotel_sign(mm, side * 3.55, y0 - 1.0)
    street_lamp(mm, *lamp)
    if far_lights:
        light('POINT', (1.2, 28, 4), 3000, (1.0, 0.7, 0.45), size=0.3, name='far1')
        light('POINT', (-0.4, 15, 5), 1200, (1.0, 0.68, 0.4), size=0.3, name='far2')
    light('AREA', (1.5, 9.5, 3.0), 260, (0.55, 0.7, 1.0), rot=(-60, 0, 160), size=2, name='rim')
    fog((0, 15, 4), (3.7, 18, 4), fog_density)
    world()
    if dress:
        dress_alley(mm, seed, hotel_y)
    return st


# ---------------------------------------------------------------- Requisiten-Bibliothek (Lukas 04.12.: „mehr Gegenstände im Hintergrund/Raum“)
def _rmat(name, col, rough=0.5, metal=0.0, coat=0.0, bump=None):
    m = mat(name, **{'Base Color': (*col, 1), 'Roughness': rough, 'Metallic': metal, 'Coat Weight': coat})
    return bump_noise(m, *bump) if bump else m


def trash_bin(loc, rnd, lid_open=False):
    m = _rmat('bin', (0.05, 0.07, 0.05), 0.35, 0.6, 0.4, (40, 0.3, 0.004))
    b = cyl((loc[0], loc[1], 0.45), 0.27, 0.9, m, 24); b.rotation_euler.z = rnd.uniform(0, 6)
    lid = cyl((loc[0], loc[1], 0.92), 0.29, 0.04, m, 24)
    if lid_open: lid.rotation_euler.x = math.radians(70); lid.location.y += 0.25; lid.location.z += 0.2
    for z in (0.25, 0.65): cyl((loc[0], loc[1], z), 0.275, 0.03, m, 24)


def crate(loc, rnd, s=0.5, m=None):
    m = m or _rmat('crate', (0.11, 0.07, 0.04), 0.7, bump=(25, 0.6, 0.01))
    o = cube((loc[0], loc[1], loc[2] + s / 2), (s / 2, s / 2, s / 2), m, 'crate'); o.rotation_euler.z = math.radians(rnd.uniform(-15, 15))
    dark = _rmat('crate_gap', (0.02, 0.015, 0.01), 0.8)
    for dz in (-0.17, 0.0, 0.17):   # Lattenfugen
        g = cube((loc[0], loc[1], loc[2] + s / 2 + dz * s * 2), (s / 2 + 0.003, s / 2 + 0.003, 0.006), dark); g.rotation_euler.z = o.rotation_euler.z
    return o


def barrel(loc, rnd):
    m = _rmat('barrel', (0.12, 0.04, 0.03), 0.45, 0.7, 0.3, (30, 0.4, 0.005))
    cyl((loc[0], loc[1], 0.45), 0.29, 0.9, m, 24)
    for z in (0.15, 0.75): cyl((loc[0], loc[1], z), 0.3, 0.04, _rmat('rib', (0.05, 0.05, 0.05), 0.4, 0.8), 24)


def cardboard(loc, rnd):
    m = _rmat('cardboard', (0.16, 0.11, 0.06), 0.85, bump=(15, 0.5, 0.01))
    o = cube((loc[0], loc[1], 0.18), (rnd.uniform(0.2, 0.32), rnd.uniform(0.2, 0.3), 0.18), m, 'box')
    o.rotation_euler = (math.radians(rnd.uniform(-6, 6)), math.radians(rnd.uniform(-8, 8)), math.radians(rnd.uniform(0, 90)))


def poster(loc, rot_z, rnd, w=0.45, h=0.65):
    tint = tuple(c * 0.7 for c in rnd.choice(((0.45, 0.1, 0.06), (0.1, 0.14, 0.26), (0.5, 0.42, 0.25), (0.35, 0.33, 0.3), (0.55, 0.5, 0.42))))
    m = bump_noise(mat('poster', **{'Base Color': (*tint, 1), 'Roughness': 0.6}), 6, 0.8, 0.01)
    o = cube(loc, (0.004, w / 2, h / 2), m, 'poster'); o.rotation_euler.z = math.radians(rot_z)
    o.rotation_euler.x = math.radians(rnd.uniform(-3, 3))


def drainpipe(x, y, h):
    m = _rmat('pipe', (0.05, 0.05, 0.05), 0.4, 0.8, 0.3)
    cyl((x, y, h / 2), 0.05, h, m, 12)
    for z in range(1, int(h), 2): cyl((x, y, z), 0.065, 0.05, m, 12)


def fire_escape(mm, x, y, levels=3):
    """Feuertreppe (Eisen) an der Hauswand: Podeste mit Geländer und schräge Treppen."""
    side = 1 if x > 0 else -1; m = mm.iron
    for lv in range(levels):
        z = 3.2 + lv * 3.1
        cube((x - side * 0.6, y, z), (0.6, 1.4, 0.03), m)
        for yy in (-1.4, 1.4): cube((x - side * 1.18, y + yy * 0.98, z + 0.5), (0.02, 0.02, 0.5), m)
        cube((x - side * 1.18, y, z + 1.0), (0.02, 1.4, 0.02), m)
        for k in range(14): cube((x - side * 1.18, y - 1.3 + k * 0.2, z + 0.5), (0.008, 0.008, 0.5), m)
        st = cube((x - side * 0.6, y - 0.5, z - 1.55), (0.35, 1.9, 0.025), m); st.rotation_euler.x = math.radians(-50)


def wires(y, x0=-3.7, x1=3.7, z=6.5, sag=0.6, n=24):
    m = _rmat('wire', (0.01, 0.01, 0.01), 0.5)
    pts = [Vector((x0 + (x1 - x0) * i / n, y, z - sag * (1 - (2 * i / n - 1) ** 2))) for i in range(n + 1)]
    for a_, b_ in zip(pts, pts[1:]):
        d_ = b_ - a_; o = cyl(tuple((a_ + b_) / 2), 0.008, d_.length, m, 6)
        o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = d_.to_track_quat('Z', 'Y')


def shop_sign(x, y, text, rnd):
    side = 1 if x > 0 else -1
    cube((x - side * 0.4, y, 3.2), (0.4, 0.02, 0.02), _rmat('signbar', (0.02, 0.02, 0.02), 0.4, 0.9))
    board = _rmat('signboard', (0.06, 0.04, 0.025), 0.6, bump=(20, 0.4, 0.004))
    cube((x - side * 0.6, y, 2.82), (0.32, 0.025, 0.2), board)
    glow = mat('signglow', **{'Base Color': (0.8, 0.75, 0.6, 1), 'Emission Color': (1.0, 0.75, 0.4, 1), 'Emission Strength': 4.0})
    for sgn in (-1, 1):
        text3d(text, (x - side * 0.6, y + sgn * 0.03, 2.82), 0.11, glow, rot=(90, 0, 0 if sgn < 0 else 180))


def awning(x, y, w=1.6):
    side = 1 if x > 0 else -1
    m = bump_noise(mat('awning', **{'Base Color': (0.18, 0.04, 0.03, 1), 'Roughness': 0.6, 'Coat Weight': 0.4}), 8, 0.6, 0.01)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x - side * 0.5, y, 2.55)); o = bpy.context.object
    o.scale = (1.0, w, 1); o.rotation_euler.y = math.radians(-22 * side); assign(o, m)
    o.modifiers.new('s', 'SOLIDIFY').thickness = 0.01


def newspaper(loc, rnd):
    m = bump_noise(mat('paper', **{'Base Color': (0.45, 0.43, 0.38, 1), 'Roughness': 0.9}), 12, 0.9, 0.006)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(loc[0], loc[1], 0.004)); o = bpy.context.object
    o.scale = (0.28, 0.4, 1); o.rotation_euler.z = rnd.uniform(0, 6); assign(o, m)


def grate_steam(x, y):
    """Gullydeckel mit aufsteigendem Dampf (dichter Nebel über dem Gitter)."""
    cyl((x, y, 0.005), 0.32, 0.01, _rmat('grate', (0.02, 0.02, 0.02), 0.35, 0.9), 24)
    fog((x, y, 1.0), (0.45, 0.45, 1.0), 0.18, (0.85, 0.88, 0.9))


def mailbox(loc, rot_z):
    m = _rmat('mailbox', (0.18, 0.02, 0.02), 0.35, 0.3, 0.5)
    o = cube((loc[0], loc[1], 0.75), (0.2, 0.25, 0.32), m); o.rotation_euler.z = math.radians(rot_z)
    cyl((loc[0], loc[1], 0.22), 0.04, 0.44, _rmat('post', (0.02, 0.02, 0.02), 0.5, 0.8), 8)


def trash_bag(loc, rnd, s=0.32):
    m = _rmat('bag', (0.015, 0.015, 0.018), 0.25, 0.0, 0.8, (5, 0.7, 0.03))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=s, location=(loc[0], loc[1], s * 0.75)); o = bpy.context.object
    o.scale = (rnd.uniform(0.9, 1.2), rnd.uniform(0.8, 1.1), rnd.uniform(0.7, 0.95)); o.rotation_euler.z = rnd.uniform(0, 6)
    d = o.modifiers.new('d', 'DISPLACE'); t = bpy.data.textures.new('bagn', 'CLOUDS'); t.noise_scale = 0.25; d.texture = t; d.strength = 0.08
    assign(o, m); bpy.ops.object.shade_smooth()


def pallet(loc, rnd, side):
    m = _rmat('pallet', (0.2, 0.15, 0.09), 0.8, bump=(30, 0.5, 0.006))
    e_rot = math.radians(rnd.uniform(70, 80)) * -side
    for k in range(5):
        o = cube((loc[0], loc[1] - 0.48 + k * 0.24, 0.6), (0.02, 0.07, 0.6), m, 'pallet'); o.rotation_euler.y = e_rot * 0.2
    for z in (0.15, 1.05): o = cube((loc[0] + side * 0.03, loc[1], z), (0.03, 0.55, 0.05), m)


def dress_alley(mm, seed=3, hotel_y=11.0):
    """Gasse beleben: Müll-Ecken (Tonnen, Säcke, Kartons), Kisten, Fässer, Paletten, Plakate, Fallrohre, Feuertreppen,
    Leitungen, Ladenschilder, Markisen, Zeitungen, Briefkästen, dampfende Gullys. Mitte bleibt frei (|x| < 2.5)."""
    rnd = random.Random(seed * 7 + 1)
    doors = [-2 + k * 6.5 + 2.6 for k in range(9)]
    def free(y): return all(abs(y - d) > 0.85 for d in doors)
    for side in (-1, 1):
        y = -2.5
        while y < 38:
            y += rnd.uniform(0.9, 1.7)
            if not free(y): continue
            x = side * rnd.uniform(3.05, 3.35); r = rnd.random()
            if r < 0.25:     # Müll-Ecke
                trash_bin((x, y), rnd, rnd.random() < 0.35)
                for _ in range(rnd.randint(1, 3)): trash_bag((x - side * rnd.uniform(0.3, 0.6), y + rnd.uniform(-0.6, 0.6)), rnd, rnd.uniform(0.22, 0.34))
            elif r < 0.45:   # Kistenstapel
                crate((x, y, 0), rnd, rnd.uniform(0.5, 0.62))
                if rnd.random() < 0.6: crate((x, y + 0.05, 0.55), rnd, 0.45)
                if rnd.random() < 0.5: crate((x - side * 0.05, y + 0.62, 0), rnd, 0.48)
            elif r < 0.57:
                barrel((x, y), rnd)
                if rnd.random() < 0.5: barrel((x, y + 0.62), rnd)
            elif r < 0.72:
                for _ in range(rnd.randint(2, 4)): cardboard((x - side * rnd.uniform(0, 0.4), y + rnd.uniform(-0.4, 0.4)), rnd)
            elif r < 0.82: pallet((side * 3.62, y), rnd, side)
            elif r < 0.9: trash_bag((x, y), rnd)
            elif r < 0.95: mailbox((x, y), 90)
        for k in range(22):   # Plakate
            yy = rnd.uniform(-3, 38)
            if free(yy): poster((side * 3.735, yy, rnd.uniform(1.2, 2.1)), 0, rnd, rnd.uniform(0.4, 0.7), rnd.uniform(0.55, 0.9))
        for k in range(9): drainpipe(side * 3.66, -2 + k * 6.5 - 3.05, rnd.uniform(9, 12))
    fire_escape(mm, -3.75, 17.5, 3); fire_escape(mm, 3.75, 30.5, 3)
    for y in (2.5, 8.0, 12.5, 17.0, 21.0, 26.0, 30.0): wires(y, z=rnd.uniform(5.8, 7.8), sag=rnd.uniform(0.3, 0.9))
    shop_sign(-3.72, 9.0, 'PAWN', rnd); shop_sign(3.72, 22.0, 'BAR', rnd); shop_sign(-3.72, 27.5, 'CLOCKS', rnd); shop_sign(3.72, 3.5, 'LAUNDRY', rnd)
    awning(-3.72, 13.6); awning(3.72, 20.1, 1.4); awning(-3.72, 33.0, 1.4)
    for _ in range(10): newspaper((rnd.uniform(-2.4, 2.4), rnd.uniform(2, 32)), rnd)
    grate_steam(1.6, 9.5); grate_steam(-1.2, 24.0)


def hotel_sign(mm, x, y):
    cube((x + 0.15, y, 4.6), (0.08, 0.06, 1.3), mm.iron)
    bpy.ops.object.text_add(location=(x, y, 6.2), rotation=(math.radians(90), 0, math.radians(-90)))
    t = bpy.context.object; t.data.body = 'H\nO\nT\nE\nL'; t.data.size = 0.42; t.data.align_x = 'CENTER'
    t.data.space_line = 0.85; t.data.extrude = 0.02; assign(t, mm.neon_red)
    light('POINT', (x - 0.4, y, 4.8), 80, (1.0, 0.15, 0.1), size=0.4, name='neon_glow')


# ---------------------------------------------------------------- Mensch (MakeHuman hm08, CC0)
_MH = {}


def _mh_data():
    if not _MH:
        V, F, grp = [], [], None
        for ln in open(ASSETS / 'base.obj'):
            if ln.startswith('v '):
                x, y, z = map(float, ln.split()[1:4]); V.append((x * 0.1, -z * 0.1, y * 0.1 + 0.845))
            elif ln.startswith('g '):
                grp = ln.split()[1]
            elif ln.startswith('f ') and grp == 'body':
                F.append([int(p.split('/')[0]) - 1 for p in ln.split()[1:]])
        skel = json.load(open(ASSETS / 'default.mhskel'))
        W = json.load(open(ASSETS / 'default_weights.mhw'))['weights']
        best = {}
        for bn, lst in W.items():
            for i, w in lst:
                if w > best.get(i, ('', 0))[1]: best[i] = (bn, w)
        J = {k: sum((Vector(V[i]) for i in v), Vector()) / len(v) for k, v in skel['joints'].items()}
        _MH.update(V=V, F=F, skel=skel, W=W, best=best, J=J)
    return _MH


SKIN = ('head', 'neck', 'jaw', 'eye', 'lolid', 'uplid', 'tongue', 'special', 'temporalis', 'levator', 'oris', 'orbicularis',
        'risorius', 'wrist', 'metacarpal', 'finger')


def _mesh_part(name, keep, displace=0.0, m=None):
    d = _mh_data(); V, F, best = d['V'], d['F'], d['best']
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], F); me.update()
    o = link(bpy.data.objects.new(name, me))
    for bn, lst in d['W'].items():
        vg = o.vertex_groups.new(name=bn)
        for i, w in lst: vg.add([i], w, 'REPLACE')
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    kill = [v for v in bm.verts if not keep(v.index, best.get(v.index, ('', 0))[0], Vector(V[v.index]))]
    bmesh.ops.delete(bm, geom=kill, context='VERTS'); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    if displace:
        dm = o.modifiers.new('inflate', 'DISPLACE'); dm.strength = displace; dm.mid_level = 0
    if m: o.data.materials.append(m)
    return o


def _rig(name):
    d = _mh_data(); skel, J = d['skel'], d['J']
    arm = bpy.data.armatures.new(name); rig = link(bpy.data.objects.new(name, arm))
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT')
    for bn, b in skel['bones'].items():
        eb = arm.edit_bones.new(bn); eb.head = J[b['head']]; eb.tail = J[b['tail']]
    for bn, b in skel['bones'].items():
        if b['parent']: arm.edit_bones[bn].parent = arm.edit_bones[b['parent']]
    bpy.ops.object.mode_set(mode='POSE')
    return rig


def _aim(rig, bn, target):
    pb = rig.pose.bones[bn]; bpy.context.view_layer.update()
    cur = (pb.tail - pb.head).normalized()
    R = cur.rotation_difference(Vector(target).normalized())
    Mq = pb.matrix.to_quaternion()
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = pb.rotation_quaternion @ (Mq.inverted() @ R @ Mq)


def human(name, loc, face_deg=0.0, look='elias', hat=True, coat=True, umbrella=False, head_down=0.18, arms='down'):
    """look: 'elias' (Haut sichtbar) oder 'silhouette' (komplett schwarz, für Nebenfiguren/Verdächtige im Schatten)."""
    d = _mh_data(); J, skel = d['J'], d['skel']
    sil = look == 'silhouette'
    black = mat(f'{name}_black', **{'Base Color': (0.003, 0.003, 0.003, 1), 'Roughness': 0.9})
    skin = black if sil else mat(f'{name}_skin', **{'Base Color': (0.26, 0.17, 0.13, 1), 'Roughness': 0.5,
                                                   'Subsurface Weight': 0.3, 'Subsurface Radius': (1.0, 0.35, 0.2)})
    cloth = black if sil else bump_noise(mat(f'{name}_cloth', **{'Base Color': (0.016, 0.016, 0.02, 1), 'Roughness': 0.85}), 300, 0.2)
    wool = black if sil else bump_noise(mat(f'{name}_wool', **{'Base Color': (0.032, 0.03, 0.034, 1), 'Roughness': 0.68,
                                                                'Coat Weight': 0.3, 'Coat Roughness': 0.12}), 420, 0.3, 0.004)
    shoe = black if sil else mat(f'{name}_shoe', **{'Base Color': (0.008, 0.006, 0.005, 1), 'Roughness': 0.2})
    rig = _rig(f'{name}_rig')
    for s, sx in (('L', 1), ('R', -1)):
        if arms == 'umbrella' and s == 'R':
            _aim(rig, f'upperarm01.{s}', (0.25 * sx, -0.35, -1)); _aim(rig, f'lowerarm01.{s}', (0.1 * sx, -1, 0.35))
        else:
            _aim(rig, f'upperarm01.{s}', (0.2 * sx, 0.04, -1)); _aim(rig, f'lowerarm01.{s}', (0.12 * sx, -0.28, -1))
    _aim(rig, 'head', (0, -head_down, 1))
    for s_, sx in (('L', 1), ('R', -1)):   # Beine näher zusammen (Modell steht breitbeinig): Oberschenkel/Schienbein fast senkrecht
        _aim(rig, f'upperleg02.{s_}', (0.018 * sx, -0.015, -1)); _aim(rig, f'lowerleg01.{s_}', (0.004 * sx, 0.03, -1))
        _aim(rig, f'lowerleg02.{s_}', (0.004 * sx, 0.03, -1))
    relax_hands(rig)
    bpy.ops.object.mode_set(mode='OBJECT')
    z_knee = J[skel['bones']['lowerleg01.L']['head']].z
    z_hip = J[skel['bones']['upperleg01.L']['head']].z
    parts = []
    skin_part = lambda i, bn, p: bn.startswith(SKIN) and not bn.startswith('neck0')
    parts.append(_mesh_part(f'{name}_skin', skin_part, 0.0, skin))
    parts.append(_mesh_part(f'{name}_neck', lambda i, bn, p: bn.startswith('neck0'), 0.0, skin if not coat else cloth))
    parts.append(_mesh_part(f'{name}_pants', lambda i, bn, p: not bn.startswith(SKIN) and not bn.startswith(('foot', 'toe', 'neck'))
                            and p.z < z_hip + 0.05, 0.012, cloth))
    parts.append(_mesh_part(f'{name}_shoes', lambda i, bn, p: bn.startswith(('foot', 'toe')), 0.012, shoe))
    if coat:
        c = _mesh_part(f'{name}_coat', lambda i, bn, p: not bn.startswith(SKIN + ('foot', 'toe', 'neck')) and p.z > z_knee - 0.02,
                       0.03, wool)
        c.modifiers.new('solid', 'SOLIDIFY').thickness = 0.008
        parts.append(c)
    else:
        parts.append(_mesh_part(f'{name}_top', lambda i, bn, p: not bn.startswith(SKIN + ('foot', 'toe', 'neck')) and p.z >= z_hip + 0.05,
                                0.01, cloth))
    for p in parts:
        p.parent = rig; am = p.modifiers.new('arm', 'ARMATURE'); am.object = rig
        p.modifiers.move(len(p.modifiers) - 1, 0)
    extra = []
    if coat:   # langer Mantelschoß vom Becken bis unters Knie (gerade, leicht ausgestellt)
        bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.33, radius2=0.215, depth=z_hip - z_knee + 0.2, end_fill_type='NOTHING',
                                        location=(0, 0.01, (z_hip + z_knee) / 2 - 0.08))
        sk = bpy.context.object; sk.scale = (1.0, 0.72, 1); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); assign(sk, wool)
        bm = bmesh.new(); bm.from_mesh(sk.data)
        vert_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.05]
        bmesh.ops.subdivide_edges(bm, edges=vert_edges, cuts=8, use_grid_fill=False)
        bm.to_mesh(sk.data); bm.free(); bpy.ops.object.shade_smooth()
        # Mantelschoß folgt den Oberschenkeln (Gewichte nach Höhe und Seite) -> schwingt beim Gehen mit
        top = max(v.co.z for v in sk.data.vertices); bot = min(v.co.z for v in sk.data.vertices)
        g_root = sk.vertex_groups.new(name='spine05'); g_l = sk.vertex_groups.new(name='upperleg01.L'); g_r = sk.vertex_groups.new(name='upperleg01.R')
        for v in sk.data.vertices:
            wz = (top - (v.co.z + sk.location.z - sk.location.z)) / max(1e-6, top - bot)
            wz = min(1.0, max(0.0, wz)) ** 1.2
            side = 0.5 + 0.5 * max(-1.0, min(1.0, v.co.x / 0.12))      # 1 = links (+x), 0 = rechts
            g_root.add([v.index], 1 - wz, 'REPLACE')
            g_l.add([v.index], wz * side * 0.85, 'REPLACE'); g_r.add([v.index], wz * (1 - side) * 0.85, 'REPLACE')
        sk.modifiers.new('s', 'SOLIDIFY').thickness = 0.01
        am = sk.modifiers.new('arm', 'ARMATURE'); am.object = rig; sk.modifiers.move(len(sk.modifiers) - 1, 0)
        extra.append(sk)
        # Kragen
        hc = J[skel['bones']['neck01']['head']]
        bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.085, radius2=0.075, depth=0.09, end_fill_type='NOTHING', location=(hc.x, hc.y, hc.z + 0.03))
        col = bpy.context.object; col.scale = (1.0, 1.1, 1); assign(col, wool); bpy.ops.object.shade_smooth()
        col.modifiers.new('s', 'SOLIDIFY').thickness = 0.01; extra.append(col)
    hat_parts = fedora(f'{name}_hat', black if sil else None) if hat else []
    if umbrella:
        extra += umbrella_prop(name)
    for o in extra:
        o.parent = rig
    hb = rig.data.bones['head']
    for o in hat_parts:   # Hut folgt dem Kopf (Bone-Parent, Ruhelage als Bezug)
        mw = o.matrix_world.copy()
        o.parent = rig; o.parent_type = 'BONE'; o.parent_bone = 'head'
        o.matrix_parent_inverse = (hb.matrix_local @ Matrix.Translation((0, hb.length, 0))).inverted()
        o.matrix_basis = mw
    rig['base_q'] = {pb.name: list(pb.rotation_quaternion) for pb in rig.pose.bones if pb.rotation_mode == 'QUATERNION'}
    rig.location = loc; rig.rotation_euler = (0, 0, math.radians(face_deg))
    bpy.context.view_layer.update()
    return rig


def relax_hands(rig, curl=None):
    """Entspannte Hände: Finger leicht gekrümmt (statt gestreckter Modellpose), Daumen angelegt, Schultern leicht gesenkt."""
    from mathutils import Euler
    curl = curl or {1: 18, 2: 26, 3: 20}
    for side in ('L', 'R'):
        for fi in range(2, 6):
            for seg in (1, 2, 3):
                bn = f'finger{fi}-{seg}.{side}'
                if bn in rig.pose.bones:
                    pb = rig.pose.bones[bn]; pb.rotation_mode = 'QUATERNION'
                    pb.rotation_quaternion = pb.rotation_quaternion @ Euler((math.radians(curl[seg] + 3 * (fi - 2)), 0, 0)).to_quaternion()
        for seg in (2, 3):
            bn = f'finger1-{seg}.{side}'
            if bn in rig.pose.bones:
                pb = rig.pose.bones[bn]; pb.rotation_mode = 'QUATERNION'
                pb.rotation_quaternion = pb.rotation_quaternion @ Euler((math.radians(12), 0, 0)).to_quaternion()
        bn = f'clavicle.{side}'
        if bn in rig.pose.bones:
            pb = rig.pose.bones[bn]; pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = pb.rotation_quaternion @ Euler((0, 0, math.radians(-4 if side == 'L' else 4))).to_quaternion()


def fedora(name, m=None, at=None, tilt=-6):
    d = _mh_data(); V, best, J, skel = d['V'], d['best'], d['J'], d['skel']
    head_top = max(Vector(V[i]).z for i, (bn, w) in best.items() if bn == 'head')
    hc = J[skel['bones']['head']['head']]
    base = Vector(at) if at else Vector((hc.x, hc.y + 0.004, head_top - 0.055))
    felt = m or bump_noise(mat(name, **{'Base Color': (0.028, 0.024, 0.022, 1), 'Roughness': 0.65, 'Coat Weight': 0.15}), 500, 0.15, 0.003)
    band = m or mat(name + '_band', **{'Base Color': (0.006, 0.006, 0.006, 1), 'Roughness': 0.35})
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1, location=base)
    crown = bpy.context.object; crown.scale = (0.098, 0.115, 0.13)
    bm = bmesh.new(); bm.from_mesh(crown.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < 0], context='VERTS')
    for v in bm.verts:   # Mittelkniff + flache Krone
        v.co.z = min(v.co.z, 0.82) - 0.22 * math.exp(-(v.co.x / 0.18) ** 2) * max(0, v.co.z - 0.5) * 2
    bm.to_mesh(crown.data); bm.free(); assign(crown, felt); bpy.ops.object.shade_smooth()
    crown.modifiers.new('s', 'SOLIDIFY').thickness = 0.04
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1, depth=0.022, location=(base.x, base.y, base.z + 0.012))
    bnd = bpy.context.object; bnd.scale = (0.1, 0.117, 1); assign(bnd, band); bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=1, fill_type='NGON', location=base)
    brim = bpy.context.object; brim.scale = (0.185, 0.2, 1)
    bm = bmesh.new(); bm.from_mesh(brim.data)
    bmesh.ops.inset_region(bm, faces=bm.faces[:], thickness=0.45)
    for v in bm.verts:   # Krempe vorn/hinten leicht runter, seitlich hoch
        r = math.hypot(v.co.x, v.co.y)
        if r > 0.6: v.co.z = 0.018 * (v.co.x ** 2) - 0.025 * (v.co.y ** 2)
    bm.to_mesh(brim.data); bm.free(); assign(brim, felt)
    brim.modifiers.new('s', 'SOLIDIFY').thickness = 0.006; bpy.ops.object.shade_smooth()
    for o in (crown, bnd, brim):
        o.rotation_euler.x += math.radians(tilt)
    return [crown, bnd, brim]


def umbrella_prop(name):
    m = mat(name + '_umb', **{'Base Color': (0.004, 0.004, 0.004, 1), 'Roughness': 0.15, 'Coat Weight': 0.6})
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.55, radius2=0.0, depth=0.28, end_fill_type='NOTHING', location=(-0.12, -0.25, 2.12))
    c = bpy.context.object; assign(c, m); c.modifiers.new('s', 'SOLIDIFY').thickness = 0.004
    st = cyl((-0.12, -0.25, 1.55), 0.008, 1.0, m, 8)
    return [c, st]


# ---------------------------------------------------------------- Requisiten
def hat_on_ground(loc, rot_deg=(0, 0, 25)):
    parts = fedora('lost_hat', at=(0, 0, 0), tilt=0)
    e = bpy.data.objects.new('lost_hat', None); link(e)
    for p in parts: p.parent = e
    e.location = loc; e.rotation_euler = [math.radians(a) for a in rot_deg]
    return e


def pocket_watch(loc, hh=2, mm_=13, rot_deg=(0, 0, -20)):
    gold = mat('gold', **{'Base Color': (0.8, 0.56, 0.25, 1), 'Metallic': 1, 'Roughness': 0.22})
    dial = mat('dial', **{'Base Color': (0.85, 0.82, 0.74, 1), 'Roughness': 0.3})
    ink = mat('ink', **{'Base Color': (0.01, 0.01, 0.01, 1), 'Roughness': 0.4})
    glass = mat('watchglass', **{'Base Color': (1, 1, 1, 1), 'Roughness': 0.0, 'Transmission Weight': 1.0, 'IOR': 1.5})
    e = link(bpy.data.objects.new('watch', None))
    objs = [cyl((0, 0, 0.006), 0.024, 0.012, gold, 48), cyl((0, 0, 0.0125), 0.021, 0.001, dial, 48),
            cyl((0, 0.027, 0.006), 0.004, 0.008, gold, 16)]
    for k in range(12):   # Stundenstriche
        a = math.radians(90 - k * 30)
        o = cube((0.0175 * math.cos(a), 0.0175 * math.sin(a), 0.0132), (0.0006, 0.0022, 0.0003), ink)
        o.rotation_euler.z = a - math.pi / 2; objs.append(o)
    for ang, ln, w in ((90 - (hh % 12 + mm_ / 60) * 30, 0.010, 0.0011), (90 - mm_ * 6, 0.016, 0.0008)):
        a = math.radians(ang)
        o = cube((ln / 2 * math.cos(a), ln / 2 * math.sin(a), 0.0136), (ln / 2, w, 0.0003), ink); o.rotation_euler.z = a
        objs.append(o)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.006, minor_radius=0.0012, location=(0, 0.034, 0.004), rotation=(math.radians(90), 0, 0))
    objs.append(assign(bpy.context.object, gold))
    for k in range(14):   # Kette
        bpy.ops.mesh.primitive_torus_add(major_radius=0.0035, minor_radius=0.0008, location=(0.004 * math.sin(k * 0.6), 0.04 + k * 0.0055, 0.0015),
                                         rotation=(math.radians(90 * (k % 2)), 0, math.radians(20)))
        objs.append(assign(bpy.context.object, gold))
    for o in objs: o.parent = e
    e.location = loc; e.rotation_euler = [math.radians(a) for a in rot_deg]
    return e


def puddle(loc, r=0.25, sx=1.3, sy=0.8):
    water = mat('puddle', **{'Base Color': (0.02, 0.02, 0.02, 1), 'Roughness': 0.0, 'Coat Weight': 1.0})
    bpy.ops.mesh.primitive_circle_add(vertices=40, radius=r, fill_type='NGON', location=(loc[0], loc[1], loc[2] + 0.002))
    o = bpy.context.object; o.scale = (sx, sy, 1); assign(o, water)
    return o


def droplets(center, radius, n=120, seed=5):
    water = mat('drops', **{'Base Color': (1, 1, 1, 1), 'Roughness': 0.0, 'Transmission Weight': 1.0, 'IOR': 1.33})
    rnd = random.Random(seed)
    for _ in range(n):
        r = rnd.uniform(0.001, 0.004)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=r,
                                             location=(center[0] + rnd.uniform(-radius, radius), center[1] + rnd.uniform(-radius, radius), r * 0.3))
        o = bpy.context.object; o.scale.z = 0.45; assign(o, water); bpy.ops.object.shade_smooth()


# ---------------------------------------------------------------- Sets (Wand mit Fenster/Tür)
def wall_with_opening(mm, kind='window', glass='frosted', interior=(1.0, 0.62, 0.3), energy=900):
    """Ziegelwand in der XZ-Ebene bei y=0 (Kamera bei -y). Öffnung: Fenster (Milchglas) oder offene Tür mit Licht dahinter."""
    w = cube((0, 0.15, 3), (4, 0.15, 3), mm.brick, 'wall')
    if kind == 'window':
        hole = (0, 0.15, 1.75); hs = (0.62, 0.4, 0.82)
    else:
        hole = (0, 0.15, 1.15); hs = (0.55, 0.4, 1.15)
    cut = cube(hole, hs, None, 'cut')
    b = w.modifiers.new('hole', 'BOOLEAN'); b.object = cut; b.operation = 'DIFFERENCE'; cut.hide_render = True; cut.hide_viewport = True
    if kind == 'window':
        fg = mat('frosted', **{'Base Color': (0.9, 0.9, 0.9, 1), 'Roughness': 0.38, 'Transmission Weight': 1.0, 'IOR': 1.45})
        cube((0, 0.05, 1.75), (0.6, 0.006, 0.8), fg, 'pane')
        for z in (1.75,):
            cube((0, 0.03, z), (0.6, 0.02, 0.018), mm.wood)
        cube((0, 0.03, 1.75), (0.018, 0.02, 0.8), mm.wood)
        cube((0, -0.05, 0.9), (0.75, 0.12, 0.04), mm.stone)
    else:
        cube((0, -0.4, 0.05), (0.8, 0.4, 0.05), mm.stone, 'step')
        dd = cube((0.62, 0.2, 1.15), (0.04, 0.55, 1.15), mm.wood, 'door'); dd.rotation_euler.z = math.radians(-70)
    # Innenraum
    cube((0, 3.2, 3), (4, 0.1, 3), mm.wood, 'room_back'); cube((0, 1.6, -0.02), (4, 1.6, 0.02), mm.wood, 'room_floor')
    cube((0, 1.6, 3.4), (4, 1.6, 0.02), mm.stone, 'room_ceiling')
    light('AREA', (0, 2.6, 2.4), energy, interior, rot=(60, 0, 180), size=1.6, name='interior')
    light('POINT', (0.4, 1.8, 2.5), energy * 0.15, interior, size=0.3, name='interior2')
    st = cube((0, -3, -0.05), (4, 3, 0.05), mm.cobble, 'street')
    world()
    return w


# ---------------------------------------------------------------- Kamera / Render
def camera(loc, target, lens=35, fstop=2.0, focus=None, active=True):
    cam = bpy.data.cameras.new('cam'); cam.lens = lens; cam.dof.use_dof = fstop is not None
    if fstop: cam.dof.aperture_fstop = fstop
    co = link(bpy.data.objects.new('cam', cam))
    if active: bpy.context.scene.camera = co
    co.location = loc; t = Vector(target)
    co.rotation_euler = (t - co.location).to_track_quat('-Z', 'Y').to_euler()
    cam.dof.focus_distance = (Vector(focus) - co.location).length if focus else (t - co.location).length
    return co


def render(out, pct=100, spp=96, exposure=0.3, w=1080, h=1920):
    sc = bpy.context.scene; r = sc.render
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = pct
    sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.03
    sc.cycles.denoising_use_gpu = False; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 6; sc.cycles.diffuse_bounces = 3; sc.cycles.glossy_bounces = 3; sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 8; sc.cycles.volume_bounces = 1; sc.cycles.volume_step_rate = float(__import__('os').environ.get('AD_VOLSTEP', 6))
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Punchy'; sc.view_settings.exposure = exposure
    r.filepath = str(out); r.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------- Animation
def _q(rig, bn):
    b = rig.get('base_q', {}).get(bn)
    return Quaternion(b) if b else Quaternion()


def _key_bone(rig, bn, f, ax_deg=0.0, ay_deg=0.0, az_deg=0.0):
    pb = rig.pose.bones[bn]; pb.rotation_mode = 'QUATERNION'
    from mathutils import Euler
    pb.rotation_quaternion = _q(rig, bn) @ Euler((math.radians(ax_deg), math.radians(ay_deg), math.radians(az_deg))).to_quaternion()
    pb.keyframe_insert('rotation_quaternion', frame=f)


def face_angle(a, b):
    """Rig-Drehung (Grad), damit die Figur von a nach b läuft (Ruhe-Blickrichtung -Y)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    return math.degrees(math.atan2(dx, -dy))


# Gangkurven (Biomechanik, Winter 1991 – genähert): Prozent des Gangzyklus -> Winkel in Grad, Fersenaufsatz bei 0 %.
GAIT = {
    'hip':   [(0, 25), (10, 21), (30, 5), (50, -10), (60, -6), (70, 8), (85, 24), (100, 25)],      # Beugung nach vorn +
    'knee':  [(0, 4), (12, 17), (25, 10), (40, 4), (55, 20), (65, 50), (73, 60), (85, 30), (95, 5), (100, 4)],
    'ankle': [(0, 0), (8, -7), (25, 6), (45, 10), (55, 2), (62, -16), (72, -6), (85, 1), (100, 0)],  # Dorsalflexion +
    'shoulder': [(0, -16), (50, 14), (100, -16)],      # Arm gegengleich zum Bein derselben Seite
    'elbow': [(0, 12), (50, 28), (100, 12)],
}


GAIT_RUN = {   # Laufen/Rennen (Novacheck 1998, genähert): Standphase ~40 %, danach Flugphase
    'hip':   [(0, 32), (15, 22), (40, -12), (50, -14), (65, 18), (85, 44), (100, 32)],
    'knee':  [(0, 22), (15, 42), (40, 16), (55, 62), (70, 105), (85, 62), (100, 22)],
    'ankle': [(0, 4), (15, 18), (40, -22), (55, -12), (75, 4), (100, 4)],
    'shoulder': [(0, -38), (50, 34), (100, -38)],
    'elbow': [(0, 82), (50, 98), (100, 82)],
}
_MODE = {'curves': None}


def _gait(name, pct):
    """Periodische Catmull-Rom-Interpolation der Gangkurve."""
    pts = (_MODE['curves'] or GAIT)[name]; pct %= 100
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    i = max(k for k in range(len(xs) - 1) if xs[k] <= pct)
    t = (pct - xs[i]) / (xs[i + 1] - xs[i])
    y0 = ys[i - 1] if i > 0 else ys[-2]; y1, y2 = ys[i], ys[i + 1]; y3 = ys[i + 2] if i + 2 < len(ys) else ys[1]
    return 0.5 * ((2 * y1) + (-y0 + y2) * t + (2 * y0 - 5 * y1 + 4 * y2 - y3) * t * t + (-y0 + 3 * y1 - 3 * y2 + y3) * t ** 3)


def _walk_core(rig, a, b, f0, f1, stride=0.58, umbrella=False, settle=0, z=0.0, energy=1.0, mode='walk'):
    """Realistischer Gang nach Biomechanik-Kurven: Hüfte/Knie/Sprunggelenk je Phase, Becken hebt sich in der Standphase
    (2 Wellen pro Zyklus), seitliches Verlagern, Becken- und Schulterrotation gegengleich, Arme pendeln locker mit Ellbogen.
    Anlaufen/Abbremsen weich (Ease), am Ende ruhiges Stehen mit Atmung."""
    ang = face_angle(a, b); rig.rotation_euler = (0, 0, math.radians(ang)); rig.keyframe_insert('rotation_euler', frame=f0)
    dist = math.dist(a, b); n = max(1, f1 - f0)
    fwd = Vector((b[0] - a[0], b[1] - a[1], 0)).normalized() if dist > 1e-6 else Vector((0, -1, 0))
    side = Vector((-fwd.y, fwd.x, 0))
    ease = lambda u: u * u * (3 - 2 * u) if settle else u
    amp_prev = 0.0; cyc_prev = 0.0; p_prev = None
    run = mode == 'run'; _MODE['curves'] = GAIT_RUN if run else None
    for f in range(f0, f1 + 1):
        u = (f - f0) / n
        # Weg mit weichem Abbremsen am Ende, wenn danach gestanden wird
        us = (0.15 * ease(u) + 0.85 * u) if settle else u
        d = dist * us
        cyc = 100 * d / (2 * stride)                     # Gangzyklus in % (linkes Bein Fersenaufsatz bei 0)
        if f > f0 and int(cyc // 50) != int(cyc_prev // 50):   # Fersenaufsatz -> Schritt-Geräusch
            STEPS.append({'frame': f, 'who': rig.name, 'run': run, 'x': p_prev.x if p_prev else a[0], 'y': p_prev.y if p_prev else a[1]})
        cyc_prev = cyc
        amp = min(1.0, 4 * min(u, 1 - u) + 0.35) if settle else min(1.0, 6 * u + 0.4)   # An-/Auslaufen
        amp *= energy
        ha = amp * min(1.3, max(0.8, stride / 0.55))       # Beinwinkel passend zur Schrittlänge (kein Rutschen)
        varr = 1.0 + 0.12 * math.sin(len(rig.name) * 1.7)  # jede Figur geht etwas anders
        bob = (0.055 if run else 0.022) * (0.5 - 0.5 * math.cos(math.radians(cyc * 7.2))) * amp   # 2 Wellen pro Zyklus
        sway = 0.018 * math.sin(math.radians(cyc * 3.6)) * amp
        p = Vector((a[0], a[1], 0)) + fwd * d + side * sway
        rig.location = (p.x, p.y, z + bob - 0.012 * amp); rig.keyframe_insert('location', frame=f); p_prev = p
        for s, off in (('L', 0), ('R', 50)):
            c = cyc + off
            _key_bone(rig, f'upperleg01.{s}', f, -_gait('hip', c) * ha, 0, (0.4 if s == 'L' else -0.4) * amp)
            _key_bone(rig, f'lowerleg01.{s}', f, _gait('knee', c) * ha + 3)
            _key_bone(rig, f'foot.{s}', f, -_gait('ankle', c) * amp)
            if not (umbrella and s == 'R'):
                _key_bone(rig, f'upperarm01.{s}', f, -_gait('shoulder', c + 4) * 0.7 * amp * varr, 0, (3 if s == 'L' else -3))
                _key_bone(rig, f'lowerarm01.{s}', f, -_gait('elbow', c + 8) * amp * varr - 8)
        yaw = 5 * math.sin(math.radians(cyc * 3.6)) * amp
        _key_bone(rig, 'pelvis.L', f, 0, 0, 0); _key_bone(rig, 'pelvis.R', f, 0, 0, 0)
        _key_bone(rig, 'spine05', f, 2, yaw * 0.6, 1.5 * math.sin(math.radians(cyc * 3.6)) * amp)
        _key_bone(rig, 'spine03', f, 10 if run else 3, -yaw * (1.5 if run else 1), 0)   # Oberkörper vorgeneigt, Schultern gegengleich
        _key_bone(rig, 'neck01', f, -2 - 1.2 * math.cos(math.radians(cyc * 7.2)) * amp, yaw * 0.7, 0)   # Kopf bleibt ruhig
        _key_bone(rig, 'head', f, 2 * math.sin(f * 0.05 + len(rig.name)) * amp, 2.5 * math.sin(f * 0.031 + 1), 0)
    for k, f in enumerate(range(f1 + 1, f1 + 1 + settle)):   # stehen + atmen
        rig.location = (b[0], b[1], z); rig.keyframe_insert('location', frame=f)
        br = 1.0 * math.sin(2 * math.pi * k / 54)
        for s in ('L', 'R'):
            _key_bone(rig, f'upperleg01.{s}', f, -2); _key_bone(rig, f'lowerleg01.{s}', f, 5); _key_bone(rig, f'foot.{s}', f, 0)
            if not (umbrella and s == 'R'):
                _key_bone(rig, f'upperarm01.{s}', f, 2); _key_bone(rig, f'lowerarm01.{s}', f, -12)
        _key_bone(rig, 'spine05', f, 1 + br * 0.5); _key_bone(rig, 'spine03', f, 2 + br); _key_bone(rig, 'neck01', f, -1)


def walk(rig, a, b, f0, f1, stride=None, umbrella=False, settle=0, z=0.0, energy=1.0, speed=None, mode='walk', fps=30):
    """Gehen/Rennen mit NATÜRLICHEM Tempo (Lukas 04.12.: „nicht so schnell“): Standard langsames Gehen 1,0 m/s,
    Rennen 4,2 m/s. Reicht die Zeit nicht, wird der Weg gekürzt (statt schneller zu laufen); bleibt Zeit übrig, bleibt die Figur stehen."""
    speed = speed or (4.2 if mode == 'run' else 1.0)
    stride = stride or (1.45 if mode == 'run' else 0.62)
    dist = math.dist(a, b); avail = max(1, f1 - f0)
    need = max(2, int(round(dist / speed * fps)))
    if need > avail:
        k = avail * speed / fps / max(dist, 1e-6); b = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k); need = avail
    f1n = f0 + need
    _walk_core(rig, a, b, f0, f1n, stride, umbrella, settle + (f1 - f1n), z, energy, mode)
    _MODE['curves'] = None
    return b


def look(rig, f0, f1, pitch0, pitch1, yaw0=0.0, yaw1=0.0):
    """Kopf hebt/senkt sich bzw. dreht sich langsam (Grad)."""
    for f in range(f0, f1 + 1):
        u = (f - f0) / max(1, f1 - f0); u = u * u * (3 - 2 * u)
        _key_bone(rig, 'head', f, pitch0 + (pitch1 - pitch0) * u, yaw0 + (yaw1 - yaw0) * u)
        _key_bone(rig, 'neck01', f, 0.4 * (pitch0 + (pitch1 - pitch0) * u))


def breathe(rig, f0, f1, fps=30, head=True):
    """Lebendiges Stehen: Atmen, langsame Gewichtsverlagerung von Bein zu Bein, winzige Kopfbewegungen."""
    sd = len(rig.name) * 0.7
    for f in range(f0, f1 + 1):
        t = f / fps
        br = math.sin(2 * math.pi * t / 3.8 + sd)
        shift = math.sin(2 * math.pi * t / 7.5 + sd)
        _key_bone(rig, 'spine03', f, 1.0 + 0.9 * br, 0, 0.8 * shift)
        _key_bone(rig, 'spine05', f, 0, 0, -1.2 * shift)
        _key_bone(rig, 'upperleg01.L', f, -1, 0, 1.2 * shift); _key_bone(rig, 'upperleg01.R', f, -1, 0, 1.2 * shift)
        _key_bone(rig, 'lowerleg01.L', f, 3 + 2 * max(0, shift)); _key_bone(rig, 'lowerleg01.R', f, 3 + 2 * max(0, -shift))
        if head:
            _key_bone(rig, 'head', f, 1.5 * math.sin(t * 0.9 + sd), 3 * math.sin(t * 0.55 + sd * 2), 0.8 * math.sin(t * 0.7))


def anim_render(out_dir, f0, f1, fps=15, pct=75, spp=20, exposure=0.3):
    sc = bpy.context.scene; sc.render.fps = fps; sc.frame_start, sc.frame_end = f0, f1
    sc.render.use_persistent_data = True
    sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.45
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        for r_ in RAIN3D:   # fallender Regen (9 m/s), nahtlos wiederholt; Bewegungsunschärfe macht echte Schlieren
            step = 9.0 / fps; z0 = -((f * step) % r_['period'])
            for df in (-1, 0, 1):
                r_.location.z = z0 - df * step; r_.keyframe_insert('location', index=2, frame=f + df)
        for a_, b_, c_ in CAMSEG:   # aktive Kamera für diesen Frame (harter Schnitt)
            if a_ <= f <= b_: sc.camera = c_
        sc.frame_set(f)
        render(out_dir / f'{f:04d}.png', pct, spp, exposure)


# ---------------------------------------------------------------- Bahnhof (CASE 002)
def tiles_mat(name='tiles', c1=(0.32, 0.33, 0.31), c2=(0.27, 0.28, 0.27)):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); bt = nt.nodes.new('ShaderNodeTexBrick')
    bt.inputs['Scale'].default_value = 3.2; bt.inputs['Mortar Size'].default_value = 0.01; bt.offset = 0.0
    bt.inputs['Brick Width'].default_value = 0.5; bt.inputs['Row Height'].default_value = 0.25
    bt.inputs['Color1'].default_value = (*c1, 1); bt.inputs['Color2'].default_value = (*c2, 1)
    bt.inputs['Mortar'].default_value = (0.08, 0.08, 0.075, 1)
    nt.links.new(tc.outputs['Object'], bt.inputs['Vector'])
    dirt = nt.nodes.new('ShaderNodeTexNoise'); dirt.inputs['Scale'].default_value = 0.9; dirt.inputs['Detail'].default_value = 7
    nt.links.new(tc.outputs['Object'], dirt.inputs['Vector'])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs['Factor'].default_value = 0.8
    nt.links.new(bt.outputs['Color'], mix.inputs['A']); nt.links.new(dirt.outputs['Color'], mix.inputs['B'])
    nt.links.new(mix.outputs['Result'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.18
    bb = nt.nodes.new('ShaderNodeBump'); bb.inputs['Strength'].default_value = 0.4
    nt.links.new(bt.outputs['Fac'], bb.inputs['Height']); nt.links.new(bb.outputs['Normal'], P.inputs['Normal'])
    return m


def concrete_mat(name='concrete', wet=True):
    m = bump_noise(mat(name, **{'Base Color': (0.11, 0.11, 0.105, 1), 'Roughness': 0.35 if wet else 0.8}), 18, 0.35)
    nt = m.node_tree; P = nt.nodes['Principled BSDF']; tc = nt.nodes.new('ShaderNodeTexCoord')
    st = nt.nodes.new('ShaderNodeTexNoise'); st.inputs['Scale'].default_value = 0.6; st.inputs['Detail'].default_value = 5
    nt.links.new(tc.outputs['Object'], st.inputs['Vector'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].position = 0.45; cr.color_ramp.elements[1].position = 0.6
    cr.color_ramp.elements[0].color = (0.05, 0.05, 0.05, 1); cr.color_ramp.elements[1].color = (0.13, 0.13, 0.125, 1)
    nt.links.new(st.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], P.inputs['Base Color'])
    if wet:   # Pfützen auf dem Bahnsteig
        rr = nt.nodes.new('ShaderNodeMapRange'); rr.inputs['From Min'].default_value = 0.5; rr.inputs['From Max'].default_value = 0.56
        rr.inputs['To Min'].default_value = 0.42; rr.inputs['To Max'].default_value = 0.04
        nt.links.new(st.outputs['Fac'], rr.inputs['Value']); nt.links.new(rr.outputs['Result'], P.inputs['Roughness'])
    return m


def text3d(body, loc, size, m, rot=(90, 0, 0), align='CENTER', extrude=0.0, font=None):
    bpy.ops.object.text_add(location=loc, rotation=[math.radians(a) for a in rot])
    t = bpy.context.object; t.data.body = body; t.data.size = size; t.data.align_x = align; t.data.align_y = 'CENTER'
    t.data.extrude = extrude; assign(t, m)
    return t


def clock(loc, hh=11, mm_=58, r=0.32, rot_z=0, double=True):
    """Bahnhofsuhr (Hängeuhr), weißes Zifferblatt, schwarze Zeiger. Zifferblatt-Normale entlang -Y (vor rot_z)."""
    dial = mat('clockdial', **{'Base Color': (0.9, 0.9, 0.86, 1), 'Roughness': 0.35, 'Emission Color': (1, 0.97, 0.9, 1), 'Emission Strength': 0.35})
    ink = mat('clockink', **{'Base Color': (0.01, 0.01, 0.01, 1), 'Roughness': 0.4})
    rim = mat('clockrim', **{'Base Color': (0.02, 0.02, 0.022, 1), 'Metallic': 1, 'Roughness': 0.3})
    e = link(bpy.data.objects.new('clock', None)); objs = []
    objs.append(cyl((0, 0, 0), r + 0.03, 0.12, rim, 64, rot=(math.radians(90), 0, 0)))
    for sgn in ((-1, 1) if double else (-1,)):
        sx = 1 if sgn < 0 else -1          # Vorderseite (-Y) normal, Rückseite gespiegelt
        objs.append(cyl((0, sgn * 0.061, 0), r, 0.004, dial, 64, rot=(math.radians(90), 0, 0)))
        for k in range(60):
            th = math.radians(k * 6); big = k % 5 == 0
            o = cube((sx * r * 0.86 * math.sin(th), sgn * 0.064, r * 0.86 * math.cos(th)), ((0.006 if big else 0.002), 0.002, (0.035 if big else 0.012)), ink)
            o.rotation_euler.y = sx * th; objs.append(o)
        for th_deg, ln, w in (((hh % 12 + mm_ / 60) * 30, 0.55 * r, 0.012), (mm_ * 6, 0.82 * r, 0.008)):
            th = math.radians(th_deg); d = (sx * math.sin(th), math.cos(th))
            o = cube((d[0] * ln / 2, sgn * 0.068, d[1] * ln / 2), (ln / 2, 0.002, w), ink)
            o.rotation_euler.y = math.atan2(-d[1], d[0]); objs.append(o)
    objs.append(cyl((0, 0, r + 0.5), 0.015, 1.0, rim, 12))
    for o in objs: o.parent = e
    e.location = loc; e.rotation_euler.z = math.radians(rot_z)
    return e


def bench(mm, loc, rot_z=0):
    e = link(bpy.data.objects.new('bench', None)); objs = []
    for k in range(4):
        objs.append(cube((0, -0.2 + k * 0.13, 0.45), (0.9, 0.05, 0.02), mm.wood))
    for k in range(3):
        o = cube((0, 0.2, 0.62 + k * 0.12), (0.9, 0.02, 0.045), mm.wood); objs.append(o)
    for x in (-0.8, 0.8):
        objs.append(cube((x, 0, 0.22), (0.03, 0.22, 0.22), mm.iron))
    for o in objs: o.parent = e
    e.location = loc; e.rotation_euler.z = math.radians(rot_z)
    return e


def cctv_cam(mm, loc, rot_z=0, tilt=-25):
    e = link(bpy.data.objects.new('cctv', None))
    body = cube((0, -0.12, 0), (0.07, 0.17, 0.06), mat('cctvbody', **{'Base Color': (0.5, 0.5, 0.48, 1), 'Roughness': 0.4}))
    lens = cyl((0, -0.3, 0), 0.04, 0.02, mm.glass, 24, rot=(math.radians(90), 0, 0))
    led = mat('led', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (1, 0.05, 0.02, 1), 'Emission Strength': 40})
    l = cube((0.045, -0.3, 0.04), (0.006, 0.004, 0.006), led)
    arm = cube((0, 0.05, 0.05), (0.02, 0.08, 0.02), mm.iron)
    for o in (body, lens, l, arm): o.parent = e
    e.location = loc; e.rotation_euler = (math.radians(tilt), 0, math.radians(rot_z))
    return e


def station(mm, flicker_off=(), fog_density=0.012, train_lights=True):
    """Bahnsteig 4: Bahnsteig x∈[-1, 4.6], Gleis bei x≈-2.6 (1 m tiefer), Dach bei z=4.2, Uhr bei y=9, Anzeigetafel bei y=14."""
    conc = concrete_mat(); tiles = tiles_mat()
    gravel = bump_noise(mat('gravel', **{'Base Color': (0.035, 0.033, 0.03, 1), 'Roughness': 0.75}), 140, 0.9, 0.03)
    yellow = mat('edge', **{'Base Color': (0.55, 0.42, 0.05, 1), 'Roughness': 0.45})
    rail = mat('rail', **{'Base Color': (0.3, 0.28, 0.26, 1), 'Metallic': 1, 'Roughness': 0.25})
    sleeper = bump_noise(mat('sleeper', **{'Base Color': (0.05, 0.045, 0.04, 1), 'Roughness': 0.7}), 50, 0.4)
    roofm = mat('roof', **{'Base Color': (0.03, 0.032, 0.035, 1), 'Roughness': 0.6})
    tube = mat('tube', **{'Base Color': (1, 1, 1, 1), 'Emission Color': (0.82, 0.92, 1.0, 1), 'Emission Strength': 22})
    amber = mat('amber', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (1.0, 0.55, 0.08, 1), 'Emission Strength': 14})
    signw = mat('signw', **{'Base Color': (0.75, 0.76, 0.78, 1), 'Roughness': 0.4})
    signblue = mat('signblue', **{'Base Color': (0.02, 0.06, 0.16, 1), 'Roughness': 0.4})
    cube((1.8, 18, 0.5), (2.8, 30, 0.5), conc, 'platform')
    cube((-0.85, 18, 1.005), (0.15, 30, 0.006), yellow, 'edge')
    cube((-3.5, 18, -0.05), (2.5, 30, 0.05), gravel, 'trackbed')
    for x in (-3.3, -1.9):
        cube((x, 18, 0.12), (0.035, 30, 0.06), rail)
    for k in range(80):
        cube((-2.6, -10 + k * 0.7, 0.03), (1.2, 0.12, 0.04), sleeper)
    cube((-6.2, 18, 2.5), (0.3, 30, 2.5), mm.brick, 'far_wall')
    cube((4.75, 18, 2.6), (0.15, 30, 2.6), tiles, 'back_wall')
    cube((1.9, 18, 4.3), (2.9, 30, 0.06), roofm, 'roof')
    for k in range(9):
        y = -4 + k * 5.5
        cyl((1.8, y, 2.15), 0.09, 4.3, mm.iron, 16)
        cube((1.8, y, 4.15), (0.08, 0.6, 0.12), mm.iron)
        on = k not in flicker_off
        tube_k = mat(f'tube{k}_lantern', **{'Base Color': (1, 1, 1, 1), 'Emission Color': (0.82, 0.92, 1.0, 1), 'Emission Strength': 22})
        t = cube((1.0, y + 2.7, 4.05), (0.05, 0.75, 0.03), tube_k if on else mm.glass, 'tube')
        if on:
            light('AREA', (1.0, y + 2.7, 3.98), 140, (0.82, 0.92, 1.0), rot=(0, 0, 0), size=1.2, name=f'tube{k}')
        if k % 3 == 1:   # Plakate an der Wand
            cube((4.58, y + 2.7, 1.9), (0.02, 0.6, 0.85), mat(f'poster{k}', **{'Base Color': (0.08 + 0.05 * (k % 2), 0.05, 0.04, 1), 'Roughness': 0.15}))
    # Schild GLEIS 4 / PLATFORM 4
    cube((4.58, 6.0, 2.9), (0.02, 0.9, 0.22), signblue)
    text3d('PLATFORM  4', (4.555, 6.0, 2.9), 0.22, signw, rot=(90, 0, -90))
    bench(mm, (4.1, 3.8, 1.0), 90); bench(mm, (4.1, 16.0, 1.0), 90)
    clock((1.8, 9.0, 3.25), 11, 58)
    # Abfahrtstafel
    cube((1.8, 14.0, 3.35), (0.08, 1.1, 0.32), mat('board', **{'Base Color': (0.005, 0.005, 0.005, 1), 'Roughness': 0.3}))
    for sgn, rz in ((-1, 0), (1, 180)):
        text3d('00:04  NORTHGATE', (1.8 + sgn * 0.085, 14.0, 3.48), 0.15, amber, rot=(90, 0, -90 if sgn < 0 else 90))
        text3d('ON TIME', (1.8 + sgn * 0.085, 14.0, 3.22), 0.13, amber, rot=(90, 0, -90 if sgn < 0 else 90))
    light('POINT', (1.5, 14.0, 3.3), 15, (1.0, 0.55, 0.1), size=0.5, name='board_glow')
    cctv_cam(mm, (1.8, 6.95, 3.9), rot_z=180, tilt=-28)
    # Signale im Tunnel/Nebel
    if train_lights:
        for (y, c) in ((44, (1, 0.05, 0.02)), (47, (0.1, 1, 0.3))):
            m = mat('sig', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (*c, 1), 'Emission Strength': 60})
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.08, location=(-4.2, y, 3.0)); assign(bpy.context.object, m)
    light('POINT', (-2.6, 46, 3.5), 900, (1.0, 0.6, 0.3), size=0.5, name='far_sodium')
    light('AREA', (-3.0, 10, 6), 300, (0.45, 0.55, 0.8), rot=(0, 0, 0), size=8, name='sky_fill')
    fog((0, 22, 3), (7, 26, 3.5), fog_density, (0.75, 0.82, 1.0))
    world((0.003, 0.004, 0.008))


def control_room(mm, monitors=3, umbrella_wet=True):
    """Kleiner Stellwerks-/Technikraum: Tisch, Monitore (bläulich), Stuhl, Schirm am Tisch. Tür zur Kamera hin (y=0)."""
    tiles = tiles_mat('ctiles', (0.18, 0.19, 0.18), (0.15, 0.16, 0.155))
    floor = concrete_mat('cfloor', wet=False)
    cube((0, 2, -0.02), (2.5, 2.5, 0.02), floor); cube((0, 4.5, 1.6), (2.5, 0.08, 1.6), tiles); cube((-2.5, 2, 1.6), (0.08, 2.5, 1.6), tiles)
    cube((2.5, 2, 1.6), (0.08, 2.5, 1.6), tiles); cube((0, 2, 3.2), (2.5, 2.5, 0.05), mat('ceil', **{'Base Color': (0.05, 0.05, 0.05, 1)}))
    cube((0, 3.8, 0.76), (1.3, 0.4, 0.03), mm.wood, 'desk')
    for x in (-1.2, 1.2):
        cube((x, 3.8, 0.37), (0.04, 0.35, 0.37), mm.iron)
    import numpy as _np
    for k in range(monitors):
        x = -0.75 + k * 0.75
        cube((x, 4.0, 1.05), (0.32, 0.05, 0.22), mat(f'mon{k}', **{'Base Color': (0.01, 0.01, 0.01, 1)}))
        scr = mat(f'scr{k}', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (0.45, 0.6, 0.75, 1), 'Emission Strength': 4.5})
        nt = scr.node_tree; nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 30 + k * 10
        cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.15, 0.2, 0.25, 1); cr.color_ramp.elements[1].color = (0.6, 0.75, 0.9, 1)
        nt.links.new(nz.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Emission Color'])
        cube((x, 3.945, 1.05), (0.29, 0.005, 0.19), scr)
        cube((x, 4.0, 0.83), (0.04, 0.04, 0.06), mm.iron)
    light('AREA', (0, 3.5, 1.1), 60, (0.5, 0.65, 0.85), rot=(90, 0, 180), size=1.8, name='monitor_glow')
    light('POINT', (0.0, 2.0, 2.9), 25, (1.0, 0.8, 0.55), size=0.3, name='bulb')
    # Stuhl
    cube((0.2, 3.1, 0.47), (0.25, 0.25, 0.03), mm.iron); cube((0.2, 2.88, 0.8), (0.25, 0.03, 0.3), mm.iron)
    cyl((0.2, 3.1, 0.24), 0.03, 0.46, mm.iron, 12)
    if umbrella_wet:   # nasser Schirm, angelehnt, Tropfen am Boden
        m = mat('umb2', **{'Base Color': (0.01, 0.01, 0.012, 1), 'Roughness': 0.05, 'Coat Weight': 1.0})
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.09, radius2=0.012, depth=0.72, location=(1.45, 3.35, 0.45))
        u = bpy.context.object; assign(u, m); u.rotation_euler = (math.radians(-12), math.radians(18), 0); bpy.ops.object.shade_smooth()
        cyl((1.53, 3.39, 0.95), 0.012, 0.35, m, 8, rot=(math.radians(-12), math.radians(18), 0))
        water = mat('puddle2', **{'Base Color': (0.02, 0.02, 0.02, 1), 'Roughness': 0.0, 'Coat Weight': 1.0})
        bpy.ops.mesh.primitive_circle_add(vertices=32, radius=0.22, fill_type='NGON', location=(1.4, 3.32, 0.002))
        pz = bpy.context.object; pz.scale = (1.3, 0.8, 1); assign(pz, water)
        droplets((1.42, 3.3), 0.12, 60, seed=9)
        for d in bpy.context.scene.objects:
            if d.name.startswith('Sphere') and d.location.z < 0.01: d.location.z += 0.001
    # Tür zum Bahnsteig (Kamera steht davor, y<0)
    wall = cube((0, -0.05, 1.6), (2.5, 0.08, 1.6), tiles, 'front_wall')
    cut = cube((0.9, -0.05, 1.05), (0.5, 0.2, 1.05), None, 'cut')
    b = wall.modifiers.new('door', 'BOOLEAN'); b.object = cut; b.operation = 'DIFFERENCE'; cut.hide_render = True
    win = cube((-1.0, -0.05, 1.7), (0.7, 0.2, 0.5), None, 'wcut')
    b2 = wall.modifiers.new('win', 'BOOLEAN'); b2.object = win; b2.operation = 'DIFFERENCE'; win.hide_render = True
    cube((-1.0, -0.02, 1.7), (0.7, 0.004, 0.5), mat('cwin', **{'Base Color': (1, 1, 1, 1), 'Roughness': 0.05, 'Transmission Weight': 1.0}))
    cube((0, -3, -0.02), (3, 3, 0.02), concrete_mat('outside'))
    world((0.002, 0.003, 0.006))



# ---------------------------------------------------------------- Kino-Werkzeuge (Kamera, Fokus, Atmosphäre)
def _ease(u):
    return u * u * (3 - 2 * u)


def _noise1(t, seed):
    """Glattes Pseudo-Rauschen (Summe weniger Sinus) für Handkamera."""
    return (math.sin(t * 1.7 + seed) * 0.5 + math.sin(t * 3.1 + seed * 2.3) * 0.3 + math.sin(t * 7.3 + seed * 0.7) * 0.2)


def focus_on(cam_obj, target):
    """Fokus folgt einem Objekt (z. B. Kopf einer Figur): echtes Nachführen der Schärfe."""
    cam_obj.data.dof.use_dof = True; cam_obj.data.dof.focus_object = target


def head_target(rig):
    """Leeres Objekt am Kopf (Fokus-/Blickziel), folgt allen Bewegungen."""
    e = link(bpy.data.objects.new(rig.name + '_headfocus', None))
    hb = rig.data.bones['head']
    e.parent = rig; e.parent_type = 'BONE'; e.parent_bone = 'head'
    e.location = (0, -hb.length * 0.5, 0.03)
    return e


def rack_focus(cam_obj, f0, f1, a, b):
    """Schärfeverlagerung zwischen zwei Punkten (Weltkoordinaten) – Kamera-Fokusdistanz wird pro Frame animiert."""
    cam_obj.data.dof.use_dof = True; cam_obj.data.dof.focus_object = None
    for f in range(f0, f1 + 1):
        u = _ease((f - f0) / max(1, f1 - f0))
        bpy.context.scene.frame_set(f)
        p = Vector(a).lerp(Vector(b), u)
        cam_obj.data.dof.focus_distance = (p - cam_obj.matrix_world.translation).length
        cam_obj.data.keyframe_insert('dof.focus_distance', frame=f)


def direct(cam_obj, move, n, target, strength=1.0, handheld=0.0, follow=None, seed=1.0, f_start=1, f_end=None):
    """Kamerabewegung um die Grundeinstellung (aktuelle Kameraposition/-blick):
    push_in (langsam ran), pull_out, dolly_left/right (seitlich), crane_up/down (steigen/sinken mit Neigung),
    orbit_left/right (Bogen um das Ziel), track (folgt 'follow' parallel), hold (fast still, atmet).
    handheld: 0..1 Handkamera-Unruhe. Alles echte 3D-Kamerabewegung, pro Frame verschlüsselt."""
    base = cam_obj.location.copy(); tgt = Vector(target)
    fwd = (tgt - base); dist = fwd.length; fwd.normalize()
    side = fwd.cross(Vector((0, 0, 1))).normalized(); up = side.cross(fwd).normalized()
    f_end = f_end or n
    if follow:
        bpy.context.scene.frame_set(f_start)
    follow_start = follow.matrix_world.translation.copy() if follow else None
    for f in range(f_start, f_end + 1):
        u = (f - f_start) / max(1, f_end - f_start); u = _ease(u) if move != 'track' else u
        k = strength; pos = base.copy(); look = tgt.copy()
        if move == 'push_in': pos = base + fwd * dist * 0.16 * k * u
        elif move == 'pull_out': pos = base - fwd * dist * 0.14 * k * u
        elif move in ('dolly_left', 'dolly_right'):
            sg = -1 if move == 'dolly_left' else 1; pos = base + side * sg * (0.7 * k) * (u - 0.5)
            look = tgt + side * sg * (0.25 * k) * (u - 0.5)
        elif move in ('crane_up', 'crane_down'):
            sg = 1 if move == 'crane_up' else -1; pos = base + up * sg * 0.9 * k * (u - 0.5) - fwd * 0.2 * k * u
        elif move in ('orbit_left', 'orbit_right'):
            sg = -1 if move == 'orbit_left' else 1; ang = math.radians(14 * k) * sg * (u - 0.5)
            rel = base - tgt; c, s_ = math.cos(ang), math.sin(ang)
            pos = tgt + Vector((rel.x * c - rel.y * s_, rel.x * s_ + rel.y * c, rel.z))
        elif move == 'track' and follow:
            bpy.context.scene.frame_set(f)
            dlt = follow.matrix_world.translation - follow_start
            pos = base + Vector((dlt.x, dlt.y, 0)) * 0.85; look = tgt + Vector((dlt.x, dlt.y, 0)) * 0.95
        elif move == 'hold':
            pos = base + fwd * dist * 0.03 * u
        if handheld:
            t = f / 30.0
            pos = pos + side * 0.012 * handheld * _noise1(t, seed) + up * 0.01 * handheld * _noise1(t, seed + 5)
        cam_obj.location = pos
        q = (look - pos).to_track_quat('-Z', 'Y')
        if handheld:
            from mathutils import Euler
            q = q @ Euler((math.radians(0.35 * handheld * _noise1(f / 30, seed + 9)), math.radians(0.25 * handheld * _noise1(f / 30, seed + 3)),
                           math.radians(0.3 * handheld * _noise1(f / 30, seed + 1)))).to_quaternion()
        cam_obj.rotation_mode = 'QUATERNION'; cam_obj.rotation_quaternion = q
        cam_obj.keyframe_insert('location', frame=f); cam_obj.keyframe_insert('rotation_quaternion', frame=f)


def rim_light(rig_or_point, cam_obj, energy=60, color=(0.6, 0.75, 1.0), height=2.2, name='rim_char'):
    """Gegenlicht hinter der Figur (von der Kamera aus gesehen) – zeichnet die Silhouette aus dem Dunkel."""
    p = rig_or_point.matrix_world.translation.copy() if hasattr(rig_or_point, 'matrix_world') else Vector(rig_or_point)
    away = (p - cam_obj.location); away.z = 0; away.normalize()
    side = Vector((-away.y, away.x, 0))
    loc = p + away * 1.6 + side * 0.6 + Vector((0, 0, height))
    o = light('AREA', tuple(loc), energy, color, size=0.8, name=name)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = (p + Vector((0, 0, 1.3)) - loc).to_track_quat('-Z', 'Y')
    return o


def dust(center, size=(1.5, 1.5, 1.5), n=500, seed=3, drift=(0.04, 0.02, -0.03), frames=150):
    """Schwebende Staubteilchen (winzige Kugeln), die im Lichtkegel aufleuchten; die Wolke treibt langsam."""
    rnd = random.Random(seed); V, F = [], []
    for _ in range(n):
        c = Vector((center[0] + rnd.uniform(-size[0], size[0]), center[1] + rnd.uniform(-size[1], size[1]), center[2] + rnd.uniform(-size[2], size[2])))
        r = rnd.uniform(0.0007, 0.0017); b = len(V)
        V += [tuple(c + Vector(v) * r) for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
        F += [(b, b + 2, b + 4), (b + 2, b + 1, b + 4), (b + 1, b + 3, b + 4), (b + 3, b, b + 4),
              (b + 2, b, b + 5), (b + 1, b + 2, b + 5), (b + 3, b + 1, b + 5), (b, b + 3, b + 5)]
    me = bpy.data.meshes.new('dust'); me.from_pydata(V, [], F); o = link(bpy.data.objects.new('dust', me))
    assign(o, mat('dustm', **{'Base Color': (0.5, 0.5, 0.47, 1), 'Roughness': 0.9, 'Alpha': 0.7}))
    o.visible_shadow = False
    for f, k in ((1, 0), (frames, 1)):
        o.location = (drift[0] * k * frames / 30, drift[1] * k * frames / 30, drift[2] * k * frames / 30); o.keyframe_insert('location', frame=f)
    for fc in (o.animation_data.action.fcurves if o.animation_data and o.animation_data.action and hasattr(o.animation_data.action, 'fcurves') else []):
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    return o


def rain3d(center, size=(3.5, 12, 7), n=5000, seed=4):
    """Echter Regen: dünne Tropfen-Streifen im 3D-Raum, fallen pro Frame (siehe anim_render), mit Bewegungsunschärfe."""
    rnd = random.Random(seed); V, F = [], []
    H = size[2] * 2
    for copy in (0, 1):   # zwei übereinander -> nahtlose Wiederholung
        for _ in range(n // 2):
            x = center[0] + rnd.uniform(-size[0], size[0]); y = center[1] + rnd.uniform(-size[1], size[1])
            z = rnd.uniform(0, size[2] * 2) + copy * H; w = 0.0016; ln = rnd.uniform(0.08, 0.16); b = len(V)
            V += [(x - w, y, z), (x + w, y, z), (x + w, y, z + ln), (x - w, y, z + ln)]; F.append((b, b + 1, b + 2, b + 3))
    me = bpy.data.meshes.new('rain3d'); me.from_pydata(V, [], F); o = link(bpy.data.objects.new('rain3d', me))
    m = bpy.data.materials.new('rain3dm'); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    P.inputs['Base Color'].default_value = (0.8, 0.85, 0.9, 1); P.inputs['Roughness'].default_value = 0.05
    P.inputs['Alpha'].default_value = 0.5; P.inputs['Specular IOR Level'].default_value = 1.0; P.inputs['Emission Color'].default_value = (0.6, 0.65, 0.75, 1); P.inputs['Emission Strength'].default_value = 0.15
    assign(o, m); o.visible_shadow = False; o['period'] = H
    RAIN3D.append(o)
    return o


# ---------------------------------------------------------------- Hotel (Flur + Zimmer) und Villa
def wallpaper_mat(name='wallpaper', base=(0.16, 0.06, 0.05), dark=(0.09, 0.03, 0.03)):
    """Tapete mit Damast-artigem Muster (Wellen + Noise), leicht glänzend; unten dunkle Holzvertäfelung separat."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord')
    wv = nt.nodes.new('ShaderNodeTexWave'); wv.wave_type = 'RINGS'; wv.inputs['Scale'].default_value = 9; wv.inputs['Distortion'].default_value = 6
    nt.links.new(tc.outputs['Object'], wv.inputs['Vector'])
    st = nt.nodes.new('ShaderNodeTexWave'); st.inputs['Scale'].default_value = 14; st.bands_direction = 'Z'
    nt.links.new(tc.outputs['Object'], st.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MULTIPLY'
    nt.links.new(wv.outputs['Fac'], mx.inputs[0]); nt.links.new(st.outputs['Fac'], mx.inputs[1])
    col = nt.nodes.new('ShaderNodeMix'); col.data_type = 'RGBA'; col.inputs['A'].default_value = (*dark, 1); col.inputs['B'].default_value = (*base, 1)
    nt.links.new(mx.outputs['Value'], col.inputs['Factor'])
    dirt = nt.nodes.new('ShaderNodeTexNoise'); dirt.inputs['Scale'].default_value = 2; nt.links.new(tc.outputs['Object'], dirt.inputs['Vector'])
    m2 = nt.nodes.new('ShaderNodeMix'); m2.data_type = 'RGBA'; m2.blend_type = 'MULTIPLY'; m2.inputs['Factor'].default_value = 0.5
    nt.links.new(col.outputs['Result'], m2.inputs['A']); nt.links.new(dirt.outputs['Color'], m2.inputs['B'])
    nt.links.new(m2.outputs['Result'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.55
    return m


def carpet_mat(name='carpet', c1=(0.12, 0.02, 0.02), c2=(0.05, 0.035, 0.02)):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); ch = nt.nodes.new('ShaderNodeTexChecker'); ch.inputs['Scale'].default_value = 3.0
    ch.inputs['Color1'].default_value = (*c1, 1); ch.inputs['Color2'].default_value = (*c2, 1)
    nt.links.new(tc.outputs['Object'], ch.inputs['Vector'])
    vo = nt.nodes.new('ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 6; nt.links.new(tc.outputs['Object'], vo.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'OVERLAY'; mx.inputs['Factor'].default_value = 0.35
    nt.links.new(ch.outputs['Color'], mx.inputs['A']); nt.links.new(vo.outputs['Color'], mx.inputs['B'])
    nt.links.new(mx.outputs['Result'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.95
    bump_noise(m, 900, 0.3, 0.002)
    return m


def sconce(loc, side, on=True, energy=45):
    brass = mat('brass', **{'Base Color': (0.6, 0.42, 0.18, 1), 'Metallic': 1, 'Roughness': 0.3})
    shade = mat('shade', **{'Base Color': (1, 0.85, 0.6, 1), 'Emission Color': (1.0, 0.68, 0.35, 1), 'Emission Strength': 5 if on else 0,
                            'Transmission Weight': 0.3, 'Roughness': 0.6})
    cube((loc[0], loc[1], loc[2] - 0.12), (0.03, 0.05, 0.12), brass)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.11, radius2=0.07, depth=0.16, end_fill_type='NOTHING',
                                    location=(loc[0] - side * 0.1, loc[1], loc[2] + 0.05))
    o = bpy.context.object; assign(o, shade); bpy.ops.object.shade_smooth()
    if on:
        light('POINT', (loc[0] - side * 0.12, loc[1], loc[2] + 0.02), energy, (1.0, 0.65, 0.35), size=0.06, name='sconce')


def door(mm, loc, rot_z, number=None, ajar=0.0, frame_m=None):
    """Hoteltür (Holz, Rahmen, Klinke, Nummernschild). ajar: Öffnungswinkel in Grad."""
    brass = mat('brass2', **{'Base Color': (0.6, 0.42, 0.18, 1), 'Metallic': 1, 'Roughness': 0.28})
    e = link(bpy.data.objects.new('door', None)); objs = []
    fr = frame_m or mm.wood
    objs += [cube((-0.5, 0, 1.05), (0.05, 0.06, 1.08), fr), cube((0.5, 0, 1.05), (0.05, 0.06, 1.08), fr), cube((0, 0, 2.16), (0.55, 0.06, 0.05), fr)]
    piv = link(bpy.data.objects.new('door_pivot', None)); piv.parent = e; piv.location = (-0.45, 0, 0)
    leaf = cube((0.45, 0, 1.05), (0.45, 0.025, 1.05), mm.wood); leaf.parent = piv
    for z in (0.55, 1.5):
        p_ = cube((0.45, -0.027, z), (0.33, 0.004, 0.32), mat('panel', **{'Base Color': (0.035, 0.02, 0.012, 1), 'Roughness': 0.4})); p_.parent = piv
    k = cube((0.8, -0.06, 1.0), (0.06, 0.015, 0.012), brass); k.parent = piv
    if number:
        pl = cube((0.45, -0.03, 1.72), (0.12, 0.004, 0.05), brass); pl.parent = piv
        t = text3d(str(number), (0.45, -0.036, 1.72), 0.075, mat('ink2', **{'Base Color': (0.01, 0.01, 0.01, 1)}), rot=(90, 0, 0)); t.parent = piv
    piv.rotation_euler.z = math.radians(-ajar)
    for o in objs: o.parent = e
    e.location = loc; e.rotation_euler.z = math.radians(rot_z)
    return e


def hotel_corridor(mm, length=24, room_ajar=309, ajar_deg=25, lights_off=(), flicker=None, fog_density=0.008):
    """Hotelflur entlang +Y (x∈[-1.1, 1.1], Decke 2.8 m): Teppich, Tapete, Holzvertäfelung, Türen mit Nummern, Wandleuchten.
    Zimmer 'room_ajar' (rechts bei y≈7) steht einen Spalt offen, dahinter kaltes Fensterlicht."""
    wp = wallpaper_mat(); cp = carpet_mat(); panel = mm.wood
    ceil = mat('ceiling', **{'Base Color': (0.25, 0.22, 0.18, 1), 'Roughness': 0.8})
    cube((0, length / 2, -0.02), (1.1, length / 2 + 1, 0.02), cp, 'carpet')
    cube((0, length / 2, 2.82), (1.2, length / 2 + 1, 0.02), ceil)
    walls = {}
    for side in (-1, 1):
        walls[side] = cube((side * 1.15, length / 2, 1.4), (0.05, length / 2 + 1, 1.4), wp, 'wall')
        cube((side * 1.09, length / 2, 0.5), (0.02, length / 2 + 1, 0.5), panel)
        cube((side * 1.07, length / 2, 1.0), (0.03, length / 2 + 1, 0.02), panel)
    nums = [301, 303, 305, 307, 309, 311, 313]
    for k in range(7):
        y = 1.5 + k * 3.5
        for side in (-1, 1):
            n_ = nums[k] if side > 0 else nums[k] - 1
            aj = ajar_deg if n_ == room_ajar else 0
            door(mm, (side * 1.1, y, 0), 90 if side > 0 else -90, n_, aj)
            if aj:   # kaltes Licht aus dem Zimmer durch den Spalt (Wand dort geöffnet)
                ct = cube((side * 1.15, y, 1.05), (0.3, 0.45, 1.05), None, 'dcut'); ct.hide_render = True
                bm_ = walls[side].modifiers.new('door', 'BOOLEAN'); bm_.object = ct; bm_.operation = 'DIFFERENCE'
                for pside in (-1, 1):
                    cube((side * 1.11, y + pside * 0.55, 0.5), (0.02, 0.1, 0.5), panel)
                light('AREA', (side * 2.0, y, 1.6), 120, (0.5, 0.62, 0.9), rot=(0, 90 * side, 0), size=1.2, name='room_light')
                cube((side * 3.0, y, 1.4), (0.05, 2, 1.4), mat('roomwall', **{'Base Color': (0.1, 0.1, 0.12, 1)}))
        on = k not in lights_off
        sconce((1.1, y + 1.75, 1.9), 1, on); sconce((-1.1, y + 1.75, 1.9), -1, on)
    cube((0, length + 1.1, 1.4), (1.2, 0.05, 1.4), wp)   # Flurende
    light('AREA', (0, length / 2, 2.75), 25, (1.0, 0.75, 0.5), size=1.0, name='ceiling_fill')
    fog((0, length / 2, 1.4), (1.1, length / 2, 1.4), fog_density, (1.0, 0.9, 0.8))
    world((0.002, 0.002, 0.003))


def window_rain(mm, loc, rot_z, w=1.2, h=1.6, neon=True):
    """Fenster mit nassem Glas (Tropfen), draußen Nacht + Regen + farbiges Leuchtreklame-Licht."""
    e = link(bpy.data.objects.new('window', None)); objs = []
    glass = mat('wglass', **{'Base Color': (0.9, 0.95, 1, 1), 'Roughness': 0.02, 'Transmission Weight': 1.0, 'IOR': 1.45})
    objs.append(cube((0, 0, 0), (w / 2, 0.005, h / 2), glass))
    for x in (-w / 2, 0, w / 2):
        objs.append(cube((x, 0, 0), (0.025, 0.04, h / 2 + 0.03), mm.wood))
    for z in (-h / 2, h / 2):
        objs.append(cube((0, 0, z), (w / 2 + 0.03, 0.05, 0.025), mm.wood))
    for o in objs: o.parent = e
    e.location = loc; e.rotation_euler.z = math.radians(rot_z)
    bpy.context.view_layer.update()
    out = e.matrix_world @ Vector((0, 1.0, 0))
    if neon:
        light('AREA', tuple(e.matrix_world @ Vector((0.3, 2.5, 0.6))), 90, (1.0, 0.12, 0.25), size=1.5, name='neon_out')
    light('AREA', tuple(e.matrix_world @ Vector((-0.4, 3.0, 1.2))), 60, (0.35, 0.5, 0.9), size=2.0, name='night_out')
    rain3d(tuple(e.matrix_world @ Vector((0, 1.4, -1.0))), (w, 0.8, 2.5), 2500, seed=12)
    return e


def hotel_room(mm, clock_time=(2, 13), glass=True):
    """Zimmer 309: Bett, Nachttisch mit Lampe und Wecker, Sessel, Fenster mit Regen. Tür bei y=0 (Kamera dort möglich).
    Raum x∈[-2.2, 2.2], y∈[0, 5], Decke 2.7 m."""
    wp = wallpaper_mat('wp_room', (0.12, 0.1, 0.07), (0.06, 0.05, 0.035)); cp = carpet_mat('carpet_room', (0.07, 0.04, 0.03), (0.05, 0.03, 0.025))
    cube((0, 2.5, -0.02), (2.3, 2.6, 0.02), cp); cube((0, 2.5, 2.72), (2.3, 2.6, 0.02), mat('ceil2', **{'Base Color': (0.2, 0.18, 0.15, 1)}))
    for x in (-2.25, 2.25): cube((x, 2.5, 1.36), (0.05, 2.6, 1.36), wp)
    back = cube((0, 5.05, 1.36), (2.3, 0.05, 1.36), wp)
    cut = cube((0.9, 5.05, 1.45), (0.62, 0.3, 0.82), None, 'wcut'); b = back.modifiers.new('w', 'BOOLEAN'); b.object = cut; b.operation = 'DIFFERENCE'; cut.hide_render = True
    window_rain(mm, (0.9, 5.05, 1.45), 0, 1.2, 1.6)
    curtain = bump_noise(mat('curtain', **{'Base Color': (0.18, 0.04, 0.03, 1), 'Roughness': 0.8, 'Sheen Weight': 0.6}), 30, 0.6, 0.02)
    for x in (0.1, 1.75):
        bpy.ops.mesh.primitive_plane_add(size=1, location=(x, 4.92, 1.45)); c = bpy.context.object; c.scale = (0.28, 1.4, 1)
        c.rotation_euler.x = math.radians(90); assign(c, curtain)
        sub = c.modifiers.new('wave', 'WAVE'); sub.height = 0.025; sub.width = 0.12; sub.narrowness = 1.2
    sheet = bump_noise(mat('sheet', **{'Base Color': (0.55, 0.52, 0.47, 1), 'Roughness': 0.85, 'Sheen Weight': 0.4}), 40, 0.5, 0.01)
    cube((-1.0, 3.2, 0.25), (0.95, 1.05, 0.25), mm.wood, 'bed_frame'); cube((-1.0, 3.2, 0.58), (0.92, 1.02, 0.1), sheet, 'mattress')
    cube((-1.0, 4.2, 0.95), (0.98, 0.06, 0.5), mm.wood, 'headboard')
    for x in (-1.45, -0.55): cube((x, 3.95, 0.75), (0.32, 0.16, 0.08), sheet)
    blanket = cube((-1.0, 2.9, 0.7), (0.94, 0.75, 0.04), mat('blanket', **{'Base Color': (0.12, 0.05, 0.04, 1), 'Roughness': 0.9}))
    blanket.rotation_euler.x = math.radians(-2)
    cube((0.4, 4.3, 0.3), (0.25, 0.22, 0.3), mm.wood, 'nightstand')
    cyl((0.4, 4.3, 0.75), 0.04, 0.3, mm.iron, 12)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.17, radius2=0.11, depth=0.22, end_fill_type='NOTHING', location=(0.4, 4.3, 0.98))
    assign(bpy.context.object, mat('lampshade', **{'Base Color': (1, 0.85, 0.6, 1), 'Emission Color': (1, 0.66, 0.32, 1), 'Emission Strength': 4, 'Transmission Weight': 0.4}))
    light('POINT', (0.4, 4.3, 0.95), 70, (1.0, 0.62, 0.3), size=0.08, name='bedlamp')
    clock((0.52, 4.18, 0.68), clock_time[0], clock_time[1], r=0.06, rot_z=0, double=False).children[-1].hide_render = True
    if glass:   # halbvolles Glas
        gl = mat('glass2', **{'Base Color': (1, 1, 1, 1), 'Roughness': 0.0, 'Transmission Weight': 1.0, 'IOR': 1.5})
        wine = mat('wine', **{'Base Color': (0.35, 0.02, 0.03, 1), 'Roughness': 0.05, 'Transmission Weight': 0.9, 'IOR': 1.34})
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.035, depth=0.12, end_fill_type='NOTHING', location=(0.26, 4.36, 0.66))
        o = bpy.context.object; assign(o, gl); o.modifiers.new('s', 'SOLIDIFY').thickness = 0.002; bpy.ops.object.shade_smooth()
        cyl((0.26, 4.36, 0.625), 0.033, 0.05, wine, 32)
    cube((1.6, 1.6, 0.25), (0.42, 0.42, 0.25), mat('chair', **{'Base Color': (0.06, 0.08, 0.06, 1), 'Roughness': 0.7}), 'armchair')
    cube((1.6, 1.95, 0.7), (0.42, 0.08, 0.45), mat('chair2', **{'Base Color': (0.06, 0.08, 0.06, 1), 'Roughness': 0.7}))
    door(mm, (-1.2, 0.02, 0), 180, None, 0)
    light('AREA', (0, 1.0, 2.6), 12, (1.0, 0.8, 0.6), size=1.5, name='room_fill')
    fog((0, 2.5, 1.35), (2.2, 2.5, 1.35), 0.012, (1.0, 0.92, 0.85))
    world((0.002, 0.002, 0.003))


def villa_hall(mm, lightning=False, fire=True, missing_portrait=False):
    """Villa-Eingangshalle: Marmor-Schachbrettboden, Treppe mit Geländer, hohe Fenster mit Regen, Standuhr, Kamin, Porträts.
    Halle x∈[-5, 5], y∈[0, 12], Höhe 6 m. Treppe an der Rückwand (y≈9–12) nach rechts oben."""
    marble = bpy.data.materials.new('marble'); marble.use_nodes = True; nt = marble.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); ch = nt.nodes.new('ShaderNodeTexChecker'); ch.inputs['Scale'].default_value = 1.4
    ch.inputs['Color1'].default_value = (0.32, 0.31, 0.29, 1); ch.inputs['Color2'].default_value = (0.02, 0.02, 0.02, 1)
    nt.links.new(tc.outputs['Object'], ch.inputs['Vector']); nt.links.new(ch.outputs['Color'], P.inputs['Base Color']); P.inputs['Roughness'].default_value = 0.08
    wp = wallpaper_mat('wp_villa', (0.06, 0.09, 0.07), (0.03, 0.045, 0.035))
    cube((0, 6, -0.02), (5.2, 6.2, 0.02), marble, 'floor')
    cube((0, 6, 6.05), (5.2, 6.2, 0.05), mat('ceil3', **{'Base Color': (0.08, 0.07, 0.06, 1)}))
    left = cube((-5.1, 6, 3), (0.1, 6.2, 3), wp); cube((5.1, 6, 3), (0.1, 6.2, 3), wp)
    cube((0, 12.1, 3), (5.2, 0.1, 3), wp)
    cube((0, -0.15, 3), (5.2, 0.1, 3), wp)                       # Eingangswand mit Haustür
    door(mm, (0, -0.03, 0), 180, None, 0); sconce((1.2, -0.05, 2.2), 1, True, 35); sconce((-1.2, -0.05, 2.2), 1, True, 35)
    for k in range(5):   # hohe Fenster links mit Regen
        y = 1.5 + k * 2.2
        wall_cut = cube((-5.1, y, 3.0), (0.3, 0.52, 1.52), None, 'wc'); wall_cut.hide_render = True
        bm_ = left.modifiers.new(f'w{k}', 'BOOLEAN'); bm_.object = wall_cut; bm_.operation = 'DIFFERENCE'
        window_rain(mm, (-5.05, y, 3.0), 90, 1.0, 3.0, neon=False)
    for i in range(16):   # Treppe
        cube((1.5 + i * 0.28, 10.8, 0.09 + i * 0.18), (0.14, 1.2, 0.09 + i * 0.0), mm.wood)
    for i in range(0, 16, 2):
        cyl((1.5 + i * 0.28, 9.62, 0.55 + i * 0.18), 0.025, 0.9, mm.wood, 10)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.04, depth=4.8, location=(3.6, 9.62, 2.2), rotation=(0, math.radians(57), 0))
    assign(bpy.context.object, mm.wood)
    # Standuhr
    cube((-3.6, 11.7, 1.1), (0.3, 0.22, 1.1), mm.wood, 'grandfather'); clock((-3.6, 11.47, 1.75), 11, 47, r=0.2, rot_z=0, double=False)
    # Kamin rechts
    cube((5.0, 5.5, 0.7), (0.15, 1.0, 0.7), mm.stone); cube((4.9, 5.5, 1.45), (0.25, 1.2, 0.06), mm.stone)
    if fire:
        light('POINT', (4.7, 5.5, 0.4), 220, (1.0, 0.45, 0.12), size=0.3, name='fire')
        cube((4.95, 5.5, 0.3), (0.05, 0.5, 0.25), mat('embers', **{'Base Color': (0, 0, 0, 1), 'Emission Color': (1, 0.35, 0.05, 1), 'Emission Strength': 8}))
    for k, y in enumerate((2.5, 7.5)):   # Porträts rechts
        cube((5.0, y, 3.2), (0.04, 0.55, 0.7), mat(f'frame{k}', **{'Base Color': (0.25, 0.17, 0.05, 1), 'Metallic': 0.8, 'Roughness': 0.35}))
        cube((4.96, y, 3.2), (0.01, 0.45, 0.6), mat(f'paint{k}', **{'Base Color': (0.04, 0.03, 0.025, 1), 'Roughness': 0.5}))
    if missing_portrait:   # leerer Rahmen über dem Kamin – hellerer, nicht verblichener Tapetenfleck, wo das Bild hing
        fr = mat('frame_empty', **{'Base Color': (0.3, 0.2, 0.06, 1), 'Metallic': 0.85, 'Roughness': 0.3})
        for (dy, dz, sy, sz) in ((0, 0.62, 0.62, 0.05), (0, -0.62, 0.62, 0.05), (0.6, 0, 0.05, 0.62), (-0.6, 0, 0.05, 0.62)):
            cube((5.0, 5.5 + dy, 2.7 + dz), (0.05, sy, sz), fr)
        cube((5.04, 5.5, 2.7), (0.005, 0.55, 0.57), wallpaper_mat('wp_fresh', (0.12, 0.17, 0.13), (0.06, 0.09, 0.07)))
        cyl((4.98, 5.5, 3.45), 0.006, 0.01, mm.iron, 8)
    # Kronleuchter (gedimmt)
    cyl((0, 5.5, 5.2), 0.02, 1.6, mm.iron, 8)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.6, minor_radius=0.03, location=(0, 5.5, 4.4)); assign(bpy.context.object, mm.iron)
    for a in range(8):
        x, y = 0.6 * math.cos(a * math.pi / 4), 5.5 + 0.6 * math.sin(a * math.pi / 4)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.04, location=(x, y, 4.5)); assign(bpy.context.object, mat('bulb', **{'Base Color': (1, 1, 1, 1), 'Emission Color': (1, 0.7, 0.4, 1), 'Emission Strength': 10}))
    light('POINT', (0, 5.5, 4.4), 400, (1.0, 0.7, 0.4), size=0.6, name='chandelier')
    for y in (3.0, 8.5):
        sconce((5.0, y + 1.2, 2.4), 1, True, 60); sconce((-5.0, y + 1.0, 2.4), -1, True, 40)
    light('AREA', (-4.5, 6, 3), 450 if not lightning else 3000, (0.45, 0.55, 0.9), rot=(0, -90, 0), size=6, name='window_moon')
    fog((0, 6, 3), (5, 6, 3), 0.01, (0.85, 0.88, 1.0))
    world((0.002, 0.002, 0.004))


# ---------------------------------------------------------------- Steinbrücke über dem Fluss (CASE 005)
def water_mat(name='river'):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    P.inputs['Base Color'].default_value = (0.005, 0.008, 0.012, 1); P.inputs['Roughness'].default_value = 0.04
    tc = nt.nodes.new('ShaderNodeTexCoord'); wv = nt.nodes.new('ShaderNodeTexNoise'); wv.inputs['Scale'].default_value = 3.5
    wv.inputs['Detail'].default_value = 6; nt.links.new(tc.outputs['Object'], wv.inputs['Vector'])
    b = nt.nodes.new('ShaderNodeBump'); b.inputs['Strength'].default_value = 0.25; b.inputs['Distance'].default_value = 0.05
    nt.links.new(wv.outputs['Fac'], b.inputs['Height']); nt.links.new(b.outputs['Normal'], P.inputs['Normal'])
    return m


def bridge(mm, lamps_off=(), fog_density=0.014, city=True):
    """Alte Steinbrücke entlang +Y: Fahrbahn/Gehweg x∈[-2.5, 2.5] auf z=0, Brüstungen bei x=±2.6 (Höhe 1.05 m),
    Laternen alle 8 m abwechselnd links/rechts, Fluss 7 m tiefer, ferne Stadtlichter, Nebel, Regen."""
    stone = mm.stone; cob = mm.cobble
    cube((0, 20, -0.25), (2.6, 30, 0.25), cob, 'deck')
    for side in (-1, 1):
        cube((side * 2.62, 20, 0.95), (0.18, 30, 0.08), stone, 'rail_top')           # Handlauf
        cube((side * 2.62, 20, 0.12), (0.2, 30, 0.12), stone, 'rail_base')
        for k in range(150):                                                        # Balustersäulen
            cyl((side * 2.62, -10 + k * 0.4, 0.5), 0.06, 0.8, stone, 10)
        for k in range(8):                                                          # Pfeilerköpfe
            cube((side * 2.62, -6 + k * 8, 0.6), (0.3, 0.3, 0.62), stone)
    for k in range(7):
        y = -2 + k * 8; side = -1 if k % 2 == 0 else 1
        if k in lamps_off:
            cyl((side * 2.3, y, 1.8), 0.06, 3.6, mm.iron, 16); cyl((side * 2.3, y, 3.85), 0.2, 0.42, mm.glass, 6)
        else:
            street_lamp(mm, side * 2.3, y, energy=1800, name=f'lamp{k}')
    cube((0, 20, -7.2), (60, 60, 0.05), water_mat(), 'river')
    if city:   # ferne Stadtlichter am Ufer (warme und kalte Punkte), Spiegelung im Wasser
        rnd = random.Random(21)
        for _ in range(260):
            x = rnd.choice((-1, 1)) * rnd.uniform(25, 70); y = rnd.uniform(-10, 110); z = rnd.uniform(-5, 9)
            warm = rnd.random() < 0.75
            m = mat('citylight', **{'Base Color': (0, 0, 0, 1), 'Emission Color': ((1.0, 0.6, 0.25) if warm else (0.5, 0.7, 1.0)) + (1,),
                                    'Emission Strength': rnd.uniform(8, 25)})
            cube((x, y, z), (0.1, 0.1, 0.16), m)
    light('AREA', (0, 60, 8), 1500, (0.4, 0.5, 0.8), rot=(70, 0, 180), size=20, name='sky_far')
    fog((0, 25, 1), (12, 35, 8), fog_density, (0.75, 0.82, 1.0))
    world((0.004, 0.006, 0.012))



# ---------------------------------------------------------------- Handlungen (Lukas 04.12.: „es muss mehr passieren, was gerade gesagt wird“)
POSES = {   # Bone: (X, Y, Z) in Grad relativ zur Grundhaltung. X negativ = nach vorn (Arme/Beine), Kopf X positiv = nach unten
    'point':       {'spine03': (0, -8, 0), 'head': (0, -6, 0)},
    'raise_hand':  {'head': (-3, 0, 0)},
    'look_watch':  {'head': (24, 10, 0), 'neck01': (8, 0, 0)},
    'shrug':       {'head': (0, 0, 8)},
    'arms_crossed': {},
    'hands_face':  {'head': (20, 0, 0)},
    'crouch':      {'upperleg01.L': (-100, 0, 4), 'upperleg01.R': (-85, 0, -4), 'lowerleg01.L': (125, 0, 0), 'lowerleg01.R': (115, 0, 0),
                    'foot.L': (-28, 0, 0), 'foot.R': (-25, 0, 0), 'spine03': (28, 0, 0), 'spine05': (10, 0, 0), 'head': (25, 0, 0),
                    },
    'look_up':     {'head': (-28, 0, 0), 'neck01': (-10, 0, 0)},
    'look_down':   {'head': (30, 0, 0), 'neck01': (10, 0, 0)},
    'look_left':   {'head': (0, 35, 0), 'neck01': (0, 12, 0)},
    'look_right':  {'head': (0, -35, 0), 'neck01': (0, -12, 0)},
    'flinch':      {'spine03': (-10, 0, 0), 'head': (-12, 0, 0), },
}
ARM_DIRS = {   # Armhaltungen als Richtungen im Figurenraum (Blick −Y, +X = linke Seite der Figur), Reihenfolge: Oberarm, Unterarm
    'point':        {'upperarm01.R': (-0.18, -1.0, 0.08), 'lowerarm01.R': (-0.12, -1.0, 0.12)},
    'raise_hand':   {'upperarm01.R': (-0.4, -0.35, -0.85), 'lowerarm01.R': (-0.15, -0.25, 1.0)},
    'look_watch':   {'upperarm01.L': (0.3, -0.35, -0.9), 'lowerarm01.L': (-0.55, -0.85, 0.1)},
    'arms_crossed': {'upperarm01.L': (0.25, -0.45, -0.85), 'lowerarm01.L': (-0.95, -0.3, 0.15),
                     'upperarm01.R': (-0.25, -0.45, -0.85), 'lowerarm01.R': (0.95, -0.25, 0.2)},
    'hands_face':   {'upperarm01.L': (0.2, -0.65, -0.6), 'lowerarm01.L': (-0.35, -0.3, 0.9),
                     'upperarm01.R': (-0.2, -0.65, -0.6), 'lowerarm01.R': (0.35, -0.3, 0.9)},
    'shrug':        {'upperarm01.L': (0.35, -0.25, -0.9), 'lowerarm01.L': (0.55, -0.85, 0.0),
                     'upperarm01.R': (-0.35, -0.25, -0.9), 'lowerarm01.R': (-0.55, -0.85, 0.0)},
    'crouch':       {'upperarm01.R': (-0.2, -0.7, -0.7), 'lowerarm01.R': (-0.05, -0.9, -0.4)},
    'flinch':       {'upperarm01.L': (0.3, -0.6, -0.6), 'lowerarm01.L': (-0.2, -0.4, 0.9),
                     'upperarm01.R': (-0.3, -0.6, -0.6), 'lowerarm01.R': (0.2, -0.4, 0.9)},
}


def _arm_targets(rig, kind, f):
    """Ziel-Quaternionen der Armknochen für eine Haltung (bei Frame f berechnet, Eltern zuerst)."""
    dirs = ARM_DIRS.get(kind, {})
    if not dirs: return {}
    bpy.context.scene.frame_set(f)
    saved, out = {}, {}
    for bn, d in dirs.items():
        pb = rig.pose.bones[bn]; saved[bn] = pb.rotation_quaternion.copy()
        _aim(rig, bn, d); out[bn] = pb.rotation_quaternion.copy()
    for bn, q in saved.items(): rig.pose.bones[bn].rotation_quaternion = q
    return out


OSC = {   # Bewegungen, die schwingen: Bone, Achse, Amplitude (Grad), Frequenz (Hz)
    'nod': [('head', 0, 9, 2.0)],
    'head_shake': [('head', 1, 14, 2.4)],
    'talk': [('head', 0, 4, 1.3), ('lowerarm01.R', 0, 14, 0.9), ('upperarm01.R', 0, 6, 0.9), ('head', 1, 5, 0.7)],
}


def act(rig, kind, f0, f1, ramp=8, fps=30, hold_end=False):
    """Handlung zwischen f0 und f1 mit weichem Ein-/Ausblenden (ramp Frames). Überschreibt in diesem Bereich die Knochen."""
    pose = POSES.get(kind, {}); osc = OSC.get(kind, [])
    drop = 0.42 if kind == 'crouch' else 0.0
    base_loc = {}
    if drop:
        for f in range(f0, f1 + 1):
            bpy.context.scene.frame_set(f); base_loc[f] = rig.location.copy()
    arm_t = _arm_targets(rig, kind, f0)
    for f in range(f0, f1 + 1):
        w = min(1.0, (f - f0) / ramp) if f - f0 < ramp else (1.0 if (hold_end or f1 - f >= ramp) else (f1 - f) / ramp)
        w = w * w * (3 - 2 * w)
        if arm_t:
            bpy.context.scene.frame_set(f)
            for bn, qt in arm_t.items():
                pb = rig.pose.bones[bn]; pb.rotation_quaternion = pb.rotation_quaternion.slerp(qt, w); pb.keyframe_insert('rotation_quaternion', frame=f)
        rot = {bn: [v * w for v in ang] for bn, ang in pose.items()}
        for bn, ax, amp, hz in osc:
            r = rot.setdefault(bn, [0.0, 0.0, 0.0]); r[ax] += amp * w * math.sin(2 * math.pi * hz * (f - f0) / fps)
        for bn, (x, y, z) in rot.items():
            if bn in rig.pose.bones:
                _key_bone(rig, bn, f, x, y, z)
        if drop:
            l = base_loc[f]; rig.location = (l.x, l.y, l.z - drop * w); rig.keyframe_insert('location', frame=f)


def turn_to(rig, point, f0, f1):
    """Figur dreht sich zu einem Punkt (Ruheblick −Y)."""
    bpy.context.scene.frame_set(f0)
    a0 = math.degrees(rig.rotation_euler.z); p = rig.matrix_world.translation
    a1 = face_angle((p.x, p.y), point)
    while a1 - a0 > 180: a1 -= 360
    while a1 - a0 < -180: a1 += 360
    for f in range(f0, f1 + 1):
        u = _ease((f - f0) / max(1, f1 - f0))
        rig.rotation_euler.z = math.radians(a0 + (a1 - a0) * u); rig.keyframe_insert('rotation_euler', index=2, frame=f)


def light_switch(name, f0, f1, mode='off', fps=30):
    """Licht (und zugehörige Laterne) aus/an/flackern ab f0 (bis f1 bei 'flicker'). Echte Lichtänderung im Render."""
    lights = [o for o in bpy.context.scene.objects if o.type == 'LIGHT' and (o.name == name or o.name.startswith(name + '_'))]
    mats = [m for m in bpy.data.materials if m.name.startswith(name + '_lantern')]
    rnd = random.Random(len(name))
    for o in lights:
        e0 = o.data.energy
        for f in range(max(1, f0 - 1), f1 + 1):
            if mode == 'off': v = e0 if f < f0 else 0.0
            elif mode == 'on': v = 0.0 if f < f0 else e0
            else: v = e0 * (1.0 if rnd.random() > 0.35 else rnd.uniform(0.0, 0.2))
            o.data.energy = v; o.data.keyframe_insert('energy', frame=f)
    for m in mats:
        P = m.node_tree.nodes['Principled BSDF']; s0 = P.inputs['Emission Strength'].default_value
        for f in range(max(1, f0 - 1), f1 + 1):
            on = (f < f0) if mode == 'off' else ((f >= f0) if mode == 'on' else rnd.random() > 0.35)
            P.inputs['Emission Strength'].default_value = s0 if on else 0.0
            P.inputs['Emission Strength'].keyframe_insert('default_value', frame=f)


def move_object(name, f0, f1, path):
    """Objekt (oder leeres Elternobjekt) entlang eines Weges bewegen: path = Liste von Punkten (Welt)."""
    objs = [o for o in bpy.context.scene.objects if o.name == name or o.name.startswith(name + '.')]
    for o in objs:
        pts = [o.location.copy()] + [Vector(p_) for p_ in path]
        seg = [ (pts[i + 1] - pts[i]).length for i in range(len(pts) - 1) ]; tot = sum(seg) or 1
        for f in range(f0, f1 + 1):
            u = _ease((f - f0) / max(1, f1 - f0)) * tot; acc = 0
            for i, L in enumerate(seg):
                if u <= acc + L or i == len(seg) - 1:
                    t = (u - acc) / max(L, 1e-6); o.location = pts[i].lerp(pts[i + 1], min(1, t)); break
                acc += L
            o.keyframe_insert('location', frame=f)


def door_swing(near, f0, f1, deg=70):
    """Nächstgelegene Tür (Drehpunkt) öffnet sich um deg Grad."""
    piv = [o for o in bpy.context.scene.objects if o.name.startswith('door_pivot')]
    if not piv: return
    bpy.context.view_layer.update()
    o = min(piv, key=lambda q: (q.matrix_world.translation - Vector(near)).length)
    z0 = o.rotation_euler.z
    for f in range(f0, f1 + 1):
        u = _ease((f - f0) / max(1, f1 - f0)); o.rotation_euler.z = z0 - math.radians(deg) * u
        o.keyframe_insert('rotation_euler', index=2, frame=f)


def dress_wall(mm, seed=5):
    # Straßenseite vor der Wand (Wand bei y=0, Kamera bei -y): Mülltonne, Säcke, Kisten, Plakate, Fallrohr, Zeitung
    rnd = random.Random(seed)
    trash_bin((-1.75, -0.45), rnd, True); trash_bag((-1.25, -0.55), rnd, 0.28); trash_bag((-2.15, -0.75), rnd, 0.24)
    crate((1.6, -0.45, 0), rnd, 0.55); crate((1.62, -0.42, 0.55), rnd, 0.45); cardboard((2.2, -0.6), rnd)
    for x, z in ((-2.6, 1.6), (2.5, 1.9), (-1.2, 2.6)): poster((x, -0.005, z), 90, rnd, rnd.uniform(0.45, 0.65), rnd.uniform(0.6, 0.85))
    drainpipe(-3.0, -0.08, 8); drainpipe(3.0, -0.08, 8)
    newspaper((0.9, -1.2), rnd)
    cube((0, -0.9, -0.03), (4, 1.0, 0.03), mm.cobble, 'sidewalk')


# ---------------------------------------------------------------- Requisiten für alle übrigen Sets (Lukas 04.12.: „genau so“ – jede Umgebung belebt)
def _lift(dz, fn, *a, **kw):
    """Requisit auf eine erhöhte Fläche stellen (z. B. Bahnsteig z=1.0): alle neu erzeugten Objekte um dz anheben."""
    before = set(bpy.data.objects.keys()); r = fn(*a, **kw)
    for o in bpy.data.objects:
        if o.name not in before and o.parent is None: o.location.z += dz
    return r


def suitcase(loc, rnd, rot_z=0, col=None):
    col = col or rnd.choice(((0.12, 0.07, 0.04), (0.05, 0.05, 0.06), (0.15, 0.03, 0.02)))
    m = _rmat('suitcase', col, 0.45, 0.0, 0.3, (20, 0.3, 0.004))
    w, d, h = rnd.uniform(0.42, 0.55), 0.2, rnd.uniform(0.55, 0.7)
    o = cube((loc[0], loc[1], loc[2] + h / 2), (d / 2, w / 2, h / 2), m, 'suitcase'); o.rotation_euler.z = math.radians(rot_z)
    hd = cube((loc[0], loc[1], loc[2] + h + 0.03), (0.015, 0.08, 0.02), _rmat('handle', (0.02, 0.02, 0.02), 0.4, 0.8)); hd.rotation_euler.z = o.rotation_euler.z
    strap = _rmat('strap', (0.03, 0.022, 0.015), 0.5)
    for dy in (-w * 0.28, w * 0.28):   # Lederriemen + Metallecken, damit er als Koffer lesbar ist
        off = Vector((0, dy, 0)); off.rotate(Matrix.Rotation(o.rotation_euler.z, 3, 'Z'))
        st = cube((loc[0] + off.x, loc[1] + off.y, loc[2] + h / 2), (d / 2 + 0.006, 0.025, h / 2 + 0.006), strap); st.rotation_euler.z = o.rotation_euler.z
    rim = _rmat('rim', (0.5, 0.45, 0.3), 0.3, 1.0)
    for dz in (0.01, h - 0.01):
        rr = cube((loc[0], loc[1], loc[2] + dz), (d / 2 + 0.004, w / 2 + 0.004, 0.012), rim); rr.rotation_euler.z = o.rotation_euler.z


def vending_machine(loc, rot_z=0, col=(0.6, 0.85, 1.0)):
    body = _rmat('vend', (0.12, 0.02, 0.02), 0.35, 0.3, 0.4)
    o = cube((loc[0], loc[1], loc[2] + 0.95), (0.4, 0.45, 0.95), body, 'vending'); o.rotation_euler.z = math.radians(rot_z)
    glow = mat('vendglow', **{'Base Color': (0.8, 0.9, 1, 1), 'Emission Color': (*col, 1), 'Emission Strength': 3.0})
    g = cube((loc[0], loc[1], loc[2] + 1.15), (0.41, 0.36, 0.55), glow); g.rotation_euler.z = o.rotation_euler.z
    light('AREA', (loc[0] - 0.6 * math.cos(math.radians(rot_z)), loc[1] - 0.6 * math.sin(math.radians(rot_z)), loc[2] + 1.2), 25, col,
          rot=(0, -90, rot_z), size=0.8, name='vend_glow')


def side_table(loc, rnd, side, mm):
    t = cube((loc[0], loc[1], 0.72), (0.18, 0.35, 0.025), mm.wood)
    for dy in (-0.3, 0.3):
        for dx in (-0.14, 0.14): cube((loc[0] + dx, loc[1] + dy, 0.36), (0.015, 0.015, 0.36), mm.wood)
    vase = _rmat('vase', rnd.choice(((0.25, 0.22, 0.18), (0.08, 0.12, 0.2), (0.3, 0.05, 0.04))), 0.15, 0.0, 0.8)
    cyl((loc[0], loc[1] + 0.12, 0.86), 0.06, 0.26, vase, 20)
    for k in range(5):   # trockene Blumen
        s = cyl((loc[0], loc[1] + 0.12, 1.1), 0.004, 0.35, _rmat('stem', (0.1, 0.08, 0.04), 0.8), 6)
        s.rotation_euler = (rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3), 0)
    cube((loc[0], loc[1] - 0.18, 0.76), (0.1, 0.13, 0.015), _rmat('book', (0.2, 0.05, 0.03), 0.6))


def picture(loc, rot_z, rnd, w=0.5, h=0.65):
    fr = _rmat('frame', (0.25, 0.17, 0.05), 0.35, 0.8)
    o = cube(loc, (0.02, w / 2 + 0.04, h / 2 + 0.04), fr, 'picture'); o.rotation_euler.z = math.radians(rot_z)
    tint = rnd.choice(((0.08, 0.1, 0.06), (0.12, 0.08, 0.05), (0.05, 0.07, 0.1)))
    off = Vector((-0.022, 0, 0)); off.rotate(Matrix.Rotation(math.radians(rot_z), 3, 'Z'))
    p = cube(tuple(Vector(loc) + off), (0.004, w / 2, h / 2), bump_noise(mat('painting', **{'Base Color': (*tint, 1), 'Roughness': 0.5}), 6, 0.8, 0.01))
    p.rotation_euler.z = math.radians(rot_z)


def tray(loc, rnd):
    m = _rmat('silver', (0.6, 0.6, 0.62), 0.2, 1.0)
    cyl((loc[0], loc[1], loc[2] + 0.01), 0.22, 0.015, m, 32)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.13, location=(loc[0] + 0.04, loc[1], loc[2] + 0.02))
    o = bpy.context.object; o.scale.z = 0.7; assign(o, m); bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_plane_add(size=0.3, location=(loc[0] + 0.05, loc[1], loc[2] + 0.02)); o = bpy.context.object
    o.scale.y = 0.6; assign(o, mat('napkin', **{'Base Color': (0.7, 0.68, 0.62, 1), 'Roughness': 0.9}))
    cyl((loc[0] - 0.12, loc[1] + 0.08, loc[2] + 0.09), 0.03, 0.18, mat('bottle', **{'Base Color': (0.02, 0.1, 0.04, 1), 'Roughness': 0.05, 'Transmission Weight': 0.6}), 16)


def plant(loc, rnd, h=1.0):
    cyl((loc[0], loc[1], loc[2] + 0.2), 0.2, 0.4, _rmat('pot', (0.2, 0.09, 0.05), 0.6), 20)
    leaf = _rmat('leaf', (0.02, 0.06, 0.025), 0.5, 0.0, 0.3)
    for k in range(7):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rnd.uniform(0.18, 0.28),
                                              location=(loc[0] + rnd.uniform(-0.15, 0.15), loc[1] + rnd.uniform(-0.15, 0.15), loc[2] + 0.4 + rnd.uniform(0.1, h - 0.2)))
        o = bpy.context.object; o.scale.z = 1.3; assign(o, leaf)


def extinguisher(loc):
    cyl((loc[0], loc[1], 0.75), 0.08, 0.5, _rmat('ext', (0.5, 0.02, 0.02), 0.3, 0.0, 0.6), 16)
    cyl((loc[0], loc[1], 1.03), 0.03, 0.08, _rmat('extt', (0.05, 0.05, 0.05), 0.3, 0.9), 10)


def armchair(loc, rot_z, col=(0.12, 0.04, 0.03)):
    m = _rmat('arm', col, 0.65, bump=(30, 0.4, 0.005)); r = math.radians(rot_z)
    e = link(bpy.data.objects.new('armchair', None))
    for (x, y, z, sx, sy, sz) in ((0, 0, 0.22, 0.4, 0.38, 0.22), (0, 0.32, 0.6, 0.4, 0.08, 0.38), (-0.36, 0, 0.45, 0.06, 0.38, 0.12), (0.36, 0, 0.45, 0.06, 0.38, 0.12)):
        cube((x, y, z), (sx, sy, sz), m).parent = e
    e.location = loc; e.rotation_euler.z = r


def bookcase(loc, rot_z, rnd, mm, w=1.2, h=2.2):
    e = link(bpy.data.objects.new('bookcase', None))
    cube((0, 0, h / 2), (w / 2, 0.18, h / 2), mm.wood).parent = e
    for k in range(5):
        z = 0.25 + k * (h - 0.3) / 5
        x = -w / 2 + 0.06
        while x < w / 2 - 0.08:
            bw = rnd.uniform(0.025, 0.06); bh = rnd.uniform(0.22, 0.3)
            c = rnd.choice(((0.25, 0.05, 0.03), (0.05, 0.1, 0.06), (0.3, 0.25, 0.15), (0.05, 0.05, 0.12)))
            cube((x + bw / 2, -0.17, z + bh / 2), (bw / 2, 0.02, bh / 2), _rmat('bk', c, 0.6)).parent = e
            x += bw + 0.004
    e.location = loc; e.rotation_euler.z = math.radians(rot_z)


def dress_station(mm, seed=4):
    rnd = random.Random(seed)
    for y in (1.0, 7.5, 13.0, 20.5, 26.0):
        _lift(1.0, trash_bin, (4.35, y), rnd, False)
    for y in (5.0, 18.5): _lift(1.0, vending_machine, (4.25, y, 0), 0)
    for y in (2.6, 10.6, 22.8):
        for k in range(rnd.randint(1, 2)): _lift(1.0, suitcase, (4.2 - k * 0.25, y + k * 0.5, 0), rnd, rnd.uniform(-20, 20))
    for y in (8.4, 12.0, 24.0): _lift(1.0, cardboard, (4.3, y), rnd)
    for k in range(12):
        yy = rnd.uniform(-3, 30)
        if all(abs(yy - (-4 + j * 5.5 + 2.7)) > 0.8 for j in range(9)): poster((4.585, yy, rnd.uniform(1.6, 2.6)), 0, rnd, 0.6, 0.85)
    for _ in range(7): _lift(1.0, newspaper, (rnd.uniform(0.0, 3.6), rnd.uniform(-2, 28)), rnd)
    for _ in range(8): newspaper((rnd.uniform(-3.5, -1.7), rnd.uniform(-5, 30)), rnd)


def dress_corridor(mm, length=24, seed=6):
    rnd = random.Random(seed)
    for k in range(7):
        y = 1.5 + k * 3.5 + 1.75; side = 1 if k % 2 else -1
        if y > length: break
        if k % 3 != 2: side_table((side * 0.88, y), rnd, side, mm)
        else: plant((side * 0.82, y, 0), rnd, 1.1)
        picture((-side * 1.085, y, 1.55), 0, rnd, 0.55, 0.42)
    for (x, y) in ((0.75, 2.4), (-0.75, 12.9), (0.75, 19.4)): tray((x, y, 0.0), rnd)
    extinguisher((-1.03, 9.0))


def dress_room(mm, seed=8):
    rnd = random.Random(seed)
    suitcase((1.75, 0.6, 0), rnd, 90, (0.12, 0.07, 0.04))
    cube((2.0, 3.2, 0.74), (0.22, 0.55, 0.025), mm.wood, 'desk')
    for dy in (-0.5, 0.5): cube((2.0, 3.2 + dy, 0.37), (0.2, 0.025, 0.37), mm.wood)
    cube((2.0, 3.1, 0.78), (0.15, 0.2, 0.006), mat('papers', **{'Base Color': (0.6, 0.58, 0.52, 1), 'Roughness': 0.9}))
    cyl((2.05, 3.55, 0.85), 0.05, 0.2, _rmat('desklamp', (0.1, 0.25, 0.1), 0.3, 0.3), 16)
    picture((-2.185, 1.9, 1.65), 0, rnd, 0.6, 0.45); picture((2.185, 1.4, 1.6), 180, rnd, 0.45, 0.6)
    cube((-1.95, 1.6, 1.0), (0.25, 0.5, 1.0), mm.wood, 'wardrobe')
    tray((-0.4, 2.6, 0.75), rnd)
    cyl((1.4, 4.6, 0.15), 0.12, 0.3, _rmat('bin2', (0.05, 0.05, 0.05), 0.4, 0.7), 16)


def dress_villa(mm, seed=9):
    rnd = random.Random(seed)
    rug = bump_noise(mat('rug', **{'Base Color': (0.055, 0.018, 0.014, 1), 'Roughness': 0.95}), 25, 0.5, 0.004)
    cube((0, 5.5, 0.004), (1.8, 2.8, 0.004), rug, 'rug')
    armchair((3.9, 4.3, 0), -60); armchair((3.9, 6.7, 0), -120)
    cyl((4.0, 5.5, 0.28), 0.3, 0.56, mm.wood, 24)
    bookcase((-1.5, 11.95, 0), 0, rnd, mm, 1.4, 2.4)
    plant((-4.5, 0.6, 0), rnd, 1.3); plant((4.5, 0.6, 0), rnd, 1.3); plant((-4.5, 11.4, 0), rnd, 1.2)
    cube((4.7, 1.6, 0.45), (0.25, 0.5, 0.45), mm.wood, 'cabinet'); cyl((4.7, 1.6, 1.05), 0.07, 0.3, _rmat('vase2', (0.3, 0.25, 0.18), 0.15, 0, 0.8), 20)
    cyl((-1.7, 0.35, 0.9), 0.025, 1.8, mm.iron, 10)   # Garderobe mit Mantel
    m = bump_noise(mat('hung', **{'Base Color': (0.05, 0.05, 0.05, 1), 'Roughness': 0.8}), 20, 0.5, 0.006)
    c = cyl((-1.7, 0.45, 1.25), 0.2, 0.9, m, 16); c.scale.x = 0.8
    picture((-5.0, 11.2, 2.6), 0, rnd, 0.5, 0.7)


def dress_bridge(mm, seed=10):
    rnd = random.Random(seed)
    for y in (3.0, 19.0, 33.0): trash_bin((rnd.choice((-1, 1)) * 2.2, y), rnd)
    for _ in range(6): newspaper((rnd.uniform(-2.0, 2.0), rnd.uniform(-2, 34)), rnd)
    crate((2.1, 9.5, 0), rnd, 0.5); crate((2.12, 10.05, 0), rnd, 0.45); cardboard((-2.15, 27.0), rnd)
