"""Offline tests for shared/donate.py (no real network, no real %LOCALAPPDATA%).
Run: python tests/test_donate.py (from arkysuite)."""
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
import donate  # noqa: E402
import report  # noqa: E402
import theme  # noqa: E402


class _FakeDonateHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != '/v1/donate/intent':
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(n).decode('utf-8'))
        resp = json.dumps({
            'code': '7K2P9Q',
            'transfer_note': 'ARKY 7K2P9Q',
            'qr_payload': '00020101021238570010A00000072701270006970422011316901414888880208QRIBFTTA53037045405500005802VN62150811ARKY 7K2P9Q6304B7E1',
            'bank': {'bin': '970422', 'name': 'MB Bank', 'account': '1690141488888', 'holder': 'TEST'},
            'amount_vnd': body.get('amount_vnd', 0),
        }).encode('utf-8')
        self.send_response(201)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def do_GET(self):
        if self.path != '/v1/donate/intent/7K2P9Q':
            self.send_response(404)
            self.end_headers()
            return
        resp = json.dumps({'status': 'paid', 'amount_vnd': 50000, 'nickname': 'TestNick'}).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)


class DonateTests(unittest.TestCase):
    def test_clean_and_persist_nickname(self):
        self.assertEqual(report.clean_nickname('  Đại   ca\t\nE7  '), 'Đại ca E7')
        self.assertEqual(len(report.clean_nickname('x' * 60)), 40)
        self.assertEqual(donate.format_vnd_input('10000'), '10,000')
        self.assertEqual(donate.format_vnd_input('1500000'), '1,500,000')
        self.assertEqual(donate.format_vnd_input('00abc'), '')
        self.assertEqual(donate.fmt_countdown(300), '05:00')
        self.assertEqual(donate.fmt_countdown(5), '00:05')
        self.assertEqual(donate.fmt_countdown(0), '00:00')
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
                self.assertEqual(report.load_nickname(), '')
                self.assertEqual(report.load_email(), '')
                # Legacy settings.json fallback before profile.json exists
                os.makedirs(os.path.join(tmp, 'Arkysuite'), exist_ok=True)
                with open(os.path.join(tmp, 'Arkysuite', 'settings.json'), 'w', encoding='utf-8') as f:
                    json.dump({'nickname': 'LegacyNick'}, f)
                self.assertEqual(report.load_nickname(), 'LegacyNick')
                report.save_nickname('  Tester  ')
                self.assertEqual(report.load_nickname(), 'Tester')
                report.save_nickname('   ')
                self.assertEqual(report.load_nickname(), '')
                report.save_email('  me@example.com \n ')
                self.assertEqual(report.load_email(), 'me@example.com')
                report.save_email('')
                self.assertEqual(report.load_email(), '')

    def test_qr_matrix_dimensions_and_finders(self):
        payload = '00020101021238570010A00000072701270006970422011316901414888880208QRIBFTTA53037045405500005802VN62150811ARKY 7K2P9Q6304B7E1'
        size, modules = donate.encode_qr_matrix(payload)
        self.assertEqual(len(modules), size * size)
        self.assertEqual(size, 61)
        self.assertTrue(modules[0])
        self.assertTrue(modules[6])
        self.assertTrue(modules[6 * size])

    def test_create_and_poll_intent_local_server(self):
        srv = http.server.HTTPServer(('127.0.0.1', 0), _FakeDonateHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{port}'
            intent = donate.create_intent(base, '  TestNick  ', 50000, 'pc')
            self.assertEqual(intent['code'], '7K2P9Q')
            self.assertEqual(intent['transfer_note'], 'ARKY 7K2P9Q')
            st = donate.poll_intent(base, '7K2P9Q')
            self.assertEqual(st['status'], 'paid')
            self.assertEqual(st['amount_vnd'], 50000)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_donate_window_opens_centers_and_generates_qr(self):
        try:
            root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f'Tk unavailable: {e}')
        root.withdraw()
        root.geometry('300x200+250+180')
        root.update_idletasks()
        srv = http.server.HTTPServer(('127.0.0.1', 0), _FakeDonateHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            for mode, lang in (('light', 'en'), ('dark', 'vi')):
                colors = theme.HUB_PALETTES[mode]
                with tempfile.TemporaryDirectory() as tmp:
                    with mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp, 'ARKYSUITE_FEEDBACK_URL': f'http://127.0.0.1:{port}'}):
                        dw = donate.DonateWindow(root, colors, lang)
                        try:
                            dw.win.update_idletasks()
                            self.assertTrue(dw.win.winfo_exists())
                            self.assertTrue(dw.gen_btn.winfo_manager())
                            gx, gy = map(int, dw.win.geometry().split('+')[1:3])
                            self.assertGreater(gx, 0)
                            self.assertGreater(gy, 0)

                            dw.pick_amount(0)
                            self.assertEqual(dw.custom_box.winfo_manager(), 'pack')
                            self.assertEqual(dw.custom_unit.cget('text'), 'VND' if lang == 'en' else 'VNĐ')
                            dw.custom_var.set('10000')
                            self.assertEqual(dw.custom_var.get(), '10,000')
                            self.assertEqual(dw._amount(), 10000)
                            dw.pick_amount(100000)
                            self.assertEqual(dw.custom_box.winfo_manager(), '')

                            self.assertEqual(dw.nick_hint.winfo_manager(), 'place')
                            dw.nick_var.set('TestNick')
                            self.assertEqual(dw.nick_hint.winfo_manager(), '')
                            dw.generate()
                            deadline = time.monotonic() + 5
                            while dw.intent is None and time.monotonic() < deadline:
                                root.update()
                                time.sleep(0.02)
                            self.assertIsNotNone(dw.intent)
                            self.assertRegex(dw.status_lbl.cget('text'), r'\(0[45]:[0-5]\d\)$')
                            self.assertIsNotNone(dw.countdown_job)
                            self.assertEqual(len(dw._emote_frames), 10)
                            self.assertEqual(dw.emote_box.winfo_manager(), 'place')
                            self.assertIsNotNone(dw.emote_job)
                            anim_deadline = time.monotonic() + 0.5
                            while dw._emote_idx == 0 and time.monotonic() < anim_deadline:
                                root.update()
                                time.sleep(0.02)
                            self.assertGreater(dw._emote_idx, 0)
                            self.assertEqual(dw.bank_lbl.winfo_manager(), 'pack')
                            self.assertIn('1690141488888', dw.bank_lbl.cget('text'))
                            self.assertEqual(dw.memo_btn.winfo_manager(), 'grid')
                            self.assertIn('ARKY 7K2P9Q', dw.memo_btn.text)
                            dw.copy_memo()
                            self.assertTrue(dw._copied)

                            dw._cancel_poll()
                            dw._poll(f'http://127.0.0.1:{port}', '7K2P9Q')
                            deadline = time.monotonic() + 5
                            while dw.status_lbl.cget('fg') != colors['ok'] and time.monotonic() < deadline:
                                root.update()
                                time.sleep(0.02)
                            self.assertEqual(dw.status_lbl.cget('fg'), colors['ok'])
                            self.assertIsNone(dw.countdown_job)
                            want_paid = ('Received 50.000đ! Thank you for supporting Arkysuite.'
                                         if lang == 'en' else 'Đã nhận 50.000đ! Cảm ơn bạn đã ủng hộ Arkysuite.')
                            self.assertEqual(dw.status_lbl.cget('text'), want_paid)
                            self.assertEqual(report.load_nickname(), 'TestNick')
                            dw.nick_var.set('')
                            dw.generate()
                            deadline = time.monotonic() + 5
                            while dw.gen_btn.cget('state') != 'normal' and time.monotonic() < deadline:
                                root.update()
                                time.sleep(0.02)
                            self.assertEqual(report.load_nickname(), '')
                        finally:
                            dw.close()
        finally:
            srv.shutdown()
            srv.server_close()
            root.destroy()


if __name__ == '__main__':
    unittest.main()
