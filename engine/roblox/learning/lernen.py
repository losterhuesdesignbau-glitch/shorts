"""Engine 2.0 – aus Archiv + Aufrufen lernen (Morgenlauf, nach archiv.py import/stats).

  python learning/lernen.py            # schreibt learning/erkenntnisse.json + learning/ERKENNTNISSE.md

Was gelernt wird (alles nachrechenbar, Formeln hier im Code):
  1. Leistungs-Index je Video: Aufrufe je Plattform geteilt durch den Median dieser Plattform (nur Videos ≥ 2 Tage alt),
     gemittelt über die Plattformen.  1.0 = normal, 2.0 = doppelt so gut.
  2. Merkmale -> Index: Serie, Stimme, Intro-Satz, Kamera-Schwerpunkt, Shot-Anzahl, Wörter/s, Sets, Requisiten-Vielfalt.
     Ein Merkmal zählt erst als „belastbar“ ab 3 Videos je Ausprägung.
  3. A/B-Tests (z. B. Stimme Fenrir vs. Puck): Gewinner steht fest, wenn je Variante ≥ 4 Videos und Vorsprung ≥ 15 %.
  4. Qualitäts-Trend je Bereich (Grafik/Kamera/Story/Audio/Produktion) pro Woche aus den Analyseberichten.
  5. Regeln für das nächste Video: Intro-Satz-Gewichte, zuletzt benutzte Sets je Serie (Wiederholungen vermeiden),
     Zielwerte (Shots, Wörter/s, Pops) aus dem besten Viertel.
studio.py liest erkenntnisse.json (nur Engine v2) und wendet die Regeln an.
"""
import datetime as dt
import json
import statistics as S
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'erkenntnisse.json'
MD = HERE / 'ERKENNTNISSE.md'
AB = HERE / 'ab_tests.json'
MIN_N, MIN_AGE_D = 3, 2.0


def load():
    rows = [json.loads(l) for l in (HERE / 'archiv.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()] if (HERE / 'archiv.jsonl').exists() else []
    perf = json.loads((HERE / 'performance.json').read_text())['videos'] if (HERE / 'performance.json').exists() else {}
    ab = json.loads(AB.read_text()) if AB.exists() else {}
    return rows, perf, ab


def age_days(when):
    try: t = dt.datetime.fromisoformat(when.replace('Z', '')).replace(tzinfo=dt.timezone.utc)
    except Exception: return 0
    return (dt.datetime.now(dt.timezone.utc) - t).total_seconds() / 86400


def perf_index(perf):
    meds = {}
    for plat in ('youtube', 'instagram', 'tiktok'):
        v = [d[plat]['aufrufe'] for d in perf.values() if plat in d and age_days(d.get('veroeffentlicht', '')) >= MIN_AGE_D]
        meds[plat] = S.median(v) if len(v) >= 5 else None
    idx = {}
    for vid, d in perf.items():
        if age_days(d.get('veroeffentlicht', '')) < MIN_AGE_D: continue
        ks = [d[p]['aufrufe'] / meds[p] for p in meds if meds[p] and p in d and meds[p] > 0]
        if ks: idx[vid] = round(sum(ks) / len(ks), 3)
    return idx, meds


def features(r):
    st = r.get('struktur') or {}
    cm = st.get('cam_mix') or {}
    top = max(cm, key=cm.get) if cm else None
    sh = st.get('shots') or 0
    f = {'serie': st.get('serie'), 'stimme': st.get('stimme'), 'intro': (r.get('log') or {}).get('intro'),
         'kamera_schwerpunkt': top, 'shots': '≤16' if sh <= 16 else ('17-22' if sh <= 22 else '23+'),
         'sets': str(min(3, st.get('set_anzahl') or 0)) + ('+' if (st.get('set_anzahl') or 0) >= 3 else ''),
         'engine': st.get('engine') or 'v1'}
    return {k: v for k, v in f.items() if v}


def group(rows, idx):
    g = defaultdict(lambda: defaultdict(list))
    for r in rows:
        vid = r.get('video_id')
        if vid not in idx: continue
        for k, v in features(r).items(): g[k][v].append(idx[vid])
    out = {}
    for k, vals in g.items():
        out[k] = {v: {'n': len(x), 'index': round(S.mean(x), 2), 'belastbar': len(x) >= MIN_N} for v, x in vals.items()}
    return out


def ab_eval(ab, rows, idx):
    res = {}
    for name, t in ab.items():
        stand = {}
        for var in t['varianten']:
            xs = [idx[r['video_id']] for r in rows if r.get('video_id') in idx and (r.get('struktur') or {}).get(t['merkmal']) == var]
            stand[var] = {'n': len(xs), 'index': round(S.mean(xs), 2) if xs else None}
        ok = all(s['n'] >= 4 for s in stand.values())
        best = max(stand, key=lambda v: stand[v]['index'] or 0)
        others = [stand[v]['index'] or 0 for v in stand if v != best]
        lead = (stand[best]['index'] or 0) / max(1e-6, max(others)) - 1 if others else 0
        res[name] = {'merkmal': t['merkmal'], 'varianten': t['varianten'], 'stand': stand,
                     'gewinner': best if ok and lead >= 0.15 else None, 'vorsprung': round(lead, 2)}
    return res


def trend(rows):
    w = defaultdict(lambda: defaultdict(list))
    for r in rows:
        p = r.get('punkte') or {}
        if not p: continue
        wk = (r.get('zeit') or '')[:10]
        try: wk = dt.date.fromisoformat(wk).strftime('%G-W%V')
        except Exception: continue
        for k, v in p.items(): w[wk][k].append(v)
    return {wk: {k: round(S.mean(v)) for k, v in d.items()} for wk, d in sorted(w.items())}


def targets(rows, idx):
    scored = [(idx[r['video_id']], r) for r in rows if r.get('video_id') in idx]
    if len(scored) < 8: return {}
    scored.sort(key=lambda x: -x[0]); top = [r for _, r in scored[:max(3, len(scored) // 4)]]
    st = [r['struktur'] for r in top]
    return {'shots': round(S.median([s['shots'] for s in st])), 'woerter': round(S.median([s['woerter'] for s in st])),
            'pops': round(S.median([s.get('pops', 0) for s in st])), 'set_anzahl': round(S.median([s.get('set_anzahl', 1) for s in st]), 1),
            'aus_videos': [r['video_id'] for r in top]}


def recent_sets(rows):
    by = defaultdict(list)
    for r in sorted(rows, key=lambda r: r.get('zeit', '')):
        st = r.get('struktur') or {}
        by[st.get('serie')].append(st.get('sets') or [])
    return {k: sorted({s for v in lst[-3:] for s in v}) for k, lst in by.items() if k}


def main():
    rows, perf, ab = load()
    idx, meds = perf_index(perf)
    g = group(rows, idx)
    intro_w = {}
    for v, d in (g.get('intro') or {}).items():
        if d['belastbar']: intro_w[v] = d['index']
    res = {'stand': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'videos_archiv': len(rows), 'videos_mit_aufrufen': len(idx),
           'median_aufrufe': meds, 'merkmale': g, 'ab_tests': ab_eval(ab, rows, idx), 'trend': trend(rows),
           'regeln': {'intro_gewichte': intro_w, 'sets_zuletzt': recent_sets(rows), 'ziele': targets(rows, idx)}}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    L = [f"# Erkenntnisse Engine 2.0 (Stand {res['stand']})", '',
         f"Archiv: {len(rows)} Videos · mit Aufrufen (≥ {MIN_AGE_D:.0f} Tage alt): {len(idx)} · Median-Aufrufe {meds}", '',
         'Index 1.0 = normales Video, 2.0 = doppelt so viele Aufrufe. * = belastbar (≥ 3 Videos).', '']
    for k, vals in g.items():
        L.append(f'## {k}')
        for v, d in sorted(vals.items(), key=lambda x: -x[1]['index']):
            L.append(f"- {v}: Index {d['index']} (n={d['n']}){' *' if d['belastbar'] else ''}")
        L.append('')
    L.append('## A/B-Tests')
    for n, t in res['ab_tests'].items():
        L.append(f"- {n}: " + ', '.join(f"{v} → {s['index']} (n={s['n']})" for v, s in t['stand'].items()) + f" · Gewinner: {t['gewinner'] or 'noch offen'}")
    L += ['', '## Qualitäts-Trend (Punkte je Woche)'] + [f'- {wk}: {d}' for wk, d in res['trend'].items()]
    L += ['', '## Regeln fürs nächste Video', f"- Ziele aus dem besten Viertel: {res['regeln']['ziele'] or 'noch zu wenig Daten'}",
          f"- Zuletzt benutzte Sets je Serie (vermeiden): {res['regeln']['sets_zuletzt']}"]
    MD.write_text('\n'.join(L) + '\n', encoding='utf-8')
    print(f"Gelernt: {len(idx)} Videos bewertet, {sum(1 for k in g for v in g[k].values() if v['belastbar'])} belastbare Merkmale -> {OUT.name}, {MD.name}")


if __name__ == '__main__':
    main()
