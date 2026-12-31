"""Import first to isolate local application data and block real ADB in tests."""

import atexit
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent / 'shared')]

temp = TemporaryDirectory(prefix='arena_test_')
atexit.register(temp.cleanup)
os.environ['LOCALAPPDATA'] = temp.name
os.environ['ARKYSUITE_USAGE_DIR'] = temp.name

import adb_game
import hub_link


def no_adb(*args, **kwargs):
    raise adb_game.AdbServerDown('Arena tests cannot access real ADB')


hub_link.TapRight.NAME += f'_test_{os.getpid()}'  # never the name real tools use
adb_game.adb_open = no_adb
adb_game.run_adb = no_adb
adb_game.detect_emulators = lambda processes=None: []
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False
