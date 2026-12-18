"""Báo lỗi / Góp ý (shared/report.py): che thông tin cá nhân (quy tắc a–h), độ dài phần thông tin kỹ thuật và đường dẫn,
file báo lỗi (zip), cửa sổ (tiếng Anh / tiếng Việt, nền tối / sáng, bảng màu của tool và của cửa sổ chung), lời mời báo
lỗi sau một lỗi bất ngờ.
Chỉ dùng thư viện có sẵn + tkinter. Tên người dùng / tên máy / thư mục đều giả, file ghi vào thư mục tạm; không bao giờ mở
trình duyệt thật (report.open_link, webbrowser.open bị thay), không chạy Explorer, không đụng clipboard và dữ liệu thật
trong %LOCALAPPDATA%. Chạy: python tests/test_report.py (từ thư mục e7-tools)."""
import json
import os
import re
import shutil
import string
import sys
import tempfile
import time
import tkinter as tk
import tkinter.font as tkfont
import unittest
import urllib.parse
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'shared'))
sys.path.append(HERE)
import report  # noqa: E402
import support  # noqa: E402
import theme  # noqa: E402
from fakes import sandbox_report  # noqa: E402

USER = 'Nguyễn Văn An'                          # tên người dùng Windows giả, có chữ ngoài ASCII
PROFILE = 'C:\\Users\\' + USER
SHORT = 'C:\\Users\\NGUYNV~1'                    # dạng 8.3 giả của PROFILE
LOCAL = PROFILE + '\\AppData\\Local'
PC = 'DESKTOP-K7Q2ZX'
APP = LOCAL + '\\Programs\\Arkysuite'            # thư mục cài giả (nằm trong thư mục người dùng: quy tắc a trước b)
SPEC_KEYS = {'title_bug', 'title_idea', 'intro_idea', 'old_version', 'download', 'details_include', 'details_scrubbed',
             'details_show', 'details_hide', 'file_title', 'file_create', 'file_pictures', 'file_drafts', 'file_done',
             'file_show', 'file_busy', 'go_github', 'go_github_note', 'go_private', 'go_private_note', 'next_bug',
             'next_idea', 'next_hidden', 'thanks', 'open_again', 'close', 'no_browser', 'copy_link', 'ask_error',
             'file_again', 'copy_details', 'next_paste_details'}


TOOL = theme.PALETTES      # Skin.colors của các tool
HUB = theme.HUB_PALETTES   # bảng màu của cửa sổ chung
THEMES = [('tool dark', TOOL['dark']), ('tool light', TOOL['light']), ('hub dark', HUB['dark']), ('hub light', HUB['light'])]


def fake_short(path):
    """GetShortPathNameW giả: mọi thư mục trong hồ sơ người dùng giả có dạng 8.3 (máy thật có thể không tạo tên 8.3)."""
    return SHORT + path[len(PROFILE):] if path.lower().startswith(PROFILE.lower()) else ''


def make_ctx(data, **over):
    ctx = {'tool': 'Secret Shop', 'key': 'secret-shop', 'version': '2.4.0', 'data': data,
           'details': lambda: [('Source', 'Emulator LDPlayer 9 (1280 x 720)'), ('Run', 'stopped (Skystone limit reached)')],
           'last_error': lambda: 'ValueError: could not read the gold amount\n  File "' + PROFILE + '\\e7bot.py", line 812',
           'log_tail': lambda: '12:00:01 start\n12:00:05 refresh 1',
           'make_file': None, 'pictures': None, 'busy': lambda: False, 'latest': lambda: None}
    ctx.update(over)
    return ctx


def press(widget, key):
    """Chạy binding `key` của widget như khi bấm thật. Cửa sổ báo lỗi gắn với cửa sổ gốc ẩn nên không hiện ra (không
    map): event_generate trên nó bị Tk bỏ qua, nên chạy thẳng lệnh Tcl của binding, các trường %x của sự kiện là 0."""
    script = widget.bind(key)
    assert script, key
    script = re.sub(r'%(.)', lambda m: str(widget) if m.group(1) == 'W' else '0', script)
    widget.tk.eval('foreach _ 1 {' + script + '}')        # vòng một lần: 'break' của binding (return 'break') hợp lệ


def descendants(widget):
    out = [widget]
    for child in widget.winfo_children():
        out += descendants(child)
    return out


class Fake(unittest.TestCase):
    """Môi trường giả cho mọi test: tên người dùng / máy / thư mục giả, dạng 8.3 giả, thư mục cài giả; webbrowser.open và
    subprocess.Popen chỉ ghi lại lời gọi (không mở trình duyệt, không chạy chương trình nào)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='arkysuite-report-test-')
        self.data = os.path.join(self.tmp, 'data')
        self.browser, self.started = [], []
        patches = [mock.patch.dict(os.environ, {'USERPROFILE': PROFILE, 'USERNAME': USER, 'COMPUTERNAME': PC,
                                                'LOCALAPPDATA': LOCAL}),
                   mock.patch.object(report, 'short_path', fake_short),
                   mock.patch.object(report, 'APP_DIR', APP),
                   mock.patch.object(report, '_elevated', lambda: False),
                   mock.patch('webbrowser.open', lambda url, *a, **k: self.browser.append(url) or False),
                   mock.patch.object(report.subprocess, 'Popen', lambda *a, **k: self.started.append(a))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        report._asked.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.assertEqual(self.browser, [], 'webbrowser.open bị gọi')
        self.assertEqual(self.started, [], 'có chương trình được chạy')


# ------------------------------------------------------------ che thông tin cá nhân
class ScrubTest(Fake):
    def check(self, pairs, names=()):
        for given, want in pairs:
            got = report.scrub(given, names)
            self.assertEqual(got, want, repr(given))
            self.assertEqual(report.scrub(got, names), got, 'chạy lại phải không đổi gì: ' + repr(given))

    def test_a_program_and_data_folders(self):
        self.check([
            (APP + '\\shared\\report.py', '<Arkysuite>\\shared\\report.py'),
            (SHORT + '\\AppData\\Local\\Programs\\Arkysuite\\Arkysuite.exe', '<Arkysuite>\\Arkysuite.exe'),
            (LOCAL + '\\Arkysuite\\logs\\run.log', '<data>\\logs\\run.log'),
            (LOCAL + '\\E7SecretShop\\settings.json', '<data>\\settings.json'),
            (LOCAL.replace('\\', '/') + '/Arkysuite/logs', '<data>/logs'),
            (SHORT + '\\AppData\\Local\\Arkysuite\\logs\\a.log', '<data>\\logs\\a.log'),
            (json.dumps(LOCAL + '\\Arkysuite\\settings.json'), json.dumps('<data>\\settings.json')),
            (LOCAL + '\\ArkysuiteOld\\x', '%USERPROFILE%\\AppData\\Local\\ArkysuiteOld\\x'),     # tên thư mục còn tiếp
        ])

    def test_b_user_folder_in_every_spelling(self):
        self.check([
            (PROFILE + '\\Documents\\a.txt', '%USERPROFILE%\\Documents\\a.txt'),
            ('C:\\USERS\\NGUYỄN VĂN AN\\Desktop', '%USERPROFILE%\\Desktop'),            # không phân biệt hoa thường
            ('c:/users/nguyễn văn an/desktop', '%USERPROFILE%/desktop'),
            (PROFILE.replace('\\', '\\\\') + '\\\\x.py', '%USERPROFILE%\\\\x.py'),       # '\' đôi (repr, chuỗi JSON)
            (SHORT + '\\AppData\\Local\\Temp\\x', '%USERPROFILE%\\AppData\\Local\\Temp\\x'),    # dạng 8.3
            (json.dumps(PROFILE + '\\Documents'), json.dumps('%USERPROFILE%\\Documents')),     # \uXXXX của JSON
            ('file:///' + urllib.parse.quote(PROFILE.replace('\\', '/') + '/Desktop/x.png', safe=':/'),
             'file:///%USERPROFILE%/Desktop/x.png'),
            (PROFILE + 'h\\x', 'C:\\Users\\<user>\\x'),            # thư mục người khác tên dài hơn: không thành %USERPROFILE%h
        ])
        self.assertIn('\\u1ec5', json.dumps(PROFILE))              # đúng là có \uXXXX trong mẫu thử

    def test_c_other_users(self):
        self.check([
            ('C:\\Users\\Bob\\x', 'C:\\Users\\<user>\\x'),
            ('/Users/alice/y', '/Users/<user>/y'),
            ('C:\\\\Users\\\\Bob\\\\x', 'C:\\\\Users\\\\<user>\\\\x'),
            ('C:\\Users\\Public\\z', 'C:\\Users\\Public\\z'),
            ('C:\\Users\\Default\\z', 'C:\\Users\\Default\\z'),
        ])

    def test_d_pc_and_user_name(self):
        self.check([
            ('host ' + PC + ' up', 'host <pc> up'),
            ('saved by ' + USER + '.', 'saved by <user>.'),
            ('saved by nguyễn văn an', 'saved by <user>'),
            ('{"name": ' + json.dumps(USER) + '}', '{"name": "<user>"}'),
        ])
        with mock.patch.dict(os.environ, USERNAME='minh', USERPROFILE='C:\\Users\\minh'):
            self.check([('minh said hi', '<user> said hi'), ('Minhanh said hi', 'Minhanh said hi'),
                        ('C:\\Users\\minh\\x', '%USERPROFILE%\\x')])
        with mock.patch.dict(os.environ, USERNAME='Administrator', USERPROFILE='C:\\Users\\Administrator'):
            self.check([('Run as Administrator', 'Run as Administrator'),          # tên chung chung: chỉ che đường dẫn
                        ('C:\\Users\\Administrator\\x', '%USERPROFILE%\\x')])
        with mock.patch.dict(os.environ, USERNAME='An', USERPROFILE='C:\\Users\\An', COMPUTERNAME='PC'):
            self.check([('An apple on the PC', 'An apple on the PC')])              # dưới 3 ký tự: không che chữ

    def test_e_players_and_devices(self):
        self.check([('player Kise id 123456789 won', 'player <player> id <player> won'),
                    ('Lụa thắng', '<player> thắng')], names=['Kise', '123456789', 'Lụa'])
        self.check([
            ('serial=R58M12ABCDE', 'serial=<device>'),
            ('"adb_serial": "R58M12ABCDE"', '"adb_serial": "<device>"'),
            ('adb -s 0123ABCD shell', 'adb -s <device> shell'),
            ('R58M12ABCDE\tdevice product:x', '<device>\tdevice product:x'),
            ('adb-R58M12ABCDE-AbCdEf._adb-tls-connect._tcp', '<device>'),
            ('serial=emulator-5554', 'serial=emulator-5554'),                  # giả lập: giữ nguyên
            ('adb -s 127.0.0.1:5555 shell', 'adb -s 127.0.0.1:5555 shell'),
            ('adb -s localhost:5565 shell', 'adb -s localhost:5565 shell'),
            ('emulator-5556\tdevice', 'emulator-5556\tdevice'),
        ])

    def test_e_adb_device_not_found(self):
        """Lỗi của chính adb (traceback trong log của tool ở cửa sổ chung): số serial điện thoại bị che, giả lập giữ nguyên."""
        self.check([
            ('AdbError("adb: device \'R58M123ABC\' not found")', 'AdbError("adb: device \'<device>\' not found")'),
            ("error: device 'R58M123ABC' not found", "error: device '<device>' not found"),
            ("adb: device 'emulator-5554' not found", "adb: device 'emulator-5554' not found"),
            ("adb: device '127.0.0.1:5555' not found", "adb: device '127.0.0.1:5555' not found"),
        ])

    def test_i_encoded_paths_network_folders_and_onedrive(self):
        """Đường dẫn mã hoá hết (%5C / %2F), tên máy của thư mục mạng, tên trường / công ty trong thư mục OneDrive."""
        quote = urllib.parse.quote
        self.check([
            (quote(PROFILE + '\\Documents\\a.txt', safe=''), '%USERPROFILE%%5CDocuments%5Ca.txt'),
            (quote(PROFILE.replace('\\', '/') + '/x.png', safe=''), '%USERPROFILE%%2Fx.png'),
            (quote(SHORT + '\\Temp', safe=''), '%USERPROFILE%%5CTemp'),
            ('D%3A%5CBackup%5C' + quote(USER, safe='') + '%5Cx', 'D%3A%5CBackup%5C<user>%5Cx'),
            ('\\\\NAS-NGUYEN\\Photos\\x', '\\\\<host>\\Photos\\x'),
            ('open "\\\\192.168.1.5\\share"', 'open "\\\\<host>\\share"'),
            ("'\\\\\\\\NAS\\\\share'", "'\\\\\\\\<host>\\\\share'"),        # repr: '\' đôi
            ('\\\\?\\C:\\Games\\x', '\\\\?\\C:\\Games\\x'),               # không phải tên máy
            ('\\\\.\\pipe\\x', '\\\\.\\pipe\\x'),
            (PROFILE + '\\OneDrive - Trường THPT Lê Lợi\\Documents', '%USERPROFILE%\\OneDrive - <org>\\Documents'),
            (json.dumps(PROFILE + '\\OneDrive - Trường THPT Lê Lợi\\x'), json.dumps('%USERPROFILE%\\OneDrive - <org>\\x')),
            ('D:\\OneDrive - Contoso Ltd', 'D:\\OneDrive - <org>'),
        ])

    def test_f_network_and_secrets(self):
        self.check([
            ('mail me@example.com', 'mail <email>'),
            ('ip 192.168.1.20:5555', 'ip <ip>:5555'),
            ('ip 127.0.0.1', 'ip 127.0.0.1'),
            ('mac a4:5e:60:12:34:56', 'mac <mac>'),
            ('ghp_' + 'a' * 36, '[Filtered]'),
            ('github_pat_' + 'B' * 40, '[Filtered]'),
            ('Authorization: Bearer abcdefgh12345', 'Authorization: Bearer [Filtered]'),
            ('key=abc123', 'key=[Filtered]'),
            ('api_key=abc', 'api_key=[Filtered]'),
            ('secret=s3', 'secret=[Filtered]'),
            ('client_secret=xyz', 'client_secret=[Filtered]'),
            ('password=hunter2', 'password=[Filtered]'),
            ('token=zz', 'token=[Filtered]'),
            ('"token": "abc"', '"token": [Filtered]'),
            ('password: hunter2', 'password: [Filtered]'),
            ('hotkey=ctrl+alt+end keyboard=on', 'hotkey=ctrl+alt+end keyboard=on'),     # không phải khoá bí mật
        ])

    def test_g_mentions(self):
        self.check([('ping @maiduchung2004 please', 'ping @\u200bmaiduchung2004 please'),
                    ('a@b and x@', 'a@b and x@')])

    def test_h_line_still_naming_someone(self):
        self.check([
            ('ok\nnguyen van an was here\nlast', 'ok\n[line removed]\nlast'),       # viết không dấu
            ('ok\nNguyen Van An2 here', 'ok\n[line removed]'),
            ('host ' + PC.lower() + '2', '[line removed]'),
            ('first\nKise123 won', 'first\n[line removed]'),
        ], names=['Kise'])

    def test_empty(self):
        self.assertEqual(report.scrub(''), '')
        self.assertIsNone(report.scrub(None))


# ------------------------------------------------------------ thông tin kỹ thuật, đường dẫn
class DetailsTest(Fake):
    def test_layout(self):
        d = report.details_text(make_ctx(self.data), 'vi')
        lines = d.split('\n')
        self.assertEqual(lines[0], 'Arkysuite 2.4.0 (from source) · Secret Shop · language vi')
        self.assertRegex(lines[1], r'^Windows: .+ · scale \d+% · administrator: no$')
        self.assertEqual(lines[2:4], ['Source: Emulator LDPlayer 9 (1280 x 720)', 'Run: stopped (Skystone limit reached)'])
        self.assertEqual(lines[4], 'Last error: ValueError: could not read the gold amount')
        self.assertEqual(lines[5], '  File "%USERPROFILE%\\e7bot.py", line 812')
        self.assertNotIn(USER, d)
        self.assertTrue(report.details_text(make_ctx(self.data, last_error=lambda: ''), 'en').endswith('\nLast error: none'))

    def test_length(self):
        ctx = make_ctx(self.data, details=lambda: [(f'Line {i}', 'chữ dài ' * 80) for i in range(30)],
                       last_error=lambda: 'E' * 5000)
        d = report.details_text(ctx, 'en')
        self.assertLessEqual(len(d), report.MAX_DETAILS)
        self.assertTrue(d.split('\n')[-1].startswith('Last error: EEE'), d[-80:])
        self.assertTrue(all(len(line) <= 200 for line in d.split('\n')[2:-1]))

    def test_broken_tool_functions(self):
        """Hàm của tool lỗi: cửa sổ vẫn có thông tin, không tự gây lỗi."""
        def boom():
            raise RuntimeError('x')
        d = report.details_text(make_ctx(self.data, details=boom, last_error=boom, log_tail=boom), 'en')
        self.assertIn('Details: not available (RuntimeError)', d)
        self.assertTrue(d.endswith('Last error: none'))

    def test_full_text(self):
        ctx = make_ctx(self.data, log_tail=lambda: '\n'.join(f'line {i} ' + 'x' * 400 for i in range(50)))
        full = report.full_text(ctx, 'en')
        self.assertTrue(full.startswith(report.details_text(ctx, 'en') + '\n\nLast log lines:\n'))
        tail = full.split('Last log lines:\n')[1].split('\n\nFull last error:')[0].split('\n')
        self.assertEqual(len(tail), report.LOG_LINES)
        self.assertTrue(tail[0].startswith('line 20 ') and all(len(line) <= report.LOG_WIDTH for line in tail))
        self.assertIn('Full last error:\nValueError: could not read the gold amount\n  File "%USERPROFILE%\\e7bot.py"', full)
        self.assertNotIn(USER, full)

    def test_links(self):
        ctx = make_ctx(self.data)
        d = report.details_text(ctx, 'en')
        url = report.github_link('bug', ctx, d)
        self.assertTrue(url.startswith(report.ISSUE_URL + '?template=bug.yml&'), url)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True)
        self.assertEqual({k: v[0] for k, v in q.items()}, {'template': 'bug.yml', 'title': '[Secret Shop] ',
                                                          'tool': 'Secret Shop', 'version': '2.4.0', 'env': d})
        url = report.github_link('idea', ctx, d)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True)
        self.assertEqual({k: v[0] for k, v in q.items()}, {'template': 'idea.yml', 'title': '[Feedback] ',
                                                          'tool': 'Secret Shop', 'version': '2.4.0'})
        url = report.private_link('bug', ctx, d, 'vi')
        self.assertTrue(url.startswith(report.REPORT_PAGE + '#go=private&kind=bug&'), url)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).fragment, keep_blank_values=True)
        self.assertEqual({k: v[0] for k, v in q.items()}, {'go': 'private', 'kind': 'bug', 'tool': 'Secret Shop',
                                                          'version': '2.4.0', 'lang': 'vi', 'env': d})
        url = report.private_link('idea', ctx, d, 'en')
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).fragment, keep_blank_values=True)
        self.assertEqual({k: v[0] for k, v in q.items()}, {'go': 'private', 'kind': 'idea', 'tool': 'Secret Shop',
                                                          'version': '2.4.0', 'lang': 'en'})

    def test_long_vietnamese_details_are_cut(self):
        ctx = make_ctx(self.data)
        long = 'Lỗi khi đọc tiền vàng, thử lại nhiều lần mà vẫn không được\n' * 100
        note = '\n' + report.CUT_NOTE
        for url, part in ((report.github_link('bug', ctx, long), 'query'),
                          (report.private_link('bug', ctx, long, 'vi'), 'fragment')):
            self.assertLessEqual(len(url), report.MAX_LINK)
            self.assertGreater(len(url), report.MAX_LINK - 20, 'cắt quá nhiều')
            self.assertTrue(url.endswith(urllib.parse.quote(note, safe='')), url[-80:])
            env = urllib.parse.parse_qs(getattr(urllib.parse.urlsplit(url), part))['env'][0]
            self.assertTrue(env.endswith(note) and long.startswith(env[:-len(note)]) and len(env) > 100)
        short = report.github_link('bug', ctx, 'Lỗi ngắn')
        self.assertNotIn(urllib.parse.quote(report.CUT_NOTE, safe=''), short)

    def test_no_labels_or_assignees(self):
        ctx = make_ctx(self.data)
        d = report.details_text(ctx, 'en')
        for url in (report.github_link('bug', ctx, d), report.github_link('idea', ctx, d),
                    report.private_link('bug', ctx, d, 'en'), report.private_link('idea', ctx, d, 'vi'),
                    report.github_link('bug', ctx, 'x' * 5000)):
            self.assertNotIn('labels=', url)
            self.assertNotIn('assignees=', url)


# ------------------------------------------------------------ file báo lỗi
class ZipTest(Fake):
    def setUp(self):
        super().setUp()
        src = os.path.join(self.tmp, 'src')
        os.makedirs(src)
        self.log = os.path.join(src, 'run.log')
        with open(self.log, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'12:00 start on {PC}\n12:01 saved {PROFILE}\\AppData\\Local\\Arkysuite\\x.png\n'
                    f'12:02 mail me@example.com\n12:03 player Kise\n')
        self.settings = os.path.join(src, 'settings.txt')
        with open(self.settings, 'w', encoding='utf-8', newline='\n') as f:
            f.write('theme: dark\nfolder: ' + PROFILE + '\\Pictures\n')
        self.shots = []
        for i in range(4):                                  # ảnh 0 cũ nhất ... ảnh 3 mới nhất
            path = os.path.join(src, f'shot{i}.png')
            with open(path, 'wb') as f:
                f.write(os.urandom(70_000))
            os.utime(path, (time.time() - 1000 + i * 10,) * 2)
            self.shots.append(path)

    def make_file(self, pictures):
        return ([('logs/run.log', self.log, True), ('settings.txt', self.settings, True),
                 ('missing.log', os.path.join(self.tmp, 'none.log'), True)]
                + [(f'pictures/shot{i}.png', path, False) for i, path in enumerate(self.shots)])

    def ctx(self):
        return make_ctx(self.data, make_file=self.make_file, pictures='game', names=lambda: ['Kise'])

    def test_text_is_scrubbed_and_pictures_only_when_ticked(self):
        ctx = self.ctx()
        path = report.make_zip(ctx, False)
        self.assertEqual(os.path.dirname(path), os.path.join(self.data, 'reports'))
        self.assertRegex(os.path.basename(path), r'^Arkysuite-secret-shop-report-\d{8}-\d{6}\.zip$')
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log', 'settings.txt'])
            log = z.read('logs/run.log').decode('utf-8')
            self.assertEqual(log, '12:00 start on <pc>\n12:01 saved <data>\\x.png\n12:02 mail <email>\n12:03 player <player>\n')
            self.assertEqual(z.read('settings.txt').decode('utf-8'), 'theme: dark\nfolder: %USERPROFILE%\\Pictures\n')
            self.assertEqual(z.read('details.txt').decode('utf-8'), report.full_text(ctx, 'en'))
        details = 'chữ người chơi đã xem'
        with zipfile.ZipFile(report.make_zip(ctx, True, 'vi', details)) as z:
            self.assertEqual(z.read('details.txt').decode('utf-8'), details)
            self.assertEqual(sorted(n for n in z.namelist() if n.startswith('pictures/')),
                             [f'pictures/shot{i}.png' for i in range(4)])

    def test_pictures_newest_first_within_max_zip(self):
        with mock.patch.object(report, 'MAX_ZIP', 200_000):         # chỗ cho 2 ảnh 70 KB, không đủ cho ảnh thứ 3
            path = report.make_zip(self.ctx(), True)
        self.assertLessEqual(os.path.getsize(path), 200_000)
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(n for n in z.namelist() if n.startswith('pictures/')),
                             ['pictures/shot2.png', 'pictures/shot3.png'])
            self.assertEqual(z.getinfo('pictures/shot3.png').compress_type, zipfile.ZIP_STORED)

    def test_keeps_the_newest_reports(self):
        folder = os.path.join(self.data, 'reports')
        os.makedirs(folder)
        old = [f'Arkysuite-secret-shop-report-2020010{i}-000000.zip' for i in range(1, 8)]
        others = ['Arkysuite-gear-check-report-20200101-000000.zip', 'notes.txt']
        for name in old + others + ['Arkysuite-secret-shop-report-20200101-000000.zip.part']:
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(b'old')
        path = report.make_zip(self.ctx(), False)
        left = sorted(os.listdir(folder))
        mine = [n for n in left if n.startswith('Arkysuite-secret-shop-report-')]
        self.assertEqual(len(mine), report.KEEP_REPORTS)
        self.assertEqual(mine, sorted(old[-(report.KEEP_REPORTS - 1):] + [os.path.basename(path)]))
        self.assertTrue(all(name in left for name in others), left)

    def test_hub_logs_included_and_scrubbed_when_present(self):
        hub_logs = os.path.join(os.path.dirname(os.path.abspath(self.data)), 'logs')
        os.makedirs(hub_logs, exist_ok=True)
        with open(os.path.join(hub_logs, 'hub.log'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'hub error at {PROFILE}\\Documents\\x.py on {PC} by {USER}\n')
        with open(os.path.join(hub_logs, 'secret-shop.log'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'child stderr line\nsaved {PROFILE}\\Pictures\\a.png on {PC}\n')
        with open(os.path.join(hub_logs, 'secret-shop.prev.log'), 'w', encoding='utf-8') as f:
            f.write('')
        path = report.make_zip(self.ctx(), False)
        with zipfile.ZipFile(path) as z:
            self.assertIn('logs/hub/hub.log', z.namelist())
            self.assertIn('logs/hub/secret-shop.log', z.namelist())
            self.assertNotIn('logs/hub/secret-shop.prev.log', z.namelist())
            hub = z.read('logs/hub/hub.log').decode('utf-8')
            child = z.read('logs/hub/secret-shop.log').decode('utf-8')
        self.assertEqual(hub, 'hub error at %USERPROFILE%\\Documents\\x.py on <pc> by <user>\n')
        self.assertIn('child stderr line', child)
        self.assertIn('saved %USERPROFILE%\\Pictures\\a.png on <pc>', child)
        for text in (hub, child):
            for secret in (PROFILE, USER, PC):
                self.assertNotIn(secret, text)


# ------------------------------------------------------------ chữ, cài đặt, phiên bản, mở đường dẫn
class TextTest(Fake):
    def test_texts(self):
        self.assertLessEqual(SPEC_KEYS, set(report.TEXTS))
        for key, value in report.TEXTS.items():
            self.assertEqual(set(value), {'en', 'vi'}, key)
            fields = [{f for _, f, _, _ in string.Formatter().parse(value[lang]) if f} for lang in ('en', 'vi')]
            self.assertEqual(fields[0], fields[1], key)
        self.assertEqual((report.text('title_bug', 'vi'), report.text('title_idea', 'vi')), ('Báo lỗi', 'Góp ý'))
        self.assertEqual(report.text('title_bug', 'fr'), 'Report a problem')
        self.assertEqual(report.text('old_version', 'vi', have='2.4.0', latest='2.5.0'),
                         'Bạn đang dùng bản 2.4.0, đã có bản 2.5.0. Hãy cập nhật trước: có thể lỗi đã được sửa.')
        self.assertEqual({k: support.TEXTS[k] for k in ('tip_report', 'menu_report', 'menu_feedback')},
                         {'tip_report': {'en': 'Report a problem or send feedback', 'vi': 'Báo lỗi hoặc góp ý'},
                          'menu_report': {'en': 'Report a problem…', 'vi': 'Báo lỗi…'},
                          'menu_feedback': {'en': 'Send feedback…', 'vi': 'Góp ý…'}})
        self.assertNotIn('tip_feedback', support.TEXTS)         # nút Góp ý riêng đã gộp vào menu của nút con bọ

    def test_settings_text(self):
        settings = {'theme': 'dark', 'sound': True, 'runs': 25, 'ratio': 1.5, 'name': 'Kise', 'folder': 'C:\\Games',
                    'pos': [1, 2], 'none': None, 'nan': float('nan'), 'mode': 'neon', 'secret': 'abc'}
        got = report.settings_text(settings, ['theme', 'sound', 'runs', 'ratio', 'name', 'folder', 'pos', 'none', 'nan',
                                              'mode', 'missing'], {'theme': ('light', 'dark'), 'mode': ('fast', 'safe')})
        self.assertEqual(got.split('\n'), ['theme: dark', 'sound: true', 'runs: 25', 'ratio: 1.5', 'name: <text>',
                                           'folder: <text>', 'pos: <text>', 'none: <text>', 'nan: <text>', 'mode: <text>',
                                           'missing: (not set)'])
        self.assertEqual(report.settings_text(None, ['theme']), 'theme: (not set)')

    def test_latest_known(self):
        local = os.path.join(self.tmp, 'local')
        with mock.patch.dict(os.environ, LOCALAPPDATA=local):
            self.assertIsNone(report.latest_known())
            os.makedirs(os.path.join(local, 'Arkysuite'))
            path = os.path.join(local, 'Arkysuite', 'settings.json')
            for content, want in (('{"latest": "v2.5.0"}', 'v2.5.0'), ('{"latest": "2.10.1"}', '2.10.1'),
                                  ('{"latest": "soon"}', None), ('{"latest": 5}', None), ('{}', None), ('[1, 2]', None),
                                  ('{broken', None)):
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                self.assertEqual(report.latest_known(), want, content)
            del os.environ['LOCALAPPDATA']
            self.assertIsNone(report.latest_known())

    def test_open_link(self):
        url = report.ISSUE_URL + '?template=idea.yml'
        for answer, want in ((True, True), (False, False)):
            with mock.patch('webbrowser.open', lambda u, *a, **k: self.browser.append(u) or answer):
                self.assertIs(report.open_link(url), want)
        self.assertEqual(self.browser, [url, url])
        self.browser.clear()

        def fail(*a, **k):
            raise OSError('no browser')
        with mock.patch('webbrowser.open', fail):
            self.assertIs(report.open_link(url), False)
        with mock.patch.object(report, '_elevated', lambda: True):      # quyền quản trị: nhờ Explorer mở
            self.assertIs(report.open_link(url), True)
            self.assertEqual(self.started, [([report.explorer(), url],)])
            self.started.clear()
            with mock.patch.object(report.subprocess, 'Popen', fail):
                self.assertIs(report.open_link(url), False)
        self.assertEqual(self.browser, [])

    def test_explorer_by_full_path(self):
        """Explorer gọi bằng đường dẫn đầy đủ trong %SystemRoot% (tên trần: Windows tìm thư mục chương trình trước)."""
        url = report.ISSUE_URL + '?template=bug.yml'
        zip_path = os.path.join(self.tmp, 'a b', 'Arkysuite-report.zip')
        with mock.patch.dict(os.environ, SystemRoot='D:\\Win'):
            with mock.patch.object(report, '_elevated', lambda: True):
                self.assertIs(report.open_link(url), True)
            report.reveal(zip_path)
        self.assertEqual(self.started, [(['D:\\Win\\explorer.exe', url],),
                                        (f'"D:\\Win\\explorer.exe" /select,"{os.path.normpath(zip_path)}"',)])
        self.started.clear()


# ------------------------------------------------------------ cửa sổ
class TkCase(Fake):
    """Nền cho test cần Tk: một cửa sổ gốc ẩn; open_link, copy_text, reveal chỉ ghi lại lời gọi."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()                         # cửa sổ báo lỗi gắn với cửa sổ ẩn này nên cũng không hiện ra

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        super().setUp()
        self.opened, self.copied, self.revealed, self.browser_ok = [], [], [], True
        for p in sandbox_report(self, ask=False):  # open_link trả về self.browser_ok; webbrowser.open vẫn ghi vào self.browser
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        for win in list(report._windows.values()):
            win.report.close()
        self.root.update()
        super().tearDown()

    def open(self, kind='bug', colors=None, lang='en', **over):
        self.ctx = make_ctx(self.data, **over)
        win = report.open_report(self.root, kind, self.ctx, colors or TOOL['dark'], lang)
        self.root.update()
        return win.report

    def pump(self, done, secs=10):
        end = time.time() + secs
        while not done() and time.time() < end:
            self.root.update()
            time.sleep(0.02)
        return done()

    def files(self, pictures):
        log = os.path.join(self.tmp, 'run.log')
        with open(log, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'start {PROFILE}\n')
        shot = os.path.join(self.tmp, 'shot.png')
        with open(shot, 'wb') as f:
            f.write(b'png' * 1000)
        return [('logs/run.log', log, True), ('logs/shot.png', shot, False)]


class WindowTest(TkCase):
    def test_builds_in_both_languages_and_all_themes(self):
        for lang in ('en', 'vi'):
            for name, colors in THEMES:
                for kind in ('bug', 'idea'):
                    with self.subTest(lang=lang, theme=name, kind=kind):
                        rw = self.open(kind, colors, lang, make_file=self.files, pictures='game')
                        w = rw.widgets
                        self.assertEqual(rw.win.title(), report.text('title_' + kind, lang))
                        self.assertNotIn('heading', w)      # thanh tiêu đề đã ghi tên cửa sổ: không lặp lại (08/12)
                        if kind == 'idea':          # báo lỗi: không có câu giới thiệu (08/12)
                            self.assertEqual(w['intro'].cget('text'), report.text('intro_idea', lang))
                        else:
                            self.assertNotIn('intro', w)
                        for key in ('go_github', 'go_private', 'go_github_note', 'go_private_note'):
                            self.assertEqual(w[key].cget('text'), report.text(key, lang))
                        if kind == 'bug':
                            box = w['details_box']
                            self.assertEqual(box.get('1.0', 'end-1c'), report.details_text(self.ctx, lang))
                            self.assertEqual(str(box.cget('state')), 'disabled')
                            self.assertEqual(w['details_include'].check.label.cget('text'),
                                             report.text('details_include', lang))
                            self.assertEqual(w['details_scrubbed'].cget('text'), report.text('details_scrubbed', lang))
                            self.assertEqual(w['details_toggle'].cget('text'), report.text('details_show', lang))
                            self.assertEqual(w['file_title'].cget('text'), report.text('file_title', lang))
                            self.assertEqual(w['file_create'].cget('text'), report.text('file_create', lang))
                            self.assertTrue(rw.include.get())
                        else:                       # góp ý: không có thông tin kỹ thuật, không có file
                            self.assertFalse({'details_box', 'details_include', 'file_create'} & set(w))
                        # nút chính là Gửi riêng (08/12), cột trái: tô màu nhấn, chữ trắng trên nền sáng / màu nền trên nền
                        # tối; Enter bấm nút này. GitHub là nút phụ, cột phải
                        dark = name.endswith('dark')
                        self.assertEqual((w['go_private'].cget('bg'), w['go_private'].cget('fg')),
                                         (colors['accent'], colors['bg'] if dark else '#ffffff'))
                        self.assertEqual(w['go_github'].cget('bg'), colors['panel'])
                        self.assertIs(rw.main, w['go_private'])
                        self.assertEqual([int(w[k].master.grid_info()['column']) for k in ('go_private', 'go_github')], [0, 1])
                        # không còn phần nào màu xám mặc định của Windows: mọi nền là màu của bảng màu
                        allowed = {colors[k].lower() for k in ('bg', 'panel', 'accent', 'border')}
                        wrong = [(x.winfo_class(), x.cget('bg')) for x in descendants(rw.win)
                                 if x.cget('bg').lower() not in allowed]
                        self.assertEqual(wrong, [])
                        self.assertLessEqual(abs(rw.win.winfo_reqwidth() - rw.px(rw.WIDTH)), 2)
                        rw.close()

    def test_width_follows_the_screen_scale(self):
        old = self.root.tk.call('tk', 'scaling')
        self.root.tk.call('tk', 'scaling', 2.0)     # 144 dpi = 150 %
        try:
            rw = self.open('bug', make_file=self.files)
            self.assertAlmostEqual(rw.scale, 1.5, places=2)     # Tk làm tròn: 1i = 143.86 điểm ảnh
            self.assertLessEqual(abs(rw.win.winfo_reqwidth() - 780), 3)
        finally:
            self.root.tk.call('tk', 'scaling', old)

    def test_file_part_only_with_make_file(self):
        rw = self.open('bug')
        self.assertFalse({'file_title', 'file_create', 'file_pictures'} & set(rw.widgets))
        rw = self.open('bug', make_file=self.files)                      # cùng loại, còn ở bước 1: dựng lại với ctx mới
        self.assertTrue({'file_title', 'file_create'} <= set(rw.widgets))
        rw.close()
        rw = self.open('bug', make_file=self.files)
        self.assertTrue({'file_title', 'file_create'} <= set(rw.widgets))
        self.assertNotIn('file_pictures', rw.widgets)                    # pictures None: không có ô tích ảnh
        self.assertEqual(rw.widgets['file_done'].winfo_manager(), '')
        self.assertEqual(rw.widgets['file_show'].master.winfo_manager(), '')
        rw.close()
        for kind, key in (('game', 'file_pictures'), ('drafts', 'file_drafts')):
            for lang in ('en', 'vi'):
                rw = self.open('bug', lang=lang, make_file=self.files, pictures=kind)
                check = rw.widgets['file_pictures'].check
                self.assertEqual(check.label.cget('text'), report.text(key, lang))
                self.assertFalse(rw.pictures.get(), 'ô tích ảnh phải tắt sẵn')
                check.toggle()
                self.assertTrue(rw.pictures.get())
                rw.close()

    def test_make_the_file(self):
        rw = self.open('bug', make_file=self.files, pictures='game')
        pictures = rw.widgets['file_pictures']
        self.assertEqual(pictures.winfo_manager(), '')          # ô tích ảnh chỉ hiện sau lần tạo file đầu (08/12)
        pictures.check.toggle()
        rw.widgets['file_create'].invoke()
        self.assertTrue(self.pump(lambda: rw.widgets['file_show'].master.winfo_manager() == 'pack'), 'chưa tạo xong file')
        self.assertEqual(pictures.winfo_manager(), 'pack')
        order = rw.body.pack_slaves()
        self.assertGreater(order.index(pictures), order.index(rw.widgets['file_done']))     # dưới dòng tên file
        self.assertEqual(rw.widgets['file_title'].master, rw.widgets['file_create'].master.master)    # cùng một dòng
        self.assertRegex(rw.widgets['file_done'].cget('text'), r'^File created \(\d+\.\d MB\)\. Attach it on the form\.$')
        self.assertEqual(rw.widgets['file_create'].cget('text'), report.text('file_again', 'en'))   # đã tạo: nút thành Tạo lại
        self.assertEqual(str(rw.widgets['go_github'].cget('state')), 'normal')
        with zipfile.ZipFile(rw.file) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log', 'logs/shot.png'])
            self.assertEqual(z.read('logs/run.log').decode('utf-8'), 'start %USERPROFILE%\n')
        rw.widgets['file_show'].invoke()
        self.assertEqual(self.revealed, [rw.file])
        rw.set_making(True)                         # đang tạo file: khoá nút tạo file và hai nút gửi
        self.assertEqual({str(rw.widgets[k].cget('state')) for k in ('file_create', 'go_github', 'go_private')},
                         {'disabled'})
        rw.set_making(False)

    def test_busy_note(self):
        busy = [True]
        rw = self.open('bug', make_file=self.files, busy=lambda: busy[0])     # tool không có phần bị bỏ khi đang chạy
        self.assertEqual(rw.widgets['file_busy'].winfo_manager(), '')
        rw.close()
        rw = self.open('bug', make_file=self.files, busy=lambda: busy[0], busy_note=True)    # Secret Shop
        self.assertEqual(rw.widgets['file_busy'].winfo_manager(), 'pack')
        self.assertEqual(rw.widgets['file_busy'].cget('text'), report.text('file_busy', 'en'))
        busy[0] = False
        rw.win.after_cancel(rw.busy_job)
        rw.watch_busy()
        self.assertEqual(rw.widgets['file_busy'].winfo_manager(), '')

    def test_old_version_notice(self):
        rw = self.open('bug', lang='vi', latest=lambda: 'v2.5.0')
        self.assertEqual(rw.widgets['old_version'].cget('text'),
                         report.text('old_version', 'vi', have='2.4.0', latest='2.5.0'))
        rw.widgets['download'].invoke()
        self.assertEqual(self.opened, [report.RELEASES_URL])
        rw.close()
        for latest in (None, '2.4.0', 'v2.3.9', 'soon'):
            rw = self.open('bug', latest=lambda v=latest: v)
            self.assertNotIn('old_version', rw.widgets, latest)
            rw.close()

    def test_next_step_after_the_browser_opened(self):
        rw = self.open('bug', lang='vi', make_file=self.files)
        rw.go('github')
        self.assertEqual(self.opened, [rw.url])
        self.assertTrue(rw.url.startswith(report.ISSUE_URL + '?template=bug.yml&'))
        self.assertEqual(self.copied, [report.full_text(self.ctx, 'vi')])
        w = rw.widgets
        self.assertEqual(w['next'].cget('text'), report.text('next_bug', 'vi'))
        self.assertEqual(w['next_hidden'].cget('text'), report.text('next_hidden', 'vi'))
        self.assertEqual(w['thanks'].cget('text'), report.text('thanks', 'vi'))
        self.assertFalse({'no_browser', 'link', 'copy_link', 'details_box', 'file_create'} & set(w))
        self.assertNotIn('copy_details', w)         # trình duyệt đã mở: không có nút Chép thông tin
        w['open_again'].invoke()                    # Mở lại trang: chép lại thông tin vào clipboard (thay nút Chép lại)
        self.assertEqual(self.opened, [rw.url, rw.url])
        self.assertEqual(self.copied, [rw.clip, rw.clip])
        self.assertIs(report.window('secret-shop'), rw.win)
        w['close'].invoke()
        self.assertIsNone(report.window('secret-shop'))

    def test_next_step_without_a_browser(self):
        self.browser_ok = False
        rw = self.open('bug')
        rw.go('private')
        self.assertTrue(rw.url.startswith(report.REPORT_PAGE + '#go=private&kind=bug&'))
        w = rw.widgets
        self.assertEqual(w['no_browser'].cget('text'), report.text('no_browser', 'en'))
        self.assertEqual((w['link'].get(), str(w['link'].cget('state'))), (rw.url, 'readonly'))
        self.assertNotIn('next_hidden', w)
        words = w['next'].cget('text')             # bỏ câu đầu; câu cuối chỉ tới nút Chép thông tin (08/12)
        self.assertFalse(words.startswith('Your browser is open'), words)
        self.assertTrue(words.endswith(report.text('next_paste_details', 'en')), words)
        self.assertEqual(w['copy_details'].cget('text'), report.text('copy_details', 'en'))
        w['copy_link'].invoke()
        self.assertEqual(self.copied[-1], rw.url)
        w['copy_details'].invoke()
        self.assertEqual(self.copied[-1], rw.clip)
        self.browser_ok = True                       # bấm "Mở lại trang", lần này trình duyệt mở được
        w['open_again'].invoke()
        self.assertFalse({'no_browser', 'link', 'copy_link', 'copy_details'} & set(rw.widgets))
        self.assertEqual(rw.widgets['next'].cget('text'), report.text('next_bug', 'en'))
        rw.close()
        self.browser_ok = False                      # góp ý không chép gì: không có nút Chép thông tin
        rw = self.open('idea')
        rw.go('private')
        self.assertIn('no_browser', rw.widgets)
        self.assertNotIn('copy_details', rw.widgets)
        self.assertEqual(rw.widgets['next'].cget('text'), report.text('next_idea', 'en').replace('Your browser is open. ', ''))

    def test_unticked_details_and_feedback_send_only_the_first_line(self):
        rw = self.open('bug')
        rw.widgets['details_include'].check.toggle()
        self.assertFalse(rw.include.get())
        self.assertEqual(rw.widgets['details_box'].cget('fg'), TOOL['dark']['muted'])
        rw.go('github')
        self.assertEqual(self.copied, [report.intro_line(self.ctx, 'en')])
        self.assertNotIn('env=', rw.url)
        rw.close()
        rw = self.open('idea', lang='vi')
        rw.go('private')
        self.assertEqual(self.copied, [report.intro_line(self.ctx, 'en')])     # góp ý: không chép gì thêm
        self.assertTrue(rw.url.startswith(report.REPORT_PAGE + '#go=private&kind=idea&') and 'env=' not in rw.url)
        self.assertEqual(rw.widgets['next'].cget('text'), report.text('next_idea', 'vi'))

    def test_keys_and_one_window_per_tool(self):
        rw = self.open('bug')
        self.assertTrue(rw.win.bind('<Escape>') and rw.win.bind('<Return>'))
        rw.opened -= 1                              # đã mở được một lúc (Enter không bị bỏ qua)
        rw.enter()                                  # Enter = nút chính (Gửi riêng, từ 08/12)
        self.assertEqual(len(self.opened), 1)
        self.assertTrue(rw.url.startswith(report.REPORT_PAGE + '#go=private&kind=bug&'), rw.url)
        self.assertIn('next', rw.widgets)
        same = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en')     # bước 2: đưa cửa sổ lên
        self.assertIs(same, rw.win)
        idea = self.open('idea')                    # loại khác: thay cửa sổ cũ
        self.assertFalse(rw.win.winfo_exists())
        self.assertIs(report.window('secret-shop'), idea.win)
        hub = self.open('bug', HUB['light'], tool='Arkysuite', key='hub')     # tool khác: cửa sổ riêng
        self.assertIs(report.window('secret-shop'), idea.win)
        self.assertIs(report.window('hub'), hub.win)

    def test_error_given_when_the_tool_has_none(self):
        win = report.open_report(self.root, 'bug', make_ctx(self.data, last_error=lambda: ''), HUB['dark'], 'en',
                                 error='KeyError: 3\n  File "' + PROFILE + '\\x.py"')
        self.assertIn('\nLast error: KeyError: 3\n  File "%USERPROFILE%\\x.py"', win.report.details)

    def test_enter_waits_and_ignores_a_held_key(self):
        """Enter ngay khi cửa sổ vừa mở (Enter của hộp hỏi) và Enter tự lặp khi giữ phím không bấm nút gửi."""
        press = type('Key', (), {'time': 0})
        rw = self.open('bug')
        press.time = 100
        rw.enter(press)                             # vừa mở: bỏ qua
        self.assertEqual(self.opened, [])
        rw.enter_up(press)
        rw.opened -= 1                          # đã mở được một giây
        press.time = 200
        rw.enter(press)                             # giữ phím: KeyPress lặp, không có KeyRelease ở giữa
        rw.enter(press)
        self.assertEqual(len(self.opened), 1)
        self.assertIn('next', rw.widgets)
        press.time = 300
        rw.enter_up(press)                          # kiểu X11: cặp KeyRelease + KeyPress cùng thời điểm khi giữ phím
        rw.enter(press)
        self.assertTrue(rw.win.winfo_exists())
        rw.enter_up(type('Key', (), {'time': 900}))
        press.time = 1000
        rw.enter(press)                             # lần bấm mới: nút chính bước 2 là Đóng
        self.assertFalse(rw.win.winfo_exists())

    def test_reopen_gives_fresh_details(self):
        """Mở lại khi cửa sổ cũ còn ở bước 1, hoặc kèm lỗi vừa xảy ra: dựng lại, thông tin kỹ thuật và đường dẫn mới."""
        state = {'error': ''}
        rw = self.open('bug', make_file=self.files, last_error=lambda: state['error'])
        self.assertTrue(rw.details.endswith('\nLast error: none'))
        state['error'] = 'KeyError: 9'
        win = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en')
        self.assertIsNot(win, rw.win)
        self.assertFalse(rw.win.winfo_exists())
        self.assertTrue(win.report.details.endswith('\nLast error: KeyError: 9'))
        self.assertEqual(win.report.widgets['details_box'].get('1.0', 'end-1c'), win.report.details)
        win.report.file = os.path.join(self.tmp, 'made.zip')      # đã tạo file: giữ cửa sổ (đưa lên)
        self.assertIs(report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en'), win)
        win.report.file = None
        win.report.go('github')                     # bước 2, không có lỗi mới: giữ cửa sổ
        self.assertIs(report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en'), win)
        state['error'] = ''
        new = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en', error='ValueError: boom')
        self.assertIsNot(new, win)                  # có lỗi vừa xảy ra: luôn dựng lại
        self.assertTrue(new.report.details.endswith('\nLast error: ValueError: boom'))
        new.report.go('github')
        env = urllib.parse.parse_qs(urllib.parse.urlsplit(new.report.url).query)['env'][0]
        self.assertTrue(env.endswith('\nLast error: ValueError: boom'))

    def test_next_step_points_to_the_file(self):
        """Bước 2 nhắc file báo lỗi vừa tạo (kéo thả vào form) và có nút Mở thư mục chứa file."""
        for lang in ('en', 'vi'):
            rw = self.open('bug', lang=lang, make_file=self.files)
            rw.widgets['file_create'].invoke()
            self.assertTrue(self.pump(lambda: rw.file is not None), 'chưa tạo xong file')
            rw.go('github')
            w = rw.widgets
            self.assertEqual(w['next_file'].cget('text'), report.text('next_file', lang))
            self.assertEqual(w['file_show'].cget('text'), report.text('file_show', lang))
            self.assertLessEqual(rw.win.winfo_reqwidth(), rw.px(rw.WIDTH) + 2)       # 4 nút vẫn vừa một hàng
            w['file_show'].invoke()
            self.assertEqual(self.revealed[-1], rw.file)
            os.remove(rw.file)                      # file đã bị xoá: không nhắc, không có nút
            rw.next_panel(True)
            self.assertFalse({'next_file', 'file_show'} & set(rw.widgets))
            rw.close()
        rw = self.open('bug')                       # không tạo file: không nhắc
        rw.go('github')
        self.assertFalse({'next_file', 'file_show'} & set(rw.widgets))

    def test_feedback_leaves_the_clipboard_alone(self):
        """Góp ý: không chép gì vào clipboard, kể cả khi bấm Mở lại trang; báo lỗi vẫn chép."""
        for route in ('github', 'private'):
            rw = self.open('idea')
            rw.go(route)
            rw.widgets['open_again'].invoke()
            self.assertEqual(self.copied, [])
            self.assertNotIn('copy_details', rw.widgets)
            self.assertEqual(len(self.opened), 2)
            self.opened.clear()
            rw.close()
        rw = self.open('bug')
        rw.go('github')
        self.assertEqual(len(self.copied), 1)
        rw.widgets['open_again'].invoke()
        self.assertEqual(self.copied, [rw.clip, rw.clip])

    def test_fits_the_work_area_of_its_monitor(self):
        """Cửa sổ nằm trong vùng dùng được của màn hình (trừ taskbar); thấp hơn chiều cao cửa sổ thì ô thông tin còn 4 dòng."""
        left, top, right, bottom = report.ReportWindow.work_area(self.root)       # hỏi Windows thật (chỉ đọc)
        self.assertTrue(right > left and bottom > top)
        for area, lines in (((0, 0, 3000, 3000), 7), ((100, 50, 1600, 400), 4)):
            with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget, a=area: a)):
                rw = self.open('bug', make_file=self.files, latest=lambda: 'v9.0.0')
                x = int(re.findall(r'[+-]\d+', rw.win.geometry())[-2])
                self.assertTrue(area[0] <= x <= area[2] - rw.win.winfo_reqwidth(), (x, area))
                # ô thông tin đóng sẵn: mở ra (08/12). Cửa sổ không hiện (cửa sổ gốc ẩn) nên winfo_x là 0: chỉ xét y sau đó
                press(rw.widgets['details_toggle'], '<Button-1>')
                self.root.update()
            self.assertEqual(rw.widgets['details_box'].master.winfo_manager(), 'pack')
            self.assertEqual(int(rw.widgets['details_box'].cget('height')), lines, area)
            y = int(re.findall(r'[+-]\d+', rw.win.geometry())[-1])
            self.assertGreaterEqual(y, area[1])
            if lines == 7:                          # màn hình đủ cao: đáy cửa sổ không lọt xuống taskbar
                self.assertLessEqual(y + rw.win.winfo_reqheight() + rw.px(40), area[3])
            rw.close()

    def test_details_lines_come_back_on_a_larger_screen(self):
        """Ô thông tin đã thấp còn 4 dòng (màn hình thấp): màn hình đủ cao trở lại thì đóng / mở lại cho 7 dòng (08/12)."""
        area = [(100, 50, 1600, 400)]
        with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget: area[0])):
            rw = self.open('bug', make_file=self.files)
            toggle, box = rw.widgets['details_toggle'], rw.widgets['details_box']
            press(toggle, '<Button-1>')
            self.root.update()
            self.assertEqual(int(box.cget('height')), rw.SHORT_DETAILS)
            area[0] = (0, 0, 3000, 3000)
            press(toggle, '<Button-1>')             # Ẩn rồi Xem lại
            press(toggle, '<Button-1>')
            self.root.update()
            self.assertEqual(int(box.cget('height')), rw.DETAILS_LINES)
            self.assertEqual(rw.DETAILS_LINES, 7)

    def test_tab_order_follows_the_screen(self):
        """Tab đi theo thứ tự trên màn hình: ô tích rồi Xem ▸; Mở thư mục (bên trái) rồi Tạo lại (08/12). Cửa sổ không hiện
        nên không gọi được tk_focusNext: xét thứ tự xếp chồng (winfo_children) của các widget nhận Tab."""
        rw = self.open('bug', make_file=self.files)
        order = rw.widgets['details_toggle'].master.winfo_children()
        self.assertLess(order.index(rw.widgets['details_include']), order.index(rw.widgets['details_toggle']))
        order = rw.file_row.winfo_children()
        self.assertLess(order.index(rw.widgets['file_show'].master), order.index(rw.widgets['file_create'].master))

    def test_details_hidden_until_shown(self):
        """Ô thông tin kỹ thuật đóng sẵn; Xem ▸ (chuột, Space, Enter) mở ra và thành Ẩn ▾, bấm lại thì đóng (08/12)."""
        for lang in ('en', 'vi'):
            rw = self.open('bug', lang=lang)
            frame, toggle = rw.widgets['details_box'].master, rw.widgets['details_toggle']
            self.assertEqual(frame.winfo_manager(), '')
            self.assertEqual(toggle.cget('text'), report.text('details_show', lang))
            self.assertEqual(rw.widgets['details_include'].master, toggle.master)     # ô tích, ghi chú, nút chữ: một dòng
            self.assertEqual(rw.widgets['details_scrubbed'].master, toggle.master)
            for key in ('<Button-1>', '<space>', '<Return>'):
                with self.subTest(lang=lang, key=key):
                    height = rw.win.winfo_reqheight()
                    press(toggle, key)
                    self.root.update()
                    self.assertEqual(frame.winfo_manager(), 'pack')
                    self.assertEqual(toggle.cget('text'), report.text('details_hide', lang))
                    self.assertGreater(rw.win.winfo_reqheight(), height)
                    press(toggle, key)
                    self.root.update()
                    self.assertEqual(frame.winfo_manager(), '')
                    self.assertEqual(toggle.cget('text'), report.text('details_show', lang))
            self.assertEqual(self.opened, [])       # Enter trên nút chữ không bấm nút gửi
            rw.close()

    def test_check_box_centred_on_the_text(self):
        """Ô tích ngang tâm chữ của dòng đầu (0,3 em trên đường chân chữ), thấp hơn tâm cả dòng như trước (08/12)."""
        rw = self.open('bug', make_file=self.files, pictures='game')
        font = tkfont.Font(root=self.root, family='Segoe UI', size=10)
        ascent, line = font.metrics('ascent'), font.metrics('linespace')
        em = rw.win.winfo_fpixels('1p') * 10
        for name in ('details_include', 'file_pictures'):
            check = rw.widgets[name].check
            pady = [int(n) for n in re.findall(r'\d+', str(check.box.pack_info()['pady']))]
            want = max(0, round(1 + ascent - 0.3 * em - check.size / 2))
            self.assertEqual(pady[0], want, name)
            self.assertGreater(pady[0], (line - check.size) // 2, name)

    def test_details_box_is_reachable_by_keyboard(self):
        """Ô thông tin kỹ thuật (chỉ đọc) nhận Tab, phím mũi tên / Page Up / Page Down cuộn nó."""
        rw = self.open('bug', details=lambda: [(f'Line {i}', 'x') for i in range(30)])
        box = rw.widgets['details_box']
        self.assertEqual(str(box.cget('takefocus')), '1')
        for key in ('<Up>', '<Down>', '<Prior>', '<Next>', '<Home>', '<End>'):
            self.assertTrue(box.bind(key), key)


class AskTest(TkCase):
    """Lời mời báo lỗi sau một lỗi bất ngờ: một lần mỗi tool trong một lần chạy, không bao giờ khi tool đang chạy."""

    def setUp(self):
        super().setUp()
        self.asked, self.answer = [], False

        def ask(title, message, **kw):
            self.asked.append((title, message, kw.get('icon')))
            return self.answer
        p = mock.patch.object(report.messagebox, 'askyesno', ask)
        p.start()
        self.addCleanup(p.stop)

    def test_once_per_tool(self):
        ctx = make_ctx(self.data)
        self.assertTrue(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: x'))
        self.assertFalse(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: y'))
        self.assertEqual(self.asked, [('Secret Shop', report.text('ask_error', 'en', error='ValueError: x'), 'error')])
        self.assertIsNone(report.window('secret-shop'))             # trả lời Không: không mở gì
        gear = make_ctx(self.data, tool='Gear Check', key='gear-check')
        self.assertTrue(report.ask_after_error(self.root, gear, TOOL['light'], 'vi', 'ValueError: z'))
        self.assertEqual(self.asked[-1][:2], ('Gear Check', report.text('ask_error', 'vi', error='ValueError: z')))

    def test_never_while_busy(self):
        busy = [True]
        ctx = make_ctx(self.data, busy=lambda: busy[0])
        self.assertFalse(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: x'))
        self.assertEqual(self.asked, [])
        busy[0] = False
        self.assertTrue(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: y'))
        self.assertEqual(len(self.asked), 1)

    def test_never_while_another_tool_runs_in_the_hub(self):
        """Trong cửa sổ chung, tool khác đang tự bấm vào game (EmbeddedRoot.blocked): không hỏi, lần hỏi vẫn còn."""
        self.root.blocked = 'Auto Repeat Battle'
        self.addCleanup(lambda: delattr(self.root, 'blocked'))
        frame = tk.Frame(self.root)
        self.addCleanup(frame.destroy)
        ctx = make_ctx(self.data)
        self.assertFalse(report.ask_after_error(frame, ctx, TOOL['dark'], 'en', 'ValueError: x'))
        self.assertEqual(self.asked, [])
        self.root.blocked = None                    # tool kia đã dừng
        self.assertTrue(report.ask_after_error(frame, ctx, TOOL['dark'], 'en', 'ValueError: y'))
        self.assertEqual(len(self.asked), 1)

    def test_yes_opens_the_report(self):
        self.answer = True
        error = 'KeyError: 3\n  File "' + PROFILE + '\\x.py", line 1\n' + 'x' * 1000
        report.ask_after_error(self.root, make_ctx(self.data, last_error=lambda: ''), HUB['light'], 'vi', error)
        self.assertLessEqual(len(self.asked[0][1]), len(report.text('ask_error', 'vi', error='')) + 300)
        win = report.window('secret-shop')
        self.assertEqual((win.report.kind, win.report.lang), ('bug', 'vi'))
        self.assertIn('\nLast error: KeyError: 3\n', win.report.details)
        self.assertNotIn(USER, win.report.details)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')      # unittest in tên test (và dòng đầu docstring tiếng Việt) ra stderr
    unittest.main(verbosity=2)
