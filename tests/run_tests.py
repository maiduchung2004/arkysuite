"""Test cửa sổ chung với ba tool thật (dữ liệu tạm, không đụng tới game). Chạy: python tests\\run_tests.py (khoảng 1 phút)."""
import ctypes
import gc
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import hub  # noqa: E402
import hotkey  # noqa: E402
import hub_link  # noqa: E402

ctypes.windll.shcore.SetProcessDpiAwareness(2)
user32 = ctypes.windll.user32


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
        self.h = self.shop = self.repeat = self.draft = None
        gc.collect()                                # dọn Tk ở luồng chính: để luồng khác dọn thì Tcl dừng cả chương trình
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ công cụ
    def open(self, **settings):
        with open(self.settings, 'w', encoding='utf-8') as f:
            json.dump({'accepted': hub.CLICKERS, **settings}, f)
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        self.h = hub.Hub(root, self.settings, page=TestPage)
        self.shop, self.repeat, self.draft = self.h.pages
        return self.h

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
        os.replace(path + '.tmp', path)
        self.wait(lambda: os.path.exists(out), what=f'trả lời của {page.key}')
        with open(out, encoding='utf-8') as f:
            got = json.load(f)
        os.remove(out)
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
                                                                'size': [640, 560], 'accepted': [], 'updates': True, 'checked': 0,
                                                                'latest': None, 'dismissed': None})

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
        h.news_close.event_generate('<Button-1>')               # ×: chỉ ẩn bong bóng, không ghi là bỏ qua bản nào
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.assertIsNone(hub.load_settings(self.settings)['dismissed'])
        self.latest, h.cfg['dismissed'] = 'v99.0.0', 'v99.0.0'   # bản mới đã bấm × trước đó: hỏi tay thì vẫn báo
        h.check_now()
        self.wait(lambda: h.manual == 'news', what='có bản mới')
        self.pump(0.3)
        self.assertTrue(news.winfo_ismapped())
        self.assertEqual(news.itemcget(h.news, 'text'), 'Version 99.0.0 is out!')
        self.assertEqual(news.itemcget(h.news_button_item, 'state'), 'normal')
        h.news_close.event_generate('<Button-1>')
        self.pump(0.3)
        self.assertFalse(news.winfo_ismapped())
        self.latest = None                                      # không vào được mạng: hộp thoại, Có -> mở trang tải về
        with mock.patch.object(hub.messagebox, 'askyesno', return_value=True) as ask, mock.patch.object(hub.webbrowser, 'open') as browse:
            h.check_now()
            self.wait(lambda: ask.called, what='hộp thoại không kiểm tra được')
            browse.assert_called_once_with(hub.RELEASES)
        self.assertFalse(news.winfo_ismapped())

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
                          ('draft-helper', '')):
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
        """Arkysuite cài trong thư mục user Windows, tên user có thể có chữ tiếng Việt: biểu tượng GitHub / Ủng hộ vẫn đọc
        được (cv2.imread trả None với đường dẫn như vậy, khi đó mọi tool lỗi ngay lúc mở)."""
        import ui_style
        folder = tempfile.mkdtemp(suffix='_Đức Nguyễn')
        try:
            for kind in ('github', 'heart'):
                shutil.copy2(os.path.join(ui_style.ASSETS, f'icon_{kind}.png'), folder)
            with mock.patch.object(ui_style, 'ASSETS', folder):
                for kind in ('github', 'heart'):
                    self.assertIsNotNone(ui_style.bar_icon(kind, 18, '#ffffff'))
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class FrozenTest(unittest.TestCase):
    def test_only_known_scripts(self):
        with mock.patch.object(hub.runpy, '_run_module_code') as run:
            for bad in ('../x.py', 'secret-shop/tests/run_tests.py', 'C:/x.py'):
                self.assertEqual(hub.run_script(bad, []), 2)
            run.assert_not_called()
        for script in hub.SCRIPTS:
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


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
