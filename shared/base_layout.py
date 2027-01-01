"""Base frame geometry for captures of any landscape size (the game draws by these rules from 1:1 to 32:9).
to_base(): ~16:9 -> 960x540; narrower keeps the middle 16:9 band; wider keeps its ratio at height 540.
layout(): horizontal shift of the left / centre / right anchor groups on a to_base() image; shift_reg / shift_pt apply it.
BaseEmuWindow._to_device() is the inverse of to_base().
"""
from __future__ import annotations

import cv2
import numpy as np

from adb_game import AdbError, AdbGame
from base_frame import BASE_H, BASE_W, MAX_CONTENT_W

RATIO_TOL = 0.02


def to_base(img, device=None):
    """`device`: (w, h) of the device screen. A window capture of it is off by a rounded pixel; taking the shape from the
    device gives every picture and _to_device() the same base width."""
    h, w = img.shape[:2]
    dw, dh = device if device and device[0] else (w, h)
    if dw / dh < BASE_W / BASE_H - RATIO_TOL:
        band = round(h * dw * BASE_H / (dh * BASE_W))
        y0 = (h - band) // 2
        img = img[y0:y0 + band]
        h = band
    size = (round(dw * BASE_H / dh), BASE_H) if dw / dh > BASE_W / BASE_H + RATIO_TOL else (BASE_W, BASE_H)
    if (w, h) == size:
        return img
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if h > BASE_H else cv2.INTER_LINEAR)


def layout(img):
    """Returns (dx_l, dx_c, dx_r): x offsets of the left / centre / right anchored groups on a to_base() image."""
    bw = img.shape[1]
    bar = max(0, (bw - MAX_CONTENT_W) // 2)
    return bar, (bw - BASE_W) // 2, (bw - bar) - BASE_W


def shift_reg(region, dx, bw):
    x0, y0, x1, y1 = region
    return max(0, x0 + dx), y0, min(bw, x1 + dx), y1


def shift_pt(point, dx):
    return point[0] + dx, point[1]


def load_frame(path):
    """Takes raw multi-size captures or old 966x543 frames; None if unreadable.
    Reads via numpy: cv2.imread cannot open paths with Vietnamese letters."""
    try:
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, ValueError):
        return None
    return None if img is None else to_base(img)


class BaseEmuWindow(AdbGame):
    def _scale(self, img):
        return to_base(img, self.size)

    def _to_device(self, bx, by):
        w, h = self.size
        if not w:
            self.capture_raw()
            w, h = self.size
        if not w:
            raise AdbError('no screen size')
        if w / h < BASE_W / BASE_H - RATIO_TOL:
            band = round(w * BASE_H / BASE_W)
            y0 = (h - band) // 2
            return int(round(bx * w / BASE_W)), y0 + int(round(by * band / BASE_H))
        if w / h > BASE_W / BASE_H + RATIO_TOL:
            bw = round(w * BASE_H / h)
            return int(round(bx * w / bw)), int(round(by * h / BASE_H))
        return int(round(bx * w / BASE_W)), int(round(by * h / BASE_H))
