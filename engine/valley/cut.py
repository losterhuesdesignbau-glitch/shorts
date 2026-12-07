"""ONE VALLEY – 2000 YEARS · Endschnitt: Jahreszähler + Zeitleiste, Epochen-Titel, Hook, Schlusskarte,
Orchester (GeneralUser-GS über assemble.Orchestra), Klangwelt aus numpy (Wind, Fluss, Vögel, Bau-Klopfen, Glocke,
Zugpfeife, Industrie, Stadt, Stromausfall, Verfall, Nachwuchs), kurze Erzählerstimme (Kokoro).

  python engine/valley/cut.py <case.json> <bilder-wurzel> <ausgabe.mp4>      Bilder: <bilder-wurzel>/v01/%04d.png
Läuft in ad-publish.yml (kein Blender nötig: Ereigniszeiten stehen in case['events'], erzeugt mit valley.py events).
"""
import json
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import assemble as A  # noqa: E402

SR, W, H, FPS = A.SR, A.W, A.H, 30
GOLD = '&H3CC8FF&'   # BGR: warmes Gold


class Clock:
    def __init__(self, keys): self.k = [(float(f), float(y)) for f, y in keys]

    def year(self, f):
        k = self.k
        if f <= k[0][0]: return k[0][1]
        for (f0, y0), (f1, y1) in zip(k, k[1:]):
            if f <= f1: return y0 + (y1 - y0) * (f - f0) / (f1 - f0)
        return k[-1][1]

    def frame(self, y):
        k = self.k
        for (f0, y0), (f1, y1) in zip(k, k[1:]):
            if y <= y1: return f0 + (f1 - f0) * (y - y0) / max(1e-9, y1 - y0)
        return k[-1][0]


def ts(f): return (f - 1) / FPS


# ---------------------------------------------------------------- Ton-Bausteine
def env(n, a, d):
    t = np.arange(n) / SR; return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)


def bp(x, lo, hi, order=2):
    return lfilter(*butter(order, [lo / (SR / 2), hi / (SR / 2)], 'band'), x)


def lp(x, hi, order=2): return lfilter(*butter(order, hi / (SR / 2)), x)


def hp(x, lo, order=2): return lfilter(*butter(order, lo / (SR / 2), 'high'), x)


def put(buf, x, t, g=1.0):
    i = int(t * SR)
    if i >= len(buf) or i + len(x) <= 0: return
    if i < 0: x = x[-i:]; i = 0
    buf[i:i + len(x)] += x[:len(buf) - i] * g


def curve(n, pts):
    """Hüllkurve über die ganze Länge aus [(sekunde, wert), …]."""
    t = np.arange(n) / SR; xs, ys = zip(*pts); return np.interp(t, xs, ys)


def bird(rng):
    n = int(rng.uniform(0.05, 0.12) * SR); t = np.arange(n) / SR
    f0, f1 = rng.uniform(2800, 4200), rng.uniform(3500, 6000)
    f = f0 + (f1 - f0) * (t / t[-1]) ** rng.uniform(0.4, 2.0) + 300 * np.sin(2 * np.pi * rng.uniform(25, 60) * t)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / t[-1]) ** 2


def tok(rng, f0=None):
    n = int(0.09 * SR); t = np.arange(n) / SR; f0 = f0 or rng.uniform(520, 900)
    return (np.sin(2 * np.pi * f0 * t) * env(n, 0.0005, 0.03) + 0.5 * np.sin(2 * np.pi * f0 * 2.4 * t) * env(n, 0.0003, 0.012)
            + rng.standard_normal(n) * env(n, 0.0002, 0.004) * 0.6)


def bell(f0=262.0, dur=4.5):
    n = int(dur * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for r, a, d in ((0.5, 0.5, 3.5), (1.0, 1.0, 2.6), (1.19, 0.6, 1.8), (1.5, 0.45, 1.6), (2.0, 0.55, 1.4), (2.52, 0.3, 0.9), (2.67, 0.25, 0.8), (3.01, 0.2, 0.6), (4.17, 0.12, 0.4)):
        y += a * np.sin(2 * np.pi * f0 * r * t + r) * np.exp(-t / d)
    y *= np.minimum(1, t / 0.002)
    return y / np.abs(y).max()


def whistle(dur=0.9):
    n = int(dur * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for f in (466, 587, 698):
        y += np.sign(np.sin(2 * np.pi * f * (1 + 0.004 * np.sin(2 * np.pi * 5 * t)) * t)) * 0.3
    y = bp(y, 400, 3000) + np.random.default_rng(1).standard_normal(n) * 0.05
    a = np.minimum(1, t / 0.06) * np.minimum(1, (dur - t) / 0.15)
    return y * a / (np.abs(y * a).max() + 1e-9)


def sound(case, total, ev, clk):
    n = int(total * SR); rng = np.random.default_rng(11)
    L, R = np.zeros(n), np.zeros(n)
    t_out = ts(min(ev['lights_out'])) if ev.get('lights_out') else 15.1
    t_city = ts(clk.frame(1950)); t_ind = ts(min(ev['factories'])); t_train0, t_train1 = ts(ev['train'][0]), ts(ev['train'][1])
    t_dawn = ts(clk.frame(2500))
    # Wind (immer, in der Stille nach dem Stromausfall lauter)
    wn = lp(np.cumsum(rng.standard_normal(n)) * 0.02, 700); wn -= lp(wn, 40); wn /= np.abs(wn).max() + 1e-9
    lfo = 0.6 + 0.4 * np.sin(2 * np.pi * np.arange(n) / SR / 5.3) * np.sin(2 * np.pi * np.arange(n) / SR / 2.1 + 1)
    wind = wn * lfo * curve(n, [(0, 0.2), (t_city, 0.14), (t_out, 0.1), (t_out + 0.4, 0.42), (t_dawn, 0.25), (total, 0.2)])
    # Fluss
    riv = bp(rng.standard_normal(n), 500, 3500) * (0.7 + 0.3 * lp(rng.standard_normal(n), 3) * 8)
    riv = riv / (np.abs(riv).max() + 1e-9) * curve(n, [(0, 0.12), (t_city, 0.06), (t_out, 0.06), (t_out + 0.5, 0.12), (total, 0.12)])
    amb = wind + riv; L += amb; R += amb
    # Vögel: Wald am Anfang, kehren am Ende zurück
    for t0, t1, dens in ((0.0, 7.5, 9.0), (t_dawn - 0.6, total, 10.0)):
        t = t0
        while t < t1:
            fade = 1 - (t - t0) / (t1 - t0) if t0 < 1 else min(1.0, (t - t0) / 1.2)
            k = rng.integers(1, 4)
            for q in range(k):
                b = bird(rng) * 0.22 * max(0.1, fade); p = rng.uniform(0.2, 0.8); tt = t + q * rng.uniform(0.09, 0.16)
                put(L, b, tt, 1 - p); put(R, b, tt, p)
            t += rng.exponential(1 / dens)
    # Bau-Klopfen beim Auftauchen von Bauten (höchstens eines je 45 ms)
    last = -1
    for f, kind in ev['pops']:
        t = ts(f)
        if t - last < 0.045 or t > t_out: continue
        last = t
        base = {'hut': 420, 'field': 300, 'house': 620, 'castle': 380, 'keep': 330, 'tower': 360, 'wall': 340, 'church': 300, 'mill': 500,
                'factory': 240, 'mid': 760, 'sky': 900, 'bridge_w': 450, 'bridge_s': 350, 'bridge_m': 700, 'portal': 300}.get(kind, 600)
        x = tok(rng, base * rng.uniform(0.9, 1.15)) * (0.3 if kind in ('field',) else 0.42); p = rng.uniform(0.25, 0.75)
        put(L, x, t, 1 - p); put(R, x, t, p)
    # Kirchenglocke
    tb = ts(ev['church']) + 0.05
    for k in range(3):
        b = bell(262 if k % 2 == 0 else 233, 3.0) * 0.3 * (0.8 ** k); put(L, b, tb + k * 0.85, 0.55); put(R, b, tb + k * 0.85, 0.45)
    # Industrie: Brummen + Stampfen
    m = int((t_out - t_ind) * SR); tt = np.arange(m) / SR
    hum = (np.sin(2 * np.pi * 55 * tt) + 0.5 * np.sin(2 * np.pi * 110 * tt) + 0.3 * bp(rng.standard_normal(m), 80, 400) * 4)
    hum *= np.minimum(1, tt / 0.8) * 0.08 * np.exp(-np.maximum(0, tt - (ts(ev['factories'][0]) + 4.5 - t_ind)) / 1.5)
    put(L, hum, t_ind); put(R, hum, t_ind)
    t = t_ind + 0.2
    while t < min(t_out, t_ind + 4.0):
        x = lp(rng.standard_normal(int(0.12 * SR)), 900) * env(int(0.12 * SR), 0.002, 0.03) * 0.5; put(L, x, t, 0.6); put(R, x, t, 0.4); t += 0.31
    # Zug: Pfeife + Rattern
    w = whistle(0.75) * 0.32; put(L, w, t_train0 + 0.1, 0.65); put(R, w, t_train0 + 0.1, 0.35)
    w = whistle(0.45) * 0.26; put(L, w, t_train0 + 1.0, 0.6); put(R, w, t_train0 + 1.0, 0.4)
    t = t_train0
    while t < min(t_train1, t_out):
        for q in range(2):
            x = bp(rng.standard_normal(int(0.07 * SR)), 150, 1500) * env(int(0.07 * SR), 0.002, 0.025) * 0.35; put(L, x, t + q * 0.11); put(R, x, t + q * 0.11)
        t += 0.42
    # Stadt: Verkehrsrauschen mit Vorbeifahrten, ferne Hupe
    m = int((t_out - t_city) * SR)
    if m > 0:
        tr = lp(rng.standard_normal(m), 1200); tr /= np.abs(tr).max() + 1e-9
        sw = np.zeros(m)
        for _ in range(int((t_out - t_city) * 1.6)):
            c = rng.uniform(0, m); wdt = rng.uniform(0.25, 0.6) * SR; sw += np.exp(-((np.arange(m) - c) / wdt) ** 2)
        city = tr * (0.35 + 0.65 * sw) * np.minimum(1, np.arange(m) / SR / 1.5) * 0.3
        put(L, city, t_city); put(R, city, t_city)
        hn = np.arange(int(0.35 * SR)) / SR
        horn = (np.sign(np.sin(2 * np.pi * 392 * hn)) + np.sign(np.sin(2 * np.pi * 494 * hn))) * np.minimum(1, (0.35 - hn) / 0.05) * np.minimum(1, hn / 0.01)
        put(L, bp(horn, 300, 2500) * 0.05, t_city + 1.8, 0.3); put(R, bp(horn, 300, 2500) * 0.05, t_city + 1.8, 0.7)
    # Stromausfall: Brummen bricht ab, dumpfer Schlag + abfallendes Heulen, Knistern beim Flackern
    m = int(1.6 * SR); tt = np.arange(m) / SR
    fz = 900 * np.exp(-tt * 2.6) + 35
    whine = np.sin(2 * np.pi * np.cumsum(fz) / SR) * np.exp(-tt / 0.6) * 0.16
    thunk = (np.sin(2 * np.pi * 48 * tt) * np.exp(-tt / 0.35) + lp(rng.standard_normal(m), 300) * np.exp(-tt / 0.08) * 0.8) * 0.5
    put(L, whine + thunk, t_out); put(R, whine + thunk, t_out)
    for f in ev['lights_out'][::6]:
        x = hp(rng.standard_normal(int(0.04 * SR)), 2000) * env(int(0.04 * SR), 0.001, 0.01) * 0.12; put(L, x, ts(f)); put(R, x, ts(f))
    # Verfall: Knarzen, Bröckeln, Brücke stürzt
    for k in range(5):
        t = t_out + 1.0 + k * 0.45 + rng.uniform(0, 0.2); mm = int(0.5 * SR); q = np.arange(mm) / SR
        cr = bp(rng.standard_normal(mm), 120, 600) * (0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(8, 20) * q)) * np.exp(-q / 0.18) * 0.3
        put(L, cr, t, 0.5); put(R, cr, t, 0.5)
    tf = ts(ev['bridge_fall']); mm = int(1.2 * SR)
    crash = lp(rng.standard_normal(mm), 900) * env(mm, 0.01, 0.35) * 0.5 + lp(rng.standard_normal(mm), 200) * env(mm, 0.02, 0.5) * 0.5
    put(L, crash, max(tf, t_out + 0.9)); put(R, crash, max(tf, t_out + 0.9))
    # Nachwachsen: Rascheln nach Dichte der nachwachsenden Bäume
    dens = np.zeros(n)
    for f in ev['regrow']:
        i = int(ts(f) * SR)
        if 0 <= i < n: dens[i] += 1
    dens = np.convolve(dens, np.ones(int(0.25 * SR)) / (0.25 * SR), 'same')
    rus = hp(rng.standard_normal(n), 2500) * np.clip(dens / (dens.max() + 1e-9), 0, 1) * 0.12
    L += rus; R += rus * 0.9
    return L, R


def music(total, case, ev, clk):
    o = A.Orchestra(total)
    t_out = ts(min(ev['lights_out'])); t_ind = ts(min(ev['factories'])); t_city = ts(clk.frame(1950))
    D2, A2, D3, Fs3, A3, D4, Fs4, A4 = 38, 45, 50, 54, 57, 62, 66, 69
    # Wald: weiche Fläche + Klaviermotiv (Staunen)
    o.note('timpani', D2, 0.0, 0.6, 85, 0.8)
    o.note('contrabass', [D2, A2], 0.0, 4.6, 72, 0.7, 2)
    o.note('choir', [D4, Fs4, A4], 0.0, 4.4, 62, 0.45, 2)
    motif = [74, 69, 78, 76]
    for k, t in enumerate(np.arange(0.25, 4.3, 0.55)):
        o.note('piano', motif[k % 4], t, 0.5, 74, 0.65, 1.2)
    # Dorf/Burg/Stadt: Streicher D – Bm – G – A mit Pizzicato-Puls
    prog = [[D3, Fs3, A3, D4], [47, 54, 59, 62], [43, 50, 55, 59], [45, 52, 57, 61]]
    t, i = 4.4, 0
    while t < t_ind - 0.1:
        ch = prog[i % 4]; d = min(1.5, t_ind - t)
        o.note('strings', ch, t, d + 0.1, 76 + 3 * (i % 4), 0.65, 1.2); o.note('contrabass', ch[0] - 12, t, d, 66, 0.55, 1)
        for q in range(6):
            if t + q * 0.25 < t_ind: o.note('pizz', ch[q % 4] + 12, t + q * 0.25, 0.2, 62, 0.42, 0.3)
        t += 1.5; i += 1
    # Industrie -> Stadt: Moll, Celli-Ostinato, Pauke wird schneller
    prog2 = [[D3, 53, A3], [46, 53, 58], [48, 55, 60], [45, 52, 57, 61]]
    t, i = t_ind, 0
    while t < t_out - 0.05:
        ch = prog2[i % 4]; d = min(1.2, t_out - t)
        o.note('strings', [c + (12 if t > t_city else 0) for c in ch], t, d + 0.05, 72 + int(4 * (t - t_ind)), 0.6, 0.3)
        o.note('cello', ch[0], t, d, 80, 0.5, 0.3)
        t += 1.2; i += 1
    tt, step = t_ind, 0.6
    while tt < t_out - 0.05:
        o.note('timpani', D2 if tt < t_city else A2 - 12, tt, 0.35, int(min(120, 70 + (tt - t_ind) * 9)), 0.7, 0.2); tt += step; step = max(0.18, step * 0.9)
    o.note('tremolo', [D4, 65, A4, 74], t_city, t_out - t_city, 80, 0.45, 0.1)
    o.note('choir', [D4, 65, A4], t_city + 0.8, t_out - t_city - 0.8, 70, 0.4, 0.1)
    y = o.buf[:int(total * SR)].copy()
    i0 = int(t_out * SR); fd = int(0.03 * SR)       # Stromausfall: Musik bricht ab (30 ms, ohne Knacken)
    y[i0:i0 + fd] *= np.linspace(1, 0, len(y[i0:i0 + fd])); y[i0 + fd:] = 0.0
    # Natur kehrt zurück: D-Dur, Chor + Streicher, Klaviermotiv wie am Anfang (Schleife)
    o2 = A.Orchestra(total); t0 = t_out + 1.5
    o2.note('choir', [D4, Fs4, A4], t0, total - t0, 66, 0.45, 1.5)
    o2.note('strings', [43, 50, 55, 59], t0 + 0.6, 1.6, 58, 0.45, 1.2)
    o2.note('strings', [D3, Fs3, A3, D4], t0 + 2.2, total - t0 - 2.2, 76, 0.65, 1.5)
    o2.note('contrabass', [D2, A2], t0 + 2.2, total - t0 - 2.2, 60, 0.5, 1.5)
    for k, t in enumerate(np.arange(t0 + 1.0, total - 0.4, 0.55)):
        o2.note('piano', motif[k % 4], t, 0.5, 70, 0.6, 1.2)
    o2.note('timpani', D2, ts(case['years'][-2][0]), 0.8, 90, 0.7)
    y += o2.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


# ---------------------------------------------------------------- Texte
def subs(path, case, clk, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lab,Inter Display Black,50,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,14,0,1,0,3,5,0,0,0,1
Style: Year,Inter Display Black,176,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,2,0,1,0,5,5,0,0,0,1
Style: Bar,Inter Display Black,10,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Hook,Inter Display Black,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,0,0,1,6,3,5,40,40,0,1
Style: Small,Inter Display Medium,64,&H00E6E6E6,&H00FFFFFF,&H00000000,&H90000000,0,1,0,0,100,100,1,0,1,4,2,5,40,40,0,1
Style: Era,Inter Display Black,98,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,3,0,1,6,3,5,40,40,0,1
Style: End,Inter Display Black,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,0,0,1,7,4,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    T = A.ass_time; e = []; n = round(total * FPS)
    yl, yn, yb = 232, 360, 486          # Zähler oben: „YEAR“, Zahl, Zeitleiste
    bx, bw = (W - 620) // 2, 620
    e.append(f'Dialogue: 2,{T(0)},{T(total)},Lab,,0,0,0,,{{\\pos({W // 2},{yl})}}YEAR')
    e.append(f'Dialogue: 1,{T(0)},{T(total)},Bar,,0,0,0,,{{\\pos({bx},{yb})\\1c&HFFFFFF&\\1a&HB0&\\p1}}m 0 0 l {bw} 0 {bw} 8 0 8{{\\p0}}')
    y_end = case['years'][-2][0]
    prev = None
    for f in range(1, n + 1):
        yr = int(round(clk.year(f))); fill = max(2, int(bw * (yr - 1000) / 2000))
        key = (yr, fill)
        if key == prev and f > 1: continue
        prev = key
        # Ende des Ereignisses = nächster Wechsel (vereinfachen: 1 Bild, nachfolgende gleiche Bilder hängen wir an)
        f2 = f + 1
        while f2 <= n and (int(round(clk.year(f2))), max(2, int(bw * (int(round(clk.year(f2))) - 1000) / 2000))) == key: f2 += 1
        gold = yr >= 3000
        col = f'\\1c{GOLD}' if gold else ''
        pulse = '\\fscx125\\fscy125\\t(0,250,\\fscx100\\fscy100)' if (gold and f <= y_end + 1) else ''
        e.append(f'Dialogue: 3,{T(ts(f))},{T(min(total, ts(f2)))},Year,,0,0,0,,{{\\pos({W // 2},{yn}){col}{pulse}}}{yr}')
        e.append(f'Dialogue: 2,{T(ts(f))},{T(min(total, ts(f2)))},Bar,,0,0,0,,{{\\pos({bx},{yb})\\1c{GOLD}\\p1}}m 0 0 l {fill} 0 {fill} 8 0 8{{\\p0}}')
    # Hook (Sekunde 0)
    h1, h2, h3 = case['hook']
    e.append(f'Dialogue: 5,{T(0)},{T(2.5)},Hook,,0,0,0,,{{\\pos({W // 2},1560)\\fscx118\\fscy118\\t(0,160,\\fscx100\\fscy100)\\fad(0,200)}}{h1}')
    e.append(f'Dialogue: 5,{T(0)},{T(2.5)},Hook,,0,0,0,,{{\\pos({W // 2},1668)\\1c{GOLD}\\fscx125\\fscy125\\t(0,180,\\fscx100\\fscy100)\\fad(0,200)}}{h2}')
    e.append(f'Dialogue: 5,{T(0.45)},{T(2.6)},Small,,0,0,0,,{{\\pos({W // 2},1768)\\fad(150,200)}}{h3}')
    # Epochen
    for f0, f1, txt in case['captions']:
        e.append(f'Dialogue: 4,{T(ts(f0))},{T(ts(f1))},Era,,0,0,0,,{{\\pos({W // 2},1640)\\fscx80\\fscy80\\t(0,140,\\fscx100\\fscy100)\\fad(80,180)}}{txt}')
    # Schlusskarte
    t_end = ts(case.get('end_frame', y_end + 5))
    e.append(f'Dialogue: 6,{T(t_end)},{T(total)},End,,0,0,0,,{{\\pos({W // 2},1640)\\fscx85\\fscy85\\t(0,160,\\fscx100\\fscy100)\\fad(120,0)}}{case["end_text"]}')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(case_path, png_root, out):
    case = json.loads(Path(case_path).read_text(encoding='utf-8'))
    clk = Clock(case['years']); ev = case['events']
    total = float(case['shots'][0]['dur']); n = int(total * SR)
    work = Path(tempfile.mkdtemp(prefix='valley_'))
    # Stimme
    vo = np.zeros(n + SR)
    for t, txt in case['vo']:
        v = A.voice(txt, 1 / case.get('speed', 1.0), 'en', case.get('voice', 'kokoro:am_michael'), quick=True)
        put(vo, v * 0.95, t)
    vo = vo[:n]
    mus = music(total, case, ev, clk)
    L, R = sound(case, total, ev, clk)
    duck = np.clip(1 - np.convolve(np.abs(vo) > 0.02, np.ones(int(0.2 * SR)) / (0.2 * SR), 'same') * 0.5, 0.5, 1)
    mL = vo + mus * 0.7 * duck + L * 0.7
    mR = vo + mus * 0.7 * duck + R * 0.7
    st = np.stack([mL, mR], 1); st /= np.abs(st).max() + 1e-9; st *= 0.89
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, clk, total)
    seq = Path(png_root) / case['shots'][0]['shot']
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.12:contrast=1.04,unsharp=5:5:0.35,vignette=PI/5,"
          f"subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    final = Path(out)
    if case.get('cold_open'): out = work / 'body.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-start_number', '1', '-i', str(seq / '%04d.png'),
                    '-i', str(work / 'a.wav'), '-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-t', f'{total:.3f}', '-r', str(FPS),
                    '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-maxrate', '16M', '-bufsize', '32M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
                    '-movflags', '+faststart', str(out)], check=True)
    if case.get('cold_open'):
        intro, t_in = cold_open(case, clk, seq, work)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(intro), '-i', str(out), '-filter_complex',
                        '[0:v]setsar=1[v0];[1:v]setsar=1[v1];[v0][0:a][v1][1:a]concat=n=2:v=1:a=1[v][a0];[a0]loudnorm=I=-14:TP=-1.5:LRA=11[a]', '-map', '[v]', '-map', '[a]',
                        '-r', str(FPS), '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-maxrate', '16M', '-bufsize', '32M',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', str(final)], check=True)
        total += t_in; out = final
    print(f'Fertig: {out} ({total:.1f} s)')


def cold_open(case, clk, seq, work):
    """Hook: zuerst die leuchtende Stadt (stärkstes Bild) mit „THIS WAS ONCE A FOREST“, dann schneller Rücklauf zum Jahr 1000."""
    co = case['cold_open']; f_hold, n_hold = co['hold']; r0, r1, n_rw = co['rewind']
    d = work / 'intro'; d.mkdir(exist_ok=True)
    frames = [f_hold] * n_hold + [int(round(r0 + (r1 - r0) * k / (n_rw - 1))) for k in range(n_rw)]
    for k, f in enumerate(frames, 1): (d / f'{k:04d}.png').symlink_to((seq / f'{f:04d}.png').resolve())
    n = len(frames); t_in = n / FPS; t_rw = n_hold / FPS
    # Ton: tiefer Schlag + Stadtbrummen, dann Band-Rücklauf (steigendes Sirren) und Klick
    rng = np.random.default_rng(11); m = int(t_in * SR) + 1; y = np.zeros(m); t = np.arange(m) / SR
    put(y, np.sin(2 * np.pi * (42 + 70 * np.exp(-t * 10)) * t) * np.exp(-t * 2.5), 0.0, 1.0)
    put(y, lp(rng.standard_normal(int(t_rw * SR)), 220) * np.linspace(1, 0.3, int(t_rw * SR)) * 2.0, 0.0, 0.5)
    L = m - int(t_rw * SR); tt = np.arange(L) / SR; fr = 300 + 2600 * (tt / max(tt[-1], 1e-3)) ** 1.5
    saw = 2 * ((np.cumsum(fr) / SR) % 1) - 1
    put(y, bp(saw, 200, 6000) * np.minimum(1, tt / 0.05) * 0.6 + bp(rng.standard_normal(L), 1500, 8000) * 0.25, t_rw, 1.0)
    put(y, np.sin(2 * np.pi * 1800 * t[:1500]) * np.exp(-t[:1500] * 200), t_in - 0.03, 0.6)
    st = np.stack([y, y], 1); st /= np.abs(st).max() + 1e-9; st *= 0.89
    with wave.open(str(work / 'intro.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    # Texte: Jahreszähler wie im Hauptteil (zählt beim Rücklauf herunter) + Hook-Satz
    hdr = Path(work / 's.ass').read_text(encoding='utf-8').split('[Events]')[0] + '[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'
    T = A.ass_time; e = []
    e.append(f'Dialogue: 2,{T(0)},{T(t_in)},Lab,,0,0,0,,{{\\pos({W // 2},232)}}YEAR')
    for k, f in enumerate(frames):
        e.append(f'Dialogue: 3,{T(k / FPS)},{T((k + 1) / FPS)},Year,,0,0,0,,{{\\pos({W // 2},360)}}{int(round(clk.year(f)))}')
    a, b = co['text']
    e.append(f'Dialogue: 5,{T(0)},{T(t_rw)},Hook,,0,0,0,,{{\\pos({W // 2},1560)\\fscx118\\fscy118\\t(0,160,\\fscx100\\fscy100)}}{a}')
    e.append(f'Dialogue: 5,{T(0)},{T(t_rw)},Hook,,0,0,0,,{{\\pos({W // 2},1668)\\1c{GOLD}\\fscx125\\fscy125\\t(0,180,\\fscx100\\fscy100)}}{b}')
    (work / 'intro.ass').write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')
    vf = (f"scale={W}:{H}:flags=lanczos,zoompan=z='min(zoom+0.0016,1.08)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},"
          f"eq=saturation=1.12:contrast=1.04,unsharp=5:5:0.35,vignette=PI/5,subtitles={work / 'intro.ass'}:fontsdir={A.FONT_DIR}")
    out = work / 'intro.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-start_number', '1', '-i', str(d / '%04d.png'), '-i', str(work / 'intro.wav'),
                    '-vf', vf, '-t', f'{t_in:.3f}', '-r', str(FPS), '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', str(out)], check=True)
    return out, t_in


if __name__ == '__main__':
    main(*sys.argv[1:4])
