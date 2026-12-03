"""Story-Clip „NEW VIDEO“ (Lukas 03.12.): kurzer Ausschnitt vom Anfang des Videos + Titel,
für Instagram-Story (und Snapchat-Story, sobald angebunden).

Wird im Publisher aus dem schon geladenen Video gebaut (ffmpeg + Pillow) – kein Extra-Render.
Abschalten: Env VF_STORIES=0.   Länge: VF_STORY_SECONDS (Standard 10).

Lokal testen:  python -m vf.story video.mp4 "Noah Tries to Build a Snowman ⛄" out.mp4
"""
import os
import re
import subprocess
import sys
from pathlib import Path

FONT = Path(__file__).with_name('assets') / 'Poppins-Bold.ttf'
W, H = 1080, 1920


def enabled():
    return os.environ.get('VF_STORIES', '1') not in ('0', 'nein', 'false', '')


def clean_title(t):
    t = re.sub(r'[^\w\s\'’!?.,:&%#\-–…]', '', t or '', flags=re.UNICODE)   # Emojis raus (Font kann sie nicht)
    return re.sub(r'\s+', ' ', t).strip(' -–') or 'New video'


def _wrap(draw, text, font, maxw):
    lines, cur = [], ''
    for w in text.split():
        nxt = (cur + ' ' + w).strip()
        if draw.textlength(nxt, font=font) <= maxw or not cur:
            cur = nxt
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines


def overlay(title, out_png):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # leichter Verlauf oben/unten, damit Text immer lesbar ist
    for y in range(520):
        a = int(170 * (1 - y / 520) ** 1.4)
        d.line([(0, y), (W, y)], fill=(0, 0, 0, a)); d.line([(0, H - 1 - y), (W, H - 1 - y)], fill=(0, 0, 0, a))
    # Badge NEW VIDEO
    fb = ImageFont.truetype(str(FONT), 92)
    bw = d.textlength('NEW VIDEO', font=fb) + 90
    x0, y0 = (W - bw) / 2, 150
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + 140], radius=70, fill=(255, 45, 85, 255))
    d.text((W / 2, y0 + 70), 'NEW VIDEO', font=fb, fill='white', anchor='mm')
    # Titel (max. 3 Zeilen, Schrift schrumpft bei Bedarf)
    t = clean_title(title)
    for size in (78, 70, 62, 54, 48):
        ft = ImageFont.truetype(str(FONT), size)
        lines = _wrap(d, t, ft, W - 140)
        if len(lines) <= 3: break
    lines = lines[:3]
    y = y0 + 190
    for ln in lines:
        d.text((W / 2, y), ln, font=ft, fill='white', anchor='ma', stroke_width=6, stroke_fill='black')
        y += int(size * 1.18)
    # unten: Hinweis
    fs = ImageFont.truetype(str(FONT), 60)
    d.text((W / 2, H - 230), 'Watch the full video now', font=fs, fill=(255, 214, 10, 255), anchor='mm', stroke_width=5, stroke_fill='black')
    d.text((W / 2, H - 150), 'link on my profile', font=ImageFont.truetype(str(FONT), 46), fill='white', anchor='mm', stroke_width=4, stroke_fill='black')
    im.save(out_png)
    return out_png


def make(src, title, out, seconds=None):
    """Baut den Story-Clip. Gibt Pfad zurück oder wirft Exception (Aufrufer fängt ab)."""
    seconds = float(seconds or os.environ.get('VF_STORY_SECONDS', '10'))
    out = Path(out)
    png = overlay(title, out.with_suffix('.png'))
    fade = max(0.0, seconds - 0.6)
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-t', f'{seconds}', '-i', str(src), '-loop', '1', '-t', f'{seconds}', '-i', str(png),
           '-filter_complex',
           f'[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30[v];'
           f'[1:v]format=rgba,fade=in:st=0:d=0.4:alpha=1[o];[v][o]overlay=0:0,format=yuv420p[vo];'
           f'[0:a]afade=out:st={fade}:d=0.6[ao]',
           '-map', '[vo]', '-map', '[ao]', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
           '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', '-t', f'{seconds}', str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f'Story-Clip ffmpeg: {r.stderr[-300:]}')
    return out


if __name__ == '__main__':
    print(make(sys.argv[1], sys.argv[2], sys.argv[3]))
