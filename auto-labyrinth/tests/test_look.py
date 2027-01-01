import os
import sys
import tkinter as tk
import types
from unittest import mock

import _common

sys.path.append(os.path.join(os.path.dirname(_common.TOOL), 'tests'))
from fakes import look_checks  # noqa: E402
from ui_style import COL_GAP  # noqa: E402
import app  # noqa: E402


def show_run(a):
    a.bot = types.SimpleNamespace(battles=2, morale=None, elapsed=lambda: 30.0, exiting=False, steps=4, progress=lambda: ('', 0.0), result=None,
                                  waiting=False, pause_requested=False, paused=False, thread=None)
    a.state = 'running'
    a.render()


def show_wait(a):
    """The player is called once per wait, also when only the small bar is open."""
    calls = []
    with mock.patch.object(app, 'attention', lambda hwnd, sound: calls.append(sound)):
        for waiting in (True, True, False, True):
            a.bot.waiting = waiting
            a.render()
        a.bot.waiting = False
        a.render()
    return calls


def open_checks(scale):
    root = tk.Tk()
    root.tk.call('tk', 'scaling', 96 / 72 * scale / 100)
    root.attributes('-alpha', 0.01)
    a = app.App(root)
    try:
        results = [(f'{scale} %: {name}', ok, detail)
                   for name, ok, detail in look_checks(a, a.skin.px(COL_GAP), lambda: show_run(a))]
        widths = [(a.history.column(name, 'minwidth'), a.skin.px(width)) for name, _, width in app.HISTORY_COLUMNS]
        results.append((f'{scale} %: cột Lịch sử giãn theo Windows', all(got == want for got, want in widths), str(widths)))
        a.advanced.toggle()
        root.update()
        need, room = root.winfo_reqheight(), a.skin.px(app.TOOL_SIZE[1])
        results.append((f'{scale} %: mở Nâng cao vẫn vừa cửa sổ', need <= room, f'cần {need}, có {room}'))
        a.advanced.toggle()
        a.cfg.sound = True
        calls = show_wait(a)
        results.append((f'{scale} %: chờ người chơi -> gọi một lần mỗi lượt chờ', calls == [True, True], str(calls)))
    finally:
        a.bot, a.state = None, 'idle'
        root.destroy()
    return results


def main():
    app.Hotkey = lambda name, callback: None
    results = open_checks(100) + open_checks(150)
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return bool(results) and all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
