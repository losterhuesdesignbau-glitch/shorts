"""5-s-Vorschau des Hyperrealismus-Modus: Regenwaldboden mit Brennnessel (Held), Farnen, Moos, Totholz, Wurzeln, Lichtstrahlen.
  python preview_real.py r01 <out> <pct> <spp> --case cases/real_preview.json [--range a-b]"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import real as R  # noqa: E402

FPS = 24
HDRI = ['forest_slope', 'phalzer_forest_01', 'birchwood', 'autumn_forest_01']
GROUND = ['forest_ground_01', 'forrest_ground_01', 'forest_leaves_02', 'brown_mud_leaves_01']


def first(kind, ids):
    for i in ids:
        p = (R.PH / 'hdri' / f'{i}.hdr') if kind == 'hdri' else (R.PH / 'tex' / i / 'diff.jpg')
        if p.exists(): return i
    return ids[0]


def build(n):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.fps = FPS; sc.frame_start, sc.frame_end = 1, n
    R.hdri_world(first('hdri', HDRI), 0.9, rot_z=1.2)
    R.sun(elev=38, azim=-150, energy=7.0, angle=0.8, col=(1.0, 0.93, 0.82))
    g = R.ground(first('tex', GROUND), size=30, res=160, scale=6.0, disp=0.12, noise_h=0.25)
    bpy.context.view_layer.update()
    # Held: Brennnessel in der Mitte, davor/dahinter Farne, Moos, Wurzeln
    R.place('nettle_plant', (0, 0, 0), 0.4, 1.0)
    R.place('nettle_plant', (0.45, 0.6, 0), 2.1, 0.85)
    R.place('nettle_plant', (-0.5, 0.9, 0), 4.0, 0.9)
    R.place('root_cluster_01', (-0.6, 0.2, -0.02), 1.0, 1.0)
    R.place('dead_tree_trunk', (0.8, 2.6, 0), 0.4, 1.0)
    R.place('tree_stump_01', (-1.8, 3.5, 0), 2.0, 1.0)
    R.place('boulder_01', (1.9, 1.2, -0.1), 0.7, 0.6)
    avoid = lambda x, y: (abs(x) < 0.4 and abs(y) < 0.4) or (y < 0.5 and abs(x) < 2.2 + max(0, -y))   # Sichtachse der Kamera frei
    R.scatter('fern_02', 26, (-4, 4, -0.5, 7), avoid, (0.6, 1.2), 2, ground_obj=g)
    small = lambda x, y: abs(x) < 0.4 and abs(y) < 0.4
    R.scatter('moss_01', 30, (-3, 3, -1, 5), small, (0.6, 1.4), 3, ground_obj=g)
    R.scatter('grass_medium_02', 40, (-4, 4, -1.5, 6), avoid, (0.6, 1.0), 4, ground_obj=g)
    R.scatter('celandine_01', 25, (-2, 2, -1.2, 2), small, (0.8, 1.2), 5, ground_obj=g)
    R.scatter('bark_debris_01', 14, (-3, 3, -1, 4), small, (0.8, 1.3), 6, ground_obj=g)
    R.scatter('shrub_02', 10, (-8, 8, 6, 12), None, (0.9, 1.4), 7, ground_obj=g)
    R.scatter('island_tree_01', 6, (-12, 12, 10, 14), None, (0.8, 1.1), 8, ground_obj=g)
    R.haze((0, 3, 2.5), (10, 10, 5), 0.03, (0.95, 0.97, 1.0), 0.65)
    keys = [[0, (1.5, -2.5, 1.15), (0.0, 0.25, 0.35)], [1, (0.75, -1.45, 0.8), (0.0, 0.2, 0.4)]]
    R.camera(keys, n, lens=40, fstop=4.0)
    bpy.context.scene.view_settings.exposure = 0.6


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('shot'); ap.add_argument('out'); ap.add_argument('pct', type=int); ap.add_argument('spp', type=int)
    ap.add_argument('--case', required=True); ap.add_argument('--range'); ap.add_argument('--frames')
    a = ap.parse_args(); case = json.loads(Path(a.case).read_text(encoding='utf-8'))
    shot = next(s for s in case['shots'] if s['shot'] == a.shot); n = round(shot['dur'] * FPS)
    build(n); R.render_real(a.pct, a.spp); sc = bpy.context.scene
    out = Path(a.out) / a.shot; out.mkdir(parents=True, exist_ok=True)
    l0, l1 = map(int, a.range.split('-')) if a.range else (1, n)
    for lf in range(l0, min(l1, n) + 1):
        sc.frame_set(lf); sc.render.filepath = str(out / f'{lf:04d}.png'); bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
