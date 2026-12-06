"""AFTER DARK -> VIRALFLOW (Engine 2): fertiges MP4 nach R2, beim Orchestrator registrieren, nur gewählte Plattformen.

python engine/afterdark/publish.py <case.json> <video.mp4> --platforms tiktok --when sofort|HH:MM|nein
Läuft nur in GitHub Actions (Secrets). Texte kommen aus dem "meta"-Block der Falldatei (title, description, hashtags,
language, question, keywords, tiktok.caption). Uploads macht weiterhin Engine 2 (vf-publish), nicht dieses Skript.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'viralflow'))
from vf.client import Orchestrator, OrchestratorError  # noqa: E402
from vf.storage import Storage  # noqa: E402
from vf.validate import check, sha256_file  # noqa: E402

ALL = ('youtube', 'instagram', 'tiktok')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('case'); ap.add_argument('video')
    ap.add_argument('--platforms', default='tiktok')
    ap.add_argument('--when', default='sofort', help='sofort | HH:MM | nein (nur registrieren-Test: nichts tun)')
    a = ap.parse_args()
    case = json.loads(Path(a.case).read_text(encoding='utf-8')); mp4 = Path(a.video)
    want = [p.strip() for p in a.platforms.split(',') if p.strip() in ALL]
    if not want: sys.exit('keine gültige Plattform')
    info, warns = check(mp4)
    print('Prüfung:', json.dumps({k: info[k] for k in ('duration', 'size') if k in info}), warns, flush=True)
    if a.when == 'nein':
        print('when=nein -> nichts veröffentlicht'); return
    sha = sha256_file(mp4)
    vid = f"afterdark-{case['case_id'].replace('_', '-')}-{sha[:8]}"
    now = dt.datetime.now(dt.timezone.utc)
    key = f'videos/{now:%Y/%m}/{vid}.mp4'
    Storage().upload(mp4, key); print('R2:', key, flush=True)
    meta = dict(case.get('meta') or {})
    api = Orchestrator()
    resp = api.video_ready({
        'event': 'VIDEO_READY', 'video_id': vid, 'idempotency_key': vid, 'storage_key': key,
        'filename': f"{case.get('case_no', case['case_id']).replace(' ', '_')}.mp4", 'duration': round(info['duration'], 2),
        'size_bytes': info['size'], 'sha256': sha, 'produced_at': now.isoformat(),
        'script': ' '.join(s.get('say', '') for s in case.get('shots', [])).strip() or (case.get('meta') or {}).get('description', ''),
        'meta': {k: meta[k] for k in ('title', 'description', 'hashtags', 'language', 'keywords', 'question', 'tiktok') if k in meta},
    })
    print('Orchestrator:', json.dumps(resp, ensure_ascii=False), flush=True)
    if a.when != 'sofort':   # fester Termin zuerst (reschedule weckt auch abgebrochene Einträge), danach den Rest abbrechen
        r = api.call('POST', f'/api/engine/videos/{vid}/reschedule', {'at': a.when, 'reason': 'AFTER DARK Termin'})
        print('Termin:', r.get('scheduled_local'), flush=True)
    for p in ALL:
        if p in want: continue
        try:
            api.call('POST', f'/api/engine/publications/{vid}:{p}/cancel', {'reason': f'AFTER DARK: nur {", ".join(want)}'})
            print(f'{p}: ausgelassen', flush=True)
        except OrchestratorError as e:
            print(f'{p}: nicht abgebrochen ({e.message})', flush=True)
    if a.when == 'sofort':
        for p in want:
            api.call('POST', f'/api/engine/publications/{vid}:{p}/requeue', {}); print(f'{p}: sofort eingereiht', flush=True)
    print(f'VIDEO_ID {vid}', flush=True)


if __name__ == '__main__':
    main()
