"""Chụp vùng hiển thị (client) của cửa sổ game. Chỉ đọc hình, không gửi chuột hay phím. Cách chụp lấy từ Auto Labyrinth."""
import ctypes

import numpy as np
import win32gui
import win32ui

TITLES = ('Epic Seven', '에픽세븐')


class GameWindow:
    def __init__(self):
        self.hwnd = 0

    def find(self):
        found = []

        def cb(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) in TITLES:
                found.append((win32gui.GetClassName(h) == 'GLFW30', h))

        win32gui.EnumWindows(cb, None)
        found.sort(reverse=True)            # ưu tiên cửa sổ GLFW của bản Steam
        self.hwnd = found[0][1] if found else 0
        return bool(self.hwnd)

    def alive(self):
        return bool(self.hwnd) and bool(win32gui.IsWindow(self.hwnd))

    def capture(self):
        """Ảnh BGR đúng kích thước client (không có thanh tiêu đề); None nếu không chụp được."""
        if not self.alive() or win32gui.IsIconic(self.hwnd):
            return None
        _, _, w, h = win32gui.GetClientRect(self.hwnd)
        if w <= 0 or h <= 0:
            return None
        hwnd_dc = win32gui.GetWindowDC(self.hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        mem_dc = mfc_dc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        try:
            bmp.CreateCompatibleBitmap(mfc_dc, w, h)
            mem_dc.SelectObject(bmp)
            if not ctypes.windll.user32.PrintWindow(self.hwnd, mem_dc.GetSafeHdc(), 3):    # CLIENTONLY | RENDERFULL
                return None
            img = np.frombuffer(bmp.GetBitmapBits(True), np.uint8).reshape(h, w, 4)[..., :3].copy()
        finally:
            win32gui.DeleteObject(bmp.GetHandle())
            mem_dc.DeleteDC()
            mfc_dc.DeleteDC()
            win32gui.ReleaseDC(self.hwnd, hwnd_dc)
        return img if img.max() >= 10 else None
