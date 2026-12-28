"""Notices are loaded from a local fake server. Run: python tests/test_notices.py."""
import http.server
import json
import os
import re
import sys
import threading
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shared'))
import notices  # noqa: E402
import report  # noqa: E402

NOW = notices.utc_seconds('2026-12-23T12:00:00.000Z')
SPEC_TEXTS = {
    'level_warning': ('Cảnh báo', 'Warning'),
    'level_info': ('Thông báo', 'Notice'),
    'view': ('Xem', 'View'),
    'hide_this_notice': ('Ẩn thông báo này', 'Hide this notice'),
    'close': ('Đóng', 'Close'),
}


def sample(**over):
    notice = {'id': 'K7P2-9QXD', 'rev': 1, 'level': 'warning', 'tools': ['secret-shop'],
              'targets': {'pc': {'from': '', 'fixed_in': '1.9.2'}, 'ios': {'from': '0.28.0', 'fixed_in': ''}},
              'title': {'vi': 'Tiêu đề', 'en': 'Title'}, 'text': {'vi': 'Nội dung', 'en': 'Details'},
              'updated_at': '2026-12-23T03:00:00.000Z', 'ends_at': '2027-01-06T03:00:00.000Z'}
    notice.update(over)
    return notice


def body(*items, **over):
    return json.dumps({'v': 1, 'notices': list(items), **over}).encode()


class ParseTest(unittest.TestCase):
    def test_a_good_notice_is_kept_without_unknown_fields(self):
        given = sample(color='red', tools=['secret-shop', 'new-tool'], targets={**sample()['targets'], 'web': 5})
        self.assertEqual(notices.parse_response(body(given, extra=[1])), [sample()])
        self.assertEqual(notices.parse_list(json.loads(json.dumps([sample()]))), [sample()])

    def test_every_bad_notice_is_skipped_alone(self):
        bad = [
            None, 5, 'x', [], {},
            *({k: v for k, v in sample().items() if k != field} for field in sample()),
            *(sample(id=v) for v in ('', 'k7p2-9qxd', 'K7P2-9QXD\n', 'K7P2-9QXU', 7, None, ['K7P2-9QXD'])),
            *(sample(rev=v) for v in (0, -1, True, 1.0, '1', None, 2 ** 60)),
            *(sample(level=v) for v in ('error', '', None, ['warning'], {})),
            *(sample(tools=v) for v in ([], ['new-tool'], 'hub', {'hub': 1}, None, [['hub']])),
            *(sample(targets=v) for v in ({}, [], None, {'web': {'from': '', 'fixed_in': ''}}, {'pc': None}, {'pc': {}},
                                          {'pc': {'from': ''}}, {'pc': {'from': 1, 'fixed_in': ''}},
                                          {'pc': {'from': 'new', 'fixed_in': ''}}, {'pc': {'from': '', 'fixed_in': '1.9.2-rc1'}},
                                          {'pc': {'from': '', 'fixed_in': '9' * 5000}}, {'pc': {'from': '', 'fixed_in': '١.٢.٣'}})),
            *(sample(title=v) for v in ('Title', {'vi': 'a'}, {'vi': 'a', 'en': 1}, {'vi': 'a', 'en': ' \n '},
                                        {'vi': 'a', 'en': 'x' * 61}, {'vi': 'a', 'en': '\x00\x07'})),
            *(sample(text=v) for v in (None, {'vi': '', 'en': 'a'}, {'vi': 'a', 'en': 'x' * 401})),
            *(sample(ends_at=v) for v in ('', 'soon', 5, None, '2026-13-40T00:00:00.000Z', '2027-01-06 03:00', '0000-01-01T00:00:00Z')),
            *(sample(updated_at=v) for v in ('', 5, None)),
        ]
        good = sample(id='AAAA-0000')
        for item in bad:
            self.assertEqual(notices.parse_response(body(item, good)), [good], repr(item)[:200])

    def test_text_is_made_safe_and_short(self):
        got = notices.parse_notice(sample(title={'vi': ' a\n\tb\x00 ', 'en': 'x' * 60},
                                          text={'vi': 'a\r\n\r\n\r\n\r\nb\ud800\u202ec', 'en': 'l\n' * 200}))
        self.assertEqual(got['title'], {'vi': 'a b', 'en': 'x' * 60})
        self.assertEqual(got['text']['vi'], 'a\n\nb  c')
        self.assertNotIn('\n', got['text']['en'])
        for words in (*got['title'].values(), *got['text'].values()):
            words.encode('utf-8')

    def test_count_and_repeated_ids(self):
        many = [sample(id=f'AAAA-000{n}') for n in range(9)]
        self.assertEqual(notices.parse_response(body(*many)), many[:notices.MAX_NOTICES])
        self.assertEqual(notices.parse_response(body(sample(), sample(rev=2))), [sample()])

    def test_a_wrong_answer_is_not_an_empty_list(self):
        for raw in (b'', b'no', b'\xff\xfe', b'[]', b'null', b'{}', b'{"v": 1}', b'{"v": 1, "notices": {}}', b'{"v": 2, "notices": []}',
                    b'{"v": true, "notices": []}', b'{"v": "1", "notices": []}', b'[' * 60000, b'{"v": 1, "notices": [' + b'9' * 6000 + b']}'):
            self.assertIsNone(notices.parse_response(raw), raw[:40])
        self.assertEqual(notices.parse_response(body()), [])
        for value in (None, 5, 'x', {}):
            self.assertEqual(notices.parse_list(value), [])


class PickTest(unittest.TestCase):
    def pick(self, items, tool='secret-shop', version='1.9.1', hidden=(), now=NOW):
        got = notices.pick(notices.parse_list(items), tool, version, list(hidden), now)
        return got and got['id']

    def test_versions(self):
        for first, fixed, version, want in (
                ('', '', '1.9.1', True), ('', '1.9.2', '1.9.1', True), ('', '1.9.2', '1.9.2', False), ('1.9.1', '', '1.9.1', True),
                ('1.9.2', '', '1.9.1', False), ('1.9.0', '1.10.0', '1.9.12', True), ('', '1.10.0', '1.9.0', True),
                ('1.10.0', '', '1.9.9', False), ('0.28.0', '', '0.28', True), ('', '2', '1.9.9', True), ('', '', 'dev', False),
                ('', '', None, False)):
            item = sample(targets={'pc': {'from': first, 'fixed_in': fixed}})
            self.assertEqual(self.pick([item], version=version) is not None, want, (first, fixed, version))

    def test_platform_and_tool(self):
        self.assertIsNone(self.pick([sample(targets={'ios': {'from': '', 'fixed_in': ''}})]))
        self.assertIsNone(self.pick([sample()], tool='gear-check'))
        self.assertIsNotNone(self.pick([sample(tools=['hub'])], tool='gear-check'))
        self.assertEqual(set(notices.TOOLS), {'secret-shop', 'auto-repeat-battle', 'idle-forge', 'draft-helper', 'gear-check',
                                              'auto-labyrinth', 'auto-arena', 'hub'})

    def test_order(self):
        old, new = '2026-12-20T03:00:00.000Z', '2026-12-22T03:00:00.000Z'
        items = [sample(id='AAAA-0001', level='info', updated_at=new), sample(id='AAAA-0002', updated_at=old),
                 sample(id='AAAA-0004', updated_at=new), sample(id='AAAA-0003', updated_at=new)]
        hidden, seen = [], []
        while self.pick(items, hidden=hidden):
            seen.append(self.pick(items, hidden=hidden))
            hidden.append(seen[-1] + ':1')
        self.assertEqual(seen, ['AAAA-0003', 'AAAA-0004', 'AAAA-0002', 'AAAA-0001'])

    def test_time(self):
        self.assertEqual([notices.utc_seconds(v) for v in ('1970-01-02T00:00:01.250Z', '1970-01-01T00:00:00Z')], [86401.25, 0])

    def test_end_and_hidden(self):
        end = notices.utc_seconds(sample()['ends_at'])
        self.assertIsNotNone(self.pick([sample()], now=end - 1))
        self.assertIsNone(self.pick([sample()], now=end))
        self.assertIsNone(self.pick([sample()], hidden=['K7P2-9QXD:1']))
        self.assertIsNotNone(self.pick([sample(rev=2)], hidden=['K7P2-9QXD:1']))

    def test_hidden_marks(self):
        good = ['K7P2-9QXD:1', 'AAAA-0000:12']
        self.assertEqual(notices.parse_hidden([*good, good[0], 'K7P2-9QXD', 5, None, ['x'], 'K7P2-9QXD:-1', 'x:1']), good)
        for value in (None, 5, 'K7P2-9QXD:1', {}):
            self.assertEqual(notices.parse_hidden(value), [])
        self.assertEqual(len(notices.parse_hidden([f'K7P2-9QXD:{n}' for n in range(1, 500)])), notices.MAX_HIDDEN)
        self.assertEqual(notices.prune_hidden(good, [sample(rev=3)]), good[:1])
        self.assertEqual(notices.prune_hidden(good, []), [])


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        s = self.server
        s.requests.append((self.path, dict(self.headers)))
        if self.path != '/v1/notices':
            s.code = 200
        self.send_response(s.code)
        if s.code in (301, 302, 307, 308):
            self.send_header('Location', s.url + '/elsewhere')
        self.send_header('Content-Length', str(s.length or len(s.body)))
        self.end_headers()
        self.wfile.write(s.body)


class FakeNotices(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), Handler)
        self.requests, self.code, self.body, self.length = [], 200, body(sample()), None
        self.url = f'http://127.0.0.1:{self.server_address[1]}'


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeNotices()
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        proxies = mock.patch.dict(os.environ, {'NO_PROXY': '127.0.0.1'})
        proxies.start()
        self.addCleanup(proxies.stop)

    def test_the_request_says_nothing_about_the_user(self):
        self.assertEqual(notices.fetch(self.server.url), [sample()])
        (path, headers), = self.server.requests
        self.assertEqual(path, '/v1/notices')
        self.assertEqual(headers['User-Agent'], 'Arkysuite')
        self.assertLessEqual({k.lower() for k in headers}, {'host', 'connection', 'accept', 'accept-encoding', 'user-agent'})

    def test_an_empty_list_is_an_answer(self):
        self.server.body = body()
        self.assertEqual(notices.fetch(self.server.url), [])

    def test_failures(self):
        for code in (204, 206, 301, 302, 307, 400, 404, 429, 500, 503):
            self.server.code, self.server.body = code, b'' if code == 204 else body(sample())
            reasons = []
            self.assertIsNone(notices.fetch(self.server.url, reasons.append), code)
            self.assertEqual(reasons, [f'notices: HTTP {code}'])
        self.assertEqual({path for path, _ in self.server.requests}, {'/v1/notices'})
        self.server.code, self.server.body = 200, b'<html>'
        self.assertIsNone(notices.fetch(self.server.url))
        reasons = []
        notices.fetch(self.server.url, reasons.append)
        for base in ('http://127.0.0.1:1', 'nowhere', ''):
            self.assertIsNone(notices.fetch(base, reasons.append))
        self.assertEqual((len(reasons), reasons[0]), (4, 'notices: the answer cannot be read'))

    def test_size_limit(self):
        plain = body(sample())
        self.server.body = plain + b' ' * (notices.MAX_BYTES - len(plain))
        self.assertEqual(notices.fetch(self.server.url), [sample()])
        self.server.body += b' '
        self.assertIsNone(notices.fetch(self.server.url))

    def test_a_cut_or_slow_answer_fails(self):
        whole = self.server.body
        self.server.body, self.server.length = whole[:-9], len(whole)
        self.assertIsNone(notices.fetch(self.server.url))
        self.server.body, self.server.length = whole, None
        clock = types.SimpleNamespace(monotonic=mock.Mock(side_effect=[0, notices.TIMEOUT + 1]))
        with mock.patch.object(notices, 'time', clock):
            self.assertIsNone(notices.fetch(self.server.url))


class TextTest(unittest.TestCase):
    def test_spec_texts(self):
        self.assertEqual({k: (v['vi'], v['en']) for k, v in notices.TEXTS.items()}, SPEC_TEXTS)

    def test_ids_look_like_report_references(self):
        self.assertTrue(re.fullmatch(report.REFERENCE, sample()['id']))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    unittest.main()
