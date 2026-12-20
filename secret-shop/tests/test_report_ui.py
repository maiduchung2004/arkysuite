"""Báo lỗi / Góp ý (shared/report.py) trong Secret Shop: một nút con bọ góc trên có chú thích tiếng Anh / tiếng Việt, mở
menu Báo lỗi… / Góp ý… rồi mở cửa sổ Báo lỗi / Góp ý (không tạo zip ngay); lỗi bất ngờ trong giao
diện ghi logs/app_error.log rồi mời báo lỗi một lần mỗi lần chạy, không bao giờ khi đang chạy; file báo lỗi không có số
serial máy Android thật hay chữ tự do của cài đặt, ảnh game chỉ khi tích, không tự kiểm tra lại (dò giả lập, kết nối ADB)
khi đang chạy; cửa sổ vẫn mở đúng cỡ TOOL_SIZE ở 100% và 150% trên mọi tab, còn dư ít nhất 8 px; chế độ Giả lập + mở
Nâng cao vẫn vừa chiều cao TOOL_SIZE (dư >= 4 px) ở mọi trạng thái của thẻ Game.
Không mở trình duyệt, không gửi gì đi, không đụng game / giả lập / adb thật (chỉ đồ giả); dữ liệu nằm trong thư mục tạm."""
import io
import json
import os
import sys
import threading
import time
import tkinter as tk
import zipfile
from types import SimpleNamespace

from _common import e7bot, pump, report, scratch, ui_data
import app
import i18n
import report as shared_report      # shared/report.py (report của _common là hàm in kết quả)
from fakes import FakeHub, sandbox_report     # tests/ ở gốc repo (_common thêm vào sys.path)
from hub_link import TOOL_SIZE

SERIAL = 'R5CT0001'                 # số serial của một máy Android thật (giả): địa chỉ tự nhập trong ô ADB
OLD_SERIAL = 'R5CT0002'             # máy thật của một lần trước, chỉ còn trong lỗi của adb: device '...' not found
EMULATOR = 'emulator-5554'          # serial của giả lập: giữ nguyên trong báo lỗi
PHONE = 'R5CT0003'                  # điện thoại thật nối USB ở lần tìm trước, rồi người chơi chuyển sang giả lập
PICTURES = ('.png', '.jpg')


class FakeBot:
    """Thay ShopBot: bot "đang chạy" mà không chụp / bấm gì vào game."""
    failed = pause_requested = False

    def __init__(self, *a, **kw):
        self.stats, self.thread = e7bot.Stats(), None

    def start(self):
        pass

    def stop(self):
        pass


class PhoneGame(app.AdbGame):
    """AdbGame mà find() không chạy adb nào: `phones` có số serial thì "nối" điện thoại thật đầu tiên, trống thì chỉ thấy
    giả lập EMULATOR. Dùng cho find_game (luồng nền) của App."""
    phones = []

    def find(self, emulators=None):
        self.devices = [('Android device', s) for s in PhoneGame.phones] + [('LDPlayer', EMULATOR)]
        self.emulator, self.serial = self.devices[0]
        self.size = (1280, 720)
        return True

    def read_size(self):
        return None


class FakeAdbGame:
    """Thay AdbGame trong selftest(): một máy Android thật "đang nối", không chạy adb nào. made: số lần được tạo."""
    made = 0

    def __init__(self, *a, **kw):
        FakeAdbGame.made += 1
        self.emulator, self.serial, self.size, self.problem = None, None, (0, 0), None

    def find(self, emulators=None):
        self.emulator, self.serial, self.size = 'Android device', SERIAL, (1280, 720)
        return True

    def capture(self):
        return None

    def game_open(self, serial=None):
        return False

    def close(self):
        pass


# `tk scaling` đặt ở một cửa sổ Tk còn giữ cho cửa sổ mở sau trong cùng tiến trình: chữ mặc định (ô nhập, ô chọn) của cửa
# sổ sau dựng sai cỡ, đo cỡ thấp hơn thật. Đọc độ phóng gốc trước mọi cửa sổ khác, đặt lại trước mỗi lần mở tool để đo cỡ.
_first = tk.Tk()
NATIVE_SCALING = float(_first.tk.call('tk', 'scaling'))
_first.destroy()


def reset_scaling():
    """Trả `tk scaling` về độ phóng gốc: cửa sổ mở sau dựng chữ như khi mở tool lần đầu trong một tiến trình mới."""
    root = tk.Tk()
    root.tk.call('tk', 'scaling', NATIVE_SCALING)
    root.destroy()


def wait_until(root, done, secs=30):
    end = time.time() + secs
    while not done() and time.time() < end:
        root.update()
        time.sleep(0.02)
    return done()


def read_zip(path):
    """{tên trong zip: chữ} (ảnh: None)."""
    with zipfile.ZipFile(path) as z:
        return {n: None if n.endswith(PICTURES) else z.read(n).decode('utf-8', 'replace') for n in z.namelist()}


def make_file(a, rw):
    """Bấm Báo công khai trên GitHub trong cửa sổ Báo lỗi (tạo file ở luồng riêng như khi bấm Gửi, rồi mở form GitHub giả),
    chờ zip xong. Trả về nội dung zip ({} nếu không tạo được)."""
    rw.file = None
    rw.github()
    wait_until(a.root, lambda: rw.file_job is None)
    return read_zip(rw.file) if rw.file else {}


def pick(a, item):
    """Bấm nút con bọ (menu đã thay tk_popup nên không chặn), bấm mục `item` của menu (0 = Báo lỗi…, 1 = Góp ý…).
    Trả về chữ các mục menu."""
    menus = []
    real_popup = tk.Menu.tk_popup
    tk.Menu.tk_popup = lambda menu, x, y, entry='': menus.append(menu)
    try:
        a.bar.buttons['report'].invoke()
    finally:
        tk.Menu.tk_popup = real_popup
    if len(menus) != 1:
        return []
    menu = menus[0]
    labels = [menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)]
    menu.invoke(item)
    menu.destroy()
    pump(a.root, 0.2)
    return labels


def close(a):
    """a.on_close(), rồi bỏ các lệnh after còn chờ của cửa sổ đã đóng (không thì cửa sổ Tk mở sau chạy chúng: Tcl in
    "invalid command name ...poll")."""
    interp = a.root.tk
    a.on_close()
    for job in interp.splitlist(interp.call('after', 'info')):
        interp.call('after', 'cancel', job)


def main():
    results = []
    default_root = tk._default_root     # cửa sổ Tk mặc định lúc bắt đầu (chạy riêng: None), so lại ở cuối main()
    local = scratch()          # %LOCALAPPDATA% tạm: không đọc / ghi dữ liệu thật của người dùng
    os.makedirs(os.path.join(local, 'Arkysuite'))
    with open(os.path.join(local, 'Arkysuite', 'settings.json'), 'w', encoding='utf-8') as f:
        json.dump({'latest': 'v99.0.0'}, f)         # cửa sổ chung đã biết có bản mới hơn (report.latest_known)
    real_env, real_data, real_stderr = os.environ.get('LOCALAPPDATA'), e7bot.DATA, sys.stderr
    real_app = app.GameWindow.find, app.detect_emulators, app.AdbGame, app.selftest
    real_error = app.messagebox.showerror
    real_bot, real_files = app.ShopBot, app.report_files
    # Báo lỗi / Góp ý trong hộp cát: không mở trình duyệt, không gửi gì, không đụng clipboard thật; rec.answer = trả lời
    # hộp "Báo lỗi này?" (mặc định Không)
    rec = SimpleNamespace(answer=False)
    sandbox = sandbox_report(rec)
    opened, copied, browsed, asks = rec.opened, rec.copied, rec.browser, rec.asked
    errors, selftests, detects = [], [], []

    def selftest_spy():
        selftests.append(1)
        return real_app[3]()

    os.environ['LOCALAPPDATA'] = local
    e7bot.DATA = os.path.join(local, 'Arkysuite', 'secret-shop')
    app.GameWindow.find = lambda self: False            # không bao giờ tìm / chụp cửa sổ game thật
    app.messagebox.showerror = lambda *a, **k: errors.append(a)
    for p in sandbox:
        p.start()
    a = None
    try:
        ui_data({'language': 'en', 'theme': 'light', 'source': 'emulator', 'adb_serial': SERIAL,
                 'limits': {'max_refreshes': 10}})
        shared_report._asked.discard('secret-shop')     # ui_data coi như đã mời: test này tự kiểm tra lời mời
        os.makedirs(e7bot.LOGS, exist_ok=True)
        a = app.App()
        wait_until(a.root, lambda: not a.searching, 5)  # lần tìm giả lập lúc mở (AdbGame.find giả: không thấy máy nào)
        a.emu_window.devices = [('Android device', SERIAL), ('LDPlayer', EMULATOR)]   # lần dò gần nhất (chỉ để hiện)
        pump(a.root, 0.2)

        # ---- 1 nút góc trên: Báo lỗi / Góp ý (con bọ, như bản Android), nằm giữa GitHub và Ủng hộ
        bar = a.bar
        keys = ('sound', 'pin', 'size', 'theme', 'github', 'report', 'sponsor')
        image = str(bar.buttons['report'].cget('image')[0])
        results.append(('góc trên: một nút Báo lỗi / Góp ý (con bọ) giữa GitHub và Ủng hộ, không còn nút bong bóng thoại',
                        [str(b) for b in bar.frame.pack_slaves()] == [str(bar.buttons[k]) for k in keys]
                        and bar.links == ['github', 'report', 'sponsor'] and 'feedback' not in bar.buttons
                        and image.endswith('icon_bug'), f'{image} {bar.links}'))

        def tip():
            bar.buttons['report'].event_generate('<Enter>')
            out = bar.link_tips['report'].text
            bar.buttons['report'].event_generate('<Leave>')
            return out
        tip_en = tip()
        menu_en = pick(a, 0)                            # con bọ -> Báo lỗi…
        bug = shared_report.window('secret-shop')
        got = bug and (bug.report.kind, bug.report.lang)
        parts = bug and {k for k in ('attach', 'file_pictures', 'old_version') if k in bug.report.widgets}
        details = bug.report.details if bug else ''
        pick(a, 1)                                      # con bọ -> Góp ý…
        idea = shared_report.window('secret-shop')
        results.append(('con bọ -> Báo lỗi… mở cửa sổ Báo lỗi (tiếng Anh, tạo file có tích ảnh game, báo có bản mới); '
                        'con bọ -> Góp ý… mở cửa sổ Góp ý thay cho nó',
                        got == ('bug', 'en') and parts == {'attach', 'file_pictures', 'old_version'}
                        and idea is not None and idea.report.kind == 'idea' and not bug.winfo_exists(),
                        f'{got} {parts} {idea and idea.report.kind}'))
        results.append(('thông tin kỹ thuật của Secret Shop: giả lập, cách nối ADB, trạng thái, tuỳ chọn; không có số serial',
                        all(s in details for s in ('Game: emulator not connected', 'ADB: not connected, address typed',
                                                   'Run state: idle', 'Options: random tap delay'))
                        and SERIAL not in details, details))
        idea.report.github()
        results.append(('Góp ý -> Góp ý công khai trên GitHub: mở form qua report.open_link (đã thay), không mở trình duyệt thật, '
                        'không đụng clipboard của người chơi',
                        len(opened) == 1 and opened[0].startswith(shared_report.ISSUE_URL) and len(copied) == 0
                        and browsed == [], opened[-1][:80] if opened else 'không mở'))
        idea.report.close()

        a.lang_box.current(list(i18n.LANGUAGES).index('vi'))
        a.on_language_selected()
        tip_vi = tip()
        menu_vi = pick(a, 0)                            # con bọ -> Báo lỗi…, tiếng Việt
        win = shared_report.window('secret-shop')
        reports = os.path.join(e7bot.DATA, 'reports')
        results.append(('chú thích và menu của nút con bọ: tiếng Anh / tiếng Việt',
                        tip_en == 'Report a problem or send feedback' and tip_vi == 'Báo lỗi hoặc góp ý'
                        and menu_en == ['Report a problem…', 'Send feedback…'] and menu_vi == ['Báo lỗi…', 'Góp ý…'],
                        f'{tip_en!r} {tip_vi!r} {menu_en} {menu_vi}'))
        results.append(('con bọ -> Báo lỗi… (tiếng Việt) mở cửa sổ Báo lỗi tiếng Việt, không tự tạo zip / tự kiểm tra',
                        win is not None and (win.report.kind, win.report.lang) == ('bug', 'vi')
                        and not os.path.isdir(reports) and selftests == [],
                        f'{win and (win.report.kind, win.report.lang)}'))
        win.report.close()
        a.lang_box.current(list(i18n.LANGUAGES).index('en'))
        a.on_language_selected()

        # ---- lỗi bất ngờ trong giao diện: logs/app_error.log + dòng đỏ, mời báo lỗi một lần, không khi đang chạy
        sys.stderr = io.StringIO()      # Tk in lỗi ra stderr như trước: gom lại cho kết quả test gọn
        log_path = os.path.join(e7bot.LOGS, 'app_error.log')

        def boom():
            raise RuntimeError(f'adb -s {SERIAL} shell failed')

        def second():
            raise ValueError('second problem')

        def third():
            raise KeyError(SERIAL)
        for fn in (boom, second, second):           # second hai lần liền: cùng một lỗi (vd. mỗi lần poll) chỉ ghi một lần
            a.root.after(0, fn)
            pump(a.root, 0.15)
        logged = open(log_path, encoding='utf-8').read()
        box = a.log_box.get('1.0', 'end-1c')
        results.append(('lỗi bất ngờ -> logs/app_error.log (lỗi lặp lại liền ghi một lần) + dòng đỏ trong nhật ký + stderr; '
                        'mời báo lỗi đúng một lần mỗi lần chạy',
                        len(asks) == 1 and logged.count('RuntimeError:') == 1 and logged.count('ValueError: second') == 1
                        and 'Something went wrong: ValueError: second problem. Details: logs\\app_error.log' in box
                        and 'ValueError: second problem' in sys.stderr.getvalue() and errors == [],
                        f'{len(asks)} lần hỏi, {logged.count("Traceback")} lỗi trong log'))
        a.bot = FakeBot()               # đang chạy
        shared_report._asked.discard('secret-shop')
        a.root.after(0, boom)
        pump(a.root, 0.15)
        running = (len(asks), 'secret-shop' in shared_report._asked, shared_report.window('secret-shop'))
        a.bot = None
        logged = open(log_path, encoding='utf-8').read()
        results.append(('đang chạy: lỗi bất ngờ chỉ ghi lại, không hỏi, không bật hộp nào đè lên game (lời mời để dành)',
                        running == (1, False, None) and logged.count('RuntimeError:') == 2 and errors == [], str(running)))
        rec.answer = True
        a.root.after(0, third)
        pump(a.root, 0.3)
        win = shared_report.window('secret-shop')
        details = win.report.details if win else ''
        results.append(('chọn Có -> cửa sổ Báo lỗi có lỗi vừa rồi, số serial máy thật đã che',
                        len(asks) == 2 and win is not None and win.report.kind == 'bug'
                        and "Last error: KeyError: '<device>'" in details and SERIAL not in details, details[-160:]))
        win.report.close()
        sys.stderr = real_stderr

        # ---- file báo lỗi: không có số serial máy thật / chữ tự do, ảnh chỉ khi tích, không tự kiểm tra khi đang chạy
        logs = e7bot.LOGS
        with open(os.path.join(logs, 'run_20261208_120000.log'), 'w', encoding='utf-8') as f:
            f.write(f'Connected to Android device {SERIAL} (screen 1280 x 720)\nadb -s {SERIAL} shell input tap 10 20\n'
                    f"ADB error: device '{OLD_SERIAL}' not found\nWi-Fi: adb-{SERIAL}-AbCdEf._adb-tls-connect._tcp\n"
                    f'{EMULATOR} ok\n')
        with open(os.path.join(logs, 'history.csv'), 'w', encoding='utf-8-sig', newline='') as f:
            f.write(f"a,b,c,d,e,f,g,h,i\r\n2026-12-08 12:00:00,1.0,10,30,0,0,0,0,ADB error: device '{OLD_SERIAL}' not "
                    f'found ({SERIAL})\r\n')
        diag = os.path.join(logs, 'diag', 'run_20261208_120000')
        os.makedirs(diag)
        for path in (os.path.join(logs, 'unknown_20261208_120000.png'), os.path.join(diag, '0001_120000_refresh.jpg'),
                     os.path.join(diag, '0002_120000_error_-1.00s.jpg')):
            with open(path, 'wb') as f:
                f.write(b'picture')
        a.log(f'Connected to {SERIAL}')
        pick(a, 0)                                      # con bọ -> Báo lỗi…
        rw = shared_report.window('secret-shop').report
        with open(app.SETTINGS, 'w', encoding='utf-8') as f:     # sửa tay: chữ tự do, khoá lạ
            json.dump({'source': 'emulator', 'adb_serial': SERIAL, 'hotkey': 'ctrl+alt+f9', 'theme': 'Arkyna',
                       'player_name': 'Arkyna', 'targets': {'covenant': True}, 'limits': {'max_refreshes': 10},
                       'planner': {'covenant_wanted': 605}}, f)
        app.selftest = selftest_spy
        app.detect_emulators = lambda: detects.append(1) or [{'name': 'LDPlayer', 'adb': 'adb.exe'}]
        app.AdbGame, FakeAdbGame.made = FakeAdbGame, 0
        hidden = rw.widgets['file_pictures'].winfo_manager()    # form gửi trong app: ô tích ảnh hiện sẵn, không tích sẵn
        files = make_file(a, rw)
        shown = rw.widgets['file_pictures'].winfo_manager()
        text = '\n'.join(v for v in files.values() if v)
        settings = files.get('settings.txt') or ''
        results.append(('Tạo file: tự kiểm tra mới (giả lập, máy giả), cài đặt, lịch sử, log chạy, app_error.log; không ảnh '
                        'khi chưa tích',
                        {'details.txt', 'selftest.txt', 'settings.txt', 'logs/history.csv', 'logs/app_error.log',
                         'logs/run_20261208_120000.log'} <= set(files) and not any(n.endswith(PICTURES) for n in files)
                        and (len(selftests), len(detects), FakeAdbGame.made) == (1, 1, 1)
                        and 'emulator: Android device <device> 1280x720' in (files.get('selftest.txt') or ''),
                        f'{sorted(files)} {(len(selftests), len(detects), FakeAdbGame.made)}'))
        results.append(('file báo lỗi không có số serial máy Android thật (log, lịch sử, lỗi, nhật ký, tự kiểm tra), '
                        'serial giả lập giữ nguyên',
                        SERIAL not in text and OLD_SERIAL not in text
                        and EMULATOR in (files.get('logs/run_20261208_120000.log') or ''),
                        [line for line in text.splitlines() if 'R5CT' in line][:3] or 'sạch'))
        results.append(('cài đặt trong file báo lỗi: chỉ các khoá đã chọn, chữ tự do thành <text>, địa chỉ máy thật <device>',
                        all(s in settings for s in ('adb_address: <device>', 'hotkey: ctrl+alt+f9', 'theme: <text>',
                                                    'targets.covenant: true', 'limits.max_refreshes: 10',
                                                    'planner.covenant_wanted: 605', 'source: emulator'))
                        and 'Arkyna' not in text and 'player_name' not in text, settings))
        results.append(('ô tích "thêm ảnh chụp game" hiện sẵn và không tích sẵn',
                        (hidden, shown, rw.pictures.get()) == ('pack', 'pack', False), f'{hidden!r} -> {shown!r}'))
        rw.picture_check.toggle()
        files = make_file(a, rw)
        results.append(('tích "thêm ảnh chụp game" -> có ảnh lỗi + ảnh chẩn đoán',
                        {'logs/unknown_20261208_120000.png', 'logs/diag/run_20261208_120000/0001_120000_refresh.jpg',
                         'logs/diag/run_20261208_120000/0002_120000_error_-1.00s.jpg'} <= set(files),
                        str(sorted(n for n in files if n.endswith(PICTURES)))))
        a.bot = FakeBot()               # đang chạy
        pump(a.root, 1.2)               # cửa sổ xem lại trạng thái mỗi giây
        note = rw.widgets['file_busy'].winfo_ismapped()
        before = (len(selftests), len(detects), FakeAdbGame.made)
        files = make_file(a, rw)
        a.bot = None
        results.append(('đang chạy: Tạo file không tự kiểm tra lại (không dò giả lập, không mở kết nối ADB), báo trong cửa '
                        'sổ; vẫn có cài đặt, lịch sử, log',
                        note and 'selftest.txt' not in files and (len(selftests), len(detects), FakeAdbGame.made) == before
                        and {'settings.txt', 'logs/history.csv', 'logs/run_20261208_120000.log'} <= set(files),
                        f'{sorted(files)} {before}'))

        # ---- đang tạo file báo lỗi: Bắt đầu / Quét thử bị từ chối (tự kiểm tra có thể đang nối ADB), báo một dòng
        app.AdbGame, PhoneGame.phones = PhoneGame, [PHONE]
        a.find_game()                   # lần tìm thấy điện thoại thật (USB)
        wait_until(a.root, lambda: not a.searching, 5)
        app.ShopBot = FakeBot
        a.tracker_var.set(False)        # không thu về thanh theo dõi
        a.ready_window = a.check_admin = lambda: True      # không tìm lại cửa sổ / hỏi quyền admin
        gate, entered = threading.Event(), threading.Event()

        def slow_files(pictures, live=True, hide=None):
            entered.set()
            gate.wait(10)
            return []
        app.report_files = slow_files
        rw.github()
        entered.wait(5)
        a.start()
        a.scan()
        refused = (a.bot, a.scanning, a.log_box.get('1.0', 'end-1c').count(i18n.t('log_report_making')))
        gate.set()
        wait_until(a.root, lambda: rw.file_job is None)
        app.report_files = real_files
        results.append(('đang tạo file báo lỗi: Bắt đầu và Quét thử không chạy (không có kết nối ADB thứ hai song song với '
                        'tự kiểm tra), mỗi lần bấm một dòng trong nhật ký',
                        refused == (None, False, 2) and not getattr(a, 'report_making', True), str(refused)))

        # ---- số serial điện thoại thật: dòng "Running on" đã che; vẫn che sau khi tìm lại ra giả lập khác
        a.start()                       # file đã xong: chạy được
        box = a.log_box.get('1.0', 'end-1c')
        results.append(('Bắt đầu với điện thoại thật: dòng "Running on" ghi <device>, không ghi số serial',
                        a.bot is not None and 'Running on: Android device (<device>, 1280 × 720)' in box
                        and PHONE not in box, box.splitlines()[-1]))
        a.bot, a.run_state = None, 'idle'
        a.log(f'adb -s {PHONE} shell input tap 1 2')        # dòng có serial (vd. của bản cũ / lỗi của adb) còn trong nhật ký
        PhoneGame.phones = []           # rút điện thoại, chuyển sang giả lập: lần tìm mới không còn biết máy đó
        a.find_game()
        wait_until(a.root, lambda: not a.searching, 5)
        tail = a.report_log_tail()
        results.append(('tìm lại ra giả lập khác: serial của điện thoại đã thấy trước đó vẫn được che trong nhật ký của báo '
                        'lỗi (nhớ mọi máy thật đã thấy trong lần chạy tool)',
                        a.emu_window.serial == EMULATOR and PHONE not in tail and 'adb -s <device> shell' in tail,
                        [line for line in tail.splitlines() if 'R5CT' in line][:2] or 'sạch'))
        app.ShopBot = real_bot
        rw.close()
        close(a)
        a = None
        app.GameWindow.find, app.detect_emulators, app.AdbGame, app.selftest = real_app
        app.GameWindow.find = lambda self: False

        # ---- bề ngang: cửa sổ mở đúng cỡ TOOL_SIZE ở 100% và 150%, mọi tab, cả hai ngôn ngữ, còn dư >= 8 px
        sizes = []
        for scaling in (96 / 72, 144 / 72):
            for lang in ('en', 'vi'):
                ui_data({'language': lang, 'theme': 'light', 'source': 'steam', 'limits': {'max_refreshes': 10}})
                reset_scaling()
                root = tk.Tk()
                root.tk.call('tk', 'scaling', scaling)
                a = app.App(root)
                pump(a.root, 0.3)
                want = tuple(a.skin.px(n) for n in TOOL_SIZE)
                for tab in range(len(a.tabs.tabs())):
                    a.tabs.select(tab)
                    pump(a.root, 0.15)
                    a.fit_window()
                    need = a.root.winfo_reqwidth()
                    ok = need <= want[0] - a.skin.px(8) and tuple(a.root.minsize()) == want
                    if scaling == 96 / 72:      # 150%: cửa sổ có thể to hơn màn hình của máy chạy test
                        ok = ok and (a.root.winfo_width(), a.root.winfo_height()) == want
                    sizes.append((f'{a.skin.scale:.1f}', lang, tab, need, want[0], ok))
                close(a)
                a = None
        results.append(('cửa sổ mở đúng cỡ TOOL_SIZE ở 100% và 150%, mọi tab, cả hai ngôn ngữ, bề ngang còn dư >= 8 px',
                        len(sizes) == 12 and all(s[-1] for s in sizes),
                        ' '.join(f'{s[0]}/{s[1]}/tab{s[2]}:{s[3]}<={s[4]}' for s in sizes if not s[-1]) or
                        f'dư ít nhất {min(s[4] - s[3] for s in sizes)} px'))

        # ---- chiều cao: chế độ Giả lập + mở Nâng cao (cột trái cao nhất), mọi trạng thái của thẻ Game, mọi tab, vẫn vừa
        # cỡ chung TOOL_SIZE ở 100% và 150%, cả hai ngôn ngữ, còn dư >= 4 px
        emu_states = (('không thấy giả lập + Cách bật ADB', 'adb_no_emulator', False, None, ''),
                      ('BlueStacks tắt ADB + nút Bật ADB giúp tôi', 'adb_off_bluestacks', False, None, ''),
                      ('giả lập chặn ADB', 'adb_refused', False, None, ''),
                      ('Địa chỉ ADB tự nhập, máy chưa kết nối', 'adb_preferred_missing', False, None, '127.0.0.1:5555'),
                      ('thấy BlueStacks', None, True, 'BlueStacks', ''),
                      ('thấy MEmu (thêm ô tự mở lại cửa sổ)', None, True, 'MEmu', ''))
        tall = []
        for scaling in (96 / 72, 144 / 72):
            for lang in ('en', 'vi'):
                ui_data({'language': lang, 'theme': 'light', 'source': 'emulator', 'limits': {'max_refreshes': 10}})
                reset_scaling()
                root = tk.Tk()
                root.tk.call('tk', 'scaling', scaling)
                a = app.App(root)
                wait_until(a.root, lambda: not a.searching, 5)
                if not a.advanced.opened:
                    a.advanced.toggle()
                e, w, px = a.emu, a.emu.emu_window, a.skin.px
                heights = []
                for name, problem, found, emulator, address in emu_states:
                    e.adb_var.set(address)
                    w.problem, e.window_found = problem, found
                    if emulator:
                        w.emulator, w.size = emulator, (1920, 1080)
                    e.show_emulator_status()
                    for tab in range(len(a.tabs.tabs())):
                        a.tabs.select(tab)
                        pump(a.root, 0.1)
                        heights.append((a.root.winfo_reqheight(), name, tab))
                need, name, tab = max(heights)
                room = px(TOOL_SIZE[1])
                tall.append((f'{a.skin.scale:.1f}', lang, need, room, name, tab, need <= room - px(4)))
                close(a)
                a = None
        results.append(('Giả lập + mở Nâng cao: mọi trạng thái thẻ Game, mọi tab vừa chiều cao TOOL_SIZE ở 100% và 150%, '
                        'cả hai ngôn ngữ, còn dư >= 4 px', len(tall) == 4 and all(s[-1] for s in tall),
                        ' '.join(f'{s[0]}/{s[1]}: cao nhất {s[2]}<={s[3]} ({s[4]}, tab{s[5]})' for s in tall if not s[-1])
                        or f'dư ít nhất {min(s[3] - s[2] for s in tall)} px'))

        # ---- trong cửa sổ chung: menu con bọ góc trên mở cửa sổ của chính tool, theo ngôn ngữ chung
        ui_data({'language': 'en', 'theme': 'light', 'source': 'steam', 'limits': {'max_refreshes': 10}})
        hub = FakeHub('vi')
        a = app.App(hub)
        pump(a.root, 0.2)
        hub_menu = pick(a, 0)
        win = shared_report.window('secret-shop')
        rw = win.report if win else None
        results.append(('trong cửa sổ chung: con bọ -> Báo lỗi… (menu tiếng Việt) -> cửa sổ Báo lỗi của Secret Shop (thông tin của tool, file báo lỗi có '
                        'ảnh game, ngôn ngữ chung)',
                        hub_menu == ['Báo lỗi…', 'Góp ý…']
                        and rw is not None and (rw.kind, rw.lang, rw.ctx is a.report_ctx) == ('bug', 'vi', True)
                        and 'attach' in rw.widgets and 'file_pictures' in rw.widgets,
                        f'{rw.kind} {rw.lang} {rw.ctx.get("tool")}' if rw else 'không có cửa sổ'))
        pick(a, 1)
        new = shared_report.window('secret-shop')
        results.append(('trong cửa sổ chung: con bọ -> Góp ý… -> cửa sổ Góp ý của tool', new is not None and new.report.kind == 'idea',
                        new.report.kind if new else 'không có cửa sổ'))
        if new:
            new.report.close()
        close(a)
        a = None
    finally:
        if a is not None:
            try:
                a.root.destroy()
            except tk.TclError:
                pass
        if real_env is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = real_env
        e7bot.DATA, sys.stderr = real_data, real_stderr
        app.GameWindow.find, app.detect_emulators, app.AdbGame, app.selftest = real_app
        app.messagebox.showerror = real_error
        app.ShopBot, app.report_files = real_bot, real_files
        for p in sandbox:
            p.stop()
        shared_report._windows.pop('secret-shop', None)
        shared_report._asked.add('secret-shop')     # như ui_data: test chạy sau không bật hộp mời thật
    results.append(('không để lại cửa sổ Tk mặc định thừa cho các module chạy sau (cùng tiến trình run_tests.py)',
                    tk._default_root is default_root, repr(tk._default_root)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
