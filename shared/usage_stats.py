"""Thống kê sử dụng tự nguyện (mặc định tắt) dùng chung cho cửa sổ chung Arkysuite và 6 tool PC.

Chỉ dùng thư viện chuẩn của Python và tkinter (cửa sổ chung không nạp cv2 / numpy).
Chỉ bản .exe phát hành (sys.frozen) gửi tới ENDPOINT, và chỉ khi người dùng đã bật. Chạy từ mã nguồn, test và công cụ chụp
ảnh không gửi tới dịch vụ thật (muốn thử thì đặt ARKYSUITE_USAGE_URL hoặc truyền endpoint).
Mọi lần đọc-sửa-ghi tệp trạng thái được khoá qua tệp khoá cạnh nó, để cửa sổ chung tắt thống kê thì tiến trình tool
không ghi đè bật lại.
"""
import contextlib
import datetime
import json
import os
import re
import sys
import threading
import time
import tkinter as tk
import urllib.request
import uuid

try:
    import msvcrt
except ImportError:         # ngoài Windows: không khoá giữa các tiến trình
    msvcrt = None

from hub_link import APP_ID, VERSION

# Điểm nhận thống kê thật (Cloudflare Worker arkysuite-activity). Chỉ bản .exe phát hành gửi tới đây (xem _resolve_url).
ENDPOINT = 'https://arkysuite-activity.maiduchung2004.workers.dev/v1/activity'
TOOLS = {
    'secret-shop': ('steam', 'emulator'),
    'auto-repeat-battle': ('steam', 'emulator'),
    'idle-forge': ('steam', 'emulator'),
    'auto-labyrinth': ('steam', 'emulator'),
    'draft-helper': ('steam',),
    'gear-check': ('manual',),
}
RETRY_COOLDOWN = 15 * 60
HTTP_TIMEOUT = 5
STATE_FILE = 'usage_stats.json'
LOCK_SUFFIX = '.lock'           # usage_stats.json.lock: tệp khoá giữa các tiến trình, không bao giờ xoá
LOCK_WAIT = 3.0                 # giây chờ khoá tối đa (dài hơn lần thử ghi lại bên dưới)
REPLACE_TRIES = 40              # os.replace bị chặn (tệp đang mở ở tiến trình khác): thử lại 40 x 0,05 s ~ 2 s
REPLACE_SLEEP = 0.05
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
UUID4_RE = re.compile(r'^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$', re.I)

TEXTS = {
    'title': {
        'en': 'Share usage statistics',
        'vi': 'Gửi thống kê sử dụng',
    },
    'desc': {
        'en': 'Help the developer see which tools are used. When you use a tool, Arkysuite sends a random installation ID, '
              'date, tool name, platform and app version. You can turn this off at any time.',
        'vi': 'Giúp tác giả biết tool nào được dùng. Khi bạn dùng tool, Arkysuite gửi mã ngẫu nhiên của bản cài, ngày, '
              'tên tool, nền tảng và phiên bản. Bạn có thể tắt bất cứ lúc nào.',
    },
    'details': {
        'en': '• Sent: random pseudonymous installation ID (UUID v4), Vietnam date (UTC+7), tool name, platform and app version.\n'
              '• Not sent: account, PC name, hardware ID, screenshots, logs, inputs, balances or game actions.\n'
              '• Purpose: see which tools, platforms and versions are used.\n'
              '• Retention: stored up to 180 days; data already received expires on schedule even after turning this off.\n'
              '• Recipient: sent over HTTPS to the developer\'s Cloudflare Workers/D1 service. Network infrastructure may '
              'process your IP during connection; IP is not stored in usage data.\n'
              '• Turn off: uncheck this option at any time to stop sending immediately and delete the local ID.',
        'vi': '• Dữ liệu gửi: mã bản cài ngẫu nhiên dạng mã giả (UUID v4), ngày theo giờ Việt Nam (UTC+7), tên tool, nền tảng '
              'và phiên bản.\n'
              '• Không gửi: tài khoản, tên máy, định danh phần cứng, ảnh chụp, log, nội dung nhập, số dư hay thao tác game.\n'
              '• Mục đích: biết tool, nền tảng và phiên bản nào đang được dùng.\n'
              '• Lưu trữ: tối đa 180 ngày; dữ liệu đã nhận vẫn hết hạn theo lịch dù bạn tắt sau đó.\n'
              '• Bên nhận: gửi qua HTTPS tới dịch vụ Cloudflare Workers/D1 của tác giả. Hạ tầng mạng có thể xử lý địa chỉ IP '
              'khi kết nối; IP không được lưu trong dữ liệu thống kê.\n'
              '• Cách tắt: bỏ chọn mục này bất cứ lúc nào để ngừng gửi ngay và xoá mã trên máy.',
    },
    'turn_on': {'en': 'Turn on', 'vi': 'Bật'},
    'cancel': {'en': 'Cancel', 'vi': 'Huỷ'},
}

_lock = threading.Lock()         # chỉ giữ _gen / _inflight, không giữ khi đọc ghi tệp
_file_lock = threading.Lock()    # giữ cùng tệp khoá, luôn lấy trước tệp khoá
_gen = 0
_inflight = set()


def text(key, lang):
    return TEXTS[key].get(lang, TEXTS[key]['en'])


def is_uuid4(value):
    return isinstance(value, str) and bool(UUID4_RE.match(value))


def day_vn(now=None):
    ts = time.time() if now is None else now
    return datetime.datetime.fromtimestamp(ts, VN_TZ).strftime('%Y-%m-%d')


def default_dir():
    env_dir = os.environ.get('ARKYSUITE_USAGE_DIR')
    if env_dir:
        return env_dir
    tool_data = os.environ.get('ARKYSUITE_DATA')
    if tool_data:
        return os.path.dirname(os.path.abspath(tool_data))
    if getattr(sys, 'frozen', False):
        return os.path.join(os.environ['LOCALAPPDATA'], APP_ID)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
    try:
        with open(state_path(data_dir), encoding='utf-8') as f:
            return _clean_state(json.load(f))
    except (OSError, ValueError):
        return {'enabled': False}


@contextlib.contextmanager
def _state_lock(data_dir=None):
    """Khoá đọc-sửa-ghi tệp trạng thái giữa các luồng và các tiến trình. Trả về True nếu đã giữ được khoá."""
    deadline = time.monotonic() + LOCK_WAIT
    if not _file_lock.acquire(timeout=LOCK_WAIT):
        yield False
        return
    fd = None
    locked = False
    try:
        if msvcrt is None:
            locked = True
        else:
            path = state_path(data_dir) + LOCK_SUFFIX
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
                while True:
                    try:
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        locked = True
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            break
                        time.sleep(REPLACE_SLEEP)
            except OSError:
                pass
        yield locked
    finally:
        if fd is not None:
            if locked:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            os.close(fd)
        _file_lock.release()


def _replace(tmp, path):
    for i in range(REPLACE_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == REPLACE_TRIES - 1:
                raise
            time.sleep(REPLACE_SLEEP)


def _save_state(state, data_dir=None):
    path = state_path(data_dir)
    folder = os.path.dirname(path)
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        os.makedirs(folder, exist_ok=True)
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        _replace(tmp, path)
        return True
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def is_enabled(data_dir=None):
    state = load_state(data_dir)
    return state['enabled'] is True and is_uuid4(state.get('install_id'))


def cancel_pending():
    global _gen
    with _lock:
        _gen += 1
        _inflight.clear()


def set_enabled(enabled, data_dir=None):
    """Bật (tạo mã UUID v4 mới) hoặc tắt (xoá mã, huỷ hàng chờ). Trả về True nếu đã ghi được trạng thái mới."""
    if enabled:
        state = {'enabled': True, 'install_id': str(uuid.uuid4()), 'sent': {}, 'failed': {}}
    else:
        cancel_pending()
        state = {'enabled': False}
    with _state_lock(data_dir) as locked:
        return locked and _save_state(state, data_dir)


def _resolve_url(endpoint):
    if endpoint is not None:
        return endpoint.strip()
    env_url = os.environ.get('ARKYSUITE_USAGE_URL', '').strip()
    if env_url:
        return env_url
    if not getattr(sys, 'frozen', False):         # chạy từ mã nguồn, test, công cụ chụp ảnh: không gửi
        return ''
    if 'unittest' in sys.modules or os.environ.get('ARKYSUITE_NO_USAGE_SEND') == '1':
        return ''
    return ENDPOINT.strip()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Không đi theo chuyển hướng: 3xx thành HTTPError, tức gửi lỗi."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _build_opener(*handlers):
    return urllib.request.build_opener(_NoRedirect, *handlers)


def _http_post(url, payload, opener=None):
    """Gửi một bản ghi. Chỉ coi là thành công khi máy chủ trả 204 (ghi mới hoặc trùng)."""
    data = json.dumps(payload, separators=(',', ':')).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=data,
        method='POST',
        headers={'Content-Type': 'application/json', 'User-Agent': f'{APP_ID}/{payload["version"]}'},
    )
    try:
        with (opener or _build_opener()).open(req, timeout=HTTP_TIMEOUT) as resp:
            return resp.getcode() == 204
    except Exception:           # mất mạng, 3xx/4xx/5xx, phản hồi hỏng: đều là gửi lỗi
        return False


def record(tool, platform, *, version=None, data_dir=None, endpoint=None, sender=None, now=None, background=True):
    """Ghi nhận một ngày hoạt động hợp lệ (nếu người dùng đã bật và chưa gửi hôm nay). Không bao giờ ném lỗi."""
    try:
        if platform not in TOOLS.get(tool, ()):
            return False
        now_ts = time.time() if now is None else float(now)
        day = day_vn(now_ts)
        key = f'{tool}|{platform}'
        state = load_state(data_dir)
        if not state.get('enabled') or not is_uuid4(state.get('install_id')):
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
                with _state_lock(data_dir) as locked:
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
                    _save_state(after, data_dir)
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
    """Hộp thoại xin phép trước khi bật gửi thống kê sử dụng. Trả về True nếu người dùng bấm Bật."""
    import report

    c = colors
    result = {'ok': False}
    win = tk.Toplevel(parent, bg=c['bg'], padx=18, pady=16)
    win.title(text('title', lang))
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    wrap = 420
    tk.Label(win, text=text('title', lang), bg=c['bg'], fg=c['fg'], font=('Segoe UI Semibold', 12),
             anchor='w', justify='left', wraplength=wrap).pack(fill='x')
    tk.Label(win, text=text('desc', lang), bg=c['bg'], fg=c['fg'], font=('Segoe UI', 9),
             anchor='w', justify='left', wraplength=wrap).pack(fill='x', pady=(10, 10))
    box = tk.Frame(win, bg=c['card'], padx=12, pady=10, highlightthickness=1,
                   highlightbackground=c.get('border', c['muted']), highlightcolor=c.get('border', c['muted']))
    box.pack(fill='x')
    tk.Label(box, text=text('details', lang), bg=c['card'], fg=c['muted'], font=('Segoe UI', 9),
             anchor='w', justify='left', wraplength=wrap - 24).pack(fill='x')

    def finish(ok):
        result['ok'] = ok
        win.destroy()

    buttons = tk.Frame(win, bg=c['bg'])
    buttons.pack(fill='x', pady=(14, 0))
    tk.Button(buttons, text=text('cancel', lang), command=lambda: finish(False),
              bg=c['hover'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
              relief='flat', bd=0, padx=14, pady=6, cursor='hand2', font=('Segoe UI', 9)).pack(side='right')
    tk.Button(buttons, text=text('turn_on', lang), command=lambda: finish(True),
              bg=c['gold'], fg=c['gold_fg'], activebackground=c['gold'], activeforeground=c['gold_fg'],
              relief='flat', bd=0, padx=14, pady=6, cursor='hand2', font=('Segoe UI Semibold', 9)).pack(side='right', padx=(0, 8))
    win.protocol('WM_DELETE_WINDOW', lambda: finish(False))
    win.bind('<Escape>', lambda _e: finish(False))
    report.title_bar(win, c)
    win.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_reqheight()) // 3
    win.geometry(f'+{max(0, x)}+{max(0, y)}')
    win.focus_set()
    win.wait_window()
    return result['ok']
