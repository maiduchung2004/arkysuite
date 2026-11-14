"""Ghim cửa sổ game qua giao diện: bỏ ghim / đóng tool trả về đúng trạng thái ban đầu (cửa sổ Tk giả)."""
import ctypes
import os
import sys
import tempfile
import tkinter as tk

from _common import e7bot, report
import app


def check(originally_topmost):
    game = tk.Toplevel()
    game.geometry('300x200+50+50')
    game.attributes('-topmost', originally_topmost)
    game.update()
    hwnd = ctypes.windll.user32.GetParent(game.winfo_id())
    app.SETTINGS = os.path.join(tempfile.mkdtemp(), 'settings.json')
    app.App.setup_hotkey = lambda self, *a: True
    app.GameWindow.find = lambda self: setattr(self, 'hwnd', hwnd) or True
    a = app.App()
    out = []
    a.pin_var.set(True)
    a.apply_pin()
    out.append(a.window.is_topmost() is True)
    a.pin_var.set(False)
    a.apply_pin()
    out.append(a.window.is_topmost() == originally_topmost)
    a.pin_var.set(True)
    a.apply_pin()
    a.on_close()
    out.append(e7bot.GameWindow.is_topmost(type('W', (), {'hwnd': hwnd})()) == originally_topmost)
    game.destroy()
    return out


def main():
    root = tk.Tk()
    root.withdraw()
    results = []
    real_find = app.GameWindow.find
    try:
        for original in (False, True):
            on, off, closed = check(original)
            results.append((f'game ban đầu topmost={original}: ghim -> trên cùng', on, ''))
            results.append((f'game ban đầu topmost={original}: bỏ ghim -> trả về như cũ', off, ''))
            results.append((f'game ban đầu topmost={original}: đóng tool -> trả về như cũ', closed, ''))
    finally:
        app.GameWindow.find = real_find         # các test sau dùng lại hàm tìm cửa sổ thật
    root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
