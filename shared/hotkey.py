"""Phím tắt toàn hệ thống bằng RegisterHotKey: Windows chỉ báo đúng tổ hợp đã đăng ký, tool không đọc các phím khác người dùng gõ."""
import ctypes
import re
import threading
from ctypes import wintypes

MODIFIERS = {'alt': 1, 'ctrl': 2, 'shift': 4}
KEYS = {'page up': 0x21, 'page down': 0x22, 'end': 0x23, 'home': 0x24, 'insert': 0x2D, 'delete': 0x2E, 'space': 0x20,
        'pause': 0x13, 'scroll lock': 0x91, '`': 0xC0}
NO_REPEAT, WM_HOTKEY, WM_QUIT = 0x4000, 0x0312, 0x0012
user32 = ctypes.WinDLL('user32', use_last_error=True)


def parse(name):
    """'ctrl+alt+s' -> (mã phím bổ trợ, mã phím). ValueError nếu không hiểu."""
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
        code = 0x03                                 # Ctrl+Pause được Windows báo là VK_CANCEL
    return sum(MODIFIERS[m] for m in set(mods)), code


class HotkeyTaken(OSError):
    """Chương trình khác đã giữ tổ hợp phím này (Windows báo lỗi 1409)."""


class Hotkey:
    """Gọi callback (ở luồng riêng) mỗi khi nhấn phím, tới khi remove(). OSError nếu chương trình khác đã giữ phím này."""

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
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)       # tạo hàng đợi trước khi remove() có thể gửi tin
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
