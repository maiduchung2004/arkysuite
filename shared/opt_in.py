import contextlib
import datetime
import json
import os
import sys
import threading
import time
import tkinter as tk
import types
import urllib.error
import urllib.request

try:
    import msvcrt
except ImportError:
    msvcrt = None

from hub_link import APP_ID

HTTP_TIMEOUT = 5
LOCK_SUFFIX = '.lock'
LOCK_WAIT = 3.0
REPLACE_TRIES = 40
REPLACE_SLEEP = 0.05
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
BUTTONS = {
    'turn_on': {'en': 'Turn on', 'vi': 'Bật'},
    'cancel': {'en': 'Cancel', 'vi': 'Huỷ'},
    'dont_send': {'en': "Don't send", 'vi': 'Không gửi'},
    'agree': {'en': 'Agree', 'vi': 'Đồng ý'},
}
ASK_TEXTS = {
    'title': {'en': 'Help improve Arkysuite?', 'vi': 'Giúp Arkysuite tốt hơn?'},
    'desc': {
        'en': 'Choose what to send to the developer.',
        'vi': 'Chọn dữ liệu bạn đồng ý gửi cho tác giả.',
    },
    'stats': {
        'en': 'Random install ID, date, tool name, platform, app version.',
        'vi': 'Mã cài đặt ngẫu nhiên, ngày dùng, tên tool, nền tảng, phiên bản.',
    },
    'errors': {
        'en': 'Error type, place in the code, tool name, platform, app version.',
        'vi': 'Loại lỗi, vị trí trong mã, tên tool, nền tảng, phiên bản.',
    },
    'end': {
        'en': 'Never sent: your account, screenshots, or logs. You can change this at any time in the menu under Arky.',
        'vi': 'Không gửi tài khoản, ảnh chụp hay log. Có thể đổi bất cứ lúc nào trong menu dưới Arky.',
    },
}

_thread_locks = {}
_thread_locks_guard = threading.Lock()


def pick(texts, key, lang):
    return texts[key].get(lang, texts[key]['en'])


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


def sending_allowed():
    return (bool(getattr(sys, 'frozen', False)) and 'unittest' not in sys.modules
            and os.environ.get('ARKYSUITE_NO_USAGE_SEND') != '1')


def load_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _thread_lock(path):
    with _thread_locks_guard:
        return _thread_locks.setdefault(os.path.normcase(os.path.abspath(path)), threading.Lock())


@contextlib.contextmanager
def file_lock(path, wait=LOCK_WAIT):
    """Khoá `path` giữa các luồng và các tiến trình qua tệp khoá cạnh nó. Trả về True nếu đã giữ được khoá."""
    deadline = time.monotonic() + wait
    thread_lock = _thread_lock(path)
    if not thread_lock.acquire(timeout=wait):
        yield False
        return
    fd = None
    locked = False
    try:
        if msvcrt is None:
            locked = True
        else:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                fd = os.open(path + LOCK_SUFFIX, os.O_RDWR | os.O_CREAT, 0o600)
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
        thread_lock.release()


def _replace(tmp, path):
    for i in range(REPLACE_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == REPLACE_TRIES - 1:
                raise
            time.sleep(REPLACE_SLEEP)


def save_json(path, state):
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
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


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Không đi theo chuyển hướng: 3xx thành HTTPError, tức gửi lỗi."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def build_opener(*handlers):
    return urllib.request.build_opener(NoRedirect, *handlers)


def post_json(url, payload, opener=None):
    """Gửi một bản ghi. Trả về mã trạng thái HTTP, None nếu không có câu trả lời."""
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, separators=(',', ':')).encode('utf-8'),
            method='POST',
            headers={'Content-Type': 'application/json', 'User-Agent': f'{APP_ID}/{payload["version"]}'},
        )
        with (opener or build_opener()).open(req, timeout=HTTP_TIMEOUT) as resp:
            return resp.getcode()
    except urllib.error.HTTPError as e:
        e.close()
        return e.code
    except Exception:
        return None


def _scaled(widget):
    scale = widget.winfo_fpixels('1i') / 96
    return lambda n: max(1, round(n * scale))


def _button(parent, colors, text, command, main, px, color=None):
    from rounded import RoundButton

    c = colors
    fill, fore = (c['gold'], c['gold_fg']) if main else (c['hover'], color or c['fg'])
    return RoundButton(parent, text, ('Segoe UI Semibold' if main else 'Segoe UI', 9), command, px, behind=c['bg'], fill=fill, fore=fore)


def _wait_for_answer(win, parent, colors):
    import report

    report.title_bar(win, colors)
    win.update_idletasks()
    left, top, right, bottom = report.ReportWindow.work_area(parent)
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    win.geometry(f'+{max(left, min(x, right - w))}+{max(top, min(y, bottom - h - _scaled(win)(40)))}')
    win.focus_set()
    win.wait_window()


def ask_about_sending(parent, colors, lang, names, opened=lambda win: None):
    """Hộp hỏi một lần sau lượt chạy đầu tiên, hai ô tích sẵn; names: tên hai công tắc (thống kê, lỗi); opened(cửa sổ): gọi khi
    vừa mở. Trả về (thống kê, lỗi), None nếu cửa sổ mất trước khi người dùng trả lời."""
    import report

    c, px = colors, _scaled(parent)
    answer = []
    win = tk.Toplevel(parent, bg=c['bg'], padx=px(18), pady=px(16))
    win.title(pick(ASK_TEXTS, 'title', lang))
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()
    look = types.SimpleNamespace(c=c, px=px, inner=px(400), on_accent=c['accent_fg'])

    def words(text, color, font=('Segoe UI', 9), left=0, pady=0):
        tk.Label(win, text=text, bg=c['bg'], fg=color, font=font, anchor='w', justify='left',
                 wraplength=look.inner - left).pack(fill='x', padx=(left, 0), pady=pady)
    words(pick(ASK_TEXTS, 'title', lang), c['fg'], ('Segoe UI Semibold', 12))
    words(pick(ASK_TEXTS, 'desc', lang), c['fg'], pady=(px(8), px(8)))
    ticks = []
    for name, key in zip(names, ('stats', 'errors')):
        ticks.append(tk.BooleanVar(win, True))
        report._Check(look, win, name, ticks[-1]).frame.pack(fill='x', pady=(px(4), 0))
        words(pick(ASK_TEXTS, key, lang), c['muted'], left=px(25), pady=(0, px(4)))
    words(pick(ASK_TEXTS, 'end', lang), c['muted'], pady=(px(8), 0))

    def finish(agreed):
        answer.extend(agreed and tick.get() for tick in ticks)
        win.destroy()
    buttons = tk.Frame(win, bg=c['bg'])
    buttons.pack(fill='x', pady=(px(16), 0))
    _button(buttons, c, pick(BUTTONS, 'dont_send', lang), lambda: finish(False), False, px, c['bad']).pack(side='right')
    _button(buttons, c, pick(BUTTONS, 'agree', lang), lambda: finish(True), True, px).pack(side='right', padx=(0, px(8)))
    win.protocol('WM_DELETE_WINDOW', lambda: finish(False))
    win.bind('<Escape>', lambda _e: finish(False))
    opened(win)
    _wait_for_answer(win, parent, c)
    return tuple(answer) or None


def ask_consent(parent, colors, lang, texts):
    """Hộp thoại xin phép trước khi bật một mục gửi tự nguyện. Trả về True nếu người dùng bấm Bật."""
    from rounded import RoundBox

    c, px = colors, _scaled(parent)
    result = {'ok': False}
    win = tk.Toplevel(parent, bg=c['bg'], padx=px(18), pady=px(16))
    win.title(pick(texts, 'title', lang))
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    wrap = px(380)
    tk.Label(win, text=pick(texts, 'title', lang), bg=c['bg'], fg=c['fg'], font=('Segoe UI Semibold', 12),
             anchor='w', justify='left', wraplength=wrap).pack(fill='x')
    tk.Label(win, text=pick(texts, 'desc', lang), bg=c['bg'], fg=c['fg'], font=('Segoe UI', 9),
             anchor='w', justify='left', wraplength=wrap).pack(fill='x', pady=(px(8), px(12)))
    box = RoundBox(win, c['bg'], c['panel'], c['border'], px)
    box.pack(fill='x')
    tk.Label(box, text=pick(texts, 'details', lang), bg=c['panel'], fg=c['muted'], font=('Segoe UI', 9),
             anchor='w', justify='left', wraplength=wrap - px(24)).pack(fill='x', padx=px(12), pady=px(12))

    def finish(ok):
        result['ok'] = ok
        win.destroy()

    buttons = tk.Frame(win, bg=c['bg'])
    buttons.pack(fill='x', pady=(px(16), 0))
    _button(buttons, c, pick(BUTTONS, 'cancel', lang), lambda: finish(False), False, px).pack(side='right')
    _button(buttons, c, pick(BUTTONS, 'turn_on', lang), lambda: finish(True), True, px).pack(side='right', padx=(0, px(8)))
    win.protocol('WM_DELETE_WINDOW', lambda: finish(False))
    win.bind('<Escape>', lambda _e: finish(False))
    _wait_for_answer(win, parent, c)
    return result['ok']
