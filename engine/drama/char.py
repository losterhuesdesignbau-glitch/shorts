"""DRAMA – stilisierte 3D-Figuren im Animationsfilm-Look (große Augen, weiche Formen, SSS-Haut). Blender/Cycles.

build(look) → dict mit Teilen + Steuer-Funktionen (Ausdruck, Blick, Kopf, Mund).
Figur steht im Ursprung, Blick nach −Y. Maße in Metern.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, Matrix


# ---------------------------------------------------------------- Helfer
def link(o):
    bpy.context.collection.objects.link(o); return o


def nodes(mat):
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear(); return nt, nt.nodes, nt.links


def n_(nd, t, **kw):
    x = nd.new(t)
    for k, v in kw.items(): setattr(x, k, v)
    return x


def smooth(o, levels=2, render=None):
    m = o.modifiers.new('sub', 'SUBSURF'); m.levels = levels; m.render_levels = render or levels
    for p in o.data.polygons: p.use_smooth = True
    return o


def mesh_from_bm(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); return link(bpy.data.objects.new(name, me))


def uv_sphere(name, seg=48, rings=24):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    return bm


def gauss(p, c, s):
    d = (p - c).length
    return math.exp(-(d * d) / (2 * s * s))


# ---------------------------------------------------------------- Materialien
def skin_mat(name, col, blush=(0.9, 0.35, 0.35), rough=0.42):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m)
    out = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled')
    P.inputs['Roughness'].default_value = rough; P.inputs['Subsurface Weight'].default_value = 0.35
    P.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2); P.inputs['Subsurface Scale'].default_value = 0.012
    P.inputs['Coat Weight'].default_value = 0.08; P.inputs['Coat Roughness'].default_value = 0.35
    # Wangenröte über Objektkoordinaten (Kopf-Lokalraum: Wangen bei x≈±0.05, y<0, z≈-0.02)
    tc = n_(nd, 'ShaderNodeTexCoord'); col_node = n_(nd, 'ShaderNodeMix', data_type='RGBA')
    col_node.inputs['A'].default_value = (*col, 1); col_node.inputs['B'].default_value = (*[c * b for c, b in zip(col, (1.0, 0.72, 0.72))], 1)
    sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sep.inputs[0])
    ax = n_(nd, 'ShaderNodeMath', operation='ABSOLUTE'); lk.new(sep.outputs[0], ax.inputs[0])
    dx = n_(nd, 'ShaderNodeMath', operation='SUBTRACT'); lk.new(ax.outputs[0], dx.inputs[0]); dx.inputs[1].default_value = 0.052
    dz = n_(nd, 'ShaderNodeMath', operation='ADD'); lk.new(sep.outputs[2], dz.inputs[0]); dz.inputs[1].default_value = 0.025
    cb = n_(nd, 'ShaderNodeCombineXYZ'); lk.new(dx.outputs[0], cb.inputs[0]); lk.new(dz.outputs[0], cb.inputs[1])
    ln = n_(nd, 'ShaderNodeVectorMath', operation='LENGTH'); lk.new(cb.outputs[0], ln.inputs[0])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.interpolation_type = 'SMOOTHSTEP'; lk.new(ln.outputs['Value'], mr.inputs['Value'])
    mr.inputs['From Min'].default_value = 0.04; mr.inputs['From Max'].default_value = 0.0; mr.inputs['To Max'].default_value = 0.8
    front = n_(nd, 'ShaderNodeMapRange'); lk.new(sep.outputs[1], front.inputs['Value'])
    front.inputs['From Min'].default_value = -0.04; front.inputs['From Max'].default_value = -0.08
    fm = n_(nd, 'ShaderNodeMath', operation='MULTIPLY'); lk.new(mr.outputs[0], fm.inputs[0]); lk.new(front.outputs[0], fm.inputs[1])
    lk.new(fm.outputs[0], col_node.inputs['Factor'])
    lk.new(col_node.outputs['Result'], P.inputs['Base Color'])
    # feine Hautstruktur
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 900; nz.inputs['Detail'].default_value = 4
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.04; bp.inputs['Distance'].default_value = 0.0005
    lk.new(nz.outputs['Fac'], bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def simple_mat(name, col, rough=0.5, sheen=0.0, coat=0.0, sss=0.0, metal=0.0, aniso=0.0):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m)
    out = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled')
    P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = rough
    P.inputs['Sheen Weight'].default_value = sheen; P.inputs['Coat Weight'].default_value = coat
    P.inputs['Subsurface Weight'].default_value = sss; P.inputs['Metallic'].default_value = metal
    P.inputs['Anisotropic'].default_value = aniso
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def cloth_mat(name, col, rough=0.8, pattern=None):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m)
    out = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled')
    P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = rough
    P.inputs['Sheen Weight'].default_value = 0.6; P.inputs['Sheen Roughness'].default_value = 0.4
    tc = n_(nd, 'ShaderNodeTexCoord'); wv = n_(nd, 'ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 220
    wv.inputs['Distortion'].default_value = 0.5; lk.new(tc.outputs['Object'], wv.inputs['Vector'])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.08; lk.new(wv.outputs['Fac'], bp.inputs['Height'])
    lk.new(bp.outputs['Normal'], P.inputs['Normal']); lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def hair_mat(name, col):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m)
    out = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled')
    P.inputs['Roughness'].default_value = 0.32; P.inputs['Anisotropic'].default_value = 0.85
    P.inputs['Coat Weight'].default_value = 0.25; P.inputs['Coat Roughness'].default_value = 0.25
    P.inputs['Sheen Weight'].default_value = 0.3
    # Strähnen: gestreckte Noise entlang der Lock-Länge (UV.x = entlang, UV.y = um den Lock)
    tc = n_(nd, 'ShaderNodeTexCoord'); mp = n_(nd, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (4, 90, 1)
    lk.new(tc.outputs['UV'], mp.inputs['Vector'])
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3; nz.inputs['Detail'].default_value = 6
    lk.new(mp.outputs[0], nz.inputs['Vector'])
    ramp = n_(nd, 'ShaderNodeValToRGB'); lk.new(nz.outputs['Fac'], ramp.inputs[0])
    ramp.color_ramp.elements[0].position = 0.3; ramp.color_ramp.elements[0].color = (*[c * 0.55 for c in col], 1)
    ramp.color_ramp.elements[1].position = 0.75; ramp.color_ramp.elements[1].color = (*[min(1, c * 1.35) for c in col], 1)
    lk.new(ramp.outputs[0], P.inputs['Base Color'])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.35; lk.new(nz.outputs['Fac'], bp.inputs['Height'])
    lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    tg = n_(nd, 'ShaderNodeTangent'); tg.direction_type = 'UV_MAP'; lk.new(tg.outputs[0], P.inputs['Tangent'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


def eye_mat(name, iris_col):
    """Augapfel lokal: Blick nach −Y. Iris mit radialen Fasern, Limbusring, Pupille, Klarlack-Hornhaut."""
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m)
    out = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled')
    P.inputs['Roughness'].default_value = 0.3; P.inputs['Coat Weight'].default_value = 1.0; P.inputs['Coat Roughness'].default_value = 0.02
    P.inputs['Coat IOR'].default_value = 1.38; P.inputs['Subsurface Weight'].default_value = 0.1
    tc = n_(nd, 'ShaderNodeTexCoord'); sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sep.inputs[0])
    cb = n_(nd, 'ShaderNodeCombineXYZ'); lk.new(sep.outputs[0], cb.inputs[0]); lk.new(sep.outputs[2], cb.inputs[1])
    r = n_(nd, 'ShaderNodeVectorMath', operation='LENGTH'); lk.new(cb.outputs[0], r.inputs[0])
    front = n_(nd, 'ShaderNodeMath', operation='LESS_THAN'); lk.new(sep.outputs[1], front.inputs[0]); front.inputs[1].default_value = 0.0
    # Winkel für Fasern
    at = n_(nd, 'ShaderNodeMath', operation='ARCTAN2'); lk.new(sep.outputs[2], at.inputs[0]); lk.new(sep.outputs[0], at.inputs[1])
    fib = n_(nd, 'ShaderNodeTexNoise'); fib.inputs['Scale'].default_value = 6; fib.inputs['Detail'].default_value = 8
    fv = n_(nd, 'ShaderNodeCombineXYZ'); mul = n_(nd, 'ShaderNodeMath', operation='MULTIPLY'); lk.new(at.outputs[0], mul.inputs[0]); mul.inputs[1].default_value = 6.0
    lk.new(mul.outputs[0], fv.inputs[0]); rr = n_(nd, 'ShaderNodeMath', operation='MULTIPLY'); lk.new(r.outputs['Value'], rr.inputs[0]); rr.inputs[1].default_value = 3.0
    lk.new(rr.outputs[0], fv.inputs[1]); lk.new(fv.outputs[0], fib.inputs['Vector'])
    ramp = n_(nd, 'ShaderNodeValToRGB'); lk.new(r.outputs['Value'], ramp.inputs[0]); cr = ramp.color_ramp
    # r in Augenradius-Einheiten (Objekt hat Radius 1)
    cr.elements[0].position = 0.0; cr.elements[0].color = (0.005, 0.005, 0.006, 1)
    cr.elements[1].position = 0.24; cr.elements[1].color = (0.005, 0.005, 0.006, 1)
    for pos, c in ((0.27, [x * 0.5 for x in iris_col]), (0.42, [min(1, x * 1.25) for x in iris_col]), (0.53, iris_col),
                   (0.575, [x * 0.25 for x in iris_col]), (0.60, (0.92, 0.89, 0.87)), (1.0, (0.95, 0.92, 0.9))):
        e = cr.elements.new(pos); e.color = (*c, 1)
    mixf = n_(nd, 'ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY')
    fm = n_(nd, 'ShaderNodeMapRange'); lk.new(fib.outputs['Fac'], fm.inputs['Value']); fm.inputs['To Min'].default_value = 0.55; fm.inputs['To Max'].default_value = 1.45
    irisband = n_(nd, 'ShaderNodeMapRange'); lk.new(r.outputs['Value'], irisband.inputs['Value'])
    irisband.inputs['From Min'].default_value = 0.6; irisband.inputs['From Max'].default_value = 0.55
    ff = n_(nd, 'ShaderNodeMath', operation='MULTIPLY'); lk.new(irisband.outputs[0], ff.inputs[0]); lk.new(front.outputs[0], ff.inputs[1])
    lk.new(ff.outputs[0], mixf.inputs['Factor']); lk.new(ramp.outputs[0], mixf.inputs['A'])
    fc = n_(nd, 'ShaderNodeCombineColor'); [lk.new(fm.outputs[0], fc.inputs[i]) for i in range(3)]; lk.new(fc.outputs[0], mixf.inputs['B'])
    # Rückseite weiß
    back = n_(nd, 'ShaderNodeMix', data_type='RGBA'); lk.new(front.outputs[0], back.inputs['Factor'])
    back.inputs['A'].default_value = (0.95, 0.92, 0.9, 1); lk.new(mixf.outputs['Result'], back.inputs['B'])
    lk.new(back.outputs['Result'], P.inputs['Base Color'])
    lk.new(P.outputs[0], out.inputs['Surface'])
    return m


# ---------------------------------------------------------------- Kopf
def head_mesh(L):
    """Verformte Kugel: Schädel, schmales Kinn, Wangen, Nase, Augenhöhlen. Ergebnis in Metern, Kopfmitte = Ursprung."""
    bm = uv_sphere('head', 64, 40)
    sx, sy, sz = L.get('head_scale', (0.094, 0.104, 0.122))
    jaw = L.get('jaw', 0.30); chin = L.get('chin', 0.12); male = L.get('male', False)
    for v in bm.verts:
        p = v.co.copy(); x, y, z = p
        # Kiefer verjüngen (unten schmaler), Kinn nach vorn
        if z < 0:
            z *= 0.86
            t = (-z) ** 1.6
            x *= 1 - jaw * t
            y *= 1 - 0.18 * t
            if y < 0: y -= chin * t * max(0.0, -y)
        # Hinterkopf voller
        if y > 0 and z > -0.2: y *= 1.06
        # Wangen
        for sxn in (-1, 1):
            c = Vector((0.62 * sxn, -0.72, -0.18)); g = gauss(Vector((x, y, z)), c, 0.28)
            x += 0.05 * sxn * g; y -= 0.03 * g
        # Augenhöhlen
        for sxn in (-1, 1):
            c = Vector((0.42 * sxn, -0.9, 0.12)); g = gauss(Vector((x, y, z)), c, 0.2)
            y += 0.07 * g
        # Brauenbogen
        g = gauss(Vector((x, y, z)), Vector((0, -0.95, 0.32)), 0.35); y -= 0.03 * g
        # Nase
        g = gauss(Vector((x, y, z)), Vector((0, -1.0, -0.15)), 0.12 if not male else 0.14); y -= (0.32 if not male else 0.38) * g
        g = gauss(Vector((x, y, z)), Vector((0, -0.98, 0.0)), 0.09); y -= 0.08 * g          # Nasenrücken
        for sxn in (-1, 1):                                                                    # Nasenflügel
            g = gauss(Vector((x, y, z)), Vector((0.13 * sxn, -0.95, -0.2)), 0.07); y -= 0.1 * g
        # Mundpartie leicht vor
        g = gauss(Vector((x, y, z)), Vector((0, -0.95, -0.42)), 0.25); y -= 0.05 * g
        v.co = Vector((x * sx, y * sy, z * sz))
    o = mesh_from_bm('head', bm); smooth(o, 1, 2)
    return o


def eye(name, r, iris):
    bm = uv_sphere(name, 48, 32); o = mesh_from_bm(name, bm); o.scale = (r, r, r)
    for p in o.data.polygons: p.use_smooth = True
    o.data.materials.append(eye_mat(name + '_m', iris)); return o


def lid(name, r, mat, upper=True):
    """Augenlid: Kugelschale (r·1.08), nur oberer bzw. unterer Teil; Drehung um X öffnet/schließt."""
    bm = uv_sphere(name, 48, 32)
    cut = 0.05 if upper else -0.55
    kill = [v for v in bm.verts if (v.co.z < cut if upper else v.co.z > cut)]
    bmesh.ops.delete(bm, geom=kill, context='VERTS')
    for v in bm.verts: v.co *= r * 1.09
    o = mesh_from_bm(name, bm)
    sol = o.modifiers.new('s', 'SOLIDIFY'); sol.thickness = r * 0.09
    smooth(o, 1, 2); o.data.materials.append(mat)
    return o


def tube_curve(name, pts, radius, mat, taper=None, res=12, cyclic=False, radii=None):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = radius; cu.bevel_resolution = 4
    cu.resolution_u = res; cu.use_fill_caps = True
    sp = cu.splines.new('BEZIER'); sp.bezier_points.add(len(pts) - 1)
    for i, (bp, p) in enumerate(zip(sp.bezier_points, pts)):
        bp.co = p; bp.handle_left_type = bp.handle_right_type = 'AUTO'
        if radii: bp.radius = radii[i]
    sp.use_cyclic_u = cyclic
    if taper is not None: cu.taper_object = taper
    o = link(bpy.data.objects.new(name, cu)); o.data.materials.append(mat); return o


def lock(name, pts, width, thick, mat, radii=None, twist=0.0):
    """Haarsträhne: flaches, zugespitztes Band (Kurve mit elliptischem Profil)."""
    prof = bpy.data.curves.new(name + '_p', 'CURVE'); prof.dimensions = '2D'
    sp = prof.splines.new('BEZIER'); sp.bezier_points.add(3)
    for bp, (x, y) in zip(sp.bezier_points, ((width, 0), (0, thick), (-width, 0), (0, -thick))):
        bp.co = (x, y, 0); bp.handle_left_type = bp.handle_right_type = 'AUTO'
    sp.use_cyclic_u = True
    po = link(bpy.data.objects.new(name + '_p', prof)); po.hide_render = True; po.hide_viewport = True
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_mode = 'OBJECT'; cu.bevel_object = po
    cu.resolution_u = 10; cu.use_fill_caps = True; cu.use_map_taper = False; cu.twist_mode = 'MINIMUM'
    s2 = cu.splines.new('BEZIER'); s2.bezier_points.add(len(pts) - 1)
    for i, (bp, p) in enumerate(zip(s2.bezier_points, pts)):
        bp.co = p; bp.handle_left_type = bp.handle_right_type = 'AUTO'
        bp.radius = radii[i] if radii else 1.0 - 0.9 * (i / (len(pts) - 1)) ** 2
        bp.tilt = twist * i / max(1, len(pts) - 1)
    o = link(bpy.data.objects.new(name, cu)); o.data.materials.append(mat)
    return o


def surface_point(head, d):
    """Punkt auf der Kopfoberfläche in Richtung d (lokal) – Strahl aus der Mitte (vor Subdivision, reicht)."""
    ok, loc, nrm, idx = head.ray_cast(Vector((0, 0, 0)), Vector(d).normalized(), distance=1.0)
    return (loc, nrm) if ok else (Vector(d).normalized() * 0.1, Vector(d).normalized())


# ---------------------------------------------------------------- Figur
def build(L, name='char'):
    """L: skin, hair, hair_style, eyes, male, outfit, height."""
    rnd = random.Random(L.get('seed', 1))
    root = link(bpy.data.objects.new(name, None))
    H = L.get('height', 1.62)
    head_z = H - 0.14
    skin = skin_mat(name + '_skin', L['skin'])
    hairm = hair_mat(name + '_hair', L['hair'])
    # Kopf-Pivot (Nacken) → Kopf
    neck_piv = link(bpy.data.objects.new(name + '_neckpiv', None)); neck_piv.parent = root; neck_piv.location = (0, 0.005, head_z - 0.13)
    hp = link(bpy.data.objects.new(name + '_headpiv', None)); hp.parent = neck_piv; hp.location = (0, 0, 0.13)
    head = head_mesh(L); head.name = name + '_head'; head.parent = hp; head.data.materials.append(skin)
    # Augen
    er = L.get('eye_r', 0.0285); ex = L.get('eye_x', 0.041); ez = L.get('eye_z', 0.004)
    eyes, lids = [], []
    for s in (-1, 1):
        loc, nrm = surface_point(head, (s * ex / 0.094, -1.0, ez / 0.122 * 0.9))
        piv = link(bpy.data.objects.new(f'{name}_eyepiv{s}', None)); piv.parent = head
        piv.location = loc + Vector((0, er * 0.62, 0))
        e = eye(f'{name}_eye{s}', er, L['eyes']); e.parent = piv
        ul = lid(f'{name}_ulid{s}', er, skin, True); ul.parent = piv
        ll = lid(f'{name}_llid{s}', er, skin, False); ll.parent = piv
        eyes.append(e); lids.append((piv, ul, ll))
        # Wimpern (oberer Lidrand)
        lash = bpy.data.materials.get('lash') or simple_mat('lash', (0.02, 0.015, 0.012), 0.6)
        pts = []
        for k in range(7):
            a = math.radians(-70 + 140 * k / 6)
            pts.append(Vector((math.sin(a) * er * 1.1, -math.cos(a) * er * 1.08 - er * 0.05, er * (0.32 if not L.get('male') else 0.25))))
        lc = tube_curve(f'{name}_lash{s}', pts, er * (0.07 if not L.get('male') else 0.04), lash); lc.parent = ul
    # Augenbrauen
    brows = []
    for s in (-1, 1):
        loc, nrm = surface_point(head, (s * 0.42, -1.0, 0.36))
        pts = [loc + Vector((s * dx, -0.006, dz)) for dx, dz in ((-0.018, -0.002), (0.0, 0.004), (0.02, 0.003), (0.034, -0.004))]
        b = tube_curve(f'{name}_brow{s}', pts, 0.0032 if not L.get('male') else 0.0048, hairm, radii=[0.7, 1.0, 0.85, 0.45])
        b.parent = head; brows.append(b)
    # Mund: Ober-/Unterlippe als Kurven, Mundhöhle als dunkle Scheibe
    lipm = skin_mat(name + '_lip', [c * f for c, f in zip(L['skin'], L.get('lip_tint', (0.85, 0.48, 0.5)))], rough=0.3)
    mloc, mn = surface_point(head, (0, -1.0, -0.43))
    mouth_piv = link(bpy.data.objects.new(name + '_mouth', None)); mouth_piv.parent = head; mouth_piv.location = mloc + Vector((0, 0.004, 0))
    w = L.get('mouth_w', 0.031)
    def lip_pts(sign, smile=0.0, open_=0.0):
        out = []
        for k in range(5):
            t = -1 + 2 * k / 4; x = t * w
            z = sign * (0.0025 + (open_ * 0.012 if sign < 0 else open_ * 0.002)) * (1 - t * t * 0.6) + smile * 0.011 * t * t
            y = -0.003 * (1 - t * t) + 0.004 * t * t
            out.append(Vector((x, y, z)))
        return out
    up = tube_curve(name + '_ulip', lip_pts(1), 0.0034, lipm, radii=[0.35, 0.9, 1.0, 0.9, 0.35]); up.parent = mouth_piv
    lo = tube_curve(name + '_llip', lip_pts(-1), 0.0044, lipm, radii=[0.35, 0.95, 1.1, 0.95, 0.35]); lo.parent = mouth_piv
    cav = bpy.data.materials.new(name + '_cav'); cav.diffuse_color = (0.08, 0.02, 0.02, 1)
    nt, nd, lk = nodes(cav); o_ = n_(nd, 'ShaderNodeOutputMaterial'); P = n_(nd, 'ShaderNodeBsdfPrincipled')
    P.inputs['Base Color'].default_value = (0.12, 0.025, 0.025, 1); P.inputs['Roughness'].default_value = 0.4; lk.new(P.outputs[0], o_.inputs['Surface'])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1); cv = bpy.context.object; cv.name = name + '_cavity'
    cv.parent = mouth_piv; cv.location = (0, 0.004, -0.002); cv.scale = (w * 0.9, 0.004, 0.001); cv.data.materials.append(cav)
    # Ohren
    for s in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1); ea = bpy.context.object; ea.name = f'{name}_ear{s}'
        ea.parent = head; ea.location = (s * 0.092, 0.006, -0.005); ea.scale = (0.008, 0.016, 0.024); ea.rotation_euler = (0, s * 0.2, s * 0.15)
        smooth(ea, 1); ea.data.materials.append(skin)
    # Haare
    hair_objs = build_hair(L, head, hairm, name, rnd)
    # Körper
    body = build_body(L, root, skin, name, head_z)
    ctrl = {'root': root, 'head': head, 'headpiv': hp, 'neckpiv': neck_piv, 'eyes': eyes, 'lids': lids, 'brows': brows,
            'mouth': (mouth_piv, up, lo, cv, lip_pts), 'hair': hair_objs, 'body': body, 'L': L, 'name': name}
    expr(ctrl)
    return ctrl


def build_hair(L, head, hm, name, rnd):
    style = L.get('hair_style', 'long'); objs = []
    # Kappe: Kopf-Kopie, nur Schädeldecke, leicht größer
    cap = head.copy(); cap.data = head.data.copy(); link(cap); cap.name = name + '_cap'; cap.parent = head.parent
    bm = bmesh.new(); bm.from_mesh(cap.data)
    hairline = L.get('hairline', 0.30)
    kill = [v for v in bm.verts if (v.co.z < hairline * 0.122 and v.co.y < -0.02) or v.co.z < (-0.06 if style != 'short' else -0.02)]
    bmesh.ops.delete(bm, geom=kill, context='VERTS')
    for v in bm.verts: v.co *= (1.055 if style != 'short' else 1.02)
    bm.to_mesh(cap.data); bm.free(); cap.data.materials.clear(); cap.data.materials.append(hm)
    sol = cap.modifiers.new('s', 'SOLIDIFY'); sol.thickness = 0.008; cap.modifiers.move(1, 0) if len(cap.modifiers) > 1 else None
    objs.append(cap)
    hp = head.parent
    def P(x, y, z): return Vector((x, y, z))
    if style in ('long', 'wavy'):
        # Strähnen rund um den Kopf, nach unten fallend
        n = 34
        for i in range(n):
            a = math.pi * (0.36 + 1.28 * i / (n - 1))           # von vorne-links über hinten nach vorne-rechts
            ca, sa = math.sin(a), -math.cos(a)                    # x, y Richtung (a=0 → vorne)
            r0 = 0.108; top = P(ca * 0.045, sa * 0.05 + 0.01, 0.125)
            pts = [top, P(ca * r0, sa * r0 * 1.05, 0.06), P(ca * (r0 + 0.012), sa * (r0 + 0.01), -0.06)]
            length = L.get('hair_len', 0.30) * (0.85 + 0.3 * rnd.random())
            wv = 0.012 if style == 'wavy' else 0.004
            for k in range(1, 4):
                pts.append(P(ca * (r0 + 0.018 + 0.006 * k) + wv * math.sin(k * 2 + i), sa * (r0 + 0.02 + 0.005 * k) + 0.02 * k * (1 if sa > 0 else 0.4),
                             -0.06 - length * k / 3))
            o = lock(f'{name}_lock{i}', pts, 0.016 + 0.006 * rnd.random(), 0.004, hm, twist=rnd.uniform(-0.6, 0.6))
            o.parent = hp; objs.append(o)
        # Pony / Seitenscheitel
        for i in range(7):
            t = i / 6
            pts = [P(0.03 - 0.01 * t, -0.06, 0.128), P(0.0 - 0.055 * t, -0.105, 0.095 - 0.01 * t),
                   P(-0.03 - 0.06 * t, -0.112, 0.055 - 0.025 * t), P(-0.065 - 0.04 * t, -0.098, 0.012 - 0.03 * t)]
            o = lock(f'{name}_bang{i}', pts, 0.014, 0.0035, hm, radii=[1, 1, 0.8, 0.25]); o.parent = hp; objs.append(o)
    elif style == 'short':
        cap.modifiers['s'].thickness = 0.004
        n = 150
        for i in range(n):
            # gleichmäßig auf der oberen Halbkugel (Fibonacci)
            k = i + 0.5; zz = 1 - k / n * 1.15; rr = math.sqrt(max(0.0, 1 - zz * zz)); ph = k * 2.39996
            d = Vector((rr * math.cos(ph), rr * math.sin(ph), zz))
            if d.z < -0.12 or (d.y < -0.55 and d.z < 0.42): continue
            loc, nrm = surface_point(head, d)
            nrm = nrm.normalized()
            # Fluss: vorne nach vorne-oben (Tolle), Seiten nach unten-hinten, hinten nach unten
            if d.y < -0.2: flow = Vector((d.x * 0.3, -1.0, 0.55))
            else: flow = Vector((d.x * 0.6, 0.6, -1.0))
            flow = (flow - nrm * flow.dot(nrm)).normalized()
            Lh = 0.035 + 0.02 * rnd.random() + (0.015 if d.y < -0.2 else 0)
            p0 = loc * 0.99; p1 = loc + nrm * 0.012 + flow * Lh * 0.5; p2 = loc + nrm * (0.016 if d.y < -0.2 else 0.006) + flow * Lh
            o = lock(f'{name}_lock{i}', [p0, p1, p2], 0.011 + 0.004 * rnd.random(), 0.004, hm, radii=[1, 0.85, 0.15], twist=rnd.uniform(-0.5, 0.5))
            o.parent = head; objs.append(o)
    return objs


def capsule(name, a, b, r0, r1, mat, parent=None, seg=24):
    a, b = Vector(a), Vector(b); d = b - a; L_ = d.length
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=L_)
    o = mesh_from_bm(name, bm); o.location = (a + b) / 2
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    smooth(o, 2); o.data.materials.append(mat)
    if parent: o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted()
    return o


def build_body(L, root, skin, name, head_z):
    """Körper (Kleidung als Formen): Hals, Torso, Arme mit Schulter-/Ellbogen-Pivots, Hände, Beine."""
    outfit = cloth_mat(name + '_top', L.get('outfit', (0.6, 0.2, 0.25)))
    pants = cloth_mat(name + '_pants', L.get('pants', (0.12, 0.14, 0.2)), 0.7)
    male = L.get('male', False); sw = 0.17 if male else 0.145
    nz = head_z - 0.13
    parts = {}
    parts['neck'] = capsule(name + '_neck', (0, 0.018, nz - 0.03), (0, 0.022, nz + 0.085), 0.037 if not male else 0.045, 0.034 if not male else 0.041, skin, root)
    # Torso: Ringe (Ellipsen) übereinander, verbunden, geglättet
    rings = [(0.02, 0.05, 0.045), (-0.035, sw * 0.8, 0.085), (-0.085, sw, 0.1), (-0.24, sw * 0.93, 0.105),
             (-0.40, sw * (0.88 if male else 0.74), 0.09), (-0.56, sw * (0.9 if male else 0.92), 0.1), (-0.62, sw * 0.8, 0.09)]
    bm = bmesh.new(); loops = []
    for dz, rx, ry in rings:
        lp = [bm.verts.new((rx * math.cos(2 * math.pi * k / 32), 0.012 + ry * math.sin(2 * math.pi * k / 32) * (1.1 if math.sin(2 * math.pi * k / 32) < 0 and not male and -0.3 < dz < -0.15 else 1.0), nz + dz)) for k in range(32)]
        loops.append(lp)
    for a, b in zip(loops, loops[1:]):
        for k in range(32): bm.faces.new((a[k], a[(k + 1) % 32], b[(k + 1) % 32], b[k]))
    bm.faces.new(loops[-1][::-1]); bm.faces.new(loops[0])
    t = mesh_from_bm(name + '_torso', bm); smooth(t, 2); t.data.materials.append(outfit); t.parent = root; parts['torso'] = t
    # Arme
    arms = {}
    for s in (-1, 1):
        sh = link(bpy.data.objects.new(f'{name}_sh{s}', None)); sh.parent = root; sh.location = (s * (sw - 0.025), 0.012, nz - 0.1)
        capsule(f'{name}_uarm{s}', (0, 0, 0), (0, 0, -0.27), 0.05 if male else 0.042, 0.04 if male else 0.034, outfit, sh)
        el = link(bpy.data.objects.new(f'{name}_el{s}', None)); el.parent = sh; el.location = (0, 0, -0.27)
        capsule(f'{name}_farm{s}', (0, 0, 0), (0, 0, -0.24), 0.037 if male else 0.031, 0.028 if male else 0.024, skin, el)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1); hd = bpy.context.object; hd.name = f'{name}_hand{s}'
        hd.parent = el; hd.location = (0, -0.005, -0.285); hd.scale = (0.022, 0.04, 0.055); smooth(hd, 1); hd.data.materials.append(skin)
        sh.rotation_euler = (0, s * math.radians(-8), 0)
        arms[s] = (sh, el)
    parts['arms'] = arms
    for s in (-1, 1):
        capsule(f'{name}_leg{s}', (s * 0.075, 0.01, nz - 0.6), (s * 0.08, 0.01, 0.06), 0.075 if male else 0.065, 0.05, pants, root)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1); f = bpy.context.object; f.name = f'{name}_shoe{s}'
        f.parent = root; f.location = (s * 0.08, -0.03, 0.035); f.scale = (0.05, 0.11, 0.04); smooth(f, 1)
        f.data.materials.append(simple_mat(name + '_shoe', (0.9, 0.9, 0.88) if not male else (0.08, 0.08, 0.09), 0.5))
    return parts


# ---------------------------------------------------------------- Steuerung
def expr(c, brow=0.0, brow_in=0.0, smile=0.0, open_=0.0, lid=0.0, look=(0.0, 0.0), sad=0.0):
    """brow: −1 runter/böse … +1 hoch/überrascht · brow_in: innere Enden hoch (traurig) · smile −1…1 · open 0…1 · lid 0 offen…1 zu."""
    for (piv, ul, ll) in c['lids']:
        ul.rotation_euler = (math.radians(-34 + 95 * lid), 0, 0)
        ll.rotation_euler = (math.radians(14 - 25 * lid), 0, 0)
    for e in c['eyes']:
        e.rotation_euler = (math.radians(look[1] * 20), 0, math.radians(-look[0] * 25))
    for i, b in enumerate(c['brows']):
        s = -1 if i == 0 else 1
        b.location = (0, 0, 0.006 * brow)
        b.rotation_euler = (0, math.radians(s * (-14 * brow_in + 6 * min(0, brow))), 0)
    mp, up, lo, cv, lip_pts = c['mouth']
    for sp, sign in ((up.data.splines[0], 1), (lo.data.splines[0], -1)):
        for bp, p in zip(sp.bezier_points, lip_pts(sign, smile - sad, open_)):
            bp.co = p
    cv.scale = (c['mouth'][1].data.splines[0].bezier_points[4].co.x * 0.85, 0.004, 0.001 + 0.006 * open_)
    cv.location = (0, 0.004, -0.002 - 0.005 * open_)


def key_expr(c, f):
    """Keyframes für den aktuellen Ausdruck setzen (Lider, Augen, Brauen, Mund)."""
    for (piv, ul, ll) in c['lids']:
        ul.keyframe_insert('rotation_euler', frame=f); ll.keyframe_insert('rotation_euler', frame=f)
    for e in c['eyes']: e.keyframe_insert('rotation_euler', frame=f)
    for b in c['brows']: b.keyframe_insert('location', frame=f); b.keyframe_insert('rotation_euler', frame=f)
    mp, up, lo, cv, _ = c['mouth']
    for sp in (up.data.splines[0], lo.data.splines[0]):
        for bp in sp.bezier_points: bp.keyframe_insert('co', frame=f)
    cv.keyframe_insert('scale', frame=f); cv.keyframe_insert('location', frame=f)
