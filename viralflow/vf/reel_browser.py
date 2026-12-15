"""Browser handoff. No cookies, API credentials or media URLs leave the browser."""
import json
import os
import re
from urllib.parse import urlsplit


def origin(address):
    u=urlsplit(address)
    if (u.scheme!='https' or not u.hostname or u.username or u.password or
            u.query or u.fragment or u.path not in ('','/') or '\\' in address):
        raise ValueError('Expected the trusted HTTPS dashboard origin only')
    return 'https://'+u.netloc


def submit(page, clip, manifest, mode, accounts=None):
    """Use the same form as a signed-in operator. Also exercised by loopback tests."""
    from playwright.sync_api import expect
    if mode not in ('private','check','public'):
        raise ValueError('Unsupported mode')
    if mode=='public' and (not accounts or set(accounts)!= {'instagram','tiktok','youtube'}):
        raise ValueError('Public mode requires the three approved account IDs')
    data=json.loads(manifest.read_text())
    rid='ri-'+data['source']
    page.locator('#importReel').wait_for(timeout=300000)
    if clip.stat().st_size>int(page.locator('#importReel').get_attribute('data-limit')):
        raise ValueError('Use the configured delivery limit')
    page.set_input_files('#rf',clip)
    page.set_input_files('#rj',manifest)
    page.click('#importReel')
    detail=page.locator('#reelDetail')
    expect(detail).to_have_attribute('data-id',rid,timeout=300000)
    expect(detail).to_have_attribute('data-sha',data['sha'])
    state=detail.get_attribute('data-state')
    if mode=='private':
        return state
    if state in ('private','ready','blocked') and detail.locator('[data-action="check"]').count():
        before=detail.get_attribute('data-updated')
        with page.expect_response(lambda r:r.url.endswith('/'+rid+'/check'),timeout=30000) as response:
            detail.locator('[data-action="check"]').click()
        if not response.value.ok:
            raise RuntimeError('Check failed. See dashboard.')
        expect(detail).not_to_have_attribute('data-updated',before,timeout=30000)
        expect(detail).to_have_attribute('data-state',re.compile('^(ready|blocked)$'),timeout=2700000)
        state=detail.get_attribute('data-state')
    if mode=='public' and state=='ready':
        snapshot=json.loads(detail.get_attribute('data-targets'))
        if {p:t['id'] for p,t in snapshot.items()}!=accounts:
            raise RuntimeError('Target mismatch. No approval.')
        def confirm(dialog):
            if (dialog.type=='confirm' and dialog.message.startswith('Nur dieses Reel öffentlich einplanen?\n')
                    and all('('+v+')' in dialog.message for v in accounts.values())):
                dialog.accept()
            else:
                dialog.dismiss()
        page.once('dialog',confirm)
        detail.locator('[data-action="approve"]').click()
        expect(detail).to_have_attribute('data-state','scheduled',timeout=30000)
        return 'scheduled'
    return state


def handoff(address,clip,manifest,mode,accounts=None):
    from playwright.sync_api import sync_playwright
    base=origin(address)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=False,executable_path=os.getenv('CHROMIUM') or None)
        page=browser.new_page()
        page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(base+'/') else route.abort())
        page.goto(base+'/#reels')
        if origin(page.url.split('#')[0])!=base:
            raise RuntimeError('Unexpected dashboard origin')
        state=submit(page,clip,manifest,mode,accounts)
        print('Reel status',state,flush=True)
        if state in ('scheduled','starting','sending','checking','validating','syncing','reading'):
            # Dashboard refreshes this exact film every 20 seconds. Closing is safe.
            page.locator('#reelDetail:is([data-state="result"],[data-state="blocked"],[data-state="private"],[data-state="ready"])').wait_for(timeout=0)
        print(page.locator('#reelDetail').inner_text(),flush=True)
        browser.close()
