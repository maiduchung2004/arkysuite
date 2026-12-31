"""Never sends to the real network: fake sender, fake opener and temporary folders only."""
import ast
import builtins
import contextlib
import datetime
import email.message
import errno
import functools
import gc
import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
import types
import unittest
import urllib.error
import urllib.request
import urllib.response
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, 'shared')
for p in (ROOT, SHARED):
    if p not in sys.path:
        sys.path.insert(0, p)

import error_reports  # noqa: E402
import hub  # noqa: E402
import opt_in  # noqa: E402
from rounded import RoundButton  # noqa: E402

LIVE_URL = 'https://arkysuite-activity.maiduchung2004.workers.dev/v1/error'
FAKE_URL = 'https://example.invalid/v1/error'
USER_ROOT = 'C:/Users/Some Name/AppData/Local/Programs/Arkysuite/_internal'
NOON = 1797829200.0
DAY = 86400
CONSENT = {
    'en': ['Send errors automatically', 'Send errors automatically', 'Helps the developer fix the most common errors first.',
           '• Sent only when a tool hits a program error: error type, place in the code, tool name, platform, and app version.\n'
           '• Never sent: the error message, an install ID, your account, device name, screenshots, logs, or game actions.\n'
           '• Example: KeyError · shared/report.py:make_zip:120 · Secret Shop · PC · 1.9.0\n'
           '• You can turn this off at any time.', 'Cancel', 'Turn on'],
    'vi': ['Gửi lỗi tự động', 'Gửi lỗi tự động', 'Giúp tác giả biết lỗi nào nhiều người gặp để sửa trước.',
           '• Chỉ gửi khi tool gặp lỗi chương trình: loại lỗi, vị trí trong mã, tên tool, nền tảng và phiên bản.\n'
           '• Không gửi: nội dung lỗi, mã cài đặt, tài khoản, tên thiết bị, ảnh chụp, log hay thao tác game.\n'
           '• Ví dụ: KeyError · shared/report.py:make_zip:120 · Secret Shop · PC · 1.9.0\n'
           '• Bạn có thể tắt bất cứ lúc nào.', 'Huỷ', 'Bật'],
}


def error_at(filename, function='poll', line=1, error=None):
    source = '\n' * (line - 1) + f'def {function}(error): raise error\n'
    names = {}
    exec(compile(source, filename, 'exec'), names)
    try:
        names[function](error or KeyError('secret text'))
    except BaseException as e:
        return type(e), e, e.__traceback__


def widgets_in(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets_in(child)


class ErrorReportsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        for patch in (mock.patch.dict(os.environ, {'ARKYSUITE_USAGE_DIR': self.dir}),
                      mock.patch.object(sys, '_MEIPASS', USER_ROOT, create=True)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop('ARKYSUITE_NO_USAGE_SEND', None)
        error_reports.cancel_pending()
        self.addCleanup(error_reports.cancel_pending)
        self.sent, self.status = [], 204

    def send(self, url, record):
        self.sent.append(record)
        return self.status

    def capture(self, error, tool='secret-shop', now=NOON, **kw):
        with mock.patch.object(error_reports, '_in_background', error_reports._run_quietly):
            return error_reports.capture(tool, *error, now=now, endpoint=FAKE_URL, sender=self.send, **kw)

    def flush(self, now=NOON):
        error_reports.flush(now=now, endpoint=FAKE_URL, sender=self.send, background=False)

    def queue(self, now=NOON):
        return [item['record'] for item in error_reports.load_state(now=now).get('queue', [])]

    def on_disk(self):
        with open(error_reports.state_path(), encoding='utf-8') as f:
            return f.read()


class RecordTest(ErrorReportsCase):
    def record(self, error, tool='secret-shop'):
        return error_reports.describe(tool, *error)

    def test_install_path_with_a_user_name_never_leaves(self):
        for root in (USER_ROOT, USER_ROOT.replace('/', '\\'), USER_ROOT.lower()):
            record = self.record(error_at(root + '/secret-shop/app.py', line=42))
            self.assertEqual(record, {'tool': 'secret-shop', 'platform': 'pc', 'version': hub.VERSION, 'type': 'KeyError',
                                      'place': 'secret-shop/app.py:poll', 'line': 42})
        self.status = None
        error_reports.set_enabled(True)
        self.assertTrue(self.capture(error_at(USER_ROOT + '/secret-shop/app.py')))
        for private in ('Some Name', 'Users', 'secret text', 'AppData'):
            self.assertNotIn(private, self.on_disk())

    def test_places(self):
        outside = ('outside:unknown', 0)
        for filename, function, want in (
                (USER_ROOT + '/hub.py', 'main', ('hub.py:main', 1)),
                ('hub.py', 'main', ('hub.py:main', 1)),
                ('gear-check\\app.py', 'save', ('gear-check/app.py:save', 1)),
                (os.path.join(SHARED, 'report.py'), 'make_zip', ('shared/report.py:make_zip', 1)),
                (USER_ROOT + '/shared/report.py', 'được', ('shared/report.py:___c', 1)),
                (USER_ROOT + '/shared/report.py', 'f' * 90, ('shared/report.py:' + 'f' * 60, 1)),
                (USER_ROOT + '/shared/' + 'x' * 120 + '.py', 'f', outside),
                (USER_ROOT + '/shared/có dấu.py', 'f', outside),
                (USER_ROOT + '/secret-shop/.venv/Lib/site-packages/numpy/core.py', 'f', outside),
                (USER_ROOT + '/secret-shop/../../x/app.py', 'f', outside),
                (USER_ROOT + '/numpy/__init__.py', 'f', outside),
                (USER_ROOT + '-old/secret-shop/app.py', 'f', outside),
                ('C:/Users/Some Name/secret-shop/app.py', 'f', outside),
                ('../secret-shop/app.py', 'f', outside),
                ('json\\__init__.py', 'loads', outside), ('app.py', 'f', outside), ('<string>', 'f', outside)):
            with self.subTest(filename=filename, function=function):
                place = error_reports._place(error_at(filename, function)[2].tb_next)
                self.assertEqual(place, want)
                self.assertTrue(error_reports._is_place(place[0]))
        self.assertEqual(error_reports._place(None), outside)

    def test_function_names_python_makes_up_fit_the_pattern(self):
        for source, name in (('(lambda: 1 / 0)()', '<lambda>'), ('list(1 / 0 for _ in [1])', '<genexpr>'), ('1 / 0', '<module>')):
            try:
                exec(compile(source, USER_ROOT + '/idle-forge/app.py', 'exec'), {})
            except ZeroDivisionError as e:
                place, line = error_reports._place(e.__traceback__)
            self.assertEqual((place, line), (f'idle-forge/app.py:{name}', 1))
            self.assertTrue(error_reports.PLACE_RE.fullmatch(place))

    def test_innermost_app_frame_wins_over_libraries(self):
        def library():
            json.loads('{')
        names = {'library': library}
        exec(compile('def outer(): inner()\ndef inner(): library()\n', USER_ROOT + '/draft-helper/app.py', 'exec'), names)
        try:
            names['outer']()
        except ValueError as e:
            self.assertEqual(error_reports._place(e.__traceback__), ('draft-helper/app.py:inner', 2))

    def test_a_shared_helper_names_its_caller(self):
        def chain(*files):
            names, inner = {}, 'missing'
            for n, file in enumerate(reversed(files)):
                exec(compile(f'def f{n}(): {inner}()', f'{USER_ROOT}/{file}', 'exec'), names)
                inner = f'f{n}'
            try:
                names[inner]()
            except NameError as e:
                return error_reports._place(e.__traceback__)[0]
        self.assertEqual(chain('secret-shop/app.py', 'shared/report.py'), 'shared/report.py:f0<-f1')
        self.assertEqual(chain('idle-forge/app.py', 'shared/report.py', 'shared/report.py'), 'shared/report.py:f0<-f2')
        self.assertEqual(chain('shared/report.py'), 'shared/report.py:f0')
        self.assertEqual(chain('hub.py', 'idle-forge/app.py'), 'idle-forge/app.py:f0')
        self.assertTrue(error_reports.PLACE_RE.fullmatch('shared/report.py:<lambda><-<module>'))

    def test_type_names(self):
        for name, want in (('error', 'error'), ('Lỗi', 'L_i'), ('9x', 'Exception'), ('E' * 99, 'E' * 80)):
            record = self.record(error_at('hub.py', error=type(name, (Exception,), {})()))
            self.assertEqual(record['type'], want)
        try:
            try:
                raise KeyError('inner')
            except KeyError as e:
                raise RuntimeError('outer') from e
        except RuntimeError as e:
            self.assertEqual(self.record((type(e), e, e.__traceback__))['type'], 'RuntimeError')

    def test_expected_errors_are_not_reported(self):
        import http.client
        stops = [type(n, (Exception,), {}) for n in ('BotError', 'StopRequested', 'Finished', 'ShopTimeUp', 'StopEarly', 'AdbError')]
        for error in (SystemExit(1), KeyboardInterrupt(), ConnectionResetError(), TimeoutError(), PermissionError(),
                      urllib.error.URLError('offline'), http.client.HTTPException('http'),
                      http.client.RemoteDisconnected('closed'), OSError(errno.ENOSPC, 'disk full'), *(c() for c in stops),
                      type('WindowProblem', (stops[0],), {})()):
            self.assertIsNone(self.record(error_at('hub.py', error=error)), repr(error))
        for error in (FileNotFoundError(2, 'x'), OSError(errno.EINVAL, 'x'), RecursionError(), tk.TclError()):
            self.assertIsNotNone(self.record(error_at('hub.py', error=error)), repr(error))
        self.assertIsNone(self.record(error_at('hub.py'), tool='unknown'))


class QueueTest(ErrorReportsCase):
    def test_off_by_default_and_nothing_is_stored(self):
        self.assertFalse(error_reports.is_enabled())
        self.capture(error_at('hub.py'))
        self.capture(error_at('hub.py', 'other'), leaving=True)
        self.flush()
        self.assertEqual((self.sent, os.listdir(self.dir)), ([], []))

    def test_sent_at_once_and_removed(self):
        self.assertTrue(error_reports.set_enabled(True))
        self.capture(error_at('hub.py'))
        self.assertEqual([sorted(r) for r in self.sent], [['line', 'place', 'platform', 'tool', 'type', 'version']])
        self.assertEqual(self.queue(), [])

    def test_once_per_line_and_five_per_day(self):
        error_reports.set_enabled(True)
        for line in (1, 1, 2, 2):
            self.capture(error_at('hub.py', line=line))
        self.assertEqual([r['line'] for r in self.sent], [1, 2])
        error_reports.cancel_pending()
        self.capture(error_at('hub.py'), tool='hub')
        self.assertEqual(len(self.sent), 2)
        for n in range(8):
            self.capture(error_at('hub.py', f'f{n}'))
        self.assertEqual(len(self.sent), 5)
        self.capture(error_at('hub.py'), now=NOON + DAY)
        self.assertEqual(len(self.sent), 6)

    def test_answers(self):
        for status, kept in ((204, 0), (400, 0), (404, 0), (429, 1), (500, 1), (503, 1), (302, 1), (200, 1), (None, 1)):
            with self.subTest(status=status):
                error_reports.set_enabled(True)
                self.status = status
                self.capture(error_at('hub.py'))
                self.assertEqual(len(self.queue()), kept)

    def test_kept_for_the_next_start_then_dropped_after_seven_days(self):
        error_reports.set_enabled(True)
        self.status = None
        for day in range(7):
            self.capture(error_at('hub.py', f'f{day}'), now=NOON + day * DAY)
        self.assertEqual([r['place'] for r in self.queue(NOON + 6 * DAY)], [f'hub.py:f{d}' for d in range(2, 7)])
        self.sent, self.status = [], 503
        self.flush(NOON + 6 * DAY)
        self.assertEqual(len(self.sent), 1, 'stops at the first failure')
        self.sent, self.status = [], 204
        self.flush(NOON + 10.5 * DAY)
        self.assertEqual([r['place'] for r in self.sent], [f'hub.py:f{d}' for d in range(4, 7)])
        self.assertNotIn('hub.py:f2"', self.on_disk().split('"recorded"')[0])

    def test_expired_records_leave_the_disk_even_when_nothing_can_be_sent(self):
        error_reports.set_enabled(True)
        self.status = None
        self.capture(error_at('hub.py'))
        error_reports.flush(now=NOON + 8 * DAY, background=False)
        self.assertEqual(json.loads(self.on_disk())['queue'], [])

    def test_leaving_process_stores_without_sending(self):
        error_reports.set_enabled(True)
        self.assertTrue(self.capture(error_at('hub.py'), leaving=True))
        self.assertEqual((self.sent, len(self.queue())), ([], 1))
        self.flush()
        self.assertEqual((len(self.sent), self.queue()), (1, []))

    def test_turning_off_deletes_everything_and_stops_a_running_send(self):
        error_reports.set_enabled(True)
        for name in ('a', 'b'):
            self.capture(error_at('hub.py', name), leaving=True)

        def send_and_turn_off(_url, record):
            self.sent.append(record)
            self.assertTrue(error_reports.set_enabled(False))
            return 204
        error_reports.flush(now=NOON, endpoint=FAKE_URL, sender=send_and_turn_off, background=False)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(json.loads(self.on_disk()), {'enabled': False})

    def test_turned_off_by_another_process_during_a_send(self):
        error_reports.set_enabled(True)
        for name in ('a', 'b'):
            self.capture(error_at('hub.py', name), leaving=True)

        def send(_url, record):
            self.sent.append(record)
            with open(error_reports.state_path(), 'w', encoding='utf-8') as f:
                json.dump({'enabled': False}, f)
            return 204
        error_reports.flush(now=NOON, endpoint=FAKE_URL, sender=send, background=False)
        self.assertEqual((len(self.sent), json.loads(self.on_disk())), (1, {'enabled': False}))

    def test_two_senders_never_send_the_same_record(self):
        error_reports.set_enabled(True)
        for n in range(4):
            self.capture(error_at('hub.py', f'f{n}'), leaving=True)

        def slow(_url, record):
            time.sleep(0.02)
            self.sent.append(record['place'])
            return 204
        threads = [threading.Thread(target=error_reports.flush, kwargs={
            'now': NOON, 'endpoint': FAKE_URL, 'sender': slow, 'background': False}) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(self.sent), [f'hub.py:f{n}' for n in range(4)])

    def test_changed_file_cannot_smuggle_anything_out(self):
        error_reports.set_enabled(True)
        good = error_reports.describe('hub', *error_at('hub.py'))
        bad = [{**good, 'extra': 1}, {**good, 'place': 'C:/Users/x.py:f'}, {**good, 'place': 'hub.py:f\n'}, {**good, 'line': True},
               {**good, 'type': 'a b'}, {**good, 'version': 'x'}, {**good, 'tool': 'x'}, 'text']
        for record in bad:
            with open(error_reports.state_path(), 'w', encoding='utf-8') as f:
                json.dump({'enabled': True, 'queue': [{'at': NOON, 'record': record}]}, f)
            self.flush()
        self.assertEqual(self.sent, [])
        for text in ('', '[]', '{"enabled": 1}', '{"enabled": true, "queue": 3, "day": 4, "recorded": "x"}'):
            with open(error_reports.state_path(), 'w', encoding='utf-8') as f:
                f.write(text)
            self.flush()
            self.assertEqual(self.queue(), [])


class CallerTest(ErrorReportsCase):
    def test_calling_thread_does_no_disk_lock_or_network_work_and_repeats_are_free(self):
        error_reports.set_enabled(True)
        seen, done = [], threading.Event()

        def note(name, real=None):
            def call(*args, **kw):
                seen.append((name, threading.current_thread()))
                return real(*args, **kw) if real else None
            return call

        def send(_url, _record):
            seen.append(('send', threading.current_thread()))
            done.set()
            return 204
        error = error_at('hub.py')
        with mock.patch.object(error_reports, 'file_lock', note('lock', opt_in.file_lock)), \
                mock.patch.object(error_reports, 'load_json', note('read', opt_in.load_json)), \
                mock.patch.object(error_reports, 'save_json', note('write', opt_in.save_json)):
            start = time.perf_counter()
            answers = [error_reports.capture('hub', *error, now=NOON, endpoint=FAKE_URL, sender=send) for _ in range(200)]
            took = time.perf_counter() - start
            self.assertTrue(done.wait(5))
            deadline = time.time() + 5
            while self.queue() and time.time() < deadline:
                time.sleep(0.01)
        self.assertEqual(answers, [True] + [False] * 199)
        self.assertLess(took, 1)
        workers = {thread for name, thread in seen if name in ('lock', 'write', 'send')}
        self.assertEqual(len(workers), 1)
        self.assertNotIn(threading.current_thread(), workers)
        self.assertTrue(next(iter(workers)).daemon)

    def test_own_faults_are_swallowed(self):
        error_reports.set_enabled(True)
        broken = mock.Mock(side_effect=RuntimeError('broken'))
        for name in ('describe', '_in_background', 'day_vn', '_store'):
            error_reports.cancel_pending()
            with mock.patch.object(error_reports, name, broken):
                self.assertFalse(error_reports.capture('hub', *error_at('hub.py'), leaving=name == '_store'))
        with mock.patch.object(error_reports, '_in_background', broken):
            error_reports.flush()
        self.assertFalse(error_reports.capture('hub', None, None, None))
        self.assertGreaterEqual(broken.call_count, 5)

    def test_same_blocks_as_usage_statistics(self):
        self.assertEqual(error_reports.ENDPOINT, LIVE_URL)
        error_reports.set_enabled(True)
        self.capture(error_at('hub.py'), leaving=True)

        def urls(frozen, unittest_loaded=False, **env):
            got = []
            modules = {k: v for k, v in sys.modules.items() if k != 'unittest' or unittest_loaded}
            with mock.patch.object(sys, 'frozen', frozen, create=True), mock.patch.dict(os.environ, env), \
                    mock.patch.object(opt_in.sys, 'modules', modules):
                error_reports.flush(now=NOON, sender=lambda url, _r: got.append(url), background=False)
            return got
        self.assertEqual(urls(False), [])
        self.assertEqual(urls(True, unittest_loaded=True), [])
        self.assertEqual(urls(True, ARKYSUITE_NO_USAGE_SEND='1'), [])
        self.assertEqual(urls(False, ARKYSUITE_USAGE_URL='https://example.invalid/v1/activity'), [])
        self.assertEqual(urls(True, ARKYSUITE_USAGE_URL='https://example.invalid/v1/activity'), [LIVE_URL])
        self.assertEqual(urls(True), [LIVE_URL])

    def test_request_on_the_wire(self):
        seen = []

        class FakeHTTPS(urllib.request.HTTPSHandler):
            def https_open(self, req):
                seen.append((req.full_url, req.get_method(), dict(req.header_items()), json.loads(req.data), req.timeout))
                headers = email.message.Message()
                headers['Location'] = 'https://example.invalid/other'
                response = urllib.response.addinfourl(io.BytesIO(b''), headers, req.full_url, status)
                response.msg = 'fake'
                return response
        record = error_reports.describe('hub', *error_at('hub.py'))
        for status in (204, 302, 429, 503):
            opener = opt_in.build_opener(urllib.request.ProxyHandler({}), FakeHTTPS())
            self.assertEqual(opt_in.post_json(FAKE_URL, record, opener), status)
        self.assertEqual(len(seen), 4)
        url, method, headers, body, timeout = seen[0]
        self.assertEqual((url, method, body, timeout, headers['Content-type']), (FAKE_URL, 'POST', record, 5, 'application/json'))
        self.assertIsNone(opt_in.post_json('https://', record))

    def test_handler_wrapper_runs_first_and_keeps_its_result(self):
        order = []
        with mock.patch.object(error_reports, 'capture', lambda *a, **k: order.append(a[0])):
            @error_reports.captured_after('gear-check')
            def report_error(exc, val, tb, app=None):
                order.append(app)
                if app == 'bad':
                    raise OSError('log folder')
                return 'shown'
            self.assertEqual(report_error(*error_at('hub.py'), 'app'), 'shown')
            with self.assertRaises(OSError):
                report_error(*error_at('hub.py'), 'bad')
        self.assertEqual(order, ['app', 'gear-check', 'bad', 'gear-check'])

    def test_thread_hook_chains_to_the_previous_one(self):
        before = []
        error_reports.set_enabled(True)
        with mock.patch.object(threading, 'excepthook', lambda args: before.append((args.exc_type, len(self.queue(time.time()))))), \
                mock.patch.object(error_reports, '_in_background', error_reports._run_quietly):
            error_reports.watch_threads('hub')
            for target in (lambda: {}['x'], sys.exit):
                thread = threading.Thread(target=target)
                thread.start()
                thread.join(5)
        self.assertEqual(before, [(KeyError, 0), (SystemExit, 1)])
        self.assertEqual([(r['tool'], r['type']) for r in self.queue(time.time())], [('hub', 'KeyError')])


class HubTest(ErrorReportsCase):
    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(hub, 'DATA', self.dir), mock.patch.object(hub, 'LOGS', os.path.join(self.dir, 'logs')),
                      mock.patch.object(threading, 'excepthook', mock.Mock())):
            patch.start()
            self.addCleanup(patch.stop)

    def fake_hub(self, sent):
        # Tk must be freed by this thread: a later test's thread that collects it ends the whole run.
        self.addCleanup(gc.collect)
        fake = object.__new__(hub.Hub)
        fake.root = tk.Tk()
        fake.root.geometry('10x10-3000-3000')
        self.addCleanup(fake.root.destroy)
        fake.colors, fake.cfg = hub.PALETTES['dark'], {'language': 'en', 'theme': 'dark', 'window_size': 'windows'}
        fake.pages = [types.SimpleNamespace(send=lambda **m: sent.append(m), state={'busy': True}) for _ in range(2)]
        fake.errors_var = tk.BooleanVar(fake.root, False)
        return fake

    def test_switch(self):
        sent = []
        fake = self.fake_hub(sent)
        fake.errors_var.set(True)
        fake.toggle_error_reports(ask=lambda *_: False)
        self.assertEqual((fake.errors_var.get(), error_reports.is_enabled(), sent), (False, False, []))
        fake.errors_var.set(True)
        fake.toggle_error_reports(ask=lambda *_: True)
        self.assertEqual((fake.errors_var.get(), error_reports.is_enabled(), sent), (True, True, [{'error_reports': True}] * 2))
        self.assertFalse(hub.usage_stats.is_enabled())
        sent.clear()
        fake.errors_var.set(False)
        fake.toggle_error_reports(ask=lambda *_: self.fail('turning off must not ask'))
        self.assertEqual((fake.errors_var.get(), error_reports.is_enabled(), sent), (False, False, [{'error_reports': False}] * 2))

    def test_consent_dialog(self):
        root = self.fake_hub([]).root
        for lang, wanted in CONSENT.items():
            self.assertEqual(hub.STRINGS['menu_error_reports'][lang], wanted[0])
            for close, answer in ((wanted[-1], True), (wanted[-2], False), (None, False)):
                shown = []

                def press():
                    win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                    texts = [w for w in widgets_in(win) if isinstance(w, tk.Label)]
                    shown.extend([win.title(), *(w['text'] for w in texts)])
                    if close is None:
                        win.tk.call(*win.tk.splitlist(win.protocol('WM_DELETE_WINDOW')))
                        return
                    next(w for w in texts if isinstance(w, RoundButton) and w['text'] == close).invoke()
                root.after(30, press)
                self.assertIs(error_reports.ask_consent(root, hub.PALETTES['light'], lang), answer)
                self.assertEqual(shown, wanted)

    def test_each_menu_row_turns_on_its_own_feature(self):
        features = {'menu_usage_stats': hub.usage_stats, 'menu_error_reports': error_reports}
        for row in features:
            fake = self.fake_hub([])
            fake.scale, fake.manual = 1, None
            fake.menu, fake.version_label = tk.Frame(fake.root), tk.Label(fake.root)
            fake.lang_var, fake.size_var = tk.StringVar(fake.root, 'en'), tk.StringVar(fake.root, 'windows')
            fake.tray_var, fake.check_var, fake.usage_var = (tk.BooleanVar(fake.root, False) for _ in range(3))
            for feature in features.values():
                feature.set_enabled(False, self.dir)
            with self.subTest(row=row), mock.patch.object(tk.Menu, 'tk_popup', autospec=True) as popup, \
                    mock.patch.object(hub.usage_stats, 'ask_consent', return_value=True), \
                    mock.patch.object(error_reports, 'ask_consent', return_value=True):
                fake.version_menu(None)
                popup.call_args.args[0].invoke(hub.t(row))
                self.assertEqual({key: feature.is_enabled(self.dir) for key, feature in features.items()},
                                 {key: key == row for key in features})
                self.assertEqual({'menu_usage_stats': fake.usage_var.get(), 'menu_error_reports': fake.errors_var.get()},
                                 {key: key == row for key in features})

    def test_hub_sends_what_a_dead_tool_left(self):
        error_reports.set_enabled(True)
        self.capture(error_at('hub.py'), leaving=True, now=time.time())
        fake = object.__new__(hub.Hub)
        fake.closing, fake.tray_hidden, fake.page, fake.pages = False, False, None, []
        page = types.SimpleNamespace(key='secret-shop', ready=True, state={}, ended=mock.Mock(), paint=mock.Mock())
        with mock.patch.object(opt_in, 'sending_allowed', return_value=True), \
                mock.patch.object(opt_in, 'post_json', self.send), \
                mock.patch.object(error_reports, '_in_background', error_reports._run_quietly):
            fake.tool_ended(page, 0)
            self.assertEqual(self.sent, [])
            fake.tool_ended(page, 1)
        self.assertEqual([r['tool'] for r in self.sent], ['secret-shop'])
        self.assertEqual(self.queue(time.time()), [])

    def test_hub_errors_are_logged_then_captured(self):
        fake = self.fake_hub([])
        got = []

        def note(*args, **kw):
            with open(os.path.join(hub.LOGS, 'hub.log'), encoding='utf-8') as f:
                self.assertIn('KeyError', f.read())
            got.append((args[0], args[1], kw))
        with mock.patch.object(error_reports, 'capture', note), mock.patch('sys.stderr', io.StringIO()):
            fake.crashed(*error_at('hub.py'))
            fake.excepthook(*error_at('hub.py'))
            fake.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
        self.assertEqual(got, [('hub', KeyError, {'leaving': leaving, 'data_dir': self.dir}) for leaving in (False, True)])

    def test_main_stores_a_failed_start_then_flushes_and_watches_threads(self):
        error_reports.set_enabled(True)

        def mainloop():
            thread = threading.Thread(target=lambda: {}['x'])
            thread.start()
            thread.join(5)
        root = types.SimpleNamespace(mainloop=mainloop)
        with mock.patch.object(hub, 'single_instance', return_value=1), mock.patch.object(hub.tk, 'Tk', lambda: root), \
                mock.patch.object(sys, 'excepthook', sys.excepthook), mock.patch.object(error_reports, 'flush') as flush, \
                mock.patch.object(hub, 'log_error'), \
                mock.patch.object(error_reports, '_in_background', error_reports._run_quietly):
            with mock.patch.object(hub, 'Hub', side_effect=ValueError('broken')), self.assertRaises(ValueError):
                hub.main()
            self.assertEqual([(r['tool'], r['type'], r['place']) for r in self.queue(time.time())], [('hub', 'ValueError', 'hub.py:main')])
            flush.assert_not_called()
            with mock.patch.object(hub, 'Hub', return_value=types.SimpleNamespace(excepthook=sys.__excepthook__, restart=None)):
                self.assertEqual(hub.main(), 0)
            flush.assert_called_once_with(self.dir)
        self.assertEqual([(r['tool'], r['type']) for r in self.queue(time.time())], [('hub', 'ValueError'), ('hub', 'KeyError')])

    def run_tool(self, body):
        root = os.path.join(self.dir, 'Users', 'Some Name', '_internal')
        os.makedirs(os.path.join(root, 'secret-shop'), exist_ok=True)
        with open(os.path.join(root, 'secret-shop', 'app.py'), 'w', encoding='utf-8') as f:
            f.write(body)
        errors = io.StringIO()
        with contextlib.ExitStack() as stack:
            for patch in (mock.patch.object(hub, 'HERE', root), mock.patch.object(sys, '_MEIPASS', root), mock.patch.dict(os.environ),
                          mock.patch.object(sys, 'argv', ['x']), mock.patch.object(sys, 'path', list(sys.path)),
                          mock.patch.object(sys, 'stdout', sys.stdout), mock.patch.object(sys, 'stderr', sys.stderr),
                          mock.patch.object(hub.traceback, 'print_exc', lambda: errors.write('printed'))):
                stack.enter_context(patch)
            os.environ.pop('ARKYSUITE_USAGE_DIR')
            return hub.run_script('secret-shop/app.py', []), errors.getvalue()

    def test_tool_that_dies_leaves_its_record_on_disk(self):
        error_reports.set_enabled(True)
        self.assertEqual(self.run_tool('def main():\n    return {}["x"]\n\n\nmain()\n'), (1, 'printed'))
        self.assertEqual(self.queue(time.time()), [{'tool': 'secret-shop', 'platform': 'pc', 'version': hub.VERSION,
                                                    'type': 'KeyError', 'place': 'secret-shop/app.py:main', 'line': 2}])
        self.assertNotIn('Some Name', self.on_disk())
        self.assertEqual(self.run_tool('raise SystemExit(3)\n'), (3, ''))
        self.assertEqual(self.run_tool('raise KeyboardInterrupt\n'), (1, 'printed'))
        self.assertEqual(len(self.queue(time.time())), 1)

    def test_error_in_a_thread_of_a_tool_is_captured(self):
        error_reports.set_enabled(True)
        body = ('import threading\n\n\ndef work():\n    return {}["x"]\n\n\n'
                'thread = threading.Thread(target=work)\nthread.start()\nthread.join(5)\n')
        with mock.patch.object(error_reports, '_in_background', error_reports._run_quietly):
            self.assertEqual(self.run_tool(body), (0, ''))
        self.assertEqual([(r['tool'], r['type'], r['place'], r['line']) for r in self.queue(time.time())],
                         [('secret-shop', 'KeyError', 'secret-shop/app.py:work', 5)])

    def test_tool_process_forgets_pending_work_when_the_hub_switch_changes(self):
        error_reports.set_enabled(True)
        self.capture(error_at('hub.py'))
        for value in (True, False):
            messages = types.SimpleNamespace(empty=mock.Mock(side_effect=[False, True]), get=lambda: {'error_reports': value})
            tool = types.SimpleNamespace(after=lambda *_: None, _poll=None, _inbox=messages, ui_scale=None)
            generation = error_reports._generation
            hub.sys.modules['hub_link'].EmbeddedRoot._poll(tool)
            self.assertEqual((error_reports._generation, error_reports._seen), (generation + 1, set()))


class ToolHooksTest(ErrorReportsCase):
    BOTS = {'secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth'}

    def compiled_hooks(self, tool):
        with open(os.path.join(ROOT, tool, 'app.py'), encoding='utf-8') as f:
            tree = ast.parse(f.read())
        nodes = list(ast.walk(tree))
        handler = next(n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == 'report_error')
        crash = [k.value for n in nodes if isinstance(n, ast.Call) for k in n.keywords if k.arg == 'on_crash']
        ui = [n.value for n in nodes if isinstance(n, ast.Assign)
              and any(isinstance(target, ast.Attribute) and target.attr == 'report_callback_exception' for target in n.targets)]
        self.assertEqual(len(crash), int(tool in self.BOTS))
        self.assertTrue(ui)
        names = {n.id for root in (handler, *crash, *ui) for n in ast.walk(root) if isinstance(n, ast.Name)}
        scope = {name: mock.MagicMock() for name in names if not hasattr(builtins, name)}
        scope.update(error_reports=error_reports, os=os, sys=sys, time=time, traceback=traceback, datetime=datetime.datetime,
                     LOGS=self.dir, shop=types.SimpleNamespace(LOGS=self.dir),
                     # A mock as a path means file 1 to open(): it would close stdout.
                     _APP=mock.MagicMock(logs=pathlib.Path(self.dir)))
        filename = f'{USER_ROOT}/{tool}/app.py'
        exec(compile(ast.Module([handler], []), filename, 'exec'), scope)
        if 'self' in scope:
            scope['self'].report_error = functools.partial(scope['report_error'], scope['self'])

        def evaluate(node):
            return eval(compile(ast.Expression(node), filename, 'eval'), scope)
        for node in crash:
            yield 'bot', lambda error, call=evaluate(node): call(error[1])
        for node in ui:
            yield 'window', lambda error, call=evaluate(node): call(*error)

    def test_every_tool_records_the_real_place_under_its_own_name(self):
        for tool in error_reports.TOOL_FOLDERS:
            for kind, hook in self.compiled_hooks(tool):
                error_reports.set_enabled(True)
                with self.subTest(tool=tool, kind=kind), contextlib.redirect_stderr(io.StringIO()), \
                        mock.patch.object(error_reports, '_in_background', error_reports._run_quietly):
                    hook(error_at(f'{USER_ROOT}/{tool}/worker.py', 'work', 7))
                    self.assertEqual(self.queue(time.time()), [{
                        'tool': tool, 'platform': 'pc', 'version': hub.VERSION, 'type': 'KeyError',
                        'place': f'{tool}/worker.py:work', 'line': 7}])


if __name__ == '__main__':
    unittest.main()
