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


# ---------------------------------------------------------------- Grundlagen
def reset():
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
    bpy.ops.object.transform_apply(scale=True)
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


def street_lamp(mm, x, y, energy=2600):
    cyl((x, y, 1.8), 0.06, 3.6, mm.iron, 16)
    cyl((x, y, 0.12), 0.12, 0.24, mm.iron, 16)
    cyl((x, y, 3.85), 0.2, 0.42, mm.lantern, 6)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.28, depth=0.2, location=(x, y, 4.15)); assign(bpy.context.object, mm.iron)
    light('SPOT', (x, y, 3.7), energy, (1.0, 0.72, 0.42), rot=(14, -12, 0), size=0.15, spot=95, name='lamp')
    light('POINT', (x, y, 3.85), 180, (1.0, 0.7, 0.4), size=0.2, name='lamp_glow')


def alley(mm, seed=3, hotel_y=11.0, lit=0.22, lamp=(-1.25, 6.5), fog_density=0.01, far_lights=True):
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
    return st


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
    skin = black if sil else mat(f'{name}_skin', **{'Base Color': (0.5, 0.34, 0.27, 1), 'Roughness': 0.5,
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
            _aim(rig, f'upperarm01.{s}', (0.13 * sx, 0.06, -1)); _aim(rig, f'lowerarm01.{s}', (0.05 * sx, -0.25, -1))
    _aim(rig, 'head', (0, -head_down, 1))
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
        bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.235, radius2=0.205, depth=z_hip - z_knee + 0.2, end_fill_type='NOTHING',
                                        location=(0, 0.01, (z_hip + z_knee) / 2 - 0.08))
        sk = bpy.context.object; sk.scale = (1.0, 0.66, 1); assign(sk, wool); bpy.ops.object.shade_smooth()
        sk.modifiers.new('s', 'SOLIDIFY').thickness = 0.01; extra.append(sk)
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
def camera(loc, target, lens=35, fstop=2.0, focus=None):
    cam = bpy.data.cameras.new('cam'); cam.lens = lens; cam.dof.use_dof = fstop is not None
    if fstop: cam.dof.aperture_fstop = fstop
    co = link(bpy.data.objects.new('cam', cam)); bpy.context.scene.camera = co
    co.location = loc; t = Vector(target)
    co.rotation_euler = (t - co.location).to_track_quat('-Z', 'Y').to_euler()
    cam.dof.focus_distance = (Vector(focus) - co.location).length if focus else (t - co.location).length
    return co


def render(out, pct=100, spp=96, exposure=0.0, w=1080, h=1920):
    sc = bpy.context.scene; r = sc.render
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = pct
    sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
    sc.cycles.max_bounces = 8; sc.cycles.transmission_bounces = 8; sc.cycles.volume_bounces = 1; sc.cycles.volume_step_rate = 4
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


def walk(rig, a, b, f0, f1, stride=0.62, umbrella=False, settle=0, z=0.0):
    """Gehzyklus von a nach b zwischen Frame f0 und f1 (dann stehen bleiben). Becken wippt, Arme pendeln gegengleich."""
    ang = face_angle(a, b); rig.rotation_euler = (0, 0, math.radians(ang)); rig.keyframe_insert('rotation_euler', frame=f0)
    dist = math.dist(a, b)
    for f in range(f0, f1 + 1):
        u = (f - f0) / max(1, f1 - f0)
        x, y = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
        ph = 2 * math.pi * (dist * u) / (2 * stride)
        rig.location = (x, y, z + 0.018 * abs(math.cos(ph)) - 0.01); rig.keyframe_insert('location', frame=f)
        for s, sg in (('L', 1), ('R', -1)):
            sw = math.sin(ph) * sg
            _key_bone(rig, f'upperleg01.{s}', f, -24 * sw)
            knee = 8 + 38 * max(0.0, math.sin(ph * 1.0 + (0 if sg > 0 else math.pi) - 1.2))
            _key_bone(rig, f'lowerleg01.{s}', f, knee)
            _key_bone(rig, f'foot.{s}', f, -8 * sw)
            if not (umbrella and s == 'R'):
                _key_bone(rig, f'upperarm01.{s}', f, 14 * sw)
                _key_bone(rig, f'lowerarm01.{s}', f, -10 - 6 * max(0, sw))
        _key_bone(rig, 'spine03', f, 0, 4 * math.sin(ph))
    for f in range(f1 + 1, f1 + 1 + settle):   # stehen
        rig.location = (b[0], b[1], z); rig.keyframe_insert('location', frame=f)
        for s in ('L', 'R'):
            for bn, v in ((f'upperleg01.{s}', 0), (f'lowerleg01.{s}', 4), (f'foot.{s}', 0)):
                _key_bone(rig, bn, f, v)
            if not (umbrella and s == 'R'):
                _key_bone(rig, f'upperarm01.{s}', f, 0); _key_bone(rig, f'lowerarm01.{s}', f, -10)
        _key_bone(rig, 'spine03', f, 0)


def look(rig, f0, f1, pitch0, pitch1, yaw0=0.0, yaw1=0.0):
    """Kopf hebt/senkt sich bzw. dreht sich langsam (Grad)."""
    for f in range(f0, f1 + 1):
        u = (f - f0) / max(1, f1 - f0); u = u * u * (3 - 2 * u)
        _key_bone(rig, 'head', f, pitch0 + (pitch1 - pitch0) * u, yaw0 + (yaw1 - yaw0) * u)
        _key_bone(rig, 'neck01', f, 0.4 * (pitch0 + (pitch1 - pitch0) * u))


def breathe(rig, f0, f1, fps=15):
    for f in range(f0, f1 + 1):
        _key_bone(rig, 'spine03', f, 1.2 * math.sin(2 * math.pi * f / (fps * 3.6)))


def anim_render(out_dir, f0, f1, fps=15, pct=75, spp=20, exposure=0.0):
    sc = bpy.context.scene; sc.render.fps = fps; sc.frame_start, sc.frame_end = f0, f1
    sc.render.use_persistent_data = True
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        render(out_dir / f'{f:04d}.png', pct, spp, exposure)
