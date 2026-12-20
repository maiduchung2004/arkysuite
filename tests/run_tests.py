"""Test cửa sổ chung với sáu tool thật (dữ liệu tạm, không đụng tới game). Chạy: python tests\\run_tests.py (khoảng 1 phút)."""
import ctypes
import gc
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import types
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import hub  # noqa: E402
import hotkey  # noqa: E402
import hub_link  # noqa: E402
import report  # noqa: E402
from fakes import sandbox_report  # noqa: E402

ctypes.windll.shcore.SetProcessDpiAwareness(2)
user32 = ctypes.windll.user32
# host.py (test_hub_killed) nạp file này rồi dựng cửa sổ chung ở tiến trình riêng: log của các tool (và logs/<tool>.prev.log khi
# mở lại) vào thư mục tạm của test, không vào logs/ của thư mục mã nguồn
if os.environ.get('HUB_TEST_DIR'):
    hub.LOGS = os.path.join(os.environ['HUB_TEST_DIR'], 'logs')


def patient(action, secs=2.0):
    """Windows: file vừa được os.replace có thể còn bị khoá một lúc (trình diệt virus quét) → PermissionError [Errno 13].
    Thử lại tới `secs` giây: lỗi này từng làm bộ test đỏ chập chờn, cả trên bản chưa sửa gì (07/12)."""
    end = time.time() + secs
    while True:
        try:
            return action()
        except PermissionError:
            if time.time() > end:
                raise
            time.sleep(0.05)


def read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def read_text(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


# Idle Forge mở được trong test khi đã có app.py và môi trường Python riêng (run.bat trong idle-forge)
FORGE = os.path.join(os.path.dirname(HERE), 'idle-forge')
FORGE_READY = all(os.path.exists(os.path.join(FORGE, p)) for p in ('app.py', os.path.join('.venv', 'installed.ok')))
# Auto Labyrinth: tương tự, cần môi trường Python riêng (run.bat trong auto-labyrinth)
LABY = os.path.join(os.path.dirname(HERE), 'auto-labyrinth')
LABY_READY = all(os.path.exists(os.path.join(LABY, p)) for p in ('app.py', os.path.join('.venv', 'installed.ok')))
# Các tool đã phát hành: bộ test này chỉ dựng, đọc tài liệu và kiểm script của đúng các tool này. Tool đang làm dở tự kiểm trong
# tests/ của nó, nên hub.py có thêm tool đó hay thư mục của nó có hay không thì bộ test này vẫn như nhau. Tool mới phát hành thì
# thêm mã của nó vào đây.
SHIPPED = ('secret-shop', 'auto-repeat-battle', 'draft-helper', 'gear-check', 'idle-forge', 'auto-labyrinth')
SHIPPED_TOOLS = [t for t in hub.TOOLS if t[0] in SHIPPED]


class TestPage(hub.Page):
    def command(self):
        return [os.path.join(HERE, 'child.py'), self.folder]


class HubTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, HUB_TEST_DIR=self.tmp)
        self.env.start()
        self.logs = mock.patch.object(hub, 'LOGS', os.path.join(self.tmp, 'logs'))
        self.logs.start()
        self.asked = []                             # test không bao giờ hỏi GitHub: fetch_latest giả trả về self.latest
        self.latest = None
        self.net = mock.patch.object(hub, 'fetch_latest', lambda: self.asked.append(1) or self.latest)
        self.net.start()
        self.lang = mock.patch.object(hub, 'detect_language', lambda: 'en')     # Windows tiếng gì thì test vẫn chạy bằng tiếng Anh
        self.lang.start()
        # Hộp thoại Có / Không của cửa sổ chung không bao giờ hiện thật (lỗi bất ngờ trong cửa sổ chung giờ hỏi có muốn báo lỗi
        # không): ghi lại rồi trả lời self.answer
        self.dialogs, self.answer = [], False
        ask = mock.patch.object(hub.messagebox, 'askyesno', lambda title, message, **kw: self.dialogs.append((title, message, kw.get('icon')))
                                or self.answer)
        ask.start()
        self.addCleanup(ask.stop)
        report._prompts.clear()
        self.settings, self.slowest = os.path.join(self.tmp, 'settings.json'), 0
        self.h = None

    def tearDown(self):
        if self.h and self.h.pages:
            for p in self.h.pages:
                if p.proc:
                    p.proc.kill()
                    p.proc.wait(5)
        try:
            self.h.root.after_cancel(self.h.poll_job)
            self.h.root.destroy()
        except (tk.TclError, AttributeError):
            pass
        self.logs.stop()
        self.net.stop()
        self.lang.stop()
        self.env.stop()
        time.sleep(0.2)
        self.h = self.shop = self.repeat = self.draft = self.gear = self.forge = self.laby = None
        report._windows.clear()                     # cửa sổ báo lỗi (đã đóng cùng cửa sổ chung) cũng phải dọn ở luồng chính
        report._prompts.clear()
        gc.collect()                                # dọn Tk ở luồng chính: để luồng khác dọn thì Tcl dừng cả chương trình
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ công cụ
    def open(self, **settings):
        with open(self.settings, 'w', encoding='utf-8') as f:
            json.dump({'accepted': hub.CLICKERS, **settings}, f)
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        # Cửa sổ gần như trong suốt nhưng vẫn nhận chuột: một cú bấm thật (người đang dùng máy, bộ test khác chạy cùng lúc) trúng
        # dòng Auto Repeat Battle trong danh sách là chọn nhầm tool, test_warning_before_a_tool_that_clicks từng đỏ chập chờn vì vậy.
        # WS_EX_TRANSPARENT: chuột đi xuyên qua; test chỉ dùng invoke / event_generate
        root.update_idletasks()
        frame = user32.GetParent(root.winfo_id())
        user32.SetWindowLongW(frame, -20, user32.GetWindowLongW(frame, -20) | 0x80020)     # GWL_EXSTYLE: WS_EX_LAYERED | WS_EX_TRANSPARENT
        self.h = hub.Hub(root, self.settings, SHIPPED_TOOLS, page=TestPage)
        pages = {p.key: p for p in self.h.pages}
        self.shop, self.repeat, self.draft, self.gear, self.forge, self.laby = (pages[key] for key in SHIPPED)
        return self.h

    @staticmethod
    def face(h):
        """Mặt Arky đang hiện (bộ biểu cảm: mỗi mặt một ảnh riêng)."""
        shown = [m for m, img in h.moods.items() if str(img) == h.arky.cget('image')]
        assert len(shown) == 1 and shown[0] == h.mood, (shown, h.mood)
        return h.mood

    def wait(self, done, secs=25, what='điều kiện'):
        end = time.time() + secs
        while time.time() < end:
            t = time.time()
            try:
                self.h.root.update()
            except tk.TclError:                     # cửa sổ chung vừa đóng
                self.assertTrue(done(), what)
                return
            self.slowest = max(self.slowest, time.time() - t)
            if done():
                return
            time.sleep(0.01)
        logs = {p.key: open(os.path.join(hub.LOGS, p.key + '.log'), encoding='utf-8', errors='replace').read()[-1500:]
                for p in self.h.pages if os.path.exists(os.path.join(hub.LOGS, p.key + '.log'))}
        self.fail(f'quá {secs} giây mà chưa có: {what}. Log: {logs}')

    def pump(self, secs=0.5):
        end = time.time() + secs
        self.wait(lambda: time.time() > end, secs + 5)

    def ask(self, page, code):
        """Chạy mã trong tool (a = App của nó), trả về biến `out`."""
        path, out = (os.path.join(self.tmp, page.key + ext) for ext in ('.cmd', '.out'))
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            f.write(code)
        patient(lambda: os.replace(path + '.tmp', path))
        self.wait(lambda: os.path.exists(out), what=f'trả lời của {page.key}')
        got = patient(lambda: read_json(out))
        patient(lambda: os.remove(out))
        self.assertFalse(isinstance(got, str) and got.startswith('ERROR'), got)
        return got

    def ready(self, page):
        self.h.select(page)
        self.wait(lambda: page.ready, what=f'{page.key} mở xong')
        self.pump()

    def dark_bar(self):
        value = ctypes.c_int(-1)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(user32.GetParent(self.h.root.winfo_id()), 20, ctypes.byref(value), 4)
        return value.value == 1

    def can_resize(self):
        return user32.GetWindowLongW(user32.GetParent(self.h.root.winfo_id()), -16) & 0x50000 == 0x50000

    def fits(self, page):
        """Khung trong cửa sổ chung đúng bằng cỡ tool cần (cỡ nội dung, hoặc cỡ nhỏ nhất tool báo nếu lớn hơn: mở / gập mục
        Nâng cao không đổi cỡ cửa sổ), và tool phủ kín khung."""
        want = self.ask(page, 'a.root.update_idletasks(); out = [a.root.winfo_reqwidth(), a.root.winfo_reqheight(), a.root.winfo_width(), a.root.winfo_height()]')
        need = tuple(max(a, b or 0) for a, b in zip(want[:2], page.state.get('minsize') or (0, 0)))
        self.assertEqual((page.frame.winfo_width(), page.frame.winfo_height()), need)
        self.assertEqual(tuple(want[2:]), need)

    # ------------------------------------------------------------ test
    def test_settings(self):
        for text in ('', '[]', '{"theme": 3, "tool": "x", "pos": [1, "a"], "size": 5, "accepted": 1, "updates": 0, "checked": "x", '
                     '"latest": "new", "dismissed": 2}'):
            with open(self.settings, 'w', encoding='utf-8') as f:
                f.write(text)
            self.assertEqual(hub.load_settings(self.settings), {'theme': 'dark', 'language': 'en', 'tool': 'secret-shop', 'pos': None,
                                                                'size': [640, 560], 'accepted': [], 'updates': True, 'sound': None,
                                                                'pin_game': None, 'topmost': None, 'close_to_tray': False,
                                                                'checked': 0, 'checklist': {'server': '', 'enabled': False, 'progress': {}},
                                                                'latest': None, 'dismissed': None})

    def test_tray_relaunch_restores_the_hidden_hub(self):
        h = self.open(tool='secret-shop', accepted=[])
        with mock.patch.object(ctypes.windll.shell32, 'Shell_NotifyIconW', return_value=True):
            try:
                h.tray_var.set(True)
                h.toggle_close_tray()
                self.assertTrue(hub.load_settings(self.settings)['close_to_tray'])
                h.close()                                               # bật công tắc: bấm X thu xuống khay
                self.assertEqual(h.root.state(), 'withdrawn')
                self.assertTrue(h.tray_hidden)
                hub.reopen()
                self.wait(lambda: h.root.state() == 'normal', what='restore from the notification area')
                self.assertFalse(h.tray_hidden)
            finally:
                h.close(force=True)

    def test_tray_balloon_when_a_run_ends(self):
        """Cửa sổ chung ẩn ở khay: tool chạy xong / dừng vì lỗi thì báo một lần bằng bong bóng; người dùng tự dừng hoặc cửa sổ
        đang hiện thì không báo. Bấm vào bong bóng mở lại cửa sổ chung ở đúng tool đó."""
        h = self.open(tool='secret-shop', accepted=[])
        shown = []

        def run(page, *steps):
            for color, busy in steps:
                h.tool_said(page, {'status': [color, color], 'busy': busy})

        with mock.patch.object(ctypes.windll.shell32, 'Shell_NotifyIconW', return_value=True), \
                mock.patch.object(hub.Tray, 'notify', lambda tray, title, body: shown.append((title, body)) or True):
            try:
                h.tray_var.set(True)
                h.toggle_close_tray()
                h.close()                                               # thu xuống khay
                self.assertTrue(h.tray_hidden)
                run(self.repeat, ('ok', True), ('ok', False))           # chạy xong
                self.assertEqual(shown, [('Auto Repeat Battle', 'Run finished')])
                run(self.forge, ('ok', True), ('bad', False))           # dừng vì lỗi
                self.assertEqual(shown[1:], [("Artena's Idle Forge", 'Stopped: please check')])
                del shown[:]
                run(self.repeat, ('ok', True), ('warn', True), ('warn', False))     # tự dừng: Đang dừng -> Đã dừng
                run(self.shop, ('ok', True), ('warn', True), ('ok', False))         # Secret Shop: Đang dừng -> Xong
                run(self.shop, ('accent', True), ('muted', False))                  # quét xong
                self.assertEqual(shown, [])
                h.tool_said(self.repeat, {'busy': True})
                h.tool_ended(self.repeat, 1)                            # tool thoát vì lỗi giữa lúc đang chạy
                self.assertEqual(shown, [('Auto Repeat Battle', 'Stopped: please check')])
                h.balloon_clicked()                                     # bấm vào bong bóng: mở lại ở tool đó
                self.wait(lambda: h.root.state() == 'normal', what='restore from the balloon')
                self.assertFalse(h.tray_hidden)
                self.assertIs(h.page, self.repeat)
                del shown[:]
                run(self.forge, ('ok', True), ('ok', False))            # cửa sổ đang hiện: không báo thêm
                run(self.forge, ('ok', True), ('bad', False))
                self.assertEqual(shown, [])
            finally:
                h.close(force=True)

    def test_new_version(self):
        """Có bản mới: Arky báo trong bong bóng thoại, nút Download mở trang tải về, × ẩn tới bản sau. Hỏi GitHub tối đa một lần
        mỗi ngày, tắt được."""
        self.latest = 'v99.0.0'
        h = self.open(tool='secret-shop', accepted=[])
        news = h.bubble
        self.wait(lambda: news.winfo_ismapped(), what='bong bóng báo bản mới')
        self.assertEqual(self.asked, [1])
        self.assertEqual(news.itemcget(h.news, 'text'), 'Version 99.0.0 is out!')
        self.assertIn(hub.VERSION, h.version_label['text'])
        saved = hub.load_settings(self.settings)
        self.assertEqual(saved['latest'], 'v99.0.0')
        self.assertLess(abs(saved['checked'] - time.time()), 60)          # ghi ngay: tắt ngang thì lần sau vẫn không hỏi lại
        rows = max(p.row.winfo_rooty() + p.row.winfo_height() for p in h.pages)
        self.assertTrue(h.arky.winfo_ismapped() and h.version_label.winfo_ismapped())
        # từ trên xuống, không chồng lên nhau: danh sách tool, bong bóng, Arky, số phiên bản
        self.assertLess(rows, news.winfo_rooty())
        self.assertLessEqual(news.winfo_rooty() + news.winfo_height(), h.arky.winfo_rooty())
        self.assertLessEqual(h.arky.winfo_rooty() + h.arky.winfo_height(), h.version_label.winfo_rooty())
        with mock.patch.object(hub.webbrowser, 'open') as browse:
            h.news_button.event_generate('<Button-1>')
            browse.assert_called_once_with(hub.RELEASES)
        h.check_updates()                           # chưa tới một ngày: dùng kết quả đã lưu, không hỏi lại
        self.pump(0.3)
        self.assertEqual(self.asked, [1])
        self.assertTrue(news.winfo_ismapped())
        h.apply_theme('light')                      # đổi màu: vẽ lại bong bóng theo màu mới
        self.assertEqual(h.news_close['bg'], hub.PALETTES['light']['panel'])
        h.apply_theme('dark')
        h.news_close.event_generate('<Button-1>')   # ×: ẩn tới bản sau, nhớ cả khi mở lại
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual(hub.load_settings(self.settings)['dismissed'], 'v99.0.0')
        h.got_latest('v99.1.0')
        self.pump(0.3)
        self.assertTrue(news.winfo_ismapped())
        h.check_var.set(False)                      # menu của số phiên bản: tắt -> ẩn bong bóng, không hỏi nữa
        h.toggle_updates()
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.assertFalse(hub.load_settings(self.settings)['updates'])
        h.cfg['checked'] = 0
        h.check_updates()
        self.pump(0.3)
        self.assertEqual(self.asked, [1])
        h.check_var.set(True)                       # bật lại, đã quá một ngày: hỏi; bản trên GitHub không mới hơn -> không báo
        self.latest = 'v' + hub.VERSION
        h.toggle_updates()
        self.wait(lambda: len(self.asked) == 2, what='hỏi lại GitHub')
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.latest, h.cfg['checked'] = None, 0     # không vào được mạng: không báo, không ghi lần hỏi, lần mở sau hỏi lại
        h.check_updates()
        self.wait(lambda: len(self.asked) == 3, what='hỏi lại GitHub')
        self.pump(0.3)
        self.assertEqual((h.cfg['checked'], h.cfg['latest']), (0, 'v' + hub.VERSION))
        self.assertFalse(news.winfo_ismapped())

    def test_check_for_updates(self):
        """Kiểm tra bản cập nhật (menu dưới Arky): hỏi GitHub ngay, kể cả khi đã tắt báo bản mới; luôn trả lời trong bong bóng,
        kể cả bản đã bấm × trước đó; không hỏi được thì hỏi có mở trang tải về không."""
        self.latest = 'v' + hub.VERSION
        h = self.open(tool='secret-shop', accepted=[], updates=False)
        news = h.bubble
        self.pump(0.3)
        self.assertEqual(self.asked, [])                        # đã tắt báo bản mới: không tự hỏi
        h.check_now()
        self.assertEqual(news.itemcget(h.news, 'text'), 'Checking for updates…')
        h.check_now()                                           # đang hỏi: bấm thêm không hỏi thêm
        self.wait(lambda: h.manual == 'latest', what='đã là bản mới nhất')
        self.pump(0.3)
        self.assertEqual(self.asked, [1])
        self.assertTrue(news.winfo_ismapped())
        self.assertEqual(news.itemcget(h.news, 'text'), f'You have the latest version ({hub.VERSION})')
        self.assertEqual(news.itemcget(h.news_button_item, 'state'), 'hidden')
        self.assertEqual(self.face(h), 'happy')                 # đã là bản mới nhất: Arky cười
        h.news_close.event_generate('<Button-1>')               # ×: chỉ ẩn bong bóng, không ghi là bỏ qua bản nào
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual(self.face(h), 'idle')
        self.assertIsNone(hub.load_settings(self.settings)['dismissed'])
        self.latest, h.cfg['dismissed'] = 'v99.0.0', 'v99.0.0'   # bản mới đã bấm × trước đó: hỏi tay thì vẫn báo
        h.check_now()
        self.wait(lambda: h.manual == 'news', what='có bản mới')
        self.pump(0.3)
        self.assertTrue(news.winfo_ismapped())
        self.assertEqual(news.itemcget(h.news, 'text'), 'Version 99.0.0 is out!')
        self.assertEqual(news.itemcget(h.news_button_item, 'state'), 'normal')
        self.assertEqual(self.face(h), 'update')                # có bản mới: Arky lấp lánh
        h.news_close.event_generate('<Button-1>')
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual(self.face(h), 'idle')
        self.latest = None                                      # không vào được mạng: hộp thoại, Có -> mở trang tải về
        faces = []                                              # trong lúc hộp thoại mở: Arky buồn
        with mock.patch.object(hub.messagebox, 'askyesno', side_effect=lambda *a, **k: faces.append(self.face(h)) or True) as ask,                 mock.patch.object(hub.webbrowser, 'open') as browse:
            h.check_now()
            self.wait(lambda: ask.called, what='hộp thoại không kiểm tra được')
            browse.assert_called_once_with(hub.RELEASES)
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual((faces, self.face(h)), (['sad'], 'idle'))

    def test_warning_before_a_tool_that_clicks(self):
        h = self.open(tool='secret-shop', accepted=[])
        shown = lambda: (h.notice_text.cget('text'), h.again.cget('text'), bool(h.cancel.winfo_manager()))      # noqa: E731
        warning = lambda page: (hub.t('warning', name=page.name), 'I understand', True)                         # noqa: E731
        self.pump()
        self.assertEqual(shown(), warning(self.shop))
        h.set_language('vi')                                                        # menu dưới Arky: đổi ngay chữ đang hiện
        self.assertEqual(shown(), (hub.t('warning', name=self.shop.name), 'Tôi đã hiểu', True))
        self.assertIn('tự bấm trong game', shown()[0])
        h.set_language('en')
        self.assertEqual(shown(), warning(self.shop))
        h.cancel.invoke()                                                           # chưa có tool nào để quay lại
        self.assertIn('was not opened', shown()[0])
        self.assertEqual(shown()[1:], ('Start', False))
        h.again.invoke()
        self.assertEqual(shown(), warning(self.shop))
        self.assertIsNone(self.shop.proc)
        self.ready(self.draft)                                                      # chỉ nhìn màn hình: không hỏi
        h.select(self.repeat)
        self.assertEqual(shown(), warning(self.repeat))
        h.select(self.shop)
        self.assertEqual(shown(), warning(self.shop))
        h.cancel.invoke()
        self.assertIs(h.page, self.draft)
        self.assertTrue(self.draft.frame.winfo_manager())
        self.assertEqual([self.shop.proc, self.repeat.proc], [None, None])
        h.select(self.repeat)
        h.again.invoke()
        self.assertEqual(hub.load_settings(self.settings)['accepted'], ['auto-repeat-battle'])      # ghi ngay, lần sau không hỏi lại
        self.assertIn('idle-forge', hub.CLICKERS)
        h.select(self.forge)                                                        # Idle Forge cũng tự bấm: hỏi trước
        self.assertEqual(shown(), warning(self.forge))
        self.assertIsNone(self.forge.proc)
        h.select(self.repeat)
        self.wait(lambda: self.repeat.ready, what='mở sau khi đồng ý')
        self.pump()
        self.fits(self.repeat)
        h.select(self.shop)                                                         # mỗi tool hỏi riêng
        self.assertEqual(shown(), warning(self.shop))
        self.close_all()

    def test_switching_theme_pin_and_compact(self):
        h = self.open(theme='dark', tool='secret-shop')
        self.ready(self.shop)
        self.fits(self.shop)
        self.assertEqual(self.ask(self.shop, 'out = a.theme_var.get()'), 'dark')    # tool đang để nền sáng: theo cửa sổ chung
        self.assertEqual(self.shop.label.cget('text'), 'Not started')
        self.assertIsNone(self.draft.proc)                                          # chỉ mở tool khi được chọn
        self.assertFalse(self.can_resize())                                         # cỡ cố định, chung cho mọi tool
        window = user32.GetParent(h.root.winfo_id())
        size = [h.root.winfo_width(), h.root.winfo_height()]
        self.assertEqual(size, [h.px(n) for n in hub_link.WINDOW_SIZE])                  # 16:9

        self.ready(self.draft)
        self.fits(self.draft)
        self.assertEqual([h.root.winfo_width(), h.root.winfo_height()], size)       # đổi tool: cửa sổ không đổi cỡ
        self.assertFalse(self.can_resize())
        self.assertTrue(self.dark_bar())
        self.assertEqual(h.root.attributes('-topmost'), 1)                          # Draft Helper ghim trên game
        self.assertFalse(self.shop.frame.winfo_ismapped())

        # đổi màu ở một tool thì cửa sổ chung và tool kia đổi theo
        self.ask(self.draft, 'a.toggle_theme()')
        self.wait(lambda: h.cfg['theme'] == 'light', what='cửa sổ chung đổi màu')
        self.assertFalse(self.dark_bar())
        for p in h.pages:                                                           # icon tool: bản bóng đậm của giao diện sáng
            self.assertEqual(p.image.cget('image'), str(p.icons['light']))
            self.assertNotEqual(str(p.icons['light']), str(p.icons['dark']))
        self.wait(lambda: self.ask(self.shop, 'out = a.theme_var.get()') == 'light', what='Secret Shop đổi màu')

        # ngôn ngữ chung: đổi ở một tool thì cửa sổ chung và tool kia đổi theo; đổi ở cửa sổ chung thì mọi tool đổi theo
        self.ask(self.draft, 'a.set_language("vi")')
        self.wait(lambda: h.cfg['language'] == 'vi', what='cửa sổ chung đổi ngôn ngữ')
        self.wait(lambda: self.shop.label.cget('text') == 'Chưa chạy', what='Secret Shop đổi ngôn ngữ')
        self.assertEqual(self.ask(self.draft, 'out = a.tabs.tab(a.tab_heroes, "text")'), 'Tướng của tôi')
        h.set_language('en')
        self.wait(lambda: self.shop.label.cget('text') == 'Not started', what='Secret Shop đổi lại tiếng Anh')
        self.wait(lambda: self.ask(self.draft, 'out = a.tabs.tab(a.tab_heroes, "text")') == 'My heroes', what='Draft Helper đổi lại')
        # trong cửa sổ chung, ngôn ngữ chỉ đổi ở menu dưới Arky: không có ô Ngôn ngữ trong Nâng cao của tool
        self.assertEqual(self.ask(self.shop, 'out = a.lang_box.master.winfo_manager()'), '')
        self.assertEqual(self.ask(self.draft, 'out = a.lang_box.winfo_manager()'), '')
        # 2 nút liên kết chung ở cuối thanh biểu tượng: GitHub mở trang mã nguồn; Ủng hộ mở menu (mục chưa có thì mờ)
        for page, bar in ((self.shop, 'bar'), (self.draft, 'icons')):
            self.assertEqual(self.ask(page, f'import support; got = []; support.webbrowser.open = got.append; '
                                            f'a.{bar}.buttons["github"].invoke(); out = got'), ['https://github.com/maiduchung2004/arkysuite'])
        menu = self.ask(self.shop, 'import support; menus = []; tk.Menu.tk_popup = lambda m, x, y: menus.append(m); '
                                   'support.QR_FILE = "missing.png"; a.bar.buttons["sponsor"].invoke(); m = menus[0]; '
                                   'out = [(m.entrycget(i, "label"), m.entrycget(i, "state")) for i in (0, 1)]')
        self.assertEqual(menu, [['GitHub Sponsors (coming soon)', 'disabled'], ['Bank transfer QR (Vietnam) (coming soon)', 'disabled']])

        # thu gọn: chỉ còn gợi ý, danh sách tool ẩn đi
        self.ask(self.draft, 'a.toggle_compact()')
        self.wait(lambda: not h.menu.winfo_ismapped(), what='ẩn danh sách')
        self.pump()
        self.fits(self.draft)
        self.ask(self.draft, 'a.toggle_compact()')
        self.wait(lambda: h.menu.winfo_ismapped(), what='hiện danh sách')
        self.pump()
        self.fits(self.draft)
        self.ask(self.draft, 'a.toggle_topmost()')
        self.wait(lambda: h.root.attributes('-topmost') == 0, what='bỏ ghim')

        # cửa sổ chi tiết tướng: nằm cạnh cửa sổ chung, thuộc về cửa sổ chung nên không bị nó che
        x, y, owner = self.ask(self.draft, 'a.show_hero(next(iter(a.names))); w = a.hero_win; w.update(); import ctypes; u = ctypes.windll.user32; '
                                           'out = [w.winfo_x(), w.winfo_y(), u.GetWindow(u.GetParent(w.winfo_id()), 4)]')
        self.assertEqual(owner, user32.GetParent(h.root.winfo_id()))
        self.assertTrue(x >= h.root.winfo_x() + h.root.winfo_width() or x < h.root.winfo_x() or x >= h.root.winfo_rootx(), x)
        self.ask(self.draft, 'a.hero_win.destroy()')

        self.h.select(self.shop)
        self.pump()
        self.fits(self.shop)
        self.assertEqual([h.root.winfo_width(), h.root.winfo_height()], size)
        self.assertFalse(self.can_resize())
        self.assertEqual(user32.GetParent(h.root.winfo_id()), window)               # dựng lại cửa sổ = màn hình loé trắng
        print(f'\n  cửa sổ chung khựng lâu nhất: {self.slowest:.2f} giây')
        self.close_all()

    def test_sync_sound_and_pin_between_tools(self):
        """Bật / tắt Thông báo (sound) và Ghim ở một tool phải đồng bộ sang các tool cùng nhóm."""
        h = self.open(tool='secret-shop')
        self.ready(self.shop)
        h.select(self.repeat)
        self.ready(self.repeat)
        h.select(self.draft)
        self.ready(self.draft)
        h.select(self.gear)
        self.ready(self.gear)

        self.ask(self.shop, 'a.toggle_sound()')
        self.wait(lambda: not h.cfg['sound'], what='hub tắt sound')
        self.wait(lambda: not self.ask(self.repeat, 'out = a.cfg.sound'), what='ARB tắt sound')
        self.wait(lambda: not self.ask(self.draft, "out = a.cfg['sound']"), what='Draft Helper tắt sound')

        self.ask(self.shop, 'a.apply_pin = lambda: None; a.toggle_pin()')
        self.wait(lambda: h.cfg['pin_game'], what='hub bật pin_game')
        self.wait(lambda: self.ask(self.repeat, 'out = a.cfg.pin_game'), what='ARB bật pin_game')
        self.assertTrue(self.ask(self.draft, "out = a.cfg['topmost']"))

        self.ask(self.draft, 'a.toggle_topmost()')
        self.wait(lambda: not h.cfg['topmost'], what='hub tắt topmost')
        self.wait(lambda: not self.ask(self.gear, "out = a.cfg['topmost']"), what='Gear Check tắt topmost')
        self.assertTrue(self.ask(self.shop, 'out = a.pin_var.get()'))

        saved = hub.load_settings(self.settings)
        self.assertFalse(saved['sound'])
        self.assertTrue(saved['pin_game'])
        self.assertFalse(saved['topmost'])
        self.close_all()

    ENV_KEYS = "import os; out = [os.environ.get(k) for k in ('ARKYSUITE_SOUND', 'ARKYSUITE_PIN_GAME', 'ARKYSUITE_TOPMOST')]"

    def test_first_launch_after_upgrade_keeps_each_tool_choice(self):
        """Cài đặt của cửa sổ chung từ bản 1.8.0 chưa có sound / pin_game / topmost: không đè lựa chọn đã lưu của tool. Tool
        mở đầu tiên của mỗi nhóm giữ lựa chọn của nó, cửa sổ chung lấy theo và lưu lại; từ đó đồng bộ trong đúng nhóm: sound
        cho mọi tool, pin_game cho các tool ghim game, topmost cho Draft Helper và Gear Check."""
        with open(os.path.join(self.tmp, 'repeat_settings.json'), 'w', encoding='utf-8') as f:
            json.dump({'sound': False, 'pin_game': True}, f)                       # Gear Check: mặc định không ghim (topmost False)
        h = self.open(tool='auto-repeat-battle')
        self.assertEqual([h.cfg['sound'], h.cfg['pin_game'], h.cfg['topmost']], [None, None, None])
        self.ready(self.repeat)
        self.assertEqual(self.ask(self.repeat, self.ENV_KEYS), [None, None, None])     # chưa biết: không gửi gì, tool giữ của nó
        self.assertEqual(self.ask(self.repeat, 'out = [a.cfg.sound, a.cfg.pin_game]'), [False, True])
        self.wait(lambda: h.cfg['sound'] is False and h.cfg['pin_game'] is True, what='hub lấy sound / pin_game của ARB')
        self.assertIsNone(h.cfg['topmost'])
        saved = hub.load_settings(self.settings)
        self.assertEqual([saved['sound'], saved['pin_game'], saved['topmost']], [False, True, None])

        self.ready(self.gear)
        self.assertIsNone(self.ask(self.gear, self.ENV_KEYS)[2])
        self.assertFalse(self.ask(self.gear, "out = a.cfg['topmost']"))               # bản 1.8.0 bật ghim Gear Check ở đây
        self.wait(lambda: h.cfg['topmost'] is False, what='hub lấy topmost của Gear Check')
        self.assertFalse(hub.load_settings(self.settings)['topmost'])

        self.ready(self.shop)                                                       # tool mở sau dùng giá trị chung đã có
        self.assertEqual(self.ask(self.shop, self.ENV_KEYS), ['0', '1', '0'])
        self.assertEqual(self.ask(self.shop, 'out = [a.sound_var.get(), a.pin_var.get()]'), [False, True])
        self.ready(self.draft)
        self.assertEqual(self.ask(self.draft, "out = [a.cfg['sound'], a.cfg['topmost']]"), [False, False])

        # sound: sang mọi tool
        self.ask(self.draft, 'a.toggle_sound()')
        self.wait(lambda: h.cfg['sound'] is True, what='hub bật sound')
        self.wait(lambda: self.ask(self.repeat, 'out = a.cfg.sound'), what='ARB bật sound')
        self.wait(lambda: self.ask(self.shop, 'out = a.sound_var.get()'), what='Secret Shop bật sound')
        self.wait(lambda: self.ask(self.gear, 'out = a.hub.sound'), what='Gear Check nhận sound')
        # pin_game: chỉ sang các tool ghim game
        self.ask(self.shop, 'a.apply_pin = lambda: None; a.toggle_pin()')
        self.wait(lambda: h.cfg['pin_game'] is False, what='hub tắt pin_game')
        self.wait(lambda: not self.ask(self.repeat, 'out = a.cfg.pin_game'), what='ARB tắt pin_game')
        # topmost: chỉ giữa Draft Helper và Gear Check
        self.ask(self.gear, 'a.toggle_topmost()')
        self.wait(lambda: h.cfg['topmost'] is True, what='hub bật topmost')
        self.wait(lambda: self.ask(self.draft, "out = a.cfg['topmost']"), what='Draft Helper bật topmost')
        self.pump()
        for page in (self.draft, self.gear):                                        # không nhận pin_game mới (còn giá trị lúc mở)
            self.assertIs(self.ask(page, 'out = a.hub.pin_game'), True, page.key)
        for page in (self.shop, self.repeat):                                       # không nhận topmost mới
            self.assertIs(self.ask(page, 'out = a.hub.topmost'), None if page is self.repeat else False, page.key)
        saved = hub.load_settings(self.settings)
        self.assertEqual([saved['sound'], saved['pin_game'], saved['topmost']], [True, False, True])
        self.close_all()

    def test_saved_hub_toggles_go_to_new_tools(self):
        """Cửa sổ chung đã có sound / pin_game / topmost: tool mở ra dùng giá trị chung, không dùng mặc định của nó."""
        h = self.open(tool='secret-shop', sound=False, pin_game=True, topmost=False)
        self.ready(self.shop)
        self.assertEqual(self.ask(self.shop, self.ENV_KEYS), ['0', '1', '0'])
        self.assertEqual(self.ask(self.shop, 'out = [a.sound_var.get(), a.pin_var.get()]'), [False, True])
        self.ready(self.draft)
        self.assertEqual(self.ask(self.draft, "out = [a.cfg['sound'], a.cfg['topmost']]"), [False, False])
        self.pump()
        self.assertEqual([h.cfg['sound'], h.cfg['pin_game'], h.cfg['topmost']], [False, True, False])
        self.close_all()

    def close_all(self):
        self.h.close()
        procs = [p.proc for p in self.h.pages if p.proc]
        self.wait(lambda: all(p.poll() is not None for p in procs) and not self.alive(), what='đóng hết')
        self.assertTrue(all(p.returncode == 0 for p in procs), [p.returncode for p in procs])
        self.assertIsNotNone(hub.load_settings(self.settings)['pos'])

    def alive(self):
        try:
            return bool(self.h.root.winfo_exists())
        except tk.TclError:
            return False

    def test_typing_and_fixed_size(self):
        h = self.open(tool='secret-shop')
        self.ready(self.shop)
        size = self.ask(self.shop, 'out = [a.root.winfo_width(), a.root.winfo_height()]')
        self.assertEqual(size, [self.shop.frame.winfo_width(), self.shop.frame.winfo_height()])     # tool phủ kín khung
        self.assertEqual(size, [h.px(n) for n in hub_link.TOOL_SIZE])                   # cỡ chung, lớn hơn cỡ nội dung cần
        self.assertGreater(size[0], self.ask(self.shop, 'out = a.root.winfo_reqwidth()'))
        w, least = h.root.minsize()[0], self.shop.state['minsize'][0]
        self.assertEqual(w, least + h.menu.winfo_width())
        # ô nhập nhận phím thật gửi tới nó
        got = self.ask(self.shop, "e = a.limit_entries['max_covenant']; e.focus_force(); e.update(); e.event_generate('<Key-7>'); e.update(); "
                                  "out = a.limit_vars['max_covenant'].get()")
        self.assertEqual(got, '7')
        self.close_all()

    def test_colors_match_the_tools(self):
        import ui_style
        for theme, colors in hub.PALETTES.items():
            for key in set(colors) - {'menu', 'hover'}:
                self.assertEqual(colors[key], ui_style.PALETTES[theme][key], f'{theme} {key}')

    def test_arky_never_covers_the_list_or_widens_it(self):
        h = self.open(tool='secret-shop', accepted=[])
        self.pump()
        self.assertTrue(h.arky.winfo_ismapped())
        rows = max(p.row.winfo_rooty() + p.row.winfo_height() for p in h.pages)
        self.assertGreater(h.arky.winfo_rooty(), rows)
        self.assertLessEqual(h.arky.winfo_reqwidth(), h.menu.winfo_reqwidth())
        height = h.root.winfo_height()
        h.root.geometry(f'{h.root.winfo_width()}x{rows - h.root.winfo_rooty() + h.px(60)}')        # cửa sổ thấp: ẩn
        self.pump()
        self.assertFalse(h.arky.winfo_ismapped())
        h.root.geometry(f'{h.root.winfo_width()}x{height}')
        self.pump()
        self.assertTrue(h.arky.winfo_ismapped())

    def test_shop_runs_with_the_small_bar(self):
        h = self.open(tool='secret-shop')
        self.ready(self.shop)
        self.ask(self.shop, 'a.ready_window = a.check_admin = a.ensure_game_size = lambda: True; a.pin_var.set(False); a.tracker_var.set(True); a.start()')
        self.wait(lambda: h.root.state() == 'withdrawn', what='cửa sổ chung ẩn khi có thanh nhỏ')
        self.assertEqual(self.ask(self.shop, 'out = [bool(a.tracker), bool(a.tracker.winfo_viewable())]'), [True, True])
        self.assertEqual(self.shop.state['status'], ['ok', 'Running'])
        self.ask(self.shop, 'a.hide_tracker()')
        self.wait(lambda: h.root.state() == 'normal' and self.shop.frame.winfo_ismapped(), what='cửa sổ chung hiện lại')
        self.pump()
        self.fits(self.shop)
        self.assertEqual(self.shop.label.cget('text'), 'Running')
        # đóng khi đang chạy: chờ bot xong việc dở rồi mới đóng
        start = time.time()
        self.close_all()
        self.assertGreater(time.time() - start, 1)

    def test_repeat_battle(self):
        h = self.open(tool='auto-repeat-battle', theme='dark')
        self.ready(self.repeat)
        self.fits(self.repeat)
        self.assertEqual(self.ask(self.repeat, 'out = a.cfg.theme'), 'dark')            # cài đặt mặc định của tool là nền sáng
        self.assertEqual(self.ask(self.repeat, 'out = a.lang_box.master.winfo_manager()'), '')   # ngôn ngữ: menu dưới Arky
        self.ask(self.repeat, 'a.find_window = a.ensure_game_size = lambda: True; a.cfg.pin_game = False; a.start()')
        self.wait(lambda: h.root.state() == 'withdrawn', what='cửa sổ chung ẩn khi có thanh nhỏ')
        self.ask(self.repeat, 'a.hide_tracker()')
        self.wait(lambda: h.root.state() == 'normal' and self.repeat.frame.winfo_ismapped(), what='cửa sổ chung hiện lại')
        self.assertEqual(self.repeat.state['status'], ['ok', 'Running'])
        # đang chạy: Secret Shop (mở sau) không được bấm vào game; dừng rồi thì được
        self.ready(self.shop)
        start = ('a.window.alive = lambda: False; a.find_window = a.check_admin = a.ensure_game_size = lambda: True; a.window.count = 1; a.pin_var.set(False); '
                 'a.tracker_var.set(False); said = []; app.messagebox.showerror = lambda t, m, **k: said.append(m); a.start(); out = [bool(a.bot), said]')
        running, said = self.ask(self.shop, start)
        self.assertFalse(running)
        self.assertIn('Auto Repeat Battle is running', said[0])
        self.assertFalse(self.ask(self.shop, 'a.scan(); out = a.scanning'))
        self.ask(self.repeat, 'a.stop()')
        self.wait(lambda: self.repeat.state['busy'] is False, what='dừng')
        self.pump()
        self.assertEqual(self.ask(self.shop, start), [True, []])
        # chiều ngược lại
        self.pump()
        running, said = self.ask(self.repeat, 'said = []; app.messagebox.showerror = lambda t, m, **k: said.append(m); a.start(); out = [a.state, said]')
        self.assertNotEqual(running, 'running')
        self.assertIn('Secret Shop is running', said[0])
        self.shop.proc.kill()                                                           # tool đang chạy chết: tool kia chạy được lại
        self.wait(lambda: self.shop.proc is None, what='Secret Shop chết')
        self.pump()
        self.assertEqual(self.ask(self.repeat, 'a.cfg.tracker = False; a.start(); out = a.state'), 'running')
        # đóng cửa sổ chung lúc đang chạy: hỏi lại, cho thấy tool đang hỏi
        self.ready(self.draft)
        self.ask(self.repeat, 'app.messagebox.askyesno = lambda *a, **k: False')
        h.close()
        self.wait(lambda: not h.closing, what='người dùng chọn không đóng')
        self.assertIs(h.page, self.repeat)
        self.ask(self.repeat, 'app.messagebox.askyesno = lambda *a, **k: True')
        self.close_all()

    def test_gear_check(self):
        h = self.open(tool='gear-check', accepted=[])
        self.ready(self.gear)                                                       # chỉ tính toán: không hỏi cảnh báo
        self.fits(self.gear)
        self.assertEqual(self.ask(self.gear, 'out = a.lang_box.master.winfo_manager()'), '')    # ngôn ngữ: menu dưới Arky
        self.assertEqual(self.ask(self.gear, 'out = app.i18n.t("card_item")'), 'Item')
        h.set_language('vi')
        self.wait(lambda: self.ask(self.gear, 'out = app.i18n.t("card_item")') == 'Trang bị', what='Gear Check đổi ngôn ngữ theo')
        h.set_language('en')
        self.close_all()

    @unittest.skipUnless(FORGE_READY, 'idle-forge: chưa có app.py hoặc .venv (chạy run.bat trong idle-forge một lần)')
    def test_idle_forge(self):
        h = self.open(tool='idle-forge')
        self.ready(self.forge)
        self.fits(self.forge)
        self.assertEqual(self.ask(self.forge, 'out = a.lang_box.master.winfo_manager()'), '')   # ngôn ngữ: menu dưới Arky
        self.assertEqual(self.ask(self.forge, 'out = app.i18n.t("opt_sell")'), 'Sell items')
        h.set_language('vi')
        self.wait(lambda: self.ask(self.forge, 'out = app.i18n.t("opt_sell")') == 'Bán đồ', what='Idle Forge đổi ngôn ngữ theo')
        h.set_language('en')
        self.close_all()

    @unittest.skipUnless(LABY_READY, 'auto-labyrinth: chưa có app.py hoặc .venv (chạy run.bat trong auto-labyrinth một lần)')
    def test_auto_labyrinth(self):
        h = self.open(tool='auto-labyrinth')
        self.ready(self.laby)
        self.fits(self.laby)
        self.assertEqual(self.ask(self.laby, 'out = app.i18n.t("wip_label")'), 'Work in progress')
        h.set_language('vi')
        self.wait(lambda: self.ask(self.laby, 'out = app.i18n.t("wip_label")') == 'Đang phát triển',
                  what='Auto Labyrinth đổi ngôn ngữ theo')
        h.set_language('en')
        self.close_all()

    def test_two_tools_pin_the_game(self):
        """Cả hai tool cùng ghim game: đóng hết thì game trở về đúng trạng thái ban đầu, dù đóng theo thứ tự nào."""
        self.open(tool='secret-shop')
        self.ready(self.shop)
        self.ready(self.repeat)
        for before in (False, True):
            for order in ((self.shop, self.repeat), (self.repeat, self.shop)):
                game = tk.Toplevel(self.h.root)
                game.attributes('-alpha', 0.01, '-topmost', before)
                game.update()
                hwnd = user32.GetParent(game.winfo_id())
                for page in (self.shop, self.repeat):
                    self.assertTrue(self.ask(page, f'a.window.hwnd = {hwnd}; out = a.pin_game(True)'))
                self.assertTrue(user32.GetWindowLongW(hwnd, -20) & 8)
                for page in order:
                    self.assertTrue(self.ask(page, 'out = a.pin_game(False); a.window.hwnd = None'))
                self.assertEqual(bool(user32.GetWindowLongW(hwnd, -20) & 8), before)
                game.destroy()
        self.close_all()

    def test_crash_while_hidden(self):
        h = self.open(tool='secret-shop')
        self.ready(self.shop)
        self.ask(self.shop, 'a.ready_window = a.check_admin = a.ensure_game_size = lambda: True; a.pin_var.set(False); a.tracker_var.set(True); a.start()')
        self.wait(lambda: h.root.state() == 'withdrawn', what='ẩn')
        self.shop.proc.kill()
        self.wait(lambda: self.shop.proc is None and h.root.state() == 'normal', what='cửa sổ chung hiện lại sau khi tool chết')
        self.assertIn('stopped because of an error', h.notice_text.cget('text'))
        self.assertTrue(h.again.winfo_manager())
        h.again.invoke()
        self.wait(lambda: self.shop.ready, what='mở lại')
        self.pump()
        self.fits(self.shop)
        self.close_all()

    def test_already_open_and_keep_open(self):
        h = self.open(tool='draft-helper')
        with mock.patch.object(TestPage, 'command', lambda page: ['-c', 'pass']):           # tool thấy mình đã mở ở nơi khác: thoát ngay với mã 0
            h.open(self.shop)
            self.wait(lambda: self.shop.proc is None, what='thoát')
        self.h.select(self.shop)
        self.assertIn('already open', h.notice_text.cget('text'))
        self.ready(self.draft)
        # đang cập nhật dữ liệu, người dùng chọn không đóng: cửa sổ chung ở lại
        self.ask(self.draft, "app.messagebox.askyesno = lambda *a, **k: False; a.updater = type('U', (), {'auto': False, 'stop': lambda s: None})()")
        h.close()
        self.assertTrue(h.closing)
        self.wait(lambda: not h.closing, what='tool báo ở lại')
        self.pump(0.3)
        self.assertTrue(self.draft.ready)
        self.ask(self.draft, 'a.updater = None')
        self.close_all()

    def test_close_during_the_first_download(self):
        code = "import time; print('{\"loading\": true}', flush=True); time.sleep(60)"
        with mock.patch.object(TestPage, 'command', lambda page: ['-c', code]):
            h = self.open(tool='draft-helper')
        self.wait(lambda: self.draft.state.get('loading'), what='đang tải')
        proc, start = self.draft.proc, time.time()
        h.close()
        self.wait(lambda: not self.alive(), what='đóng ngay')
        self.assertLess(time.time() - start, 3)
        self.assertIsNotNone(proc.poll())

    def test_window_captured_by_another_program(self):
        """Chụp cửa sổ bằng PrintWindow từng làm đồng hồ của tool ngừng hàng chục giây (xem hub_link.keep_awake)."""
        h = self.open(tool='draft-helper')
        self.ready(self.draft)
        gdi = ctypes.windll.gdi32
        gdi.CreateCompatibleDC.restype = ctypes.c_void_p
        for _ in range(12):
            dc = ctypes.c_void_p(gdi.CreateCompatibleDC(None))
            user32.PrintWindow(user32.GetParent(h.root.winfo_id()), dc, 2)
            gdi.DeleteDC(dc)
            start = time.time()
            self.ask(self.draft, 'a.toggle_theme()')
            self.assertLess(time.time() - start, 1.5)
        self.close_all()

    def test_hub_killed(self):
        """Cửa sổ chung bị tắt đột ngột: tool bên trong phải tự dừng việc dở và thoát, không chạy tiếp mà không ai thấy."""
        kernel32 = ctypes.windll.kernel32
        with open(self.settings, 'w', encoding='utf-8') as f:
            json.dump({'accepted': hub.CLICKERS}, f)
        for key, busy in (('secret-shop', 'a.ready_window = a.check_admin = a.ensure_game_size = lambda: True; a.pin_var.set(False); a.tracker_var.set(True); a.start()'),
                          ('auto-repeat-battle', 'a.find_window = a.ensure_game_size = lambda: True; a.cfg.pin_game = False; a.start()'),
                          ('draft-helper', ''),
                          *([('idle-forge', 'a.find_window = a.ensure_game_size = lambda: True; a.cfg.pin_game = False; a.start()')]
                            if FORGE_READY else []),
                          # Auto Labyrinth chờ cửa sổ chung báo `blocked` rồi mới cho chạy (chưa có thì hiện lỗi err_wait_hub, hộp thoại
                          # chặn lệnh): lệnh này có thể tới trước tin đó, nên coi như cửa sổ chung đã báo không có tool nào đang chạy
                          *([('auto-labyrinth', 'a.hub.blocked = None; a.ready_window = lambda: True; '
                                                'a.window.client_size = lambda: (1280, 720); a.cfg.pin_game = False; a.start()')]
                            if LABY_READY else [])):
            with open(os.path.join(self.tmp, key + '.cmd'), 'w', encoding='utf-8') as f:
                f.write(busy)
            host = subprocess.Popen([sys.executable, os.path.join(HERE, 'host.py'), self.settings, key], stdout=subprocess.PIPE, text=True)
            with host:
                pid = int(host.stdout.readline())
                handle = kernel32.OpenProcess(0x100001, False, pid)         # chờ được và tắt được
                out, end = os.path.join(self.tmp, key + '.out'), time.time() + 20
                while not os.path.exists(out) and time.time() < end:        # tool đã làm xong lệnh (Secret Shop: bot giả đang chạy)
                    time.sleep(0.05)
                host.kill()
            stopped = kernel32.WaitForSingleObject(handle, 10000) == 0
            if not stopped:
                kernel32.TerminateProcess(handle, 1)                        # test hỏng cũng không để lại tiến trình
            kernel32.CloseHandle(handle)
            self.assertTrue(os.path.exists(out) and stopped, f'{key}: dừng = {stopped}')

    # ------------------------------------------------------------ báo lỗi, góp ý (shared/report.py)
    def reports(self):
        """Báo lỗi / Góp ý trong test: không mở trình duyệt, không đụng clipboard hay Explorer; cửa sổ báo lỗi gần như trong suốt,
        menu chỉ được giữ lại (không hiện ra); file báo lỗi vào thư mục tạm. Trả về nơi ghi lại các lời gọi."""
        got = types.SimpleNamespace(opened=[], copied=[], revealed=[], browser=[], menus=[])
        real_top = tk.Toplevel.__init__

        def faint(top, *args, **kw):
            real_top(top, *args, **kw)
            top.attributes('-alpha', 0.01)
        for p in (*sandbox_report(got, ask=False),
                  mock.patch.object(tk.Menu, 'tk_popup', lambda menu, x, y: got.menus.append(menu)),
                  mock.patch.object(tk.Toplevel, '__init__', faint),
                  mock.patch.object(hub, 'DATA', self.tmp)):
            p.start()
            self.addCleanup(p.stop)
        return got

    def menu(self, got):
        """Bấm vào số phiên bản: menu dưới Arky. Trả về [(loại mục, chữ)] và chính menu."""
        self.h.version_menu(types.SimpleNamespace(x_root=0, y_root=0))
        m = got.menus[-1]
        return [(m.type(i), '' if m.type(i) == 'separator' else m.entrycget(i, 'label')) for i in range(m.index('end') + 1)], m

    def crashing(self, word, code=3):
        """Tool giả (thay child.py): ghi `word` rồi một lỗi vào stderr (tức logs/<tool>.log), thoát với mã `code`."""
        path = os.path.join(self.tmp, f'crash_{word}.py')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f'import sys\nsys.stderr.write({word!r} + "\\n")\n'
                    'sys.stderr.write("Traceback (most recent call last):\\n  File \\"x.py\\", line 1, in <module>\\nValueError: boom\\n")\n'
                    f'sys.exit({code})\n')
        return mock.patch.object(TestPage, 'command', lambda page: [path])

    def test_report_and_feedback_in_the_menu(self):
        """Menu dưới Arky không còn Báo lỗi… / Góp ý… (trùng nút con bọ / bong bóng thoại trên mỗi tool, 08/12). Cửa sổ Báo lỗi /
        Góp ý của cửa sổ chung cho tool đang chọn, cả khi tool đó chưa mở: cửa sổ của report.py (màu, ngôn ngữ, bản mới nhất đã
        lưu, log và thư mục dữ liệu của cửa sổ chung); liên kết GitHub tạo file và mở form."""
        got = self.reports()
        h = self.open(tool='secret-shop', accepted=[], latest='v99.0.0')            # cảnh báo: Secret Shop chưa mở
        os.makedirs(hub.LOGS, exist_ok=True)
        for name in ('secret-shop.log', 'secret-shop.prev.log', 'hub.log', 'draft-helper.log'):
            with open(os.path.join(hub.LOGS, name), 'w', encoding='utf-8') as f:
                f.write(f'{name} line\n')
        for lang in ('en', 'vi'):
            h.set_language(lang)
            items, _ = self.menu(got)
            self.assertEqual([kind for kind, _ in items], ['command', 'separator', 'cascade', 'checkbutton', 'checkbutton',
                                                           'checkbutton', 'separator', 'command'])
            self.assertEqual([label for _, label in items if label], [
                hub.t('menu_checklist'), hub.t('menu_language'), hub.t('menu_close_tray'), hub.t('menu_updates'),
                hub.t('menu_usage_stats'), hub.t('menu_check')])
            self.assertFalse({'Report a problem…', 'Send feedback…', 'Báo lỗi…', 'Góp ý…',
                              'Open the download page', 'Mở trang tải về'} & {label for _, label in items}, items)
            h.open_report('bug')                                                    # Báo lỗi
            rw = report.window('secret-shop').report
            self.assertEqual((rw.kind, rw.lang, rw.ctx['tool'], rw.ctx['key'], rw.c), ('bug', lang, 'Secret Shop', 'secret-shop',
                                                                                       hub.PALETTES['dark']))
            self.assertIn('old_version', rw.widgets)                                # bản mới nhất: kết quả đã lưu, không hỏi mạng
            for line in ('Secret Shop: not open', 'Auto Repeat Battle: not open', 'Draft Helper: not open', 'Gear Check: not open',
                         "Artena's Idle Forge: not open", 'Last error: none'):
                self.assertIn('\n' + line, rw.details)
            self.assertEqual(rw.ctx['make_file'](False), [('logs/' + n, os.path.join(hub.LOGS, n), True)
                                                          for n in ('secret-shop.log', 'secret-shop.prev.log', 'hub.log')])
            rw.github()                                                             # Báo công khai trên GitHub: tạo file, mở form
            self.wait(lambda: rw.file is not None and rw.file_job is None, what='file báo lỗi')
            self.assertEqual(os.path.dirname(rw.file), os.path.join(self.tmp, 'reports'))   # thư mục dữ liệu của cửa sổ chung
            with zipfile.ZipFile(rw.file) as z:
                self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/hub.log', 'logs/secret-shop.log',
                                                        'logs/secret-shop.prev.log'])
            self.assertTrue(got.opened[-1].startswith(f'{report.ISSUE_URL}?template=bug.yml&title=%5BSecret%20Shop%5D%20'
                                                      f'&tool=Secret%20Shop&version={hub.VERSION}&env='), got.opened[-1])
            self.assertTrue(got.copied[-1].startswith(rw.details))
            self.assertIn('\nLast log lines:\nsecret-shop.log line', got.copied[-1])        # log của tool đang chọn
            self.assertEqual(got.revealed[-1], rw.file)
            rw.close()
            h.open_report('idea')                                                   # Góp ý
            rw = report.window('secret-shop').report
            self.assertEqual((rw.kind, rw.lang, rw.ctx['tool']), ('idea', lang, 'Secret Shop'))
            self.assertEqual(rw.widgets['github'].cget('text'), report.text('github_idea', lang))
            rw.github()
            self.assertEqual(got.opened[-1], f'{report.ISSUE_URL}?template=idea.yml&title=%5BFeedback%5D%20&tool=Secret%20Shop'
                                             f'&version={hub.VERSION}')
            rw.close()
        self.assertEqual(len(got.opened), 4)
        self.assertEqual(got.browser, [])

    def test_report_a_tool_that_stopped_with_an_error(self):
        """Tool dừng vì lỗi: lời báo không còn đường dẫn log; nút Báo lỗi này cạnh nút Bắt đầu, chỉ khi dừng vì lỗi, mở cửa sổ
        Báo lỗi với cuối log của tool. Mở lại tool: log cũ thành <tool>.prev.log."""
        got = self.reports()
        with self.crashing('first'):
            h = self.open(tool='draft-helper', accepted=[])
            self.wait(lambda: self.draft.failed, what='Draft Helper dừng vì lỗi')
        self.pump(0.2)
        self.assertEqual(self.face(h), 'sad')                   # tool dừng vì lỗi: Arky buồn
        panel = lambda: (h.notice_text.cget('text'), h.again.cget('text'), h.report_this.cget('text'),       # noqa: E731
                         h.again.winfo_manager(), h.report_this.winfo_manager())
        self.assertEqual(panel(), ('Draft Helper stopped because of an error.', 'Start', 'Report this problem', 'grid', 'grid'))
        self.assertNotIn(hub.LOGS, h.notice_text.cget('text'))
        # cạnh nhau, rộng bằng nhau, cùng kiểu với các nút khác của khung thông báo
        self.assertEqual([(int(b.grid_info()['row']), int(b.grid_info()['column'])) for b in (h.again, h.report_this)], [(1, 0), (1, 1)])
        self.assertEqual(h.again.winfo_width(), h.report_this.winfo_width())
        self.assertEqual((h.report_this.cget('font'), h.report_this.cget('bg'), h.report_this.cget('relief')),
                         (h.cancel.cget('font'), h.cancel.cget('bg'), 'flat'))
        h.set_language('vi')
        self.assertEqual(panel()[:3], ('Draft Helper đã dừng vì gặp lỗi.', 'Bắt đầu', 'Báo lỗi này'))
        h.set_language('en')
        h.report_this.invoke()
        rw = report.window('draft-helper').report
        self.assertEqual((rw.kind, rw.ctx['tool'], rw.ctx['key']), ('bug', 'Draft Helper', 'draft-helper'))
        self.assertIn('\nDraft Helper: stopped, exit code 3\n', rw.details)
        # dòng lỗi lên đầu (ô thông tin kỹ thuật chỉ hiện dòng đầu), rồi các khung của Traceback cuối, không có 'first'
        self.assertIn('\nLast error: ValueError: boom\n  File ', rw.details)
        self.assertNotIn('first', rw.details)
        rw.close()

        with self.crashing('second'):                                               # mở lại: log cũ thành .prev.log
            h.again.invoke()
            self.assertEqual((h.again.winfo_manager(), h.report_this.winfo_manager()), ('', ''))        # đang mở: không có nút
            self.wait(lambda: self.draft.failed, what='Draft Helper dừng vì lỗi lần nữa')
        self.assertTrue(read_text(os.path.join(hub.LOGS, 'draft-helper.prev.log')).startswith('first\nTraceback'))
        self.assertTrue(read_text(os.path.join(hub.LOGS, 'draft-helper.log')).startswith('second\nTraceback'))

        with mock.patch.object(TestPage, 'command', lambda page: ['-c', 'pass']):     # thoát với mã 0: không phải lỗi
            h.again.invoke()
            self.wait(lambda: self.draft.proc is None, what='thoát')
        self.assertIn('already open', h.notice_text.cget('text'))
        self.assertEqual(self.face(h), 'idle')                  # không còn tool nào dừng vì lỗi
        self.assertEqual((h.again.winfo_manager(), h.report_this.winfo_manager()), ('grid', ''))
        self.assertEqual(h.tool_error(self.draft), '')
        self.assertIn('\nDraft Helper: stopped, exit code 0\n', report.details_text(h.report_ctx(self.draft), 'en'))
        h.select(self.shop)                                                         # cảnh báo trước tool tự bấm: không có nút
        self.assertIn('clicks inside the game', h.notice_text.cget('text'))
        self.assertEqual(h.report_this.winfo_manager(), '')
        self.assertEqual(got.browser, [])

    def test_tool_logs_are_utf8(self):
        """logs/<tool>.log là UTF-8 (PYTHONIOENCODING cho tool, như bản .exe), không theo bảng mã ANSI của Windows: thư mục người
        dùng có dấu trong lỗi của tool đọc lại đúng chữ, nên report.scrub che được (trước đây 'ễ' thành \\u1ec5, 'à' thành byte
        0xE0 rồi thành dấu hỏi: tên lọt ra ngoài)."""
        home = 'C:\\Users\\Nguyễn Hoàng'
        path = os.path.join(self.tmp, 'crash_utf8.py')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f'import sys\nsys.stderr.write("PermissionError: " + {home + chr(92) + "AppData"!r} + "\\n")\nsys.exit(3)\n')
        envs, real = [], subprocess.Popen
        with mock.patch.dict(os.environ), mock.patch.object(TestPage, 'command', lambda page: [path]), \
                mock.patch.object(hub.subprocess, 'Popen', lambda *a, **k: envs.append(k['env']) or real(*a, **k)):
            for name in ('PYTHONUTF8', 'PYTHONIOENCODING'):    # máy đã bật sẵn UTF-8 cho Python: test không còn ý nghĩa
                os.environ.pop(name, None)
            self.open(tool='draft-helper', accepted=[])
            self.wait(lambda: self.draft.failed, what='Draft Helper dừng vì lỗi')
        self.assertEqual((envs[0]['PYTHONIOENCODING'], envs[0]['ARKYSUITE_LANGUAGE']), ('utf-8:backslashreplace', 'en'))
        log = os.path.join(hub.LOGS, 'draft-helper.log')
        with open(log, 'rb') as f:
            self.assertIn(f'{home}\\AppData'.encode('utf-8'), f.read())
        tail = hub.log_tail(log)
        self.assertEqual(tail, f'PermissionError: {home}\\AppData')
        with mock.patch.dict(os.environ, USERPROFILE=home):
            self.assertEqual(report.scrub(tail), 'PermissionError: %USERPROFILE%\\AppData')

    def test_log_tail_reads_old_ansi_logs(self):
        """Log ghi trước bản sửa (bảng mã ANSI của Windows, 'mbcs'): không đọc được bằng UTF-8 thì đọc theo bảng mã đó. Log UTF-8
        bị cắt giữa một chữ nhiều byte (chỉ đọc `size` byte cuối) vẫn là UTF-8: bỏ dòng đầu bị cắt."""
        path, text = os.path.join(self.tmp, 'old.log'), 'C:\\Users\\Hoàng\\AppData'
        try:
            data = text.encode('mbcs', 'strict')
        except UnicodeEncodeError:
            self.skipTest('bảng mã ANSI của máy này không có chữ à')
        self.assertNotEqual(data, text.encode('utf-8'))
        with open(path, 'wb') as f:
            f.write(b'Traceback (most recent call last):\r\nPermissionError: ' + data + b'\r\n')
        self.assertEqual(hub.log_tail(path), f'Traceback (most recent call last):\nPermissionError: {text}')
        data = ('ễ' * 10 + '\nNguyễn Hoàng\n').encode('utf-8')
        with open(path, 'wb') as f:
            f.write(data)
        self.assertEqual(hub.log_tail(path), 'ễ' * 10 + '\nNguyễn Hoàng')
        self.assertEqual(hub.log_tail(path, size=len(data) - 1), 'Nguyễn Hoàng')      # bắt đầu ở byte thứ 2 của 'ễ'

    def test_errors_of_the_hub_itself(self):
        """Lỗi của chính cửa sổ chung (hàm Tk gọi, sys.excepthook): nối vào logs/hub.log, vẫn in ra như trước, mời báo lỗi mỗi
        lỗi (khi chưa chọn Không hỏi lại trong hôm nay), không mời khi một tool đang chạy (lần mời vẫn còn). Báo lỗi: cửa sổ
        Báo lỗi của Arkysuite với lỗi đó."""
        got = self.reports()
        h = self.open(tool='secret-shop', accepted=[])
        log = os.path.join(hub.LOGS, 'hub.log')
        self.assertEqual(h.root.report_callback_exception, h.crashed)
        prompts = []

        def fake_prompt(parent, ctx, colors, lang, message, error_text):
            prompts.append((ctx['tool'], message, error_text))
            if self.answer:
                report.open_report(parent, 'bug', ctx, colors, lang, error=error_text)
        with mock.patch.object(report, '_open_prompt', fake_prompt):
            self.shop.state['busy'] = True                                              # một tool đang chạy: chỉ ghi lại
            with mock.patch('sys.stderr', io.StringIO()) as err:
                h.root.after(0, lambda: 1 / 0)
                self.pump(0.3)
            self.assertIn('ZeroDivisionError: division by zero', err.getvalue())
            self.assertIn('Traceback (most recent call last):', read_text(log))
            self.assertIn('ZeroDivisionError: division by zero', read_text(log))
            self.assertEqual(prompts, [])
            self.shop.state['busy'], self.answer = False, True
            with mock.patch('sys.stderr', io.StringIO()):
                h.root.after(0, lambda: {}['missing'])
                self.pump(0.3)
            self.assertEqual(prompts, [('Arkysuite', report.text('ask_error', 'en', error="KeyError: 'missing'"),
                                        "KeyError: 'missing'")])
            win = report.window('hub')
            rw = win.report
            self.assertEqual((rw.kind, rw.lang, rw.ctx['tool'], rw.ctx['key']), ('bug', 'en', 'Arkysuite', 'hub'))
            self.assertIn('\nLast error: Traceback (most recent call last):\n', rw.details)
            self.assertIn("KeyError: 'missing'", rw.details)
            self.assertIn('\nSecret Shop: not open', rw.details)
            self.assertEqual([arc for arc, _, _ in rw.ctx['make_file'](False)], ['logs/hub.log'])
            # sys.excepthook (lỗi thoát ra ngoài Tk): ghi lại; cửa sổ Báo lỗi đang mở thì không mở thêm popup; chờ đóng nó
            h.root.after(300, rw.close)
            start = time.time()
            try:
                raise ValueError('after the loop')
            except ValueError:
                with mock.patch('sys.stderr', io.StringIO()):
                    h.excepthook(*sys.exc_info())
            self.assertGreater(time.time() - start, 0.2)
            self.assertFalse(win.winfo_exists())
            self.assertIn('ValueError: after the loop', read_text(log))
            self.assertEqual(len(prompts), 1)
            with mock.patch('sys.stderr', io.StringIO()) as err:                       # Ctrl+C khi chạy từ dòng lệnh: không phải lỗi
                h.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
            self.assertIn('KeyboardInterrupt', err.getvalue())
        self.assertNotIn('KeyboardInterrupt', read_text(log))
        self.assertEqual(got.browser, [])

    def test_hub_log_keeps_the_newest_half(self):
        os.makedirs(hub.LOGS)
        log = os.path.join(hub.LOGS, 'hub.log')
        with open(log, 'w', encoding='utf-8', newline='\n') as f:
            f.writelines(f'old line {i:05d}\n' for i in range(15000))               # 240,000 byte
        hub.log_error('Traceback (most recent call last):\nValueError: new')
        size, text = os.path.getsize(log), read_text(log)
        self.assertTrue(hub.HUB_LOG_MAX // 2 - 16 <= size <= hub.HUB_LOG_MAX // 2, size)
        self.assertRegex(text, r'^old line \d{5}\n')                                 # bắt đầu ở đầu một dòng
        self.assertNotIn('old line 00000', text)
        self.assertIn('old line 14999\n', text)
        self.assertTrue(text.endswith(f' Arkysuite {hub.VERSION}\nTraceback (most recent call last):\nValueError: new\n\n'), text[-200:])
        hub.log_error('KeyError: 2')                                                # dưới giới hạn: chỉ nối thêm
        self.assertTrue(read_text(log).startswith(text))
        self.assertTrue(read_text(log).endswith('\nKeyError: 2\n\n'))

    def test_main_logs_errors_and_sets_the_excepthook(self):
        """main: lỗi lúc dựng cửa sổ chung vào logs/hub.log (bản .exe không có cửa sổ dòng lệnh); dựng xong thì sys.excepthook là
        Hub.excepthook."""
        made = []

        class Root:
            def mainloop(self):
                made.append('loop')

        class Built:
            def __init__(self, root):
                made.append(self)

            def excepthook(self, *exc):
                pass

        def broken(root):
            raise ValueError('cannot build the window')
        with mock.patch.object(hub, 'single_instance', return_value=1), mock.patch.object(hub.tk, 'Tk', Root), \
                mock.patch.object(sys, 'excepthook', sys.excepthook):
            with mock.patch.object(hub, 'Hub', Built):
                self.assertEqual(hub.main(), 0)
                self.assertEqual(sys.excepthook, made[0].excepthook)
                self.assertEqual(made[1:], ['loop'])
            with mock.patch.object(hub, 'Hub', broken), self.assertRaises(ValueError):
                hub.main()
        self.assertIn('ValueError: cannot build the window', read_text(os.path.join(hub.LOGS, 'hub.log')))


class HotkeyTest(unittest.TestCase):
    KEY = 'ctrl+alt+shift+f23'

    def test_press(self):
        hits = []
        key = hotkey.Hotkey(self.KEY, lambda: hits.append(1))
        with self.assertRaises(OSError):            # một phím chỉ một nơi giữ được
            hotkey.Hotkey(self.KEY, print)
        user32.PostThreadMessageW(key.thread_id, hotkey.WM_HOTKEY, 1, 0)
        end = time.time() + 2
        while not hits and time.time() < end:
            time.sleep(0.01)
        key.remove()
        self.assertEqual(hits, [1])
        hotkey.Hotkey(self.KEY, print).remove()     # đã trả phím lại

    def test_names(self):
        self.assertEqual([hotkey.parse(n) for n in ('f8', 'ctrl+alt+s', 'shift+page up', 'ctrl+pause', 'alt+`')],
                         [(0, 0x77), (3, 0x53), (4, 0x21), (2, 3), (1, 0xC0)])
        for bad in ('', 'ctrl', 'f25', 'win+s', 'é'):
            with self.assertRaises(ValueError):
                hotkey.parse(bad)


class NumFmtTest(unittest.TestCase):
    """shared/numfmt.py: một kiểu ghi số và % cho mọi tool, cả hai thứ tiếng (35,382 và 4.2%, không cách trước %)."""

    def test_formats(self):
        from numfmt import number, percent, rate      # shared/ đã có trong sys.path (qua hub)
        self.assertEqual([number(35382), number(5000), number(12.6)], ['35,382', '5,000', '13'])
        self.assertEqual([percent(0), percent(1), percent(0.73), percent(0.196)], ['0%', '100%', '73%', '20%'])
        # 0% / 100% chỉ khi chắc chắn; 0.005 làm tròn thành '0%' nên cũng là '<1%'
        self.assertEqual([percent(0.005), percent(0.004), percent(0.995), percent(0.0051)], ['<1%', '<1%', '>99%', '1%'])
        self.assertEqual([percent(0.0004, 1), percent(0.9996, 1), percent(0.735, 1)], ['<0.1%', '>99.9%', '73.5%'])
        self.assertEqual([rate(0.042), rate(0.0074), rate(0.48), rate(0.011)], ['4.2%', '0.74%', '48%', '1.1%'])

    def test_parse_number(self):
        from numfmt import parse_number
        good = {'': 0, ' ': 0, '1000': 1000, '1,000': 1000, '1.000': 1000, '1 000': 1000, '12,345,678': 12345678,
                '500k': 500_000, '1.5M': 1_500_000, '1,5M': 1_500_000, '1.234M': 1_234_000, '2 B': 2 * 10 ** 9, '25m': 25_000_000}
        self.assertEqual({s: parse_number(s) for s in good}, good)
        self.assertEqual([parse_number(s) for s in ('abc', '1.5', '1,00', '1.2345M', '-5', 'k')], [None] * 6)
        self.assertEqual([parse_number(s, units=False) for s in ('500k', '1,000', '')], [None, 1000, 0])


class SharedHelpersTest(unittest.TestCase):
    """Phần chung trong shared/: bộ máy chữ hai ngôn ngữ (lang.py), lỗi gọn và file JSON của report.py."""

    def test_lang(self):
        import lang
        strings = {'hi': {'en': 'Hello {name}', 'vi': 'Chào {name}'}, 'plain': {'en': 'a {b}', 'vi': 'à {b}'}}
        text = lang.Lang(strings, {'en': 'English', 'vi': 'Tiếng Việt'})
        self.assertEqual((text.get_language(), text.t('hi', name='An'), text.t('plain')), ('en', 'Hello An', 'a {b}'))
        text.set_language('vi')
        self.assertEqual((text.get_language(), text.t('hi', name='An')), ('vi', 'Chào An'))
        text.set_language('fr')                     # mã lạ -> tiếng Anh
        self.assertEqual(text.get_language(), 'en')
        self.assertIn(lang.detect(), ('en', 'vi'))
        self.assertIs(hub.detect_language, lang.detect)

    def test_embedded_tool_keeps_hub_title(self):
        """20/12: tool nằm trong cửa sổ chung đặt tiêu đề ("Auto Repeat Battle - Giả lập") từng đè tên cửa sổ chung khi đang
        xem Draft Helper. Cửa sổ gốc của tool bỏ qua lệnh đặt tiêu đề, vẫn đọc được tiêu đề."""
        from fakes import FakeHub
        root = FakeHub('vi')
        try:
            before = root.title()
            self.assertIsNone(root.title('Auto Repeat Battle - Giả lập'))
            root.wm_title('Idle Forge - Steam')
            self.assertEqual(root.title(), before)
        finally:
            root.destroy()

    def test_errors_and_json(self):
        try:
            raise ValueError('bad value')
        except ValueError as e:
            short, full = report.short_error(e), report.error_text(type(e), e, e.__traceback__)
        self.assertTrue(short.startswith('ValueError: bad value\n  File '), short)
        self.assertEqual(short, full)
        self.assertEqual(report.short_error('not an error'), '')
        folder = tempfile.mkdtemp(prefix='arkysuite-json-test-')
        try:
            path = os.path.join(folder, 'new', 'cfg.json')
            report.write_json(path, {'a': 1})
            report.write_json(path, {'b': [1, 2]}, indent=None)
            with open(path, encoding='utf-8') as f:
                self.assertEqual(json.load(f), {'b': [1, 2]})
            self.assertEqual(os.listdir(os.path.dirname(path)), ['cfg.json'])      # không còn file .part
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class DocsTest(unittest.TestCase):
    """README của cửa sổ chung và mọi tool (tiếng Anh và docs/README.vi.md), cùng chữ tiếng Anh trên giao diện của các tool:
    không dùng thành ngữ (người đọc tiếng Anh không phải tiếng mẹ đẻ, bản dịch máy hiểu sai). Một danh sách cho cả bộ tool."""
    IDIOMS = ('coin toss', 'your call', 'pays off', 'plays out', 'chơi thử')
    ROOT = os.path.dirname(HERE)
    TOOLS = SHIPPED

    def english_strings(self, tool):
        """Chữ tiếng Anh trong i18n.py của `tool` (nạp riêng theo đường dẫn: mọi tool đều có module tên i18n)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(f'i18n_{tool.replace("-", "_")}', os.path.join(self.ROOT, tool, 'i18n.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return [text['en'] for text in module.STRINGS.values()]

    def test_no_idioms(self):
        texts = []
        for folder in ('', *self.TOOLS):
            for name in ('README.md', os.path.join('docs', 'README.vi.md')):
                with open(os.path.join(self.ROOT, folder, name), encoding='utf-8') as f:
                    texts.append((os.path.join(folder, name), f.read()))
        texts += [(f'{tool}/i18n.py', text) for tool in self.TOOLS for text in self.english_strings(tool)]
        found = [(where, idiom) for where, text in texts for idiom in self.IDIOMS if idiom in text.lower()]
        self.assertEqual(found, [])


class VersionTest(unittest.TestCase):
    def test_compare_and_read_github(self):
        self.assertGreater(hub.version_tuple('v2.10.0'), hub.version_tuple('2.9.1'))
        self.assertEqual([hub.version_tuple(t) for t in ('v2', 'x2.0', '2.0-beta', None, 5)], [(2,), (), (), (), ()])
        self.assertTrue(hub.version_tuple(hub_link.VERSION))

        class Reply:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, *a):
                return self.body
        for body, want in ((b'{"tag_name": "v2.1.0", "html_url": "x"}', 'v2.1.0'), (b'{"tag_name": "latest"}', None), (b'[]', None),
                           (b'<html>', None)):
            with mock.patch('urllib.request.urlopen', return_value=Reply(body)) as get:
                self.assertEqual(hub.fetch_latest(), want, body)
            req = get.call_args[0][0]
            self.assertEqual(req.full_url, hub.LATEST_API)
            self.assertTrue(req.full_url.startswith('https://api.github.com/repos/maiduchung2004/arkysuite/'))
        with mock.patch('urllib.request.urlopen', side_effect=OSError('offline')):
            self.assertIsNone(hub.fetch_latest())


class IconTest(unittest.TestCase):
    def test_icons_in_a_folder_with_vietnamese_letters(self):
        """Arkysuite cài trong thư mục user Windows, tên user có thể có chữ tiếng Việt: biểu tượng GitHub / Báo lỗi (gồm Góp ý) /
        Ủng hộ vẫn đọc được (cv2.imread trả None với đường dẫn như vậy, khi đó mọi tool lỗi ngay lúc mở)."""
        import ui_style
        folder = tempfile.mkdtemp(suffix='_Đức Nguyễn')
        try:
            self.assertLessEqual({'github', 'heart', 'bug'}, set(ui_style.MASK_ICONS))
            for kind in ui_style.MASK_ICONS:
                shutil.copy2(os.path.join(ui_style.ASSETS, f'icon_{kind}.png'), folder)
            with mock.patch.object(ui_style, 'ASSETS', folder):
                for kind in ui_style.MASK_ICONS:
                    self.assertIsNotNone(ui_style.bar_icon(kind, 18, '#ffffff'))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_light_tool_icons_match_dark_size_and_keep_margin(self):
        """Biểu tượng thanh chọn tool bản sáng phải bằng cỡ bản tối và không bị cắt nét ở viền."""
        import cv2
        import numpy as np
        assets = os.path.join(hub.HERE, 'assets')
        for tool in ('shop', 'repeat', 'draft', 'gear', 'forge', 'labyrinth'):
            dark = cv2.imdecode(np.fromfile(os.path.join(assets, f'{tool}_28.png'), np.uint8), cv2.IMREAD_UNCHANGED)
            light = cv2.imdecode(np.fromfile(os.path.join(assets, f'{tool}_light_28.png'), np.uint8), cv2.IMREAD_UNCHANGED)
            self.assertEqual(dark.shape, (34, 34, 4))
            self.assertEqual(light.shape, (34, 34, 4))
            # khung của phần sáng của hình (không tính bóng, bản sáng có bóng riêng đậm hơn)
            dy, dx = np.nonzero((dark[..., 3] > 160) & (dark[..., :3].mean(axis=2) > 110))
            ly, lx = np.nonzero((light[..., 3] > 160) & (light[..., :3].mean(axis=2) > 110))
            dw, dh = int(dx.max() - dx.min() + 1), int(dy.max() - dy.min() + 1)
            lw, lh = int(lx.max() - lx.min() + 1), int(ly.max() - ly.min() + 1)
            self.assertGreaterEqual(lw, dw)
            self.assertGreaterEqual(lh, dh)
            self.assertLessEqual(lw - dw, 2)
            self.assertLessEqual(lh - dh, 2)
            border_max = int(max(light[0, :, 3].max(), light[-1, :, 3].max(), light[:, 0, 3].max(), light[:, -1, 3].max()))
            self.assertLessEqual(border_max, 55)

    def test_light_tool_icons_have_the_same_shadow(self):
        """Bản sáng của 6 biểu tượng tool có bóng quanh hình đậm nhạt như nhau (so với Auto Repeat Battle): độ tối của vành
        3 px ngoài phần sáng của hình, chia cho chu vi, trên nền sáng ở cỡ 48 nằm trong 0,6-1,4 lần của Auto Repeat Battle."""
        import cv2
        import numpy as np
        bg = np.array((246, 242, 245), np.float32)

        def shadow(tool):
            im = cv2.imdecode(np.fromfile(os.path.join(hub.HERE, 'assets', f'{tool}_light_48.png'), np.uint8),
                              cv2.IMREAD_UNCHANGED).astype(np.float32)
            a = im[..., 3:] / 255
            lum = (im[..., :3] * a + bg * (1 - a)).mean(axis=2)
            shape = ((a[..., 0] > 0.5) & (im[..., :3].mean(axis=2) > 110)).astype(np.uint8)
            ring = (cv2.dilate(shape, np.ones((7, 7), np.uint8)) > 0) & (shape == 0)
            edge = (cv2.dilate(shape, np.ones((3, 3), np.uint8)) > 0) & (shape == 0)
            return float((bg.mean() - lum)[ring].sum() / edge.sum())

        want = shadow('repeat')
        for tool in ('shop', 'draft', 'gear', 'forge', 'labyrinth'):
            with self.subTest(tool=tool):
                self.assertGreaterEqual(shadow(tool), want * 0.6)
                self.assertLessEqual(shadow(tool), want * 1.4)

    def test_sidebar_hover_stable_across_child_widgets(self):
        """Di chuột giữa các thành phần con trong cùng một dòng tool không làm mất hiệu ứng hover."""
        with tempfile.TemporaryDirectory() as tmp:
            root = tk.Tk()
            root.withdraw()
            try:
                h = hub.Hub(root, settings=os.path.join(tmp, 'settings.json'), tools=SHIPPED_TOOLS)
                h.page = h.pages[0]
                target = h.pages[1]
                target.paint()
                c = h.colors
                self.assertEqual(target.row.cget('bg'), c['menu'])

                target._on_enter()
                self.assertTrue(target.hovered)
                self.assertEqual(target.row.cget('bg'), c['hover'])
                self.assertEqual(target.title.cget('bg'), c['hover'])

                event = mock.Mock(x_root=0, y_root=0)
                with mock.patch.object(target.row, 'winfo_containing', return_value=target.image):
                    target._on_leave(event)
                self.assertTrue(target.hovered)
                self.assertEqual(target.row.cget('bg'), c['hover'])

                with mock.patch.object(target.row, 'winfo_containing', return_value=h.menu):
                    target._on_leave(event)
                self.assertFalse(target.hovered)
                self.assertEqual(target.row.cget('bg'), c['menu'])
            finally:
                root.destroy()


class FrozenTest(unittest.TestCase):
    def test_only_known_scripts(self):
        with mock.patch.object(hub.runpy, '_run_module_code') as run:
            for bad in ('../x.py', 'secret-shop/tests/run_tests.py', 'C:/x.py'):
                self.assertEqual(hub.run_script(bad, []), 2)
            run.assert_not_called()
        for script in (s for s in hub.SCRIPTS if s.split('/')[0] in SHIPPED):
            self.assertTrue(os.path.exists(os.path.join(hub.HERE, script)), script)

    def test_precompiled_code(self):
        """Bản .exe chạy tool từ bản dịch sẵn trong __pycache__ (Arkysuite.spec) khi nó khớp file .py, như runpy.run_path:
        __name__ '__main__', __file__ là file .py. File .py đã đổi thì chạy mã mới."""
        import importlib.util
        import py_compile
        main = sys.modules['__main__']
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, 't'))
            src, out = os.path.join(tmp, 't', 'app.py'), os.path.join(tmp, 'out.txt')

            def run(compiled, source, mode):
                body = 'import sys\nopen({!r}, "w").write(repr(({!r}, __name__, __file__, sys.argv)))\n'
                with open(src, 'w', encoding='utf-8') as f:
                    f.write(body.format(out, compiled))
                py_compile.compile(src, cfile=importlib.util.cache_from_source(src), doraise=True, invalidation_mode=mode)
                with open(src, 'w', encoding='utf-8') as f:
                    f.write(body.format(out, source))
                with mock.patch.object(hub, 'SCRIPTS', ('t/app.py',)), mock.patch.object(hub, 'HERE', tmp), \
                        mock.patch.object(hub, 'DATA', tmp), mock.patch.dict(os.environ), mock.patch.object(sys, 'argv', ['x']), \
                        mock.patch.object(sys, 'path', list(sys.path)), mock.patch.object(sys, 'stdout', sys.stdout), \
                        mock.patch.object(sys, 'stderr', sys.stderr):
                    self.assertEqual(hub.run_script('t/app.py', ['--a']), 0)
                with open(out, encoding='utf-8') as f:
                    return eval(f.read())
            Mode = py_compile.PycInvalidationMode
            path = os.path.join(tmp, 't/app.py')
            self.assertEqual(run('pyc', 'py', Mode.UNCHECKED_HASH), ('pyc', '__main__', path, [path, '--a']))   # bản dịch sẵn được dùng
            self.assertEqual(run('pyc', 'py', Mode.CHECKED_HASH)[0], 'py')         # không khớp file .py: chạy file .py
            self.assertIs(sys.modules['__main__'], main)                           # như runpy: trả lại __main__ cũ


def load_tests(loader, tests, pattern):
    """Bộ test này chạy cả tests/test_report.py (Báo lỗi / Góp ý, shared/report.py), tests/test_report_send.py (gửi báo lỗi
    tới máy chủ giả cục bộ), tests/test_guards.py (chốt chặn cho cả bộ tool), tests/test_theme.py (bảng màu khớp Android,
    độ tương phản), tests/test_base_layout.py (bố cục khung chuẩn, shared/base_layout.py) và tests/test_usage_stats.py
    (thống kê sử dụng tự nguyện), sau các test ở đây."""
    import test_base_layout
    import test_guards
    import test_report
    import test_report_send
    import test_theme
    import test_usage_stats
    tests.addTests(loader.loadTestsFromModule(test_report))
    tests.addTests(loader.loadTestsFromModule(test_report_send))
    tests.addTests(loader.loadTestsFromModule(test_guards))
    tests.addTests(loader.loadTestsFromModule(test_theme))
    tests.addTests(loader.loadTestsFromModule(test_base_layout))
    tests.addTests(loader.loadTestsFromModule(test_usage_stats))
    return tests


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
