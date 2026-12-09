"""Chụp vùng hiển thị (client) của cửa sổ game. Chỉ đọc hình, không gửi chuột hay phím. Cách chụp lấy từ Auto Labyrinth.
Phần chung (tìm cửa sổ, PrintWindow) nằm ở shared/steam_window.py."""
import os
import sys

_SHARED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared')
if _SHARED not in sys.path:
    sys.path.append(_SHARED)
import win32gui                 # noqa: E402
import win32ui                  # noqa: E402,F401  (nạp sẵn như trước, không đợi lần chụp đầu)

import steam_window             # noqa: E402
from steam_window import TITLES     # noqa: E402,F401


class GameWindow(steam_window.GameWindow):
    QUIET_CLEANUP = False       # lỗi khi xoá bitmap không bị nuốt (như trước)

    def alive(self):
        return bool(self.hwnd) and bool(win32gui.IsWindow(self.hwnd))

    def capture(self):
        """Ảnh BGR đúng kích thước client (không có thanh tiêu đề); None nếu không chụp được."""
        return self.capture_client()
