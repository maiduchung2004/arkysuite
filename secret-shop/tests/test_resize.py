"""GameWindow.set_client_size / set_topmost trên một cửa sổ Tk giả (không đụng tới game)."""
import ctypes
import sys
import time
import tkinter as tk

import win32api
import win32con
import win32gui

from _common import e7bot, report


def main():
    root = tk.Tk()
    root.geometry('800x450+20000+20000')         # đặt ngoài màn hình: tool phải kéo vào trong
    root.update()
    win = e7bot.GameWindow()
    win.hwnd = ctypes.windll.user32.GetParent(root.winfo_id())

    def pump():
        for _ in range(5):
            root.update()
            time.sleep(0.03)

    def state():
        pump()
        left, top, right, bottom = win32gui.GetWindowRect(win.hwnd)
        monitor = win32api.MonitorFromWindow(win.hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        work = win32api.GetMonitorInfo(monitor)['Work']
        inside = left >= work[0] and top >= work[1] and right <= work[2] and bottom <= work[3]
        return tuple(win32gui.GetClientRect(win.hwnd)[2:]), inside

    results = []
    try:
        for w, h in ((1280, 720), (1600, 900)):
            err = win.set_client_size(w, h)
            size, inside = state()
            results.append((f'đổi thành {w}x{h}', err is None and size == (w, h) and inside,
                            f'lỗi={err} client={size} trong màn hình={inside}'))
        for on in (True, False):
            ok = win.set_topmost(on)
            pump()
            results.append((f'ghim lên trên cùng = {on}', ok and win.is_topmost() == on, f'is_topmost={win.is_topmost()}'))
        err = win.set_client_size(20000, 12000)
        results.append(('quá lớn so với màn hình -> báo lỗi', err == 'size_fail_too_big', f'lỗi={err}'))
        # màn hình nhỏ (giả lập vùng làm việc 1366x728 / 1280x760 / 1024x728): tự dùng cỡ 16:9 lớn nhất vừa màn hình
        real_info = win32api.GetMonitorInfo
        left, top, right, bottom = win32gui.GetWindowRect(win.hwnd)
        _, _, cw, ch = win32gui.GetClientRect(win.hwnd)
        fw, fh = right - left - cw, bottom - top - ch       # viền + thanh tiêu đề (16x39 ở 100%)

        def biggest(ww, wh):
            fit = min(ww - fw, (wh - fh) * 16 // 9)
            fit -= fit % 16
            return (fit, fit * 9 // 16) if fit >= e7bot.MIN_SHARP_W else None
        for work in ((1366, 728), (1280, 760), (950 + fw, 728)):
            want = biggest(*work)
            win32api.GetMonitorInfo = lambda m, wk=work: {'Work': (0, 0) + wk, 'Monitor': (0, 0) + wk}
            try:
                err = win.set_client_size(1280, 720, shrink=True)
            finally:
                win32api.GetMonitorInfo = real_info
            size, _ = state()
            ok = (err is None and size == want) if want else err == 'size_fail_too_big'
            results.append((f'vùng làm việc {work[0]}x{work[1]}: tự thu về {want or "báo lỗi (dưới 960px)"}', ok,
                            f'lỗi={err} client={size}'))
        root.iconify()
        pump()
        err = win.set_client_size(1280, 720)
        results.append(('đang thu nhỏ -> mở lại rồi đổi', err is None and state()[0] == (1280, 720), f'lỗi={err}'))
        root.overrideredirect(True)
        pump()
        err = win.set_client_size(1280, 720)
        results.append(('không có viền (giống fullscreen) -> báo lỗi', err == 'size_fail_fullscreen', f'lỗi={err}'))
    finally:
        root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
