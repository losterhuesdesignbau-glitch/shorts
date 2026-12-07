"""IMPOSSIBLE SKIES – fotorealistische „What if…“-Himmel über der Erde. Blender/Cycles, keine Menschen.

Physikalisch gebaut: Erde (Radius 6371 km) im Maßstab 1:1000 unter der Kamera, Ringe in der Äquatorebene,
Erdschatten fällt echt auf die Ringe, Ringschatten fallen echt auf den Boden. Himmel = HDRI (Poly Haven, CC0)
oder prozeduraler Nachthimmel. Boden = Dünen / Hügel / Meer.

  python whatif.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b]
Assets: Ordner ./assets (tools/fetch_assets.py) oder $WI_ASSETS. Fehlt ein Asset, gibt es einen Ersatz (Vorschau).
"""
import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector, noise

FPS = 30
R = 6371.0                     # Erdradius in BU (1 BU = 1 km am Himmel, = 1 m am Boden)
RING_IN, RING_OUT = 1.11, 2.27  # in Erdradien (Saturn-Proportionen)
ASSETS = Path(os.environ.get('WI_ASSETS', 'assets'))


def asset(name):
    p = ASSETS / name
    return p if p.exists() else None


# ---------------------------------------------------------------- Grundlagen
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    return sc


def nodes(mat):
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def n_(nd, t, **kw):
    x = nd.new(t)
    for k, v in kw.items(): setattr(x, k, v)
    return x


def math_(nd, lk, op, a, b=None, clamp=False):
    m = nd.new('ShaderNodeMath'); m.operation = op; m.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): m.inputs[i].default_value = v
        else: lk.new(v, m.inputs[i])
    return m.outputs[0]


def maprange(nd, lk, v, a, b, c=0.0, d=1.0, interp='SMOOTHSTEP'):
    m = nd.new('ShaderNodeMapRange'); m.interpolation_type = interp; m.clamp = True
    lk.new(v, m.inputs['Value'])
    m.inputs['From Min'].default_value = a; m.inputs['From Max'].default_value = b
    m.inputs['To Min'].default_value = c; m.inputs['To Max'].default_value = d
    return m.outputs[0]


def link_obj(o):
    bpy.context.collection.objects.link(o); return o


def mesh_obj(name, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    if smooth: me.shade_smooth()
    o = link_obj(bpy.data.objects.new(name, me))
    if mat: o.data.materials.append(mat)
    return o


# ---------------------------------------------------------------- Ringe
def ring_profile_image():
    """Radiales Profil (D, C, B, Cassini-Teilung, A mit Encke-Lücke) + feine Ringlets → 4096×1 RGBA."""
    n = 4096; u = np.linspace(0, 1, n); r = RING_IN + u * (RING_OUT - RING_IN)
    rng = np.random.default_rng(11)
    op = np.zeros(n); bright = np.zeros(n)
    def band(a, b, o, br):
        m = (r >= a) & (r < b); op[m] = o; bright[m] = br
    band(1.110, 1.236, 0.03, 0.45)   # D
    band(1.239, 1.527, 0.10, 0.55)   # C
    band(1.527, 1.951, 0.88, 1.00)   # B
    band(1.951, 2.025, 0.07, 0.55)   # Cassini
    band(2.025, 2.267, 0.58, 0.85)   # A
    m = (r >= 1.527) & (r < 1.951); op[m] *= 0.75 + 0.25 * np.sin(np.clip((r[m] - 1.527) / 0.424, 0, 1) * math.pi)   # B innen/außen etwas dünner
    m = (r > 2.212) & (r < 2.218); op[m] = 0.08   # Encke
    fine = np.zeros(n)
    for f, a in ((900, 0.04), (420, 0.06), (160, 0.08), (60, 0.08), (18, 0.06)):
        ph = rng.uniform(0, 6.28); fine += a * np.sin(u * f * 6.283 + ph + 3 * np.sin(u * f * 0.7))
    fine += np.convolve(rng.standard_normal(n), np.ones(5) / 5, 'same') * 0.08
    op = np.clip(op * (1 + fine), 0, 0.97); bright = np.clip(bright * (1 + 0.6 * fine), 0, 1.2)
    k = np.hanning(15); k /= k.sum(); op = np.convolve(op, k, 'same'); bright = np.convolve(bright, k, 'same')
    op[:3] = 0; op[-3:] = 0
    warm = np.clip((r - 1.4) / 0.4, 0, 1)    # B/A leicht warm, C grau-kühl
    col = np.stack([0.80 + 0.14 * warm, 0.79 + 0.08 * warm, 0.78 - 0.04 * warm], 1) * bright[:, None]
    px = np.concatenate([col, op[:, None]], 1).astype(np.float32)
    img = bpy.data.images.new('ringprof', n, 1, alpha=True, float_buffer=True)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = '/tmp/wi_ringprof.exr'; img.file_format = 'OPEN_EXR'; img.save()
    img2 = bpy.data.images.load('/tmp/wi_ringprof.exr', check_existing=False); img2.colorspace_settings.name = 'Non-Color'
    return img2


def ring_material(env=None, op_scale=0.8, cloud_mask=True, glow=0.0, additive=True, gain=1.0):
    m = bpy.data.materials.new('rings'); nt, nd, lk = nodes(m)
    out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord'); sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sep.inputs[0])
    xy = n_(nd, 'ShaderNodeCombineXYZ'); lk.new(sep.outputs[0], xy.inputs[0]); lk.new(sep.outputs[1], xy.inputs[1])
    ln = n_(nd, 'ShaderNodeVectorMath', operation='LENGTH'); lk.new(xy.outputs[0], ln.inputs[0])
    u = maprange(nd, lk, ln.outputs['Value'], RING_IN * R, RING_OUT * R, 0, 1, 'LINEAR')
    uv = n_(nd, 'ShaderNodeCombineXYZ'); lk.new(u, uv.inputs[0]); uv.inputs[1].default_value = 0.5
    tex = n_(nd, 'ShaderNodeTexImage', image=ring_profile_image(), extension='EXTEND', interpolation='Cubic')
    lk.new(uv.outputs[0], tex.inputs[0])
    # Sichtrichtung (für Dunst am Horizont + Wolken-Maske)
    geo = n_(nd, 'ShaderNodeNewGeometry')
    view = n_(nd, 'ShaderNodeVectorMath', operation='SCALE'); lk.new(geo.outputs['Incoming'], view.inputs[0]); view.inputs['Scale'].default_value = -1
    vs = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(view.outputs[0], vs.inputs[0])
    haze = maprange(nd, lk, vs.outputs[2], -0.005, 0.22, 0.0, 1.0)
    opac = math_(nd, lk, 'MULTIPLY', tex.outputs['Alpha'], op_scale)
    opac = math_(nd, lk, 'MULTIPLY', opac, haze)
    if env is not None and cloud_mask:
        mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Rotation'].default_value[2] = env['rot']
        lk.new(view.outputs[0], mp.inputs['Vector'])
        et = n_(nd, 'ShaderNodeTexEnvironment', image=env['img']); lk.new(mp.outputs[0], et.inputs[0])
        ss = n_(nd, 'ShaderNodeSeparateColor'); lk.new(et.outputs[0], ss.inputs[0])
        mn = math_(nd, lk, 'MINIMUM', math_(nd, lk, 'MINIMUM', ss.outputs[0], ss.outputs[1]), ss.outputs[2])
        mx = math_(nd, lk, 'MAXIMUM', math_(nd, lk, 'MAXIMUM', ss.outputs[0], ss.outputs[1]), ss.outputs[2])
        ratio = math_(nd, lk, 'DIVIDE', mn, math_(nd, lk, 'ADD', mx, 1e-4))
        cl = maprange(nd, lk, ratio, env.get('cl_a', 0.72), env.get('cl_b', 0.92), 0, 1)
        cl = math_(nd, lk, 'MULTIPLY', cl, maprange(nd, lk, mx, 0.05, 0.4, 0, 1))   # dunkle Bereiche sind keine Wolken
        opac = math_(nd, lk, 'MULTIPLY', opac, math_(nd, lk, 'SUBTRACT', 1.0, math_(nd, lk, 'MULTIPLY', cl, 0.93)))
    dif = n_(nd, 'ShaderNodeBsdfDiffuse'); lk.new(tex.outputs['Color'], dif.inputs['Color'])
    tr = n_(nd, 'ShaderNodeBsdfTranslucent'); lk.new(tex.outputs['Color'], tr.inputs['Color'])
    mixb = n_(nd, 'ShaderNodeMixShader'); mixb.inputs[0].default_value = 0.35
    lk.new(dif.outputs[0], mixb.inputs[1]); lk.new(tr.outputs[0], mixb.inputs[2])
    if glow:
        em = n_(nd, 'ShaderNodeEmission'); lk.new(tex.outputs['Color'], em.inputs['Color']); em.inputs['Strength'].default_value = glow
        ad = n_(nd, 'ShaderNodeAddShader'); lk.new(mixb.outputs[0], ad.inputs[0]); lk.new(em.outputs[0], ad.inputs[1]); mixb = ad
    tp = n_(nd, 'ShaderNodeBsdfTransparent'); mix = n_(nd, 'ShaderNodeMixShader')
    lk.new(opac, mix.inputs[0]); lk.new(tp.outputs[0], mix.inputs[1]); lk.new(mixb.outputs[0], mix.inputs[2])
    if additive:
        # Ringe liegen HINTER der Atmosphäre: ihr Licht kommt zum Himmel dazu (wie der Mond am Tag).
        # Schattenstrahlen sehen die echte Deckkraft → Ringschatten auf dem Boden bleiben.
        tp2 = n_(nd, 'ShaderNodeBsdfTransparent'); hold = n_(nd, 'ShaderNodeAddShader')
        lk.new(tp2.outputs[0], hold.inputs[0])
        # Transparent(1) + Ringlicht·opac: Add(Transparent, Mix(Holdout-frei: 0 … Ring))
        zero = n_(nd, 'ShaderNodeMixShader'); lk.new(math_(nd, lk, 'MULTIPLY', opac, gain), zero.inputs[0])
        em0 = n_(nd, 'ShaderNodeEmission'); em0.inputs['Strength'].default_value = 0.0
        lk.new(em0.outputs[0], zero.inputs[1]); lk.new(mixb.outputs[0], zero.inputs[2])
        lk.new(zero.outputs[0], hold.inputs[1])
        lp = n_(nd, 'ShaderNodeLightPath'); fin = n_(nd, 'ShaderNodeMixShader')
        lk.new(lp.outputs['Is Shadow Ray'], fin.inputs[0]); lk.new(hold.outputs[0], fin.inputs[1]); lk.new(mix.outputs[0], fin.inputs[2])
        lk.new(fin.outputs[0], out.inputs['Surface'])
    else:
        lk.new(mix.outputs[0], out.inputs['Surface'])
    m.blend_method = 'HASHED' if hasattr(m, 'blend_method') else None
    return m


def ring_mesh(seg=1024):
    bm = bmesh.new(); vin, vout = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg; c, s = math.cos(a), math.sin(a)
        vin.append(bm.verts.new((RING_IN * R * c, RING_IN * R * s, 0)))
        vout.append(bm.verts.new((RING_OUT * R * c, RING_OUT * R * s, 0)))
    for i in range(seg):
        j = (i + 1) % seg; bm.faces.new((vin[i], vout[i], vout[j], vin[j]))
    me = bpy.data.meshes.new('ring'); bm.to_mesh(me); bm.free()
    return me


def earth_rig(lat, env=None, rings=True, op_scale=0.8, shadow=True, glow=0.0, gain=1.0):
    """Erde unter der Kamera (Breite lat, Norden = +Y). Ringe in der Äquatorebene. Erdkugel nur als Schattenwerfer."""
    C = Vector((0, 0, -R - 5.0))
    tilt = -(math.pi / 2 - math.radians(lat))
    objs = {}
    if rings:
        o = link_obj(bpy.data.objects.new('rings', ring_mesh())); o.location = C; o.rotation_euler = (tilt, 0, 0)
        o.data.materials.append(ring_material(env, op_scale, glow=glow, gain=gain)); objs['rings'] = o
    if shadow:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=R, location=C)
        e = bpy.context.object; e.name = 'earth_shadow'
        for a in ('visible_camera', 'visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter'):
            setattr(e, a, False)
        e.data.materials.append(bpy.data.materials.new('void')); objs['earth'] = e
    return objs


# ---------------------------------------------------------------- Himmel
def hdri_sun_az(img):
    """Azimut (Welt, rad, atan2(y,x)) des hellsten Punkts im HDRI ohne Drehung."""
    w, h = img.size; px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
    lum = px.reshape(h, w, 4)[..., :3].sum(2)
    y, x = np.unravel_index(np.argmax(lum), lum.shape)
    u = (x + 0.5) / w; theta = (u - 0.5) * 2 * math.pi
    el = ((y + 0.5) / h - 0.5) * math.pi
    return math.pi - theta, el


def world_hdri(name, sun_az_deg=None, strength=1.0, rot_deg=0.0):
    w = bpy.data.worlds.new('w'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground'); bg.inputs['Strength'].default_value = strength
    p = None
    for res in ('8k', '4k'):
        p = p or asset(f'hdri_{name}_{res}.hdr')
    if p is None:
        print('WARNUNG: HDRI fehlt, Ersatzhimmel', name)
        sky = n_(nd, 'ShaderNodeTexSky')
        try: sky.sky_type = 'NISHITA'
        except Exception: pass
        el = 40 if 'sunset' not in name and 'dawn' not in name else 3
        try:
            sky.sun_elevation = math.radians(el); sky.sun_rotation = math.radians((sun_az_deg or 0) + 90)
        except Exception: pass
        lk.new(sky.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs[0])
        bg.inputs['Strength'].default_value = 0.08 * strength
        return None
    img = bpy.data.images.load(str(p))
    rot = math.radians(rot_deg)
    if sun_az_deg is not None:
        az, el = hdri_sun_az(img); rot = az - math.radians(sun_az_deg)
        print(f'HDRI {name}: Sonne az {math.degrees(az):.0f}° el {math.degrees(el):.0f}° → Drehung {math.degrees(rot):.0f}°')
    tc = n_(nd, 'ShaderNodeTexCoord'); mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Rotation'].default_value[2] = rot
    et = n_(nd, 'ShaderNodeTexEnvironment', image=img)
    lk.new(tc.outputs['Generated'], mp.inputs['Vector']); lk.new(mp.outputs[0], et.inputs[0])
    lk.new(et.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs[0])
    return {'img': img, 'rot': rot}


def world_sky(sun_az, sun_el, strength=0.1, aerosol=1.0, air=1.0, ozone=1.0, sun_size=0.545):
    """Physikalischer Himmel (Blender Multiple Scattering): gestochen scharf, Sonnenstand frei – für Morgen/Abend."""
    w = bpy.data.worlds.new('sky'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground'); bg.inputs['Strength'].default_value = strength
    sky = n_(nd, 'ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'
    sky.sun_elevation = math.radians(sun_el); sky.sun_rotation = math.radians(SKY_ROT_OFFSET - sun_az)
    sky.aerosol_density = aerosol; sky.air_density = air; sky.ozone_density = ozone; sky.sun_size = math.radians(sun_size)
    lk.new(sky.outputs[0], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs[0])
    return None


SKY_ROT_OFFSET = 90.0


def world_night(strength=1.0, seed=3, mw_tilt=35.0, space=False, mw_ab=None, mw_gain=0.05, star_rot=(0, 0, 0), star_gain=1.0):
    """Prozeduraler Nachthimmel: scharfe Sterne (Voronoi auf Richtung), Milchstraße, Airglow am Horizont."""
    w = bpy.data.worlds.new('night'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = n_(nd, 'ShaderNodeOutputWorld'); bg = n_(nd, 'ShaderNodeBackground'); bg.inputs['Strength'].default_value = strength
    tc = n_(nd, 'ShaderNodeTexCoord'); d = tc.outputs['Generated']
    sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(d, sep.inputs[0]); z = sep.outputs[2]
    col_total = None
    def add_col(a, b):
        mx = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='ADD'); mx.inputs['Factor'].default_value = 1.0
        lk.new(a, mx.inputs['A']); lk.new(b, mx.inputs['B']); return mx.outputs['Result']
    # Grundfarbe: tiefblau oben, Airglow grünlich-blau unten
    grad = maprange(nd, lk, z, 0.0, 0.5, 0, 1)
    ramp = n_(nd, 'ShaderNodeValToRGB'); lk.new(grad, ramp.inputs[0])
    ramp.color_ramp.elements[0].color = (0.010, 0.016, 0.030, 1); ramp.color_ramp.elements[1].color = (0.0012, 0.0018, 0.0045, 1)
    if space:
        ramp.color_ramp.elements[0].color = (0.0004, 0.0005, 0.0008, 1); ramp.color_ramp.elements[1].color = (0.0004, 0.0005, 0.0008, 1)
    col_total = ramp.outputs[0]
    # Sterne: drei Schichten Voronoi (F1 sehr klein → Punkt), Helligkeit zufällig
    for sc, thr, gain in ((140.0, 0.030, 9.0), (380.0, 0.022, 3.0), (900.0, 0.016, 1.2)):
        vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.voronoi_dimensions = '3D'; vo.inputs['Scale'].default_value = sc
        vo.inputs['Randomness'].default_value = 1.0; lk.new(d, vo.inputs['Vector'])
        pt = maprange(nd, lk, vo.outputs['Distance'], thr, 0.0, 0, 1)
        rnd = n_(nd, 'ShaderNodeSeparateColor'); lk.new(vo.outputs['Color'], rnd.inputs[0])
        b = math_(nd, lk, 'POWER', rnd.outputs[0], 6.0)
        b = math_(nd, lk, 'MULTIPLY', math_(nd, lk, 'MULTIPLY', pt, b), gain)
        tint = n_(nd, 'ShaderNodeMix', data_type='RGBA'); lk.new(rnd.outputs[1], tint.inputs['Factor'])
        tint.inputs['A'].default_value = (1.0, 0.82, 0.65, 1); tint.inputs['B'].default_value = (0.70, 0.82, 1.0, 1)
        sc_ = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); sc_.inputs['Factor'].default_value = 1.0
        lk.new(tint.outputs['Result'], sc_.inputs['A'])
        bb = n_(nd, 'ShaderNodeCombineColor'); [lk.new(b, bb.inputs[i]) for i in range(3)]
        lk.new(bb.outputs[0], sc_.inputs['B'])
        col_total = add_col(col_total, sc_.outputs['Result'])
    sm = asset('starmap_2020_8k.exr')
    if sm:   # echte Sterne + Milchstraße (NASA SVS Deep Star Maps 2020, gemeinfrei)
        mps = n_(nd, 'ShaderNodeMapping'); mps.inputs['Rotation'].default_value = tuple(math.radians(v) for v in star_rot)
        lk.new(d, mps.inputs['Vector']); et = n_(nd, 'ShaderNodeTexEnvironment', image=bpy.data.images.load(str(sm), check_existing=True))
        lk.new(mps.outputs[0], et.inputs[0])
        g = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); g.inputs['Factor'].default_value = 1
        lk.new(et.outputs[0], g.inputs['A']); g.inputs['B'].default_value = (star_gain, star_gain, star_gain, 1)
        col_total = add_col(col_total, g.outputs['Result'])
        mw_gain = 0.0
    # Milchstraße: Band um eine geneigte Großkreis-Ebene, mit Wolken + Staubbahnen
    mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (math.radians(mw_tilt), math.radians(20), math.radians(-30))
    lk.new(d, mp.inputs['Vector']); ms = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(mp.outputs[0], ms.inputs[0])
    if mw_ab:   # Band durch zwei Richtungen a, b (Großkreis) – Normale = a × b
        nrm = Vector(mw_ab[0]).normalized().cross(Vector(mw_ab[1]).normalized()).normalized()
        dt = n_(nd, 'ShaderNodeVectorMath', operation='DOT_PRODUCT'); lk.new(d, dt.inputs[0]); dt.inputs[1].default_value = nrm
        az = math_(nd, lk, 'ABSOLUTE', dt.outputs['Value'])
    else:
        az = math_(nd, lk, 'ABSOLUTE', ms.outputs[2])
    def band(width, pw):
        return math_(nd, lk, 'POWER', maprange(nd, lk, az, width, 0.0, 0, 1, 'LINEAR'), pw)
    def noise_(scale, detail, rough, vec, lac=2.0):
        t = n_(nd, 'ShaderNodeTexNoise'); t.inputs['Scale'].default_value = scale; t.inputs['Detail'].default_value = detail
        t.inputs['Roughness'].default_value = rough; t.inputs['Lacunarity'].default_value = lac; lk.new(vec, t.inputs['Vector']); return t
    warp = noise_(3.0, 4, 0.5, mp.outputs[0])
    wv = n_(nd, 'ShaderNodeMix', data_type='VECTOR'); wv.inputs['Factor'].default_value = 0.35
    lk.new(mp.outputs[0], wv.inputs['A']); lk.new(warp.outputs['Color'], wv.inputs['B']); wvec = wv.outputs['Result']
    glow = math_(nd, lk, 'MULTIPLY', band(0.26, 1.6), 0.35)
    cl = noise_(9.0, 15, 0.72, wvec, 2.2)
    clouds = math_(nd, lk, 'MULTIPLY', math_(nd, lk, 'POWER', maprange(nd, lk, cl.outputs['Fac'], 0.38, 0.78, 0, 1, 'LINEAR'), 1.8), band(0.20, 1.3))
    grain = maprange(nd, lk, noise_(90.0, 6, 0.6, d).outputs['Fac'], 0.35, 0.7, 0.55, 1.45, 'LINEAR')
    rid = noise_(6.0, 10, 0.62, wvec, 2.4)
    rr = math_(nd, lk, 'SUBTRACT', 1.0, math_(nd, lk, 'ABSOLUTE', math_(nd, lk, 'SUBTRACT', math_(nd, lk, 'MULTIPLY', rid.outputs['Fac'], 2.0), 1.0)))
    lane = math_(nd, lk, 'SUBTRACT', 1.0, math_(nd, lk, 'MULTIPLY', maprange(nd, lk, rr, 0.86, 0.98, 0, 0.9), band(0.10, 1.0)))
    mw = math_(nd, lk, 'MULTIPLY', math_(nd, lk, 'MULTIPLY', math_(nd, lk, 'ADD', glow, clouds), grain), lane)
    # dichte, winzige Sterne im Band
    vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 2400.0; lk.new(d, vo.inputs['Vector'])
    ds = math_(nd, lk, 'MULTIPLY', maprange(nd, lk, vo.outputs['Distance'], 0.013, 0.0, 0, 1), band(0.22, 1.2))
    mw = math_(nd, lk, 'ADD', mw, math_(nd, lk, 'MULTIPLY', ds, 0.8))
    mw = math_(nd, lk, 'MULTIPLY', mw, mw_gain)
    mwc = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mwc.inputs['Factor'].default_value = 1
    mwc.inputs['A'].default_value = (0.95, 0.88, 0.80, 1)
    cc = n_(nd, 'ShaderNodeCombineColor'); [lk.new(mw, cc.inputs[i]) for i in range(3)]; lk.new(cc.outputs[0], mwc.inputs['B'])
    col_total = add_col(col_total, mwc.outputs['Result'])
    # unter dem Horizont schwarz
    hm = maprange(nd, lk, z, -0.01, 0.01, 0, 1) if not space else maprange(nd, lk, z, -2, -1.5, 1, 1)
    fin = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); fin.inputs['Factor'].default_value = 1
    lk.new(col_total, fin.inputs['A']); hc = n_(nd, 'ShaderNodeCombineColor'); [lk.new(hm, hc.inputs[i]) for i in range(3)]
    lk.new(hc.outputs[0], fin.inputs['B'])
    lk.new(fin.outputs['Result'], bg.inputs['Color']); lk.new(bg.outputs[0], out.inputs[0])
    return None


def sun_lamp(az_deg, el_deg, strength=4.0, angle=0.53, color=(1, 0.97, 0.92)):
    s = bpy.data.lights.new('sun', 'SUN'); s.energy = strength; s.angle = math.radians(angle); s.color = color
    o = link_obj(bpy.data.objects.new('sun', s))
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))   # Richtung zur Sonne
    o.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    return o


# ---------------------------------------------------------------- Boden
def polar_grid(r0=0.4, r1=9000.0, nr=420, na=900, a0=-math.pi, a1=math.pi):
    rs = r0 * (r1 / r0) ** (np.arange(nr) / (nr - 1)); full = abs((a1 - a0) - 2 * math.pi) < 1e-6
    na_v = na if full else na + 1
    ang = a0 + (a1 - a0) * np.arange(na_v) / na
    X = (rs[:, None] * np.cos(ang)[None, :]); Y = (rs[:, None] * np.sin(ang)[None, :])
    verts = np.stack([X, Y, np.zeros_like(X)], -1).reshape(-1, 3)
    faces = []
    for i in range(nr - 1):
        for j in range(na):
            j2 = (j + 1) % na_v if full else j + 1
            a, b, c, d = i * na_v + j, (i + 1) * na_v + j, (i + 1) * na_v + j2, i * na_v + j2
            faces.append((a, d, c, b))
    centre = len(verts); verts = np.vstack([verts, [[0, 0, 0]]])
    for j in range(na if full else na):
        j2 = (j + 1) % na_v if full else j + 1
        faces.append((centre, j, j2))
    return verts, faces, rs


def h_dunes(x, y, seed=1):
    random.seed(seed); out = np.zeros_like(x)
    # Domain-Warp
    wx = np.array([noise.noise(Vector((a / 700, b / 700, seed))) for a, b in zip(x, y)])
    wy = np.array([noise.noise(Vector((a / 700 + 31, b / 700, seed))) for a, b in zip(x, y)])
    xx = x + wx * 160; yy = y + wy * 160
    for lam, amp, ang in ((420, 20, 0.35), (170, 6, 0.55)):
        c, s = math.cos(ang), math.sin(ang); t = (xx * c + yy * s) / lam
        ph = t - np.floor(t)
        saw = np.where(ph < 0.72, (ph / 0.72) ** 1.6, ((1 - ph) / 0.28) ** 0.9)   # flache Luv-, steile Leeseite
        out += amp * (saw - 0.45)
    return out


def h_hills(x, y, seed=2):
    out = np.zeros_like(x)
    for k, (sc, amp) in enumerate(((2600, 140), (900, 45), (260, 10), (70, 2.0))):
        out += amp * np.array([noise.noise(Vector((a / sc, b / sc, seed + k * 7.1))) for a, b in zip(x, y)])
    ridge = np.array([1 - abs(noise.noise(Vector((a / 1400, b / 1400, seed + 99)))) for a, b in zip(x, y)])
    return out + 60 * ridge ** 3


def ground(kind, seed=1, a0=-math.pi, a1=math.pi, cam_xy=(0, 0)):
    """Boden um den Ursprung; Kamera steht nahe (0,0). Rückgabe: Objekt, Bodenhöhe am Ursprung."""
    verts, faces, rs = polar_grid(a0=a0, a1=a1, na=700 if kind != 'sea' else 400)
    x, y = verts[:, 0], verts[:, 1]
    r = np.hypot(x, y)
    if kind == 'sea':
        h = np.zeros_like(x)
    else:
        hf = h_dunes if kind == 'dunes' else h_hills
        # Kamera auf einen Kamm stellen: höchsten Punkt in der Nähe suchen und das Gelände dorthin verschieben
        gx, gy = np.meshgrid(np.linspace(-260, 260, 27), np.linspace(-260, 260, 27))
        hh = hf(gx.ravel().astype(float), gy.ravel().astype(float), seed); k = int(np.argmax(hh))
        dx, dy = float(gx.ravel()[k]) - cam_xy[0], float(gy.ravel()[k]) - cam_xy[1]
        h = hf(x + dx, y + dy, seed) - hh[k] + 0.3
        fade = np.clip(1 - (r - 4000) / 5000, 0.15, 1)       # in der Ferne flacher (Horizont nahe z = 0)
        h = h * fade
    verts[:, 2] = h
    o = mesh_obj(kind, [tuple(v) for v in verts], faces, smooth=True)
    o.data.materials.append(ground_material(kind))
    return o


def tex_or(nd, lk, name, vec, colorspace='sRGB'):
    p = asset(name)
    if not p: return None
    t = n_(nd, 'ShaderNodeTexImage', image=bpy.data.images.load(str(p), check_existing=True))
    t.image.colorspace_settings.name = colorspace; lk.new(vec, t.inputs[0]); return t


def ground_material(kind):
    m = bpy.data.materials.new('g_' + kind); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord')
    if kind == 'sea':
        P = n_(nd, 'ShaderNodeBsdfPrincipled')
        P.inputs['Base Color'].default_value = (0.004, 0.018, 0.028, 1); P.inputs['Roughness'].default_value = 0.035
        P.inputs['IOR'].default_value = 1.333; P.inputs['Specular IOR Level'].default_value = 0.5
        # Wellen als Bump: mehrere Skalen, in der Ferne feiner (Objektkoordinaten)
        bump_prev = None
        for sc, st in ((0.08, 0.5), (0.35, 0.35), (1.6, 0.2)):
            nz = n_(nd, 'ShaderNodeTexWave'); nz.wave_type = 'BANDS'; nz.inputs['Scale'].default_value = sc
            nz.inputs['Distortion'].default_value = 9.0; nz.inputs['Detail'].default_value = 6; nz.inputs['Detail Scale'].default_value = 1.6
            lk.new(tc.outputs['Object'], nz.inputs['Vector'])
            bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = st; bp.inputs['Distance'].default_value = 0.1
            lk.new(nz.outputs['Fac'], bp.inputs['Height'])
            if bump_prev: lk.new(bump_prev, bp.inputs['Normal'])
            bump_prev = bp.outputs['Normal']
        lk.new(bump_prev, P.inputs['Normal']); lk.new(P.outputs[0], out.inputs['Surface'])
        return m
    base = 'aerial_sand' if kind == 'dunes' else 'aerial_grass_rock'
    mp = n_(nd, 'ShaderNodeMapping'); s = 1 / 18.0 if kind == 'dunes' else 1 / 40.0
    mp.inputs['Scale'].default_value = (s, s, s); lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.92
    td = tex_or(nd, lk, f'tex_{base}_Diffuse.jpg', mp.outputs[0])
    # Großflächige Farbvariation (gegen Kachel-Wiederholung)
    big = n_(nd, 'ShaderNodeTexNoise'); big.inputs['Scale'].default_value = 0.004; big.inputs['Detail'].default_value = 4
    lk.new(tc.outputs['Object'], big.inputs['Vector'])
    var = maprange(nd, lk, big.outputs['Fac'], 0.3, 0.7, 0.82, 1.12, 'LINEAR')
    tint = (0.78, 0.52, 0.30) if kind == 'dunes' else (0.30, 0.30, 0.20)
    if td:
        mul = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mul.inputs['Factor'].default_value = 0.35
        lk.new(td.outputs['Color'], mul.inputs['A']); mul.inputs['B'].default_value = (*tint, 1)
        col = mul.outputs['Result']
    else:
        col = None
    br = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); br.inputs['Factor'].default_value = 1
    if col: lk.new(col, br.inputs['A'])
    else: br.inputs['A'].default_value = (*tint, 1)
    vv = n_(nd, 'ShaderNodeCombineColor'); [lk.new(var, vv.inputs[i]) for i in range(3)]; lk.new(vv.outputs[0], br.inputs['B'])
    lk.new(br.outputs['Result'], P.inputs['Base Color'])
    # Mikro-Struktur: Sandrippel / Gestein
    if kind == 'dunes':
        wv = n_(nd, 'ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 1.6; wv.inputs['Distortion'].default_value = 4
        wv.inputs['Detail'].default_value = 3; lk.new(tc.outputs['Object'], wv.inputs['Vector'])
        hgt = wv.outputs['Fac']; st = 0.25
    else:
        tn = tex_or(nd, lk, f'tex_{base}_Displacement.png', mp.outputs[0], 'Non-Color')
        if tn is None: tn = tex_or(nd, lk, f'tex_{base}_Displacement.jpg', mp.outputs[0], 'Non-Color')
        if tn is None:
            tn = n_(nd, 'ShaderNodeTexNoise'); tn.inputs['Scale'].default_value = 0.3; tn.inputs['Detail'].default_value = 12
            lk.new(tc.outputs['Object'], tn.inputs['Vector']); hgt = tn.outputs['Fac']
        else: hgt = tn.outputs['Color']
        st = 0.6
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = st; bp.inputs['Distance'].default_value = 0.05
    lk.new(hgt, bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def ocean(size=220.0, res=12, time_frames=None):
    """Ozean-Modifier um die Kamera, darüber hinaus flache Wasserfläche mit gleichem Material."""
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0)); o = bpy.context.object; o.name = 'ocean'
    md = o.modifiers.new('ocean', 'OCEAN'); md.geometry_mode = 'GENERATE'; md.resolution = res; md.spatial_size = int(size)
    md.repeat_x = md.repeat_y = 1; md.wave_scale = 0.55; md.choppiness = 0.9; md.wind_velocity = 7.0; md.wave_alignment = 0.4
    md.wave_direction = math.radians(80); md.damping = 0.5; md.random_seed = 4
    if time_frames:
        f0, f1 = time_frames; md.time = 1.0; md.keyframe_insert('time', frame=f0); md.time = 1.0 + (f1 - f0) / FPS; md.keyframe_insert('time', frame=f1)
        for fc in o.animation_data.action.fcurves if o.animation_data.action and hasattr(o.animation_data.action, 'fcurves') else []:
            for k in fc.keyframe_points: k.interpolation = 'LINEAR'
    bpy.ops.object.shade_smooth()
    o.data.materials.append(ground_material('sea'))
    far = ground('sea', a0=-math.pi, a1=math.pi); far.location.z = -0.05
    # Loch im Fernwasser innerhalb des Ozean-Felds: einfach etwas tiefer → wird vom Ozean überdeckt
    return o


def rocks(n=7, seed=5, area=((-30, 30), (-60, -8)), size=(0.6, 3.0)):
    rng = random.Random(seed); mat = bpy.data.materials.new('rock'); nt, nd, lk = nodes(mat)
    out = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled'); tc = n_(nd, 'ShaderNodeTexCoord')
    mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.25, 0.25, 0.25); lk.new(tc.outputs['Object'], mp.inputs['Vector'])
    td = tex_or(nd, lk, 'tex_aerial_rocks_02_Diffuse.jpg', mp.outputs[0])
    if td: lk.new(td.outputs['Color'], P.inputs['Base Color'])
    else: P.inputs['Base Color'].default_value = (0.16, 0.13, 0.11, 1)
    P.inputs['Roughness'].default_value = 0.85; lk.new(P.outputs[0], out.inputs['Surface'])
    for i in range(n):
        x = rng.uniform(*area[0]); y = rng.uniform(*area[1]); s = rng.uniform(*size)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=6, radius=s, location=(x, y, -0.3 * s)); o = bpy.context.object
        o.scale = (rng.uniform(0.8, 1.5), rng.uniform(0.8, 1.3), rng.uniform(0.45, 0.8)); o.rotation_euler.z = rng.uniform(0, 6.28)
        tx = bpy.data.textures.new(f'rk{i}', 'VORONOI'); tx.noise_scale = s * 0.7
        dm = o.modifiers.new('d', 'DISPLACE'); dm.texture = tx; dm.strength = s * 0.35
        tx2 = bpy.data.textures.new(f'rk2{i}', 'CLOUDS'); tx2.noise_scale = s * 0.25; tx2.noise_depth = 4
        dm2 = o.modifiers.new('d2', 'DISPLACE'); dm2.texture = tx2; dm2.strength = s * 0.12
        bpy.ops.object.shade_smooth(); o.data.materials.append(mat)


# ---------------------------------------------------------------- Weltraum
def space_scene(shot, n):
    """Erde mit Ringen aus dem All: Tagkarte, Wolken, Nachtlichter, Atmosphären-Saum, Ringschatten auf der Erde."""
    sp = shot['space']
    world_night(strength=0.5, mw_tilt=sp.get('mw_tilt', 60), space=True, star_rot=sp.get('star_rot', (0, 0, 0)), star_gain=sp.get('star_gain', 0.6))
    E = 1.0   # Erdradius = 1 BU
    sun_lamp(sp.get('sun_az', 30), sp.get('sun_el', 10), strength=sp.get('sun', 5.0))
    # Erde
    bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=E); earth = bpy.context.object; bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new('earth'); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Roughness'].default_value = 0.6
    day = tex_or(nd, lk, 'earth_day_8k.jpg', tc.outputs['UV'])
    if day: lk.new(day.outputs['Color'], P.inputs['Base Color'])
    else: P.inputs['Base Color'].default_value = (0.05, 0.12, 0.3, 1)
    # Ozeane glänzen (dunkle, blaue Pixel)
    if day:
        sc_ = n_(nd, 'ShaderNodeSeparateColor'); lk.new(day.outputs['Color'], sc_.inputs[0])
        water = maprange(nd, lk, math_(nd, lk, 'SUBTRACT', sc_.outputs[2], sc_.outputs[0]), 0.02, 0.12, 0, 1)
        lk.new(maprange(nd, lk, water, 0, 1, 0.75, 0.32, 'LINEAR'), P.inputs['Roughness'])
    night = tex_or(nd, lk, 'earth_night_8k.jpg', tc.outputs['UV'])
    if night:
        # Nachtlichter nur auf der Nachtseite: N·L über Lichtpfad-Trick ⇒ Emission × (1 - Tageslicht) via Layer-Weight-Näherung
        lk.new(night.outputs['Color'], P.inputs['Emission Color'])
        geo = n_(nd, 'ShaderNodeNewGeometry'); dot = n_(nd, 'ShaderNodeVectorMath', operation='DOT_PRODUCT')
        lk.new(geo.outputs['Normal'], dot.inputs[0])
        az, el = math.radians(sp.get('sun_az', 30)), math.radians(sp.get('sun_el', 10))
        dot.inputs[1].default_value = (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
        nightm = maprange(nd, lk, dot.outputs['Value'], 0.05, -0.15, 0, 1)
        lk.new(math_(nd, lk, 'MULTIPLY', nightm, sp.get('city', 2.5)), P.inputs['Emission Strength'])
    lk.new(P.outputs[0], out.inputs['Surface']); earth.data.materials.append(m)
    earth.rotation_euler = tuple(math.radians(v) for v in sp.get('erot', (0, 0, 0)))
    # Wolken
    cl = asset('earth_clouds_8k.jpg')
    if cl:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=E * 1.004); co = bpy.context.object; bpy.ops.object.shade_smooth()
        co.rotation_euler = earth.rotation_euler
        cm = bpy.data.materials.new('clouds'); nt, nd, lk = nodes(cm); out = n_(nd, 'ShaderNodeOutputMaterial'); tc = n_(nd, 'ShaderNodeTexCoord')
        t = n_(nd, 'ShaderNodeTexImage', image=bpy.data.images.load(str(cl))); lk.new(tc.outputs['UV'], t.inputs[0])
        a = maprange(nd, lk, t.outputs['Color'], 0.08, 0.9, 0, 0.97, 'LINEAR')
        dif = n_(nd, 'ShaderNodeBsdfDiffuse'); dif.inputs['Color'].default_value = (0.95, 0.95, 0.95, 1)
        tp = n_(nd, 'ShaderNodeBsdfTransparent'); mx = n_(nd, 'ShaderNodeMixShader')
        lk.new(a, mx.inputs[0]); lk.new(tp.outputs[0], mx.inputs[1]); lk.new(dif.outputs[0], mx.inputs[2]); lk.new(mx.outputs[0], out.inputs['Surface'])
        co.data.materials.append(cm)
    # Atmosphäre: Volumen-Schale (Rayleigh-Blau), dünn
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=E * 1.025); at = bpy.context.object; bpy.ops.object.shade_smooth()
    am = bpy.data.materials.new('atmo'); nt, nd, lk = nodes(am); out = n_(nd, 'ShaderNodeOutputMaterial')
    geo = n_(nd, 'ShaderNodeNewGeometry'); ln = n_(nd, 'ShaderNodeVectorMath', operation='LENGTH'); lk.new(geo.outputs['Position'], ln.inputs[0])
    dens = maprange(nd, lk, ln.outputs['Value'], E * 1.0, E * 1.025, 1.0, 0.0, 'LINEAR')
    dens = math_(nd, lk, 'POWER', dens, 3.0); dens = math_(nd, lk, 'MULTIPLY', dens, sp.get('atmo', 28.0))
    vs = n_(nd, 'ShaderNodeVolumeScatter'); vs.inputs['Color'].default_value = (0.25, 0.5, 1.0, 1); vs.inputs['Anisotropy'].default_value = 0.2
    lk.new(dens, vs.inputs['Density']); lk.new(vs.outputs[0], out.inputs['Volume']); at.data.materials.append(am)
    # Ringe (Äquatorebene der Erde)
    o = link_obj(bpy.data.objects.new('rings', ring_mesh(1024))); o.scale = (1 / R,) * 3
    o.rotation_euler = earth.rotation_euler; o.data.materials.append(ring_material(None, sp.get('ring_op', 0.9), additive=False))
    # Ring-Material im All: kein Horizont-Dunst → Dunst-Knoten neutralisieren
    for nd_ in o.data.materials[0].node_tree.nodes:
        if nd_.bl_idname == 'ShaderNodeMapRange' and abs(nd_.inputs['From Max'].default_value - 0.22) < 1e-6:
            nd_.inputs['To Min'].default_value = 1.0
    return earth


# ---------------------------------------------------------------- Kamera
def camera_anim(cam, n):
    c = bpy.data.cameras.new('cam'); c.lens = cam.get('lens', 18); c.clip_start = cam.get('clip_start', 0.05); c.clip_end = cam.get('clip_end', 60000)
    c.sensor_fit = 'AUTO'; c.sensor_width = 36.0
    co = link_obj(bpy.data.objects.new('cam', c)); bpy.context.scene.camera = co
    tgt = link_obj(bpy.data.objects.new('tgt', None))
    tr = co.constraints.new('TRACK_TO'); tr.target = tgt; tr.track_axis = 'TRACK_NEGATIVE_Z'; tr.up_axis = 'UP_Y'
    co.location = cam['pos']; tgt.location = cam['look']
    co.keyframe_insert('location', frame=1); tgt.keyframe_insert('location', frame=1); c.keyframe_insert('lens', frame=1)
    co.location = cam.get('pos2', cam['pos']); tgt.location = cam.get('look2', cam['look']); c.lens = cam.get('lens2', c.lens)
    co.keyframe_insert('location', frame=n); tgt.keyframe_insert('location', frame=n); c.keyframe_insert('lens', frame=n)
    if cam.get('roll'):
        co.constraints.new('TRANSFORM')  # Platzhalter (Rolle nicht genutzt)
    return co


# ---------------------------------------------------------------- Aufbau eines Shots
def build(case, shot):
    sc = reset(); n = max(2, round(shot.get('dur', 4.0) * FPS) + 1)
    sc.frame_start, sc.frame_end = 1, n
    if 'space' in shot:
        space_scene(shot, n)
    else:
        wd = shot.get('world', {})
        if wd.get('night'):
            env = None; world_night(wd.get('strength', 1.0), mw_tilt=wd.get('mw_tilt', 35), mw_ab=wd.get('mw_ab'), star_rot=wd.get('star_rot', (0, 0, 0)), star_gain=wd.get('star_gain', 1.0))
            sun_lamp(wd.get('sun_az', 90), wd.get('sun_el', -20), strength=wd.get('sun', 4.0))
        elif wd.get('sky'):
            env = world_sky(wd.get('sun_az', 0), wd.get('sun_el', 3), wd.get('strength', 0.1), wd.get('aerosol', 1.0), wd.get('air', 1.0), wd.get('ozone', 1.0))
        else:
            env = world_hdri(wd['hdri'], wd.get('sun_az'), wd.get('strength', 1.0), wd.get('rot', 0))
            if env: env.update({k: wd[k] for k in ('cl_a', 'cl_b') if k in wd})
        earth_rig(shot.get('lat', 45), env, rings=shot.get('rings', True), op_scale=shot.get('ring_op', 0.8), glow=shot.get('ring_glow', 0.0), gain=shot.get('ring_gain', 1.0))
        g = shot.get('ground', 'dunes')
        if g == 'sea': ocean(time_frames=(1, n))
        else:
            ground(g, shot.get('seed', 1), cam_xy=tuple(shot['cam']['pos'][:2]))
            if shot.get('rocks'): rocks(**shot['rocks'])
    camera_anim(shot['cam'], n)
    return n


def render_setup(pct, spp, shot):
    sc = bpy.context.scene; r = sc.render
    if os.environ.get('WI_BORDER'):   # x0,y0,x1,y1 (0..1) – Ausschnitt zum Prüfen
        b = [float(v) for v in os.environ['WI_BORDER'].split(',')]
        r.use_border = True; r.use_crop_to_border = True; r.border_min_x, r.border_min_y, r.border_max_x, r.border_max_y = b
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    cy = sc.cycles; cy.samples = spp; cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'; cy.device = 'CPU'
    cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
    cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transparent_max_bounces = 16; cy.volume_bounces = 1
    cy.sample_clamp_indirect = 12.0
    try: cy.use_light_tree = True
    except Exception: pass
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = shot.get('look', 'AgX - Medium High Contrast')
    sc.view_settings.exposure = shot.get('exposure', 0.0)
    r.image_settings.file_format = 'PNG'; r.image_settings.color_depth = '8'


def render_shot(case, shot, out, f0, f1, pct, spp):
    n = build(case, shot); render_setup(pct, spp, shot); sc = bpy.context.scene
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in range(f0, min(f1, n) + 1):
        sc.frame_set(f); sc.render.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames', help='Einzelbilder, z. B. 1,60')
    a = ap.parse_args()
    case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    if shot.get('hdri_sheet'):   # Übersicht aller HDRIs (Panoramen, tonemapped) zum Aussuchen
        out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
        for p in sorted(ASSETS.glob('hdri_*_4k.hdr')) + sorted(ASSETS.glob('*.exr')):
            img = bpy.data.images.load(str(p)); img.scale(1024, 512)
            px = np.empty(1024 * 512 * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(-1, 4)
            m = np.percentile(px[:, :3], 99.0) + 1e-6; v = px[:, :3] / m; v = (v / (1 + v)) ** (1 / 2.2) * 1.6
            o = bpy.data.images.new(p.stem, 1024, 512); o.pixels.foreach_set(np.concatenate([np.clip(v, 0, 1), np.ones((len(v), 1))], 1).astype(np.float32).ravel())
            o.filepath_raw = str(out / (p.stem + '.png')); o.file_format = 'PNG'; o.save(); print('sheet', p.stem)
        return
    if a.frames:
        n = build(case, shot); render_setup(a.pct, a.spp, shot); sc = bpy.context.scene
        out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
        for f in [int(x) for x in a.frames.split(',')]:
            f = min(f, n); sc.frame_set(f); sc.render.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)
        return
    if not a.range and case.get('preview_frames'):   # Lookdev: nur einzelne Bilder (−1 = letztes)
        n = build(case, shot); render_setup(a.pct, a.spp, shot); sc = bpy.context.scene
        out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
        for f in case['preview_frames']:
            f = n if f < 0 else min(f, n); sc.frame_set(f); sc.render.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)
        return
    f0, f1 = (map(int, a.range.split('-')) if a.range else (1, 99999))
    render_shot(case, shot, Path(a.out) / a.shot, f0, f1, a.pct, a.spp)


if __name__ == '__main__':
    main()
