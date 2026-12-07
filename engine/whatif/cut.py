"""IMPOSSIBLE SKIES – Endschnitt: ruhiger Erzähler (Kokoro), schlichte Untertitel, Musik im Stil
„Orgel + Klavier-Ostinato + Streicher“ mit großem Aufgehen beim Blick aus dem All, Wind/Meer als Atmo.

  python cut.py --timing case.json            Stimme erzeugen, dur + Wortzeiten in die Falldatei
  python cut.py case.json <bilder> <out.mp4>
"""
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'town')); sys.path.insert(0, str(HERE.parent / 'afterdark'))
import importlib.util as _iu  # noqa: E402
_sp = _iu.spec_from_file_location('town_cut', HERE.parent / 'town' / 'cut.py'); TC = _iu.module_from_spec(_sp); _sp.loader.exec_module(TC)
import assemble as A  # noqa: E402

SR, W, H, FPS = A.SR, A.W, A.H, 30


class Band(A.Orchestra):
    PROG = dict(A.Orchestra.PROG, organ=19, pad=89, warm=89, piano=0, bowed=92, halo=94, bass=32, celesta=8)


def music(total, case, starts):
    """A-Moll-Orgelgrund, Klavier-Ostinato (Achtel), Streicher wachsen; Weltraum-Shot: Pauke + volle Akkorde."""
    o = Band(total + 2)
    shots = case['shots']; idx = {s['shot']: i for i, s in enumerate(shots)}
    rise = starts[idx[case.get('music_rise', shots[-1]['shot'])]]
    prog = [[45, 52, 57, 60], [41, 48, 53, 57], [48, 55, 60, 64], [43, 50, 55, 59]]      # Am F C G
    bar = 2.6; t = 0.0; i = 0
    o.note('timpani', 33, 0.0, 1.0, 85, 0.9)
    while t < total:
        ch = prog[i % 4]; d = bar
        big = t >= rise - 0.05
        o.note('organ', [c - 12 for c in ch[:2]] + ch[1:], t, d + 0.1, 46 if not big else 70, 0.35 if not big else 0.5, 2.0)
        o.note('pad', ch, t, d + 0.2, 50, 0.35, 2.5)
        if t > 3.0:
            o.note('strings', [c + 12 for c in ch[1:]], t, d + 0.2, int(min(100, 52 + 6 * i)), 0.45 if not big else 0.8, 2.0)
        o.note('contrabass', ch[0] - 12, t, d, 64 if not big else 96, 0.5, 1.5)
        # Ostinato: Achtel zwischen Quinte und Oktave
        for k in range(8):
            tt = t + k * bar / 8
            if tt < total - 0.4:
                o.note('piano', (ch[2] + 12) if k % 2 == 0 else (ch[3] + 12), tt, 0.3, 50 + (12 if k % 4 == 0 else 0), 0.42, 0.9)
        t += bar; i += 1
    # Aufgehen beim Weltraum-Shot
    o.note('timpani', 33, rise, 1.6, 127, 1.4); o.note('contrabass', [21, 33], rise, 4.0, 110, 0.9, 3)
    o.note('choir', [57, 64, 69, 72], rise, min(6.0, total - rise), 80, 0.55, 3)
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


def ambience(total, case, starts):
    """Wind (Boden), Meeresrauschen (Meer), Stille im All – weich überblendet."""
    n = int(total * SR); rng = np.random.default_rng(3); y = np.zeros(n)
    white = rng.standard_normal(n)
    def lowpass(x, k):
        return np.convolve(x, np.ones(k) / k, 'same')
    wind = lowpass(white, 220); wind /= np.abs(wind).max() + 1e-9
    gust = 0.6 + 0.4 * np.sin(2 * np.pi * np.arange(n) / SR / 5.3) * np.sin(2 * np.pi * np.arange(n) / SR / 2.1 + 1)
    wind *= gust
    sea = lowpass(white, 40) - lowpass(white, 900); sea /= np.abs(sea).max() + 1e-9
    swell = 0.5 + 0.5 * np.sin(2 * np.pi * np.arange(n) / SR / 6.5) ** 2; sea *= swell
    ends = starts[1:] + [total]
    for i, s in enumerate(case['shots']):
        a, b = int(starts[i] * SR), int(ends[i] * SR)
        env = np.ones(b - a); f = min(int(0.4 * SR), (b - a) // 2)
        env[:f] = np.linspace(0, 1, f); env[-f:] = np.linspace(1, 0, f)
        if 'space' in s: continue
        src = sea if s.get('ground') == 'sea' else wind
        y[a:b] += src[a:b] * env * (0.5 if s.get('world', {}).get('night') else 1.0)
    return y / (np.abs(y).max() + 1e-9)


def subs(path, case, starts, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display Black,76,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,1,0,1,3,4,5,60,60,0,1
Style: Tag,Inter Display Black,40,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,6,0,1,2,3,8,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Tm = A.ass_time; e = []; Y = int(H * case.get('caption_y', 0.70))
    allw = []
    for i, s in enumerate(case['shots']):
        for w, t in s.get('words', []): allw.append((starts[i] + t, w, i))
    groups, cur = [], []
    for t, w, i in allw:
        cur.append((t, w))
        if len(cur) >= 4 or w.rstrip('*').endswith(('.', ',', '?', '!', '…')): groups.append(cur); cur = []
    if cur: groups.append(cur)
    for k, g in enumerate(groups):
        t0 = g[0][0] - 0.05; t1 = groups[k + 1][0][0] - 0.05 if k + 1 < len(groups) else total
        t1 = min(t1, g[-1][0] + 1.5)
        words = []
        for _, w in g:
            ww = TC.clean(w)
            words.append('{\\c&H7FD8FF&}' + ww + '{\\c&HFFFFFF&}' if '*' in w else ww)
        e.append(f'Dialogue: 2,{Tm(t0)},{Tm(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{Y})\\fad(80,80)}}{" ".join(words)}')
    tag = case.get('tag')
    if tag:
        e.append(f'Dialogue: 3,{Tm(0.0)},{Tm(min(total, 3.2))},Tag,,0,0,0,,{{\\pos({W // 2},{int(H * 0.085)})\\fad(200,400)}}{tag}')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(cp, png_dir, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    vo, starts, wt, total = TC.voice_track(case)
    work = Path(tempfile.mkdtemp(prefix='whatif_'))
    lst = []; nfr = 0
    for i, s in enumerate(case['shots']):
        end = starts[i + 1] if i + 1 < len(starts) else total
        need = int(round(end * FPS)) - nfr
        fr = sorted((Path(png_dir) / s['shot']).glob('*.png'))
        for k in range(need): lst.append(fr[min(k, len(fr) - 1)])
        nfr += need
    (work / 'list.txt').write_text(''.join(f"file '{p}'\nduration {1 / FPS:.6f}\n" for p in lst) + f"file '{lst[-1]}'\n")
    mus = music(total, case, starts); amb = ambience(total, case, starts)
    env = np.convolve(np.abs(vo) > 0.02, np.ones(int(0.25 * SR)) / (0.25 * SR), 'same')
    duck = np.clip(1 - env * 0.4, 0.6, 1)
    mix = vo * 1.0 + mus * 0.30 * duck + amb * 0.10
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, starts, total)
    # weiche Überblendungen zwischen Shots: kurzer Weißblitz entfällt – nur leichtes Filmkorn + Vignette
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.08:contrast=1.03,unsharp=5:5:0.45,"
          f"noise=alls=4:allf=t,vignette=PI/7,subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(work / 'list.txt'), '-i', str(work / 'a.wav'),
                    '-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-r', str(FPS), '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'slow',
                    '-crf', '18', '-maxrate', '16M', '-bufsize', '32M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k',
                    '-movflags', '+faststart', str(out)], check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    if sys.argv[1] == '--timing': TC.timing(sys.argv[2])
    else: main(*sys.argv[1:4])
