"""ESCAPE – „Kann der Ball entkommen?“: ein Ball springt in drehenden Neon-Ringen mit Lücke. Jeder Aufprall spielt den
nächsten Ton einer Melodie (gemeinfrei), fliegt er durch eine Lücke, zerspringt der Ring. 2D (pycairo), kein Blender –
rendert in wenigen Minuten, auch direkt in ad-publish.

  python escape.py <case.json> <out.mp4> [--preview]     (--preview: 1/3 Auflösung, schnell)
"""
import argparse
import colorsys
import json
import math
import random
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import cairo
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import assemble as A  # noqa: E402

W, H, FPS, SUB = 1080, 1920, 30, 10
CX, CY = W / 2, H * 0.52

# Grieg „In der Halle des Bergkönigs“ (gemeinfrei) – Thema, wird bei jeder Wiederholung einen Halbton höher
MOUNTAIN = [59, 61, 62, 64, 66, 62, 66, 65, 61, 65, 64, 60, 64, 59, 61, 62, 64, 66, 62, 66, 71, 69, 66, 62, 66, 69]
SONGS = {'mountain': MOUNTAIN}


# ---------------------------------------------------------------- Simulation
def simulate(c, seed):
    rnd = random.Random(seed)
    n = c.get('rings', 24); r0, dr = c.get('r0', 78), c.get('dr', 17.5); br = c.get('ball', 13.0)
    g = c.get('gravity', 1100.0)
    rings = []
    for k in range(n):
        R = r0 + k * dr
        rings.append({'R': R, 'w': (0.75 + 0.035 * k) * (1 if k % 2 == 0 else -1) * c.get('spin', 1.0),
                      'th0': rnd.uniform(0, 2 * math.pi), 'gap': max(c.get('gap_min', 0.42), c.get('gap_px', 92) / R),
                      'col': colorsys.hsv_to_rgb((k / n * 0.85 + c.get('hue0', 0.0)) % 1, 0.75, 1.0)})
    p = np.array([0.0, 0.0]); a0 = rnd.uniform(0, 2 * math.pi); v = np.array([math.cos(a0), math.sin(a0)]) * 520
    t = 0.0; cur = 0; dt = 1 / (FPS * SUB); ev = []; traj = []; maxt = c.get('max_time', 75)
    while t < maxt:
        for _ in range(SUB):
            v[1] += g * dt; p = p + v * dt; t += dt
            if cur < n:
                R = rings[cur]['R']; d = np.hypot(*p)
                if d + br >= R - 3:
                    ang = math.atan2(p[1], p[0]); th = rings[cur]['th0'] + rings[cur]['w'] * t
                    rel = (ang - th + math.pi) % (2 * math.pi) - math.pi
                    if abs(rel) < rings[cur]['gap'] / 2 - br / R * 0.6:
                        ev.append(('break', t, cur, ang)); rings[cur]['broken'] = t; cur += 1
                    else:
                        nn = p / d; vn = v @ nn
                        if vn > 0:
                            v = v - 2 * vn * nn
                            sp = np.hypot(*v); want = max(sp * c.get('boost', 1.005), c.get('vmin', 640))
                            v = v / sp * min(want, c.get('vmax', 1500))
                            # kleiner Dreh-Impuls vom Ring (sonst endlos senkrecht)
                            tang = np.array([-nn[1], nn[0]]); v += tang * rings[cur]['w'] * R * 0.08
                            ev.append(('bounce', t, cur, ang))
                        p = nn * (R - 3 - br - 0.01)
        traj.append((t, p.copy(), cur))
        if cur >= n and np.hypot(*p) > max(W, H): break
        if cur >= n and t > ev[-1][1] + 2.6: break
    return rings, ev, traj, t


def find_seed(c):
    lo, hi = c.get('target', [44, 56]); best = None
    for s in range(c.get('seed', 1), c.get('seed', 1) + 400):
        rings, ev, traj, T = simulate(c, s)
        broke = sum(1 for e in ev if e[0] == 'break'); bounces = sum(1 for e in ev if e[0] == 'bounce')
        if broke == len(rings) and lo <= T <= hi and bounces >= 60:
            print(f'Seed {s}: {T:.1f} s, {bounces} Aufpralle'); return s
        if broke == len(rings) and (best is None or abs(T - (lo + hi) / 2) < abs(best[1] - (lo + hi) / 2)): best = (s, T)
    print('Kein Seed im Zielbereich, nehme', best); return best[0]


# ---------------------------------------------------------------- Bild
def text(cr, s, x, y, size, rgb=(1, 1, 1), anchor='c', weight=cairo.FONT_WEIGHT_BOLD, outline=0.0):
    cr.select_font_face('Inter Display Black', cairo.FONT_SLANT_NORMAL, weight); cr.set_font_size(size)
    e = cr.text_extents(s); x0 = x - e.width / 2 - e.x_bearing if anchor == 'c' else x
    cr.move_to(x0, y); cr.text_path(s)
    if outline:
        cr.set_source_rgba(0, 0, 0, 0.85); cr.set_line_width(outline); cr.stroke_preserve()
    cr.set_source_rgb(*rgb); cr.fill()


def render(c, rings, ev, traj, T, fh, scale=1.0):
    w, h = int(W * scale), int(H * scale)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); cr = cairo.Context(surf)
    rnd = random.Random(5); n = len(rings)
    frags = []                                   # Bruchstücke: [t0, ang, R, col, vx, vy, spin]
    for e in ev:
        if e[0] == 'break':
            k = e[2]; R = rings[k]['R']; th = rings[k]['th0'] + rings[k]['w'] * e[1]; gp = rings[k]['gap']
            m = 14
            for j in range(m):
                a = th + gp / 2 + (2 * math.pi - gp) * (j + 0.5) / m
                sp = rnd.uniform(150, 420)
                frags.append((e[1], a, (2 * math.pi - gp) / m * 0.85, R, rings[k]['col'], math.cos(a) * sp, math.sin(a) * sp - 200, rnd.uniform(-4, 4)))
    bt = [e for e in ev if e[0] == 'bounce']; brk = [e for e in ev if e[0] == 'break']
    if True:
        for i, (t, p, cur) in enumerate(traj):
            cr.save(); cr.scale(scale, scale)
            g = cairo.RadialGradient(CX, CY, 50, CX, CY, H * 0.75); g.add_color_stop_rgb(0, 0.05, 0.05, 0.1); g.add_color_stop_rgb(1, 0.0, 0.0, 0.015)
            cr.set_source(g); cr.paint()
            # Wackeln bei Ringbruch
            sh = sum(10 * math.exp(-(t - e[1]) * 12) for e in brk if 0 <= t - e[1] < 0.4)
            cr.translate(CX + sh * math.sin(t * 90), CY + sh * math.cos(t * 77))
            for k, rg in enumerate(rings):
                if 'broken' in rg and rg['broken'] <= t: continue
                th = rg['th0'] + rg['w'] * t; gp = rg['gap']; r_, g_, b_ = rg['col']
                fl = sum(math.exp(-(t - e[1]) * 7) for e in bt if e[2] == k and 0 <= t - e[1] < 0.6)
                dim = 1.0 if k == cur else 0.55
                for lw, al in ((16, 0.07), (9, 0.16), (4.5, 1.0)):
                    cr.set_line_width(lw + fl * 6); cr.set_line_cap(cairo.LINE_CAP_ROUND)
                    cr.set_source_rgba(min(1, r_ * dim + fl * 0.6), min(1, g_ * dim + fl * 0.6), min(1, b_ * dim + fl * 0.6), al)
                    cr.arc(0, 0, rg['R'], th + gp / 2, th + 2 * math.pi - gp / 2); cr.stroke()
            for (t0, a, span, R, col, vx, vy, spn) in frags:
                dtf = t - t0
                if dtf < 0 or dtf > 1.6: continue
                ox = vx * dtf; oy = vy * dtf + 0.5 * 900 * dtf * dtf; al = max(0, 1 - dtf / 1.6)
                cr.save(); cr.translate(ox, oy); cr.rotate(spn * dtf * 0.3)
                cr.set_line_width(4.5); cr.set_source_rgba(*col, al); cr.arc(0, 0, R, a - span / 2, a + span / 2); cr.stroke(); cr.restore()
            # Ball + Spur
            ballc = rings[min(cur, n - 1)]['col'] if cur < n else (1, 1, 1)
            for j in range(1, 14):
                if i - j < 0: break
                q = traj[i - j][1]; al = 0.35 * (1 - j / 14)
                cr.set_source_rgba(*ballc, al); cr.arc(q[0], q[1], c.get('ball', 13) * (1 - j / 18), 0, 2 * math.pi); cr.fill()
            br = c.get('ball', 13)
            cr.set_source_rgba(*ballc, 0.25); cr.arc(p[0], p[1], br * 2.0, 0, 2 * math.pi); cr.fill()
            cr.set_source_rgb(1, 1, 1); cr.arc(p[0], p[1], br, 0, 2 * math.pi); cr.fill()
            cr.restore()
            # Texte
            cr.save(); cr.scale(scale, scale)
            left = n - sum(1 for e in brk if e[1] <= t)
            text(cr, c.get('hook', 'Can the ball escape?'), W / 2, 250, 78, outline=8)
            if left > 0:
                text(cr, f'{left} ring left' if left == 1 else f'{left} rings left', W / 2, 345, 54, (1.0, 0.85, 0.25), outline=6)
            else:
                k = min(1, (t - brk[-1][1]) / 0.35); text(cr, 'ESCAPED!', W / 2, 430 + 20 * (1 - k), 90 + 40 * k, (0.3, 1.0, 0.5), outline=10)
            text(cr, c.get('footer', 'every bounce = 1 note'), W / 2, H - 330, 44, (0.85, 0.85, 0.9), outline=5)
            if traj[-1][0] - t < 2.2 and left == 0:
                text(cr, c.get('question', 'Did you recognize the song?'), W / 2, H - 420, 58, (1, 1, 1), outline=7)
            cr.restore()
            surf.flush(); fh.write(bytes(surf.get_data()))
    return w, h


# ---------------------------------------------------------------- Ton
def audio(c, rings, ev, T):
    A.SR = 48000
    class Band(A.Orchestra):
        PROG = dict(A.Orchestra.PROG, piano=0, glock=9, celesta=8, marimba=12, pad=89, bass=38)
    o = Band(T + 1.0); mel = SONGS[c.get('song', 'mountain')]; k = 0
    for e in ev:
        if e[0] == 'bounce':
            m = mel[k % len(mel)] + (k // len(mel)) * 1 + c.get('transpose', 0); k += 1
            o.note('piano', m + 12, e[1], 0.35, 112, 0.9, 0.6); o.note('marimba', m, e[1], 0.25, 95, 0.55, 0.4)
            if k % 2 == 1: o.note('bass', m - 12, e[1], 0.3, 100, 0.5, 0.3)
        else:
            o.note('glock', [84, 88, 91, 96], e[1], 0.6, 100, 0.7, 1.2); o.note('timpani', 33, e[1], 0.5, 110, 0.9)
    last = [e for e in ev if e[0] == 'break'][-1][1]
    o.note('pad', [47, 54, 59, 62, 66], 0.0, last, 40, 0.25, 1.0)
    o.note('strings', [59, 66, 71, 74, 78], last, 2.5, 110, 0.9, 2.0); o.note('glock', [83, 86, 90, 95], last + 0.1, 1.5, 110, 0.8, 1.5)
    y = o.buf[:int(T * A.SR)]
    # Klirren beim Ringbruch
    rng = np.random.default_rng(3)
    for e in ev:
        if e[0] == 'break':
            s = int(e[1] * A.SR); L = int(0.35 * A.SR); nz = rng.standard_normal(L) * np.exp(-np.arange(L) / A.SR * 14)
            hp = nz - np.convolve(nz, np.ones(6) / 6, 'same'); y[s:s + L] += hp[:max(0, min(L, len(y) - s))] * 0.12 * np.abs(y).max()
    y = y / (np.abs(y).max() + 1e-9) * 0.9
    return np.stack([y, y], 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('case'); ap.add_argument('out'); ap.add_argument('--preview', action='store_true')
    a = ap.parse_args()
    c = json.loads(Path(a.case).read_text(encoding='utf-8')); cfg = c['escape']
    seed = cfg.get('fixed_seed') or find_seed(cfg)
    rings, ev, traj, T = simulate(cfg, seed)
    work = Path(tempfile.mkdtemp(prefix='esc_')); sc = 0.34 if a.preview else 1.0
    st = audio(cfg, rings, ev, len(traj) / FPS)
    with wave.open(str(work / 'a.wav'), 'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(48000); wf.writeframes((st * 32767).astype(np.int16).tobytes())
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    w, h = int(W * sc), int(H * sc)
    pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{w}x{h}', '-r', str(FPS), '-i', 'pipe:0',
                           '-i', str(work / 'a.wav'), '-vf', f'scale={W}:{H}:flags=lanczos' if a.preview else 'null', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11',
                           '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-shortest',
                           '-movflags', '+faststart', a.out], stdin=subprocess.PIPE)
    render(cfg, rings, ev, traj, T, pr.stdin, sc); pr.stdin.close()
    if pr.wait() != 0: raise SystemExit('ffmpeg fehlgeschlagen')
    print(f'Fertig: {a.out} ({len(traj) / FPS:.1f} s, Seed {seed}, {sum(1 for e in ev if e[0] == "bounce")} Aufpralle)')


if __name__ == '__main__':
    main()
