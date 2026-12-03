"""AFTER DARK – Qualitätskontrolle je Szene (vor dem Export).

Gemessen (an 8 Bildern pro Szene): Helligkeit, abgesoffene Schatten, ausgefressene Lichter, Schärfe (Laplace),
Flackern (Helligkeitssprünge zwischen Frames), Bewegung (mittlere Bilddifferenz -> steht die Szene still?).
Behebbares wird automatisch korrigiert (Belichtung/Gamma in der Nachbearbeitung); alles andere landet im Bericht
mit Empfehlung zum Neu-Rendern der Szene.
"""
import json
import subprocess

import numpy as np

W, H = 270, 480


def _frames(path, n=8):
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                               capture_output=True, text=True).stdout or 1)
    out = []
    for k in range(n):
        t = dur * (k + 0.5) / n
        raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-ss', f'{t:.3f}', '-i', str(path), '-frames:v', '1',
                              '-vf', f'scale={W}:{H},format=gray', '-f', 'rawvideo', '-'], capture_output=True).stdout
        if len(raw) == W * H:
            out.append(np.frombuffer(raw, np.uint8).reshape(H, W).astype(np.float32) / 255)
    return out


def analyse(path):
    fr = _frames(path)
    if not fr:
        return {'ok': False, 'fehler': 'keine Bilder lesbar'}
    a = np.stack(fr)
    mean = float(a.mean()); crushed = float((a < 0.02).mean()); clipped = float((a > 0.985).mean())
    lap = [float(np.var(f[1:-1, 1:-1] * 4 - f[:-2, 1:-1] - f[2:, 1:-1] - f[1:-1, :-2] - f[1:-1, 2:])) for f in fr]
    means = a.reshape(len(fr), -1).mean(1)
    flicker = float(np.abs(np.diff(means)).max()) if len(fr) > 1 else 0.0
    motion = float(np.abs(np.diff(a, axis=0)).mean()) if len(fr) > 1 else 0.0
    q = {'hell': round(mean, 3), 'schatten_abgesoffen': round(crushed, 3), 'lichter_ausgefressen': round(clipped, 4),
         'schaerfe': round(float(np.median(lap)) * 1000, 2), 'flackern': round(flicker, 3), 'bewegung': round(motion * 100, 2)}
    issues = []
    if mean < 0.07: issues.append('zu dunkel')
    if mean > 0.55: issues.append('zu hell')
    if crushed > 0.45: issues.append('Schatten saufen ab')
    if clipped > 0.03: issues.append('Lichter fressen aus')
    if q['schaerfe'] < 0.15: issues.append('unscharf')
    if flicker > 0.06: issues.append('flackert')
    q['probleme'] = issues; q['ok'] = not issues
    return q


def correction(q):
    """Behebbares direkt korrigieren (echte Nachbearbeitung, kein Neu-Rendern nötig)."""
    if not q.get('hell'):
        return None
    if q['hell'] < 0.07 or q['schatten_abgesoffen'] > 0.45:
        g = 1.25 if q['hell'] < 0.05 else 1.15
        return f'eq=gamma={g}:brightness=0.01'
    if q['hell'] > 0.55 or q['lichter_ausgefressen'] > 0.03:
        return 'eq=gamma=0.88:brightness=-0.02'
    return None


def write_report(path, rows, case):
    lines = [f"# Qualitätsbericht {case.get('case_no', '')} – {case.get('case_title', '')}", '',
             '| Szene | Übergang | Hell | Schatten weg | Lichter weg | Schärfe | Flackern | Bewegung | Ergebnis |',
             '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        res = '✓' if r.get('ok') else ('korrigiert: ' + r['korrektur'] if r.get('korrektur') else '⚠ ' + ', '.join(r.get('probleme', [])) + ' → neu rendern')
        if r.get('korrektur') and r.get('probleme'):
            res = f"⚠ {', '.join(r['probleme'])} → korrigiert ({r['korrektur']})"
        lines.append(f"| {r['shot']} | {r.get('uebergang', '')} | {r.get('hell')} | {r.get('schatten_abgesoffen')} | {r.get('lichter_ausgefressen')} | "
                     f"{r.get('schaerfe')} | {r.get('flackern')} | {r.get('bewegung')} | {res} |")
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (path.with_suffix('.json')).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    bad = [r['shot'] for r in rows if not r.get('ok')]
    print(f"Qualität: {len(rows) - len(bad)}/{len(rows)} Szenen ohne Befund" + (f" · auffällig: {', '.join(bad)}" if bad else ''), flush=True)
