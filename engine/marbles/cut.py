"""MARBLE RUN – Endschnitt: Bilder + Rangliste + Kommentar-Stimme + Beat + echte Murmel-Geräusche aus der Simulation.

python cut.py races/race_001.json <bilder-ordner> <ausgabe.mp4>
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'afterdark'))
import assemble as A  # noqa: E402  (Stimme, Zeitformat, Schriften)

SR, W, H, FPS = A.SR, A.W, A.H, 30
INTRO = 75


def ass_col(rgb):
    r, g, b = (int(255 * min(1.0, max(0.0, c)) ** (1 / 2.2)) for c in rgb)
    return f'&H{b:02X}{g:02X}{r:02X}&'


def rankings(d):
    """Rangfolge je Frame: im Ziel nach Zielzeit, sonst nach Höhe (tiefer = weiter)."""
    names, fin = d['names'], {int(k): v for k, v in d['finish'].items()}
    ci_of = d['colors']; out = []
    for f, row in enumerate(d['frames'], 1):
        done = sorted([i for i in range(8) if ci_of[i] in fin and fin[ci_of[i]] <= f], key=lambda i: fin[ci_of[i]])
        rest = sorted([i for i in range(8) if i not in done], key=lambda i: row[i][2])
        out.append(done + rest)
    return out


def events(d, rank):
    """Führungswechsel (entprellt) und Zielzeiten -> Texte/Kommentar."""
    names = d['names']; ev = []; lead, last = None, -99
    fin = sorted(((v, k) for k, v in d['finish'].items()))
    win_f = fin[0][0]
    for f in range(INTRO + 12, win_f):
        L = rank[f - 1][0]
        if L != lead and f - last > 40:
            if lead is not None: ev.append(('lead', f, names[L]))
            lead, last = L, f
    ci_name = dict(zip(d['colors'], names))
    if d.get('layout') == 'trapdoor':   # Falltür-Abkürzung: wer aus den Top 4 hindurchfällt, bekommt eine Ansage
        seen = {}
        for f, row in enumerate(d['frames'], 1):
            for i, p in enumerate(row):
                if i not in seen and -0.12 < p[0] < 0.2 and -7.85 < p[2] < -7.56: seen[i] = f
        traps = [(f, i) for i, f in seen.items() if f < win_f and i in rank[f - 1][:4]]
        for f, i in sorted(traps)[:2]:
            ev = [e for e in ev if not (e[0] == 'lead' and f - 5 <= e[1] <= f + 40)]
            ev.append(('trap', f, names[i]))
        d['_trap_names'] = [names[i] for i in seen]
    for k, (fr, ci) in enumerate(fin[:3]): ev.append(('finish', fr, ci_name[int(ci)], k + 1))
    return sorted(ev, key=lambda e: e[1])


# ---------------------------------------------------------------- Ton
def env(n, a, d):
    t = np.arange(n) / SR; return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)


def music(total, go, win):
    """124 BPM: Riser im Intro, ab GO Beat (Kick, Clap, Hats, Bass), Crash beim Sieg."""
    rng = np.random.default_rng(3); n = int(total * SR); y = np.zeros(n)
    bt = 60 / 124
    k = int(go * SR); rs = rng.standard_normal(k) * np.linspace(0, 1, k) ** 2
    from scipy.signal import butter, lfilter
    b, a = butter(2, 2500 / (SR / 2), 'high'); y[:k] += lfilter(b, a, rs) * 0.25
    t = np.arange(int(0.35 * SR)) / SR
    kick = np.sin(2 * np.pi * (45 + 120 * np.exp(-t * 30)) * t) * np.exp(-t * 9)
    cl = lfilter(*butter(2, [900 / (SR / 2), 5000 / (SR / 2)], 'band'), rng.standard_normal(int(0.2 * SR))) * env(int(0.2 * SR), 0.001, 0.05)
    hat = lfilter(*butter(2, 7000 / (SR / 2), 'high'), rng.standard_normal(int(0.06 * SR))) * env(int(0.06 * SR), 0.0005, 0.012)
    roots = [57, 53, 48, 55]   # Am F C G
    end = win + 0.25
    i = 0; tt = go
    while tt < total - 0.05:
        beat = i % 4; bar = i // 4
        p = int(tt * SR)
        if tt < end or tt > win + 1.6:
            def put(x, g, at=p):
                y[at:at + len(x)] += x[:max(0, n - at)] * g
            put(kick, 0.9)
            if beat in (1, 3): put(cl, 0.45)
            put(hat, 0.25); put(hat, 0.18, p + int(bt / 2 * SR))
            f0 = 440 * 2 ** ((roots[bar % 4] - 24 - 69) / 12)
            L = int(bt / 2 * SR); tb = np.arange(L) / SR
            saw = 2 * ((tb * f0) % 1) - 1; bass = lfilter(*butter(2, 600 / (SR / 2)), saw) * env(L, 0.004, 0.12)
            put(bass, 0.5, p + int(bt / 2 * SR))
        tt += bt; i += 1
    c = int(win * SR); L = int(1.8 * SR)
    crash = lfilter(*butter(2, 3000 / (SR / 2), 'high'), rng.standard_normal(L)) * env(L, 0.001, 0.5)
    y[c:c + L] += crash[:max(0, n - c)] * 0.5
    return y / (np.abs(y).max() + 1e-9)


def beeps(total, times, go):
    n = int(total * SR); y = np.zeros(n)
    for t, f0, L in [(t, 880, 0.12) for t in times] + [(go, 1760, 0.35)]:
        m = int(L * SR); tt = np.arange(m) / SR; s = np.sin(2 * np.pi * f0 * tt) * env(m, 0.002, L / 2.5)
        p = int(t * SR); y[p:p + m] += s[:max(0, n - p)]
    return y


def marble_sfx(d, total):
    """Klicks aus der Physik: plötzliche Geschwindigkeitsänderung = Aufprall (Messingstift: hell, Holz: dumpf),
    Rollgeräusch aus der Geschwindigkeit. Stereo nach x-Position."""
    from scipy.signal import butter, lfilter
    rng = np.random.default_rng(5); n = int(total * SR)
    L_, R_ = np.zeros(n), np.zeros(n)
    P = np.array(d['frames'])[:, :, :3]   # f, ball, xyz
    V = np.diff(P, axis=0) * FPS
    A_ = np.diff(V, axis=0); A_[:, :, 2] += 9.81 / FPS   # Schwerkraft herausrechnen
    roll = np.zeros(len(P))
    for f in range(1, len(A_)):
        for b in range(P.shape[1]):
            dv = float(np.linalg.norm(A_[f, b])); x, z = P[f + 1, b, 0], P[f + 1, b, 2]
            sp = float(np.linalg.norm(V[f, b]))
            if dv > 0.45:
                g = min(1.0, dv / 3.0)
                m = int(0.09 * SR); tt = np.arange(m) / SR
                peg = (-2.3 < z < -0.2) or (-5.7 < z < -4.5)
                if peg:
                    f0 = rng.uniform(3200, 4600); s = (np.sin(2 * np.pi * f0 * tt) + 0.4 * np.sin(2 * np.pi * f0 * 2.7 * tt)) * env(m, 0.0003, 0.035)
                else:
                    f0 = rng.uniform(700, 1100); s = np.sin(2 * np.pi * f0 * tt) * env(m, 0.0005, 0.018) + rng.standard_normal(m) * env(m, 0.0002, 0.006) * 0.6
                p = int((f + 1) / FPS * SR) + int(rng.uniform(0, SR / FPS))
                pan = 0.5 + 0.45 * x / 0.75
                L_[p:p + m] += s[:max(0, n - p)] * g * (1 - pan); R_[p:p + m] += s[:max(0, n - p)] * g * pan
            elif sp > 0.25 and abs(V[f, b, 2]) < 0.6 * sp:
                roll[f] += sp
    rn = lfilter(*butter(2, [150 / (SR / 2), 1800 / (SR / 2)], 'band'), rng.standard_normal(n))
    amp = np.interp(np.arange(n) / SR, np.arange(len(roll)) / FPS, np.convolve(roll, np.ones(5) / 5, 'same'))
    rr = rn * np.clip(amp / 3.0, 0, 1) * 0.35
    L_ += rr; R_ += rr
    m = max(np.abs(L_).max(), np.abs(R_).max()) + 1e-9
    return L_ / m, R_ / m


# ---------------------------------------------------------------- Texte
def subs(path, d, rank, ev, total, voice_lines):
    names, rgb = d['names'], d['rgb']; col = {nm: ass_col(c) for nm, c in zip(names, rgb)}
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Head,Inter Display Black,112,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,8,4,8,40,40,230,1
Style: Lab,Inter Display Black,38,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,4,1,5,0,0,0,1
Style: Big,Inter Display Black,300,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,12,6,5,0,0,0,1
Style: Rank,Inter Display Black,66,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,6,2,7,50,0,190,1
Style: Call,Inter Display Black,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,7,3,8,40,40,520,1
Style: Win,Inter Display Black,150,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,11,5,5,0,0,0,1
Style: Sub,Inter Display Black,58,&H0026C4FF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,6,3,8,40,40,500,1
Style: End,Inter Display Black,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,8,4,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    T = A.ass_time; e = []
    go = INTRO / FPS
    e.append(f'Dialogue: 4,{T(0)},{T(go)},Head,,0,0,0,,{{\\fscx120\\fscy120\\t(0,180,\\fscx100\\fscy100)}}PICK YOUR\\NCOLOR!')
    if d.get('comment_hook'):
        e.append(f'Dialogue: 4,{T(0.35)},{T(go)},Sub,,0,0,0,,{{\\fad(120,0)\\fscx80\\fscy80\\t(0,160,\\fscx100\\fscy100)}}{d["comment_hook"]}')
    for k, ((x, y), nm) in enumerate(zip(d['labels_intro'], names)):   # abwechselnd unter/über der Murmel
        e.append(f'Dialogue: 3,{T(0.15)},{T(go)},Lab,,0,0,0,,{{\\pos({min(W - 95, max(95, int(x * W)))},{int(y * H) + (80 if k % 2 == 0 else -80)})\\c{col[nm]}}}{nm}')
    for k, t in enumerate((go - 1.5, go - 1.0, go - 0.5)):
        e.append(f'Dialogue: 5,{T(t)},{T(t + 0.48)},Big,,0,0,0,,{{\\pos({W // 2},{int(H * 0.72)})\\fscx130\\fscy130\\t(0,150,\\fscx100\\fscy100)\\fad(0,80)}}{3 - k}')
    e.append(f'Dialogue: 5,{T(go)},{T(go + 0.7)},Big,,0,0,0,,{{\\pos({W // 2},{int(H * 0.72)})\\c&H26C4FF&\\fscx80\\fscy80\\t(0,140,\\fscx120\\fscy120)\\fad(0,200)}}GO!')
    win_f = min(v for v in d['finish'].values())
    # Live-Rangliste (Top 3) oben links bis zum Sieg
    cur, t0 = None, go + 0.4
    for f in range(INTRO + 12, win_f + 1, 3):
        top = tuple(rank[f - 1][:3])
        if top != cur:
            if cur is not None:
                e.append(f'Dialogue: 2,{T(t0)},{T(f / FPS)},Rank,,0,0,0,,' + '\\N'.join(f'{k + 1}  {{\\c{col[names[i]]}}}{names[i]}{{\\c&HFFFFFF&}}' for k, i in enumerate(cur)))
            cur, t0 = top, f / FPS
    e.append(f'Dialogue: 2,{T(t0)},{T(win_f / FPS)},Rank,,0,0,0,,' + '\\N'.join(f'{k + 1}  {{\\c{col[names[i]]}}}{names[i]}{{\\c&HFFFFFF&}}' for k, i in enumerate(cur)))
    stops = sorted(f / FPS for k, f, *r in ev if k in ('lead', 'trap') or (k == 'finish' and r[1] == 1))
    def until(t, dur):   # Einblendung endet spätestens, wenn die nächste beginnt
        nx = [x for x in stops if x > t + 0.01]; return min(t + dur, nx[0] - 0.03) if nx else t + dur
    for kind, f, *rest in ev:
        t = f / FPS
        if kind == 'lead':
            nm = rest[0]
            e.append(f'Dialogue: 4,{T(t)},{T(until(t, 1.3))},Call,,0,0,0,,{{\\fscx70\\fscy70\\t(0,120,\\fscx100\\fscy100)\\fad(0,150)\\c{col[nm]}}}{nm}{{\\c&HFFFFFF&}} TAKES THE LEAD!')
        elif kind == 'trap':
            nm = rest[0]
            e.append(f'Dialogue: 4,{T(t)},{T(until(t, 1.5))},Call,,0,0,0,,{{\\fscx70\\fscy70\\t(0,120,\\fscx100\\fscy100)\\fad(0,150)\\c{col[nm]}}}{nm}{{\\c&HFFFFFF&}} TAKES THE\\NTRAPDOOR!')
        elif kind == 'finish':
            nm, place = rest
            if place == 1:
                e.append(f'Dialogue: 6,{T(t)},{T(total)},Win,,0,0,0,,{{\\pos({W // 2},{int(H * 0.27)})\\fscx200\\fscy200\\t(0,180,\\fscx100\\fscy100)\\c{col[nm]}}}{nm}\\N{{\\c&HFFFFFF&\\fs110}}WINS!')
                if nm in d.get('_trap_names', []):
                    e.append(f'Dialogue: 6,{T(t + 0.35)},{T(total)},Sub,,0,0,0,,{{\\pos({W // 2},{int(H * 0.355)})\\fad(150,0)}}VIA THE TRAPDOOR!')
            e.append(f'Dialogue: 5,{T(t)},{T(total)},Rank,,0,0,0,,{{\\pos(60,{int(H * 0.40) + (place - 1) * 70})\\fad(120,0)}}{place}  {{\\c{col[nm]}}}{nm}')
    e.append(f'Dialogue: 7,{T(total - 1.6)},{T(total)},End,,0,0,0,,{{\\pos({W // 2},{int(H * 0.66)})\\fad(150,0)}}DID YOUR\\NCOLOR WIN?')
    Path(path).write_text(hdr + '\n'.join(e) + '\n', encoding='utf-8')


def main(race_path, png_dir, out):
    d = json.loads(Path(race_path).read_text())
    n = len(d['frames']); total = n / FPS
    rank = rankings(d); ev = events(d, rank)
    go = INTRO / FPS; win_t = min(d['finish'].values()) / FPS
    work = Path(tempfile.mkdtemp(prefix='mr_'))
    # Kommentar
    spec = 'kokoro:am_michael'; lines = [(0.1, d.get('intro_line', 'Pick your color!'))]
    busy = 1.4 if not d.get('intro_line') else 2.3
    for kind, f, *rest in ev:
        t = f / FPS
        if kind == 'lead' and t > busy and t < win_t - 1.2 and sum(1 for x in lines if 'lead' in x[1]) < 3:
            lines.append((t, f'{rest[0].capitalize()} takes the lead!')); busy = t + 1.6
        if kind == 'trap' and t > busy - 0.3:
            lines.append((t, f'{rest[0].capitalize()}, trapdoor!')); busy = t + 1.1
        if kind == 'finish' and rest[1] == 1:
            lines.append((max(t + 0.05, busy), f'{rest[0].capitalize()} wins it!'))
    lines.append((total - 1.55, 'Did your color win?'))
    vo = np.zeros(int(total * SR) + SR)
    for t, txt in lines:
        v = A.voice(txt, 1 / 1.12, 'en', spec, quick=True); p = int(t * SR); vo[p:p + len(v)] += v[:max(0, len(vo) - p)]
    vo = vo[:int(total * SR)]
    mus = music(total, go, win_t)
    bp = beeps(total, (go - 1.5, go - 1.0, go - 0.5), go)
    sl, sr_ = marble_sfx(d, total)
    duck = np.clip(1 - np.convolve(np.abs(vo) > 0.02, np.ones(int(0.15 * SR)) / (0.15 * SR), 'same') * 0.55, 0.45, 1)
    mixL = vo * 0.95 + mus * 0.45 * duck + bp * 0.35 + sl * 0.55
    mixR = vo * 0.95 + mus * 0.45 * duck + bp * 0.35 + sr_ * 0.55
    st = np.stack([mixL, mixR], 1); st /= np.abs(st).max() + 1e-9; st *= 0.89
    import wave
    with wave.open(str(work / 'a.wav'), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
    subs(work / 's.ass', d, rank, ev, total, lines)
    seq = Path(png_dir) / 'm01'
    vf = (f"scale={W}:{H}:flags=lanczos,eq=saturation=1.22:contrast=1.06:brightness=0.01,unsharp=5:5:0.5,"
          f"vignette=PI/6,subtitles={work / 's.ass'}:fontsdir={A.FONT_DIR}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-start_number', '1', '-i', str(seq / '%04d.png'),
                    '-i', str(work / 'a.wav'), '-vf', vf, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-t', f'{total:.3f}', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                    '-maxrate', '16M', '-bufsize', '32M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k', '-movflags', '+faststart', str(out)], check=True)
    print(f'Fertig: {out} ({total:.1f} s, Sieger {ev[[k for k, *_ in ev].index("finish")][2]})')


if __name__ == '__main__':
    main(*sys.argv[1:4])
