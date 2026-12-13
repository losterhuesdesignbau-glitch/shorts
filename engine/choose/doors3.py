"""DON'T CHOOSE THE WRONG ONE – Folge 003 „THREE MORE DOORS“. Gleiche Halle wie Folge 001/002, neue Räume:
Tür 1 = glühende Holztür fällt um → Lavasee, Trittsteine versinken, Lava-Fontäne.
Tür 2 = Tresor wackelt → Riesen-Felskugel rollt aus dem Tunnel direkt auf dich zu.
Tür 3 = Glastür friert zu → Eiskammer, Blizzard, Frost kriecht über den Boden und über die Linse.
Twist: Der Ausweg war eine Dachluke über deinem Kopf (Mondlicht-Strahl im Nebel, Leiter fährt herunter).
  python doors3.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import doors as D  # noqa: E402
from doors import F, FPS, WALL_Y, DOOR_X, box, key, pbr, emit_mat, light, link, nodes, n_  # noqa: E402

HY = 2.4                      # Dachluke: Mitte (0, HY), 1.2 × 1.2 m
CUT = lambda t: F(t) - 0.5    # Grenze zwischen zwei Shot-Fenstern → Zurücksetzen ohne Bewegungsunschärfe-Schmieren


def snap(t):
    """Zwei Keys an der Fenstergrenze: Wert bis CUT(t) halten, danach sofort zurück."""
    return CUT(t), CUT(t) + 0.02


def parts(name, emitter, obj, count, t0, t1, life, vel, rand=0.5, grav=1.0, size_rand=0.5):
    ps = emitter.modifiers.new(name, 'PARTICLE_SYSTEM').particle_system.settings
    ps.count = count; ps.frame_start = F(t0); ps.frame_end = F(t1); ps.lifetime = life; ps.normal_factor = vel
    ps.factor_random = rand; ps.effector_weights.gravity = grav; ps.render_type = 'OBJECT'; ps.instance_object = obj
    ps.particle_size = 1.0; ps.size_random = size_rand; ps.use_dead = False; ps.physics_type = 'NEWTON'
    emitter.show_instancer_for_render = False
    return ps


def plane(name, loc, sx, sy, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot); o = bpy.context.object; o.name = name; o.scale = (sx, sy, 1)
    return o


def sphere_obj(name, r, mat, sub=1):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=r, location=(0, 0, -40)); o = bpy.context.object; o.name = name
    o.data.materials.append(mat); return o


def flicker(rng, base, amp, t0=0.0, t1=48.0, step=3):
    return [(f, base * (1 + rng.uniform(-amp, amp))) for f in range(F(t0), F(t1), step)]


# ---------------------------------------------------------------- Hinweise vor dem Öffnen
def door_hints(S):
    # Tür 1: Glutnester im Holz (unten am stärksten), pulsierend
    wood = bpy.data.materials['wood']; nd, lk = wood.node_tree.nodes, wood.node_tree.links
    P = next(n for n in nd if n.type == 'BSDF_PRINCIPLED')
    tc = n_(nd, 'ShaderNodeTexCoord'); nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 9; nz.inputs['Detail'].default_value = 6
    lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.62; mr.inputs['From Max'].default_value = 0.72; lk.new(nz.outputs['Fac'], mr.inputs['Value'])
    sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Generated'], sep.inputs[0])
    gr = n_(nd, 'ShaderNodeMapRange'); gr.inputs['From Min'].default_value = 0.0; gr.inputs['From Max'].default_value = 0.45
    gr.inputs['To Min'].default_value = 1.0; gr.inputs['To Max'].default_value = 0.0; lk.new(sep.outputs['Z'], gr.inputs['Value'])
    mu = n_(nd, 'ShaderNodeMath', operation='MULTIPLY'); lk.new(mr.outputs[0], mu.inputs[0]); lk.new(gr.outputs[0], mu.inputs[1])
    cm = n_(nd, 'ShaderNodeMix', data_type='RGBA'); lk.new(mu.outputs[0], cm.inputs['Factor'])
    cm.inputs['A'].default_value = (0, 0, 0, 1); cm.inputs['B'].default_value = (1.0, 0.28, 0.04, 1)
    lk.new(cm.outputs['Result'], P.inputs['Emission Color'])
    rr = random.Random(31)
    key(P.inputs['Emission Strength'], 'default_value', [(f, 9.0 * (0.75 + 0.25 * math.sin(f * 0.21) + rr.uniform(-0.1, 0.1))) for f in range(1, F(48), 4)])
    # glühender Spalt über der Holztür (Licht aus dem Lavaraum)
    # Tür 2: Tresor wackelt (zwei kurze Stöße) – Bewegungen in room_boulder
    # Tür 3: Frost an den Glaskanten + kaltes Licht dahinter – in room_ice


# ---------------------------------------------------------------- Raum 1: Lava
def room_lava(S):
    x = DOOR_X[0]; Y0, Y1 = WALL_Y + 0.3, WALL_Y + 4.8; W = 2.4; H = 3.6
    rock = pbr('basalt', 'stone', (0.06, 0.055, 0.05), 0.8, scale=0.7, tint=(0.3, 0.27, 0.26))
    box('r1L', (x - W / 2 - 0.05, (Y0 + Y1) / 2, H / 2 - 0.5), (0.1, Y1 - Y0, H + 1.1), rock)
    box('r1R', (x + W / 2 + 0.05, (Y0 + Y1) / 2, H / 2 - 0.5), (0.1, Y1 - Y0, H + 1.1), rock)
    box('r1B', (x, Y1 + 0.05, H / 2 - 0.5), (W + 0.2, 0.1, H + 1.1), rock)
    box('r1C', (x, (Y0 + Y1) / 2, H + 0.05), (W + 0.2, Y1 - Y0 + 0.2, 0.1), rock)
    box('r1ledge', (x, Y0 + 0.25, -0.35), (W, 0.6, 0.7), rock, 0.02)
    box('r1far', (x, Y1 - 0.35, -0.35), (W, 0.7, 0.7), rock, 0.02)
    # Lavasee (4D-Rauschen, fließt)
    lava = bpy.data.materials.new('lava'); nt, nd, lk = nodes(lava); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord'); nz = n_(nd, 'ShaderNodeTexNoise'); nz.noise_dimensions = '4D'
    nz.inputs['Scale'].default_value = 1.6; nz.inputs['Detail'].default_value = 8; nz.inputs['Distortion'].default_value = 1.2
    fc = nz.inputs['W'].driver_add('default_value'); fc.driver.expression = 'frame * 0.01'
    lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    ramp = n_(nd, 'ShaderNodeValToRGB'); lk.new(nz.outputs['Fac'], ramp.inputs[0]); cr = ramp.color_ramp
    cr.elements[0].position = 0.42; cr.elements[0].color = (0.25, 0.02, 0.0, 1); cr.elements[1].position = 0.66; cr.elements[1].color = (1.0, 0.42, 0.04, 1)
    e = cr.elements.new(0.54); e.color = (0.85, 0.1, 0.0, 1)
    em = n_(nd, 'ShaderNodeEmission'); lk.new(ramp.outputs[0], em.inputs['Color']); em.inputs['Strength'].default_value = 1.7
    crust = n_(nd, 'ShaderNodeBsdfPrincipled'); crust.inputs['Base Color'].default_value = (0.03, 0.025, 0.02, 1); crust.inputs['Roughness'].default_value = 0.85
    mr = n_(nd, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.43; mr.inputs['From Max'].default_value = 0.49; lk.new(nz.outputs['Fac'], mr.inputs['Value'])
    mx = n_(nd, 'ShaderNodeMixShader'); lk.new(mr.outputs[0], mx.inputs[0]); lk.new(crust.outputs[0], mx.inputs[1]); lk.new(em.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])
    lp = plane('lavapool', (x, (Y0 + Y1) / 2, -0.5), W, Y1 - Y0); lp.data.materials.append(lava)
    rr = random.Random(11)
    ll = light('POINT', (x, Y0 + 2.2, 0.3), 380, (1.0, 0.35, 0.08), 0.8, name='lavalight')
    key(ll.data, 'energy', flicker(rr, 380, 0.25))
    ll2 = light('POINT', (x, Y0 + 0.6, 0.6), 160, (1.0, 0.4, 0.1), 0.4, name='lavalight2')
    key(ll2.data, 'energy', flicker(rr, 160, 0.3))
    # Trittsteine, versinken nacheinander
    for k, (dx, yy) in enumerate(((0.15, Y0 + 1.15), (-0.25, Y0 + 1.85), (0.2, Y0 + 2.55), (-0.1, Y0 + 3.25))):
        bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.27, depth=0.8, location=(x + dx, yy, -0.37)); st = bpy.context.object
        st.name = f'stone{k}'; st.data.materials.append(rock); bv = st.modifiers.new('b', 'BEVEL'); bv.width = 0.04; bv.segments = 2
        ts = 16.9 + 0.75 * k; a, b = snap(21.0)
        key(st, 'location', [(1, -0.37), (F(ts), -0.37), (F(ts + 0.25), -0.45), (F(ts + 1.2), -1.25), (a, -1.25), (b, -0.37)], index=2)
        key(st, 'rotation_euler', [(1, 0.0), (F(ts), 0.0), (F(ts + 1.2), rr.uniform(-0.35, 0.35)), (a, 0.2), (b, 0.0)], index=0)
    # Lava-Fontänen (glühende Brocken)
    bm, _ = emit_mat('lavablob', (1.0, 0.35, 0.05), 7.0); blob = sphere_obj('blob', 0.05, bm)
    for nm, (yy, t0, t1) in (('burst1', (Y0 + 2.2, 16.25, 16.75)), ('burst2', (Y0 + 3.0, 19.0, 19.4))):
        em_ = plane(nm, (x, yy, -0.48), 0.7, 0.7)
        ps = parts(nm, em_, blob, 170, t0, t1, 30, 3.8, rand=1.3, grav=1.0)
        ps.object_align_factor = (0, -1.2, 0)
    # Tür 1 fällt nach vorn in die Halle (Scharniere durchgebrannt)
    piv = S['d1']; piv.animation_data_clear(); piv.location.z = 0.04
    a, b = snap(21.0)
    fall = [(1, 0.0), (F(15.0), 0.0), (F(15.2), 3), (F(15.38), 14), (F(15.52), 40), (F(15.62), 72), (F(15.68), 90), (F(15.76), 84), (F(15.84), 90), (a, 90), (b, 0.0)]
    key(piv, 'rotation_euler', [(f, math.radians(v)) for f, v in fall], index=0)


# ---------------------------------------------------------------- Raum 2: Felskugel
def room_boulder(S):
    x = DOOR_X[1]; Y0, Y1 = WALL_Y + 0.3, WALL_Y + 8.5; slope = 0.18; R = 0.57
    fz = lambda y: max(0.0, (y - Y0) * slope)
    rock = pbr('tunnel', 'stone', (0.22, 0.17, 0.12), 0.8, scale=0.6, tint=(0.8, 0.68, 0.55))
    L = Y1 - Y0; ang = math.atan(slope)
    box('r2floor', (x, (Y0 + Y1) / 2, fz((Y0 + Y1) / 2) - 0.05), (2.4, L / math.cos(ang) + 0.1, 0.1), rock, rot=(ang, 0, 0))
    for sx in (-1, 1): box('r2wall', (x + sx * 1.2, (Y0 + Y1) / 2, 2.4), (0.1, L, 4.9), rock)
    box('r2back', (x, Y1 + 0.05, 2.4), (2.5, 0.1, 4.9), rock); box('r2ceil', (x, (Y0 + Y1) / 2, 4.6), (2.5, L, 0.1), rock)
    # Fackeln
    rr = random.Random(5)
    for k, yy in enumerate((Y0 + 1.7, Y0 + 4.2, Y0 + 6.8)):
        for sx in (-1, 1):
            fm, fe = emit_mat(f'flame{k}{sx}', (1.0, 0.5, 0.15), 30.0)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.06, location=(x + sx * 1.05, yy, fz(yy) + 1.9)); o = bpy.context.object; o.scale = (1, 1, 1.6); o.data.materials.append(fm)
            box('torch', (x + sx * 1.08, yy, fz(yy) + 1.72), (0.05, 0.05, 0.3), pbr('torchwood', None, (0.15, 0.08, 0.04), 0.7))
            l = light('POINT', (x + sx * 0.95, yy, fz(yy) + 1.95), 70, (1.0, 0.5, 0.18), 0.1, name='torch')
            key(l.data, 'energy', flicker(rr, 70, 0.3, step=2))
    # Kugel (verbeulter Fels)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=R, location=(x, 0, 0)); ball = bpy.context.object; ball.name = 'boulder'
    tx = bpy.data.textures.new('bumps', 'CLOUDS'); tx.noise_scale = 0.35
    dm = ball.modifiers.new('d', 'DISPLACE'); dm.texture = tx; dm.strength = 0.07; dm.mid_level = 0.5
    for p in ball.data.polygons: p.use_smooth = True
    ball.data.materials.append(pbr('ballrock', 'stone', (0.3, 0.27, 0.24), 0.85, scale=1.4, bump=1.6, tint=(0.75, 0.7, 0.65)))
    # Bahn: steht oben im Tunnel, rollt ab 23.9 s los, durch die Tür bis knapp vor die Kamera
    y_start, y_end, t_go = Y1 - 0.9, -0.85, 23.9; acc, t1 = 3.5, 1.5; v = acc * t1
    total = y_start - y_end
    def s_of(tau):
        if tau <= 0: return 0.0
        return 0.5 * acc * tau * tau if tau < t1 else 0.5 * acc * t1 * t1 + v * (tau - t1)
    lt = light('POINT', (x, y_start + 1.0, fz(y_start) + 1.6), 0, (1.0, 0.55, 0.2), 0.3, name='balllight')
    locs, rots, lls = [], [], []
    f = F(t_go)
    while True:
        s = min(total, s_of((f - F(t_go)) / FPS)); y = y_start - s
        locs.append((f, (x, y, fz(y) + R))); rots.append((f, s / R)); lls.append((f, (x + 0.2, y + 1.3, fz(y) + 1.7)))
        if s >= total or f > F(27.5): break
        f += 1
    a, b = snap(27.5)
    p0 = (x, y_start, fz(y_start) + R)
    key(ball, 'location', [(1, p0)] + locs + [(a, locs[-1][1]), (b, p0)], 'LINEAR')
    key(ball, 'rotation_euler', [(1, 0.0)] + rots + [(a, rots[-1][1]), (b, 0.0)], 'LINEAR', index=0)
    key(lt, 'location', [(1, lls[0][1])] + lls + [(a, lls[-1][1]), (b, lls[0][1])], 'LINEAR')
    key(lt.data, 'energy', [(1, 0), (F(25.2), 0), (F(25.8), 220), (a, 220), (b, 0)])
    # Tresortür: wackelt in d2 und pick, öffnet in c2 (Rad dreht wie Folge 1)
    piv = S['d2']; piv.animation_data_clear()
    key(piv, 'rotation_euler', [(1, 0), (F(22.2), 0), (F(23.8), math.radians(105)), (a, math.radians(105)), (b, 0)], index=2)
    base = piv.location.copy(); sh = [(1, base.x)]
    for t0_, t1_ in ((6.35, 7.4), (13.0, 13.6)):
        sh.append((F(t0_) - 1, base.x))
        for k, f in enumerate(range(F(t0_), F(t1_), 2)): sh.append((f, base.x + (0.012 if k % 2 else -0.012) * rr.uniform(0.5, 1.0)))
        sh.append((F(t1_) + 1, base.x))
    key(piv, 'location', sh, index=0)
    # Staub rieselt aus dem Türsturz (sichtbar im Lichtkegel)
    dmat = pbr('dust2', None, (0.7, 0.65, 0.58), 0.9); dust = sphere_obj('dustp', 0.007, dmat)
    de = plane('dust_em', (x, WALL_Y - 0.22, 2.62), 1.2, 0.12, rot=(math.pi, 0, 0))
    parts('dust_a', de, dust, 900, 0.0, 47.0, 34, 0.2, rand=0.3)
    de2 = plane('dust_em2', (x, WALL_Y - 0.22, 2.62), 1.2, 0.12, rot=(math.pi, 0, 0))
    parts('dust_b', de2, dust, 700, 6.35, 7.4, 34, 0.4, rand=0.5)
    de3 = plane('dust_em3', (x, WALL_Y - 0.22, 2.62), 1.2, 0.12, rot=(math.pi, 0, 0))
    parts('dust_c', de3, dust, 500, 13.0, 13.6, 34, 0.4, rand=0.5)


# ---------------------------------------------------------------- Raum 3: Eis
def ice_mat(name, col=(0.55, 0.74, 0.92), rough=0.18, glow=0.03):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = rough
    P.inputs['Coat Weight'].default_value = 0.6; P.inputs['Emission Color'].default_value = (0.35, 0.65, 1.0, 1); P.inputs['Emission Strength'].default_value = glow
    tc = n_(nd, 'ShaderNodeTexCoord'); vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 7; lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.35; lk.new(vo.outputs['Distance'], bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    lk.new(P.outputs[0], out.inputs['Surface']); return m


def frost_shader(nd, lk, fac_socket, emit=0.06, bump=0.6, col=(0.86, 0.93, 1.0)):
    """Mix aus Transparent und Reif (fac 1 = Reif)."""
    out = n_(nd, 'ShaderNodeOutputMaterial'); tr = n_(nd, 'ShaderNodeBsdfTransparent')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = 0.32
    P.inputs['Emission Color'].default_value = (0.7, 0.85, 1.0, 1); P.inputs['Emission Strength'].default_value = emit
    tc = n_(nd, 'ShaderNodeTexCoord'); vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.feature = 'DISTANCE_TO_EDGE'; vo.inputs['Scale'].default_value = 26
    lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    bp = n_(nd, 'ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; lk.new(vo.outputs['Distance'], bp.inputs['Height']); lk.new(bp.outputs['Normal'], P.inputs['Normal'])
    mx = n_(nd, 'ShaderNodeMixShader'); lk.new(fac_socket, mx.inputs[0]); lk.new(tr.outputs[0], mx.inputs[1]); lk.new(P.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface'])


def room_ice(S):
    x = DOOR_X[2]; Y0, Y1 = WALL_Y + 0.3, WALL_Y + 4.8; W = 2.4; H = 3.2
    ice = ice_mat('icewall', glow=0.0); rr = random.Random(23)
    Yw = WALL_Y + 0.18   # Wände reichen in die Türwand hinein (keine Kanten an der Rückseite)
    box('r3L', (x - W / 2 - 0.05, (Yw + Y1) / 2, H / 2), (0.1, Y1 - Yw, H + 0.2), ice)
    box('r3R', (x + W / 2 + 0.05, (Yw + Y1) / 2, H / 2), (0.1, Y1 - Yw, H + 0.2), ice)
    box('r3B', (x, Y1 + 0.05, H / 2), (W + 0.2, 0.1, H + 0.2), ice)
    box('r3C', (x, (Yw + Y1) / 2, H + 0.05), (W + 0.2, Y1 - Yw + 0.1, 0.1), ice)
    box('r3F', (x, (Y0 + Y1) / 2, -0.05), (W, Y1 - Y0, 0.1), ice_mat('icefloor', (0.65, 0.8, 0.95), 0.08, 0.015))
    icic = ice_mat('icicle', (0.62, 0.8, 1.0), 0.1, 0.06)
    for k in range(34):   # Eiszapfen an der Decke
        d = rr.uniform(0.25, 0.85); px, py = x + rr.uniform(-1.1, 1.1), rr.uniform(Y0 + 0.3, Y1 - 0.1)
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=rr.uniform(0.03, 0.08), radius2=0, depth=d, location=(px, py, H - d / 2), rotation=(math.pi, 0, 0))
        bpy.context.object.data.materials.append(icic)
    for k in range(11):   # Eisspitzen am Boden
        d = rr.uniform(0.4, 1.3); px, py = x + rr.uniform(-1.05, 1.05), rr.uniform(Y0 + 1.2, Y1 - 0.2)
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=rr.uniform(0.08, 0.2), radius2=0, depth=d, location=(px, py, d / 2 - 0.05),
                                        rotation=(rr.uniform(-0.3, 0.3), rr.uniform(-0.3, 0.3), 0))
        bpy.context.object.data.materials.append(icic)
    a, b = snap(34.0)
    l1 = light('AREA', (x, (Y0 + Y1) / 2, H - 0.1), 80, (0.55, 0.78, 1.0), 1.8, look=(x, (Y0 + Y1) / 2, 0), name='icelight')
    key(l1.data, 'energy', [(1, 80), (F(34.0) - 1, 80), (F(34.0), 15), (F(42), 15), (F(42) + 1, 80)])
    l2 = light('POINT', (x, Y1 - 0.6, 1.0), 35, (0.5, 0.75, 1.0), 0.5, name='icelight2')
    key(l2.data, 'energy', [(1, 35), (F(28.75), 35), (F(28.9), 80), (F(34.0) - 1, 80), (F(34.0), 12), (F(42), 12), (F(42) + 1, 35)])
    # Glastür: Reif wächst von den Kanten (Hinweis), friert in c3 ganz zu, Tür fliegt auf
    g = bpy.data.objects['glass']; mt = bpy.data.materials.new('iceglass'); nt, nd, lk = nodes(mt); out = n_(nd, 'ShaderNodeOutputMaterial')
    G = n_(nd, 'ShaderNodeBsdfPrincipled'); G.inputs['Transmission Weight'].default_value = 1.0; G.inputs['Roughness'].default_value = 0.22
    G.inputs['Base Color'].default_value = (0.45, 0.68, 1.0, 1)
    Fr = n_(nd, 'ShaderNodeBsdfPrincipled'); Fr.inputs['Base Color'].default_value = (0.85, 0.93, 1.0, 1); Fr.inputs['Roughness'].default_value = 0.4
    Fr.inputs['Emission Color'].default_value = (0.5, 0.75, 1.0, 1); Fr.inputs['Emission Strength'].default_value = 0.04
    tc = n_(nd, 'ShaderNodeTexCoord'); sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sep.inputs[0])
    def m1(op, a_, b_):
        n = n_(nd, 'ShaderNodeMath', operation=op)
        for i, v_ in enumerate((a_, b_)):
            if isinstance(v_, (int, float)): n.inputs[i].default_value = v_
            else: lk.new(v_, n.inputs[i])
        return n.outputs[0]
    dx = m1('SUBTRACT', 0.59, m1('ABSOLUTE', m1('SUBTRACT', sep.outputs['X'], x), 0)); dz = m1('SUBTRACT', 1.25, m1('ABSOLUTE', m1('SUBTRACT', sep.outputs['Z'], 1.3), 0))   # box() backt die Lage ins Mesh
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 7; nz.inputs['Detail'].default_value = 8; lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    de = m1('ADD', m1('MINIMUM', dx, dz), m1('MULTIPLY', nz.outputs['Fac'], 0.22))
    mr = n_(nd, 'ShaderNodeMapRange'); lk.new(de, mr.inputs['Value']); mr.inputs['To Min'].default_value = 1.0; mr.inputs['To Max'].default_value = 0.0
    Rg = [(1, 0.17), (F(8.8), 0.18), (F(12.0), 0.27), (F(27.5), 0.28), (F(28.6), 0.9), (a, 0.9), (b, 0.17)]
    key(mr.inputs['From Min'], 'default_value', Rg); key(mr.inputs['From Max'], 'default_value', [(f, v + 0.05) for f, v in Rg])
    mx = n_(nd, 'ShaderNodeMixShader'); lk.new(mr.outputs[0], mx.inputs[0]); lk.new(G.outputs[0], mx.inputs[1]); lk.new(Fr.outputs[0], mx.inputs[2])
    lk.new(mx.outputs[0], out.inputs['Surface']); g.data.materials.clear(); g.data.materials.append(mt)
    piv = S['d3']; piv.animation_data_clear()
    op = [(1, 0), (F(28.7), 0), (F(28.95), 118), (F(29.1), 102), (F(29.25), 110), (a, 110), (b, 0)]
    key(piv, 'rotation_euler', [(f, math.radians(v)) for f, v in op], index=2)
    # Blizzard aus der Tür in die Halle
    sm = pbr('snow', None, (0.95, 0.97, 1.0), 0.6); snow = sphere_obj('snowflake', 0.011, sm)
    se = plane('snow_em', (x, Y1 - 0.3, 1.2), 0.9, 2.0, rot=(math.radians(90), 0, 0))
    parts('blizzard', se, snow, 5200, 28.8, 32.8, 26, 8.0, rand=0.35, grav=0.1)
    se2 = plane('snow_em2', (x, (Y0 + Y1) / 2, H - 0.15), 2.2, 4.2, rot=(math.pi, 0, 0))
    parts('snowfall', se2, snow, 900, 0.0, 32.6, 40, 0.6, rand=0.6, grav=0.25)
    # Reif kriecht über den Hallenboden auf die Kamera zu
    ref = link(bpy.data.objects.new('frostref', None)); ref.location = (x, WALL_Y, 0)
    fp = plane('frostfloor', (2.4, 2.0, 0.004), 3.2, 8.0); mt2 = bpy.data.materials.new('frostfloor'); nt, nd, lk = nodes(mt2)
    tc = n_(nd, 'ShaderNodeTexCoord'); tc.object = ref
    ln = n_(nd, 'ShaderNodeVectorMath', operation='LENGTH'); lk.new(tc.outputs['Object'], ln.inputs[0])
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.6; nz.inputs['Detail'].default_value = 8; lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    ad = n_(nd, 'ShaderNodeMath', operation='MULTIPLY_ADD'); lk.new(nz.outputs['Fac'], ad.inputs[0]); ad.inputs[1].default_value = 1.1; lk.new(ln.outputs['Value'], ad.inputs[2])
    mr = n_(nd, 'ShaderNodeMapRange'); lk.new(ad.outputs[0], mr.inputs['Value']); mr.inputs['To Min'].default_value = 1.0; mr.inputs['To Max'].default_value = 0.0
    Rf = [(1, -2.0), (F(28.9), -2.0), (F(29.6), 0.9), (F(31.0), 3.4), (F(32.6), 6.2), (a, 7.5), (b, -2.0)]
    key(mr.inputs['From Min'], 'default_value', Rf); key(mr.inputs['From Max'], 'default_value', [(f, v + 0.35) for f, v in Rf])
    frost_shader(nd, lk, mr.outputs[0]); fp.data.materials.append(mt2)
    # Eiszapfen wachsen am Türsturz in der Halle
    for k in range(9):
        d = rr.uniform(0.2, 0.55); px = x - 0.6 + k * 0.15 + rr.uniform(-0.03, 0.03); ztop = 2.64
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=rr.uniform(0.025, 0.05), radius2=0, depth=d, location=(px, WALL_Y - 0.15, ztop - d / 2), rotation=(math.pi, 0, 0))
        c = bpy.context.object; c.data.materials.append(icic)
        bpy.context.scene.cursor.location = (px, WALL_Y - 0.15, ztop); bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        tg = 29.4 + rr.uniform(0, 1.2)
        key(c, 'scale', [(1, 0.001), (F(tg), 0.001), (F(tg + 1.4), 1.0), (a, 1.0), (b, 0.001)], index=2)
    bpy.context.scene.cursor.location = (0, 0, 0)


def lens_frost(sc):
    """c3: Reif wächst vom Bildrand über die Linse."""
    cam = sc.camera; mt = bpy.data.materials.new('lensfrost'); nt, nd, lk = nodes(mt)
    tc = n_(nd, 'ShaderNodeTexCoord'); sep = n_(nd, 'ShaderNodeSeparateXYZ'); lk.new(tc.outputs['Object'], sep.inputs[0])
    cx = n_(nd, 'ShaderNodeMath', operation='DIVIDE'); lk.new(sep.outputs['X'], cx.inputs[0]); cx.inputs[1].default_value = 0.06
    cy = n_(nd, 'ShaderNodeMath', operation='DIVIDE'); lk.new(sep.outputs['Y'], cy.inputs[0]); cy.inputs[1].default_value = 0.1
    cv = n_(nd, 'ShaderNodeCombineXYZ'); lk.new(cx.outputs[0], cv.inputs[0]); lk.new(cy.outputs[0], cv.inputs[1])
    ln = n_(nd, 'ShaderNodeVectorMath', operation='LENGTH'); lk.new(cv.outputs[0], ln.inputs[0])
    nz = n_(nd, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 40; nz.inputs['Detail'].default_value = 8; lk.new(tc.outputs['Object'], nz.inputs['Vector'])
    ad = n_(nd, 'ShaderNodeMath', operation='MULTIPLY_ADD'); lk.new(nz.outputs['Fac'], ad.inputs[0]); ad.inputs[1].default_value = -0.5; lk.new(ln.outputs['Value'], ad.inputs[2])
    mr = n_(nd, 'ShaderNodeMapRange'); lk.new(ad.outputs[0], mr.inputs['Value'])
    Rc = [(1, 3.0), (F(31.4), 3.0), (F(32.6), 1.0), (F(33.96), 0.42)]
    key(mr.inputs['From Min'], 'default_value', Rc); key(mr.inputs['From Max'], 'default_value', [(f, v + 0.12) for f, v in Rc])
    frost_shader(nd, lk, mr.outputs[0], emit=0.9, bump=0.12, col=(0.8, 0.88, 1.0))   # selbstleuchtend: sonst schwarze Flecken
    p = plane('lensfrost', (0, 0, 0), 0.3, 0.4); bpy.ops.object.transform_apply(scale=True); p.data.materials.append(mt)
    p.parent = cam; p.matrix_parent_inverse.identity(); p.location = (0, 0, -0.12); p.rotation_euler = (0, 0, 0)
    for s in ('visible_shadow', 'visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_volume_scatter'): setattr(p, s, False)


# ---------------------------------------------------------------- Twist: Dachluke
def roof_hatch(S):
    t_off = 33.96   # Licht geht genau an der Grenze c3 → twist aus (c3 endet hell, Frost ohne schwarze Flecken)
    for l, em in S['sconces']:
        key(l.data, 'energy', [(1, 25), (F(t_off), 25), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 25)], 'CONSTANT')
        key(em.inputs['Strength'], 'default_value', [(1, 25), (F(t_off), 25), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 25)], 'CONSTANT')
    for bm_ in S['beams']:
        key(bm_.data, 'energy', [(F(t_off), 1800), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 1800)], 'CONSTANT')
    # Decke mit Öffnung
    c = bpy.data.objects['ceiling']; mat = c.data.materials[0]; bpy.data.objects.remove(c, do_unlink=True)
    y0, y1 = HY - 0.6, HY + 0.6
    box('ceil_a', (0, (-10.5 + y0) / 2, 5.55), (8.4, y0 + 10.5, 0.1), mat); box('ceil_b', (0, (y1 + 6.5) / 2, 5.55), (8.4, 6.5 - y1, 0.1), mat)
    box('ceil_l', (-2.4, HY, 5.55), (3.6, 1.2, 0.1), mat); box('ceil_r', (2.4, HY, 5.55), (3.6, 1.2, 0.1), mat)
    for o in bpy.data.objects:   # Deckenlicht der Halle nicht als Fläche sichtbar
        if o.type == 'LIGHT' and o.data.type == 'AREA' and abs(o.location.z - 5.3) < 0.01: o.visible_camera = False; o.visible_glossy = False
    iron = pbr('hatchiron', 'metal', (0.12, 0.11, 0.1), 0.45, 0.85, scale=1.5)
    for loc, sz in (((0, y0 - 0.04, 5.47), (1.36, 0.08, 0.07)), ((0, y1 + 0.04, 5.47), (1.36, 0.08, 0.07)),
                    ((-0.64, HY, 5.47), (0.08, 1.2, 0.07)), ((0.64, HY, 5.47), (0.08, 1.2, 0.07))):
        box('hatchrim', loc, sz, iron, 0.005)
    planks = pbr('hatchwood', 'wood', (0.3, 0.2, 0.12), 0.7, scale=0.9, tint=(0.7, 0.62, 0.55))
    for sg in (-1, 1):
        piv = link(bpy.data.objects.new(f'hatch{sg}', None)); piv.location = (sg * 0.6, HY, 5.5)
        box('hatchplate', (sg * 0.3, HY, 5.55), (0.595, 1.19, 0.09), planks, 0.004, parent=piv)
        for yy in (HY - 0.4, HY + 0.4): box('hatchstrap', (sg * 0.3, yy, 5.5), (0.56, 0.06, 0.015), iron, parent=piv)
        key(piv, 'rotation_euler', [(1, 0), (F(36.55), 0), (F(36.8), sg * math.radians(-12)), (F(37.25), sg * math.radians(-92)), (F(37.45), sg * math.radians(-84)),
                                    (F(37.65), sg * math.radians(-90)), (F(42), sg * math.radians(-90)), (F(42) + 1, 0)], index=1)
    # leuchtende Fugen (Mondlicht dringt durch), bevor die Luke aufgeht
    sm, se = emit_mat('hatchseam', (0.65, 0.8, 1.0), 0.0)
    for loc, sz in (((0, HY, 5.497), (0.02, 1.2, 0.004)), ((0, y0 + 0.005, 5.497), (1.22, 0.015, 0.004)), ((0, y1 - 0.005, 5.497), (1.22, 0.015, 0.004)),
                    ((-0.595, HY, 5.497), (0.015, 1.2, 0.004)), ((0.595, HY, 5.497), (0.015, 1.2, 0.004))):
        so = box('seam', loc, sz, sm)
        key(so, 'hide_render', [(1, False), (F(36.85), True), (F(42) + 1, False)], 'CONSTANT')
    key(se.inputs['Strength'], 'default_value', [(1, 0), (F(34.15), 0), (F(34.3), 7), (F(34.45), 1.5), (F(34.7), 10), (F(35.6), 14), (F(36.4), 22), (F(36.8), 22), (F(36.86), 0)])   # Fugen leuchten, bis die Klappen offen sind
    gl = light('POINT', (0, HY, 5.3), 0, (0.65, 0.8, 1.0), 0.4, name='seamglow')
    key(gl.data, 'energy', [(1, 0), (F(34.15), 0), (F(34.3), 25), (F(34.45), 6), (F(34.7), 35), (F(36.4), 60), (F(36.85), 60), (F(37.3), 0)])
    # Nachthimmel + Mond über dem Dach
    sky = bpy.data.materials.new('nightsky'); nt, nd, lk = nodes(sky); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord'); vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 3.0; lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    mr = n_(nd, 'ShaderNodeMapRange'); lk.new(vo.outputs['Distance'], mr.inputs['Value']); mr.inputs['From Min'].default_value = 0.035; mr.inputs['From Max'].default_value = 0.0
    em = n_(nd, 'ShaderNodeEmission'); lk.new(mr.outputs[0], em.inputs['Strength']); em.inputs['Color'].default_value = (0.9, 0.95, 1.0, 1)
    bg = n_(nd, 'ShaderNodeEmission'); bg.inputs['Color'].default_value = (0.03, 0.05, 0.12, 1); bg.inputs['Strength'].default_value = 1.0
    ad = n_(nd, 'ShaderNodeAddShader'); lk.new(em.outputs[0], ad.inputs[0]); lk.new(bg.outputs[0], ad.inputs[1]); lk.new(ad.outputs[0], out.inputs['Surface'])
    sp = plane('nightsky', (0, HY + 2, 20), 70, 70, rot=(math.pi, 0, 0)); sp.data.materials.append(sky); sp.visible_shadow = False
    mm, _ = emit_mat('moon', (0.92, 0.95, 1.0), 12.0)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.1, depth=0.05, location=(0, 6.2, 19.8)); bpy.context.object.data.materials.append(mm); bpy.context.object.visible_shadow = False
    # Mondstrahl: Sonnenlicht (parallel) fällt schräg durch die Luke in den Nebel
    d = (0, HY - 6.2, 5.5 - 19.8)
    sun = light('SUN', (0, 6.2, 19.0), 0, (0.72, 0.82, 1.0), look=(d[0], 6.2 + d[1], 19.0 + d[2]), name='moonbeam'); sun.data.angle = math.radians(0.8)
    key(sun.data, 'energy', [(1, 0), (F(36.5), 0), (F(36.65), 8), (F(36.9), 14), (F(37.4), 22), (F(42), 22), (F(42) + 1, 0)])
    # Leiter rutscht herunter
    lad = link(bpy.data.objects.new('ladder', None)); lad.location = (0, 0, 0)
    for sx in (-0.22, 0.22): box('rail', (sx, y0 + 0.12, 2.95), (0.045, 0.06, 5.9), iron, 0.008, parent=lad)
    for k in range(19): box('rung', (0, y0 + 0.12, 0.25 + k * 0.3), (0.44, 0.035, 0.035), iron, 0.005, parent=lad)
    up = 5.85; fr = [(1, up), (F(37.75), up)]
    for k in range(1, 11):
        tt = k * 0.1; fr.append((F(37.75 + tt), max(0.0, up - 6.0 * tt * tt)))
    fr += [(F(38.85), 0.0), (F(38.95), 0.06), (F(39.05), 0.0), (F(42), 0.0), (F(42) + 1, up)]
    key(lad, 'location', fr, 'LINEAR', index=2)


def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    S = {}
    D.hall(S); D.door_beams(S); D.door_wood(S); D.door_vault(S); D.door_glass(S)
    door_hints(S); room_lava(S); room_boulder(S); room_ice(S); roof_hatch(S)
    box('backwall_closed', (0, -10.5, 1.4), (1.2, 0.3, 2.8), pbr('bw', 'brick', (0.32, 0.27, 0.24), 0.85, scale=0.55))
    f0n = D.setup_camera(sc, shot)
    if shot['shot'] == 'c3': lens_frost(sc)
    return f0n


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, n = build(case, shot); D.render_setup(a.pct, a.spp)
    D.render_frames(case, shot, a, f0, n)


if __name__ == '__main__':
    main()
