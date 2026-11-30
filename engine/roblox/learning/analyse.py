"""Engine 2.0 – Analysebericht je Video (Lukas 30.11.: „echtes, persistentes, überprüfbares Lernen“).

  python learning/analyse.py video.mp4 episode.json [--log render.log] [--json]

Misst am fertigen MP4 und am Skript, getrennt nach Bereichen:
  grafik       Schärfe, Kontrast, Helligkeit, Farbigkeit, Detail (Kanten-Dichte)
  kamera       Kamera-Mix, Shot-Längen, Wechsel, Gesichter in den ersten 3 Shots
  story        Wörter/s, Hook-Länge, Twist/Frage vorhanden, Sets/Abwechslung
  audio        Lautheit (LUFS), Spitzenpegel, Stille-Lücken
  produktion   Länge (exakt 61 s?), Renderzeit pro Frame, Regie-Korrekturen, BILD≠TEXT
Jeder Bereich bekommt 0–100 Punkte (feste, nachvollziehbare Formeln unten).
Ausgabe: eine Zeile „LEARN_JSON {...}“ (wird vom Morgenlauf aus dem Render-Log ins Archiv übernommen).
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tools import qa as QA  # noqa: E402

VERSION = 1  # Formel-Version: ändert sich eine Formel, steigt die Nummer (alte Berichte bleiben vergleichbar)


def cam_kind(c):
    if isinstance(c, dict): return c.get('type', 'free')
    return str(c or 'auto').split(':')[0]


def series_of(ep):
    s = ((ep.get('viral') or {}).get('series') or '').upper()
    return re.sub(r'\s*#\s*\d+.*$', '', s).strip() or 'OHNE SERIE'


def edge_density(path):
    """Detail-Maß: Anteil Pixel mit deutlicher Kante (mehr Textur/Struktur = höher)."""
    try:
        f = QA.frames(path, every=2.0)
        gx = np.abs(np.diff(f, axis=2))[:, :-1, :]; gy = np.abs(np.diff(f, axis=1))[:, :, :-1]
        g = np.sqrt(gx ** 2 + gy ** 2)
        return round(float((g > 0.04).mean()), 4)
    except Exception:
        return None


def parse_log(text):
    r = {}
    m = re.search(r'Rendern fertig in (\d+)s', text); r['render_s'] = int(m.group(1)) if m else None
    m = re.search(r'Regie: (\d+) Korrekturen, (\d+) Hinweise, (\d+) Fehler', text)
    if m: r.update(regie_korr=int(m.group(1)), regie_hinw=int(m.group(2)), regie_fehler=int(m.group(3)))
    r['bild_text'] = len(re.findall(r'BILD≠TEXT', text))
    r['randfiguren'] = len(re.findall(r'nur \d+% im Bild', text))
    m = re.search(r'Mii-Town-Intro: Kategorie (\w+) – „(.+?)“', text)
    if m: r['kategorie'], r['intro'] = m.group(1), m.group(2)
    return r


def structure(ep):
    shots = [s for s in ep.get('shots', []) if not s.get('intro')]
    cams = [cam_kind(s.get('cam')) for s in shots]
    words = sum(len(re.findall(r"[A-Za-z0-9']+", s.get('say', ''))) for s in shots)
    sets = [s.get('set') for s in shots if s.get('set')]
    first3 = cams[:3]
    hook = re.findall(r"[A-Za-z0-9']+", shots[0].get('say', '')) if shots else []
    return {
        'serie': series_of(ep), 'titel': (ep.get('meta') or {}).get('title') or ep.get('title'),
        'shots': len(shots), 'woerter': words,
        'cam_mix': {k: cams.count(k) for k in sorted(set(cams))},
        'cam_wechsel': round(sum(1 for a, b in zip(cams, cams[1:]) if a != b) / max(1, len(cams) - 1), 2),
        'gesicht_erste3': sum(1 for c in first3 if c in ('face', 'close', 'medium', 'group')),
        'sets': sorted(set(sets)), 'set_anzahl': len(set(sets)),
        'hook_woerter': len(hook), 'frage_am_ende': bool(shots and '?' in shots[-1].get('say', '')),
        'pops': sum(len(s.get('pops') or []) for s in shots), 'fx': sum(len(s.get('fx') or []) for s in shots),
        'props': sorted({p.get('type') for s in shots for p in (s.get('props') or []) if isinstance(p, dict)}),
        'engine': ep.get('engine') or 'v1', 'stimme': (ep.get('tts') or {}).get('voice'),
    }


def clamp(x, a=0, b=100): return max(a, min(b, x))


def scores(q, st, lg, dur, exact):
    """Feste Formeln (VERSION 1). Zielwerte aus den bisher besten Videos (Stand 30.11.)."""
    g = q
    grafik = clamp(30 * min(1, (g.get('sharpness') or 0) / 60) + 25 * min(1, (g.get('contrast') or 0) / 0.2)
                   + 25 * min(1, (g.get('colorfulness') or 0) / 60) + 20 * min(1, (st.get('_edge') or 0) / 0.12))
    avg_shot = dur / max(1, st['shots'])
    kamera = clamp(35 * min(1, len(st['cam_mix']) / 4) + 25 * st['cam_wechsel'] + 25 * (st['gesicht_erste3'] / 3)
                   + 15 * (1 - min(1, abs(avg_shot - 2.6) / 2.6)))
    wps = st['woerter'] / max(1, dur)
    story = clamp(30 * (1 - min(1, abs(wps - 2.4) / 2.4)) + 20 * (1 if st['hook_woerter'] <= 8 else 0.4) + 20 * st['frage_am_ende']
                  + 15 * min(1, st['set_anzahl'] / 3) + 15 * min(1, (st['pops'] + st['fx']) / 12))
    I = g.get('lufs'); P = g.get('peak')
    audio = clamp(60 * (1 - min(1, abs((I if I is not None else -30) + 15) / 6)) + 25 * (1 if (P is not None and P <= -1.0) else 0.3)
                  + 15 * (1 if not g.get('silences') else 0.3))
    rpf = (lg.get('render_s') or 0) / max(1, dur * 30)
    produktion = clamp(40 * (1 if (exact and abs(dur - exact) < 0.05) or (not exact and dur >= 40) else 0.2)
                       + 20 * (1 if not lg.get('bild_text') else 0) + 20 * (1 - min(1, (lg.get('randfiguren') or 0) / 4))
                       + 20 * (1 - min(1, max(0, rpf - 0.8) / 1.5) if rpf else 0.5))
    s = {'grafik': round(grafik), 'kamera': round(kamera), 'story': round(story), 'audio': round(audio), 'produktion': round(produktion)}
    s['gesamt'] = round(sum(s.values()) / len(s))
    return s


def analyse(video, episode, log_text='', exact=None):
    ep = json.loads(Path(episode).read_text(encoding='utf-8')) if not isinstance(episode, dict) else episode
    q = QA.run(video, min_dur=0, log=lambda *a: None)
    info = q['info']
    st = structure(ep); st['_edge'] = edge_density(video)
    lg = parse_log(log_text or '')
    dur = float(info.get('dur') or 0)
    if exact is None and str(ep.get('engine') or '').lower() == 'v2': exact = 61.0
    sc = scores({**info, 'silences': [w for w in q['warnings'] if 'Stille' in w]}, st, lg, dur, exact)
    st['detail'] = st.pop('_edge')
    return {'v': VERSION, 'name': Path(str(video)).stem, 'dauer': round(dur, 2), 'exakt': exact,
            'grafik': {k: info.get(k) for k in ('sharpness', 'contrast', 'luma', 'colorfulness')} | {'detail': st['detail']},
            'audio': {'lufs': info.get('lufs'), 'peak': info.get('peak'), 'warnungen': [w for w in q['warnings'] if 'LUFS' in w or 'Stille' in w or 'Pegel' in w]},
            'struktur': st, 'log': lg, 'punkte': sc, 'qa_fehler': q['errors'], 'qa_warnungen': q['warnings']}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('episode'); ap.add_argument('--log'); ap.add_argument('--exact', type=float)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    r = analyse(a.video, a.episode, Path(a.log).read_text(encoding='utf-8', errors='ignore') if a.log else '', a.exact)
    print('LEARN_JSON ' + json.dumps(r, ensure_ascii=False, separators=(',', ':')), flush=True)
    if not a.json:
        p = r['punkte']
        print(f"Analyse {r['name']}: gesamt {p['gesamt']} · Grafik {p['grafik']} · Kamera {p['kamera']} · Story {p['story']} · Audio {p['audio']} · Produktion {p['produktion']}")


if __name__ == '__main__':
    main()
