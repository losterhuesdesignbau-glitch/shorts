"""SAGA – Endschnitt: Ich-Erzähler (Kokoro), Satz-Untertitel (weiß, schwarzer Rand, 2 Zeilen wie im Vorbild),
epische Orchestermusik mit Aufbau bis zur Wendung, Effekte.

  python cut.py --timing case.json            Stimme erzeugen, dur + Wortzeiten in die Falldatei (wie town)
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


def music(total, case, starts):
    """Ruhige Streicher (Moll) → Spannung (Tremolo) ab 'dark' → großer Schlag + Chor bei 'reveal' → Aufstieg."""
    o = A.Orchestra(total)
    shots = case['shots']; idx = {s['shot']: i for i, s in enumerate(shots)}
    dark = starts[idx[case.get('music_dark', shots[len(shots) * 2 // 3]['shot'])]]
    reveal = starts[idx[case.get('music_reveal', shots[-4]['shot'])]]
    prog = [[45, 52, 57, 60], [41, 48, 53, 57], [43, 50, 55, 59], [40, 47, 52, 56]]    # Am F G E
    bar = 2.4; t = 0.0; i = 0
    o.note('timpani', 33, 0.0, 0.8, 90, 0.9)
    while t < dark - 0.1:
        ch = prog[i % 4]; d = min(bar, dark - t)
        o.note('strings', ch, t, d + 0.2, 52 + 4 * (i % 4), 0.5, 1.5); o.note('contrabass', ch[0] - 12, t, d, 60, 0.5, 1.5)
        for k in range(4):
            if t + k * bar / 4 < dark: o.note('pizz', ch[k % 4] + 12, t + k * bar / 4, 0.3, 58, 0.45, 0.4)
        t += bar; i += 1
    # Spannung: Tremolo + tiefe Pauken, immer dichter
    o.note('tremolo', [45, 52, 57, 60, 64], dark, reveal - dark + 0.1, 80, 0.7, 0.5)
    o.note('contrabass', [33, 45], dark, reveal - dark, 85, 0.8, 0.5)
    tt, step = dark, 0.45
    while tt < reveal - 0.1:
        o.note('timpani', 33, tt, 0.4, int(min(127, 70 + (tt - dark) * 18)), 0.8); tt += step; step = max(0.14, step * 0.82)
    # Wendung: Schlag + Chor + volle Streicher (Dur-Aufhellung F → C → G)
    o.note('timpani', 33, reveal, 1.2, 127, 1.5); o.note('contrabass', [29, 41], reveal, 2.5, 110, 1.0, 2)
    for k, ch in enumerate(([41, 53, 57, 60, 65], [48, 55, 60, 64, 67], [43, 55, 59, 62, 67], [45, 57, 60, 64, 69])):
        t0 = reveal + k * 1.8
        if t0 < total:
            o.note('strings', [c + 12 for c in ch], t0, 1.9, 100, 0.9, 1.5); o.note('choir', ch[1:], t0, 1.9, 85, 0.6, 1.5)
            o.note('timpani', 33 if k % 2 == 0 else 40, t0, 0.6, 105, 0.8)
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


def subs(path, case, starts, total):
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display Black,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,6,2,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    Tm = A.ass_time; e = []; Y = int(H * case.get('caption_y', 0.62))
    allw = []
    for i, s in enumerate(case['shots']):
        for w, t in s.get('words', []): allw.append((starts[i] + t, w, i))
    # Gruppen à max. 5 Wörter (Satzzeichen beenden eine Gruppe), 2 Zeilen
    groups, cur = [], []
    for t, w, i in allw:
        cur.append((t, w))
        if len(cur) >= 5 or w.rstrip('*').endswith(('.', ',', '?', '!', '…')): groups.append(cur); cur = []
    if cur: groups.append(cur)
    for k, g in enumerate(groups):
        t0 = g[0][0] - 0.05; t1 = groups[k + 1][0][0] - 0.05 if k + 1 < len(groups) else total
        t1 = min(t1, g[-1][0] + 1.6)
        words = []
        for _, w in g:
            ww = TC.clean(w)
            words.append('{\\c&H26D8FF&}' + ww + '{\\c&HFFFFFF&}' if w.startswith('*') or w.endswith('*') or '*' in w else ww)
        if len(words) > 2:
            h = (len(words) + 1) // 2; txt = ' '.join(words[:h]) + '\\N' + ' '.join(words[h:])
        else: txt = ' '.join(words)
        e.append(f'Dialogue: 2,{Tm(t0)},{Tm(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{Y})\\fad(60,60)}}{txt}')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(cp, png_dir, out):
    case = json.loads(Path(cp).read_text(encoding='utf-8'))
    vo, starts, wt, total = TC.voice_track(case)
    work = Path(tempfile.mkdtemp(prefix='saga_'))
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
        if i > 0: ev.append(('whoosh', max(0, starts[i] - 0.12)))
    mus = music(total, case, starts); fx = TC.sfx(total, ev, rng)
    env = np.convolve(np.abs(vo) > 0.02, np.ones(int(0.2 * SR)) / (0.2 * SR), 'same')
    duck = np.clip(1 - env * 0.45, 0.55, 1)
    mix = vo * 1.0 + mus * 0.32 * duck + fx * 0.25
    st = np.stack([mix, mix], 1); st /= np.abs(st).max() + 1e-9; st *= 0.9
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', case, starts, total)
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.12:contrast=1.05,unsharp=5:5:0.35,"
          f"vignette=PI/6,subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(work / 'list.txt'), '-i', str(work / 'a.wav'),
                    '-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-r', str(FPS), '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'medium',
                    '-crf', '19', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k', '-movflags', '+faststart', str(out)], check=True)
    print(f'Fertig: {out} ({total:.1f} s)')


if __name__ == '__main__':
    if sys.argv[1] == '--timing': TC.timing(sys.argv[2])
    else: main(*sys.argv[1:4])
