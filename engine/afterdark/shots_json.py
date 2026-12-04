"""AFTER DARK – datengetriebene Szenen: jede Szene wird komplett aus der Falldatei beschrieben (Feld "scene").
Damit braucht ein neuer Fall KEIN Python mehr – nur JSON. Vokabular siehe ABLAUF.md.

python3 shots_json.py <shot_id|all> <out_dir> [pct] [spp] --case cases/case_xxx.json [--range a-b] [--meta-only]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scene as S  # noqa: E402
from shots import run  # noqa: E402

SETS = {
    'alley': lambda mm, a: S.alley(mm, **a),
    'station': lambda mm, a: S.station(mm, **a),
    'control_room': lambda mm, a: S.control_room(mm, **a),
    'wall_window': lambda mm, a: S.wall_with_opening(mm, 'window', **a),
    'wall_door': lambda mm, a: S.wall_with_opening(mm, 'door', **a),
    'hotel_corridor': lambda mm, a: S.hotel_corridor(mm, **a),
    'hotel_room': lambda mm, a: S.hotel_room(mm, **{k: (tuple(v) if k == 'clock_time' else v) for k, v in a.items()}),
    'villa_hall': lambda mm, a: S.villa_hall(mm, **a),
    'bridge': lambda mm, a: S.bridge(mm, **a),
}


def _prop(p):
    t = p['type']; at = tuple(p.get('at', (0, 0, 0)))
    if t == 'hat_ground': S.hat_on_ground(at, tuple(p.get('rot', (0, 0, 25))))
    elif t == 'pocket_watch':
        hh, mm_ = map(int, p.get('time', '2:13').split(':')); S.pocket_watch(at, hh, mm_, tuple(p.get('rot', (0, 0, -20))))
    elif t == 'clock':
        hh, mm_ = map(int, p.get('time', '11:58').split(':')); S.clock(at, hh, mm_, p.get('r', 0.32), p.get('rot_z', 0), p.get('double', True))
    elif t == 'droplets': S.droplets(at[:2], p.get('radius', 0.12), p.get('n', 120))
    elif t == 'puddle': S.puddle(at, p.get('r', 0.25), p.get('sx', 1.3), p.get('sy', 0.8))
    elif t == 'envelope':
        S.cube(at, (0.11, 0.075, 0.004), S.mat('env', **{'Base Color': (0.75, 0.7, 0.6, 1), 'Roughness': 0.7}), 'envelope')
    elif t == 'rope':   # dünne nasse Leine zwischen Punkten (Liste 'points')
        pts = [S.Vector(v) for v in p['points']]
        rm = S.mat('rope', **{'Base Color': (0.25, 0.22, 0.18, 1), 'Roughness': 0.3, 'Coat Weight': 0.8})
        for a_, b_ in zip(pts, pts[1:]):
            d_ = b_ - a_; o = S.cyl(tuple((a_ + b_) / 2), 0.004, d_.length, rm, 8)
            o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = d_.to_track_quat('Z', 'Y')
    elif t == 'boat':
        wood = S.mat('hull', **{'Base Color': (0.03, 0.02, 0.015, 1), 'Roughness': 0.4, 'Coat Weight': 0.6})
        S.cube(at, (0.9, 2.6, 0.3), wood, 'hull'); S.cube((at[0], at[1] - 0.6, at[2] + 0.55), (0.55, 0.8, 0.35), wood, 'cabin')
        S.light('POINT', (at[0] + 0.4, at[1] - 1.2, at[2] + 1.0), p.get('lantern', 25), (1.0, 0.6, 0.25), size=0.05, name='boat_lantern')
    elif t == 'bench': S.bench(S.M(), at, p.get('rot_z', 0))
    elif t == 'umbrella_wet': pass   # im control_room enthalten
    else: print('unbekanntes Requisit', t, flush=True)


def build(spec, n):
    mm = S.M()
    SETS[spec['set']](mm, spec.get('set_args', {}))
    atm = spec.get('atmos', {})
    if 'rain3d' in atm: r = atm['rain3d']; S.rain3d(tuple(r[0:3]), tuple(r[3:6]), int(r[6]) if len(r) > 6 else 4000)
    if 'dust' in atm: d = atm['dust']; S.dust(tuple(d[0:3]), tuple(d[3:6]), int(d[6]) if len(d) > 6 else 500)
    for p in spec.get('props', []): _prop(p)
    for l in spec.get('lights', []):
        S.light(l.get('kind', 'AREA'), tuple(l['at']), l['energy'], tuple(l.get('color', (1, 1, 1))), rot=tuple(l.get('rot', (0, 0, 0))),
                size=l.get('size', 0.5), spot=l.get('spot'), name=l.get('name', 'l'))
    rigs = {}
    for a in spec.get('actors', []):
        z = a.get('z', 0.0); at = a['at']
        r = S.human(a['id'], (at[0], at[1], z), face_deg=a.get('face', 0), look=a.get('look', 'silhouette'), hat=a.get('hat', False),
                    coat=a.get('coat', True), umbrella=a.get('umbrella', False), head_down=a.get('head_down', 0.05),
                    arms='umbrella' if a.get('umbrella') else 'down')
        rigs[a['id']] = r
        w = a.get('walk')
        if w and n > 1:
            until = max(2, int(n * w.get('until', 1.0)))
            S.walk(r, tuple(at), tuple(w['to']), max(1, int(n * w.get('start', 0.0))) if w.get('start') else 1, until,
                   stride=w.get('stride', 0.58), umbrella=a.get('umbrella', False), settle=n - until, z=z)
        elif n > 1 and a.get('idle', True):
            lk = a.get('look_anim')
            S.breathe(r, 1, n, 30, head=not lk)
            if lk:
                S.look(r, max(1, int(n * lk.get('from', 0.2))), max(2, int(n * lk.get('to', 0.7))), *lk.get('pitch', (0, 0)), *lk.get('yaw', (0, 0)))
    c = spec['camera']
    S.camera(tuple(c['pos']), tuple(c['target']), lens=c.get('lens', 35), fstop=c.get('fstop', 2.2))
    info = {'target': tuple(c['target']), 'surface': spec.get('surface', 'concrete')}
    if spec.get('subject') in rigs: info['subject'] = rigs[spec['subject']]
    if spec.get('follow') in rigs: info['follow'] = rigs[spec['follow']]
    if spec.get('rack'): info['rack'] = tuple(tuple(x) for x in spec['rack'])
    info['rim'] = [rigs[k] for k in spec.get('rim', []) if k in rigs]
    if spec.get('rim_energy'): info['rim_energy'] = spec['rim_energy']
    return info


def shots_from_case(case_path):
    case = json.loads(Path(case_path).read_text(encoding='utf-8'))
    out = {}
    for sh in case['shots']:
        spec = sh['scene']
        if sh.get('anim'):
            out[sh['shot']] = (lambda spec_: (lambda n=1: build(spec_, n)))(spec)
        else:
            out[sh['shot']] = (lambda spec_: (lambda: build(spec_, 1)))(spec)
    return out


if __name__ == '__main__':
    cp = sys.argv[sys.argv.index('--case') + 1]
    run(shots_from_case(cp))
