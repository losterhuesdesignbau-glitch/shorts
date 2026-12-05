"""2D-Gesichter (Augen/Brauen und Münder) als PNG-Ebenen, frontal auf den Kugelkopf projiziert.
Koordinaten: u = 0.5 + x/(2r), v = 0.5 + z/(2r) (Kopf-Objektraum, Blick nach -Y)."""
from pathlib import Path
from PIL import Image, ImageDraw

S = 1024
OUT = Path(__file__).resolve().parent / 'faces'
INK = (18, 18, 22, 255)


def P(u, v):
    return (u * S, (1 - v) * S)


def _eye(d, u, v, kind, side):
    r = 0.066 * S
    x, y = P(u, v)
    if kind in ('neutral', 'angry', 'sad', 'smug', 'look_l', 'look_r', 'worried'):
        rx, ry = r * 0.62, r * 0.95
        ox = {'look_l': -0.35, 'look_r': 0.35}.get(kind, 0) * r
        d.ellipse((x - rx + ox, y - ry, x + rx + ox, y + ry), fill=INK)
        d.ellipse((x - rx * 0.35 + ox + rx * 0.25, y - ry * 0.55, x + rx * 0.15 + ox + rx * 0.25, y - ry * 0.1), fill=(255, 255, 255, 255))
        if kind == 'smug':   # halb geschlossenes Lid
            d.rectangle((x - r * 1.3, y - ry * 1.6, x + r * 1.3, y - ry * 0.05), fill=(0, 0, 0, 0))
            d.line((x - r * 0.95, y - ry * 0.05, x + r * 0.95, y - ry * 0.05), fill=INK, width=int(S * 0.014))
    elif kind == 'surprised':
        rr = r * 1.05
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(255, 255, 255, 255), outline=INK, width=int(S * 0.012))
        d.ellipse((x - rr * 0.45, y - rr * 0.45, x + rr * 0.45, y + rr * 0.45), fill=INK)
    elif kind in ('happy',):
        d.arc((x - r, y - r * 0.7, x + r, y + r * 1.1), 200, 340, fill=INK, width=int(S * 0.016))
    elif kind in ('sleepy', 'closed'):
        d.arc((x - r, y - r * 1.2, x + r, y + r * 0.4), 20, 160, fill=INK, width=int(S * 0.014))
    elif kind == 'wink':
        if side < 0: _eye(d, u, v, 'neutral', side)
        else: d.arc((x - r, y - r * 0.7, x + r, y + r * 1.1), 200, 340, fill=INK, width=int(S * 0.016))


def _brow(d, u, v, kind, side):
    x, y = P(u, v + 0.1)
    w = 0.06 * S; t = int(S * 0.016)
    if kind == 'angry': d.line((x - w, y - side * w * 0.45 - w * 0.1, x + w, y + side * w * 0.45 - w * 0.1), fill=INK, width=t)
    elif kind in ('sad', 'worried'): d.line((x - w, y + side * w * 0.35, x + w, y - side * w * 0.35), fill=INK, width=t)
    elif kind == 'surprised': d.arc((x - w, y - w * 0.9, x + w, y + w * 0.3), 200, 340, fill=INK, width=t)
    elif kind == 'smug': d.line((x - w, y + side * w * 0.12, x + w, y - side * w * 0.12 - w * 0.1), fill=INK, width=t)
    elif kind in ('neutral', 'happy', 'look_l', 'look_r', 'wink'): d.line((x - w * 0.8, y, x + w * 0.8, y - w * 0.08), fill=INK, width=t)


def eyes(kind, glasses=None):
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for side in (-1, 1):
        u = 0.5 + side * 0.13
        _eye(d, u, 0.56, kind, side); _brow(d, u, 0.565, kind, side)
        if glasses:
            x, y = P(u, 0.56); R = 0.1 * S
            d.ellipse((x - R, y - R, x + R, y + R), outline=glasses, width=int(S * 0.016))
    if glasses:
        a = P(0.5 - 0.065, 0.575); b = P(0.5 + 0.065, 0.575)
        d.arc((a[0], a[1] - 0.03 * S, b[0], b[1] + 0.03 * S), 200, 340, fill=glasses, width=int(S * 0.013))
    return im


def mouth(kind):
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    x, y = P(0.5, 0.37); w = 0.12 * S; t = int(S * 0.017)
    red = (150, 30, 40, 255); tongue = (230, 110, 120, 255)
    if kind == 'smile': d.arc((x - w, y - w * 0.8, x + w, y + w * 0.5), 20, 160, fill=INK, width=t)
    elif kind == 'neutral': d.line((x - w * 0.55, y, x + w * 0.55, y), fill=INK, width=t)
    elif kind == 'frown': d.arc((x - w * 0.8, y, x + w * 0.8, y + w * 0.9), 200, 340, fill=INK, width=t)
    elif kind == 'smirk': d.arc((x - w * 0.2, y - w * 0.6, x + w * 1.0, y + w * 0.35), 30, 150, fill=INK, width=t)
    elif kind in ('open', 'talk_a', 'talk_b', 'grin'):
        h = {'open': 0.55, 'talk_a': 0.35, 'talk_b': 0.6, 'grin': 0.75}[kind]; ww = w * (1.0 if kind != 'talk_a' else 0.7)
        d.chord((x - ww, y - ww * h * 0.6, x + ww, y + ww * h * 1.4), 0, 180, fill=red, outline=INK, width=int(t * 0.8))
        d.ellipse((x - ww * 0.45, y + ww * h * 0.35, x + ww * 0.45, y + ww * h * 0.75), fill=tongue)
        if kind == 'grin': d.rectangle((x - ww * 0.8, y - ww * h * 0.0 + 2, x + ww * 0.8, y + ww * 0.12), fill=(255, 255, 255, 255))
    elif kind == 'oh':
        d.ellipse((x - w * 0.28, y - w * 0.32, x + w * 0.28, y + w * 0.38), fill=red, outline=INK, width=int(t * 0.8))
    return im


EYES = ['neutral', 'happy', 'smug', 'surprised', 'angry', 'sad', 'sleepy', 'wink', 'look_l', 'look_r', 'worried', 'closed']
MOUTHS = ['smile', 'neutral', 'frown', 'smirk', 'open', 'talk_a', 'talk_b', 'grin', 'oh']


def build(glasses_variants=(None,)):
    OUT.mkdir(exist_ok=True)
    for g in glasses_variants:
        tag = '' if g is None else '_g%02x%02x%02x' % g[:3]
        for k in EYES: eyes(k, g).save(OUT / f'eyes_{k}{tag}.png')
    for k in MOUTHS: mouth(k).save(OUT / f'mouth_{k}.png')


if __name__ == '__main__':
    build((None, (236, 64, 140, 255), (30, 30, 34, 255)))
    print(sorted(p.name for p in OUT.glob('*.png'))[:5], len(list(OUT.glob('*.png'))))
