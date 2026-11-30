"""Engine 2.0 – Qualitäts-Tor, Versionen, Rollback (Lukas 30.11.: „keine ungetesteten Änderungen am produktiven System“).

  python learning/gate.py pruefen      # Testbilder der Referenz-Folgen rendern, mit letzter stabiler Version vergleichen
  python learning/gate.py freigeben    # nur wenn pruefen bestanden: neue Basis + Eintrag in versionen.jsonl
  python learning/gate.py rollback     # Engine-Dateien auf den letzten stabilen Tag zurücksetzen
  python learning/gate.py versionen    # stabile Versionen auflisten

Regeln (fest): bestanden nur wenn
  - alle Referenz-Folgen ohne Fehler rendern (Exit-Code 0, keine Traceback-Zeile),
  - Bild-Index (Schärfe, Kontrast, Farbe, Detail) je Folge ≥ 97 % der Basis,
  - Renderzeit ≤ 130 % der Basis,
  - Regie: nicht mehr BILD≠TEXT- und Rand-Warnungen als die Basis.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent.parent
BASE = HERE / 'baseline.json'
WORK = Path('/tmp/vf_gate')
BENCH = [  # (Folge, Bilder) – je Serie eine feste Referenz
    ('episodes/tests/mii_job_swap.json', '2:0.5,8:0.5,15:0.5'),
    ('episodes/tests/howto_bananas.json', '2:0.5,5:0.5,12:0.5'),
    ('episodes/tests/survival_car_snowstorm.json', '2:0.5,10:0.5,19:0.5'),
    ('episodes/tests/dark_christmas_card.json', '3:0.5,12:0.5,20:0.5'),
]
ENGINE_PATHS = ['engine/roblox/engine', 'engine/roblox/studio.py', 'engine/roblox/audio.py', 'engine/roblox/score.py',
                'engine/roblox/tts.py', 'engine/roblox/regie.py', 'engine/roblox/tools']


def img_metrics(p):
    a = np.asarray(Image.open(p).convert('RGB').resize((540, 960)), np.float32) / 255.0
    g = a.mean(axis=2)
    L = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    rg = a[..., 0] - a[..., 1]; yb = 0.5 * (a[..., 0] + a[..., 1]) - a[..., 2]
    colf = (np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)) * 255
    gx = np.abs(np.diff(g, axis=1))[:-1, :]; gy = np.abs(np.diff(g, axis=0))[:, :-1]
    return {'schaerfe': float(L.var() * 1e4), 'kontrast': float(g.std()), 'farbe': float(colf), 'detail': float((np.sqrt(gx ** 2 + gy ** 2) > 0.04).mean())}


def bild_index(m):
    return 25 * min(2, m['schaerfe'] / 8) + 25 * min(2, m['kontrast'] / 0.2) + 25 * min(2, m['farbe'] / 60) + 25 * min(2, m['detail'] / 0.12)


def render_bench():
    WORK.mkdir(parents=True, exist_ok=True); res = {}
    for ep, frames in BENCH:
        name = Path(ep).stem; out = WORK / f'{name}.mp4'
        for f in WORK.glob(f'{name}_shot*.jpg'): f.unlink()
        t = time.time()
        p = subprocess.run([sys.executable, str(ROOT / 'studio.py'), str(REPO / ep), '-o', str(out), '--no-tts', '--frames', frames],
                           cwd=REPO, capture_output=True, text=True, env={**__import__('os').environ, 'VF_ENGINE': 'v2'})
        dt = time.time() - t; log = p.stdout + p.stderr
        imgs = sorted(WORK.glob(f'{name}_shot*.jpg'))
        ms = [img_metrics(i) for i in imgs]
        res[name] = {'ok': p.returncode == 0 and 'Traceback' not in log and len(imgs) == len(frames.split(',')),
                     'sekunden': round(dt, 1), 'bilder': len(imgs),
                     'bild_index': round(float(np.mean([bild_index(m) for m in ms])), 2) if ms else 0,
                     'bild_text': len(re.findall('BILD≠TEXT', log)), 'rand': len(re.findall(r'nur \d+% im Bild', log)),
                     'fehler': log[-600:] if p.returncode else ''}
        print(f"{name}: {'ok' if res[name]['ok'] else 'FEHLER'} · Bild-Index {res[name]['bild_index']} · {res[name]['sekunden']}s", flush=True)
    return res


def git(*a):
    return subprocess.run(['git', *a], cwd=REPO, capture_output=True, text=True)


def cmd_pruefen():
    cur = render_bench(); base = json.loads(BASE.read_text()) if BASE.exists() else None
    probs = []
    for n, r in cur.items():
        if not r['ok']: probs.append(f'{n}: Render-Fehler'); continue
        b = (base or {}).get('ergebnisse', {}).get(n)
        if not b: continue
        if r['bild_index'] < 0.97 * b['bild_index']: probs.append(f"{n}: Bild-Index {r['bild_index']} < 97 % von {b['bild_index']}")
        if r['sekunden'] > 1.3 * b['sekunden'] + 5: probs.append(f"{n}: Renderzeit {r['sekunden']}s > 130 % von {b['sekunden']}s")
        if r['bild_text'] > b['bild_text']: probs.append(f"{n}: mehr BILD≠TEXT ({r['bild_text']} statt {b['bild_text']})")
        if r['rand'] > b['rand']: probs.append(f"{n}: mehr Figuren am Bildrand ({r['rand']} statt {b['rand']})")
    (WORK / 'letzte_pruefung.json').write_text(json.dumps({'ergebnisse': cur, 'probleme': probs}, ensure_ascii=False, indent=1))
    if base is None: print('Noch keine Basis – mit „freigeben“ die aktuelle Version als erste stabile Basis festlegen.')
    print('✓ BESTANDEN' if not probs else '✗ NICHT BESTANDEN:\n  ' + '\n  '.join(probs))
    return 0 if not probs else 1


def cmd_freigeben():
    lp = WORK / 'letzte_pruefung.json'
    if not lp.exists(): sys.exit('Erst „pruefen“ laufen lassen.')
    j = json.loads(lp.read_text())
    if j['probleme']: sys.exit('Letzte Prüfung nicht bestanden – keine Freigabe.')
    sha = git('rev-parse', '--short', 'HEAD').stdout.strip()
    tag = 'engine-stable-' + time.strftime('%Y%m%d-%H%M')
    BASE.write_text(json.dumps({'tag': tag, 'commit': sha, 'zeit': time.strftime('%Y-%m-%d %H:%M'), 'ergebnisse': j['ergebnisse']}, ensure_ascii=False, indent=1))
    hist = HERE / 'versionen.jsonl'
    with hist.open('a', encoding='utf-8') as f:
        f.write(json.dumps({'tag': tag, 'commit': sha, 'zeit': time.strftime('%Y-%m-%d %H:%M'),
                            'bild_index': {n: r['bild_index'] for n, r in j['ergebnisse'].items()}}, ensure_ascii=False) + '\n')
    print(f'Stabile Version {tag} = Commit {sha}. Neue Basis gespeichert (baseline.json, versionen.jsonl) – bitte committen + pushen.')


def versions():
    h = HERE / 'versionen.jsonl'
    return [json.loads(l) for l in h.read_text(encoding='utf-8').splitlines() if l.strip()] if h.exists() else []


def cmd_rollback():
    v = versions()
    if not v: sys.exit('Keine stabile Version vorhanden.')
    last = v[-1]
    print(git('checkout', last['commit'], '--', *ENGINE_PATHS).stderr or f"Engine-Dateien auf {last['tag']} (Commit {last['commit']}) zurückgesetzt – committen + pushen.")


def cmd_versionen():
    for x in reversed(versions()[-20:]): print(x['tag'], x['commit'], x['zeit'])


if __name__ == '__main__':
    c = sys.argv[1] if len(sys.argv) > 1 else 'pruefen'
    sys.exit({'pruefen': cmd_pruefen, 'freigeben': cmd_freigeben, 'rollback': cmd_rollback, 'versionen': cmd_versionen}[c]() or 0)
