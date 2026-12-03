"""AFTER DARK – CASE 002 „The Empty Platform“ (Bahnsteig 4, Kontrollraum) – Kino-Fassung.

Jede Szene gibt der Regie (director.py) Ziel, Hauptfigur, Schärfeverlagerung und Gegenlicht zurück;
Kamerafahrt/Schärfe/Licht setzt dann shots.run() nach den Regeln des Directors.
python3 shots_002.py <shot_id|all> <out_dir> [pct] [spp] [--case …] [--range a-b]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scene as S  # noqa: E402
from shots import run  # noqa: E402

Z = 1.0   # Bahnsteighöhe


def _platform(mm, **kw):
    S.station(mm, **kw)
    S.rain3d((-3.6, 14, 0), (2.4, 16, 4.5), 6000)            # Regen über den Gleisen (außerhalb des Dachs)
    S.dust((1.0, 6.0, 3.0), (0.9, 3.0, 0.9), 700, seed=2)      # Staub in den Lichtkegeln der Röhren


def p01(n=1):   # Hook: Frau geht den leeren Bahnsteig hinunter in den Nebel
    mm = S.M(); _platform(mm, flicker_off=(3,))
    r = S.human('nora', (1.5, 3.2, Z), look='silhouette', hat=False, coat=True, head_down=0.05)
    S.walk(r, (1.5, 3.2), (1.2, 10.5), 1, n, stride=0.62, z=Z)
    S.camera((2.25, -2.2, 1.9), (1.3, 14, 1.6), lens=30, fstop=2.8)
    return {'target': (1.3, 14, 1.6), 'subject': r, 'rim': [r]}


def p02(n=1):   # Überwachungskamera: sie läuft durchs Bild (Uhr im Bild)
    mm = S.M(); S.station(mm); S.rain3d((-3.6, 14, 0), (2.4, 16, 4.5), 5000)
    r = S.human('nora', (1.7, 3.6, Z), look='silhouette', hat=False, coat=True, head_down=0.05)
    S.walk(r, (1.7, 3.6), (1.35, 9.4), 1, n, stride=0.62, z=Z)
    S.camera((2.3, 2.6, 3.55), (1.3, 11.0, 1.9), lens=17, fstop=None)
    return {'target': (1.3, 11.0, 1.9)}


def p03(n=1):   # Elias kommt den Bahnsteig entlang (Kamera fährt vor ihm her)
    mm = S.M(); _platform(mm, flicker_off=(2,))
    r = S.human('elias', (2.2, 11, Z), face_deg=180)
    S.walk(r, (2.25, 11.0), (2.1, 7.0), 1, max(2, int(n * 0.9)), z=Z, settle=n - int(n * 0.9))
    S.camera((2.45, 4.6, 1.7), (2.15, 11, 1.85), lens=35, fstop=2.0)
    return {'target': (2.15, 11, 1.85), 'subject': r, 'follow': r, 'rim': [r]}


def p04(n=1):   # Bahnhofsuhr 11:58 – Schärfe wandert von der Tafel zur Uhr
    mm = S.M(); _platform(mm)
    S.camera((1.3, 7.1, 2.85), (1.8, 9.0, 3.25), lens=55, fstop=1.8)
    return {'target': (1.8, 9.0, 3.25), 'rack': ((1.8, 14.0, 3.35), (1.8, 9.0, 3.25))}


def p05(n=1):   # Leon Berger hinter dem Fenster des Kontrollraums (Monitorlicht im Rücken)
    mm = S.M(); S.control_room(mm)
    r = S.human('leon', (-1.0, 1.0, 0), face_deg=0, look='silhouette', hat=False, coat=False, head_down=0.0)
    S.breathe(r, 1, n, 30, head=False); S.look(r, int(n * 0.3), int(n * 0.7), 0, 4, -25, 0)
    S.rain3d((-1.0, -1.2, 0), (2.0, 0.9, 2.5), 2500, seed=7)
    S.light('AREA', (-1.0, -3, 3), 30, (0.4, 0.5, 0.8), rot=(50, 0, 0), size=3, name='rain_fill')
    S.camera((-0.85, -2.3, 1.62), (-1.0, 1.0, 1.6), lens=35, fstop=2.4)
    return {'target': (-1.0, 1.0, 1.6), 'subject': r}


def p06(n=1):   # Dr. Martin Keller wartet unter der Anzeigetafel
    mm = S.M(); _platform(mm)
    r = S.human('keller', (2.3, 14.8, Z), face_deg=200, look='silhouette', hat=False, coat=True, head_down=0.05)
    S.breathe(r, 1, n, 30, head=False); S.look(r, int(n * 0.2), int(n * 0.65), 0, 6, 0, 40)
    S.camera((3.7, 10.6, 1.45), (2.2, 14.7, 2.2), lens=35, fstop=2.2)
    return {'target': (2.2, 14.7, 2.2), 'subject': r, 'rim': [r]}


def p07(n=1):   # Clara Weiss geht an der Bank vorbei
    mm = S.M(); _platform(mm)
    r = S.human('clara', (3.5, 7.5, Z), look='silhouette', hat=False, coat=True, head_down=0.05)
    S.walk(r, (3.55, 8.4), (3.45, 5.2), 1, max(2, int(n * 0.85)), stride=0.6, z=Z, settle=n - int(n * 0.85))
    S.camera((2.4, 1.2, 1.6), (3.5, 6.2, 1.8), lens=42, fstop=2.2)
    return {'target': (3.5, 6.2, 1.8), 'subject': r, 'rim': [r]}


def p08():   # Überwachungsbild, leer – die Uhr bewegt sich nicht (feste Kamera = Standbild)
    mm = S.M(); S.station(mm)
    S.camera((2.3, 2.6, 3.55), (1.3, 11.0, 1.9), lens=17, fstop=None)


def p09(n=1):   # Im Kontrollraum: der Schirm tropft noch – Schärfe vom Tisch zum Schirm
    mm = S.M(); S.control_room(mm)
    S.light('SPOT', (1.2, 3.0, 1.9), 60, (1.0, 0.78, 0.5), rot=(20, 0, -30), size=0.1, spot=45, name='desk_lamp')
    S.light('AREA', (1.9, 2.4, 0.6), 8, (0.5, 0.65, 0.9), rot=(70, 0, 50), size=0.6, name='umb_rim')
    S.dust((1.2, 3.1, 1.2), (0.5, 0.5, 0.6), 250, seed=5)
    S.camera((1.05, 2.05, 0.7), (1.45, 3.35, 0.38), lens=38, fstop=2.0)
    return {'target': (1.45, 3.35, 0.38), 'rack': ((0.2, 3.9, 1.0), (1.45, 3.35, 0.4))}


def p10(n=1):   # Elias tritt in die Tür des Kontrollraums
    mm = S.M(); S.control_room(mm)
    r = S.human('elias', (0.9, -1.6, 0), face_deg=180)
    S.walk(r, (0.9, -1.7), (0.9, -0.25), 1, max(2, int(n * 0.55)), stride=0.6, settle=n - int(n * 0.55))
    S.light('AREA', (0.9, -3.0, 2.6), 400, (0.55, 0.7, 1.0), rot=(-60, 0, 0), size=1.5, name='platform_back')
    S.dust((0.6, 1.0, 1.6), (0.8, 1.0, 0.8), 400, seed=8)
    S.camera((0.3, 3.0, 1.35), (0.9, -0.4, 1.45), lens=32, fstop=2.0)
    return {'target': (0.9, -0.4, 1.45), 'subject': r, 'surface': 'tiles'}


def p11(n=1):   # Elias an der Bahnsteigkante, Blick ins Dunkel
    mm = S.M(); _platform(mm, fog_density=0.016)
    r = S.human('elias', (1.4, 6.4, Z))
    S.walk(r, (1.5, 6.0), (1.3, 7.5), 1, max(2, int(n * 0.5)), stride=0.6, z=Z, settle=n - int(n * 0.5))
    S.camera((2.6, 3.4, 1.35), (0.7, 11, 1.95), lens=32, fstop=2.0)
    return {'target': (0.7, 11, 1.95), 'subject': r, 'rim': [r], 'rim_energy': 90}


def p12(n=1):   # Ende: leerer Bahnsteig, ferne Lichter
    mm = S.M(); _platform(mm, flicker_off=(1, 4), fog_density=0.016)
    S.camera((0.6, -2.4, 1.9), (0.8, 25, 1.4), lens=28, fstop=None)
    return {'target': (0.8, 25, 1.4)}


SHOTS = {k: v for k, v in globals().items() if k[:1] == 'p' and k[1:].isdigit()}

if __name__ == '__main__':
    run(SHOTS)
