"""Coordinates are on the BASE_W x BASE_H frame (960x540, shared/base_frame.py). Subclasses set BASE_W/H,
MIN_SHARP_W, CLICK_HOLD, CLICK_MOVE_DELAY, CHECK_OFFSCREEN, NO_RECT_ERROR and error(key).
No SetProcessDpiAwareness call here: each tool makes it."""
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
import win32process

from base_frame import BASE_H, BASE_W  # noqa: E402,F401
from hub_link import ADMIN_TEXTS, relaunch_as_admin, release_instances
import message_box as messagebox
TITLES = ('Epic Seven', '에픽세븐')
MIN_SHARP_W = 960
CLICK_MOVE_DELAY = 0.05
CLICK_HOLD = 0.10

CONN_EDGES = (154, 384)
CONN_BAND_ROW = 368
CONN_PLAIN_Y = (298, 376)
CONNECTION_TAP = (199, 269)
LOADING_TIPS_Y = (233, 291)
LOADING_FLANKS_Y = (232, 298)
LOADING_LIT, LOADING_DARK = 200, 130


def imread(path, flags=cv2.IMREAD_COLOR):
    """cv2.imread cannot open paths with Vietnamese letters, so read through numpy."""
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
    """Affects only the calling thread; cannot prevent a manual lock (Win+L)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 | 0x2 if on else 0))
    except Exception:
        pass


def is_elevated():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


_kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
_advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)
_dwmapi = ctypes.WinDLL('dwmapi', use_last_error=True)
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
_user32.OpenInputDesktop.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
_user32.OpenInputDesktop.restype = wintypes.HANDLE
_user32.CloseDesktop.argtypes = (wintypes.HANDLE,)
_user32.CloseDesktop.restype = wintypes.BOOL
_user32.GetUserObjectInformationW.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                              ctypes.POINTER(wintypes.DWORD))
_user32.GetUserObjectInformationW.restype = wintypes.BOOL
_user32.GetLayeredWindowAttributes.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD),
                                               ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(wintypes.DWORD))
_user32.GetLayeredWindowAttributes.restype = wintypes.BOOL
_user32.RedrawWindow.argtypes = (wintypes.HWND, ctypes.c_void_p, wintypes.HANDLE, wintypes.UINT)
_user32.RedrawWindow.restype = wintypes.BOOL
_dwmapi.DwmGetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
_dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


def is_cloaked(hwnd) -> bool:
    if not hwnd:
        return False
    try:
        val = wintypes.DWORD()
        hr = _dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
        return hr == 0 and bool(val.value)
    except Exception:
        return False


def is_desktop_locked() -> bool:
    try:
        desk = _user32.OpenInputDesktop(0, False, 0x0001)
        if not desk:
            return True
        try:
            buf = ctypes.create_unicode_buffer(128)
            need = wintypes.DWORD()
            ok = _user32.GetUserObjectInformationW(desk, 2, buf, ctypes.sizeof(buf), ctypes.byref(need))
            return bool(ok) and buf.value.lower() != 'default'
        finally:
            _user32.CloseDesktop(desk)
    except Exception:
        return False


def _subtract_rect(rects, cover):
    cx0, cy0, cx1, cy1 = cover
    if cx1 <= cx0 or cy1 <= cy0:
        return rects
    out = []
    for x0, y0, x1, y1 in rects:
        if cx1 <= x0 or cx0 >= x1 or cy1 <= y0 or cy0 >= y1:
            out.append((x0, y0, x1, y1))
            continue
        if cy0 > y0:
            out.append((x0, y0, x1, cy0))
        if cy1 < y1:
            out.append((x0, cy1, x1, y1))
        iy0, iy1 = max(y0, cy0), min(y1, cy1)
        if cx0 > x0:
            out.append((x0, iy0, cx0, iy1))
        if cx1 < x1:
            out.append((cx1, iy0, x1, iy1))
        if len(out) > 64:
            return rects
    return out


def _window_bounds(hwnd):
    rect = wintypes.RECT()
    if _dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
        return rect.left, rect.top, rect.right, rect.bottom
    return win32gui.GetWindowRect(hwnd)


def is_occluded(hwnd) -> bool:
    if not hwnd:
        return False
    try:
        _, _, cw, ch = win32gui.GetClientRect(hwnd)
        if cw <= 0 or ch <= 0:
            return False
        gx0, gy0 = win32gui.ClientToScreen(hwnd, (0, 0))
        uncovered = [(gx0, gy0, gx0 + cw, gy0 + ch)]
        cur = win32gui.GetWindow(hwnd, win32con.GW_HWNDPREV)
        steps = 0
        while cur and steps < 200:
            steps += 1
            if win32gui.IsWindowVisible(cur) and not win32gui.IsIconic(cur) and not is_cloaked(cur):
                ex = win32gui.GetWindowLong(cur, win32con.GWL_EXSTYLE)
                opaque = True
                if ex & win32con.WS_EX_LAYERED:
                    alpha, flags = ctypes.c_ubyte(), wintypes.DWORD()
                    ok = _user32.GetLayeredWindowAttributes(cur, None, ctypes.byref(alpha), ctypes.byref(flags))
                    # Per-pixel alpha layered windows fail GetLayeredWindowAttributes; treat as transparent.
                    if not ok or (flags.value & 1) or ((flags.value & 2) and alpha.value < 255):
                        opaque = False
                if opaque:
                    uncovered = _subtract_rect(uncovered, _window_bounds(cur))
                    if not uncovered:
                        return True
            cur = win32gui.GetWindow(cur, win32con.GW_HWNDPREV)
    except Exception:
        return False
    return False


def capture_blocked(hwnd) -> str | None:
    if is_desktop_locked():
        return 'locked'
    if hwnd and is_cloaked(hwnd):
        return 'cloaked'
    if hwnd and is_occluded(hwnd):
        return 'occluded'
    return None


def wake_window_no_focus(hwnd) -> bool:
    if not hwnd:
        return False
    try:
        if win32gui.IsIconic(hwnd):
            restore_no_focus(hwnd)
        was_top = is_topmost(hwnd)
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
        if not was_top:
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        _user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0100 | 0x0080)
        win32gui.PostMessage(hwnd, 0, 0, 0)
        return True
    except Exception:
        return False


class DibSurface:
    def __init__(self):
        self.dc = self.bmp = self.old = self.bits = self.view = None
        self.size = (0, 0)

    def grab_view(self, hwnd, w, h, flags=3):
        """BGRA (h, w, 4) view into the reused DIBSection, or None on failure."""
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
        # Clear reused buffer so a PrintWindow call that returns True without painting yields black (None), not a stale frame.
        ctypes.memset(self.bits, 0, w * h * 4)
        if not _user32.PrintWindow(hwnd, self.dc, flags):
            self.release()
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
    """True: runs as administrator (access denied counts too); False: normal rights; None: unknown."""
    handle = _kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return True if ctypes.get_last_error() == 5 else None
    try:
        token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(handle, 0x0008, ctypes.byref(token)):
            return True if ctypes.get_last_error() == 5 else None
        try:
            elevated, size = wintypes.DWORD(), wintypes.DWORD()
            if not _advapi32.GetTokenInformation(token, 20, ctypes.byref(elevated), 4, ctypes.byref(size)):
                return None
            return bool(elevated.value)
        finally:
            _kernel32.CloseHandle(token)
    finally:
        _kernel32.CloseHandle(handle)


def needs_resize(cw, ch, min_w=None):
    return ch <= 0 or cw < (MIN_SHARP_W if min_w is None else min_w) or abs(cw / ch - 16 / 9) > 0.01


def auto_size(cw, min_w=None):
    least = MIN_SHARP_W if min_w is None else min_w
    w = max(cw - cw % 16, least)
    return w, w * 9 // 16


def _admin_text(key, lang):
    entry = ADMIN_TEXTS[key]
    return entry.get(lang, entry['en'])


def check_admin(root, window, lang, *, hub=None, on_decline=None, on_close=None,
                ask=None, error=None, relaunch=None, title_error=None, frozen_args=None):
    """Returns True if the run can proceed without elevating."""
    needs = getattr(window, 'needs_admin', None)
    if not (window and window.alive() and callable(needs) and needs()):
        return True
    ask_fn = ask or messagebox.askyesno
    err_fn = error or messagebox.showerror
    if ask_fn(_admin_text('title_admin', lang), _admin_text('msg_admin', lang), parent=root):
        if hub is not None and hasattr(hub, 'request_admin_relaunch'):
            hub.request_admin_relaunch()
        else:
            release_instances()
            ok = relaunch() if relaunch is not None else relaunch_as_admin(frozen_args=frozen_args)
            if ok:
                if on_close is not None:
                    on_close()
            else:
                err_fn(title_error or _admin_text('title_admin', lang),
                       _admin_text('admin_relaunch_fail', lang), parent=root)
    elif on_decline is not None:
        on_decline(_admin_text('warn_admin', lang))
    return False


def _conn_columns(img):
    """Centre of the picture: a wide screen has side bars without the message."""
    mid = img.shape[1] // 2
    return slice(mid - BASE_W // 2 + 20, mid + BASE_W // 2 - 20)


def connection_band(img):
    x = _conn_columns(img)

    def edge(y):
        return img[y - 3:y + 3, x].astype(np.float32).mean(axis=2).max(axis=0).min()
    b, _, r = img[CONN_BAND_ROW, x].astype(np.float32).T
    return bool(edge(CONN_EDGES[0]) > 35 and edge(CONN_EDGES[1]) > 35 and (b - r).min() > 25)


def connection_plain(img):
    return bool(img[CONN_PLAIN_Y[0]:CONN_PLAIN_Y[1], _conn_columns(img)].max() < 115)


def connection_error(img):
    return connection_band(img) and connection_plain(img)


def connection_loading(img, base_w=BASE_W):
    """The spinner of a game that waits for its server: a white diamond turning on its upright axis, so its two tips stay
    in place, and beside the tips the dimmed screen is dark (a bright scene lights both places)."""
    mid = base_w // 2
    tips = [img[y:y + 13, mid - 6:mid + 7] for y in LOADING_TIPS_Y]
    flanks = [img[y:y + 8, x:x + 13] for y in LOADING_FLANKS_Y for x in (mid - 26, mid + 14)]
    return (all(int((tip.min(axis=2) >= LOADING_LIT).sum()) >= 8 for tip in tips)
            and all(int((flank.max(axis=2) >= LOADING_DARK).sum()) <= 3 for flank in flanks))


class GameWindow:
    TITLES = TITLES
    BASE_W, BASE_H = BASE_W, BASE_H
    MIN_SHARP_W = MIN_SHARP_W
    CLICK_MOVE_DELAY = CLICK_MOVE_DELAY
    CLICK_HOLD = CLICK_HOLD
    WHEEL_INTERVAL = 0.03
    CHECK_OFFSCREEN = False
    CAN_FREEZE_CAPTURE = True
    NO_RECT_ERROR = 'err_no_rect'
    ADMIN_ERROR = 'err_need_admin'

    def __init__(self, title: str | None = None):
        self.title = title
        self.hwnd = 0
        self.count = 0
        self.last_raw = None
        self.last_capture_ms = 0.0
        self._surface = None
        self._cap_lock = threading.Lock()

    def error(self, key):
        """Returns (does not raise) the exception for error key `key`."""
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
        found.sort(reverse=True)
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
        return set_topmost(self.hwnd, on, check=True)

    def is_topmost(self):
        return is_topmost(self.hwnd)

    def needs_admin(self):
        """Game run as admin while the tool is not: Windows blocks clicks and resize (UIPI)."""
        if not self.hwnd:
            return False
        try:
            _, pid = win32process.GetWindowThreadProcessId(self.hwnd)
        except pywintypes.error:
            return False
        return process_elevated(pid) is True and not is_elevated()

    def client_size(self):
        if not self.hwnd:
            return 0, 0
        try:
            _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        except pywintypes.error:
            return 0, 0
        return cw, ch

    def cursor_on_game(self):
        return cursor_on_window(self.hwnd)

    def _post(self, msg, wparam, lparam):
        """Windows blocks PostMessage when the game runs as administrator and the tool does not: say so."""
        try:
            win32gui.PostMessage(self.hwnd, msg, wparam, lparam)
        except pywintypes.error as e:
            if e.winerror == 5:
                raise self.error(self.ADMIN_ERROR) from None
            raise

    def set_client_size(self, w, h, shrink=False):
        """Returns None on success, else an i18n error key. `shrink`: if the screen is too small, use the largest
        16:9 size that fits, as long as it is at least MIN_SHARP_W wide."""
        try:
            if self.minimized() or win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_MAXIMIZE:
                self.restore_no_focus()
            if not win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_CAPTION:
                return 'size_fail_fullscreen'
            left, top, right, bottom = win32gui.GetWindowRect(self.hwnd)
            _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
            fw, fh = right - left - cw, bottom - top - ch
            monitor = win32api.MonitorFromWindow(self.hwnd, win32con.MONITOR_DEFAULTTONEAREST)
            ml, mt, mr, mb = win32api.GetMonitorInfo(monitor)['Work']
            if shrink and (w + fw > mr - ml or h + fh > mb - mt):
                fit = min(w, mr - ml - fw, (mb - mt - fh) * 16 // 9)
                fit -= fit % 16
                if fit >= self.MIN_SHARP_W:
                    w, h = fit, fit * 9 // 16
            ww, wh = w + fw, h + fh
            if ww > mr - ml or wh > mb - mt:
                return 'size_fail_too_big'
            x, y = min(max(left, ml), mr - ww), min(max(top, mt), mb - wh)
            win32gui.SetWindowPos(self.hwnd, 0, x, y, ww, wh, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
            _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
            return None if (cw, ch) == (w, h) else 'size_fail_other'
        except pywintypes.error as e:
            return self.ADMIN_ERROR if e.winerror == 5 else 'size_fail_other'

    def _content_rect(self):
        if not self.hwnd:
            return None
        try:
            _, _, cw, ch = win32gui.GetClientRect(self.hwnd)
        except pywintypes.error:
            return None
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
        """Part of the game area is outside every monitor; that part captures as black."""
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

    reset_capture = close

    def capture_blocked(self):
        return capture_blocked(self.hwnd) if self.alive() else None

    def wake_no_focus(self):
        self.reset_capture()
        return wake_window_no_focus(self.hwnd) if self.alive() else False

    def __del__(self):
        try:
            s = getattr(self, '_surface', None)
            if s is not None:
                s.release()
        except Exception:
            pass

    def _print_window_view(self, cw, ch):
        """Returns a view into the internal DIB: use only inside _cap_lock. None if PrintWindow fails."""
        return self._get_surface().grab_view(self.hwnd, cw, ch, 3)

    def _print_window(self, cw, ch):
        with self._lock_cap():
            view = self._print_window_view(cw, ch)
            return None if view is None else view.copy()

    def capture(self):
        """BGR, normalised to BASE_W x BASE_H; None if capture fails."""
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
            if crop[::16, ::16, :3].max() < 10 and crop[..., :3].max() < 10:
                s = getattr(self, '_surface', None)
                if s is not None:
                    s.release()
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
        """BGR at client size (no title bar, not resized); None if capture fails."""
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
                s = getattr(self, '_surface', None)
                if s is not None:
                    s.release()
                return None
            return cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)

    def content_width(self):
        rect = self._content_rect()
        return rect[2] if rect else 0

    def to_base(self, sx, sy):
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

    def click(self, bx, by, hold=None, before_down=None):
        """`before_down()` runs after the pointer move, right before the button goes down; if it raises, nothing was
        pressed."""
        if hold is None:
            hold = self.CLICK_HOLD
        x, y = self._to_client(bx, by)
        lp = win32api.MAKELONG(x, y)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        time.sleep(self.CLICK_MOVE_DELAY)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        if before_down:
            before_down()
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
        time.sleep(hold)
        self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, lp)
        self._post(win32con.WM_LBUTTONUP, 0, lp)

    def press(self, bx, by, secs, done, before_down=None):
        """Button down for `secs` or until `done()`; it always goes up, also when `done()` raises."""
        x, y = self._to_client(bx, by)
        lp = win32api.MAKELONG(x, y)
        self._post(win32con.WM_MOUSEMOVE, 0, lp)
        time.sleep(self.CLICK_MOVE_DELAY)
        if before_down:
            before_down()
        deadline = time.monotonic() + secs
        try:
            self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
            while time.monotonic() < deadline and not done():
                time.sleep(0.05)
        finally:
            self._post(win32con.WM_LBUTTONUP, 0, lp)

    def wheel(self, bx, by, notches: int):
        """notches > 0 scrolls up, < 0 scrolls down."""
        x, y = self._to_client(bx, by)
        sx, sy = win32gui.ClientToScreen(self.hwnd, (x, y))
        self._post(win32con.WM_MOUSEMOVE, 0, win32api.MAKELONG(x, y))
        delta = 120 if notches > 0 else -120
        for _ in range(abs(notches)):
            self._post(win32con.WM_MOUSEWHEEL, (delta & 0xFFFF) << 16, win32api.MAKELONG(sx & 0xFFFF, sy & 0xFFFF))
            time.sleep(self.WHEEL_INTERVAL)

    def drag(self, bx, by0, by1, steps=15):
        """Vertical drag: fallback when wheel scrolling has no effect."""
        x, y0 = self._to_client(bx, by0)
        _, y1 = self._to_client(bx, by1)
        self._post(win32con.WM_MOUSEMOVE, 0, win32api.MAKELONG(x, y0))
        self._post(win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, win32api.MAKELONG(x, y0))
        for i in range(1, steps + 1):
            y = int(y0 + (y1 - y0) * i / steps)
            self._post(win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, win32api.MAKELONG(x, y))
            time.sleep(0.02)
        time.sleep(0.1)
        self._post(win32con.WM_LBUTTONUP, 0, win32api.MAKELONG(x, y1))
