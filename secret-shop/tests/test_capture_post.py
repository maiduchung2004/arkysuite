from _common import report  # noqa: I001
import steam_window  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402


def old_capture(raw, rect, base_w, base_h):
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
    surf = steam_window.DibSurface()
    released = []
    real_memset, real_pw, real_release = steam_window.ctypes.memset, steam_window._user32.PrintWindow, surf.release
    surf.dc, surf.bits, surf.size = 1, 1, (4, 4)
    surf.view = np.full((4, 4, 4), 200, dtype=np.uint8)
    steam_window.ctypes.memset = lambda ptr, val, n: surf.view.fill(val)
    steam_window._user32.PrintWindow = lambda hwnd, dc, flags: 1
    surf.release = lambda: released.append(True)
    try:
        out = surf.grab_view(1, 4, 4)
        cleared_ok = out is not None and int(out.max()) == 0 and not released
        steam_window._user32.PrintWindow = lambda hwnd, dc, flags: 0
        fail_out = surf.grab_view(1, 4, 4)
        release_ok = fail_out is None and released == [True]
    finally:
        steam_window.ctypes.memset, steam_window._user32.PrintWindow, surf.release = real_memset, real_pw, real_release
    results.append(('DibSurface xoá trắng buffer trước PrintWindow', cleared_ok, ''))
    results.append(('DibSurface giải phóng surface khi PrintWindow thất bại', release_ok, str(released)))
    base = [(0, 0, 100, 100)]
    half = steam_window._subtract_rect(base, (0, 0, 50, 100))
    rect_ok = (steam_window._subtract_rect(base, (200, 200, 300, 300)) == base
               and steam_window._subtract_rect(base, (0, 0, 100, 100)) == []
               and steam_window._subtract_rect(half, (50, 0, 100, 100)) == []
               and len(steam_window._subtract_rect(base, (20, 20, 80, 80))) == 4)
    results.append(('_subtract_rect trừ vùng bị che đúng', rect_ok, ''))
    return report(results)


if __name__ == '__main__':
    import sys
    sys.exit(0 if main() else 1)
