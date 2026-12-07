"""Lädt freie Assets (Poly Haven CC0, NASA gemeinfrei) in ./assets – läuft auf GitHub Actions (hier ist das Internet offen)."""
import json, sys, urllib.request
from pathlib import Path
OUT = Path('assets'); OUT.mkdir(exist_ok=True)
UA = {'User-Agent': 'shorts-asset-fetch/1.0'}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
def save(url, name):
    p = OUT / name
    if p.exists(): return
    try:
        p.write_bytes(get(url)); print('ok', name, p.stat().st_size // 1024, 'KB')
    except Exception as e: print('FEHLT', name, url, e)
hdris = json.loads(get('https://api.polyhaven.com/assets?t=hdris'))
want_cats = ['sunrise-sunset', 'night', 'skies', 'nature']
picked = []
for k, v in sorted(hdris.items(), key=lambda kv: -kv[1].get('download_count', 0)):
    cats = v.get('categories', [])
    if any(c in cats for c in want_cats) and ('puresky' in k or 'skies' in cats):
        picked.append(k)
    if len(picked) >= 14: break
print('HDRIs:', picked)
for k in picked:
    f = json.loads(get(f'https://api.polyhaven.com/files/{k}'))
    save(f['hdri']['4k']['hdr']['url'], f'hdri_{k}_4k.hdr')
(OUT / 'hdri_index.json').write_text(json.dumps({k: hdris[k].get('categories') for k in picked}, indent=1))
tex = json.loads(get('https://api.polyhaven.com/assets?t=textures'))
want_tex = [k for k in tex if any(s in k for s in ('aerial_beach', 'aerial_rocks', 'rocky_terrain', 'sand', 'coast_sand', 'brown_mud', 'forrest_ground', 'aerial_grass'))][:8]
print('Texturen:', want_tex)
for k in want_tex:
    f = json.loads(get(f'https://api.polyhaven.com/files/{k}'))
    for m in ('Diffuse', 'nor_gl', 'Rough', 'Displacement'):
        if m in f and '2k' in f[m]:
            fmt = 'jpg' if 'jpg' in f[m]['2k'] else list(f[m]['2k'])[0]
            save(f[m]['2k'][fmt]['url'], f'tex_{k}_{m}.{fmt}')
NASA = {
 'earth_day_5400.jpg': 'https://eoimages.gsfc.nasa.gov/images/imagerecords/74000/74218/world.200412.3x5400x2700.jpg',
 'earth_clouds_8k.jpg': 'https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57747/cloud_combined_8192.jpg',
 'earth_night_3600.jpg': 'https://eoimages.gsfc.nasa.gov/images/imagerecords/79000/79765/dnb_land_ocean_ice.2012.3600x1800.jpg',
 'moon_color_4k.tif': 'https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/lroc_color_poles_4k.tif',
 'moon_disp_4k.tif': 'https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/ldem_16.tif',
}
for n, u in NASA.items(): save(u, n)
