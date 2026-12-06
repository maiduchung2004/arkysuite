"""Chạy trên giả lập (ADB): đọc ảnh screencap, dò giả lập / cổng, đổi toạ độ, nút chuyển Steam / Giả lập trên giao diện.
ADB giả (không chạy adb.exe, không kết nối giả lập thật), dữ liệu tạm."""
import io
import os
import sys
import tempfile
import time

import numpy as np

from _common import pump, report, ui_data
import app  # noqa: I001  (thêm thư mục shared vào sys.path)
import adb_game
import i18n
from adb_game import (AdbGame, bluestacks_adb_enabled, bluestacks_ports, detect_emulators, enable_bluestacks_adb,
                      parse_screencap)


def raw_image(w, h, head):
    """Ảnh screencap thô giả: đầu 12 byte (Android cũ) hoặc 16 byte (Android 9+), điểm ảnh RGBA."""
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2], rgba[..., 3] = 200, 100, 50, 255     # R G B A
    header = w.to_bytes(4, 'little') + h.to_bytes(4, 'little') + (1).to_bytes(4, 'little')
    return header + (b'\0\0\0\0' if head == 16 else b'') + rgba.tobytes()


class FakeAdb:
    """Thay run_adb: ghi lại lệnh, trả lời như adb thật."""

    def __init__(self, ready, size=(1920, 1080), listening=()):
        self.ready, self.size, self.calls = ready, size, []
        self.listening = set(listening)         # cổng TCP có giả lập đang nghe: connect được, sau đó có trong `devices`

    def __call__(self, adb, *args, timeout=10, binary=False):
        self.calls.append(args)
        if args[0] == 'connect':
            if args[1] not in self.listening:
                raise adb_game.AdbError(f'cannot connect to {args[1]}')
            self.ready = self.ready + [args[1]] * (args[1] not in self.ready)
            return f'connected to {args[1]}'
        if args[0] == 'devices':
            return 'List of devices attached\n' + ''.join(f'{s}\tdevice\n' for s in self.ready)
        if 'screencap' in args:
            return raw_image(*self.size, 16)
        if 'dumpsys' in args:
            return '  mCurrentFocus=Window{1 u0 com.stove.epic7.google/kr.supercreative.epic7.AppActivity}\n'
        raise adb_game.AdbError('unexpected ' + ' '.join(args))


def main():
    results = []
    i18n.set_language('vi')

    # 1. ảnh screencap thô: cả hai kiểu đầu ảnh -> BGR đúng màu, đúng cỡ
    ok = True
    for head in (12, 16):
        img = parse_screencap(raw_image(8, 4, head))
        ok = ok and img.shape == (4, 8, 3) and tuple(img[0, 0]) == (50, 100, 200)
    try:
        parse_screencap(b'\1\0\0\0' * 3 + b'xx')
        bad = False
    except adb_game.AdbError:
        bad = True
    results.append(('screencap thô (đầu 12 / 16 byte) -> ảnh BGR, dữ liệu hỏng -> báo lỗi', ok and bad, ''))

    # 2. BlueStacks: cổng trong bluestacks.conf (Hyper-V đổi cổng) và công tắc ADB
    tmp = tempfile.mkdtemp()
    conf = os.path.join(tmp, 'bluestacks.conf')
    with open(conf, 'w', encoding='utf-8') as f:
        f.write('bst.enable_adb_access="0"\nbst.instance.Pie64.status.adb_port="5555"\n'
                'bst.instance.Pie64_1.status.adb_port="5617"\n')
    results.append(('bluestacks.conf -> cổng từng máy, ADB đang tắt',
                    bluestacks_ports(conf) == ['127.0.0.1:5555', '127.0.0.1:5617']
                    and bluestacks_adb_enabled(conf) is False, str(bluestacks_ports(conf))))
    with open(conf, 'wb') as f:                       # file thật dùng CRLF
        f.write(b'bst.a="1"\r\nbst.enable_adb_access="0"\r\nbst.enable_adb_access_x="0"\r\n')
    enable_bluestacks_adb(conf)
    with open(conf, 'rb') as f, open(conf + '.arkysuite.bak', 'rb') as g:
        now, old = f.read(), g.read()
    gone = os.path.join(tmp, 'no_key.conf')
    with open(gone, 'wb') as f:
        f.write(b'bst.a="1"')
    enable_bluestacks_adb(gone)
    with open(gone, 'rb') as f:
        added = f.read()
    results.append(('Bật ADB giúp tôi: đổi đúng một dòng thành "1" (giữ CRLF, giữ bản cũ ở .arkysuite.bak); thiếu dòng '
                    '-> thêm vào', now == b'bst.a="1"\r\nbst.enable_adb_access="1"\r\nbst.enable_adb_access_x="0"\r\n'
                    and old.count(b'access="0"') == 1 and bluestacks_adb_enabled(conf) is True
                    and added == b'bst.a="1"\nbst.enable_adb_access="1"\n', repr(now)))

    # 3. dò giả lập theo tiến trình đang chạy: tên, adb trong thư mục cài, địa chỉ thử
    ld = os.path.join(tmp, 'LDPlayer')
    os.makedirs(ld)
    open(os.path.join(ld, 'adb.exe'), 'w').close()
    procs = [(10, 'explorer.exe', r'C:\Windows\explorer.exe'), (42, 'dnplayer.exe', os.path.join(ld, 'dnplayer.exe'))]
    found = detect_emulators(procs)
    results.append(('tiến trình dnplayer.exe -> LDPlayer, adb.exe cùng thư mục, emulator-5554 đầu danh sách',
                    len(found) == 1 and found[0]['name'] == 'LDPlayer' and found[0]['adb'] == os.path.join(ld, 'adb.exe')
                    and found[0]['serials'][0] == 'emulator-5554', str(found)[:120]))

    # 4. kết nối: emulator-5554 và 127.0.0.1:5555 là cùng một máy; máy lạ mang tên giả lập duy nhất đang chạy
    real_run, real_port = adb_game.run_adb, adb_game.port_open
    real = {k: getattr(AdbGame, k) for k in ('capture_raw', 'read_size', 'game_open')}
    AdbGame.find = getattr(AdbGame, 'real_find', AdbGame.find)     # bộ test chung đã tắt hàm này (ui_data)
    fake = FakeAdb(['emulator-5554'], listening={'127.0.0.1:5555', '127.0.0.1:5565'})
    adb_game.run_adb = fake
    asked = []
    adb_game.port_open = lambda s, timeout=0.1: asked.append(s) or s in fake.listening
    try:
        emus = [{'name': 'BlueStacks', 'pid': 0, 'adb': 'adb.exe',
                 'serials': ['127.0.0.1:5555', '127.0.0.1:5565', '127.0.0.1:5575']}]
        g = AdbGame(base=(966, 543))
        g._main_window = lambda pid: 0
        g.shell = lambda cmd, timeout=10: None          # phiên adb shell giả: nhận lệnh
        ok = g.find(emus)
        connected = [c[1] for c in fake.calls if c[0] == 'connect']
        results.append(('tìm: chỉ connect cổng TCP đang mở và chưa có máy (5555 = emulator-5554, 5575 đóng), đặt tên theo '
                        'giả lập', ok and connected == ['127.0.0.1:5565'] and sorted(asked) == ['127.0.0.1:5565', '127.0.0.1:5575']
                        and g.devices == [('BlueStacks', 'emulator-5554'), ('BlueStacks', '127.0.0.1:5565')]
                        and g.serial == 'emulator-5554', f'{connected} {g.devices}'))
        fake.calls.clear()
        g6 = AdbGame(serial='192.168.1.5:5555')
        g6.shell = lambda cmd, timeout=10: None
        found6 = g6.find([dict(emus[0], name='LDPlayer')])      # không phụ thuộc bluestacks.conf của máy chạy test
        results.append(('địa chỉ ADB tự nhập -> connect luôn, không thử cổng trước; không kết nối được -> adb_no_device',
                        not found6 and [c[1] for c in fake.calls if c[0] == 'connect'] == ['192.168.1.5:5555']
                        and '192.168.1.5:5555' not in asked and g6.problem == 'adb_no_device', str(g6.problem)))

        # 5. chụp: chuẩn hoá về khung 966x543; click / cuộn đổi sang toạ độ 1920x1080
        sent = []
        g.shell = lambda cmd, timeout=10: sent.append(cmd)
        img = g.capture()
        g.click(483, 271)
        g.wheel(600, 300, 6)            # cuộn lên = vuốt xuống
        g.wheel(600, 300, -6)
        y = [int(c.split()[3]) for c in sent[1:]], [int(c.split()[5]) for c in sent[1:]]
        results.append(('chụp -> 966x543; click (483, 271) -> input tap 960 539; cuộn lên = vuốt xuống, cuộn xuống = vuốt lên',
                        img.shape == (543, 966, 3) and g.size == (1920, 1080) and sent[0] == 'input tap 960 539'
                        and y[1][0] > y[0][0] and y[1][1] < y[0][1], str(sent)))
        results.append(('Epic Seven đang mở (dumpsys window có epic7)', g.game_open(), ''))

        # 5a. độ phân giải: chỉ đọc 12 byte đầu của screencap rồi dừng adb; không đọc được -> None, giữ cỡ cũ
        real_popen, killed = adb_game.subprocess.Popen, []

        class Screencap:
            def __init__(self, data):
                self.stdout = io.BytesIO(data)

            def kill(self):
                killed.append(self.stdout.tell())

            def wait(self, timeout=None):
                return 0
        try:
            adb_game.subprocess.Popen = lambda *a, **k: Screencap(raw_image(1280, 720, 16))
            g7 = AdbGame(serial='emulator-5554')
            g7.serial, g7.adb = 'emulator-5554', 'adb.exe'
            got = g7.read_size()
            adb_game.subprocess.Popen = lambda *a, **k: Screencap(b'')
            lost = g7.read_size()
        finally:
            adb_game.subprocess.Popen = real_popen
        results.append(('độ phân giải: đọc 12 byte đầu rồi dừng adb (không tải cả ảnh); không đọc được -> giữ cỡ cũ',
                        got == (1280, 720) and killed[0] == 12 and lost is None and g7.size == (1280, 720), f'{got} {killed}'))

        # 5b. có máy nhưng chặn lệnh (BlueStacks tắt ADB vẫn cho chụp màn hình, chặn input / echo) -> không coi là tìm thấy
        def refuse(cmd, timeout=10):
            raise adb_game.AdbError('adb shell: ' + cmd)
        g4 = AdbGame()
        g4.shell = refuse
        ok_bs = g4.find(emus)
        g5 = AdbGame()
        g5.shell = refuse
        ok_ld = g5.find([dict(emus[0], name='LDPlayer')])
        results.append(('máy chặn lệnh ADB -> không tìm thấy; BlueStacks: adb_off_bluestacks, giả lập khác: adb_refused',
                        not ok_bs and g4.problem == 'adb_off_bluestacks' and g4.serial is None and not g4.devices
                        and not ok_ld and g5.problem == 'adb_refused', f'{g4.problem} {g5.problem}'))

        # 6. không có máy nào: BlueStacks tắt ADB -> báo đúng lý do
        fake.ready = []
        real_enabled = adb_game.bluestacks_adb_enabled
        adb_game.bluestacks_adb_enabled = lambda conf=None: False
        g2 = AdbGame()
        ok = g2.find(emus)
        adb_game.bluestacks_adb_enabled = real_enabled
        results.append(('BlueStacks tắt ADB -> không thấy máy, lý do adb_off_bluestacks', not ok
                        and g2.problem == 'adb_off_bluestacks', str(g2.problem)))
        g3 = AdbGame()
        results.append(('không có giả lập nào chạy -> adb_no_emulator', not g3.find([])
                        and g3.problem == 'adb_no_emulator', str(g3.problem)))
    finally:
        adb_game.run_adb, adb_game.port_open = real_run, real_port

    # 7. giao diện: nút chuyển Steam / Giả lập, Nâng cao chỉ hiện tuỳ chọn của nguồn đang chọn
    state = {'found': True}

    def fake_find(self, emulators=None):
        self.devices = [('BlueStacks', 'emulator-5554'), ('LDPlayer', 'emulator-5556')] if state['found'] else []
        self.problem = None if state['found'] else state.get('problem', 'adb_off_bluestacks')
        self.count = len(self.devices)
        if self.devices:
            self.emulator, self.serial = self.devices[0]
        return bool(self.devices)

    ui_data({'language': 'vi', 'source': 'emulator', 'limits': {'max_refreshes': 10}})
    app.AdbGame.find = fake_find
    app.AdbGame.read_size = lambda self: setattr(self, 'size', (1600, 900))
    app.AdbGame.game_open = lambda self: True
    errors = []
    real_error, real_steam = app.messagebox.showerror, app.GameWindow.find
    app.GameWindow.find = lambda self: False        # không tìm cửa sổ game Steam thật
    app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
    try:
        a = app.App()
        pump(a.root)
        results.append(('đã lưu Giả lập -> bot dùng ADB, trạng thái ghi tên + độ phân giải, có ô chọn máy (2 máy)',
                        a.window is a.emu_window and a.win_label.cget('text') == '● BlueStacks (1600 × 900)'
                        and a.device_box.winfo_manager() == 'pack' and not a.fix_row.winfo_manager(),
                        a.win_label.cget('text')))
        results.append(('Nâng cao (Giả lập): có Địa chỉ ADB, không có Kích thước / Tự mở lại game',
                        a.emu_adv.winfo_manager() == 'pack' and not a.steam_adv.winfo_manager(), ''))
        a.device_box.current(1)
        a.select_device()
        results.append(('chọn máy thứ hai -> bot điều khiển máy đó', a.emu_window.serial == 'emulator-5556'
                        and 'LDPlayer' in a.win_label.cget('text'), a.win_label.cget('text')))
        results.append(('16:9 + game đang mở -> sẵn sàng chạy', a.ready_window() and not errors, str(errors)))
        app.AdbGame.read_size = lambda self: setattr(self, 'size', (1600, 1200))
        results.append(('màn hình 4:3 -> không chạy, báo đổi độ phân giải 16:9', not a.ready_window()
                        and errors and '1600 × 1200' in errors[-1], errors[-1][:60] if errors else ''))
        app.AdbGame.read_size = lambda self: setattr(self, 'size', (1600, 900))

        state['found'] = False
        a.find_window()
        pump(a.root)
        results.append(('BlueStacks tắt ADB -> trạng thái báo lý do, hiện "Bật ADB giúp tôi" + "Cách bật ADB", ẩn ô chọn máy',
                        a.win_label.cget('text') == '● ' + i18n.t('emu_adb_off') and a.help_link.winfo_manager() == 'pack'
                        and a.enable_btn.winfo_manager() == 'pack' and a.fix_row.winfo_manager() == 'pack'
                        and not a.device_box.winfo_manager(), a.win_label.cget('text')))
        results.append(('BlueStacks tắt ADB -> Bắt đầu báo bấm "Bật ADB giúp tôi"', not a.ready_window()
                        and errors[-1] == i18n.t('err_emu_adb_off'), errors[-1][:60]))

        # Bật ADB giúp tôi: hỏi trước; BlueStacks còn chạy thì chỉ chờ, đóng hẳn rồi mới ghi cài đặt
        asked, wrote, running = [], [], {'on': True}
        real_ask, real_enable, real_detect = app.messagebox.askokcancel, app.enable_bluestacks_adb, app.detect_emulators
        app.messagebox.askokcancel = lambda title, msg, **k: asked.append(msg) or True
        app.enable_bluestacks_adb = lambda: wrote.append(1)
        app.detect_emulators = lambda: [{'name': 'BlueStacks'}] if running['on'] else []
        try:
            a.enable_btn.invoke()
            pump(a.root, 1.3)
            waiting = a.win_label.cget('text')
            results.append(('bấm "Bật ADB giúp tôi" -> hỏi trước; BlueStacks còn mở -> chờ, chưa ghi',
                            asked == [i18n.t('msg_enable_adb')] and not wrote and waiting == '● ' + i18n.t('emu_wait_close')
                            and not a.fix_row.winfo_manager(), waiting))
            running['on'] = False
            state['problem'] = 'adb_no_emulator'        # BlueStacks đã đóng
            pump(a.root, 1.3)
            log = a.log_box.get('1.0', 'end')
            results.append(('BlueStacks đóng -> ghi cài đặt một lần, báo mở lại BlueStacks, nhật ký có hướng dẫn',
                            wrote == [1] and a.win_label.cget('text') == '● ' + i18n.t('emu_adb_on')
                            and '.arkysuite.bak' in log, a.win_label.cget('text')))
            state['found'] = True
            a.find_window()
            results.append(('mở lại BlueStacks, Tìm lại -> kết nối, trạng thái như thường',
                            a.win_label.cget('text') == '● BlueStacks (1600 × 900)' and not a.adb_turned_on,
                            a.win_label.cget('text')))
            state['found'], state['problem'] = False, 'adb_off_bluestacks'
            a.find_window()
        finally:
            app.messagebox.askokcancel, app.enable_bluestacks_adb = real_ask, real_enable
            app.detect_emulators = real_detect

        a.source_var.set('steam')
        a.change_source()
        pump(a.root)
        results.append(('chuyển sang Steam -> tìm cửa sổ Steam, Nâng cao có Kích thước / Tự mở lại, ẩn Địa chỉ ADB',
                        a.window is a.steam_window and a.steam_adv.winfo_manager() == 'pack'
                        and not a.emu_adv.winfo_manager() and not a.fix_row.winfo_manager()
                        and a.win_label.cget('text') == '● ' + i18n.t('win_not_found'), a.win_label.cget('text')))
        # chuyển sang Giả lập: tìm ở luồng nền nên giao diện không đứng; đổi ý về Steam giữa chừng thì bỏ kết quả cũ
        state['found'] = True

        def slow_find(self, emulators=None):
            time.sleep(0.4)                     # adb chậm (lần đầu sau khi bật máy: ~5 giây)
            return fake_find(self, emulators)
        app.AdbGame.find = slow_find
        a.source_var.set('emulator')
        t0 = time.perf_counter()
        a.change_source()
        spent = time.perf_counter() - t0
        searching = (a.win_label.cget('text'), str(a.start_btn.cget('state')))
        a.show_window_status()                  # đổi nền / ngôn ngữ giữa lúc tìm: ô Game vẫn báo đang tìm
        redrawn = a.win_label.cget('text')
        pump(a.root, 0.9)
        results.append(('chuyển sang Giả lập -> báo đang tìm ngay (cả khi vẽ lại), khoá Bắt đầu, giao diện không đứng; tìm xong hiện máy',
                        spent < 0.1 and searching == ('● ' + i18n.t('emu_searching'), 'disabled') and redrawn == searching[0]
                        and a.window is a.emu_window
                        and a.win_label.cget('text') == '● BlueStacks (1600 × 900)' and str(a.start_btn.cget('state')) == 'normal',
                        f'{spent:.3f}s {searching} {a.win_label.cget("text")}'))
        a.source_var.set('steam')
        a.change_source()
        a.source_var.set('emulator')
        a.change_source()
        a.source_var.set('steam')               # đổi ý khi chưa tìm xong
        a.change_source()
        unlocked = (str(a.scan_btn.cget('state')), str(a.start_btn.cget('state')))
        pump(a.root, 0.9)
        results.append(('đổi ý về Steam khi đang tìm giả lập -> bỏ kết quả cũ, vẫn ở Steam, mở lại Quét thử / Bắt đầu',
                        a.window is a.steam_window and a.win_label.cget('text') == '● ' + i18n.t('win_not_found')
                        and unlocked == ('normal', 'normal') and str(a.start_btn.cget('state')) == 'normal',
                        f"{a.win_label.cget('text')} {unlocked}"))
        app.AdbGame.find = fake_find
        a.lock_settings(True)
        segs = [w for w, _ in a._settings_widgets if w.winfo_class() == 'TRadiobutton']
        results.append(('đang chạy -> nút chuyển bị khoá', len(segs) == 2
                        and all(s.instate(['disabled']) for s in segs), ''))
        a.lock_settings(False)
        a.adb_var.set('127.0.0.1:5617')
        a.apply_adb_address()
        a.save_settings()
        saved = a.load_settings()
        results.append(('lưu cài đặt: nguồn + địa chỉ ADB', saved.get('source') == 'steam'
                        and saved.get('adb_serial') == '127.0.0.1:5617' and a.emu_window.wanted == '127.0.0.1:5617',
                        str({k: saved.get(k) for k in ('source', 'adb_serial')})))
        a.root.destroy()

        # lần đầu (chưa lưu nguồn): không thấy Steam mà có giả lập đang chạy -> chọn Giả lập
        ui_data({'language': 'vi'})
        app.AdbGame.find = fake_find
        app.detect_emulators = lambda: [{'name': 'MuMu'}]
        b = app.App()
        pump(b.root)
        first = b.source_var.get()
        b.root.destroy()
        results.append(('lần đầu: không thấy Steam, có giả lập -> chọn Giả lập', first == 'emulator', first))
    finally:
        app.messagebox.showerror, app.GameWindow.find = real_error, real_steam
        for k, v in real.items():
            setattr(AdbGame, k, v)
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
