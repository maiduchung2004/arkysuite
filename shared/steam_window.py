"""Cửa sổ game Epic Seven bản Steam (PC client), dùng chung cho Secret Shop, Auto Repeat Battle và Draft Helper.

- Chụp màn hình ngầm bằng PrintWindow (cửa sổ game có thể bị che, không cần focus).
- Click ngầm bằng PostMessage vào cửa sổ game (không chiếm chuột thật).
- Mọi tọa độ tính trên khung chuẩn BASE_W x BASE_H (960x540, shared/base_frame.py) rồi quy đổi theo kích thước cửa sổ hiện tại.

Mỗi tool tạo lớp con của GameWindow và đặt các thuộc tính lớp (BASE_W / BASE_H, MIN_SHARP_W, CLICK_HOLD,
CLICK_MOVE_DELAY, CHECK_OFFSCREEN, NO_RECT_ERROR) cùng hàm error(key) để giữ đúng cách chạy riêng của tool.
Module này không gọi SetProcessDpiAwareness (tool tự gọi) và không cần i18n (lỗi tạo qua error(key)).
Kèm theo: imread / imwrite / imwrite_jpg (đường dẫn tiếng Việt), keep_awake, is_elevated / process_elevated,
needs_resize / auto_size, và phép thử dải báo mất kết nối của game (connection_band / connection_plain, CONN_*).
"""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

import cv2
import numpy as np
import pywintypes
import win32api
import win32con
import win32gui

# ---------------------------------------------------------------- Khung chuẩn và mặc định
from base_frame import BASE_H, BASE_W  # noqa: E402,F401  (khung chuẩn chung)
TITLES = ('Epic Seven', '에픽세븐')
# Hẹp hơn mức này thì tool tự phóng cửa sổ game khi bắt đầu chạy (đo 15/11/2026 trên game: 960x540 đọc số 40/40
# khung như 1280x720, không sai lần nào).
MIN_SHARP_W = 960
CLICK_MOVE_DELAY = 0.04                  # đặt chuột tới vị trí trước khi nhấn
CLICK_HOLD = 0.12                        # thời gian giữ chuột (nhấn quá nhanh game có thể bỏ qua)

# Game mất kết nối (ảnh 15/11): màn hình tối + vòng xoay chờ server (~8 s), rồi dải xanh ngang màn hình "There was a
# connection error. Please try to connect again." -> chạm vào dải để game kết nối lại. Dải là lớp phủ chung của game,
# cùng vị trí trên mọi màn. Nhận theo hình dạng / màu (không theo chữ, nên không phụ thuộc ngôn ngữ game).
CONN_EDGES = (154, 384)                  # viền xám sáng trên / dưới của dải, chạy suốt chiều ngang
CONN_BAND_ROW = 368                      # trong dải: xanh dương (B > R) suốt chiều ngang
CONN_PLAIN_Y = (298, 376)                # nửa dưới dải không có nút (popup cùng kiểu thì có nút)
CONNECTION_TAP = (199, 269)              # chạm để kết nối lại: trên dải, không phải nút nào


# ---------------------------------------------------------------- Đọc / ghi ảnh
def imread(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread không mở được đường dẫn có ký tự tiếng Việt -> đọc bằng numpy."""
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), flags)
    except (OSError, ValueError):
        return None


def imwrite(path, img):
    ok, buf = cv2.imencode('.png', img)
    if ok:
        buf.tofile(path)
    return ok


def imwrite_jpg(path, img, quality=85):
    ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if ok:
        buf.tofile(path)
    return ok


# ---------------------------------------------------------------- Windows
def restore_no_focus(hwnd):
    if hwnd:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
        except Exception:
            pass


def is_topmost(hwnd):
    if not hwnd:
        return False
    try:
        return bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)
    except Exception:
        return False


def set_topmost(hwnd, on, check=True):
    if not hwnd:
        return False
    after = win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST
    flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
    try:
        win32gui.SetWindowPos(hwnd, after, 0, 0, 0, 0, flags)
    except Exception:
        return False
    return (is_topmost(hwnd) == bool(on)) if check else True


def cursor_on_window(hwnd):
    if not hwnd:
        return None
    try:
        pos = win32gui.GetCursorPos()
        under = win32gui.WindowFromPoint(pos)
    except Exception:
        return None
    return pos if under and ctypes.windll.user32.GetAncestor(under, 2) == hwnd else None


def keep_awake(on):
    """Trong lúc chạy: không cho máy ngủ / tắt màn hình / khoá màn hình vì để lâu không dùng (máy ngủ thì game ngừng
    vẽ, lần chạy hỏng). Chỉ áp dụng cho luồng gọi hàm; tắt lại khi chạy xong. Không chặn được khoá tay (Win+L).
    (Khác hub_link.keep_awake(root) của cửa sổ chung.)"""
    try:        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 | 0x2 if on else 0))
    except Exception:
        pass


def is_elevated():
    """Tool (tiến trình này) chạy bằng quyền admin."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# WinDLL riêng (use_last_error): đặt argtypes ở đây không ảnh hưởng ctypes.windll.kernel32 của chỗ khác
_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
_advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)
_gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
_user32 = ctypes.WinDLL('user32', use_last_error=True)
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
_advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
_advapi32.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                          ctypes.POINTER(wintypes.DWORD))


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
        ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
        ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG), ('biYPelsPerMeter', wintypes.LONG),
        ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD),
    ]


_gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
_gdi32.CreateCompatibleDC.restype = wintypes.HDC
_gdi32.CreateDIBSection.argtypes = (wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                    wintypes.HANDLE, wintypes.DWORD)
_gdi32.CreateDIBSection.restype = wintypes.HBITMAP
_gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
_gdi32.SelectObject.restype = wintypes.HGDIOBJ
_gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
_gdi32.DeleteObject.restype = wintypes.BOOL
_gdi32.DeleteDC.argtypes = (wintypes.HDC,)
_gdi32.DeleteDC.restype = wintypes.BOOL
_gdi32.GdiFlush.argtypes = ()
_gdi32.GdiFlush.restype = wintypes.BOOL
_user32.PrintWindow.argtypes = (wintypes.HWND, wintypes.HDC, wintypes.UINT)
_user32.PrintWindow.restype = wintypes.BOOL


class DibSurface:
    """Bitmap 32-bit BGRA (top-down) trong DC bộ nhớ dùng chung cho PrintWindow (GameWindow & WindowCapture)."""

    def __init__(self):
        self.dc = self.bmp = self.old = self.bits = self.view = None
        self.size = (0, 0)

    def grab_view(self, hwnd, w, h, flags=3):
        """Chụp `hwnd` (cỡ w x h) vào DIBSection tái sử dụng -> view BGRA (h, w, 4), hoặc None nếu thất bại."""
        if self.size != (w, h) or not self.dc:
            self.release()
            dc = _gdi32.CreateCompatibleDC(None)
            if not dc:
                raise OSError('PrintWindow: CreateCompatibleDC failed')
            info = _BitmapInfoHeader(biSize=ctypes.sizeof(_BitmapInfoHeader), biWidth=w, biHeight=-h,
                                     biPlanes=1, biBitCount=32, biCompression=0)
            bits = ctypes.c_void_p()
            bmp = _gdi32.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
            if not bmp or not bits.value:
                _gdi32.DeleteDC(dc)
                raise OSError('PrintWindow: CreateDIBSection failed')
            self.old = _gdi32.SelectObject(dc, bmp)
            self.dc, self.bmp, self.bits, self.size = dc, bmp, bits.value, (w, h)
            self.view = np.frombuffer((ctypes.c_ubyte * (w * h * 4)).from_address(bits.value),
                                      dtype=np.uint8).reshape(h, w, 4)
        if not _user32.PrintWindow(hwnd, self.dc, flags):
            return None
        _gdi32.GdiFlush()
        return self.view

    def release(self):
        if self.dc:
            if self.old:
                _gdi32.SelectObject(self.dc, self.old)
            _gdi32.DeleteDC(self.dc)
        if self.bmp:
            _gdi32.DeleteObject(self.bmp)
        self.dc = self.bmp = self.old = self.bits = self.view = None
        self.size = (0, 0)


def process_elevated(pid):
    """True: tiến trình chạy bằng quyền admin (không mở được vì quyền cao hơn cũng tính là True);
    False: quyền thường; None: không rõ."""
    handle = _kernel32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return True if ctypes.get_last_error() == 5 else None      # ERROR_ACCESS_DENIED
    try:
        token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(handle, 0x0008, ctypes.byref(token)):   # TOKEN_QUERY
            return True if ctypes.get_last_error() == 5 else None
        try:
            elevated, size = wintypes.DWORD(), wintypes.DWORD()
            if not _advapi32.GetTokenInformation(token, 20, ctypes.byref(elevated), 4, ctypes.byref(size)):
                return None                                         # 20 = TokenElevation
            return bool(elevated.value)
        finally:
            _kernel32.CloseHandle(token)
    finally:
        _kernel32.CloseHandle(handle)


# ---------------------------------------------------------------- Kích thước cửa sổ game
def needs_resize(cw, ch, min_w=None):
    """Vùng hiển thị game không đúng tỉ lệ 16:9 hoặc hẹp hơn min_w (mặc định MIN_SHARP_W): ảnh mờ, đọc kém."""
    return ch <= 0 or cw < (MIN_SHARP_W if min_w is None else min_w) or abs(cw / ch - 16 / 9) > 0.01


def auto_size(cw, min_w=None):
    """Cỡ 16:9 mà tool tự đổi cửa sổ game về khi needs_resize (không còn ô chọn Cỡ game, Đại ca 20/12): đủ rộng thì giữ
    chiều rộng (làm tròn xuống bội 16) và sửa chiều cao cho đúng 16:9; hẹp hơn min_w (mặc định MIN_SHARP_W) thì cỡ 16:9
    nhỏ nhất đọc được, min_w x min_w*9/16 (960 x 540). set_client_size(shrink=True) tự thu lại nếu màn hình không đủ chỗ."""
    least = MIN_SHARP_W if min_w is None else min_w
    w = max(cw - cw % 16, least)
    return w, w * 9 // 16


# ---------------------------------------------------------------- Dải báo mất kết nối
def connection_band(img, base_w=BASE_W):
    """Có dải xanh ngang màn hình của game (viền sáng trên / dưới + hàng xanh dương), ảnh khung chuẩn."""
    x = slice(20, base_w - 20)

    def edge(y):    # sáng nhất trong ±3px (mọi cỡ cửa sổ), cột tối nhất trên cả chiều ngang
        return img[y - 3:y + 3, x].astype(np.float32).mean(axis=2).max(axis=0).min()
    b, _, r = img[CONN_BAND_ROW, x].astype(np.float32).T
    return bool(edge(CONN_EDGES[0]) > 35 and edge(CONN_EDGES[1]) > 35 and (b - r).min() > 25)


def connection_plain(img, base_w=BASE_W):
    """Nửa dưới dải trống (không có nút, không có chữ sáng)."""
    return bool(img[CONN_PLAIN_Y[0]:CONN_PLAIN_Y[1], 20:base_w - 20].max() < 115)


def connection_error(img, base_w=BASE_W):
    """Dải "There was a connection error..." với nửa dưới trống (cách Auto Repeat Battle nhận)."""
    return connection_band(img, base_w) and connection_plain(img, base_w)


# ================================================================== Cửa sổ game
class GameWindow:
    """Cửa sổ game bản Steam. Lớp con đặt các thuộc tính dưới đây và error(key) để giữ đúng cách chạy của tool."""
    TITLES = TITLES
    BASE_W, BASE_H = BASE_W, BASE_H
    MIN_SHARP_W = MIN_SHARP_W              # set_client_size(shrink=True) không thu nhỏ hẹp hơn mức này
    CLICK_MOVE_DELAY = CLICK_MOVE_DELAY
    CLICK_HOLD = CLICK_HOLD                # click() không truyền hold thì giữ chuột ngần ấy giây
    WHEEL_INTERVAL = 0.03                  # khoảng nghỉ giữa các nấc cuộn
    CHECK_OFFSCREEN = False                # capture() trả None khi một phần vùng game nằm ngoài màn hình (Secret Shop)
    NO_RECT_ERROR = 'err_no_rect'          # khoá lỗi khi click / cuộn mà không có vùng game (Secret Shop: err_minimized)
    ADMIN_ERROR = 'err_need_admin'         # khoá lỗi khi Windows chặn PostMessage (game chạy bằng quyền admin)

    def __init__(self, title: str | None = None):
        self.title = title      # tên cửa sổ cố định (thử nghiệm); None: một trong TITLES
        self.hwnd = 0
        self.count = 0          # số cửa sổ game tìm thấy ở lần find() gần nhất (> 1: không biết điều khiển cái nào)
        self.last_raw = None
        self.last_capture_ms = 0.0
        self._surface = None
        self._cap_lock = threading.Lock()

    def error(self, key):
        """Ngoại lệ để raise cho khoá lỗi `key` (lớp con: BotError(t(key)) của tool)."""
        return RuntimeError(key)

    def find(self) -> bool:
        found = []

        def cb(h, _):
            if not win32gui.IsWindowVisible(h):
                return
            t = win32gui.GetWindowText(h)
            if (self.title and t == self.title) or (not self.title and t in self.TITLES):
                found.append((win32gui.GetClassName(h) == 'GLFW30', h))

        win32gui.EnumWindows(cb, None)
        found.sort(reverse=True)  # ưu tiên cửa sổ GLFW của bản Steam
        self.hwnd = found[0][1] if found else 0
        self.count = len(found)
        return bool(self.hwnd)

    def alive(self) -> bool:
        return bool(self.hwnd) and win32gui.IsWindow(self.hwnd)

    def minimized(self) -> bool:
        return bool(win32gui.IsIconic(self.hwnd))

    def restore_no_focus(self):
        restore_no_focus(self.hwnd)

    def set_topmost(self, on):
        """Ghim / bỏ ghim cửa sổ game lên trên mọi cửa sổ khác (không chiếm focus). Trả về True nếu được."""
        return set_topmost(self.hwnd, on, check=True)

    def is_topmost(self):
        return is_topmost(self.hwnd)

    def client_size(self):
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        return cw, ch

    def cursor_on_game(self):
        """Vị trí chuột thật nếu nó đang nằm trên cửa sổ game (không bị cửa sổ khác che), ngược lại None."""
        return cursor_on_window(self.hwnd)

    def _post(self, msg, wparam, lparam):
        """PostMessage vào cửa sổ game. Windows chặn (game chạy bằng quyền admin, tool thì không) -> báo rõ."""
        try:
            win32gui.PostMessage(self.hwnd, msg, wparam, lparam)
        except pywintypes.error as e:
            if e.winerror == 5:
                raise self.error(self.ADMIN_ERROR) from None
            raise

    def set_client_size(self, w, h, shrink=False):
        """Đổi vùng hiển thị (client) của cửa sổ game thành w x h: giữ vị trí nếu được, không chiếm focus,
        không để tràn ra ngoài màn hình. `shrink`: màn hình không đủ chỗ thì dùng kích thước 16:9 lớn nhất vừa màn
        hình (nếu vẫn rộng ít nhất MIN_SHARP_W). Trả về None nếu được, hoặc khoá chữ lỗi (i18n)."""
        if self.minimized() or win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_MAXIMIZE:
            self.restore_no_focus()
        if not win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_CAPTION:
            return 'size_fail_fullscreen'
        left, top, right, bottom = win32gui.GetWindowRect(self.hwnd)
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        fw, fh = right - left - cw, bottom - top - ch                   # viền + thanh tiêu đề
        monitor = win32api.MonitorFromWindow(self.hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        ml, mt, mr, mb = win32api.GetMonitorInfo(monitor)['Work']
        if shrink and (w + fw > mr - ml or h + fh > mb - mt):
            fit = min(w, mr - ml - fw, (mb - mt - fh) * 16 // 9)
            fit -= fit % 16                                             # 16:9 chẵn điểm ảnh
            if fit >= self.MIN_SHARP_W:
                w, h = fit, fit * 9 // 16
        ww, wh = w + fw, h + fh
        if ww > mr - ml or wh > mb - mt:
            return 'size_fail_too_big'
        x, y = min(max(left, ml), mr - ww), min(max(top, mt), mb - wh)
        win32gui.SetWindowPos(self.hwnd, 0, x, y, ww, wh, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        return None if (cw, ch) == (w, h) else 'size_fail_other'

    def _content_rect(self):
        """Vùng hiển thị game (16:9) bên trong client, phòng khi có viền đen."""
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        if cw <= 0 or ch <= 0:
            return None
        ratio = self.BASE_W / self.BASE_H
        if cw / ch > ratio + 0.01:
            w = int(round(ch * ratio))
            return (cw - w) // 2, 0, w, ch, cw, ch
        if cw / ch < ratio - 0.01:
            h = int(round(cw / ratio))
            return 0, (ch - h) // 2, cw, h, cw, ch
        return 0, 0, cw, ch, cw, ch

    def offscreen(self) -> bool:
        """Một phần vùng game nằm ngoài mọi màn hình (phần đó chụp ra toàn màu đen)."""
        _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        if cw <= 0 or ch <= 0:
            return False
        x0, y0 = win32gui.ClientToScreen(self.hwnd, (0, 0))
        x1, y1 = x0 + cw - 1, y0 + ch - 1
        return any(win32api.MonitorFromPoint(pt, win32con.MONITOR_DEFAULTTONULL) is None
                   for pt in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)))

    def _lock_cap(self):
        lock = getattr(self, '_cap_lock', None)
        if lock is None:
            lock = self._cap_lock = threading.Lock()
        return lock

    def _get_surface(self):
        s = getattr(self, '_surface', None)
        if s is None:
            s = self._surface = DibSurface()
        return s

    def close(self):
        with self._lock_cap():
            s = getattr(self, '_surface', None)
            if s is not None:
                s.release()

    def __del__(self):
        try:
            s = getattr(self, '_surface', None)
            if s is not None:
                s.release()
        except Exception:
            pass

    def _print_window_view(self, cw, ch):
        """View BGRA cw x ch trỏ vào DIB nội bộ (chỉ dùng bên trong _cap_lock); None nếu PrintWindow thất bại."""
        return self._get_surface().grab_view(self.hwnd, cw, ch, 3)

    def _print_window(self, cw, ch):
        """Ảnh BGRA cw x ch của vùng client (PrintWindow, bản sao an toàn), hoặc None nếu Windows không chụp được."""
        with self._lock_cap():
            view = self._print_window_view(cw, ch)
            return None if view is None else view.copy()

    def capture(self):
        """Ảnh BGR đã chuẩn hóa về BASE_W x BASE_H, hoặc None nếu không chụp được."""
        t0 = time.perf_counter()
        if not self.alive() or self.minimized() or (self.CHECK_OFFSCREEN and self.offscreen()):
            return None
        rect = self._content_rect()
        if rect is None:
            return None
        ox, oy, w, h, cw, ch = rect
        with self._lock_cap():
            if type(self)._print_window is GameWindow._print_window and '_print_window' not in self.__dict__:
                raw = self._print_window_view(cw, ch)
            else:
                raw = self._print_window(cw, ch)
            if raw is None:
                return None
            crop = raw[oy:oy + h, ox:ox + w]
            if crop.size == 0:
                return None
            # Kiểm đen 2 tầng trên BGR slice trước khi cvtColor: khung đen thoát ngay, vẫn bắt 1 pixel = 10
            if crop[::16, ::16, :3].max() < 10 and crop[..., :3].max() < 10:
                return None
            img = cv2.cvtColor(crop, cv2.COLOR_BGRA2BGR)
        self.last_raw = img
        if (w, h) == (self.BASE_W, self.BASE_H):
            self.last_capture_ms = (time.perf_counter() - t0) * 1000.0
            return img
        interp = cv2.INTER_AREA if w > self.BASE_W else cv2.INTER_LINEAR
        out = cv2.resize(img, (self.BASE_W, self.BASE_H), interpolation=interp)
        self.last_capture_ms = (time.perf_counter() - t0) * 1000.0
        return out

    def capture_client(self):
        """Ảnh BGR đúng kích thước client (không có thanh tiêu đề, không đổi cỡ); None nếu không chụp được."""
        if not self.alive() or win32gui.IsIconic(self.hwnd):
            return None
        _, _, w, h = win32gui.GetClientRect(self.hwnd)
        if w <= 0 or h <= 0:
            return None
        with self._lock_cap():
            if type(self)._print_window is GameWindow._print_window and '_print_window' not in self.__dict__:
                raw = self._print_window_view(w, h)
            else:
                raw = self._print_window(w, h)
            if raw is None:
                return None
            if raw[::16, ::16, :3].max() < 10 and raw[..., :3].max() < 10:
                return None
            return cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)

    def content_width(self):
        rect = self._content_rect()
        return rect[2] if rect else 0

    def to_base(self, sx, sy):
        """Tọa độ màn hình -> tọa độ trên khung chuẩn (None nếu nằm ngoài vùng game)."""
        rect = self._content_rect()
        if rect is None:
            return None
        ox, oy, w, h, _, _ = rect
        cx, cy = win32gui.ScreenToClient(self.hwnd, (sx, sy))
        bx, by = (cx - ox) * self.BASE_W / w, (cy - oy) * self.BASE_H / h
        return (round(bx), round(by)) if 0 <= bx < self.BASE_W and 0 <= by < self.BASE_H else None

    def _to_client(self, bx, by):
        rect = self._content_rect()
        if rect is None:
            raise self.error(self.NO_RECT_ERROR)
        ox, oy, w, h, _, _ = rect
        return int(ox + bx * w / self.BASE_W), int(oy + by * h / self.BASE_H)

    def click(self, bx, by, hold=None):
        """Click ngầm tại (bx, by) trên khung chuẩn; giữ chuột `hold` giây (mặc định CLICK_HOLD)."""
        if hold is None:
            hold = self.CLICK_HOLD
        x, y = self._to_client(bx, by)
        lp = win32api.MAKELONG(x, y)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        time.sleep(self.CLICK_MOVE_DELAY)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
        time.sleep(hold)
        self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, lp)
        self._post(win32con.WM_LBUTTONUP, 0, lp)

    def wheel(self, bx, by, notches: int):
        """notches > 0: cuộn lên, < 0: cuộn xuống."""
        x, y = self._to_client(bx, by)
        sx, sy = win32gui.ClientToScreen(self.hwnd, (x, y))
        self._post(win32con.WM_MOUSEMOVE, 0, win32api.MAKELONG(x, y))
        delta = 120 if notches > 0 else -120
        for _ in range(abs(notches)):
            self._post(win32con.WM_MOUSEWHEEL, (delta & 0xFFFF) << 16, win32api.MAKELONG(sx & 0xFFFF, sy & 0xFFFF))
            time.sleep(self.WHEEL_INTERVAL)

    def drag(self, bx, by0, by1, steps=15):
        """Kéo dọc (dự phòng khi cuộn bằng con lăn không có tác dụng)."""
        x, y0 = self._to_client(bx, by0)
        _, y1 = self._to_client(bx, by1)
        self._post(win32con.WM_MOUSEMOVE, 0, win32api.MAKELONG(x, y0))
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, win32api.MAKELONG(x, y0))
        for i in range(1, steps + 1):
            y = int(y0 + (y1 - y0) * i / steps)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, win32api.MAKELONG(x, y))
            time.sleep(0.02)
        time.sleep(0.1)  # dừng lại trước khi nhả để không bị "vuốt" quá đà
        self._post(win32con.WM_LBUTTONUP, 0, win32api.MAKELONG(x, y1))
