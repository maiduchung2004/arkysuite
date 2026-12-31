"""Import BEFORE app / arb: data and %LOCALAPPDATA% go to a temp folder, GameWindow.find is False and real adb
(adb_open, listening_pids, port_open, detect_emulators) is blocked: extend these guards before testing any
ADB layer change. No fake adb server here (see secret-shop/tests/_adb_fake.py)."""
import atexit
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
sys.path.insert(0, TOOL)
REPO_TESTS = os.path.join(os.path.dirname(TOOL), 'tests')
if REPO_TESTS not in sys.path:
    sys.path.append(REPO_TESTS)
sys.stdout.reconfigure(encoding='utf-8')

TMP = tempfile.mkdtemp(prefix='arb_test_')
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
os.environ['LOCALAPPDATA'] = os.path.join(TMP, 'localappdata')
DATA = os.path.join(TMP, 'data')
LOGS = os.path.join(DATA, 'logs')
SETTINGS = os.path.join(TMP, 'settings.json')

import arb  # noqa: E402
import adb_game  # noqa: E402
import hub_link  # noqa: E402

arb.SETTINGS, arb.LOGS = SETTINGS, LOGS
arb.HISTORY = os.path.join(LOGS, 'history.csv')
arb.DIAG = os.path.join(LOGS, 'diag')
arb.GameWindow.find = lambda self: False


def _no_adb_server(serial, service, timeout=10.0, before_send=None):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


hub_link.TapRight.NAME += f'_test_{os.getpid()}'  # never the name real tools use
adb_game.adb_open = _no_adb_server
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False
adb_game.detect_emulators = lambda processes=None: []
SOUNDS = []
ATTENTION = []


def setup_app():
    import app
    import hotkey
    app.LOGS, app.DATA = LOGS, DATA
    app.Hotkey = lambda name, callback: None
    hotkey.held_key = lambda: None
    app.play_sound = SOUNDS.append
    app.flash_taskbar = lambda hwnd: None
    app.attention = lambda hwnd, sound=True: ATTENTION.append(sound)
    return app


def open_app(settings=None, scaling=None, report_errors=False, hotkey=None):
    """`scaling` is Tk pixels per point (96 dpi = 96 / 72, 150 % = 2.0). `settings=None` keeps the current
    settings.json or defaults."""
    import tkinter as tk
    app = setup_app()
    if hotkey is not None:
        app.Hotkey = hotkey
    if settings is not None:
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(settings, f)
    root = tk.Tk()
    if scaling:
        root.tk.call('tk', 'scaling', scaling)
    root.attributes('-alpha', 0.01)
    if report_errors:
        root.report_callback_exception = app.report_error
    a = app.App(root)
    root.update()
    return a


def report(results):
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return bool(results) and all(ok for _, ok, _ in results)
