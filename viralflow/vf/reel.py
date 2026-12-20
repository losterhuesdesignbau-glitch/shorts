"""Scoped Engine 2 entry point. Every permission comes from an atomic Worker claim."""
import os
from contextlib import closing
from pathlib import Path
import re
import tempfile
import time
from .client import Orchestrator
from .storage import Storage
from .platforms import buffer_tiktok as buffer, youtube, instagram
from .platforms.base import http
from .reel_check import check_delivery, require
from .reel_cover_delivery import fetch_cover, make_tiktok_cover_copy, tiktok_covered_url

PLATFORMS = ('instagram','tiktok','youtube')
LINKS = {
    'instagram':r'https://(?:www\.)?instagram\.com/(?:reel|p)/[\w-]+/?',
    'tiktok':r'https://(?:www\.)?tiktok\.com/@[\w.]+/video/\d+/?',
    'youtube':r'https://youtube\.com/shorts/[\w-]+',
}


def get(url, tok, **params):
    r = http('GET',url,headers={'Authorization':'Bearer '+tok['access_token']},
             params=params,retries=1,timeout=30,allow_redirects=False)
    require(r.status_code == 200)
    return r.json()


def target(api, platform, *, reading=False):
    if platform == 'tiktok':
        require(buffer.enabled())
        return buffer.reel_channel('tiktok'), {}
    tok = api.token(platform)
    account = str(tok['account_id'])
    if platform == 'youtube':
        channels = get(youtube.API+'/youtube/v3/channels',tok,part='id,snippet',mine='true')['items']
        require(len(channels) == 1 and channels[0]['id']==account)
        name = channels[0]['snippet']['title']
        return {'id':account,'name':name},tok
    # Native AI claim is documented on the Facebook Graph IGUser edge.
    # The Instagram Login hostname is a different product. Require a matching
    # already-connected Buffer channel there instead of guessing parameters.
    native = tok.get('graph_base')=='https://graph.facebook.com'
    if native:
        tok = dict(tok,graph_version='v27.0')
    base = (tok.get('graph_base') or instagram.GRAPH)+'/'+tok['graph_version']
    require(base.split('/')[2] in ('graph.facebook.com','graph.instagram.com') and base.startswith('https://'))
    profile = get(base+('/'+account if native else '/me'),tok,fields='id,username' if native else 'user_id,username')
    require(str(profile.get('user_id') or profile['id'])==account)
    if not reading:
        quota=get(base+'/'+account+'/content_publishing_limit',tok,fields='quota_usage,config')['data'][0]
        require(int(quota['quota_usage']) < int(quota['config']['quota_total']))
    dest = {'id':account,'name':profile['username']}
    if not native:
        dest['channel']=buffer.reel_channel('instagram',profile['username'])['id']
    return dest,tok


def post(p, job, path, account, token):
    meta = dict(job['metadata'],_reel_ai=True)
    if p=='instagram' and job.get('_cover_url'):
        meta['_cover_url']=job['_cover_url']
    adapter = {'instagram':instagram, 'youtube':youtube, 'tiktok':buffer}[p]
    if p=='youtube' and job.get('_cover_path'):
        meta['_cover_path']=job['_cover_path']
    if p=='tiktok' and job.get('_cover_frame_ms') is not None:
        meta['_cover_frame_ms']=job['_cover_frame_ms']
    if p=='tiktok' or account.get('channel'):
        adapter = buffer
        meta.update(_media_url=job.get('_tiktok_cover_url') if p=='tiktok' and meta.get('_cover_frame_ms') is not None else buffer.media_url(job['id']), _buffer_service=p,
                    _buffer_channel=account.get('channel') or account['id'])
    if p=='instagram' and adapter is instagram and (job.get('hosted_instagram') or token.get('graph_base')=='https://graph.facebook.com'):
        # Meta pulls the checked file from ViralFlow's existing signed media URL.
        # No Buffer request is made for native Instagram.
        meta['_media_url']=buffer.media_url(job['id'])
    return adapter.publish(path,job['size'],token,meta,{'youtube_privacy':'public'},job['id']+':'+p,0)


def receipt(p, remote, account, tok):
    link=None
    if remote.startswith('buffer:'):
        result=buffer.reel_receipt(remote,account.get('channel') or account['id'])
        state={'scheduled':'queued','sending':'queued','sent':'sent','error':'failed',
               'draft':'nonpublic','needs_approval':'nonpublic'}.get(result['status'],'pending')
        if state=='sent':
            link=(result.get('externalLink') or '').split('?')[0]
            if not re.fullmatch(LINKS[p],link):
                link=None
    elif p=='youtube':
        data=get(youtube.API+'/youtube/v3/videos',tok,part='status,snippet',id=remote)['items']
        if not data:
            return 'pending',None
        v=data[0]
        require(v['id']==remote and v['snippet']['channelId']==account['id'])
        status=v['status']
        if status['uploadStatus'] in ('rejected','failed','deleted'):
            return 'failed',None
        if status['privacyStatus']!='public':
            return 'nonpublic',None
        if status['uploadStatus']!='processed':
            return 'pending',None
        state,link='public','https://youtube.com/shorts/'+remote
    else:
        require(p=='instagram')
        data=get(tok['graph_base']+'/'+tok['graph_version']+'/'+remote,tok,fields='id,owner,permalink,media_product_type')
        require(str(data['id'])==remote and str(data['owner']['id'])==account['id'] and data['media_product_type']=='REELS')
        state,link='sent',data['permalink'].split('?')[0]
    require(not link or re.fullmatch(LINKS[p],link))
    return state,link



def safe_delivery_diagnostic(platform, exc):
    """Fixed labels only: never print provider payloads, URLs, credentials or IDs."""
    msg = str(exc)
    if platform == 'instagram':
        for prefix, stage in (
            ('Reel: quota or AI disclosure unsupported','instagram_policy_preflight'),
            ('Instagram Container:','instagram_container'),
            ('Instagram Upload:','instagram_media_upload'),
            ('Instagram-Verarbeitung','instagram_processing'),
            ('Instagram Veröffentlichen:','instagram_submit_unconfirmed'),
        ):
            if msg.startswith(prefix):
                return stage
    if platform == 'tiktok':
        if msg.startswith('Buffer: API-Schlüssel ungültig'):
            return 'buffer_auth_denied'
        if type(exc).__name__ == 'KeyError' and exc.args and exc.args[0] in ('createPost','post','id','status'):
            return 'buffer_create_no_receipt'
        if msg.startswith('Buffer:'):
            return 'buffer_api_unconfirmed'
    if type(exc).__name__ in ('Timeout','ReadTimeout','ConnectTimeout','ConnectionError'):
        return 'transport_unconfirmed'
    return 'provider_unconfirmed'


def fetch_delivery(storage, job, path):
    """One bounded GET keeps R2 full-object checksums paired with the full body."""
    size=job['size']
    require(65536 <= size <= min(job['limit'], 92_000_000))
    if storage.local is not None:
        storage.download(job['key'],path)
        return
    result=storage.s3.get_object(Bucket=storage.bucket, Key=job['key'], ChecksumMode='ENABLED')
    with closing(result['Body']) as stream:
        require(result['ContentLength']==size)
        with path.open('xb') as out:
            for chunk in stream.iter_chunks(chunk_size=1024*1024):
                require(out.tell()+len(chunk)<=size)
                out.write(chunk)
            require(out.tell()==size)


def check_tiktok_absent(job,account):
    require(account['id']=='6aff1019ece6dfde5f1fd57c')
    title=job['metadata']['title'].split(' | ')[0].casefold()
    data,errs=buffer.gql(
        """query($v: PostsInput!) {
          posts(first:100,input:$v) { pageInfo { hasNextPage } edges { node { text } } }
        }""",
        {'v':{'organizationId':'6aff0ee85645fb30e1c35684','filter':{
            'channelIds':[account['id']],'createdAt':{'start':'2026-12-15T21:15:00Z'}}}},retries=0)
    require(not errs and data['posts']['pageInfo']['hasNextPage'] is False)
    require(not any(title in (x['node']['text'] or '').casefold() for x in data['posts']['edges']))


def check_instagram_absent(job,account,tok):
    require(account['id']=='17841432202896108' and not account.get('channel') and tok.get('graph_base')=='https://graph.facebook.com')
    title=job['metadata']['title'].split(' | ')[0].casefold()
    tilt = job['id']=='ri-06165792b3c6d2ebfaea79f6edf6b7f0d52cfee1a67f18da854d046c0fb9956a'
    tilt34 = job['id']=='ri-030934b69376de7fc8361028e1bad8173dbdb5db49b7fb905680ced97a5ce26f'
    if tilt:
        require(title=='tilt room' and job['sha']=='8ca7ac8d347eb864a4fcc091babb21023f9e0e3f3bd1a5d1c8e417baae51a453')
    if tilt34:
        require(title=='tilt room' and job['sha']=='aa75532d0bf23f2f9b33b4637515775feb5864f559e2689e47a95a6c57254e90')
    cutoff='2026-12-19T19:36' if (tilt or tilt34) else '2026-12-15T21:15'
    rows=get('https://graph.facebook.com/v27.0/'+account['id']+'/media',tok,limit=50,fields='caption,timestamp,media_product_type')
    require(isinstance(rows.get('data'),list))
    require(not rows.get('paging',{}).get('next') or any(
        len(x.get('timestamp') or '')>=16 and x['timestamp'][:16]<cutoff for x in rows['data']))
    require(not any(x.get('media_product_type')=='REELS' and title in (x.get('caption') or '').casefold() for x in rows['data']))


def run(rid, mode, nonce, api=None, storage=None, polls=5):
    require(re.fullmatch('ri-[a-f0-9]{64}',rid) and mode in ('send','check','sync') and re.fullmatch('[a-f0-9-]{36}',nonce))
    api=api or Orchestrator()
    def call(op,**fields):
        return api.call('POST','/api/engine/reels/'+rid+'/'+op,dict(fields,nonce=nonce),retries=0 if op in ('begin','claim') else 2)
    job=call('begin',mode=mode)
    problem='file'
    stage='manifest'
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'delivery.mp4'
            if mode!='sync':
                require(job['id']==rid and re.fullmatch('[a-f0-9]{64}',job['sha']) and job['key']=='reels/'+job['sha']+'.mp4')
                stage='storage'
                fetch_delivery(storage or Storage(),job,path)
                stage='validation'
                proof=check_delivery(path,job['sha'],job['size'],job['limit'])
            targets,tokens={},{}
            pending={x['platform']:x['remote'] for x in job['results']
                     if x['remote'] and x['state'] in ('queued','pending','sent')}
            retry=job.get('retry')
            if retry is True: retry='tiktok'
            if retry:
                require(mode=='send' and retry in ('tiktok','instagram'))
                pending={}
            for p in PLATFORMS:
                if retry and p!=retry:
                    continue
                if mode=='sync' and p not in pending:
                    continue
                problem=p
                stage=p
                targets[p],tokens[p]=target(api,p,reading=mode=='sync')
                if mode!='check':
                    require(targets[p]==job['targets'][p])
            problem='policy'
            stage='policy'
            if mode=='check':
                return call('verified',targets=targets,**proof)
            if mode=='send':
                if retry:
                    problem=retry
                    stage='prior_post_check'
                    legacy=job['id']=='ri-db6771525a20c8a143eccaa80b230e7ffae41777952917565131494dac50bd5b'
                    current=(retry=='instagram' and job['id']=='ri-030934b69376de7fc8361028e1bad8173dbdb5db49b7fb905680ced97a5ce26f' and job['sha']=='aa75532d0bf23f2f9b33b4637515775feb5864f559e2689e47a95a6c57254e90' and any(x['platform']=='youtube' and x['state']=='public' and x['remote']=='0Sk5X4soHLo' for x in job['results']))
                    require(legacy or current)
                    require(any(x['platform']==retry and x['state']=='unknown' and not x['remote'] for x in job['results']))
                    if retry=='tiktok':
                        check_tiktok_absent(job,targets[retry])
                    else:
                        check_instagram_absent(job,targets[retry],tokens[retry])
                        job=dict(job, hosted_instagram=True)
                else:
                    require(len(job['results'])==3 and all(x['state']=='reserved' for x in job['results']))
                for p in ((retry,) if retry else PLATFORMS):
                    claim=call('claim',platform=p,target=targets[p]['id'],sha=job['sha'])
                    try:
                        delivery,delivery_path=job,path
                        if p=='instagram' and claim.get('cover_path'):
                            cover_path=claim['cover_path']
                            require(re.fullmatch(r'/c/\d{10}/[a-f0-9]{64}/'+rid+r'/instagram/[a-f0-9]{64}\.jpg',cover_path))
                            require(api.base.startswith('https://') or api.base.startswith('http://127.0.0.1:'))
                            delivery=dict(job,_cover_url=api.base+cover_path)
                        if p in ('youtube','tiktok') and claim.get('cover_path'):
                            cover=fetch_cover(api.base,claim['cover_path'],rid,p,Path(tmp)/(p+'-cover.jpg'))
                            if p=='youtube':
                                delivery=dict(job,_cover_path=cover)
                            else:
                                delivery_path=Path(tmp)/'tiktok-cover.mp4'
                                derived=make_tiktok_cover_copy(path,cover,delivery_path,proof,job['limit'])
                                digest=derived['cover_sha']
                                (storage or Storage()).upload(delivery_path, f'reels/tiktok/{rid}/{digest}.mp4')
                                cover_url=tiktok_covered_url(api.base,api.secret,rid,digest)
                                delivery=dict(job,_cover_frame_ms=derived['offset_ms'],_tiktok_cover_url=cover_url,size=derived['size'])
                        result=post(p,delivery,delivery_path,targets[p],tokens[p])
                        # Only log fixed enumerated outcomes; no provider messages or URLs.
                        if p=='youtube' and delivery.get('_cover_path'):
                            print('YouTube cover:', 'provider-confirmed' if result.get('note')=='Vorschaubild von YouTube bestätigt' else 'not confirmed', flush=True)
                        remote=result['remote_id']
                    except Exception as exc:
                        print('Reel delivery diagnostic:', p, safe_delivery_diagnostic(p,exc), flush=True)
                        call('report',platform=p,state='unknown')
                        continue
                    state='queued' if result.get('status') in ('scheduled','sending') else 'pending'
                    call('report',platform=p,remote=remote,state=state)
                    pending[p]=remote
            problem='receipt'
            for i in range(polls):
                if not pending:
                    break
                if i:
                    time.sleep(15)
                for p,remote in list(pending.items()):
                    try:
                        state,link=receipt(p,remote,targets[p],tokens[p])
                    except Exception:
                        continue
                    call('report',platform=p,state=state,remote=remote,link=link)
                    if state not in ('queued','pending'):
                        pending.pop(p)
            return call('finish')
    except Exception as exc:
        # Public Actions logs must never contain exception text, file IDs or provider responses.
        if mode=='check' or job.get('retry'):
            kind=type(exc).__name__
            safe={'ClientError','IncompleteReadError','FlexibleChecksumError','InvalidVideo',
                  'CalledProcessError','TimeoutExpired','KeyError','ValueError','PublishError',
                  'OrchestratorError','FileNotFoundError','TypeError','ConnectionError'}
            print('Private preflight stopped', stage, kind if kind in safe else 'other',flush=True)
        call('fail',problem=problem)
        raise RuntimeError('Reel blocked') from None


if __name__=='__main__':
    try:
        run(os.environ['REEL_ID'],os.environ['REEL_MODE'],os.environ['REEL_NONCE'])
    except Exception:
        raise SystemExit('Reel stopped. Check the dashboard for the scoped status.') from None

