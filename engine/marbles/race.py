"""MARBLE RUN – realistisches Murmelrennen (Blender/Cycles + Bullet-Physik), 9:16.

Lukas 05.12.: „realistischer, nicht Detektiv, was Neues“ -> Murmelrennen (erprobtes Viral-Format: Zuschauer wählen in
Sekunde 1 eine Farbe und schauen bis zum Ziel; Kommentare „meine Farbe hat gewonnen“).

  python race.py sim races/race_001.json --seeds 1-12     Physik rechnen, bestes Rennen wählen (Spannung)
  python race.py m01 out 67 32 --case races/race_001.json --range 1-30   Bilder rendern (GitHub, wie AFTER DARK)

Die Bahn wird für Simulation und Render aus derselben Beschreibung gebaut; gerendert wird aus den gespeicherten
Positionen (keine Physik in der Cloud -> alle Server sehen exakt dasselbe Rennen).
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
from mathutils import Vector, Quaternion, Euler  # noqa: E402
import scene as S  # noqa: E402

FPS = 30
R = 0.05                     # Murmel-Radius (Bahn ist entsprechend groß gebaut)
BW = 0.75                    # halbe Innenbreite
DEPTH = 0.062                # Abstand Murmelmitte -> Rück-/Glaswand
COLORS = [('RED', (0.75, 0.02, 0.015)), ('BLUE', (0.01, 0.12, 0.85)), ('GREEN', (0.02, 0.55, 0.07)),
          ('YELLOW', (0.95, 0.68, 0.02)), ('PURPLE', (0.35, 0.04, 0.65)), ('ORANGE', (0.95, 0.28, 0.01)),
          ('PINK', (0.95, 0.22, 0.45)), ('WHITE', (0.8, 0.8, 0.78))]
INTRO = 75                   # Frames bis die Klappe fällt (2,5 s „Pick your color“ + Countdown)
FINISH_Z = -8.62
TOP, BOTTOM = 1.3, -9.3


LAYOUT = 'classic'           # 'trapdoor' (ab Rennen 4): Falltür-Abkürzung kurz vor dem Ziel
TRAP_HINGE_X = 0.25          # Falltür: Scharnier rechts (stromabwärts), freies Ende links fällt nach unten
FEED_Z, FEED_ROT = -7.45, 10.0
TRAP_PERIOD, TRAP_OPEN = 42, (6, 5, 13, 5)   # Zyklus: zu, öffnen, offen, schließen (Frames)


def feed_z(x):
    return FEED_Z - math.tan(math.radians(FEED_ROT)) * (x + 0.1)


def trap_open(f):
    """0 = zu, 1 = ganz offen (periodisch nach dem Start)."""
    if f <= INTRO + 30: return 0.0
    c0, c1, c2, c3 = TRAP_OPEN; t = (f - INTRO - 30) % TRAP_PERIOD
    if t < c0: return 0.0
    t -= c0
    if t < c1: k = t / c1; return k * k * (3 - 2 * k)
    t -= c1
    if t < c2: return 1.0
    t -= c2
    if t < c3: k = 1 - t / c3; return k * k * (3 - 2 * k)
    return 0.0


def trap_angle(f):
    return math.radians(FEED_ROT) - math.radians(72) * trap_open(f)


def track(seed=0):
    if LAYOUT == 'trapdoor': return track_trapdoor()
    return track_classic()


def track_trapdoor():
    """Rennen 4+: Falltür -> Nagelfeld mit Stahl-Bumpern -> 3 Rampen mit Hügeln -> Drehkreuz -> 2. Nagelfeld -> 3 Rampen ->
    lange Zielrampe mit FALLTÜR (öffnet periodisch: Abkürzung direkt in den Zieltrichter) -> sonst Umweg über Rücklauf-Rampe."""
    P = []
    H = (TOP - BOTTOM) / 2; zc = (TOP + BOTTOM) / 2
    P.append(('board', 'back', (0, DEPTH + 0.012, zc), (BW + 0.12, 0.012, H), 0))
    P.append(('glass', 'glass', (0, -DEPTH - 0.004, zc), (BW + 0.12, 0.004, H), 0))
    for sx in (-1, 1): P.append(('rail', f'wall{sx}', (sx * (BW + 0.02), 0, zc), (0.02, DEPTH, H), 0))
    for sx in (-1, 1): P.append(('flap', 'flapR' if sx > 0 else 'flapL', (sx * BW, 0, -R - 0.014), (BW / 2, DEPTH, 0.014), 0))
    bumpers = {(2, 1), (4, 3), (6, 0), (6, 5), (8, 2), (8, 4)}
    for row in range(10):
        z = -0.36 - 0.17 * row; off = 0.0 if row % 2 == 0 else 0.1
        x = -BW + 0.16 + off; k = 0
        while x < BW - 0.15:
            if (row, k) in bumpers: P.append(('bump', f'bump{row}_{k}', (x, 0, z), (0.042, DEPTH, 0.042), 0))
            else: P.append(('peg', f'pega{row}_{x:.2f}', (x, 0, z), (0.017, DEPTH, 0.017), 0))
            x += 0.2; k += 1
    gap, ang = 0.22, 8.0
    for k, z in enumerate((-2.42, -3.07, -3.72)):
        left = k % 2 == 0; L = 2 * BW - gap; cx = (gap / 2) if left else (-gap / 2)
        P.append(('ramp', f'rampa{k}', (cx, 0, z), (L / 2, DEPTH, 0.014), -ang if left else ang))
    P.append(('spinner', 'spinner1', (-0.42, 0, -4.18), (0.27, DEPTH * 0.9, 0.016), 0))
    for row in range(6):
        z = -4.62 - 0.17 * row; off = 0.0 if row % 2 == 0 else 0.1
        x = -BW + 0.16 + off
        while x < BW - 0.15:
            P.append(('peg', f'pegb{row}_{x:.2f}', (x, 0, z), (0.017, DEPTH, 0.017), 0)); x += 0.2
    for k, z in enumerate((-5.72, -6.37, -7.02)):
        left = k % 2 == 0; L = 2 * BW - gap; cx = (gap / 2) if left else (-gap / 2)
        P.append(('ramp', f'rampb{k}', (cx, 0, z), (L / 2, DEPTH, 0.014), -ang if left else ang))
    # lange Zielrampe (fällt nach rechts ab) aus drei Teilen: A | FALLTÜR | B
    c = math.cos(math.radians(FEED_ROT))
    for nm, x0, x1 in (('feedA', -0.76, -0.055), ('feedB', TRAP_HINGE_X + 0.005, 0.62)):
        xm = (x0 + x1) / 2; P.append(('ramp', nm, (xm, 0, feed_z(xm)), ((x1 - x0) / 2 / c, DEPTH, 0.012), FEED_ROT))
    xm = (-0.05 + TRAP_HINGE_X) / 2
    P.append(('trap', 'trap', (xm, 0, feed_z(xm)), ((TRAP_HINGE_X + 0.05) / 2 / c, DEPTH, 0.012), FEED_ROT))
    P.append(('ramp', 'return', (0.53, 0, -7.98), (0.24, DEPTH, 0.012), -12))   # Umweg: Rücklauf nach links
    for sx in (-1, 1):
        P.append(('ramp', f'funnel{sx}', (sx * 0.42, 0, FINISH_Z + 0.33), (0.4, DEPTH, 0.012), -sx * 28))
    P.append(('ramp', 'tray', (0.0, 0, BOTTOM + 0.33), (BW + 0.01, DEPTH, 0.014), -3))
    return P


def track_classic(seed=0):
    """Bahn als Liste von Bauteilen: (art, name, loc, halbe Größe, Drehung um Y in Grad).
    Oben Falltür -> Nagelfeld -> 3 Zickzack-Rampen -> Drehkreuz -> 2. Nagelfeld -> 3 Rampen -> Drehkreuz -> Trichter -> Ziel."""
    P = []
    H = (TOP - BOTTOM) / 2; zc = (TOP + BOTTOM) / 2
    P.append(('board', 'back', (0, DEPTH + 0.012, zc), (BW + 0.12, 0.012, H), 0))
    P.append(('glass', 'glass', (0, -DEPTH - 0.004, zc), (BW + 0.12, 0.004, H), 0))
    for sx in (-1, 1): P.append(('rail', f'wall{sx}', (sx * (BW + 0.02), 0, zc), (0.02, DEPTH, H), 0))
    for sx in (-1, 1): P.append(('flap', 'flapR' if sx > 0 else 'flapL', (sx * BW, 0, -R - 0.014), (BW / 2, DEPTH, 0.014), 0))   # Falltür, Scharnier an der Wand

    def plinko(tag, z0, rows):
        for row in range(rows):
            z = z0 - 0.17 * row; off = 0.0 if row % 2 == 0 else 0.1
            x = -BW + 0.16 + off
            while x < BW - 0.15:
                P.append(('peg', f'peg{tag}{row}_{x:.2f}', (x, 0, z), (0.017, DEPTH, 0.017), 0)); x += 0.2

    def ramps(tag, zs, first_left=True):
        gap, ang = 0.22, 8.0
        for k, z in enumerate(zs):
            left = (k % 2 == 0) == first_left
            L = 2 * BW - gap; cx = (gap / 2) if left else (-gap / 2)
            P.append(('ramp', f'ramp{tag}{k}', (cx, 0, z), (L / 2, DEPTH, 0.014), -ang if left else ang))

    plinko('a', -0.36, 11)
    ramps('a', (-2.42, -3.07, -3.72))                       # Ausgang links
    P.append(('spinner', 'spinner1', (-0.42, 0, -4.18), (0.27, DEPTH * 0.9, 0.016), 0))
    plinko('b', -4.62, 6)
    ramps('b', (-5.72, -6.37, -7.02))                       # Ausgang links
    P.append(('ramp', 'feed', (-0.1, 0, -7.5), (0.68, DEPTH, 0.012), 14))   # fällt nach rechts ab
    P.append(('spinner', 'spinner2', (0.4, 0, -7.85), (0.27, DEPTH * 0.9, 0.016), 0))
    for sx in (-1, 1):
        P.append(('ramp', f'funnel{sx}', (sx * 0.42, 0, FINISH_Z + 0.33), (0.4, DEPTH, 0.012), -sx * 28))
    P.append(('ramp', 'tray', (0.0, 0, BOTTOM + 0.33), (BW + 0.01, DEPTH, 0.014), -3))
    return P


def spinner_angle(f, name='spinner1'):
    return math.radians((-(f - 1) if name == 'spinner1' else (f - 1)) * 7.0)   # Grad pro Frame, gegenläufig


def flap_angle(f, sx):
    """Falltür: zwei Klappen schwingen an der Wand nach unten (gleichzeitiger, fairer Start)."""
    if f <= INTRO: return 0.0
    k = min(1.0, (f - INTRO) / 7.0); return -sx * math.radians(92) * k * k


# ---------------------------------------------------------------- Simulation
def _pivot(o, loc, name):
    """Klappe so verschieben, dass ihr Drehpunkt (Ursprung) an der Wand liegt."""
    from mathutils import Matrix
    sx = 1 if name.endswith('R') else -1
    o.data.transform(Matrix.Translation((-sx * BW / 2, 0, 0)))
    o.location = loc
def _trap_pivot(o, loc, hs):
    """Falltür so verschieben, dass ihr Ursprung am Scharnier (rechtes Ende) liegt."""
    from mathutils import Matrix
    o.data.transform(Matrix.Translation((-hs[0], 0, 0)))
    a = math.radians(FEED_ROT)
    o.location = (loc[0] + hs[0] * math.cos(a), loc[1], loc[2] - hs[0] * math.sin(a))


def _rb(o, kind, shape, fr=0.35, rest=0.4, kin=False):
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.rigidbody.object_add(type=kind)
    rb = o.rigid_body; rb.collision_shape = shape; rb.friction = fr; rb.restitution = rest
    rb.use_margin = True; rb.collision_margin = 0.001
    if kin: rb.kinematic = True
    o.select_set(False)
    return rb


def build_physics(seed):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    bpy.ops.rigidbody.world_add(); w = sc.rigidbody_world
    w.substeps_per_frame = 40; w.solver_iterations = 40; w.point_cache.frame_start = 1; w.point_cache.frame_end = 1500
    rnd = random.Random(seed)
    for kind, name, loc, hs, rot in track():
        if kind in ('peg', 'bump', 'hill'):
            o = S.cyl(loc, hs[0], hs[1] * 2, None, 16, rot=(math.radians(90), 0, 0)); o.name = name
            _rb(o, 'PASSIVE', 'CYLINDER', 0.2, {'peg': 0.55, 'bump': 0.75, 'hill': 0.3}[kind])
        elif kind == 'trap':
            o = S.cube(loc, hs, None, name); _trap_pivot(o, loc, hs); o.rotation_euler = (0, trap_angle(1), 0)
            _rb(o, 'PASSIVE', 'CONVEX_HULL', 0.25, 0.3, kin=True)
            for f in range(1, 1201):
                o.rotation_euler = (0, trap_angle(f), 0); o.keyframe_insert('rotation_euler', frame=f)
        elif kind == 'spinner':
            o = S.cube(loc, (hs[0], hs[1], hs[2]), None, name)
            o2 = S.cube(loc, (hs[2], hs[1], hs[0]), None, name + 'b')
            o2.select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.join(); o.select_set(False)
            _rb(o, 'PASSIVE', 'MESH', 0.3, 0.3, kin=True)
            for f in range(1, 1201, 2):
                o.rotation_euler = (0, spinner_angle(f, name), 0); o.keyframe_insert('rotation_euler', frame=f)
            for fc in o.animation_data.action.fcurves if hasattr(o.animation_data.action, 'fcurves') else []:
                for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
        else:
            o = S.cube(loc, hs, None, name); o.rotation_euler = (0, math.radians(rot), 0)
            if kind == 'flap':
                _pivot(o, loc, name)
                _rb(o, 'PASSIVE', 'CONVEX_HULL', 0.5, 0.1, kin=True)
                sx = 1 if name.endswith('R') else -1
                for f in (1, INTRO, *range(INTRO + 1, INTRO + 10)):
                    o.rotation_euler = (0, flap_angle(f, sx), 0); o.keyframe_insert('rotation_euler', frame=f)
            else:
                _rb(o, 'PASSIVE', 'BOX', 0.02 if kind in ('glass', 'board') else 0.25, 0.35)
    order = list(range(8)); rnd.shuffle(order)
    balls = []
    for i in range(8):
        x = -0.49 + i * 0.14 + rnd.uniform(-0.025, 0.025)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=R, location=(x, 0, 0), segments=24, ring_count=12); b = bpy.context.object
        b.name = f'ball{i}'
        rb = _rb(b, 'ACTIVE', 'SPHERE', 0.25, 0.45); rb.mass = 0.25; rb.linear_damping = 0.02; rb.angular_damping = 0.08
        balls.append((b, order[i]))
    return balls


def simulate(seed, max_f=1200):
    balls = build_physics(seed); sc = bpy.context.scene
    frames = []; fin = {}
    for f in range(1, max_f + 1):
        sc.frame_set(f)
        row = []
        for b, ci in balls:
            m = b.matrix_world; p = m.to_translation(); q = m.to_quaternion()
            row.append([round(p.x, 4), round(p.y, 4), round(p.z, 4), round(q.w, 4), round(q.x, 4), round(q.y, 4), round(q.z, 4)])
            if ci not in fin and p.z < FINISH_Z and abs(p.x) < 0.2: fin[ci] = f
        frames.append(row)
        if len(fin) == 8 and f > max(fin.values()) + 50: break
    colors = [ci for _, ci in balls]
    return {'seed': seed, 'colors': colors, 'frames': frames, 'finish': fin}


def score(res):
    """Spannung: Führungswechsel, knappes Ziel, alle im Ziel, Rennlänge 10–16 s."""
    fr, cols, fin = res['frames'], res['colors'], res['finish']
    if len(fin) < 8: return -1, {}
    lead, changes, last = None, 0, -99
    for f in range(INTRO + 10, min(fin.values())):
        zs = [p[2] for p in fr[f - 1]]; i = zs.index(min(zs)); c = cols[i]
        if c != lead and f - last > 15:
            if lead is not None: changes += 1
            lead, last = c, f
    order = sorted(fin, key=fin.get); t1, t2 = fin[order[0]], fin[order[1]]
    race_s = (t1 - INTRO) / FPS
    s = changes * 2 + (6 if t2 - t1 <= 8 else 3 if t2 - t1 <= 20 else 0) - (8 if not 9 <= race_s <= 18 else 0)
    if lead == order[0] and changes == 0: s -= 4
    info = {'changes': changes, 'gap_frames': t2 - t1, 'race_s': round(race_s, 1), 'winner': COLORS[order[0]][0]}
    if LAYOUT == 'trapdoor':
        used = trap_users(res); info['trap'] = [COLORS[c][0] for c in used]
        # Spitze, als die erste Murmel die Zielrampe erreicht (vor der Falltür)
        f_feed = next((f for f in range(INTRO, len(fr)) if min(p[2] for p in fr[f - 1]) < -7.25), None)
        lead_before = cols[[p[2] for p in fr[f_feed - 1]].index(min(p[2] for p in fr[f_feed - 1]))] if f_feed else None
        info['lead_before_trap'] = COLORS[lead_before][0] if lead_before is not None else None
        s += (5 if order[0] in used else 0) + (4 if lead_before is not None and lead_before != order[0] else 0)
        s -= 6 if not used else 0
        s -= 3 if len(used) > 5 else 0
    return s, info


def trap_users(res):
    """Farben, die durch die Falltür gefallen sind (unterhalb der Zielrampe links vom Scharnier)."""
    used = []
    for f, row in enumerate(res['frames']):
        for i, p in enumerate(row):
            ci = res['colors'][i]
            if ci not in used and -0.12 < p[0] < 0.2 and -7.85 < p[2] < -7.56: used.append(ci)
    return used


# ---------------------------------------------------------------- Kamera + Bildschirm-Positionen
def camera_path(res):
    """Kamera folgt der Spitze (x und z geglättet), nah genug, dass die Murmeln groß im Bild sind."""
    fr = res['frames']; n = len(fr); out = []
    sx_, sz_ = 0.0, -0.05
    for f in range(n):
        ps = sorted(fr[f], key=lambda p: p[2]); lead = ps[0]; second = ps[1]
        tx = 0.85 * lead[0] + 0.15 * second[0]; tz = 0.8 * lead[2] + 0.2 * second[2] - 0.2
        if f < INTRO:
            k = f / INTRO; d = 3.0 - 0.25 * k; cx, cz = 0.0, -0.05
            sx_, sz_ = 0.0, -0.05
        else:
            k = min(1.0, (f - INTRO) / 15); e = k * k * (3 - 2 * k)
            sx_ += (tx - sx_) * 0.1; sz_ += (min(tz, -0.05) - sz_) * 0.15
            d = 3.0 + (2.35 - 3.0) * e
            cx = sx_ * e; cz = -0.05 + (sz_ + 0.05) * e
        lim = BW + 0.1 - d * 0.205
        cx = max(-lim, min(lim, cx)); cz = max(min(cz, -0.05), BOTTOM + d * 0.36 + 0.1)
        out.append([round(cx, 4), round(-d, 4), round(cz, 4)])
    return out


# ---------------------------------------------------------------- Render
def wood_mat(name, c1, c2, scale=3.0, rough=0.45):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1, 1, 12)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    wv = nt.nodes.new('ShaderNodeTexWave'); wv.wave_type = 'RINGS'; wv.inputs['Scale'].default_value = scale
    wv.inputs['Distortion'].default_value = 6; wv.inputs['Detail'].default_value = 3; nt.links.new(mp.outputs['Vector'], wv.inputs['Vector'])
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 40; nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (*c1, 1); ramp.color_ramp.elements[1].color = (*c2, 1)
    mix = nt.nodes.new('ShaderNodeMath'); mix.operation = 'ADD'
    nt.links.new(wv.outputs['Fac'], mix.inputs[0]); mix.inputs[1].default_value = 0.0
    nt.links.new(mix.outputs[0], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = rough; P.inputs['Coat Weight'].default_value = 0.25
    bb = nt.nodes.new('ShaderNodeBump'); bb.inputs['Strength'].default_value = 0.08
    nt.links.new(nz.outputs['Fac'], bb.inputs['Height']); nt.links.new(bb.outputs['Normal'], P.inputs['Normal'])
    return m


def marble_mat(name, col):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    P.inputs['Base Color'].default_value = (*col, 1); P.inputs['Roughness'].default_value = 0.04
    P.inputs['Transmission Weight'].default_value = 0.12; P.inputs['IOR'].default_value = 1.52
    P.inputs['Coat Weight'].default_value = 1.0; P.inputs['Coat Roughness'].default_value = 0.02
    # Wirbel im Glas (wie echte Murmeln): Rauschen mischt hellere Schlieren ein
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 9
    nz.inputs['Distortion'].default_value = 4; nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = 0.45; ramp.color_ramp.elements[1].position = 0.62
    ramp.color_ramp.elements[0].color = (*col, 1); ramp.color_ramp.elements[1].color = tuple(min(1, c * 1.25 + 0.06) for c in col) + (1,)
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], P.inputs['Base Color'])
    return m


def hazard_mat():
    """Rot-gelbe Warnstreifen für die Falltür."""
    m = bpy.data.materials.new('hazard'); m.use_nodes = True; nt = m.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); wv = nt.nodes.new('ShaderNodeTexWave'); wv.wave_profile = 'SAW'
    wv.inputs['Scale'].default_value = 7.0; nt.links.new(tc.outputs['Object'], wv.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].color = (0.75, 0.03, 0.02, 1); ramp.color_ramp.elements[1].position = 0.5
    ramp.color_ramp.elements[1].color = (0.95, 0.72, 0.03, 1)
    nt.links.new(wv.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = 0.35; P.inputs['Coat Weight'].default_value = 0.5
    return m


def build_render(data):
    global LAYOUT
    LAYOUT = data.get('layout', 'classic')
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    ply = wood_mat('walnut', (0.06, 0.035, 0.02), (0.13, 0.075, 0.04), 2.5, 0.4)
    beech = wood_mat('beech', (0.62, 0.45, 0.28), (0.74, 0.57, 0.38), 6.0, 0.35)
    brass = S.mat('brass', **{'Base Color': (0.85, 0.62, 0.3, 1), 'Metallic': 1.0, 'Roughness': 0.22})
    steel = S.mat('steel', **{'Base Color': (0.7, 0.7, 0.72, 1), 'Metallic': 1.0, 'Roughness': 0.18})
    glass = S.mat('acryl', **{'Base Color': (1, 1, 1, 1), 'Roughness': 0.02, 'Transmission Weight': 1.0, 'IOR': 1.49, 'Alpha': 0.25})
    red = S.mat('spinner', **{'Base Color': (0.6, 0.04, 0.02, 1), 'Roughness': 0.3, 'Coat Weight': 0.6})
    objs = {}
    for kind, name, loc, hs, rot in track():
        if kind in ('peg', 'bump', 'hill'):
            o = S.cyl(loc, hs[0], hs[1] * 2, {'peg': brass, 'bump': steel, 'hill': beech}[kind], 32, rot=(math.radians(90), 0, 0))
        elif kind == 'trap':
            o = S.cube(loc, hs, hazard_mat(), name); _trap_pivot(o, loc, hs)
        elif kind == 'spinner':
            o = S.cube(loc, hs, red, name); o2 = S.cube(loc, (hs[2], hs[1], hs[0]), red, name + 'b')
            o2.parent = o; o2.location = (0, 0, 0)
            S.cyl(loc, 0.035, DEPTH * 2.1, steel, 24, rot=(math.radians(90), 0, 0))
        elif kind == 'glass':
            o = S.cube(loc, hs, glass, name); o.visible_shadow = False
        else:
            o = S.cube(loc, hs, ply if kind == 'board' else beech, name); o.rotation_euler = (0, math.radians(rot), 0)
            if kind == 'flap': _pivot(o, loc, name)
        objs[name] = o
    # Ziellinie (Schachbrett-Streifen auf der Rückwand) + Startnummern
    chk = bpy.data.materials.new('checker'); chk.use_nodes = True; nt = chk.node_tree; P = nt.nodes['Principled BSDF']
    ct = nt.nodes.new('ShaderNodeTexChecker'); ct.inputs['Scale'].default_value = 20; ct.inputs['Color1'].default_value = (0.9, 0.9, 0.9, 1)
    ct.inputs['Color2'].default_value = (0.02, 0.02, 0.02, 1); nt.links.new(ct.outputs['Color'], P.inputs['Base Color'])
    S.cube((0, DEPTH - 0.0005, FINISH_Z), (0.25, 0.0005, 0.04), chk, 'finish')
    paint = S.mat('paint', **{'Base Color': (0.92, 0.88, 0.8, 1), 'Roughness': 0.5})
    for txt, z, size in (('START', 0.32, 0.16), ('FINISH', FINISH_Z - 0.16, 0.09)):
        S.text3d(txt, (0, DEPTH - 0.001, z), size, paint, rot=(90, 0, 0))
    if LAYOUT == 'trapdoor':
        xm = (-0.05 + TRAP_HINGE_X) / 2
        S.text3d('TRAPDOOR', (xm, DEPTH - 0.001, feed_z(xm) + 0.2), 0.07, paint, rot=(90, 0, 0))
        S.text3d('SHORTCUT', (0.05, DEPTH - 0.001, -7.95), 0.045, paint, rot=(90, 0, 0))
        lm = bpy.data.materials.new('warn'); lm.use_nodes = True; nt = lm.node_tree
        em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (1.0, 0.08, 0.02, 1); em.inputs['Strength'].default_value = 0.0
        nt.links.new(em.outputs['Emission'], nt.nodes['Material Output'].inputs['Surface'])
        for k, lx in enumerate((xm - 0.24, xm + 0.24)):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.022, location=(lx, DEPTH - 0.005, feed_z(xm) + 0.2), segments=24, ring_count=12)
            S.assign(bpy.context.object, lm); bpy.ops.object.shade_smooth()
        objs['_warn'] = em
    # Raum dahinter (Werkstatt, unscharf) + Licht
    S.cube((0, 3.5, -3), (8, 0.05, 8), S.mat('room', **{'Base Color': (0.16, 0.15, 0.14, 1), 'Roughness': 0.9}))
    S.cube((0, 0, BOTTOM - 0.1), (8, 6, 0.05), S.mat('floor', **{'Base Color': (0.08, 0.075, 0.07, 1), 'Roughness': 0.7}))
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.05, 0.05, 0.055, 1)
    for k, z in enumerate(range(0, -10, -2)):
        S.light('AREA', (-2.2, -2.6, z + 0.8), 200, (1.0, 0.95, 0.88), rot=(70, 0, -45), size=2.2, name=f'key{k}')
        S.light('AREA', (2.4, -2.2, z + 0.4), 70, (0.85, 0.92, 1.0), rot=(70, 0, 45), size=2.5, name=f'fill{k}')
    S.light('AREA', (0, -1.0, TOP + 1.2), 300, (1.0, 0.9, 0.75), rot=(25, 0, 0), size=3.0, name='top')
    # Murmeln
    balls = []
    for i, ci in enumerate(data['colors']):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=R, location=(0, 0, 0), segments=48, ring_count=24); b = bpy.context.object
        bpy.ops.object.shade_smooth(); S.assign(b, marble_mat(f'm{ci}', COLORS[ci][1])); b.rotation_mode = 'QUATERNION'
        balls.append(b)
    cam = bpy.data.cameras.new('cam'); cam.lens = 50; cam.dof.use_dof = True; cam.dof.aperture_fstop = 5.6
    co = S.link(bpy.data.objects.new('cam', cam)); sc.camera = co
    return balls, co, objs


def key_frame(data, balls, co, objs, f):
    fr = data['frames'][min(f, len(data['frames'])) - 1]
    for b, p in zip(balls, fr):
        b.location = p[:3]; b.rotation_quaternion = Quaternion(p[3:]); b.keyframe_insert('location', frame=f); b.keyframe_insert('rotation_quaternion', frame=f)
    cx, cy, cz = data['camera'][min(f, len(data['camera'])) - 1]
    co.location = (cx, cy, cz); co.rotation_euler = (math.radians(90), 0, 0); co.keyframe_insert('location', frame=f); co.keyframe_insert('rotation_euler', frame=f)
    co.data.dof.focus_distance = abs(cy) + 0.0; co.data.keyframe_insert('dof.focus_distance', frame=f)
    for nm in [n for n in objs if n.startswith('spinner') and not n.endswith('b')]:
        sp = objs[nm]; sp.rotation_euler = (0, spinner_angle(f, nm), 0); sp.keyframe_insert('rotation_euler', frame=f)
    if 'trap' in objs:
        tr = objs['trap']; tr.rotation_euler = (0, trap_angle(f), 0); tr.keyframe_insert('rotation_euler', frame=f)
        em = objs['_warn']; em.inputs['Strength'].default_value = 60.0 * trap_open(f) + (6.0 if trap_open(f) == 0 else 0)
        em.inputs['Strength'].keyframe_insert('default_value', frame=f)
    for sx in (-1, 1):
        fl = objs['flapR' if sx > 0 else 'flapL']; fl.rotation_euler = (0, flap_angle(f, sx), 0); fl.keyframe_insert('rotation_euler', frame=f)


def render_range(data, out, f0, f1, pct, spp):
    balls, co, objs = build_render(data)
    for f in range(max(1, f0 - 1), f1 + 2): key_frame(data, balls, co, objs, f)
    sc = bpy.context.scene; sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
    sc.render.use_persistent_data = True
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        S.render(out / f'{f:04d}.png', pct, spp, exposure=0.0)


def screen_positions(data, f):
    """Bildschirmposition (0..1) jeder Murmel in Frame f (für Namensschilder im Intro)."""
    from bpy_extras.object_utils import world_to_camera_view
    S.reset(); sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
    cam = bpy.data.cameras.new('c'); cam.lens = 50; co = S.link(bpy.data.objects.new('c', cam)); sc.camera = co
    cx, cy, cz = data['camera'][f - 1]; co.location = (cx, cy, cz); co.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.view_layer.update()
    out = []
    for p in data['frames'][f - 1]:
        v = world_to_camera_view(sc, co, Vector(p[:3])); out.append([round(v.x, 4), round(1 - v.y, 4)])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shot'); ap.add_argument('out', nargs='?'); ap.add_argument('pct', nargs='?', type=int, default=67)
    ap.add_argument('spp', nargs='?', type=int, default=32)
    ap.add_argument('--case'); ap.add_argument('--range'); ap.add_argument('--seeds', default='1-8')
    ap.add_argument('--layout', default='classic')
    a = ap.parse_args()
    global LAYOUT
    LAYOUT = a.layout
    if a.shot == 'sim':
        lo, hi = map(int, a.seeds.split('-')); best = None
        for sd in range(lo, hi + 1):
            res = simulate(sd); sc_, info = score(res)
            print(f'seed {sd}: score {sc_} {info}', flush=True)
            if best is None or sc_ > best[0]: best = (sc_, res, info)
        res = best[1]; n_end = sorted(res['finish'].values())[2] + 80   # bis kurz nach Platz 3
        res['frames'] = res['frames'][:n_end]
        while len(res['frames']) < n_end: res['frames'].append(res['frames'][-1])
        res['camera'] = camera_path(res); res['info'] = best[2]
        res['layout'] = LAYOUT
        res['names'] = [COLORS[c][0] for c in res['colors']]; res['rgb'] = [COLORS[c][1] for c in res['colors']]
        res['labels_intro'] = screen_positions(res, INTRO - 10)
        res['shots'] = [{'shot': 'm01', 'anim': True, 'dur': round(len(res['frames']) / FPS, 3)}]
        Path(a.out).write_text(json.dumps(res, separators=(',', ':')))
        print('gewählt:', best[2], 'Frames', len(res['frames']))
        return
    data = json.loads(Path(a.case).read_text())
    f0, f1 = (map(int, a.range.split('-')) if a.range else (1, len(data['frames'])))
    render_range(data, Path(a.out) / a.shot, f0, min(f1, len(data['frames'])), a.pct, a.spp)


if __name__ == '__main__':
    main()
