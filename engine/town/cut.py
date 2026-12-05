"""TOWN – Stimme/Timing und Endschnitt.

python cut.py --timing case.json            Stimme erzeugen, Shot-Dauern (dur) + Wortzeiten in die Falldatei schreiben
python cut.py case.json <bilder> <out.mp4>  Endschnitt: Bilder + Ein-Wort-Untertitel + Einblendungen + Musik + Effekte
"""
import json
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import assemble as A  # noqa: E402

SR, W, H, FPS = A.SR, A.W, A.H, 30


def clean(w):
    return w.replace('*', '')


def norm(w):
    return re.sub(r"[^a-z0-9']", '', clean(w).lower())


def voice_track(case):
    """Ganze Sätze sprechen (natürliche Betonung), Wörter wieder den Shots zuordnen."""
    spec = case.get('voice', 'kokoro:am_michael'); ls = 1.0 / case.get('speed', 1.04); gap = case.get('gap', 0.2)
    shots = case['shots']; words = []
    for i, s in enumerate(shots):
        for w in s['say'].split(): words.append((i, w))
    sentences, cur = [], []
    for i, w in words:
        cur.append((i, w))
        if re.search(r'[.?!…]["”]?$', clean(w)): sentences.append(cur); cur = []
    if cur: sentences.append(cur)
    audio, t, wt = [], 0.15, []   # wt: (shot, wort, zeit)
    for sen in sentences:
        txt = ' '.join(clean(w) for _, w in sen)
        clip = A.voice(txt, ls, case.get('language', 'en'), spec, quick=True)
        lw = getattr(A.voice, 'last_words', []) or []
        times = [x[1] for x in lw]
        if len(times) != len(sen):   # Fallback: gleichmäßig über den Satz verteilen
            times = list(np.linspace(0.05, max(0.1, len(clip) / SR - 0.35), len(sen)))
        for (i, w), tt in zip(sen, times): wt.append((i, w, t + tt))
        audio.append((t, clip)); t += len(clip) / SR + gap
    total = t + case.get('tail', 1.0)
    vo = np.zeros(int(total * SR) + SR)
    for t0, c in audio:
        p = int(t0 * SR); vo[p:p + len(c)] += c
    starts = []
    for i in range(len(shots)):
        ts = [x[2] for x in wt if x[0] == i]
        starts.append(max(0.0, ts[0] - 0.12) if ts else None)
    starts[0] = 0.0
    for i in range(1, len(starts)):
        if starts[i] is None: starts[i] = starts[i - 1] + 1.0
    return vo[:int(total * SR)], starts, wt, total


def timing(cp):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    vo, starts, wt, total = voice_track(case)
    ends = starts[1:] + [total]
    for i, s in enumerate(case['shots']):
        s['dur'] = round(ends[i] - starts[i], 3); s['anim'] = True
        s['words'] = [[clean(w), round(t - starts[i], 3)] for j, w, t in wt if j == i]
    Path(cp).write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'Gesamt {total:.1f} s, {len(case["shots"])} Shots')


# ---------------------------------------------------------------- Musik + Effekte
class Band(A.Orchestra):
    PROG = dict(A.Orchestra.PROG, marimba=12, glock=9, bass=32, guitar=24, clarinet=71, whistle=78, xylo=13)


def music(total, seed=3):
    """Verspielter Story-Groove (~112 BPM): Pizzicato-Bass, Marimba-Akkorde, Glockenspiel-Melodie, leiser Shaker."""
    rng = np.random.default_rng(seed); o = Band(total); bt = 60 / 112
    prog = [(57, [60, 64, 69]), (53, [60, 65, 69]), (48, [60, 64, 67]), (55, [59, 62, 67])]   # Am F C G
    mel = [76, 74, 72, 74, 76, 76, 76, None, 74, 74, 74, None, 76, 79, 79, None]
    t, i = 0.0, 0
    while t < total + 0.5:
        bar = (i // 8) % 4; root, ch = prog[bar]
        if i % 2 == 0: o.note('pizz', root - 12, t, bt * 0.9, 85, 0.9, 0.3)
        if i % 4 == 1: o.note('marimba', ch, t, bt * 0.8, 70, 0.6, 0.6)
        if i % 4 == 3: o.note('marimba', ch, t, bt * 0.6, 60, 0.5, 0.6)
        m = mel[i % 16]
        if m and (i // 16) % 2 == 1: o.note('glock', m, t, bt * 0.5, 55, 0.35, 0.8)
        t += bt / 2; i += 1
    y = o.buf[:int(total * SR)]
    n = len(y); sh = np.zeros(n); L = int(0.04 * SR)
    for k in range(int(total / (bt / 2))):
        p = int(k * bt / 2 * SR); e = np.exp(-np.arange(L) / (0.008 * SR)) * (0.6 if k % 2 else 1.0)
        sh[p:p + L] += (rng.standard_normal(L) * e)[:max(0, n - p)]
    from scipy.signal import butter, lfilter
    sh = lfilter(*butter(2, 6000 / (SR / 2), 'high'), sh)
    y = y / (np.abs(y).max() + 1e-9) + sh * 0.05
    return y / (np.abs(y).max() + 1e-9)


def sfx(total, events, rng):
    from scipy.signal import butter, lfilter
    n = int(total * SR); y = np.zeros(n)
    for kind, t in events:
        p = int(t * SR)
        if kind == 'whoosh':
            L = int(0.3 * SR); e = np.sin(np.pi * np.arange(L) / L) ** 2
            s = lfilter(*butter(2, [500 / (SR / 2), 6000 / (SR / 2)], 'band'), rng.standard_normal(L)) * e * 0.6
        elif kind == 'ding':
            L = int(0.9 * SR); tt = np.arange(L) / SR
            s = (np.sin(2 * np.pi * 1568 * tt) + 0.5 * np.sin(2 * np.pi * 3136 * tt)) * np.exp(-tt * 4) * 0.35
        elif kind == 'pop':
            L = int(0.12 * SR); tt = np.arange(L) / SR
            s = np.sin(2 * np.pi * (300 + 900 * tt / 0.12) * tt) * np.exp(-tt * 30) * 0.6
        elif kind == 'tick':
            L = int(0.03 * SR); tt = np.arange(L) / SR; s = np.sin(2 * np.pi * 2500 * tt) * np.exp(-tt * 200) * 0.5
        elif kind == 'boing':
            L = int(0.5 * SR); tt = np.arange(L) / SR; s = np.sin(2 * np.pi * (180 + 120 * np.sin(tt * 30)) * tt) * np.exp(-tt * 5) * 0.4
        else: continue
        y[p:p + len(s)] += s[:max(0, n - p)]
    return y


# ---------------------------------------------------------------- Untertitel
def subs(path, case, starts, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,Inter Display Black,82,&H00FFFFFF,&H00FFFFFF,&H00202020,&H8C000000,0,0,0,0,100,100,1,0,1,2.5,5,5,0,0,0,1
Style: Pop,Inter Display Black,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,7,4,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    T = A.ass_time; e = []; Y = int(H * case.get('caption_y', 0.67))
    allw = []
    for i, s in enumerate(case['shots']):
        for w, t in s.get('words', []): allw.append((starts[i] + t, w))
    for k, (t, w) in enumerate(allw):
        t1 = allw[k + 1][0] if k + 1 < len(allw) else min(total, t + 0.8)
        if t1 - t > 0.9: t1 = t + 0.9
        e.append(f'Dialogue: 2,{T(t)},{T(t1)},Word,,0,0,0,,{{\\pos({W // 2},{Y})\\fscx112\\fscy112\\t(0,70,\\fscx100\\fscy100)}}{clean(w).upper()}')
    for i, s in enumerate(case['shots']):
        end = starts[i + 1] if i + 1 < len(starts) else total
        for p in s.get('pops', []):
            t0 = starts[i] + p.get('t', 0.15) * (end - starts[i])
            col = p.get('color', '&H26C4FF&')
            e.append(f'Dialogue: 4,{T(t0)},{T(end)},Pop,,0,0,0,,{{\\pos({int(W * p.get("x", 0.5))},{int(H * p.get("y", 0.24))})\\c{col}\\fscx40\\fscy40\\t(0,140,\\fscx108\\fscy108)\\t(140,220,\\fscx100\\fscy100)}}{p["text"]}')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(cp, png_dir, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    vo, starts, wt, total = voice_track(case)
    work = Path(tempfile.mkdtemp(prefix='town_'))
    # Bildfolge: je Shot die ersten round(dur*FPS) Bilder
    lst = []; nfr = 0
    for i, s in enumerate(case['shots']):
        end = starts[i + 1] if i + 1 < len(starts) else total
        need = int(round(end * FPS)) - nfr
        fr = sorted((Path(png_dir) / s['shot']).glob('*.png'))
        for k in range(need): lst.append(fr[min(k, len(fr) - 1)])
        nfr += need
    (work / 'list.txt').write_text(''.join(f"file '{p}'\nduration {1 / FPS:.6f}\n" for p in lst) + f"file '{lst[-1]}'\n")
    rng = np.random.default_rng(7); ev = []
    for i, s in enumerate(case['shots']):
        end = starts[i + 1] if i + 1 < len(starts) else total
        for k, t in s.get('sfx', []): ev.append((k, starts[i] + t * (end - starts[i])))
        if s.get('whip'): ev.append(('whoosh', max(0, starts[i] - 0.12)))
        for p in s.get('pops', []): ev.append(('pop', starts[i] + p.get('t', 0.15) * (end - starts[i])))
    mus = music(total); fx = sfx(total, ev, rng)
    env = np.convolve(np.abs(vo) > 0.02, np.ones(int(0.2 * SR)) / (0.2 * SR), 'same')
    duck = np.clip(1 - env * 0.5, 0.5, 1)
    mix = vo * 1.0 + mus * 0.22 * duck + fx * 0.5
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, starts, total)
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.18:contrast=1.04,unsharp=5:5:0.4,"
          f"subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(work / 'list.txt'), '-i', str(work / 'a.wav'),
                    '-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-r', str(FPS), '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'medium',
                    '-crf', '19', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(out)], check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    if sys.argv[1] == '--timing': timing(sys.argv[2])
    else: main(*sys.argv[1:4])
