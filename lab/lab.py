"""CONTENT LAB – Werkzeug für die tägliche Lab-Sitzung.

  python lab/lab.py stats                 vf-stats starten, Log holen, Zahlen (Lebenszeit) aller Lab-Videos speichern -> lab/stats/<zeit>.json
  python lab/lab.py snapshot <tag>        24-h-Zahlen für einen Lab-Tag aus dem neuesten Stats-Abzug eintragen (metrics_24h)
  python lab/lab.py interim <tag>         vorläufiger Zwischenstand (< 24 h) -> metrics_interim (keine Entscheidung, nur Anzeige)
  python lab/lab.py decide <tag>          Gewinner des Tages bestimmen (Summe Aufrufe aller Plattformen; Gleichstand: Interaktionen)
  python lab/lab.py dashboard             lab/dashboard.html + lab/DASHBOARD.md neu erzeugen
  python lab/lab.py setvid <tag> <case> <video_id>   Veröffentlichungs-ID eintragen (aus dem ad-publish-Log)
"""
import datetime as dt
import html
import io
import json
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

LAB = Path(__file__).resolve().parent
REPO = 'losterhuesdesignbau-glitch/shorts'
PLAT = ('tiktok', 'youtube', 'instagram')


def load(name):
    return json.loads((LAB / name).read_text(encoding='utf-8'))


def save(name, d):
    (LAB / name).write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def gh(*a):
    return subprocess.run(['gh', *a], capture_output=True, text=True, check=True).stdout


def run_log(rid):
    """Log eines Actions-Laufs als Text (nur REST: `gh run …` ist in der Cloud-Sitzung gesperrt)."""
    raw = subprocess.run(['gh', 'api', f'repos/{REPO}/actions/runs/{rid}/logs'], capture_output=True, check=True).stdout
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return '\n'.join(z.read(n).decode('utf-8', 'replace') for n in z.namelist() if n.endswith('.txt') and '/' not in n)


def stats():
    """Startet vf-stats, wartet, liest die BERICHT-Zeilen (Aufrufe/Likes/Kommentare/Shares je Plattform+Video)."""
    t0 = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=5)
    gh('api', '-X', 'POST', f'repos/{REPO}/actions/workflows/vf-stats.yml/dispatches', '-f', 'ref=main')
    rid = None
    for _ in range(80):  # max. ~20 min
        time.sleep(15)
        runs = json.loads(gh('api', f'repos/{REPO}/actions/workflows/vf-stats.yml/runs?event=workflow_dispatch&per_page=5'))['workflow_runs']
        runs = [r for r in runs if dt.datetime.fromisoformat(r['created_at'].replace('Z', '+00:00')) >= t0]
        if runs:
            rid = runs[-1]['id']
            if runs[-1]['status'] == 'completed': break
    if not rid: sys.exit('vf-stats-Lauf nicht gefunden')
    log = run_log(rid)
    rows = []
    pat = re.compile(r'BERICHT (\w+) \| (\S+) \| ([^|]*)\| Aufrufe (\d+) \| Likes (\d+)[^|]*\| Kommentare (\d+)[^|]*\| Shares (\d+)')
    for ln in log.splitlines():
        m = pat.search(ln)
        if m:
            p, vid, when, v, l, c, s = m.groups()
            rows.append({'platform': p, 'video_id': vid, 'published': when.strip(), 'views': int(v), 'likes': int(l), 'comments': int(c), 'shares': int(s)})
    # TikTok-Diagnose aus vf.stats (Beschreibung + Dauer), um gleichzeitig gepostete Buffer-Videos sicher zuzuordnen
    tpat = re.compile(r'TIKTOK-DETAIL \| (\d+) \| (\S+) \| (\S*) \| Aufrufe (\d+) \| Likes (\d+) \| Kommentare (\d+) \| Shares (\d+) \| ?(.*)$')
    detail = []
    for ln in log.splitlines():
        m = tpat.search(ln)
        if m:
            rid_, ct, dur, v, l, c, s, desc = m.groups()
            detail.append({'remote_id': rid_, 'created': ct, 'duration': dur, 'views': int(v), 'likes': int(l), 'comments': int(c), 'shares': int(s), 'description': desc.strip()})
    now = dt.datetime.now(dt.timezone.utc)
    out = {'taken_at': now.isoformat(timespec='minutes'), 'run_id': rid, 'rows': rows, 'tiktok_detail': detail}
    (LAB / 'stats').mkdir(exist_ok=True)
    p = LAB / 'stats' / f'{now:%Y-%m-%dT%H%M}.json'; p.write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(f'{len(rows)} Zeilen -> {p}')
    return out


def latest_stats():
    fs = sorted((LAB / 'stats').glob('*.json'))
    return json.loads(fs[-1].read_text()) if fs else None


def _norm(s):
    return ' '.join(re.sub(r'[^\w\s]', ' ', (s or '').lower()).split())


def _tiktok_by_caption(v, detail):
    """TikTok-Zahlen eines Lab-Videos über den Anfang seiner Caption finden (eindeutig oder None)."""
    try:
        meta = json.loads((LAB.parent / v['case']).read_text(encoding='utf-8')).get('meta', {})
    except Exception:
        return None
    keys = {k for k in (_norm((meta.get('tiktok') or {}).get('caption'))[:24], _norm(meta.get('title'))[:24]) if len(k) >= 12}
    hits = [t for t in detail if any(_norm(t['description']).startswith(k) for k in keys)]
    if len(hits) > 1 and v.get('published_at'):  # gleiche Caption bei mehreren Folgen -> nächste Erstellzeit (±2 h)
        pub = dt.datetime.fromisoformat(v['published_at']).timestamp()
        gap = lambda t: abs(dt.datetime.fromisoformat(t['created']).replace(tzinfo=dt.timezone.utc).timestamp() - pub)
        hits = [t for t in sorted(hits, key=gap) if gap(t) < 7200][:1]
    return hits[0] if len(hits) == 1 else None


def snapshot(day, field='metrics_24h'):
    """field=metrics_24h: 24-h-Wert (Entscheidungsgrundlage). field=metrics_interim: vorläufiger Zwischenstand."""
    ex = load('experiments.json'); st = latest_stats(); d = next(x for x in ex['days'] if x['day'] == int(day))
    taken = dt.datetime.fromisoformat(st['taken_at'])
    for v in d['videos']:
        if not v.get('video_id'): continue
        m, n = {}, {}
        for r in st['rows']:
            if r['video_id'] == v['video_id']:
                m[r['platform']] = {k: r[k] for k in ('views', 'likes', 'comments', 'shares')}; n[r['platform']] = n.get(r['platform'], 0) + 1
        t = _tiktok_by_caption(v, st.get('tiktok_detail') or [])
        if t:
            m['tiktok'] = {k: t[k] for k in ('views', 'likes', 'comments', 'shares')}; m['tiktok_remote_id'] = t['remote_id']
        elif n.get('tiktok', 0) > 1:
            m['tiktok'] = 'nicht eindeutig'  # mehrere TikToks derselben Veröffentlichung zugeordnet (gleichzeitige Buffer-Uploads)
        for p in PLAT: m.setdefault(p, 'ausstehend')
        m['taken_at'] = st['taken_at']
        if v.get('published_at'):
            m['age_h'] = round((taken - dt.datetime.fromisoformat(v['published_at'])).total_seconds() / 3600, 1)
        v[field] = m
        tot = sum(m[p]['views'] for p in PLAT if isinstance(m[p], dict))
        v['total_views' if field == 'metrics_24h' else 'interim_total'] = tot
    save('experiments.json', ex); print(json.dumps([(v['format'], v.get('total_views' if field == 'metrics_24h' else 'interim_total'), {p: v[field].get(p) for p in PLAT}) for v in d['videos'] if field in v], ensure_ascii=False))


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
        x = (m or {}).get(p); return f"{x['views']:,}".replace(',', '.') if isinstance(x, dict) else ('?' if x == 'nicht eindeutig' else '–')
    def shown(v):
        """24-h-Zahlen, sonst vorläufiger Zwischenstand (gekennzeichnet)."""
        m = v.get('metrics_24h')
        if any(isinstance((m or {}).get(p), dict) for p in PLAT): return m, v.get('total_views'), '24 h'
        m = v.get('metrics_interim')
        if m: return m, v.get('interim_total'), f"vorläufig, nach {m.get('age_h', '?')} h"
        return None, None, ''
    rows = ''
    for d in reversed(days):
        for v in d['videos']:
            m, tot, lab_ = shown(v)
            lk = sum(m[p]['likes'] for p in PLAT if isinstance((m or {}).get(p), dict)) if m else None
            cm = sum(m[p]['comments'] for p in PLAT if isinstance((m or {}).get(p), dict)) if m else None
            crown = ' 🏆' if d.get('winner') == v['format'] else ''
            rows += (f"<tr><td>Tag {d['day']}<br><small>{d['date']}</small></td><td><b>{html.escape(names.get(v['format'], v['format']))}</b>{crown}<br><small>{html.escape(v['episode'])}</small></td>"
                     f"<td>{cell(m, 'youtube')}</td><td>{cell(m, 'tiktok')}</td><td>{cell(m, 'instagram')}</td><td><b>{'–' if tot is None else f'{tot:,}'.replace(',', '.')}</b><br><small>{lab_}</small></td>"
                     f"<td>{'–' if lk is None else lk}</td><td>{'–' if cm is None else cm}</td></tr>")
    ana = ''.join(f"<h3>Tag {d['day']} ({d['date']})</h3><p>{html.escape(d['analysis']).replace(chr(10), '</p><p>')}</p>" for d in reversed(days) if d.get('analysis'))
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
<h1>Content Lab – Dashboard</h1><p><small>Stand {dt.datetime.now(ZoneInfo("Europe/Berlin")):%d.%m.%Y %H:%M} · Gewinner nach Summe der Aufrufe (24 h nach Veröffentlichung) auf YouTube + TikTok + Instagram</small></p>
<div class="kpis"><div class="k"><small>Aktueller Gewinner</small><div><b>{html.escape(names.get(win, win or 'noch offen'))}</b></div></div>
<div class="k"><small>Aktuelle Kandidaten (Tag {cur['day']}, {cur['date']})</small><ul>{cands}</ul></div></div>
<h2>Videos</h2><table><tr><th>Tag</th><th>Format / Folge</th><th>YouTube</th><th>TikTok</th><th>Instagram</th><th>Gesamt</th><th>Likes</th><th>Komm.</th></tr>{rows}</table>
<h2>Analyse</h2>{ana or '<p><small>noch keine</small></p>'}
<h2>Historische Gewinner</h2><ul>{hist or '<li>noch keiner (erste Auswertung 24 h nach Tag 1)</li>'}</ul>
<h2>Format-Datenbank</h2><table><tr><th>Format</th><th>Status</th><th>Getestet</th><th>Ergebnis</th><th>Erkenntnisse</th></tr>{fmt}</table>
</main></body></html>"""
    (LAB / 'dashboard.html').write_text(page, encoding='utf-8')
    md = ['# Content Lab – Dashboard', '', f'Aktueller Gewinner: **{names.get(win, win or "noch offen")}**', '', '| Tag | Format | YouTube | TikTok | Instagram | Gesamt |', '|---|---|---|---|---|---|']
    for d in reversed(days):
        for v in d['videos']:
            m, tot, lab_ = shown(v)
            md.append(f"| {d['day']} ({d['date']}) | {names.get(v['format'], v['format'])}{' 🏆' if d.get('winner') == v['format'] else ''} | {cell(m, 'youtube')} | {cell(m, 'tiktok')} | {cell(m, 'instagram')} | {'–' if tot is None else tot}{f' ({lab_})' if lab_ else ''} |")
    (LAB / 'DASHBOARD.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    print('dashboard.html + DASHBOARD.md geschrieben')


if __name__ == '__main__':
    cmd = sys.argv[1]
    {'stats': lambda: stats(), 'snapshot': lambda: snapshot(sys.argv[2]), 'interim': lambda: snapshot(sys.argv[2], 'metrics_interim'),
     'decide': lambda: decide(sys.argv[2]),
     'dashboard': dashboard, 'setvid': lambda: setvid(*sys.argv[2:5])}[cmd]()
