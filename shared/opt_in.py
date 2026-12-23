import contextlib
import datetime
import json
import os
import sys
import threading
import time
import tkinter as tk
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


def ask_consent(parent, colors, lang, texts):
    """Hộp thoại xin phép trước khi bật một mục gửi tự nguyện. Trả về True nếu người dùng bấm Bật."""
    import report

    c = colors
    result = {'ok': False}
    win = tk.Toplevel(parent, bg=c['bg'], padx=18, pady=16)
    win.title(pick(texts, 'title', lang))
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    wrap = 380
    tk.Label(win, text=pick(texts, 'title', lang), bg=c['bg'], fg=c['fg'], font=('Segoe UI Semibold', 12),
             anchor='w', justify='left', wraplength=wrap).pack(fill='x')
    tk.Label(win, text=pick(texts, 'desc', lang), bg=c['bg'], fg=c['fg'], font=('Segoe UI', 9),
             anchor='w', justify='left', wraplength=wrap).pack(fill='x', pady=(10, 10))
    box = tk.Frame(win, bg=c['panel'], padx=12, pady=10, highlightthickness=1,
                   highlightbackground=c.get('border', c['muted']), highlightcolor=c.get('border', c['muted']))
    box.pack(fill='x')
    tk.Label(box, text=pick(texts, 'details', lang), bg=c['panel'], fg=c['muted'], font=('Segoe UI', 9),
             anchor='w', justify='left', wraplength=wrap - 24).pack(fill='x')

    def finish(ok):
        result['ok'] = ok
        win.destroy()

    buttons = tk.Frame(win, bg=c['bg'])
    buttons.pack(fill='x', pady=(14, 0))
    tk.Button(buttons, text=pick(BUTTONS, 'cancel', lang), command=lambda: finish(False),
              bg=c['hover'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
              relief='flat', bd=0, padx=14, pady=6, cursor='hand2', font=('Segoe UI', 9)).pack(side='right')
    tk.Button(buttons, text=pick(BUTTONS, 'turn_on', lang), command=lambda: finish(True),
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
