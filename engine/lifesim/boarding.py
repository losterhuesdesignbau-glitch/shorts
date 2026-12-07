"""LIFE, SIMULATED – Alltagsfragen als Simulation mit Wett-Hook. Folge 1: Flugzeug-Boarding.
Vier Flugzeuge nebeneinander, gleiche 120 Passagiere (gleiche Gepäckzeiten), vier Boarding-Methoden – welches ist zuerst fertig?
2D (pycairo) mit Neon-HDR-Look (Bloom aus engine/escape).

  python boarding.py <case.json> <out.mp4> [--preview]
"""
import argparse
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
sys.path.insert(0, str(HERE.parent / 'afterdark')); sys.path.insert(0, str(HERE.parent / 'escape'))
import assemble as A  # noqa: E402
from escape import bloom, text  # noqa: E402

W, H, FPS = 1080, 1920, 30
ROWS, SIDE = 20, 3
COLS = {0: (0.15, 0.85, 1.0), 1: (1.0, 0.25, 0.75), 2: (1.0, 0.85, 0.15)}   # Fenster / Mitte / Gang
SEATS = [(r, s, c) for r in range(1, ROWS + 1) for s in (-1, 1) for c in (0, 1, 2)]   # Reihe, Seite, Platz (0=Fenster)


def order(method, rnd):
    P = SEATS[:]; rnd.shuffle(P)
    if method == 'back_to_front':           # Gruppen à 5 Reihen von hinten, innerhalb zufällig
        return sorted(P, key=lambda p: (-((p[0] - 1) // 5), rnd.random()))
    if method == 'random':
        return P
    if method == 'wilma':                   # Fenster, dann Mitte, dann Gang (innerhalb zufällig)
        return sorted(P, key=lambda p: (p[2], rnd.random()))
    if method == 'steffen':                 # Fenster jede 2. Reihe von hinten, eine Seite – dann andere Seite, dann ungerade Reihen …
        key = lambda p: (p[2], p[0] % 2, p[1], -p[0])
        return sorted(P, key=key)
    if method == 'front_to_back':
        return sorted(P, key=lambda p: ((p[0] - 1) // 5, rnd.random()))
    raise ValueError(method)


def simulate(method, bags, seed, dt=0.1):
    """Gang als Linie (Einheit: Reihen). Tür vor Reihe 1. Gibt Zeitachse der Passagier-Zustände zurück."""
    rnd = random.Random(seed); q = order(method, rnd)
    pax = [{'seat': s, 'x': -1.0, 'st': 'queue', 'tl': 0.0} for s in q]
    seated = {}; t = 0.0; nxt = 0; snaps = []; done_t = None
    speed = 1.15; gap = 0.85
    while True:
        # Einsteigen
        if nxt < len(pax):
            inaisle = [p['x'] for p in pax if p['st'] in ('walk', 'stow', 'shuffle')]
            if not inaisle or min(inaisle) >= gap - 0.6:
                pax[nxt]['st'] = 'walk'; pax[nxt]['x'] = -0.6; nxt += 1
        # vorne zuerst bewegen (größtes x zuerst)
        act = sorted([p for p in pax if p['st'] in ('walk', 'stow', 'shuffle')], key=lambda p: -p['x'])
        for i, p in enumerate(act):
            r = p['seat'][0]
            if p['st'] == 'walk':
                ahead = [o['x'] for o in act if o['x'] > p['x'] + 1e-6]
                lim = min(ahead) - gap if ahead else 1e9
                p['x'] = min(p['x'] + speed * dt, r, lim)
                if abs(p['x'] - r) < 1e-6:
                    p['st'] = 'stow'; p['tl'] = bags[p['seat']]
            elif p['st'] in ('stow', 'shuffle'):
                p['tl'] -= dt
                if p['tl'] <= 0:
                    if p['st'] == 'stow':
                        blk = sum(1 for (rr, ss, cc) in seated if rr == r and ss == p['seat'][1] and cc > p['seat'][2])
                        p['st'] = 'shuffle'; p['tl'] = blk * 4.5 + 1.2; p['blk'] = blk
                    else:
                        p['st'] = 'seated'; seated[p['seat']] = t
        t += dt
        snaps.append((t, [(p['seat'], p['st'], p['x']) for p in pax if p['st'] in ('walk', 'stow', 'shuffle')], dict(seated)))
        if len(seated) == len(pax): done_t = t; break
        if t > 4000: break
    return snaps, done_t


# ---------------------------------------------------------------- Bild
def draw_plane(cr, x0, y0, pw, ph, snap, label, done, rank, tnow, col_glow):
    rp = ph / (ROWS + 2.2); cell = pw / 7.4; cx = x0 + pw / 2
    # Rumpf
    cr.set_line_width(4); cr.set_source_rgba(*col_glow, 0.9)
    r = pw / 2
    cr.new_path(); cr.arc(cx, y0 + r, r, math.pi, 0); cr.line_to(x0 + pw, y0 + ph - 20); cr.line_to(x0, y0 + ph - 20); cr.close_path(); cr.stroke()
    t, moving, seated = snap
    for (row, side, c) in SEATS:
        sx = cx + side * (cell * 0.9 + (2 - c) * cell + cell / 2) - cell / 2 * (1 if side > 0 else 1)
        sx = cx + side * (cell * 0.75 + (2 - c) * cell * 1.02) - cell * 0.45
        sy = y0 + rp * (row + 1.0)
        k = (row, side, c)
        if k in seated:
            age = tnow - seated[k]; fl = math.exp(-age * 3) if age >= 0 else 0
            cr.set_source_rgba(*[min(1, v + 0.5 * fl) for v in COLS[c]], 1.0)
            cr.rectangle(sx, sy - rp * 0.38, cell * 0.9, rp * 0.76); cr.fill()
        else:
            cr.set_source_rgba(0.35, 0.38, 0.5, 0.55); cr.set_line_width(1.5)
            cr.rectangle(sx, sy - rp * 0.38, cell * 0.9, rp * 0.76); cr.stroke()
    for (k, st, x) in moving:
        py = y0 + rp * (x + 1.0); c = k[2]
        cr.set_source_rgba(*COLS[c], 1.0); cr.arc(cx, py, cell * 0.36, 0, 2 * math.pi); cr.fill()
        if st == 'stow':
            cr.set_source_rgba(1, 1, 1, 0.9); cr.rectangle(cx - cell * 0.25, py - cell * 0.75, cell * 0.5, cell * 0.25); cr.fill()
        if st == 'shuffle':
            cr.set_source_rgba(1, 0.3, 0.3, 0.9); cr.set_line_width(2.5); cr.arc(cx, py, cell * 0.55, 0, 2 * math.pi); cr.stroke()
    text(cr, label, cx, y0 + ph + 52, 34, (1, 1, 1), outline=4)
    if done is not None and tnow >= done:
        m, s = divmod(int(done), 60)
        text(cr, f'{m}:{s:02d}', cx, y0 + ph + 100, 46, (0.35, 1.0, 0.5), outline=5)
        medal = {1: ('1st', (1.0, 0.82, 0.2)), 2: ('2nd', (0.85, 0.85, 0.9)), 3: ('3rd', (0.9, 0.55, 0.3)), 4: ('4th', (1.0, 0.3, 0.3))}[rank]
        cr.set_source_rgba(0, 0, 0, 0.72); cr.arc(cx, y0 + ph / 2 - 24, 62, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgba(*medal[1], 1); cr.set_line_width(5); cr.arc(cx, y0 + ph / 2 - 24, 62, 0, 2 * math.pi); cr.stroke()
        text(cr, medal[0], cx, y0 + ph / 2, 64, medal[1], outline=6)
    else:
        m, s = divmod(int(tnow), 60)
        text(cr, f'{m}:{s:02d}', cx, y0 + ph + 100, 46, (0.9, 0.9, 0.95), outline=5)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('case'); ap.add_argument('out'); ap.add_argument('--preview', action='store_true')
    a = ap.parse_args(); c = json.loads(Path(a.case).read_text(encoding='utf-8')); cfg = c['boarding']
    rnd = random.Random(cfg.get('seed', 4))
    bags = {s: (0.0 if rnd.random() < 0.2 else rnd.uniform(4, 14)) for s in SEATS}     # gleiche Gepäckzeiten für alle Flugzeuge
    runs = []
    for m in cfg['methods']:
        snaps, done = simulate(m['id'], bags, cfg.get('seed', 4)); runs.append((m, snaps, done)); print(m['id'], f'{done / 60:.1f} min')
    T_end = max(r[2] for r in runs); vid = cfg.get('duration', 42); intro = cfg.get('intro', 2.2); outro = cfg.get('outro', 3.5)
    speed = T_end / (vid - intro - outro); total = vid
    ranks = {r[0]['id']: i + 1 for i, r in enumerate(sorted(runs, key=lambda r: r[2]))}
    nfr = int(total * FPS); sc = 0.34 if a.preview else 1.0; w, h = int(W * sc), int(H * sc)
    # Ton
    A.SR = 48000
    class Band(A.Orchestra):
        PROG = dict(A.Orchestra.PROG, marimba=12, glock=9, pad=89, bass=38, celesta=8)
    o = Band(total + 1)
    scale = [60, 62, 64, 67, 69, 72, 74, 76, 79, 81, 84]
    lastn = {}
    for idx, (m, snaps, done) in enumerate(runs):
        cnt = 0
        for k, ts in sorted(snaps[-1][2].items(), key=lambda kv: kv[1]):
            cnt += 1; vt = intro + ts / speed
            if vt - lastn.get(idx, -1) < 0.11: continue
            lastn[idx] = vt
            o.note('marimba', scale[min(len(scale) - 1, cnt * len(scale) // 121)] + [0, 3, 7, 12][idx], vt, 0.15, 60, 0.35 + 0.15 * idx / 3, 0.3)
        vt = intro + done / speed
        o.note('glock', [72 + 12 * (ranks[m['id']] == 1), 76, 79, 84], vt, 0.8, 110, 0.9, 1.5); o.note('timpani', 36, vt, 0.6, 100, 0.8)
    bt = 60 / 120
    for i in range(int((total - outro) / bt)):
        tt = i * bt
        o.note('bass', [36, 36, 39, 34][(i // 8) % 4], tt, bt * 0.9, 80, 0.6, 0.2)
        if i % 2 == 0: o.note('timpani', 41, tt, 0.2, 60 + min(40, i), 0.3)
    o.note('pad', [48, 55, 60, 63, 67], 0, total, 40, 0.25, 2)
    y = o.buf[:int(total * A.SR)]; y = y / (np.abs(y).max() + 1e-9) * 0.9
    work = Path(tempfile.mkdtemp(prefix='brd_'))
    with wave.open(str(work / 'a.wav'), 'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(48000); wf.writeframes((np.stack([y, y], 1) * 32767).astype(np.int16).tobytes())
    pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{w}x{h}', '-r', str(FPS), '-i', 'pipe:0',
                           '-i', str(work / 'a.wav'), '-vf', f'scale={W}:{H}:flags=lanczos' if a.preview else 'null', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11',
                           '-c:v', 'libx264', '-preset', 'medium', '-crf', '15', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k', '-shortest',
                           '-movflags', '+faststart', a.out], stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); cr = cairo.Context(surf)
    pw, ph, gapx = 228, 1040, 22; x_start = (W - (4 * pw + 3 * gapx)) / 2; y0 = 470
    glows = [(0.4, 0.7, 1.0), (0.4, 0.7, 1.0), (0.4, 0.7, 1.0), (0.4, 0.7, 1.0)]
    first = min(r[2] for r in runs)
    for f in range(nfr):
        tv = f / FPS; ts = max(0.0, (tv - intro) * speed)
        cr.save(); cr.scale(sc, sc)
        g = cairo.RadialGradient(W / 2, H / 2, 50, W / 2, H / 2, H * 0.8); g.add_color_stop_rgb(0, 0.03, 0.03, 0.06); g.add_color_stop_rgb(1, 0, 0, 0)
        cr.set_source(g); cr.paint()
        text(cr, cfg.get('hook1', 'Same 120 passengers.'), W / 2, 200, 66, (1, 1, 1), outline=8)
        text(cr, cfg.get('hook2', 'Which plane is ready first?'), W / 2, 285, 66, (1.0, 0.85, 0.25), outline=8)
        if tv < intro + 3:
            al = 1 if tv < intro + 2.5 else (intro + 3 - tv) * 2
            cr.push_group(); text(cr, cfg.get('pick', 'PICK ONE BEFORE IT ENDS'), W / 2, 385, 46, (0.4, 1.0, 0.6), outline=6); cr.pop_group_to_source(); cr.paint_with_alpha(max(0, al))
        for i, (m, snaps, done) in enumerate(runs):
            k = min(len(snaps) - 1, int(ts / 0.1)); snap = snaps[k] if ts > 0 else (0, [], {})
            done_show = done if ts >= done else None
            draw_plane(cr, x_start + i * (pw + gapx), y0, pw, ph, snap, m['label'], done_show, ranks[m['id']], min(ts, done), glows[i])
        if ts >= T_end:
            text(cr, cfg.get('end1', 'The method most airlines use…'), W / 2, H - 230, 48, (1, 1, 1), outline=6)
            text(cr, cfg.get('end2', 'came LAST.'), W / 2, H - 165, 62, (1.0, 0.3, 0.35), outline=7)
            text(cr, cfg.get('question', 'Which one did you pick?'), W / 2, H - 90, 46, (1.0, 0.85, 0.25), outline=6)
        else:
            text(cr, 'window', W / 2 - 250, H - 190, 36, COLS[0], outline=4); text(cr, 'middle', W / 2, H - 190, 36, COLS[1], outline=4)
            text(cr, 'aisle', W / 2 + 250, H - 190, 36, COLS[2], outline=4)
            text(cr, f'boarding time  x{speed:.0f} speed', W / 2, H - 120, 34, (0.7, 0.7, 0.8), outline=4)
        cr.restore(); surf.flush()
        pr.stdin.write(bloom(surf, w, h, cfg.get('bloom', 0.8)))
    pr.stdin.close()
    if pr.wait() != 0: raise SystemExit('ffmpeg fehlgeschlagen')
    print(f'Fertig: {a.out} ({total:.1f} s), Ränge: {ranks}')


if __name__ == '__main__':
    main()
