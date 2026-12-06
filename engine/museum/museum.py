"""MUSEUM OF THE 2020s (est. 3026) – ein Museum der Zukunft erklärt unsere Alltagsgegenstände, todernst und völlig falsch.
POV-Rundgang durch eine dunkle Halle: polierter Steinboden, Vitrinen aus Glas, Spots, Messingschilder. Blender/Cycles.

  python museum.py <shot> <out> <pct> <spp> --case <case.json> [--range a-b]
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'town')); sys.path.insert(0, str(HERE.parent / 'afterdark'))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import scene as S  # noqa: E402
import town as T  # noqa: E402

FPS = 30
def _font(*paths):
    for p in paths:
        if Path(p).exists(): return p
    return paths[-1]


FONT_SANS = _font('/usr/share/fonts/opentype/inter/Inter-Bold.otf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')
FONT_SERIF = _font('/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf', FONT_SANS)
SPACING = 4.2          # Abstand der Vitrinen entlang +Y
CASES = ['phone', 'usb', 'earbuds', 'fryer', 'viewer']
LABELS = {'phone': ('EXHIBIT 01', 'THE GLOWING RECTANGLE', 'c. 2007 – 2031 · worshipped 7 h / day'),
          'usb': ('EXHIBIT 02', 'THE DATA STICK', 'two sides · never fit on the first try'),
          'earbuds': ('EXHIBIT 03', 'EAR PEBBLES', 'meaning: "please do not speak to me"'),
          'fryer': ('EXHIBIT 04', 'THE CRISP ALTAR', 'every home had one · purpose unknown'),
          'viewer': ('EXHIBIT 05', 'THE VIEWER', '2026 · still scrolling · do not tap the glass')}


def M(name, col, rough=0.5, metal=0.0, coat=0.0, emit=None, emit_s=0.0):
    return T.pmat(name, col, rough, metal=metal, coat=coat, emit=emit, emit_s=emit_s)


def rbox(loc, size, m, name, bevel=0.0, parent=None, rot=(0, 0, 0)):
    o = S.cube(loc, tuple(s / 2 for s in size), m, name); o.rotation_euler = rot
    if bevel:
        b = o.modifiers.new('b', 'BEVEL'); b.width = bevel; b.segments = 6; b.limit_method = 'NONE'
        bpy.context.view_layer.objects.active = o; bpy.ops.object.shade_smooth()
    if parent: o.parent = parent
    return o


def text(body, loc, size, m, font=FONT_SANS, align='CENTER', rot=(math.radians(90), 0, 0), name='txt', extrude=0.0):
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = body; cu.size = size; cu.align_x = align; cu.align_y = 'CENTER'
    cu.font = bpy.data.fonts.load(font, check_existing=True); cu.extrude = extrude
    o = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(o); o.location = loc; o.rotation_euler = rot
    S.assign(o, m); return o


def glass_mat():
    m = bpy.data.materials.new('glass'); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); gl = nt.nodes.new('ShaderNodeBsdfGlass'); gl.inputs['IOR'].default_value = 1.45
    gl.inputs['Roughness'].default_value = 0.0; tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    lp = nt.nodes.new('ShaderNodeLightPath'); mx = nt.nodes.new('ShaderNodeMixShader'); fr = nt.nodes.new('ShaderNodeFresnel'); fr.inputs['IOR'].default_value = 1.45
    # dünnes Glas: fast durchsichtig, Spiegelung über Fresnel (keine Brechungsverzerrung)
    gls = nt.nodes.new('ShaderNodeBsdfGlossy'); gls.inputs['Roughness'].default_value = 0.0
    nt.links.new(fr.outputs[0], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gls.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])
    return m


# ---------------------------------------------------------------- Exponate
def phone(par):
    body = rbox((0, 0, 0.0), (0.16, 0.012, 0.32), M('phone_frame', (0.06, 0.06, 0.07), 0.25, 0.8), 'phone', 0.018, par)
    scr = bpy.data.materials.new('screen'); scr.use_nodes = True; nt = scr.node_tree; P = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.05, 0.12, 0.5, 1); cr.color_ramp.elements[1].color = (0.75, 0.25, 0.85, 1)
    nt.links.new(sep.outputs['Z'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], P.inputs['Emission Color']); P.inputs['Emission Strength'].default_value = 2.5
    P.inputs['Base Color'].default_value = (0.01, 0.01, 0.015, 1); P.inputs['Roughness'].default_value = 0.05; P.inputs['Coat Weight'].default_value = 1.0
    s = rbox((0, -0.0065, 0.0), (0.148, 0.002, 0.305), scr, 'screen', 0.012, par)
    text('09:41', (0, -0.009, 0.08), 0.045, M('clock', (1, 1, 1), 0.3, emit=(1, 1, 1), emit_s=3), FONT_SANS, name='clock').parent = par
    stand = rbox((0, 0.05, -0.17), (0.12, 0.1, 0.012), M('acryl', (0.9, 0.92, 0.95), 0.05, coat=1), 'stand', 0.004, par)
    return par


def usb(par):
    blue = M('usb_body', (0.1, 0.35, 0.9), 0.3, coat=0.8); steel = M('steel', (0.8, 0.8, 0.82), 0.18, 1.0)
    rbox((0, 0, 0.0), (0.08, 0.03, 0.2), blue, 'usb', 0.012, par)
    rbox((0, 0, 0.145), (0.05, 0.02, 0.09), steel, 'usbc', 0.002, par)
    for dx in (-0.012, 0.012): rbox((dx, -0.0101, 0.16), (0.01, 0.002, 0.012), M('hole', (0.02, 0.02, 0.02), 0.5), 'hole', 0, par)
    rbox((0, -0.016, -0.05), (0.03, 0.003, 0.03), M('led', (0.2, 1, 0.4), 0.3, emit=(0.2, 1, 0.4), emit_s=6), 'led', 0, par)
    for o in par.children: o.rotation_euler.x += 0.0
    par.rotation_euler = (0, math.radians(-25), 0)
    return par


def earbuds(par):
    w = M('bud', (0.95, 0.95, 0.96), 0.15, coat=1.0)
    case_ = rbox((0, 0.02, -0.06), (0.2, 0.08, 0.15), w, 'budcase', 0.03, par)
    rbox((0, 0.02, 0.025), (0.2, 0.08, 0.02), w, 'lidgap', 0.008, par)
    for k, (dx, rz) in enumerate(((-0.12, 0.5), (0.13, -0.6))):
        b = T.sphere((dx, -0.02, 0.07), (0.05, 0.045, 0.05), w, 32, 16, 'bud'); b.parent = par
        st = S.cyl((dx + 0.02 * (1 if k else -1), -0.02, 0.01), 0.016, 0.1, w, 24); st.rotation_euler = (0, rz * 0.4, 0); st.parent = par
        T.sphere((dx - 0.035 * (1 if k else -1), -0.045, 0.08), (0.02, 0.02, 0.02), M('mesh', (0.15, 0.15, 0.16), 0.6), 16, 8, 'tip').parent = par
    return par


def fryer(par):
    blk = M('fryer', (0.03, 0.03, 0.035), 0.35, coat=0.4)
    rbox((0, 0, 0.0), (0.3, 0.3, 0.34), blk, 'fryer', 0.06, par)
    rbox((0, -0.155, -0.06), (0.24, 0.03, 0.17), M('drawer', (0.06, 0.06, 0.065), 0.3), 'drawer', 0.02, par)
    rbox((0, -0.19, -0.06), (0.12, 0.05, 0.035), M('handle', (0.1, 0.1, 0.11), 0.35), 'handle', 0.012, par)
    d = S.cyl((0, -0.152, 0.1), 0.038, 0.02, M('dial', (0.75, 0.75, 0.78), 0.2, 1.0), 32); d.rotation_euler = (math.radians(90), 0, 0); d.parent = par
    rbox((0.075, -0.152, 0.1), (0.06, 0.004, 0.025), M('disp', (1, 0.4, 0.1), 0.3, emit=(1, 0.45, 0.1), emit_s=5), 'disp', 0, par)
    for dx in (-0.08, 0.0, 0.08): rbox((dx, 0.0, 0.172), (0.05, 0.2, 0.004), M('vent', (0.01, 0.01, 0.01), 0.6), 'vent', 0, par)
    return par


def viewer(par):
    return par   # leere Vitrine – das Exponat ist der Zuschauer


BUILD = {'phone': phone, 'usb': usb, 'earbuds': earbuds, 'fryer': fryer, 'viewer': viewer}


def vitrine(k, name, M_):
    y = SPACING * (k + 1)
    side = -1 if k % 2 == 0 else 1
    x = side * 0.0
    rbox((x, y, 0.5), (0.7, 0.7, 1.0), M_['plinth'], 'plinth', 0.01)
    rbox((x, y, 1.015), (0.72, 0.72, 0.03), M_['brass'], 'trim', 0.004)
    g = rbox((x, y, 1.33), (0.68, 0.68, 0.6), M_['glass'], 'glass', 0.0)
    g.visible_shadow = False
    rbox((x, y, 1.64), (0.7, 0.7, 0.025), M_['brass'], 'cap', 0.004)
    # Messingschild vorn
    plate = rbox((x, y - 0.356, 0.82), (0.5, 0.012, 0.2), M_['plate'], 'plate', 0.004)
    l1, l2, l3 = LABELS[name]
    text(l1, (x, y - 0.364, 0.885), 0.028, M_['brasst'], FONT_SANS, name='l1')
    text(l2, (x, y - 0.364, 0.835), 0.038, M_['brasst'], FONT_SERIF, name='l2')
    text(l3, (x, y - 0.364, 0.775), 0.02, M_['brasst'], FONT_SANS, name='l3')
    par = T.empty(f'ex_{name}', (x, y, 1.27)); BUILD[name](par)
    bottom = {'phone': 1.094, 'usb': 1.12, 'earbuds': 1.135, 'fryer': 1.1, 'viewer': 1.03}[name]
    if bottom > 1.04:
        wdt = 0.4 if name == 'fryer' else 0.26
        rbox((x, y, (1.03 + bottom) / 2), (wdt, wdt, bottom - 1.03), M_['riser'], 'riser', 0.004)
    if name == 'usb':
        S.cyl((x, y, 1.12), 0.005, 0.12, M_['glass2'], 12)
    lp = bpy.data.lights.new('platelight', 'AREA'); lp.energy = 2.0; lp.size = 0.3; lp.color = (1.0, 0.9, 0.75)
    lo = bpy.data.objects.new('platelight', lp); bpy.context.collection.objects.link(lo); lo.location = (x, y - 0.75, 1.05)
    lo.rotation_euler = (math.radians(70), 0, 0); lo.visible_glossy = False; lo.visible_camera = False
    # Spot von oben
    S.light('SPOT', (x, y - 0.25, 3.6), 420, (1.0, 0.92, 0.8), rot=(8, 0, 0), size=0.08, spot=28, name=f'spot{k}')
    L = bpy.data.lights.new('fill', 'AREA'); L.energy = 6; L.size = 0.4; L.color = (1.0, 0.95, 0.9)
    o = bpy.data.objects.new('fill', L); bpy.context.collection.objects.link(o); o.location = (x, y - 0.1, 1.62); o.rotation_euler = (0, 0, 0)
    o.visible_glossy = False
    return par


def hall(M_):
    S.world((0.0025, 0.0025, 0.003))
    fl = bpy.data.materials.new('floor'); fl.use_nodes = True; nt = fl.node_tree; P = nt.nodes['Principled BSDF']
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0; nz.inputs['Detail'].default_value = 8
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0.012, 0.012, 0.014, 1); cr.color_ramp.elements[1].color = (0.05, 0.048, 0.05, 1)
    nt.links.new(nz.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], P.inputs['Base Color'])
    P.inputs['Roughness'].default_value = 0.12; P.inputs['Coat Weight'].default_value = 0.6
    S.cube((0, 12, -0.01), (6, 30, 0.01), fl, 'floor')
    wall = M('wall', (0.035, 0.034, 0.036), 0.8)
    S.cube((-3.0, 12, 3), (0.05, 30, 3), wall, 'wl'); S.cube((3.0, 12, 3), (0.05, 30, 3), wall, 'wr')
    S.cube((0, 12, 4.6), (6, 30, 0.05), M('ceil', (0.01, 0.01, 0.012), 0.9), 'ceil')
    S.cube((0, SPACING * 6.2, 3), (6, 0.05, 3), wall, 'back')
    # Titel an der Rückwand + Lichtleiste
    text('MUSEUM OF THE 2020s', (0, SPACING * 6.2 - 0.08, 2.6), 0.42, M_['brass'], FONT_SERIF, name='title')
    text('EST. 3026  ·  ARTIFACTS OF THE EARLY DIGITAL HUMANS', (0, SPACING * 6.2 - 0.08, 2.15), 0.11, M_['brass'], FONT_SANS, name='sub')
    S.light('SPOT', (0, SPACING * 6.2 - 2.2, 4.3), 900, (1.0, 0.9, 0.75), rot=(-38, 0, 0), size=0.2, spot=40, name='titlespot')
    # Eingangsportal mit Titel (Hook-Bild)
    S.cube((0, 2.3, 4.05), (3.0, 0.15, 0.55), M('portal', (0.02, 0.02, 0.022), 0.5), 'portal')
    sign = M('sign', (1.0, 0.8, 0.5), 0.3, emit=(1.0, 0.78, 0.45), emit_s=4.0)
    text('MUSEUM OF THE 2020s', (0, 2.14, 4.12), 0.34, sign, FONT_SERIF, name='ptitle')
    text('EST. 3026', (0, 2.14, 3.78), 0.13, sign, FONT_SANS, name='psub')
    S.light('SPOT', (0, 0.3, 2.6), 260, (1.0, 0.9, 0.75), rot=(-62, 0, 0), size=0.2, spot=35, name='portalspot')
    # Bodenleuchten entlang der Wände (Linien)
    for sx in (-2.9, 2.9):
        S.cube((sx, 12, 0.02), (0.01, 30, 0.01), M('strip', (1, 0.8, 0.55), 0.3, emit=(1, 0.78, 0.5), emit_s=2.5), 'strip')
    # Bänke + Säulen für Tiefe
    for k in range(6):
        for sx in (-2.4, 2.4):
            S.cyl((sx, SPACING * (k + 0.5), 2.3), 0.22, 4.6, M('col', (0.06, 0.058, 0.06), 0.4), 32)


def dust(n=220, seed=4):
    rnd = random.Random(seed); m = M('dust', (1, 1, 1), 0.5, emit=(1.0, 0.93, 0.8), emit_s=1.8)
    motes = []
    for i in range(n):
        k = rnd.randrange(5); y = SPACING * (k + 1) + rnd.uniform(-0.6, 0.6)
        o = T.sphere((rnd.uniform(-0.5, 0.5), y, rnd.uniform(1.7, 3.4)), (0.003, 0.003, 0.003), m, 6, 3, 'dust'); o.visible_shadow = False
        motes.append((o, rnd.uniform(0, 6), rnd.uniform(0.01, 0.04)))
    return motes


def build(case, shot):
    S.reset(); sc = bpy.context.scene; sc.render.fps = FPS
    M_ = {'glass': glass_mat(), 'brass': M('brass', (0.95, 0.72, 0.38), 0.25, 1.0), 'plinth': M('plinth', (0.86, 0.85, 0.82), 0.5),
          'plate': M('plate', (0.012, 0.012, 0.014), 0.25), 'brasst': M('brasst', (0.95, 0.72, 0.38), 0.3, 1.0, emit=(1.0, 0.75, 0.4), emit_s=0.6), 'riser': M('riser', (0.92, 0.91, 0.88), 0.45),
          'glass2': M('acrylic', (0.9, 0.95, 1.0), 0.05, coat=1.0)}
    hall(M_)
    pars = {name: vitrine(k, name, M_) for k, name in enumerate(CASES)}
    motes = dust()
    n = int(round(shot['dur'] * FPS)) + 2
    cam = shot['cam']; k = CASES.index(cam['at']) if cam.get('at') in CASES else None
    yb = SPACING * (k + 1) if k is not None else 0
    def P(v): return Vector((v[0], v[1] + yb, v[2]))
    co = T.camera(tuple(P(cam['pos'])), tuple(P(cam['look'])), cam.get('lens', 40), cam.get('fstop', 2.8))
    p2 = cam.get('pos2', cam['pos']); l2 = cam.get('look2', cam['look'])
    prev = None
    for f in range(1, n + 1):
        u = (f - 1) / max(1, n - 1); e = u * u * (3 - 2 * u) if cam.get('ease', True) else u
        pos = P(cam['pos']).lerp(P(p2), e); lk = P(cam['look']).lerp(P(l2), e)
        sw = cam.get('sway', 0.006)
        pos += Vector((sw * math.sin(f * 0.07), sw * 0.6 * math.sin(f * 0.05 + 1), sw * math.sin(f * 0.09 + 2)))   # Hand-Kamera, ganz leicht
        q = (lk - pos).to_track_quat('-Z', 'Y')
        co.location = pos; co.rotation_euler = q.to_euler('XYZ', prev) if prev else q.to_euler('XYZ'); prev = co.rotation_euler.copy()
        co.data.dof.focus_distance = (lk - pos).length
        T.K(co, f, 'location'); T.K(co, f); co.data.keyframe_insert('dof.focus_distance', frame=f)
    # Exponat dreht sich langsam (Drehteller), Staub schwebt
    spin = shot.get('spin', 0.0)
    if k is not None and spin:
        par = pars[cam['at']]; r0 = par.rotation_euler.z
        par.rotation_euler.z = r0 - spin / 2; T.K(par, 1); par.rotation_euler.z = r0 + spin / 2; T.K(par, n)
    for o, ph, sp in motes:
        z0 = o.location.z
        o.location.z = z0; T.K(o, 1, 'location'); o.location.z = z0 - sp * n / FPS; o.location.x += 0.02 * math.sin(ph); T.K(o, n, 'location')
    return n


def render_shot(case, shot, out, f0, f1, pct, spp):
    n = build(case, shot)
    T.render_setup(pct, spp, shot.get('exposure', 0.4)); sc = bpy.context.scene
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.cycles.max_bounces = 6; sc.cycles.transparent_max_bounces = 8; sc.cycles.glossy_bounces = 3
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    for f in range(f0, min(f1, n) + 1):
        sc.frame_set(f); sc.render.filepath = str(out / f'{f:04d}.png'); bpy.ops.render.render(write_still=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range')
    a = ap.parse_args()
    case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot)
    f0, f1 = (map(int, a.range.split('-')) if a.range else (1, 99999))
    render_shot(case, shot, Path(a.out) / a.shot, f0, f1, a.pct, a.spp)


if __name__ == '__main__':
    main()
