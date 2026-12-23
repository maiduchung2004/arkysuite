"""Block real ADB before Draft Helper imports its emulator backend."""

import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'shared'))
import adb_game  # noqa: E402


def _no_adb(*args, **kwargs):
    raise AssertionError('Draft Helper tests must not use real ADB')


adb_game.adb_open = _no_adb
adb_game.run_adb = _no_adb
adb_game.port_open = _no_adb
adb_game.listening_pids = lambda: {}
adb_game.detect_emulators = lambda processes=None: []


def widened(img, width=2400, inset=16):
    """A 16:9 draft picture spread out like on a wider 1080p screen, with side bars of `inset` pixels."""
    source, middle = cv2.resize(img, (1920, 1080), interpolation=cv2.INTER_AREA), (width - 800) // 2
    out = np.full((1080, width, 3), 20, np.uint8)
    out[:, inset:480 + inset] = source[:, :480]
    out[:, middle:middle + 800] = source[:, 560:1360]
    out[:, width - 640 - inset:width - inset] = source[:, 1280:]
    return out
