"""AFTER DARK – Cinematic Director (Regelwerk, läuft vor dem Rendern).

Entscheidet pro Szene anhand ihrer dramaturgischen Absicht ('intent') und der Nachbarszenen:
Kamerabewegung, Stärke, Handkamera, Schärfe (folgen / verlagern / fest), Gegenlicht und Übergang.
Kein Zufall: gleiche Absicht -> gleiche Grundregel; Abwechslung über die Position im Film (keine zwei gleichen Fahrten hintereinander).
Eine Szene kann alles per "camera": {...} in der Falldatei überschreiben.
"""

RULES = {
    # intent        : Bewegung,       Stärke, Handkamera, Schärfe,  Übergang hinein
    'hook':          ('push_in',       0.9,    0.0,        'subject', 'fade'),
    'establish':     ('crane_down',    1.0,    0.0,        'subject', 'dissolve'),
    'surveillance':  ('hold',          0.0,    0.0,        'fixed',   'cut'),
    'arrive':        ('track',         1.0,    0.15,       'subject', 'cut'),
    'detail':        ('push_in',       0.7,    0.0,        'rack',    'dissolve'),
    'suspect':       ('push_in',       0.8,    0.1,        'subject', 'cut'),
    'statement':     ('dolly_right',   0.6,    0.2,        'subject', 'cut'),
    'clue':          ('push_in',       1.0,    0.0,        'rack',    'cut'),
    'tension':       ('orbit_left',    0.8,    0.55,       'subject', 'cut'),
    'reveal':        ('push_in',       1.2,    0.25,       'subject', 'cut'),
    'question':      ('pull_out',      0.8,    0.0,        'fixed',   'dissolve'),
}
ALT = {'push_in': 'dolly_left', 'dolly_right': 'dolly_left', 'dolly_left': 'dolly_right', 'orbit_left': 'orbit_right',
       'crane_down': 'crane_up', 'pull_out': 'hold'}


def plan(case):
    out, prev_move = [], None
    for i, s in enumerate(case['shots']):
        move, k, hh, focus, trans = RULES.get(s.get('intent', 'statement'), RULES['statement'])
        if move == prev_move and move in ALT:      # nie zweimal dieselbe Fahrt hintereinander
            move = ALT[move]
        p = {'move': move, 'strength': k, 'handheld': hh, 'focus': focus, 'trans': trans if i else 'fade'}
        p.update(s.get('camera', {}))
        out.append(p); prev_move = p['move']
    return out


def for_shot(case, sid):
    for s, p in zip(case['shots'], plan(case)):
        if s['shot'] == sid:
            return p
    return {'move': 'hold', 'strength': 0, 'handheld': 0, 'focus': 'fixed', 'trans': 'cut'}


def coverage(n, fps=30, first=False, every=1.9):
    """Schnittfolge innerhalb einer Szene (Lukas 04.12.: „ganz viele Kamera-Wechsel“): alle ~1,6–2,4 s eine neue Einstellung.
    Rückgabe: Liste (Anteil_start, Anteil_ende, Art). Art: 'base' (Grundeinstellung), 'close' (näher, längere Brennweite),
    'side' (seitlich versetzt, anderer Winkel), 'tight' (sehr nah). Der Hook (first) beginnt mit einem schnellen, engen Bild."""
    dur = n / fps
    k = max(1, min(6, round(dur / every)))
    order = (['tight', 'base', 'close', 'side', 'close', 'base'] if first else ['base', 'close', 'side', 'tight', 'base', 'close'])[:k]
    cuts = [i / k for i in range(k + 1)]
    return [(cuts[i], cuts[i + 1], order[i]) for i in range(k)]


VARIANT = {   # Kamera-Variante relativ zur Grundeinstellung: Anteil des Wegs zum Ziel, seitlicher Versatz (m), Brennweiten-Faktor, Bewegung
    'base':  (0.0, 0.0, 1.0, None),
    'close': (0.42, 0.0, 1.45, 'push_in'),
    'side':  (0.25, 0.55, 1.15, 'dolly_left'),
    'tight': (0.6, -0.15, 1.8, 'push_in'),
}
