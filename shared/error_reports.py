import errno
import functools
import http.client
import os
import re
import sys
import threading
import time

import opt_in
from hub_link import VERSION
from opt_in import day_vn, default_dir, file_lock, load_json, save_json

ENDPOINT = 'https://arkysuite-activity.maiduchung2004.workers.dev/v1/error'
STATE_FILE = 'error_reports.json'
TOOL_FOLDERS = ('secret-shop', 'auto-repeat-battle', 'idle-forge', 'auto-labyrinth', 'draft-helper', 'gear-check', 'auto-arena')
TOOLS = (*TOOL_FOLDERS, 'hub')
CODE_FOLDERS = ('shared', *TOOL_FOLDERS)
MAX_QUEUE = 5
MAX_PER_DAY = 5
KEEP_SECONDS = 7 * 24 * 3600
SEND_TURN_WAIT = 30.0
MAX_LINE = 999999
OUTSIDE = 'outside:unknown'
RECORD_KEYS = {'tool', 'platform', 'version', 'type', 'place', 'line'}
VERSION_RE = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+')
TYPE_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_$]{0,79}')
PLACE_RE = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_./$<>-]{0,99}:[A-Za-z0-9_$<>-]{1,60}')
INTENDED_STOPS = {'BotError', 'StopRequested', 'Finished', 'ShopTimeUp', 'StopEarly', 'Cancelled'}
LOST_CONNECTIONS = {'AdbError', 'ApiError', 'CaptureError', 'URLError', 'SSLError', 'gaierror'}
EXPECTED_ERRORS = (SystemExit, KeyboardInterrupt, GeneratorExit, ConnectionError, TimeoutError, PermissionError,
                   http.client.HTTPException)

TEXTS = {
    'title': {
        'en': 'Send errors automatically',
        'vi': 'Gửi lỗi tự động',
    },
    'desc': {
        'en': 'Helps the developer fix the most common errors first.',
        'vi': 'Giúp tác giả biết lỗi nào nhiều người gặp để sửa trước.',
    },
    'details': {
        'en': '• Sent only when a tool hits a program error: error type, place in the code, tool name, platform, and app version.\n'
              '• Never sent: the error message, an install ID, your account, device name, screenshots, logs, or game actions.\n'
              '• Example: KeyError · shared/report.py:make_zip:120 · Secret Shop · PC · 1.9.0\n'
              '• You can turn this off at any time.',
        'vi': '• Chỉ gửi khi tool gặp lỗi chương trình: loại lỗi, vị trí trong mã, tên tool, nền tảng và phiên bản.\n'
              '• Không gửi: nội dung lỗi, mã cài đặt, tài khoản, tên thiết bị, ảnh chụp, log hay thao tác game.\n'
              '• Ví dụ: KeyError · shared/report.py:make_zip:120 · Secret Shop · PC · 1.9.0\n'
              '• Bạn có thể tắt bất cứ lúc nào.',
    },
}

_lock = threading.Lock()
_generation = 0
_seen = set()


def state_path(data_dir=None):
    return os.path.join(default_dir() if data_dir is None else data_dir, STATE_FILE)


def _app_roots():
    roots = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
    bundle = getattr(sys, '_MEIPASS', None)
    return [bundle, *roots] if bundle else roots


def _file_in_app(filename, roots):
    path = os.path.normpath(filename)
    if os.path.isabs(path):
        folded = os.path.normcase(path)
        root = next((r for r in map(os.path.normpath, roots) if folded.startswith(os.path.normcase(r) + os.sep)), None)
        if root is None:
            return None
        path = path[len(root) + 1:]
    parts = path.replace('\\', '/').split('/')
    if parts == ['hub.py'] or (len(parts) == 2 and parts[0] in CODE_FOLDERS and parts[1].endswith('.py')):
        return '/'.join(parts)
    return None


def _place(tb, roots=None):
    roots = _app_roots() if roots is None else roots
    frames = []
    while tb is not None:
        code = tb.tb_frame.f_code
        file = _file_in_app(code.co_filename, roots)
        if file:
            frames.append((file, code.co_name, tb.tb_lineno))
        tb = tb.tb_next
    if not frames:
        return OUTSIDE, 0
    file, function, line = frames[-1]
    caller = next((name for path, name, _ in reversed(frames) if path != file), None)
    if caller and file.startswith('shared/'):
        function += f'<-{caller}'
    place = f'{file}:{re.sub(r"[^A-Za-z0-9_$<>-]", "_", function)[:60]}'
    if not _is_place(place):
        return OUTSIDE, 0
    return place, line if line and 0 < line <= MAX_LINE else 0


def _is_place(value):
    return isinstance(value, str) and bool(PLACE_RE.fullmatch(value)) and '..' not in value


def _type_name(exc_type):
    name = re.sub(r'[^A-Za-z0-9_$]', '_', exc_type.__name__)[:80]
    return name if TYPE_RE.fullmatch(name) else 'Exception'


def _is_expected(exc_type, exc):
    names = {c.__name__ for c in exc_type.__mro__}
    return (issubclass(exc_type, EXPECTED_ERRORS) or bool(names & (INTENDED_STOPS | LOST_CONNECTIONS))
            or getattr(exc, 'errno', None) == errno.ENOSPC)


def _is_record(value):
    return (isinstance(value, dict) and set(value) == RECORD_KEYS and value['tool'] in TOOLS and value['platform'] == 'pc'
            and isinstance(value['version'], str) and bool(VERSION_RE.fullmatch(value['version']))
            and isinstance(value['type'], str) and bool(TYPE_RE.fullmatch(value['type'])) and _is_place(value['place'])
            and type(value['line']) is int and 0 <= value['line'] <= MAX_LINE)


def describe(tool, exc_type, exc, tb):
    if tool not in TOOLS or _is_expected(exc_type, exc):
        return None
    place, line = _place(tb)
    return {'tool': tool, 'platform': 'pc', 'version': VERSION, 'type': _type_name(exc_type), 'place': place, 'line': line}


def _clean_state(raw, now):
    if not isinstance(raw, dict) or raw.get('enabled') is not True:
        return {'enabled': False}
    queue = [item for item in _list(raw.get('queue'))
             if isinstance(item, dict) and set(item) == {'at', 'record'} and type(item['at']) in (int, float)
             and abs(now - item['at']) <= KEEP_SECONDS and _is_record(item['record'])]
    day = raw.get('day')
    return {'enabled': True, 'queue': queue[-MAX_QUEUE:], 'day': day if isinstance(day, str) else '',
            'recorded': [key for key in _list(raw.get('recorded')) if isinstance(key, str)]}


def _list(value):
    return value if isinstance(value, list) else []


def load_state(data_dir=None, now=None):
    return _clean_state(load_json(state_path(data_dir)), time.time() if now is None else now)


def is_enabled(data_dir=None):
    return load_state(data_dir)['enabled']


def cancel_pending():
    global _generation
    with _lock:
        _generation += 1
        _seen.clear()


def set_enabled(enabled, data_dir=None):
    cancel_pending()
    path = state_path(data_dir)
    state = {'enabled': True, 'queue': [], 'day': '', 'recorded': []} if enabled else {'enabled': False}
    with file_lock(path) as locked:
        return locked and save_json(path, state)


def _is_current(generation):
    with _lock:
        return generation == _generation


def _change_state(data_dir, now, generation, edit):
    path = state_path(data_dir)
    with file_lock(path) as locked:
        if not locked or not _is_current(generation):
            return False
        state = load_state(data_dir, now)
        return state['enabled'] and edit(state) and save_json(path, state)


def _store(record, key, day, data_dir, now, generation):
    if not is_enabled(data_dir):
        return False

    def add(state):
        if state['day'] != day:
            state.update(day=day, recorded=[])
        if key in state['recorded'] or len(state['recorded']) >= MAX_PER_DAY:
            return False
        state['recorded'].append(key)
        state['queue'] = [*state['queue'], {'at': now, 'record': record}][-MAX_QUEUE:]
        return True
    return _change_state(data_dir, now, generation, add)


def _drop_expired(data_dir, now, generation):
    raw = load_json(state_path(data_dir))
    clean = _clean_state(raw, now)
    if clean['enabled'] and clean['queue'] != raw.get('queue'):
        _change_state(data_dir, now, generation, lambda state: True)


def _is_settled(status):
    return status == 204 or (status is not None and 400 <= status < 500 and status != 429)


def _deliver(data_dir, now, generation, endpoint, sender):
    _drop_expired(data_dir, now, generation)
    url = endpoint if endpoint is not None else ENDPOINT if opt_in.sending_allowed() else ''
    if not url or not load_state(data_dir, now).get('queue'):
        return
    with file_lock(state_path(data_dir) + '.sending', SEND_TURN_WAIT) as my_turn:
        while my_turn and _is_current(generation):
            queue = load_state(data_dir, now).get('queue')
            if not queue or not _is_settled((sender or opt_in.post_json)(url, queue[0]['record'])):
                return

            def remove(state, sent=queue[0]):
                state['queue'] = [item for item in state['queue'] if item != sent]
                return True
            if not _change_state(data_dir, now, generation, remove):
                return


def _run_quietly(work):
    try:
        return work()
    except Exception:
        return False


def _in_background(work):
    threading.Thread(target=_run_quietly, args=(work,), daemon=True).start()


def capture(tool, exc_type, exc, tb, *, leaving=False, data_dir=None, endpoint=None, sender=None, now=None):
    """Records only if the user opted in; never raises. Writes and sends on a separate thread.
    leaving=True (process exiting): return once the file is written, do not send (the hub sends later)."""
    try:
        record = describe(tool, exc_type, exc, tb)
        if record is None:
            return False
        moment = time.time() if now is None else now
        day = day_vn(moment)
        key = '|'.join((record['type'], record['place'], str(record['line']), record['version']))
        with _lock:
            if (day, key) in _seen:
                return False
            _seen.add((day, key))
            generation = _generation
        if leaving:
            return _store(record, key, day, data_dir, moment, generation)

        def store_and_send():
            if _store(record, key, day, data_dir, moment, generation):
                _deliver(data_dir, moment, generation, endpoint, sender)
        _in_background(store_and_send)
        return True
    except Exception:
        return False


def flush(data_dir=None, *, endpoint=None, sender=None, now=None, background=True):
    try:
        with _lock:
            generation = _generation
        moment = time.time() if now is None else now
        run = _in_background if background else _run_quietly
        run(lambda: _deliver(data_dir, moment, generation, endpoint, sender))
    except Exception:
        pass


def captured_after(tool):
    def wrap(handler):
        @functools.wraps(handler)
        def handle(exc_type, exc, tb, *rest):
            try:
                return handler(exc_type, exc, tb, *rest)
            finally:
                capture(tool, exc_type, exc, tb)
        return handle
    return wrap


def watch_threads(tool, data_dir=None):
    previous = threading.excepthook

    def hook(args):
        try:
            previous(args)
        finally:
            capture(tool, args.exc_type, args.exc_value, args.exc_traceback, data_dir=data_dir)
    threading.excepthook = hook


def ask_consent(parent, colors, lang):
    return opt_in.ask_consent(parent, colors, lang, TEXTS)
