"""KINETIC – Hyperrealismus-Bausteine (Lukas 15.12.: „hyperrealistisch, mit Schattenfall, mit Texturen").
Echte gescannte CC0-Assets von Poly Haven (Modelle, HDRIs, PBR-Texturen) statt Primitiven, HDRI-Licht + Sonne mit weichen Schatten,
Volumen-Dunst/Lichtstrahlen, Tiefenschärfe, hohe Samples. Assets lädt tools/fetch_polyhaven.py (Liste im Case: "assets").
Ordner: Umgebungsvariable KINETIC_PH (Standard ./ph)."""
import math
import os
import random
from pathlib import Path

import bpy
from mathutils import Vector

PH = Path(os.environ.get('KINETIC_PH', 'ph'))


def nodes(m):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def hdri_world(i, strength=1.0, rot_z=0.0, bg_strength=None):
    w = bpy.data.worlds.new('hdri'); bpy.context.scene.world = w; nt, nd, lk = nodes(w)
    out = nd.new('ShaderNodeOutputWorld'); env = nd.new('ShaderNodeTexEnvironment')
    p = PH / 'hdri' / f'{i}.hdr'
    if p.exists(): env.image = bpy.data.images.load(str(p))
    tc = nd.new('ShaderNodeTexCoord'); mp = nd.new('ShaderNodeMapping'); mp.inputs['Rotation'].default_value[2] = rot_z
    lk.new(tc.outputs['Generated'], mp.inputs['Vector']); lk.new(mp.outputs['Vector'], env.inputs['Vector'])
    bg = nd.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = strength; lk.new(env.outputs['Color'], bg.inputs['Color'])
    if bg_strength is None:
        lk.new(bg.outputs[0], out.inputs['Surface'])
    else:   # Kamera sieht HDRI anders hell als das Licht
        bg2 = nd.new('ShaderNodeBackground'); bg2.inputs['Strength'].default_value = bg_strength; lk.new(env.outputs['Color'], bg2.inputs['Color'])
        lp = nd.new('ShaderNodeLightPath'); mx = nd.new('ShaderNodeMixShader')
        lk.new(lp.outputs['Is Camera Ray'], mx.inputs[0]); lk.new(bg.outputs[0], mx.inputs[1]); lk.new(bg2.outputs[0], mx.inputs[2]); lk.new(mx.outputs[0], out.inputs['Surface'])
    return w


def sun(elev=35, azim=-30, energy=4.0, angle=1.2, col=(1.0, 0.95, 0.88)):
    d = bpy.data.lights.new('sun', 'SUN'); d.energy = energy; d.angle = math.radians(angle); d.color = col
    o = bpy.data.objects.new('sun', d); bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = (math.radians(90 - elev), 0, math.radians(azim)); return o


def pbr(i, scale=1.0, disp=0.0, tint=None, name=None):
    """PBR-Material aus tex/<id>/ (diff, nor, rough, disp); disp>0 = echte Verschiebung (Adaptive Subdivision/Displacement)"""
    d = PH / 'tex' / i
    m = bpy.data.materials.new(name or i); nt, nd, lk = nodes(m)
    out = nd.new('ShaderNodeOutputMaterial'); P = nd.new('ShaderNodeBsdfPrincipled')
    tc = nd.new('ShaderNodeTexCoord'); mp = nd.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale, scale, scale)
    lk.new(tc.outputs['UV'], mp.inputs['Vector'])

    def img(fn, non_color=False):
        t = nd.new('ShaderNodeTexImage'); p = d / fn
        if p.exists():
            t.image = bpy.data.images.load(str(p), check_existing=True)
            if non_color: t.image.colorspace_settings.name = 'Non-Color'
        lk.new(mp.outputs['Vector'], t.inputs['Vector']); return t
    df = img('diff.jpg')
    if tint:
        mx = nd.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1.0
        mx.inputs['B'].default_value = (*tint, 1); lk.new(df.outputs['Color'], mx.inputs['A']); lk.new(mx.outputs['Result'], P.inputs['Base Color'])
    else:
        lk.new(df.outputs['Color'], P.inputs['Base Color'])
    if (d / 'rough.jpg').exists(): lk.new(img('rough.jpg', True).outputs['Color'], P.inputs['Roughness'])
    if (d / 'nor.jpg').exists():
        nm = nd.new('ShaderNodeNormalMap'); lk.new(img('nor.jpg', True).outputs['Color'], nm.inputs['Color']); lk.new(nm.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    if disp and (d / 'disp.jpg').exists():
        dn = nd.new('ShaderNodeDisplacement'); dn.inputs['Scale'].default_value = disp; dn.inputs['Midlevel'].default_value = 0.5
        lk.new(img('disp.jpg', True).outputs['Color'], dn.inputs['Height']); lk.new(dn.outputs[0], out.inputs['Displacement'])
        if hasattr(m, 'displacement_method'): m.displacement_method = 'BOTH'
        elif hasattr(m.cycles, 'displacement_method'): m.cycles.displacement_method = 'BOTH'
    return m


def ground(tex_id, size=40, res=300, scale=8.0, disp=0.25, loc=(0, 0, 0), noise_h=0.0):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=res, y_subdivisions=res, size=size, location=loc); g = bpy.context.object; g.name = 'ground'
    if noise_h:
        from mathutils import noise
        for v in g.data.vertices: v.co.z += noise.noise(Vector((v.co.x / 6, v.co.y / 6, 3))) * noise_h
    g.data.materials.append(pbr(tex_id, scale, disp))
    for p in g.data.polygons: p.use_smooth = True
    return g


_LOADED = {}


def model(i):
    """Collection mit allen Objekten des Poly-Haven-.blend (einmal laden, dann instanziieren)"""
    if i in _LOADED: return _LOADED[i]
    p = PH / 'model' / i / f'{i}.blend'
    coll = bpy.data.collections.new('ph_' + i)
    if p.exists():
        with bpy.data.libraries.load(str(p), link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is None or o.type not in ('MESH', 'EMPTY', 'CURVE'): continue
            coll.objects.link(o)
        # Modell auf Boden setzen und zentrieren
        mins = [min((o.matrix_world @ Vector(c)).z for c in o.bound_box) for o in coll.objects if o.type == 'MESH']
        if mins:
            z0 = min(mins)
            for o in coll.objects:
                if o.parent is None: o.location.z -= z0
    else:
        print('FEHLT Modell', i)
    _LOADED[i] = coll; return coll


def place(i, loc, rot_z=0.0, s=1.0, name=None):
    coll = model(i)
    o = bpy.data.objects.new(name or i, None); o.instance_type = 'COLLECTION'; o.instance_collection = coll
    bpy.context.scene.collection.objects.link(o); o.location = loc; o.rotation_euler.z = rot_z; o.scale = (s, s, s); return o


def scatter(i, n, area, avoid=None, s=(0.7, 1.3), seed=1, z=0.0, ground_obj=None):
    rr = random.Random(seed); out = []; k = 0; tries = 0
    while k < n and tries < n * 20:
        tries += 1
        x = rr.uniform(area[0], area[1]); y = rr.uniform(area[2], area[3])
        if avoid and avoid(x, y): continue
        zz = z
        if ground_obj is not None:
            ok, loc, *_ = ground_obj.ray_cast(Vector((x, y, 100)) - ground_obj.location, Vector((0, 0, -1)))
            if ok: zz = loc.z + ground_obj.location.z
        out.append(place(i, (x, y, zz), rr.uniform(0, 6.28), rr.uniform(*s))); k += 1
    return out


def haze(center=(0, 0, 4), size=(40, 40, 12), density=0.012, col=(0.9, 0.95, 1.0), aniso=0.6):
    m = bpy.data.materials.new('haze'); nt, nd, lk = nodes(m); out = nd.new('ShaderNodeOutputMaterial')
    v = nd.new('ShaderNodeVolumePrincipled'); v.inputs['Density'].default_value = density; v.inputs['Anisotropy'].default_value = aniso
    v.inputs['Color'].default_value = (*col, 1); lk.new(v.outputs[0], out.inputs['Volume'])
    bpy.ops.mesh.primitive_cube_add(size=1, location=center); b = bpy.context.object; b.name = 'haze'; b.scale = size; b.data.materials.append(m)
    return b


def camera(keys, n, lens=35, fstop=2.8, focus=None, sensor=36):
    from trains import cam_at
    sc = bpy.context.scene
    cd = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
    cd.lens = lens; cd.clip_start = 0.01; cd.clip_end = 3000; cd.sensor_width = sensor
    if fstop:
        cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1); pos, look = cam_at(keys, u)
        cam.location = pos; cam.rotation_euler = (look - pos).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
        if fstop:
            cd.dof.focus_distance = (focus(u) if focus else (look - pos).length); cd.dof.keyframe_insert('focus_distance', frame=f)
    return cam


def render_real(pct, spp):
    sc = bpy.context.scene; r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1080, 1920; r.resolution_percentage = pct
    cy = sc.cycles; cy.samples = spp; cy.use_denoising = True; cy.device = 'CPU'; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.015
    cy.max_bounces = 12; cy.diffuse_bounces = 4; cy.glossy_bounces = 4; cy.transmission_bounces = 8; cy.transparent_max_bounces = 32
    cy.volume_bounces = 1; cy.sample_clamp_indirect = 10.0
    if hasattr(cy, 'feature_set'): cy.feature_set = 'EXPERIMENTAL'   # Adaptive Subdivision für echte Displacement
    r.use_motion_blur = True; r.motion_blur_shutter = 0.5
    try:
        sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    r.image_settings.file_format = 'PNG'; r.image_settings.color_depth = '8'
