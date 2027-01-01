"""Hub tests with the six real tools: temporary data, the game is never touched.
Run: python tests/run_tests.py (Python 3.12+ accepts --durations=10)."""
import ctypes
import gc
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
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
from fakes import button_fill, sandbox_report  # noqa: E402

ctypes.windll.shcore.SetProcessDpiAwareness(2)
user32 = ctypes.windll.user32
if os.environ.get('HUB_TEST_DIR'):
    hub.LOGS = os.path.join(os.environ['HUB_TEST_DIR'], 'logs')


def patient(action, secs=2.0):
    """Windows: a file just replaced by os.replace may stay locked for a moment (virus scanner), raising
    PermissionError [Errno 13]. Retry for up to `secs` seconds; this made the tests flaky."""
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


FORGE = os.path.join(os.path.dirname(HERE), 'idle-forge')
FORGE_READY = all(os.path.exists(os.path.join(FORGE, p)) for p in ('app.py', os.path.join('.venv', 'installed.ok')))
LABY = os.path.join(os.path.dirname(HERE), 'auto-labyrinth')
LABY_READY = all(os.path.exists(os.path.join(LABY, p)) for p in ('app.py', os.path.join('.venv', 'installed.ok')))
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
        self.asked = []
        self.latest = None
        self.net = mock.patch.object(hub, 'fetch_latest', lambda: self.asked.append(1) or self.latest)
        self.net.start()
        self.notice_asks, self.found = [], None
        notice_net = mock.patch.object(hub.notices, 'fetch', lambda base, log=None: self.notice_asks.append(base) or self.found)
        notice_net.start()
        self.addCleanup(notice_net.stop)
        no_address = mock.patch.object(report, 'feedback_url', lambda: None)
        no_address.start()
        self.addCleanup(no_address.stop)
        self.lang = mock.patch.object(hub, 'detect_language', lambda: 'en')
        self.lang.start()
        self.dialogs, self.answer = [], False
        ask = mock.patch.object(hub.messagebox, 'askyesno', lambda title, message, **kw: self.dialogs.append((title, message, kw.get('icon')))
                                or self.answer)
        ask.start()
        self.addCleanup(ask.stop)
        self.sending_asks, self.sending_answer = [], None
        data = mock.patch.object(hub, 'DATA', self.tmp)
        data.start()
        self.addCleanup(data.stop)
        ask_sending = mock.patch.object(hub.opt_in, 'ask_about_sending',
                                        lambda *a: self.sending_asks.append(a[2:]) or self.sending_answer)
        ask_sending.start()
        self.addCleanup(ask_sending.stop)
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
        self.h = self.shop = self.repeat = self.draft = self.gear = self.forge = self.laby = None
        report._windows.clear()
        report._prompts.clear()
        gc.collect()
        patient(lambda: shutil.rmtree(self.tmp))

    def open(self, max_warm=None, idle_evict=None, **settings):
        with open(self.settings, 'w', encoding='utf-8') as f:
            json.dump({'accepted': hub.CLICKERS, **settings}, f)
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        root.update_idletasks()
        frame = user32.GetParent(root.winfo_id())
        user32.SetWindowLongW(frame, -20, user32.GetWindowLongW(frame, -20) | 0x80020)
        self.h = hub.Hub(root, self.settings, SHIPPED_TOOLS, page=TestPage,
                         max_warm=max_warm, idle_evict=idle_evict)
        pages = {p.key: p for p in self.h.pages}
        self.shop, self.repeat, self.draft, self.gear, self.forge, self.laby = (pages[key] for key in SHIPPED)
        return self.h

    @staticmethod
    def face(h):
        shown = [m for m, img in h.moods.items() if str(img) == h.arky.cget('image')]
        assert len(shown) == 1 and shown[0] == h.mood, (shown, h.mood)
        return h.mood

    def wait(self, done, secs=25, what='điều kiện'):
        end = time.time() + secs
        while time.time() < end:
            t = time.time()
            try:
                self.h.root.update()
            except tk.TclError:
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
        """Runs code inside the tool (a = its App) and returns the variable `out`."""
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
        self.wait(lambda: page.ready and page.frame.winfo_ismapped(), what=f'{page.key} mở xong')

    def test_asks_about_sending_after_the_first_run(self):
        h = self.open()
        self.ready(self.shop)
        self.sending_answer = (True, False)
        top = user32.GetAncestor(h.root.winfo_id(), 2)
        with mock.patch.object(user32, 'GetForegroundWindow', lambda: top):
            self.pump()
            self.assertEqual(self.sending_asks, [])
            h.tool_said(self.shop, {'status': ['ok', 'Running'], 'busy': True})
            self.pump()
            self.assertEqual(self.sending_asks, [])
            h.tool_said(self.shop, {'status': ['ok', 'Done'], 'busy': False})
            self.wait(lambda: self.sending_asks, what='hỏi gửi dữ liệu')
            h.tool_said(self.shop, {'status': ['ok', 'Running'], 'busy': True})
            h.tool_said(self.shop, {'status': ['ok', 'Done'], 'busy': False})
            self.pump()
        self.assertEqual(len(self.sending_asks), 1)
        self.assertEqual((h.usage_var.get(), h.errors_var.get()), (True, False))
        self.close_all()

    @staticmethod
    def window_in_front():
        return user32.GetAncestor(tk._default_root.winfo_id(), 2)

    def test_gear_check_is_asked_on_a_tool_switch_not_while_in_use(self):
        self.sending_answer = (True, True)
        with mock.patch.object(user32, 'GetForegroundWindow', self.window_in_front):
            h = self.open(tool='gear-check')
            self.ready(self.gear)
            h.tool_said(self.gear, {'used': True})
            self.pump()
            self.assertEqual((self.sending_asks, h.cfg['ask_sending']), ([], True))
            h.select(self.draft)
            self.wait(lambda: self.sending_asks, what='hỏi gửi dữ liệu')
            self.pump()
        self.assertEqual(len(self.sending_asks), 1)
        self.close_all()

    def test_question_due_at_start_waits_until_the_window_is_built(self):
        self.sending_answer = (True, True)
        with mock.patch.object(user32, 'GetForegroundWindow', self.window_in_front):
            h = self.open(tool='gear-check', ask_sending=True)
            self.assertEqual(self.sending_asks, [])
            self.wait(lambda: self.sending_asks, what='hỏi gửi dữ liệu')
            self.ready(self.gear)
        self.assertEqual((len(self.sending_asks), h.cfg['ask_sending']), (1, False))
        self.close_all()

    def dark_bar(self):
        value = ctypes.c_int(-1)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(user32.GetParent(self.h.root.winfo_id()), 20, ctypes.byref(value), 4)
        return value.value == 1

    def can_resize(self):
        return user32.GetWindowLongW(user32.GetParent(self.h.root.winfo_id()), -16) & 0x50000 == 0x50000

    def fits(self, page):
        want = self.ask(page, 'a.root.update_idletasks(); out = [a.root.winfo_reqwidth(), a.root.winfo_reqheight(), a.root.winfo_width(), a.root.winfo_height()]')
        need = tuple(max(a, b or 0) for a, b in zip(want[:2], page.state.get('minsize') or (0, 0)))
        self.assertEqual((page.frame.winfo_width(), page.frame.winfo_height()), need)
        self.assertEqual(tuple(want[2:]), need)

    def test_settings(self):
        for text in ('', '[]', '{"theme": 3, "tool": "x", "pos": [1, "a"], "size": 5, "accepted": 1, "updates": 0, "checked": "x", '
                     '"latest": "new", "dismissed": 2, "notices": [{"id": 1}, 5], "notices_checked": true, "notices_failed": 1, '
                     '"notices_hidden": ["x", 1], "checklist": {"server": "Global"}}'):
            with open(self.settings, 'w', encoding='utf-8') as f:
                f.write(text)
            self.assertEqual(hub.load_settings(self.settings), {'ask_sending': False, 'theme': 'dark', 'language': 'en', 'tool': 'secret-shop', 'pos': None,
                                                                'size': [640, 560], 'window_size': 'windows', 'accepted': [], 'updates': True, 'sound': None,
                                                                'pin_game': None, 'topmost': None, 'close_to_tray': False,
                                                                'checked': 0, 'latest': None, 'dismissed': None, 'notices': [],
                                                                'notices_checked': 0, 'notices_failed': False, 'notices_hidden': []})

    def test_window_size_of_a_new_an_updated_and_an_edited_copy(self):
        self.assertEqual(hub.load_settings(self.settings)['window_size'], '1280x720')
        for saved, want in (({}, 'windows'), ({'window_size': '960x540'}, '960x540'), ({'window_size': 'windows'}, 'windows'),
                            ({'window_size': '640x360'}, 'windows'), ({'window_size': ['960x540']}, 'windows'), ({'window_size': 2}, 'windows')):
            with self.subTest(saved=saved), open(self.settings, 'w', encoding='utf-8') as f:
                json.dump(saved, f)
                f.flush()
                self.assertEqual(hub.load_settings(self.settings)['window_size'], want)

    def test_window_sizes_offered_and_used_on_each_monitor(self):
        small = ['960x540', '1280x720']
        for room, offered, scales in (((1366, 697), small, (0, 0.75, 1, 1, 1)),
                                      ((1920, 1001), [*small, '1600x900'], (0, 0.75, 1, 1.25, 1.25)),
                                      ((3840, 2081), list(hub.WINDOW_SIZES), (0, 0.75, 1, 1.5, 2))):
            with self.subTest(room=room):
                self.assertEqual(hub.sizes_that_fit(room), offered)
                self.assertEqual(tuple(hub.scale_for(choice, room) for choice in ('windows', '960x540', '1280x720', '1920x1080', '2560x1440')),
                                 scales)
        width, height = hub.window_room(None)
        left, top, right, bottom = hub.work_area(0, 0)
        self.assertTrue(8 < right - left - width < 60, right - left - width)
        with mock.patch.object(hub.user32, 'MonitorFromPoint', side_effect=lambda point, _flag: point.x) as asked, \
                mock.patch.object(hub, 'monitor_work', lambda monitor: (0, 0, monitor, 1000)):
            self.assertGreater(hub.window_room([1913, 0])[0], 1920)
            asked.assert_called_once()
        self.assertTrue(20 < bottom - top - height < 120, bottom - top - height)

    def test_window_is_exactly_the_chosen_size_with_every_tool(self):
        with mock.patch.dict(os.environ, ARKYSUITE_UI_SCALE='3'):
            for choice, tools in (('960x540', SHIPPED), ('1600x900', SHIPPED[:1])):
                for lang in ('en', 'vi') if choice == '960x540' else ('en',):
                    with mock.patch.object(hub, 'window_room', lambda pos: (3840, 2081)):
                        h = self.open(tool=tools[0], language=lang, window_size=choice, size=[2000, 1500], pos=[0, 0])
                    want = hub.WINDOW_SIZES[choice]
                    self.assertEqual((h.root.ui_scale, h.scale), (want[0] / 1280,) * 2)
                    for page in h.pages:
                        if page.key in tools:
                            with self.subTest(choice=choice, lang=lang, tool=page.key):
                                self.ready(page)
                                self.pump(0.2)
                                self.assertEqual(self.ask(page, 'out = a.root.ui_scale'), want[0] / 1280)
                                self.assertEqual((h.root.winfo_width(), h.root.winfo_height()), want)
                                self.assertGreaterEqual(page.title.winfo_width(), page.title.winfo_reqwidth())
                    self.close_all()

    def test_warning_page_is_exactly_the_chosen_size(self):
        for choice in ('960x540', '1280x720'):
            for lang in ('en', 'vi'):
                with self.subTest(choice=choice, lang=lang):
                    h = self.open(tool='secret-shop', accepted=[], language=lang, window_size=choice, pos=[0, 0])
                    self.pump(0.1)
                    self.assertEqual((h.root.winfo_width(), h.root.winfo_height()), hub.WINDOW_SIZES[choice])
                    h.close()

    def test_following_windows_ignores_a_leftover_zoom(self):
        with mock.patch.dict(os.environ, ARKYSUITE_UI_SCALE='3'):
            h = self.open(tool='gear-check')
            self.assertIsNone(h.root.ui_scale)
            self.assertAlmostEqual(h.scale, h.root.winfo_fpixels('1i') / 96)
            self.ready(self.gear)
            self.assertIsNone(self.ask(self.gear, 'out = a.root.ui_scale'))
            self.close_all()

    def choose_size(self, choice, answer=True):
        self.said = []
        with mock.patch.object(hub.messagebox, 'askokcancel', lambda _t, text, **_: self.said.append(text) or answer), \
                mock.patch.object(hub.messagebox, 'showinfo', lambda _t, text, **_: self.said.append(text)):
            self.h.size_var.set(choice)
            self.h.choose_window_size()

    def test_choosing_a_window_size_closes_and_asks_for_a_restart(self):
        h = self.open(tool='gear-check', window_size='1280x720')
        self.ready(self.gear)
        self.choose_size('1280x720')
        self.assertEqual(self.said, [])
        self.choose_size('960x540', answer=False)
        self.assertEqual((len(self.said), h.restart, h.size_var.get(), h.closing), (1, None, '1280x720', False))
        self.assertIn(hub.t('size_small_text'), self.said[0])
        h.tool_said(self.shop, {'busy': True})
        self.choose_size('960x540')
        self.assertEqual((self.said, h.restart, h.closing), ([hub.t('size_busy')], None, False))
        h.tool_said(self.shop, {'busy': False})
        self.choose_size('1600x900')
        self.assertEqual((self.said, h.restart), ([hub.t('size_restart')], '1600x900'))
        self.wait(lambda: not self.window_is_open(), what='đóng để mở lại')
        saved = read_json(self.settings)
        self.assertEqual((saved['window_size'], saved['size'], self.gear.proc), ('1600x900', None, None))

    def window_is_open(self):
        try:
            return bool(self.h.root.winfo_exists())
        except tk.TclError:
            return False

    def test_each_size_row_asks_for_its_own_size(self):
        got = self.reports()
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        with mock.patch.object(hub, 'window_room', lambda pos: (3840, 2081)), mock.patch.object(h, 'close'), \
                mock.patch.object(hub.messagebox, 'askokcancel', return_value=True):
            menu = self.menu(got)[1]
            sizes, chosen = menu.nametowidget(menu.entrycget(0, 'menu')), {}
            for i in (0, *range(2, 7)):
                h.restart = None
                sizes.invoke(i)
                chosen[sizes.entrycget(i, 'label')] = h.restart
        self.assertEqual(chosen, {'Follow Windows': 'windows', '960 × 540': '960x540', '1280 × 720': None,
                                  '1600 × 900': '1600x900', '1920 × 1080': '1920x1080', '2560 × 1440': '2560x1440'})

    def test_an_open_report_form_keeps_the_window(self):
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        form = tk.Toplevel(h.root)
        form.attributes('-alpha', 0.01)
        form.update()
        self.choose_size('960x540')
        self.assertEqual((self.said, h.restart, h.closing), ([hub.t('size_busy')], None, False))
        form.destroy()

    def test_zoom_comes_back_after_windows_resets_it(self):
        h = self.open(tool='gear-check', window_size='960x540')
        self.ready(self.gear)
        kept = h.root.tk.call('tk', 'scaling')
        h.root.tk.call('tk', 'scaling', 2)
        self.ask(self.gear, "a.root.tk.call('tk', 'scaling', 2); out = 1")
        self.pump(0.3)
        self.assertEqual(h.root.tk.call('tk', 'scaling'), kept)
        self.assertEqual(self.ask(self.gear, "out = a.root.tk.call('tk', 'scaling') == a.root.kept_scaling"), True)
        self.close_all()

    def test_settings_that_cannot_be_saved_do_not_keep_the_window_open(self):
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        with mock.patch.object(h, 'save', side_effect=PermissionError('locked')):
            self.choose_size('960x540')
        self.assertFalse(self.window_is_open())
        self.assertIn('locked', read_text(os.path.join(hub.LOGS, 'hub.log')))

    def test_settings_open_in_another_program_are_still_saved(self):
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        h.cfg['dismissed'] = 'v9.9.9'
        with open(self.settings, encoding='utf-8'):
            h.save()
        self.assertEqual(read_json(self.settings)['dismissed'], 'v9.9.9')

    def test_exit_from_the_tray_cancels_the_restart(self):
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        h.restart = '960x540'
        with mock.patch.object(h, 'close'):
            h.exit_from_tray()
        self.assertIsNone(h.restart)

    def test_a_tool_that_stays_open_cancels_the_restart(self):
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        with mock.patch.object(h, 'close_next'):
            self.choose_size('windows')
        self.assertEqual((h.restart, h.closing), ('windows', True))
        h.tool_said(self.shop, {'stay': True})
        self.assertEqual((h.restart, h.closing), (None, False))
        h.close()
        self.assertEqual(read_json(self.settings)['window_size'], '1280x720')

    def test_a_run_that_starts_while_the_question_is_open_keeps_the_window(self):
        h = self.open(tool='secret-shop', accepted=[], window_size='1280x720')
        with mock.patch.object(hub.messagebox, 'askokcancel', lambda *_a, **_k: h.tool_said(self.shop, {'busy': True}) or True), \
                mock.patch.object(hub.messagebox, 'showinfo') as told:
            h.size_var.set('960x540')
            h.choose_window_size()
        told.assert_called_once()
        self.assertEqual((h.restart, h.closing), (None, False))

    def test_opening_again_frees_the_lock_first(self):
        steps = []
        with mock.patch.dict(os.environ, ARKYSUITE_UI_SCALE='0.5'), \
                mock.patch.object(hub, 'release_instances', lambda: steps.append('free')), \
                mock.patch.object(hub.subprocess, 'Popen', lambda command, env: steps.append((command, env))):
            hub.open_again()
            with mock.patch.object(hub, 'FROZEN', True):
                hub.open_again()
        self.assertEqual([steps[0], steps[2]], ['free', 'free'])
        self.assertEqual([steps[1][0], steps[3][0]], [[sys.executable, os.path.abspath(hub.__file__)], [sys.executable]])
        for _command, env in steps[1::2]:
            self.assertEqual((env['PYINSTALLER_RESET_ENVIRONMENT'], env.get('ARKYSUITE_UI_SCALE')), ('1', None))
        with mock.patch.object(hub, 'release_instances'), mock.patch.object(hub.subprocess, 'Popen', side_effect=OSError('denied')):
            hub.open_again()
        self.assertIn('denied', read_text(os.path.join(hub.LOGS, 'hub.log')))

    def test_tray_relaunch_restores_the_hidden_hub(self):
        h = self.open(tool='secret-shop', accepted=[])
        with mock.patch.object(ctypes.windll.shell32, 'Shell_NotifyIconW', return_value=True):
            try:
                h.tray_var.set(True)
                h.toggle_close_tray()
                self.assertTrue(hub.load_settings(self.settings)['close_to_tray'])
                h.close()
                self.assertEqual(h.root.state(), 'withdrawn')
                self.assertTrue(h.tray_hidden)
                hub.reopen()
                self.wait(lambda: h.root.state() == 'normal', what='restore from the notification area')
                self.assertFalse(h.tray_hidden)
            finally:
                h.close(force=True)

    def test_tray_balloon_when_a_run_ends(self):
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
                h.close()
                self.assertTrue(h.tray_hidden)
                run(self.repeat, ('ok', True), ('ok', False))
                self.assertEqual(shown, [('Auto Repeat Battle', 'Run finished')])
                run(self.forge, ('ok', True), ('bad', False))
                self.assertEqual(shown[1:], [("Artena's Idle Forge", 'Stopped: please check')])
                del shown[:]
                run(self.repeat, ('ok', True), ('warn', True), ('warn', False))
                run(self.shop, ('ok', True), ('warn', True), ('ok', False))
                run(self.shop, ('accent', True), ('muted', False))
                self.assertEqual(shown, [])
                h.tool_said(self.repeat, {'busy': True})
                h.tool_ended(self.repeat, 1)
                self.assertEqual(shown, [('Auto Repeat Battle', 'Stopped: please check')])
                h.balloon_clicked()
                self.wait(lambda: h.root.state() == 'normal', what='restore from the balloon')
                self.assertFalse(h.tray_hidden)
                self.assertIs(h.page, self.repeat)
                h.balloon_clicked()
                self.assertIs(h.page, self.repeat)
                del shown[:]
                run(self.forge, ('ok', True), ('ok', False))
                run(self.forge, ('ok', True), ('bad', False))
                self.assertEqual(shown, [])
            finally:
                h.close(force=True)

    def test_new_version(self):
        self.latest = 'v99.0.0'
        h = self.open(tool='secret-shop', accepted=[])
        news = h.bubble
        self.wait(lambda: news.winfo_ismapped(), what='bong bóng báo bản mới')
        self.assertEqual(self.asked, [1])
        self.assertEqual(news.itemcget(h.news, 'text'), 'Version 99.0.0 is out!')
        self.assertIn(hub.VERSION, h.version_label['text'])
        saved = hub.load_settings(self.settings)
        self.assertEqual(saved['latest'], 'v99.0.0')
        self.assertLess(abs(saved['checked'] - time.time()), 60)
        rows = max(p.row.winfo_rooty() + p.row.winfo_height() for p in h.pages)
        self.assertTrue(h.arky.winfo_ismapped() and h.version_label.winfo_ismapped())
        self.assertLess(rows, news.winfo_rooty())
        self.assertLessEqual(news.winfo_rooty() + news.winfo_height(), h.arky.winfo_rooty())
        self.assertLessEqual(h.arky.winfo_rooty() + h.arky.winfo_height(), h.version_label.winfo_rooty())
        with mock.patch.object(hub.webbrowser, 'open') as browse:
            h.news_button.event_generate('<Button-1>')
            browse.assert_called_once_with(hub.RELEASES)
        h.check_updates()
        self.pump(0.3)
        self.assertEqual(self.asked, [1])
        self.assertTrue(news.winfo_ismapped())
        h.apply_theme('light')
        self.assertEqual(h.news_close['bg'], hub.PALETTES['light']['panel'])
        h.apply_theme('dark')
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual(hub.load_settings(self.settings)['dismissed'], 'v99.0.0')
        h.got_latest('v99.1.0')
        h.root.update()
        self.assertTrue(news.winfo_ismapped())
        h.check_var.set(False)
        h.toggle_updates()
        h.root.update()
        self.assertFalse(news.winfo_ismapped())
        self.assertFalse(hub.load_settings(self.settings)['updates'])
        h.cfg['checked'] = 0
        h.check_updates()
        self.pump(0.3)
        self.assertEqual(self.asked, [1])
        h.check_var.set(True)
        self.latest = 'v' + hub.VERSION
        h.toggle_updates()
        self.wait(lambda: len(self.asked) == 2 and h.cfg['latest'] == self.latest, what='hỏi lại GitHub')
        self.assertFalse(news.winfo_ismapped())
        self.latest, h.cfg['checked'] = None, 0
        with mock.patch.object(h, 'got_latest', wraps=h.got_latest) as received:
            h.check_updates()
            self.wait(lambda: received.called, what='hỏi lại GitHub')
        self.assertEqual(len(self.asked), 3)
        self.assertEqual((h.cfg['checked'], h.cfg['latest']), (0, 'v' + hub.VERSION))
        self.assertFalse(news.winfo_ismapped())

    def test_check_for_updates(self):
        self.latest = 'v' + hub.VERSION
        h = self.open(tool='secret-shop', accepted=[], updates=False)
        news = h.bubble
        self.pump(0.3)
        self.assertEqual(self.asked, [])
        h.check_now()
        self.assertEqual(news.itemcget(h.news, 'text'), 'Checking for updates…')
        h.check_now()
        self.wait(lambda: h.manual == 'latest', what='đã là bản mới nhất')
        self.assertEqual(self.asked, [1])
        self.assertTrue(news.winfo_ismapped())
        self.assertEqual(news.itemcget(h.news, 'text'), f'You have the latest version ({hub.VERSION})')
        self.assertEqual(news.itemcget(h.news_button_item, 'state'), 'hidden')
        self.assertEqual(self.face(h), 'happy')
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual(self.face(h), 'idle')
        self.assertIsNone(hub.load_settings(self.settings)['dismissed'])
        self.latest, h.cfg['dismissed'] = 'v99.0.0', 'v99.0.0'
        h.check_now()
        self.wait(lambda: h.manual == 'news', what='có bản mới')
        self.assertTrue(news.winfo_ismapped())
        self.assertEqual(news.itemcget(h.news, 'text'), 'Version 99.0.0 is out!')
        self.assertEqual(news.itemcget(h.news_button_item, 'state'), 'normal')
        self.assertEqual(self.face(h), 'update')
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual(self.face(h), 'idle')
        self.latest = None
        faces = []
        with mock.patch.object(hub.messagebox, 'askyesno', side_effect=lambda *a, **k: faces.append(self.face(h)) or True) as ask,                 mock.patch.object(hub.webbrowser, 'open') as browse:
            h.check_now()
            self.wait(lambda: ask.called, what='hộp thoại không kiểm tra được')
            browse.assert_called_once_with(hub.RELEASES)
        self.assertFalse(news.winfo_ismapped())
        self.assertEqual((faces, self.face(h)), (['sad'], 'idle'))

    @staticmethod
    def developer_notice(ref='K7P2-9QXD', **over):
        def date(days):
            return time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(time.time() + days * 86400))
        return {'id': ref, 'rev': 1, 'level': 'warning', 'tools': ['secret-shop'], 'targets': {'pc': {'from': '', 'fixed_in': ''}},
                'title': {'vi': 'Tạm dừng dùng tool này', 'en': 'Please stop using this tool'},
                'text': {'vi': 'Game vừa đổi màn hình.', 'en': 'The game has just changed its screen.'},
                'updated_at': date(-1), 'ends_at': date(5), **over}

    def bubble_shows(self):
        h = self.h
        if not h.bubble.winfo_ismapped():
            return None
        texts = [h.bubble.itemcget(item, 'text') for item in (h.news_level, h.news)]
        if h.bubble.itemcget(h.news_button_item, 'state') != 'hidden':
            texts.append(h.news_button.cget('text'))
        return tuple(texts)

    def test_notice_in_the_bubble(self):
        warning = self.developer_notice()
        info = self.developer_notice('AAAA-0001', level='info', tools=['hub'], title={'vi': 'Bảo trì', 'en': 'Maintenance'})
        h = self.open(tool='secret-shop', accepted=[], latest='v99.0.0', checked=int(time.time()), notices=[info, warning])
        h.root.update()
        self.assertEqual(self.bubble_shows(), ('Warning', 'Please stop using this tool', 'View'))
        self.assertEqual(self.face(h), 'sad')
        self.assertIsNone(h.notice_window)
        h.set_language('vi')
        h.root.update()
        self.assertEqual(self.bubble_shows(), ('Cảnh báo', 'Tạm dừng dùng tool này', 'Xem'))
        h.apply_theme('light')
        self.assertEqual(h.bubble.itemcget(h.news_level, 'fill'), hub.PALETTES['light']['warn'])
        h.set_language('en')
        h.select(self.repeat)
        h.root.update()
        self.assertEqual(self.bubble_shows(), ('', 'Version 99.0.0 is out!', 'Download'))
        self.assertEqual(self.face(h), 'update')
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertEqual(self.bubble_shows(), ('Notice', 'Maintenance', 'View'))
        self.assertEqual(self.face(h), 'idle')
        self.assertEqual(hub.load_settings(self.settings)['notices_hidden'], [])
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertIsNone(self.bubble_shows())
        h.select(self.shop)
        h.root.update()
        self.assertEqual(self.bubble_shows()[0], 'Warning')
        self.latest = 'v99.0.0'
        h.check_now()
        self.assertEqual(self.bubble_shows(), ('', 'Checking for updates…'))
        self.wait(lambda: h.manual == 'news', what='trả lời kiểm tra bản cập nhật')
        self.assertEqual(self.bubble_shows(), ('', 'Version 99.0.0 is out!', 'Download'))
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertEqual(self.bubble_shows()[0], 'Warning')
        h.news_close.event_generate('<Button-1>')
        h.root.update()
        self.assertIsNone(self.bubble_shows())
        saved = hub.load_settings(self.settings)
        self.assertEqual(saved['notices_hidden'], ['AAAA-0001:1', 'K7P2-9QXD:1'])
        self.assertEqual({n['id'] for n in saved['notices']}, {'AAAA-0001', 'K7P2-9QXD'})
        self.assertEqual(self.notice_asks, [])

    def test_notice_window(self):
        h = self.open(tool='secret-shop', accepted=[], notices=[self.developer_notice()])
        self.pump(0.2)
        h.news_button.event_generate('<Button-1>')
        first = h.notice_window
        first.win.attributes('-alpha', 0.01)
        shown = lambda window: [window.widgets[k].cget('text') for k in ('level', 'title', 'text', 'hide', 'close')]     # noqa: E731
        self.assertEqual(shown(first), ['Warning', 'Please stop using this tool', 'The game has just changed its screen.',
                                        'Hide this notice', 'Close'])
        self.pump(0.2)
        self.assertEqual(str(first.win.tk.call('focus', '-lastfor', first.win)), str(first.widgets['close']))
        self.assertEqual(first.win.grab_current(), None)
        h.set_language('vi')
        h.apply_theme('light')
        self.assertEqual(shown(first), ['Cảnh báo', 'Tạm dừng dùng tool này', 'Game vừa đổi màn hình.', 'Ẩn thông báo này', 'Đóng'])
        self.assertEqual(first.win.cget('bg'), hub.PALETTES['light']['bg'])
        h.open_news()
        self.assertFalse(first.is_open())
        second = h.notice_window
        second.win.attributes('-alpha', 0.01)
        self.assertTrue(second.win.bind('<Escape>'))
        second.widgets['close'].invoke()
        self.assertFalse(second.is_open())
        self.pump(0.1)
        self.assertEqual(self.bubble_shows()[0], 'Cảnh báo')
        h.open_news()
        h.notice_window.widgets['hide'].invoke()
        self.pump(0.1)
        self.assertFalse(h.notice_window.is_open())
        self.assertIsNone(self.bubble_shows())
        self.assertEqual(hub.load_settings(self.settings)['notices_hidden'], ['K7P2-9QXD:1'])

    def test_notice_loading(self):
        old, new = self.developer_notice(), self.developer_notice(rev=2, title={'vi': 'Mới', 'en': 'New'})
        base, hour = mock.patch.object(hub.report, 'feedback_url', lambda: 'http://127.0.0.1:9'), 3600
        h = self.open(tool='secret-shop', accepted=[], notices=[old], notices_hidden=['K7P2-9QXD:1', 'AAAA-0001:1'])
        self.pump(0.2)
        self.assertEqual((self.notice_asks, h.cfg['notices_checked'], self.bubble_shows()), ([], 0, None))

        def tick(age):
            h.cfg['notices_checked'], h.next_notice_tick = int(time.time()) - age, 0
            before = len(self.notice_asks)
            self.pump(0.3)
            return len(self.notice_asks) - before
        base.start()
        self.addCleanup(base.stop)
        self.assertEqual(tick(7 * hour), 1)
        self.assertEqual(self.notice_asks, ['http://127.0.0.1:9'])
        self.assertEqual((h.cfg['notices'], self.bubble_shows()), ([old], None))
        self.assertLess(abs(hub.load_settings(self.settings)['notices_checked'] - time.time()), 60)
        self.assertEqual(tick(hour // 2), 0)
        self.found = [new]
        self.assertEqual(tick(hour + 5), 1)
        self.assertEqual(self.bubble_shows(), ('Warning', 'New', 'View'))
        saved = hub.load_settings(self.settings)
        self.assertEqual((saved['notices'], saved['notices_hidden']), ([new], ['K7P2-9QXD:1']))
        self.assertEqual(tick(5 * hour), 0)
        self.assertEqual(tick(-2 * hour), 1)
        h.check_var.set(False)
        h.toggle_updates()
        self.pump(0.2)
        self.assertIsNone(self.bubble_shows())
        self.assertEqual(tick(50 * hour), 0)
        self.assertIsNone(self.bubble_shows())
        h.cfg['notices_checked'] = int(time.time()) - hour // 2
        h.check_var.set(True)
        asked = len(self.notice_asks)
        h.toggle_updates()
        self.pump(0.2)
        self.assertEqual(self.bubble_shows(), ('Warning', 'New', 'View'))
        self.assertEqual(len(self.notice_asks), asked)
        h.cfg['notices_checked'], self.found = 0, []
        h.check_updates()
        self.pump(0.3)
        self.assertEqual(len(self.notice_asks), asked + 1)
        self.assertIsNone(self.bubble_shows())
        self.assertEqual(hub.load_settings(self.settings)['notices'], [])

    def test_failed_notice_load_is_retried_soon_after_a_restart(self):
        address = mock.patch.object(hub.report, 'feedback_url', lambda: 'http://127.0.0.1:9')
        address.start()
        self.addCleanup(address.stop)
        for found, asks_two_hours_later in ((None, 1), ([], 0)):
            self.found, self.notice_asks[:] = found, []
            h = self.open(tool='secret-shop', accepted=[])
            self.wait(lambda: self.notice_asks and h.updates.empty(), what='tải thông báo')
            self.pump(0.2)
            h.close(force=True)
            saved = read_json(self.settings)
            self.assertIs(saved['notices_failed'], found is None)
            saved['notices_checked'] -= 300
            h = self.open(**saved)
            self.pump(0.3)
            self.assertEqual(len(self.notice_asks), 1)
            h.cfg['notices_checked'], h.next_notice_tick = int(time.time()) - 2 * 3600, 0
            self.pump(0.3)
            self.assertEqual(len(self.notice_asks), 1 + asks_two_hours_later)
            h.close(force=True)
        self.h = None

    def test_update_answer_gives_way_to_a_warning(self):
        self.latest = 'v99.0.0'
        update = ('', 'Version 99.0.0 is out!', 'Download')
        self.assertEqual(hub.MANUAL_ANSWER_MS, 8000)
        h = self.open(tool='secret-shop', accepted=[], latest='v99.0.0', dismissed='v99.0.0', checked=int(time.time()),
                      notices=[self.developer_notice(), self.developer_notice('AAAA-0001', level='info', tools=['hub'])])
        with mock.patch.object(hub, 'MANUAL_ANSWER_MS', 600):
            h.check_now()
            self.wait(lambda: h.manual == 'news', what='có bản mới')
            self.assertEqual(self.bubble_shows(), update)
            self.wait(lambda: h.manual == 'news_answered', what='hết lượt trả lời')
            self.pump(0.1)
            self.assertEqual((self.bubble_shows()[0], self.face(h)), ('Warning', 'sad'))
            h.select(self.repeat)
            self.pump(0.1)
            self.assertEqual((self.bubble_shows(), self.face(h)), (update, 'update'))
            h.select(self.shop)
            h.dismiss_news()
            self.pump(0.1)
            self.assertEqual(self.bubble_shows(), update)
            h.dismiss_news()
            self.pump(0.1)
            self.assertEqual(self.bubble_shows()[0], 'Notice')
            h.check_now()
            self.wait(lambda: h.manual == 'news', what='có bản mới')
            h.dismiss_news()
            self.pump(0.9)
            self.assertEqual((h.manual, self.bubble_shows()[0]), (None, 'Notice'))

    def test_notice_window_closes_when_notices_are_turned_off(self):
        h = self.open(tool='secret-shop', accepted=[], checked=int(time.time()), notices=[self.developer_notice()])
        h.open_news()
        h.notice_window.win.attributes('-alpha', 0.01)
        h.toggle_updates()
        self.assertTrue(h.notice_window.is_open())
        h.check_var.set(False)
        h.toggle_updates()
        self.assertFalse(h.notice_window.is_open())
        self.pump(0.1)
        self.assertIsNone(self.bubble_shows())
        h.check_var.set(True)
        h.toggle_updates()
        self.pump(0.1)
        self.assertEqual(self.bubble_shows()[0], 'Warning')

    def test_notice_ends_while_the_window_is_open(self):
        self.assertLessEqual(hub.NOTICE_TICK, 60)
        expiry = int(time.time()) + 6
        ends_at = time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(expiry))
        # Advance wall time at an idle event. The real poll loop must still expire the notice.
        with mock.patch.object(hub, 'NOTICE_TICK', 0.2), mock.patch.object(hub, 'time', wraps=time) as clock:
            clock.time.return_value = expiry - 6
            h = self.open(tool='secret-shop', accepted=[], notices=[self.developer_notice(ends_at=ends_at)])
            h.root.update()
            self.assertIsNotNone(self.bubble_shows())
            h.root.after_idle(lambda: setattr(clock.time, 'return_value', expiry))
            self.wait(lambda: h.best_notice is None, 10, 'thông báo hết hạn')
        self.assertIsNone(self.bubble_shows())

    def test_long_notice_titles_fit(self):
        def scaling(value=None):
            root = tk.Tk()
            old = root.tk.call('tk', 'scaling', *([] if value is None else [value]))
            root.destroy()
            return old
        self.addCleanup(scaling, scaling())
        titles = {'vi': 'Tạm dừng tự làm mới cửa hàng vì game vừa đổi giao diện mới.'.ljust(60, '!'), 'en': 'W' * 60}
        self.assertEqual({len(title) for title in titles.values()}, {60})
        real_tk = tk.Tk
        for percent in (100, 125, 150):
            def scaled():
                window = real_tk()
                window.tk.call('tk', 'scaling', percent / 100 * 96 / 72)
                return window
            with mock.patch.object(tk, 'Tk', scaled):
                h = self.open(tool='secret-shop', accepted=[], notices=[self.developer_notice(title=titles)])
            self.assertAlmostEqual(h.scale, percent / 100, delta=0.02)
            for code in titles:
                h.set_language(code)
                h.root.update()
                self.assertEqual(self.bubble_shows()[1], titles[code])
                left, _, right, bottom = h.bubble.bbox(h.news)
                button = h.bubble.bbox(h.news_button_item)
                self.assertLessEqual(right, h.px(hub.BUBBLE[0] - 8), (percent, code))
                self.assertLess(bottom, button[1], (percent, code))
                self.assertLessEqual(button[3], h.bubble.winfo_height() - h.px(hub.BUBBLE_TAIL), (percent, code))
                rows = max(p.row.winfo_rooty() + p.row.winfo_height() for p in h.pages)
                self.assertLess(rows, h.bubble.winfo_rooty(), (percent, code))
                self.assertTrue(h.version_label.winfo_ismapped(), (percent, code))
                self.assertTrue(h.arky.winfo_ismapped(), (percent, code))
            h.close(force=True)
        self.h = None

    def test_warning_before_a_tool_that_clicks(self):
        h = self.open(tool='secret-shop', accepted=[])
        shown = lambda: (h.notice_text.cget('text'), h.again.cget('text'), bool(h.cancel.winfo_manager()))      # noqa: E731
        warning = lambda page: (hub.t('warning', name=page.name), 'I understand', True)                         # noqa: E731
        self.pump()
        self.assertEqual(shown(), warning(self.shop))
        h.set_language('vi')
        self.assertEqual(shown(), (hub.t('warning', name=self.shop.name), 'Tôi đã hiểu', True))
        self.assertIn('tự bấm trong game', shown()[0])
        h.set_language('en')
        self.assertEqual(shown(), warning(self.shop))
        h.cancel.invoke()
        self.assertIn('was not opened', shown()[0])
        self.assertEqual(shown()[1:], ('Start', False))
        h.again.invoke()
        self.assertEqual(shown(), warning(self.shop))
        self.assertIsNone(self.shop.proc)
        self.ready(self.draft)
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
        self.assertEqual(hub.load_settings(self.settings)['accepted'], ['auto-repeat-battle'])
        self.assertIn('idle-forge', hub.CLICKERS)
        h.select(self.forge)
        self.assertEqual(shown(), warning(self.forge))
        self.assertIsNone(self.forge.proc)
        h.select(self.repeat)
        self.wait(lambda: self.repeat.ready, what='mở sau khi đồng ý')
        self.fits(self.repeat)
        h.select(self.shop)
        self.assertEqual(shown(), warning(self.shop))
        self.close_all()

    def test_switching_theme_pin_and_compact(self):
        h = self.open(theme='dark', tool='secret-shop')
        self.ready(self.shop)
        self.fits(self.shop)
        self.assertEqual(self.ask(self.shop, 'out = a.theme_var.get()'), 'dark')
        self.assertEqual(self.shop.label.cget('text'), 'Not started')
        self.assertIsNone(self.draft.proc)
        self.assertFalse(self.can_resize())
        window = user32.GetParent(h.root.winfo_id())
        size = [h.root.winfo_width(), h.root.winfo_height()]
        self.assertEqual(size, [h.px(n) for n in hub_link.WINDOW_SIZE])

        self.ready(self.draft)
        self.fits(self.draft)
        self.assertEqual([h.root.winfo_width(), h.root.winfo_height()], size)
        self.assertFalse(self.can_resize())
        self.assertTrue(self.dark_bar())
        self.assertEqual(h.root.attributes('-topmost'), 1)
        self.assertFalse(self.shop.frame.winfo_ismapped())

        self.ask(self.draft, 'a.toggle_theme()')
        self.wait(lambda: h.cfg['theme'] == 'light', what='cửa sổ chung đổi màu')
        self.assertFalse(self.dark_bar())
        for p in h.pages:
            self.assertEqual(p.image.cget('image'), str(p.icons['light']))
            self.assertNotEqual(str(p.icons['light']), str(p.icons['dark']))
        self.wait(lambda: self.ask(self.shop, 'out = a.theme_var.get()') == 'light', what='Secret Shop đổi màu')

        self.ask(self.draft, 'a.set_language("vi")')
        self.wait(lambda: h.cfg['language'] == 'vi', what='cửa sổ chung đổi ngôn ngữ')
        self.wait(lambda: self.shop.label.cget('text') == 'Chưa chạy', what='Secret Shop đổi ngôn ngữ')
        self.assertEqual(self.ask(self.draft, 'out = a.tabs.tab(a.tab_heroes, "text")'), 'Tướng của tôi')
        h.set_language('en')
        self.wait(lambda: self.shop.label.cget('text') == 'Not started', what='Secret Shop đổi lại tiếng Anh')
        self.wait(lambda: self.ask(self.draft, 'out = a.tabs.tab(a.tab_heroes, "text")') == 'My heroes', what='Draft Helper đổi lại')
        self.assertEqual(self.ask(self.shop, 'out = a.lang_box.master.winfo_manager()'), '')
        self.assertEqual(self.ask(self.draft, 'out = a.lang_box.winfo_manager()'), '')
        for page, bar in ((self.shop, 'bar'), (self.draft, 'icons')):
            self.assertEqual(self.ask(page, f'import support; got = []; support.webbrowser.open = got.append; '
                                            f'a.{bar}.buttons["github"].invoke(); out = got'), ['https://github.com/maiduchung2004/arkysuite'])
        menu = self.ask(self.shop, 'import support; menus = []; tk.Menu.tk_popup = lambda m, x, y: menus.append(m); '
                                   'support.QR_FILE = "missing.png"; a.bar.buttons["sponsor"].invoke(); m = menus[0]; '
                                   'out = [(m.entrycget(i, "label"), m.entrycget(i, "state")) for i in (0, 1, 2, 3)]; '
                                   'got = []; support.webbrowser.open = got.append; m.invoke(2); m.invoke(3); out.append(got)')
        self.assertEqual(menu, [['Bank transfer QR (Vietnam) (coming soon)', 'disabled'],
                                ['Contributor leaderboard', 'normal'],
                                ['Ko-fi / PayPal', 'normal'], ['GitHub Sponsors', 'normal'],
                                ['https://ko-fi.com/arkysuite', 'https://github.com/sponsors/maiduchung2004']])

        self.ask(self.draft, 'a.toggle_compact()')
        self.wait(lambda: not h.menu.winfo_ismapped(), what='ẩn danh sách')
        self.fits(self.draft)
        self.ask(self.draft, 'a.toggle_compact()')
        self.wait(lambda: h.menu.winfo_ismapped(), what='hiện danh sách')
        self.fits(self.draft)
        self.ask(self.draft, 'a.toggle_topmost()')
        self.wait(lambda: h.root.attributes('-topmost') == 0, what='bỏ ghim')

        x, y, owner = self.ask(self.draft, 'a.show_hero(next(iter(a.names))); w = a.hero_win; w.update(); import ctypes; u = ctypes.windll.user32; '
                                           'out = [w.winfo_x(), w.winfo_y(), u.GetWindow(u.GetParent(w.winfo_id()), 4)]')
        self.assertEqual(owner, user32.GetParent(h.root.winfo_id()))
        self.assertTrue(x >= h.root.winfo_x() + h.root.winfo_width() or x < h.root.winfo_x() or x >= h.root.winfo_rootx(), x)
        self.ask(self.draft, 'a.hero_win.destroy()')

        self.h.select(self.shop)
        h.root.update()
        self.fits(self.shop)
        self.assertEqual([h.root.winfo_width(), h.root.winfo_height()], size)
        self.assertFalse(self.can_resize())
        self.assertEqual(user32.GetParent(h.root.winfo_id()), window)
        print(f'\n  cửa sổ chung khựng lâu nhất: {self.slowest:.2f} giây')
        self.close_all()

    def test_sync_sound_and_pin_between_tools(self):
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
        with open(os.path.join(self.tmp, 'repeat_settings.json'), 'w', encoding='utf-8') as f:
            json.dump({'sound': False, 'pin_game': True}, f)
        h = self.open(tool='auto-repeat-battle')
        self.assertEqual([h.cfg['sound'], h.cfg['pin_game'], h.cfg['topmost']], [None, None, None])
        self.ready(self.repeat)
        self.assertEqual(self.ask(self.repeat, self.ENV_KEYS), [None, None, None])
        self.assertEqual(self.ask(self.repeat, 'out = [a.cfg.sound, a.cfg.pin_game]'), [False, True])
        self.wait(lambda: h.cfg['sound'] is False and h.cfg['pin_game'] is True, what='hub lấy sound / pin_game của ARB')
        self.assertIsNone(h.cfg['topmost'])
        saved = hub.load_settings(self.settings)
        self.assertEqual([saved['sound'], saved['pin_game'], saved['topmost']], [False, True, None])

        self.ready(self.gear)
        self.assertIsNone(self.ask(self.gear, self.ENV_KEYS)[2])
        self.assertFalse(self.ask(self.gear, "out = a.cfg['topmost']"))
        self.wait(lambda: h.cfg['topmost'] is False, what='hub lấy topmost của Gear Check')
        self.assertFalse(hub.load_settings(self.settings)['topmost'])

        self.ready(self.shop)
        self.assertEqual(self.ask(self.shop, self.ENV_KEYS), ['0', '1', '0'])
        self.assertEqual(self.ask(self.shop, 'out = [a.sound_var.get(), a.pin_var.get()]'), [False, True])
        self.ready(self.draft)
        self.assertEqual(self.ask(self.draft, "out = [a.cfg['sound'], a.cfg['topmost']]"), [False, False])

        self.ask(self.draft, 'a.toggle_sound()')
        self.wait(lambda: h.cfg['sound'] is True, what='hub bật sound')
        self.wait(lambda: self.ask(self.repeat, 'out = a.cfg.sound'), what='ARB bật sound')
        self.wait(lambda: self.ask(self.shop, 'out = a.sound_var.get()'), what='Secret Shop bật sound')
        self.wait(lambda: self.ask(self.gear, 'out = a.hub.sound'), what='Gear Check nhận sound')
        self.ask(self.shop, 'a.apply_pin = lambda: None; a.toggle_pin()')
        self.wait(lambda: h.cfg['pin_game'] is False, what='hub tắt pin_game')
        self.wait(lambda: not self.ask(self.repeat, 'out = a.cfg.pin_game'), what='ARB tắt pin_game')
        self.ask(self.gear, 'a.toggle_topmost()')
        self.wait(lambda: h.cfg['topmost'] is True, what='hub bật topmost')
        self.wait(lambda: self.ask(self.draft, "out = a.cfg['topmost']"), what='Draft Helper bật topmost')
        self.pump()
        for page in (self.draft, self.gear):
            self.assertIs(self.ask(page, 'out = a.hub.pin_game'), True, page.key)
        for page in (self.shop, self.repeat):
            self.assertIs(self.ask(page, 'out = a.hub.topmost'), None if page is self.repeat else False, page.key)
        saved = hub.load_settings(self.settings)
        self.assertEqual([saved['sound'], saved['pin_game'], saved['topmost']], [True, False, True])
        self.close_all()

    def test_saved_hub_toggles_go_to_new_tools(self):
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
        self.assertEqual(size, [self.shop.frame.winfo_width(), self.shop.frame.winfo_height()])
        self.assertEqual(size, [h.px(n) for n in hub_link.TOOL_SIZE])
        self.assertGreater(size[0], self.ask(self.shop, 'out = a.root.winfo_reqwidth()'))
        w, least = h.root.minsize()[0], self.shop.state['minsize'][0]
        self.assertEqual(w, least + h.menu.winfo_width())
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
        h.root.update()
        self.assertTrue(h.arky.winfo_ismapped())
        rows = max(p.row.winfo_rooty() + p.row.winfo_height() for p in h.pages)
        self.assertGreater(h.arky.winfo_rooty(), rows)
        self.assertLessEqual(h.arky.winfo_reqwidth(), h.menu.winfo_reqwidth())
        height = h.root.winfo_height()
        h.root.geometry(f'{h.root.winfo_width()}x{rows - h.root.winfo_rooty() + h.px(60)}')
        h.root.update()
        self.assertFalse(h.arky.winfo_ismapped())
        h.root.geometry(f'{h.root.winfo_width()}x{height}')
        h.root.update()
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
        self.fits(self.shop)
        self.assertEqual(self.shop.label.cget('text'), 'Running')
        start = time.time()
        self.close_all()
        self.assertGreater(time.time() - start, 1)

    def test_repeat_battle(self):
        h = self.open(tool='auto-repeat-battle', theme='dark')
        self.ready(self.repeat)
        self.fits(self.repeat)
        self.assertEqual(self.ask(self.repeat, 'out = a.cfg.theme'), 'dark')
        self.assertEqual(self.ask(self.repeat, 'out = a.lang_box.master.winfo_manager()'), '')
        self.ask(self.repeat, 'a.find_window = a.ensure_game_size = lambda: True; a.cfg.pin_game = False; a.start()')
        self.wait(lambda: h.root.state() == 'withdrawn', what='cửa sổ chung ẩn khi có thanh nhỏ')
        self.ask(self.repeat, 'a.hide_tracker()')
        self.wait(lambda: h.root.state() == 'normal' and self.repeat.frame.winfo_ismapped(), what='cửa sổ chung hiện lại')
        self.assertEqual(self.repeat.state['status'], ['ok', 'Running'])
        self.ready(self.shop)
        self.wait(lambda: self.ask(self.shop, 'out = a.hub.blocked') == self.repeat.name, what='khóa Secret Shop')
        start = ('a.window.alive = lambda: False; a.find_window = a.check_admin = a.ensure_game_size = lambda: True; a.window.count = 1; a.pin_var.set(False); '
                 'a.tracker_var.set(False); said = []; app.messagebox.showerror = lambda t, m, **k: said.append(m); a.start(); out = [bool(a.bot), said]')
        running, said = self.ask(self.shop, start)
        self.assertFalse(running)
        self.assertIn('Auto Repeat Battle is running', said[0])
        self.assertFalse(self.ask(self.shop, 'a.scan(); out = a.scanning'))
        # The Hub's message can come after the check of the tool, and a tool opened alone gets none.
        running, said = self.ask(self.shop, 'a.hub.blocked = None; ' + start)
        self.assertFalse(running)
        self.assertIn('Another Arkysuite tool is running', said[0])
        self.assertFalse(self.ask(self.shop, 'a.hub.blocked = None; a.scan(); out = a.scanning'))
        self.ask(self.shop, f'a.hub.blocked = {self.repeat.name!r}')
        self.ask(self.repeat, 'a.stop()')
        self.wait(lambda: self.repeat.state['busy'] is False, what='dừng')
        self.wait(lambda: self.ask(self.shop, 'out = a.hub.blocked') is None, what='mở khóa Secret Shop')
        self.assertEqual(self.ask(self.shop, start), [True, []])
        self.wait(lambda: self.ask(self.repeat, 'out = a.hub.blocked') == self.shop.name, what='khóa Auto Repeat Battle')
        running, said = self.ask(self.repeat, 'said = []; app.messagebox.showerror = lambda t, m, **k: said.append(m); a.start(); out = [a.state, said]')
        self.assertNotEqual(running, 'running')
        self.assertIn('Secret Shop is running', said[0])
        running, said = self.ask(self.repeat, 'said = []; app.messagebox.showerror = lambda t, m, **k: said.append(m); a.hub.blocked = None; a.start(); out = [a.state, said]')
        self.assertNotEqual(running, 'running')
        self.assertIn('Another Arkysuite tool is running', said[0])
        self.ask(self.repeat, f'a.hub.blocked = {self.shop.name!r}')
        self.shop.proc.kill()
        self.wait(lambda: self.shop.proc is None, what='Secret Shop chết')
        self.wait(lambda: self.ask(self.repeat, 'out = a.hub.blocked') is None, what='mở khóa Auto Repeat Battle')
        self.assertEqual(self.ask(self.repeat, 'a.cfg.tracker = False; a.start(); out = a.state'), 'running')
        self.ready(self.draft)
        self.ask(self.repeat, 'app.messagebox.askyesno = lambda *a, **k: False')
        h.close()
        self.wait(lambda: not h.closing, what='người dùng chọn không đóng')
        self.assertIs(h.page, self.repeat)
        self.ask(self.repeat, 'app.messagebox.askyesno = lambda *a, **k: True')
        self.close_all()

    def test_gear_check(self):
        h = self.open(tool='gear-check', accepted=[])
        self.ready(self.gear)
        self.fits(self.gear)
        self.assertEqual(self.ask(self.gear, 'out = a.lang_box.master.winfo_manager()'), '')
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
        self.assertEqual(self.ask(self.forge, 'out = a.lang_box.master.winfo_manager()'), '')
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

    def test_auto_labyrinth_is_marked_in_development(self):
        h = self.open(tool='secret-shop', accepted=[])
        for lang, words, other in (('en', 'Work in progress', 'Not open'), ('vi', 'Đang phát triển', 'Chưa mở')):
            h.set_language(lang)
            self.assertEqual((self.laby.label['text'], str(self.laby.label['fg'])), (words, h.colors['warn']))
            self.assertEqual((self.gear.label['text'], str(self.gear.label['fg'])), (other, h.colors['muted']))
        h.tool_said(self.laby, {'status': ['ok', 'Running']})
        self.assertEqual((self.laby.label['text'], str(self.laby.label['fg'])), ('Running', h.colors['ok']))
        self.close_all()

    def test_auto_arena_is_registered_as_a_clicker(self):
        tool = next(item for item in hub.TOOLS if item[0] == 'auto-arena')
        self.assertEqual(tool[1], 'Auto Arena')
        self.assertIn(tool[0], hub.CLICKERS)
        self.assertNotIn(tool[0], hub.IN_DEVELOPMENT)

    def test_two_tools_pin_the_game(self):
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
        self.assertRegex(read_text(os.path.join(hub.LOGS, 'hub.log')), r'secret-shop ended: exit code 0x\w+, ready=True, busy=True')
        self.assertTrue(h.again.winfo_manager())
        h.again.invoke()
        self.wait(lambda: self.shop.ready, what='mở lại')
        self.fits(self.shop)
        self.close_all()

    def test_already_open_and_keep_open(self):
        h = self.open(tool='draft-helper')
        with mock.patch.object(TestPage, 'command', lambda page: ['-c', 'pass']):
            h.open(self.shop)
            self.wait(lambda: self.shop.proc is None, what='thoát')
        self.h.select(self.shop)
        self.assertIn('already open', h.notice_text.cget('text'))
        self.ready(self.draft)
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
        """PrintWindow capture once stalled a tool's timers for tens of seconds (see hub_link.keep_awake)."""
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

    def test_rapid_theme_toggle_does_not_ping_pong(self):
        h = self.open(theme='dark', tool='secret-shop')
        self.ready(self.shop)
        self.ready(self.draft)
        h.tool_said(self.shop, {'theme': 'light'})
        self.assertEqual(h.cfg['theme'], 'dark')
        for _ in range(5):
            h.tool_said(self.draft, {'theme_toggle': True})
        self.assertEqual(h.cfg['theme'], 'light')
        h.tool_said(self.draft, {'theme_done': 1})
        self.wait(lambda: self.ask(self.draft, 'out = a.cfg["theme"]') == 'light', what='Draft Helper theo màu mới')
        self.wait(lambda: self.ask(self.shop, 'out = a.theme_var.get()') == 'light', what='Secret Shop theo màu mới')
        time.sleep(0.25)
        h.poll()
        self.assertEqual(h.cfg['theme'], 'light')
        self.assertEqual(self.ask(self.draft, 'out = a.cfg["theme"]'), 'light')
        self.assertEqual(self.ask(self.shop, 'out = a.theme_var.get()'), 'light')
        self.close_all()

    def test_hub_relaunch_as_admin(self):
        h = self.open(theme='dark', tool='secret-shop')
        closed, errors = [], []
        h.close = lambda force=False: closed.append(force)
        real_err = hub.messagebox.showerror
        hub.messagebox.showerror = lambda *a, **kw: errors.append(a[1] if len(a) > 1 else '')
        try:
            self.assertFalse(h.relaunch_as_admin(launcher=lambda: False))
            self.assertEqual(closed, [])
            self.assertEqual(len(errors), 1)
            self.assertTrue(h.relaunch_as_admin(launcher=lambda: True))
            self.assertEqual(closed, [True])
        finally:
            hub.messagebox.showerror = real_err
        h.root.destroy()

    def test_embedded_root_theme_ack_suppresses_echo(self):
        sent = []
        fake = object.__new__(hub_link.EmbeddedRoot)
        fake._inbox = hub_link.queue.Queue()
        fake._sent = {}
        fake.after = lambda *_a, **_kw: None
        fake.update_idletasks = lambda: None
        fake._send = sent.append
        seen = []

        def on_theme(th):
            seen.append(th)
            fake.report(theme=th)

        fake.on_theme = on_theme
        fake._inbox.put({'theme': 'light', 'theme_ack': 7})
        fake._poll()
        self.assertEqual(seen, ['light'])
        self.assertEqual(fake._sent.get('theme'), 'light')
        self.assertEqual(sent, [{'theme_done': 7}])

    def test_idle_eviction_closes_oldest_background_tool_and_keeps_busy(self):
        h = self.open(max_warm=2, idle_evict=180, tool='secret-shop')
        self.ready(self.shop)
        self.shop.last_used = 10.0
        h.select(self.repeat)
        self.ready(self.repeat)
        self.repeat.last_used = 20.0
        h.select(self.draft)
        self.ready(self.draft)
        self.wait(lambda: self.shop.proc is None, what='Secret Shop tự đóng khi quá MAX_WARM_TOOLS')
        self.assertEqual(self.shop.note, 'not_open')
        self.assertIsNotNone(self.repeat.proc)
        self.assertIsNotNone(self.draft.proc)
        # Busy background tool must never be evicted
        self.repeat.state['busy'] = True
        self.repeat.last_used = 1.0
        h.select(self.gear)
        self.ready(self.gear)
        h._trim_idle_tools()
        self.assertIsNotNone(self.repeat.proc)
        self.wait(lambda: self.draft.proc is None, what='Draft Helper bị đóng thay vì tool đang busy')
        self.repeat.state['busy'] = False
        self.close_all()

    def test_idle_eviction_timeout_closes_stale_background_tool(self):
        h = self.open(max_warm=2, idle_evict=180, tool='secret-shop')
        self.ready(self.shop)
        h.select(self.draft)
        self.ready(self.draft)
        self.shop.last_used = 100.0
        self.draft.last_used = 100.0
        h._trim_idle_tools(now=279.0)
        self.assertIsNotNone(self.shop.proc)
        h._trim_idle_tools(now=281.0)
        self.wait(lambda: self.shop.proc is None, what='Secret Shop tự đóng sau thời gian nghỉ')
        self.assertEqual(self.shop.note, 'not_open')
        self.assertIsNotNone(self.draft.proc)
        self.close_all()

    def test_hub_killed(self):
        kernel32 = ctypes.windll.kernel32
        with open(self.settings, 'w', encoding='utf-8') as f:
            json.dump({'accepted': hub.CLICKERS}, f)
        for key, busy in (('secret-shop', 'a.ready_window = a.check_admin = a.ensure_game_size = lambda: True; a.pin_var.set(False); a.tracker_var.set(True); a.start()'),
                          ('auto-repeat-battle', 'a.find_window = a.ensure_game_size = lambda: True; a.cfg.pin_game = False; a.start()'),
                          ('draft-helper', ''),
                          *([('idle-forge', 'a.find_window = a.ensure_game_size = lambda: True; a.cfg.pin_game = False; a.start()')]
                            if FORGE_READY else []),
                          *([('auto-labyrinth', 'a.hub.blocked = None; a.ready_window = lambda: True; '
                                                'a.window.client_size = lambda: (1280, 720); a.cfg.pin_game = False; a.start()')]
                            if LABY_READY else [])):
            with open(os.path.join(self.tmp, key + '.cmd'), 'w', encoding='utf-8') as f:
                f.write(busy)
            host = subprocess.Popen([sys.executable, os.path.join(HERE, 'host.py'), self.settings, key], stdout=subprocess.PIPE, text=True)
            with host:
                pid = int(host.stdout.readline())
                handle = kernel32.OpenProcess(0x100001, False, pid)
                out, end = os.path.join(self.tmp, key + '.out'), time.time() + 20
                while not os.path.exists(out) and time.time() < end:
                    time.sleep(0.05)
                host.kill()
            stopped = kernel32.WaitForSingleObject(handle, 10000) == 0
            if not stopped:
                kernel32.TerminateProcess(handle, 1)
            kernel32.CloseHandle(handle)
            self.assertTrue(os.path.exists(out) and stopped, f'{key}: dừng = {stopped}')

    def reports(self):
        """Report setup for tests: no browser, clipboard or Explorer; the report window is almost transparent,
        the menu is kept but not shown, report files go to a temp folder. Returns the record of calls."""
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
        """Clicks the version number (menu under Arky). Returns [(item type, label)] and the menu itself."""
        self.h.version_menu(types.SimpleNamespace(x_root=0, y_root=0))
        m = got.menus[-1]
        return [(m.type(i), '' if m.type(i) == 'separator' else m.entrycget(i, 'label')) for i in range(m.index('end') + 1)], m

    def crashing(self, word, code=3):
        path = os.path.join(self.tmp, f'crash_{word}.py')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f'import sys\nsys.stderr.write({word!r} + "\\n")\n'
                    'sys.stderr.write("Traceback (most recent call last):\\n  File \\"x.py\\", line 1, in <module>\\nValueError: boom\\n")\n'
                    f'sys.exit({code})\n')
        return mock.patch.object(TestPage, 'command', lambda page: [path])

    def test_report_and_feedback_in_the_menu(self):
        got = self.reports()
        h = self.open(tool='secret-shop', accepted=[], latest='v99.0.0')
        os.makedirs(hub.LOGS, exist_ok=True)
        for name in ('secret-shop.log', 'secret-shop.prev.log', 'hub.log', 'draft-helper.log'):
            with open(os.path.join(hub.LOGS, name), 'w', encoding='utf-8') as f:
                f.write(f'{name} line\n')
        for lang in ('en', 'vi'):
            h.set_language(lang)
            items, menu = self.menu(got)
            sizes = menu.nametowidget(menu.entrycget(0, 'menu'))
            self.assertEqual([sizes.entrycget(i, 'label') for i in (0, 2, 3)],
                             [{'en': 'Follow Windows', 'vi': 'Theo Windows'}[lang], '960 × 540', '1280 × 720'])
            self.assertEqual([kind for kind, _ in items], ['cascade', 'cascade', 'checkbutton', 'separator',
                                                           'checkbutton', 'command', 'separator', 'checkbutton', 'checkbutton'])
            self.assertEqual([label for _, label in items if label], [
                hub.t('menu_window_size'), hub.t('menu_language'), hub.t('menu_close_tray'), hub.t('menu_updates'),
                hub.t('menu_check'), hub.t('menu_usage_stats'), hub.t('menu_error_reports')])
            self.assertEqual(hub.t('menu_updates'), {'en': 'Show news', 'vi': 'Báo tin mới'}[lang])
            self.assertFalse({'Report a problem…', 'Send feedback…', 'Báo lỗi…', 'Góp ý…',
                              'Open the download page', 'Mở trang tải về'} & {label for _, label in items}, items)
            h.open_report('bug')
            rw = report.window('secret-shop').report
            self.assertEqual((rw.kind, rw.lang, rw.ctx['tool'], rw.ctx['key'], rw.c), ('bug', lang, 'Secret Shop', 'secret-shop',
                                                                                       hub.PALETTES['dark']))
            self.assertIn('old_version', rw.widgets)
            for line in ('Secret Shop: not open', 'Auto Repeat Battle: not open', 'Draft Helper: not open', 'Gear Check: not open',
                         "Artena's Idle Forge: not open"):
                self.assertIn('\n' + line, rw.details)
            self.assertNotIn('Last error', rw.details)
            self.assertEqual(rw.ctx['make_file'](), [('logs/' + n, os.path.join(hub.LOGS, n))
                                                     for n in ('secret-shop.log', 'secret-shop.prev.log', 'hub.log')])
            rw.github()
            self.wait(lambda: rw.file is not None and rw.file_job is None, what='file báo lỗi')
            self.assertEqual(os.path.dirname(rw.file), os.path.join(self.tmp, 'reports', 'github'))
            with zipfile.ZipFile(rw.file) as z:
                self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/hub.log', 'logs/secret-shop.log',
                                                        'logs/secret-shop.prev.log'])
            self.assertTrue(got.opened[-1].startswith(f'{report.ISSUE_URL}?template=bug.yml&title=%5BSecret%20Shop%5D%20'
                                                      f'&tool=Secret%20Shop&version={hub.VERSION}&env='), got.opened[-1])
            self.assertTrue(got.copied[-1].startswith(report.intro_line(rw.ctx) + '\n' + rw.details))
            self.assertIn('\nLast log lines:\nsecret-shop.log line', got.copied[-1])
            self.assertEqual(got.revealed[-1], rw.file)
            rw.close()
            h.open_report('idea')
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
        got = self.reports()
        with self.crashing('first'):
            h = self.open(tool='draft-helper', accepted=[])
            self.wait(lambda: self.draft.failed, what='Draft Helper dừng vì lỗi')
        self.pump(0.2)
        self.assertEqual(self.face(h), 'sad')
        panel = lambda: (h.notice_text.cget('text'), h.again.cget('text'), h.report_this.cget('text'),       # noqa: E731
                         h.again.winfo_manager(), h.report_this.winfo_manager())
        self.assertEqual(panel(), ('Draft Helper stopped because of an error.', 'Start', 'Report this problem', 'grid', 'grid'))
        self.assertNotIn(hub.LOGS, h.notice_text.cget('text'))
        self.assertEqual([(int(b.grid_info()['row']), int(b.grid_info()['column'])) for b in (h.again, h.report_this)], [(1, 0), (1, 1)])
        self.assertEqual(h.again.winfo_width(), h.report_this.winfo_width())
        self.assertEqual((str(h.report_this.cget('font')), button_fill(h.report_this)),
                         (str(h.cancel.cget('font')), button_fill(h.cancel)))
        h.set_language('vi')
        self.assertEqual(panel()[:3], ('Draft Helper đã dừng vì gặp lỗi.', 'Bắt đầu', 'Báo lỗi này'))
        h.set_language('en')
        h.report_this.invoke()
        rw = report.window('draft-helper').report
        self.assertEqual((rw.kind, rw.ctx['tool'], rw.ctx['key']), ('bug', 'Draft Helper', 'draft-helper'))
        self.assertIn('\nDraft Helper: stopped, exit code 3\n', rw.details)
        self.assertIn('\nLast error: ValueError: boom\n  File ', rw.details)
        self.assertNotIn('first', rw.details)
        rw.close()

        with self.crashing('second'):
            h.again.invoke()
            self.assertEqual((h.again.winfo_manager(), h.report_this.winfo_manager()), ('', ''))
            self.wait(lambda: self.draft.failed, what='Draft Helper dừng vì lỗi lần nữa')
        self.assertTrue(read_text(os.path.join(hub.LOGS, 'draft-helper.prev.log')).startswith('first\nTraceback'))
        self.assertTrue(read_text(os.path.join(hub.LOGS, 'draft-helper.log')).startswith('second\nTraceback'))

        with mock.patch.object(TestPage, 'command', lambda page: ['-c', 'pass']):
            h.again.invoke()
            self.wait(lambda: self.draft.proc is None, what='thoát')
        self.assertIn('already open', h.notice_text.cget('text'))
        self.assertEqual(self.face(h), 'idle')
        self.assertEqual((h.again.winfo_manager(), h.report_this.winfo_manager()), ('grid', ''))
        self.assertEqual(h.tool_error(self.draft), '')
        self.assertIn('\nDraft Helper: stopped, exit code 0\n', report.details_text(h.report_ctx(self.draft), 'en'))
        h.select(self.shop)
        self.assertIn('clicks inside the game', h.notice_text.cget('text'))
        self.assertEqual(h.report_this.winfo_manager(), '')
        self.assertEqual(got.browser, [])

    def test_tool_logs_are_utf8(self):
        """Tool logs must be UTF-8 (PYTHONIOENCODING, as in the .exe), not the Windows ANSI code page, or
        report.scrub cannot mask a user folder with Vietnamese letters and the name leaks."""
        home = 'C:\\Users\\Nguyễn Hoàng'
        path = os.path.join(self.tmp, 'crash_utf8.py')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f'import sys\nsys.stderr.write("PermissionError: " + {home + chr(92) + "AppData"!r} + "\\n")\nsys.exit(3)\n')
        envs, real = [], subprocess.Popen
        with mock.patch.dict(os.environ), mock.patch.object(TestPage, 'command', lambda page: [path]), \
                mock.patch.object(hub.subprocess, 'Popen', lambda *a, **k: envs.append(k['env']) or real(*a, **k)):
            for name in ('PYTHONUTF8', 'PYTHONIOENCODING'):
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
        """Older logs in the Windows ANSI code page ('mbcs') are still read. A UTF-8 log cut inside a
        multi-byte character (only the last `size` bytes are read) is still UTF-8: drop the cut first line."""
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
        self.assertEqual(hub.log_tail(path, size=len(data) - 1), 'Nguyễn Hoàng')

    def test_errors_of_the_hub_itself(self):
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
            self.shop.state['busy'] = True
            with mock.patch('sys.stderr', io.StringIO()) as err:
                h.root.after(0, lambda: 1 / 0)
                h.root.update()
            self.assertIn('ZeroDivisionError: division by zero', err.getvalue())
            self.assertIn('Traceback (most recent call last):', read_text(log))
            self.assertIn('ZeroDivisionError: division by zero', read_text(log))
            self.assertEqual(prompts, [])
            self.shop.state['busy'], self.answer = False, True
            with mock.patch('sys.stderr', io.StringIO()):
                h.root.after(0, lambda: {}['missing'])
                h.root.update()
            self.assertEqual(prompts, [('Arkysuite', report.text('ask_error', 'en', error="KeyError: 'missing'"),
                                        "KeyError: 'missing'")])
            win = report.window('hub')
            rw = win.report
            self.assertEqual((rw.kind, rw.lang, rw.ctx['tool'], rw.ctx['key']), ('bug', 'en', 'Arkysuite', 'hub'))
            self.assertIn('\nLast error: Traceback (most recent call last):\n', rw.details)
            self.assertIn("KeyError: 'missing'", rw.details)
            self.assertIn('\nSecret Shop: not open', rw.details)
            self.assertEqual([arc for arc, _ in rw.ctx['make_file']()], ['logs/hub.log'])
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
            with mock.patch('sys.stderr', io.StringIO()) as err:
                h.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
            self.assertIn('KeyboardInterrupt', err.getvalue())
        self.assertNotIn('KeyboardInterrupt', read_text(log))
        self.assertEqual(got.browser, [])

    def test_hub_log_keeps_the_newest_half(self):
        os.makedirs(hub.LOGS)
        log = os.path.join(hub.LOGS, 'hub.log')
        with open(log, 'w', encoding='utf-8', newline='\n') as f:
            f.writelines(f'old line {i:05d}\n' for i in range(15000))
        hub.log_error('Traceback (most recent call last):\nValueError: new')
        size, text = os.path.getsize(log), read_text(log)
        self.assertTrue(hub.HUB_LOG_MAX // 2 - 16 <= size <= hub.HUB_LOG_MAX // 2, size)
        self.assertRegex(text, r'^old line \d{5}\n')
        self.assertNotIn('old line 00000', text)
        self.assertIn('old line 14999\n', text)
        self.assertTrue(text.endswith(f' Arkysuite {hub.VERSION}\nTraceback (most recent call last):\nValueError: new\n\n'), text[-200:])
        hub.log_error('KeyError: 2')
        self.assertTrue(read_text(log).startswith(text))
        self.assertTrue(read_text(log).endswith('\nKeyError: 2\n\n'))

    def test_main_logs_errors_and_sets_the_excepthook(self):
        made = []

        class Root:
            def mainloop(self):
                made.append('loop')

        class Built:
            restart = None

            def __init__(self, root):
                made.append(self)

            def excepthook(self, *exc):
                pass

        def broken(root):
            raise ValueError('cannot build the window')
        with mock.patch.object(hub, 'single_instance', return_value=1), mock.patch.object(hub.tk, 'Tk', Root), \
                mock.patch.object(sys, 'excepthook', sys.excepthook), mock.patch.object(threading, 'excepthook', threading.excepthook):
            with mock.patch.object(hub, 'Hub', Built):
                self.assertEqual(hub.main(), 0)
                self.assertEqual(sys.excepthook, made[0].excepthook)
                self.assertEqual(made[1:], ['loop'])
                with mock.patch.object(Built, 'restart', '960x540'), \
                        mock.patch.object(hub, 'open_again', lambda: made.append('again')):
                    hub.main()
                self.assertEqual(made[-2:], ['loop', 'again'])
            with mock.patch.object(hub, 'Hub', broken), self.assertRaises(ValueError):
                hub.main()
        self.assertIn('ValueError: cannot build the window', read_text(os.path.join(hub.LOGS, 'hub.log')))

    def test_select_sends_active_to_pages(self):
        h = self.open(tool='secret-shop', accepted=[])
        sent = []
        record = lambda page, **kw: 'active' in kw and sent.append((page.key, kw['active']))
        with mock.patch.object(TestPage, 'send', record):
            h.tool_said(self.shop, {'ready': True})
            h.tool_said(self.gear, {'ready': True})
            self.assertEqual(sent, [('secret-shop', True), ('gear-check', False)])
            sent.clear()
            with mock.patch.object(self.shop, 'proc', mock.Mock()), mock.patch.object(self.gear, 'proc', mock.Mock()), \
                    mock.patch.object(self.gear, 'frame', tk.Frame(h.content)):
                h.select(self.gear)
        self.assertEqual(sent, [('secret-shop', False), ('gear-check', True)])


class HotkeyTest(unittest.TestCase):
    KEY = 'ctrl+alt+shift+f23'

    def test_press(self):
        hits = []
        key = hotkey.Hotkey(self.KEY, lambda: hits.append(1))
        with self.assertRaises(OSError):
            hotkey.Hotkey(self.KEY, print)
        user32.PostThreadMessageW(key.thread_id, hotkey.WM_HOTKEY, 1, 0)
        end = time.time() + 2
        while not hits and time.time() < end:
            time.sleep(0.01)
        key.remove()
        self.assertEqual(hits, [1])
        hotkey.Hotkey(self.KEY, print).remove()

    def test_held_key(self):
        codes = {'f8': 0x77, 's': 0x53, 'ctrl': 0x11, 'alt': 0x12, 'win': 0x5B, 'end': 0x23, 'cancel': 0x03}
        for down, want in (((), None), (('f8',), 'f8'), (('ctrl',), None), (('ctrl', 'alt', 'end'), 'ctrl+alt+end'),
                           (('ctrl', 'cancel'), 'ctrl+pause'), (('win', 's'), None)):
            keyboard = types.SimpleNamespace(GetAsyncKeyState=lambda code: -32768 if code in [codes[d] for d in down] else 0)
            with self.subTest(down=down), mock.patch.object(hotkey, 'user32', keyboard):
                self.assertEqual(hotkey.held_key(), want)

    def test_missed_key_watch(self):
        root = tk.Tk()
        root.attributes('-alpha', 0.01)

        def watch(keys, front=True, stop_after=None):
            """keys: [(seconds, key held)] in order; returns the keys on_missed received within 0.6 s."""
            begin, missed = time.monotonic(), []

            def held():
                return [name for at, name in keys if time.monotonic() - begin >= at][-1]
            with mock.patch.object(hotkey, 'held_key', held), \
                    mock.patch.object(hotkey.MissedKeyWatch, 'in_front', lambda self: front):
                w = hotkey.MissedKeyWatch(root, missed.append)
                while time.monotonic() - begin < 0.6:
                    root.update()
                    if stop_after is not None and time.monotonic() - begin >= stop_after:
                        w.stop()
                    time.sleep(0.005)
                w.stop()
            return missed
        try:
            tap = [(0, None), (0.1, 'f8'), (0.2, None)]
            self.assertEqual(watch(tap), ['f8'])
            self.assertEqual(watch(tap, stop_after=0.15), [])
            self.assertEqual(watch(tap, front=False), [])
            self.assertEqual(watch([(0, 'space')]), [])
            self.assertEqual(watch([(0, 'space'), (0.1, None), (0.2, 'space')]), ['space'])
        finally:
            root.destroy()

    def test_watch_needs_the_visible_front_window(self):
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        tab = tk.Frame(root)
        tab.pack()
        button = tk.Button(tab)
        button.pack()
        root.update()
        window = user32.GetAncestor(root.winfo_id(), hotkey.GA_ROOT)
        front = lambda hwnd: mock.patch.object(hotkey, 'user32', types.SimpleNamespace(
            GetForegroundWindow=lambda: hwnd, GetAncestor=user32.GetAncestor, IsWindowVisible=user32.IsWindowVisible,
            GetAsyncKeyState=lambda code: 0))
        try:
            w = hotkey.MissedKeyWatch(button, print)
            w.stop()
            with front(window):
                self.assertTrue(w.in_front())
            with front(window + 1):
                self.assertFalse(w.in_front())
            tab.pack_forget()
            root.update()
            with front(window):
                self.assertFalse(w.in_front())
        finally:
            root.destroy()

    def test_names(self):
        self.assertEqual([hotkey.parse(n) for n in ('f8', 'ctrl+alt+s', 'shift+page up', 'ctrl+pause', 'alt+`')],
                         [(0, 0x77), (3, 0x53), (4, 0x21), (2, 3), (1, 0xC0)])
        for bad in ('', 'ctrl', 'f25', 'win+s', 'é'):
            with self.assertRaises(ValueError):
                hotkey.parse(bad)


class NumFmtTest(unittest.TestCase):
    def test_formats(self):
        from numfmt import number, percent, rate
        self.assertEqual([number(35382), number(5000), number(12.6)], ['35,382', '5,000', '13'])
        self.assertEqual([percent(0), percent(1), percent(0.73), percent(0.196)], ['0%', '100%', '73%', '20%'])
        self.assertEqual([percent(0.005), percent(0.004), percent(0.995), percent(0.0051)], ['<1%', '<1%', '>99%', '1%'])
        self.assertEqual([percent(0.0004, 1), percent(0.9996, 1), percent(0.735, 1)], ['<0.1%', '>99.9%', '73.5%'])
        self.assertEqual([rate(0.042), rate(0.0074), rate(0.48), rate(0.011)], ['4.2%', '0.74%', '48%', '1.1%'])

    def test_grouped_changes_only_whole_numbers(self):
        from numfmt import grouped
        self.assertEqual([grouped(s) for s in ('128456', '0', '', '2.5', '—', '184K')], ['128,456', '0', '', '2.5', '—', '184K'])

    def test_parse_number(self):
        from numfmt import parse_number
        good = {'': 0, ' ': 0, '1000': 1000, '1,000': 1000, '1.000': 1000, '1 000': 1000, '12,345,678': 12345678,
                '500k': 500_000, '1.5M': 1_500_000, '1,5M': 1_500_000, '1.234M': 1_234_000, '2 B': 2 * 10 ** 9, '25m': 25_000_000}
        self.assertEqual({s: parse_number(s) for s in good}, good)
        self.assertEqual([parse_number(s) for s in ('abc', '1.5', '1,00', '1.2345M', '-5', 'k')], [None] * 6)
        self.assertEqual([parse_number(s, units=False) for s in ('500k', '1,000', '')], [None, 1000, 0])


class SharedHelpersTest(unittest.TestCase):
    def test_lang(self):
        import lang
        strings = {'hi': {'en': 'Hello {name}', 'vi': 'Chào {name}'}, 'plain': {'en': 'a {b}', 'vi': 'à {b}'}}
        text = lang.Lang(strings, {'en': 'English', 'vi': 'Tiếng Việt'})
        self.assertEqual((text.get_language(), text.t('hi', name='An'), text.t('plain')), ('en', 'Hello An', 'a {b}'))
        text.set_language('vi')
        self.assertEqual((text.get_language(), text.t('hi', name='An')), ('vi', 'Chào An'))
        text.set_language('fr')
        self.assertEqual(text.get_language(), 'en')
        self.assertIn(lang.detect(), ('en', 'vi'))
        self.assertIs(hub.detect_language, lang.detect)

    def test_embedded_tool_keeps_hub_title(self):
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
            self.assertEqual(os.listdir(os.path.dirname(path)), ['cfg.json'])
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class DocsTest(unittest.TestCase):
    """No idioms in the READMEs (English and docs/README.vi.md) or the English UI text: non-native readers and
    machine translation misread them."""
    IDIOMS = ('coin toss', 'your call', 'pays off', 'plays out', 'chơi thử')
    ROOT = os.path.dirname(HERE)
    TOOLS = SHIPPED

    def english_strings(self, tool):
        """Loads the tool's i18n.py by path: every tool has a module named i18n."""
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
        """The Windows user folder may contain Vietnamese letters; cv2.imread returns None for such paths and
        every tool then fails at start."""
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
        import cv2
        import numpy as np
        assets = os.path.join(hub.HERE, 'assets')
        for tool in ('shop', 'repeat', 'draft', 'gear', 'forge', 'labyrinth', 'arena'):
            dark = cv2.imdecode(np.fromfile(os.path.join(assets, f'{tool}_28.png'), np.uint8), cv2.IMREAD_UNCHANGED)
            light = cv2.imdecode(np.fromfile(os.path.join(assets, f'{tool}_light_28.png'), np.uint8), cv2.IMREAD_UNCHANGED)
            self.assertEqual(dark.shape, (34, 34, 4))
            self.assertEqual(light.shape, (34, 34, 4))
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
        """Shadow metric: darkness of the 3 px ring outside the light part / perimeter, on a light background
        at size 48; each of the 7 icons stays within 0.85-1.15x of Auto Repeat Battle."""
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
        for tool in ('shop', 'draft', 'gear', 'forge', 'labyrinth', 'arena'):
            with self.subTest(tool=tool):
                self.assertGreaterEqual(shadow(tool), want * 0.85)
                self.assertLessEqual(shadow(tool), want * 1.15)

    def test_sidebar_hover_stable_across_child_widgets(self):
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

    def test_paddings_shrink_only_below_full_size(self):
        import ui_style
        for scale in (0.9989, 1, 1.0007, 1.5):
            self.assertEqual(ui_style.tight((7, 1, 7, 2), scale), (7, 1, 7, 2))
        self.assertEqual((ui_style.tight((8, 1), 0.5), ui_style.tight(10, 0.75)), ((4, 0), 7))

    def test_icon_file_is_chosen_from_the_exact_size(self):
        import ui_style
        skin = object.__new__(ui_style.Skin)
        skin.root = None
        for scale, size, want in ((1.50074, 24, 40), (1.7502, 16, 32), (1, 16, 16)):
            skin.scale, skin._item_icons = scale, {}
            with mock.patch.object(ui_style.tk, 'PhotoImage') as image:
                skin.item_icon('x', 'gold', size)
            self.assertEqual(os.path.basename(image.call_args.kwargs['file']), f'gold_{want}.png')

    def test_info_icon_is_mirror_symmetric(self):
        import numpy as np
        import ui_style
        im = ui_style.info_icon(14, '#615b84')
        u8 = np.clip(im, 0, 255).round().astype(np.uint8)
        self.assertTrue(np.array_equal(u8, u8[:, ::-1]))


class FlatMenuTest(unittest.TestCase):
    def test_tk_popup_above_and_cascade_hover_stable(self):
        import flat_menu
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        try:
            colors = dict(tearoff=0, bg='#1e1b4b', fg='#ffffff', activebackground='#2e2a5b', activeforeground='#ffffff')
            menu = flat_menu.FlatMenu(root, **colors)
            sub = flat_menu.FlatMenu(menu, **colors)
            sub.add_command(label='Child')
            menu.add_cascade(label='Parent', menu=sub)
            anchor_x, anchor_y = 120, 400
            # not the real mouse and foreground window: what the person at the PC does must not close the menu
            with mock.patch.object(flat_menu, 'work_area', return_value=(0, 0, 1920, 1080)), \
                    mock.patch.object(flat_menu, '_watch'):
                menu.tk_popup(anchor_x, anchor_y, above=True)
                pop = flat_menu._ACTIVE
                root.update()
                self.assertIsNotNone(pop)
                self.assertEqual(pop.winfo_y() + pop.winfo_height(), anchor_y)
                box = pop.winfo_children()[0]
                row = box.winfo_children()[0]
                widgets = [row, *row.winfo_children()]
                self.assertGreaterEqual(len(widgets), 3)
                subs = []
                for w in widgets:
                    w.event_generate('<Enter>')
                    root.update()
                    subs.append([c for c in pop.winfo_children() if isinstance(c, tk.Toplevel)])
                self.assertTrue(all(len(s) == 1 for s in subs))
                self.assertIs(subs[0][0], subs[1][0])
                self.assertIs(subs[0][0], subs[2][0])
        finally:
            flat_menu._close_active()
            root.destroy()


class FlatMenuCloseTest(unittest.TestCase):
    def setUp(self):
        import flat_menu
        self.flat_menu, self.down, self.other = flat_menu, False, None
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.addCleanup(flat_menu._close_active)
        self.root.attributes('-alpha', 0.01)
        self.root.geometry('300x200+100+100')
        self.root.update()
        real = flat_menu._window_state
        for name, fake in (('_buttons_down', lambda: self.down),
                           ('_window_state', lambda owner: (*real(owner)[:2], self.other))):
            patch = mock.patch.object(flat_menu, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.menu = flat_menu.FlatMenu(self.root, tearoff=0, bg='#1e1b4b', fg='#ffffff')
        self.menu.add_command(label='Item')
        self.menu.tk_popup(150, 150)
        self.pop = flat_menu._ACTIVE

    def run_for(self, ms=120):
        done = tk.BooleanVar(self.root)
        self.root.after(ms, done.set, True)
        self.root.wait_variable(done)

    def closed(self):
        self.run_for()
        return self.flat_menu._ACTIVE is None

    def test_stays_open_while_nothing_happens(self):
        self.assertFalse(self.closed())

    def test_click_outside_closes(self):
        self.down = True
        with mock.patch.object(self.pop, 'winfo_containing', return_value=None):
            self.assertTrue(self.closed())

    def test_click_inside_keeps_it(self):
        self.down = True
        with mock.patch.object(self.pop, 'winfo_containing', return_value=self.pop):
            self.assertFalse(self.closed())

    def test_hiding_the_window_closes(self):
        self.root.withdraw()
        self.assertTrue(self.closed())

    def test_moving_the_window_closes(self):
        self.root.geometry('300x200+180+140')
        self.assertTrue(self.closed())

    def test_another_program_in_front_closes(self):
        self.other = 12345
        self.assertTrue(self.closed())


class CustomDropdownTest(unittest.TestCase):
    def setUp(self):
        from tkinter import ttk
        import flat_menu
        import ui_style
        from theme import PALETTES
        self.flat_menu, self.ui_style, self.palettes = flat_menu, ui_style, PALETTES
        self.root = tk.Tk()
        self.root.geometry('320x200+100+100')
        self.addCleanup(self.root.destroy)
        self.addCleanup(flat_menu._close_active)
        self.box = ttk.Combobox(self.root, state='readonly', values=['Automatic', 'BlueStacks · emulator-5554'], width=26)
        self.box.current(0)
        self.box.pack(padx=12, pady=12)
        self.root.update()
        self.selected = []
        self.box.bind('<<ComboboxSelected>>', lambda _e: self.selected.append(self.box.current()))
        ui_style.color_dropdown(self.box, PALETTES['dark'])

    def test_popup_matches_box_width_and_selects_item(self):
        with mock.patch.object(self.flat_menu, '_watch'):
            self.ui_style._open_dropdown(self.box)
            pop = self.flat_menu._ACTIVE
            pop.update()
            self.assertIsNotNone(pop)
            self.assertTrue(pop.geometry().startswith(f'{self.box.winfo_width()}x'), pop.geometry())
            pop.focus_force()
            pop.event_generate('<Down>')
            pop.update()
            pop.event_generate('<Return>')
            self.root.update()
        self.assertEqual(self.box.current(), 1)
        self.assertEqual(self.selected, [1])
        self.assertIsNone(self.flat_menu._ACTIVE)

    def test_escape_closes_without_changing_value(self):
        with mock.patch.object(self.flat_menu, '_watch'):
            self.ui_style._open_dropdown(self.box)
            pop = self.flat_menu._ACTIVE
            pop.update()
            pop.focus_force()
            pop.event_generate('<Down>')
            pop.update()
            pop.event_generate('<Escape>')
            self.root.update()
        self.assertEqual(self.box.current(), 0)
        self.assertEqual(self.selected, [])
        self.assertIsNone(self.flat_menu._ACTIVE)

    def test_scrollable_list_adds_canvas_and_caps_height(self):
        self.box.configure(values=[f'Item {i}' for i in range(15)], height=6)
        self.box.current(0)
        with mock.patch.object(self.flat_menu, '_watch'):
            self.ui_style._open_dropdown(self.box)
            pop = self.flat_menu._ACTIVE
            pop.update_idletasks()
            frame = pop.winfo_children()[0]
            body = frame.winfo_children()[1]
            children = body.winfo_children()
            classes = [w.winfo_class() for w in children]
            self.assertEqual(classes.count('Canvas'), 2)
            sb = next(w for w in children if w.winfo_class() == 'Canvas' and int(w.cget('width') or 0) <= 12)
            self.assertEqual(sb.cget('bg'), self.palettes['dark']['panel'])
            self.assertLess(pop.winfo_reqheight(), 15 * 24)


class FrozenTest(unittest.TestCase):
    def test_only_known_scripts(self):
        with mock.patch.object(hub.runpy, '_run_module_code') as run:
            for bad in ('../x.py', 'secret-shop/tests/run_tests.py', 'C:/x.py'):
                self.assertEqual(hub.run_script(bad, []), 2)
            run.assert_not_called()
        for script in (s for s in hub.SCRIPTS if s.split('/')[0] in SHIPPED):
            self.assertTrue(os.path.exists(os.path.join(hub.HERE, script)), script)

    def test_precompiled_code(self):
        """The .exe runs tools from __pycache__ bytecode (packaging/Arkysuite.spec) when it matches the .py file, like
        runpy.run_path: __name__ '__main__', __file__ = the .py. A changed .py runs the new code."""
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
                        mock.patch.object(sys, 'stderr', sys.stderr), mock.patch.object(threading, 'excepthook', threading.excepthook):
                    self.assertEqual(hub.run_script('t/app.py', ['--a']), 0)
                with open(out, encoding='utf-8') as f:
                    return eval(f.read())
            Mode = py_compile.PycInvalidationMode
            path = os.path.join(tmp, 't/app.py')
            self.assertEqual(run('pyc', 'py', Mode.UNCHECKED_HASH), ('pyc', '__main__', path, [path, '--a']))
            self.assertEqual(run('pyc', 'py', Mode.CHECKED_HASH)[0], 'py')
            self.assertIs(sys.modules['__main__'], main)


def load_tests(loader, tests, pattern):
    import test_base_layout
    import test_error_reports
    import test_guards
    import test_notices
    import test_tap_right
    import test_numpy_threads
    import test_report
    import test_report_send
    import test_rounded
    import test_run_log
    import test_run_records
    import test_ask_sending
    import test_theme
    import test_ui_style
    import test_usage_stats
    tests.addTests(loader.loadTestsFromModule(test_report))
    tests.addTests(loader.loadTestsFromModule(test_report_send))
    tests.addTests(loader.loadTestsFromModule(test_run_records))
    tests.addTests(loader.loadTestsFromModule(test_run_log))
    tests.addTests(loader.loadTestsFromModule(test_guards))
    tests.addTests(loader.loadTestsFromModule(test_tap_right))
    tests.addTests(loader.loadTestsFromModule(test_theme))
    tests.addTests(loader.loadTestsFromModule(test_ui_style))
    tests.addTests(loader.loadTestsFromModule(test_base_layout))
    tests.addTests(loader.loadTestsFromModule(test_usage_stats))
    tests.addTests(loader.loadTestsFromModule(test_error_reports))
    tests.addTests(loader.loadTestsFromModule(test_notices))
    tests.addTests(loader.loadTestsFromModule(test_numpy_threads))
    tests.addTests(loader.loadTestsFromModule(test_ask_sending))
    tests.addTests(loader.loadTestsFromModule(test_rounded))
    return tests


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
