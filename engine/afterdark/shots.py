"""AFTER DARK – Shot-Rezepte für CASE 001 „Die Gasse“ (basiert auf Lukas' Referenzbild hero.jpg).

python3 shots.py <shot_id|all> <out_dir> [pct] [spp]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scene as S  # noqa: E402

HAT = (0.25, 3.0, 0.012)
WATCH = (0.62, 2.72, 0.0)
ELIAS = (0.35, 3.6, 0.0)


def s01():   # Hook: leere Gasse, Hut in Pfütze
    mm = S.M(); S.alley(mm); S.hat_on_ground(HAT); S.pocket_watch(WATCH)
    S.camera((0.1, -0.8, 1.35), (0.2, 7, 1.2), lens=30, fstop=2.8, focus=HAT)


def s02(n=1):   # Elias kommt durch die Gasse auf uns zu (Referenzbild)
    mm = S.M(); S.alley(mm); S.hat_on_ground(HAT)
    r = S.human('elias', (0.45, 5.2, 0), face_deg=8)
    S.walk(r, (0.6, 7.9), (0.42, 5.3), 1, n)
    S.camera((0.15, -0.6, 1.3), (0.4, 5.2, 1.25), lens=32, fstop=2.2)


def s03():   # Hut in der Pfütze, Detail
    mm = S.M(); S.alley(mm); S.hat_on_ground(HAT); S.pocket_watch(WATCH)
    S.camera((0.62, 2.05, 0.5), (0.25, 3.0, 0.05), lens=45, fstop=2.4)


def s04():   # Taschenuhr 02:13
    mm = S.M(); S.alley(mm); S.hat_on_ground(HAT); S.pocket_watch(WATCH)
    S.camera((0.66, 2.6, 0.2), (WATCH[0], WATCH[1], 0.012), lens=85, fstop=5.6)
    S.light('AREA', (0.9, 2.5, 0.4), 6, (1.0, 0.75, 0.5), rot=(55, 0, 60), size=0.3, name='watch_key')


def s05(n=1):   # Helena Roth geht hinter dem Milchglas vorbei
    mm = S.M(); S.wall_with_opening(mm, 'window', energy=700)
    r = S.human('helena', (0.1, 0.42, 0.35), face_deg=180, look='silhouette', hat=False, coat=False, head_down=0.05)
    S.walk(r, (-0.85, 0.42), (0.35, 0.42), 1, max(2, int(n * 0.8)), stride=0.5, settle=n - int(n * 0.8), z=0.35)
    S.light('AREA', (0, -2, 4), 80, (0.5, 0.6, 0.9), rot=(40, 0, 0), size=3, name='street_fill')
    S.camera((0.6, -2.8, 1.65), (0, 0, 1.75), lens=40, fstop=2.8)


def s06(n=1):   # Otto Brandt tritt in die Hoteltür (Gegenlicht)
    mm = S.M(); S.wall_with_opening(mm, 'door', energy=1400)
    r = S.human('otto', (0, 0.55, 0.0), face_deg=180, look='silhouette', hat=False, coat=False, head_down=0.0)
    S.walk(r, (0.05, 2.3), (0.0, 0.6), 1, max(2, int(n * 0.6)), stride=0.55, settle=n - int(n * 0.6))
    S.light('AREA', (0, -2, 4), 60, (0.5, 0.6, 0.9), rot=(40, 0, 0), size=3, name='street_fill')
    S.fog((0, -1.5, 2), (3, 1.5, 2), 0.02)
    S.camera((-0.5, -3.6, 0.9), (0, 0.4, 1.2), lens=32, fstop=2.8)


def s07(n=1):   # Vincent Graf kommt mit Schirm unter die Laterne
    mm = S.M(); S.alley(mm, fog_density=0.014)
    r = S.human('vincent', (-0.85, 7.3, 0), face_deg=200, look='silhouette', hat=True, coat=True, umbrella=True, arms='umbrella')
    S.walk(r, (-0.55, 9.4), (-0.85, 7.4), 1, n, stride=0.55, umbrella=True)
    S.camera((0.7, 1.2, 1.5), (-0.85, 7.3, 1.5), lens=40, fstop=2.8)


def s08():   # Hotel-Fassade: nur ein Fenster brennt
    mm = S.M(); S.alley(mm)
    S.camera((-2.2, 7.0, 1.4), (3.7, 11.0, 6.4), lens=24, fstop=None)


def s09():   # Die Uhr ist trocken
    mm = S.M(); S.alley(mm); S.pocket_watch(WATCH); S.droplets((WATCH[0], WATCH[1]), 0.12)
    S.camera((0.5, 2.6, 0.14), (WATCH[0], WATCH[1], 0.012), lens=70, fstop=4.0)
    S.light('AREA', (0.9, 2.5, 0.4), 6, (1.0, 0.75, 0.5), rot=(55, 0, 60), size=0.3, name='watch_key')


def s10(n=1):   # Elias schaut zum Hotelfenster hoch (über die Schulter)
    mm = S.M(); S.alley(mm)
    r = S.human('elias', (0.6, 7.6, 0), face_deg=135, head_down=0.0)
    S.look(r, 1, max(2, int(n * 0.6)), 14, -24, 0, 0)
    if n > int(n * 0.6): S.look(r, int(n * 0.6) + 1, n, -24, -26, 0, 0)
    S.camera((-0.5, 6.4, 1.55), (1.9, 9.6, 3.6), lens=22, fstop=4.0, focus=(0.6, 7.6, 1.6))


def s11(n=1):   # Elias kommt als Silhouette im Gegenlicht näher, Untersicht
    mm = S.M(); S.alley(mm, fog_density=0.016)
    r = S.human('elias', (0.3, 6.0, 0), face_deg=4, head_down=0.1)
    S.walk(r, (0.35, 7.3), (0.3, 6.0), 1, max(2, int(n * 0.7)), settle=n - int(n * 0.7))
    S.light('SPOT', (0.6, 12, 3.2), 9000, (0.6, 0.75, 1.0), rot=(-80, 0, 180), size=0.3, spot=40, name='backlight')
    S.camera((0.2, 2.2, 0.55), (0.3, 6.0, 1.65), lens=35, fstop=2.8)


def s12():   # Ende: leere Gasse, nur die Laterne
    mm = S.M(); S.alley(mm, lit=0.08, fog_density=0.016); S.hat_on_ground(HAT)
    S.camera((0.0, -1.5, 1.6), (0.0, 8, 1.8), lens=28, fstop=None)


SHOTS = {k: v for k, v in globals().items() if k[:1] == 's' and k[1:].isdigit()}

FPS_ANIM = 30


def run(SHOTS_):
    import argparse, inspect, json, math
    ap = argparse.ArgumentParser()
    ap.add_argument('which'); ap.add_argument('out'); ap.add_argument('pct', nargs='?', type=int, default=100)
    ap.add_argument('spp', nargs='?', type=int, default=96)
    ap.add_argument('--case', help='Falldatei mit "dur" je Shot -> animierte Shots als Bildfolge (30 fps)')
    ap.add_argument('--range', help='Frames a-b (für Aufteilung auf mehrere Server)')
    ap.add_argument('--meta-only', action='store_true', help='nur Schritt-/Regie-Daten schreiben, nicht rendern')
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    durs, case = {}, None
    if a.case:
        case = json.loads(Path(a.case).read_text(encoding='utf-8'))
        durs = {x['shot']: x['dur'] for x in case['shots'] if (x.get('anim') or case.get('all_anim')) and 'dur' in x}
    for sid in (sorted(SHOTS_) if a.which == 'all' else a.which.split(',')):
        S.reset()
        if sid in durs and 'n' in inspect.signature(SHOTS_[sid]).parameters:
            n = math.ceil(durs[sid] * FPS_ANIM) + 1
            info = SHOTS_[sid](n) or {}
            if info and case is not None:   # Kino-Regie: Kamerafahrt, Schärfe, Gegenlicht – mit Schnitten innerhalb der Szene
                import director
                from mathutils import Vector
                d = director.for_shot(case, sid); cam0 = S.bpy.context.scene.camera
                first = case['shots'][0]['shot'] == sid
                spec_cov = next((x.get('coverage', True) for x in case['shots'] if x['shot'] == sid), True)
                segs = director.coverage(n, FPS_ANIM, first, case.get('cut_every', 1.9)) if (spec_cov and d['move'] != 'hold') else [(0.0, 1.0, 'base')]
                tgt = Vector(info['target']); base = cam0.location.copy()
                head = S.head_target(info['subject']) if info.get('subject') is not None else None
                for k, (u0, u1, kind) in enumerate(segs):
                    fa = 1 + int(round(u0 * (n - 1))); fb = n if k == len(segs) - 1 else int(round(u1 * (n - 1)))
                    frac, lat, lensf, mv = director.VARIANT[kind]
                    S.bpy.context.scene.frame_set(fa if info.get('follow') else (fa + fb) // 2); S.bpy.context.view_layer.update()
                    aim = (head.matrix_world.translation.copy() if head else tgt)
                    if kind == 'base':
                        cam = cam0
                    else:
                        fwd = (aim - base); side = fwd.normalized().cross(Vector((0, 0, 1))).normalized()
                        pos = base + fwd * frac + side * lat
                        cam = S.camera(tuple(pos), tuple(aim), lens=cam0.data.lens * lensf, fstop=cam0.data.dof.aperture_fstop if cam0.data.dof.use_dof else None, active=False)
                    move = d['move'] if (kind == 'base' or not mv) else ('track' if info.get('follow') else mv)
                    S.direct(cam, move, n, info['target'] if kind == 'base' else tuple(aim),
                             d['strength'] * (1.6 if first and k == 0 else 1.0), d['handheld'], follow=info.get('follow'), seed=len(sid) + n + k, f_start=fa, f_end=fb)
                    if d['focus'] == 'rack' and info.get('rack') and kind in ('base', 'close'):
                        S.rack_focus(cam, fa + int((fb - fa) * 0.2), fa + int((fb - fa) * 0.7), *info['rack'])
                    elif head is not None and cam.data.dof.use_dof:
                        S.focus_on(cam, head)
                    S.CAMSEG.append((fa, fb, cam))
                for r_ in info.get('rim', []):
                    S.rim_light(r_, cam0, energy=info.get('rim_energy', 70))
            meta = {'fps': FPS_ANIM, 'frames': n, 'steps': list(S.STEPS), 'surface': info.get('surface', 'concrete') if info else 'concrete'}
            (out / sid).mkdir(parents=True, exist_ok=True)
            (out / sid / 'meta.json').write_text(json.dumps(meta))
            if a.meta_only:
                print('META', sid, len(S.STEPS), 'Schritte', flush=True); continue
            f0, f1 = (map(int, a.range.split('-')) if a.range else (1, n))
            S.anim_render(out / sid, f0, min(f1, n), FPS_ANIM, a.pct, a.spp, exposure=(case or {}).get('exposure', 0.3))
        else:
            SHOTS_[sid](); S.render(out / f'{sid}.png', a.pct, a.spp)
        print('OK', sid, flush=True)


if __name__ == '__main__':
    run(SHOTS)
