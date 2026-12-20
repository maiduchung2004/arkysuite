"""Phần chung của các bài test Auto Repeat Battle. Nhập module này TRƯỚC app / arb:

- dữ liệu tạm: settings.json, logs/, history.csv, diag/ và %LOCALAPPDATA% nằm trong một thư mục tạm, tự xoá khi thoát
  (atexit), không lẫn vào dữ liệu thật của người dùng;
- không bao giờ tìm cửa sổ game thật (GameWindow.find luôn False);
- chặn adb thật (AGENTS.md §2): thay adb_game.adb_open (mọi cổng adb server, mặc định 127.0.0.1:5037), listening_pids,
  port_open và detect_emulators; không có adb server giả (cần thì xem secret-shop/tests/_adb_fake.py). Mọi test chạm
  adb_game / AdbGame / emu_capture / maatouch nhập module này trước tiên; đổi tầng ADB thì thêm chốt chặn vào đây trước
  khi chạy bất kỳ test nào;
- setup_app(): nhập app.py với phím tắt giả (không đăng ký phím thật), âm báo giả (ghi vào SOUNDS), không nháy taskbar,
  không gọi người dùng (attention ghi vào ATTENTION);
- open_app(): mở tool trong một cửa sổ Tk gần như trong suốt; report(): in OK / FAIL từng dòng.
Thư mục tests/ ở gốc repo cũng vào sys.path: `from fakes import FakeHub, sandbox_report`."""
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
sys.stdout.reconfigure(encoding='utf-8')      # in được tiếng Việt cả khi đầu ra bị chuyển sang tệp / ống (pipe)

TMP = tempfile.mkdtemp(prefix='arb_test_')
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
os.environ['LOCALAPPDATA'] = os.path.join(TMP, 'localappdata')     # không đọc / ghi cài đặt thật của cửa sổ chung
DATA = os.path.join(TMP, 'data')
LOGS = os.path.join(DATA, 'logs')
SETTINGS = os.path.join(TMP, 'settings.json')

import arb  # noqa: E402
import adb_game  # noqa: E402  (arb -> i18n đã thêm shared/ vào sys.path)

arb.SETTINGS, arb.LOGS = SETTINGS, LOGS
arb.HISTORY = os.path.join(LOGS, 'history.csv')
arb.DIAG = os.path.join(LOGS, 'diag')
arb.GameWindow.find = lambda self: False     # không bao giờ tìm cửa sổ game thật


def _no_adb_server(serial, service, timeout=10.0):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


adb_game.adb_open = _no_adb_server
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False
adb_game.detect_emulators = lambda processes=None: []
SOUNDS = []                                   # play_sound(ok) của các lần chạy xong (không phát tiếng thật)
ATTENTION = []                                # attention(hwnd, sound): mỗi lần gọi người dùng ghi `sound` (không nháy, không kêu)


def setup_app():
    """app.py với dữ liệu tạm, phím tắt giả, âm báo giả, không nháy nút trên thanh tác vụ, không gọi người dùng."""
    import app
    app.LOGS, app.DATA = LOGS, DATA
    app.Hotkey = lambda name, callback: None
    app.play_sound = SOUNDS.append
    app.flash_taskbar = lambda hwnd: None
    app.attention = lambda hwnd, sound=True: ATTENTION.append(sound)
    return app


def open_app(settings=None, scaling=None, report_errors=False, hotkey=None):
    """Mở tool như main() trong một cửa sổ gần như trong suốt. settings: dict ghi vào settings.json trước (None: giữ file
    hiện có / mặc định). scaling: điểm ảnh mỗi point của Tk (96 dpi = 100 %: 96 / 72; 144 dpi = 150 %: 2.0), đặt trước khi
    dựng giao diện. report_errors: lỗi trong giao diện đi qua app.report_error như bản thật. hotkey: thay lớp Hotkey giả
    mặc định (vd. một hàm báo phím đã bị giữ)."""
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
    """In từng kiểm tra (tên, đạt, chi tiết); True khi có kiểm tra và tất cả đều đạt."""
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return bool(results) and all(ok for _, ok, _ in results)
