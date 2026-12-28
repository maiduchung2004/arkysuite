"""Opt-in statistics, off by default. Stdlib and tkinter only. Only the release exe sends to the real service.
Every read-modify-write of the state file is locked, so a tool process cannot turn statistics back on
after the hub turned them off."""
import os
import re
import threading
import time
import uuid

import opt_in
from hub_link import VERSION
from opt_in import day_vn, default_dir, file_lock, load_json, save_json

ENDPOINT = 'https://arkysuite-activity.maiduchung2004.workers.dev/v1/activity'
TOOLS = {
    'secret-shop': ('steam', 'emulator'),
    'auto-repeat-battle': ('steam', 'emulator'),
    'idle-forge': ('steam', 'emulator'),
    'auto-labyrinth': ('steam', 'emulator'),
    'auto-arena': ('steam', 'emulator'),
    'draft-helper': ('steam', 'emulator'),
    'gear-check': ('steam', 'emulator', 'manual'),
}
RETRY_COOLDOWN = 15 * 60
STATE_FILE = 'usage_stats.json'
UUID4_RE = re.compile(r'^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$', re.I)

TEXTS = {
    'title': {
        'en': 'Share usage statistics',
        'vi': 'Gửi thống kê sử dụng',
    },
    'desc': {
        'en': 'Helps the developer see which tools are used most.',
        'vi': 'Giúp tác giả biết tool nào được dùng để ưu tiên cập nhật.',
    },
    'details': {
        'en': '• Sends only: a random install ID, date, tool name, platform, and app version.\n'
              '• Never sends: your account, device name, screenshots, logs, or game actions.\n'
              '• You can turn this off at any time.',
        'vi': '• Chỉ gửi: mã cài đặt ngẫu nhiên, ngày dùng, tên tool, nền tảng và phiên bản.\n'
              '• Không gửi: tài khoản, tên thiết bị, ảnh chụp, log hay thao tác game.\n'
              '• Bạn có thể tắt bất cứ lúc nào.',
    },
}

_lock = threading.Lock()
_gen = 0
_inflight = set()
_ANY = object()


def is_uuid4(value):
    return isinstance(value, str) and bool(UUID4_RE.match(value))


def state_path(data_dir=None):
    return os.path.join(default_dir() if data_dir is None else data_dir, STATE_FILE)


def _clean_state(raw):
    if not isinstance(raw, dict) or raw.get('enabled') is not True:
        return {'enabled': False}
    uid = raw.get('install_id')
    if not is_uuid4(uid):
        return {'enabled': False}
    sent_raw = raw.get('sent')
    sent = {}
    if isinstance(sent_raw, dict):
        for day, keys in sent_raw.items():
            if isinstance(day, str) and isinstance(keys, list):
                clean = [k for k in keys if isinstance(k, str)]
                if clean:
                    sent[day] = clean
    failed_raw = raw.get('failed')
    failed = {}
    if isinstance(failed_raw, dict):
        for day, items in failed_raw.items():
            if isinstance(day, str) and isinstance(items, dict):
                clean = {k: float(v) for k, v in items.items()
                         if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)}
                if clean:
                    failed[day] = clean
    return {'enabled': True, 'install_id': uid, 'sent': sent, 'failed': failed}


def load_state(data_dir=None):
    return _clean_state(load_json(state_path(data_dir)))


def is_enabled(data_dir=None):
    state = load_state(data_dir)
    return state['enabled'] is True and is_uuid4(state.get('install_id'))


def cancel_pending():
    global _gen
    with _lock:
        _gen += 1
        _inflight.clear()


def set_enabled(enabled, data_dir=None):
    if enabled:
        state = {'enabled': True, 'install_id': str(uuid.uuid4()), 'sent': {}, 'failed': {}}
    else:
        cancel_pending()
        state = {'enabled': False}
    path = state_path(data_dir)
    with file_lock(path) as locked:
        return locked and save_json(path, state)


def _resolve_url(endpoint):
    if endpoint is not None:
        return endpoint.strip()
    env_url = os.environ.get('ARKYSUITE_USAGE_URL', '').strip()
    if env_url:
        return env_url
    return ENDPOINT.strip() if opt_in.sending_allowed() else ''


def _http_post(url, payload, opener=None):
    """Success only on 204 (new or duplicate)."""
    return opt_in.post_json(url, payload, opener) == 204


def for_run(tool, data_dir=None):
    """Call when a run starts. The install ID is new each time statistics are turned on, so a run that began before
    the user agreed holds another one (or none) and is never counted, also when the hub process turned them on."""
    started_as = load_state(data_dir).get('install_id')
    return lambda platform, **options: record(tool, platform, data_dir=data_dir, started_as=started_as, **options)


def record(tool, platform, *, version=None, data_dir=None, endpoint=None, sender=None, now=None, background=True,
           started_as=_ANY):
    """Never raises."""
    try:
        if platform not in TOOLS.get(tool, ()):
            return False
        now_ts = time.time() if now is None else float(now)
        day = day_vn(now_ts)
        key = f'{tool}|{platform}'
        state = load_state(data_dir)
        if not state.get('enabled') or not is_uuid4(state.get('install_id')):
            return False
        if started_as is not _ANY and state['install_id'] != started_as:
            return False
        if key in state['sent'].get(day, ()):
            return False
        last_fail = state['failed'].get(day, {}).get(key)
        if last_fail is not None and now_ts - last_fail < RETRY_COOLDOWN:
            return False
        url = _resolve_url(endpoint)
        if sender is None and not url:
            return False
        uid = state['install_id']
        flight_key = (state_path(data_dir), uid, day, key)
        with _lock:
            if flight_key in _inflight:
                return False
            _inflight.add(flight_key)
            gen = _gen
        payload = {
            'install_id': uid,
            'day': day,
            'tool': tool,
            'platform': platform,
            'version': str(version or VERSION),
        }

        def send():
            try:
                with _lock:
                    if _gen != gen:
                        return False
                before = load_state(data_dir)
                if not before.get('enabled') or before.get('install_id') != uid:
                    return False
                if key in before['sent'].get(day, ()):
                    return False
                ok = bool((sender or _http_post)(url, payload))
                with file_lock(state_path(data_dir)) as locked:
                    if not locked:
                        return ok
                    with _lock:
                        if _gen != gen:
                            return False
                    after = load_state(data_dir)
                    if not after.get('enabled') or after.get('install_id') != uid:
                        return False
                    sent_today = list(after['sent'].get(day, ()))
                    failed_today = dict(after['failed'].get(day, {}))
                    if ok:
                        if key not in sent_today:
                            sent_today.append(key)
                        failed_today.pop(key, None)
                    else:
                        failed_today[key] = now_ts
                    after['sent'] = {day: sent_today} if sent_today else {}
                    after['failed'] = {day: failed_today} if failed_today else {}
                    save_json(state_path(data_dir), after)
                return ok
            except Exception:
                return False
            finally:
                with _lock:
                    _inflight.discard(flight_key)

        if background:
            threading.Thread(target=send, daemon=True).start()
            return True
        return send()
    except Exception:
        return False


def ask_consent(parent, colors, lang):
    return opt_in.ask_consent(parent, colors, lang, TEXTS)
