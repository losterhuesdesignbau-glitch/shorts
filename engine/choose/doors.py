"""DON'T CHOOSE THE WRONG ONE – Folge 001 „THREE DOORS“. Blender/Cycles, 1080×1920, 24 fps.

Ein Set, eine globale Zeitachse (Sekunden). Jeder Shot rendert ein Fenster [t0, t0+dur] mit eigener Kamera.
  python doors.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,-1]
"""
import argparse
import json
import math
import os
import random
from pathlib import Path

import bpy
from mathutils import Euler, Vector

FPS = 24
TEX = Path(os.environ.get('CHOOSE_TEX', 'tex'))
DOOR_X = (-2.6, 0.0, 2.6)
WALL_Y = 6.0
F = lambda t: int(round(t * FPS)) + 1          # globale Sekunde → globales Frame


# ---------------------------------------------------------------- Helfer
def link(o):
    bpy.context.collection.objects.link(o); return o


def nodes(m):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def n_(nd, t, **kw):
    x = nd.new(t)
    for k, v in kw.items(): setattr(x, k, v)
    return x


def box(name, loc, size, mat, bevel=0.0, rot=(0, 0, 0), parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); o = bpy.context.object; o.name = name
    o.scale = size; bpy.ops.object.transform_apply(scale=True)
    if bevel:
        b = o.modifiers.new('b', 'BEVEL'); b.width = bevel; b.segments = 3
    for p in o.data.polygons: p.use_smooth = bool(bevel)
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def key(obj, path, frames_vals, interp='BEZIER', index=-1):
    for f, v in frames_vals:
        setattr(obj, path, v) if index < 0 else getattr(obj, path).__setitem__(index, v)
        obj.keyframe_insert(path, frame=f, index=index)
    if interp == 'BEZIER': return
    idd = getattr(obj, 'id_data', obj); ad = getattr(idd, 'animation_data', None)
    if ad and ad.action:
        for fc in _fcurves(ad.action):
            if fc.data_path.endswith(path):
                for kp in fc.keyframe_points: kp.interpolation = interp


def _fcurves(action):
    if hasattr(action, 'fcurves'): return action.fcurves
    out = []
    for layer in getattr(action, 'layers', []):
        for strip in layer.strips:
            for cb in strip.channelbags: out += list(cb.fcurves)
    return out


def pbr(name, role=None, col=(0.5, 0.5, 0.5), rough=0.6, metal=0.0, scale=1.0, bump=1.0, coat=0.0, tint=None):
    """PBR-Material: Poly-Haven-Textur (falls vorhanden), sonst prozedural."""
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Metallic'].default_value = metal; P.inputs['Coat Weight'].default_value = coat
    tc = n_(nd, 'ShaderNodeTexCoord'); mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale,) * 3
    lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    have = role and (TEX / f'{role}_diff.jpg').exists()
    if have:
        def img(n, cs):
            t = n_(nd, 'ShaderNodeTexImage', image=bpy.data.images.load(str(TEX / f'{role}_{n}.jpg'), check_existing=True))
            t.image.colorspace_settings.name = cs; t.projection = 'BOX'; t.projection_blend = 0.25; lk.new(mp.outputs[0], t.inputs[0]); return t
        d = img('diff', 'sRGB'); r = img('rough', 'Non-Color'); nm = img('nor', 'Non-Color')
        if tint:
            mx = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mx.inputs['Factor'].default_value = 1
            lk.new(d.outputs['Color'], mx.inputs['A']); mx.inputs['B'].default_value = (*tint, 1); lk.new(mx.outputs['Result'], P.inputs['Base Color'])
        else:
            lk.new(d.outputs['Color'], P.inputs['Base Color'])
        rr = n_(nd, 'ShaderNodeMath', operation='MULTIPLY'); lk.new(r.outputs['Color'], rr.inputs[0]); rr.inputs[1].default_value = rough / 0.6
        lk.new(rr.outputs[0], P.inputs['Roughness'])
        nmap = n_(nd, 'ShaderNodeNormalMap'); nmap.inputs['Strength'].default_value = bump; lk.new(nm.outputs['Color'], nmap.inputs['Color'])
        lk.new(nmap.outputs['Normal'], P.inputs['Normal'])
    else:
        nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 6; nz.inputs['Detail'].default_value = 10
        lk.new(mp.outputs[0], nz.inputs['Vector'])
        ramp = n_(nd, 'ShaderNodeValToRGB'); lk.new(nz.outputs['Fac'], ramp.inputs[0])
        ramp.color_ramp.elements[0].color = (*[c * 0.6 for c in col], 1); ramp.color_ramp.elements[1].color = (*[min(1, c * 1.25) for c in col], 1)
        lk.new(ramp.outputs[0], P.inputs['Base Color']); P.inputs['Roughness'].default_value = rough
        bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.25 * bump; lk.new(nz.outputs['Fac'], bp.inputs['Height'])
        lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def emit_mat(name, col, strength):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    e = n_(nd, 'ShaderNodeEmission'); e.inputs['Color'].default_value = (*col, 1); e.inputs['Strength'].default_value = strength
    lk.new(e.outputs[0], out.inputs['Surface']); m['_em'] = e.name
    return m, e


def light(kind, loc, energy, col, size=0.3, look=None, spot=40, blend=0.35, name=None):
    l = bpy.data.lights.new(name or kind, kind); l.energy = energy; l.color = col
    if kind == 'AREA': l.size = size
    else: l.shadow_soft_size = size
    if kind == 'SPOT': l.spot_size = math.radians(spot); l.spot_blend = blend
    o = link(bpy.data.objects.new(name or kind, l)); o.location = loc
    if look: o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


# ---------------------------------------------------------------- Set
def hall(S):
    stone = pbr('brick', 'brick', (0.32, 0.27, 0.24), 0.85, scale=0.55, bump=1.2, tint=(0.75, 0.72, 0.7))
    floor = pbr('floor', 'concrete', (0.25, 0.25, 0.26), 0.45, scale=0.4, bump=0.6, coat=0.35)
    ceil = pbr('ceil', 'concrete', (0.2, 0.2, 0.2), 0.8, scale=0.4)
    if S.get('trap'):   # Boden mit Falltür-Öffnung (1.4 × 1.4 bei x=0, y=0)
        box('floor_a', (0, -5.85, -0.05), (8.4, 9.3, 0.1), floor); box('floor_b', (0, 3.6, -0.05), (8.4, 5.8, 0.1), floor)
        box('floor_l', (-2.45, 0, -0.05), (3.5, 1.4, 0.1), floor); box('floor_r', (2.45, 0, -0.05), (3.5, 1.4, 0.1), floor)
    else:
        box('floor', (0, -2, -0.05), (8.4, 17, 0.1), floor)
    box('ceiling', (0, -2, 5.55), (8.4, 17, 0.1), ceil)
    for x in (-4.1, 4.1): box('side', (x, -2, 2.75), (0.2, 17, 5.6), stone)
    # Rückwand hinten (Ausgang) mit Öffnung
    box('back_l', (-2.4, -10.5, 2.75), (3.6, 0.3, 5.6), stone); box('back_r', (2.4, -10.5, 2.75), (3.6, 0.3, 5.6), stone)
    box('back_top', (0, -10.5, 4.15), (1.2, 0.3, 2.8), stone)
    # Türwand mit drei Öffnungen (1.3 × 2.6)
    segs = [(-4.0, DOOR_X[0] - 0.65), (DOOR_X[0] + 0.65, DOOR_X[1] - 0.65), (DOOR_X[1] + 0.65, DOOR_X[2] - 0.65), (DOOR_X[2] + 0.65, 4.0)]
    for a, b in segs: box('fw', ((a + b) / 2, WALL_Y + 0.15, 2.75), (b - a, 0.3, 5.6), stone)
    for x in DOOR_X: box('fw_top', (x, WALL_Y + 0.15, 4.05), (1.3, 0.3, 2.9), stone)
    frame = pbr('frame', 'stone', (0.35, 0.33, 0.3), 0.7, scale=0.8)
    for x in DOOR_X:
        for dx in (-0.72, 0.72): box('jamb', (x + dx, WALL_Y - 0.02, 1.35), (0.16, 0.36, 2.75), frame, 0.02)
        box('lintel', (x, WALL_Y - 0.02, 2.75), (1.6, 0.36, 0.22), frame, 0.02)
    # Säulen/Rippen an den Seitenwänden für Tiefe
    for y in (-8, -5, -2, 1, 4):
        for x in (-3.85, 3.85): box('pillar', (x, y, 2.75), (0.35, 0.45, 5.5), frame, 0.03)
    # Pfützen-Glanz bleibt über das Bodenmaterial (Coat) – dazu ein paar Trümmer/Steine
    rr = random.Random(4)
    for i in range(26):
        s = rr.uniform(0.04, 0.16); px, py = rr.uniform(-3.6, 3.6), rr.uniform(-9, 5.2)
        if S.get('trap') and abs(px) < 1.0 and abs(py) < 1.0: continue
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=s, location=(px, py, s * 0.4))
        o = bpy.context.object; o.scale = (1, rr.uniform(0.6, 1.3), rr.uniform(0.4, 0.8)); o.data.materials.append(frame)
    # Wandleuchten (warm, praktisch) – Glühlampen-Kugeln + Punktlicht
    S['sconces'] = []
    for y in (-7.0, -3.5, 0.0, 3.0):
        for x, sg in ((-3.6, 1), (3.6, -1)):
            bm_, em = emit_mat(f'sc{x}{y}', (1.0, 0.55, 0.22), 25.0)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.06, location=(x, y, 3.0)); bpy.context.object.data.materials.append(bm_)
            box('scb', (x - 0.05 * sg, y, 3.0), (0.06, 0.18, 0.3), pbr('iron', 'metal', (0.1, 0.09, 0.08), 0.5, 0.8), 0.01)
            l = light('POINT', (x + 0.15 * sg, y, 3.0), 25, (1.0, 0.55, 0.25), 0.05)
            S['sconces'].append((l, em))
    # Nebel (nur Halle)
    fogm = bpy.data.materials.new('fog'); nt, nd, lk = nodes(fogm); out = n_(nd, 'ShaderNodeOutputMaterial')
    vs = n_(nd, 'ShaderNodeVolumePrincipled'); vs.inputs['Density'].default_value = 0.02; vs.inputs['Anisotropy'].default_value = 0.55
    vs.inputs['Color'].default_value = (0.75, 0.8, 0.9, 1)
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.6; nz.inputs['Detail'].default_value = 3
    tc = n_(nd, 'ShaderNodeTexCoord'); mp = n_(nd, 'ShaderNodeMapping'); lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    fc = mp.inputs['Location'].driver_add('default_value', 0); fc.driver.expression = 'frame * 0.004'
    lk.new(mp.outputs[0], nz.inputs['Vector'])
    dm = n_(nd, 'ShaderNodeMapRange'); lk.new(nz.outputs['Fac'], dm.inputs['Value']); dm.inputs['To Min'].default_value = 0.004; dm.inputs['To Max'].default_value = 0.035
    lk.new(dm.outputs[0], vs.inputs['Density']); lk.new(vs.outputs[0], out.inputs['Volume'])
    box('fog', (0, -2.2, 2.7), (7.9, 16.4, 5.3), fogm)
    # Kaltes Grundlicht (Mondlicht durch Decke) + Welt fast schwarz
    light('AREA', (0, -2, 5.3), 30, (0.5, 0.62, 0.95), 6.0, look=(0, -2, 0))
    w = bpy.data.worlds.new('w'); bpy.context.scene.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.004, 0.005, 0.008, 1)


def door_beams(S):
    """Spotlicht über jeder Tür (Lichtkegel im Nebel), gehen beim Hook nacheinander an."""
    S['beams'] = []
    for i, x in enumerate(DOOR_X):
        col = [(0.75, 0.85, 1.0), (1.0, 0.85, 0.6), (1.0, 0.92, 0.8)][i]
        l = light('SPOT', (x, WALL_Y - 1.6, 5.35), 1800, col, 0.04, look=(x, WALL_Y - 0.3, 0.2), spot=20, blend=0.35, name=f'beam{i}')
        S['beams'].append(l)
        t_on = 0.7 + 0.75 * i
        key(l.data, 'energy', [(1, 0.0), (F(t_on) - 1, 0.0), (F(t_on), 2600.0), (F(t_on) + 2, 900), (F(t_on) + 4, 2200), (F(t_on) + 8, 1800)], 'CONSTANT')


def door_wood(S):
    x = DOOR_X[0]; piv = link(bpy.data.objects.new('d1piv', None)); piv.location = (x - 0.64, WALL_Y - 0.05, 0)
    wood = pbr('wood', 'wood', (0.32, 0.19, 0.1), 0.7, scale=0.9, bump=1.0, tint=(0.85, 0.75, 0.65))
    iron = pbr('iron2', 'metal', (0.08, 0.07, 0.06), 0.45, 0.9, scale=1.5)
    for k in range(5):
        box('plank', (x - 0.52 + 0.26 * k, WALL_Y - 0.05, 1.28), (0.25, 0.08, 2.56), wood, 0.01, parent=piv)
    for z in (0.45, 1.3, 2.15): box('strap', (x, WALL_Y - 0.1, z), (1.28, 0.02, 0.09), iron, 0.005, parent=piv)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.07, minor_radius=0.012, location=(x + 0.45, WALL_Y - 0.13, 1.15), rotation=(math.radians(90), 0, 0))
    r = bpy.context.object; r.data.materials.append(iron); r.parent = piv; r.matrix_parent_inverse = piv.matrix_world.inverted()
    # öffnet im Konsequenz-Fenster explosionsartig (Wasserdruck)
    key(piv, 'rotation_euler', [(1, 0.0), (F(15.4), 0.0), (F(15.75), math.radians(-115)), (F(16.0), math.radians(-102)), (F(16.3), math.radians(-108)),
                                (F(21.0), math.radians(-108)), (F(21.0) + 1, 0.0)], index=2)
    S['d1'] = piv


def door_vault(S):
    x = DOOR_X[1]; steel = pbr('steel', 'metal', (0.5, 0.5, 0.52), 0.32, 1.0, scale=1.2, bump=0.4)
    piv = link(bpy.data.objects.new('d2piv', None)); piv.location = (x + 0.62, WALL_Y - 0.08, 0)
    slab = box('vault', (x, WALL_Y - 0.1, 1.3), (1.32, 0.26, 2.62), steel, 0.03, parent=piv)
    for i in range(3):
        for j in range(6):   # Nieten
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=0.025, location=(x - 0.5 + 0.5 * i, WALL_Y - 0.235, 0.25 + 0.42 * j))
            o = bpy.context.object; o.data.materials.append(steel); o.parent = piv; o.matrix_parent_inverse = piv.matrix_world.inverted()
    for z in (0.5, 2.1):   # Scharniere
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.06, depth=0.35, location=(x + 0.68, WALL_Y - 0.12, z))
        bpy.context.object.data.materials.append(steel)
    box('vplate', (x, WALL_Y - 0.24, 1.3), (0.7, 0.02, 0.7), pbr('brass', None, (0.75, 0.55, 0.25), 0.3, 1.0), 0.01, parent=piv)
    wheel = link(bpy.data.objects.new('wheel', None)); wheel.location = (x, WALL_Y - 0.3, 1.3); wheel.parent = piv; wheel.matrix_parent_inverse = piv.matrix_world.inverted()
    bpy.ops.mesh.primitive_torus_add(major_radius=0.22, minor_radius=0.025, location=(x, WALL_Y - 0.3, 1.3), rotation=(math.radians(90), 0, 0))
    t = bpy.context.object; t.data.materials.append(steel); t.parent = wheel; t.matrix_parent_inverse = wheel.matrix_world.inverted()
    for k in range(3):
        box('spoke', (x, WALL_Y - 0.3, 1.3), (0.44, 0.03, 0.03), steel, 0.005, rot=(0, math.radians(60 * k), 0), parent=wheel)
    # Handrad dreht kurz beim Vorstellen, später ganz – dann schwingt die Tür auf
    key(wheel, 'rotation_euler', [(1, 0), (F(6.7), 0), (F(7.6), math.radians(25)), (F(21.2), math.radians(25)), (F(22.2), math.radians(400)),
                                  (F(27.5), math.radians(400)), (F(27.5) + 1, 0)], index=1)
    key(piv, 'rotation_euler', [(1, 0), (F(22.2), 0), (F(23.8), math.radians(105)), (F(27.5), math.radians(105)), (F(27.5) + 1, 0)], index=2)
    S['d2'] = piv


def door_glass(S):
    x = DOOR_X[2]; frm = pbr('alu', 'metal', (0.6, 0.6, 0.62), 0.25, 1.0, scale=2)
    piv = link(bpy.data.objects.new('d3piv', None)); piv.location = (x + 0.64, WALL_Y - 0.05, 0)
    g = bpy.data.materials.new('frosted'); nt, nd, lk = nodes(g); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Transmission Weight'].default_value = 1.0; P.inputs['Roughness'].default_value = 0.22
    P.inputs['Base Color'].default_value = (0.95, 0.97, 1.0, 1); lk.new(P.outputs[0], out.inputs['Surface'])
    box('glass', (x, WALL_Y - 0.05, 1.3), (1.18, 0.03, 2.5), g, parent=piv)
    for dx, dz, sx, sz in ((-0.62, 1.3, 0.06, 2.6), (0.62, 1.3, 0.06, 2.6), (0, 0.03, 1.3, 0.06), (0, 2.57, 1.3, 0.06)):
        box('gf', (x + dx, WALL_Y - 0.05, dz), (sx, 0.07, sz), frm, 0.005, parent=piv)
    box('handle', (x - 0.48, WALL_Y - 0.12, 1.1), (0.03, 0.04, 0.45), frm, 0.01, parent=piv)
    key(piv, 'rotation_euler', [(1, 0), (F(28.0), 0), (F(29.1), math.radians(100)), (F(32.3), math.radians(100)), (F(32.6), 0.0), (F(33.0), 0.0)], index=2)
    S['d3'] = piv


def room_water(S):
    """Raum 1: Wasserwand bricht heraus, Halle läuft voll (Ozean-Modifier + Gischt-Partikel)."""
    x = DOOR_X[0]
    water = bpy.data.materials.new('water'); nt, nd, lk = nodes(water); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (0.08, 0.2, 0.21, 1); P.inputs['Roughness'].default_value = 0.05
    P.inputs['IOR'].default_value = 1.333; P.inputs['Specular IOR Level'].default_value = 0.7
    tc = n_(nd, 'ShaderNodeTexCoord'); nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 9.0; nz.inputs['Detail'].default_value = 10; nz.inputs['Distortion'].default_value = 2.0
    lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    fm = n_(nd, 'ShaderNodeMapRange'); lk.new(nz.outputs['Fac'], fm.inputs['Value']); fm.inputs['From Min'].default_value = 0.66; fm.inputs['From Max'].default_value = 0.76
    foam = n_(nd, 'ShaderNodeBsdfDiffuse'); foam.inputs['Color'].default_value = (0.85, 0.9, 0.9, 1)
    mx = n_(nd, 'ShaderNodeMixShader'); lk.new(fm.outputs[0], mx.inputs[0]); lk.new(P.outputs[0], mx.inputs[1]); lk.new(foam.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    # Flutfläche in der Halle
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0, -2, 0)); fl = bpy.context.object; fl.name = 'flood'
    md = fl.modifiers.new('ocean', 'OCEAN'); md.geometry_mode = 'GENERATE'; md.resolution = 10; md.spatial_size = 20
    md.wave_scale = 0.35; md.choppiness = 1.2; md.wind_velocity = 9; md.repeat_x = md.repeat_y = 1
    key(md, 'time', [(1, 0.0), (F(48), 48.0 * 1.4)], 'LINEAR')
    fl.data.materials.append(water)
    key(fl, 'location', [(1, -2.0), (F(15.6), -2.0), (F(16.2), 0.05), (F(18.5), 0.55), (F(20.8), 0.95), (F(21.0), 0.95), (F(21.0) + 1, -2.0)], index=2)
    fl.scale = (0.42, 0.85, 1); fl.location.y = -2.2
    # Gischt: Partikel aus der Türöffnung
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, WALL_Y - 0.25, 1.3), rotation=(math.radians(90), 0, 0)); emi = bpy.context.object
    emi.scale = (1.2, 2.4, 1); emi.name = 'spray_em'
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.03, location=(0, 0, -20)); drop = bpy.context.object
    sm_ = bpy.data.materials.new('spraym'); nt_, nd_, lk_ = nodes(sm_); o_ = n_(nd_, 'ShaderNodeOutputMaterial'); P_ = n_(nd_, 'ShaderNodeBsdfPrincipled')
    P_.inputs['Base Color'].default_value = (0.85, 0.95, 1.0, 1); P_.inputs['Roughness'].default_value = 0.05; P_.inputs['Transmission Weight'].default_value = 0.85
    lk_.new(P_.outputs[0], o_.inputs['Surface']); drop.data.materials.append(sm_)
    psys = emi.modifiers.new('spray', 'PARTICLE_SYSTEM').particle_system; ps = psys.settings
    ps.count = 14000; ps.frame_start = F(15.55); ps.frame_end = F(18.5); ps.lifetime = 30; ps.normal_factor = 7.5
    ps.factor_random = 1.8; ps.render_type = 'OBJECT'; ps.instance_object = drop; ps.particle_size = 1.0; ps.size_random = 0.8
    ps.use_dead = False; ps.physics_type = 'NEWTON'
    emi.show_instancer_for_render = False
    bl = light('POINT', (x, WALL_Y + 1.6, 1.6), 0, (0.6, 0.9, 1.0), 0.4, name='r1light')
    key(bl.data, 'energy', [(1, 0), (F(15.4), 0), (F(15.6), 2200), (F(17.5), 1500), (F(21.0), 1200), (F(21.0) + 1, 0)])
    # dunkler Raum dahinter
    box('r1', (x, WALL_Y + 2.5, 1.3), (2.4, 4.5, 2.8), pbr('r1w', 'stone', (0.1, 0.12, 0.13), 0.6), 0)


def room_gold(S):
    """Raum 2: Goldberge (Münzen instanziert), warmes Licht; Dornendecke senkt sich."""
    x = DOOR_X[1]
    gold = bpy.data.materials.new('gold'); nt, nd, lk = nodes(gold); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (1.0, 0.72, 0.28, 1); P.inputs['Metallic'].default_value = 1.0
    P.inputs['Roughness'].default_value = 0.22; lk.new(P.outputs[0], out.inputs['Surface'])
    stone = pbr('r2w', 'stone', (0.25, 0.2, 0.15), 0.7)
    for loc, sz in (((x, WALL_Y + 2.6, -0.05), (2.4, 5, 0.1)), ((x - 1.25, WALL_Y + 2.6, 1.6), (0.1, 5, 3.3)), ((x + 1.25, WALL_Y + 2.6, 1.6), (0.1, 5, 3.3)),
                    ((x, WALL_Y + 5.1, 1.6), (2.4, 0.1, 3.3))):
        box('r2', loc, sz, stone)
    # Goldhügel: verformte Halbkugeln + Münzen als Instanzen
    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.05, depth=0.008, location=(0, 0, -30)); coin = bpy.context.object
    coin.data.materials.append(gold); bv = coin.modifiers.new('b', 'BEVEL'); bv.width = 0.002
    rr = random.Random(9)
    for k in range(5):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(x + rr.uniform(-0.7, 0.7), WALL_Y + rr.uniform(1.2, 4.2), -0.1))
        h = bpy.context.object; h.scale = (rr.uniform(0.5, 0.9), rr.uniform(0.5, 0.9), rr.uniform(0.35, 0.7)); h.data.materials.append(gold)
        p = h.modifiers.new('coins', 'PARTICLE_SYSTEM').particle_system.settings
        p.type = 'HAIR'; p.count = 1400; p.hair_length = 1; p.render_type = 'OBJECT'; p.instance_object = coin; p.use_rotations = True
        p.rotation_mode = 'NOR'; p.rotation_factor_random = 0.5; p.particle_size = 1.0; p.size_random = 0.3
    for lx in (-0.9, 0.9): light('POINT', (x + lx, WALL_Y + 1.0, 0.9), 120, (1.0, 0.68, 0.32), 0.3)
    light('POINT', (x, WALL_Y + 4.2, 1.2), 140, (1.0, 0.7, 0.35), 0.4)
    # Dornendecke
    plate = link(bpy.data.objects.new('spikes', None)); plate.location = (x, WALL_Y + 2.6, 3.2)
    iron = pbr('iron3', 'metal', (0.15, 0.13, 0.12), 0.4, 0.9)
    box('plate', (x, WALL_Y + 2.6, 3.25), (2.3, 4.9, 0.12), iron, 0.01, parent=plate)
    for i in range(7):
        for j in range(12):
            bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.07, radius2=0.0, depth=0.45, location=(x - 1.0 + i * 0.33, WALL_Y + 0.4 + j * 0.4, 2.98), rotation=(math.radians(180), 0, 0))
            c = bpy.context.object; c.data.materials.append(iron); c.parent = plate; c.matrix_parent_inverse = plate.matrix_world.inverted()
    key(plate, 'location', [(1, 3.2), (F(24.2), 3.2), (F(25.2), 2.6), (F(26.0), 1.4), (F(26.5), 0.55), (F(27.5), 0.55), (F(27.5) + 1, 3.2)], index=2)
    # einzelne Münzen springen, wenn die Decke aufschlägt (Rigid Body wäre schwer zu cachen → Keyframes)
    for k in range(18):
        c = coin.copy(); link(c); c.location = (x + rr.uniform(-0.8, 0.8), WALL_Y + rr.uniform(0.6, 2.0), 0.3)
        t0 = 26.45 + rr.uniform(0, 0.15); up = rr.uniform(0.3, 0.9); dx = rr.uniform(-0.6, 0.6); dy = rr.uniform(-1.6, -0.4)
        frames = []
        for q in range(9):
            tt = q / 8 * 0.6; z = 0.3 + up * 4 * (tt / 0.6) * (1 - tt / 0.6)
            frames.append((F(t0 + tt), (c.location.x + dx * tt / 0.6, c.location.y + dy * tt / 0.6, z)))
        key(c, 'location', [(1, c.location.copy())] + frames)
        key(c, 'rotation_euler', [(F(t0), (0, 0, 0)), (F(t0 + 0.6), (rr.uniform(4, 12), rr.uniform(4, 12), 0))])


def room_sun(S):
    """Raum 3: sieht aus wie Sonne über einer Wiese – ist aber ein Filmset: gemalter Himmel, Scheinwerfer als Sonne."""
    x = DOOR_X[2]; Y0, Y1 = WALL_Y + 0.3, WALL_Y + 4.6
    skym = bpy.data.materials.new('skywall'); nt, nd, lk = nodes(skym); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord'); sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sep.inputs[0])
    zr = n_(nd, 'ShaderNodeMapRange'); lk.new(sep.outputs[2], zr.inputs['Value']); zr.inputs['From Min'].default_value = 0.0; zr.inputs['From Max'].default_value = 4.0
    ramp = n_(nd, 'ShaderNodeValToRGB'); lk.new(zr.outputs[0], ramp.inputs[0])
    ramp.color_ramp.elements[0].color = (1.0, 0.8, 0.55, 1); ramp.color_ramp.elements[1].color = (0.25, 0.48, 0.9, 1)
    cl = n_(nd, 'ShaderNodeTexNoise'); cl.inputs['Scale'].default_value = 1.2; cl.inputs['Detail'].default_value = 7; cl.inputs['Roughness'].default_value = 0.6
    lk.new(tc.outputs['Object'], cl.inputs['Vector'])
    cm = n_(nd, 'ShaderNodeMapRange'); lk.new(cl.outputs['Fac'], cm.inputs['Value']); cm.inputs['From Min'].default_value = 0.52; cm.inputs['From Max'].default_value = 0.72
    mx = n_(nd, 'ShaderNodeMix', data_type='RGBA'); lk.new(cm.outputs[0], mx.inputs['Factor']); lk.new(ramp.outputs[0], mx.inputs['A'])
    mx.inputs['B'].default_value = (1.0, 0.97, 0.92, 1)
    em = n_(nd, 'ShaderNodeEmission'); lk.new(mx.outputs['Result'], em.inputs['Color']); em.inputs['Strength'].default_value = 2.5
    lk.new(em.outputs[0], out.inputs['Surface'])
    for loc, sz in (((x, Y1, 1.9), (2.6, 0.05, 3.8)), ((x - 1.25, (Y0 + Y1) / 2, 1.9), (0.05, Y1 - Y0, 3.8)), ((x + 1.25, (Y0 + Y1) / 2, 1.9), (0.05, Y1 - Y0, 3.8))):
        box('sky', loc, sz, skym)
    # dunkler Dachboden über dem Set (wird beim Blick nach oben sichtbar)
    dark = pbr('studio', 'concrete', (0.05, 0.05, 0.05), 0.8)
    box('studio_ceiling', (x, (Y0 + Y1) / 2, 4.6), (2.8, Y1 - Y0 + 0.4, 0.1), dark)
    # Wiese: Haare als Gras
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, (Y0 + Y1) / 2, 0.0)); gp = bpy.context.object; gp.scale = (2.45, Y1 - Y0, 1)
    gm = pbr('grassm', None, (0.12, 0.22, 0.05), 0.7); gp.data.materials.append(gm)
    p = gp.modifiers.new('grass', 'PARTICLE_SYSTEM').particle_system.settings
    p.type = 'HAIR'; p.count = 30000; p.hair_length = 0.16; p.root_radius = 0.006; p.tip_radius = 0.0; p.radius_scale = 1.0
    p.use_advanced_hair = True; p.brownian_factor = 0.03; p.factor_random = 0.04
    sunm, sune = emit_mat('sun', (1.0, 0.88, 0.62), 80.0)
    sx, sy, sz_ = x + 0.2, Y1 - 0.35, 3.1
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.42, depth=0.06, location=(sx, sy - 0.2, sz_), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(sunm)
    housing = pbr('housing', 'metal', (0.1, 0.1, 0.1), 0.4, 0.8)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.5, depth=0.45, location=(sx, sy, sz_), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(housing)
    box('yoke', (sx, sy, sz_ + 0.55), (1.1, 0.06, 0.06), housing)
    for dx in (-0.53, 0.53): box('yarm', (sx + dx, sy, sz_ + 0.28), (0.05, 0.05, 0.55), housing)
    box('hang', (sx, sy, (sz_ + 0.55 + 4.55) / 2), (0.05, 0.05, 4.55 - sz_ - 0.55), housing)
    box('truss', (x, (Y0 + Y1) / 2, 4.45), (0.12, Y1 - Y0, 0.12), housing)
    for k in range(2):   # weitere Scheinwerfer am Gitter
        yy = Y0 + 0.9 + 1.2 * k
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.14, depth=0.3, location=(x - 0.6, yy, 4.15), rotation=(math.radians(60), 0, 0))
        bpy.context.object.data.materials.append(housing)
    cab = pbr('cable', None, (0.02, 0.02, 0.02), 0.5)
    cu = bpy.data.curves.new('cable', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = 0.012
    spl = cu.splines.new('BEZIER'); spl.bezier_points.add(3)
    for bp, co_ in zip(spl.bezier_points, ((sx, sy, sz_ + 0.6), (sx - 0.3, sy - 0.6, 4.3), (x - 0.6, Y0 + 1.5, 4.3), (x - 1.1, Y0 + 0.3, 4.4))):
        bp.co = co_; bp.handle_left_type = bp.handle_right_type = 'AUTO'
    co = link(bpy.data.objects.new('cable', cu)); co.data.materials.append(cab)
    sl = light('AREA', (sx, sy - 0.5, sz_), 900, (1.0, 0.85, 0.6), 0.8, look=(x, WALL_Y - 3, 1.2), name='sunlight')
    S['sun'] = (sune, sl, em)
    on, off = 80.0, 0.0
    seq = [(1, on), (F(31.0), on), (F(31.15), 20), (F(31.3), on), (F(31.5), 6), (F(31.6), 70), (F(31.9), 1), (F(32.05), 40), (F(32.2), off), (F(42), off), (F(42) + 1, on)]
    key(sune.inputs['Strength'], 'default_value', seq, 'CONSTANT')
    key(sl.data, 'energy', [(f, v * 4.0) for f, v in seq], 'CONSTANT')
    key(em.inputs['Strength'], 'default_value', [(f, v / 32) for f, v in seq], 'CONSTANT')


def blackout_and_exit(S):
    """Twist: Hallenlichter gehen aus (32.7 s), dann grünes EXIT hinter dir, Tür mit Tageslicht öffnet sich."""
    t_off = 32.7
    for l, em in S['sconces']:
        key(l.data, 'energy', [(1, 25), (F(t_off), 25), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 25)], 'CONSTANT')
        key(em.inputs['Strength'], 'default_value', [(1, 25), (F(t_off), 25), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 25)], 'CONSTANT')
    for b in S['beams']:
        key(b.data, 'energy', [(F(t_off), 1800), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 1800)], 'CONSTANT')
    # Ausgang: Tür in der Rückwand
    piv = link(bpy.data.objects.new('exitpiv', None)); piv.location = (-0.6, -10.45, 0)
    steel = pbr('exitdoor', 'metal', (0.25, 0.27, 0.27), 0.5, 0.8)
    box('exitdoor', (0, -10.45, 1.4), (1.2, 0.08, 2.8), steel, 0.01, parent=piv)
    key(piv, 'rotation_euler', [(1, 0), (F(37.0), 0), (F(39.2), math.radians(-95)), (F(42), math.radians(-95)), (F(42) + 1, 0)], index=2)
    sm, se = emit_mat('exit', (0.1, 1.0, 0.35), 0.0)
    box('exitsign', (0, -10.32, 3.15), (0.7, 0.05, 0.25), sm)
    seq = [(1, 0), (F(34.55), 0), (F(34.65), 30), (F(34.75), 2), (F(34.9), 35), (F(35.0), 6), (F(35.15), 30), (F(42), 30), (F(42) + 1, 0)]
    key(se.inputs['Strength'], 'default_value', seq, 'CONSTANT')
    gl = light('POINT', (0, -10.0, 3.0), 0, (0.2, 1.0, 0.4), 0.2, name='exitglow')
    key(gl.data, 'energy', [(f, v * 18) for f, v in seq], 'CONSTANT')
    # Tageslicht dahinter
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -12.5, 1.6), rotation=(math.radians(90), 0, 0))
    day, de = emit_mat('day', (0.75, 0.85, 1.0), 4.0); dp = bpy.context.object; dp.scale = (4, 4, 1); dp.data.materials.append(day)
    dl = light('AREA', (0, -11.2, 1.5), 0, (1.0, 0.92, 0.8), 1.3, look=(0, -5, 1.0), name='daylight')
    key(dl.data, 'energy', [(1, 0), (F(37.0), 0), (F(39.2), 450), (F(42), 450), (F(42) + 1, 0)])


# ---------------------------------------------------------------- Shot
def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    S = {}
    hall(S); door_beams(S); door_wood(S); door_vault(S); door_glass(S); room_water(S); room_gold(S); room_sun(S); blackout_and_exit(S)
    return setup_camera(sc, shot)


def setup_camera(sc, shot):
    t0 = shot['t0']; n = max(2, round(shot['dur'] * FPS))
    f0 = F(t0)
    cm = shot['cam']; cd = bpy.data.cameras.new('cam'); cd.lens = cm.get('lens', 30); cd.sensor_width = 36
    co = link(bpy.data.objects.new('cam', cd)); sc.camera = co
    tgt = link(bpy.data.objects.new('tgt', None))
    tr = co.constraints.new('TRACK_TO'); tr.target = tgt; tr.track_axis = 'TRACK_NEGATIVE_Z'; tr.up_axis = 'UP_Y'
    cd.dof.use_dof = cm.get('dof', True); cd.dof.aperture_fstop = cm.get('fstop', 2.8); cd.dof.focus_object = tgt
    keys = cm.get('keys') or [[0, cm['pos'], cm['look']], [1, cm.get('pos2', cm['pos']), cm.get('look2', cm['look'])]]
    for u, p, l in keys:
        f = f0 + round(u * (n - 1)); co.location = p; tgt.location = l
        co.keyframe_insert('location', frame=f); tgt.keyframe_insert('location', frame=f)
    if cm.get('lens2'):
        cd.keyframe_insert('lens', frame=f0); cd.lens = cm['lens2']; cd.keyframe_insert('lens', frame=f0 + n - 1)
    sc.frame_start, sc.frame_end = f0, f0 + n - 1
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = shot.get('look', 'AgX - Medium High Contrast')
    sc.view_settings.exposure = shot.get('exposure', 0.0)
    return f0, n


def glow(sc):
    try:
        if hasattr(sc, 'compositing_node_group'):
            ng = bpy.data.node_groups.new('comp', 'CompositorNodeTree'); sc.compositing_node_group = ng
            rl = ng.nodes.new('CompositorNodeRLayers'); gl = ng.nodes.new('CompositorNodeGlare'); out = ng.nodes.new('NodeGroupOutput')
            ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
            ng.links.new(rl.outputs['Image'], gl.inputs['Image']); ng.links.new(gl.outputs['Image'], out.inputs[0])
        else:
            sc.use_nodes = True; ng = sc.node_tree; ng.nodes.clear()
            rl = ng.nodes.new('CompositorNodeRLayers'); gl = ng.nodes.new('CompositorNodeGlare'); out = ng.nodes.new('CompositorNodeComposite')
            ng.links.new(rl.outputs['Image'], gl.inputs['Image']); ng.links.new(gl.outputs['Image'], out.inputs['Image'])
        for k, v in (('glare_type', 'FOG_GLOW'), ('quality', 'HIGH')):
            try: setattr(gl, k, v)
            except Exception: pass
        for nm, v in (('Threshold', 1.2), ('Strength', 0.35), ('Size', 0.6), ('Mix', -0.6)):
            if nm in gl.inputs: gl.inputs[nm].default_value = v
        print('GLOW ok')
    except Exception as e:
        print('GLOW fehlt', e)


def render_setup(pct, spp):
    sc = bpy.context.scene; r = sc.render; glow(sc); r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    cy = sc.cycles; cy.samples = spp; cy.use_denoising = True; cy.device = 'CPU'; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.03
    cy.max_bounces = 8; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 6; cy.volume_bounces = 1
    cy.volume_step_rate = 4.0; cy.sample_clamp_indirect = 6.0
    r.use_motion_blur = True; r.motion_blur_shutter = 0.5
    r.image_settings.file_format = 'PNG'; r.image_settings.color_depth = '8'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, n = build(case, shot); render_setup(a.pct, a.spp)
    render_frames(case, shot, a, f0, n)


def render_frames(case, shot, a, f0, n):
    sc = bpy.context.scene
    out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
    if a.frames or (not a.range and case.get('preview_frames')):
        fr = [int(x) for x in a.frames.split(',')] if a.frames else case['preview_frames']
        local = [n if f < 0 else (n // 2 if f == 0 else min(f, n)) for f in fr]
    else:
        l0, l1 = map(int, a.range.split('-')) if a.range else (1, n); local = range(l0, min(l1, n) + 1)
    for lf in local:
        sc.frame_set(f0 + lf - 1); sc.render.filepath = str(out / f'{lf:04d}.png'); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
