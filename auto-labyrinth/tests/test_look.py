"""Giao diện Auto Labyrinth trên cửa sổ Tk thật (dữ liệu tạm, không đụng tới game, adb hay phím tắt thật): hai cột, dải nút
dưới nhật ký / lịch sử và thẻ số liệu giống các tool khác (tests/fakes.py look_checks)."""
import os
import sys
import tkinter as tk
import types

import _common

sys.path.append(os.path.join(os.path.dirname(_common.TOOL), 'tests'))
from fakes import look_checks  # noqa: E402
from ui_style import COL_GAP  # noqa: E402
import app  # noqa: E402


def show_run(a):
    """Cho các thẻ hiện số như khi đang chạy, với bot giả; bot chưa đọc được Morale nên thẻ đó vẫn trống."""
    a.bot = types.SimpleNamespace(battles=2, morale=None, elapsed=lambda: 30.0, exiting=False, steps=4, result=None,
                                  waiting=False, pause_requested=False, paused=False, thread=None)
    a.state = 'running'
    a.render()


def main():
    app.Hotkey = lambda name, callback: None
    root = tk.Tk()
    root.attributes('-alpha', 0.01)
    a = app.App(root)
    try:
        results = look_checks(a, a.skin.px(COL_GAP), lambda: show_run(a))
    finally:
        a.bot, a.state = None, 'idle'
        root.destroy()
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return bool(results) and all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
