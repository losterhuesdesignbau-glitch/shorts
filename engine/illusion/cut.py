"""IMPOSSIBLE – Endschnitt: Shots aneinander, Stimme (Kokoro), große Texte, Musik (Celesta/Pad/Bass aus der Soundfont), SFX.

python cut.py cases/impossible_001.json <bilder-ordner> <ausgabe.mp4>      (Bilder in <ordner>/<shot>/%04d.png)
Redaktion (Texte, Stimme, Geräusche) steht im Block "edit" der Falldatei. *Wort* = gelb hervorgehoben.
"""
import json
import re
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
YEL = '&H2EC8FF&'


class Orch(A.Orchestra):
    PROG = dict(A.Orchestra.PROG, celesta=8, glock=9, musicbox=10, vibes=11, pad=89, synbass=38, harp=46)


def env(n, a, d):
    t = np.arange(n) / SR; return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)


def put(buf, x, t, g=1.0):
    i = int(t * SR)
    if i >= len(buf): return
    m = min(len(x), len(buf) - i); buf[i:i + m] += x[:m] * g


# ---------------------------------------------------------------- Ton
def impact(rng):
    n = int(2.2 * SR); t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * (38 + 60 * np.exp(-t * 9)) * t) * np.exp(-t * 2.2)
    nz = lfilter(*butter(2, 900 / (SR / 2)), rng.standard_normal(n)) * np.exp(-t * 7) * 0.5
    return boom + nz


def riser(rng, dur):
    n = int(dur * SR); t = np.linspace(0, 1, n)
    y = np.zeros(n); seg = int(0.05 * SR)
    for k in range(0, n, seg):          # Rauschen mit steigender Mittenfrequenz
        f = 400 + 5000 * t[k] ** 2; m = min(seg, n - k)
        b, a = butter(2, [f * 0.7 / (SR / 2), min(0.95, f * 1.4 / (SR / 2))], 'band')
        y[k:k + m] = lfilter(b, a, rng.standard_normal(m))
    return y * t ** 2.2


def snap(rng):
    n = int(0.5 * SR); t = np.arange(n) / SR
    click = np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 90) + rng.standard_normal(n) * np.exp(-t * 300) * 0.5
    thud = np.sin(2 * np.pi * 110 * t) * np.exp(-t * 18)
    return click + thud * 0.8


def music(total, ed):
    o = Orch(total)
    # a-Moll, verträumt: Am9 – Fmaj7 – C – G (je 2,4 s), Celesta-Arpeggio in Achteln (0,3 s)
    chords = [[57, 60, 64, 71], [53, 57, 60, 64], [48, 55, 60, 64], [55, 59, 62, 67]]
    bass = [45, 41, 36, 43]
    bar = 2.4; t = 0.0; i = 0
    while t < total - 0.2:
        ch = chords[i % 4]; d = min(bar, total - t)
        o.note('pad', [c - 12 for c in ch[:3]], t, d, 58, 0.55, 1.2)
        for k in range(8):
            tt = t + k * 0.3
            if tt < total - 0.3: o.note('celesta', ch[[0, 1, 2, 3, 2, 1, 3, 2][k]] + 12, tt, 0.28, 70 if k % 2 == 0 else 58, 0.5, 0.6)
        if t >= ed['bass_from']:
            for k in range(4):
                tt = t + k * 0.6
                if tt < total - 0.3: o.note('synbass', bass[i % 4] - 12, tt, 0.4, 92 if k % 2 == 0 else 74, 0.55, 0.15)
        t += bar; i += 1
    for t0 in ed.get('glock', []): o.note('glock', [84, 88, 91], t0, 0.5, 85, 0.55, 1.5)
    y = o.buf[:int(total * SR)].copy()
    return y / (np.abs(y).max() + 1e-9)


def sound(total, ed):
    rng = np.random.default_rng(7); n = int(total * SR); y = np.zeros(n)
    y += A.whoosh(n, ed['whoosh'], rng) * 0.55
    for t in ed['impact']: put(y, impact(rng), t, 0.9)
    for t0, t1 in ed['riser']: put(y, riser(rng, t1 - t0), t0, 0.22)
    for t in ed['snap']: put(y, snap(rng), t, 0.7)
    return y


# ---------------------------------------------------------------- Texte
def mark(txt):
    return re.sub(r'\*([^*]+)\*', lambda m: f'{{\\c{YEL}}}{m.group(1)}{{\\c&HFFFFFF&}}', txt)


def subs(path, ed, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Head,Inter Display Black,104,&H00FFFFFF,&H00FFFFFF,&H00241A14,&H78000000,0,0,0,0,100,100,0,0,1,9,4,5,40,40,0,1
Style: Mid,Inter Display Black,120,&H00FFFFFF,&H00FFFFFF,&H00241A14,&H78000000,0,0,0,0,100,100,0,0,1,10,5,5,40,40,0,1
Style: Lab,Inter Display Black,66,&H00FFFFFF,&H00FFFFFF,&H00241A14,&H78000000,0,0,0,0,100,100,0,0,1,7,3,5,30,30,0,1
Style: Badge,Inter Display Black,44,&H00FFFFFF,&H00FFFFFF,&H00241A14,&H64000000,0,0,0,0,100,100,2,0,3,14,0,7,60,0,70,1
Style: End,Inter Display Black,110,&H00FFFFFF,&H00FFFFFF,&H00241A14,&H78000000,0,0,0,0,100,100,0,0,1,10,5,5,40,40,0,1
Style: Flash,Inter Display Black,10,&H00FFFFFF,&H00FFFFFF,&H00FFFFFF,&H00FFFFFF,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    T = A.ass_time; e = []
    for t0, t1, txt, y, style in ed['texts']:
        pop = '\\fscx118\\fscy118\\t(0,160,\\fscx100\\fscy100)'
        e.append(f'Dialogue: 4,{T(t0)},{T(t1)},{style},,0,0,0,,{{\\pos({W // 2},{int(y * H)}){pop}\\fad(0,90)}}{mark(txt)}')
    for t0, t1, txt in ed['badges']:
        e.append(f'Dialogue: 5,{T(t0)},{T(t1)},Badge,,0,0,0,,{txt}')
    for t in ed['flash']:
        e.append(f'Dialogue: 9,{T(t)},{T(t + 0.22)},Flash,,0,0,0,,{{\\pos(0,0)\\fad(0,200)\\p1}}m 0 0 l {W} 0 {W} {H} 0 {H}{{\\p0}}')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- Schnitt
def main(case_path, png_dir, out):
    case = json.loads(Path(case_path).read_text()); ed = case['edit']
    cuts = ed['cuts']                    # [[shot, Frames]]
    total = sum(n for _, n in cuts) / FPS
    work = Path(tempfile.mkdtemp(prefix='ill_'))
    vo = np.zeros(int(total * SR) + SR)
    free = 0.0
    for t, txt in ed['voice']:
        v = A.voice(txt, 1 / ed.get('speed', 1.0), 'en', ed.get('voice_spec', 'kokoro:af_heart'), quick=True)
        t = max(t, free); put(vo, v, t); free = t + len(v) / SR + 0.08
        print(f'Stimme {t:5.2f}-{free:5.2f}: {txt}')
    vo = vo[:int(total * SR)]
    mus = music(total, ed); sfx = sound(total, ed)
    duck = np.clip(1 - np.convolve(np.abs(vo) > 0.02, np.ones(int(0.2 * SR)) / (0.2 * SR), 'same') * 0.5, 0.5, 1)
    mix = vo * 0.95 + mus * 0.42 * duck + sfx * 0.5
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.89
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', ed, total)
    ins, fc = [], ''
    for k, (shot, n) in enumerate(cuts):
        ins += ['-framerate', str(FPS), '-start_number', '1', '-i', str(Path(png_dir) / shot / '%04d.png')]
        fc += f'[{k}:v]trim=end_frame={n},setpts=PTS-STARTPTS,scale={W}:{H}:flags=lanczos[s{k}];'
    fc += ''.join(f'[s{k}]' for k in range(len(cuts))) + f'concat=n={len(cuts)}:v=1[c];'
    fc += f"[c]eq=saturation=1.05:contrast=1.03,unsharp=5:5:0.35,subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}[v]"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *ins, '-i', str(work / 'a.wav'), '-filter_complex', fc, '-map', '[v]', '-map', f'{len(cuts)}:a',
                    '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-t', f'{total:.3f}', '-r', str(FPS), '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                    '-maxrate', '16M', '-bufsize', '32M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k',
                    '-movflags', '+faststart', str(out)], check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    main(*sys.argv[1:4])
