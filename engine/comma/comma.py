"""COMMA SQUAD – Satzzeichen-Helden retten Sätze, bevor ein fehlendes Zeichen eine Katastrophe auslöst.
Swiss-Poster-Look (Papier, Tinte, Signalfarben), Figuren SIND die Glyphen. 2D (pycairo), Stimmen Kokoro (je Figur eine eigene).

  python comma.py <out.mp4> [--preview] [--still SEK]
"""
import argparse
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
sys.path.insert(0, str(HERE.parent / 'roblox')); sys.path.insert(0, str(HERE.parent / 'afterdark'))
import tts  # noqa: E402
import assemble as A  # noqa: E402

W, H, FPS = 1080, 1920, 30
SR = 44100
PAPER = (0.957, 0.937, 0.886); INK = (0.075, 0.07, 0.085); RED = (0.9, 0.16, 0.12); BLUE = (0.16, 0.36, 0.92)
YEL = (1.0, 0.66, 0.05); GREEN = (0.1, 0.62, 0.35); PURPLE = (0.45, 0.3, 0.62)
FONT = 'Inter Display Black'

CAST = {'NAR': 'bm_george', 'PER': 'am_fenrir', 'QM': 'am_puck', 'COM': 'af_heart', 'AUTO': 'af_alloy'}
SCRIPT = [  # (Sprecher, Text, Pause danach)
    ('NAR', "This sentence is missing one comma.", 0.15),
    ('NAR', "Grandma has ten seconds.", 0.25),
    ('NAR', "Call... the Comma Squad.", 0.75),
    ('PER', "I will end it.", 0.55),
    ('NAR', "Wrong.", 0.3),
    ('QM', "Let's eat Grandma?", 0.5),
    ('NAR', "Even worse!", 0.35),
    ('COM', "Wait... me?", 1.45),
    ('NAR', "Punctuation saves lives.", 0.55),
    ('AUTO', "Did you mean: Let's eat Grandma?", 1.25),
    ('NAR', "Next time, on the Comma Squad.", 1.6),
]


# ---------------------------------------------------------------- Ton: Stimmen
def voices():
    clips, t = [], 0.3
    for who, txt, pause in SCRIPT:
        a, wt, _, _ = tts.synth_kokoro('kokoro:' + CAST[who], [{'raw': w} for w in txt.split()], (0.95 if who == 'PER' else 1.0) if who != 'NAR' else 1.1)
        a = np.asarray(a, np.float64)
        if who == 'COM':   # kleiner, höher (+2 Halbtöne)
            k = 2 ** (2 / 12); a = np.interp(np.arange(0, len(a) - 1, k), np.arange(len(a)), a)
        if who == 'AUTO':  # Maschine: leichte Ringmodulation
            tt = np.arange(len(a)) / SR; a = a * (0.8 + 0.2 * np.sin(2 * np.pi * 60 * tt))
        a = a / (np.abs(a).max() + 1e-9) * (0.92 if who == 'NAR' else 0.85)
        clips.append({'who': who, 'text': txt, 't0': t, 't1': t + len(a) / SR, 'audio': a})
        t += len(a) / SR + pause
    return clips, t + 0.4


# ---------------------------------------------------------------- Ton: Musik + Effekte
def synth_audio(T, clips, ev):
    n = int((T + 0.5) * SR); y = np.zeros(n); rng = np.random.default_rng(4)
    def add(sig, t, g=1.0):
        s = int(t * SR); e = min(n, s + len(sig))
        if s < n and e > s: y[s:e] += sig[:e - s] * g
    def env(L, a=0.004, d=8.0):
        tt = np.arange(L) / SR; return np.minimum(1, tt / a) * np.exp(-tt * d)
    def tone(f, L, kind='sine'):
        tt = np.arange(L) / SR
        if kind == 'square': return np.sign(np.sin(2 * np.pi * f * tt))
        return np.sin(2 * np.pi * f * tt)
    def noise(L): return rng.standard_normal(L)
    def hp(x): return x - np.convolve(x, np.ones(8) / 8, 'same')
    def lp(x, k=30): return np.convolve(x, np.ones(k) / k, 'same')
    # Musik (Orchester-SoundFont) – Agenten-Bass in e-Moll, 132 BPM
    A.SR = SR
    class Band(A.Orchestra):
        PROG = dict(A.Orchestra.PROG, pizz=45, bass=33, glock=9, brass=61, kit=118)
    o = Band(T + 1); bt = 60 / 132
    riff = [40, 40, 43, 40, 45, 40, 46, 47]
    t_res = ev['rescue']; t_glitch = ev['glitch']; t_end = ev['endcard']
    i = 0; t = 0.0
    while t < T:
        if not (t_res - 0.35 < t < t_res + 0.25) and not (t_glitch < t < t_glitch + 0.9):
            if t < t_glitch:
                m = riff[i % 8] + (5 if (i // 32) % 2 and t > t_res else 0)
                o.note('bass', m, t, bt * 0.45, 112, 0.85, 0.15); o.note('pizz', m + 24, t, bt * 0.4, 70, 0.3, 0.2)
            elif t < t_end:
                if i % 2 == 0: o.note('strings', [40, 47, 52], t, bt * 2, 70, 0.6, 0.8)
                o.note('bass', 40, t, bt * 0.45, 90, 0.7, 0.15)
        t += bt / 2 if t < t_glitch else bt; i += 1
    # Triumph bei der Rettung
    o.note('strings', [64, 67, 71, 76], t_res, 1.6, 110, 0.9, 1.2); o.note('glock', [76, 79, 83, 88], t_res, 1.2, 110, 0.8, 1.2)
    o.note('timpani', 40, t_res, 0.8, 120, 1.0); o.note('choir', [64, 71, 76], t_res + 0.05, 1.4, 90, 0.5, 1.0)
    o.note('strings', [40, 46, 52, 58], t_end, 2.2, 105, 0.9, 2.0); o.note('timpani', 28, t_end, 1.2, 127, 1.0)
    mus = o.buf[:n] if len(o.buf) >= n else np.pad(o.buf, (0, n - len(o.buf)))
    mus = mus / (np.abs(mus).max() + 1e-9)
    # Fingerschnipsen / Hi-Hat bis zur Rettung und danach bis zum Glitch
    k = 0; t = 0.0
    while t < t_glitch:
        if not (t_res - 0.35 < t < t_res + 0.25):
            L = int(0.05 * SR); add(hp(noise(L)) * env(L, 0.001, 60), t, 0.05)
            if k % 4 == 2: L = int(0.09 * SR); add(hp(noise(L)) * env(L, 0.001, 35), t, 0.16)
        t += bt / 2; k += 1
    fx = np.zeros(n)
    def fadd(sig, t, g):
        s = int(t * SR); e = min(n, s + len(sig))
        if s < n and e > s: fx[s:e] += sig[:e - s] * g
    for kind, t in ev['sfx']:
        if kind == 'type': L = int(0.06 * SR); fadd(hp(noise(L)) * env(L, 0.0005, 70) + tone(180, L) * env(L, 0.001, 50) * 0.5, t, 0.5)
        elif kind == 'bell': L = int(0.8 * SR); fadd((tone(2093, L) + 0.5 * tone(4186, L)) * env(L, 0.001, 5), t, 0.35)
        elif kind == 'whoosh': L = int(0.45 * SR); w_ = lp(noise(L), 12) * np.sin(np.linspace(0, np.pi, L)) ** 2; fadd(w_, t - 0.2, 0.9)
        elif kind == 'boing': L = int(0.35 * SR); tt = np.arange(L) / SR; fadd(np.sin(2 * np.pi * (220 + 260 * np.sin(tt * 30) * np.exp(-tt * 8)) * tt) * env(L, 0.002, 9), t, 0.45)
        elif kind == 'stamp': L = int(0.3 * SR); fadd(lp(noise(L), 6) * env(L, 0.001, 18) + tone(70, L) * env(L, 0.001, 12), t, 0.9)
        elif kind == 'buzz': L = int(0.32 * SR); fadd(tone(110, L, 'square') * 0.5 * env(L, 0.003, 4) + tone(116, L, 'square') * 0.4 * env(L, 0.003, 4), t, 0.35)
        elif kind == 'tick': L = int(0.03 * SR); fadd(hp(noise(L)) * env(L, 0.0005, 120) + tone(1800, L) * env(L, 0.0005, 80), t, 0.35)
        elif kind == 'ding': L = int(1.4 * SR); fadd((tone(1568, L) + 0.6 * tone(2349, L) + 0.3 * tone(3136, L)) * env(L, 0.001, 3), t, 0.4)
        elif kind == 'pop': L = int(0.12 * SR); tt = np.arange(L) / SR; fadd(np.sin(2 * np.pi * (900 - 3000 * tt) * tt) * env(L, 0.001, 30), t, 0.6)
        elif kind == 'glitch':
            L = int(0.9 * SR); g = noise(L); g = np.round(g * 3) / 3; g *= (np.sin(np.arange(L) / SR * 2 * np.pi * 11) > 0)
            fadd(hp(g) * np.linspace(1, 0.2, L), t, 0.35)
        elif kind == 'gasp': L = int(0.4 * SR); fadd(lp(noise(L), 4) * np.sin(np.linspace(0, np.pi, L)), t, 0.25)
    vo = np.zeros(n)
    for c in clips:
        s = int(c['t0'] * SR); a = c['audio'][:max(0, n - s)]; vo[s:s + len(a)] += a
    # leichter Raum für die Stimmen
    rv = np.zeros(n)
    for d, g in ((0.031, 0.25), (0.047, 0.18), (0.071, 0.12)):
        k_ = int(d * SR); rv[k_:] += vo[:-k_] * g
    vo = vo + rv * 0.5
    env_v = np.convolve(np.abs(vo) > 0.03, np.ones(int(0.15 * SR)) / (0.15 * SR), 'same')
    duck = np.clip(1 - env_v * 0.75, 0.25, 1)
    # Tape-Stop beim Glitch (Musik runterpitchen)
    gs = int(t_glitch * SR); ge = min(n, gs + int(0.8 * SR))
    seg = mus[gs:ge]; idx = np.cumsum(np.linspace(1, 0.15, len(seg))); idx = np.clip(idx, 0, len(seg) - 1)
    mus[gs:ge] = np.interp(idx, np.arange(len(seg)), seg) * np.linspace(1, 0, len(seg))
    fxd = np.clip(1 - env_v * 0.5, 0.5, 1)
    mix = vo * 1.15 + mus * 0.34 * duck + fx * 0.55 * fxd
    mix = mix / (np.abs(mix).max() + 1e-9) * 0.92
    return mix


# ---------------------------------------------------------------- Animation – Hilfen
def ease(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def back(x, s=1.7):   # Überschwingen
    x = min(1.0, max(0.0, x)); x -= 1; return x * x * ((s + 1) * x + s) + 1
def lerp(a, b, k): return a + (b - a) * k
def key(t, ks):
    """Keyframes [(t, wert, easing)] -> Wert."""
    if t <= ks[0][0]: return ks[0][1]
    for (t0, v0, _), (t1, v1, e) in zip(ks, ks[1:]):
        if t <= t1:
            k = (t - t0) / max(1e-6, t1 - t0); k = {'e': ease, 'b': back, 'l': lambda x: x}[e](k)
            if isinstance(v0, tuple): return tuple(lerp(a, b, k) for a, b in zip(v0, v1))
            return lerp(v0, v1, k)
    return ks[-1][1]


def glyph_extents(cr, ch, size):
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(size)
    return cr.text_extents(ch)


def draw_glyph_char(cr, ch, x, y, size, col, t, look=(0, 0), mood='calm', legs=True, squash=0.0, blink_seed=0, tilt=0.0, alpha=1.0, body=1.0):
    """Ein Satzzeichen als Figur: Glyphe (Tinte-Rand), Augen mit Pupillen, Brauen je Stimmung, Beinchen. (x, y) = Fußpunkt."""
    size = size * {'.': 2.6, ',': 1.15, "'": 2.2}.get(ch, 1.0) * body
    e = glyph_extents(cr, ch, size)
    cr.new_path(); cr.save(); cr.translate(x, y); cr.rotate(tilt); cr.scale(1 + squash * 0.6, 1 - squash)
    leg = size * 0.16 if legs else 0.0
    gx = -e.width / 2 - e.x_bearing; gy = -leg - (e.y_bearing + e.height)
    if legs:
        cr.set_source_rgba(*INK, alpha); cr.set_line_width(size * 0.035); cr.set_line_cap(cairo.LINE_CAP_ROUND)
        ph = math.sin(t * 14) * size * 0.02 if mood == 'run' else 0
        for sx in (-1, 1):
            fx = sx * (e.width * 0.18 if ch != ',' else size * 0.07)
            cr.move_to(fx, -leg); cr.line_to(fx + ph * sx, -size * 0.02); cr.stroke()
            cr.save(); cr.translate(fx + ph * sx + sx * size * 0.03, -size * 0.015); cr.scale(1, 0.55); cr.arc(0, 0, size * 0.045, 0, 2 * math.pi); cr.restore(); cr.fill()
    if ch == ',':   # eigene, klar lesbare Komma-Form: runder Kopf + geschwungener Schwanz
        R = size * 0.2; hy = -leg - R * 1.05
        cr.new_path(); cr.arc(0, hy, R, 0, 2 * math.pi)
        cr.move_to(R * 0.95, hy + R * 0.1)
        cr.curve_to(R * 1.05, hy + R * 1.4, R * 0.2, hy + R * 2.3, -R * 0.75, hy + R * 2.55)
        cr.curve_to(-R * 0.1, hy + R * 1.9, R * 0.1, hy + R * 1.3, -R * 0.1, hy + R * 0.9)
        cr.close_path()
        cr.set_source_rgba(*INK, alpha); cr.set_line_width(size * 0.05); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke_preserve()
        cr.set_source_rgba(*col, alpha); cr.fill()
        top = hy - R; ew = R * 2.0; ey = hy - R * 0.1; ex = 0.0
    else:
        cr.move_to(gx, gy); cr.text_path(ch)
        cr.set_source_rgba(*INK, alpha); cr.set_line_width(size * 0.05); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke_preserve()
        cr.set_source_rgba(*col, alpha); cr.fill()
        # Augen im oberen, breitesten Teil der Glyphe
        top = gy + e.y_bearing; ew = max(e.width, size * 0.22)
        ey = top + {'.': 0.48, '?': 0.24, "'": 0.3}.get(ch, 0.3) * e.height
        ex = {'?': 0.08 * e.width}.get(ch, 0.0)
    r = size * 0.055 * (0.8 if ch in ".,'" else 1.0); sp = ew * (0.22 if ch in ".,'" else 0.2)
    blink = (math.sin(t * 1.3 + blink_seed) > 0.985)
    for sx in (-1, 1):
        cx_ = ex + sx * sp
        if blink:
            cr.set_source_rgba(*INK, alpha); cr.set_line_width(size * 0.018); cr.move_to(cx_ - r, ey); cr.line_to(cx_ + r, ey); cr.stroke(); continue
        rr = r * (1.35 if mood in ('shock', 'scared') else 1.0)
        cr.set_source_rgba(1, 1, 1, alpha); cr.arc(cx_, ey, rr, 0, 2 * math.pi); cr.fill_preserve()
        cr.set_source_rgba(*INK, alpha); cr.set_line_width(size * 0.012); cr.stroke()
        pr = rr * (0.42 if mood != 'shock' else 0.3)
        cr.arc(cx_ + look[0] * rr * 0.45, ey + look[1] * rr * 0.45, pr, 0, 2 * math.pi); cr.fill()
        # Brauen
        cr.set_line_width(size * 0.022); cr.set_line_cap(cairo.LINE_CAP_ROUND)
        by = ey - rr * 1.55
        if mood == 'angry': cr.move_to(cx_ - sx * rr * 1.1, by - rr * 0.35); cr.line_to(cx_ + sx * rr * 0.9, by + rr * 0.35)
        elif mood in ('scared', 'shock'): cr.move_to(cx_ - sx * rr * 1.1, by + rr * 0.25); cr.line_to(cx_ + sx * rr * 0.9, by - rr * 0.35)
        elif mood == 'smug': cr.move_to(cx_ - rr, by + (rr * 0.3 if sx < 0 else -rr * 0.2)); cr.line_to(cx_ + rr, by)
        else: cr.move_to(cx_ - rr, by); cr.line_to(cx_ + rr, by)
        cr.stroke()
    cr.restore()
    return e


def text_center(cr, s, x, y, size, col=INK, outline=0.0, ocol=PAPER, spacing=0.0, alpha=1.0):
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(size)
    e = cr.text_extents(s); cr.move_to(x - e.width / 2 - e.x_bearing, y); cr.text_path(s)
    if outline: cr.set_source_rgba(*ocol, alpha); cr.set_line_width(outline); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke_preserve()
    cr.set_source_rgba(*col, alpha); cr.fill()
    return e


# ---------------------------------------------------------------- Grandma, Besteck, Bühne
def grandma(cr, x, y, s, mood, t, holding=False):
    cr.new_path(); cr.save(); cr.translate(x, y); cr.scale(s, s)
    cr.set_line_width(7); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.set_line_cap(cairo.LINE_CAP_ROUND)
    wob = math.sin(t * 22) * 3 if mood == 'scared' else 0
    cr.translate(wob, 0)
    # Körper (Strickjacke)
    cr.move_to(-95, 150); cr.curve_to(-95, 40, -60, 10, 0, 10); cr.curve_to(60, 10, 95, 40, 95, 150); cr.close_path()
    cr.set_source_rgb(*PURPLE); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.stroke()
    for by in (60, 95, 130): cr.arc(0, by, 6, 0, 2 * math.pi); cr.fill()
    # Kopf
    cr.arc(0, -55, 62, 0, 2 * math.pi); cr.set_source_rgb(1.0, 0.86, 0.74); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.stroke()
    # Haare + Dutt
    cr.arc(0, -122, 30, 0, 2 * math.pi); cr.set_source_rgb(0.86, 0.86, 0.9); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.stroke()
    cr.arc(0, -62, 64, math.pi * 1.05, math.pi * 1.95); cr.set_source_rgb(0.86, 0.86, 0.9); cr.set_line_width(26); cr.stroke()
    cr.set_line_width(7); cr.set_source_rgb(*INK)
    # Brille
    for sx in (-1, 1):
        cr.arc(sx * 24, -58, 18, 0, 2 * math.pi); cr.stroke()
        pr = 4 if mood == 'scared' else 6
        cr.arc(sx * 24 + (math.sin(t * 9) * 3 if mood == 'scared' else 0), -56, pr, 0, 2 * math.pi); cr.fill()
    cr.move_to(-6, -58); cr.line_to(6, -58); cr.stroke()
    # Mund
    if mood == 'scared':
        cr.save(); cr.translate(0, -18); cr.scale(1, 1.3); cr.arc(0, 0, 10, 0, 2 * math.pi); cr.restore(); cr.fill()
        for k in range(2):   # Schweißtropfen
            dy = ((t * 1.6 + k * 0.5) % 1.0) * 50
            cr.save(); cr.translate(70 + k * 12, -80 + dy); cr.move_to(0, -12); cr.curve_to(9, 0, 9, 9, 0, 9); cr.curve_to(-9, 9, -9, 0, 0, -12)
            cr.set_source_rgb(0.4, 0.7, 1.0); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.set_line_width(4); cr.stroke(); cr.restore()
    else:
        cr.arc(0, -26, 18, 0.15 * math.pi, 0.85 * math.pi); cr.stroke()
    cr.restore()


def fork(cr, x, y, s, rot):
    cr.new_path(); cr.save(); cr.translate(x, y); cr.rotate(rot); cr.scale(s, s)
    cr.set_source_rgb(*INK)
    cr.rectangle(-9, -10, 18, 210); cr.fill()
    cr.move_to(-38, -10); cr.line_to(38, -10); cr.line_to(30, 20); cr.line_to(-30, 20); cr.close_path(); cr.fill()
    for k in (-30, -10, 10, 30): cr.rectangle(k - 5, -120, 10, 115); cr.fill()
    cr.restore()


def knife(cr, x, y, s, rot):
    cr.new_path(); cr.save(); cr.translate(x, y); cr.rotate(rot); cr.scale(s, s)
    cr.set_source_rgb(*INK); cr.rectangle(-10, 30, 20, 180); cr.fill()
    cr.move_to(-14, 30); cr.line_to(-14, -120); cr.curve_to(-14, -150, 22, -150, 22, -100); cr.line_to(16, 30); cr.close_path(); cr.fill()
    cr.restore()


def paper_bg(w, h, scale):
    rng = np.random.default_rng(1)
    n = rng.normal(0, 1, (h // 2 + 2, w // 2 + 2)).astype(np.float32)
    n = (n + np.roll(n, 1, 0) + np.roll(n, 1, 1)) / 3
    yy, xx = np.mgrid[0:h // 2 + 2, 0:w // 2 + 2]
    vig = 1 - 0.18 * (((xx / (w / 2) - 0.5) ** 2 + (yy / (h / 2) - 0.5) ** 2) * 1.6)
    img = np.zeros((h // 2 + 2, w // 2 + 2, 4), np.uint8)
    for i, c in enumerate((PAPER[2], PAPER[1], PAPER[0])):
        img[..., i] = np.clip((c * 255 + n * 5) * vig, 0, 255)
    img[..., 3] = 255
    s = cairo.ImageSurface.create_for_data(memoryview(img).cast('B'), cairo.FORMAT_ARGB32, w // 2 + 2, h // 2 + 2)
    return s, img


# ---------------------------------------------------------------- Szene
def build_events(clips):
    c = {i: cl for i, cl in enumerate(clips)}
    ev = {}
    ev['open'] = 0.0
    ev['l1'] = c[0]['t0']; ev['l2'] = c[1]['t0']; ev['squad'] = c[2]['t0'] + 0.55
    ev['per_go'] = c[3]['t0'] + 0.15; ev['per_back'] = c[4]['t1'] + 0.05; ev['wrong'] = c[4]['t0'] - 0.38
    ev['qm_go'] = c[5]['t0'] - 0.25; ev['qm_back'] = c[6]['t1'] + 0.05; ev['worse'] = c[6]['t0'] - 0.38
    ev['com_me'] = c[7]['t0']; ev['jump'] = c[7]['t1'] + 0.2; ev['rescue'] = ev['jump'] + 0.55
    ev['cheer'] = c[8]['t0']; ev['glitch'] = c[9]['t0'] - 0.75; ev['delete'] = c[9]['t1'] + 0.1
    ev['endcard'] = c[10]['t0'] - 0.05
    sfx = []
    word = "LET'S EAT GRANDMA"
    for i, ch in enumerate(word):
        if ch != ' ': sfx.append(('type', 0.05 + i * 0.03))
    sfx += [('bell', 0.6), ('whoosh', 0.55), ('whoosh', 0.7)]
    for k in range(3): sfx += [('whoosh', ev['squad'] + k * 0.28), ('boing', ev['squad'] + k * 0.28 + 0.3)]
    sfx += [('whoosh', ev['per_go']), ('boing', ev['per_go'] + 0.45), ('stamp', ev['wrong']), ('buzz', ev['wrong'] + 0.02), ('whoosh', ev['per_back'])]
    sfx += [('whoosh', ev['qm_go']), ('boing', ev['qm_go'] + 0.45), ('stamp', ev['worse']), ('buzz', ev['worse'] + 0.02), ('gasp', ev['worse'] + 0.1), ('whoosh', ev['qm_back'])]
    sfx += [('whoosh', ev['jump']), ('ding', ev['rescue']), ('pop', ev['rescue'] - 0.02)]
    sfx += [('glitch', ev['glitch']), ('pop', ev['delete'] + 0.25), ('gasp', ev['delete'] + 0.3), ('stamp', ev['endcard'])]
    # Timer-Ticks (10 → 1 bis zur Rettung)
    for k in range(10):
        sfx.append(('tick', ev['l2'] + k * (ev['rescue'] - ev['l2']) / 9.6))
    ev['sfx'] = sfx
    return ev


def frame(cr, t, ev, clips, bg, sc):
    cr.save(); cr.scale(sc, sc)
    cr.save(); cr.scale(2, 2); cr.set_source_surface(bg, -((int(t * 12) % 2)), -((int(t * 8) % 2))); cr.paint(); cr.restore()
    # Kamera (sanfte Push-ins auf Schlüsselmomente)
    zm = key(t, [(0, 1.06, 'e'), (1.2, 1.0, 'e'), (ev['per_go'], 1.0, 'e'), (ev['per_go'] + 0.5, 1.07, 'e'), (ev['per_back'], 1.0, 'e'),
                 (ev['qm_go'] + 0.5, 1.07, 'e'), (ev['qm_back'], 1.0, 'e'), (ev['jump'], 1.0, 'e'), (ev['rescue'], 1.12, 'e'), (ev['rescue'] + 1.2, 1.0, 'e'),
                 (ev['glitch'], 1.0, 'e'), (ev['delete'], 1.1, 'e'), (ev['endcard'], 1.0, 'e')])
    shake = 0.0
    for k_ in ('wrong', 'worse', 'rescue', 'endcard'):
        d = t - ev[k_]
        if 0 <= d < 0.35: shake += 14 * math.exp(-d * 10)
    gl = ev['glitch'] <= t < ev['glitch'] + 0.9
    cr.translate(W / 2 + shake * math.sin(t * 91), H * 0.5 + shake * math.cos(t * 73)); cr.scale(zm, zm); cr.translate(-W / 2, -H * 0.5)
    # Kopfzeile (Marke)
    cr.set_source_rgb(*INK); cr.rectangle(70, 150, 300, 8); cr.fill()
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(40); cr.move_to(70, 215); cr.show_text('COMMA SQUAD')
    cr.set_font_size(26); cr.move_to(70, 252); cr.set_source_rgb(*RED); cr.show_text('CASE 001 · THE DINNER')
    # Timer
    if t >= ev['l2'] - 0.3:
        if t < ev['rescue']: v = max(1, 10 - int((t - ev['l2']) / ((ev['rescue'] - ev['l2']) / 9.6)))
        elif t < ev['delete'] + 0.3: v = 1
        else: v = 10
        col = GREEN if ev['rescue'] <= t < ev['delete'] + 0.3 else RED
        pul = 1 + 0.06 * max(0, math.cos((t - ev['l2']) * 2 * math.pi * 9.6 / max(1, ev['rescue'] - ev['l2']))) if t < ev['rescue'] else 1
        cr.save(); cr.translate(900, 215); cr.scale(pul, pul)
        cr.set_source_rgb(*col); cr.rectangle(-140, -70, 280, 100); cr.fill()
        text_center(cr, f'0:{v:02d}', 0, 8, 78, PAPER)
        cr.restore()
    # ------- Satz
    stage = 'none'
    if t >= ev['per_go'] + 0.4 and t < ev['per_back'] + 0.15: stage = '.'
    if t >= ev['qm_go'] + 0.4 and t < ev['qm_back'] + 0.15: stage = '?'
    comma_in = ev['rescue'] - 0.05 <= t < ev['delete'] + 0.25
    l1 = "LET'S EAT"; l2 = 'GRANDMA'; size = 160; x0 = 95
    y1, y2 = 700, 875
    nch = len(l1 + l2) + 1
    shown = min(nch, int(t / 0.03) + 1)
    s1 = l1[:shown]; s2 = l2[:max(0, shown - len(l1) - 1)]
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(size)
    slam = key(t, [(0, 1.25, 'e'), (0.55, 1.0, 'b')])
    cr.save(); cr.translate(W / 2, (y1 + y2) / 2); cr.scale(slam, slam); cr.translate(-W / 2, -(y1 + y2) / 2)
    cr.set_source_rgb(*INK); cr.move_to(x0, y1); cr.show_text(s1); e1 = cr.text_extents(l1)
    cr.move_to(x0, y2); cr.show_text(s2); e2 = cr.text_extents(l2)
    end1 = x0 + e1.x_advance; end2 = x0 + e2.x_advance
    cr.new_path(); cr.restore()
    # fehlende Komma-Stelle markieren
    if ev['l1'] + 0.6 <= t < ev['rescue'] - 0.05 or ev['delete'] + 0.25 <= t < ev['endcard']:
        bl = 0.5 + 0.5 * math.sin(t * 10)
        cr.set_source_rgba(*RED, 0.45 + 0.55 * bl); cr.set_line_width(7)
        cr.move_to(end1 + 14, y1 + 20); cr.line_to(end1 + 30, y1 - 10); cr.line_to(end1 + 46, y1 + 20); cr.stroke()
        if t < ev['squad'] + 0.3:
            cr.set_source_rgb(*RED); cr.set_font_size(32); cr.move_to(end1 - 250, y1 - 150); cr.show_text('1 MISSING COMMA ↓')
    # Squiggle von Autocorrect unter dem Satz
    if t >= ev['glitch']:
        prog = ease((t - ev['glitch']) / 0.8); cr.set_source_rgb(*RED); cr.set_line_width(7)
        xs = np.linspace(x0, x0 + (max(end1, end2) - x0) * prog, 80)
        for row_y, endx in ((y1 + 30, end1), (y2 + 30, end2)):
            cr.new_path(); cr.move_to(xs[0], row_y)
            for xx in xs:
                if xx > endx: break
                cr.line_to(xx, row_y + 7 * math.sin(xx * 0.12 + t * 8))
            cr.stroke()
    # ------- Grandma + Besteck
    gx, gy = W / 2, 1100
    danger = key(t, [(0.3, 0.0, 'e'), (0.9, 1.0, 'b'), (ev['per_go'] + 0.4, 1.0, 'e'), (ev['per_go'] + 0.7, 1.6, 'b'), (ev['per_back'], 1.25, 'e'),
                     (ev['qm_go'] + 0.4, 1.25, 'e'), (ev['qm_go'] + 0.7, 2.0, 'b'), (ev['qm_back'], 1.7, 'e'), (ev['jump'] + 0.4, 2.1, 'e'), (ev['rescue'], 0.0, 'b'),
                     (ev['delete'] + 0.25, 0.0, 'e'), (ev['delete'] + 0.7, 2.2, 'b')])
    safe = ev['rescue'] <= t < ev['delete'] + 0.4
    # Teller
    cr.new_path(); cr.save(); cr.translate(gx, gy + 180); cr.scale(1, 0.28)
    cr.arc(0, 0, 300, 0, 2 * math.pi); cr.set_source_rgb(1, 1, 1); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.set_line_width(14); cr.stroke()
    cr.arc(0, 0, 220, 0, 2 * math.pi); cr.set_line_width(8); cr.stroke(); cr.restore()
    if safe:
        k = back((t - ev['rescue']) / 0.4)
        cr.save(); cr.translate(gx + 200, gy + 120); cr.scale(k, k)   # Kuchen
        cr.rectangle(-70, -60, 140, 80); cr.set_source_rgb(1.0, 0.85, 0.7); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.set_line_width(6); cr.stroke()
        cr.rectangle(-70, -60, 140, 22); cr.set_source_rgb(1.0, 0.45, 0.6); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.stroke()
        cr.arc(0, -78, 13, 0, 2 * math.pi); cr.set_source_rgb(*RED); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.stroke(); cr.restore()
    grandma(cr, gx, gy, 1.15, 'happy' if safe else ('scared' if danger > 0.5 else 'calm'), t)
    if safe:
        k = ease((t - ev['rescue']) / 0.35)
        fork(cr, lerp(gx - 330, gx - 125, k), lerp(gy - 250, gy + 40, k), 0.55, lerp(-0.6, 0.25, k))
    else:
        d = danger
        fork(cr, gx - 450 + d * 130 + math.sin(t * 3) * 6, gy + 110 - d * 20, 0.7, 0.3 + 0.08 * math.sin(t * 2.3))
        knife(cr, gx + 450 - d * 130 - math.sin(t * 3.4) * 6, gy + 110 - d * 20, 0.7, -0.3 - 0.08 * math.sin(t * 2.1))
    # ------- Squad (Boden) und Aktionen
    gnd = 1575
    homes = {'.': 215, '?': 540, ',': 865}
    cols = {'.': INK, '?': BLUE, ',': YEL}
    tags = {'.': 'PERIOD', '?': 'QUESTION MARK', ',': 'COMMA (ROOKIE)'}
    looks = {'.': (0.3, -0.4), '?': (0, -0.5), ',': (-0.3, -0.5)}
    for idx, ch in enumerate(('.', '?', ',')):
        t_in = ev['squad'] + idx * 0.28
        if t < t_in - 0.4: continue
        hx = homes[ch]; y = key(t, [(t_in - 0.4, -300.0, 'l'), (t_in, float(gnd), 'e')]) if t < t_in + 0.01 else gnd
        sq = 0.0; d = t - t_in
        if 0 <= d < 0.35: sq = 0.25 * math.exp(-d * 9) * math.cos(d * 30)
        x = hx; size = 200 if ch != '?' else 230; mood = 'calm'; legs = True; tilt = 0.0; look = looks[ch]
        # Period-Aktion
        if ch == '.' and ev['per_go'] <= t < ev['per_back'] + 0.45:
            if t < ev['per_back']:
                k = ease((t - ev['per_go']) / 0.45); jx, jy = end2 + 30, y2
                x = lerp(hx, jx, k); y = lerp(gnd, jy, k) - math.sin(k * math.pi) * 260; size = lerp(200, 120, k); legs = k < 0.95; mood = 'angry'
                if t >= ev['wrong']: mood = 'scared'
            else:
                k = ease((t - ev['per_back']) / 0.45); x = lerp(end2 + 30, hx, k); y = lerp(y2, gnd, k) - math.sin(k * math.pi) * 200; size = lerp(120, 200, k); mood = 'scared'
        if ch == '?' and ev['qm_go'] <= t < ev['qm_back'] + 0.45:
            if t < ev['qm_back']:
                k = ease((t - ev['qm_go']) / 0.45); jx, jy = end2 + 50, y2
                x = lerp(hx, jx, k); y = lerp(gnd, jy, k) - math.sin(k * math.pi) * 260; size = lerp(230, 160, k); legs = k < 0.95; mood = 'smug'
                if t >= ev['worse']: mood = 'scared'
            else:
                k = ease((t - ev['qm_back']) / 0.45); x = lerp(end2 + 50, hx, k); y = lerp(y2, gnd, k) - math.sin(k * math.pi) * 200; size = lerp(160, 230, k); mood = 'scared'
        if ch == ',':
            if ev['com_me'] <= t < ev['jump']: mood = 'scared'; look = (0, 0)
            if t >= ev['jump']:
                k = ease((t - ev['jump']) / 0.55); jx, jy = end1 + 26, y1 + 28
                if t < ev['delete'] + 0.25:
                    x = lerp(hx, jx, k); y = lerp(gnd, jy, k) - math.sin(k * math.pi) * 420; size = lerp(200, 125, k); legs = k < 0.95
                    tilt = (1 - k) * 4 * math.pi if k < 1 else 0.0; mood = 'calm' if k < 1 else 'calm'
                    if t >= ev['glitch']: mood = 'scared'
                else:
                    k2 = ease((t - ev['delete'] - 0.25) / 0.35)
                    x = jx; y = jy + k2 * 60; size = 125 * (1 - k2); legs = False; mood = 'shock'
                    if size < 4: continue
        if t >= ev['cheer'] and t < ev['glitch'] and ch != ',':
            y -= abs(math.sin((t - ev['cheer']) * 9 + idx)) * 50; mood = 'calm'
        if t >= ev['glitch'] and ch != ',': mood = 'shock'; look = (0.2, -0.8)
        draw_glyph_char(cr, ch, x, y, size, cols[ch], t, look, mood, legs, sq, idx * 2.1, tilt)
        # Namensschild beim Auftritt
        if t_in <= t < ev['per_go'] - 0.1:
            al = min(1, (t - t_in) / 0.2)
            cr.set_source_rgba(*cols[ch] if ch != '.' else INK, al); cr.rectangle(hx - 118, gnd + 22, 236, 44); cr.fill()
            text_center(cr, tags[ch], hx, gnd + 54, 23, PAPER if ch != ',' else INK, alpha=al)
    # Stempel WRONG / WORSE
    for k_, word in (('wrong', 'WRONG'), ('worse', 'WORSE')):
        d = t - ev[k_]
        if 0 <= d < 1.0:
            s = key(d, [(0, 2.2, 'e'), (0.12, 1.0, 'e')]); al = 1 if d < 0.8 else (1 - d) / 0.2
            cr.save(); cr.translate(W / 2, 1110); cr.rotate(-0.12); cr.scale(s, s)
            cr.set_source_rgba(*RED, 0.92 * al); cr.set_line_width(14); cr.rectangle(-270, -95, 540, 160); cr.stroke()
            text_center(cr, word, 0, 30, 130, RED, alpha=0.92 * al); cr.restore()
    # Rettung: Schockwelle + Konfetti
    d = t - ev['rescue']
    if 0 <= d < 0.6:
        cr.new_path(); cr.set_source_rgba(*YEL, 1 - d / 0.6); cr.set_line_width(18 * (1 - d / 0.6) + 2); cr.arc(end1 + 30, y1, 40 + d * 900, 0, 2 * math.pi); cr.stroke()
    if ev['cheer'] - 0.4 <= t < ev['glitch']:
        rnd = random.Random(7)
        for i in range(70):
            px = rnd.uniform(0, W); sp = rnd.uniform(250, 520); ph = rnd.uniform(0, 6)
            py = -40 + (t - ev['cheer'] + 0.4) * sp + rnd.uniform(-200, 0)
            if py > H: continue
            cr.save(); cr.translate(px + 30 * math.sin(t * 3 + ph), py); cr.rotate(t * 5 + ph)
            cr.set_source_rgb(*rnd.choice([RED, BLUE, YEL, GREEN, INK])); cr.rectangle(-9, -5, 18, 10); cr.fill(); cr.restore()
    # Autocorrect-Bösewicht
    if t >= ev['glitch']:
        k = back((t - ev['glitch']) / 0.6)
        ax, ay = lerp(W + 200, W / 2 + 255, k), 1070
        cr.save(); cr.translate(ax, ay)
        cr.set_source_rgb(*RED); cr.set_line_width(26); cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_join(cairo.LINE_JOIN_ROUND)
        xs = np.linspace(-150, 150, 60); cr.move_to(xs[0], 10 * math.sin(xs[0] * 0.07 + t * 10))
        for xx in xs: cr.line_to(xx, 22 * math.sin(xx * 0.06 + t * 10))
        cr.stroke()
        for sx in (-1, 1):
            cr.set_source_rgb(1, 1, 1); cr.arc(sx * 36 + 20, -55, 26, 0, 2 * math.pi); cr.fill_preserve(); cr.set_source_rgb(*INK); cr.set_line_width(5); cr.stroke()
            cr.arc(sx * 36 + 14, -52, 11, 0, 2 * math.pi); cr.fill()
            cr.set_line_width(8); cr.move_to(sx * 36 + 20 - sx * 28, -100); cr.line_to(sx * 36 + 20 + sx * 22, -80); cr.stroke()
        cr.set_line_width(6); cr.arc(20, -10, 26, 0.1 * math.pi, 0.9 * math.pi); cr.stroke()   # Grinsen
        # Cursor-Hand
        cr.set_source_rgb(*INK); cr.rectangle(-210, -90, 8, 70); cr.fill()
        cr.restore()
        text_center(cr, 'AUTOCORRECT', ax + 20, ay - 95, 38, RED, outline=8)
    # Glitch-Streifen
    if gl:
        rnd = random.Random(int(t * 20))
        for i in range(6):
            yy = rnd.uniform(300, 1700); hh = rnd.uniform(8, 40)
            cr.set_source_rgba(*rnd.choice([RED, BLUE, INK]), 0.35); cr.rectangle(0, yy, W, hh); cr.fill()
    # Untertitel (gesprochene Zeile) – oben, außerhalb der Plattform-Bedienelemente
    for c in clips:
        if c['t0'] - 0.05 <= t < c['t1'] + 0.2 and t < ev['endcard']:
            who = {'NAR': None, 'PER': 'PERIOD', 'QM': 'QUESTION MARK', 'COM': 'COMMA', 'AUTO': 'AUTOCORRECT'}[c['who']]
            col = {'NAR': INK, 'PER': INK, 'QM': BLUE, 'COM': (0.85, 0.5, 0.0), 'AUTO': RED}[c['who']]
            pop = back(min(1, (t - c['t0'] + 0.05) / 0.18))
            cr.save(); cr.translate(W / 2, 430); cr.scale(pop, pop)
            txt = c['text'].upper()
            cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); fs = 50
            cr.set_font_size(fs); e = cr.text_extents(txt)
            while e.x_advance > W - 140: fs -= 2; cr.set_font_size(fs); e = cr.text_extents(txt)
            bw = e.x_advance + 56
            cr.set_source_rgb(*col); cr.rectangle(-bw / 2, -58, bw, 82); cr.fill()
            text_center(cr, txt, 0, 0, fs, PAPER)
            if who:
                cr.set_font_size(26); e2 = cr.text_extents(who); cr.set_source_rgb(*col); cr.move_to(-bw / 2, -70); cr.show_text(who)
            cr.restore()
    cr.restore()
    # Endkarte
    if t >= ev['endcard']:
        d = t - ev['endcard']; al = min(1, d / 0.25)
        cr.save(); cr.scale(sc, sc)
        cr.set_source_rgba(*INK, 0.86 * al); cr.paint()
        k = back(d / 0.5)
        cr.save(); cr.translate(W / 2, 760); cr.scale(k, k)
        cr.set_source_rgb(*YEL); cr.rectangle(-420, -150, 840, 230); cr.fill()
        text_center(cr, 'COMMA', 0, -40, 120, INK); text_center(cr, 'SQUAD', 0, 70, 120, INK); cr.restore()
        text_center(cr, 'EPISODE 2: SAVE THE COMMA', W / 2, 1010, 50, PAPER, alpha=al)
        if d > 0.6: text_center(cr, 'Which sentence should', W / 2, 1300, 62, YEL, alpha=min(1, (d - 0.6) / 0.3))
        if d > 0.6: text_center(cr, 'we save next?', W / 2, 1385, 62, YEL, alpha=min(1, (d - 0.6) / 0.3))
        cr.restore()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--preview', action='store_true'); ap.add_argument('--still', type=float, nargs='*')
    a = ap.parse_args()
    clips, T = voices(); ev = build_events(clips); T = clips[-1]['t1'] + 1.3
    print('Länge', round(T, 1), {k: round(v, 2) for k, v in ev.items() if k != 'sfx'})
    sc = 0.4 if a.preview else 1.0; w, h = int(W * sc), int(H * sc)
    bg, _keep = paper_bg(W, H, sc)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); cr = cairo.Context(surf)
    if a.still is not None:
        for s in a.still:
            frame(cr, s, ev, clips, bg, sc); surf.write_to_png(f'{a.out}_{s:05.2f}.png')
        return
    mix = synth_audio(T, clips, ev)
    work = Path(tempfile.mkdtemp(prefix='comma_'))
    with wave.open(str(work / 'a.wav'), 'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes((np.stack([mix, mix], 1) * 32767).astype(np.int16).tobytes())
    pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{w}x{h}', '-r', str(FPS), '-i', 'pipe:0',
                           '-i', str(work / 'a.wav'), '-vf', f'scale={W}:{H}:flags=lanczos' if a.preview else 'null', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11',
                           '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k', '-shortest',
                           '-movflags', '+faststart', a.out], stdin=subprocess.PIPE)
    for f in range(int(T * FPS)):
        frame(cr, f / FPS, ev, clips, bg, sc); surf.flush(); pr.stdin.write(bytes(surf.get_data()))
    pr.stdin.close()
    if pr.wait() != 0: raise SystemExit('ffmpeg fehlgeschlagen')
    print('Fertig:', a.out, f'{T:.1f} s')


if __name__ == '__main__':
    main()
