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

def _dressed(build_, dress_):
    def f(mm, a):
        a = dict(a); d = a.pop('dress', True); r = build_(mm, a)
        if d and dress_: dress_(mm, a)
        return r
    return f


SETS = {   # seit 04.12. alle Sets automatisch mit Requisiten ("dress": false in set_args schaltet ab)
    'alley': lambda mm, a: S.alley(mm, **a),
    'station': _dressed(lambda mm, a: S.station(mm, **a), lambda mm, a: S.dress_station(mm)),
    'control_room': lambda mm, a: S.control_room(mm, **{k: v for k, v in a.items() if k != 'dress'}),
    'wall_window': _dressed(lambda mm, a: S.wall_with_opening(mm, 'window', **a), lambda mm, a: S.dress_wall(mm)),
    'wall_door': _dressed(lambda mm, a: S.wall_with_opening(mm, 'door', **a), lambda mm, a: S.dress_wall(mm, 9)),
    'hotel_corridor': _dressed(lambda mm, a: S.hotel_corridor(mm, **a), lambda mm, a: S.dress_corridor(mm, a.get('length', 24))),
    'hotel_room': _dressed(lambda mm, a: S.hotel_room(mm, **{k: (tuple(v) if k == 'clock_time' else v) for k, v in a.items()}), lambda mm, a: S.dress_room(mm)),
    'villa_hall': _dressed(lambda mm, a: S.villa_hall(mm, **a), lambda mm, a: S.dress_villa(mm)),
    'bridge': _dressed(lambda mm, a: S.bridge(mm, **a), lambda mm, a: S.dress_bridge(mm)),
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
        rm = S.mat('rope', **{'Base Color': (0.55, 0.5, 0.42, 1), 'Roughness': 0.3, 'Coat Weight': 0.8})
        for a_, b_ in zip(pts, pts[1:]):
            d_ = b_ - a_; o = S.cyl(tuple((a_ + b_) / 2), 0.007, d_.length, rm, 8)
            o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = d_.to_track_quat('Z', 'Y')
    elif t == 'boat':
        wood = S.mat('hull', **{'Base Color': (0.03, 0.02, 0.015, 1), 'Roughness': 0.4, 'Coat Weight': 0.6})
        e = S.link(S.bpy.data.objects.new('boat', None)); e.location = at
        parts_ = [S.cube((0, 0, 0), (0.9, 2.6, 0.3), wood, 'hull'), S.cube((0, -0.6, 0.55), (0.55, 0.8, 0.35), wood, 'cabin'),
                  S.light('POINT', (0.4, -1.2, 1.0), p.get('lantern', 25), (1.0, 0.6, 0.25), size=0.05, name='boat_lantern')]
        for q in parts_: q.parent = e
    elif t == 'bench': S.bench(S.M(), at, p.get('rot_z', 0))
    elif t == 'cigarette':   # Zigarette am Boden (unangezündet), rot_z = Richtung
        rz = S.math.radians(p.get('rot_z', 30)); paper = S.mat('cig', **{'Base Color': (0.85, 0.83, 0.78, 1), 'Roughness': 0.6})
        filt = S.mat('cigf', **{'Base Color': (0.55, 0.33, 0.15, 1), 'Roughness': 0.6})
        S.cyl((at[0], at[1], at[2] + 0.004), 0.0045, 0.06, paper, 12, rot=(0, S.math.radians(90), rz))
        S.cyl((at[0] + 0.035 * S.math.cos(rz), at[1] + 0.035 * S.math.sin(rz), at[2] + 0.004), 0.0047, 0.022, filt, 12, rot=(0, S.math.radians(90), rz))
    elif t == 'suitcase':   # Koffer; open=True: Deckel auf, innen alte Zeitungen
        rnd = S.random.Random(p.get('seed', 1)); col = tuple(p.get('col', (0.12, 0.07, 0.04)))
        if not p.get('open'): S.suitcase(at, rnd, p.get('rot_z', 0), col)
        else:
            rz = S.math.radians(p.get('rot_z', 0)); m = S._rmat('suitcase', col, 0.45, 0.0, 0.3, (20, 0.3, 0.004))
            b = S.cube((at[0], at[1], at[2] + 0.06), (0.25, 0.35, 0.06), m, 'case_open'); b.rotation_euler.z = rz
            paper = S.bump_noise(S.mat('oldpaper', **{'Base Color': (0.42, 0.4, 0.34, 1), 'Roughness': 0.9}), 12, 0.9, 0.01)
            for k in range(4):
                o = S.cube((at[0] + rnd.uniform(-0.08, 0.08), at[1] + rnd.uniform(-0.12, 0.12), at[2] + 0.115 + k * 0.006), (0.18, 0.26, 0.003), paper)
                o.rotation_euler = (rnd.uniform(-0.08, 0.08), rnd.uniform(-0.08, 0.08), rz + rnd.uniform(-0.3, 0.3))
            lid = S.cube((at[0] - 0.25 * S.math.cos(rz) - 0.03, at[1] - 0.25 * S.math.sin(rz), at[2] + 0.3), (0.012, 0.35, 0.25), m)
            lid.rotation_euler = (0, S.math.radians(-12), rz)
    elif t == 'umbrella_wet': pass   # im control_room enthalten
    else: print('unbekanntes Requisit', t, flush=True)


def _frame(item, n, words, default=0.0):
    """Zeitpunkt einer Handlung -> Frame: "word" (auf dem gesprochenen Wort), sonst "at" (Anteil der Szene)."""
    if item.get('word') and words:
        key = item['word'].lower().strip('.,!?…:;')
        for w_, t_ in words:
            if w_.lower().strip('.,!?…:;"\'').startswith(key):
                return max(1, min(n, 1 + int(round((t_ + item.get('offset', 0.0)) * 30))))
    return max(1, min(n, 1 + int(round(item.get('at', default) * (n - 1)))))


def build(spec, n, shot=None):
    shot = shot or {}; words = shot.get('words', [])
    mm = S.M()
    SETS[spec['set']](mm, spec.get('set_args', {}))
    atm = spec.get('atmos', {})
    if 'rain3d' in atm:   # eine Regenzone oder mehrere (z. B. zusätzlich Tropfen, die von einem nassen Mantel fallen)
        for k, r in enumerate(atm['rain3d'] if isinstance(atm['rain3d'][0], list) else [atm['rain3d']]):
            S.rain3d(tuple(r[0:3]), tuple(r[3:6]), int(r[6]) if len(r) > 6 else 4000, seed=4 + k)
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
            fs = _frame(w, n, words, w.get('start', 0.0)) if (w.get('word') or w.get('start')) else 1
            S.walk(r, tuple(at), tuple(w['to']), fs, until, umbrella=a.get('umbrella', False), settle=n - until, z=z,
                   speed=w.get('speed'), mode=w.get('mode', 'walk'))
        elif n > 1 and a.get('idle', True):
            lk = a.get('look_anim')
            S.breathe(r, 1, n, 30, head=not lk)
            if lk:
                S.look(r, max(1, int(n * lk.get('from', 0.2))), max(2, int(n * lk.get('to', 0.7))), *lk.get('pitch', (0, 0)), *lk.get('yaw', (0, 0)))
    # Handlungen der Figuren (Gesten, Hocken, Drehen) – genau auf dem passenden Wort
    for a in spec.get('actors', []):
        r = rigs[a['id']]; acts = list(a.get('actions', []))
        if not acts and not a.get('walk') and shot.get('intent') in ('statement', 'suspect') and a.get('look') == 'silhouette':
            acts = [{'do': 'talk', 'at': 0.2, 'dur': max(1.0, 0.7 * n / 30)}]   # wer etwas sagt, bewegt sich dabei
        for ac in acts:
            f0 = _frame(ac, n, words); f1 = min(n, f0 + int(ac.get('dur', 1.6) * 30))
            if ac['do'] == 'turn_to': S.turn_to(r, tuple(ac['target']), f0, f1)
            else: S.act(r, ac['do'], f0, f1, hold_end=ac.get('hold', False))
    for ev in spec.get('events', []):   # Ereignisse in der Szene (Licht aus/an/flackern, Objekt bewegt sich, Tür geht auf)
        f0 = _frame(ev, n, words); f1 = min(n, f0 + int(ev.get('dur', 1.0) * 30))
        if ev['do'] in ('light_off', 'light_on', 'flicker'): S.light_switch(ev['target'], f0, f1 if ev['do'] == 'flicker' else n, ev['do'].replace('light_', ''))
        elif ev['do'] == 'move': S.move_object(ev['target'], f0, f1, ev['path'])
        elif ev['do'] == 'door_open': S.door_swing(tuple(ev['near']), f0, f1, ev.get('deg', 70))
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
        if sh.get('split'): continue   # Dreierbild entsteht im Endschnitt aus anderen Shots
        spec = sh['scene']
        if sh.get('anim'):
            out[sh['shot']] = (lambda spec_, sh_: (lambda n=1: build(spec_, n, sh_)))(spec, sh)
        else:
            out[sh['shot']] = (lambda spec_, sh_: (lambda: build(spec_, 1, sh_)))(spec, sh)
    return out


if __name__ == '__main__':
    cp = sys.argv[sys.argv.index('--case') + 1]
    run(shots_from_case(cp))
