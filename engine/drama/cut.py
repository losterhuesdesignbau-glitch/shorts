"""DRAMA – Stimmen (Kokoro, je Figur eigene Stimme), Timing, Lippen-Hüllkurve, Endschnitt mit Musik/Regen/Untertiteln.

  python cut.py --timing case.json      Zeilen sprechen → dur, lines_t (+ env je Frame) in die Falldatei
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


def say(voice, text, speed=1.0):
    words = text.split()
    audio, times, how, _ = tts.synth_kokoro(voice, [{'raw': w} for w in words], speed)
    a = np.asarray(audio, np.float32)   # tts liefert bereits 44,1 kHz – NICHT nochmal umrechnen (sonst tief/langsam)
    return a, times


def envelope(a):
    hop = SR // FPS; n = len(a) // hop + 1
    e = np.array([np.sqrt(np.mean(a[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    e = e / (e.max() + 1e-9); e = np.clip((e - 0.08) / 0.7, 0, 1)
    e = np.convolve(e, [0.25, 0.5, 0.25], 'same')
    return [round(float(x), 3) for x in e]


def timing(cp):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    total = 0.0
    for s in case['shots']:
        t = s.get('pre', 0.35); lt = []
        for who, text in s.get('lines', []):
            v = case['cast'][who]['voice']; a, times = say(v, text, case['cast'][who].get('speed', 1.0))
            d = len(a) / SR
            lt.append({'who': who, 'text': text, 't0': round(t, 3), 't1': round(t + d, 3), 'env': envelope(a),
                       'words': [[w, round(t + (tm[0] if tm else 0), 3)] for w, tm in zip(text.split(), times)]})
            t += d + case.get('gap', 0.35)
        s['lines_t'] = lt
        s['dur'] = round(max(s.get('min_dur', 0), t - (case.get('gap', 0.35) if lt else 0) + s.get('post', 0.5)), 3)
        total += s['dur']
    Path(cp).write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'Gesamt {total:.1f} s', [(s['shot'], s['dur']) for s in case['shots']])


class Band(A.Orchestra):
    PROG = dict(A.Orchestra.PROG, piano=0, pad=89, celesta=8)


def music(total, rise):
    """Trauriges Klavier (F-Dur/D-Moll), Streicher-Fläche; ab 'rise' Spannung (tiefer Puls, Dissonanz)."""
    o = Band(total + 2)
    prog = [[50, 57, 62, 65], [46, 53, 58, 62], [41, 48, 53, 57], [48, 55, 60, 64]]   # Dm Bb F C
    mel = [74, 72, 69, 72, 74, 77, 76, 72]
    bar = 2.4; t = 0.0; i = 0
    while t < total:
        ch = prog[i % 4]; tense = t >= rise
        if not tense:
            for k, nt in enumerate([ch[0] + 12, ch[2], ch[3], ch[2] + 12]):
                o.note('piano', nt, t + k * bar / 4, bar / 4 + 0.6, 52, 0.45, 1.6)
            if i % 2 == 1: o.note('piano', mel[i % 8], t, bar, 60, 0.5, 2.0)
            o.note('strings', [c + 12 for c in ch[1:]], t, bar + 0.2, 45, 0.35, 2.5)
        else:
            o.note('strings', [38, 45, 51], t, bar + 0.2, 70, 0.6, 2.0)
            for k in range(4): o.note('timpani', 38, t + k * bar / 4, 0.4, 70 + 8 * k, 0.6, 0.5)
            o.note('piano', 38, t, bar, 80, 0.7, 2)
        o.note('contrabass', ch[0] - 12, t, bar, 55, 0.45, 1.5)
        t += bar; i += 1
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


def rain_noise(total):
    n = int(total * SR); rng = np.random.default_rng(7); x = rng.standard_normal(n)
    lo = np.convolve(x, np.ones(9) / 9, 'same'); y = x - np.convolve(x, np.ones(60) / 60, 'same') * 0.6
    drops = np.zeros(n)
    for p in rng.integers(0, n - 400, int(total * 30)): drops[p:p + 400] += rng.uniform(0.2, 1) * np.exp(-np.arange(400) / 60) * rng.standard_normal(400)
    y = 0.6 * y + 0.4 * lo + 0.5 * drops
    return y / (np.abs(y).max() + 1e-9)


def subs(path, case, starts, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display Black,68,&H00FFFFFF,&H00FFFFFF,&H64000000,&H96000000,0,0,0,0,100,100,0.5,0,1,3,3,2,90,90,0,1
Style: Part,Inter Display Black,110,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,4,0,1,3,4,5,60,60,0,1
Style: Small,Inter Display Black,46,&H00FFFFFF,&H00FFFFFF,&H50000000,&H96000000,0,0,0,0,100,100,3,0,1,2,3,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Tm = A.ass_time; e = []; Y = int(H * 0.80)
    for i, s in enumerate(case['shots']):
        for ln in s.get('lines_t', []):
            col = case['cast'][ln['who']].get('sub', '&HFFFFFF&')
            t0 = starts[i] + ln['t0']; t1 = starts[i] + ln['t1'] + 0.25
            e.append(f'Dialogue: 2,{Tm(t0)},{Tm(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{Y})\\fad(60,80)\\c{col}}}{ln["text"]}')
    for i, s in enumerate(case['shots']):
        if s.get('phone_on') is not None and case.get('phone'):
            t0 = starts[i] + s['phone_on'] + 0.4
            e.append(f'Dialogue: 2,{Tm(t0)},{Tm(starts[i] + s["dur"])},Cap,,0,0,0,,{{\\pos({W // 2},{Y})\\fad(80,80)\\c&HC8F0FF&}}{case["phone"][0]}: {{\\c&HFFFFFF&}}{case["phone"][1]}')
    if case.get('part'):
        e.append(f'Dialogue: 3,{Tm(0.15)},{Tm(2.2)},Part,,0,0,0,,{{\\pos({W // 2},{int(H * 0.16)})\\fad(150,300)}}{case["part"]}')
    if case.get('end_text'):
        e.append(f'Dialogue: 3,{Tm(total - 2.6)},{Tm(total)},Part,,0,0,0,,{{\\pos({W // 2},{int(H * 0.45)})\\fad(300,0)}}{case["end_text"]}')
        if case.get('end_sub'):
            e.append(f'Dialogue: 3,{Tm(total - 2.2)},{Tm(total)},Small,,0,0,0,,{{\\pos({W // 2},{int(H * 0.53)})\\fad(300,0)}}{case["end_sub"]}')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(cp, src, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    starts = []; t = 0.0
    for s in case['shots']: starts.append(t); t += s['dur']
    total = t; n = int(total * SR) + SR
    vo = np.zeros(n)
    for i, s in enumerate(case['shots']):
        for ln in s.get('lines_t', []):
            a, _ = say(case['cast'][ln['who']]['voice'], ln['text'], case['cast'][ln['who']].get('speed', 1.0))
            p = int((starts[i] + ln['t0']) * SR); vo[p:p + len(a)] += a[:max(0, n - p)]
    vo = vo[:int(total * SR)]
    rise = starts[[s['shot'] for s in case['shots']].index(case.get('music_rise', case['shots'][-1]['shot']))]
    mus = music(total, rise); rn = rain_noise(total)
    env = np.convolve(np.abs(vo) > 0.02, np.ones(int(0.3 * SR)) / (0.3 * SR), 'same'); duck = np.clip(1 - env * 0.45, 0.55, 1)
    # Handy-Vibration (Lukas' Sound)
    sfx = np.zeros_like(vo)
    with wave.open(str(HERE / 'sfx' / 'phone_vibration.wav')) as w_:
        raw = np.frombuffer(w_.readframes(w_.getnframes()), np.int16).astype(np.float32) / 32768
        if w_.getnchannels() == 2: raw = raw.reshape(-1, 2).mean(1)
    for i, s in enumerate(case['shots']):
        if s.get('phone_on') is not None:
            for rep in range(2):   # zweimal kurz vibrieren
                p = int((starts[i] + s['phone_on'] + rep * 0.7) * SR); L = min(len(raw), len(sfx) - p)
                if L > 0: sfx[p:p + L] += raw[:L]
    mix = vo * 1.0 + mus * 0.22 * duck + sfx * 0.9   # kein Regenrauschen mehr
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    work = Path(tempfile.mkdtemp(prefix='drama_'))
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, starts, total)
    # Bildliste
    git_ref = src[4:] if src.startswith('git:') else None
    if git_ref:
        tree = subprocess.run(['git', 'ls-tree', '-r', git_ref], capture_output=True, text=True, check=True).stdout.split('\n')
        blobs = {ln.split('\t')[1]: ln.split()[2] for ln in tree if '\t' in ln}
        listing = lambda sh: sorted(k for k in blobs if k.startswith(sh + '/') and k.endswith(('.png', '.jpg')))
    else:
        listing = lambda sh: [str(p) for p in sorted((Path(src) / sh).glob('*.png'))]
    lst = []; nfr = 0
    for i, s in enumerate(case['shots']):
        end = starts[i] + s['dur']; need = int(round(end * FPS)) - nfr; fr = listing(s['shot'])
        lst += [fr[min(k, len(fr) - 1)] for k in range(need)]; nfr += need
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.06,unsharp=5:5:0.35,vignette=PI/6,"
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
                hdr = cat.stdout.readline().split(); data = cat.stdout.read(int(hdr[2])); cat.stdout.read(1); last = (pth, data)
            ff.stdin.write(last[1])
        cat.stdin.close(); ff.stdin.close(); assert ff.wait() == 0
    else:
        (work / 'l.txt').write_text(''.join(f"file '{p}'\nduration {1 / FPS:.6f}\n" for p in lst) + f"file '{lst[-1]}'\n")
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(work / 'l.txt'), '-i', str(work / 'a.wav')] + args, check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    if sys.argv[1] == '--timing': timing(sys.argv[2])
    else: main(*sys.argv[1:4])
