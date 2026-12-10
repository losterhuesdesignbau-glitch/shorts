"""Poly-Haven-Texturen (CC0) für DON'T CHOOSE THE WRONG ONE nach ./tex (2k: Diffuse, Normal GL, Roughness).
Pro Wunsch mehrere Kandidaten – der erste vorhandene gewinnt. Ausgabe: tex/<rolle>_{diff,nor,rough}.jpg"""
import json
import sys
import urllib.request
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else 'tex'); OUT.mkdir(exist_ok=True)
UA = {'User-Agent': 'shorts-fetch'}
WANT = {
    'brick': ['castle_brick_07', 'castle_brick_02_red', 'brick_wall_006', 'red_brick_03'],
    'concrete': ['concrete_floor_worn_001', 'concrete_floor_02', 'concrete_wall_008', 'concrete_floor_painted'],
    'wood': ['wood_planks_dirt', 'old_planks_02', 'weathered_planks', 'brown_planks_03', 'wood_planks'],
    'metal': ['rusty_metal_02', 'rusty_metal_04', 'metal_plate', 'corrugated_iron'],
    'stone': ['rock_wall_10', 'stone_wall', 'castle_wall_slates', 'rough_block_wall'],
}


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()


for role, cands in WANT.items():
    if (OUT / f'{role}_diff.jpg').exists(): print('vorhanden', role); continue
    for c in cands:
        try:
            f = json.loads(get(f'https://api.polyhaven.com/files/{c}'))
        except Exception as e:
            print('  x', c, e); continue
        try:
            for key, name in (('Diffuse', 'diff'), ('nor_gl', 'nor'), ('Rough', 'rough')):
                u = f[key]['2k']['jpg']['url']; (OUT / f'{role}_{name}.jpg').write_bytes(get(u))
            print('ok', role, c); break
        except Exception as e:
            print('  x', c, 'Dateien', e)
print(sorted(p.name for p in OUT.iterdir()))
