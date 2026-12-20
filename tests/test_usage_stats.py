"""Kiểm thử thống kê sử dụng tự nguyện dùng chung (shared/usage_stats.py) và nút bật/tắt trong Hub.

Không gửi tới mạng thật: chỉ dùng sender giả hoặc opener giả, thư mục tạm cho tệp trạng thái.
"""
import ast
import email.message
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
import usage_stats  # noqa: E402


class UsageStatsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        # không bao giờ chạm %LOCALAPPDATA% thật hay gửi tới địa chỉ đặt trong môi trường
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

    def test_enable_creates_uuid4_and_exact_five_field_payload(self):
        usage_stats.set_enabled(True, self.dir)
        state = usage_stats.load_state(self.dir)
        self.assertTrue(state['enabled'])
        self.assertTrue(usage_stats.is_uuid4(state['install_id']))

        captured = []
        # 2026-12-19 17:30:00 UTC == 2026-12-20 00:30:00 UTC+7 (Asia/Ho_Chi_Minh)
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

        # Same tool on same platform same day -> sent once
        self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, now=ts + 60, background=False))
        # Same tool on emulator same day -> sent separately
        self.assertTrue(usage_stats.record('secret-shop', 'emulator', data_dir=self.dir, sender=sender, now=ts + 120, background=False))
        # Next Vietnam day -> sent again
        self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, now=ts + 86400, background=False))
        # Invalid tool/platform combo -> rejected
        self.assertFalse(usage_stats.record('draft-helper', 'android', data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertFalse(usage_stats.record('gear-check', 'steam', data_dir=self.dir, sender=sender, now=ts, background=False))
        self.assertEqual(len(calls), 3)

    def test_failure_cooldown_and_no_cross_day_backfill(self):
        usage_stats.set_enabled(True, self.dir)
        ts = 1797701400.0
        calls = []
        ok_flag = {'ok': False}
        sender = lambda _url, payload: calls.append(payload['day']) or ok_flag['ok']

        self.assertFalse(usage_stats.record('idle-forge', 'steam', data_dir=self.dir, sender=sender, now=ts, background=False))
        # Within 15 min cooldown -> skipped
        self.assertFalse(usage_stats.record('idle-forge', 'steam', data_dir=self.dir, sender=sender, now=ts + 300, background=False))
        self.assertEqual(len(calls), 1)
        # After 15 min cooldown -> retried and succeeds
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

        # Re-enabling creates a new UUID
        usage_stats.set_enabled(True, self.dir)
        new_state = usage_stats.load_state(self.dir)
        self.assertTrue(usage_stats.is_uuid4(new_state['install_id']))

    def test_endpoint_live_but_only_frozen_builds_send(self):
        self.assertEqual(usage_stats.ENDPOINT, LIVE_URL)
        # chạy từ mã nguồn (không frozen): không gửi, kể cả khi không có unittest
        with mock.patch.object(sys, 'frozen', False, create=True), \
                mock.patch.dict(sys.modules, {'unittest': None}):
            sys.modules.pop('unittest')
            self.assertEqual(usage_stats._resolve_url(None), '')
        # bản frozen: trong test vẫn chặn, chỉ endpoint / ARKYSUITE_USAGE_URL tường minh mới mở
        with mock.patch.object(sys, 'frozen', True, create=True):
            self.assertEqual(usage_stats._resolve_url(None), '')
            self.assertEqual(usage_stats._resolve_url(FAKE_URL), FAKE_URL)
            with mock.patch.dict(os.environ, {'ARKYSUITE_USAGE_URL': FAKE_URL}):
                self.assertEqual(usage_stats._resolve_url(None), FAKE_URL)
            with mock.patch.dict(os.environ, {'ARKYSUITE_NO_USAGE_SEND': '1'}), \
                    mock.patch.dict(sys.modules, {'unittest': None}):
                sys.modules.pop('unittest')
                self.assertEqual(usage_stats._resolve_url(None), '')
            # bản phát hành thật (frozen, không unittest): trả địa chỉ thật, chỉ gọi hàm, không gửi gì
            with mock.patch.dict(sys.modules, {'unittest': None}):
                sys.modules.pop('unittest')
                self.assertEqual(usage_stats._resolve_url(None), LIVE_URL)
        # không frozen + unittest: record không gửi gì
        usage_stats.set_enabled(True, self.dir)
        self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, background=False))

    def _post(self, status, location=None):
        """Gửi qua opener thật của usage_stats nhưng HTTPS giả (không ra mạng, không proxy)."""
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

        opener = usage_stats._build_opener(urllib.request.ProxyHandler({}), FakeHTTPS())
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
        self.assertIsNone(usage_stats._NoRedirect().redirect_request(None, None, 302, 'Found', {}, FAKE_URL))

    def test_set_enabled_reports_failed_save(self):
        with mock.patch.object(usage_stats.os, 'replace', side_effect=PermissionError('busy')) as rep, \
                mock.patch.object(usage_stats.time, 'sleep') as nap:
            self.assertFalse(usage_stats.set_enabled(True, self.dir))
        self.assertEqual(rep.call_count, usage_stats.REPLACE_TRIES)
        self.assertEqual(nap.call_count, usage_stats.REPLACE_TRIES - 1)
        self.assertFalse(usage_stats.is_enabled(self.dir))
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith('.tmp')], [])
        # bị chặn một lúc rồi được: vẫn ghi
        real_replace = os.replace
        calls = {'n': 0}

        def flaky(src, dst):
            calls['n'] += 1
            if calls['n'] < 3:
                raise PermissionError('busy')
            return real_replace(src, dst)

        with mock.patch.object(usage_stats.os, 'replace', side_effect=flaky), mock.patch.object(usage_stats.time, 'sleep'):
            self.assertTrue(usage_stats.set_enabled(True, self.dir))
        self.assertTrue(usage_stats.is_enabled(self.dir))
        self.assertTrue(usage_stats.set_enabled(False, self.dir))
        self.assertFalse(usage_stats.is_enabled(self.dir))

    def test_other_process_disable_not_resurrected_by_send_write_back(self):
        usage_stats.set_enabled(True, self.dir)
        path = usage_stats.state_path(self.dir)

        def lock_free():
            """Hỏi từ một handle khác (như tiến trình khác) xem tệp khoá có đang bị giữ không."""
            if usage_stats.msvcrt is None:
                return True
            import msvcrt
            fd = os.open(path + usage_stats.LOCK_SUFFIX, os.O_RDWR | os.O_CREAT)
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
            # tiến trình khác (cửa sổ chung) tắt thống kê trong lúc đang gửi: không đụng _gen của tiến trình này
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({'enabled': False}, f)
            return True

        held_on_replace = []
        real_replace = os.replace

        def watch_replace(src, dst):
            held_on_replace.append(lock_free())
            return real_replace(src, dst)

        with mock.patch.object(usage_stats.os, 'replace', side_effect=watch_replace):
            self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, sender=sender, background=False))
        self.assertEqual(free_during_send, [True], 'lock must not be held during the HTTP request')
        self.assertEqual(held_on_replace, [], 'disabled state must not be written back')
        self.assertEqual(usage_stats.load_state(self.dir), {'enabled': False})

        # ghi bình thường: khoá được giữ lúc thay tệp
        usage_stats.set_enabled(True, self.dir)
        with mock.patch.object(usage_stats.os, 'replace', side_effect=watch_replace):
            self.assertTrue(usage_stats.record('secret-shop', 'steam', data_dir=self.dir,
                                               sender=lambda *_: True, background=False))
        if usage_stats.msvcrt is not None:
            self.assertEqual(held_on_replace, [False])

    def test_send_write_back_skipped_when_lock_busy(self):
        usage_stats.set_enabled(True, self.dir)
        before = usage_stats.load_state(self.dir)

        class Busy:
            def __enter__(self):
                return False

            def __exit__(self, *exc):
                return False

        with mock.patch.object(usage_stats, '_state_lock', lambda *_: Busy()):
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

            # Cancel consent -> stays off, no UUID
            fake.usage_var.set(True)
            fake.toggle_usage_stats(ask=lambda *_: False)
            self.assertFalse(fake.usage_var.get())
            self.assertFalse(usage_stats.is_enabled(self.dir))
            self.assertEqual(sent, [])

            # Accept consent -> turns on, broadcasts True
            fake.usage_var.set(True)
            fake.toggle_usage_stats(ask=lambda *_: True)
            self.assertTrue(fake.usage_var.get())
            self.assertTrue(usage_stats.is_enabled(self.dir))
            self.assertEqual(sent, [{'usage_stats': True}, {'usage_stats': True}])

            # Turn off -> clears immediately, broadcasts False
            sent.clear()
            fake.usage_var.set(False)
            fake.toggle_usage_stats(ask=lambda *_: True)
            self.assertFalse(fake.usage_var.get())
            self.assertFalse(usage_stats.is_enabled(self.dir))
            self.assertEqual(sent, [{'usage_stats': False}, {'usage_stats': False}])
            root.destroy()
        finally:
            hub.DATA = old_data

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
        # laby.py cần pywin32 (không có ở Python của bộ test hub): chạy đúng mã của Bot._mark_activity với đồng hồ giả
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
        # forge.py cần pywin32: chạy đúng khối kiểm mốc trong ForgeBot._run với đồng hồ và nhận diện giả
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
        gate(bot, vision, 'img')                     # chưa đọc được kho: chưa tính mốc
        self.assertEqual(calls, [])
        vision.storage_count.return_value = 12
        gate(bot, vision, 'img')
        self.assertEqual(calls, ['steam'])
        vision.reset_mock()
        clock['t'] += usage_stats.RETRY_COOLDOWN - 1
        gate(bot, vision, 'img')                     # trong 15 phút: không kiểm lại kho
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
            root.destroy()
        finally:
            usage_stats.record = orig_record


if __name__ == '__main__':
    unittest.main()
