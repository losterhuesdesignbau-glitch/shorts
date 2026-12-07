"""Lädt freie Assets (Poly Haven CC0, NASA gemeinfrei) in ./assets – läuft auf GitHub Actions (hier ist das Internet offen)."""
import json, sys, urllib.request
from pathlib import Path
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else 'assets'); OUT.mkdir(exist_ok=True)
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
for k in ('kloofendal_48d_partly_cloudy_puresky', 'kiara_1_dawn', 'belfast_sunset_puresky', 'the_sky_is_on_fire', 'spruit_sunrise'):
    f = json.loads(get(f'https://api.polyhaven.com/files/{k}'))   # sichtbarer Himmel → 8k (scharf bei Weitwinkel)
    save(f['hdri']['8k']['hdr']['url'], f'hdri_{k}_8k.hdr')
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
NASA = {   # Solar System Scope (CC BY 4.0, nach NASA-Daten) + NASA SVS Mond (gemeinfrei)
 'earth_day_8k.jpg': 'https://www.solarsystemscope.com/textures/download/8k_earth_daymap.jpg',
 'earth_clouds_8k.jpg': 'https://www.solarsystemscope.com/textures/download/8k_earth_clouds.jpg',
 'earth_night_8k.jpg': 'https://www.solarsystemscope.com/textures/download/8k_earth_nightmap.jpg',
 'saturn_ring_alpha.png': 'https://www.solarsystemscope.com/textures/download/8k_saturn_ring_alpha.png',
 'starmap_2020_8k.exr': 'https://svs.gsfc.nasa.gov/vis/a000000/a004800/a004851/starmap_2020_8k.exr',   # NASA Deep Star Maps 2020
 'moon_color_4k.tif': 'https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/lroc_color_poles_4k.tif',
}
for n, u in NASA.items(): save(u, n)
