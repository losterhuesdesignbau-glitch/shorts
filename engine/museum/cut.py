"""MUSEUM OF THE 2020s – Endschnitt: Audioguide-Stimme (Kokoro bf_emma) mit Hallenhall, Raumklang, Audioguide-Piepen,
leise Klaviermusik, am Ende Klopfen an der Glasscheibe; Untertitel in Museums-Serifen.

  python cut.py --timing case.json
  python cut.py case.json <bilder> <out.mp4>
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import assemble as A  # noqa: E402
_sp = importlib.util.spec_from_file_location('town_cut', HERE.parent / 'town' / 'cut.py'); TC = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(TC)

SR, W, H, FPS = A.SR, A.W, A.H, 30


def hall_reverb(x, mix=0.35):
    rng = np.random.default_rng(2); L = int(1.6 * SR)
    ir = rng.standard_normal(L) * np.exp(-np.arange(L) / SR * 3.2); ir[:int(0.02 * SR)] = 0; ir /= np.abs(ir).sum() / 6
    from scipy.signal import fftconvolve
    wet = fftconvolve(x, ir)[:len(x)]
    wet = np.convolve(wet, np.ones(6) / 6, 'same')
    return x + wet * mix


def music(total, case, starts):
    class Band(A.Orchestra):
        PROG = dict(A.Orchestra.PROG, piano=0, celesta=8, pad=89, bass=32)
    o = Band(total + 1)
    shots = case['shots']; t_end = starts[-2]          # letzte zwei Shots: unheimlich
    mot = [74, 69, 71, 66, 67, 62, 64, 69]            # ruhiges Klavier-Motiv (D-Dur)
    t, i = 0.3, 0
    while t < t_end - 0.5:
        o.note('piano', mot[i % len(mot)], t, 1.4, 62 - (i % 2) * 8, 0.5, 2.0)
        if i % 4 == 0: o.note('piano', [50, 57], t, 2.6, 45, 0.35, 2.5)
        t += 0.95; i += 1
    o.note('pad', [50, 57, 62, 66], 0.0, t_end, 38, 0.3, 2.0)
    # Unheimlich: tiefer Ton + schräge Klaviertöne
    o.note('pad', [38, 45, 51], t_end, total - t_end, 55, 0.45, 2.0)
    for k, m in enumerate([75, 74, 81]): o.note('piano', m, t_end + 0.6 + k * 1.7, 1.6, 55, 0.4, 2.5)
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


def ambience(total, starts, case):
    n = int(total * SR); rng = np.random.default_rng(5)
    brown = np.cumsum(rng.standard_normal(n)); brown -= np.convolve(brown, np.ones(4000) / 4000, 'same'); brown /= np.abs(brown).max() + 1e-9
    hum = 0.3 * np.sin(2 * np.pi * 50 * np.arange(n) / SR) + 0.15 * np.sin(2 * np.pi * 100 * np.arange(n) / SR)
    y = brown * 0.25 + hum * 0.04
    def add(sig, t, g):
        s = int(t * SR); e = min(n, s + len(sig))
        if 0 <= s < n: y[s:e] += sig[:e - s] * g
    # ferne Schritte
    for k in range(int(total / 0.62)):
        t = 0.4 + k * 0.62
        if t > starts[-2]: break
        L = int(0.12 * SR); st = rng.standard_normal(L) * np.exp(-np.arange(L) / SR * 40); st = np.convolve(st, np.ones(30) / 30, 'same')
        add(st, t, 0.25 * (0.6 + 0.4 * np.sin(k)))
    # Audioguide-Piepen vor jedem Exponat
    for i, s in enumerate(case['shots']):
        if s.get('beep'):
            for f0, dt in ((880, 0.0), (1320, 0.11)):
                L = int(0.09 * SR); tt = np.arange(L) / SR
                add(np.sin(2 * np.pi * f0 * tt) * np.minimum(1, tt / 0.005) * np.exp(-tt * 12), starts[i] + dt - 0.05, 0.22)
    # Klopfen an die Scheibe am Ende
    for k, dt in enumerate((0.0, 0.22, 0.44)):
        L = int(0.25 * SR); tt = np.arange(L) / SR
        knock = (np.sin(2 * np.pi * 1850 * tt) * 0.6 + np.sin(2 * np.pi * 3100 * tt) * 0.3 + rng.standard_normal(L) * 0.3) * np.exp(-tt * 38)
        add(knock, total - case.get('knock_before_end', 1.35) + dt, 0.6)
    return y


def subs(path, case, starts, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Serif,62,&H00F4F4F4,&H00FFFFFF,&H00000000,&HA0000000,1,0,0,0,100,100,1,0,1,3,4,5,70,70,0,1
Style: Ex,Inter Display Black,40,&H0066C0F2,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,6,0,1,2,0,5,70,70,0,1
Style: End,DejaVu Serif,70,&H0066C0F2,&H00FFFFFF,&H00000000,&HA0000000,1,0,0,0,100,100,0,0,1,4,4,5,70,70,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Tm = A.ass_time; e = []; Y = int(H * 0.66)
    allw = []
    for i, s in enumerate(case['shots']):
        for w, t in s.get('words', []): allw.append((starts[i] + t, w, i))
    groups, cur = [], []
    for t, w, i in allw:
        if cur and cur[-1][2] != i: groups.append(cur); cur = []
        cur.append((t, w, i))
        if len(cur) >= 4 or w.endswith(('.', ',', '?', '!', '…', '...')): groups.append(cur); cur = []
    if cur: groups.append(cur)
    for k, g in enumerate(groups):
        t0 = g[0][0] - 0.06; t1 = groups[k + 1][0][0] - 0.06 if k + 1 < len(groups) else total
        t1 = min(t1, g[-1][0] + 1.5)
        txt = ' '.join(TC.clean(w) for _, w, _ in g)
        e.append(f'Dialogue: 2,{Tm(t0)},{Tm(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{Y})\\fad(80,80)}}{txt}')
    for i, s in enumerate(case['shots']):
        if s.get('chip'):
            e.append(f"Dialogue: 3,{Tm(starts[i] + 0.1)},{Tm(starts[i] + 2.4)},Ex,,0,0,0,,{{\\pos({W // 2},{int(H * 0.2)})\\fad(150,250)}}{s['chip']}")
    if case.get('end_text'):
        e.append(f"Dialogue: 4,{Tm(total - 1.0)},{Tm(total)},End,,0,0,0,,{{\\pos({W // 2},{int(H * 0.45)})\\fad(120,0)}}{case['end_text']}")
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(cp, png_dir, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    vo, starts, wt, total = TC.voice_track(case)
    vo = hall_reverb(vo, 0.28)
    work = Path(tempfile.mkdtemp(prefix='mus_')); lst = []; nfr = 0
    for i, s in enumerate(case['shots']):
        end = starts[i + 1] if i + 1 < len(starts) else total
        need = int(round(end * FPS)) - nfr
        fr = sorted((Path(png_dir) / s['shot']).glob('*.png'))
        for k in range(need): lst.append(fr[min(k, len(fr) - 1)])
        nfr += need
    # letzte Sekunde: Schwarz (nach dem Klopfen) – Bild einfrieren, Blende über ffmpeg
    (work / 'list.txt').write_text(''.join(f"file '{p}'\nduration {1 / FPS:.6f}\n" for p in lst) + f"file '{lst[-1]}'\n")
    mus = music(total, case, starts); amb = ambience(total, starts, case)
    env = np.convolve(np.abs(vo) > 0.02, np.ones(int(0.25 * SR)) / (0.25 * SR), 'same')
    duck = np.clip(1 - env * 0.5, 0.5, 1)
    mix = vo * 1.0 + mus * 0.17 * duck + amb * 0.22
    st = np.stack([mix, np.roll(mix, 300)], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, starts, total)
    fade_t = total - case.get('knock_before_end', 1.35) - 0.05
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.06:contrast=1.04,noise=alls=3:allf=t,vignette=PI/5,"
          f"fade=t=out:st={fade_t:.2f}:d=0.25,subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(work / 'list.txt'), '-i', str(work / 'a.wav'),
                    '-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-r', str(FPS), '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'slow',
                    '-crf', '19', '-maxrate', '16M', '-bufsize', '32M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '128k', '-movflags', '+faststart', str(out)], check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    if sys.argv[1] == '--timing': TC.timing(sys.argv[2])
    else: main(*sys.argv[1:4])
