"""Epic Seven chạy trong giả lập Android (BlueStacks, MuMu, LDPlayer, Nox, MEmu), điều khiển qua ADB.
Cùng các hàm với cửa sổ game bản Steam (find / capture / click / wheel / drag...), nên bot dùng được cả hai.
- Chụp màn hình: `adb exec-out screencap` (ảnh thô, không mã hoá PNG nên nhanh hơn).
- Click / vuốt: lệnh `input` qua một phiên `adb shell` mở sẵn (không tốn thời gian mở tiến trình mới mỗi lần bấm).
- Dùng adb.exe đi kèm giả lập: trộn hai phiên bản adb khác nhau thì máy chủ adb của nhau bị tắt (lỗi hay gặp nhất)."""
import ctypes
import os
import queue
import re
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

NO_WINDOW = 0x08000000                  # CREATE_NO_WINDOW: adb.exe không bật cửa sổ console khi tool chạy từ exe
GAME_PACKAGE = 'epic7'                  # com.stove.epic7.google ... (tên gói có chữ epic7)

# (tên, tiến trình của giả lập, tên adb trong thư mục cài, địa chỉ ADB thường gặp)
# Địa chỉ theo bảng tự dò của MAA (docs.maa.plus, Connection); BlueStacks còn đọc thêm cổng trong bluestacks.conf
EMULATORS = (
    ('BlueStacks', ('HD-Player.exe',), ('HD-Adb.exe',),
     ['127.0.0.1:%d' % p for p in (5555, 5556, 5565, 5575, 5585, 5595, 5554)]),
    ('MuMu', ('MuMuPlayer.exe', 'MuMuNxDevice.exe'), ('adb.exe', '..\\shell\\adb.exe', '..\\nx_main\\adb.exe'),
     ['127.0.0.1:%d' % (16384 + 32 * i) for i in range(8)] + ['127.0.0.1:7555']),
    ('LDPlayer', ('dnplayer.exe',), ('adb.exe',),
     ['emulator-%d' % (5554 + 2 * i) for i in range(8)] + ['127.0.0.1:%d' % (5555 + 2 * i) for i in range(8)]),
    ('Nox', ('Nox.exe',), ('nox_adb.exe', 'adb.exe'), ['127.0.0.1:%d' % p for p in (62001, 62025, 62026, 59865)]),
    ('MEmu', ('MEmu.exe',), ('adb.exe',), ['127.0.0.1:%d' % (21503 + 10 * i) for i in range(8)]),
)
BLUESTACKS_CONF = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'BlueStacks_nxt', 'bluestacks.conf')


class AdbError(Exception):
    """Không nói chuyện được với giả lập qua ADB."""


def run_adb(adb, *args, timeout=10, binary=False):
    """Chạy adb.exe một lần, trả về stdout (bytes nếu binary). Lỗi / quá giờ -> AdbError."""
    try:
        res = subprocess.run([adb, *args], capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AdbError(str(e)) from None
    if res.returncode != 0:
        raise AdbError((res.stderr or res.stdout).decode('utf-8', 'replace').strip())
    return res.stdout if binary else res.stdout.decode('utf-8', 'replace')


def parse_screencap(data):
    """Ảnh thô của `screencap` -> ảnh BGR. Đầu ảnh: rộng, cao, định dạng (+ không gian màu từ Android 9) rồi tới
    rộng x cao x 4 byte RGBA."""
    if len(data) < 12:
        raise AdbError('screencap: no data')
    w, h = int.from_bytes(data[0:4], 'little'), int.from_bytes(data[4:8], 'little')
    size = w * h * 4
    head = len(data) - size
    if w <= 0 or h <= 0 or head not in (12, 16):
        raise AdbError(f'screencap: unexpected size {w}x{h}, {len(data)} bytes')
    rgba = np.frombuffer(data, dtype=np.uint8, count=size, offset=head).reshape(h, w, 4)
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)


def bluestacks_ports(conf=BLUESTACKS_CONF):
    """Cổng ADB đang dùng của các máy BlueStacks (bản Hyper-V đổi cổng mỗi lần mở)."""
    try:
        text = open(conf, encoding='utf-8', errors='replace').read()
    except OSError:
        return []
    return ['127.0.0.1:' + p for p in re.findall(r'^bst\.instance\.[^.]+\.status\.adb_port="(\d+)"', text, re.M)]


def bluestacks_adb_enabled(conf=BLUESTACKS_CONF):
    """False nếu BlueStacks đang tắt Android Debug Bridge (Settings > Advanced), None nếu không rõ."""
    try:
        text = open(conf, encoding='utf-8', errors='replace').read()
    except OSError:
        return None
    m = re.search(r'^bst\.enable_adb_access="(\d)"', text, re.M)
    return None if not m else m.group(1) == '1'


def enable_bluestacks_adb(conf=BLUESTACKS_CONF):
    """Bật Android Debug Bridge của BlueStacks giống công tắc trong Settings > Advanced: ghi bst.enable_adb_access="1"
    (bản cũ giữ ở <conf>.arkysuite.bak). BlueStacks chỉ đọc file này lúc mở (thử 06/12: sửa khi đang chạy không có
    tác dụng), nên chỉ gọi khi BlueStacks đã đóng hẳn. Không ghi được -> OSError."""
    with open(conf, 'rb') as f:
        data = f.read()
    new, n = re.subn(rb'^bst\.enable_adb_access="\d"', b'bst.enable_adb_access="1"', data, flags=re.M)
    if not n:
        nl = b'\r\n' if b'\r\n' in data else b'\n'
        new = data + (nl if data and not data.endswith(nl) else b'') + b'bst.enable_adb_access="1"' + nl
    if new == data:
        return
    with open(conf + '.arkysuite.bak', 'wb') as f:
        f.write(data)
    with open(conf, 'wb') as f:
        f.write(new)


def _process_path(pid):
    """Đường dẫn exe của tiến trình (được cả khi giả lập chạy bằng quyền admin), hoặc None."""
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_uint32(len(buf))
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else None
    finally:
        k32.CloseHandle(h)


def running_processes():
    """[(pid, tên exe, đường dẫn hoặc None)] của mọi tiến trình đang chạy."""
    import win32process
    out = []
    for pid in win32process.EnumProcesses():
        path = _process_path(pid)
        if path:
            out.append((pid, os.path.basename(path), path))
    return out


def detect_emulators(processes=None):
    """Giả lập đang chạy: [{'name', 'pid', 'adb', 'serials'}] theo thứ tự trong EMULATORS."""
    processes = running_processes() if processes is None else processes
    found = []
    for name, exes, adbs, serials in EMULATORS:
        for pid, exe, path in processes:
            if exe.lower() not in (e.lower() for e in exes):
                continue
            folder = os.path.dirname(path)
            adb = next((os.path.normpath(os.path.join(folder, a)) for a in adbs
                        if os.path.isfile(os.path.join(folder, a))), None)
            extra = bluestacks_ports() if name == 'BlueStacks' else []
            found.append({'name': name, 'pid': pid, 'adb': adb,
                          'serials': list(dict.fromkeys(extra + serials))})
            break
    return found


def port_open(serial, timeout=0.1):
    """True nếu có chương trình đang nghe ở địa chỉ host:cổng (thử mở kết nối TCP, đóng ngay). Cổng mở ở localhost trả lời
    trong ~2 ms; cổng đóng thì Windows chờ hết `timeout` (đo 06/12), nên thời hạn ngắn là đủ."""
    host, _, port = serial.rpartition(':')
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def list_devices(adb):
    """Thiết bị adb đang sẵn sàng: [serial]."""
    lines = run_adb(adb, 'devices').splitlines()[1:]
    return [ln.split('\t')[0] for ln in lines if ln.endswith('\tdevice')]


class AdbGame:
    """Game trong giả lập. Toạ độ của bot tính trên khung chuẩn base (bản Steam), đổi sang độ phân giải của máy."""

    def __init__(self, base=(966, 543), serial=None, adb=None):
        self.base = base
        self.wanted = serial                # địa chỉ người dùng tự nhập (trống: tự dò)
        self.serial, self.adb, self.emulator = None, adb, None
        self.size = (0, 0)                  # độ phân giải màn hình máy (ngang x dọc) ở lần chụp gần nhất
        self.devices = []                   # [(tên giả lập, serial)] dò được ở lần find() gần nhất
        self.count = 0
        self.hwnd = 0                       # cửa sổ của giả lập (để ghim / biết chuột thật có nằm trên game)
        self.problem = None                 # mã lỗi (i18n) khi find() không thấy: 'adb_off_bluestacks', 'adb_none'...
        self._shell = None
        self._out = queue.Queue()

    # ---------------------------------------------------------- tìm giả lập
    def find(self, emulators=None) -> bool:
        self.close()
        self.devices, self.problem = [], None
        emulators = detect_emulators() if emulators is None else emulators
        adb = self.adb or next((e['adb'] for e in emulators if e['adb']), None)
        if not adb:
            self.problem = 'adb_no_emulator' if not emulators else 'adb_not_found'
            self.count = 0
            return False
        self.adb = adb
        wanted = [self.wanted] if self.wanted else [s for e in emulators for s in e['serials']]
        try:
            ready = list_devices(adb)
        except AdbError:
            ready = []
        # emulator-5554 và 127.0.0.1:5555 là cùng một máy (cổng điều khiển và cổng adb): chỉ giữ một
        same = {'127.0.0.1:%d' % (int(s.split('-')[1]) + 1) for s in ready if re.fullmatch(r'emulator-\d+', s)}
        # emulator-5554 thì adb tự thấy, còn cổng TCP phải connect. Chỉ connect cổng chưa có máy và đang mở: adb connect tới
        # cổng đóng mất ~2 giây mỗi cổng (đo 06/12: 7 cổng của BlueStacks = 12-15 giây đứng hình). Thử các cổng cùng lúc:
        # trên Windows cổng đóng ở localhost cũng chờ hết thời hạn thử
        tcp = [s for s in wanted if ':' in s and s not in ready and s not in same]
        probe = [s for s in tcp if s != self.wanted]        # địa chỉ người dùng tự nhập thì connect luôn
        with ThreadPoolExecutor(max_workers=16) as pool:
            listening = dict(zip(probe, pool.map(port_open, probe)))
        todo = [s for s in tcp if s == self.wanted or listening.get(s)]
        for s in todo:
            try:
                run_adb(adb, 'connect', s, timeout=3)
            except AdbError:
                pass
        if todo:
            try:
                ready = list_devices(adb)
            except AdbError:
                ready = []
            same = {'127.0.0.1:%d' % (int(s.split('-')[1]) + 1) for s in ready if re.fullmatch(r'emulator-\d+', s)}
        ready = [s for s in ready if s not in same]
        names = {s: e['name'] for e in emulators for s in e['serials']}
        other = emulators[0]['name'] if len(emulators) == 1 else 'Android'   # vd. BlueStacks còn hiện emulator-5554
        self.devices = [(names.get(s, other), s) for s in ready if not self.wanted or s == self.wanted]
        self.count = len(self.devices)
        if not self.devices:
            if any(e['name'] == 'BlueStacks' for e in emulators) and bluestacks_adb_enabled() is False:
                self.problem = 'adb_off_bluestacks'
            else:
                self.problem = 'adb_no_device'
            return False
        self.emulator, self.serial = self.devices[0]
        try:
            self.shell('echo arky', timeout=5)
        except AdbError:        # BlueStacks tắt ADB: vẫn chụp được màn hình nhưng chặn lệnh bấm / vuốt (và cả echo)
            self.problem = 'adb_off_bluestacks' if self.emulator == 'BlueStacks' else 'adb_refused'
            self.emulator = self.serial = None
            self.devices, self.count = [], 0
            return False
        pid = next((e['pid'] for e in emulators if e['name'] == self.emulator), None)
        self.hwnd = self._main_window(pid) if pid else 0
        return True

    def select(self, serial):
        """Chọn một máy khác trong danh sách đã dò."""
        for name, s in self.devices:
            if s == serial:
                self.close()
                self.emulator, self.serial = name, s
                return True
        return False

    @staticmethod
    def _main_window(pid):
        import win32gui
        import win32process
        found = []

        def cb(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) \
                    and win32process.GetWindowThreadProcessId(h)[1] == pid:
                found.append(h)
        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            return 0
        return found[0] if found else 0

    def game_open(self):
        """True nếu Epic Seven đang ở trên cùng trong máy."""
        try:
            out = run_adb(self.adb, '-s', self.serial, 'shell', 'dumpsys', 'window', timeout=10)
        except AdbError:
            return False
        focus = [ln for ln in out.splitlines() if 'mCurrentFocus' in ln or 'mFocusedApp' in ln]
        return any(GAME_PACKAGE in ln for ln in focus)

    # ---------------------------------------------------------- cùng các hàm với cửa sổ game bản Steam
    def alive(self) -> bool:
        return bool(self.serial)

    def minimized(self) -> bool:
        return False                        # ADB vẫn chụp / bấm được khi cửa sổ giả lập bị thu nhỏ

    def offscreen(self) -> bool:
        return False

    def restore_no_focus(self):
        pass

    def needs_admin(self):
        return False

    def capture_raw(self):
        """Ảnh màn hình máy đúng độ phân giải thật, hoặc None."""
        if not self.serial:
            return None
        try:
            img = parse_screencap(run_adb(self.adb, '-s', self.serial, 'exec-out', 'screencap', binary=True))
        except AdbError:
            return None
        self.size = (img.shape[1], img.shape[0])
        return img

    def read_size(self):
        """Độ phân giải màn hình máy, chỉ đọc 12 byte đầu của screencap (rộng, cao, định dạng) rồi dừng: ~50 ms thay vì
        ~280 ms tải cả khung hình 1920 x 1080 (đo 06/12). Không đọc được -> None, giữ size cũ."""
        if not self.serial:
            return None
        try:
            proc = subprocess.Popen([self.adb, '-s', self.serial, 'exec-out', 'screencap'], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except OSError:
            return None
        timer = threading.Timer(5, proc.kill)       # máy treo: không chờ mãi
        timer.start()
        try:
            head = proc.stdout.read(12)
        finally:
            timer.cancel()
            proc.kill()
            proc.wait()
        w, h = int.from_bytes(head[0:4], 'little'), int.from_bytes(head[4:8], 'little')
        if len(head) < 12 or not w or not h:
            return None
        self.size = (w, h)
        return self.size

    def capture(self):
        """Ảnh BGR đã chuẩn hoá về khung base, hoặc None nếu không chụp được."""
        img = self.capture_raw()
        if img is None or img.max() < 10:
            return None
        w, h = self.size
        interp = cv2.INTER_AREA if w > self.base[0] else cv2.INTER_LINEAR
        return cv2.resize(img, self.base, interpolation=interp)

    def content_width(self):
        return self.size[0]

    def _to_device(self, bx, by):
        w, h = self.size
        if not w:
            self.capture_raw()
            w, h = self.size
        if not w:
            raise AdbError('no screen size')
        return int(round(bx * w / self.base[0])), int(round(by * h / self.base[1]))

    def click(self, bx, by, hold=0.0):
        x, y = self._to_device(bx, by)
        self.shell(f'input tap {x} {y}')

    def wheel(self, bx, by, notches: int):
        """notches > 0: cuộn lên (vuốt xuống), < 0: cuộn xuống. Trên điện thoại cuộn bằng vuốt."""
        step = 60 * max(1, min(abs(notches), 5))
        by1 = by + step if notches > 0 else by - step
        self.drag(bx, by, max(0, min(self.base[1] - 1, by1)))

    def drag(self, bx, by0, by1, steps=15):
        """Vuốt dọc chậm (600 ms) để danh sách không trôi quá đà."""
        x, y0 = self._to_device(bx, by0)
        _, y1 = self._to_device(bx, by1)
        self.shell(f'input swipe {x} {y0} {x} {y1} 600')

    def cursor_on_game(self):
        """Vị trí chuột thật nếu nó đang nằm trên cửa sổ giả lập, ngược lại None."""
        if not self.hwnd:
            return None
        import win32gui
        try:
            pos = win32gui.GetCursorPos()
            under = win32gui.WindowFromPoint(pos)
        except Exception:
            return None
        return pos if under and ctypes.windll.user32.GetAncestor(under, 2) == self.hwnd else None

    def is_topmost(self):
        import win32con
        import win32gui
        try:
            return bool(win32gui.GetWindowLong(self.hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)
        except Exception:
            return False

    def set_topmost(self, on):
        if not self.hwnd:
            return False
        import win32con
        import win32gui
        after = win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST
        try:
            win32gui.SetWindowPos(self.hwnd, after, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        except Exception:
            return False
        return True

    # ---------------------------------------------------------- phiên adb shell mở sẵn
    def shell(self, command, timeout=10):
        """Chạy một lệnh trong phiên adb shell mở sẵn và chờ nó xong."""
        for attempt in (1, 2):
            if self._shell is None or self._shell.poll() is not None:
                self._open_shell()
            mark = f'__done_{time.monotonic_ns()}__'
            try:
                self._shell.stdin.write(f'{command}; echo {mark}\n'.encode())
                self._shell.stdin.flush()
            except OSError:
                self.close()
                continue
            deadline = time.time() + timeout
            while time.time() < deadline:
                try:
                    line = self._out.get(timeout=max(0.01, deadline - time.time()))
                except queue.Empty:
                    break
                if line is None:            # phiên shell đã đóng
                    break
                if mark in line:
                    return
            self.close()
        raise AdbError(f'adb shell: {command}')

    def _open_shell(self):
        if not self.serial:
            raise AdbError('no device')
        try:
            self._shell = subprocess.Popen([self.adb, '-s', self.serial, 'shell'], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        except OSError as e:
            raise AdbError(str(e)) from None
        self._out = queue.Queue()
        out, proc = self._out, self._shell

        def read():
            for raw in iter(proc.stdout.readline, b''):
                out.put(raw.decode('utf-8', 'replace'))
            out.put(None)
        threading.Thread(target=read, daemon=True).start()

    def close(self):
        if self._shell is not None:
            try:
                self._shell.stdin.close()
            except OSError:
                pass
            try:
                self._shell.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._shell.kill()
            self._shell = None
