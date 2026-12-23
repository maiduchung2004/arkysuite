"""Gửi Báo lỗi / Góp ý trong app (shared/report.py, specs/SPEC_FEEDBACK.md): form (ô bắt buộc / không bắt buộc), thân
POST đúng hợp đồng, tải file lên, mọi nhánh lỗi giữ chữ đã gõ, gửi lại chỉ tải file, mã hết hạn thì gửi lại từ đầu, bản
chạy từ mã nguồn không gửi, chữ tiếng Việt / tiếng Anh đủ khoá.
Chỉ gửi tới một máy chủ giả cục bộ (http.server trên 127.0.0.1, kiểm như Worker arkysuite-feedback: analytics/feedback.js),
không bao giờ tới chỗ thật. Không mở trình duyệt, không đụng clipboard, dữ liệu ở thư mục tạm (TkCase của test_report).
Chạy: python tests/test_report_send.py (từ thư mục arkysuite)."""
import http.server
import json
import os
import re
import socket
import string
import struct
import sys
import threading
import time
import tkinter as tk
import unittest
import zipfile
import zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
sys.path.append(HERE)
import report  # noqa: E402
import support  # noqa: E402
import theme  # noqa: E402
from test_report import TOOL, TkCase, make_ctx, press  # noqa: E402

REAL_FEEDBACK_URL = report.feedback_url
FIELDS = ('kind', 'summary', 'text', 'contact', 'tool', 'platform', 'version', 'details', 'has_file')
TOOLS = {'secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth', 'draft-helper', 'gear-check', 'hub'}
CROCKFORD = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
SPEC = {
    'summary': ('Tóm tắt', 'Summary'),
    'what': ('Chuyện gì đã xảy ra? (không bắt buộc)', 'What happened? (optional)'),
    'what_hint': ('Bạn đang làm gì, tool làm gì khác với mong đợi',
                  'What you were doing, and what the tool did differently than expected'),
    'idea_box': ('Góp ý của bạn', 'Your feedback'),
    'attach': ('Gửi kèm file báo lỗi', 'Attach the report file'),
    'file_drafts': ('Kèm ảnh lượt draft đã lưu (đã che tên hai người chơi)',
                    "Add recorded draft pictures (both players' names hidden)"),
    'shots_title': ('Ảnh sẽ gửi ({n}), đã che tên người chơi', 'Pictures to send ({n}), player names hidden'),
    'shots_look': ('Hãy xem hết các ảnh trước khi gửi.', 'Look at every picture before sending.'),
    'shots_too_big': ('Ảnh quá lớn ({size} MB, tối đa 9 MB). Bỏ bớt ảnh rồi gửi lại.',
                      'The pictures are too big ({size} MB, up to 9 MB). Remove some, then send again.'),
    'shots_paused': ('Chỗ nhận báo lỗi đang tạm nghỉ. Hãy thử lại sau.', 'Reports are paused for now. Try again later.'),
    'shots_not_sent': ('Không gửi được (mã {code}). Hãy gửi lại.', 'Could not send (code {code}). Send again.'),
    'shots_summary': ('Ảnh tool đọc chưa chắc', 'Pictures the tool was unsure about'),
    'shots_none': ('Không còn ảnh nào để gửi.', 'There are no pictures left to send.'),
    'shots_preparing': ('Đang chuẩn bị ảnh…', 'Preparing the pictures…'),
    'shots_failed': ('Không mở được ảnh đã lưu.', 'The saved pictures could not be opened.'),
    'shot_remove': ('Bỏ', 'Remove'), 'shot_add': ('Thêm lại', 'Add back'),
    'tip_shot_open': ('Bấm để xem lớn', 'Click to enlarge'),
    'github_no_shots': ('File cho GitHub không có ảnh draft.', 'The file for GitHub has no draft pictures.'),
    'attach_note': ('log, cài đặt, thông tin máy; đã che tên người dùng, tên máy',
                    'logs, settings, device info; user and computer names hidden'),
    'contact': ('Email để tác giả trả lời (không bắt buộc)', 'Email for a reply (optional)'),
    'private_note': ('Chỉ tác giả đọc được, không công khai. Phiên bản và thông tin máy được gửi kèm, không cần ghi.',
                     'Only the developer reads it; it is not public. The version and device info are sent with it, no need '
                     'to write them.'),
    'private_note_idea': ('Chỉ tác giả đọc được, không công khai.', 'Only the developer reads it; it is not public.'),
    'send': ('Gửi', 'Send'), 'send_again': ('Gửi lại', 'Send again'), 'cancel': ('Huỷ', 'Cancel'),
    'sending': ('Đang gửi…', 'Sending…'), 'uploading': ('Đang tải file lên… {pct}%', 'Uploading the file… {pct}%'),
    'need_summary': ('Hãy viết tóm tắt lỗi.', 'Please write a short summary.'),
    'need_idea': ('Hãy viết góp ý của bạn.', 'Please write your feedback.'),
    'sent': ('Đã gửi. Mã: {id}', 'Sent. Reference: {id}'),
    'sent_note': ('Cảm ơn bạn! Tác giả đọc mọi báo lỗi và góp ý. Giữ mã này để xem trạng thái và câu trả lời. Nếu bạn để '
                  'email, tác giả có thể trả lời qua email.',
                  'Thank you! Every report and idea is read. Keep this reference to check its status and any reply. If you left '
                  'an email, the developer may reply by email.'),
    'copy_id': ('Chép mã', 'Copy reference'), 'copied': ('Đã chép', 'Copied'), 'check_status': ('Xem trạng thái', 'Check status'),
    'github_bug': ('Báo công khai trên GitHub', 'Report publicly on GitHub'),
    'github_idea': ('Góp ý công khai trên GitHub', 'Post publicly on GitHub'),
    'no_connection': ('Không gửi được: không có kết nối mạng. Kiểm tra mạng rồi bấm Gửi lại.',
                      'Could not send: no internet connection. Check your connection, then press Send again.'),
    'too_many_reports': ('Đang có quá nhiều báo lỗi từ mạng này. Đợi vài phút rồi gửi lại.',
                         'Too many reports from this network. Wait a few minutes, then send again.'),
    'reports_paused': ('Chỗ nhận báo lỗi đang tạm nghỉ. Thử lại sau, hoặc báo trên GitHub.',
                       'Reports are paused for now. Try again later, or report on GitHub.'),
    'file_too_big': ('File báo lỗi quá lớn ({size} MB, tối đa 9 MB). Bỏ tích ảnh rồi gửi lại.',
                     'The report file is too big ({size} MB, up to 9 MB). Untick the screenshots, then send again.'),
    'not_sent_code': ('Không gửi được (mã {code}). Gửi lại, hoặc báo trên GitHub.',
                      'Could not send (code {code}). Send again, or report on GitHub.'),
    'test_builds_not_sent': ('Bản thử nghiệm không gửi báo lỗi. Hãy báo trên GitHub.',
                             'Test builds do not send reports. Please report on GitHub.'),
}


def check(e):
    """Như check() của analytics/feedback.js: đúng 9 trường, đúng kiểu, đúng giới hạn; sai thì None (máy chủ trả 400)."""
    if not isinstance(e, dict) or set(e) != set(FIELDS):
        return None
    if not all(isinstance(e[k], bool) if k == 'has_file' else isinstance(e[k], str) for k in FIELDS):
        return None
    bug = e['kind'] == 'bug'
    if not bug and e['kind'] != 'idea':
        return None
    summary = e['summary'].strip()
    if (not 1 <= len(summary) <= 120) if bug else e['summary'] != '':
        return None
    if len(e['text']) > 4000 or (not bug and not e['text'].strip()):
        return None
    if len(e['contact']) > 200 or len(e['details']) > 4000:
        return None
    if e['tool'] not in TOOLS or e['platform'] not in ('pc', 'android') or not re.fullmatch(r'1\.\d{1,5}\.\d{1,5}', e['version']) \
            or (not bug and e['has_file']):
        return None
    return e


class FakeFeedback(http.server.ThreadingHTTPServer):
    """Máy chủ giả của arkysuite-feedback trên 127.0.0.1 (cổng tự chọn). Ghi lại mọi yêu cầu (`requests`: phương thức,
    đường dẫn, header, thân). `plan['post']` / `plan['put']`: các mã trả về trước (lấy lần lượt), sau đó kiểm và trả lời
    như máy chủ thật. `post_body`: thân thay cho phản hồi 201 (phản hồi hỏng)."""
    daemon_threads = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), Handler)
        self.requests, self.plan, self.post_body = [], {'post': [], 'put': []}, None
        self.reports, self.files, self.count, self.lose_answers = {}, {}, 0, []
        self.lock = threading.Lock()

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server_address[1]}'

    def new_id(self):
        self.count += 1
        n = self.count * 7919 + 12345
        s = ''.join(CROCKFORD[(n >> (5 * i)) & 31] for i in range(8))
        return s[:4] + '-' + s[4:]

    def posts(self):
        return [r for r in self.requests if r['method'] == 'POST']

    def puts(self):
        return [r for r in self.requests if r['method'] == 'PUT']


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b''
        self.send_response(code)
        self.send_header('Cache-Control', 'no-store')
        if code in (301, 302, 307, 308):
            self.send_header('Location', 'http://127.0.0.1:9/elsewhere')
        if data:
            self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read(self, limit):
        length = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(min(length, limit + 1)) if length else b''

    def do_POST(self):
        s = self.server
        body = self.read(100_000)
        with s.lock:
            s.requests.append({'method': 'POST', 'path': self.path, 'headers': dict(self.headers), 'body': body})
            forced = s.plan['post'].pop(0) if s.plan['post'] else None
        if self.path != '/v1/feedback':
            return self.reply(404)
        if forced:
            return self.reply(forced)
        if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
            return self.reply(400)
        if len(body) > 32768:
            return self.reply(413)
        try:
            e = check(json.loads(body.decode('utf-8')))
        except ValueError:
            e = None
        if e is None:
            return self.reply(400)
        if s.post_body is not None:
            return self.reply(201, s.post_body)
        with s.lock:
            ref = s.new_id()
            token = os.urandom(32).hex() if e['has_file'] else None
            s.reports[ref] = {'payload': e, 'token': token}
        self.reply(201, {'id': ref, 'upload': token} if token else {'id': ref})

    def do_PUT(self):
        s = self.server
        m = re.fullmatch(r'/v1/feedback/([0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4})/file', self.path)
        declared = self.headers.get('Content-Length')
        body = self.read(9_000_000) if declared and declared.isdigit() else b''
        with s.lock:
            s.requests.append({'method': 'PUT', 'path': self.path, 'headers': dict(self.headers), 'body': body})
            forced = s.plan['put'].pop(0) if s.plan['put'] else None
        if not m:
            return self.reply(404)
        if forced:
            return self.reply(forced)
        if not (declared or '').isdigit():
            return self.reply(411)
        if int(declared) > 9_000_000:
            return self.reply(413)
        if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/zip':
            return self.reply(415)
        auth = re.fullmatch(r'Bearer ([0-9a-f]{64})', self.headers.get('Authorization') or '')
        with s.lock:
            lost = s.lose_answers and s.lose_answers.pop()
            row = s.reports.get(m.group(1))
            if row is None:
                return self.reply(404)
            if m.group(1) in s.files:
                return self.reply(409)
            if not auth or auth.group(1) != row['token']:
                return self.reply(401)
            if len(body) != int(declared) or body[:4] != b'PK\x03\x04':
                return self.reply(415)
            s.files[m.group(1)] = body
        if lost:
            return self.connection.close()
        self.reply(204)


def closed_port():
    """Một cổng cục bộ không có ai nghe (gửi tới đó: không kết nối được)."""
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class SendCase(TkCase):
    """TkCase + máy chủ giả; report.feedback_url trả địa chỉ máy chủ giả (self.base)."""

    def setUp(self):
        super().setUp()
        self.server = FakeFeedback()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = self.server.url
        p = mock.patch.object(report, 'feedback_url', lambda: self.base)
        p.start()
        self.addCleanup(p.stop)

    def job_ctx(self):
        return make_ctx(self.data, make_file=self.files, version='1.9.1')

    def form(self, kind='bug', lang='en', summary='Gold not read', what='It stopped at the shop.\nTwice.',
             contact='me@example.com', idea='', **over):
        over.setdefault('version', '1.9.1')
        over.setdefault('make_file', self.files)
        rw = self.open(kind, lang=lang, **over)
        typed = {'summary': summary, 'what': what, 'contact': contact} if kind == 'bug' else {'idea': idea, 'contact': contact}
        for name, value in typed.items():
            w = rw.widgets[name]
            if hasattr(w, 'var'):
                w.var.set(value)
            else:
                w.insert('1.0', value)
        self.root.update()
        return rw

    def typed(self, rw):
        names = ('summary', 'what', 'contact') if rw.kind == 'bug' else ('idea', 'contact')
        return {n: rw.value(n) for n in names}

    def press_send(self, rw):
        rw.widgets['send'].invoke()
        self.assertTrue(self.pump(lambda: rw.send_job is None and rw.file_job is None, 20), f'gửi chưa xong: {self.status(rw)!r}')
        self.root.update()

    def status(self, rw):
        return rw.status.cget('text') if rw.status.winfo_exists() and rw.status.winfo_manager() else None


class PayloadTest(SendCase):
    def test_bug_with_file_follows_the_contract(self):
        rw = self.form(summary='  Gold not read  ', contact=' me@example.com ', pictures='game')
        self.press_send(rw)
        self.assertEqual(len(self.server.posts()), 1)
        post = self.server.posts()[0]
        self.assertEqual(post['headers']['Content-Type'], 'application/json')
        self.assertLessEqual(len(post['body']), report.BODY_MAX)
        payload = json.loads(post['body'].decode('utf-8'))
        self.assertEqual(list(payload), list(FIELDS))
        self.assertEqual(payload, {'kind': 'bug', 'summary': 'Gold not read', 'text': 'It stopped at the shop.\nTwice.',
                                   'contact': 'me@example.com', 'tool': 'secret-shop', 'platform': 'pc', 'version': '1.9.1',
                                   'details': rw.details, 'has_file': True})
        self.assertIsNotNone(check(payload))
        ref = next(iter(self.server.reports))
        put = self.server.puts()[0]
        self.assertEqual(put['path'], f'/v1/feedback/{ref}/file')
        self.assertEqual(put['headers']['Content-Type'], 'application/zip')
        self.assertEqual(put['headers']['Authorization'], 'Bearer ' + self.server.reports[ref]['token'])
        self.assertEqual(int(put['headers']['Content-Length']), len(put['body']))
        self.assertNotIn('Transfer-Encoding', put['headers'])
        with open(rw.file, 'rb') as f:
            self.assertEqual(self.server.files[ref], f.read())
        with zipfile.ZipFile(rw.file) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log'])
            self.assertEqual(z.read('details.txt').decode('utf-8'), report.full_text(self.ctx, 'en'))
        w = rw.widgets
        self.assertEqual(w['sent'].cget('text'), report.text('sent', 'en', id=ref))
        self.assertEqual(w['sent_note'].cget('text'), report.text('sent_note', 'en'))
        self.assertFalse({'summary', 'send', 'github'} & set(w))
        self.assertIs(rw.main, w['close'])
        w['copy_id'].invoke()
        self.assertEqual(self.copied, [ref])
        self.assertEqual(w['copy_id'].cget('text'), report.text('copied', 'en'))
        w['close'].invoke()
        self.assertIsNone(report.window('secret-shop'))
        self.assertEqual(self.opened, [])

    def test_pictures_when_ticked(self):
        rw = self.form(pictures='game')
        rw.widgets['file_pictures'].check.toggle()
        self.press_send(rw)
        with zipfile.ZipFile(rw.file) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log', 'logs/shot.png'])
        self.assertIn('sent', rw.widgets)

    def test_without_the_file(self):
        rw = self.form(summary='Crash', what='', contact='')
        rw.widgets['attach'].check.toggle()
        self.assertFalse(rw.attach.get())
        self.press_send(rw)
        payload = json.loads(self.server.posts()[0]['body'])
        self.assertEqual((payload['text'], payload['contact'], payload['has_file'], payload['details']),
                         ('', '', False, rw.details))
        self.assertEqual(self.server.puts(), [])
        self.assertIn('sent', rw.widgets)

    def test_feedback_has_no_file_and_no_details(self):
        for lang in ('en', 'vi'):
            rw = self.form('idea', lang=lang, idea='Thêm nút dừng nhanh, cảm ơn!', contact='')
            self.assertFalse({'summary', 'what', 'attach', 'details_box', 'file_pictures'} & set(rw.widgets))
            self.assertEqual(rw.widgets['private_note'].cget('text'), report.text('private_note_idea', lang))
            self.press_send(rw)
            payload = json.loads(self.server.posts()[-1]['body'].decode('utf-8'))
            self.assertEqual(payload, {'kind': 'idea', 'summary': '', 'text': 'Thêm nút dừng nhanh, cảm ơn!', 'contact': '',
                                       'tool': 'secret-shop', 'platform': 'pc', 'version': '1.9.1', 'details': '',
                                       'has_file': False})
            self.assertIn('Thêm nút'.encode('utf-8'), self.server.posts()[-1]['body'])
            self.assertIn('sent', rw.widgets)
            rw.close()
        self.assertEqual(self.server.puts(), [])

    def test_tool_key_and_version(self):
        rw = self.form(key='hub', tool='Arkysuite', version='v1.10.2')
        self.press_send(rw)
        payload = json.loads(self.server.posts()[0]['body'])
        self.assertEqual((payload['tool'], payload['version']), ('hub', '1.10.2'))

    def test_upload_progress(self):
        state = {'accepted': None}
        job = {'kind': 'bug', 'ctx': self.job_ctx(), 'summary': 'x', 'text': '', 'contact': '',
               'details': 'd', 'attach': True, 'pictures': True, 'lang': 'en', 'full': 'full'}
        seen = []
        real = report._Upload.read

        def read(upload, size=-1):
            out = real(upload, size)
            seen.append(upload.sent)
            return out
        with mock.patch.object(report, 'UPLOAD_BLOCK', 1000), mock.patch.object(report._Upload, 'read', read):
            ref = report.deliver(self.base, job, state)
        self.assertTrue(report.REFERENCE.fullmatch(ref))
        self.assertEqual(state['pct'], 100)
        self.assertGreater(len(seen), 2)

    def test_file_error_stops_the_send(self):
        def unreadable(ctx, pictures, lang='en', details=None, shots=None):
            return os.path.join(self.tmp, 'gone.zip')
        for lang in ('en', 'vi'):
            for broken, name in ((mock.Mock(side_effect=PermissionError('denied')), 'PermissionError: denied'),
                                 (unreadable, 'FileNotFoundError: ')):
                with self.subTest(lang=lang, name=name):
                    self.server.requests.clear()
                    rw = self.form(lang=lang)
                    before = self.typed(rw)
                    with mock.patch.object(report, 'make_zip', broken):
                        self.press_send(rw)
                    self.assertEqual(self.server.requests, [])
                    self.assertNotIn('sent', rw.widgets)
                    self.assertIn(name, self.status(rw))
                    self.assertTrue(self.status(rw).startswith(report.text('file_not_made', lang).split('{')[0]))
                    self.assertEqual((self.typed(rw), rw.data, rw.accepted), (before, None, None))
                    rw.widgets['attach'].check.toggle()
                    self.assertFalse(rw.attach.get())
                    self.press_send(rw)
                    self.assertFalse(json.loads(self.server.posts()[0]['body'])['has_file'])
                    self.assertEqual(self.server.puts(), [])
                    self.assertIn('sent', rw.widgets)
                    rw.close()

    def test_a_long_file_error_keeps_the_buttons_on_screen(self):
        path = 'C:\\Users\\Nguyen Van A\\AppData\\Local\\Arkysuite\\auto-repeat-battle\\logs\\app.log'
        broken = mock.Mock(side_effect=PermissionError(13, 'Permission denied', path))
        old = self.root.tk.call('tk', 'scaling')
        self.addCleanup(self.root.tk.call, 'tk', 'scaling', old)
        for scale, area in ((1, (0, 0, 1366, 720)), (1.5, (0, 0, 1920, 1008))):
            self.root.tk.call('tk', 'scaling', scale * 96 / 72)
            for lang in ('en', 'vi'):
                for opened in (False, True):
                    with self.subTest(scale=scale, lang=lang, details=opened), \
                            mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda w, a=area: a)):
                        rw = self.form(lang=lang, make_file=broken, latest=lambda: 'v1.99.0')
                        if opened:
                            press(rw.widgets['details_toggle'], '<Button-1>')
                        rw.win.geometry(f'+100+{area[3] - rw.win.winfo_reqheight() - rw.px(40)}')
                        self.root.update()
                        self.press_send(rw)
                        self.assertIn('PermissionError: Permission denied: app.log', self.status(rw))
                        self.assertNotIn('Nguyen', self.status(rw))
                        y = int(re.findall(r'[+-]\d+', rw.win.geometry())[-1])
                        self.assertGreaterEqual(y, 0)
                        self.assertLessEqual(y + rw.win.winfo_reqheight() + rw.px(40), area[3])
                        with mock.patch.object(rw, 'keep_on_screen') as kept:
                            rw.show_status(self.status(rw), bad=True)
                            kept.assert_not_called()
                        rw.close()

    def test_body_limit_cuts_details_first(self):
        ctx = {'key': 'gear-check', 'version': '1.9.1'}
        text_vi = 'ệ' * 4000
        details_vi = 'đ' * 4000
        full = report.feedback_payload('bug', ctx, 't' * 120, text_vi, 'c' * 200, details_vi, True)
        self.assertEqual((full['text'], full['details']), (text_vi, details_vi))
        self.assertLessEqual(len(report._body(full)), report.BODY_MAX)
        self.assertIsNotNone(check(full))
        ref, _ = report.post_feedback(self.base, full)
        self.assertTrue(report.REFERENCE.fullmatch(ref))
        ctrl_text = '\u0001' * 4000
        ctrl_details = '\u0001' * 4000
        p = report.feedback_payload('bug', ctx, 'Tóm tắt', ctrl_text, 'a@b.c', ctrl_details, True)
        self.assertLessEqual(len(report._body(p)), report.BODY_MAX)
        self.assertEqual(p['text'], ctrl_text)
        self.assertLess(len(p['details']), len(ctrl_details))
        with mock.patch.object(report, 'BODY_MAX', 8192):
            p_small = report.feedback_payload('bug', ctx, 'Tóm tắt', text_vi, 'a@b.c', 'd' * 1200, True)
            self.assertLessEqual(len(report._body(p_small)), 8192)
            self.assertEqual(p_small['details'], '')
            self.assertTrue(text_vi.startswith(p_small['text']) and len(p_small['text']) > 2000)
        p = report.feedback_payload('bug', ctx, 'Tóm tắt', 'ngắn', '', 'd' * 5000, False)
        self.assertEqual((p['details'], p['text']), ('d' * 4000, 'ngắn'))
        self.assertIsNotNone(check(p))



class StatusPageTest(SendCase):
    PAGE = 'https://arkysuite-feedback.maiduchung2004.workers.dev/status'

    def test_check_status_from_the_sent_panel(self):
        for lang in ('en', 'vi'):
            rw = self.form(lang=lang, summary='Crash', what='', contact='')
            rw.attach.set(False)
            self.press_send(rw)
            ref, w = rw.ref, rw.widgets
            self.assertEqual([w[k].cget('text') for k in ('check_status', 'copy_id', 'close')],
                             [report.text(k, lang) for k in ('check_status', 'copy_id', 'close')])
            row = w['close'].master.master
            self.assertLessEqual(row.winfo_reqwidth(), rw.inner)
            self.assertIs(rw.main, w['close'])
            w['check_status'].invoke()
            self.assertEqual((self.opened, self.copied, self.status(rw)), ([f'{self.PAGE}#{ref}'], [], None))
            self.browser_ok = False
            w['check_status'].invoke()
            self.assertEqual((self.copied, self.status(rw)), ([f'{self.PAGE}#{ref}'], report.text('no_browser_link_copied', lang)))
            self.browser_ok = True
            w['check_status'].invoke()
            self.assertIsNone(self.status(rw))
            self.assertTrue(rw.win.winfo_exists())
            rw.close()
            del self.opened[:], self.copied[:]

    def test_check_a_report_from_the_menu(self):
        button = tk.Button(self.root)
        calls, warned = [], []
        with mock.patch.object(tk.Menu, 'tk_popup', lambda *a: None), \
                mock.patch.object(support.messagebox, 'showwarning', lambda title, message, **kw: warned.append(message)):
            for lang, labels in (('en', ['Report a problem…', 'Send feedback…', 'Check a report…']),
                                 ('vi', ['Báo lỗi…', 'Góp ý…', 'Tra cứu báo cáo…'])):
                menu = support.report_menu(button, theme.PALETTES['dark'], lang, calls.append)
                self.assertEqual([menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)], labels)
                self.browser_ok = True
                menu.invoke(2)
                self.assertEqual((self.opened, self.copied, warned), ([self.PAGE], [], []))
                self.browser_ok = False
                menu.invoke(2)
                self.assertEqual((self.copied, warned), ([self.PAGE], [report.text('no_browser_link_copied', lang)]))
                del self.opened[:], self.copied[:], warned[:]
        self.assertEqual(calls, [])


class FormTest(SendCase):
    def test_required_fields(self):
        for lang in ('en', 'vi'):
            rw = self.form(lang=lang, summary='   ', what='Chuyện dài', contact='x@y.z')
            self.press_send(rw)
            need = rw.widgets['summary_need']
            self.assertEqual((need.winfo_manager(), need.cget('text')), ('pack', report.text('need_summary', lang)))
            self.assertEqual(self.typed(rw), {'summary': '   ', 'what': 'Chuyện dài', 'contact': 'x@y.z'})
            rw.widgets['summary'].var.set('Có tóm tắt')
            self.press_send(rw)
            self.assertIn('sent', rw.widgets)
            rw.close()
            rw = self.form('idea', lang=lang, idea='\n  \n', contact='')
            self.press_send(rw)
            need = rw.widgets['idea_need']
            self.assertEqual((need.winfo_manager(), need.cget('text')), ('pack', report.text('need_idea', lang)))
            rw.close()
        self.assertEqual(len(self.server.requests), 4)

    def test_limits(self):
        rw = self.form(summary='s' * 200, contact='c' * 300)
        self.assertEqual((len(rw.value('summary')), len(rw.value('contact'))), (report.MAX_SUMMARY, report.MAX_CONTACT))
        rw.widgets['what'].insert('end', 'w' * 5000)
        self.root.update()
        self.assertEqual(len(rw.value('what')), report.MAX_TEXT)

    def test_hint_is_never_sent(self):
        rw = self.form(what='')
        hint = rw.widgets['what_hint']
        self.assertEqual((hint.cget('text'), hint.winfo_manager()), (report.text('what_hint', 'en'), 'place'))
        self.assertEqual(rw.value('what'), '')
        rw.widgets['what'].insert('1.0', 'a')
        self.root.update()
        self.assertEqual(hint.winfo_manager(), '')
        rw.widgets['what'].delete('1.0', 'end')
        self.root.update()
        self.assertEqual(hint.winfo_manager(), 'place')
        self.press_send(rw)
        self.assertEqual(json.loads(self.server.posts()[0]['body'])['text'], '')

    def test_enter_in_the_text_box_does_not_send(self):
        rw = self.form()
        rw.opened -= 1
        rw.widgets['what'].focus_force()
        self.root.update()
        with mock.patch.object(rw.win, 'focus_get', lambda: rw.widgets['what']):
            rw.enter()
        self.assertIsNone(rw.send_job)
        self.assertEqual(self.server.requests, [])
        with mock.patch.object(rw.win, 'focus_get', lambda: rw.widgets['summary']):
            rw.enter()
        self.assertTrue(self.pump(lambda: 'sent' in rw.widgets, 20))

    def test_sending_state_and_cancel(self):
        gate = threading.Event()
        real = report.post_feedback

        def slow(base, payload):
            gate.wait(10)
            return real(base, payload)
        rw = self.form(lang='vi')
        with mock.patch.object(report, 'post_feedback', slow):
            rw.widgets['send'].invoke()
            self.root.update()
            self.assertEqual(str(rw.widgets['send'].cget('state')), 'disabled')
            self.assertEqual(str(rw.widgets['send'].cget('bg')), rw.c['panel'])
            self.assertEqual(self.status(rw), report.text('sending', 'vi'))
            self.assertEqual(str(rw.widgets['cancel'].cget('state')), 'normal')
            rw.widgets['cancel'].invoke()
            self.assertFalse(rw.win.winfo_exists())
            self.assertTrue(rw.cancel.is_set())
            gate.set()
            time.sleep(0.5)
            self.root.update()
        self.assertEqual(self.server.files, {})

    def test_cancel_stops_the_upload(self):
        state, calls = {'accepted': None}, []
        job = {'kind': 'bug', 'ctx': self.job_ctx(), 'summary': 'x', 'text': '', 'contact': '', 'details': 'd',
               'attach': True, 'pictures': False, 'lang': 'en', 'full': 'full'}

        def cancelled():
            calls.append(1)
            return state.get('accepted') is not None
        with self.assertRaises(report.Cancelled):
            report.deliver(self.base, job, state, cancelled)
        self.assertEqual(len(self.server.posts()), 1)
        self.assertEqual(self.server.files, {})


class ErrorTest(SendCase):
    def check_error(self, rw, want, lang='en'):
        before = self.typed(rw)
        self.press_send(rw)
        self.assertEqual(self.status(rw), want)
        self.assertEqual(rw.status.cget('fg'), TOOL['dark']['bad'])
        self.assertEqual(self.typed(rw), before)
        self.assertEqual(rw.widgets['send'].cget('text'), report.text('send_again', lang))
        self.assertEqual(str(rw.widgets['send'].cget('state')), 'normal')
        self.assertEqual(str(rw.widgets['send'].cget('bg')), rw.c['accent'])
        self.assertIn('github', rw.widgets)
        self.assertNotIn('sent', rw.widgets)

    def test_each_error_keeps_the_text(self):
        for lang in ('en', 'vi'):
            for kind in ('bug', 'idea'):
                for code, key, kw in ((429, 'too_many_reports', {}), (503, 'reports_paused', {}),
                                      (500, 'not_sent_code', {'code': 500}), (400, 'not_sent_code', {'code': 400}),
                                      (413, 'not_sent_code', {'code': 413}),
                                      (302, 'not_sent_code', {'code': 302})):
                    with self.subTest(lang=lang, kind=kind, code=code):
                        self.server.plan['post'] = [code]
                        rw = self.form(kind, lang=lang, idea='Ý tưởng')
                        self.check_error(rw, report.text(key, lang, **kw), lang)
                        rw.close()

    def test_offline(self):
        self.base = f'http://127.0.0.1:{closed_port()}'
        for lang in ('en', 'vi'):
            rw = self.form(lang=lang)
            self.check_error(rw, report.text('no_connection', lang), lang)
            rw.close()

    def test_broken_answer(self):
        for body in (b'not json', b'{"id": "bad"}', b'[1]', json.dumps({'id': 'K7P2-9QXD'}).encode()):
            with self.subTest(body=body):
                self.server.post_body = body
                rw = self.form()
                self.check_error(rw, report.text('not_sent_code', 'en', code=201))
                rw.close()

    def test_unexpected_error_never_sticks(self):
        rw = self.form()
        with mock.patch.object(report, 'post_feedback', side_effect=RuntimeError('boom')):
            self.check_error(rw, report.text('not_sent_code', 'en', code='RuntimeError'))

    def test_retry_uploads_the_file_only(self):
        self.server.plan['put'] = [500]
        rw = self.form(lang='vi')
        self.check_error(rw, report.text('not_sent_code', 'vi', code=500), 'vi')
        self.assertIsNotNone(rw.accepted)
        with mock.patch.object(report, 'make_zip', side_effect=AssertionError('a second file')):
            self.press_send(rw)
        self.assertEqual((len(self.server.posts()), len(self.server.puts())), (1, 2))
        ref = next(iter(self.server.reports))
        self.assertEqual({p['path'] for p in self.server.puts()}, {f'/v1/feedback/{ref}/file'})
        self.assertIn(ref, self.server.files)
        self.assertEqual(self.server.puts()[0]['body'], self.server.puts()[1]['body'])
        self.assertEqual(rw.widgets['sent'].cget('text'), report.text('sent', 'vi', id=ref))

    def test_choice_is_fixed_once_the_text_is_accepted(self):
        """Máy chủ đã nhận file nhưng mất phản hồi: các ô tích tắt, Gửi lại tải đúng các byte cũ, 409 là đúng file đó."""
        for lang in ('en', 'vi'):
            for key in ('attach', 'file_pictures'):
                with self.subTest(lang=lang, key=key):
                    self.server.requests.clear()
                    self.server.lose_answers = [True]
                    rw = self.form(lang=lang, pictures='game')
                    rw.widgets['file_pictures'].check.toggle()
                    self.check_error(rw, report.text('no_connection', lang), lang)
                    ref = rw.accepted[0]
                    stored = self.server.files[ref]
                    for name in ('attach', 'file_pictures'):
                        self.assertFalse(rw.widgets[name].check.enabled, name)
                    rw.widgets[key].check.toggle()
                    self.assertTrue(rw.attach.get() and rw.pictures.get())
                    self.assertEqual(rw.widgets['attach_note'].cget('text'), report.text('file_fixed', lang))
                    self.press_send(rw)
                    self.assertEqual([p['body'] for p in self.server.puts()], [stored, stored])
                    self.assertEqual(len(self.server.posts()), 1)
                    self.assertEqual(rw.ref, ref)
                    rw.close()

    def test_choice_stays_open_while_nothing_was_accepted(self):
        self.server.plan['post'] = [500]
        rw = self.form(pictures='game')
        rw.widgets['file_pictures'].check.toggle()
        self.check_error(rw, report.text('not_sent_code', 'en', code=500))
        rw.widgets['file_pictures'].check.toggle()
        self.assertFalse(rw.pictures.get())
        self.press_send(rw)
        with zipfile.ZipFile(rw.file) as z:
            self.assertNotIn('logs/shot.png', z.namelist())
        self.assertIn('sent', rw.widgets)

    def test_a_file_the_server_refuses_never_asks_to_untick(self):
        self.server.plan['put'] = [413]
        rw = self.form(pictures='game')
        self.check_error(rw, report.text('not_sent_code', 'en', code=413))
        self.assertFalse(rw.widgets['attach'].check.enabled)

    def test_too_big_before_sending(self):
        rw = self.form()
        with mock.patch.object(report, 'MAX_ZIP', 10):
            self.press_send(rw)
        size = f'{max(0.1, os.path.getsize(rw.file) / 1_000_000):,.1f}'
        self.assertEqual(self.status(rw), report.text('file_too_big', 'en', size=size))
        self.assertEqual(self.server.requests, [])

    def test_expired_token_starts_over(self):
        for code in (401, 404):
            self.server.plan['put'] = [code]
            rw = self.form()
            self.check_error(rw, report.text('not_sent_code', 'en', code=code))
            self.assertIsNone(rw.accepted)
            self.assertFalse(rw.widgets['attach'].check.enabled, 'lần tải trước có thể đã tới máy chủ')
            posts = len(self.server.posts())
            self.press_send(rw)
            self.assertEqual(len(self.server.posts()), posts + 1)
            self.assertIn('sent', rw.widgets)
            rw.close()

    def test_retry_with_an_expired_reference_starts_over_at_once(self):
        """Gửi lại chỉ tải file nhưng mã cũ đã hết hạn (401 / 404): gửi lại từ đầu ngay trong lần bấm đó."""
        for code in (401, 404):
            self.server.plan['put'] = [500, code]
            rw = self.form()
            self.check_error(rw, report.text('not_sent_code', 'en', code=500))
            posts = len(self.server.posts())
            self.press_send(rw)
            self.assertEqual(len(self.server.posts()), posts + 1)
            self.assertIn('sent', rw.widgets)
            ref = rw.ref
            self.assertIn(ref, self.server.files)
            rw.close()

    def test_already_uploaded_counts_as_sent(self):
        self.server.plan['put'] = [409]
        rw = self.form()
        self.press_send(rw)
        self.assertIn('sent', rw.widgets)


def png(width, height, color):
    """PNG một màu, chỉ dùng thư viện có sẵn."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = (b'\0' + bytes(color) * width) * height
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


class ShotCase(SendCase):
    """Tool giả có ảnh tổng hợp: `decoded` ghi lại đúng các byte khung xem đã nhận, `done` ghi lại lời gọi shots_done."""
    SIZE = (1280, 720)

    def setUp(self):
        super().setUp()
        self.decoded, self.done, self.asked = [], [], []

    def decode(self, data, max_w, max_h):
        self.decoded.append((data, max_w, max_h))
        if data.startswith(b'bad'):
            raise ValueError('broken picture')
        w, h = self.SIZE
        scale = min(1, max_w / w, max_h / h)
        return png(int(w * scale), int(h * scale), (40, 90, 160))

    def shot(self, i, data=None):
        return report.Shot(f'draft-a/{i}.jpg', f'Not sure: Pick #{i}', f'drafts/1/{i}.jpg',
                           data or b'\xff\xd8' + bytes([i]) * 40 + os.urandom(3000), self.decode)

    def extra(self, ids):
        self.asked.append(list(ids))
        return [('drafts/1/doubts.json', json.dumps({'files': [i.rpartition('/')[2] for i in ids]}))]

    def make_files(self, pictures):
        self.assertFalse(pictures, 'ảnh gốc không bao giờ được hỏi tới')
        return self.files(False)[:1]

    def shot_ctx(self, **over):
        return dict(dict(version='1.9.1', key='draft-helper', tool='Draft Helper', make_file=self.make_files, pictures='drafts',
                         private_pictures=True, shots_extra=self.extra,
                         shots_done=lambda sent, removed: self.done.append((sent, removed))), **over)

    def offer(self, shots, lang='en', **over):
        self.ctx = make_ctx(self.data, **self.shot_ctx(**over))
        rw = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], lang, shots=shots).report
        self.root.update()
        return rw

    def tick(self, shots, lang='en', **over):
        rw = self.form(lang=lang, **self.shot_ctx(load_shots=lambda: shots, **over))
        rw.widgets['file_pictures'].check.toggle()
        self.assertTrue(self.pump(lambda: rw.load_job is None))
        return rw

    def state(self, rw, name='send'):
        return str(rw.widgets[name].cget('state'))

    def sent_zip(self):
        body = next(iter(self.server.files.values()))
        path = os.path.join(self.tmp, 'got.zip')
        with open(path, 'wb') as f:
            f.write(body)
        with zipfile.ZipFile(path) as z:
            return {n: z.read(n) for n in z.namelist()}


class OfferTest(ShotCase):
    """Cửa sổ gửi các ảnh tool đọc chưa chắc: open_report(shots=[...])."""

    def test_window(self):
        for lang in ('en', 'vi'):
            rw = self.offer([self.shot(1), self.shot(2)], lang)
            w = rw.widgets
            self.assertTrue(rw.offered)
            self.assertFalse({'github', 'file_pictures'} & set(w))
            self.assertEqual(rw.value('summary'), report.text('shots_summary', lang))
            self.assertEqual(w['shots_title'].cget('text'), report.text('shots_title', lang, n=2))
            self.assertEqual(w['shots_note'].cget('text'), report.text('shots_note', lang))
            self.assertEqual((w['shot_why'].cget('text'), w['shot_count'].cget('text')), ('Not sure: Pick #1', '1/2'))
            check_box = w['attach'].check
            check_box.toggle()
            self.assertTrue(rw.attach.get() and not check_box.enabled)
            self.assertEqual(w['details_toggle'].cget('text'), report.text('details_show', lang))
            rw.close()

    def test_words_hidden_but_never_anonymous(self):
        self.assertIn('đã che tên', report.text('shots_title', 'vi', n=1))
        self.assertIn('names hidden', report.text('shots_title', 'en', n=1))
        self.assertIn('nhờ các tướng', report.text('shots_note', 'vi'))
        self.assertIn('by its heroes', report.text('shots_note', 'en'))
        self.assertIn('Đã gửi thì không rút lại được.', report.text('shots_note', 'vi'))
        self.assertIn('Once sent, it cannot be taken back.', report.text('shots_note', 'en'))
        for value in report.TEXTS.values():
            self.assertNotRegex((value['en'] + value['vi']).lower(), 'anonym|ẩn danh')

    def test_send_waits_until_every_remaining_picture_was_shown(self):
        shots = [self.shot(i) for i in (1, 2, 3)]
        rw = self.offer(shots)
        look, height = rw.widgets['shots_look'], rw.body.winfo_reqheight()
        self.assertEqual((self.state(rw), look.winfo_manager()), ('disabled', 'pack'))
        rw.send()
        self.assertIsNone(rw.send_job)
        rw.widgets['shot_next'].invoke()
        self.assertEqual((self.state(rw), look.cget('text')), ('disabled', report.text('shots_look', 'en')))
        rw.widgets['shot_next'].invoke()
        self.root.update()
        self.assertEqual((self.state(rw), look.cget('text')), ('normal', ''))
        self.assertEqual(rw.body.winfo_reqheight(), height, 'nút Gửi không được nhảy chỗ khi vừa bật')
        self.assertEqual([d for d, _, _ in self.decoded], [s.data for s in shots])
        rw.widgets['shot_next'].invoke()
        self.assertEqual(rw.widgets['shot_count'].cget('text'), '1/3')
        self.press_send(rw)
        self.assertIn('sent', rw.widgets)

    def test_what_was_shown_is_what_is_sent(self):
        shots = [self.shot(i) for i in (1, 2, 3)]
        rw = self.offer(shots)
        rw.widgets['shot_next'].invoke()
        rw.widgets['shot_remove'].invoke()
        self.assertEqual(rw.widgets['shot_remove'].cget('text'), report.text('shot_add', 'en'))
        self.assertEqual(rw.widgets['shots_title'].cget('text'), report.text('shots_title', 'en', n=2))
        rw.widgets['shot_next'].invoke()
        self.press_send(rw)
        got = self.sent_zip()
        self.assertEqual(set(got), {'details.txt', 'logs/run.log', 'drafts/1/1.jpg', 'drafts/1/3.jpg', 'drafts/1/doubts.json'})
        shown = {d for d, _, _ in self.decoded}
        for i in (1, 3):
            self.assertEqual(got[f'drafts/1/{i}.jpg'], shots[i - 1].data)
            self.assertIn(got[f'drafts/1/{i}.jpg'], shown)
        self.assertEqual(json.loads(got['drafts/1/doubts.json']), {'files': ['1.jpg', '3.jpg']})
        self.assertFalse(any(shots[1].data in value for value in got.values()))
        self.assertEqual(self.done, [(['draft-a/1.jpg', 'draft-a/3.jpg'], ['draft-a/2.jpg'])])
        payload = json.loads(self.server.posts()[0]['body'])
        self.assertEqual((payload['kind'], payload['tool'], payload['has_file'], payload['summary']),
                         ('bug', 'draft-helper', True, report.text('shots_summary', 'en')))
        rw.close()
        self.assertEqual(len(self.done), 1)

    def test_removing_the_unseen_picture_enables_send(self):
        rw = self.offer([self.shot(1), self.shot(2, b'bad')])
        rw.widgets['shot_next'].invoke()
        self.assertEqual(self.state(rw), 'disabled', 'ảnh không mở được chưa tính là đã xem')
        rw.widgets['shot_remove'].invoke()
        self.assertEqual(self.state(rw), 'normal')
        rw.widgets['shot_remove'].invoke()
        self.assertEqual(self.state(rw), 'disabled')

    def test_a_picture_larger_than_its_frame_is_not_seen(self):
        rw = self.offer([report.Shot('a', 'x', 'drafts/1/a.jpg', b'abc', lambda data, w, h: png(w + 1, 4, (0, 0, 0)))])
        self.assertEqual(self.state(rw), 'disabled')

    def test_all_removed_sends_nothing(self):
        for lang in ('en', 'vi'):
            rw = self.offer([self.shot(1)], lang)
            rw.widgets['shot_remove'].invoke()
            self.press_send(rw)
            self.assertEqual((self.status(rw), rw.status.cget('fg')), (report.text('shots_none', lang), TOOL['dark']['bad']))
            rw.widgets['shot_remove'].invoke()
            self.assertIsNone(self.status(rw))
            rw.close()
        self.assertEqual(self.server.requests, [])

    def test_cancel_keeps_the_removed_choice(self):
        for how in (lambda rw: rw.widgets['cancel'].invoke(), lambda rw: press(rw.win, '<Escape>'), lambda rw: rw.win.destroy()):
            self.done.clear()
            rw = self.offer([self.shot(1), self.shot(2)])
            rw.widgets['shot_remove'].invoke()
            how(rw)
            self.assertEqual(self.done, [([], ['draft-a/1.jpg'])])

    def test_too_big_drops_nothing(self):
        shots = [self.shot(1), self.shot(2)]
        for lang in ('en', 'vi'):
            rw = self.offer(shots, lang)
            rw.widgets['shot_next'].invoke()
            with mock.patch.object(report, 'MAX_ZIP', 5000):
                self.press_send(rw)
            self.assertRegex(self.status(rw), '^' + re.escape(report.text('shots_too_big', lang)).replace(r'\{size\}', r'0\.1') + '$')
            self.assertEqual((self.server.requests, rw.data), ([], None))
            self.assertEqual(self.state(rw, 'shot_remove'), 'normal')
            rw.close()
            self.assertEqual(self.done.pop(), ([], []))

    def test_any_file_error_sends_nothing(self):
        for broken in ({'make_file': mock.Mock(side_effect=PermissionError('denied'))},
                       {'shots_extra': mock.Mock(side_effect=OSError('gone'))}):
            rw = self.offer([self.shot(1)], **broken)
            self.press_send(rw)
            self.assertIn(self.status(rw), [report.text('shots_not_sent', 'en', code=c) for c in ('PermissionError', 'OSError')])
            self.assertEqual(rw.widgets['send'].cget('text'), report.text('send_again', 'en'))
            self.assertEqual((self.server.requests, self.state(rw)), ([], 'normal'))
            rw.close()
            self.assertEqual(self.done.pop(), ([], []))

    def test_lost_answer_fixes_the_choice(self):
        self.server.lose_answers = [True]
        rw = self.offer([self.shot(1), self.shot(2)])
        rw.widgets['shot_next'].invoke()
        self.press_send(rw)
        self.assertEqual(self.status(rw), report.text('no_connection', 'en'))
        self.assertEqual((self.state(rw, 'shot_remove'), self.state(rw)), ('disabled', 'normal'))
        rw.widgets['shot_remove'].invoke()
        self.assertEqual(len(rw.viewer.kept()), 2)
        self.press_send(rw)
        first, second = self.server.puts()
        self.assertEqual(first['body'], second['body'])
        self.assertEqual((len(self.server.posts()), len(self.asked)), (1, 1))
        self.assertIn('sent', rw.widgets)
        self.assertEqual(self.done, [(['draft-a/1.jpg', 'draft-a/2.jpg'], [])])

    def test_closing_after_a_lost_answer_counts_as_sent(self):
        self.server.lose_answers = [True]
        rw = self.offer([self.shot(1), self.shot(2)])
        rw.widgets['shot_remove'].invoke()
        rw.widgets['shot_next'].invoke()
        self.press_send(rw)
        self.assertEqual(self.done, [])
        rw.close()
        self.assertEqual(self.done, [(['draft-a/2.jpg'], ['draft-a/1.jpg'])])

    def test_closing_during_the_upload_counts_as_sent(self):
        gate, started = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def slow(*args, **kw):
            started.set()
            gate.wait(10)
            raise report.Cancelled()
        rw = self.offer([self.shot(1)])
        with mock.patch.object(report, 'upload_file', slow):
            rw.widgets['send'].invoke()
            self.assertEqual(self.state(rw, 'shot_remove'), 'disabled')
            self.assertTrue(self.pump(started.is_set))
            rw.close()
        self.assertEqual(self.done, [(['draft-a/1.jpg'], [])])

    def test_no_status_text_names_github_or_a_tick_box(self):
        errors = [report.SendError(c) for c in (0, 400, 413, 429, 500, 503, 'ValueError')]
        errors += [report.SendError(c, 'file') for c in (401, 404, 413, 415, 429, 503)]
        errors += [report.SendError(413, 'file', 9_500_000), report.FileError(), RuntimeError('x')]
        for lang in ('en', 'vi'):
            for error in errors:
                shown = report.failure_text(error, lang, offered=True)
                self.assertNotRegex(shown.lower(), 'github|tick|tích', repr(error))
            self.base = None
            rw = self.offer([self.shot(1)], lang)
            rw.widgets['send'].invoke()
            self.assertEqual(self.status(rw), report.text('shots_test_build', lang))
            self.assertNotRegex(self.status(rw).lower(), 'github|tick|tích')
            rw.close()

    def test_enlarge(self):
        rw = self.offer([self.shot(1)])
        area = (0, 0, 1366, 728)
        with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget: area)):
            press(rw.widgets['shot_picture'], '<Button-1>')
            big = rw.viewer.big
            self.assertEqual(self.decoded[-1][0], rw.viewer.shots[0].data)
            self.assertLessEqual(big.image.width(), 1280)
            self.assertLessEqual(big.image.height() + rw.px(40), 728)
            self.assertGreater(big.image.width(), rw.viewer.width)
        press(big, '<Escape>')
        self.assertFalse(big.winfo_exists())
        self.assertTrue(rw.win.winfo_exists())

    def test_a_double_click_keeps_the_large_picture_open(self):
        rw = self.offer([self.shot(1)])
        press(rw.widgets['shot_picture'], '<Button-1>')
        big = rw.viewer.big
        press(big, '<Button-1>')
        self.assertTrue(big.winfo_exists())
        big.opened -= 2 * rw.viewer.CLICK_WAIT
        press(big, '<Button-1>')
        self.assertFalse(big.winfo_exists())
        self.assertTrue(rw.win.winfo_exists())

    def test_only_lifts_a_window_that_is_already_open(self):
        plain = self.form(**self.shot_ctx())
        rw = self.offer([self.shot(1)])
        self.assertIs(rw, plain)
        self.assertFalse(rw.offered)
        self.assertEqual(rw.value('summary'), 'Gold not read')
        rw.close()
        self.assertEqual(self.done, [])

    def test_at_most_six(self):
        rw = self.offer([self.shot(i) for i in range(1, 9)])
        self.assertEqual(rw.widgets['shots_title'].cget('text'), report.text('shots_title', 'en', n=6))
        rw.viewer.removed.update(range(6))
        rw.close()
        self.assertEqual(self.done, [([], [f'draft-a/{i}.jpg' for i in range(1, 7)])])

    def test_fits_the_screen_at_each_scale(self):
        old = self.root.tk.call('tk', 'scaling')
        long = report.Shot('a', 'Đọc hai lần khác nhau: Tướng bị ban của đối thủ (và 12 ô khác)', 'drafts/1/a.jpg', b'abc', self.decode)
        try:
            for scale, area in ((1, (0, 0, 1366, 720)), (1.25, (0, 0, 1920, 1020)), (1.5, (0, 0, 1920, 1008))):
                self.root.tk.call('tk', 'scaling', scale * 96 / 72)
                for lang in ('en', 'vi'):
                    for mode in ('offer', 'tick'):
                        with self.subTest(scale=scale, lang=lang, mode=mode), \
                                mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda w, a=area: a)):
                            rw = getattr(self, mode)([long, self.shot(2)], lang, latest=lambda: 'v1.99.0')
                            rw.widgets['shot_next'].invoke()
                            self.assertEqual(self.state(rw), 'normal')
                            press(rw.widgets['details_toggle'], '<Button-1>')
                            path = 'C:\\Users\\A\\AppData\\Local\\Arkysuite\\draft-helper\\logs\\drafts\\20261222_205612\\12_pick.jpg'
                            error = report.FileError()
                            error.__cause__ = PermissionError(13, 'Permission denied', path)
                            rw.show_status(report.text('sending', lang))
                            rw.show_failure(error)
                            self.assertFalse(rw.widgets['shots_look'].winfo_manager())
                            self.root.update()
                            x, y = map(int, re.findall(r'[+-]\d+', rw.win.geometry())[-2:])
                            self.assertGreaterEqual(min(x, y), 0)
                            self.assertLessEqual(x + rw.win.winfo_reqwidth(), area[2])
                            self.assertLessEqual(y + rw.win.winfo_reqheight() + rw.px(40), area[3])
                            self.assertGreaterEqual(rw.viewer.width, rw.px(600))
                            rw.close()
        finally:
            self.root.tk.call('tk', 'scaling', old)


class TickedShotsTest(ShotCase):
    """Ô tích ảnh của tool có load_shots: cùng khung xem, chỉ các ảnh đã xem được gửi."""

    def test_ticked_pictures_are_shown_then_sent(self):
        shots = [self.shot(1), self.shot(2)]
        gate = threading.Event()
        rw = self.form(lang='vi', **self.shot_ctx(load_shots=lambda: gate.wait(10) and shots))
        self.assertEqual(rw.widgets['file_pictures'].check.label.cget('text'), report.text('file_drafts', 'vi'))
        self.assertEqual(self.state(rw), 'normal')
        rw.widgets['file_pictures'].check.toggle()
        self.assertEqual((self.state(rw), self.status(rw)), ('disabled', report.text('shots_preparing', 'vi')))
        gate.set()
        self.assertTrue(self.pump(lambda: rw.load_job is None))
        self.assertIsNone(self.status(rw))
        self.assertEqual((self.state(rw), rw.viewer.frame.winfo_manager()), ('disabled', 'pack'))
        rw.widgets['shot_next'].invoke()
        self.assertEqual(self.state(rw), 'normal')
        self.press_send(rw)
        got = self.sent_zip()
        self.assertEqual({n for n in got if n.startswith('drafts/')}, {'drafts/1/1.jpg', 'drafts/1/2.jpg', 'drafts/1/doubts.json'})
        self.assertEqual([got[s.arc] for s in shots], [s.data for s in shots])
        self.assertEqual(self.done, [(['draft-a/1.jpg', 'draft-a/2.jpg'], [])])

    def test_untick_hides_them_and_sends_no_picture(self):
        rw = self.tick([self.shot(1), self.shot(2)])
        rw.widgets['shot_remove'].invoke()
        rw.widgets['file_pictures'].check.toggle()
        self.assertEqual((rw.viewer.frame.winfo_manager(), self.state(rw), rw.widgets['shots_look'].winfo_manager()),
                         ('', 'normal', ''))
        rw.widgets['file_pictures'].check.toggle()
        self.assertEqual((rw.viewer.frame.winfo_manager(), len(rw.viewer.kept())), ('pack', 1))
        rw.widgets['attach'].check.toggle()
        self.assertEqual(rw.viewer.frame.winfo_manager(), '')
        rw.widgets['attach'].check.toggle()
        rw.widgets['file_pictures'].check.toggle()
        self.press_send(rw)
        self.assertEqual(set(self.sent_zip()), {'details.txt', 'logs/run.log'})
        self.assertEqual((self.asked, self.done), ([], [([], ['draft-a/1.jpg'])]))

    def test_pictures_that_cannot_be_prepared_untick_the_box(self):
        for load, key in ((mock.Mock(side_effect=OSError('x')), 'shots_failed'), (list, 'shots_empty')):
            rw = self.form(**self.shot_ctx(load_shots=load))
            rw.widgets['file_pictures'].check.toggle()
            self.assertTrue(self.pump(lambda: rw.load_job is None))
            self.assertEqual((rw.pictures.get(), self.status(rw), self.state(rw)), (False, report.text(key, 'en'), 'normal'))
            rw.close()

    def test_unticked_while_preparing_counts_nothing_as_seen(self):
        gate = threading.Event()
        rw = self.form(**self.shot_ctx(load_shots=lambda: gate.wait(10) and [self.shot(1)]))
        check_box = rw.widgets['file_pictures'].check
        check_box.toggle()
        check_box.toggle()
        self.assertEqual((self.state(rw), self.status(rw)), ('normal', None))
        gate.set()
        self.assertTrue(self.pump(lambda: rw.load_job is None))
        self.assertEqual((rw.viewer.seen, self.decoded, rw.viewer.frame.winfo_manager()), (set(), [], ''))
        check_box.toggle()
        self.assertEqual((rw.viewer.seen, self.state(rw)), ({0}, 'normal'))

    def test_lost_answer_fixes_the_boxes_and_the_pictures(self):
        self.server.lose_answers = [True]
        rw = self.tick([self.shot(1)])
        self.press_send(rw)
        self.assertEqual([rw.widgets[n].check.enabled for n in ('attach', 'file_pictures')], [False, False])
        self.assertEqual(self.state(rw, 'shot_remove'), 'disabled')
        self.press_send(rw)
        first, second = self.server.puts()
        self.assertEqual(first['body'], second['body'])
        self.assertIn('sent', rw.widgets)

    def test_github_file_has_no_pictures_even_with_old_files(self):
        private = os.path.join(self.data, 'reports', 'Arkysuite-draft-helper-report-20200101-000000.zip')
        os.makedirs(os.path.dirname(private))
        with zipfile.ZipFile(private, 'w') as z:
            z.writestr('drafts/x/1.jpg', b'old')
        for lang in ('en', 'vi'):
            rw = self.tick([self.shot(1)], lang)
            rw.github()
            self.assertTrue(self.pump(lambda: rw.file_job is None))
            self.assertEqual(self.status(rw), report.text('github_no_shots', lang))
            folder = os.path.dirname(self.revealed[-1])
            self.assertEqual(folder, os.path.join(self.data, 'reports', 'github'))
            self.assertEqual(os.listdir(folder), [os.path.basename(rw.file)])
            with zipfile.ZipFile(rw.file) as z:
                self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log'])
            rw.widgets['file_pictures'].check.toggle()
            rw.github()
            self.assertTrue(self.pump(lambda: rw.file_job is None))
            self.assertIsNone(self.status(rw))
            rw.close()
        self.assertEqual((self.server.requests, self.asked), ([], []))


class NoSendTest(TkCase):
    """Bản chạy từ mã nguồn / test không bao giờ gửi tới chỗ thật."""

    def test_feedback_url(self):
        env = report.FEEDBACK_ENV
        with mock.patch.dict(os.environ):
            os.environ.pop(env, None)
            self.assertIsNone(REAL_FEEDBACK_URL())
            with mock.patch.object(sys, 'frozen', True, create=True):
                self.assertIsNone(REAL_FEEDBACK_URL())
            for url, want in (('http://127.0.0.1:8787/', 'http://127.0.0.1:8787'), ('http://localhost:9', 'http://localhost:9'),
                              (report.FEEDBACK_URL, None), ('https://example.com', None), ('  ', None)):
                os.environ[env] = url
                self.assertEqual(REAL_FEEDBACK_URL(), want, url)
        self.assertEqual(report.FEEDBACK_URL, 'https://arkysuite-feedback.maiduchung2004.workers.dev')

    def test_source_run_does_not_send(self):
        posted = []
        with mock.patch.object(report, 'post_feedback', lambda *a: posted.append(a)), \
                mock.patch.object(report, 'feedback_url', REAL_FEEDBACK_URL), \
                mock.patch.dict(os.environ, {report.FEEDBACK_ENV: ''}):
            for lang in ('en', 'vi'):
                rw = self.open('bug', lang=lang)
                rw.widgets['summary'].var.set('Lỗi')
                rw.widgets['send'].invoke()
                self.root.update()
                self.assertEqual(rw.status.cget('text'), report.text('test_builds_not_sent', lang))
                self.assertEqual(rw.value('summary'), 'Lỗi')
                self.assertIsNone(rw.send_job)
                rw.close()
        self.assertEqual(posted, [])


class TextTest(unittest.TestCase):
    def test_spec_texts(self):
        for key, (vi, en) in SPEC.items():
            self.assertEqual((report.TEXTS[key]['vi'], report.TEXTS[key]['en']), (vi, en), key)

    def test_every_key_has_both_languages(self):
        for key, value in report.TEXTS.items():
            self.assertEqual(set(value), {'en', 'vi'}, key)
            fields = [{f for _, f, _, _ in string.Formatter().parse(value[lang]) if f} for lang in ('en', 'vi')]
            self.assertEqual(fields[0], fields[1], key)

    def test_every_key_is_used(self):
        """Không còn chữ thừa (đường gửi riêng cũ, hướng dẫn dán / kéo file vào form trình duyệt đã bỏ)."""
        with open(report.__file__, encoding='utf-8') as f:
            src = f.read().split('\n}\n', 1)[1]
        built = {'title_bug', 'title_idea', 'need_summary', 'need_idea', 'github_bug', 'github_idea'}
        unused = [k for k in report.TEXTS if k not in built and f"'{k}'" not in src]
        self.assertEqual(unused, [])
        for old in ('go_private', 'go_github', 'next_bug', 'next_file', 'open_again', 'thanks', 'copy_details',
                    'details_include', 'file_create', 'file_done'):
            self.assertNotIn(old, report.TEXTS)
        self.assertFalse(hasattr(report, 'private_link') or hasattr(report, 'REPORT_PAGE'))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
