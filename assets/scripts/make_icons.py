"""Light theme icons ({name}_light_{n}.png): the source shadow is replaced by one shared shadow, so silver
icons do not fade on a light background.
Needs OpenCV and Edge (renders SVG): draft-helper/.venv/Scripts/python.exe assets/scripts/make_icons.py"""
import os
import re

import cv2
import numpy as np

import make_logo

HERE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SIZES = (28, 32, 40, 48)
TOOLS = ('shop', 'repeat', 'draft', 'gear', 'forge', 'labyrinth', 'arena')
SHARPEN = {28: 0.35, 32: 0.3, 40: 0.2, 48: 0.15}
PAD = 3
SHADOW, SHADOW_ALPHA = (68, 56, 43), 0.84
RIM, RIM_ALPHA = (42, 34, 26), 0.92
HALO = 0.01


def source(name):
    """BGRA float (premultiplied alpha) of the source picture, cropped to the drawn part (shadow included)."""
    path = os.path.join(HERE, 'assets', 'glyphs', name)
    if os.path.exists(path + '.svg'):
        with open(path + '.svg', encoding='utf-8') as f:
            im = make_logo.render(re.sub(r'width="\d+" height="\d+"', f'width="{make_logo.S}" height="{make_logo.S}"', f.read(), count=1))
    else:
        im = cv2.imdecode(np.fromfile(path + '.png', np.uint8), cv2.IMREAD_UNCHANGED)
    im = im.astype(np.float32)
    ys, xs = np.nonzero(im[..., 3] > 8)
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    im[..., :3] *= im[..., 3:] / 255
    return im


def without_halo(picture):
    a = picture[..., 3] / 255
    lum = (picture[..., :3] / np.maximum(a[..., None], 1e-3)).mean(axis=2)
    bright = ((a > 0.5) & (lum > 110)).astype(np.uint8)
    r = max(1, round(HALO * max(picture.shape[:2])))
    keep = cv2.dilate(bright, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(np.float32)
    return picture * np.clip(cv2.GaussianBlur(keep, (0, 0), max(0.5, r / 3)), 0, 1)[..., None]


def has_dark_outline(picture):
    a = picture[..., 3] / 255
    lum = (picture[..., :3] / np.maximum(a[..., None], 1e-3)).mean(axis=2)
    return bool(((a > 0.3) & (lum <= 110)).any())


def icon(picture, n, light=False, rim=False):
    h, w = picture.shape[:2]
    k = n / max(h, w)
    size = max(1, round(w * k)), max(1, round(h * k))
    small = cv2.resize(picture, size, interpolation=cv2.INTER_AREA)
    blur = cv2.GaussianBlur(small, (0, 0), 0.7)
    small = small + SHARPEN[n] * (small - blur)
    small[..., 3] = small[..., 3].clip(0, 255)
    small[..., :3] = small[..., :3].clip(0, small[..., 3:])
    canvas = n + 2 * PAD
    out = np.zeros((canvas, canvas, 4), np.float32)
    y, x = (canvas - size[1]) // 2, (canvas - size[0]) // 2
    if n == 28 and y + size[1] > canvas - 4:
        y = max(0, canvas - size[1] - 4)
    out[y:y + size[1], x:x + size[0]] = small
    if light:
        base_a = out[..., 3].copy()
        if rim:
            rim_a = cv2.dilate(base_a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))) / 255 * RIM_ALPHA
            rim_layer = np.dstack([np.array(RIM, np.float32) * rim_a[..., None], rim_a * 255])
            out = out + rim_layer * (1 - out[..., 3:] / 255)
        spread = cv2.dilate(base_a, np.ones((3, 3), np.uint8))
        shifted = np.zeros_like(spread)
        shifted[1:] = spread[:-1]
        shade = cv2.GaussianBlur(shifted, (0, 0), 0.7) / 255 * SHADOW_ALPHA
        under = np.dstack([np.array(SHADOW, np.float32) * shade[..., None], shade * 255])
        out = out + under * (1 - out[..., 3:] / 255)
    out[..., :3] /= np.maximum(out[..., 3:] / 255, 1e-3)
    return out.round().clip(0, 255).astype(np.uint8)


if __name__ == '__main__':
    for name in TOOLS:
        picture = source(name)
        plain = without_halo(picture)
        need_rim = not has_dark_outline(plain)
        for n in SIZES:
            cv2.imencode('.png', icon(picture, n))[1].tofile(os.path.join(HERE, 'assets', f'{name}_{n}.png'))
            cv2.imencode('.png', icon(plain, n, light=True, rim=need_rim))[1].tofile(
                os.path.join(HERE, 'assets', f'{name}_light_{n}.png'))
