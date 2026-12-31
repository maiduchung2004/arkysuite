"""Never sends to the real network: fake sender or opener, temporary folder for the state file."""
import ast
import email.message
import gc
import io
import json
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
import urllib.request
import urllib.response
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, 'shared')
LIVE_URL = 'https://arkysuite-activity.maiduchung2004.workers.dev/v1/activity'
FAKE_URL = 'https://example.invalid/v1/activity'
for p in (ROOT, SHARED):
    if p not in sys.path:
        sys.path.insert(0, p)

import hub  # noqa: E402
import opt_in  # noqa: E402
import usage_stats  # noqa: E402
from rounded import RoundButton  # noqa: E402


class UsageStatsTest(unittest.TestCase):
    def setUp(self):
        # Tk must be freed by this thread: a later test's thread that collects it ends the whole run.
        self.addCleanup(gc.collect)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.env = mock.patch.dict(os.environ, {'ARKYSUITE_USAGE_DIR': self.dir})
        self.env.start()
        os.environ.pop('ARKYSUITE_USAGE_URL', None)
        os.environ.pop('ARKYSUITE_NO_USAGE_SEND', None)
        usage_stats.cancel_pending()

    def tearDown(self):
        usage_stats.cancel_pending()
        self.env.stop()
        self.tmp.cleanup()

    def test_default_off_and_no_uuid_until_consent(self):
        self.assertFalse(usage_stats.is_enabled(self.dir))
        self.assertEqual(usage_stats.load_state(self.dir), {'enabled': False})
        sent = []
        ok = usage_stats.record(
            'secret-shop', 'steam', data_dir=self.dir, endpoint='https://example.test/v1/activity',
            sender=lambda url, payload: sent.append(payload) or True, background=False,
        )
        self.assertFalse(ok)
        self.assertEqual(sent, [])
        self.assertFalse(os.path.exists(usage_stats.state_path(self.dir)))

    def test_a_run_started_before_the_user_agreed_is_not_counted(self):
        sent = []
        options = {'endpoint': 'https://example.test/v1/activity', 'sender': lambda url, payload: sent.append(payload) or True,
                   'background': False}
        before = usage_stats.for_run('secret-shop', self.dir)
        usage_stats.set_enabled(True, self.dir)
        self.assertFalse(before('steam', **options))
        first = usage_stats.for_run('secret-shop', self.dir)
        usage_stats.set_enabled(False, self.dir)
        usage_stats.set_enabled(True, self.dir)
        self.assertFalse(first('steam', **options))
        self.assertEqual(sent, [])
        self.assertTrue(usage_stats.for_run('secret-shop', self.dir)('steam', **options))
        self.assertEqual([p['install_id'] for p in sent], [usage_stats.load_state(self.dir)['install_id']])

    def test_every_tool_with_runs_takes_its_counter_when_the_run_starts(self):
        for tool in usage_stats.TOOLS.keys() - {'gear-check'}:
            with self.subTest(tool=tool), open(os.path.join(ROOT, tool, 'app.py'), encoding='utf-8') as f:
                src = f.read()
                self.assertIn(f"usage_stats.for_run('{tool}')", src)
                self.assertNotIn('usage_stats.record(', src)

    def test_enable_creates_uuid4_and_exact_five_field_payload(self):
        usage_stats.set_enabled(True, self.dir)
        state = usage_stats.load_state(self.dir)
        self.assertTrue(state['enabled'])
        self.assertTrue(usage_stats.is_uuid4(state['install_id']))

        captured = []
        ts = 1797701400.0
        self.assertEqual(usage_stats.day_vn(ts), '2026-12-20')

        ok = usage_stats.record(
            'secret-shop', 'steam', version='1.9.0', data_dir=self.dir,
            endpoint='https://example.test/v1/activity',
            sender=lambda url, payload: captured.append((url, payload)) or True,
            now=ts, background=False,
        )
        self.assertTrue(ok)
        self.assertEqual(len(captured), 1)
        url, payload = captured[0]
        self.assertEqual(url, 'https://example.test/v1/activity')
        self.assertEqual(set(payload.keys()), {'install_id', 'day', 'tool', 'platform', 'version'})
        self.assertEqual(payload['install_id'], state['install_id'])
        self.assertEqual(payload['day'], '2026-12-20')
        self.assertEqual(payload['tool'], 'secret-shop')
        self.assertEqual(payload['platform'], 'steam')
        self.assertEqual(payload['version'], '1.9.0')

    def test_dedup_per_platform_and_day_and_invalid_rejected(self):
        usage_stats.set_enabled(True, self.dir)
        ts = 1797701400.0
        calls = []
        sender = lambda _url, payload: calls.append((payload['day'], payload['tool'], payload['platform'])) or True

        self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, now=ts + 60, background=False))
        self.assertTrue(usage_stats.record('secret-shop', 'emulator', data_dir=self.dir, sender=sender, now=ts + 120, background=False))
        self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, now=ts + 86400, background=False))
        self.assertFalse(usage_stats.record('draft-helper', 'android', data_dir=self.dir, sender=sender, now=ts, background=False))
        for platform in ('manual', 'steam', 'emulator'):
            self.assertTrue(usage_stats.record('gear-check', platform, data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertFalse(usage_stats.record('gear-check', 'ios', data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertEqual(len(calls), 6)

    def test_failure_cooldown_and_no_cross_day_backfill(self):
        usage_stats.set_enabled(True, self.dir)
        ts = 1797701400.0
        calls = []
        ok_flag = {'ok': False}
        sender = lambda _url, payload: calls.append(payload['day']) or ok_flag['ok']

        self.assertFalse(usage_stats.record('idle-forge', 'steam', data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertFalse(usage_stats.record('idle-forge', 'steam', data_dir=self.dir, sender=sender, now=ts + 300, background=False))
        self.assertEqual(len(calls), 1)
        ok_flag['ok'] = True
        self.assertTrue(usage_stats.record('idle-forge', 'steam', data_dir=self.dir, sender=sender, now=ts + 901, background=False))
        self.assertEqual(len(calls), 2)
        state = usage_stats.load_state(self.dir)
        self.assertEqual(list(state['sent'].keys()), ['2026-12-20'])
        self.assertEqual(state['failed'], {})

    def test_disable_purges_state_and_cancels_inflight(self):
        usage_stats.set_enabled(True, self.dir)
        started = threading.Event()
        release = threading.Event()

        def slow_sender(_url, _payload):
            started.set()
            release.wait(2.0)
            return True

        self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=slow_sender, background=True))
        self.assertTrue(started.wait(1.0))
        usage_stats.set_enabled(False, self.dir)
        release.set()
        time.sleep(0.05)

        state = usage_stats.load_state(self.dir)
        self.assertEqual(state, {'enabled': False})
        self.assertNotIn('install_id', state)
        self.assertNotIn('sent', state)
        self.assertNotIn('failed', state)

        usage_stats.set_enabled(True, self.dir)
        new_state = usage_stats.load_state(self.dir)
        self.assertTrue(usage_stats.is_uuid4(new_state['install_id']))

    def test_endpoint_live_but_only_frozen_builds_send(self):
        self.assertEqual(usage_stats.ENDPOINT, LIVE_URL)
        with mock.patch.object(sys, 'frozen', False, create=True), \
                mock.patch.dict(sys.modules, {'unittest': None}):
            sys.modules.pop('unittest')
            self.assertEqual(usage_stats._resolve_url(None), '')
        with mock.patch.object(sys, 'frozen', True, create=True):
            self.assertEqual(usage_stats._resolve_url(None), '')
            self.assertEqual(usage_stats._resolve_url(FAKE_URL), FAKE_URL)
            with mock.patch.dict(os.environ, {'ARKYSUITE_USAGE_URL': FAKE_URL}):
                self.assertEqual(usage_stats._resolve_url(None), FAKE_URL)
            with mock.patch.dict(os.environ, {'ARKYSUITE_NO_USAGE_SEND': '1'}), \
                    mock.patch.dict(sys.modules, {'unittest': None}):
                sys.modules.pop('unittest')
                self.assertEqual(usage_stats._resolve_url(None), '')
            with mock.patch.dict(sys.modules, {'unittest': None}):
                sys.modules.pop('unittest')
                self.assertEqual(usage_stats._resolve_url(None), LIVE_URL)
        usage_stats.set_enabled(True, self.dir)
        self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, background=False))

    def _post(self, status, location=None):
        """Sends through the real opt_in opener with fake HTTPS (no network, no proxy)."""
        seen = []

        class FakeHTTPS(urllib.request.HTTPSHandler):
            def https_open(self, req):
                seen.append(req.full_url)
                headers = email.message.Message()
                if location:
                    headers['Location'] = location
                resp = urllib.response.addinfourl(io.BytesIO(b''), headers, req.full_url, status)
                resp.msg = 'fake'
                return resp

        opener = opt_in.build_opener(urllib.request.ProxyHandler({}), FakeHTTPS())
        payload = {'install_id': 'x', 'day': '2026-12-20', 'tool': 'secret-shop', 'platform': 'steam', 'version': '1.9.0'}
        return usage_stats._http_post(FAKE_URL, payload, opener=opener), seen

    def test_http_post_only_204_and_no_redirect(self):
        self.assertEqual(self._post(204), (True, [FAKE_URL]))
        self.assertEqual(self._post(200), (False, [FAKE_URL]))
        self.assertEqual(self._post(500), (False, [FAKE_URL]))
        for code in (301, 302, 307, 308):
            ok, seen = self._post(code, location='https://example.invalid/other')
            self.assertFalse(ok, code)
            self.assertEqual(seen, [FAKE_URL], f'{code} must not be followed')
        self.assertIsNone(opt_in.NoRedirect().redirect_request(None, None, 302, 'Found', {}, FAKE_URL))

    def test_set_enabled_reports_failed_save(self):
        with mock.patch.object(opt_in.os, 'replace', side_effect=PermissionError('busy')) as rep, \
                mock.patch.object(opt_in.time, 'sleep') as nap:
            self.assertFalse(usage_stats.set_enabled(True, self.dir))
        self.assertEqual(rep.call_count, opt_in.REPLACE_TRIES)
        self.assertEqual(nap.call_count, opt_in.REPLACE_TRIES - 1)
        self.assertFalse(usage_stats.is_enabled(self.dir))
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith('.tmp')], [])
        real_replace = os.replace
        calls = {'n': 0}

        def flaky(src, dst):
            calls['n'] += 1
            if calls['n'] < 3:
                raise PermissionError('busy')
            return real_replace(src, dst)

        with mock.patch.object(opt_in.os, 'replace', side_effect=flaky), mock.patch.object(opt_in.time, 'sleep'):
            self.assertTrue(usage_stats.set_enabled(True, self.dir))
        self.assertTrue(usage_stats.is_enabled(self.dir))
        self.assertTrue(usage_stats.set_enabled(False, self.dir))
        self.assertFalse(usage_stats.is_enabled(self.dir))

    def test_other_process_disable_not_resurrected_by_send_write_back(self):
        usage_stats.set_enabled(True, self.dir)
        path = usage_stats.state_path(self.dir)

        def lock_free():
            """Checks from another handle (like another process) whether the lock file is held."""
            if opt_in.msvcrt is None:
                return True
            import msvcrt
            fd = os.open(path + opt_in.LOCK_SUFFIX, os.O_RDWR | os.O_CREAT)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                return True
            except OSError:
                return False
            finally:
                os.close(fd)

        free_during_send = []

        def sender(_url, _payload):
            free_during_send.append(lock_free())
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({'enabled': False}, f)
            return True

        held_on_replace = []
        real_replace = os.replace

        def watch_replace(src, dst):
            held_on_replace.append(lock_free())
            return real_replace(src, dst)

        with mock.patch.object(opt_in.os, 'replace', side_effect=watch_replace):
            self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, background=False))
        self.assertEqual(free_during_send, [True], 'lock must not be held during the HTTP request')
        self.assertEqual(held_on_replace, [], 'disabled state must not be written back')
        self.assertEqual(usage_stats.load_state(self.dir), {'enabled': False})

        usage_stats.set_enabled(True, self.dir)
        with mock.patch.object(opt_in.os, 'replace', side_effect=watch_replace):
            self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir,
                                               sender=lambda *_: True, background=False))
        if opt_in.msvcrt is not None:
            self.assertEqual(held_on_replace, [False])

    def test_send_write_back_skipped_when_lock_busy(self):
        usage_stats.set_enabled(True, self.dir)
        before = usage_stats.load_state(self.dir)

        class Busy:
            def __enter__(self):
                return False

            def __exit__(self, *exc):
                return False

        with mock.patch.object(usage_stats, 'file_lock', lambda *_: Busy()):
            self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir,
                                               sender=lambda *_: True, background=False))
            self.assertFalse(usage_stats.set_enabled(False, self.dir))
        self.assertEqual(usage_stats.load_state(self.dir), before)

    def test_hub_toggle_usage_stats_consent_and_broadcast(self):
        old_data = hub.DATA
        hub.DATA = self.dir
        try:
            root = tk.Tk()
            root.withdraw()
            sent = []

            class FakePage:
                def send(self, **msg):
                    sent.append(msg)

            fake = object.__new__(hub.Hub)
            fake.root = root
            fake.colors = hub.PALETTES['dark']
            fake.cfg = {'language': 'en'}
            fake.pages = [FakePage(), FakePage()]
            fake.usage_var = tk.BooleanVar(root, False)

            fake.usage_var.set(True)
            fake.toggle_usage_stats(ask=lambda *_: False)
            self.assertFalse(fake.usage_var.get())
            self.assertFalse(usage_stats.is_enabled(self.dir))
            self.assertEqual(sent, [])

            fake.usage_var.set(True)
            fake.toggle_usage_stats(ask=lambda *_: True)
            self.assertTrue(fake.usage_var.get())
            self.assertTrue(usage_stats.is_enabled(self.dir))
            self.assertEqual(sent, [{'usage_stats': True}, {'usage_stats': True}])

            sent.clear()
            fake.usage_var.set(False)
            fake.toggle_usage_stats(ask=lambda *_: True)
            self.assertFalse(fake.usage_var.get())
            self.assertFalse(usage_stats.is_enabled(self.dir))
            self.assertEqual(sent, [{'usage_stats': False}, {'usage_stats': False}])
            root.destroy()
        finally:
            hub.DATA = old_data

    def test_consent_dialog_opens_with_the_hub_colours(self):
        root = tk.Tk()
        root.geometry('10x10-3000-3000')
        try:
            for palette in hub.PALETTES.values():
                for answer in (True, False):
                    def press():
                        win = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                        want = opt_in.BUTTONS['turn_on' if answer else 'cancel']['en']
                        row = [w for f in win.winfo_children() for w in f.winfo_children() if isinstance(w, RoundButton)]
                        next(w for w in row if w['text'] == want).invoke()
                    root.after(50, press)
                    self.assertEqual(usage_stats.ask_consent(root, palette, 'en'), answer)
        finally:
            root.destroy()

    def test_hub_toggle_shows_real_state_when_save_fails(self):
        old_data = hub.DATA
        hub.DATA = self.dir
        try:
            root = tk.Tk()
            root.withdraw()
            sent = []

            class FakePage:
                def send(self, **msg):
                    sent.append(msg)

            fake = object.__new__(hub.Hub)
            fake.root = root
            fake.colors = hub.PALETTES['dark']
            fake.cfg = {'language': 'en'}
            fake.pages = [FakePage()]
            fake.usage_var = tk.BooleanVar(root, False)
            with mock.patch.object(usage_stats, 'set_enabled', return_value=False):
                fake.usage_var.set(True)
                fake.toggle_usage_stats(ask=lambda *_: True)
            self.assertFalse(fake.usage_var.get())
            self.assertEqual(sent, [])
            root.destroy()
        finally:
            hub.DATA = old_data

    @staticmethod
    def _bot_source(rel):
        with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
            src = f.read()
        return src, ast.parse(src)

    def test_auto_labyrinth_reports_again_after_15_min(self):
        src, tree = self._bot_source(os.path.join('auto-labyrinth', 'laby.py'))
        self.assertNotIn('_activity_day', src)
        self.assertIn('from usage_stats import RETRY_COOLDOWN as ACTIVITY_RETRY', src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_mark_activity')
        clock = {'t': 1797701400.0}
        ns = {'time': mock.Mock(time=lambda: clock['t']), 'ACTIVITY_RETRY': usage_stats.RETRY_COOLDOWN}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'laby._mark_activity', 'exec'), ns)
        calls = []
        bot = mock.Mock(_on_activity=calls.append, _activity_next=0.0, win=mock.Mock(via_adb=False))
        mark = ns['_mark_activity']
        mark(bot)
        mark(bot)
        clock['t'] += usage_stats.RETRY_COOLDOWN - 1
        mark(bot)
        self.assertEqual(calls, ['steam'])
        clock['t'] += 1
        bot.win.via_adb = True
        mark(bot)
        self.assertEqual(calls, ['steam', 'emulator'])

    def test_idle_forge_reports_again_after_15_min(self):
        src, tree = self._bot_source(os.path.join('idle-forge', 'forge.py'))
        self.assertNotIn('_activity_day', src)
        self.assertIn('from usage_stats import RETRY_COOLDOWN as ACTIVITY_RETRY', src)
        gate = next(n for n in ast.walk(tree) if isinstance(n, ast.If) and '_activity_next' in ast.unparse(n.test))
        fn = ast.parse('def gate(self, v, img):\n    pass').body[0]
        fn.body = [gate]
        clock = {'t': 1797701400.0}
        ns = {'time': mock.Mock(time=lambda: clock['t']), 'ACTIVITY_RETRY': usage_stats.RETRY_COOLDOWN}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), 'forge.gate', 'exec'), ns)
        calls = []
        bot = mock.Mock(_on_activity=calls.append, _activity_next=0.0, adb=False)
        vision = mock.Mock(storage_full=mock.Mock(return_value=False), storage_count=mock.Mock(return_value=None))
        gate = ns['gate']
        gate(bot, vision, 'img')
        self.assertEqual(calls, [])
        vision.storage_count.return_value = 12
        gate(bot, vision, 'img')
        self.assertEqual(calls, ['steam'])
        vision.reset_mock()
        clock['t'] += usage_stats.RETRY_COOLDOWN - 1
        gate(bot, vision, 'img')
        self.assertEqual(calls, ['steam'])
        vision.storage_full.assert_not_called()
        vision.storage_count.assert_not_called()
        clock['t'] += 1
        gate(bot, vision, 'img')
        self.assertEqual(calls, ['steam', 'steam'])

    def test_gear_check_auto_restore_vs_user_edit(self):
        gc_dir = os.path.join(ROOT, 'gear-check')
        if gc_dir not in sys.path:
            sys.path.insert(0, gc_dir)
        import app as gc_app

        calls = []
        orig_record = usage_stats.record
        usage_stats.record = lambda tool, platform, **kw: calls.append((tool, platform)) or True
        try:
            root = tk.Tk()
            root.withdraw()
            settings = os.path.join(self.dir, 'gc.json')
            with open(settings, 'w', encoding='utf-8') as f:
                json.dump({
                    'theme': 'dark', 'topmost': False, 'language': 'en', 'pos': None, 'target_score': 85,
                    'item': {'level': 85, 'rarity': 'Epic', 'enhance': 0, 'main': 'atk_pct',
                             'subs': [{'stat': 'spd', 'value': 4}, {'stat': 'cc', 'value': 5},
                                      {'stat': 'cd', 'value': 7}, {'stat': 'hp_pct', 'value': 8}]},
                }, f)
            gc = gc_app.App(root, settings=settings)
            self.assertEqual(calls, [], 'auto-restore on startup must not count as activity')
            gc.recalc(user=True)
            self.assertEqual(calls, [('gear-check', 'manual')])
            self.assertIn('emulator', usage_stats.TOOLS['gear-check'])
            self.assertIn('steam', usage_stats.TOOLS['gear-check'])
            root.destroy()
        finally:
            usage_stats.record = orig_record


if __name__ == '__main__':
    unittest.main()
