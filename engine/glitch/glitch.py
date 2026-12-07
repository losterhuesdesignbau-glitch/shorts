"""BRAIN GLITCH – kurze Wahrnehmungs-Experimente, die im Kopf des Zuschauers passieren (nicht auf dem Bildschirm).
Test 01 „The Color That Isn't There“: 20 s auf das Negativbild starren → das Schwarz-Weiß-Bild erscheint farbig (Nachbild).
2D (pycairo + numpy), Flüsterstimme (Kokoro), Drone/Herzschlag.

  python glitch.py <case.json> <out.mp4> [--preview] [--still SEK ...]
"""
import argparse
import json
import math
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

W, H, FPS, SR = 1080, 1920, 30, 44100
FONT = 'Inter Display Black'
IMG_Y0, IMG_H = 300, 1320          # Bildbereich (oben Titelzeile, unten frei für Plattform-UI)


# ---------------------------------------------------------------- Motiv: große, satte Farbflächen (für starkes Nachbild)
def scene(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); cr = cairo.Context(s); cr.scale(w / 1080, h / IMG_H)
    g = cairo.LinearGradient(0, 0, 0, 820)
    for t, c in ((0, (0.05, 0.12, 0.55)), (0.4, (0.55, 0.15, 0.6)), (0.72, (0.98, 0.35, 0.2)), (1.0, (1.0, 0.72, 0.15))): g.add_color_stop_rgb(t, *c)
    cr.set_source(g); cr.rectangle(0, 0, 1080, IMG_H); cr.fill()
    cr.set_source_rgb(1.0, 0.2, 0.1); cr.arc(540, 470, 210, 0, 2 * math.pi); cr.fill()                           # Sonne
    def ridge(y0, amp, col, seed, n=9):
        rnd = np.random.default_rng(seed); xs = np.linspace(-40, 1120, n); ys = y0 - rnd.uniform(0, amp, n)
        cr.move_to(-40, 950); cr.line_to(xs[0], ys[0])
        for i in range(1, n):
            cx = (xs[i - 1] + xs[i]) / 2; cr.curve_to(cx, ys[i - 1], cx, ys[i], xs[i], ys[i])
        cr.line_to(1120, 950); cr.close_path(); cr.set_source_rgb(*col); cr.fill()
    ridge(800, 200, (0.35, 0.12, 0.55), 3, 7)
    ridge(850, 120, (0.12, 0.1, 0.42), 5, 8)
    g2 = cairo.LinearGradient(0, 860, 0, IMG_H); g2.add_color_stop_rgb(0, 0.0, 0.55, 0.65); g2.add_color_stop_rgb(1, 0.0, 0.25, 0.45)
    cr.set_source(g2); cr.rectangle(0, 860, 1080, IMG_H - 860); cr.fill()                                     # See
    for k in range(7):                                                                                        # Spiegelung der Sonne
        cr.set_source_rgb(1.0, 0.45 - k * 0.03, 0.12); cr.rectangle(540 - 170 + k * 20, 885 + k * 32, 340 - k * 40, 14); cr.fill()
    cr.set_source_rgb(0.05, 0.55, 0.15); cr.move_to(-20, IMG_H); cr.curve_to(200, 1110, 480, 1130, 680, 1180); cr.curve_to(850, 1220, 1000, 1170, 1100, 1160); cr.line_to(1100, IMG_H); cr.close_path(); cr.fill()
    cr.set_source_rgb(0.9, 0.08, 0.1); cr.move_to(250, 1010); cr.line_to(390, 1010); cr.line_to(368, 1045); cr.line_to(272, 1045); cr.close_path(); cr.fill()
    cr.set_source_rgb(1.0, 0.9, 0.1); cr.move_to(322, 1004); cr.line_to(322, 870); cr.line_to(388, 998); cr.close_path(); cr.fill()
    cr.set_source_rgb(0.35, 0.2, 0.08); cr.set_line_width(28); cr.move_to(880, IMG_H); cr.curve_to(860, 1120, 900, 1000, 930, 900); cr.stroke()
    cr.set_source_rgb(0.0, 0.7, 0.25)
    for a in (-2.6, -2.0, -1.2, -0.6, 0.0, 0.5):
        cr.save(); cr.translate(930, 900); cr.rotate(a); cr.move_to(0, 0); cr.curve_to(60, -40, 150, -30, 200, 20); cr.curve_to(130, 0, 60, 10, 0, 0); cr.fill(); cr.restore()
    s.flush()
    a = np.frombuffer(s.get_data(), np.uint8).reshape(h, s.get_stride() // 4, 4)[:, :w, :3].astype(np.float32)   # BGR
    return a


def variants(w, h):
    rgb = scene(w, h)
    lum = (0.114 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.299 * rgb[..., 2])[..., None]
    gray = np.repeat(lum, 3, 2)
    neg = 255 - rgb
    # Negativ satter machen (stärkeres Nachbild)
    m = neg.mean(axis=2, keepdims=True); neg = np.clip(m + (neg - m) * 1.35, 0, 255)
    return rgb, gray, neg


def to_surface(arr):
    h, w = arr.shape[:2]; buf = np.zeros((h, w, 4), np.uint8); buf[..., :3] = arr.astype(np.uint8); buf[..., 3] = 255
    s = cairo.ImageSurface.create_for_data(memoryview(buf).cast('B'), cairo.FORMAT_ARGB32, w, h); return s, buf


def text_c(cr, s, x, y, size, col=(1, 1, 1), alpha=1.0, outline=0.0):
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); cr.set_font_size(size)
    e = cr.text_extents(s); cr.move_to(x - e.width / 2 - e.x_bearing, y); cr.text_path(s)
    if outline: cr.set_source_rgba(0, 0, 0, alpha); cr.set_line_width(outline); cr.stroke_preserve()
    cr.set_source_rgba(*col, alpha); cr.fill()


# ---------------------------------------------------------------- Ton
def voice_lines(c):
    out = []
    for t, txt in c['lines']:
        a, _, _, _ = tts.synth_kokoro('kokoro:' + c.get('voice', 'af_nicole'), [{'raw': w} for w in txt.split()], c.get('speed', 0.95))
        a = np.asarray(a, np.float64); a = a / (np.abs(a).max() + 1e-9) * 0.9
        out.append((t, txt, a))
    return out


def audio(c, T, lines):
    n = int((T + 0.5) * SR); y = np.zeros(n); tt = np.arange(n) / SR
    s0, s1 = c['stare']
    # Drone: zwei leicht verstimmte tiefe Töne, die während des Starrens anschwellen
    env = np.clip((tt - s0) / (s1 - s0), 0, 1) * (tt < s1) + (tt < s0) * 0.25
    for f, g in ((55, 0.5), (55.6, 0.45), (110, 0.18), (164.8, 0.08)):
        y += np.sin(2 * np.pi * f * tt) * g * (0.15 + 0.85 * env)
    y *= 0.22
    # Herzschlag während des Starrens, schneller werdend
    t = s0 + 0.6; rate = 1.0
    while t < s1 - 0.3:
        for dt, g in ((0, 1.0), (0.18, 0.6)):
            L = int(0.18 * SR); k = np.arange(L) / SR; b = np.sin(2 * np.pi * 48 * k) * np.exp(-k * 22) * g
            s = int((t + dt) * SR); y[s:s + L] += b[:max(0, n - s)] * 0.5
        t += rate; rate = max(0.55, rate * 0.97)
    # Umschalten: Stille + „Shhh“-Wusch + tiefer Schlag
    s = int(s1 * SR); y[s:] *= 0.15
    L = int(0.6 * SR); k = np.arange(L) / SR; boom = np.sin(2 * np.pi * (60 - 25 * k) * k) * np.exp(-k * 5)
    y[s:s + L] += boom[:max(0, n - s)] * 0.7
    rng = np.random.default_rng(2); L = int(0.5 * SR); wh = np.convolve(rng.standard_normal(L), np.ones(20) / 20, 'same') * np.sin(np.linspace(0, np.pi, L)) ** 2
    s = int((s1 - 0.35) * SR); y[s:s + L] += wh[:max(0, n - s)] * 1.2
    # Schluss: heller Ton
    e0 = c.get('end_card', T - 3)
    L = int(2.5 * SR); k = np.arange(L) / SR; chime = (np.sin(2 * np.pi * 880 * k) + 0.5 * np.sin(2 * np.pi * 1320 * k)) * np.exp(-k * 2)
    s = int(e0 * SR); y[s:s + L] += chime[:max(0, n - s)] * 0.12
    vo = np.zeros(n)
    for t, _, a in lines:
        s = int(t * SR); vo[s:s + len(a)] += a[:max(0, n - s)]
    rv = np.zeros(n)
    for d, g in ((0.04, 0.3), (0.07, 0.2), (0.11, 0.12)):
        k = int(d * SR); rv[k:] += vo[:-k] * g
    ev = np.convolve(np.abs(vo) > 0.03, np.ones(int(0.2 * SR)) / (0.2 * SR), 'same')
    mix = vo * 1.2 + rv * 0.35 + y * 0.8 * np.clip(1 - ev * 0.7, 0.3, 1)
    return mix / (np.abs(mix).max() + 1e-9) * 0.9


# ---------------------------------------------------------------- Bild
def frame(cr, t, c, S, lines, sc):
    s0, s1 = c['stare']; T = c['dur']
    cr.save(); cr.scale(sc, sc)
    cr.set_source_rgb(0.02, 0.02, 0.025); cr.paint()
    # Titelzeile (ruhig, klein)
    cr.set_source_rgb(1, 1, 1); cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(34); cr.move_to(70, 150); cr.show_text('BRAIN GLITCH')
    cr.set_source_rgb(1, 0.2, 0.25); cr.set_font_size(26); cr.move_to(70, 190); cr.show_text(c.get('test', 'TEST 01 · THE COLOR THAT ISN\'T THERE'))
    which = 'gray' if (t < s0 or t >= s1) else 'neg'
    if t >= c.get('end_card', T): which = 'none'
    if which != 'none':
        cr.save(); cr.translate(0, IMG_Y0); cr.set_source_surface(S[which][0], 0, 0); cr.paint(); cr.restore()
    # Punkt in der Mitte (nach Umschalten noch kurz sichtbar)
    dot = s0 - 0.6 <= t < s1 + 1.4
    cx, cy = W / 2, IMG_Y0 + IMG_H / 2
    if dot:
        cr.set_source_rgb(0, 0, 0); cr.arc(cx, cy, 13, 0, 2 * math.pi); cr.fill()
        cr.set_source_rgb(1, 0.1, 0.15); cr.arc(cx, cy, 9, 0, 2 * math.pi); cr.fill()
    # Texte: nur außerhalb der Starr-Phase oder ganz ruhig
    if t < s0 - 0.2:
        a = min(1, t / 0.25)
        cr.set_source_rgba(0, 0, 0, 0.55 * a); cr.rectangle(0, IMG_Y0 + 80, W, 260); cr.fill()
        text_c(cr, 'THIS PICTURE IS', W / 2, IMG_Y0 + 180, 74, alpha=a)
        text_c(cr, 'BLACK & WHITE', W / 2, IMG_Y0 + 280, 96, (1, 0.25, 0.3), alpha=a)
    elif t < s1:
        rem = max(0, int(math.ceil(s1 - t)))
        text_c(cr, 'STARE AT THE RED DOT', W / 2, 270, 46, (1, 1, 1), 0.9)
        cr.set_source_rgba(0, 0, 0, 0.6); cr.arc(cx, cy + 70, 30, 0, 2 * math.pi); cr.fill()
        text_c(cr, str(rem), cx, cy + 84, 34, (1, 1, 1), 0.85)
        # Fortschrittsring (sehr dünn, langsam) – lenkt nicht ab
        cr.set_source_rgba(1, 1, 1, 0.5); cr.set_line_width(3); cr.arc(cx, cy, 42, -math.pi / 2, -math.pi / 2 + 2 * math.pi * (t - s0) / (s1 - s0)); cr.stroke()
    elif t < c.get('end_card', T):
        if t > s1 + 4.2:
            a = min(1, (t - s1 - 4.2) / 0.4)
            cr.set_source_rgba(0, 0, 0, 0.55 * a); cr.rectangle(0, IMG_Y0 + IMG_H - 330, W, 250); cr.fill()
            text_c(cr, 'IT WAS NEVER', W / 2, IMG_Y0 + IMG_H - 230, 76, alpha=a)
            text_c(cr, 'IN COLOR.', W / 2, IMG_Y0 + IMG_H - 135, 96, (1, 0.25, 0.3), alpha=a)
    else:
        d = t - c['end_card']; a = min(1, d / 0.3)
        text_c(cr, 'WHAT COLOR', W / 2, 760, 92, alpha=a)
        text_c(cr, 'WAS THE SUN?', W / 2, 870, 92, (1, 0.25, 0.3), alpha=a)
        text_c(cr, 'comment below', W / 2, 960, 44, (0.8, 0.8, 0.85), alpha=a)
        if d > 0.8: text_c(cr, 'TEST 02 · TOMORROW', W / 2, 1180, 48, (1, 1, 1), alpha=min(1, (d - 0.8) / 0.3))
    cr.restore()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('case'); ap.add_argument('out'); ap.add_argument('--preview', action='store_true'); ap.add_argument('--still', type=float, nargs='*')
    a = ap.parse_args(); c = json.loads(Path(a.case).read_text(encoding='utf-8'))['glitch']
    sc = 0.4 if a.preview else 1.0; w, h = int(W * sc), int(H * sc)
    iw, ih = W, IMG_H
    rgb, gray, neg = variants(iw, ih)
    S = {'gray': to_surface(gray), 'neg': to_surface(neg)}
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); cr = cairo.Context(surf)
    lines = voice_lines(c) if a.still is None else []
    T = c['dur']
    if a.still is not None:
        for s in a.still: frame(cr, s, c, S, lines, sc); surf.write_to_png(f'{a.out}_{s:05.2f}.png')
        return
    mix = audio(c, T, lines); work = Path(tempfile.mkdtemp(prefix='glitch_'))
    with wave.open(str(work / 'a.wav'), 'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes((np.stack([mix, mix], 1) * 32767).astype(np.int16).tobytes())
    pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{w}x{h}', '-r', str(FPS), '-i', 'pipe:0',
                           '-i', str(work / 'a.wav'), '-vf', f'scale={W}:{H}:flags=lanczos' if a.preview else 'null', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11',
                           '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-maxrate', '14M', '-bufsize', '28M', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-ar', '48000', '-b:a', '160k', '-shortest', '-movflags', '+faststart', a.out], stdin=subprocess.PIPE)
    for f in range(int(T * FPS)):
        frame(cr, f / FPS, c, S, lines, sc); surf.flush(); pr.stdin.write(bytes(surf.get_data()))
    pr.stdin.close()
    if pr.wait() != 0: raise SystemExit('ffmpeg fehlgeschlagen')
    print('Fertig:', a.out)


if __name__ == '__main__':
    main()
