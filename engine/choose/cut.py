"""DON'T CHOOSE THE WRONG ONE – Schnitt: Erzähler (Kokoro, natürlich), Spannungsmusik, Geräusche synchron zur Animation,
Einblendungen (Titel, Türnummern, Countdown, Untertitel).

  python cut.py case.json <bilder|git:ref> <out.mp4>
"""
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'roblox')); sys.path.insert(0, str(HERE.parent / 'afterdark'))
import tts  # noqa: E402
import assemble as A  # noqa: E402

SR, W, H, FPS = A.SR, A.W, A.H, 24
rng = np.random.default_rng(5)


def say(voice, text, speed=1.0):
    audio, times, how, _ = tts.synth_kokoro(voice, [{'raw': w} for w in text.split()], speed)
    return np.asarray(audio, np.float32), times   # bereits 44,1 kHz


# ---------------------------------------------------------------- Geräusche (synthetisch)
def env(n, a=0.005, r=0.3):
    t = np.arange(n) / SR; return np.minimum(1, t / a) * np.exp(-t / r)


def lp(x, k): return np.convolve(x, np.ones(k) / k, 'same')


def boom(d=2.0):
    n = int(d * SR); t = np.arange(n) / SR; f = 55 * np.exp(-t * 1.5) + 28
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 0.6) + lp(rng.standard_normal(n), 60) * env(n, 0.002, 0.15) * 0.6


def click(): n = int(0.08 * SR); return rng.standard_normal(n) * env(n, 0.0005, 0.01) * 0.8


def creak(d=1.4):
    n = int(d * SR); t = np.arange(n) / SR; f = 180 + 60 * np.sin(2 * np.pi * 1.3 * t) + 30 * np.sin(2 * np.pi * 7 * t)
    saw = 2 * ((np.cumsum(f) / SR) % 1) - 1; return lp(saw * (0.5 + 0.5 * np.sin(2 * np.pi * 23 * t) ** 2), 6) * env(n, 0.1, 0.9) * 0.5


def clank(d=1.2):
    n = int(d * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for f, a in ((310, 1), (742, 0.6), (1260, 0.4), (2110, 0.25)): y += a * np.sin(2 * np.pi * f * t) * np.exp(-t * (3 + f / 500))
    return y * 0.5 + rng.standard_normal(n) * env(n, 0.001, 0.02) * 0.4


def birds(d=2.5):
    n = int(d * SR); y = np.zeros(n)
    for _ in range(9):
        p = rng.integers(0, n - 8000); m = int(0.12 * SR); t = np.arange(m) / SR
        f = rng.uniform(2800, 4200) + 1200 * np.sin(2 * np.pi * rng.uniform(12, 25) * t); y[p:p + m] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.hanning(m) * 0.15
    return y


def tick(): n = int(0.05 * SR); t = np.arange(n) / SR; return np.sin(2 * np.pi * 1800 * t) * env(n, 0.0005, 0.012)


def water(d=6.0):
    n = int(d * SR); x = rng.standard_normal(n); y = lp(x, 3) - lp(x, 40) * 0.8
    e = np.minimum(1, np.arange(n) / (0.15 * SR)) * np.clip(1 - (np.arange(n) / n - 0.75) * 4, 0, 1)
    return y * e * 0.8


def coins(d=1.2):
    n = int(d * SR); y = np.zeros(n)
    for _ in range(40):
        p = rng.integers(0, n - 3000); m = 2500; t = np.arange(m) / SR; f = rng.uniform(3000, 7000)
        y[p:p + m] += np.sin(2 * np.pi * f * t) * np.exp(-t * 60) * rng.uniform(0.1, 0.3)
    return y


def gears(d=2.0):
    n = int(d * SR); y = np.zeros(n)
    for p in range(0, n - 2000, int(0.09 * SR)): y[p:p + 1500] += rng.standard_normal(1500) * env(1500, 0.0005, 0.005) * 0.5
    t = np.arange(n) / SR; return y + np.sin(2 * np.pi * 70 * t) * 0.15


def slam():
    b = boom(1.2) * 0.8; c = clank(0.6); return b + np.pad(c, (0, len(b) - len(c)))


def buzz(d=1.3):
    n = int(d * SR); t = np.arange(n) / SR; y = np.sign(np.sin(2 * np.pi * 100 * t)) * 0.15
    gate = (rng.random(n // 800 + 1) > 0.45).repeat(800)[:n]; return lp(y * gate, 4)


def rise(d=5.0):
    n = int(d * SR); t = np.arange(n) / SR; f = 110 * 2 ** (t / d * 2)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.5 * np.sin(4 * np.pi * np.cumsum(f) / SR)) * (t / d) ** 2 * 0.4


def laser(d=5.5):
    n = int(d * SR); t = np.arange(n) / SR; y = np.sin(2 * np.pi * 120 * t) * 0.25 + np.sin(2 * np.pi * 240.7 * t) * 0.15 + np.sin(2 * np.pi * 1210 * t) * 0.04
    y *= 0.7 + 0.3 * np.sin(2 * np.pi * 6 * t); return y * np.minimum(1, t / 0.05) * np.clip((d - t) / 0.4, 0, 1)


def zap(): n = int(0.35 * SR); t = np.arange(n) / SR; f = 2400 * np.exp(-t * 9) + 200; return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * env(n, 0.001, 0.12) * 0.35


def hum(d=3.0):
    n = int(d * SR); t = np.arange(n) / SR; return (np.sin(2 * np.pi * 58 * t) + 0.4 * np.sin(2 * np.pi * 116 * t)) * 0.3 * np.minimum(1, t / 0.4) * np.clip((d - t) / 0.4, 0, 1)


def float_(d=4.5):
    n = int(d * SR); t = np.arange(n) / SR; f = 220 * 2 ** (t / d)
    y = sum(np.sin(2 * np.pi * np.cumsum(f * k) / SR) / k for k in (1, 1.5, 2.01)) * 0.18
    return y * np.minimum(1, t / 0.6) * np.clip((d - t) / 0.8, 0, 1)


def thunk(): n = int(0.5 * SR); t = np.arange(n) / SR; return np.sin(2 * np.pi * (90 * np.exp(-t * 6) + 45) * t) * env(n, 0.002, 0.12)


def rumble(d=4.0):
    n = int(d * SR); t = np.arange(n) / SR; return lp(rng.standard_normal(n), 300) * 6 * np.minimum(1, t / 1.0) * np.clip((d - t) / 0.6, 0, 1)


def wind(d=5.0):
    n = int(d * SR); x = rng.standard_normal(n); y = lp(x, 6) - lp(x, 48); t = np.arange(n) / SR
    m = 0.65 + 0.35 * np.sin(2 * np.pi * 0.6 * t + 1.3) * np.sin(2 * np.pi * 0.21 * t + 0.4)
    return y * m * np.minimum(1, t / 0.35) * np.clip((d - t) / 0.8, 0, 1) * 1.6


def crack(d=0.7):
    n = int(d * SR); y = np.zeros(n)
    for _ in range(16):
        p = rng.integers(0, n - 2000); m = int(rng.uniform(150, 900))
        y[p:p + m] += rng.standard_normal(m) * np.exp(-np.arange(m) / (m / 5)) * rng.uniform(0.3, 1.0)
    return lp(y, 2) * 0.8


def bubble(d=2.5):
    n = int(d * SR); y = lp(rng.standard_normal(n), 200) * 3
    for _ in range(int(d * 8)):
        m = int(rng.uniform(1500, 5000)); p = rng.integers(0, n - m); t = np.arange(m) / SR; f = rng.uniform(60, 150) * (1 + 4 * t)
        y[p:p + m] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.hanning(m) * rng.uniform(0.25, 0.55)
    return y * np.minimum(1, np.arange(n) / (0.2 * SR)) * np.clip((d - np.arange(n) / SR) / 0.5, 0, 1)


SFX = {'laser': laser, 'zap': zap, 'hum': hum, 'float': float_, 'thunk': thunk, 'rumble': rumble, 'boom': boom, 'click': click, 'creak': creak, 'clank': clank, 'birds': birds, 'tick': tick, 'water': water, 'coins': coins,
       'gears': gears, 'slam': slam, 'buzz': buzz, 'rise': rise,
       'wind': wind, 'crack': crack, 'bubble': bubble}
# globale Zeitpunkte (Sekunden) passend zur Animation in doors.py
EVENTS = [(0.0, 'boom', 0.9), (0.7, 'click', 0.7), (1.45, 'click', 0.7), (2.2, 'click', 0.7), (3.7, 'creak', 0.5), (6.6, 'clank', 0.6),
          (8.9, 'birds', 0.5), (12.1, 'tick', 0.6), (13.1, 'tick', 0.6), (14.1, 'tick', 0.6), (15.4, 'slam', 0.9), (15.5, 'water', 0.9),
          (21.2, 'gears', 0.6), (22.2, 'creak', 0.4), (22.6, 'coins', 0.4), (24.2, 'gears', 0.7), (26.45, 'slam', 1.0), (26.5, 'coins', 0.6),
          (28.0, 'creak', 0.35), (28.2, 'birds', 0.4), (31.0, 'buzz', 0.6), (32.4, 'slam', 0.9), (32.7, 'click', 0.9), (34.6, 'buzz', 0.4),
          (35.5, 'rise', 0.7), (37.0, 'creak', 0.5), (42.0, 'boom', 0.6)]


class Band(A.Orchestra):
    PROG = dict(A.Orchestra.PROG, pad=89, piano=0, celesta=8)


def music(total, starts, shots):
    """Spannung: tiefe Fläche + Herzschlag; Puls wird bei den Konsequenzen schneller; Stille beim Twist; Auflösung am Ende."""
    o = Band(total + 3); t = 0.0
    sec = {s['shot']: (starts[i], starts[i] + s['dur']) for i, s in enumerate(shots)}
    while t < total:
        name = next((k for k, (a, b) in sec.items() if a <= t < b), 'cta')
        if name == 'twist' and t < sec['twist'][0] + 1.6:
            t += 0.5; continue                                 # Stille vor dem Twist
        bar = 2.0
        ch = [38, 45, 50] if name not in ('twist', 'cta') else [43, 50, 55, 59]
        o.note('strings', ch, t, bar + 0.3, 55 if name in ('hook', 'd1', 'd2', 'd3') else 70, 0.5, 2.0)
        o.note('contrabass', ch[0] - 12, t, bar, 70, 0.5, 1.5)
        beats = 2 if name in ('hook', 'd1', 'd2', 'd3', 'cta') else (4 if name in ('pick', 'twist') else 6)
        for k in range(beats):
            o.note('timpani', 33, t + k * bar / beats, 0.3, 75 + 6 * (k == 0), 0.55, 0.4)
        if name in ('c1', 'c2', 'c3'):
            o.note('piano', [62, 63][int(t) % 2] + 12, t + 1.0, 0.8, 55, 0.4, 1.2)
        t += bar
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


def subs(path, case, starts, total, vo_words):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display Black,72,&H00FFFFFF,&H00FFFFFF,&H64000000,&H96000000,0,0,0,0,100,100,0.5,0,1,3,3,2,80,80,0,1
Style: Title,Inter Display Black,58,&H00FFFFFF,&H00FFFFFF,&H64000000,&H96000000,0,0,0,0,100,100,3,0,1,3,4,8,60,60,0,1
Style: Num,Inter Display Black,170,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,0,0,1,5,6,5,0,0,0,1
Style: Count,Inter Display Black,300,&H004040FF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,0,0,1,6,6,5,0,0,0,1
Style: Lab,Inter Display Black,64,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,6,0,1,3,3,8,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Tm = A.ass_time; e = []; S = {s['shot']: (starts[i], starts[i] + s['dur']) for i, s in enumerate(case['shots'])}
    e.append(f"Dialogue: 4,{Tm(0.05)},{Tm(3.4)},Title,,0,0,0,,{{\\pos({W // 2},{int(H * 0.07)})\\fad(200,300)}}DON'T CHOOSE THE WRONG ONE")
    # Türnummern über den Türen (Auswahl + Schluss)
    for nm in ('pick', 'cta'):
        a, b = S[nm]
        for k, xf in enumerate((0.215, 0.5, 0.785)):
            e.append(f'Dialogue: 3,{Tm(a + 0.15 * k)},{Tm(b)},Num,,0,0,0,,{{\\pos({int(W * xf)},{int(H * 0.36)})\\fad(120,150)\\t(0,180,\\fscx118\\fscy118)\\t(180,360,\\fscx100\\fscy100)}}{k + 1}')
    a, b = S['pick']
    for k, num in enumerate(('3', '2', '1')):
        t0 = a + 0.5 + k * 1.0
        e.append(f'Dialogue: 5,{Tm(t0)},{Tm(t0 + 0.9)},Count,,0,0,0,,{{\\pos({W // 2},{int(H * 0.62)})\\fad(40,200)\\t(0,900,\\fscx70\\fscy70)}}{num}')
    for nm, lab in (('c1', 'DOOR 1'), ('c2', 'DOOR 2'), ('c3', 'DOOR 3')):
        a, b = S[nm]; e.append(f'Dialogue: 4,{Tm(a + 0.05)},{Tm(a + 2.2)},Lab,,0,0,0,,{{\\pos({W // 2},{int(H * 0.11)})\\fad(100,300)}}{lab}')
    # Untertitel: Gruppen à ≤4 Wörter
    Y = int(H * 0.80)
    for words in vo_words:
        g = []
        for k, (t, w) in enumerate(words):
            g.append((t, w))
            if len(g) == 4 or w.endswith(('.', ',', '?', '!', '...')) or k == len(words) - 1:
                t1 = words[k + 1][0] if k + 1 < len(words) else g[-1][0] + 0.9
                e.append(f'Dialogue: 2,{Tm(g[0][0])},{Tm(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{Y})}}' + ' '.join(x[1] for x in g)); g = []
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(cp, src, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    shots = case['shots']; starts = []; t = 0.0
    for s in shots: starts.append(t); t += s['dur']
    total = t; n = int(total * SR) + SR; vo = np.zeros(n); vo_words = []
    for i, s in enumerate(shots):
        if not s.get('vo'): continue
        off, text = s['vo']; a, times = say(case['voice'], text, case.get('speed', 1.0))
        p = int((starts[i] + off) * SR); vo[p:p + len(a)] += a[:max(0, n - p)]
        if len(a) / SR + off > s['dur'] + 0.3: print('WARNUNG: Sprecher zu lang in', s['shot'], round(len(a) / SR + off, 2), '>', s['dur'])
        vo_words.append([(starts[i] + off + (tm[0] if tm else 0), w) for w, tm in zip(text.split(), times)])
    vo = vo[:int(total * SR)]
    # Geräusche: globale Zeit → Schnittzeit (je Shot-Fenster)
    sfx = np.zeros_like(vo)
    for tg, name, vol in case.get('events', EVENTS):
        for i, s in enumerate(shots):
            if s['t0'] <= tg < s['t0'] + s['dur']:
                p = int((starts[i] + tg - s['t0']) * SR); y = SFX[name]() * vol; L = min(len(y), len(sfx) - p)
                if L > 0: sfx[p:p + L] += y[:L]
    mus = music(total, starts, shots)
    duck = np.clip(1 - np.convolve(np.abs(vo) > 0.02, np.ones(int(0.3 * SR)) / (0.3 * SR), 'same') * 0.45, 0.55, 1)
    mix = vo * 1.0 + mus * 0.28 * duck + sfx * 0.55
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    work = Path(tempfile.mkdtemp(prefix='choose_'))
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, starts, total, vo_words)
    git_ref = src[4:] if src.startswith('git:') else None
    if git_ref:
        blobs = {}
        for ref in git_ref.split('+'):   # mehrere Läufe: spätere Ref überschreibt gleiche Bilder
            tree = subprocess.run(['git', 'ls-tree', '-r', ref], capture_output=True, text=True, check=True).stdout.split('\n')
            blobs.update({ln.split('\t')[1]: ln.split()[2] for ln in tree if '\t' in ln})
        listing = lambda sh: sorted(k for k in blobs if k.startswith(sh + '/') and k.endswith(('.png', '.jpg')))
    else:
        listing = lambda sh: [str(p) for p in sorted(list((Path(src) / sh).glob('*.png')) + list((Path(src) / sh).glob('*.jpg')))]
    lst = []; nfr = 0
    for i, s in enumerate(shots):
        need = int(round((starts[i] + s['dur']) * FPS)) - nfr; fr = listing(s['shot'])
        lst += [fr[min(k, len(fr) - 1)] for k in range(need)]; nfr += need
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.04:contrast=1.04,unsharp=5:5:0.4,vignette=PI/5,"
          f"subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    args = ['-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-r', str(FPS), '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'slow',
            '-crf', '18', '-maxrate', '16M', '-bufsize', '32M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k', '-movflags', '+faststart', str(out)]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    if git_ref:
        codec = 'mjpeg' if lst[0].endswith('.jpg') else 'png'
        ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'image2pipe', '-framerate', str(FPS), '-c:v', codec, '-i', '-', '-i', str(work / 'a.wav')] + args, stdin=subprocess.PIPE)
        cat = subprocess.Popen(['git', 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE); last = (None, None)
        for pth in lst:
            if last[0] != pth:
                cat.stdin.write((blobs[pth] + '\n').encode()); cat.stdin.flush()
                hd = cat.stdout.readline().split(); data = cat.stdout.read(int(hd[2])); cat.stdout.read(1); last = (pth, data)
            ff.stdin.write(last[1])
        cat.stdin.close(); ff.stdin.close(); assert ff.wait() == 0
    else:
        (work / 'l.txt').write_text(''.join(f"file '{p}'\nduration {1 / FPS:.6f}\n" for p in lst) + f"file '{lst[-1]}'\n")
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(work / 'l.txt'), '-i', str(work / 'a.wav')] + args, check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    main(*sys.argv[1:4])
