"""Fake user, computer and folder names, temp files. Never opens a real browser or Explorer, touches the
clipboard or real %LOCALAPPDATA% data, or sends anything (sandbox_report: report.feedback_url
returns None). Run: python tests/test_report.py (from arkysuite)."""
import json
import os
import re
import shutil
import string
import struct
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import unittest
import urllib.parse
import zipfile
import zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'shared'))
sys.path.append(HERE)
import report  # noqa: E402
import support  # noqa: E402
import theme  # noqa: E402
from fakes import button_fill, sandbox_report  # noqa: E402

USER = 'Nguyễn Văn An'
PROFILE = 'C:\\Users\\' + USER
SHORT = 'C:\\Users\\NGUYNV~1'
LOCAL = PROFILE + '\\AppData\\Local'
PC = 'DESKTOP-K7Q2ZX'
APP = LOCAL + '\\Programs\\Arkysuite'
SPEC_KEYS = {'title_bug', 'title_idea', 'intro_idea', 'old_version', 'download', 'summary', 'what', 'what_hint', 'idea_box',
             'attach', 'attach_note', 'details_show', 'details_hide', 'file_pictures', 'file_drafts', 'stop_picture', 'game_picture', 'file_busy', 'contact',
             'private_note', 'private_note_idea', 'send', 'send_again', 'cancel', 'sending', 'uploading', 'need_summary',
             'need_idea', 'sent', 'sent_note', 'copy_id', 'copied', 'check_status', 'close', 'github_bug', 'github_idea', 'ask_error'}


TOOL = theme.PALETTES
HUB = theme.HUB_PALETTES
THEMES = [('tool dark', TOOL['dark']), ('tool light', TOOL['light']), ('hub dark', HUB['dark']), ('hub light', HUB['light'])]


def fake_short(path):
    """Fake GetShortPathNameW: a real machine may not create 8.3 names."""
    return SHORT + path[len(PROFILE):] if path.lower().startswith(PROFILE.lower()) else ''


def make_ctx(data, **over):
    ctx = {'tool': 'Secret Shop', 'key': 'secret-shop', 'version': '2.4.0', 'data': data,
           'details': lambda: [('Source', 'Emulator LDPlayer 9 (1280 x 720)'), ('Run', 'stopped (Skystone limit reached)')],
           'last_error': lambda: 'ValueError: could not read the gold amount\n  File "' + PROFILE + '\\shop.py", line 812',
           'log_tail': lambda: '12:00:01 start\n12:00:05 refresh 1',
           'make_file': None, 'busy': lambda: False, 'latest': lambda: None}
    ctx.update(over)
    return ctx


def png(width, height, color):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = (b'\0' + bytes(color) * width) * height
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


def press(widget, key):
    """The report window hangs on a hidden root and is never mapped, so Tk ignores event_generate on it:
    run the binding's Tcl command directly (event %x fields are 0)."""
    script = widget.bind(key)
    assert script, key
    script = re.sub(r'%(.)', lambda m: str(widget) if m.group(1) == 'W' else '0', script)
    widget.tk.eval('foreach _ 1 {' + script + '}')


def slot(body, widget):
    """The window is not mapped, so coordinates cannot be measured: returns the pack order of the direct
    child frame of body that holds `widget`, then the order inside that frame."""
    path = []
    while widget is not body:
        parent = widget.master
        slaves = parent.pack_slaves()
        path.insert(0, slaves.index(widget) if widget in slaves else -1)
        widget = parent
    return path


def descendants(widget):
    out = [widget]
    for child in widget.winfo_children():
        out += descendants(child)
    return out


class Fake(unittest.TestCase):
    """Fake environment for every test: webbrowser.open and subprocess.Popen only record the calls
    (no browser, no program is run)."""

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
        report._prompts.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.assertEqual(self.browser, [], 'webbrowser.open bị gọi')
        self.assertEqual(self.started, [], 'có chương trình được chạy')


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
            (LOCAL + '\\ArkysuiteOld\\x', '%USERPROFILE%\\AppData\\Local\\ArkysuiteOld\\x'),
        ])

    def test_b_user_folder_in_every_spelling(self):
        self.check([
            (PROFILE + '\\Documents\\a.txt', '%USERPROFILE%\\Documents\\a.txt'),
            ('C:\\USERS\\NGUYỄN VĂN AN\\Desktop', '%USERPROFILE%\\Desktop'),
            ('c:/users/nguyễn văn an/desktop', '%USERPROFILE%/desktop'),
            (PROFILE.replace('\\', '\\\\') + '\\\\x.py', '%USERPROFILE%\\\\x.py'),
            (SHORT + '\\AppData\\Local\\Temp\\x', '%USERPROFILE%\\AppData\\Local\\Temp\\x'),
            (json.dumps(PROFILE + '\\Documents'), json.dumps('%USERPROFILE%\\Documents')),
            ('file:///' + urllib.parse.quote(PROFILE.replace('\\', '/') + '/Desktop/x.png', safe=':/'),
             'file:///%USERPROFILE%/Desktop/x.png'),
            (PROFILE + 'h\\x', 'C:\\Users\\<user>\\x'),
        ])
        self.assertIn('\\u1ec5', json.dumps(PROFILE))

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
            self.check([('Run as Administrator', 'Run as Administrator'),
                        ('C:\\Users\\Administrator\\x', '%USERPROFILE%\\x')])
        with mock.patch.dict(os.environ, USERNAME='An', USERPROFILE='C:\\Users\\An', COMPUTERNAME='PC'):
            self.check([('An apple on the PC', 'An apple on the PC')])

    def test_e_players_and_devices(self):
        self.check([('player Kise id 123456789 won', 'player <player> id <player> won'),
                    ('Lụa thắng', '<player> thắng')], names=['Kise', '123456789', 'Lụa'])
        self.check([
            ('serial=R58M12ABCDE', 'serial=<device>'),
            ('"adb_serial": "R58M12ABCDE"', '"adb_serial": "<device>"'),
            ('adb -s 0123ABCD shell', 'adb -s <device> shell'),
            ('R58M12ABCDE\tdevice product:x', '<device>\tdevice product:x'),
            ('adb-R58M12ABCDE-AbCdEf._adb-tls-connect._tcp', '<device>'),
            ('serial=emulator-5554', 'serial=emulator-5554'),
            ('adb -s 127.0.0.1:5555 shell', 'adb -s 127.0.0.1:5555 shell'),
            ('adb -s localhost:5565 shell', 'adb -s localhost:5565 shell'),
            ('emulator-5556\tdevice', 'emulator-5556\tdevice'),
        ])

    def test_e_adb_device_not_found(self):
        """Errors from adb itself: the phone serial number is masked, the emulator one is kept."""
        self.check([
            ('AdbError("adb: device \'R58M123ABC\' not found")', 'AdbError("adb: device \'<device>\' not found")'),
            ("error: device 'R58M123ABC' not found", "error: device '<device>' not found"),
            ("adb: device 'emulator-5554' not found", "adb: device 'emulator-5554' not found"),
            ("adb: device '127.0.0.1:5555' not found", "adb: device '127.0.0.1:5555' not found"),
        ])

    def test_i_encoded_paths_network_folders_and_onedrive(self):
        quote = urllib.parse.quote
        self.check([
            (quote(PROFILE + '\\Documents\\a.txt', safe=''), '%USERPROFILE%%5CDocuments%5Ca.txt'),
            (quote(PROFILE.replace('\\', '/') + '/x.png', safe=''), '%USERPROFILE%%2Fx.png'),
            (quote(SHORT + '\\Temp', safe=''), '%USERPROFILE%%5CTemp'),
            ('D%3A%5CBackup%5C' + quote(USER, safe='') + '%5Cx', 'D%3A%5CBackup%5C<user>%5Cx'),
            ('\\\\NAS-NGUYEN\\Photos\\x', '\\\\<host>\\Photos\\x'),
            ('open "\\\\192.168.1.5\\share"', 'open "\\\\<host>\\share"'),
            ("'\\\\\\\\NAS\\\\share'", "'\\\\\\\\<host>\\\\share'"),
            ('\\\\?\\C:\\Games\\x', '\\\\?\\C:\\Games\\x'),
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
            ('hotkey=ctrl+alt+end keyboard=on', 'hotkey=ctrl+alt+end keyboard=on'),
        ])

    def test_g_mentions(self):
        self.check([('ping @maiduchung2004 please', 'ping @\u200bmaiduchung2004 please'),
                    ('a@b and x@', 'a@b and x@')])

    def test_h_line_still_naming_someone(self):
        self.check([
            ('ok\nnguyen van an was here\nlast', 'ok\n[line removed]\nlast'),
            ('ok\nNguyen Van An2 here', 'ok\n[line removed]'),
            ('host ' + PC.lower() + '2', '[line removed]'),
            ('first\nKise123 won', 'first\n[line removed]'),
        ], names=['Kise'])

    def test_time_of_a_recorded_draft(self):
        folder = LOCAL + '\\Arkysuite\\draft-helper\\logs\\drafts\\20261220_213638_739'
        self.check([
            (folder + '\\03_pick.jpg', '<data>\\draft-helper\\logs\\drafts\\<draft>\\03_pick.jpg'),
            (repr(folder), "'<data>\\\\draft-helper\\\\logs\\\\drafts\\\\<draft>'"),
            ('D:/tool/logs/drafts/20261220_213638/draft.json', 'D:/tool/logs/drafts/<draft>/draft.json'),
            ('logs\\drafts\\20261220_2136…', 'logs\\drafts\\<draft>…'),
            ('drafts/1/03_pick.jpg', 'drafts/1/03_pick.jpg'),
            ('logs\\run_20261220_213638.log', 'logs\\run_20261220_213638.log'),
        ])
        self.assertNotIn('2136', report.scrub(json.dumps(repr(folder))))

    def test_empty(self):
        self.assertEqual(report.scrub(''), '')
        self.assertIsNone(report.scrub(None))


class DetailsTest(Fake):
    def test_layout(self):
        ctx = make_ctx(self.data, run_details=lambda: [('Stop', 'Unknown screen')], theme=lambda: 'dark')
        d = report.details_text(ctx, 'vi')
        lines = d.split('\n')
        self.assertEqual(lines[0], 'Stop: Unknown screen')
        self.assertRegex(lines[1], r'^Windows: .+ · scale \d+% · administrator: no$')
        self.assertEqual(lines[2:5], ['Source: Emulator LDPlayer 9 (1280 x 720)', 'Run: stopped (Skystone limit reached)',
                                      'App: from source, language vi, theme dark'])
        self.assertEqual(lines[5], 'Last error: ValueError: could not read the gold amount')
        self.assertEqual(lines[6], '  File "%USERPROFILE%\\shop.py", line 812')
        self.assertNotIn(USER, d)
        self.assertTrue(report.details_text(make_ctx(self.data, last_error=lambda: ''), 'en').endswith('\nApp: from source, language en'))

    def test_length(self):
        ctx = make_ctx(self.data, details=lambda: [(f'Line {i}', 'chữ dài ' * 80) for i in range(30)],
                       last_error=lambda: 'E' * 5000)
        d = report.details_text(ctx, 'en')
        self.assertLessEqual(len(d), report.MAX_DETAILS)
        self.assertTrue(d.split('\n')[-1].startswith('Last error: EEE'), d[-80:])
        self.assertTrue(all(len(line) <= report.LINE_WIDTH for line in d.split('\n')[:-1]))

    def test_broken_tool_functions(self):
        def boom():
            raise RuntimeError('x')
        d = report.details_text(make_ctx(self.data, run_details=boom, details=boom, last_error=boom, log_tail=boom, theme=boom), 'en')
        self.assertEqual(d.count('Details: not available (RuntimeError)'), 2)
        self.assertTrue(d.endswith('\nApp: from source, language en'))

    def test_full_text(self):
        ctx = make_ctx(self.data, log_tail=lambda: '\n'.join(f'line {i} ' + 'x' * 400 for i in range(50)))
        full = report.full_text(ctx, 'en')
        self.assertTrue(full.startswith('Arkysuite 2.4.0 · Secret Shop\n' + report.details_text(ctx, 'en') + '\n\nLast log lines:\n'))
        tail = full.split('Last log lines:\n')[1].split('\n\nFull last error:')[0].split('\n')
        self.assertEqual(len(tail), report.LOG_LINES)
        self.assertTrue(tail[0].startswith('line 20 ') and all(len(line) <= report.LOG_WIDTH for line in tail))
        self.assertIn('Full last error:\nValueError: could not read the gold amount\n  File "%USERPROFILE%\\shop.py"', full)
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
        url = report.github_link('bug', ctx, d, '  Vàng\n không   đọc được ' + 'x' * 200)
        title = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)['title'][0]
        self.assertEqual(title, '[Secret Shop] ' + ('Vàng không đọc được ' + 'x' * 200)[:report.MAX_SUMMARY])

    def test_long_vietnamese_details_are_cut(self):
        ctx = make_ctx(self.data)
        long = 'Lỗi khi đọc tiền vàng, thử lại nhiều lần mà vẫn không được\n' * 100
        note = '\n' + report.CUT_NOTE
        for url, part in ((report.github_link('bug', ctx, long), 'query'),
                          (report.github_link('bug', ctx, long, 'Tóm tắt dài ' * 10), 'query')):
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
                    report.github_link('bug', ctx, d, 'labels=bug&assignees=me'), report.github_link('bug', ctx, 'x' * 5000)):
            self.assertNotIn('labels=', url)
            self.assertNotIn('assignees=', url)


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

    def make_file(self):
        return [('logs/run.log', self.log), ('settings.txt', self.settings), ('missing.log', os.path.join(self.tmp, 'none.log'))]

    def ctx(self):
        return make_ctx(self.data, make_file=self.make_file, names=lambda: ['Kise'])

    def test_text_is_scrubbed(self):
        ctx = self.ctx()
        path = report.make_zip(ctx)
        self.assertEqual(os.path.dirname(path), os.path.join(self.data, 'reports'))
        self.assertRegex(os.path.basename(path), r'^Arkysuite-secret-shop-report-\d{8}-\d{6}\.zip$')
        with zipfile.ZipFile(path) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log', 'settings.txt'])
            log = z.read('logs/run.log').decode('utf-8')
            self.assertEqual(log, '12:00 start on <pc>\n12:01 saved <data>\\x.png\n12:02 mail <email>\n12:03 player <player>\n')
            self.assertEqual(z.read('settings.txt').decode('utf-8'), 'theme: dark\nfolder: %USERPROFILE%\\Pictures\n')
            self.assertEqual(z.read('details.txt').decode('utf-8'), report.full_text(ctx, 'en'))
        details = 'chữ người chơi đã xem'
        with zipfile.ZipFile(report.make_zip(ctx, 'vi', details)) as z:
            self.assertEqual(z.read('details.txt').decode('utf-8'), details)

    def test_keeps_the_newest_reports(self):
        folder = os.path.join(self.data, 'reports')
        os.makedirs(folder)
        old = [f'Arkysuite-secret-shop-report-2020010{i}-000000.zip' for i in range(1, 8)]
        others = ['Arkysuite-gear-check-report-20200101-000000.zip', 'notes.txt']
        for name in old + others + ['Arkysuite-secret-shop-report-20200101-000000.zip.part']:
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(b'old')
        path = report.make_zip(self.ctx())
        left = sorted(os.listdir(folder))
        mine = [n for n in left if n.startswith('Arkysuite-secret-shop-report-')]
        self.assertEqual(len(mine), report.KEEP_REPORTS)
        self.assertEqual(mine, sorted(old[-(report.KEEP_REPORTS - 1):] + [os.path.basename(path)]))
        self.assertTrue(all(name in left for name in others), left)

    def test_github_files_have_their_own_folder_with_only_the_newest(self):
        private = report.make_zip(self.ctx())
        folder = os.path.join(self.data, 'reports', 'github')
        self.assertFalse(os.path.exists(folder))
        os.makedirs(folder)
        for name in ('Arkysuite-secret-shop-report-20200101-000000.zip', 'Arkysuite-hub-report-20990101-000000.zip',
                     'Arkysuite-hub-report-20200101-000000.zip.part', 'notes.txt'):
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(b'old')
        path = report.make_zip(self.ctx(), public=True)
        self.assertEqual(os.path.dirname(path), folder)
        self.assertEqual(sorted(os.listdir(folder)), [os.path.basename(path), 'notes.txt'])
        self.assertTrue(os.path.isfile(private))
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, 'reports'))), [os.path.basename(private), 'github'])

    def test_run_logs_of_draft_helper_are_never_public(self):
        os.makedirs(self.data, exist_ok=True)
        log = os.path.join(self.data, 'run_20261225_100000.log')
        with open(log, 'w', encoding='utf-8') as f:
            f.write('pick me card=1\n')
        ctx = {**self.ctx(), 'key': 'draft-helper', 'make_file': lambda: [('logs/run_20261225_100000.log', log)]}
        for public in (False, True):
            with zipfile.ZipFile(report.make_zip(ctx, public=public)) as z:
                self.assertEqual('logs/run_20261225_100000.log' in z.namelist(), not public)

    def test_pictures_are_never_public(self):
        with self.assertRaises(ValueError):
            report.make_zip(self.ctx(), shots=[('drafts/1/a.jpg', b'x')], public=True)
        self.assertFalse(os.path.exists(os.path.join(self.data, 'reports')))

    def test_pictures_go_in_unchanged(self):
        ctx = dict(self.ctx(), make_file=lambda: [('settings.txt', self.settings)])
        shots = [('drafts/1/a.jpg', os.urandom(5000)), ('drafts/1/draft.json', '{"player": "Kise", "me": "' + USER + '"}')]
        with zipfile.ZipFile(report.make_zip(ctx, shots=shots)) as z:
            self.assertEqual(z.namelist(), ['details.txt', 'settings.txt', 'drafts/1/a.jpg', 'drafts/1/draft.json'])
            self.assertEqual(z.read('drafts/1/a.jpg'), shots[0][1])
            self.assertEqual(z.getinfo('drafts/1/a.jpg').compress_type, zipfile.ZIP_STORED)
            self.assertEqual(z.read('drafts/1/draft.json').decode('utf-8'), '{"player": "<player>", "me": "<user>"}')
        with self.assertRaises(ValueError):
            report.make_zip(ctx, shots=[shots[0], shots[0]])

    def test_pictures_over_the_limit_are_an_error(self):
        shots = [(f'drafts/{i}/a.jpg', os.urandom(70_000)) for i in range(4)]
        with mock.patch.object(report, 'MAX_ZIP', 200_000):
            with self.assertRaises(report.SendError) as caught:
                report.make_zip(self.ctx(), shots=shots)
        self.assertEqual((caught.exception.code, caught.exception.stage), (413, 'file'))
        self.assertGreater(caught.exception.size, 280_000)
        self.assertEqual(os.listdir(os.path.join(self.data, 'reports')), [])

    def test_hub_logs_included_and_scrubbed_when_present(self):
        hub_logs = os.path.join(os.path.dirname(os.path.abspath(self.data)), 'logs')
        os.makedirs(hub_logs, exist_ok=True)
        with open(os.path.join(hub_logs, 'hub.log'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'hub error at {PROFILE}\\Documents\\x.py on {PC} by {USER}\n')
        with open(os.path.join(hub_logs, 'secret-shop.log'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'child stderr line\nsaved {PROFILE}\\Pictures\\a.png on {PC}\n')
        with open(os.path.join(hub_logs, 'secret-shop.prev.log'), 'w', encoding='utf-8') as f:
            f.write('')
        path = report.make_zip(self.ctx())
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
        self.assertEqual({k: support.TEXTS[k] for k in ('tip_report', 'menu_report', 'menu_feedback', 'menu_check_report')},
                         {'tip_report': {'en': 'Report a problem or send feedback', 'vi': 'Báo lỗi hoặc góp ý'},
                          'menu_report': {'en': 'Report a problem…', 'vi': 'Báo lỗi…'},
                          'menu_feedback': {'en': 'Send feedback…', 'vi': 'Góp ý…'},
                          'menu_check_report': {'en': 'Check a report…', 'vi': 'Tra cứu báo cáo…'}})
        self.assertNotIn('tip_feedback', support.TEXTS)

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
        with mock.patch.object(report, '_elevated', lambda: True):
            self.assertIs(report.open_link(url), True)
            self.assertEqual(self.started, [([report.explorer(), url],)])
            self.started.clear()
            with mock.patch.object(report.subprocess, 'Popen', fail):
                self.assertIs(report.open_link(url), False)
        self.assertEqual(self.browser, [])

    def test_explorer_by_full_path(self):
        """Explorer is called by its full %SystemRoot% path: for a bare name Windows searches the program
        folder first."""
        url = report.ISSUE_URL + '?template=bug.yml'
        zip_path = os.path.join(self.tmp, 'a b', 'Arkysuite-report.zip')
        with mock.patch.dict(os.environ, SystemRoot='D:\\Win'):
            with mock.patch.object(report, '_elevated', lambda: True):
                self.assertIs(report.open_link(url), True)
            report.reveal(zip_path)
        self.assertEqual(self.started, [(['D:\\Win\\explorer.exe', url],),
                                        (f'"D:\\Win\\explorer.exe" /select,"{os.path.normpath(zip_path)}"',)])
        self.started.clear()


class TkCase(Fake):
    """Base for Tk tests: a hidden root window; open_link, copy_text and reveal only record the calls."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        super().setUp()
        self.opened, self.copied, self.revealed, self.browser_ok = [], [], [], True
        for p in sandbox_report(self, ask=False):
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
        if self.ctx.get('game_pictures'):
            self.assertTrue(self.pump(lambda: win.report.load_job is None))
        return win.report

    def pump(self, done, secs=10):
        end = time.time() + secs
        while not done() and time.time() < end:
            self.root.update()
            time.sleep(0.02)
        return done()

    def files(self):
        log = os.path.join(self.tmp, 'run.log')
        with open(log, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f'start {PROFILE}\n')
        return [('logs/run.log', log)]

    def game_pictures(self):
        return [report.Shot(f'{i}.jpg', '', f'pictures/{i}.jpg', b'\xff\xd8' + bytes([i]) * 3000, self.game_png) for i in (1, 2, 3)]

    @staticmethod
    def game_png(data, max_w, max_h):
        scale = min(1, max_w / 1280, max_h / 720)
        return png(int(1280 * scale), int(720 * scale), (40, 90, 160))


class WindowTest(TkCase):
    def type_in(self, rw, **values):
        for name, value in values.items():
            w = rw.widgets[name]
            if hasattr(w, 'var'):
                w.var.set(value)
            else:
                w.delete('1.0', 'end')
                w.insert('1.0', value)
        self.root.update()

    def test_builds_in_both_languages_and_all_themes(self):
        for lang in ('en', 'vi'):
            for name, colors in THEMES:
                for kind in ('bug', 'idea'):
                    with self.subTest(lang=lang, theme=name, kind=kind):
                        rw = self.open(kind, colors, lang, make_file=self.files, game_pictures=self.game_pictures)
                        w = rw.widgets
                        self.assertEqual(rw.win.title(), report.text('title_' + kind, lang))
                        self.assertNotIn('heading', w)
                        bug = kind == 'bug'
                        labels = {'contact_label': 'contact', 'private_note': 'private_note' if bug else 'private_note_idea',
                                  'send': 'send', 'cancel': 'cancel', 'github': 'github_' + kind}
                        if bug:
                            self.assertNotIn('intro', w)
                            labels.update(summary_label='summary', what_label='what', what_hint='what_hint',
                                          attach_note='attach_note', details_toggle='details_show')
                            box = w['details_box']
                            self.assertEqual(box.get('1.0', 'end-1c'), report.details_text(self.ctx, lang))
                            self.assertEqual(str(box.cget('state')), 'disabled')
                            self.assertEqual(w['attach'].check.label.cget('text'), report.text('attach', lang))
                            self.assertEqual(w['file_pictures'].check.label.cget('text'), report.text('file_pictures', lang))
                            self.assertEqual((rw.attach.get(), rw.pictures.get()), (True, True))
                            self.assertEqual(w['stop_picture_note'].cget('text'), report.text('stop_picture', lang, n=3))
                            order = ['summary', 'what', 'attach', 'file_pictures', 'stop_picture', 'contact', 'private_note', 'send']
                        else:
                            labels.update(intro='intro_idea', idea_label='idea_box')
                            self.assertFalse({'summary', 'what', 'details_box', 'attach', 'file_pictures'} & set(w))
                            order = ['intro', 'idea', 'contact', 'private_note', 'send']
                        for key, value in labels.items():
                            self.assertEqual(w[key].cget('text'), report.text(value, lang), key)
                        slots = [slot(rw.body, w[k]) for k in order]
                        self.assertEqual(slots, sorted(slots), order)
                        self.assertEqual(rw.status.winfo_manager(), '')
                        self.assertEqual((button_fill(w['send']), w['send'].cget('fg')),
                                         (colors['gold'], colors['gold_fg']))
                        self.assertEqual(button_fill(w['cancel']), colors['panel'])
                        self.assertIs(rw.main, w['send'])
                        self.assertEqual(w['github'].cget('fg'), colors['accent'])
                        allowed = {colors[k].lower() for k in ('bg', 'panel')}
                        wrong = [(x.winfo_class(), x.cget('bg')) for x in descendants(rw.win)
                                 if x.cget('bg').lower() not in allowed]
                        self.assertEqual(wrong, [])
                        self.assertLessEqual(abs(rw.win.winfo_reqwidth() - rw.px(rw.WIDTH)), 2)
                        rw.close()

    def test_width_follows_the_screen_scale(self):
        old = self.root.tk.call('tk', 'scaling')
        self.root.tk.call('tk', 'scaling', 2.0)
        try:
            rw = self.open('bug', make_file=self.files)
            self.assertAlmostEqual(rw.scale, 1.5, places=2)
            self.assertLessEqual(abs(rw.win.winfo_reqwidth() - 780), 3)
        finally:
            self.root.tk.call('tk', 'scaling', old)

    def test_pictures_check(self):
        rw = self.open('bug', make_file=self.files)
        self.assertNotIn('file_pictures', rw.widgets)
        rw.close()
        for source, key, ticked in (('game_pictures', 'file_pictures', True), ('load_shots', 'file_drafts', False)):
            for lang in ('en', 'vi'):
                rw = self.open('bug', lang=lang, make_file=self.files, **{source: self.game_pictures})
                check = rw.widgets['file_pictures'].check
                self.assertEqual(check.label.cget('text'), report.text(key, lang))
                self.assertEqual(check.frame.winfo_manager(), 'pack')
                self.assertEqual(rw.pictures.get(), ticked)
                if not ticked:
                    check.toggle()
                rw.widgets['attach'].check.toggle()
                self.assertFalse(check.enabled)
                check.toggle()
                self.assertTrue(rw.pictures.get())
                rw.widgets['attach'].check.toggle()
                self.assertTrue(check.enabled)
                rw.close()
        self.assertEqual(report.TEXTS['file_pictures'], {'en': 'Add game screenshots', 'vi': 'Kèm ảnh chụp game'})

    def test_stop_picture_preview(self):
        rw = self.open('bug', make_file=self.files, game_pictures=self.game_pictures)
        w = rw.widgets
        self.assertEqual((w['stop_picture'].faces[0].width(), w['stop_picture'].faces[0].height()), (rw.px(160), rw.px(90)))
        self.assertEqual(rw.preview.winfo_manager(), 'pack')
        self.assertIsNone(rw.big)
        for key in ('<Button-1>', '<space>', '<Return>'):
            press(w['stop_picture'], key)
            self.assertEqual(rw.big.title(), report.text('game_picture', 'en'))
            self.assertGreater(rw.big.image.width(), rw.px(160))
            press(rw.big, '<Escape>')
            self.assertFalse(rw.big.winfo_exists())
        for name in ('file_pictures', 'attach'):
            w[name].check.toggle()
            self.assertEqual(rw.preview.winfo_manager(), '', name)
            w[name].check.toggle()
            self.assertEqual(rw.preview.winfo_manager(), 'pack', name)

    def test_stop_picture_shows_on_common_screens(self):
        old = self.root.tk.call('tk', 'scaling')
        try:
            for scale, area in ((1, (0, 0, 1366, 728)), (1.5, (0, 0, 1920, 1008))):
                self.root.tk.call('tk', 'scaling', scale * 96 / 72)
                with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget, a=area: a)):
                    for lang in ('en', 'vi'):
                        rw = self.open('bug', lang=lang, make_file=self.files, game_pictures=self.game_pictures)
                        self.assertEqual(rw.preview.winfo_manager(), 'pack', (area, lang))
                        self.assertLessEqual(rw.win.winfo_reqheight() + rw.px(40), area[3])
                        rw.close()
        finally:
            self.root.tk.call('tk', 'scaling', old)

    def test_send_waits_for_the_game_pictures(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        with mock.patch.object(self, 'pump', lambda done: True):
            rw = self.open('bug', make_file=self.files, game_pictures=lambda: gate.wait(10) and self.game_pictures())
        self.assertEqual(str(rw.widgets['send'].cget('state')), 'disabled')
        gate.set()
        self.assertTrue(self.pump(lambda: rw.load_job is None))
        self.assertEqual((str(rw.widgets['send'].cget('state')), len(rw.game_shots)), ('normal', 3))

    def test_no_game_picture_leaves_the_box_and_no_preview(self):
        def fail():
            raise OSError('gone')
        for source in (list, fail):
            rw = self.open('bug', make_file=self.files, game_pictures=source)
            self.assertEqual((rw.game_shots, rw.preview), ([], None))
            self.assertIn('file_pictures', rw.widgets)
            self.assertNotIn('stop_picture', rw.widgets)
            self.assertEqual(str(rw.widgets['send'].cget('state')), 'normal')
            rw.close()

    def test_busy_note(self):
        busy = [True]
        rw = self.open('bug', make_file=self.files, busy=lambda: busy[0])
        self.assertEqual(rw.widgets['file_busy'].winfo_manager(), '')
        rw.close()
        rw = self.open('bug', make_file=self.files, busy=lambda: busy[0], busy_note=True)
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

    def test_github_with_the_file(self):
        for lang in ('en', 'vi'):
            rw = self.open('bug', lang=lang, make_file=self.files, game_pictures=self.game_pictures)
            self.type_in(rw, summary='Vàng không đọc được', what='Dừng ở cửa hàng')
            press(rw.widgets['github'], '<Button-1>')
            self.assertEqual(rw.status.cget('text'), report.text('file_making', lang))
            self.assertTrue(self.pump(lambda: rw.file_job is None and self.opened), 'chưa tạo xong file')
            self.assertEqual(self.opened, [rw.url])
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(rw.url).query, keep_blank_values=True)
            self.assertEqual({k: v[0] for k, v in q.items()}, {'template': 'bug.yml', 'title': '[Secret Shop] Vàng không đọc được',
                                                              'tool': 'Secret Shop', 'version': '2.4.0', 'env': rw.details})
            self.assertEqual(self.copied, [report.full_text(self.ctx, lang)])
            self.assertEqual(self.revealed, [rw.file])
            self.assertEqual(os.path.dirname(rw.file), os.path.join(self.data, 'reports', 'github'))
            with zipfile.ZipFile(rw.file) as z:
                self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/run.log'])
                self.assertEqual(z.read('logs/run.log').decode('utf-8'), 'start %USERPROFILE%\n')
            self.assertEqual((rw.value('summary'), rw.value('what')), ('Vàng không đọc được', 'Dừng ở cửa hàng'))
            self.assertEqual(rw.status.cget('text'), report.text('github_no_shots', lang))
            self.assertEqual(str(rw.widgets['send'].cget('state')), 'normal')
            rw.close()
            self.opened.clear(), self.copied.clear(), self.revealed.clear()

    def test_github_without_the_file_and_without_a_browser(self):
        rw = self.open('bug', make_file=self.files)
        rw.widgets['attach'].check.toggle()
        rw.github()
        self.assertTrue(rw.url.startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BSecret%20Shop%5D%20&'), rw.url)
        self.assertEqual((self.copied, self.revealed, rw.file), ([rw.details], [], None))
        self.browser_ok = False
        rw.github()
        self.assertEqual(self.copied[-1], rw.url)
        self.assertEqual((rw.status.winfo_manager(), rw.status.cget('text')),
                         ('pack', report.text('no_browser_link_copied', 'en')))
        self.assertEqual(rw.status.cget('fg'), TOOL['dark']['bad'])

    def test_feedback_on_github_leaves_the_clipboard_alone(self):
        for lang in ('en', 'vi'):
            rw = self.open('idea', lang=lang)
            self.assertEqual(rw.widgets['github'].cget('text'), report.text('github_idea', lang))
            press(rw.widgets['github'], '<Return>')
            self.assertEqual(self.opened[-1], f'{report.ISSUE_URL}?template=idea.yml&title=%5BFeedback%5D%20&tool=Secret%20Shop'
                                              '&version=2.4.0')
            rw.close()
        self.assertEqual((self.copied, self.revealed), ([], []))

    def test_keys_and_one_window_per_tool(self):
        sends = []
        with mock.patch.object(report, 'feedback_url', lambda: sends.append(1)):
            rw = self.open('bug')
            self.assertTrue(rw.win.bind('<Escape>') and rw.win.bind('<Return>'))
            self.type_in(rw, summary='Lỗi', contact='a@b.c')
            rw.opened -= 1
            rw.enter()
            self.assertEqual(sends, [1])
            self.assertEqual(rw.status.cget('text'), report.text('test_builds_not_sent', 'en'))
        same = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en')
        self.assertIs(same, rw.win)
        self.assertEqual((rw.value('summary'), rw.value('contact')), ('Lỗi', 'a@b.c'))
        idea = self.open('idea')
        self.assertFalse(rw.win.winfo_exists())
        self.assertIs(report.window('secret-shop'), idea.win)
        hub = self.open('bug', HUB['light'], tool='Arkysuite', key='hub')
        self.assertIs(report.window('secret-shop'), idea.win)
        self.assertIs(report.window('hub'), hub.win)
        press(idea.win, '<Escape>')
        self.assertIsNone(report.window('secret-shop'))

    def test_error_given_when_the_tool_has_none(self):
        win = report.open_report(self.root, 'bug', make_ctx(self.data, last_error=lambda: ''), HUB['dark'], 'en',
                                 error='KeyError: 3\n  File "' + PROFILE + '\\x.py"')
        self.assertIn('\nLast error: KeyError: 3\n  File "%USERPROFILE%\\x.py"', win.report.details)

    def test_enter_waits_and_ignores_a_held_key(self):
        sends = []
        key = type('Key', (), {'time': 0})
        with mock.patch.object(report, 'feedback_url', lambda: sends.append(1)):
            rw = self.open('bug')
            self.type_in(rw, summary='Lỗi')
            key.time = 100
            rw.enter(key)
            self.assertEqual(sends, [])
            rw.enter_up(key)
            rw.opened -= 1
            key.time = 200
            rw.enter(key)
            rw.enter(key)
            self.assertEqual(sends, [1])
            key.time = 300
            rw.enter_up(key)
            rw.enter(key)
            self.assertEqual(sends, [1])
            rw.enter_up(type('Key', (), {'time': 900}))
            key.time = 1000
            rw.enter(key)
            self.assertEqual(sends, [1, 1])

    def test_reopen_keeps_the_text_and_gives_fresh_details(self):
        state = {'error': ''}
        rw = self.open('bug', make_file=self.files, last_error=lambda: state['error'])
        self.assertNotIn('Last error', rw.details)
        self.type_in(rw, summary='Lỗi đọc vàng')
        state['error'] = 'KeyError: 9'
        win = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en')
        self.assertIs(win, rw.win)
        self.assertTrue(rw.details.endswith('\nLast error: KeyError: 9'))
        self.assertEqual(rw.widgets['details_box'].get('1.0', 'end-1c'), rw.details)
        state['error'] = ''
        win = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en', error='ValueError: boom')
        self.assertIs(win, rw.win)
        self.assertTrue(rw.details.endswith('\nLast error: ValueError: boom'))
        self.assertEqual(rw.value('summary'), 'Lỗi đọc vàng')
        rw.sent_panel('K7P2-9QXD')
        self.assertEqual(rw.widgets['sent'].cget('text'), report.text('sent', 'en', id='K7P2-9QXD'))
        new = report.open_report(self.root, 'bug', self.ctx, TOOL['dark'], 'en')
        self.assertIsNot(new, rw.win)
        self.assertEqual(new.report.value('summary'), '')

    def test_run_picker_switches_details_pictures_and_locks_when_fixed(self):
        runs = [
            ('20261223_190000', '2026-12-23 19:00 · Finished'),
            ('20261222_180000', '2026-12-22 18:00 · Stopped'),
        ]
        shots = {'20261223_190000': [], '20261222_180000': [report.Shot('s1', '', 'pictures/s1.jpg', b'\xff\xd8' + b'x' * 100, self.game_png)]}

        def make_report_ctx():
            base = make_ctx(self.data, make_file=self.files)

            def for_run(rid):
                chosen = rid or '20261223_190000'
                return dict(base,
                            run_details=lambda r=chosen: [('Stop', f'run {r}')],
                            game_pictures=lambda r=chosen: shots.get(r, []))
            base['list_runs'] = lambda lang, include_id=None: (runs, '20261223_190000')
            base['for_run'] = for_run
            return base

        for colors in (TOOL['dark'], HUB['dark']):
            win = report.open_report(self.root, 'bug', make_report_ctx(), colors, 'en', run_id='20261222_180000')
            rw = win.report
            self.assertIn('run_label', rw.widgets)
            self.assertIn('run_picker', rw.widgets)
            self.assertEqual(rw.widgets['run_picker'].cget('text'), '2026-12-22 18:00 · Stopped')
            self.assertIn('Stop: run 20261222_180000', rw.details)
            self.assertTrue(self.pump(lambda: rw.load_job is None))
            self.assertEqual(len(rw.game_shots), 1)
            rw.select_run('20261223_190000')
            self.assertTrue(self.pump(lambda: rw.load_job is None))
            self.assertEqual(rw.widgets['run_picker'].cget('text'), '2026-12-23 19:00 · Finished')
            self.assertIn('Stop: run 20261223_190000', rw.details)
            self.assertEqual(len(rw.game_shots), 0)
            rw.data = b'zip'
            rw.update_controls()
            self.assertFalse(rw.run_enabled)
            rw.run_enabled = True
            rw.win.update_idletasks()
            expected_w = rw.run_box.winfo_width()
            with mock.patch('flat_menu.FlatMenu.tk_popup') as pop_mock:
                rw.open_run_menu()
                pop_mock.assert_called_once()
                self.assertEqual(pop_mock.call_args.kwargs.get('width'), expected_w if expected_w > 1 else None)
            rw.close()

    def test_flat_menu_exact_width(self):
        from flat_menu import FlatMenu
        menu = FlatMenu(self.root, tearoff=0, bd=0, bg='#1e1b4b', fg='#ffffff', border='#444466')
        menu.add_command(label='27/12 00:15 · 14m 30s · Finished with a very long status line')
        pop = menu._build_popup(10, 10, parent_win=None, width=260)
        try:
            pop.update_idletasks()
            self.assertTrue(pop.geometry().startswith('260x'), pop.geometry())
        finally:
            pop.destroy()

    def test_fits_the_work_area_of_its_monitor(self):
        left, top, right, bottom = report.ReportWindow.work_area(self.root)
        self.assertTrue(right > left and bottom > top)
        for area, lines in (((0, 0, 3000, 3000), 7), ((100, 50, 1600, 400), 4)):
            with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget, a=area: a)):
                rw = self.open('bug', make_file=self.files, latest=lambda: 'v9.0.0')
                x = int(re.findall(r'[+-]\d+', rw.win.geometry())[-2])
                self.assertTrue(area[0] <= x <= area[2] - rw.win.winfo_reqwidth(), (x, area))
                press(rw.widgets['details_toggle'], '<Button-1>')
                self.root.update()
            self.assertEqual(rw.widgets['details_box'].master.winfo_manager(), 'pack')
            height = int(rw.widgets['details_box'].cget('height'))
            if lines == 7:
                self.assertEqual((height, int(rw.widgets['what'].cget('height'))), (7, rw.WHAT_LINES), area)
            else:
                self.assertEqual((height, int(rw.widgets['what'].cget('height'))), (2, 2), area)
            y = int(re.findall(r'[+-]\d+', rw.win.geometry())[-1])
            self.assertGreaterEqual(y, area[1])
            if lines == 7:
                self.assertLessEqual(y + rw.win.winfo_reqheight() + rw.px(40), area[3])
            rw.close()

    def test_fits_on_open_and_when_busy_note_appears(self):
        old = self.root.tk.call('tk', 'scaling')
        for scale, area in ((None, (0, 0, 1600, 580)), (2.0, (0, 0, 1920, 900))):
            try:
                if scale is not None:
                    self.root.tk.call('tk', 'scaling', scale)
                with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget, a=area: a)):
                    rw = self.open('bug', make_file=self.files, latest=lambda: 'v9.0.0', game_pictures=self.game_pictures,
                                   busy=lambda: True, busy_note=True)
                    self.root.update()
                    y = int(re.findall(r'[+-]\d+', rw.win.geometry())[-1])
                    self.assertGreaterEqual(y, area[1])
                    self.assertLessEqual(y + rw.win.winfo_reqheight() + rw.px(40), area[3], (scale, area))
                    self.assertEqual(int(rw.widgets['what'].cget('height')), 2)
                    self.assertEqual(rw.preview.winfo_manager(), '')
                    rw.close()
            finally:
                self.root.tk.call('tk', 'scaling', old)
        busy = [False]
        area = (0, 0, 1600, 620)
        with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget, a=area: a)):
            rw = self.open('bug', make_file=self.files, latest=lambda: 'v9.0.0', game_pictures=self.game_pictures,
                           busy=lambda: busy[0], busy_note=True)
            self.assertEqual(rw.widgets['file_busy'].winfo_manager(), '')
            busy[0] = True
            rw.win.after_cancel(rw.busy_job)
            rw.watch_busy()
            self.root.update()
            y = int(re.findall(r'[+-]\d+', rw.win.geometry())[-1])
            self.assertEqual(rw.widgets['file_busy'].winfo_manager(), 'pack')
            self.assertLessEqual(y + rw.win.winfo_reqheight() + rw.px(40), area[3])
            rw.close()

    def test_details_lines_come_back_on_a_larger_screen(self):
        area = [(100, 50, 1600, 400)]
        with mock.patch.object(report.ReportWindow, 'work_area', staticmethod(lambda widget: area[0])):
            rw = self.open('bug', make_file=self.files)
            toggle, box = rw.widgets['details_toggle'], rw.widgets['details_box']
            press(toggle, '<Button-1>')
            self.root.update()
            self.assertLessEqual(int(box.cget('height')), rw.SHORT_DETAILS)
            area[0] = (0, 0, 3000, 3000)
            press(toggle, '<Button-1>')
            press(toggle, '<Button-1>')
            self.root.update()
            self.assertEqual((int(box.cget('height')), int(rw.widgets['what'].cget('height'))),
                             (rw.DETAILS_LINES, rw.WHAT_LINES))
            self.assertEqual(rw.DETAILS_LINES, 7)

    def test_tab_order_follows_the_screen(self):
        """tk_focusNext cannot be used on an unmapped window: check the stacking order (winfo_children) of the
        widgets that take Tab."""
        rw = self.open('bug', make_file=self.files)
        order = rw.widgets['details_toggle'].master.winfo_children()
        self.assertLess(order.index(rw.widgets['attach']), order.index(rw.widgets['details_toggle']))
        w = rw.widgets
        order = w['github'].master.winfo_children()
        self.assertEqual([order.index(x) for x in (w['github'], w['send'], w['cancel'])], [0, 1, 2])
        for name in ('what', 'details_box'):
            self.assertTrue(name == 'details_box' or w[name].bind('<Tab>'), name)

    def test_details_hidden_until_shown(self):
        for lang in ('en', 'vi'):
            rw = self.open('bug', lang=lang)
            frame, toggle = rw.widgets['details_box'].master, rw.widgets['details_toggle']
            self.assertEqual(frame.winfo_manager(), '')
            self.assertEqual(toggle.cget('text'), report.text('details_show', lang))
            self.assertEqual(rw.widgets['attach'].master, toggle.master)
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
            self.assertEqual(rw.status.winfo_manager(), '')
            rw.close()

    def test_check_box_centred_on_the_text(self):
        """The check box centre matches the text centre of the first line (0.3 em above the baseline), lower
        than the centre of the whole line."""
        rw = self.open('bug', make_file=self.files, game_pictures=self.game_pictures)
        font = tkfont.Font(root=self.root, family='Segoe UI', size=10)
        ascent, line = font.metrics('ascent'), font.metrics('linespace')
        em = rw.win.winfo_fpixels('1p') * 10
        for name in ('attach', 'file_pictures'):
            check = rw.widgets[name].check
            pady = [int(n) for n in re.findall(r'\d+', str(check.box.pack_info()['pady']))]
            want = max(0, round(1 + ascent - 0.3 * em - check.size / 2))
            self.assertEqual(pady[0], want, name)
            self.assertGreater(pady[0], (line - check.size) // 2, name)

    def test_details_box_is_reachable_by_keyboard(self):
        rw = self.open('bug', details=lambda: [(f'Line {i}', 'x') for i in range(30)])
        box = rw.widgets['details_box']
        self.assertEqual(str(box.cget('takefocus')), '1')
        for key in ('<Up>', '<Down>', '<Prior>', '<Next>', '<Home>', '<End>'):
            self.assertTrue(box.bind(key), key)


class AskTest(TkCase):
    """With the do-not-ask-again box ticked a tool stays quiet until the next day. Never opens while a tool taps in the game."""

    def setUp(self):
        super().setUp()
        report._prompts.clear()

    def tearDown(self):
        for win in list(report._prompts.values()):
            try:
                win.destroy()
            except tk.TclError:
                pass
        report._prompts.clear()
        super().tearDown()

    def test_prompt_repeat_until_muted_per_tool_and_expires(self):
        ctx = make_ctx(self.data)
        self.assertTrue(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: x'))
        p1 = report.prompt_window('secret-shop')
        self.assertIsNotNone(p1)
        self.assertEqual(p1.prompt.widgets['report'].cget('text'), report.text('btn_report', 'en'))
        self.assertFalse(p1.prompt.dont_ask.get())
        self.assertFalse(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: dup'))
        p1.prompt.widgets['close'].invoke()
        self.assertIsNone(report.window('secret-shop'))
        self.assertFalse(report.is_muted_today(ctx))
        self.assertTrue(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: y'))
        p2 = report.prompt_window('secret-shop')
        p2.prompt.dont_ask.set(True)
        p2.prompt.widgets['close'].invoke()
        self.assertTrue(report.is_muted_today(ctx))
        self.assertFalse(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: z'))
        other_data = os.path.join(self.tmp, 'gear-data')
        gear = make_ctx(other_data, tool='Gear Check', key='gear-check')
        self.assertTrue(report.ask_after_error(self.root, gear, TOOL['light'], 'vi', 'ValueError: g'))
        report.prompt_window('gear-check').prompt.widgets['close'].invoke()
        with open(report._mute_path(ctx), 'w', encoding='utf-8') as f:
            json.dump({'day': '2000-01-01'}, f)
        self.assertFalse(report.is_muted_today(ctx))
        self.assertTrue(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: next'))
        report.prompt_window('secret-shop').prompt.widgets['close'].invoke()

    def test_never_while_busy(self):
        busy = [True]
        ctx = make_ctx(self.data, busy=lambda: busy[0])
        self.assertFalse(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: x'))
        self.assertIsNone(report.prompt_window('secret-shop'))
        busy[0] = False
        self.assertTrue(report.ask_after_error(self.root, ctx, TOOL['dark'], 'en', 'ValueError: y'))
        self.assertIsNotNone(report.prompt_window('secret-shop'))

    def test_never_while_another_tool_runs_in_the_hub(self):
        self.root.blocked = 'Auto Repeat Battle'
        self.addCleanup(lambda: delattr(self.root, 'blocked'))
        frame = tk.Frame(self.root)
        self.addCleanup(frame.destroy)
        ctx = make_ctx(self.data)
        self.assertFalse(report.ask_after_error(frame, ctx, TOOL['dark'], 'en', 'ValueError: x'))
        self.assertIsNone(report.prompt_window('secret-shop'))
        self.root.blocked = None
        self.assertTrue(report.ask_after_error(frame, ctx, TOOL['dark'], 'en', 'ValueError: y'))
        self.assertIsNotNone(report.prompt_window('secret-shop'))

    def test_report_button_opens_the_report_and_saves_mute(self):
        ctx = make_ctx(self.data, last_error=lambda: '')
        error = 'KeyError: 3\n  File "' + PROFILE + '\\x.py", line 1\n' + 'x' * 1000
        self.assertTrue(report.ask_after_error(self.root, ctx, HUB['light'], 'vi', error))
        p = report.prompt_window('secret-shop')
        self.assertLessEqual(len(p.prompt.widgets['message'].cget('text')), len(report.text('ask_error', 'vi', error='')) + 300)
        p.prompt.dont_ask.set(True)
        p.prompt.widgets['report'].invoke()
        self.assertTrue(report.is_muted_today(ctx))
        win = report.window('secret-shop')
        self.assertEqual((win.report.kind, win.report.lang), ('bug', 'vi'))
        self.assertIn('\nLast error: KeyError: 3\n', win.report.details)
        self.assertNotIn(USER, win.report.details)

    def test_no_redirect_resolves_lazily(self):
        import urllib.request
        self.assertTrue(issubclass(report._NoRedirect, urllib.request.HTTPRedirectHandler))
        self.assertIsNone(report._NoRedirect().redirect_request(None, None, 302, 'Found', {}, 'https://example.com'))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main(verbosity=2)
