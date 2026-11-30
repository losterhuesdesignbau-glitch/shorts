"""Engine 2.0 – Lern-Archiv füllen (läuft im Morgenlauf, braucht `gh`).

  python learning/archiv.py import      # LEARN_JSON-Zeilen aus allen neuen Render-Läufen -> learning/archiv.jsonl
  python learning/archiv.py stats       # Aufrufe/Likes je Video (Statistik-Job) -> learning/performance.json
  python learning/archiv.py zeigen      # kurze Übersicht

Alles landet als Dateien im Repo (persistent, versioniert, nachprüfbar).
"""
import datetime as dt
import io
import json
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCH = HERE / 'archiv.jsonl'
PERF = HERE / 'performance.json'
STATE = HERE / 'state.json'
REPO = 'repos/losterhuesdesignbau-glitch/shorts'


def gh(*args, raw=False):
    r = subprocess.run(['gh', 'api', *args], capture_output=True, check=True)
    return r.stdout if raw else json.loads(r.stdout or b'null')


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {'runs': []}


def load_archive():
    rows = {}
    if ARCH.exists():
        for line in ARCH.read_text(encoding='utf-8').splitlines():
            if line.strip():
                r = json.loads(line); rows[r.get('video_id') or r['name']] = r
    return rows


def save_archive(rows):
    ARCH.write_text(''.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n'
                            for r in sorted(rows.values(), key=lambda r: r.get('zeit', ''))), encoding='utf-8')


def run_logs(run_id):
    z = zipfile.ZipFile(io.BytesIO(gh(f'{REPO}/actions/runs/{run_id}/logs', raw=True)))
    return '\n'.join(z.read(n).decode('utf-8', 'ignore') for n in z.namelist() if n.endswith('.txt'))


def cmd_import(days=10):
    st = load_state(); done = set(st['runs']); rows = load_archive(); n = 0
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime('%Y-%m-%d')
    runs = gh(f'{REPO}/actions/workflows/vf-render.yml/runs?per_page=60&status=completed&created=>={since}')['workflow_runs']
    for run in runs:
        if run['id'] in done or run.get('conclusion') != 'success': continue
        try:
            text = run_logs(run['id'])
        except Exception as e:
            print('Log nicht lesbar', run['id'], e); continue
        for m in re.finditer(r'LEARN_JSON (\{.*\})', text):
            try: r = json.loads(m.group(1))
            except Exception: continue
            r['zeit'] = run['created_at']; r['run'] = run['id']
            rows[r.get('video_id') or r['name']] = r; n += 1
        st['runs'].append(run['id'])
    st['runs'] = st['runs'][-500:]
    save_archive(rows); STATE.write_text(json.dumps(st))
    print(f'Archiv: {n} neue Analyseberichte, gesamt {len(rows)}')


def cmd_stats(wait=True):
    """Statistik-Job starten und die BERICHT-Zeilen (Aufrufe je Plattform) übernehmen."""
    gh('-X', 'POST', f'{REPO}/actions/workflows/vf-stats.yml/dispatches', '-f', 'ref=main')
    time.sleep(30)
    rid = gh(f'{REPO}/actions/workflows/vf-stats.yml/runs?per_page=1')['workflow_runs'][0]['id']
    for _ in range(40):
        if gh(f'{REPO}/actions/runs/{rid}')['status'] == 'completed': break
        time.sleep(15)
    text = run_logs(rid)
    perf = {}
    for m in re.finditer(r'BERICHT (\w+) \| (\S+) \| (\S*)\s*\| Aufrufe (\d+) \| Likes (\d+).*?Kommentare (\d+).*?Shares (\d+)', text):
        plat, vid, when, v, l, c, s = m.groups()
        if not re.search(r'-[0-9a-f]{8}$', vid): continue   # TikTok-Videos ohne Zuordnung überspringen
        d = perf.setdefault(vid, {'veroeffentlicht': when})
        if plat in d and d[plat]['aufrufe'] >= int(v): continue   # doppelte Zuordnung (TikTok): höchsten Stand behalten
        d[plat] = {'aufrufe': int(v), 'likes': int(l), 'kommentare': int(c), 'shares': int(s)}
        if when and when < d.get('veroeffentlicht', '9'): d['veroeffentlicht'] = when
    acc = {m.group(1): int(m.group(2)) for m in re.finditer(r'KONTO (\w+): Follower (\d+)', text)}
    PERF.write_text(json.dumps({'stand': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'follower': acc, 'videos': perf}, ensure_ascii=False, indent=1))
    print(f'Performance: {len(perf)} Videos, Follower {acc}')


def cmd_backfill():
    """Ältere Folgen (vor dem Lern-System): Skript-Struktur aus episodes/done nachtragen (ohne Bildmessung),
    damit Struktur <-> Aufrufe sofort ausgewertet werden kann."""
    sys.path.insert(0, str(HERE.parent))
    from learning import analyse as LA
    rows = load_archive(); perf = json.loads(PERF.read_text())['videos'] if PERF.exists() else {}
    done = HERE.parent.parent.parent / 'episodes' / 'done'; n = 0
    for f in sorted(done.glob('*.json')):
        slug = re.sub(r'[^a-z0-9]+', '-', f.stem.lower()).strip('-')
        vid = next((k for k in perf if re.fullmatch(re.escape(slug) + r'-[0-9a-f]{8}', k)), None)
        if not vid or vid in rows: continue
        try: ep = json.loads(f.read_text(encoding='utf-8'))
        except Exception: continue
        st = LA.structure(ep)
        rows[vid] = {'v': LA.VERSION, 'name': f.stem, 'video_id': vid, 'datei': f.stem, 'nachgetragen': True,
                     'zeit': perf[vid].get('veroeffentlicht', ''), 'struktur': st, 'punkte': {}}
        n += 1
    save_archive(rows); print(f'Nachgetragen: {n} ältere Folgen (nur Struktur), gesamt {len(rows)}')


def cmd_zeigen():
    rows = load_archive()
    for r in list(rows.values())[-15:]:
        p = r.get('punkte', {})
        print(f"{r.get('zeit', '')[:10]} {r.get('video_id') or r['name']:<40} gesamt {p.get('gesamt')} G{p.get('grafik')} K{p.get('kamera')} S{p.get('story')} A{p.get('audio')} P{p.get('produktion')}")


if __name__ == '__main__':
    c = sys.argv[1] if len(sys.argv) > 1 else 'zeigen'
    {'import': cmd_import, 'stats': cmd_stats, 'backfill': cmd_backfill, 'zeigen': cmd_zeigen}[c]()
