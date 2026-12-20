"""YouTube Shorts über die offizielle YouTube Data API v3 (resumable Upload).

Hinweis: Uploads aus nicht geprüften (unverified) API-Projekten bleiben privat, bis das Projekt
Googles Audit bestanden hat. Der tatsächliche Status wird ans Dashboard zurückgemeldet.
"""
import hashlib
import os
import re
import time

from .base import PublishError, http, err_text

API = os.environ.get('YT_API_BASE', 'https://www.googleapis.com')
CHUNK = 8 * 1024 * 1024  # Vielfaches von 256 KiB


def marker(pub_id):
    """Unsichtbarer Erkennungs-Tag gegen Doppel-Uploads nach unklarem Abbruch."""
    return 'vf' + hashlib.sha1(pub_id.encode()).hexdigest()[:10]


def find_existing(token, mark):
    h = {'authorization': f'Bearer {token}'}
    r = http('GET', f'{API}/youtube/v3/channels?part=contentDetails&mine=true', headers=h)
    if r.status_code != 200:
        return None
    uploads = r.json()['items'][0]['contentDetails']['relatedPlaylists']['uploads']
    r = http('GET', f'{API}/youtube/v3/playlistItems?part=contentDetails&maxResults=15&playlistId={uploads}', headers=h)
    if r.status_code != 200:
        return None
    ids = [i['contentDetails']['videoId'] for i in r.json().get('items', [])]
    if not ids:
        return None
    r = http('GET', f'{API}/youtube/v3/videos?part=snippet,status&id={",".join(ids)}', headers=h)
    for v in r.json().get('items', []) if r.status_code == 200 else []:
        if mark in (v['snippet'].get('tags') or []):
            return v
    return None


def _wait_thumbnail_ready(token, video_id, checks=6):
    # Shorts: thumbnails.set can be ignored before processing succeeds.
    # This is bounded and does not retry the video upload itself.
    h = {'authorization': f'Bearer {token}'}
    for i in range(checks):
        if i:
            time.sleep(10)
        r = http('GET', f'{API}/youtube/v3/videos', headers=h,
                 params={'part': 'processingDetails', 'id': video_id},
                 retries=0, timeout=15, allow_redirects=False)
        if r.status_code != 200:
            return False
        rows = r.json().get('items') or []
        if rows and rows[0].get('id') == video_id:
            state = (rows[0].get('processingDetails') or {}).get('processingStatus')
            if state == 'succeeded':
                return True
            if state in ('failed', 'terminated'):
                return False
    return False


def set_thumbnail(token, video_id, meta):
    """Cover failure must not turn a successful video upload into a retry."""
    p = meta.get('_cover_path') or meta.get('_thumb_path')
    if not p:
        return None
    if not re.fullmatch(r'[A-Za-z0-9_-]+', video_id):
        return 'Vorschaubild nicht gesetzt: ungültige Video-ID'
    try:
        with open(p, 'rb') as f:
            data = f.read(2_000_001)
        if len(data) > 2_000_000 or not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
            return 'Vorschaubild nicht gesetzt: ungültiges JPEG'
        if not _wait_thumbnail_ready(token, video_id):
            return 'Vorschaubild nicht gesetzt: Verarbeitung nicht bestätigt'
        r = http('POST', f'{API}/upload/youtube/v3/thumbnails/set',
                 params={'videoId': video_id, 'uploadType': 'media'},
                 headers={'authorization': f'Bearer {token}', 'content-type': 'image/jpeg'},
                 data=data, retries=1, timeout=20, allow_redirects=False)
        if r.status_code in (200, 201) and r.json().get('items'):
            return 'Vorschaubild von YouTube bestätigt'
        return f'Vorschaubild nicht gesetzt: YouTube HTTP {r.status_code}'
    except Exception:
        # Never leak the signed URL, disk path or provider details.
        return 'Vorschaubild nicht gesetzt: Antwort nicht bestätigt'


def publish(path, size, tok, meta, settings, pub_id, attempt):
    token = tok['access_token']
    md = meta['youtube']
    mark = marker(pub_id)
    if attempt > 0:
        prev = find_existing(token, mark)
        if prev:
            return {'remote_id': prev['id'], 'remote_url': f'https://youtube.com/shorts/{prev["id"]}',
                    'privacy': prev['status']['privacyStatus'], 'note': 'Bereits hochgeladen (Duplikat verhindert)'}
    body = {
        'snippet': {
            'title': md['title'][:100], 'description': md['description'][:5000],
            'tags': (md.get('tags') or [])[:30] + [mark], 'categoryId': str(md.get('categoryId') or settings.get('youtube_category') or '24'),
            'defaultLanguage': md.get('defaultLanguage'), 'defaultAudioLanguage': md.get('defaultLanguage'),
        },
        'status': {'privacyStatus': settings.get('youtube_privacy', 'public'), 'selfDeclaredMadeForKids': False, 'embeddable': True},
    }
    if meta.get('_reel_ai'):
        body['status']['containsSyntheticMedia'] = True
    h = {'authorization': f'Bearer {token}', 'content-type': 'application/json; charset=UTF-8',
         'x-upload-content-length': str(size), 'x-upload-content-type': 'video/mp4'}
    r = http('POST', f'{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status', headers=h, json=body)
    if r.status_code != 200 or 'location' not in r.headers:
        txt = err_text(r)
        fatal = r.status_code in (400, 401, 403) and 'quota' not in txt.lower()
        raise PublishError(f'YouTube Upload-Start: {txt}', retryable=not fatal)
    loc = r.headers['location']

    offset = 0
    resumes = 0
    with open(path, 'rb') as f:
        while True:
            f.seek(offset)
            chunk = f.read(CHUNK)
            end = offset + len(chunk) - 1
            r = http('PUT', loc, headers={'content-length': str(len(chunk)), 'content-range': f'bytes {offset}-{end}/{size}'}, data=chunk, retries=2)
            if r.status_code in (200, 201):
                v = r.json(); note = set_thumbnail(token, v['id'], meta)
                return {'remote_id': v['id'], 'remote_url': f'https://youtube.com/shorts/{v["id"]}',
                        'privacy': v.get('status', {}).get('privacyStatus'), **({'note': note} if note else {})}
            if r.status_code == 308:
                rng = r.headers.get('range')
                offset = int(rng.split('-')[1]) + 1 if rng else 0
                continue
            # Unterbrochen -> Stand abfragen und fortsetzen
            resumes += 1
            if resumes > 5:
                raise PublishError(f'YouTube Upload abgebrochen: {err_text(r)}')
            q = http('PUT', loc, headers={'content-length': '0', 'content-range': f'bytes */{size}'})
            if q.status_code in (200, 201):
                v = q.json(); note = set_thumbnail(token, v['id'], meta)
                return {'remote_id': v['id'], 'remote_url': f'https://youtube.com/shorts/{v["id"]}', 'privacy': v.get('status', {}).get('privacyStatus'), **({'note': note} if note else {})}
            rng = q.headers.get('range')
            offset = int(rng.split('-')[1]) + 1 if rng else 0
