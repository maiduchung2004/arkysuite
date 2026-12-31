"""Protocol between the hub and the tools: `app.py --embed <frame id> <light|dark>`, language ('en' / 'vi') in
ARKYSUITE_LANGUAGE, one JSON object per stdin / stdout line.
Tool -> hub: ready, sound, pin_game, topmost, compact, hidden, resizable: bool; status: [kind, text]; theme, language: str;
  minsize: [w, h]; busy: tapping in the game; stay: the user chose not to close; loading: fetching data before the UI
  opens, safe to kill; used: counts as a run (Draft Helper, Gear Check); asks_to_report: the finished run offers a
  report, so the hub puts off its question about sending data.
Hub -> tool: theme, language; blocked: name of the tool that is tapping, or null; close: true; report: 'bug' | 'idea'.
Tool -> hub (admin): relaunch_admin: true.
"""
import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes


GONE_WAIT = 100

APP_ID = 'Arkysuite'
VERSION = '1.11.1'
WINDOW_SIZE, MENU_W = (1280, 720), 184
TOOL_SIZE = (WINDOW_SIZE[0] - MENU_W, WINDOW_SIZE[1])
PINNED = 'E7ToolsTopmostBefore'


def remember_topmost(hwnd, topmost):
    """Call before pinning the game window: saves its original topmost state on the window itself, so several
    tools pinning it still restore the original."""
    if not ctypes.windll.user32.GetPropW(wintypes.HWND(hwnd), PINNED):
        ctypes.windll.user32.SetPropW(wintypes.HWND(hwnd), PINNED, wintypes.HANDLE(2 if topmost else 1))


def topmost_before(hwnd):
    """Returns the original state (True / False), or None if another tool already restored it."""
    return {1: False, 2: True}.get(ctypes.windll.user32.RemovePropW(wintypes.HWND(hwnd), PINNED))


_MUTEXES = []

ADMIN_TEXTS = {
    'title_admin': {'vi': 'Cần quyền admin', 'en': 'Administrator rights needed'},
    'msg_admin': {
        'vi': 'Game đang chạy bằng quyền admin nên Windows chặn tool bấm vào game.\n'
              'Mở lại tool bằng quyền admin?',
        'en': 'The game runs as administrator, so Windows blocks the tool from clicking it.\n'
              'Reopen the tool as administrator?'},
    'warn_admin': {
        'vi': 'Tool chưa có quyền admin nên không điều khiển được game (game đang chạy bằng quyền admin).',
        'en': 'The tool is not running as administrator, so it cannot control the game (which is).'},
    'admin_relaunch_fail': {
        'vi': 'Không mở lại được tool bằng quyền admin. Hãy bấm chuột phải vào tool > Run as administrator.',
        'en': 'Could not reopen the tool as administrator. Right-click the tool > Run as administrator.'},
}


def release_instances():
    """Close held single-instance mutex handles (e.g. before relaunching elevated)."""
    kernel32 = ctypes.windll.kernel32
    for handle in list(_MUTEXES):
        try:
            kernel32.CloseHandle(wintypes.HANDLE(handle))
        except (OSError, ctypes.ArgumentError):
            pass
    _MUTEXES.clear()


def relaunch_as_admin(script=None, frozen_args=None):
    """Ask Windows (UAC) to reopen this app elevated. Returns True if ShellExecuteW accepted it."""
    if getattr(sys, 'frozen', False):
        exe, params = sys.executable, frozen_args
    else:
        target = os.path.abspath(script or sys.argv[0])
        exe, params = sys.executable, f'"{target}"'
    try:
        return ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, None, 1) > 32
    except Exception:
        return False


def single_instance(name, titles, prefix=False, tk_only=True, visible_only=True, front=True, on_fail=None):
    """Two tools driving one game would mis-tap. Returns the mutex handle, or None when a copy runs (its window is raised).
    tk_only: do not mistake a browser tab with the same title for it. visible_only: a hidden hub means Secret Shop is
    showing its mini tracker. on_fail: returned when the mutex cannot be created (e.g. the other copy runs as admin).
    ctypes only: the hub and Gear Check have no pywin32.
    """
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() != 183:
        if not mutex:
            return on_fail
        _MUTEXES.append(mutex)
        return mutex
    if front:
        user32, pid, found = ctypes.windll.user32, os.getpid(), []
        titles = (titles,) if isinstance(titles, str) else tuple(titles)

        def check(hwnd, _):
            buf, owner = ctypes.create_unicode_buffer(512), wintypes.DWORD()
            if tk_only and (not user32.GetClassNameW(hwnd, buf, 512) or buf.value != 'TkTopLevel'):
                return True
            user32.GetWindowTextW(hwnd, buf, 512)
            if not (buf.value.startswith(titles) if prefix else buf.value in titles):
                return True
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid or (visible_only and not user32.IsWindowVisible(hwnd)):
                return True
            found.append(hwnd)
            return False
        try:
            user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(check), 0)
        except (OSError, ctypes.ArgumentError):
            pass
        for hwnd in found:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
    return None


OTHER_TOOL = {'en': 'Another Arkysuite tool', 'vi': 'Một công cụ Arkysuite khác'}


def other_tool(hub, language):
    """The Hub names a busy tool that it opened itself."""
    name = getattr(hub, 'blocked', None)
    return name if isinstance(name, str) else OTHER_TOOL[language]


class TapRight:
    """One tool at a time sends taps or scrolls to the game, opened from the Hub or not. `with TapRight() as right:` around the
    start of a run: false if another tool holds it, also when that tool runs as administrator (no handle then).
    `right.until(thread)`, called right after thread.start(), keeps it until that thread ends. Windows drops the name with its
    last open handle, so a killed tool frees it and a refused try must close its own handle."""
    NAME = 'Local\\ArkysuiteTapping'
    LAST_RUN_WAIT = 2.0
    _last = None

    def __enter__(self):
        if TapRight._last:
            # This tool's last run may have reported its end just before its thread is over.
            TapRight._last.join(self.LAST_RUN_WAIT)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        ctypes.set_last_error(0)
        self.handle = kernel32.CreateMutexW(None, False, self.NAME)
        if ctypes.get_last_error() == 183:
            self._free(self.handle)
            self.handle = None
        return self

    def __bool__(self):
        return bool(self.handle)

    def until(self, thread):
        handle, self.handle = self.handle, None

        def wait():
            try:
                thread.join()
            finally:
                self._free(handle)
        TapRight._last = threading.Thread(target=wait, daemon=True)
        TapRight._last.start()

    def __exit__(self, *_exc):
        if self.handle:
            self._free(self.handle)

    @staticmethod
    def _free(handle):
        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(handle))


def use_logo(root, folder):
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        root.iconbitmap(default=os.path.join(folder, 'assets', 'arkysuite.ico'))
    except (OSError, AttributeError, tk.TclError):
        pass


def keep_awake(root):
    """With windows of two processes nested, Tk after() timers can stall until the next message (68 s measured
    after another program's PrintWindow capture): post WM_NULL regularly to wake it."""
    hwnd = root.winfo_id()

    def beat():
        while ctypes.windll.user32.PostMessageW(hwnd, 0, 0, 0):
            time.sleep(0.1)
    threading.Thread(target=beat, daemon=True).start()


def _env_bool(name):
    v = os.environ.get(name)
    return None if v is None else v == '1'


def apply_ui_scale(root, scale=None):
    """Call right after tk.Tk(): the window size chosen in Arkysuite (1.0 = 1280x720 pixels) replaces the Windows
    display scale. Without `scale` a tool takes the hub's choice from ARKYSUITE_UI_SCALE; no choice = follow Windows."""
    if scale is None:
        try:
            scale = float(os.environ.get('ARKYSUITE_UI_SCALE') or 0)
        except ValueError:
            scale = 0
    root.ui_scale = scale if 0.25 <= scale <= 4 else None
    if not root.ui_scale:
        return
    root.tk.call('tk', 'scaling', scale * 96 / 72)
    root.kept_scaling = root.tk.call('tk', 'scaling')
    for name in root.tk.splitlist(root.tk.call('font', 'names')):
        # Tk made these fonts for the scaling before this call; 9 and 10 points are the Windows sizes.
        if str(name).startswith('Tk'):
            root.tk.call('font', 'configure', name, '-size', 10 if name == 'TkFixedFont' else 9)


def keep_ui_scale(root):
    """Windows resets the scaling of a running window when the resolution or a monitor changes. Call from the poll loop."""
    if root.ui_scale and root.tk.call('tk', 'scaling') != root.kept_scaling:
        apply_ui_scale(root, root.ui_scale)


class EmbeddedRoot(tk.Tk):
    ui_scale = None

    def __init__(self, frame, theme):
        super().__init__(use=frame)
        apply_ui_scale(self)
        use_logo(self, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.theme, self.on_theme = theme, lambda value: None
        self.language = os.environ.get('ARKYSUITE_LANGUAGE')
        self.on_language = lambda value: None
        self.sound, self.on_sound = _env_bool('ARKYSUITE_SOUND'), lambda value: None
        self.pin_game, self.on_pin_game = _env_bool('ARKYSUITE_PIN_GAME'), lambda value: None
        self.topmost, self.on_topmost = _env_bool('ARKYSUITE_TOPMOST'), lambda value: None
        self.active, self.on_active = True, lambda value: None
        self.blocked, self.gone = None, False
        self._hub_theme_sync = _env_bool('ARKYSUITE_HUB_THEME_SYNC') is True
        self._on_close, self._sent, self._inbox = self.destroy, {}, queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.after(1, lambda: self.report(ready=True))
        self._poll()
        keep_awake(self)

    def request_theme_toggle(self):
        if not self._hub_theme_sync:
            return False
        self._send({'theme_toggle': True})
        return True

    def request_admin_relaunch(self):
        self._send({'relaunch_admin': True})

    def report(self, **state):
        changed = {k: v for k, v in state.items() if k not in self._sent or self._sent[k] != v}
        if changed:
            self._sent.update(changed)
            self._send(changed)

    @staticmethod
    def _send(message):
        try:
            os.write(1, (json.dumps(message) + '\n').encode())
        except OSError:
            pass

    def _read(self):
        rest, data = b'', b' '
        while data:
            try:
                data = os.read(0, 4096)
            except OSError:
                data = b''
            *lines, rest = (rest + data).split(b'\n')
            for line in lines:
                self._inbox.put(json.loads(line))
        self._inbox.put({'close': True, 'gone': True})
        time.sleep(GONE_WAIT)
        os._exit(1)

    def _poll(self):
        self.after(20, self._poll)
        keep_ui_scale(self)
        while not self._inbox.empty():
            message = self._inbox.get()
            if 'theme' in message:
                theme = message['theme']
                self._sent['theme'] = theme
                self.on_theme(theme)
                if 'theme_ack' in message:
                    try:
                        self.update_idletasks()
                    except tk.TclError:
                        pass
                    self._send({'theme_done': message['theme_ack']})
            if 'language' in message:
                self.language = message['language']
                self.on_language(message['language'])
            if 'sound' in message:
                self.sound = bool(message['sound'])
                self.on_sound(self.sound)
            if 'pin_game' in message:
                self.pin_game = bool(message['pin_game'])
                self.on_pin_game(self.pin_game)
            if 'topmost' in message:
                self.topmost = bool(message['topmost'])
                self.on_topmost(self.topmost)
            if 'active' in message:
                self.active = bool(message['active'])
                self.on_active(self.active)
            if 'blocked' in message:
                self.blocked = message['blocked']
            if message.get('usage_stats') is False:
                import usage_stats
                usage_stats.cancel_pending()
            if 'error_reports' in message:
                import error_reports
                error_reports.cancel_pending()
            if message.get('close'):
                self.gone = 'gone' in message
                if self._on_close() is False:
                    self._send({'stay': True})
                return

    def _outer(self):
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(ctypes.windll.user32.GetAncestor(self.winfo_id(), 2), ctypes.byref(rect))
        return rect

    def winfo_x(self):
        return self._outer().left

    def winfo_y(self):
        return self._outer().top

    def withdraw(self):
        self.report(hidden=True)

    def deiconify(self):
        self.report(hidden=False)

    def geometry(self, value=None):
        return super().geometry() if value is None else None

    def title(self, string=None):
        """The hub owns the title: Tk puts an embedded window's title on its container, which would replace the hub's
        name, so setting it is ignored."""
        return super().title() if string is None else None

    wm_title = title

    def minsize(self, width=None, height=None):
        self.report(minsize=[width, height])

    def resizable(self, width=None, height=None):
        self.report(resizable=bool(width))

    def attributes(self, *args):
        if len(args) == 2 and args[0] == '-topmost':
            return self.report(topmost=bool(args[1]))
        return super().attributes(*args)

    def protocol(self, name=None, func=None):
        if name == 'WM_DELETE_WINDOW':
            self._on_close = func
