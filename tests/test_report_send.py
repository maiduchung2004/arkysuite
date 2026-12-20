"""Gửi Báo lỗi / Góp ý trong app (shared/report.py, specs/SPEC_FEEDBACK.md): form (ô bắt buộc / không bắt buộc), thân
POST đúng hợp đồng, tải file lên, mọi nhánh lỗi giữ chữ đã gõ, gửi lại chỉ tải file, mã hết hạn thì gửi lại từ đầu, bản
chạy từ mã nguồn không gửi, chữ tiếng Việt / tiếng Anh đủ khoá.
Chỉ gửi tới một máy chủ giả cục bộ (http.server trên 127.0.0.1, kiểm như Worker arkysuite-feedback: analytics/feedback.js),
không bao giờ tới chỗ thật. Không mở trình duyệt, không đụng clipboard, dữ liệu ở thư mục tạm (TkCase của test_report).
Chạy: python tests/test_report_send.py (từ thư mục e7-tools)."""
import http.server
import json
import os
import re
import socket
import string
import sys
import threading
import time
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
sys.path.append(HERE)
import report  # noqa: E402
from test_report import TOOL, TkCase, make_ctx  # noqa: E402  (lớp nền không có test: không chạy lại test của test_report)

REAL_FEEDBACK_URL = report.feedback_url        # sandbox_report thay hàm này bằng lambda: None
FIELDS = ('kind', 'summary', 'text', 'contact', 'tool', 'platform', 'version', 'details', 'has_file')
TOOLS = {'secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth', 'draft-helper', 'gear-check', 'hub'}
CROCKFORD = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
SPEC = {      # SPEC_FEEDBACK.md mục 1: chữ khác + bảng lỗi (VI, EN)
    'summary': ('Tóm tắt', 'Summary'),
    'what': ('Chuyện gì đã xảy ra? (không bắt buộc)', 'What happened? (optional)'),
    'what_hint': ('Bạn đang làm gì, tool làm gì khác với mong đợi',
                  'What you were doing, and what the tool did differently than expected'),
    'idea_box': ('Góp ý của bạn', 'Your feedback'),
    'attach': ('Gửi kèm file báo lỗi', 'Attach the report file'),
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
    'sent_note': ('Cảm ơn bạn! Tác giả đọc mọi báo lỗi và góp ý. Nếu bạn để email, tác giả có thể trả lời qua email.',
                  'Thank you! Every report and idea is read. If you left an email, the developer may reply by email.'),
    'copy_id': ('Chép mã', 'Copy reference'), 'copied': ('Đã chép', 'Copied'),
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
        self.reports, self.files, self.count = {}, {}, 0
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
        with zipfile.ZipFile(rw.file) as z:         # ô tích ảnh không tích sẵn: không có ảnh
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log'])
            self.assertEqual(z.read('details.txt').decode('utf-8'), report.full_text(self.ctx, 'en'))
        w = rw.widgets                              # khung xác nhận thay cho form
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
            self.assertIn('Thêm nút'.encode('utf-8'), self.server.posts()[-1]['body'])     # UTF-8, không \\uXXXX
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
        self.assertGreater(len(seen), 2)            # nhiều khối: phần trăm đi lên dần

    def test_file_error_still_sends_the_text(self):
        def broken(ctx, pictures, lang='en', details=None):
            raise PermissionError(f'denied: {os.environ["USERPROFILE"]}\\x')
        rw = self.form()
        with mock.patch.object(report, 'make_zip', broken):
            self.press_send(rw)
        payload = json.loads(self.server.posts()[0]['body'])
        self.assertFalse(payload['has_file'])
        self.assertTrue(payload['details'].startswith(rw.details + '\nFile error: PermissionError: denied: %USERPROFILE%'),
                        payload['details'])
        self.assertNotIn(os.environ['USERPROFILE'], payload['details'])
        self.assertEqual(self.server.puts(), [])
        self.assertIn('sent', rw.widgets)

    def test_body_limit_cuts_details_first(self):
        ctx = {'key': 'gear-check', 'version': '1.9.1'}
        # 4000 Vietnamese letters + 4000-char details + full summary/contact fit in 32 KB without cutting
        text_vi = 'ệ' * 4000
        details_vi = 'đ' * 4000
        full = report.feedback_payload('bug', ctx, 't' * 120, text_vi, 'c' * 200, details_vi, True)
        self.assertEqual((full['text'], full['details']), (text_vi, details_vi))
        self.assertLessEqual(len(report._body(full)), report.BODY_MAX)
        self.assertIsNotNone(check(full))
        ref, _ = report.post_feedback(self.base, full)
        self.assertTrue(report.REFERENCE.fullmatch(ref))
        # Over 32 KB (control chars encode as 6-byte \u0001 escapes): details shortened first, text kept intact
        ctrl_text = '\u0001' * 4000
        ctrl_details = '\u0001' * 4000
        p = report.feedback_payload('bug', ctx, 'Tóm tắt', ctrl_text, 'a@b.c', ctrl_details, True)
        self.assertLessEqual(len(report._body(p)), report.BODY_MAX)
        self.assertEqual(p['text'], ctrl_text)
        self.assertLess(len(p['details']), len(ctrl_details))
        # When even text alone exceeds the limit (simulated 8 KB cap), details drop to '' before text is trimmed
        with mock.patch.object(report, 'BODY_MAX', 8192):
            p_small = report.feedback_payload('bug', ctx, 'Tóm tắt', text_vi, 'a@b.c', 'd' * 1200, True)
            self.assertLessEqual(len(report._body(p_small)), 8192)
            self.assertEqual(p_small['details'], '')
            self.assertTrue(text_vi.startswith(p_small['text']) and len(p_small['text']) > 2000)
        p = report.feedback_payload('bug', ctx, 'Tóm tắt', 'ngắn', '', 'd' * 5000, False)
        self.assertEqual((p['details'], p['text']), ('d' * 4000, 'ngắn'))
        self.assertIsNotNone(check(p))



class FormTest(SendCase):
    def test_required_fields(self):
        for lang in ('en', 'vi'):
            rw = self.form(lang=lang, summary='   ', what='Chuyện dài', contact='x@y.z')
            self.press_send(rw)
            need = rw.widgets['summary_need']
            self.assertEqual((need.winfo_manager(), need.cget('text')), ('pack', report.text('need_summary', lang)))
            self.assertEqual(self.typed(rw), {'summary': '   ', 'what': 'Chuyện dài', 'contact': 'x@y.z'})
            rw.widgets['summary'].var.set('Có tóm tắt')
            self.press_send(rw)                     # đủ ô bắt buộc: gửi được, Chuyện gì / Email không bắt buộc
            self.assertIn('sent', rw.widgets)
            rw.close()
            rw = self.form('idea', lang=lang, idea='\n  \n', contact='')
            self.press_send(rw)
            need = rw.widgets['idea_need']
            self.assertEqual((need.winfo_manager(), need.cget('text')), ('pack', report.text('need_idea', lang)))
            rw.close()
        self.assertEqual(len(self.server.requests), 4)       # mỗi ngôn ngữ một lần gửi (phần chữ + file)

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
            rw.enter()                              # Enter trong ô một dòng: Gửi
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
            self.assertEqual(self.status(rw), report.text('sending', 'vi'))
            self.assertEqual(str(rw.widgets['cancel'].cget('state')), 'normal')
            rw.widgets['cancel'].invoke()           # Huỷ: đóng, dừng tải file
            self.assertFalse(rw.win.winfo_exists())
            self.assertTrue(rw.cancel.is_set())
            gate.set()
            time.sleep(0.5)
            self.root.update()
        self.assertEqual(self.server.files, {})     # đã huỷ: không tải file lên

    def test_cancel_stops_the_upload(self):
        state, calls = {'accepted': None}, []
        job = {'kind': 'bug', 'ctx': self.job_ctx(), 'summary': 'x', 'text': '', 'contact': '', 'details': 'd',
               'attach': True, 'pictures': False, 'lang': 'en', 'full': 'full'}

        def cancelled():
            calls.append(1)
            return state.get('accepted') is not None    # bấm Huỷ ngay sau khi phần chữ đã được nhận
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
        self.assertEqual(self.typed(rw), before)    # chữ đã gõ giữ nguyên
        self.assertEqual(rw.widgets['send'].cget('text'), report.text('send_again', lang))
        self.assertEqual(str(rw.widgets['send'].cget('state')), 'normal')
        self.assertIn('github', rw.widgets)         # liên kết GitHub vẫn ở dưới
        self.assertNotIn('sent', rw.widgets)

    def test_each_error_keeps_the_text(self):
        for lang in ('en', 'vi'):
            for kind in ('bug', 'idea'):
                for code, key, kw in ((429, 'too_many_reports', {}), (503, 'reports_paused', {}),
                                      (500, 'not_sent_code', {'code': 500}), (400, 'not_sent_code', {'code': 400}),
                                      (413, 'not_sent_code', {'code': 413}),     # 413 của phần chữ: không phải file quá lớn
                                      (302, 'not_sent_code', {'code': 302})):    # không đi theo chuyển hướng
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
        for body in (b'not json', b'{"id": "bad"}', b'[1]', json.dumps({'id': 'K7P2-9QXD'}).encode()):  # thiếu token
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
        self.press_send(rw)                         # Gửi lại: chỉ tải file, cùng mã
        self.assertEqual((len(self.server.posts()), len(self.server.puts())), (1, 2))
        ref = next(iter(self.server.reports))
        self.assertEqual({p['path'] for p in self.server.puts()}, {f'/v1/feedback/{ref}/file'})
        self.assertIn(ref, self.server.files)
        self.assertEqual(rw.widgets['sent'].cget('text'), report.text('sent', 'vi', id=ref))

    def test_file_too_big_then_untick_pictures(self):
        self.server.plan['put'] = [413]
        rw = self.form(pictures='game')
        rw.widgets['file_pictures'].check.toggle()
        self.press_send(rw)
        size = f'{max(0.1, os.path.getsize(rw.file) / 1_000_000):,.1f}'
        self.assertEqual(self.status(rw), report.text('file_too_big', 'en', size=size))
        rw.widgets['file_pictures'].check.toggle()  # bỏ tích ảnh rồi gửi lại: file làm lại, chỉ tải file
        self.press_send(rw)
        self.assertEqual((len(self.server.posts()), len(self.server.puts())), (1, 2))
        with zipfile.ZipFile(rw.file) as z:
            self.assertNotIn('logs/shot.png', z.namelist())
        self.assertIn('sent', rw.widgets)

    def test_too_big_before_sending(self):
        rw = self.form()
        with mock.patch.object(report, 'MAX_ZIP', 10):
            self.press_send(rw)
        size = f'{max(0.1, os.path.getsize(rw.file) / 1_000_000):,.1f}'
        self.assertEqual(self.status(rw), report.text('file_too_big', 'en', size=size))
        self.assertEqual(self.server.requests, [])  # chưa gửi gì

    def test_expired_token_starts_over(self):
        for code in (401, 404):
            self.server.plan['put'] = [code]
            rw = self.form()
            self.check_error(rw, report.text('not_sent_code', 'en', code=code))
            self.assertIsNone(rw.accepted)
            posts = len(self.server.posts())
            self.press_send(rw)                     # gửi lại từ đầu: phần chữ rồi file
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


class NoSendTest(TkCase):
    """Bản chạy từ mã nguồn / test không bao giờ gửi tới chỗ thật."""

    def test_feedback_url(self):
        env = report.FEEDBACK_ENV
        with mock.patch.dict(os.environ):
            os.environ.pop(env, None)
            self.assertIsNone(REAL_FEEDBACK_URL())                         # mã nguồn: không gửi
            with mock.patch.object(sys, 'frozen', True, create=True):
                self.assertIsNone(REAL_FEEDBACK_URL())                     # bản .exe nhưng đang chạy test: không gửi chỗ thật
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
        built = {'title_bug', 'title_idea', 'need_summary', 'need_idea', 'github_bug', 'github_idea'}   # 'title_' + kind...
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
