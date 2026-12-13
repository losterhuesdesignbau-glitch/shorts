"""KINETIC – „The 3 weirdest trains ever built" (Stil: KineticStudios3D – helle 3D-Welten, Röntgen-Schnitt auf Rastergrund).
Jeder Shot baut sein eigenes Set: sea / storm (Daddy Long Legs, Brighton 1896), scot (Bennie Railplane, 1930),
kent (Brennan-Gyro-Einschienenbahn, 1909), lab (dunkler Rastergrund für Schnittbilder).
  python trains.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
"""
import argparse
import json
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector, noise

FPS = 24


# ------------------------------------------------------------------ Grundbausteine
def link(o):
    bpy.context.scene.collection.objects.link(o); return o


def nodes(m):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def n_(nd, t): return nd.new(t)


def mat(name, col, rough=0.6, metal=0.0, coat=0.0):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = rough
    P.inputs['Metallic'].default_value = metal
    if coat and 'Coat Weight' in P.inputs: P.inputs['Coat Weight'].default_value = coat
    lk.new(P.outputs[0], out.inputs['Surface']); return m


def noisy(name, c1, c2, scale=6.0, rough=0.8, detail=6.0):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = rough
    tc = n_(nd, 'ShaderNodeTexCoord'); nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = detail
    lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (*c1, 1); mx.inputs['B'].default_value = (*c2, 1)
    lk.new(nz.outputs['Fac'], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color'])
    lk.new(P.outputs[0], out.inputs['Surface']); return m


def box(name, loc, size, m=None, parent=None, rot=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); o = bpy.context.object; o.name = name
    o.scale = size; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new('b', 'BEVEL'); b.width = bevel; b.segments = 2
    if m: o.data.materials.append(m)
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def cyl(name, loc, r, depth, m=None, parent=None, rot=(0, 0, 0), verts=20):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot); o = bpy.context.object; o.name = name
    for p in o.data.polygons: p.use_smooth = True
    if m: o.data.materials.append(m)
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def sph(name, loc, scale, m=None, parent=None, seg=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=1, location=loc); o = bpy.context.object; o.name = name
    o.scale = scale; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for p in o.data.polygons: p.use_smooth = True
    if m: o.data.materials.append(m)
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def rod(name, p, q, r, m=None, parent=None, verts=10):
    p, q = Vector(p), Vector(q); d = q - p
    o = cyl(name, (p + q) / 2, r, d.length, m, None, verts=verts)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def empty(name, loc=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None)); e.location = loc; return e


def key(obj, path, fv, index=-1, interp=None):
    for f, v in fv:
        if index < 0: setattr(obj, path, v)
        else: getattr(obj, path)[index] = v
        obj.keyframe_insert(path, frame=f, index=index)
    if interp:
        ad = getattr(getattr(obj, 'id_data', obj), 'animation_data', None)
        if ad and ad.action:
            for fc in _fcurves(ad.action):
                for kp in fc.keyframe_points: kp.interpolation = interp


def _fcurves(action):
    if hasattr(action, 'fcurves'): return action.fcurves
    out = []
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags: out += list(cb.fcurves)
    return out


def light(kind, loc, energy, col=(1, 1, 1), size=1.0, look=None, name='L', rot=None):
    d = bpy.data.lights.new(name, kind); d.energy = energy; d.color = col
    if kind == 'AREA': d.size = size
    if kind == 'SUN': d.angle = math.radians(size)
    o = link(bpy.data.objects.new(name, d)); o.location = loc
    if rot: o.rotation_euler = rot
    if look:
        o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


# ------------------------------------------------------------------ Welten
def sky_world(horizon=(0.80, 0.86, 0.92), zenith=(0.33, 0.52, 0.80), strength=1.0):
    w = bpy.data.worlds.new('sky'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground'); bg.inputs['Strength'].default_value = strength
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.0; mr.inputs['From Max'].default_value = 0.55
    lk.new(sp.outputs['Z'], mr.inputs['Value'])
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (*horizon, 1); cr.color_ramp.elements[1].color = (*zenith, 1)
    lk.new(mr.outputs[0], cr.inputs[0]); lk.new(cr.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs['Surface'])
    return bg


def sun(elev=42, azim=-35, energy=3.2, col=(1.0, 0.95, 0.86)):
    return light('SUN', (0, 0, 50), energy, col, 1.5, rot=(math.radians(90 - elev), 0, math.radians(azim)), name='sun')


def terrain(name, size=1600, res=160, hill=14.0, flat=25.0, m=None, z0=0.0, seed=3, flat_axis='y'):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=res, y_subdivisions=res, size=size, location=(0, 0, z0)); o = bpy.context.object; o.name = name
    for v in o.data.vertices:
        d = abs(v.co.y) if flat_axis == 'y' else v.co.length
        w = max(0.0, min(1.0, (d - flat) / 120.0)); w = w * w * (3 - 2 * w)
        v.co.z = (noise.noise(Vector((v.co.x / 180 + seed, v.co.y / 180, 0))) * 0.7 + noise.noise(Vector((v.co.x / 45, v.co.y / 45 + seed, 1))) * 0.3) * hill * w + w * hill * 0.4
    for p in o.data.polygons: p.use_smooth = True
    if m: o.data.materials.append(m)
    return o


def trees(n, area, avoid, seed=5, ground=None, scale=(0.8, 1.4)):
    rr = random.Random(seed)
    dark = noisy('pine', (0.04, 0.12, 0.06), (0.07, 0.2, 0.08), 3.0, 0.85)
    bark = mat('bark', (0.12, 0.08, 0.05), 0.9)
    coll = bpy.data.collections.new('treecoll'); objs = [cyl('trunk', (0, 0, 1.0), 0.25, 2.0, bark, verts=8)]
    for z, r, h in ((2.2, 2.4, 4.2), (4.4, 1.9, 3.6), (6.3, 1.3, 3.0)):
        bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=r, depth=h, location=(0, 0, z + h / 2)); c = bpy.context.object
        c.data.materials.append(dark); objs.append(c)
    for ob in objs:
        coll.objects.link(ob); bpy.context.scene.collection.objects.unlink(ob)
    placed = 0
    while placed < n:
        x = rr.uniform(-area, area); y = rr.uniform(-area, area)
        if avoid(x, y): continue
        z = ground(x, y) if ground else 0.0
        inst = link(bpy.data.objects.new('tree', None)); inst.instance_type = 'COLLECTION'; inst.instance_collection = coll
        s = rr.uniform(*scale); inst.location = (x, y, z - 0.3); inst.scale = (s, s, s * rr.uniform(0.9, 1.25)); inst.rotation_euler.z = rr.uniform(0, 6.3)
        placed += 1


def ground_height(obj):
    """Höhe des Geländes an (x, y) per Raycast."""
    def f(x, y):
        ok, loc, *_ = obj.ray_cast(Vector((x, y, 500)) - obj.location, Vector((0, 0, -1)))
        return loc.z + obj.location.z if ok else 0.0
    return f


# ------------------------------------------------------------------ Sets
WATER = 3.0   # Wasserspiegel (Meeresboden z=0)


def set_sea(storm=False):
    if storm:
        sky_world((0.30, 0.32, 0.34), (0.12, 0.13, 0.15), 0.7); s = sun(25, -60, 0.6, (0.7, 0.75, 0.85))
    else:
        sky_world(); s = sun(38, -40, 3.4)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, WATER)); sea = bpy.context.object; sea.name = 'sea'
    oc = sea.modifiers.new('ocean', 'OCEAN'); oc.geometry_mode = 'GENERATE'; oc.resolution = 12 if not storm else 14
    oc.spatial_size = 60; oc.repeat_x = 8; oc.repeat_y = 8; oc.wave_scale = 0.6 if not storm else 2.6; oc.choppiness = 1.0 if not storm else 1.6
    oc.wind_velocity = 12 if not storm else 26; oc.wave_alignment = 0.3 if not storm else 0.7; oc.depth = 40
    if storm:
        oc.use_foam = True; oc.foam_coverage = 0.25
    key(oc, 'time', [(1, 0.0), (600, 25.0 if not storm else 40.0)], interp='LINEAR')
    for p in sea.data.polygons: p.use_smooth = True
    sea.location = (-240, -240, WATER)
    wm = mat('water', (0.015, 0.11, 0.12) if not storm else (0.02, 0.05, 0.06), 0.05)
    P = wm.node_tree.nodes['Principled BSDF']
    if 'Specular IOR Level' in P.inputs: P.inputs['Specular IOR Level'].default_value = 0.6
    sea.data.materials.append(wm)
    # Meeresboden (für flache Blicke durchs Wasser nicht nötig, aber unter dem Horizont)
    box('seabed', (0, 0, -0.5), (800, 800, 1), mat('sand', (0.35, 0.3, 0.22), 0.9))
    # Kreidefelsen mit Gras oben, davor Kiesstrand
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=240, y_subdivisions=30, size=1, location=(0, 85, 0)); cl = bpy.context.object; cl.name = 'cliffs'
    cl.scale = (900, 40, 1); bpy.ops.object.transform_apply(scale=True)
    for v in cl.data.vertices:
        u = (v.co.y + 20) / 40.0   # 0 am Meer … 1 landeinwärts
        top = 26 + noise.noise(Vector((v.co.x / 60, 2, 0))) * 6
        z = top * max(0, min(1, (u - 0.18) / 0.12)) + noise.noise(Vector((v.co.x / 6, v.co.y / 6, 3))) * (1.5 if 0.15 < u < 0.35 else 0.4)
        v.co.z = z
    for p in cl.data.polygons: p.use_smooth = True
    chalk = bpy.data.materials.new('chalk'); nt, nd, lk = nodes(chalk); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.9
    geo = n_(nd, 'ShaderNodeNewGeometry'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(geo.outputs['Normal'], sp.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.72; mr.inputs['From Max'].default_value = 0.85; lk.new(sp.outputs['Z'], mr.inputs['Value'])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.82, 0.8, 0.72, 1); mx.inputs['B'].default_value = (0.16, 0.3, 0.09, 1)
    lk.new(mr.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    cl.data.materials.append(chalk)
    box('beach', (0, 68, 2.2), (900, 16, 2.4), noisy('shingle', (0.42, 0.38, 0.32), (0.55, 0.5, 0.42), 30, 0.95))
    # Schienen auf dem Meeresboden (zwei Gleise, Außenschienen 5,5 m auseinander)
    rail = mat('rail', (0.25, 0.22, 0.2), 0.45, 0.8)
    for y in (-2.75, -1.95, 1.95, 2.75):
        box('rail', (0, y, 0.12), (600, 0.12, 0.14), rail)
    # Masten mit Oberleitung
    pole = mat('pole', (0.12, 0.12, 0.12), 0.5, 0.6)
    for x in range(-300, 301, 30):
        cyl('pole', (x, -8.0, 6.5), 0.15, 13.0, pole, verts=8)
        rod('arm', (x, -8.0, 12.7), (x, -6.2, 12.7), 0.06, pole)
    box('wire', (0, -6.2, 12.6), (600, 0.03, 0.03), pole)
    return s


def set_land(kind):
    sky_world((0.84, 0.88, 0.9), (0.38, 0.56, 0.8)) if kind != 'gloom' else sky_world((0.6, 0.62, 0.64), (0.4, 0.43, 0.47), 0.8)
    s = sun(40, -30, 3.3) if kind != 'gloom' else sun(30, -40, 1.2, (0.9, 0.92, 1.0))
    grass = bpy.data.materials.new('grass'); nt, nd, lk = nodes(grass); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.92
    tc = n_(nd, 'ShaderNodeTexCoord'); nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.08; nz.inputs['Detail'].default_value = 8
    lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    nz2 = n_(nd, 'ShaderNodeTexNoise'); nz2.inputs['Scale'].default_value = 3.0; lk.new(tc.outputs['Object'], nz2.inputs['Vector'])
    cr = n_(nd, 'ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.10, 0.2, 0.05, 1); cr.color_ramp.elements[1].color = (0.26, 0.38, 0.12, 1)
    mixf = n_(nd, 'ShaderNodeMath'); mixf.operation = 'ADD'; lk.new(nz.outputs['Fac'], mixf.inputs[0]); lk.new(nz2.outputs['Fac'], mixf.inputs[1])
    mm = n_(nd, 'ShaderNodeMath'); mm.operation = 'MULTIPLY'; mm.inputs[1].default_value = 0.6; lk.new(mixf.outputs[0], mm.inputs[0])
    lk.new(mm.outputs[0], cr.inputs[0]); lk.new(cr.outputs[0], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    g = terrain('ground', m=grass, hill=18 if kind == 'scot' else 10, flat=22)
    gh = ground_height(g)
    return s, g, gh


def rails_ground(y0=0.0, length=900, single=False):
    rail = mat('railg', (0.3, 0.28, 0.26), 0.35, 0.9)
    sleeper = noisy('sleeper', (0.18, 0.12, 0.07), (0.26, 0.18, 0.1), 8, 0.9)
    ballast = noisy('ballast', (0.28, 0.27, 0.25), (0.45, 0.43, 0.4), 40, 0.95)
    box('ballast', (0, y0, 0.12), (length, 3.6 if not single else 2.2, 0.3), ballast)
    if single:
        box('mrail', (0, y0, 0.44), (length, 0.18, 0.22), rail)
    else:
        for y in (-0.72, 0.72): box('rail', (0, y0 + y, 0.37), (length, 0.08, 0.14), rail)
    # Schwellen als Array
    s = box('sleepers', (-length / 2, y0, 0.3), (0.25, 2.6 if not single else 1.8, 0.14), sleeper)
    a = s.modifiers.new('arr', 'ARRAY'); a.count = int(length / 0.7); a.relative_offset_displace = (2.8, 0, 0)


def set_lab(grid=True):
    w = bpy.data.worlds.new('lab'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground'); bg.inputs['Color'].default_value = (0.03, 0.034, 0.03, 1); bg.inputs['Strength'].default_value = 1.0
    lk.new(bg.outputs[0], out.inputs['Surface'])
    fl = bpy.data.materials.new('grid'); nt, nd, lk = nodes(fl); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.7
    tc = n_(nd, 'ShaderNodeTexCoord'); sp = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sp.inputs[0])
    ln = n_(nd, 'ShaderNodeVectorMath'); ln.operation = 'LENGTH'; lk.new(tc.outputs['Object'], ln.inputs[0])

    def line(val, period, width):
        a = n_(nd, 'ShaderNodeMath'); a.operation = 'PINGPONG'; a.inputs[1].default_value = period / 2; lk.new(val, a.inputs[0])
        b = n_(nd, 'ShaderNodeMath'); b.operation = 'LESS_THAN'; b.inputs[1].default_value = width; lk.new(a.outputs[0], b.inputs[0]); return b.outputs[0]
    at = n_(nd, 'ShaderNodeMath'); at.operation = 'ARCTAN2'; lk.new(sp.outputs['Y'], at.inputs[0]); lk.new(sp.outputs['X'], at.inputs[1])
    am = n_(nd, 'ShaderNodeMath'); am.operation = 'MULTIPLY'; lk.new(at.outputs[0], am.inputs[0]); lk.new(ln.outputs['Value'], am.inputs[1])  # Bogenlänge
    rings = line(ln.outputs['Value'], 5.0, 0.035)
    rad = n_(nd, 'ShaderNodeMath'); rad.operation = 'MULTIPLY'; rad.inputs[1].default_value = 16 / (2 * math.pi); lk.new(at.outputs[0], rad.inputs[0])
    radl = line(rad.outputs[0], 1.0, 0.012)
    mx = n_(nd, 'ShaderNodeMath'); mx.operation = 'MAXIMUM'; lk.new(rings, mx.inputs[0]); lk.new(radl, mx.inputs[1])
    fade = n_(nd, 'ShaderNodeMapRange'); fade.inputs['From Min'].default_value = 60; fade.inputs['From Max'].default_value = 10; lk.new(ln.outputs['Value'], fade.inputs['Value'])
    mul = n_(nd, 'ShaderNodeMath'); mul.operation = 'MULTIPLY'; lk.new(mx.outputs[0], mul.inputs[0]); lk.new(fade.outputs[0], mul.inputs[1])
    col = n_(nd, 'ShaderNodeMix'); col.data_type = 'RGBA'; col.inputs['A'].default_value = (0.045, 0.05, 0.042, 1); col.inputs['B'].default_value = (0.42, 0.45, 0.38, 1)
    lk.new(mul.outputs[0], col.inputs['Factor']); lk.new(col.outputs['Result'], P.inputs['Base Color'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0)); bpy.context.object.data.materials.append(fl)
    light('AREA', (-10, -12, 16), 2600, (1.0, 0.97, 0.92), 12, look=(0, 0, 2), name='key')
    light('AREA', (12, 10, 9), 1400, (0.85, 0.92, 1.0), 8, look=(0, 0, 3), name='rim')
    light('AREA', (0, -20, 3), 500, (1, 1, 1), 10, look=(0, 0, 3), name='fill')


# ------------------------------------------------------------------ Fahrzeuge
def daddy_long_legs(name='dll'):
    R = empty(name)
    iron = mat('iron', (0.06, 0.065, 0.07), 0.45, 0.7); cream = mat('cream', (0.82, 0.76, 0.6), 0.55)
    maroon = mat('maroon', (0.32, 0.04, 0.04), 0.45, coat=0.3); glass = mat('glassd', (0.02, 0.03, 0.04), 0.08)
    white = mat('white', (0.88, 0.88, 0.85), 0.5); wood = noisy('deck', (0.3, 0.2, 0.12), (0.42, 0.3, 0.18), 12, 0.8)
    for x in (-5, 5):
        for y in (-2.75, 2.75):
            box('bogie', (x, y, 0.5), (2.4, 0.8, 0.6), iron, R)
            for dx in (-0.75, 0.75): cyl('wheel', (x + dx, y, 0.38), 0.36, 0.18, iron, R, rot=(math.pi / 2, 0, 0))
            cyl('leg', (x, y, 4.2), 0.2, 7.0, iron, R, verts=12)
    for y in (-2.75, 2.75):
        rod('br', (-5, y, 1.0), (5, y, 7.4), 0.09, iron, R); rod('br', (-5, y, 7.4), (5, y, 1.0), 0.09, iron, R)
        for z in (3.6, 6.9): rod('tie', (-5, y, z), (5, y, z), 0.08, iron, R)
    for x in (-5, 5):
        rod('bx', (x, -2.75, 1.0), (x, 2.75, 7.4), 0.08, iron, R); rod('bx', (x, -2.75, 7.4), (x, 2.75, 1.0), 0.08, iron, R)
    box('deck', (0, 0, 7.95), (13.7, 6.7, 0.35), wood, R)
    box('frame', (0, 0, 7.65), (13.9, 6.9, 0.3), iron, R)
    box('saloon', (0, 0, 9.4), (9.6, 4.8, 2.6), cream, R, bevel=0.03)
    box('trim', (0, 0, 8.25), (9.7, 4.9, 0.25), maroon, R)
    for side in (-1, 1):
        for k in range(7):
            box('win', (-3.9 + k * 1.3, side * 2.41, 9.6), (0.85, 0.04, 1.1), glass, R)
    for xs in (-1, 1): box('door', (xs * 4.81, 0, 9.3), (0.04, 1.0, 1.9), maroon, R)
    box('roof', (0, 0, 10.78), (10.6, 5.6, 0.16), white, R)
    # Geländer unten (Deckrand) und oben (Promenadendeck)
    for z0, (lx, ly) in ((8.1, (6.75, 3.25)), (10.86, (5.2, 2.7))):
        for sx in (-1, 1):
            rod('rail', (-lx, sx * ly, z0 + 1.0), (lx, sx * ly, z0 + 1.0), 0.04, white, R, verts=6)
            rod('rail', (sx * lx, -ly, z0 + 1.0), (sx * lx, ly, z0 + 1.0), 0.04, white, R, verts=6)
        for t in range(-6, 7):
            for sx in (-1, 1):
                if abs(t * lx / 6) <= lx: rod('post', (t * lx / 6, sx * ly, z0), (t * lx / 6, sx * ly, z0 + 1.0), 0.025, white, R, verts=6)
    # gestreiftes Sonnendach
    aw = bpy.data.materials.new('awning'); nt, nd, lk = nodes(aw); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.8
    tc = n_(nd, 'ShaderNodeTexCoord'); wv = n_(nd, 'ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 0.6; lk.new(tc.outputs['Object'], wv.inputs['Vector'])
    st = n_(nd, 'ShaderNodeMath'); st.operation = 'GREATER_THAN'; st.inputs[1].default_value = 0.5; lk.new(wv.outputs['Fac'], st.inputs[0])
    mx = n_(nd, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.inputs['A'].default_value = (0.85, 0.83, 0.78, 1); mx.inputs['B'].default_value = (0.45, 0.06, 0.05, 1)
    lk.new(st.outputs[0], mx.inputs['Factor']); lk.new(mx.outputs['Result'], P.inputs['Base Color']); lk.new(P.outputs[0], out.inputs['Surface'])
    box('awning', (0, 0, 13.3), (7.0, 5.0, 0.1), aw, R)
    for sx in (-1, 1):
        for sy in (-1, 1): cyl('apost', (sx * 3.3, sy * 2.3, 12.05), 0.05, 2.5, white, R, verts=8)
    # Rettungsboot an Davits
    sph('lifeboat', (1.5, -3.95, 9.4), (2.3, 0.62, 0.42), white, R)
    box('boatrim', (1.5, -3.95, 9.68), (4.4, 1.0, 0.08), maroon, R)
    for x in (-0.3, 3.3):
        rod('davit', (x, -3.3, 8.1), (x, -3.5, 10.8), 0.06, iron, R); rod('davit', (x, -3.5, 10.8), (x, -3.95, 10.8), 0.06, iron, R)
        rod('rope', (x, -3.95, 10.8), (x, -3.95, 9.7), 0.015, white, R, verts=4)
    # Fahnenmast + Stromabnehmer zur Oberleitung
    cyl('flagpole', (-4.4, 0, 13.2), 0.05, 4.6, white, R, verts=8)
    box('flag', (-3.85, 0, 14.95), (1.0, 0.02, 0.6), maroon, R)
    rod('trolley', (2.5, -2.0, 10.9), (2.5, -6.2, 12.6), 0.05, iron, R)
    return R


def railplane(name='rp'):
    R = empty(name)
    hull = mat('hull', (0.72, 0.72, 0.7), 0.35, 0.5, coat=0.4); red = mat('rpred', (0.5, 0.05, 0.04), 0.4, coat=0.4)
    glass = mat('glassr', (0.02, 0.03, 0.05), 0.06); dark = mat('rpdark', (0.06, 0.06, 0.06), 0.5, 0.6)
    cyl('body', (0, 0, 0), 1.4, 10.5, hull, R, rot=(0, math.pi / 2, 0), verts=32)
    sph('nose', (5.25, 0, 0), (2.6, 1.4, 1.4), hull, R); sph('tail', (-5.25, 0, 0), (2.4, 1.4, 1.4), hull, R)
    for side in (-1, 1): box('stripe', (0, side * 1.36, -0.3), (10.4, 0.08, 0.22), red, R)
    for side in (-1, 1):
        for k in range(9): box('win', (-4.4 + k * 1.1, side * 1.31, 0.35), (0.7, 0.12, 0.55), glass, R)
    for x in (-3.2, 3.2):
        box('hanger', (x, 0, 1.9), (0.6, 0.25, 1.6), dark, R)
        box('truck', (x, 0, 2.85), (1.8, 0.7, 0.5), dark, R)
    props = []
    for x, s in ((7.75, 1), (-7.6, -1)):
        hub = empty('prophub', (x, 0, 0)); hub.parent = R
        sph('spinner', (x + s * 0.25, 0, 0), (0.5, 0.32, 0.32), dark, hub)
        for a in (0, math.pi):
            b = box('blade', (x, math.cos(a) * 1.05, math.sin(a) * 1.05), (0.1, 0.32, 2.0), dark, hub, rot=(a + math.pi / 2, 0.35, 0))
        props.append(hub)
    return R, props


def gyro_car(name='gy', xray=False, passengers=True, seed=4):
    R = empty(name)
    grey = mat('gyrey', (0.38, 0.4, 0.41), 0.5, 0.3); dark = mat('gydark', (0.07, 0.07, 0.07), 0.45, 0.7)
    wood = noisy('gdeck', (0.33, 0.24, 0.15), (0.45, 0.33, 0.2), 12, 0.8)
    box('platform', (0, 0, 1.55), (12.2, 3.1, 0.3), wood, R); box('chassis', (0, 0, 1.25), (12.4, 1.2, 0.35), dark, R)
    if xray:
        xm = bpy.data.materials.new('xray'); nt, nd, lk = nodes(xm); out = n_(nd, 'ShaderNodeOutputMaterial')
        tr = n_(nd, 'ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (0.97, 0.99, 1.0, 1)
        gl = n_(nd, 'ShaderNodeBsdfGlossy') if 'ShaderNodeBsdfGlossy' in dir(bpy.types) else n_(nd, 'ShaderNodeBsdfAnisotropic')
        gl.inputs['Roughness'].default_value = 0.15
        fr = n_(nd, 'ShaderNodeLayerWeight'); fr.inputs['Blend'].default_value = 0.12
        mx = n_(nd, 'ShaderNodeMixShader'); lk.new(fr.outputs['Fresnel'], mx.inputs[0]); lk.new(tr.outputs[0], mx.inputs[1]); lk.new(gl.outputs[0], mx.inputs[2])
        lk.new(mx.outputs[0], out.inputs['Surface']); house_m = xm
    else:
        house_m = grey
    hs = box('house', (0, 0, 2.95), (5.0, 3.0, 2.5), house_m, R, bevel=0.04)
    if xray:
        wf = box('housewire', (0, 0, 2.95), (5.0, 3.0, 2.5), None, R)
        sub = wf.modifiers.new('sub', 'SUBSURF'); sub.subdivision_type = 'SIMPLE'; sub.levels = 2; sub.render_levels = 2
        wmod = wf.modifiers.new('wire', 'WIREFRAME'); wmod.thickness = 0.018
        em = bpy.data.materials.new('xline'); nt, nd, lk = nodes(em); out = n_(nd, 'ShaderNodeOutputMaterial')
        e = n_(nd, 'ShaderNodeEmission'); e.inputs['Color'].default_value = (0.75, 0.9, 1.0, 1); e.inputs['Strength'].default_value = 2.5
        lk.new(e.outputs[0], out.inputs['Surface']); wf.data.materials.append(em)
    box('houseroof', (0, 0, 4.25), (5.3, 3.2, 0.12), house_m if xray else dark, R)
    for side in (-1, 1):
        for k in range(3): box('hwin', (-1.6 + k * 1.6, side * 1.51, 3.3), (0.8, 0.04, 0.6), mat('hw', (0.03, 0.04, 0.05), 0.1) if not xray else house_m, R)
    for x in (-4.6, 4.6):
        box('bogie', (x, 0, 1.08), (2.6, 0.5, 0.5), dark, R)
        for dx in (-0.8, 0.8): cyl('wheel', (x + dx, 0, 0.95), 0.42, 0.22, dark, R, rot=(math.pi / 2, 0, 0))
    white = mat('grail', (0.75, 0.75, 0.72), 0.5)
    for sx in (-1, 1):
        rod('rail', (sx * 2.6, -1.5, 2.7), (sx * 6.05, -1.5, 2.7), 0.03, white, R, verts=6); rod('rail', (sx * 2.6, 1.5, 2.7), (sx * 6.05, 1.5, 2.7), 0.03, white, R, verts=6)
        rod('rail', (sx * 6.05, -1.5, 2.7), (sx * 6.05, 1.5, 2.7), 0.03, white, R, verts=6)
        for t in range(6):
            x = sx * (2.6 + t * 0.69)
            for y in (-1.5, 1.5): rod('post', (x, y, 1.7), (x, y, 2.7), 0.02, white, R, verts=5)
    gyros = []
    brass = mat('brass', (0.75, 0.5, 0.18), 0.25, 1.0); steel = mat('steel', (0.5, 0.5, 0.52), 0.3, 1.0)
    for x in (-1.0, 1.0):
        g = empty('gyro', (x, 0, 2.9)); g.parent = R
        cyl('disc', (x, 0, 2.9), 0.53, 0.18, brass, g, rot=(math.pi / 2, 0, 0), verts=40)
        cyl('hub', (x, 0, 2.9), 0.1, 0.5, steel, g, rot=(math.pi / 2, 0, 0))
        for a in range(6):
            aa = a * math.pi / 3; box('spoke', (x + math.cos(aa) * 0.27, 0, 2.9 + math.sin(aa) * 0.27), (0.5, 0.2, 0.06), steel, g, rot=(0, -aa, 0))
        box('frame', (x, 0, 2.2), (1.3, 1.1, 0.12), steel, R)
        for sy in (-1, 1): box('fork', (x, sy * 0.4, 2.55), (0.12, 0.08, 0.75), steel, R)
        gyros.append(g)
    people = []
    if passengers:
        rr = random.Random(seed)
        coats = [mat(f'coat{k}', c, 0.8) for k, c in enumerate(((0.12, 0.12, 0.14), (0.25, 0.18, 0.1), (0.3, 0.3, 0.28), (0.1, 0.13, 0.22), (0.35, 0.08, 0.07)))]
        skin = mat('skin', (0.72, 0.52, 0.4), 0.6); hat = mat('hat', (0.05, 0.05, 0.05), 0.6)
        for k in range(18):
            sx = -1 if k % 2 else 1; x = sx * rr.uniform(3.0, 5.7); y = rr.uniform(-1.1, 1.1)
            p = empty('pax', (x, y, 1.7)); p.parent = R
            cyl('body', (x, y, 1.7 + 0.55), 0.21, 1.1, rr.choice(coats), p, verts=10)
            sph('head', (x, y, 1.7 + 1.28), (0.13, 0.13, 0.15), skin, p, seg=12)
            cyl('hat', (x, y, 1.7 + 1.42), 0.15, 0.12, hat, p, verts=10)
            people.append(p)
    return R, gyros, people


def freight_train(name='ft'):
    R = empty(name)
    rr = random.Random(2)
    blk = mat('loco', (0.05, 0.06, 0.05), 0.4, 0.4); wheel = mat('fwheel', (0.08, 0.08, 0.08), 0.5, 0.8)
    box('cab', (-1.5, 0, 2.4), (2.4, 2.6, 2.6), blk, R); cyl('boiler', (2.3, 0, 2.1), 0.9, 5.2, blk, R, rot=(0, math.pi / 2, 0))
    cyl('chimney', (4.3, 0, 3.2), 0.25, 1.0, blk, R); box('lframe', (1.0, 0, 1.0), (8, 2.2, 0.5), blk, R)
    for k in range(4):
        x = -6.8 - k * 7.8; c = rr.choice(((0.35, 0.12, 0.07), (0.25, 0.22, 0.18), (0.4, 0.3, 0.15)))
        box('wagon', (x, 0, 2.3), (7.0, 2.7, 2.8), mat(f'wag{k}', c, 0.8), R, bevel=0.03)
        for dx in (-2.3, 2.3):
            for y in (-0.72, 0.72): cyl('w', (x + dx, y, 0.85), 0.45, 0.15, wheel, R, rot=(math.pi / 2, 0, 0))
    return R


def gantries(x0=-60, x1=60, step=12, beam_z=9.0):
    steel = mat('gantry', (0.22, 0.24, 0.24), 0.5, 0.6)
    for x in range(x0, x1 + 1, step):
        for y in (-3.8, 3.8): box('gleg', (x, y, beam_z / 2 + 0.3), (0.35, 0.35, beam_z + 0.6), steel)
        box('gtop', (x, 0, beam_z + 0.75), (0.4, 8.0, 0.45), steel)
        rod('gbr', (x, -3.8, beam_z - 2.0), (x, -1.5, beam_z + 0.6), 0.08, steel); rod('gbr', (x, 3.8, beam_z - 2.0), (x, 1.5, beam_z + 0.6), 0.08, steel)
    box('beam', ((x0 + x1) / 2, 0, beam_z + 0.2), (x1 - x0 + 2, 0.45, 0.9), steel)
    return beam_z


# ------------------------------------------------------------------ Shots
# veh: Fahrzeug, x0 Startposition, v m/s · cam: [u, pos, look] (follow = relativ zur Fahrzeug-x-Verschiebung)
SH = {
    's01': dict(set='sea', veh=('dll', -6, 2.0), follow=True, lens=26, cam=[[0, (-38, -40, 28), (2, 0, 6)], [1, (-22, -44, 20), (2, 0, 7)]]),
    's02': dict(set='sea', veh=('dll', -10, 2.0), follow=False, lens=24, cam=[[0, (14, -13, 4.2), (-6, 0, 7.5)], [1, (12, -12.5, 3.9), (-2, 0, 8.0)]]),
    's03': dict(set='sea', veh=('dll', -8, 1.6), follow=True, lens=30, cam=[[0, (6, -46, 9), (0, 15, 10)], [1, (16, -44, 8), (2, 15, 9)]]),
    's04': dict(set='sea', veh=('dll', 0, 1.2), follow=True, lens=22, cam=[[0, (11, -9, 3.6), (5, -2.75, 5.0)], [1, (10, -8, 3.5), (5, -2.75, 9.5)]]),
    's05': dict(set='lab_dll', veh=None, lens=32, cam=[[0, (-6, -30, 5.5), (0, 0, 4.5)], [1, (4, -28, 3.5), (0, 0, 4.0)]]),
    's06': dict(set='sea', veh=('dll', 0, 1.0), follow=True, lens=28, cam=[[0, (-6, -12, 10.5), (1.5, -3.8, 9.6)], [1, (-1, -12.5, 11.2), (1.5, -3.8, 9.6)]]),
    's07': dict(set='storm', veh=('dll', 0, 0.6), follow=True, lens=24, shake=0.25, flash=[0.22, 0.31, 0.72],
                cam=[[0, (-22, -24, 6.5), (0, 0, 7)], [1, (-17, -21, 5.5), (0, 0, 8)]]),
    's08': dict(set='sea', veh=('dll', 6, 3.0), follow=False, lens=30, warm=True, cam=[[0, (-28, -7, 9), (8, 0, 8)], [1, (-27, -7.5, 9.2), (14, 0, 8)]]),
    's09': dict(set='scot', veh=('rp', -30, 5.0), follow=True, lens=26, cam=[[0, (-8, -24, 5.5), (0, 0, 6)], [1, (6, -22, 6.5), (0, 0, 6.5)]]),
    's10': dict(set='scot', veh=('rp', -10, 3.0), follow=True, lens=24, prop=1.0, cam=[[0, (13.5, -4.2, 6.1), (7.8, 0, 6.5)], [1, (12.5, -3.4, 6.6), (7.8, 0, 6.4)]]),
    's11': dict(set='scot', veh=('rp', -22, 5.5), follow=False, train=(30, -7.0), lens=18, cam=[[0, (-4, -8.5, 1.6), (0, 0, 5.0)], [1, (-2, -8.5, 1.5), (4, 0, 5.4)]]),
    's12': dict(set='scot', veh=('rp', -50, 14.0), follow=True, lens=24, shake=0.05, cam=[[0, (1, -11, 6.5), (2, 0, 6.2)], [1, (-3, -10, 7.0), (1, 0, 6.0)]]),
    's13': dict(set='scot', veh=('rp', -45, 6.0), follow=False, lens=28, cam=[[0, (-95, -105, 75), (0, 0, 2)], [1, (-80, -110, 66), (0, 0, 2)]]),
    's14': dict(set='gloom', veh=('rp', 54, 0.0), follow=False, lens=30, cam=[[0, (36, -16, 3.2), (54, 0, 6.5)], [1, (41, -13, 3.6), (54, 0, 6.5)]]),
    's15': dict(set='kent', veh=('gy', -8, 3.5), follow=True, lens=26, cam=[[0, (-7, -15, 3.2), (0, 0, 2.4)], [1, (3, -14, 3.6), (0, 0, 2.6)]]),
    's16': dict(set='kent', veh=('gy', -2, 1.5), follow=True, lens=30, cam=[[0, (9.5, -1.9, 0.6), (4.6, 0, 0.75)], [1, (9.0, -2.4, 0.8), (4.6, 0, 0.8)]]),
    's17': dict(set='lab_gy', veh=None, lens=26, spin=True, cam=[[0, (-5, -10, 5.4), (0.6, 0, 2.3)], [1, (-1.5, -9.5, 4.4), (0.6, 0, 2.4)]]),
    's18': dict(set='lab_gy', veh=None, lens=30, spin=True, cam=[[0, (-2.6, -4.4, 3.4), (-0.8, 0, 2.85)], [1, (0.8, -4.2, 3.2), (0.2, 0, 2.85)]]),
    's19': dict(set='kent', veh=('gy', 0, 1.2), follow=True, lens=24, shift=True, cam=[[0, (7.5, -7.5, 3.6), (4.2, 0, 2.3)], [1, (6.5, -8, 3.4), (4.0, 0, 2.3)]]),
    's20': dict(set='kent', veh=('gy', 2, 5.0), follow=False, lens=26, cam=[[0, (-26, -9, 3.2), (6, 0, 2.2)], [1, (-25, -9, 3.0), (14, 0, 2.2)]]),
    's21': dict(set='lab_all', veh=None, lens=29, cam=[[0, (-5, -38, 8), (0, 1, 0.6)], [1, (0, -37, 7.5), (0, 1, 0.6)]]),
    's22': dict(set='lab_all', veh=None, lens=29, cam=[[0, (0, -37, 7.5), (0, 1, 0.6)], [1, (5, -35, 7), (0, 1, 0.6)]]),
}


def smooth(u): return u * u * (3 - 2 * u)


def cam_at(keys, u):
    for (u0, p0, l0), (u1, p1, l1) in zip(keys, keys[1:]):
        if u0 <= u <= u1:
            w = smooth((u - u0) / (u1 - u0 + 1e-9))
            return Vector(p0).lerp(Vector(p1), w), Vector(l0).lerp(Vector(l1), w)
    return Vector(keys[-1][1]), Vector(keys[-1][2])


def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    n = max(2, round(shot['dur'] * FPS)); sc.frame_start, sc.frame_end = 1, n
    cfg = SH[shot['shot']]; st = cfg['set']; veh = None; extra = {}
    if st in ('sea', 'storm'):
        sn = set_sea(st == 'storm')
        if cfg.get('warm'): sn.data.color = (1.0, 0.85, 0.68); sn.data.energy = 3.0
        veh = daddy_long_legs()
        if cfg.get('flash'):
            for u in cfg['flash']:
                f = 1 + int(u * n); key(sn.data, 'energy', [(f - 1, 0.6), (f, 14.0), (f + 2, 1.5), (f + 3, 0.6)], interp='CONSTANT')
    elif st in ('scot', 'gloom'):
        sn, g, gh = set_land(st)
        rails_ground(0.0)
        bz = gantries(-60, 60, 12, 9.0)
        trees(260, 420, lambda x, y: abs(y) < 22 or (abs(x) < 80 and abs(y) < 30), 5, gh)
        veh, props = railplane(); extra['props'] = props
        if cfg.get('train'):
            ft = freight_train(); x0, v = cfg['train']
            key(ft, 'location', [(1, (x0, 0, 0)), (n, (x0 + v * n / FPS, 0, 0))], interp='LINEAR')
    elif st == 'kent':
        sn, g, gh = set_land('kent')
        rails_ground(0.0, single=True)
        trees(220, 380, lambda x, y: abs(y) < 20, 9, gh, (0.7, 1.2))
        veh, gyros, people = gyro_car(); extra['gyros'] = gyros; extra['people'] = people
    else:
        set_lab()
        if st == 'lab_dll':
            d = daddy_long_legs(); box('seabedc', (0, 0, -0.6), (26, 12, 1.2), noisy('rock', (0.25, 0.22, 0.18), (0.4, 0.36, 0.3), 3, 0.9))
            rail = mat('railc', (0.3, 0.28, 0.25), 0.4, 0.8)
            for y in (-2.75, -1.95, 1.95, 2.75): box('rail', (0, y, 0.08), (26, 0.12, 0.14), rail)
            wm = bpy.data.materials.new('xwater'); nt, nd, lk = nodes(wm); out = n_(nd, 'ShaderNodeOutputMaterial')
            tr = n_(nd, 'ShaderNodeBsdfTransparent'); tr.inputs['Color'].default_value = (0.55, 0.82, 0.95, 1)
            em = n_(nd, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.1, 0.45, 0.6, 1); em.inputs['Strength'].default_value = 0.6
            mx = n_(nd, 'ShaderNodeMixShader'); mx.inputs[0].default_value = 0.18; lk.new(tr.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
            lk.new(mx.outputs[0], out.inputs['Surface'])
            box('xwater', (0, 0, WATER / 2), (26, 12, WATER), wm)
            lm = mat('waterline', (0.6, 0.9, 1.0)); box('waterline', (0, -6.01, WATER), (26, 0.02, 0.05), lm)
        elif st == 'lab_gy':
            gv, gyros, _ = gyro_car('gyx', xray=True, passengers=False); extra['gyros'] = gyros
            box('mrailc', (0, 0, 0.44), (20, 0.18, 0.22), mat('railc', (0.3, 0.28, 0.25), 0.4, 0.8))
        elif st == 'lab_all':
            d = daddy_long_legs(); d.location = (-8.8, 3, 0); d.scale = (0.5, 0.5, 0.5); d.rotation_euler.z = 0.35
            gv, gyros, _ = gyro_car('gyo', passengers=False); gv.rotation_euler.z = -0.3; gv.scale = (0.62, 0.62, 0.62); gv.location = (0, -2, 0)
            box('mrailc', (0, -2, 0.28), (11, 0.12, 0.14), mat('railc', (0.3, 0.28, 0.25), 0.4, 0.8)).rotation_euler.z = -0.3
            rp, props = railplane('rpo'); rp.location = (8.8, 3, 3.2); rp.scale = (0.55, 0.55, 0.55); rp.rotation_euler.z = -0.35
            gst = mat('gantryc', (0.22, 0.24, 0.24), 0.5, 0.6)
            for dx in (-4.0, 4.0):
                c, s_ = math.cos(-0.35), math.sin(-0.35); x, y = 8.8 + dx * 0.8 * c, 3 + dx * 0.8 * s_
                for yy in (-2.0, 2.0): box('gl', (x - yy * s_, y + yy * c, 2.75), (0.2, 0.2, 5.5), gst)
                box('gt', (x, y, 5.55), (0.25, 4.4, 0.25), gst, rot=(0, 0, -0.35))
            box('bm', (8.8, 3, 5.25), (9.5, 0.28, 0.45), gst, rot=(0, 0, -0.35))
            extra['props'] = props; extra['gyros'] = gyros
    # Fahrzeugbewegung
    vx = lambda f: 0.0
    if cfg.get('veh'):
        kind, x0, v = cfg['veh']
        if kind == 'rp':
            veh.location = (x0, 0, 9.0 - 3.05)
        else:
            veh.location = (x0, 0, 0)
        key(veh, 'location', [(1, x0), (n, x0 + v * (n - 1) / FPS)], index=0, interp='LINEAR')
        vx = lambda f, x0=x0, v=v: x0 + v * (f - 1) / FPS
        if kind == 'dll' and st in ('sea', 'storm'):
            pass
    for p in extra.get('props', []):
        key(p, 'rotation_euler', [(1, 0.0), (n, 60.0 * (n / FPS) * (cfg.get('prop', 0.6)))], index=0, interp='LINEAR')
    for g in extra.get('gyros', []):
        key(g, 'rotation_euler', [(1, 0.0), (n, (9.0 if cfg.get('spin') else 3.0) * (n / FPS) * (1 if g.location.x > 0 else -1))], index=1, interp='LINEAR')
    if cfg.get('shift'):
        for p in extra.get('people', []):
            y = p.location.y
            key(p, 'location', [(1, y), (int(n * 0.18), y), (int(n * 0.5), -abs(y) - 0.2), (int(n * 0.62), -abs(y) - 0.2), (int(n * 0.92), abs(y) + 0.2)], index=1)
    # Kamera
    cd = bpy.data.cameras.new('cam'); cam = link(bpy.data.objects.new('cam', cd)); sc.camera = cam
    cd.lens = cfg.get('lens', 26); cd.clip_end = 3000; cd.sensor_width = 36
    rr = random.Random(11); sh = cfg.get('shake', 0.0)
    off0 = vx(1)
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1); pos, look = cam_at(cfg['cam'], u)
        if cfg.get('follow'):
            dx = vx(f) - (cfg['veh'][1]); pos.x += dx + cfg['veh'][1]; look.x += dx + cfg['veh'][1]
        elif cfg.get('veh') and cfg['veh'][0] == 'rp' and cfg['set'] != 'gloom':
            pass
        if sh:
            pos += Vector((noise.noise(Vector((f * 0.15, 1, 0))), noise.noise(Vector((f * 0.15, 2, 0))), noise.noise(Vector((f * 0.15, 3, 0))))) * sh
        cam.location = pos; cam.rotation_euler = (look - pos).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
    return 1, n


def render_setup(pct, spp):
    sc = bpy.context.scene; r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    cy = sc.cycles; cy.samples = spp; cy.use_denoising = True; cy.device = 'CPU'; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.04
    cy.max_bounces = 6; cy.diffuse_bounces = 2; cy.glossy_bounces = 2; cy.transmission_bounces = 4; cy.transparent_max_bounces = 8
    cy.sample_clamp_indirect = 5.0
    r.use_motion_blur = True; r.motion_blur_shutter = 0.4
    try: sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'
    except Exception: pass
    r.image_settings.file_format = 'PNG'; r.image_settings.color_depth = '8'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, n = build(case, shot); render_setup(a.pct, a.spp); sc = bpy.context.scene
    out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
    if a.frames:
        local = [n if int(f) < 0 else (n // 2 if int(f) == 0 else min(int(f), n)) for f in a.frames.split(',')]
    else:
        l0, l1 = map(int, a.range.split('-')) if a.range else (1, n); local = range(l0, min(l1, n) + 1)
    for lf in local:
        sc.frame_set(lf); sc.render.filepath = str(out / f'{lf:04d}.png'); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
