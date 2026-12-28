"""Behaviour: specs/services/NOTICES.md. Standard library only."""
import datetime
import http.client
import json
import re
import time
import urllib.error
import urllib.request

import report

PLATFORM = 'pc'
PLATFORMS = ('pc', 'android', 'ios')
WHOLE_APP = 'hub'
TOOLS = ('secret-shop', 'auto-repeat-battle', 'idle-forge', 'draft-helper', 'gear-check', 'auto-labyrinth', 'auto-arena', WHOLE_APP)
LEVELS = ('warning', 'info')
LANGUAGES = ('vi', 'en')
MAX_NOTICES = 5
MAX_TITLE, MAX_TEXT, MAX_LINES = 60, 400, 16
MAX_REV = 2 ** 53
MAX_BYTES = 64 * 1024
MAX_HIDDEN = 50
TIMEOUT = 10
RETRY_SECONDS = 3600
REFRESH_SECONDS = 6 * 3600
VERSION_TEXT = re.compile(r'[0-9]{1,5}(?:\.[0-9]{1,5}){0,2}')
UTC_TIME = re.compile(r'([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,6}))?Z')
HIDDEN_MARK = re.compile(report.REFERENCE.pattern + r':[0-9]{1,16}')
UNSAFE_CHARACTERS = re.compile('[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]')
BLANK_LINES = re.compile(r'\n\s*\n')
TEXTS = {
    'level_warning': {'en': 'Warning', 'vi': 'Cảnh báo'},
    'level_info': {'en': 'Notice', 'vi': 'Thông báo'},
    'view': {'en': 'View', 'vi': 'Xem'},
    'hide_this_notice': {'en': 'Hide this notice', 'vi': 'Ẩn thông báo này'},
    'close': {'en': 'Close', 'vi': 'Đóng'},
}


def text(key, lang):
    return TEXTS[key][lang]


def version_key(value):
    if not isinstance(value, str) or not VERSION_TEXT.fullmatch(value):
        return None
    numbers = [int(n) for n in value.split('.')]
    return tuple(numbers + [0] * (3 - len(numbers)))


def utc_seconds(value):
    parts = UTC_TIME.fullmatch(value) if isinstance(value, str) else None
    if not parts:
        return None
    try:
        microsecond = int((parts[7] or '').ljust(6, '0'))
        return datetime.datetime(*map(int, parts.groups()[:6]), microsecond, datetime.timezone.utc).timestamp()
    except (ValueError, OverflowError):
        return None


def _both_languages(value, limit, one_line):
    if not isinstance(value, dict):
        return None
    texts = {}
    for lang in LANGUAGES:
        words = value.get(lang)
        if not isinstance(words, str):
            return None
        words = BLANK_LINES.sub('\n\n', UNSAFE_CHARACTERS.sub(' ', words.replace('\r\n', '\n')).strip())
        if one_line or words.count('\n') >= MAX_LINES:
            words = ' '.join(words.split())
        if not 1 <= len(words) <= limit:
            return None
        texts[lang] = words
    return texts


def _targets(value):
    if not isinstance(value, dict):
        return None
    targets = {}
    for name in PLATFORMS:
        if name not in value:
            continue
        bounds = value[name]
        if not isinstance(bounds, dict):
            return None
        limits = {key: bounds.get(key) for key in ('from', 'fixed_in')}
        if any(limit != '' and version_key(limit) is None for limit in limits.values()):
            return None
        targets[name] = limits
    return targets or None


def parse_notice(value):
    if not isinstance(value, dict):
        return None
    ref, rev, level, ends_at, updated_at = (value.get(key) for key in ('id', 'rev', 'level', 'ends_at', 'updated_at'))
    tools = [tool for tool in TOOLS if tool in value['tools']] if isinstance(value.get('tools'), list) else []
    title, details = _both_languages(value.get('title'), MAX_TITLE, True), _both_languages(value.get('text'), MAX_TEXT, False)
    targets = _targets(value.get('targets'))
    if not (isinstance(ref, str) and report.REFERENCE.fullmatch(ref) and type(rev) is int and 1 <= rev <= MAX_REV
            and isinstance(level, str) and level in LEVELS and tools and targets and title and details
            and utc_seconds(ends_at) is not None and utc_seconds(updated_at) is not None):
        return None
    return {'id': ref, 'rev': rev, 'level': level, 'tools': tools, 'targets': targets, 'title': title, 'text': details,
            'updated_at': updated_at, 'ends_at': ends_at}


def parse_list(value):
    found = {}
    for item in value if isinstance(value, list) else ():
        notice = parse_notice(item)
        if notice:
            found.setdefault(notice['id'], notice)
    return list(found.values())[:MAX_NOTICES]


def parse_response(raw):
    try:
        got = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError):
        return None
    if not isinstance(got, dict) or type(got.get('v')) is not int or got['v'] != 1 or not isinstance(got.get('notices'), list):
        return None
    return parse_list(got['notices'])


def mark(notice):
    return f"{notice['id']}:{notice['rev']}"


def parse_hidden(value):
    marks = [m for m in value if isinstance(m, str) and HIDDEN_MARK.fullmatch(m)] if isinstance(value, list) else []
    return list(dict.fromkeys(marks))[-MAX_HIDDEN:]


def prune_hidden(hidden, notices):
    ids = {notice['id'] for notice in notices}
    return [m for m in hidden if m.split(':')[0] in ids]


def matches(notice, tool, version):
    bounds, have = notice['targets'].get(PLATFORM), version_key(version)
    if bounds is None or have is None or not {tool, WHOLE_APP} & set(notice['tools']):
        return False
    first, fixed = version_key(bounds['from']), version_key(bounds['fixed_in'])
    return (first is None or first <= have) and (fixed is None or have < fixed)


def pick(notices, tool, version, hidden, now):
    fitting = [n for n in notices if matches(n, tool, version) and utc_seconds(n['ends_at']) > now and mark(n) not in hidden]
    fitting.sort(key=lambda n: n['id'])
    fitting.sort(key=lambda n: utc_seconds(n['updated_at']), reverse=True)
    fitting.sort(key=lambda n: LEVELS.index(n['level']))
    return fitting[0] if fitting else None


def fetch(base, log=None):
    """`log(text)` gets the reason when the notices cannot be read."""
    log = log or (lambda text: None)
    deadline, raw = time.monotonic() + TIMEOUT, b''
    try:
        request = urllib.request.Request(base + '/v1/notices', headers={'User-Agent': 'Arkysuite', 'Accept': 'application/json'})
        with urllib.request.build_opener(report._NoRedirect).open(request, timeout=TIMEOUT) as response:
            if response.status != 200:
                log(f'notices: HTTP {response.status}')
                return None
            while len(raw) <= MAX_BYTES:
                block = response.read1(MAX_BYTES + 1 - len(raw))
                if not block:
                    found = parse_response(raw)
                    if found is None:
                        log('notices: the answer cannot be read')
                    return found
                if time.monotonic() > deadline:
                    log(f'notices: no full answer in {TIMEOUT} s')
                    return None
                raw += block
        log('notices: the answer is too long')
    except urllib.error.HTTPError as e:
        log(f'notices: HTTP {e.code}')
        e.close()
    except (OSError, ValueError, http.client.HTTPException) as e:
        log(f'notices: {type(e).__name__}: {e}')
    return None
