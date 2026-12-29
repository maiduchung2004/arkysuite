"""MuMu: 'Keep running in the background' (Settings → Other) must be off, else display 0 is MuMu's home screen.
Written from vendor headers (MaaXYZ/EmulatorExtras) and the described use in Alas (GPL-3.0) and MaaFramework
(LGPL-3.0): rewritten, no code copied. No DLL is bundled: load only from the emulator's install folder."""
import ctypes
import json
import os
import queue
import subprocess
import threading
import time
from ctypes import wintypes

import cv2
import numpy as np

from adb_game import WINDOW_CAPTURE as WINDOW_EMULATORS, adb_address
OPTIONAL_WINDOW_EMULATORS = ('BlueStacks',)

NO_WINDOW = subprocess.CREATE_NO_WINDOW
OPEN_BUDGET = 3.0
CONSOLE_TIMEOUT = 5.0
GRAB_TIMEOUT = 1.0
CLOSE_WAIT = 2.0
SYNCHRONIZE, PROCESS_QUERY_LIMITED_INFORMATION, WAIT_TIMEOUT = 0x00100000, 0x1000, 0x102
MUMU_SDKS = ('shell\\sdk', 'nx_device\\12.0\\shell\\sdk', 'nx_main\\sdk', 'nx_device\\15.0\\shell\\sdk')
WINDOW_ASPECT = 0.01
WINDOW_MIN = 320
PW_CLIENT_FULL = 3

kernel32 = ctypes.WinDLL('kernel32')
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
user32, gdi32 = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
for _name, _res, _args in (
        ('EnumChildWindows', wintypes.BOOL, (wintypes.HWND, WNDENUMPROC, wintypes.LPARAM)),
        ('IsWindow', wintypes.BOOL, (wintypes.HWND,)),
        ('IsWindowVisible', wintypes.BOOL, (wintypes.HWND,)),
        ('IsIconic', wintypes.BOOL, (wintypes.HWND,)),
        ('GetParent', wintypes.HWND, (wintypes.HWND,)),
        ('GetClientRect', wintypes.BOOL, (wintypes.HWND, ctypes.POINTER(wintypes.RECT))),
        ('GetWindowThreadProcessId', wintypes.DWORD, (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))),
        ('PrintWindow', wintypes.BOOL, (wintypes.HWND, wintypes.HDC, wintypes.UINT))):
    getattr(user32, _name).restype, getattr(user32, _name).argtypes = _res, _args
for _name, _res, _args in (
        ('CreateCompatibleDC', wintypes.HDC, (wintypes.HDC,)),
        ('CreateDIBSection', wintypes.HBITMAP, (wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                                ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD)),
        ('SelectObject', wintypes.HGDIOBJ, (wintypes.HDC, wintypes.HGDIOBJ)),
        ('DeleteObject', wintypes.BOOL, (wintypes.HGDIOBJ,)),
        ('DeleteDC', wintypes.BOOL, (wintypes.HDC,)),
        ('GdiFlush', wintypes.BOOL, ())):
    getattr(gdi32, _name).restype, getattr(gdi32, _name).argtypes = _res, _args


class _BitmapInfo(ctypes.Structure):
    _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
                ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG), ('biYPelsPerMeter', wintypes.LONG),
                ('biClrUsed', wintypes.DWORD), ('biClrImportant', wintypes.DWORD), ('bmiColors', wintypes.DWORD * 4)]
LD_CAP = ctypes.WINFUNCTYPE(ctypes.c_void_p)(1, 'cap')
LD_RELEASE = ctypes.WINFUNCTYPE(None)(2, 'release')


class CaptureError(Exception):
    pass


def load_library(path):
    return ctypes.WinDLL(path)


def run_console(args, timeout):
    try:
        proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=NO_WINDOW)
    except OSError as e:
        raise CaptureError(str(e)) from None
    try:
        return proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.communicate(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        raise CaptureError(f'{os.path.basename(args[0])}: no answer in {timeout:g} s') from None


def open_all(info, serial, size, owner=None, hwnd=0):
    """Open only a method sure to read that ADB device; if unsure return [] (screencap is always the right device,
    just slower). `size` is (width, height) from screencap; owner None / hwnd 0 = unknown. Never raises."""
    deadline = time.monotonic() + OPEN_BUDGET
    try:
        name = (info or {}).get('name')
        size = (int(size[0]), int(size[1]))
        if not serial or min(size) <= 0:
            return []
        if name == 'LDPlayer':
            cap = _open_ldopengl(info, serial, size, owner, deadline)
        elif name == 'MuMu':
            cap = _open_nemu_ipc(info, serial, size, owner, deadline)
        elif name in WINDOW_EMULATORS:
            cap = _open_window(info, size, hwnd, deadline, needs_window=True)
        elif name in OPTIONAL_WINDOW_EMULATORS and hwnd:
            cap = _open_window(info, size, hwnd, deadline, needs_window=False)
        else:
            return []
    except Exception:
        return []
    return [] if cap is None else [cap]


def player_pid(info, serial, owner, timeout=2.0):
    """Pid of the window process of this very `serial` when several instances run; None when unsure."""
    try:
        name, folder = (info or {}).get('name'), (info or {}).get('folder') or ''
        if name == 'LDPlayer' and owner and folder:
            console = os.path.join(folder, 'ldconsole.exe')
            if os.path.isfile(console):
                rows = parse_list2(run_console([console, 'list2'], timeout))
                return next((row[1] for row in rows.values() if row[2] == owner and row[1] > 0), None)
        elif name == 'MuMu':
            root, _ = mumu_sdk(folder)
            manager, port = mumu_manager(info, root) if root else None, serial_port(serial)
            if manager and port is not None:
                found = parse_mumu_info(run_console([manager, 'info', '--vmindex', 'all'], timeout), port)
                if found and found[1] > 0 and not (owner and found[2] and found[2] != owner):
                    return found[1]
    except Exception:
        pass
    return None


def serial_port(serial):
    """'emulator-5554' -> 5555 (console port + 1); other hosts, even 127.0.0.2, -> None."""
    address = adb_address(serial)
    return address[1] if address and address[0] == '127.0.0.1' else None


def mumu_index(serial):
    """MuMu 12 instance i uses port 16384 + 32 i (off by at most 2); returns i, or None."""
    port = serial_port(serial)
    if port is None:
        return None
    i = round((port - 16384) / 32)
    return i if i >= 0 and abs(port - 16384 - 32 * i) <= 2 else None


def parse_list2(out):
    """`ldconsole list2` lines: index,title,topWnd,bndWnd,sysboot,playerpid,vboxpid,width,height,dpi ->
    {index: (sysboot, playerpid, vboxpid, width, height)}. The title may be non-UTF-8 or contain commas: read
    only the leading index and count the numbers from the end of the line."""
    rows = {}
    for line in out.decode('utf-8', 'replace').splitlines():
        parts = line.strip().split(',')
        if len(parts) < 10:
            continue
        try:
            rows[int(parts[0])] = tuple(int(parts[i]) for i in (-6, -5, -4, -3, -2))
        except ValueError:
            continue
    return rows


def mumu_sdk(folder):
    """Returns (install folder, DLL path) or (None, None). Take the HIGHEST level (up to 3 up) with the DLL: it is
    also in nx_device\\<Android version>\\shell\\sdk, but nemu_connect needs the install folder."""
    found = (None, None)
    path = os.path.abspath(folder) if folder else None
    for _ in range(4):
        if not path:
            break
        for sub in MUMU_SDKS:
            dll = os.path.join(path, sub, 'external_renderer_ipc.dll')
            if os.path.isfile(dll):
                found = (path, dll)
                break
        parent = os.path.dirname(path)
        path = parent if parent != path else None
    return found


def mumu_manager(info, root):
    places = [os.path.dirname(info['adb'])] if info.get('adb') else []
    places += [os.path.join(root, 'shell'), os.path.join(root, 'nx_main')]
    return next((p for p in (os.path.join(d, 'MuMuManager.exe') for d in places) if os.path.isfile(p)), None)


def parse_mumu_info(out, port):
    """Returns (index, pid, VM pid or 0) of the single instance with ADB `port`, else None.
    'pid' = the instance's shell process, 'headless_pid' = its VM process; present only while it runs."""
    text = out.decode('utf-8', 'replace')
    try:
        data = json.loads(text[text.index('{'):text.rindex('}') + 1])
    except ValueError:
        return None
    items = [data] if 'index' in data else [v for v in data.values() if isinstance(v, dict)]
    found = []
    for item in items:
        try:
            if int(item.get('adb_port') or 0) == port:
                found.append((int(item['index']), int(item.get('pid') or 0), int(item.get('headless_pid') or 0)))
        except (KeyError, TypeError, ValueError):
            continue
    return found[0] if len(found) == 1 else None


def _left(deadline, most=None):
    left = deadline - time.monotonic()
    if left <= 0:
        raise CaptureError('out of time')
    return left if most is None else min(left, most)


def _open_ldopengl(info, serial, size, owner, deadline):
    """Open the instance whose vboxpid is `owner` (the VM listening on its ADB port); unknown or no match: do not
    open. Only while it runs and the frame size equals `size`."""
    folder = info.get('folder') or ''
    dll, console = os.path.join(folder, 'ldopengl64.dll'), os.path.join(folder, 'ldconsole.exe')
    if not folder or not os.path.isfile(dll) or not os.path.isfile(console):
        return None
    if not owner:
        return None
    rows = parse_list2(run_console([console, 'list2'], _left(deadline, CONSOLE_TIMEOUT)))
    index = next((i for i, row in rows.items() if row[2] == owner), None)
    sysboot, pid, _, width, height = rows.get(index, (0, 0, 0, 0, 0))
    if sysboot != 1 or pid <= 0 or (width, height) != size:
        return None
    return LdOpenGL(dll, index, pid, size, _left(deadline))


def _open_nemu_ipc(info, serial, size, owner, deadline):
    """With several instances info['pid'] is just the first MuMu process: watch the instance's own. Without
    MuMuManager, open only if exactly one MuMu process runs and the port follows mumu_index.
    nemu_ipc needs MuMu 12 from 3.8.13 (4.1.26+, Global 5.21.3+)."""
    root, dll = mumu_sdk(info.get('folder') or '')
    if not dll:
        return None
    manager, port = mumu_manager(info, root), serial_port(serial)
    found = None
    if manager and port is not None:
        out = run_console([manager, 'info', '--vmindex', 'all'], _left(deadline, CONSOLE_TIMEOUT))
        found = parse_mumu_info(out, port)
    index, pid, vm = found or (mumu_index(serial), 0, 0)
    if owner and vm and vm != owner:
        return None
    if pid <= 0 and len(info.get('pids') or []) == 1:
        pid = info.get('pid') or 0
    if index is None or pid <= 0:
        return None
    return NemuIpc(dll, root, index, pid, size, _left(deadline))


def _open_window(info, size, hwnd, deadline, needs_window=True):
    pid = window_pid(hwnd) if hwnd else 0
    if not pid or pid not in (info.get('pids') or [info.get('pid')]):
        return None
    return WindowCapture(hwnd, size, _left(deadline), needs_window=needs_window)


def window_pid(hwnd):
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def client_size(hwnd):
    """Returns (width, height) in physical pixels (the tool is per-monitor DPI aware); (0, 0) on error."""
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return 0, 0
    return rect.right - rect.left, rect.bottom - rect.top


def fits_screen(w, h, size):
    want = size[0] / size[1]
    return w >= WINDOW_MIN and h > 0 and abs(w / h - want) <= WINDOW_ASPECT * want


def content_rect(w, h, size):
    """Returns (x0, y0, cw, ch) for the centered `size` aspect inside (w, h), or None if invalid/too small."""
    if w <= 0 or h <= 0 or min(size) <= 0:
        return None
    if fits_screen(w, h, size):
        return 0, 0, w, h
    want = size[0] / size[1]
    if w / h > want:
        cw = round(h * want)
        x0, y0, ch = (w - cw) // 2, 0, h
    else:
        ch = round(w / want)
        x0, y0, cw = 0, (h - ch) // 2, w
    return (x0, y0, cw, ch) if cw >= WINDOW_MIN and ch > 0 else None


def render_window(top, size):
    """Among visible descendants with the screen's aspect and at least half the largest such area, take the deepest
    (then larger): frames with title bar / toolbar differ in aspect or sit shallower. On MEmu 9.5.9 the
    innermost 'subWin' is the OpenGL surface. Falls back to pillarboxed/letterboxed descendants if no exact match."""
    exact, padded = [], []

    def each(hwnd, _):
        try:
            if user32.IsWindowVisible(hwnd):
                w, h = client_size(hwnd)
                rect = content_rect(w, h, size)
                if rect is not None:
                    depth, parent = 0, user32.GetParent(hwnd)
                    while parent and parent != top and depth < 32:
                        depth, parent = depth + 1, user32.GetParent(parent)
                    entry = (rect[2] * rect[3], depth, hwnd)
                    if fits_screen(w, h, size):
                        exact.append(entry)
                    else:
                        padded.append(entry)
        except Exception:
            pass
        return True
    user32.EnumChildWindows(top, WNDENUMPROC(each), 0)
    found = exact or padded
    if not found:
        return 0
    largest = max(area for area, _, _ in found)
    return max((depth, area, hwnd) for area, depth, hwnd in found if 2 * area >= largest)[2]


class _Process:
    """Keeps a handle open while the process lives, so liveness stays reliable even if the pid is reused."""

    def __init__(self, pid):
        access = SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        self.handle = kernel32.OpenProcess(access, False, pid) if pid > 0 else None
        if not self.handle:
            raise CaptureError(f'cannot watch emulator process {pid}')

    def alive(self):
        return bool(self.handle) and kernel32.WaitForSingleObject(self.handle, 0) == WAIT_TIMEOUT

    def close(self):
        if self.handle:
            kernel32.CloseHandle(self.handle)
            self.handle = None


class _Capture:
    """Every DLL call (load, create, capture, free) runs serially in this object's own thread with a bounded wait.
    On timeout or a closed instance it is dead for good; close() does not wait for a thread stuck in the DLL."""
    name = ''
    exact = True
    needs_window = False

    def __init__(self, pid, size, timeout):
        self.size = size
        self._jobs = queue.Queue()
        self._state = threading.Lock()
        self._busy = threading.Lock()
        self._closed = self._dead = False
        self._stopped = threading.Event()
        self._proc = _Process(pid)
        try:
            threading.Thread(target=self._loop, name='emu_capture ' + self.name, daemon=True).start()
            self._call(self._open, timeout)
        except BaseException:
            self.close()
            raise

    def grab(self):
        """Returns BGR uint8 (height, width, 3), upright, contiguous, the caller's own copy. CaptureError on failure."""
        if self._closed or self._dead:
            raise CaptureError(f'{self.name}: closed')
        if not self._busy.acquire(timeout=GRAB_TIMEOUT):
            raise CaptureError(f'{self.name}: busy')
        try:
            return self._call(self._capture, GRAB_TIMEOUT)
        finally:
            self._busy.release()

    def close(self):
        try:
            with self._state:
                if self._closed:
                    return
                self._closed = True
                self._jobs.put(self._release_quietly)
                self._jobs.put(None)
            if not self._dead:
                self._stopped.wait(CLOSE_WAIT)
        except Exception:
            pass

    def _call(self, func, timeout):
        done, out = threading.Event(), []

        def job():
            try:
                out.append((True, func()))
            except Exception as e:
                out.append((False, e))
            finally:
                done.set()
        with self._state:
            if self._closed or self._dead:
                raise CaptureError(f'{self.name}: closed')
            self._jobs.put(job)
        if not done.wait(timeout):
            self._dead = True
            raise CaptureError(f'{self.name}: no answer in {timeout:g} s')
        ok, value = out[0] if out else (False, None)
        if ok:
            return value
        if isinstance(value, CaptureError):
            raise value
        raise CaptureError(f'{self.name}: {value!r}') from value

    def _loop(self):
        while True:
            job = self._jobs.get()
            if job is None:
                break
            job()
        self._proc.close()
        self._stopped.set()

    def _check_alive(self):
        """Run in the capture thread right before every call into the instance: calling into a closed one can crash."""
        if not self._proc.alive():
            self._dead = True
            raise CaptureError(f'{self.name}: emulator instance closed')

    def _release_quietly(self):
        """Free DLL objects only while the instance runs: calling into a closed one can crash the whole tool."""
        try:
            if self._proc.alive():
                self._release()
        except Exception:
            pass


class LdOpenGL(_Capture):
    """LDPlayer 9 (9.0.78+) / 14. CreateScreenShotInstance(index, pid) returns a C++ object (NULL = unusable); its
    cap() points to width x height x 3 bytes BGR, bottom-up, in DLL memory: copy at once."""
    name = 'ldopengl'

    def __init__(self, dll, index, pid, size, timeout=OPEN_BUDGET):
        self._dll, self._index, self._pid = dll, index, pid
        self._lib = self._this = None
        super().__init__(pid, size, timeout)

    def _open(self):
        lib = load_library(self._dll)
        create = lib.CreateScreenShotInstance
        create.restype = ctypes.c_void_p
        create.argtypes = (ctypes.c_uint, ctypes.c_uint)
        self._lib = lib
        self._check_alive()
        ptr = create(self._index, self._pid)
        if not ptr:
            raise CaptureError('ldopengl: CreateScreenShotInstance returned NULL')
        self._this = ctypes.c_void_p(ptr)

    def _capture(self):
        self._check_alive()
        addr = LD_CAP(self._this)
        if not addr:
            raise CaptureError('ldopengl: cap() returned NULL')
        w, h = self.size
        frame = np.frombuffer((ctypes.c_ubyte * (w * h * 3)).from_address(addr), np.uint8).reshape(h, w, 3)
        return cv2.flip(frame, 0)

    def _release(self):
        if self._this is not None:
            LD_RELEASE(self._this)
            self._this = None


class NemuIpc(_Capture):
    """nemu_connect(install folder, index) > 0 (0 = failed). nemu_capture_display(conn, display 0, buffer size,
    &w, &h, buffer) returns 0 on success: call with an empty buffer for the size, then with w x h x 4 bytes
    (RGBA, bottom-up)."""
    name = 'nemu_ipc'

    def __init__(self, dll, root, index, pid, size, timeout=OPEN_BUDGET):
        self._dll, self._root, self._index = dll, root, index
        self._lib, self._conn, self._buf = None, 0, None
        super().__init__(pid, size, timeout)

    def _open(self):
        lib = load_library(self._dll)
        lib.nemu_connect.restype = ctypes.c_int
        lib.nemu_connect.argtypes = (ctypes.c_wchar_p, ctypes.c_int)
        lib.nemu_disconnect.restype = None
        lib.nemu_disconnect.argtypes = (ctypes.c_int,)
        lib.nemu_capture_display.restype = ctypes.c_int
        lib.nemu_capture_display.argtypes = (ctypes.c_int, ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_int),
                                             ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ubyte))
        self._lib = lib
        self._check_alive()
        conn = lib.nemu_connect(self._root, self._index)
        if conn <= 0:
            raise CaptureError('nemu_ipc: nemu_connect failed')
        self._conn = conn
        if self._display_size() != self.size:
            raise CaptureError('nemu_ipc: screen size differs from screencap')
        w, h = self.size
        self._buf = (ctypes.c_ubyte * (w * h * 4))()

    def _display_size(self):
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        if self._lib.nemu_capture_display(self._conn, 0, 0, w, h, None) != 0:
            raise CaptureError('nemu_ipc: nemu_capture_display failed')
        return w.value, h.value

    def _capture(self):
        self._check_alive()
        if self._display_size() != self.size:
            raise CaptureError('nemu_ipc: screen size changed')
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        if self._lib.nemu_capture_display(self._conn, 0, len(self._buf), w, h, self._buf) != 0:
            raise CaptureError('nemu_ipc: nemu_capture_display failed')
        if (w.value, h.value) != self.size:
            raise CaptureError('nemu_ipc: screen size changed')
        width, height = self.size
        rgba = np.frombuffer(self._buf, np.uint8).reshape(height, width, 4)
        return cv2.flip(cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR), 0)

    def _release(self):
        if self._conn > 0:
            self._lib.nemu_disconnect(self._conn)
            self._conn = 0


class WindowCapture(_Capture):
    """PrintWindow with PW_RENDERFULLCONTENT reads OpenGL / DirectX surfaces. Frames keep the surface's real size
    (`native`, may be smaller than the device screen `size`). It runs in the capture thread, so a hung emulator
    window only times out."""
    name = 'PrintWindow'
    exact = False
    needs_window = True
    repickable = True

    def __init__(self, top, size, timeout=OPEN_BUDGET, needs_window=True):
        self.top, self.child, self.native = top, 0, (0, 0)
        self.needs_window = needs_window
        self._dc = self._bmp = self._old = self._bits = None
        self._dib = (0, 0)
        self._child_size = (0, 0)
        super().__init__(window_pid(top), size, timeout)

    def _open(self):
        self._check_alive()
        self._find()

    def _find(self):
        if not user32.IsWindow(self.top) or user32.IsIconic(self.top):
            raise CaptureError('PrintWindow: emulator window closed or minimized')
        self.child = render_window(self.top, self.size)
        if not self.child:
            raise CaptureError('PrintWindow: no screen area in the emulator window')
        self._child_size = client_size(self.child)

    def _capture(self):
        self._check_alive()
        if not user32.IsWindow(self.top) or user32.IsIconic(self.top):
            raise CaptureError('PrintWindow: emulator window closed or minimized')
        w, h = client_size(self.child) if user32.IsWindow(self.child) else (0, 0)
        if not user32.IsWindowVisible(self.child) or (w, h) != self._child_size or content_rect(w, h, self.size) is None:
            self._find()
            w, h = client_size(self.child)
        rect = content_rect(w, h, self.size)
        if rect is None:
            raise CaptureError('PrintWindow: screen area changed')
        self._surface(w, h)
        ctypes.memset(self._bits, 0, w * h * 4)
        if not user32.PrintWindow(self.child, self._dc, PW_CLIENT_FULL):
            raise CaptureError('PrintWindow: failed')
        gdi32.GdiFlush()
        bgra = np.frombuffer((ctypes.c_ubyte * (w * h * 4)).from_address(self._bits), np.uint8).reshape(h, w, 4)
        x0, y0, cw, ch = rect
        if (x0, y0, cw, ch) != (0, 0, w, h):
            bgra = bgra[y0:y0 + ch, x0:x0 + cw]
        self.native = (cw, ch)
        return cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)

    def _surface(self, w, h):
        if self._dib == (w, h):
            return
        self._release()
        dc = gdi32.CreateCompatibleDC(None)
        if not dc:
            raise CaptureError('PrintWindow: CreateCompatibleDC failed')
        info = _BitmapInfo(biSize=40, biWidth=w, biHeight=-h, biPlanes=1, biBitCount=32, biCompression=0)
        bits = ctypes.c_void_p()
        bmp = gdi32.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        if not bmp or not bits.value:
            gdi32.DeleteDC(dc)
            raise CaptureError('PrintWindow: CreateDIBSection failed')
        self._old = gdi32.SelectObject(dc, bmp)
        self._dc, self._bmp, self._bits, self._dib = dc, bmp, bits.value, (w, h)

    def _release(self):
        if self._dc:
            if self._old:
                gdi32.SelectObject(self._dc, self._old)
            gdi32.DeleteDC(self._dc)
        if self._bmp:
            gdi32.DeleteObject(self._bmp)
        self._dc = self._bmp = self._old = self._bits = None
        self._dib = (0, 0)

    def _release_quietly(self):
        """The DC / bitmap are our own: free them even if the emulator is closed (no call into it)."""
        try:
            self._release()
        except Exception:
            pass
