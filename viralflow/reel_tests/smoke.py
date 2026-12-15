"""Run from viralflow with PYTHONPATH=. python reel_tests/smoke.py DELIVERY.mp4"""
import json
import sys
import os
import tempfile
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import requests
from playwright.sync_api import sync_playwright, expect
from vf import reel
from vf.reel_browser import submit
from vf.client import Orchestrator, OrchestratorError
from vf.storage import Storage

def test(bucket,proc):
    base='http://127.0.0.1:'+proc.stdout.readline().strip()
    def control(op):
        proc.stdin.write(op+'\n')
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())
    clip=Path(sys.argv[1]).resolve()
    manifest=clip.with_suffix('.json')
    info=json.loads(manifest.read_text())
    api=Orchestrator(base,'local-test-hmac')
    api.s.trust_env=False
    os.environ['VF_STORAGE']='local:'+bucket
    storage=Storage()
    def execute(task):
        return reel.run(task['id'],task['mode'],task['nonce'],api,storage,polls=1)
    def reject_replay(task):
        try:
            execute(task)
        except OrchestratorError as exc:
            assert exc.status==409
        else: raise AssertionError('replayed job accepted')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),args=['--disable-background-networking'])
        page=browser.new_page(viewport={'width':1130,'height':1100})
        page.set_default_timeout(12000)
        page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base+'/') else route.abort())
        page.on('pageerror',lambda exc: print('JS',exc))
        page.goto(base+'/#reels')
        assert page.request.get(base+'/api/reels').status==401
        assert page.request.post(base+'/api/engine/reels/ri-'+info['source']+'/begin',data={}).status==401
        page.fill('#pw','local-test')
        page.click('#loginBtn')
        page.wait_for_selector('#importReel')
        assert page.evaluate("async()=> (await fetch('/api/reels',{method:'POST'})).status")==403
        session=requests.Session()
        session.trust_env=False
        session.post(base+'/api/login',json={'password':'local-test'}).raise_for_status()
        # HTTP loopback only: do not relax the Worker cookie in the deployed code.
        for cookie in session.cookies: cookie.secure=False
        assert session.post(base+'/api/reels',headers={'origin':'https://invalid.invalid','x-vf':'1'},json={}).status_code==403
        print('PASS dashboard login, session, origin, CSRF, signed runner guard')
        assert submit(page,clip,manifest,'private')=='private'
        def state(name):
            try: page.wait_for_selector('#reelDetail[data-state="'+name+'"]',timeout=90000)
            except Exception:
                print('UI',page.locator('#reelMsg').inner_text(),page.locator('#reelDetail').get_attribute('data-state'))
                raise
        def view():
            return session.get(base+'/api/reels/ri-'+info['source']).json()
        def click(action):page.click('[data-action="'+action+'"]')
        def reload(name):
            page.click('#reloadReel')
            state(name)
        state('private')
        r=view()
        assert r['sha']==info['sha'] and r['results']==[] and 'storage_key' not in r and 'nonce' not in r
        assert '#Shorts' in r['metadata']['youtube']['title'] and '#aigenerated' in r['metadata']['tiktok']['title']
        page.click('#importReel')
        expect(page.locator('#reelMsg')).to_have_text('Bereits vorhanden',timeout=90000)
        assert control('pop') is None and control('count')==[0,0,0,1,0]
        print('PASS private quarantine, metadata, duplicate import, 0 dispatches',r['size'],r['sha'])
        endpoint=base+'/api/reels/'+r['id']+'/approve'
        headers={'origin':base,'x-vf':'1'}
        body={'id':r['id'],'sha':r['sha'],'updated':r['updated'],'intent':'PUBLIC_ALL_THREE'}
        assert session.post(endpoint,headers=headers,json=body).status_code==409
        click('check')
        state('checking')
        check=control('pop')
        assert check['mode']=='check'
        calls=[]
        def mock_target(api,p,*,reading=False):return {'id':p+'01','name':'Demo '+p},{}
        def mock_post(p,*args):
            calls.append(p)
            if p=='tiktok':return {'remote_id':'buffer:01','status':'scheduled'}
            return {'remote_id':'media01'}
        def mock_receipt(p,*args):
            return {'youtube':('nonpublic',None),'tiktok':('queued',None),'instagram':('sent','https://www.instagram.com/reel/demo/')}[p]
        with patch.object(reel,'target',mock_target),patch.object(reel,'post',mock_post),patch.object(reel,'receipt',mock_receipt):
            execute(check)
            reject_replay(check)
            reload('ready')
            assert not calls
            r=view()
            body.update(updated=r['updated'],targets=r['targets'])
            assert session.post(endpoint,headers=headers,json=dict(body,targets={})).status_code==409
            control('pause')
            assert session.post(endpoint,headers=headers,json=body).status_code==409
            control('resume')
            assert control('pop') is None
            print('PASS full media decode, SHA, no publish before approval, stale account, pause, replay guards')
            page.once('dialog',lambda d:d.accept())
            click('approve')
            state('scheduled')
            assert session.post(endpoint,headers=headers,json=body).status_code==409
            assert control('pop') is None
            click('cancel')
            state('private')
            assert control('count')==[0,0,0,1,0]
            print('PASS single reservation, duplicate approval rejection, cancellation')
            # Exercise the optional operator command against the same fake services.
            page.reload()
            def service():
                for _ in range(600):
                    job=control('pop')
                    if job:
                        assert job['mode']=='check'
                        return execute(job)
                    time.sleep(.2)
                raise AssertionError('Mock check was not dispatched')
            pinned={p:p+'01' for p in reel.PLATFORMS}
            with ThreadPoolExecutor(1) as pool:
                proof=pool.submit(service)
                assert submit(page,clip,manifest,'public',pinned)=='scheduled'
                assert proof.result()['ok']
            assert not calls
            print('PASS pinned operator flow, simulated approval, no upload before slot')
            assert control('count')==[0,0,0,1,3]
            if '--now' in sys.argv:
                r=view()
                now=endpoint.rsplit('/',1)[0]+'/now'
                expedite=dict(body,updated=r['updated'],slot=r['slot'],intent='SEND_APPROVED_NOW')
                assert session.post(now,headers=headers,json=dict(expedite,targets={})).status_code==409
                control('pause')
                assert session.post(now,headers=headers,json=expedite).status_code==409
                control('resume')
                assert control('pop') is None
                page.once('dialog',lambda d:d.accept())
                click('now')
                state('immediate')
                assert view()['slot'] is None
                assert session.post(now,headers=headers,json=expedite).status_code==409
                print('PASS immediate release, old slot released, duplicate and paused requests rejected')
            control('due')
            send=control('pop')
            assert send['mode']=='send' and control('pop') is None
            execute(send)
            reject_replay(send)
            reload('result')
            assert [x['state'] for x in view()['results']]==['sent','queued','nonpublic']
            click('sync')
            state('syncing')
            sync=control('pop')
            assert sync['mode']=='sync'
            execute(sync)
            reload('result')
            assert sorted(calls)==['instagram','tiktok','youtube'] and control('count')==[0,0,0,1,3]
            assert control('pop') is None
            print('PASS concurrent cron, per-target claims, no retry, private/queued/sent, read-only reconciliation')
            page.reload()
            page.click('[data-reel]')
            state('result')
            assert page.locator('#reelDetail a').count()==1
            print('PASS receipt survives dashboard reload, legacy videos/publications/episodes untouched')
        browser.close()

if __name__=='__main__':
    def guard(event,args):
        if event in ('socket.getaddrinfo','socket.connect','socket.sendto'):
            host=args[0] if event=='socket.getaddrinfo' else args[1][0]
            if host!='127.0.0.1':
                raise AssertionError('Loopback only')
    sys.addaudithook(guard)
    with tempfile.TemporaryDirectory() as root:
        proc=subprocess.Popen(['node','reel_tests/mock.mjs',root],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:test(root,proc)
        finally:
            proc.terminate()
            proc.wait()
