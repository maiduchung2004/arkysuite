"""Block real ADB before Draft Helper imports its emulator backend."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'shared'))
import adb_game  # noqa: E402


def _no_adb(*args, **kwargs):
    raise AssertionError('Draft Helper tests must not use real ADB')


adb_game.adb_open = _no_adb
adb_game.run_adb = _no_adb
adb_game.port_open = _no_adb
adb_game.listening_pids = lambda: {}
adb_game.detect_emulators = lambda processes=None: []
