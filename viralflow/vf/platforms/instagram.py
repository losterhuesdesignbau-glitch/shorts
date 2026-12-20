"""Instagram Reels über die offizielle Instagram API (Instagram-Login, Content Publishing).

Ablauf: Container anlegen (REELS, resumable) -> Datei zu rupload.facebook.com -> Status FINISHED abwarten -> media_publish.
Voraussetzung: Instagram-Profi-Konto (Business oder Creator) und Berechtigung instagram_business_content_publish.
"""
import os
import time

from .base import PublishError, http, err_text

GRAPH = os.environ.get('IG_GRAPH_BASE', 'https://graph.instagram.com')
RUPLOAD = os.environ.get('IG_UPLOAD_BASE', 'https://rupload.facebook.com')
POLL_S = float(os.environ.get('IG_POLL_SECONDS', '10'))


def publish(path, size, tok, meta, settings, pub_id, attempt):
    token, ig_id, ver = tok['access_token'], tok['account_id'], tok.get('graph_version', 'v24.0')
    g = f"{tok.get('graph_base') or GRAPH}/{ver}"

    lim = http('GET', f'{g}/{ig_id}/content_publishing_limit', params={'fields': 'quota_usage,config', 'access_token': token})
    if lim.status_code == 200:
        d = (lim.json().get('data') or [{}])[0]
        total = (d.get('config') or {}).get('quota_total')
        if total and d.get('quota_usage', 0) >= total:
            raise PublishError('Instagram-Tageslimit für API-Posts erreicht')

    base = {'media_type': 'REELS', 'caption': meta['instagram']['caption'][:2200], 'share_to_feed': 'true', 'access_token': token}
    if meta.get('_reel_ai'):
        if not (g == 'https://graph.facebook.com/v27.0' and lim.status_code == 200 and total):
            raise PublishError('Reel: quota or AI disclosure unsupported', retryable=False)
        base['is_ai_generated'] = 'true'
    if meta.get('_cover_url'):
        base['cover_url'] = meta['_cover_url']
    elif meta.get('_thumb_ms') is not None:
        base['thumb_offset'] = str(int(meta['_thumb_ms']))
    if meta.get('_media_url'):
        # Instagram holt das Video selbst über den signierten Orchestrator-Link
        r = http('POST', f'{g}/{ig_id}/media', data=dict(base, video_url=meta['_media_url']))
        if r.status_code != 200:
            raise PublishError(f'Instagram Container: {err_text(r)}', retryable=r.status_code not in (400, 401, 403))
        cid = r.json()['id']
    else:
        r = http('POST', f'{g}/{ig_id}/media', data=dict(base, upload_type='resumable'))
        if r.status_code != 200:
            raise PublishError(f'Instagram Container: {err_text(r)}', retryable=r.status_code not in (400, 401, 403))
        cid = r.json()['id']
        with open(path, 'rb') as f:
            data = f.read()
        r = http('POST', f'{RUPLOAD}/ig-api-upload/{ver}/{cid}', data=data, timeout=600,
                 headers={'authorization': f'OAuth {token}', 'offset': '0', 'file_size': str(size)})
        if r.status_code != 200:
            raise PublishError(f'Instagram Upload: {err_text(r)}')

    deadline = time.time() + 15 * 60
    while True:
        s = http('GET', f'{g}/{cid}', params={'fields': 'status_code,status', 'access_token': token})
        code = s.json().get('status_code') if s.status_code == 200 else None
        if code == 'FINISHED':
            break
        if code in ('ERROR', 'EXPIRED'):
            raise PublishError(f'Instagram-Verarbeitung: {s.json().get("status", code)}', retryable=code == 'EXPIRED')
        if time.time() > deadline:
            raise PublishError('Instagram-Verarbeitung dauert zu lange (>15 min)')
        time.sleep(POLL_S)

    r = http('POST', f'{g}/{ig_id}/media_publish', data={'creation_id': cid, 'access_token': token}, retries=0 if meta.get('_reel_ai') else 1)
    if r.status_code != 200:
        raise PublishError(f'Instagram Veröffentlichen: {err_text(r)}', retryable=False)
    mid = r.json()['id']
    if meta.get('_reel_ai'):
        return {'remote_id': mid}
    url = None
    p = http('GET', f'{g}/{mid}', params={'fields': 'permalink', 'access_token': token})
    if p.status_code == 200:
        url = p.json().get('permalink')
    return {'remote_id': mid, 'remote_url': url, 'privacy': 'public'}


def publish_story(path, tok):
    """Instagram-Story mit dem „NEW VIDEO“-Clip (Lukas 03.12.). Resumable-Upload der lokalen Datei.
    Hinweis Meta: Stories über die API gehen nur mit Business-Konto."""
    token, ig_id, ver = tok['access_token'], tok['account_id'], tok.get('graph_version', 'v24.0')
    g = f"{tok.get('graph_base') or GRAPH}/{ver}"
    size = os.path.getsize(path)
    r = http('POST', f'{g}/{ig_id}/media', data={'media_type': 'STORIES', 'upload_type': 'resumable', 'access_token': token})
    if r.status_code != 200:
        raise PublishError(f'Instagram-Story Container: {err_text(r)}', retryable=False)
    cid = r.json()['id']
    with open(path, 'rb') as f:
        data = f.read()
    r = http('POST', f'{RUPLOAD}/ig-api-upload/{ver}/{cid}', data=data, timeout=300,
             headers={'authorization': f'OAuth {token}', 'offset': '0', 'file_size': str(size)})
    if r.status_code != 200:
        raise PublishError(f'Instagram-Story Upload: {err_text(r)}')
    deadline = time.time() + 8 * 60
    while True:
        s = http('GET', f'{g}/{cid}', params={'fields': 'status_code,status', 'access_token': token})
        code = s.json().get('status_code') if s.status_code == 200 else None
        if code == 'FINISHED':
            break
        if code in ('ERROR', 'EXPIRED') or time.time() > deadline:
            raise PublishError(f'Instagram-Story Verarbeitung: {code or "Zeitüberschreitung"}')
        time.sleep(POLL_S)
    r = http('POST', f'{g}/{ig_id}/media_publish', data={'creation_id': cid, 'access_token': token}, retries=1)
    if r.status_code != 200:
        raise PublishError(f'Instagram-Story Veröffentlichen: {err_text(r)}', retryable=False)
    return r.json()['id']
