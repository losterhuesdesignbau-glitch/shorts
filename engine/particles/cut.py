"""PARTICLES – Schnitt: Bildfolge + ruhige Ambient-Musik (nahtlose Schleife) + weiche Morph-Klänge.

  python cut.py <frames_dir> <case.json> <shot> <out.mp4>
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'afterdark'))

SR = 48000
FPS = 30
CUES = {   # Anteil der Schleife -> Klang
    'cube': [(0.0, 'whoosh'), (0.45, 'shimmer'), (0.62, 'chime'), (0.97, 'thud')],
    'crown': [(0.0, 'shimmer'), (0.28, 'chime'), (0.55, 'whoosh'), (0.8, 'chime')],
    'blob': [(0.0, 'shimmer'), (0.5, 'shimmer')],
    'sheet': [(0.0, 'whoosh'), (0.3, 'thud'), (0.33, 'chime'), (0.82, 'whoosh')],
}


def note(f):
    return 440 * 2 ** ((f - 69) / 12)


def pad(dur):
    """Vier weiche Akkorde (Fmaj7 – Am7 – Dmaj9-ähnlich – Cadd9), endet wieder am Anfang -> nahtlose Schleife."""
    n = int(dur * SR); t = np.arange(n) / SR; out = np.zeros(n)
    chords = [[53, 60, 64, 69, 72], [57, 60, 64, 67, 71], [50, 57, 62, 66, 69], [48, 55, 62, 64, 67]]
    seg = dur / len(chords)
    for i, ch in enumerate(chords):
        env = np.clip(1 - np.abs((t - (i + 0.5) * seg) / (0.62 * seg)), 0, 1) ** 1.5
        env += np.clip(1 - np.abs((t - (i + 0.5) * seg - dur) / (0.62 * seg)), 0, 1) ** 1.5   # Überlappung am Schleifenende
        env += np.clip(1 - np.abs((t - (i + 0.5) * seg + dur) / (0.62 * seg)), 0, 1) ** 1.5
        for k, m in enumerate(ch):
            f = note(m)
            for det in (-0.12, 0.0, 0.12):
                ff = f * 2 ** (det / 12); out += env * np.sin(2 * np.pi * ff * t + k) * (0.06 / (1 + 0.3 * k))
    sub = np.sin(2 * np.pi * note(41) * t) * 0.05 * (0.6 + 0.4 * np.sin(2 * np.pi * t / dur) ** 2)
    return out + sub


def sfx(kind):
    if kind == 'whoosh':
        n = int(1.2 * SR); t = np.arange(n) / SR; noise = np.random.default_rng(3).standard_normal(n)
        k = np.exp(-((t - 0.55) / 0.3) ** 2); y = np.convolve(noise, np.ones(40) / 40, 'same') * k * 0.35
    elif kind == 'chime':
        n = int(2.5 * SR); t = np.arange(n) / SR
        y = sum(np.sin(2 * np.pi * note(m) * t) * np.exp(-t * (1.6 + 0.4 * i)) * 0.12 for i, m in enumerate((84, 88, 91, 96)))
    elif kind == 'shimmer':
        n = int(2.0 * SR); t = np.arange(n) / SR; rng = np.random.default_rng(5); y = np.zeros(n)
        for j in range(14):
            s0 = int(rng.uniform(0, 1.2) * SR); f = note(int(rng.choice([84, 86, 88, 91, 93, 96])))
            tt = t[:n - s0]; y[s0:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6) * 0.05
    else:   # thud
        n = int(0.6 * SR); t = np.arange(n) / SR; y = np.sin(2 * np.pi * (70 - 30 * t) * t) * np.exp(-t * 9) * 0.5
    return y


def mix(dur, program):
    a = pad(dur)
    for u, kind in CUES.get(program, []):
        y = sfx(kind); s = int(u * dur * SR) - (int(0.5 * SR) if kind == 'whoosh' else 0)
        for o in (s, s - len(a), s + len(a)):   # in die Schleife einwickeln
            lo, hi = max(0, o), min(len(a), o + len(y))
            if hi > lo: a[lo:hi] += y[lo - o:hi - o]
    a = np.tanh(a * 1.4) * 0.8
    st = np.stack([a, np.roll(a, 240)], 1)
    return (st * 32767).astype(np.int16)


def drops_audio(shot):
    """Jede aufschlagende Kugel spielt ihren Ton (Celesta + Marimba), darunter weiche Streicher und Bass nach Takt."""
    import melody as M
    import assemble as A
    A.SR = SR

    class Band(A.Orchestra):
        PROG = dict(A.Orchestra.PROG, marimba=12, celesta=8, glock=9, pad=89, bass=32)

    ev, total, beat, intro = M.events(shot); o = Band(total)
    song = M.SONGS[shot.get('song', 'ode')]
    for e in ev:
        o.note('celesta', e['midi'] + 12, e['t'], max(0.25, e['len'] * 0.9), 96, 0.9, 1.4)
        o.note('marimba', e['midi'], e['t'], 0.3, 90, 0.7, 0.8)
    o.note('pad', song.get('intro_chord', [48, 55, 64]), 0.0, intro, 45, 0.35, 1.0)
    bar = song.get('bar', 4); off = song.get('chord_offset', 0)
    for i, ch in enumerate(song['chords']):
        t0 = intro + (off + i * bar) * beat; parts = [ch] if ch in M.CHORDS else list(ch); seg = bar * beat / len(parts)
        for j, c in enumerate(parts):
            if M.CHORDS[c] is None: continue
            root, notes = M.CHORDS[c]; t = t0 + j * seg
            o.note('pad', notes, t, seg, 42, 0.35, 1.2)
            o.note('bass', root - 12 + 12, t, seg * 0.9, 70, 0.55, 0.6)
    end = intro + sum(L for _, L in song['notes']) * beat
    o.note('pad', song.get('end_chord', [48, 55, 60, 64, 67]), end, 2.5, 50, 0.45, 2.0); o.note('celesta', [k + 12 for k in song.get('end_chord', [48, 55, 60, 64, 67])[-4:]], end + 0.1, 1.5, 70, 0.5, 2.0)
    y = o.buf[:int(total * SR)]; y = y / (np.abs(y).max() + 1e-9)
    # leichter Hall
    rv = np.zeros_like(y)
    for d, g in ((0.071, 0.35), (0.113, 0.28), (0.167, 0.22), (0.239, 0.16), (0.331, 0.11)):
        k = int(d * SR); rv[k:] += y[:-k] * g
    y = y + rv * 0.6; y = y / (np.abs(y).max() + 1e-9) * 0.85
    st = np.stack([y, np.roll(y, 240)], 1)
    return (st * 32767).astype(np.int16)


def main():
    frames, case, shot, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), sys.argv[3], Path(sys.argv[4])
    sh = next(s for s in case['shots'] if s['shot'] == shot)
    n = len(sorted(frames.glob('*.png'))); dur = n / FPS
    wav = out.with_suffix('.wav')
    with wave.open(str(wav), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((drops_audio(sh) if sh['program'] == 'drops' else mix(dur, sh['program'])).tobytes())
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-pattern_type', 'glob', '-i', str(frames / '*.png'),
                    '-i', str(wav), '-vf', 'scale=1080:1920:flags=lanczos,eq=saturation=1.08', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17',
                    '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-b:a', '192k', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-shortest', str(out)], check=True)
    wav.unlink()


if __name__ == '__main__':
    main()
