"""Blocks real adb (AGENTS.md §2): import first in any test touching adb_game / AdbGame / emu_capture / maatouch.
Replaces adb_game.adb_open, listening_pids, port_open; for a server use real_adb_open with _adb_fake.py (both
Secret Shop only). When the ADB layer changes, add the guard here before running any test."""
import atexit
import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CALIB = os.path.join(ROOT, 'calib')
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import shop  # noqa: E402

SHARED = os.path.join(os.path.dirname(ROOT), 'shared')
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import adb_game  # noqa: E402
import hub_link  # noqa: E402
from build_assets import load_frame  # noqa: E402


def calib_frame(*path):
    """calib/ image scaled to BASE_W x BASE_H as the bot captures (INTER_AREA). Never write back into calib/."""
    return load_frame(os.path.join(CALIB, *path))

REPO_TESTS = os.path.join(os.path.dirname(ROOT), 'tests')
if REPO_TESTS not in sys.path:
    sys.path.append(REPO_TESTS)

if not hasattr(adb_game, 'real_adb_open'):
    adb_game.real_adb_open = adb_game.adb_open


def _no_adb_server(serial, service, timeout=10.0, before_send=None):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


hub_link.TapRight.NAME += f'_test_{os.getpid()}'  # never the name real tools use
adb_game.adb_open = _no_adb_server
if not hasattr(adb_game, 'real_listening_pids'):
    adb_game.real_listening_pids = adb_game.listening_pids
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False


class Done(Exception):
    pass


class FakeWindow:
    def __init__(self, top, bottom, start='bottom'):
        self.frames = {'top': calib_frame(top), 'bottom': calib_frame(bottom)}
        self.pos = start
        self.clicks = []

    def alive(self):
        return True

    def minimized(self):
        return False

    def offscreen(self):
        return False

    def content_width(self):
        return shop.BASE_W

    def capture(self):
        time.sleep(0.017)
        return self.frames[self.pos].copy()

    def wheel(self, x, y, notches):
        self.pos = 'top' if notches > 0 else 'bottom'

    def drag(self, *args):
        pass

    def click(self, x, y, hold=shop.CLICK_HOLD, before_down=None):
        self.clicks.append((x, y))
        raise Done()


def scratch():
    d = tempfile.mkdtemp(prefix='ss_test_')
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def lock(path):
    """Opens like Excel: others may read but not write / replace / delete. Close the handle with .Close()."""
    import win32con
    import win32file
    return win32file.CreateFile(path, win32con.GENERIC_READ, win32file.FILE_SHARE_READ, None,
                                win32con.OPEN_EXISTING, 0, None)


def widgets(w):
    yield w
    for child in w.winfo_children():
        yield from widgets(child)


def temp_logs():
    shop.LOGS = scratch()
    return shop.LOGS


def ui_data(settings=None):
    import app
    import hotkey
    hotkey.held_key = lambda: None
    data = scratch()
    shop.LOGS = os.path.join(data, 'logs')
    app.SETTINGS = os.path.join(data, 'settings.json')
    if settings is not None:
        with open(app.SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(settings, f)
    if not hasattr(app.App, 'real_setup_hotkey'):
        app.App.real_setup_hotkey = app.App.setup_hotkey
    app.App.setup_hotkey = lambda self, *a: True
    app.detect_emulators = lambda: []
    if not hasattr(app.AdbGame, 'real_find'):
        app.AdbGame.real_find = app.AdbGame.find
    app.AdbGame.find = lambda self, emulators=None: False
    import report
    report._prompts.clear()
    return data


def pump(root, secs=0.2):
    end = time.time() + secs
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def report(results):
    """results: [(name, passed, detail)]. Prints them; returns True if all passed."""
    for name, ok, detail in results:
        print(f'  {"PASS" if ok else "FAIL"}  {name}' + (f'  ({detail})' if detail else ''))
    return all(ok for _, ok, _ in results)
