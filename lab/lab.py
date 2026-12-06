"""CONTENT LAB – Werkzeug für die tägliche Lab-Sitzung.

  python lab/lab.py stats                 vf-stats starten, Log holen, Zahlen (Lebenszeit) aller Lab-Videos speichern -> lab/stats/<zeit>.json
  python lab/lab.py snapshot <tag>        24-h-Zahlen für einen Lab-Tag aus dem neuesten Stats-Abzug eintragen (metrics_24h)
  python lab/lab.py decide <tag>          Gewinner des Tages bestimmen (Summe Aufrufe aller Plattformen; Gleichstand: Interaktionen)
  python lab/lab.py dashboard             lab/dashboard.html + lab/DASHBOARD.md neu erzeugen
  python lab/lab.py setvid <tag> <case> <video_id>   Veröffentlichungs-ID eintragen (aus dem ad-publish-Log)
"""
import datetime as dt
import html
import json
import re
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent
REPO = 'losterhuesdesignbau-glitch/shorts'
PLAT = ('tiktok', 'youtube', 'instagram')


def load(name):
    return json.loads((LAB / name).read_text(encoding='utf-8'))


def save(name, d):
    (LAB / name).write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def gh(*a):
    return subprocess.run(['gh', *a], capture_output=True, text=True, check=True).stdout


def stats():
    """Startet vf-stats, wartet, liest die BERICHT-Zeilen (Aufrufe/Likes/Kommentare/Shares je Plattform+Video)."""
    gh('api', '-X', 'POST', f'repos/{REPO}/actions/workflows/vf-stats.yml/dispatches', '-f', 'ref=main')
    time.sleep(15)
    rid = json.loads(gh('run', 'list', '-R', REPO, '-w', 'vf-stats.yml', '-L', '1', '--json', 'databaseId'))[0]['databaseId']
    subprocess.run(['gh', 'run', 'watch', str(rid), '-R', REPO, '--exit-status'], capture_output=True)
    log = gh('run', 'view', str(rid), '-R', REPO, '--log')
    rows = []
    pat = re.compile(r'BERICHT (\w+) \| (\S+) \| ([^|]*)\| Aufrufe (\d+) \| Likes (\d+)[^|]*\| Kommentare (\d+)[^|]*\| Shares (\d+)')
    for ln in log.splitlines():
        m = pat.search(ln)
        if m:
            p, vid, when, v, l, c, s = m.groups()
            rows.append({'platform': p, 'video_id': vid, 'published': when.strip(), 'views': int(v), 'likes': int(l), 'comments': int(c), 'shares': int(s)})
    now = dt.datetime.now(dt.timezone.utc)
    out = {'taken_at': now.isoformat(timespec='minutes'), 'run_id': rid, 'rows': rows}
    (LAB / 'stats').mkdir(exist_ok=True)
    p = LAB / 'stats' / f'{now:%Y-%m-%dT%H%M}.json'; p.write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(f'{len(rows)} Zeilen -> {p}')
    return out


def latest_stats():
    fs = sorted((LAB / 'stats').glob('*.json'))
    return json.loads(fs[-1].read_text()) if fs else None


def snapshot(day):
    ex = load('experiments.json'); st = latest_stats(); d = next(x for x in ex['days'] if x['day'] == int(day))
    for v in d['videos']:
        if not v.get('video_id'): continue
        m = {}
        for r in st['rows']:
            if r['video_id'] == v['video_id']: m[r['platform']] = {k: r[k] for k in ('views', 'likes', 'comments', 'shares')}
        for p in PLAT: m.setdefault(p, 'ausstehend')
        m['taken_at'] = st['taken_at']
        v['metrics_24h'] = m
        v['total_views'] = sum(m[p]['views'] for p in PLAT if isinstance(m[p], dict))
    save('experiments.json', ex); print(json.dumps([(v['format'], v.get('total_views')) for v in d['videos']]))


def decide(day):
    ex = load('experiments.json'); d = next(x for x in ex['days'] if x['day'] == int(day))
    def inter(v):
        m = v.get('metrics_24h', {}); return sum(m[p]['likes'] + m[p]['comments'] * 3 + m[p]['shares'] * 5 for p in PLAT if isinstance(m.get(p), dict))
    pending = [v['format'] for v in d['videos'] if any(not isinstance(v.get('metrics_24h', {}).get(p), dict) for p in PLAT)]
    ranked = sorted(d['videos'], key=lambda v: (v.get('total_views') or 0, inter(v)), reverse=True)
    d['winner'] = ranked[0]['format']; d['ranking'] = [[v['format'], v.get('total_views'), inter(v)] for v in ranked]
    if pending: d['pending'] = pending
    save('experiments.json', ex)
    fm = load('formats.json')
    for f in fm['formats']:
        if f['id'] == d['winner']: f['status'] = 'gewinner'
        elif f['id'] in [v['format'] for v in d['videos']]: f['status'] = 'verloren'
    save('formats.json', fm)
    print('Gewinner:', d['winner'], d['ranking'], ('ausstehend: ' + ', '.join(pending)) if pending else '')


def setvid(day, case, vid):
    ex = load('experiments.json'); d = next(x for x in ex['days'] if x['day'] == int(day))
    v = next(v for v in d['videos'] if v['case'] == case); v['video_id'] = vid
    v['published_at'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes')
    save('experiments.json', ex); print('ok')


def dashboard():
    ex = load('experiments.json'); fm = load('formats.json'); names = {f['id']: f['name'] for f in fm['formats']}
    days = ex['days']; cur = days[-1]
    win = next((d['winner'] for d in reversed(days) if d.get('winner')), None)
    def cell(m, p):
        x = (m or {}).get(p); return f"{x['views']:,}".replace(',', '.') if isinstance(x, dict) else '–'
    rows = ''
    for d in reversed(days):
        for v in d['videos']:
            m = v.get('metrics_24h'); tot = v.get('total_views')
            lk = sum(m[p]['likes'] for p in PLAT if isinstance((m or {}).get(p), dict)) if m else None
            cm = sum(m[p]['comments'] for p in PLAT if isinstance((m or {}).get(p), dict)) if m else None
            crown = ' 🏆' if d.get('winner') == v['format'] else ''
            rows += (f"<tr><td>Tag {d['day']}<br><small>{d['date']}</small></td><td><b>{html.escape(names.get(v['format'], v['format']))}</b>{crown}<br><small>{html.escape(v['episode'])}</small></td>"
                     f"<td>{cell(m, 'youtube')}</td><td>{cell(m, 'tiktok')}</td><td>{cell(m, 'instagram')}</td><td><b>{'–' if tot is None else f'{tot:,}'.replace(',', '.')}</b></td>"
                     f"<td>{'–' if lk is None else lk}</td><td>{'–' if cm is None else cm}</td></tr>")
    fmt = ''.join(f"<tr><td><b>{html.escape(f['name'])}</b><br><small>{html.escape(f['description'])}</small></td><td>{f['status']}</td><td>{html.escape(f.get('tested', ''))}</td>"
                  f"<td>{html.escape(f.get('result', ''))}</td><td><small>{html.escape('; '.join(f.get('learnings', [])))}</small></td></tr>" for f in fm['formats'])
    hist = ''.join(f"<li>Tag {d['day']} ({d['date']}): <b>{html.escape(names.get(d['winner'], d['winner']))}</b></li>" for d in days if d.get('winner'))
    cands = ''.join(f"<li>{html.escape(names.get(v['format'], v['format']))} – {html.escape(v['episode'])}</li>" for v in cur['videos'])
    page = f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Content Lab</title><style>
body{{font-family:system-ui,sans-serif;margin:0;background:#0f1115;color:#e8e8ea}} main{{max-width:1000px;margin:auto;padding:20px}}
h1{{font-size:22px}} .kpis{{display:flex;gap:12px;flex-wrap:wrap}} .k{{background:#1a1d24;border-radius:10px;padding:12px 16px;flex:1;min-width:180px}}
.k small{{color:#9aa0aa}} table{{width:100%;border-collapse:collapse;margin:14px 0;font-size:14px}} td,th{{padding:8px;border-bottom:1px solid #262a33;text-align:left;vertical-align:top}}
th{{color:#9aa0aa;font-weight:600}} small{{color:#9aa0aa}}</style></head><body><main>
<h1>Content Lab – Dashboard</h1><p><small>Stand {dt.datetime.now():%d.%m.%Y %H:%M} · Gewinner nach Summe der Aufrufe (24 h nach Veröffentlichung) auf YouTube + TikTok + Instagram</small></p>
<div class="kpis"><div class="k"><small>Aktueller Gewinner</small><div><b>{html.escape(names.get(win, win or 'noch offen'))}</b></div></div>
<div class="k"><small>Aktuelle Kandidaten (Tag {cur['day']}, {cur['date']})</small><ul>{cands}</ul></div></div>
<h2>Videos</h2><table><tr><th>Tag</th><th>Format / Folge</th><th>YouTube</th><th>TikTok</th><th>Instagram</th><th>Gesamt</th><th>Likes</th><th>Komm.</th></tr>{rows}</table>
<h2>Historische Gewinner</h2><ul>{hist or '<li>noch keiner (erste Auswertung 24 h nach Tag 1)</li>'}</ul>
<h2>Format-Datenbank</h2><table><tr><th>Format</th><th>Status</th><th>Getestet</th><th>Ergebnis</th><th>Erkenntnisse</th></tr>{fmt}</table>
</main></body></html>"""
    (LAB / 'dashboard.html').write_text(page, encoding='utf-8')
    md = ['# Content Lab – Dashboard', '', f'Aktueller Gewinner: **{names.get(win, win or "noch offen")}**', '', '| Tag | Format | YouTube | TikTok | Instagram | Gesamt |', '|---|---|---|---|---|---|']
    for d in reversed(days):
        for v in d['videos']:
            m = v.get('metrics_24h')
            md.append(f"| {d['day']} ({d['date']}) | {names.get(v['format'], v['format'])}{' 🏆' if d.get('winner') == v['format'] else ''} | {cell(m, 'youtube')} | {cell(m, 'tiktok')} | {cell(m, 'instagram')} | {v.get('total_views') or '–'} |")
    (LAB / 'DASHBOARD.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    print('dashboard.html + DASHBOARD.md geschrieben')


if __name__ == '__main__':
    cmd = sys.argv[1]
    {'stats': lambda: stats(), 'snapshot': lambda: snapshot(sys.argv[2]), 'decide': lambda: decide(sys.argv[2]),
     'dashboard': dashboard, 'setvid': lambda: setvid(*sys.argv[2:5])}[cmd]()
