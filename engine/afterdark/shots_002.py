"""AFTER DARK – CASE 002 „The Empty Platform“ (Bahnsteig 4, Kontrollraum).

python3 shots_002.py <shot_id|all> <out_dir> [pct] [spp] [--case …] [--range a-b]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scene as S  # noqa: E402
from shots import run  # noqa: E402

Z = 1.0   # Bahnsteighöhe


def _nora(n, a, b):
    r = S.human('nora', (a[0], a[1], Z), look='silhouette', hat=False, coat=True, head_down=0.05)
    S.walk(r, a, b, 1, n, stride=0.62, z=Z)
    return r


def p01(n=1):   # Hook: Frau geht den leeren Bahnsteig hinunter in den Nebel
    mm = S.M(); S.station(mm, flicker_off=(3,))
    _nora(n, (1.5, 3.2), (1.25, 9.5))
    S.camera((2.2, -2.2, 2.0), (1.2, 18, 1.6), lens=28, fstop=4.0, focus=(1.4, 6, 1.6))


def p02(n=1):   # Überwachungskamera: sie läuft durchs Bild (Uhr im Bild)
    mm = S.M(); S.station(mm)
    _nora(n, (1.7, 3.4), (1.35, 8.6))
    S.camera((2.3, 2.6, 3.55), (1.3, 11.0, 1.9), lens=17, fstop=None)


def p03(n=1):   # Elias kommt den Bahnsteig entlang
    mm = S.M(); S.station(mm, flicker_off=(2,))
    r = S.human('elias', (2.2, 11, Z), face_deg=180)
    S.walk(r, (2.25, 11.5), (2.1, 6.2), 1, max(2, int(n * 0.85)), z=Z, settle=n - int(n * 0.85))
    S.camera((2.5, 0.8, 1.75), (2.1, 9, 1.95), lens=35, fstop=2.4, focus=(2.1, 6.5, 1.8))


def p04():   # Bahnhofsuhr 11:58
    mm = S.M(); S.station(mm)
    S.camera((1.35, 7.3, 2.85), (1.8, 9.0, 3.25), lens=55, fstop=2.0)


def p05(n=1):   # Leon Berger hinter dem Fenster des Kontrollraums (Monitorlicht im Rücken)
    mm = S.M(); S.control_room(mm)
    r = S.human('leon', (-1.0, 1.0, 0), face_deg=0, look='silhouette', hat=False, coat=False, head_down=0.0)
    S.breathe(r, 1, n, 30); S.look(r, int(n * 0.3), int(n * 0.7), 0, 4, -25, 0)
    S.light('AREA', (-1.0, -3, 3), 30, (0.4, 0.5, 0.8), rot=(50, 0, 0), size=3, name='rain_fill')
    S.camera((-0.9, -1.7, 1.62), (-1.0, 1.5, 1.5), lens=32, fstop=2.8)


def p06(n=1):   # Dr. Martin Keller wartet unter der Anzeigetafel
    mm = S.M(); S.station(mm)
    r = S.human('keller', (2.3, 14.8, Z), face_deg=200, look='silhouette', hat=False, coat=True, head_down=0.05)
    S.breathe(r, 1, n, 30); S.look(r, int(n * 0.2), int(n * 0.65), 0, 6, 0, 40)
    S.camera((3.7, 10.6, 1.45), (2.1, 14.6, 2.3), lens=35, fstop=2.8, focus=(2.3, 14.8, 1.8))


def p07(n=1):   # Clara Weiss geht an der Bank vorbei
    mm = S.M(); S.station(mm)
    r = S.human('clara', (3.5, 7.5, Z), look='silhouette', hat=False, coat=True, head_down=0.05)
    S.walk(r, (3.55, 8.4), (3.45, 4.9), 1, max(2, int(n * 0.8)), stride=0.6, z=Z, settle=n - int(n * 0.8))
    S.camera((2.4, 1.0, 1.6), (3.5, 6.0, 1.8), lens=42, fstop=2.4, focus=(3.5, 5.2, 1.8))


def p08():   # Überwachungsbild, leer – die Uhr bewegt sich nicht
    mm = S.M(); S.station(mm)
    S.camera((2.3, 2.6, 3.55), (1.3, 11.0, 1.9), lens=17, fstop=None)


def p09():   # Im Kontrollraum: der Schirm tropft noch
    mm = S.M(); S.control_room(mm)
    S.light('SPOT', (1.2, 3.0, 1.9), 60, (1.0, 0.78, 0.5), rot=(20, 0, -30), size=0.1, spot=45, name='desk_lamp')
    S.light('AREA', (1.9, 2.4, 0.6), 8, (0.5, 0.65, 0.9), rot=(70, 0, 50), size=0.6, name='umb_rim')
    S.camera((1.05, 2.05, 0.7), (1.45, 3.35, 0.38), lens=38, fstop=2.4)


def p10(n=1):   # Elias tritt in die Tür des Kontrollraums
    mm = S.M(); S.control_room(mm)
    r = S.human('elias', (0.9, -1.6, 0), face_deg=180)
    S.walk(r, (0.9, -1.7), (0.9, -0.25), 1, max(2, int(n * 0.55)), stride=0.6, settle=n - int(n * 0.55))
    S.light('AREA', (0.9, -3.0, 2.6), 400, (0.55, 0.7, 1.0), rot=(-60, 0, 0), size=1.5, name='platform_back')
    S.camera((0.3, 3.0, 1.35), (0.9, -0.4, 1.45), lens=32, fstop=2.4)


def p11(n=1):   # Elias an der Bahnsteigkante, Blick ins Dunkel
    mm = S.M(); S.station(mm, fog_density=0.016)
    r = S.human('elias', (1.4, 6.4, Z))
    S.walk(r, (1.5, 6.0), (0.75, 7.0), 1, max(2, int(n * 0.5)), stride=0.6, z=Z, settle=n - int(n * 0.5))
    S.camera((2.7, 3.2, 1.3), (0.6, 12, 2.0), lens=30, fstop=2.4, focus=(0.8, 7.0, 1.8))


def p12():   # Ende: leerer Bahnsteig, ferne Lichter
    mm = S.M(); S.station(mm, flicker_off=(1, 4), fog_density=0.016)
    S.camera((0.6, -3.0, 1.9), (0.8, 25, 1.4), lens=28, fstop=None)


SHOTS = {k: v for k, v in globals().items() if k[:1] == 'p' and k[1:].isdigit()}

if __name__ == '__main__':
    run(SHOTS)
