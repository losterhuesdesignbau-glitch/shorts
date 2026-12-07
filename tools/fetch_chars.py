"""Lädt freie Figuren-Rigs der Blender Studio (CC-BY) – Rain, Snow – nach ./chars (läuft auf GitHub Actions).
Credit: Rain Rig / Snow Rig (CC-BY) Blender Foundation | studio.blender.org"""
import io
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else 'chars'); OUT.mkdir(exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 shorts-fetch'}


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=300)


for name in ('rain', 'snow'):
    if any(OUT.glob(f'{name}/**/*.blend')):
        print('vorhanden', name); continue
    html = get(f'https://studio.blender.org/characters/{name}/').read().decode('utf-8', 'replace')
    links = sorted(set(re.findall(r'href="([^"]+)"', html)))
    cand = [l for l in links if any(k in l.lower() for k in ('download', '.zip', '.blend', 'media', 'files'))]
    print(name, 'Links:', cand[:30])
    ok = False
    for l in cand:
        u = l if l.startswith('http') else 'https://studio.blender.org' + l
        try:
            r = get(u); ct = r.headers.get('Content-Type', ''); data = r.read()
        except Exception as e:
            print('  x', u, e); continue
        print('  ', u, ct, len(data))
        if data[:2] == b'PK':
            zipfile.ZipFile(io.BytesIO(data)).extractall(OUT / name); ok = True; break
        if data[:7] == b'BLENDER' or data[:2] in (b'\x1f\x8b', b'(\xb5'):
            (OUT / name).mkdir(exist_ok=True); (OUT / name / f'{name}.blend').write_bytes(data); ok = True; break
    print(name, 'OK' if ok else 'FEHLT')
for p in sorted(OUT.rglob('*'))[:80]:
    print(p, p.stat().st_size if p.is_file() else '')
