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
# Beethoven „Für Elise“ (gemeinfrei), A-Teil zweimal. 1 Schlag = Sechzehntel.
_E5, _Ds5, _B4, _D5, _C5, _A4, _C4, _E4, _Gs4 = 76, 75, 71, 74, 72, 69, 60, 64, 68
_EL = ([(_E5, 1), (_Ds5, 1)]
       + [(_E5, 1), (_Ds5, 1), (_E5, 1), (_B4, 1), (_D5, 1), (_C5, 1)]
       + [(_A4, 2), (None, 1), (_C4, 1), (_E4, 1), (_A4, 1)]
       + [(_B4, 2), (None, 1), (_E4, 1), (_Gs4, 1), (_B4, 1)]
       + [(_C5, 2), (None, 1), (_E4, 1), (_E5, 1), (_Ds5, 1)]
       + [(_E5, 1), (_Ds5, 1), (_E5, 1), (_B4, 1), (_D5, 1), (_C5, 1)]
       + [(_A4, 2), (None, 1), (_C4, 1), (_E4, 1), (_A4, 1)]
       + [(_B4, 2), (None, 1), (_E4, 1), (_C5, 1), (_B4, 1)])
SONGS['elise'] = {'intro_chord': [45, 52, 60, 64], 'end_chord': [45, 52, 57, 60, 64], 'bpm': 190, 'notes': _EL + [(_A4, 4)] + _EL + [(_A4, 6)], 'bar': 6, 'chord_offset': 2,
                  'chords': ['-', 'Am', 'E', 'Am', '-', 'Am', 'E', 'Am', '-', 'Am', 'E', 'Am', '-', 'Am', 'E', 'Am']}
CHORDS = {'-': None, 'Am': (45, [57, 60, 64]), 'E': (40, [56, 59, 64]), 'C': (48, [60, 64, 67]), 'G': (43, [59, 62, 67]), 'F': (41, [60, 65, 69]), 'A': (45, [60, 64, 69])}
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


TAIL = (0.42, 0.22)   # Nachhüpfer am Phrasenende (Dauer je Sprung, s)
MELT = 0.3


def balls(shot):
    """Je Phrase eine Kugel: fällt auf die erste Note und springt dann von Ton zu Ton (jeder Aufschlag = Ton),
    am Phrasenende zwei kleine Nachhüpfer, dann schmilzt sie in die Fläche.
    -> (Kugeln, Wellen-Ereignisse, Gesamtdauer). Welle: t, x, y, Farbe, Stärke, Farbfleck ja/nein, MIDI."""
    ev, total, beat, intro = events(shot)
    pb = SONGS[shot.get('song', 'ode')].get('phrase', 16)
    groups = {}
    for e in ev:
        groups.setdefault(int(e['beat'] // pb), []).append(e)
    out, waves = [], []
    for k in sorted(groups):
        g = groups[k]; t = g[-1]['t']; tail = []
        for i, d in enumerate(TAIL):
            t += d; tail.append(t)
            waves.append({'t': t, 'x': g[-1]['x'], 'y': g[-1]['y'], 'col': g[-1]['col'], 'amp': 0.35 - 0.12 * i, 'paint': False, 'midi': g[-1]['midi']})
        waves.append({'t': t + MELT, 'x': g[-1]['x'], 'y': g[-1]['y'], 'col': g[-1]['col'], 'amp': 0.5, 'paint': False, 'midi': None})
        out.append({'notes': g, 'tail': tail, 'end': t + MELT})
        for e in g:
            waves.append({'t': e['t'], 'x': e['x'], 'y': e['y'], 'col': e['col'], 'amp': 1.0, 'paint': True, 'midi': e['midi']})
    return out, sorted(waves, key=lambda w: w['t']), total
