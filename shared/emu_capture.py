"""Cách chụp màn hình nhanh của giả lập, thay `screencap` qua ADB: đọc thẳng khung hình của máy qua DLL đi kèm giả lập.
adb_game.pick_capture gọi open_all, so ảnh của từng cách với ảnh screencap (cả lật / đổi R-B) rồi giữ cách nhanh nhất.
- LDPlayer 9 (từ 9.0.78) và LDPlayer 14: ldopengl (ldopengl64.dll cạnh dnplayer.exe).
- MuMu 12 (từ 3.8.13; 4.1.26+, bản Global 5.21.3+): nemu_ipc (external_renderer_ipc.dll trong thư mục sdk của MuMu). Phải tắt
  'Keep running in the background' (Settings → Other) của MuMu: bật thì màn hình 0 là màn hình chính của MuMu, không phải game
  (screencap cũng vậy, nên tool không thấy game; trợ giúp của MuMu: script chụp màn hình không chạy được khi bật).
- Giả lập khác: không có.
Theo header của nhà sản xuất (MaaXYZ/EmulatorExtras) và cách dùng đã mô tả của Alas / MaaFramework; viết lại, không chép mã
(Alas: GPL-3.0, MaaFramework: LGPL-3.0). Không kèm DLL nào: chỉ nạp DLL trong thư mục cài của giả lập.
An toàn: mọi lệnh gọi vào DLL của một cách chụp chạy lần lượt trong MỘT luồng riêng của nó (nạp, tạo, chụp, giải phóng); chờ
có hạn, quá hạn thì bỏ hẳn cách chụp đó. Ngay trước mỗi lệnh gọi vào máy xem tiến trình của máy còn chạy không: gọi vào máy
đã đóng có thể làm sập cả tool."""
import ctypes
import json
import os
import queue
import re
import subprocess
import threading
import time
from ctypes import wintypes

import cv2
import numpy as np

NO_WINDOW = 0x08000000          # CREATE_NO_WINDOW: ldconsole.exe / MuMuManager.exe không bật cửa sổ console
OPEN_BUDGET = 3.0               # open_all chờ tối đa chừng này giây (cả chạy ldconsole / MuMuManager lẫn nạp DLL)
CONSOLE_TIMEOUT = 5.0           # ldconsole list2 / MuMuManager info, trong phần còn lại của OPEN_BUDGET
GRAB_TIMEOUT = 1.0              # một lần chụp quá chừng này giây -> CaptureError, bỏ hẳn cách chụp
CLOSE_WAIT = 2.0                # close() chờ giải phóng tối đa chừng này giây
SYNCHRONIZE, PROCESS_QUERY_LIMITED_INFORMATION, WAIT_TIMEOUT = 0x00100000, 0x1000, 0x102
# thư mục có external_renderer_ipc.dll, tính từ thư mục cài MuMu, theo thứ tự thử
MUMU_SDKS = ('shell\\sdk', 'nx_device\\12.0\\shell\\sdk', 'nx_main\\sdk', 'nx_device\\15.0\\shell\\sdk')

kernel32 = ctypes.WinDLL('kernel32')        # bản riêng: khai báo kiểu ở đây không đổi ctypes.windll.kernel32 dùng chung
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
# IScreenShotClass của ldopengl (đối tượng C++): hàm ảo thứ 1 là cap(), thứ 2 là release(). Gọi với ctypes.c_void_p(con trỏ
# đối tượng) làm 'this' (số nguyên trần thì ctypes báo TypeError)
LD_CAP = ctypes.WINFUNCTYPE(ctypes.c_void_p)(1, 'cap')
LD_RELEASE = ctypes.WINFUNCTYPE(None)(2, 'release')


class CaptureError(Exception):
    """Cách chụp nhanh không dùng được / vừa hỏng."""


def load_library(path):
    """Nạp DLL của giả lập theo đường dẫn đầy đủ (DLL nó cần trong cùng thư mục cũng được tìm). Test thay bằng DLL giả."""
    return ctypes.WinDLL(path)


def run_console(args, timeout):
    """Chạy chương trình console của giả lập (ldconsole.exe, MuMuManager.exe) không bật cửa sổ, trả về stdout (bytes). Không
    chạy được / quá `timeout` giây -> CaptureError (đã dừng chương trình). Test thay bằng chương trình giả."""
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


def open_all(info, serial, size, owner=None):
    """Các cách chụp nhanh mở được cho máy `serial` (địa chỉ ADB) của giả lập `info` (một mục của adb_game.detect_emulators(),
    có thể {}), nhanh nhất trước, hoặc []. `size`: (rộng, cao) màn hình máy theo screencap. `owner`: pid của chương trình
    nghe cổng TCP mà adb server nối tới cho `serial` (None = không biết). Chỉ mở cách chụp chắc chắn đọc đúng máy ADB đó;
    không chắc thì [] (adb_game dùng screencap: luôn đúng máy, chỉ chậm hơn). Mỗi giả lập có một cách (LDPlayer: ldopengl,
    MuMu: nemu_ipc) nên danh sách có tối đa một cách. Không báo lỗi, không chờ quá ~OPEN_BUDGET giây."""
    deadline = time.monotonic() + OPEN_BUDGET
    try:
        opener = {'LDPlayer': _open_ldopengl, 'MuMu': _open_nemu_ipc}.get((info or {}).get('name'))
        size = (int(size[0]), int(size[1]))
        if opener is None or not serial or min(size) <= 0:
            return []
        cap = opener(info, serial, size, owner, deadline)
    except Exception:               # thiếu file, chương trình / DLL lỗi, quá giờ...: adb_game dùng screencap
        return []
    return [] if cap is None else [cap]


def player_pid(info, serial, owner, timeout=2.0):
    """Tiến trình có cửa sổ (dnplayer.exe / MuMuPlayer.exe) của đúng máy `serial` khi giả lập chạy nhiều máy, để adb_game
    ghim / theo dõi đúng cửa sổ: LDPlayer theo dòng `ldconsole list2` có vboxpid là `owner`, MuMu theo MuMuManager (máy có
    cổng ADB của `serial`; biết `owner` thì pid máy ảo phải trùng). Không biết -> None. Không báo lỗi."""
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
    """Cổng ADB trên máy này của địa chỉ: '127.0.0.1:5555' / 'localhost:5555' -> 5555, 'emulator-5554' -> 5555 (cổng điều
    khiển + 1, quy ước của adb). Địa chỉ khác -> None."""
    m = re.fullmatch(r'(?:127\.0\.0\.1|localhost):(\d{1,5})', serial or '')
    if m:
        return int(m.group(1))
    m = re.fullmatch(r'emulator-(\d{1,5})', serial or '')
    return int(m.group(1)) + 1 if m else None


def mumu_index(serial):
    """Số thứ tự máy MuMu 12: cổng 16384 + 32 i (lệch tối đa 2) -> i; không suy ra được -> None."""
    port = serial_port(serial)
    if port is None:
        return None
    i = round((port - 16384) / 32)
    return i if i >= 0 and abs(port - 16384 - 32 * i) <= 2 else None


def parse_list2(out):
    """Đầu ra (bytes) của `ldconsole list2`, mỗi máy một dòng index,title,topWnd,bndWnd,sysboot,playerpid,vboxpid,width,
    height,dpi -> {index: (sysboot, playerpid, vboxpid, width, height)}. Tên máy có thể không phải UTF-8, có thể có dấu phẩy:
    chỉ đọc số đầu dòng và các số tính từ cuối dòng."""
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
    """(thư mục cài MuMu, đường dẫn external_renderer_ipc.dll): đi ngược lên từ thư mục exe của MuMu tối đa 3 cấp, ở mỗi
    cấp thử các thư mục MUMU_SDKS theo thứ tự. Không thấy -> (None, None)."""
    path = os.path.abspath(folder) if folder else None
    for _ in range(4):
        if not path:
            break
        for sub in MUMU_SDKS:
            dll = os.path.join(path, sub, 'external_renderer_ipc.dll')
            if os.path.isfile(dll):
                return path, dll
        parent = os.path.dirname(path)
        path = parent if parent != path else None
    return None, None


def mumu_manager(info, root):
    """MuMuManager.exe: cạnh adb.exe của MuMu, hoặc trong <thư mục cài>\\shell, <thư mục cài>\\nx_main. Không có -> None."""
    places = [os.path.dirname(info['adb'])] if info.get('adb') else []
    places += [os.path.join(root, 'shell'), os.path.join(root, 'nx_main')]
    return next((p for p in (os.path.join(d, 'MuMuManager.exe') for d in places) if os.path.isfile(p)), None)


def parse_mumu_info(out, port):
    """Đầu ra JSON của `MuMuManager.exe info --vmindex all` (một máy: một đối tượng; nhiều máy: {số thứ tự: đối tượng}) ->
    (số thứ tự, pid, pid máy ảo; không có thì 0) của máy có cổng ADB `port`; không có / nhiều hơn một máy -> None. Theo trang
    hướng dẫn MuMuManager của MuMu: 'pid' = tiến trình vỏ của máy, 'headless_pid' = tiến trình máy ảo; chỉ có khi máy chạy."""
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
    """Số giây còn lại tới `deadline` (tối đa `most`); hết giờ -> CaptureError."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise CaptureError('out of time')
    return left if most is None else min(left, most)


def _open_ldopengl(info, serial, size, owner, deadline):
    """LDPlayer: máy trong `ldconsole list2` có vboxpid là `owner` (máy ảo Ld9BoxHeadless.exe của máy nghe cổng ADB của nó,
    thử 07/12); không biết `owner` / không máy nào khớp thì không mở. Chỉ mở khi máy đang chạy và cỡ ảnh đúng bằng `size`."""
    folder = info.get('folder') or ''
    dll, console = os.path.join(folder, 'ldopengl64.dll'), os.path.join(folder, 'ldconsole.exe')
    if not folder or not os.path.isfile(dll) or not os.path.isfile(console):
        return None                 # LDPlayer cũ (trước 9.0.78) chưa có ldopengl
    if not owner:                   # không biết chương trình nào nghe cổng ADB: không đoán máy theo địa chỉ
        return None
    rows = parse_list2(run_console([console, 'list2'], _left(deadline, CONSOLE_TIMEOUT)))
    # 07/12: BlueStacks giữ cổng 5555 (emulator-5554) mà LDPlayer cũng chạy máy 0: không máy LDPlayer nào khớp
    index = next((i for i, row in rows.items() if row[2] == owner), None)
    sysboot, pid, _, width, height = rows.get(index, (0, 0, 0, 0, 0))
    # DLL trả vùng nhớ rộng x cao x 3 byte theo cỡ của máy: khác cỡ screencap thì đọc quá cuối vùng nhớ -> sập tool
    if sysboot != 1 or pid <= 0 or (width, height) != size:
        return None
    return LdOpenGL(dll, index, pid, size, _left(deadline))


def _open_nemu_ipc(info, serial, size, owner, deadline):
    """MuMu 12: máy có cổng ADB của `serial` theo MuMuManager; theo dõi tiến trình của chính máy đó (nhiều máy: info['pid']
    là tiến trình MuMu thấy đầu tiên). MuMuManager cho pid máy ảo và biết `owner` thì hai pid phải trùng. Không có
    MuMuManager / không thấy máy đó: chỉ khi đúng một tiến trình MuMu đang chạy và cổng theo quy ước (mumu_index)."""
    root, dll = mumu_sdk(info.get('folder') or '')
    if not dll:
        return None                 # MuMu cũ (trước 3.8.13) chưa có nemu_ipc
    manager, port = mumu_manager(info, root), serial_port(serial)
    found = None
    if manager and port is not None:
        out = run_console([manager, 'info', '--vmindex', 'all'], _left(deadline, CONSOLE_TIMEOUT))
        found = parse_mumu_info(out, port)
    index, pid, vm = found or (mumu_index(serial), 0, 0)
    if owner and vm and vm != owner:
        return None                 # chương trình khác giữ cổng ADB đó: máy ADB không phải máy MuMu này
    if pid <= 0 and len(info.get('pids') or []) == 1:
        pid = info.get('pid') or 0  # một tiến trình MuMu: tiến trình của chính máy đó
    if index is None or pid <= 0:
        return None
    return NemuIpc(dll, root, index, pid, size, _left(deadline))


class _Process:
    """Tiến trình của máy giả lập. Giữ handle mở từ lúc máy còn chạy: biết chắc nó còn chạy không, kể cả khi pid được dùng
    lại cho tiến trình khác."""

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
    """Một cách chụp nhanh của một máy. Mọi lệnh gọi vào DLL (nạp, tạo, chụp, giải phóng) chạy lần lượt trong một luồng riêng
    của nó; người gọi chờ kết quả có hạn. Quá hạn / máy đã đóng: cách chụp hỏng hẳn (mọi lần chụp sau báo lỗi ngay, close()
    không chờ luồng đang kẹt trong DLL)."""
    name = ''

    def __init__(self, pid, size, timeout):
        self.size = size                    # (rộng, cao) của máy lúc mở
        self._jobs = queue.Queue()          # việc cho luồng riêng; None = dừng
        self._state = threading.Lock()      # giữ thứ tự: không việc nào vào hàng sau lệnh dừng của close()
        self._busy = threading.Lock()       # mỗi lúc một lần chụp: thời hạn tính cho riêng lần đó
        self._closed = self._dead = False
        self._stopped = threading.Event()   # luồng riêng đã giải phóng xong và dừng
        self._proc = _Process(pid)          # không theo dõi được tiến trình của máy -> CaptureError, không mở
        try:
            threading.Thread(target=self._loop, name='emu_capture ' + self.name, daemon=True).start()
            self._call(self._open, timeout)
        except BaseException:
            self.close()
            raise

    def grab(self):
        """Ảnh màn hình máy: numpy uint8 (cao, rộng, 3) BGR, xuôi chiều, liền bộ nhớ, bản sao riêng của người gọi. Lỗi / quá
        GRAB_TIMEOUT giây -> CaptureError."""
        if self._closed or self._dead:
            raise CaptureError(f'{self.name}: closed')
        if not self._busy.acquire(timeout=GRAB_TIMEOUT):
            raise CaptureError(f'{self.name}: busy')
        try:
            return self._call(self._capture, GRAB_TIMEOUT)
        finally:
            self._busy.release()

    def close(self):
        """Giải phóng (trong luồng riêng, sau lệnh đang chạy) rồi dừng luồng riêng. Gọi nhiều lần được, không báo lỗi; chờ tối
        đa CLOSE_WAIT giây, luồng riêng đang kẹt trong DLL thì không chờ."""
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
        """func() trong luồng riêng, chờ tối đa `timeout` giây. Quá hạn -> cách chụp hỏng hẳn. Lỗi nào cũng thành
        CaptureError."""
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
        """Ngay trước mỗi lệnh gọi vào máy (trong luồng riêng). Máy đã đóng -> cách chụp hỏng hẳn."""
        if not self._proc.alive():
            self._dead = True
            raise CaptureError(f'{self.name}: emulator instance closed')

    def _release_quietly(self):
        """Giải phóng đối tượng của DLL nếu máy còn chạy (máy đã đóng: bỏ qua, gọi vào máy đã đóng có thể làm sập tool)."""
        try:
            if self._proc.alive():
                self._release()
        except Exception:
            pass


class LdOpenGL(_Capture):
    """LDPlayer 9 (từ 9.0.78) / LDPlayer 14: ldopengl64.dll. CreateScreenShotInstance(số thứ tự máy, pid của máy) trả về một
    đối tượng C++ (NULL = không dùng được); cap() của nó trả con trỏ tới ảnh rộng x cao x 3 byte BGR lộn ngược (dòng dưới
    cùng trước) trong vùng nhớ của DLL: chép ngay."""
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
        return cv2.flip(frame, 0)           # chép ngay, lật thành ảnh xuôi chiều

    def _release(self):
        if self._this is not None:
            LD_RELEASE(self._this)
            self._this = None


class NemuIpc(_Capture):
    """MuMu 12: external_renderer_ipc.dll. nemu_connect(thư mục cài MuMu, số thứ tự máy) -> số kết nối (> 0; 0 = không được);
    nemu_capture_display(kết nối, màn hình 0, cỡ vùng nhớ, &rộng, &cao, vùng nhớ) -> 0 nếu được: gọi với vùng nhớ rỗng để
    biết cỡ, rồi với vùng nhớ đúng rộng x cao x 4 byte (RGBA lộn ngược)."""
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
        if self._display_size() != self.size:      # đổi độ phân giải: vùng nhớ không còn đúng cỡ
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
