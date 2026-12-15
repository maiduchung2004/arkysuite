"""Thành phần lõi dùng chung giữa các bot tự động (Secret Shop, Auto Repeat Battle, Idle Forge)."""
import collections
from datetime import datetime
import glob
import os
import shutil
import time

import cv2


def template_best(img, tmpl, region):
    """So khớp mẫu TM_CCOEFF_NORMED trong `region` (x0, y0, x1, y1) -> (score, (x, y))."""
    x0, y0, x1, y1 = region
    res = cv2.matchTemplate(img[y0:y1, x0:x1], tmpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    return float(mx), (loc[0] + x0, loc[1] + y0)


class VisionMixin:
    """Các phương thức so khớp ảnh mẫu và độ sáng dùng chung giữa arb.py và forge.py."""
    SCREEN_THRESHOLD = 0.75
    COVERED_BRIGHT = 0.7

    best = staticmethod(template_best)

    def _locate(self, img, name, region):
        """(độ khớp, độ sáng so với ảnh mẫu, (x, y, rộng, cao) chỗ khớp nhất)."""
        tmpl = self.t[name]
        score, (x, y) = self.best(img, tmpl, region)
        th, tw = tmpl.shape[:2]
        return score, img[y:y + th, x:x + tw].mean() / self._tmean[name], (x, y, tw, th)

    def _mark(self, img, name, region):
        """(độ khớp, độ sáng so với ảnh mẫu)."""
        return self._locate(img, name, region)[:2]

    def _bright_match(self, img, name, region):
        score, bright = self._mark(img, name, region)
        return score >= self.SCREEN_THRESHOLD and bright > self.COVERED_BRIGHT


class DiagBuffer:
    """Bộ đệm vòng lưu ~15 giây khung hình JPEG gần nhất để xuất khi dừng vì lỗi."""

    def __init__(self, maxlen, every):
        self.recent = collections.deque(maxlen=maxlen)
        self.every = every
        self.last_at = 0.0

    def remember(self, img):
        now = time.time()
        if now - self.last_at >= self.every:
            ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                self.recent.append((now, buf))
            self.last_at = now

    def dump(self, folder, keep_root=None, keep_runs=0):
        frames = list(self.recent)
        if not frames:
            return None
        try:
            os.makedirs(folder, exist_ok=True)
            last = frames[-1][0]
            for i, (ts, buf) in enumerate(frames, 1):
                buf.tofile(os.path.join(folder, f'{i:02d}_{datetime.fromtimestamp(ts):%H%M%S}_{ts - last:+.1f}s.jpg'))
            if keep_root and keep_runs > 0:
                for old in sorted(glob.glob(os.path.join(keep_root, 'run_*')))[:-keep_runs]:
                    shutil.rmtree(old, ignore_errors=True)
        except OSError:
            return None
        return folder


def prepare_emulator(win, auto_restore, log_fn, t_fn, restore_fn, restored_key):
    """Chuẩn bị giả lập trước khi vòng lặp chạy (chọn cách chụp/bấm nhanh, mở lại nếu bị thu nhỏ)."""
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
