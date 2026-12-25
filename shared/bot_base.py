import collections
from datetime import datetime
import glob
import os
import shutil
import time

import cv2
import numpy as np


def template_best(img, tmpl, region):
    """Returns (score, (x, y)); `region` is (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = region
    res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    return float(mx), (loc[0] + x0, loc[1] + y0)


class VisionMixin:
    SCREEN_THRESHOLD = 0.75
    COVERED_BRIGHT = 0.7

    best = staticmethod(template_best)

    def _locate(self, img, name, region):
        """Returns (score, brightness relative to the template, (x, y, w, h) of the best match)."""
        tmpl = self.t[name]
        score, (x, y) = self.best(img, tmpl, region)
        th, tw = tmpl.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / self._tmean[name], (x, y, tw, th)

    def _mark(self, img, name, region):
        """Returns (score, brightness relative to the template)."""
        return self._locate(img, name, region)[:2]

    def _bright_match(self, img, name, region):
        score, bright = self._mark(img, name, region)
        return score >= self.SCREEN_THRESHOLD and bright > self.COVERED_BRIGHT


class WhiteIcon:
    STROKE_KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    STROKE_WHITE = 200
    MIN_HEADROOM = 40
    GREY = 150
    GREY_TO_WHITE = 80

    def __init__(self, tmpl):
        self.shape = tmpl.shape[:2]
        levels = np.pad(tmpl.min(axis=2).astype(np.int32), ((0, 1), (0, 1)), 'edge')
        self.half_steps = [self._half_step(levels, right, down) for down in (0, 1) for right in (0, 1)]

    @classmethod
    def _half_step(cls, levels, right, down):
        h, w = levels.shape
        parts = [levels[y:y + h - 1, x:x + w - 1] for y in range(down + 1) for x in range(right + 1)]
        moved = ((sum(parts) + len(parts) // 2) // len(parts)).astype(np.uint8)
        on_stroke = moved > cls.STROKE_WHITE
        return cls._strokes(moved), on_stroke, float(np.median(moved[on_stroke]))

    @classmethod
    def _strokes(cls, levels):
        behind = cv2.morphologyEx(levels, cv2.MORPH_OPEN, cls.STROKE_KERNEL).astype(np.int32)
        levels = levels.astype(np.int32)
        over_behind = (levels - behind) * 255 // np.maximum(255 - behind, cls.MIN_HEADROOM)
        near_white = np.clip(levels - cls.GREY, 0, cls.GREY_TO_WHITE) * 255 // cls.GREY_TO_WHITE
        return np.minimum(over_behind, near_white).astype(np.uint8)

    def locate(self, img, region):
        """Returns (line shape score, stroke whiteness relative to the template, centre of the match)."""
        x0, y0, x1, y1 = region
        h, w = self.shape
        levels = img[y0:y1, x0:x1].min(axis=2)
        strokes, whole = self._strokes(levels), (0, 0, x1 - x0, y1 - y0)
        looks = [(*template_best(strokes, tmpl, whole), on_stroke, level) for tmpl, on_stroke, level in self.half_steps]
        score, (x, y), on_stroke, level = max(looks, key=lambda look: look[0])
        white = np.median(levels[y:y + h, x:x + w][on_stroke]) / level
        return score, float(white), (x + x0 + w // 2, y + y0 + h // 2)


class DiagBuffer:
    def __init__(self, maxlen, every):
        self.recent = collections.deque(maxlen=maxlen)
        self.every = every
        self.last_at = 0.0
        self.changed_at = None

    def remember(self, img):
        now = time.time()
        if now - self.last_at >= self.every:
            ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                if not self.recent or not np.array_equal(buf, self.recent[-1][1]):
                    self.changed_at = now
                self.recent.append((now, buf))
            self.last_at = now

    def still(self):
        """How long the kept pictures have been identical. A stuck capture, a stuck game and a still screen look the same."""
        if len(self.recent) < 2:
            return 'too few pictures kept to tell if it moves'
        return f'picture still for {self.last_at - self.changed_at:.1f} s'

    def dump(self, folder, keep_root=None, keep_runs=0, newest=0):
        """keep_runs counts only folders with the same first word as `folder`; newest=0 writes every picture kept."""
        frames = list(self.recent)[-newest:]
        if not frames:
            return None
        try:
            os.makedirs(folder, exist_ok=True)
            last = frames[-1][0]
            for i, (ts, buf) in enumerate(frames, 1):
                buf.tofile(os.path.join(folder, f'{i:02d}_{datetime.fromtimestamp(ts):%H%M%S}_{ts - last:+.1f}s.jpg'))
            if keep_root and keep_runs > 0:
                kind = os.path.basename(folder).split('_')[0]
                for old in sorted(glob.glob(os.path.join(keep_root, f'{kind}_*')))[:-keep_runs]:
                    shutil.rmtree(old, ignore_errors=True)
        except OSError:
            return None
        return folder


def prepare_emulator(win, auto_restore, log_fn, t_fn, restore_fn, restored_key):
    prepare = getattr(win, 'prepare', None)
    if not prepare:
        return
    if auto_restore and win.minimized():
        restore_fn(win, lambda: log_fn(t_fn(restored_key), 'warn'))
    try:
        m = prepare()
    except Exception:
        m = None
    if m is not None:
        log_fn(t_fn('log_emu_methods', capture=m.get('capture', 'screencap'), ms=m.get('capture_ms', '?'),
                    touch=m.get('touch', 'input')))
    win.on_fallback = lambda old, new: log_fn(t_fn('log_emu_fallback', old=old, new=new), 'warn')
