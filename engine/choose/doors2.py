"""DON'T CHOOSE THE WRONG ONE – Folge 002 „THREE NEW DOORS“. Gleiche Halle wie Folge 001, neue Räume:
Tür 1 = wandernde Laser, Tür 2 = Schwerkraft fällt aus (alles fällt nach oben), Tür 3 = Spiegelsaal ohne Spiegelbild.
Twist: Der Ausweg war eine Falltür direkt unter dir.
  python doors2.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b] [--frames 1,0,-1]
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import doors as D  # noqa: E402
from doors import F, FPS, WALL_Y, DOOR_X, box, key, pbr, emit_mat, light, link, nodes, n_  # noqa: E402


def fog_box(name, loc, size, dens=0.05, col=(0.9, 0.9, 0.95)):
    m = bpy.data.materials.new(name); nt, nd, lk = nodes(m); out = n_(nd, 'ShaderNodeOutputMaterial')
    v = n_(nd, 'ShaderNodeVolumePrincipled'); v.inputs['Density'].default_value = dens; v.inputs['Anisotropy'].default_value = 0.5
    v.inputs['Color'].default_value = (*col, 1); lk.new(v.outputs[0], out.inputs['Volume'])
    return box(name, loc, size, m)


def door_hints(S):
    """Hinweise vor dem Öffnen: rotes Glimmen unter Tür 1, blaues Flackern hinter dem Tresor, Tür 3 verspiegelt."""
    x1 = DOOR_X[0]
    gm, ge = emit_mat('redgap', (1.0, 0.05, 0.03), 18.0)
    box('gap1', (x1, WALL_Y - 0.06, 0.012), (1.2, 0.02, 0.02), gm)
    rl = light('AREA', (x1, WALL_Y + 0.2, 0.05), 40, (1.0, 0.1, 0.05), 1.0, look=(x1, WALL_Y - 2, 0.0), name='redgaplight')
    key(rl.data, 'energy', [(1, 40), (F(4.3), 40), (F(4.4), 12), (F(4.6), 45), (F(5.0), 30), (F(5.3), 50)], 'CONSTANT')
    # Spiegelglas für Tür 3
    mirror = bpy.data.materials.new('mirrorglass'); nt, nd, lk = nodes(mirror); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Metallic'].default_value = 1.0; P.inputs['Roughness'].default_value = 0.03
    P.inputs['Base Color'].default_value = (0.75, 0.78, 0.82, 1); lk.new(P.outputs[0], out.inputs['Surface'])
    g = bpy.data.objects.get('glass')
    if g: g.data.materials.clear(); g.data.materials.append(mirror)
    S['mirror'] = mirror


def room_lasers(S):
    """Raum 1: Nebel + rotes Lasergitter, das langsam aus dem Raum in die Halle auf dich zuwandert."""
    x = DOOR_X[0]
    box('r1', (x, WALL_Y + 2.5, 1.3), (2.4, 4.5, 2.8), pbr('r1w', 'stone', (0.08, 0.08, 0.09), 0.6), 0)
    fog_box('r1fog', (x, WALL_Y + 2.4, 1.3), (2.3, 4.3, 2.6), 0.08)
    lm, le = emit_mat('laser', (1.0, 0.02, 0.01), 0.0)
    grid = link(bpy.data.objects.new('lasergrid', None)); grid.location = (x, WALL_Y + 3.8, 0)
    rr = random.Random(2)
    for k in range(9):   # waagrechte + schräge Strahlen
        z = 0.2 + k * 0.28; ang = rr.uniform(-0.25, 0.25) if k % 3 else 0.0
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.006, depth=2.3, location=(x, WALL_Y + 3.8, z), rotation=(0, math.radians(90) + ang, 0))
        c = bpy.context.object; c.data.materials.append(lm); c.parent = grid; c.matrix_parent_inverse = grid.matrix_world.inverted()
        c.visible_shadow = False
    for k in range(5):
        xx = x - 1.0 + k * 0.5
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.006, depth=2.6, location=(xx, WALL_Y + 3.8, 1.3))
        c = bpy.context.object; c.data.materials.append(lm); c.parent = grid; c.matrix_parent_inverse = grid.matrix_world.inverted()
        c.visible_shadow = False
    key(le.inputs['Strength'], 'default_value', [(1, 0), (F(15.3), 0), (F(15.45), 60), (F(15.55), 5), (F(15.7), 70), (F(21.0), 70), (F(21.0) + 1, 0)], 'CONSTANT')
    # Gitter wandert auf die Tür zu und durch sie hindurch in die Halle, dreht sich leicht
    key(grid, 'location', [(1, WALL_Y + 3.8), (F(16.0), WALL_Y + 3.8), (F(21.0), WALL_Y - 2.6), (F(21.0) + 1, WALL_Y + 3.8)], 'LINEAR', index=1)
    key(grid, 'rotation_euler', [(1, 0.0), (F(17.0), 0.0), (F(19.0), math.radians(12)), (F(21.0), math.radians(-8)), (F(21.0) + 1, 0.0)], index=1)
    for k, yy in enumerate((WALL_Y + 1.0, WALL_Y + 3.0)):
        l = light('POINT', (x, yy, 1.4), 0, (1.0, 0.05, 0.03), 0.3, name=f'laserlight{k}')
        key(l.data, 'energy', [(1, 0), (F(15.3), 0), (F(15.7), 260), (F(21.0), 260), (F(21.0) + 1, 0)], 'CONSTANT')
    # Tür 1 öffnet von selbst (knarrend, langsam) – statt Explosion wie in Folge 1
    piv = S['d1']; piv.animation_data_clear()
    key(piv, 'rotation_euler', [(1, 0.0), (F(15.0), 0.0), (F(16.4), math.radians(-100)), (F(21.0), math.radians(-100)), (F(21.0) + 1, 0.0)], index=2)


def room_gravity(S):
    """Raum 2: Wohnzimmer hinter dem Tresor – Schwerkraft fällt aus, alles fällt nach oben in einen Sternenhimmel."""
    x = DOOR_X[1]
    wall = pbr('r2wall', 'brick', (0.3, 0.25, 0.22), 0.8, scale=0.6)
    for loc, sz in (((x, WALL_Y + 2.6, -0.05), (2.4, 5, 0.1)), ((x - 1.25, WALL_Y + 2.6, 3.2), (0.1, 5, 6.5)), ((x + 1.25, WALL_Y + 2.6, 3.2), (0.1, 5, 6.5)),
                    ((x, WALL_Y + 5.1, 3.2), (2.4, 0.1, 6.5))):
        box('r2', loc, sz, wall)
    sky = bpy.data.materials.new('stars'); nt, nd, lk = nodes(sky); out = n_(nd, 'ShaderNodeOutputMaterial')
    tc = n_(nd, 'ShaderNodeTexCoord'); vo = n_(nd, 'ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 60; lk.new(tc.outputs['Object'], vo.inputs['Vector'])
    mr = n_(nd, 'ShaderNodeMapRange'); lk.new(vo.outputs['Distance'], mr.inputs['Value']); mr.inputs['From Min'].default_value = 0.06; mr.inputs['From Max'].default_value = 0.0
    em = n_(nd, 'ShaderNodeEmission'); lk.new(mr.outputs[0], em.inputs['Strength']); em.inputs['Color'].default_value = (0.9, 0.95, 1.0, 1)
    bg = n_(nd, 'ShaderNodeEmission'); bg.inputs['Color'].default_value = (0.02, 0.03, 0.08, 1); bg.inputs['Strength'].default_value = 1.0
    ad = n_(nd, 'ShaderNodeAddShader'); lk.new(em.outputs[0], ad.inputs[0]); lk.new(bg.outputs[0], ad.inputs[1]); lk.new(ad.outputs[0], out.inputs['Surface'])
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, WALL_Y + 2.6, 6.4)); sp = bpy.context.object; sp.scale = (2.4, 5, 1); sp.rotation_euler.x = math.pi
    sp.data.materials.append(sky)
    light('AREA', (x, WALL_Y + 2.6, 6.2), 160, (0.6, 0.7, 1.0), 2.0, look=(x, WALL_Y + 2.6, 0))
    lamp = light('POINT', (x - 0.6, WALL_Y + 3.6, 1.2), 90, (1.0, 0.7, 0.4), 0.15, name='r2lamp')
    # Möbel/Gegenstände (einfache Formen), schweben ab 22.6 s nach oben, drehen sich
    rr = random.Random(7); items = []
    woods = pbr('r2wood', 'wood', (0.35, 0.2, 0.1), 0.6)
    cloth = pbr('r2cloth', None, (0.55, 0.12, 0.12), 0.9)
    pap = pbr('r2book', None, (0.2, 0.3, 0.55), 0.7)
    specs = [('table', (x, WALL_Y + 2.4, 0.4), (1.0, 0.6, 0.06), woods), ('chair', (x + 0.6, WALL_Y + 2.0, 0.45), (0.42, 0.42, 0.06), woods),
             ('chair2', (x - 0.65, WALL_Y + 2.9, 0.45), (0.42, 0.42, 0.06), woods), ('sofa', (x, WALL_Y + 4.4, 0.35), (1.8, 0.7, 0.5), cloth),
             ('box1', (x + 0.8, WALL_Y + 3.6, 0.2), (0.4, 0.4, 0.4), woods), ('box2', (x - 0.8, WALL_Y + 1.6, 0.15), (0.3, 0.3, 0.3), woods)]
    for k in range(10): specs.append((f'book{k}', (x + rr.uniform(-0.9, 0.9), WALL_Y + rr.uniform(1.3, 4.2), 0.05), (0.18, 0.25, 0.04), pap))
    for k in range(6): specs.append((f'cup{k}', (x + rr.uniform(-0.4, 0.4), WALL_Y + rr.uniform(2.2, 2.6), 0.48), (0.07, 0.07, 0.09), pbr(f'cupm{k}', None, (0.9, 0.9, 0.85), 0.3)))
    for name, loc, size, mat in specs:
        o = box(name, loc, size, mat, 0.01)
        bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')   # Drehung um eigene Mitte
        if name.startswith('chair'):
            box(name + 'b', (loc[0], loc[1] + 0.2, loc[2] + 0.25), (0.42, 0.05, 0.5), mat, 0.01, parent=o)
            for dx in (-0.18, 0.18):
                for dy in (-0.18, 0.18): box(name + 'l', (loc[0] + dx, loc[1] + dy, loc[2] / 2), (0.04, 0.04, loc[2]), mat, parent=o)
        if name == 'table':
            for dx in (-0.45, 0.45):
                for dy in (-0.25, 0.25): box('tl', (loc[0] + dx, loc[1] + dy, 0.2), (0.05, 0.05, 0.4), mat, parent=o)
        t0 = 22.6 + rr.uniform(0, 1.2); h = rr.uniform(1.0, 2.6); t1 = t0 + rr.uniform(3.0, 4.5)
        key(o, 'location', [(1, loc[2]), (F(t0), loc[2]), (F(t0 + 0.5), loc[2] + 0.12), (F(t1), loc[2] + h), (F(27.5), loc[2] + h), (F(27.5) + 1, loc[2])], index=2)
        rx, ry = rr.uniform(-2.5, 2.5), rr.uniform(-2.5, 2.5)
        key(o, 'rotation_euler', [(1, (0, 0, 0)), (F(t0), (0, 0, 0)), (F(t1), (rx, ry, rr.uniform(-1, 1))), (F(27.5), (rx, ry, 0)), (F(27.5) + 1, (0, 0, 0))])
    # Staubpartikel steigen auf
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, WALL_Y + 2.6, 0.02)); em_ = bpy.context.object; em_.scale = (2.2, 4.6, 1); em_.name = 'dust_em'
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.008, location=(0, 0, -30)); dust = bpy.context.object
    dust.data.materials.append(pbr('dustm', None, (0.8, 0.75, 0.65), 0.9))
    ps = em_.modifiers.new('dust', 'PARTICLE_SYSTEM').particle_system.settings
    ps.count = 1500; ps.frame_start = F(22.6); ps.frame_end = F(24.5); ps.lifetime = 140; ps.normal_factor = 0.8; ps.effector_weights.gravity = -0.15
    ps.render_type = 'OBJECT'; ps.instance_object = dust; ps.factor_random = 0.5
    em_.show_instancer_for_render = False
    # Tresortür öffnet wie in Folge 1 (Animation aus doors.py bleibt)


def room_mirror(S):
    """Raum 3: Spiegelsaal – unendliche Spiegelungen, aber kein Spiegelbild von dir; die Tür hinter dir fällt zu."""
    x = DOOR_X[2]; Y0, Y1 = WALL_Y + 0.3, WALL_Y + 4.6
    mir = bpy.data.materials.new('mirror'); nt, nd, lk = nodes(mir); out = n_(nd, 'ShaderNodeOutputMaterial')
    P = n_(nd, 'ShaderNodeBsdfPrincipled'); P.inputs['Metallic'].default_value = 1.0; P.inputs['Roughness'].default_value = 0.015
    P.inputs['Base Color'].default_value = (0.8, 0.84, 0.88, 1); lk.new(P.outputs[0], out.inputs['Surface'])
    for loc, sz in (((x - 1.15, (Y0 + Y1) / 2, 1.6), (0.04, Y1 - Y0, 3.2)), ((x + 1.15, (Y0 + Y1) / 2, 1.6), (0.04, Y1 - Y0, 3.2)), ((x, Y1, 1.6), (2.3, 0.04, 3.2))):
        box('mir', loc, sz, mir)
    tiles = bpy.data.materials.new('tiles'); nt, nd, lk = nodes(tiles); out = n_(nd, 'ShaderNodeOutputMaterial')
    Pt = n_(nd, 'ShaderNodeBsdfPrincipled'); Pt.inputs['Roughness'].default_value = 0.12
    ck = n_(nd, 'ShaderNodeTexChecker'); ck.inputs['Scale'].default_value = 6; ck.inputs['Color1'].default_value = (0.9, 0.9, 0.88, 1); ck.inputs['Color2'].default_value = (0.03, 0.03, 0.03, 1)
    tc = n_(nd, 'ShaderNodeTexCoord'); lk.new(tc.outputs['Object'], ck.inputs['Vector']); lk.new(ck.outputs['Color'], Pt.inputs['Base Color'])
    lk.new(Pt.outputs[0], out.inputs['Surface'])
    box('tilefloor', (x, (Y0 + Y1) / 2, 0.0), (2.3, Y1 - Y0, 0.04), tiles)
    box('mirceil', (x, (Y0 + Y1) / 2, 3.25), (2.3, Y1 - Y0, 0.06), pbr('mirc', None, (0.05, 0.05, 0.05), 0.6))
    # Lichtleiste + kleine Glühbirnen (unendlich gespiegelt)
    bm, be = emit_mat('bulbs', (1.0, 0.8, 0.55), 30.0)
    for k in range(6):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.04, location=(x, Y0 + 0.5 + k * 0.7, 3.05)); bpy.context.object.data.materials.append(bm)
    lt = light('AREA', (x, (Y0 + Y1) / 2, 3.1), 120, (1.0, 0.85, 0.65), 1.0, look=(x, (Y0 + Y1) / 2, 0), name='mirlight')
    seq = [(1, 30), (F(32.0), 30), (F(32.1), 3), (F(32.25), 28), (F(32.4), 1), (F(32.5), 24), (F(32.7), 0), (F(42), 0), (F(42) + 1, 30)]
    key(be.inputs['Strength'], 'default_value', seq, 'CONSTANT'); key(lt.data, 'energy', [(f, v * 4) for f, v in seq], 'CONSTANT')
    # Tür 3: öffnet, Kamera geht hinein, Tür fällt hinter ihr zu (im Spiegel zu sehen)
    piv = S['d3']; piv.animation_data_clear()
    key(piv, 'rotation_euler', [(1, 0), (F(28.0), 0), (F(29.0), math.radians(100)), (F(31.2), math.radians(100)), (F(31.55), 0.0), (F(33.0), 0.0)], index=2)


def trapdoor(S):
    """Twist: Hallenlichter aus (32.7 s), dann glüht warmes Licht durch die Fugen einer Falltür unter dir; sie klappt auf."""
    t_off = 32.7
    for l, em in S['sconces']:
        key(l.data, 'energy', [(1, 25), (F(t_off), 25), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 25)], 'CONSTANT')
        key(em.inputs['Strength'], 'default_value', [(1, 25), (F(t_off), 25), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 25)], 'CONSTANT')
    for b in S['beams']:
        key(b.data, 'energy', [(F(t_off), 1800), (F(t_off) + 1, 0), (F(42), 0), (F(42) + 1, 1800)], 'CONSTANT')
    floor = pbr('trapm', 'concrete', (0.25, 0.25, 0.26), 0.45, scale=0.4, bump=0.6, coat=0.35)
    pl = []
    for sg in (-1, 1):   # zwei Klappen, Scharniere an den Seiten x = ±0.7
        piv = link(bpy.data.objects.new(f'trap{sg}', None)); piv.location = (sg * 0.7, 0, 0)
        box('trapplate', (sg * 0.35, 0, -0.05), (0.69, 1.38, 0.1), floor, 0.005, parent=piv)
        key(piv, 'rotation_euler', [(1, 0), (F(36.4), 0), (F(38.0), sg * math.radians(-100)), (F(42), sg * math.radians(-100)), (F(42) + 1, 0)], index=1)
        pl.append(piv)
    # Schacht mit Treppe nach unten, warmes Licht
    shaft = pbr('shaft', 'brick', (0.3, 0.25, 0.2), 0.8, scale=0.6)
    for loc, sz in (((-0.75, 0, -2.0), (0.1, 1.5, 4.0)), ((0.75, 0, -2.0), (0.1, 1.5, 4.0)), ((0, 0.75, -2.0), (1.5, 0.1, 4.0)), ((0, -0.75, -2.0), (1.5, 0.1, 4.0))):
        box('shaftw', loc, sz, shaft)
    for k in range(10):
        box('step', (0, 0.55 - k * 0.12, -0.25 - k * 0.22), (1.3, 0.3, 0.06), pbr('stepm', 'wood', (0.3, 0.2, 0.1), 0.6))
    wl = light('POINT', (0, 0, -1.2), 0, (1.0, 0.65, 0.3), 0.3, name='traplight')
    key(wl.data, 'energy', [(1, 0), (F(34.5), 0), (F(34.9), 60), (F(36.0), 120), (F(37.2), 150), (F(38.0), 260), (F(42), 260), (F(42) + 1, 0)])
    sm, se = emit_mat('trapseam', (1.0, 0.55, 0.2), 0.0)   # glühende Fugen der Falltür, bevor sie aufgeht
    for loc, sz in (((0, 0, 0.004), (0.025, 1.4, 0.01)), ((0, 0.7, 0.004), (1.42, 0.025, 0.01)), ((0, -0.7, 0.004), (1.42, 0.025, 0.01)),
                    ((0.7, 0, 0.004), (0.025, 1.42, 0.01)), ((-0.7, 0, 0.004), (0.025, 1.42, 0.01))):
        so = box('seam', loc, sz, sm)
        key(so, 'hide_render', [(1, False), (F(36.45), True), (F(42) + 1, False)], 'CONSTANT')   # sonst Strich über dem offenen Schacht
    key(se.inputs['Strength'], 'default_value', [(1, 0), (F(33.9), 0), (F(34.1), 6), (F(34.25), 1), (F(34.5), 9), (F(36.3), 14), (F(36.6), 0), (F(42), 0)])
    gm, ge = emit_mat('trapglow', (1.0, 0.6, 0.25), 0.0)
    box('glowfloor', (0, 0, -3.9), (1.4, 1.4, 0.05), gm)
    key(ge.inputs['Strength'], 'default_value', [(1, 0), (F(34.5), 0), (F(35.5), 8), (F(38.9), 10), (F(42), 10), (F(42) + 1, 0)])


def build(case, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS
    S = {'trap': True}
    D.hall(S); D.door_beams(S); D.door_wood(S); D.door_vault(S); D.door_glass(S)
    door_hints(S); room_lasers(S); room_gravity(S); room_mirror(S); trapdoor(S)
    box('backwall_closed', (0, -10.5, 1.4), (1.2, 0.3, 2.8), pbr('bw', 'brick', (0.32, 0.27, 0.24), 0.85, scale=0.55))
    return D.setup_camera(sc, shot)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, n = build(case, shot); D.render_setup(a.pct, a.spp)
    D.render_frames(case, shot, a, f0, n)


if __name__ == '__main__':
    main()
