"""Phần chung của các bài test Auto Labyrinth. Nhập module này TRƯỚC app / laby:

- dữ liệu tạm: ARKYSUITE_DATA (settings.json, logs/, captures/) và %LOCALAPPDATA% nằm trong một thư mục tạm, tự xoá khi
  thoát (atexit), không lẫn vào dữ liệu thật của người dùng;
- chặn adb thật TRƯỚC khi nhập laby (laby / app nhập thẳng tên từ adb_game: `from adb_game import ...`): adb_open,
  listening_pids, port_open, detect_emulators; không bật ADB của BlueStacks, không mở lại cửa sổ giả lập;
- không bao giờ tìm cửa sổ game thật (GameWindow.find luôn False; REAL_FIND giữ hàm thật cho bài test có giả Win32)."""
import atexit
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
sys.path.insert(0, TOOL)
SHARED = os.path.join(os.path.dirname(TOOL), 'shared')
if SHARED not in sys.path:
    sys.path.append(SHARED)
sys.stdout.reconfigure(encoding='utf-8')      # in được tiếng Việt cả khi đầu ra bị chuyển sang tệp / ống (pipe)

TMP = tempfile.mkdtemp(prefix='al_test_')
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
os.environ['LOCALAPPDATA'] = os.path.join(TMP, 'localappdata')     # không đọc / ghi cài đặt thật của cửa sổ chung
DATA = os.path.join(TMP, 'data')
os.environ['ARKYSUITE_DATA'] = DATA                                  # laby.DATA / LOGS / SETTINGS đọc biến này lúc nhập

import adb_game  # noqa: E402  (chặn trước khi laby / app nhập tên từ nó)


def _no_adb_server(serial, service, timeout=10.0):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


def _no_bluestacks_adb(*args, **kwargs):
    raise AssertionError('tests never change the BlueStacks config')


def _no_restore(win, on_restored=None):
    raise AssertionError('tests never restore a real emulator window')


adb_game.adb_open = _no_adb_server
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False
adb_game.detect_emulators = lambda processes=None: []
adb_game.enable_bluestacks_adb = _no_bluestacks_adb
adb_game.restore_emulator = _no_restore

import laby  # noqa: E402

assert laby.DATA == DATA, (laby.DATA, DATA)
laby.restore_emulator = _no_restore
REAL_FIND = laby.GameWindow.find
laby.GameWindow.find = lambda self: False     # không bao giờ tìm cửa sổ game thật
