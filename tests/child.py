"""Chạy một tool thật trong cửa sổ chung với dữ liệu tạm, không đụng tới game, phím tắt toàn cục hay cài đặt của người dùng.

    child.py <thư mục tool> --embed <khung> <màu>
Test điều khiển tool qua file: ghi <HUB_TEST_DIR>/<tool>.cmd (mã Python, `a` = App), đọc kết quả ở <tool>.out.
"""
import faulthandler
import json
import os
import sys
import tempfile
import time
import tkinter as tk

folder, sys.argv = sys.argv[1], ['app.py', *sys.argv[2:]]
key, TMP = os.path.basename(folder), os.environ['HUB_TEST_DIR']
# Thư mục tạm của tool (vd ss_test_ của _common) nằm trong HUB_TEST_DIR, thư mục test cha tự xoá: test cha giết
# tiến trình này nên atexit không kịp dọn, trước đây mỗi lần chạy bộ hub để lại 2 thư mục trong %TEMP%
tempfile.tempdir = TMP
sys.path[:0] = [folder, os.path.join(folder, 'tests')]
if key == 'auto-labyrinth':     # laby.DATA (cài đặt, logs/) đọc biến này lúc nhập: đặt trước khi nhập app, không thì ghi vào %LOCALAPPDATA% thật
    os.environ['ARKYSUITE_DATA'] = os.path.join(TMP, 'labyrinth_data')
import app  # noqa: E402

apps = []
real_top = tk.Toplevel.__init__


def faint(self, *args, **kw):           # cửa sổ con gần như trong suốt: không làm phiền người đang dùng máy
    real_top(self, *args, **kw)
    self.attributes('-alpha', 0.01)


tk.Toplevel.__init__ = faint
app.single_instance = lambda *args, **kw: 1


def patient(action, secs=2.0):
    """Windows: file vừa được os.replace / vừa đóng có thể còn bị khoá một lúc (trình diệt virus quét) → PermissionError.
    Thử lại tới `secs` giây (lỗi này từng làm bộ test cửa sổ chung đỏ chập chờn)."""
    end = time.time() + secs
    while True:
        try:
            return action()
        except PermissionError:
            if time.time() > end:
                raise
            time.sleep(0.05)


def read_text(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def follow(a):
    faulthandler.dump_traceback_later(8)                        # giao diện treo quá 8 giây: ghi ra log chỗ đang kẹt
    path = os.path.join(TMP, key + '.cmd')
    if os.path.exists(path):
        code = patient(lambda: read_text(path))
        patient(lambda: os.remove(path))                        # xoá xong mới chạy: không bao giờ chạy một lệnh hai lần
        scope = {'a': a, 'app': app, 'tk': tk}
        try:
            exec(code, scope)
            out = scope.get('out')
        except Exception as e:
            out = f'ERROR {e!r}'
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(out, f)
        patient(lambda: os.replace(path + '.tmp', os.path.join(TMP, key + '.out')))
    a.root.after(50, follow, a)


def watched(make):
    def build(*args, **kw):
        a = make(*args, **kw)
        apps.append(a)
        follow(a)
        return a
    return build


if key == 'secret-shop':
    from _common import e7bot, ui_data
    ui_data({'language': 'en', 'theme': 'light', 'limits': {'max_refreshes': 10}})
    e7bot.migrate_data = lambda: []
    app.GameWindow.find = lambda self: False

    class FakeBot:
        """Thay ShopBot: không chụp / bấm gì vào game. Dừng mất một lúc như bot thật."""
        failed = pause_requested = False

        def __init__(self, window, limits, targets, on_finish=None, **kw):
            self.stats, self.on_finish, self.thread, self.left = e7bot.Stats(), on_finish, self, None

        def start(self):
            pass

        def stop(self):
            self.left = 8                   # còn 8 lần hỏi (khoảng 1,6 giây) mới xong việc dở

        def is_alive(self):
            if self.left is not None:
                self.left -= 1
            return self.left is None or self.left > 0
    app.ShopBot = FakeBot
    app.App = watched(app.App)
elif key == 'auto-repeat-battle':
    import adb_game
    import arb
    arb.SETTINGS, app.LOGS = os.path.join(TMP, 'repeat_settings.json'), os.path.join(TMP, 'repeat_logs')
    arb.HISTORY = os.path.join(app.LOGS, 'history.csv')
    arb.GameWindow.find = lambda self: False
    # Không dò / kết nối giả lập thật (như tests/_common.py của tool): app.py đã nhập sẵn detect_emulators, nên thay cả tên
    # trong app. Trước đây giả lập thật đang mở thì tool chọn nguồn giả lập, AdbGame.find chạy `HD-Adb devices` và bật adb
    # server thật của BlueStacks
    app.detect_emulators = adb_game.detect_emulators = lambda processes=None: []
    adb_game.AdbGame.find = lambda self, emulators=None: False

    def _no_adb_server(serial, service, timeout=10.0):
        raise adb_game.AdbServerDown('tests never talk to the real adb server')
    adb_game.adb_open = _no_adb_server
    adb_game.listening_pids = lambda: {}
    adb_game.port_open = lambda serial, timeout=0.1: False
    app.Hotkey = lambda *args, **kw: None

    class FakeRepeat:
        """Thay RepeatBot: không chụp / bấm gì vào game."""
        waiting = pause_requested = paused = False
        runs_done = leif_used = 0
        outcome, result = 'stopped', ''

        def __init__(self, window, cfg, on_log=None, on_update=None, on_activity=None):
            self.cfg, self.thread, self.running = cfg, self, False

        def start(self):
            self.running = True

        def stop(self):
            self.running = False

        def is_alive(self):
            return self.running

        def elapsed(self):
            return 5
    app.RepeatBot = FakeRepeat
    app.App = watched(app.App)
elif key == 'idle-forge':
    import adb_game
    import forge
    # Không dò / kết nối giả lập thật (như Auto Repeat Battle ở trên): đặt trước mọi thứ khác của nhánh này
    app.detect_emulators = adb_game.detect_emulators = lambda processes=None: []
    adb_game.AdbGame.find = lambda self, emulators=None: False

    def _no_adb_server(serial, service, timeout=10.0):
        raise adb_game.AdbServerDown('tests never talk to the real adb server')
    adb_game.adb_open = _no_adb_server
    adb_game.listening_pids = lambda: {}
    adb_game.port_open = lambda serial, timeout=0.1: False
    forge.SETTINGS, app.LOGS = os.path.join(TMP, 'forge_settings.json'), os.path.join(TMP, 'forge_logs')
    forge.LOGS, forge.DIAG, forge.HISTORY = app.LOGS, os.path.join(app.LOGS, 'diag'), os.path.join(app.LOGS, 'history.csv')
    forge.GameWindow.find = lambda self: False
    app.Hotkey = lambda *args, **kw: None

    class FakeForge:
        """Thay ForgeBot: không chụp / bấm gì vào game."""
        waiting = pause_requested = paused = stopping = False
        sold = upgrades = fevers = challenges = 0
        outcome, result, screen_name = 'stopped', '', ''

        def __init__(self, window, settings, on_log=None, on_update=None, vision=None, on_activity=None):
            self.settings, self.thread, self.running = settings, self, False

        def start(self):
            self.running = True

        def stop(self, now=False):
            self.running = False

        def is_alive(self):
            return self.running

        def elapsed(self):
            return 5
    app.ForgeBot = FakeForge
    app.App = watched(app.App)
elif key == 'auto-labyrinth':
    import adb_game
    import emu_source
    import laby
    # Không dò / kết nối giả lập thật, không đổi cấu hình BlueStacks, không mở lại cửa sổ giả lập (như tests/_common.py của
    # tool): app / laby / emu_source đã nhập sẵn tên từ adb_game, nên thay cả tên trong các module đó
    app.detect_emulators = emu_source.detect_emulators = adb_game.detect_emulators = lambda processes=None: []
    adb_game.AdbGame.find = lambda self, emulators=None: False

    def _no_adb_server(serial, service, timeout=10.0):
        raise adb_game.AdbServerDown('tests never talk to the real adb server')

    def _no_bluestacks_adb(*args, **kw):
        raise AssertionError('tests never change the BlueStacks config')

    def _no_restore(win, on_restored=None):
        raise AssertionError('tests never restore a real emulator window')
    adb_game.adb_open = _no_adb_server
    adb_game.listening_pids = lambda: {}
    adb_game.port_open = lambda serial, timeout=0.1: False
    app.enable_bluestacks_adb = emu_source.enable_bluestacks_adb = adb_game.enable_bluestacks_adb = _no_bluestacks_adb
    laby.restore_emulator = adb_game.restore_emulator = _no_restore
    laby.GameWindow.find = lambda self: False
    app.Hotkey = lambda *args, **kw: None

    class FakeLabyrinth:
        """Thay LabyrinthBot: không chụp / bấm gì vào game."""
        waiting = pause_requested = paused = exiting = False
        battles = steps = 0
        morale = outcome = result = None

        def __init__(self, window, settings, on_log=None, on_update=None, vision=None, on_activity=None):
            self.settings, self.thread, self.running = settings, self, False

        def start(self):
            self.running = True

        def stop(self):
            self.running = False

        def request_pause(self):
            self.pause_requested = True

        def resume(self):
            self.pause_requested = False

        def is_alive(self):
            return self.running

        def elapsed(self):
            return 5
    app.LabyrinthBot = FakeLabyrinth
    app.App = watched(app.App)
elif key == 'gear-check':
    real = app.App
    app.App = watched(lambda root, *args: real(root, settings=os.path.join(TMP, 'gear_settings.json')))
else:
    paths = {k: os.path.join(TMP, v) for k, v in (('settings', 'draft_settings.json'), ('owned', 'owned.txt'), ('out', 'drafts'),
                                                  ('record_db', 'my_matches.db'), ('update_state', 'update.json'))}
    real = app.App
    app.App = watched(lambda root, *args: real(root, start=False, **paths))
sys.exit(app.main())
