"""KINETIC – Schnitt im Stil von Erklär-Shorts: Sprecher (Kokoro), Untertitel 2–3 Wörter mittig (Zahlen gelb),
Titelkarte (gelber Kasten + Mono-Unterzeile), Zähler mit gelben Ecken, Doku-Musik, Atmo + Whoosh an jedem Schnitt.

  python cut.py case.json <bilder-ordner|git:refA+refB> out.mp4
Text-Syntax im vo: *wort* = gelb · {anzeige|gesprochen} = andere Aussprache (z. B. {1896|eighteen ninety-six})
"""
import importlib.util
import json
import re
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

_spec = importlib.util.spec_from_file_location('choose_cut', HERE.parent / 'choose' / 'cut.py'); CC = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(CC)
SR, W, H, FPS = A.SR, A.W, A.H, 24
rng = np.random.default_rng(9)
YEL = '&H0018C8F7&'   # BGR von #F7C818


def tokens(text):
    """→ [(anzeige, gelb, [gesprochene Wörter])]"""
    out = []
    for tok in re.findall(r'\S*\{[^}]*\}\S*|\S+', text):
        hi = '*' in tok; t = tok.replace('*', '')
        m = re.match(r'^(.*)\{([^|}]*)\|([^}]*)\}(.*)$', t)
        if m: disp, speak = m.group(1) + m.group(2) + m.group(4), (m.group(1) + m.group(3) + m.group(4)).split()
        else: disp, speak = t, [t]
        out.append((disp, hi, speak))
    return out


def say(voice, words, speed):
    audio, times, how, _ = tts.synth_kokoro(voice, [{'raw': w} for w in words], speed)
    return np.asarray(audio, np.float32), times


# ------------------------------------------------------------------ Geräusche
def whoosh(d=0.55):
    n = int(d * SR); t = np.arange(n) / SR; x = rng.standard_normal(n); w = np.sin(np.pi * t / d) ** 2
    return (CC.lp(x, 30) * (1 - w) + CC.lp(x, 5) * w * 0.6) * w * 2.2


def sea(d=6.0):
    n = int(d * SR); t = np.arange(n) / SR; x = rng.standard_normal(n)
    y = CC.lp(x, 12) * (0.55 + 0.45 * np.sin(2 * np.pi * 0.16 * t) ** 2) + CC.lp(x, 3) * 0.12 * (np.sin(2 * np.pi * 0.16 * t + 0.6) ** 8)
    return y * np.minimum(1, t / 0.3) * np.clip((d - t) / 0.3, 0, 1) * 0.7


def prop(d=5.0):
    n = int(d * SR); t = np.arange(n) / SR; f = 38
    y = np.sign(np.sin(2 * np.pi * f * t)) * 0.15 + CC.lp(rng.standard_normal(n), 20) * (0.6 + 0.4 * np.sin(2 * np.pi * f * t))
    return CC.lp(y, 8) * np.minimum(1, t / 0.3) * np.clip((d - t) / 0.3, 0, 1) * 1.6


def spin(d=4.5):
    n = int(d * SR); t = np.arange(n) / SR; f = 90 + 260 * np.minimum(1, t / 2.5)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.3 + np.sin(2 * np.pi * np.cumsum(f * 2.01) / SR) * 0.1) * np.minimum(1, t / 0.4) * np.clip((d - t) / 0.4, 0, 1)


def tick_up(): n = int(0.05 * SR); return np.sin(2 * np.pi * 2400 * np.arange(n) / SR) * CC.env(n, 0.001, 0.01) * 0.5


SFX = dict(CC.SFX, whoosh=whoosh, sea=sea, prop=prop, spin=spin, tickup=tick_up)
LOOPS = {'sea', 'wind', 'prop', 'rumble', 'hum', 'spin'}


# ------------------------------------------------------------------ Musik
def music(total, starts, shots):
    """Doku-Spannung: Klavier-Ostinato in Achteln, Bass auf 1 und 3, Streicher-Fläche; 100 bpm, Am–F–C–G."""
    o = CC.Band(total + 3); beat = 0.6; t = 0.0; k = 0
    chords = [(57, [45, 52, 57, 60, 64]), (53, [41, 48, 53, 57, 60]), (48, [36, 43, 48, 52, 55]), (55, [43, 50, 55, 59, 62])]
    while t < total:
        root, ch = chords[(k // 2) % 4]
        o.note('strings', ch[1:4], t, beat * 4 + 0.2, 48, 0.42, 1.5)
        o.note('contrabass', ch[0], t, beat * 1.8, 70, 0.55, 0.6); o.note('contrabass', ch[0], t + beat * 2, beat * 1.8, 62, 0.5, 0.6)
        arp = [ch[2], ch[3], ch[4], ch[3]] * 2
        for j, m in enumerate(arp): o.note('piano', m + 12, t + j * beat / 2, beat / 2, 44 + 8 * (j % 4 == 0), 0.32, 0.4)
        o.note('timpani', ch[0] - 12, t, 0.3, 55, 0.3, 0.4)
        t += beat * 4; k += 1
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


# ------------------------------------------------------------------ Einblendungen
def ass_header():
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Poppins,112,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,9,3,5,30,30,0,1
Style: TBox,Poppins,84,&H00111111,&H00111111,&H0018C8F7,&H0018C8F7,-1,0,0,0,100,100,1,0,3,14,0,7,0,0,0,1
Style: TSub,DejaVu Sans Mono,38,&H00FFFFFF,&H00FFFFFF,&H00202020,&H00202020,-1,0,0,0,100,100,1,0,3,8,0,7,0,0,0,1
Style: CNum,Poppins,150,&H0018C8F7,&H0018C8F7,&H00101010,&H64000000,-1,0,0,0,100,100,2,0,1,4,3,5,0,0,0,1
Style: CLab,DejaVu Sans Mono,40,&H00FFFFFF,&H00FFFFFF,&H00111111,&H00111111,-1,0,0,0,100,100,2,0,3,8,0,5,0,0,0,1
Style: Br,Poppins,10,&H0018C8F7,&H0018C8F7,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def brackets(cx, cy, w, h, L=34, th=7):
    """vier gelbe Ecken um (cx, cy) als ASS-Zeichnung"""
    x0, y0, x1, y1 = cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2
    seg = []
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        seg.append(f'm {x} {y} l {x + sx * L} {y} l {x + sx * L} {y + sy * th} l {x + sx * th} {y + sy * th} l {x + sx * th} {y + sy * L} l {x} {y + sy * L}')
    return ' '.join(seg)


def overlays(case, starts, caps):
    Tm = A.ass_time; e = []
    for i, s in enumerate(case['shots']):
        a = starts[i]; b = a + s['dur']
        if s.get('title'):
            t1, t2 = s['title']; ta, tb = a + 0.15, min(b, a + 3.6)
            e.append(f'Dialogue: 6,{Tm(ta)},{Tm(tb)},TBox,,0,0,0,,{{\\pos(70,{int(H * 0.17)})\\fad(120,200)\\clip(0,0,{W},{H})\\t(0,180,\\fscx100)}}{t1}')
            e.append(f'Dialogue: 6,{Tm(ta + 0.12)},{Tm(tb)},TSub,,0,0,0,,{{\\pos(70,{int(H * 0.17) + 128})\\fad(120,200)}}{t2}')
        if s.get('counter'):
            val, lab, off = s['counter']; ta = a + off; tb = min(b, ta + 2.6)
            if tb - ta < 1.0: ta = max(a, tb - 1.6)
            cx, cy = W // 2, int(H * (0.33 if s.get('title') else 0.15))
            m = re.match(r'^([\d,]+)(.*)$', val); num = int(m.group(1).replace(',', '')) if m else None
            steps = 12
            for k in range(steps + 1):
                t0 = ta + k * 0.045; t1 = ta + (k + 1) * 0.045 if k < steps else tb
                if num is None: txt = val
                else:
                    v = round(num * (k / steps) ** 0.6); txt = (f'{v:,}' if ',' in m.group(1) else str(v)) + m.group(2)
                e.append(f'Dialogue: 7,{Tm(t0)},{Tm(t1)},CNum,,0,0,0,,{{\\pos({cx},{cy})' + ('\\fad(80,0)' if k == 0 else '') + (f'\\fad(0,200)' if k == steps else '') + f'}}{txt}')
            bw = max(360, 95 * len(val)); e.append(f'Dialogue: 6,{Tm(ta)},{Tm(tb)},Br,,0,0,0,,{{\\pos(0,0)\\fad(80,200)\\p1}}{brackets(cx, cy + 6, bw, 210)}')
            e.append(f'Dialogue: 7,{Tm(ta + 0.25)},{Tm(tb)},CLab,,0,0,0,,{{\\pos({cx},{cy + 140})\\fad(120,200)}}{lab}')
    Y = int(H * 0.60)
    for words in caps:
        g = []
        for k, (t, w, hi) in enumerate(words):
            g.append((t, w, hi))
            if len(g) == 3 or w.endswith(('.', ',', '?', '!', '...')) or k == len(words) - 1:
                t1 = words[k + 1][0] if k + 1 < len(words) else g[-1][0] + 0.8
                txt = ' '.join((f'{{\\c{YEL}}}{x}{{\\c&H00FFFFFF&}}' if h else x) for _, x, h in g)
                e.append(f'Dialogue: 5,{Tm(g[0][0])},{Tm(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{Y})\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)}}{txt}'); g = []
    return ass_header() + '\n'.join(e) + '\n'


def main(cp, src, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    shots = case['shots']; starts = []; t = 0.0
    for s in shots: starts.append(t); t += s['dur']
    total = t; n = int(total * SR) + SR; vo = np.zeros(n); sfx = np.zeros(n); caps = []
    for i, s in enumerate(shots):
        off, text = s['vo']; tk = tokens(text); words = [w for _, _, sp in tk for w in sp]
        a, times = say(case['voice'], words, case.get('speed', 1.0))
        p = int((starts[i] + off) * SR); vo[p:p + len(a)] += a[:max(0, n - p)]
        if len(a) / SR + off > s['dur'] + 0.2: print('WARNUNG: Sprecher zu lang in', s['shot'])
        j = 0; cw = []
        for disp, hi, sp in tk:
            tm = times[j] if j < len(times) and times[j] else (0.0,)
            cw.append((starts[i] + off + tm[0], disp, hi)); j += len(sp)
        caps.append(cw)
        if i: w = whoosh() * 0.25; q = int((starts[i] - 0.25) * SR); sfx[q:q + len(w)] += w[:max(0, n - q)]
        for o, nm, vol in s.get('sfx', []):
            d = s['dur'] - o + 0.15
            y = (SFX[nm](d) if nm in LOOPS else SFX[nm]()) * vol; q = int((starts[i] + o) * SR); L = min(len(y), n - q)
            if L > 0: sfx[q:q + L] += y[:L]
        if s.get('counter'):
            ta = starts[i] + s['counter'][2]
            for k in range(0, 12, 2): y = tick_up() * 0.5; q = int((ta + k * 0.045) * SR); sfx[q:q + len(y)] += y
    vo, sfx = vo[:int(total * SR)], sfx[:int(total * SR)]
    mus = music(total, starts, shots)
    duck = np.clip(1 - np.convolve(np.abs(vo) > 0.02, np.ones(int(0.3 * SR)) / (0.3 * SR), 'same') * 0.4, 0.6, 1)
    sfx = np.tanh(sfx * 1.2) / 1.2                 # Spitzen der Geräusche zähmen
    mix = vo * 1.35 + mus * 0.15 * duck + sfx * 0.17 * duck
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    work = Path(tempfile.mkdtemp(prefix='kinetic_'))
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    (work / 's.ass').write_text(overlays(case, starts, caps), encoding='utf-8')
    git_ref = src[4:] if src.startswith('git:') else None
    if git_ref:
        blobs = {}
        for ref in git_ref.split('+'):
            tree = subprocess.run(['git', 'ls-tree', '-r', ref], capture_output=True, text=True, check=True).stdout.split('\n')
            blobs.update({ln.split('\t')[1]: ln.split()[2] for ln in tree if '\t' in ln})
        listing = lambda sh: sorted(p for p in blobs if p.split('/')[-2] == sh)
    else:
        listing = lambda sh: [str(p) for p in sorted(list((Path(src) / sh).glob('*.png')) + list((Path(src) / sh).glob('*.jpg')))]
    lst = []; nfr = 0
    for i, s in enumerate(shots):
        need = int(round((starts[i] + s['dur']) * FPS)) - nfr; fr = listing(s['shot'])
        if not fr: raise SystemExit(f'keine Bilder für {s["shot"]}')
        lst += [fr[min(k, len(fr) - 1)] for k in range(need)]; nfr += need
    fontsdir = HERE.parent / 'roblox' / 'fonts'
    vf = f"scale={W}:{H}:flags=lanczos,eq=saturation=1.05:contrast=1.03,unsharp=5:5:0.35,subtitles={work / 's.ass'}:fontsdir={fontsdir}"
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
