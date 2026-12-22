"""Chụp vùng hiển thị (client) của cửa sổ game. Chỉ đọc hình, không gửi chuột hay phím. Cách chụp lấy từ Auto Labyrinth.
Phần chung (tìm cửa sổ, PrintWindow) nằm ở shared/steam_window.py."""
import os
import sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)
import win32gui                 # noqa: E402

import steam_window             # noqa: E402
from steam_window import TITLES     # noqa: E402,F401


class GameWindow(steam_window.GameWindow):
    def alive(self):
        return bool(self.hwnd) and bool(win32gui.IsWindow(self.hwnd))

    def capture(self):
        """Ảnh BGR đúng kích thước client (không có thanh tiêu đề); None nếu không chụp được."""
        return self.capture_client()


class BlueStacksWindow:
    """Chụp màn hình BlueStacks qua ADB (chỉ đọc hình, không gửi chuột hay phím)."""

    def __init__(self):
        self._adb = None
        self._connected = False
        self.problem = None

    def find(self) -> bool:
        import adb_game

        emulators = [e for e in adb_game.detect_emulators() if e.get('name') == 'BlueStacks']
        if not emulators:
            self.close()
            self.problem = 'adb_no_emulator'
            return False
        if self._adb is None:
            self._adb = adb_game.AdbGame()
        ok = bool(self._adb.find(emulators=emulators, require_known_owner=True))
        self._connected = ok
        self.problem = None if ok else (self._adb.problem or 'adb_no_device')
        return ok

    def alive(self) -> bool:
        return bool(self._connected and self._adb is not None and self._adb.alive())

    def capture(self):
        """Ảnh BGR ở độ phân giải gốc của giả lập; None nếu không chụp được."""
        if not self.alive():
            return None
        img = self._adb.capture_raw()
        if img is None:
            if not self._adb.minimized():
                self.close()
            return None
        return img

    def close(self):
        self._connected = False
        if self._adb is not None:
            self._adb.close()
            self._adb = None
