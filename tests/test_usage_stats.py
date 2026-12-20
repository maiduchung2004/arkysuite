"""Kiểm thử thống kê sử dụng tự nguyện dùng chung (shared/usage_stats.py) và nút bật/tắt trong Hub."""
import json
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, 'shared')
for p in (ROOT, SHARED):
    if p not in sys.path:
        sys.path.insert(0, p)

import hub  # noqa: E402
import usage_stats  # noqa: E402


class UsageStatsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        usage_stats.cancel_pending()

    def tearDown(self):
        usage_stats.cancel_pending()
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

    def test_endpoint_empty_by_default_and_disabled_in_unittest(self):
        self.assertEqual(usage_stats.ENDPOINT, '')
        usage_stats.set_enabled(True, self.dir)
        self.assertFalse(usage_stats.record('secret-shop', 'steam', data_dir=self.dir, background=False))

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
