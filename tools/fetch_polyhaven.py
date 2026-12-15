"""Poly-Haven-Assets (CC0) für den Hyperrealismus-Modus von KINETIC laden: Modelle (.blend inkl. Texturen), HDRIs, PBR-Texturen.
  python tools/fetch_polyhaven.py <ziel> model:nettle_plant hdri:forest_slope tex:forest_leaves_02 ...
Auflösung per Zusatz, z. B. model:fern_02@2k (Standard: Modelle 2k, HDRI 4k, Texturen 2k).
Pro Eintrag mehrere Kandidaten mit „|“: hdri:forest_slope|phalzer_forest_01 – der erste vorhandene gewinnt.
Ablage: <ziel>/model/<id>/<id>.blend (+ textures/), <ziel>/hdri/<id>.hdr, <ziel>/tex/<id>/{diff,nor,rough,disp,ao}.jpg
"""
import json
import sys
import urllib.request
from pathlib import Path

UA = {'User-Agent': 'shorts-kinetic-fetch'}
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=300).read()


def files(i):
    return json.loads(get(f'https://api.polyhaven.com/files/{i}'))


def model(i, res):
    d = OUT / 'model' / i
    if (d / f'{i}.blend').exists(): return True
    f = files(i)['blend']; r = res if res in f else sorted(f)[0]
    b = f[r]['blend']; d.mkdir(parents=True, exist_ok=True)
    (d / f'{i}.blend').write_bytes(get(b['url']))
    for rel, inc in b.get('include', {}).items():
        p = d / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(get(inc['url']))
    return True


def hdri(i, res):
    p = OUT / 'hdri' / f'{i}.hdr'
    if p.exists(): return True
    f = files(i)['hdri']; r = res if res in f else sorted(f)[-1]
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(get(f[r]['hdr']['url'])); return True


def tex(i, res):
    d = OUT / 'tex' / i
    if (d / 'diff.jpg').exists(): return True
    f = files(i); d.mkdir(parents=True, exist_ok=True); ok = False
    for key, name in (('Diffuse', 'diff'), ('nor_gl', 'nor'), ('Rough', 'rough'), ('Displacement', 'disp'), ('AO', 'ao')):
        if key in f:
            r = res if res in f[key] else sorted(f[key])[0]
            fmt = 'jpg' if 'jpg' in f[key][r] else sorted(f[key][r])[0]
            (d / f'{name}.jpg').write_bytes(get(f[key][r][fmt]['url'])); ok = ok or name == 'diff'
    return ok


FN = {'model': (model, '2k'), 'hdri': (hdri, '4k'), 'tex': (tex, '2k')}
for spec in sys.argv[2:]:
    kind, rest = spec.split(':', 1); res = None
    if '@' in rest: rest, res = rest.split('@')
    fn, dres = FN[kind]
    for cand in rest.split('|'):
        try:
            if fn(cand, res or dres): print('ok', kind, cand); break
        except Exception as e:
            print('  x', kind, cand, e)
    else:
        print('FEHLT', spec)
