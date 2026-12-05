"""AFTER DARK – Endschnitt: Standbilder + Kamerafahrt + Regen + Stimme + Filmmusik + Untertitel -> MP4 (exakt 60 s).

python3 assemble.py case_001.json <png_dir> out.mp4
"""
import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / 'roblox'))
SR = 44100
W, H, FPS, TOTAL = 1080, 1920, 30, 60.0
FONT_DIR = '/usr/share/fonts/opentype/inter'


# ------------------------------------------------------------------ Stimme
def voice(text, length_scale, lang='de', spec=None, quick=False):
    """Deutsch: Piper thorsten (length_scale). Englisch: Kokoro britischer Mann (speed = 1/length_scale)."""
    import tts
    if lang == 'en':
        # Düsterer Erzähler: Satz für Satz sprechen (dramatische Pausen), Betonung verstärken, etwas tiefer, warmer Raum
        import re
        parts = [p for p in re.split(r'(?<=[.?!…])\s+', text.strip()) if p]
        out = []; pos = 0; words = []
        for k, ptxt in enumerate(parts):
            slow = 1.0 if quick else (0.92 if len(ptxt.split()) <= 4 else 0.97)   # kurze Sätze langsamer = mehr Gewicht (nicht im Schnellformat)
            a, wt, _, _ = tts.synth_kokoro(spec or 'kokoro:am_michael', [{'raw': w} for w in ptxt.split()], slow / length_scale)
            for w_, t_ in zip(ptxt.split(), wt):
                if t_: words.append((w_, pos / SR + float(t_[0])))
            out.append(np.asarray(a, np.float64)); pos += len(a)
            if k < len(parts) - 1:
                pz = int(SR * ((0.16 if quick else 0.5) if ptxt.endswith(('…', '...')) else (0.12 if quick else 0.3))); out.append(np.zeros(pz)); pos += pz
        y = np.concatenate(out)
        y = tts.expressive(y, 1.12)                                 # leicht mehr Melodie (keine Vocoder-Verfremdung = natürlich)
        y = tts.polish(y, room=0.1)
        from scipy.signal import lfilter
        y = tts._biquad(y, 'peak', 160, 1.8, 0.8)                   # Wärme/Brust
        y = np.asarray(y, np.float64) / (np.abs(y).max() + 1e-9) * 0.9
    else:
        v, _, sid = tts.load('thorsten')
        from piper import SynthesisConfig
        cfg = SynthesisConfig(length_scale=length_scale, speaker_id=sid)
        chunks = [np.frombuffer(c.audio_int16_bytes, dtype=np.int16) for c in v.synthesize(text, syn_config=cfg)]
        y = np.concatenate(chunks).astype(np.float32) / 32768
        sr = v.config.sample_rate
        y = np.interp(np.arange(int(len(y) * SR / sr)) * sr / SR, np.arange(len(y)), y)   # -> 44.1 kHz
    nz = np.where(np.abs(y) > 0.01)[0]
    cut0 = max(0, nz[0] - 200) if len(nz) else 0
    if lang == 'en':
        voice.last_words = [(w_, max(0.0, t_ - cut0 / SR)) for w_, t_ in words]
    else:
        voice.last_words = []
    return y[cut0: nz[-1] + 2000] if len(nz) else y


def timing_quick(case):
    """Schnellformat (Lukas 05.12. „viral“): 20–30 s, Stimme sofort ab 0,1 s, kaum Pausen, Countdown nach der Frage,
    danach Auflösung. Gesamtlänge ergibt sich aus der Stimme. -> clips, starts, cuts, q_at"""
    global TOTAL
    lang = case.get('language', 'en'); spec = case.get('voice'); ls = 1.0 / case.get('speed', 1.12)
    gap = case.get('gap', 0.1); cd = case.get('countdown', 3.0)
    clips, wl = [], []
    for s_ in case['shots']:
        if s_.get('say'):
            clips.append(voice(s_['say'], ls, lang, spec, quick=True)); wl.append(getattr(voice, 'last_words', []))
        else:
            clips.append(np.zeros(int(SR * s_.get('hold', 1.0)))); wl.append([])
    timing.words = wl
    starts, t, q_at, timing.cd = [], 0.1, None, None
    for s_, c in zip(case['shots'], clips):
        starts.append(t); t += len(c) / SR + gap
        if s_.get('role') == 'question':
            q_at = starts[-1]; timing.cd = (t, t + cd); t += cd
    TOTAL = round(t + case.get('tail', 0.6), 2)
    cuts = [0.0] + [x - 0.08 for x in starts[1:]] + [TOTAL]
    timing.starts = starts
    return clips, starts, cuts, (q_at if q_at is not None else TOTAL)


def timing(case):
    """Stimme erzeugen und Schnittpunkte festlegen (Frage bei ~53.5 s). -> clips, starts, cuts, q_at"""
    if case.get('format') == 'quick':
        return timing_quick(case)
    lines = case['shots']; gap = 0.38; lang = case.get('language', 'de'); spec = case.get('voice')
    ls = 1.0
    for _ in range(2):   # einmal messen, dann Tempo passend setzen (max. 18 % schneller / 8 % langsamer)
        clips, wlists = [], []
        for s_ in lines:
            clips.append(voice(s_['say'], ls, lang, spec)); wlists.append(getattr(voice, 'last_words', []))
        timing.words = wlists
        need = sum(len(c) / SR + gap for c in clips[:-1]) + 0.6
        if 51.5 <= need <= 54.5: break
        ls = max(0.85, min(1.08, ls * 53.5 / need)); print(f'Sprechtempo: {1 / ls:.2f}x', flush=True)
    starts, t = [], (0.25 if case.get('hook') else 0.6)
    for c in clips:
        starts.append(t); t += len(c) / SR + gap
    q_at = starts[-1]
    if q_at < 53.5:
        extra = (53.5 - q_at) / (len(clips) - 1)
        starts = [s + i * extra for i, s in enumerate(starts)]; q_at = starts[-1]
    cuts = [0.0] + starts[1:] + [TOTAL]
    cuts[1:-1] = [c - 0.15 for c in cuts[1:-1]]
    timing.starts = starts
    return clips, starts, cuts, q_at


# ------------------------------------------------------------------ Musik (eigene Komposition, SoundFont-Instrumente)
class Orchestra:
    PROG = {'cello': 42, 'contrabass': 43, 'strings': 49, 'tremolo': 44, 'pizz': 45, 'piano': 0, 'timpani': 47, 'choir': 52}

    def __init__(self, dur):
        import tinysoundfont
        sf2 = Path.home() / '.cache' / 'block_studio' / 'sf2' / 'GeneralUser-GS.sf2'
        self.s = tinysoundfont.Synth(samplerate=SR); self.sf = self.s.sfload(str(sf2))
        self.buf = np.zeros(int((dur + 6) * SR))

    def note(self, inst, keys, t, d, vel=80, g=1.0, rel=1.5):
        s = self.s; s.sounds_off(); s.program_select(0, self.sf, 0, self.PROG[inst])
        keys = keys if isinstance(keys, (list, tuple)) else [keys]
        for k in keys: s.noteon(0, k, vel)
        a = np.frombuffer(s.generate(int(d * SR)), dtype=np.float32)
        for k in keys: s.noteoff(0, k)
        b = np.frombuffer(s.generate(int(rel * SR)), dtype=np.float32)
        y = np.concatenate([a, b]).reshape(-1, 2).mean(axis=1) * g
        i = int(t * SR); self.buf[i:i + len(y)] += y[:len(self.buf) - i]


def score(cuts, question_at, seed=1):
    """Dramaturgie: 0–5 sofortige Spannung · 5–15 zurückhaltend · 15–30 leichte Steigerung · 30–45 Streicher + Puls ·
    45–55 Aufbau · Frage: Schlag, dann Stille."""
    rng = np.random.default_rng(seed)
    o = Orchestra(TOTAL)
    D2, A2, F3, D3, Bb1, G1, C2 = 38, 45, 53, 50, 34, 31, 36
    # Grundierung: tiefer Orgelpunkt Kontrabass + Celli
    o.note('timpani', 38, 0.0, 0.8, 110, 1.2)
    o.note('contrabass', D2 - 12 + 12, 0.0, 15, 70, 0.7, 3)
    o.note('tremolo', [74, 81], 0.0, 5.5, 45, 0.25, 2)                 # hohe Flageolett-Spannung im Hook
    o.note('cello', [D2, A2], 5.0, 10.5, 60, 0.55, 3)
    for t, k in ((6.5, 69), (9.0, 65), (11.5, 62), (13.8, 64)):         # sparsame Klaviernoten
        o.note('piano', k, t, 1.6, 55, 0.45, 2.5)
    # 15–30: Pizzicato-Puls + Streicher
    chords = [[D2, F3, A2 + 12], [Bb1 + 12, F3, D3 + 12], [G1 + 12, D3, Bb1 + 24], [A2, 52, 61]]
    for i, t in enumerate(np.arange(15.0, 30.0, 3.75)):
        o.note('strings', chords[i % 4], t, 3.9, 55, 0.5, 2)
    for t in np.arange(15.0, 30.0, 1.0):
        o.note('pizz', D2 if int(t) % 4 else A2 - 12, t, 0.4, 70, 0.6, 0.6)
    # 30–45: dramatische Streicher, Puls doppelt so schnell, Celli-Ostinato
    for i, t in enumerate(np.arange(30.0, 45.0, 3.75)):
        o.note('strings', [k + 12 for k in chords[(i + 1) % 4]], t, 3.9, 72, 0.6, 2)
        o.note('cello', [chords[(i + 1) % 4][0]], t, 3.9, 75, 0.5, 2)
    for t in np.arange(30.0, 45.0, 0.5):
        o.note('pizz', D2 if (t * 2) % 2 == 0 else D2 + 12, t, 0.25, 78, 0.55, 0.5)
    for t in (30.0, 37.5):
        o.note('timpani', 38, t, 0.8, 100, 0.9)
    # 45–Frage: Aufbau (Tremolo + Pauke, immer schneller)
    t = 45.0; step = 0.5
    o.note('tremolo', [D3, F3, A2 + 12, D3 + 12], 45.0, question_at - 45.0, 85, 0.6, 1)
    o.note('choir', [D3, A2 + 12, F3 + 12], 47.0, question_at - 47.0, 60, 0.35, 1)
    while t < question_at - 0.2:
        o.note('timpani', 38 if t < 50 else 45, t, 0.5, int(70 + (t - 45) * 5), 0.7); t += step; step = max(0.18, step * 0.9)
    # Frage: großer Schlag, dann Stille + ein einzelner Klavierton
    o.note('timpani', 38, question_at, 1.0, 127, 1.4); o.note('contrabass', [26, 38], question_at, 1.2, 110, 1.0, 2)
    o.note('strings', [D2, D3, F3, A2 + 12, D3 + 12], question_at, 0.9, 110, 0.9, 1.2)
    o.note('piano', [62, 74], question_at + 3.0, 2.0, 50, 0.5, 2)
    y = o.buf[:int(TOTAL * SR)]
    return y / (np.abs(y).max() + 1e-9)


def score_quick(total, q_at, cd, reveal_at, seed=2):
    """Schnellformat: Spannung ab Sekunde 0 (tiefer Puls + hohes Tremolo), Steigerung bis zur Frage, Schlag,
    Countdown fast still (nur Ticken + Herzschlag), Auflösung mit Akkord-Stinger."""
    o = Orchestra(total)
    D2, A2, F3, D3, Bb1 = 38, 45, 53, 50, 34
    o.note('timpani', 38, 0.0, 0.8, 120, 1.3); o.note('strings', [D2, D3, F3], 0.0, 0.7, 110, 0.8, 1.0)
    o.note('tremolo', [74, 81], 0.3, max(1.0, q_at - 0.3), 50, 0.22, 1.5)
    o.note('contrabass', D2, 0.0, max(1.0, q_at), 72, 0.6, 2)
    t, step = 0.0, 0.5
    while t < q_at - 0.15:   # Puls, der immer dichter wird
        o.note('pizz', D2 if int(t * 2) % 4 else A2 - 12, t, 0.22, int(68 + 30 * t / max(q_at, 1)), 0.6, 0.4)
        t += step; step = max(0.25, step * 0.985)
    chords = [[D2, F3, A2 + 12], [Bb1 + 12, F3, D3 + 12]]
    for i, t in enumerate(np.arange(2.0, q_at - 0.5, 3.0)):
        o.note('strings', chords[i % 2], t, 3.1, 52 + int(18 * t / max(q_at, 1)), 0.45, 1.5)
    o.note('timpani', 38, q_at, 1.0, 127, 1.3); o.note('strings', [D2, D3, F3, A2 + 12], q_at, 0.8, 115, 0.9, 1.0)
    if cd:
        for t in np.arange(cd[0], cd[1], 1.0): o.note('timpani', 31, t, 0.3, 90, 0.5, 0.3)   # Herzschlag im Countdown
    if reveal_at is not None:
        o.note('timpani', 38, reveal_at, 1.0, 127, 1.2); o.note('strings', [D2, A2, D3, F3 + 12, A2 + 24], reveal_at, 1.6, 120, 0.9, 2)
        o.note('choir', [D3, F3, A2 + 12], reveal_at, 2.2, 80, 0.4, 2)
    y = o.buf[:int(total * SR)]
    return y / (np.abs(y).max() + 1e-9)


def whoosh(n, times, rng):
    """Kurzes Rauschen-Wischen auf jedem Schnitt (Tempo-Gefühl)."""
    from scipy.signal import butter, lfilter
    y = np.zeros(n); L = int(0.28 * SR); k = np.arange(L)
    env = np.sin(np.pi * k / L) ** 2
    for t in times:
        i = int(max(0, t - 0.14) * SR)
        b, a = butter(2, [600 / (SR / 2), 5000 / (SR / 2)], 'band')
        w = lfilter(b, a, rng.standard_normal(L)) * env
        y[i:i + L] += w[:max(0, n - i)]
    return y / (np.abs(y).max() + 1e-9)


# ------------------------------------------------------------------ Geräusche
def rain_bed(n):
    rng = np.random.default_rng(4)
    w = rng.standard_normal(n)
    from scipy.signal import butter, lfilter
    b, a = butter(2, [400 / (SR / 2), 7000 / (SR / 2)], 'band'); r = lfilter(b, a, w)
    b, a = butter(2, 180 / (SR / 2), 'low'); rumble = lfilter(b, a, rng.standard_normal(n)) * 3
    drops = np.zeros(n)
    for i in rng.integers(0, n - 2000, 900):
        k = np.arange(600); drops[i:i + 600] += np.sin(2 * np.pi * rng.uniform(1500, 4000) * k / SR) * np.exp(-k / 90) * rng.uniform(0.2, 1)
    y = r + rumble * 0.4 + drops * 0.5
    return y / np.abs(y).max()


def tick(n, start, end):
    y = np.zeros(n); k = np.arange(400)
    for t in np.arange(start, end, 1.0):
        i = int(t * SR); y[i:i + 400] += np.sin(2 * np.pi * 3200 * k / SR) * np.exp(-k / 40)
        i2 = int((t + 0.5) * SR); y[i2:i2 + 400] += 0.6 * np.sin(2 * np.pi * 2600 * k / SR) * np.exp(-k / 40)
    return y


def write_wav(path, y):
    y = np.clip(y, -1, 1); ch = 1 if y.ndim == 1 else 2
    s = (y.T.reshape(-1) if ch == 2 else y) * 32767
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(SR); w.writeframes(s.astype(np.int16).tobytes())


def step_sound(rng, surface='concrete', loud=1.0):
    """Realistischer Schritt (Lederschuh): Ferse (Klick + dumpfer Körper) und ~90 ms später Abrollen/Spitze,
    Oberfläche färbt den Klang (nasser Asphalt platscht, Marmor/Fliesen klicken hell, Holz klingt hohl/knarzt), plus Raumhall."""
    from scipy.signal import butter, lfilter
    L = int(0.45 * SR); y = np.zeros(L); k = np.arange(L)

    def burst(t0, f_lo, f_hi, dec, amp):
        b, a = butter(2, [f_lo / (SR / 2), min(0.99, f_hi / (SR / 2))], 'band')
        nz = lfilter(b, a, rng.standard_normal(L)); i0 = int(t0 * SR)
        env = np.zeros(L); env[i0:] = np.exp(-(k[:L - i0]) / (dec * SR)); return nz * env * amp

    def body(t0, f, dec, amp):
        i0 = int(t0 * SR); out = np.zeros(L); kk = k[:L - i0]
        out[i0:] = np.sin(2 * np.pi * f * kk / SR) * np.exp(-kk / (dec * SR)) * amp; return out

    roll = rng.uniform(0.075, 0.11)
    if surface in ('marble', 'tiles'):
        y += burst(0, 1500, 9000, 0.006, 1.0) + body(0, rng.uniform(140, 190), 0.025, 0.5)
        y += burst(roll, 2500, 10000, 0.004, 0.45) + burst(roll, 400, 2000, 0.03, 0.25)
    elif surface in ('wood', 'carpet'):
        soft = 0.35 if surface == 'carpet' else 1.0
        y += burst(0, 200, 2500, 0.012, 0.8 * soft) + body(0, rng.uniform(95, 130), 0.06, 0.9 * soft)
        y += burst(roll, 300, 3000, 0.02, 0.35 * soft)
        if surface == 'wood' and rng.random() < 0.25:   # Dielen knarzen ab und zu
            t = np.arange(int(0.18 * SR)); cr = np.sin(2 * np.pi * (380 + 120 * np.sin(t / SR * 30)) * t / SR) * np.exp(-t / (0.06 * SR)) * 0.15
            i0 = int(0.12 * SR); y[i0:i0 + len(cr)] += cr[:L - i0]
    else:   # nasser Stein/Asphalt draußen
        y += burst(0, 800, 7000, 0.01, 0.9) + body(0, rng.uniform(70, 100), 0.04, 0.7)
        y += burst(roll, 1500, 9000, 0.05, 0.4)                        # Platschen beim Abrollen
        y += burst(roll + 0.02, 3000, 11000, 0.09, 0.18)
    y /= (np.abs(y).max() + 1e-9)
    return y * loud


def reverb(y, seconds=0.9, mix=0.25, seed=3):
    """Einfacher Raumhall (abklingendes Rauschen als Impulsantwort)."""
    from scipy.signal import fftconvolve
    rng = np.random.default_rng(seed); n = int(seconds * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (seconds * SR / 6)); ir[:int(0.012 * SR)] = 0; ir /= np.abs(ir).sum() ** 0.5 * 8
    wet = fftconvolve(y, ir)[:len(y)]
    return y * (1 - mix) + wet * mix * 3


def pan(y, p):
    """Mono -> Stereo mit Panorama p ∈ [-1, 1] (gleiche Lautheit)."""
    a = (p + 1) * np.pi / 4
    return np.stack([y * np.cos(a), y * np.sin(a)])


# ------------------------------------------------------------------ Regen-Ebene (animiert, 2 s Schleife)
def rain_layer(path, seconds=2.0, n=260, seed=2):
    from PIL import Image, ImageDraw
    rng = np.random.default_rng(seed); frames = int(seconds * FPS)
    xs, ys = rng.uniform(-200, W + 200, n), rng.uniform(0, H, n)
    ln, sp, br = rng.uniform(60, 180, n), rng.uniform(H / frames * 1.0, H / frames * 1.0, n), rng.uniform(60, 200, n)
    tmp = Path(path).with_suffix(''); tmp.mkdir(exist_ok=True)
    for f in range(frames):
        im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
        for i in range(n):
            y = (ys[i] + f * sp[i] * (1 + (i % 3))) % H; x = xs[i] + (y - ys[i]) * 0.08
            d.line([(x, y), (x + ln[i] * 0.08, y + ln[i])], fill=int(br[i]), width=2 if i % 5 == 0 else 1)
        im.save(tmp / f'{f:03d}.png')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', str(tmp / '%03d.png'),
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', str(path)], check=True)


# ------------------------------------------------------------------ Untertitel (ASS)
def ass_time(t):
    return f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'


def subtitles(path, segs, brand, question, cctv=(), hook=None):
    hl = '{\\c&H6FA8C8&}'   # Bernstein für Schlüsselwörter (BGR)
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Inter Medium,50,&H58D6DCE0,&H00FFFFFF,&H00101010,&HB4000000,0,0,0,0,100,100,0.6,0,1,0,2,2,110,110,470,1
Style: Brand,Inter SemiBold,40,&H00E4EDF2,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,9,0,1,0,2,8,60,60,150,1
Style: Case,Inter Medium,30,&H0099A3AA,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,6,0,1,0,2,8,60,60,205,1
Style: Cam,DejaVu Sans Mono,34,&H00E8E8E8,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,0,1,7,70,70,330,1
Style: Hook,Inter Display Bold,86,&H00F4F4F4,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,1.5,0,1,0,6,5,70,70,0,1
Style: Q,Inter Display Bold,92,&H00F2F2F2,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,0,4,5,80,80,0,1
Style: Q2,Inter SemiBold,52,&H00E4EDF2,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,0,3,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    b0, b1 = brand
    b0t = 2.1 if hook else 0.0
    if hook:   # Hook: großer Satz sofort im Bild (0–2 s), kommt mit einem Ruck
        ev.append(f'Dialogue: 3,{ass_time(0)},{ass_time(2.1)},Hook,,0,0,0,,{{\\pos({W // 2},{H // 2 - 260})\\fscx118\\fscy118\\t(0,180,\\fscx100\\fscy100)\\fad(0,250)}}{hook}')
    ev.append(f'Dialogue: 0,{ass_time(b0t)},{ass_time(b0t + 3.0)},Brand,,0,0,0,,{{\\fad(200,400)}}AFTER DARK')
    ev.append(f'Dialogue: 0,{ass_time(b0t)},{ass_time(b0t + 3.0)},Case,,0,0,0,,{{\\fad(200,400)}}THE CASE FILES  ·  {b1}')
    for t0, t1, txt, keys in segs:
        for k in keys:
            txt = txt.replace(k, hl + k + '{\\c&HD6DCE0&}')
        ev.append(f'Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Sub,,0,0,0,,{{\\fad(160,160)\\blur0.6}}{txt}')
    for t0, t1, clock0 in cctv:
        h, m, sec = map(int, clock0.split(':')); k = 0
        while t0 + k < t1:
            tt = h * 3600 + m * 60 + sec + k
            stamp = f'{tt // 3600 % 24:02d}:{tt // 60 % 60:02d}:{tt % 60:02d}'
            ev.append(f'Dialogue: 2,{ass_time(t0 + k)},{ass_time(min(t1, t0 + k + 1))},Cam,,0,0,0,,{{\\c&H2020E0&}}●{{\\c&HE8E8E8&}} REC   CAM 04  ·  PLATFORM 4\\N{stamp}')
            k += 1
    qt, l1, l2, l3 = question
    ev.append(f'Dialogue: 1,{ass_time(qt)},{ass_time(TOTAL)},Q,,0,0,0,,{{\\pos({W // 2},{H // 2 - 170})\\fad(150,0)}}{l1}')
    ev.append(f'Dialogue: 1,{ass_time(qt + 0.6)},{ass_time(TOTAL)},Q2,,0,0,0,,{{\\pos({W // 2},{H // 2 - 30})\\fad(200,0)}}{l2}')
    ev.append(f'Dialogue: 1,{ass_time(qt + 1.4)},{ass_time(TOTAL)},Q2,,0,0,0,,{{\\pos({W // 2},{H // 2 + 60})\\fad(200,0)\\c&H3FB4F2&}}{l3}')
    Path(path).write_text(hdr + '\n'.join(ev) + '\n', encoding='utf-8')


def subtitles_quick(path, case, lines, starts, words, q_at, cd, reveal_at):
    """Virale Untertitel: große fette Wörter mittig (2–3 Wörter, aktives Wort gelb + kurz größer), Hook-Satz oben,
    Verdächtigen-Schild, Countdown 3-2-1, Buchstaben über dem Dreierbild, Auflösungs-Stempel."""
    Y = int(H * case.get('caption_y', 0.60))
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display Black,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0.5,0,1,7,3,5,60,60,0,1
Style: Hook,Inter Display Black,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0.5,0,1,8,4,8,50,50,240,1
Style: Tag,Inter Display Black,66,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00101010,0,0,0,0,100,100,2,0,3,18,0,8,60,60,250,1
Style: Small,Inter Display Bold,44,&H00E8EEF2,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,3,0,1,4,2,8,60,60,150,1
Style: Big,Inter Display Black,360,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,12,6,5,0,0,0,1
Style: Abc,Inter Display Black,150,&H0026C4FF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,10,4,5,0,0,0,1
Style: Stamp,Inter Display Black,150,&H002A2AE6,&H00FFFFFF,&H00FFFFFF,&H96000000,0,0,0,0,100,100,2,-8,1,10,4,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    YEL = '{\\c&H26C4FF&}'; WHT = '{\\c&HFFFFFF&}'
    ev = []
    total = TOTAL
    hook = case.get('hook')
    if hook:
        ev.append(f'Dialogue: 4,{ass_time(0)},{ass_time(case.get("hook_dur", 2.6))},Hook,,0,0,0,,{{\\fscx125\\fscy125\\t(0,160,\\fscx100\\fscy100)}}{hook}')
    if case.get('banner') and q_at > 2.6:
        ev.append(f'Dialogue: 3,{ass_time(case.get("hook_dur", 2.6))},{ass_time(q_at)},Small,,0,0,0,,{{\\fad(150,0)}}{case["banner"]}')
    keyw = set()
    for s_ in lines:
        for k in s_.get('keys', []): keyw.update(w.strip('.,!?:;"\'').lower() for w in k.split())
    for i, s_ in enumerate(lines):
        if s_.get('label'):
            t1 = starts[i + 1] - 0.08 if i + 1 < len(lines) else total
            ev.append(f'Dialogue: 3,{ass_time(max(0, starts[i] - 0.08))},{ass_time(t1)},Tag,,0,0,0,,{{\\fscx70\\fscy70\\t(0,120,\\fscx100\\fscy100)}}{s_["label"]}')
        wl = [(w, starts[i] + t) for w, t in words[i]]
        if not wl or s_.get('no_caps'): continue
        groups, cur = [], []
        for w, t in wl:   # Gruppen von bis zu 3 Wörtern, Satzende beendet die Gruppe
            cur.append((w, t))
            if len(cur) == 3 or w.endswith(('.', '?', '!', ',', ':')): groups.append(cur); cur = []
        if cur: groups.append(cur)
        seg_end = (starts[i + 1] - 0.1) if i + 1 < len(lines) else total
        for g, grp in enumerate(groups):
            g_end = groups[g + 1][0][1] if g + 1 < len(groups) else min(seg_end, grp[-1][1] + 0.7)
            for j, (w, t) in enumerate(grp):
                t1 = grp[j + 1][1] if j + 1 < len(grp) else g_end
                if t1 <= t: continue
                txt = []
                for jj, (ww, _) in enumerate(grp):
                    clean = ww.strip('.,!?:;"\'').lower(); ww = ww.upper().replace('"', '')
                    if jj == j: txt.append(f'{YEL}{{\\fscx112\\fscy112}}{ww}{{\\fscx100\\fscy100}}{WHT}')
                    elif clean in keyw: txt.append(f'{{\\c&H8FE3FF&}}{ww}{WHT}')
                    else: txt.append(ww)
                ev.append(f'Dialogue: 2,{ass_time(t)},{ass_time(t1)},Cap,,0,0,0,,{{\\pos({W // 2},{int(H * s_.get("caption_y", Y / H))})}}' + ' '.join(txt))
    for i, s_ in enumerate(lines):   # Buchstaben über dem Dreierbild
        if s_.get('split_labels'):
            t1 = starts[i + 1] - 0.08 if i + 1 < len(lines) else total
            for k, lab in enumerate(s_['split_labels']):
                x = int(W * (k + 0.5) / len(s_['split_labels']))
                ev.append(f'Dialogue: 3,{ass_time(starts[i] - 0.08)},{ass_time(t1)},Abc,,0,0,0,,{{\\pos({x},{int(H * 0.24)})\\fscx60\\fscy60\\t({k * 120},{k * 120 + 150},\\fscx100\\fscy100)}}{lab}')
    if cd:
        for k, t in enumerate(np.arange(cd[0], cd[1] - 0.01, 1.0)):
            num = int(round(cd[1] - cd[0])) - k
            ev.append(f'Dialogue: 5,{ass_time(t)},{ass_time(t + 0.98)},Big,,0,0,0,,{{\\pos({W // 2},{int(H * case.get('countdown_y', 0.135))})\\fscx95\\fscy95\\t(0,200,\\fscx70\\fscy70)\\fad(0,120)}}{num}')
    for i, s_ in enumerate(lines):
        if s_.get('reveal_text'):
            ev.append(f'Dialogue: 5,{ass_time(starts[i] - 0.05)},{ass_time(starts[i] + 1.6)},Stamp,,0,0,0,,{{\\pos({W // 2},{int(H * 0.33)})\\fscx220\\fscy220\\t(0,140,\\fscx100\\fscy100)}}{s_["reveal_text"]}')
    Path(path).write_text(hdr + '\n'.join(ev) + '\n', encoding='utf-8')


def split_still(png_dir, shots, work, idx, frac=0.75):
    """Dreierbild: aus jedem Verdächtigen-Shot ein Standbild (mittiges Drittel), nebeneinander mit schwarzen Trennlinien."""
    from PIL import Image
    tiles = []
    for sid in shots:
        fr = sorted((Path(png_dir) / sid).glob('*.png'))
        im = Image.open(fr[min(len(fr) - 1, int(len(fr) * frac))]).convert('RGB').resize((W, H), Image.LANCZOS)
        cw = W // len(shots); x0 = (W - cw) // 2
        tiles.append(im.crop((x0, 0, x0 + cw, H)))
    out = Image.new('RGB', (W, H))
    for k, t in enumerate(tiles):
        out.paste(t, (k * (W // len(shots)), 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(out)
    for k in range(1, len(shots)): d.rectangle((k * (W // len(shots)) - 4, 0, k * (W // len(shots)) + 4, H), fill=(0, 0, 0))
    p = Path(work) / f'split{idx:02d}.png'; out.save(p)
    return p


def split_words(text, maxw=6):
    w = text.split(); out = []
    while w:
        n = min(maxw, len(w))
        if len(w) - n in (1, 2) and n > 3: n = len(w) - 3 if len(w) > 6 else len(w)
        out.append(' '.join(w[:n])); w = w[n:]
    return out


# ------------------------------------------------------------------ Hauptablauf
def main(case_path, png_dir, out):
    global TOTAL
    case = json.loads(Path(case_path).read_text(encoding='utf-8'))
    quick = case.get('format') == 'quick'
    png_dir = Path(png_dir); work = Path(out).with_suffix(''); work.mkdir(parents=True, exist_ok=True)
    lines = case['shots']
    clips, starts, cuts, q_at = timing(case)
    n = int(TOTAL * SR); vo = np.zeros(n)
    for s, c in zip(starts, clips):
        i = int(s * SR); vo[i:i + len(c)] += c[:n - i]
    # 3) Musik + Geräusche, Ducking unter der Stimme
    reveal_i = next((i for i, s_ in enumerate(lines) if s_.get('role') == 'reveal'), None)
    reveal_at = starts[reveal_i] if reveal_i is not None else None
    cd = getattr(timing, 'cd', None) if quick else None
    mus = score_quick(TOTAL, q_at, cd, reveal_at) if quick else score(cuts, q_at)
    env = np.convolve(np.abs(vo), np.ones(4410) / 4410, mode='same'); duck = 1 - 0.55 * np.clip(env / (env.max() * 0.25 + 1e-9), 0, 1)
    rain = rain_bed(n)
    ticks = np.zeros(n)
    for i, s in enumerate(lines):
        if s.get('sfx') == 'tick': ticks += tick(n, cuts[i], cuts[i + 1])
    rng = np.random.default_rng(11)
    if quick:
        if cd: ticks += tick(n, cd[0], cd[1]) * 2.2
        ticks += whoosh(n, cuts[1:-1], rng) * 0.35
    after = np.arange(n) / SR >= q_at
    rainL, rainR = rain, rain_bed(n)[::-1].copy()            # zwei unkorrelierte Regenkanäle = Raum
    indoor = np.zeros(n)
    for i, s in enumerate(lines):
        if s.get('indoor'): indoor[int(cuts[i] * SR):int(cuts[i + 1] * SR)] = 1
    from scipy.signal import butter, lfilter
    b, a = butter(2, 600 / (SR / 2), 'low')                   # drinnen: Regen gedämpft, dazu Raumton (Brummen)
    rain_in = lfilter(b, a, rain)
    hum = (np.sin(2 * np.pi * 50 * np.arange(n) / SR) * 0.4 + np.sin(2 * np.pi * 100 * np.arange(n) / SR) * 0.2) * 0.03
    steps = np.zeros((2, n)); n_steps = 0
    for i, s in enumerate(lines):   # Schritte exakt auf den Fersenaufsätzen der gerenderten Figuren
        mp = Path(png_dir) / s['shot'] / 'meta.json'
        if not mp.exists(): continue
        meta = json.loads(mp.read_text())
        for ev in meta.get('steps', []):
            t = cuts[i] + (ev['frame'] - 1) / meta.get('fps', 30)
            if t >= cuts[i + 1]: continue
            loud = (1.0 if ev['who'].startswith('elias') else 0.7) * (1.35 if ev.get('run') else 1.0)
            surf = s.get('surface') or case.get('surface') or meta.get('surface') or ('wood' if s.get('indoor') else 'concrete')
            if surf == 'concrete' and s.get('indoor') and not s.get('surface'): surf = 'wood'
            y = step_sound(rng, surf, loud)
            j = int(t * SR); st = pan(y, rng.uniform(-0.25, 0.25))[:, :n - j]
            steps[:, j:j + st.shape[1]] += st; n_steps += 1
    rumble = np.zeros(n)
    if case.get('train_rumble'):   # ferner Zug zum Ende hin (anschwellend)
        b, a = butter(2, 70 / (SR / 2), 'low'); rm = lfilter(b, a, rng.standard_normal(n)) * 4
        env_t = np.clip((np.arange(n) / SR - (q_at - 8)) / 8, 0, 1); rumble = rm * env_t * 0.25
    rain_mix = lambda r: r * np.where(after, 0.025, 0.06) * (1 - indoor) + lfilter(b, a, r) * 0 + rain_in * 0.05 * indoor
    dry = vo * 0.95 + mus * 0.30 * duck + ticks * 0.25 + hum * indoor + rumble
    steps = np.stack([reverb(steps[0], 1.1 if case.get('indoor_hall') else 0.6, 0.3), reverb(steps[1], 1.1 if case.get('indoor_hall') else 0.6, 0.3, seed=5)])
    hook_fx = np.zeros(n)
    if case.get('hook'):   # Aufmerksamkeit in den ersten 2 s: tiefer Schlag + Zischen
        t = np.arange(int(1.6 * SR)); boom = np.sin(2 * np.pi * (55 - 20 * t / len(t)) * t / SR) * np.exp(-t / (0.35 * SR))
        hit = rng.standard_normal(len(t)) * np.exp(-t / (0.05 * SR)) * 0.4
        hook_fx[int(0.05 * SR):int(0.05 * SR) + len(t)] = (boom + hit)[:n]
    dry = dry + hook_fx * 0.55
    mix = np.stack([dry + rain_mix(rainL), dry + rain_mix(rainR)]) + steps * 0.6 * (1 - 0.3 * after)
    mix = mix / max(1.0, np.abs(mix).max() / 0.95)
    write_wav(work / 'mix.wav', mix)
    print(f'Ton: Stereo, {n_steps} Schritte synchron, Regen innen/außen, Raumton', flush=True)
    for name, y in (('voice', vo), ('music', mus), ('fx', np.stack([rain_mix(rainL), rain_mix(rainR)]) + steps * 0.35)):   # Stems
        write_wav(work / f'stem_{name}.wav', y / max(1.0, np.abs(y).max()))
    # 4) Bildspur. Kino-Fassung (Fall mit 'intent'): echte Kamerafahrten aus Blender, Übergänge nach Regie-Plan.
    cine = any('intent' in s for s in lines)
    if cine and not quick:
        import director
        dplan = director.plan(case)
    else:
        dplan = [{'trans': 'cut'} for _ in lines]
    TD = {'dissolve': 0.5, 'fade': 0.0, 'cut': 2 / FPS}
    Dn = [0.0] + [TD.get(dplan[i]['trans'], 2 / FPS) for i in range(1, len(lines))]   # Übergangsdauer in Shot i hinein
    parts, plens = [], []
    for i, s in enumerate(lines):
        d = cuts[i + 1] - cuts[i]
        head = Dn[i] / 2; tail = Dn[i + 1] / 2 if i + 1 < len(lines) else 0.0
        L = head + d + tail; nf = int(round(L * FPS)); plens.append(L)
        png = png_dir / f"{s['shot']}.png"; seq = png_dir / s['shot']; p = work / f'p{i:02d}.mp4'
        if s.get('split'):   # Dreierbild aus den Verdächtigen-Shots
            png = split_still(png_dir, s['split'], work, i, s.get('split_frac', 0.75)); seq = work / 'kein_ordner'
        if seq.is_dir() and any(seq.glob('*.png')):   # animierter Shot: Bildfolge
            zoom = '' if cine else f",scale={W * 2}:{H * 2},zoompan=z='1+0.05*on/{nf}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS}"
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(s.get('fps', 30)), '-pattern_type', 'glob', '-i', str(seq / '*.png'),
                            '-filter_complex', f"[0:v]scale={W}:{H}:flags=lanczos," + (f"minterpolate=fps={FPS}:mi_mode=blend," if s.get('fps', 30) != FPS else '') +
                            f"tpad=start_mode=clone:start_duration={head:.3f}:stop_mode=clone:stop_duration=5,trim=end_frame={nf}{zoom},setsar=1,fps={FPS}",
                            '-frames:v', str(nf), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15', '-pix_fmt', 'yuv420p', str(p)], check=True)
        else:
            mv = 'hold' if s.get('cctv') else s.get('move', ['in', 'left', 'in', 'right'][i % 4])
            z = {'hold': '1.0', 'out': f"1.08-0.07*on/{nf}"}.get(mv, f"1.0+0.07*on/{nf}")
            x = {'left': f"(iw-iw/zoom)*(0.65-0.3*on/{nf})", 'right': f"(iw-iw/zoom)*(0.35+0.3*on/{nf})"}.get(mv, "iw/2-(iw/zoom/2)")
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(png), '-filter_complex',
                            f"[0:v]scale={W * 2}:{H * 2}:flags=lanczos,zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={nf}:s={W}x{H}:fps={FPS},setsar=1",
                            '-frames:v', str(nf), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15', '-pix_fmt', 'yuv420p', str(p)], check=True)
        parts.append(p)
    rain_mp4 = work / 'rain.mp4'
    for i, s in enumerate(lines):   # 2D-Regen nur noch für alte Fälle ohne 3D-Regen (Stärke 'rain', 0 = aus)
        op = float(s.get('rain', case.get('rain', 0.32)))
        if op <= 0: continue
        if not rain_mp4.exists(): rain_layer(rain_mp4)
        src = parts[i]; dst = work / f'r{i:02d}.mp4'
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(src), '-stream_loop', '-1', '-i', str(rain_mp4), '-filter_complex',
                        f'[0:v]format=gbrp[a];[1:v]format=gbrp[b];[a][b]blend=all_mode=screen:all_opacity={op}:shortest=1,format=yuv420p',
                        '-shortest', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15', str(dst)], check=True)
        parts[i] = dst
    for i, s in enumerate(lines):   # Überwachungskamera-Look: s/w, Rauschen, Zeilen, ruckelig
        if s.get('cctv'):
            src = parts[i]; dst = work / f'c{i:02d}.mp4'
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(src), '-vf',
                            'fps=12,fps=30,format=gray,eq=contrast=1.25:brightness=0.02:gamma=1.15,noise=alls=26:allf=t,'
                            'drawgrid=w=iw:h=4:t=1:c=black@0.28,vignette=PI/4,format=yuv420p',
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15', str(dst)], check=True)
            parts[i] = dst
    # 4b) Qualitätskontrolle je Szene (+ automatische Belichtungskorrektur in der Nachbearbeitung)
    import quality
    report = []
    for i, s in enumerate(lines):
        q_ = quality.analyse(parts[i])
        if cine and s.get('coverage', True) and 'flackert' in q_.get('probleme', []):   # Helligkeitssprünge = gewollte Schnitte
            q_['probleme'].remove('flackert'); q_['ok'] = not q_['probleme']
        fix = quality.correction(q_) if not s.get('cctv') else None
        if fix:
            dst = work / f'q{i:02d}.mp4'
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(parts[i]), '-vf', fix + ',format=yuv420p',
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15', str(dst)], check=True)
            parts[i] = dst; q_['korrektur'] = fix
        q_['shot'] = s['shot']; q_['uebergang'] = dplan[i]['trans']; report.append(q_)
    quality.write_report(work / 'qualitaet.md', report, case)
    # 4c) Zusammenschnitt mit Übergängen (harte Schnitte / Überblendungen), Schnittpunkte bleiben exakt
    if len(parts) == 1:
        shutil.copy(parts[0], work / 'video.mp4')
    else:
        inputs = []
        for p in parts: inputs += ['-i', str(p)]
        fc, prev = [], '0:v'
        for i in range(1, len(parts)):
            dur = max(Dn[i], 1 / FPS); off = cuts[i] - Dn[i] / 2
            lab = f'v{i}'
            fc.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={dur:.3f}:offset={off:.3f}[{lab}]"); prev = lab
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *inputs, '-filter_complex', ';'.join(fc), '-map', f'[{prev}]',
                        '-t', f'{TOTAL}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '15', '-pix_fmt', 'yuv420p', str(work / 'video.mp4')], check=True)
    # 5) Regen + Filmlook + Untertitel + Ton
    segs = []
    for i, s in enumerate(lines[:-1]):
        parts_txt = split_words(s.get('sub', s['say'])); dur = len(clips[i]) / SR; tot = sum(len(p) for p in parts_txt)
        t0 = starts[i]
        for ptxt in parts_txt:
            t1 = t0 + dur * len(ptxt) / tot
            segs.append((t0, t1 + 0.05, ptxt, s.get('keys', []))); t0 = t1
    q = case['question']
    cct = [(cuts[i], cuts[i + 1], s['cctv']) for i, s in enumerate(lines) if s.get('cctv')]
    if quick:
        subtitles_quick(work / 'subs.ass', case, lines, starts, timing.words, q_at, cd, reveal_at)
    else:
        subtitles(work / 'subs.ass', segs, ('AFTER DARK', case['case_no']), (q_at, q['l1'], q['l2'], q['l3']), cct, case.get('hook'))
    grade = (case.get('grade') or ("colorbalance=rs=-0.02:bs=0.03:rh=0.03:bh=-0.02,curves=master='0/0.03 0.25/0.31 0.6/0.7 1/1',eq=saturation=1.05:contrast=1.05" if quick else None) or
             "colorbalance=rs=-0.03:gs=-0.005:bs=0.045:rm=0.0:bm=0.01:rh=0.045:gh=0.012:bh=-0.035,"
             "curves=master='0/0.018 0.3/0.285 0.7/0.735 1/0.96',eq=saturation=0.9")
    vf = (f"[0:v]format=gbrp,split[m][h];[h]colorlevels=rimin=0.72:gimin=0.72:bimin=0.72,gblur=sigma=22[hb];"
          f"[m][hb]blend=all_mode=screen:all_opacity=0.2,format=yuv420p,{grade},"
          f"vignette=PI/5.5,noise=alls=4:allf=t,"
          + ("" if quick else f"fade=t=in:st=0:d={0.12 if case.get('hook') else 0.6},drawbox=x=0:y=0:w=iw:h=ih:color=black@0.55:t=fill:enable='gte(t,{q_at:.2f})',") +
          f"subtitles={work / 'subs.ass'}:fontsdir={FONT_DIR}[v]")
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(work / 'video.mp4'),
                    '-i', str(work / 'mix.wav'), '-filter_complex', vf, '-map', '[v]', '-map', '1:a',
                    '-t', f'{TOTAL}', '-c:v', 'libx264', '-preset', 'medium', '-crf', '22', '-maxrate', '14M', '-bufsize', '28M', '-pix_fmt', 'yuv420p', '-r', str(FPS),
                    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(out)], check=True)
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(out)],
                               capture_output=True, text=True).stdout)
    print(f'Fertig: {out}  ({dur:.2f} s, Frage ab {q_at:.1f} s, Shots {len(parts)})')


if __name__ == '__main__':
    if sys.argv[1] == '--timing':   # Shot-Dauern in die Falldatei schreiben (für das Rendern der Animationen)
        cp = Path(sys.argv[2]); case = json.loads(cp.read_text(encoding='utf-8'))
        _, _, cuts, q_at = timing(case)
        for i, s in enumerate(case['shots']):
            s['dur'] = round(cuts[i + 1] - cuts[i], 3)
            # Wortzeiten relativ zum Szenenbeginn (für Aktionen genau auf dem gesprochenen Wort: "at_word")
            s['words'] = [[w_, round(timing.starts[i] - cuts[i] + t_, 3)] for w_, t_ in getattr(timing, 'words', [[]] * 99)[i]]
        cp.write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding='utf-8')
        print('Dauern:', [s['dur'] for s in case['shots']], 'Frage ab', round(q_at, 1))
    else:
        main(*sys.argv[1:4])
