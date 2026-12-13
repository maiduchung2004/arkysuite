"""GameWindow.capture() (shared/steam_window.py): phần xử lý sau PrintWindow (cắt vùng game, bỏ kênh alpha, chặn khung
đen, đổi về khung chuẩn) phải cho ra đúng từng điểm ảnh như cách cũ (view [..., :3] rồi resize), trên khung BGRA giả
(không đụng cửa sổ game)."""
from _common import report  # noqa: I001  (_common trước tiên: chặn adb thật)
import steam_window  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402


def old_capture(raw, rect, base_w, base_h):
    """Cách xử lý cũ (trước khi đổi sang cvtColor), giữ lại để so sánh."""
    ox, oy, w, h, _, _ = rect
    img = raw[oy:oy + h, ox:ox + w, :3]
    if img.size == 0 or img.max() < 10:
        return None
    interp = cv2.INTER_AREA if w > base_w else cv2.INTER_LINEAR
    return cv2.resize(img, (base_w, base_h), interpolation=interp)


def window(raw, rect):
    g = steam_window.GameWindow.__new__(steam_window.GameWindow)
    g.alive = lambda: True
    g.minimized = lambda: False
    g.CHECK_OFFSCREEN = False
    g._content_rect = lambda: rect
    g._print_window = lambda cw, ch: raw
    return g


def rect_for(cw, ch):
    """Vùng game 16:9 trong client cw x ch: gọi đúng GameWindow._content_rect với GetClientRect giả."""
    g = steam_window.GameWindow.__new__(steam_window.GameWindow)
    g.hwnd = 0
    real = steam_window.win32gui.GetClientRect
    steam_window.win32gui.GetClientRect = lambda hwnd: (0, 0, cw, ch)
    try:
        return g._content_rect()
    finally:
        steam_window.win32gui.GetClientRect = real


def main():
    rng = np.random.default_rng(7)
    bw, bh = steam_window.GameWindow.BASE_W, steam_window.GameWindow.BASE_H
    results = []
    sizes = ((960, 540), (1280, 720), (1920, 1080), (2560, 1440), (800, 450), (1920, 1200), (2000, 1080))
    for cw, ch in sizes:
        rect = rect_for(cw, ch)
        frames = {
            'ngẫu nhiên': rng.integers(0, 256, (ch, cw, 4), dtype=np.uint8),
            'gần đen (max 9)': rng.integers(0, 10, (ch, cw, 4), dtype=np.uint8),
            'gần đen, alpha 255': np.dstack([rng.integers(0, 10, (ch, cw, 3), dtype=np.uint8),
                                             np.full((ch, cw), 255, np.uint8)]),
            'đen trừ 1 điểm = 10': np.zeros((ch, cw, 4), np.uint8),
        }
        frames['đen trừ 1 điểm = 10'][rect[1] + rect[3] // 2, rect[0] + rect[2] // 2, 1] = 10
        for name, raw in frames.items():
            want = old_capture(raw, rect, bw, bh)
            got = window(raw, rect).capture()
            if want is None or got is None:
                ok = want is None and got is None
                detail = f'cũ={want is None and "None"} mới={got is None and "None"}'
            else:
                ok = (got.dtype == want.dtype and got.shape == want.shape == (bh, bw, 3)
                      and got.flags['C_CONTIGUOUS'] and np.array_equal(got, want))
                detail = f'shape={got.shape} khác={int(np.count_nonzero(got != want)) if got.shape == want.shape else "?"}'
            results.append((f'{cw}x{ch} {name}: giống cách cũ', ok, detail))
    return report(results)


if __name__ == '__main__':
    import sys
    sys.exit(0 if main() else 1)
