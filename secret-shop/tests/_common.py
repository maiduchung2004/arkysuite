"""Dùng chung cho các test: đường dẫn tool, cửa sổ game giả lập bằng ảnh trong calib/, chuẩn bị test giao diện.

Chặn adb thật (AGENTS.md §2): mọi test chạm adb_game / AdbGame / emu_capture / maatouch phải nhập module này trước tiên.
Module thay adb_game.adb_open (mọi cổng adb server, mặc định 127.0.0.1:5037), listening_pids và port_open. Test cần adb
server thì chỉ dùng adb_game.real_adb_open trỏ vào server giả tests/_adb_fake.py (hai thứ này chỉ có ở Secret Shop).
Đổi tầng ADB thì thêm chốt chặn vào đây trước khi chạy bất kỳ test nào."""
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

import e7bot  # noqa: E402

SHARED = os.path.join(os.path.dirname(ROOT), 'shared')
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import adb_game  # noqa: E402
from build_assets import load_frame  # noqa: E402


def calib_frame(*path):
    """Ảnh trong calib/ đã thu về khung chuẩn BASE_W x BASE_H như bot chụp (INTER_AREA). Ảnh calib cũ lưu ở khung 966x543,
    ảnh calib/epic_seven_1.0.1053 ở cỡ cửa sổ thật; không bao giờ ghi lại vào calib/."""
    return load_frame(os.path.join(CALIB, *path))

# tests/ ở gốc repo: đồ giả dùng chung (fakes.FakeHub, fakes.sandbox_report)
REPO_TESTS = os.path.join(os.path.dirname(ROOT), 'tests')
if REPO_TESTS not in sys.path:
    sys.path.append(REPO_TESTS)

if not hasattr(adb_game, 'real_adb_open'):
    adb_game.real_adb_open = adb_game.adb_open      # hàm thật, cho test nói chuyện với adb server giả (_adb_fake)


def _no_adb_server(serial, service, timeout=10.0):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


# Không test nào nói chuyện với adb server thật: giả lập có thể đang chạy trên máy chạy test (07/12: một test cũ chưa chặn
# đường này đã bấm thật vào LDPlayer). Báo "không có server", chưa gửi gì, nên AdbGame dùng run_adb / subprocess giả của test
adb_game.adb_open = _no_adb_server
# Cổng đang nghe trên máy chạy test (giả lập thật nào đang mở) không được đổi kết quả test: coi như không biết chủ cổng nào,
# find() đặt tên máy theo địa chỉ như trước. Test cần chủ cổng thì tự thay hàm này
if not hasattr(adb_game, 'real_listening_pids'):
    adb_game.real_listening_pids = adb_game.listening_pids
adb_game.listening_pids = lambda: {}
# ... và không mở kết nối TCP tới cổng ADB của giả lập thật (find() thử cổng trước khi connect): cổng nào cũng coi như đóng
adb_game.port_open = lambda serial, timeout=0.1: False


class Done(Exception):
    """Dừng bot ngay khi nó bấm chuột (test chỉ cần biết bot định bấm vào đâu)."""


class FakeWindow:
    """Cửa sổ game giả: cuộn lên -> ảnh 'top', cuộn xuống -> ảnh 'bottom'. Không đụng tới game thật."""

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
        return e7bot.BASE_W

    def capture(self):
        time.sleep(0.017)               # PrintWindow thật mất ~17 ms
        return self.frames[self.pos].copy()

    def wheel(self, x, y, notches):
        self.pos = 'top' if notches > 0 else 'bottom'

    def drag(self, *args):
        pass

    def click(self, x, y, hold=e7bot.CLICK_HOLD):
        self.clicks.append((x, y))
        raise Done()


def scratch():
    """Thư mục tạm cho một test, tự xoá khi tiến trình test thoát (không để lại hàng nghìn thư mục trong %TEMP%)."""
    d = tempfile.mkdtemp(prefix='ss_test_')
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def lock(path):
    """Mở file như Excel: người khác chỉ được đọc, không được ghi / thay thế / xoá. Trả về handle (đóng bằng .Close())."""
    import win32con
    import win32file
    return win32file.CreateFile(path, win32con.GENERIC_READ, win32file.FILE_SHARE_READ, None,
                                win32con.OPEN_EXISTING, 0, None)


def widgets(w):
    """w và mọi widget con cháu của nó (duyệt sâu, cha trước con)."""
    yield w
    for child in w.winfo_children():
        yield from widgets(child)


def temp_logs():
    """Cho bot ghi logs/history vào thư mục tạm thay vì logs/ thật."""
    e7bot.LOGS = scratch()
    return e7bot.LOGS


def ui_data(settings=None):
    """Chuẩn bị test giao diện: thư mục dữ liệu tạm (logs + settings.json, ghi `settings` nếu có), không đăng ký phím tắt
    toàn cục. Trả về thư mục dữ liệu."""
    import app
    data = scratch()
    e7bot.LOGS = os.path.join(data, 'logs')
    app.SETTINGS = os.path.join(data, 'settings.json')
    if settings is not None:
        with open(app.SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(settings, f)
    if not hasattr(app.App, 'real_setup_hotkey'):
        app.App.real_setup_hotkey = app.App.setup_hotkey      # giữ hàm thật cho test_stop_key (dùng với phím giả)
    app.App.setup_hotkey = lambda self, *a: True
    app.detect_emulators = lambda: []                       # không bao giờ dò / kết nối giả lập thật
    if not hasattr(app.AdbGame, 'real_find'):
        app.AdbGame.real_find = app.AdbGame.find            # giữ hàm thật cho test_emulator (dùng với ADB giả)
    app.AdbGame.find = lambda self, emulators=None: False
    import report
    report._prompts.clear()                 # lỗi bất ngờ trong test giao diện được chặn qua sandbox_report / mute_today
    return data


def pump(root, secs=0.2):
    """Cho giao diện Tk chạy `secs` giây (xử lý sự kiện, vẽ lại)."""
    end = time.time() + secs
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def report(results):
    """results: [(tên, đạt?, chi tiết)] -> in ra, trả về True nếu tất cả đạt."""
    for name, ok, detail in results:
        print(f'  {"PASS" if ok else "FAIL"}  {name}' + (f'  ({detail})' if detail else ''))
    return all(ok for _, ok, _ in results)
