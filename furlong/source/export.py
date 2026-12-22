"""Turns the PNG renders into the WebP files the page loads (needs Pillow and numpy).
Usage: python export.py <renders-dir> <img-dir>"""
import os, sys
import numpy as np
from PIL import Image

src, dst = sys.argv[1:3]
WIDTHS = {'pack70': (2400, 1200), 'pack84': (2400, 1200), 'pack100': (2400, 1200), 'cigarette': (2600, 1300), 'leaf': (2400, 1200)}


def feather(im):
    """Fade the floor shadow out before the image edge. Only shadow pixels (black, see-through) are touched."""
    a = np.asarray(im).astype(float)
    h, w = a.shape[:2]
    x, y = np.minimum(np.arange(w), np.arange(w)[::-1]) / (w * .1), np.arange(h)[::-1] / (h * .12)
    edge = np.clip(x, 0, 1)[None, :] * np.clip(y, 0, 1)[:, None]
    edge = edge * edge * (3 - 2 * edge)
    floor = 1 - np.clip((a[..., 3] - 190) / 60, 0, 1)
    alpha = np.clip((a[..., 3] - 14 * floor) / (255 - 14 * floor), 0, 1) * 255
    a[..., 3] = alpha * (1 - floor + floor * edge)
    return Image.fromarray(a.round().astype('uint8'))


def lift(im, gain=1.13):
    """Bring the renders up to the brightness of the flat artwork, leaving transparency alone."""
    a = np.asarray(im).astype(float)
    a[..., :3] = np.clip(a[..., :3] * gain, 0, 255)
    return Image.fromarray(a.round().astype('uint8'))


for name, widths in WIDTHS.items():
    path = os.path.join(src, name + '.png')
    if not os.path.exists(path):
        continue
    im = Image.open(path).convert('RGB' if name == 'leaf' else 'RGBA')
    if name.startswith('pack'):
        im = lift(feather(im))
    for w in widths:
        out = im if im.width == w else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        out.save(os.path.join(dst, f'{name}-{w}.webp'), quality=86, method=6)

lid = sorted(f for f in os.listdir(src) if f.startswith('lid-'))
os.makedirs(os.path.join(dst, 'lid'), exist_ok=True)
for f in lid:
    lift(Image.open(os.path.join(src, f)).convert('RGBA')).save(os.path.join(dst, 'lid', f[4:6] + '.webp'), quality=78, method=6)
