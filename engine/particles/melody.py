"""Melodie für das Programm `drops`: jede Note = eine Kugel, die auf die Partikel-Fläche aufschlägt.
Gemeinsam genutzt von flow.py (Bild) und cut.py (Ton) – ohne bpy.
"""
import math

# Gemeinfreie Melodien (Beethoven „Ode an die Freude“). Format: (MIDI, Länge in Schlägen); None = Pause.
E, F, G, D, C, G3 = 64, 65, 67, 62, 60, 55
_A = [(E, 1), (E, 1), (F, 1), (G, 1), (G, 1), (F, 1), (E, 1), (D, 1), (C, 1), (C, 1), (D, 1), (E, 1)]
SONGS = {
    'ode': {
        'bpm': 100,
        'notes': _A + [(E, 1.5), (D, .5), (D, 2)] + _A + [(D, 1.5), (C, .5), (C, 2)]
        + [(D, 1), (D, 1), (E, 1), (C, 1), (D, 1), (E, .5), (F, .5), (E, 1), (C, 1),
           (D, 1), (E, .5), (F, .5), (E, 1), (D, 1), (C, 1), (D, 1), (G3, 2)]
        + _A + [(D, 1.5), (C, .5), (C, 2)],
        # Begleitung je Takt (4 Schläge): Grundton + Akkord
        'chords': ['C', 'G', 'C', 'G', 'C', 'G', 'C', 'GC', 'G', 'G', 'G', 'CG', 'C', 'G', 'C', 'GC'],
    },
}
CHORDS = {'C': (48, [60, 64, 67]), 'G': (43, [59, 62, 67]), 'F': (41, [60, 65, 69]), 'A': (45, [60, 64, 69])}
RAINBOW = [(1.0, 0.12, 0.1), (1.0, 0.45, 0.05), (1.0, 0.85, 0.1), (0.25, 0.9, 0.2), (0.1, 0.8, 0.95), (0.2, 0.35, 1.0), (0.7, 0.25, 1.0)]


def events(shot):
    """-> (Liste der Aufschläge, Gesamtdauer). Aufschlag: t, midi, x, y, Farbe, Länge (s)."""
    song = SONGS[shot.get('song', 'ode')]; beat = 60 / song['bpm']; intro = shot.get('intro', 1.6)
    pitches = sorted({m for m, _ in song['notes'] if m}); span = shot.get('span', 0.72)
    xs = {m: (-span + 2 * span * i / max(1, len(pitches) - 1)) for i, m in enumerate(pitches)}
    cols = {m: RAINBOW[i % len(RAINBOW)] for i, m in enumerate(pitches)}
    ev, b = [], 0.0
    for m, L in song['notes']:
        if m:
            y = 0.48 * math.sin(2 * math.pi * b / 16) + 0.12 * math.sin(2 * math.pi * b / 3.0)
            ev.append({'t': intro + b * beat, 'midi': m, 'x': xs[m], 'y': y, 'col': cols[m], 'len': L * beat, 'beat': b})
        b += L
    total = intro + b * beat + shot.get('outro', 3.4)
    return ev, total, beat, intro
