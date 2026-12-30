"""RegisterHotKey reports only the registered combo, so other keystrokes are never read.
Only while the user picks a new hotkey does MissedKeyWatch check which key is pressed."""
import ctypes
import re
import threading
import time
from ctypes import wintypes

MODIFIERS = {'alt': 1, 'ctrl': 2, 'shift': 4}
KEYS = {'page up': 0x21, 'page down': 0x22, 'end': 0x23, 'home': 0x24, 'insert': 0x2D, 'delete': 0x2E, 'space': 0x20,
        'pause': 0x13, 'scroll lock': 0x91, '`': 0xC0}
TK_KEYS = {'Prior': 'page up', 'Next': 'page down', 'Scroll_Lock': 'scroll lock', 'Pause': 'pause',
           'Insert': 'insert', 'Delete': 'delete', 'Home': 'home', 'End': 'end', 'grave': '`', 'space': 'space'}
MODIFIER_KEYSYMS = {'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Shift_L', 'Shift_R', 'Win_L', 'Win_R',
                    'Meta_L', 'Meta_R', 'Super_L', 'Super_R', 'Caps_Lock', 'Num_Lock'}
TK_MODIFIERS = (('ctrl', 0x0004), ('alt', 0x20000), ('shift', 0x0001))
NO_REPEAT, WM_HOTKEY, WM_QUIT = 0x4000, 0x0312, 0x0012
VK_CANCEL, GA_ROOT = 0x03, 2
WIN_CODES = (0x5B, 0x5C)
MODIFIER_CODES = (('ctrl', 0x11), ('alt', 0x12), ('shift', 0x10))
KEY_NAMES = {**{0x6F + n: f'f{n}' for n in range(1, 25)},
             **{ord(c.upper()): c for c in 'abcdefghijklmnopqrstuvwxyz0123456789'},
             **{code: name for name, code in KEYS.items()}, VK_CANCEL: 'pause'}
user32 = ctypes.WinDLL('user32', use_last_error=True)


def hotkey_from_event(keysym, state):
    """Returns a name like 'ctrl+alt+s'; None = only a modifier so far, keep waiting; '' = unsupported key."""
    if keysym in MODIFIER_KEYSYMS:
        return None
    if re.fullmatch(r'F([1-9]|1\d|2[0-4])', keysym) or (len(keysym) == 1 and keysym.isascii() and keysym.isalnum()):
        key = keysym.lower()
    elif keysym in TK_KEYS:
        key = TK_KEYS[keysym]
    else:
        return ''
    return '+'.join([name for name, bit in TK_MODIFIERS if state & bit] + [key])


def handle_capture_key(app, event):
    if not app.capturing_hotkey:
        return None
    if event.keysym == 'Escape':
        app.end_hotkey_capture()
    else:
        name = hotkey_from_event(event.keysym, event.state)
        if name is not None:
            app.pick_hotkey(name)
    return 'break'


def hotkey_ok(name):
    """Needs Ctrl or Alt (so typing does not trigger it), or F1-F24 / Scroll Lock. A lone Pause is rejected."""
    *mods, key = name.split('+')
    return bool({'ctrl', 'alt'} & set(mods)) or bool(re.fullmatch(r'f\d+|scroll lock', key))


def hotkey_text(name):
    return '+'.join(part.title() if len(part) > 1 else part.upper() for part in name.split('+'))


def parse(name):
    *mods, key = name.lower().split('+')
    if re.fullmatch(r'f([1-9]|1\d|2[0-4])', key):
        code = 0x6F + int(key[1:])
    elif re.fullmatch(r'[a-z0-9]', key):
        code = ord(key.upper())
    else:
        code = KEYS.get(key)
    if code is None or any(m not in MODIFIERS for m in mods):
        raise ValueError(f'unknown key: {name}')
    if key == 'pause' and 'ctrl' in mods:
        code = 0x03
    return sum(MODIFIERS[m] for m in set(mods)), code


class HotkeyTaken(OSError):
    pass


class Hotkey:
    """`callback` runs on a separate thread. OSError if another program already holds the combo."""

    def __init__(self, name, callback):
        self.mods, self.code = parse(name)
        self.callback, self.error, self.ready = callback, 0, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait()
        if self.error:
            raise HotkeyTaken('this key is already used by another program') if self.error == 1409 else OSError(f'Windows error {self.error}')

    def _run(self):
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, 1, self.mods | NO_REPEAT, self.code):
            self.error = ctypes.get_last_error() or -1
        self.ready.set()
        if self.error:
            return
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.callback()
        user32.UnregisterHotKey(None, 1)

    def remove(self):
        user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
        self.thread.join(2)


def held_key():
    def held(code):
        return bool(user32.GetAsyncKeyState(code) & 0x8000)
    if any(held(code) for code in WIN_CODES):
        return None
    key = next((name for code, name in KEY_NAMES.items() if held(code)), None)
    return key and '+'.join([name for name, code in MODIFIER_CODES if held(code)] + [key])


class MissedKeyWatch:
    """A combo registered by another program never reaches our window: if it is held while `widget`'s window is in
    front and stop() has not come after WAIT s, call on_missed(name), once."""
    POLL_MS, WAIT = 20, 0.15

    def __init__(self, widget, on_missed):
        self.widget, self.on_missed = widget, on_missed
        self.already_held, self.pressed, self.pressed_at = held_key(), None, 0.0
        self.job = widget.after(self.POLL_MS, self.poll)

    def in_front(self):
        hwnd = self.widget.winfo_id()
        return bool(user32.IsWindowVisible(hwnd)) and user32.GetForegroundWindow() == user32.GetAncestor(hwnd, GA_ROOT)

    def poll(self):
        self.job = self.widget.after(self.POLL_MS, self.poll)
        if self.pressed is None:
            name = held_key() if self.in_front() else None
            if name is None:
                self.already_held = None
            elif name != self.already_held:
                self.pressed, self.pressed_at = name, time.monotonic()
        elif time.monotonic() - self.pressed_at >= self.WAIT:
            self.stop()
            self.on_missed(self.pressed)

    def stop(self):
        if self.job is not None:
            self.widget.after_cancel(self.job)
            self.job = None
