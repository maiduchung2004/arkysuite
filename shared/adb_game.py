"""Talks to the adb server (127.0.0.1:5037) over a socket: starting adb.exe costs 50-110 ms per command.
Use the emulator's bundled adb.exe: mixing two adb versions makes them kill each other's server."""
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

from base_frame import BASE_H, BASE_W, sharp_width

NO_WINDOW = subprocess.CREATE_NO_WINDOW
GAME_PACKAGE = 'epic7'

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
PORT_OWNERS = (
    ('BlueStacks', ('hd-player.exe',)),
    ('MuMu', ('mumuvmmheadless.exe', 'nemuheadless.exe', 'mumuplayer.exe', 'mumunxdevice.exe')),
    ('LDPlayer', ('ld9boxheadless.exe', 'ldboxheadless.exe', 'ldvboxheadless.exe', 'dnplayer.exe')),
    ('Nox', ('noxvmhandle.exe', 'nox.exe')),
    ('MEmu', ('memuheadless.exe', 'memu.exe')),
)
BLUESTACKS_CONF = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'BlueStacks_nxt', 'bluestacks.conf')
FIT_DIFF = 12
FIT_MARGIN = 6
PICK_TRIES = 5
FAST_FAILS = 3
TAP_HOLD = 0.05
SWIPE_MS = 600
LDPLAYER_SCROLL_MS = 250
FAST_TOUCH_SCROLL_MS = 250
FROZEN_SECS = 1.0
VERIFY_EVERY = 10.0
PICTURE_TRIES = 10
WINDOW_CAPTURE = ('MEmu',)
WINDOW_REPICKS = 3


def no_picture(img):
    """MEmu 9.5.9 returns pure white screencap frames (16/20 in a row on a still screen, also screencap -p)."""
    return img is not None and img.size > 0 and int(img[::4, ::4].min()) >= 250


def same_aspect(shape, ref):
    a, b = shape[1] / max(1, shape[0]), ref[1] / max(1, ref[0])
    return abs(a - b) <= 0.02 * b


def _server_port():
    try:
        return int(os.environ.get('ANDROID_ADB_SERVER_PORT') or 5037)
    except ValueError:
        return 5037


ADB_PORT = _server_port()


class AdbError(Exception):
    pass


class AdbServerDown(AdbError):
    """Nothing was sent yet: falling back to adb.exe is safe."""


class TouchNotSent(AdbError):
    """MaaTouch failed before anything of this tap / swipe was sent: falling back to `input` is safe.
    Later failures are plain AdbError: the tap may have reached the game, never resend it."""


def run_adb(adb, *args, timeout=10, binary=False):
    try:
        res = subprocess.run([adb, *args], capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AdbError(str(e)) from None
    if res.returncode != 0:
        raise AdbError((res.stderr or res.stdout).decode('utf-8', 'replace').strip())
    return res.stdout if binary else res.stdout.decode('utf-8', 'replace')


_REAL_RUN_ADB = run_adb
_IPHLPAPI = None


def _request(sock, text):
    data = text.encode('utf-8')
    sock.sendall(b'%04x' % len(data) + data)


def read_exactly(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise AdbError('adb: stream closed')
        buf += chunk
    return bytes(buf)


def _okay(sock):
    status = read_exactly(sock, 4)
    if status == b'OKAY':
        return
    if status == b'FAIL':
        try:
            reason = read_exactly(sock, int(read_exactly(sock, 4), 16)).decode('utf-8', 'replace')
        except (AdbError, OSError, ValueError):
            reason = ''
        raise AdbError(reason or 'adb server: FAIL')
    raise AdbError(f'adb server: unexpected reply {status!r}')


def adb_open(serial, service, timeout=10.0, before_send=None):
    """`before_send()` runs right before the service is requested; if it raises, nothing was started on the device."""
    try:
        sock = socket.create_connection(('127.0.0.1', ADB_PORT), timeout=1.0)
    except OSError as e:
        raise AdbServerDown(str(e)) from None
    try:
        sock.settimeout(timeout)
        _request(sock, 'host:transport:' + serial)
        _okay(sock)
        if before_send:
            before_send()
        _request(sock, service)
        _okay(sock)
    except OSError as e:
        sock.close()
        raise AdbError(str(e)) from None
    except BaseException:
        sock.close()
        raise
    return sock


def read_all(sock, limit=256 << 20):
    chunks, total = [], 0
    while True:
        chunk = sock.recv(1 << 20)
        if not chunk:
            return b''.join(chunks)
        chunks.append(chunk)
        total += len(chunk)
        if total > limit:
            raise AdbError('adb: output too large')


def adb_exec(serial, command, timeout=10.0, before_send=None):
    """A timeout raises AdbError, but the command may have run: do not resend it automatically."""
    sock = adb_open(serial, 'exec:' + command, timeout, before_send)
    try:
        return read_all(sock)
    except OSError as e:
        raise AdbError(str(e)) from None
    finally:
        sock.close()


def screencap_size(head):
    """Returns (width, height) from the first 8 bytes of a raw `screencap`."""
    return int.from_bytes(head[0:4], 'little'), int.from_bytes(head[4:8], 'little')


def parse_screencap(data):
    """Raw `screencap`: width, height, format (+ colour space since Android 9), then width x height x 4 bytes RGBA."""
    if len(data) < 12:
        raise AdbError('screencap: no data')
    w, h = screencap_size(data)
    size = w * h * 4
    head = len(data) - size
    if w <= 0 or h <= 0 or head not in (12, 16):
        raise AdbError(f'screencap: unexpected size {w}x{h}, {len(data)} bytes')
    rgba = np.frombuffer(data, dtype=np.uint8, count=size, offset=head).reshape(h, w, 4)
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)


def _read_conf(conf):
    try:
        with open(conf, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return None


def bluestacks_ports(conf=BLUESTACKS_CONF):
    """The Hyper-V BlueStacks build changes its ADB port on every start."""
    text = _read_conf(conf)
    if text is None:
        return []
    return ['127.0.0.1:' + p for p in re.findall(r'^bst\.instance\.[^.]+\.status\.adb_port="(\d+)"', text, re.M)]


def bluestacks_adb_enabled(conf=BLUESTACKS_CONF):
    """False if Android Debug Bridge is off in BlueStacks, None if unknown."""
    text = _read_conf(conf)
    if text is None:
        return None
    m = re.search(r'^bst\.enable_adb_access="(\d)"', text, re.M)
    return None if not m else m.group(1) == '1'


def enable_bluestacks_adb(conf=BLUESTACKS_CONF):
    """BlueStacks reads bluestacks.conf only at startup, so call this only when it is fully closed.
    The old file is kept as <conf>.arkysuite.bak. OSError if it cannot be written."""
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
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_uint32(len(buf))
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else None
    finally:
        k32.CloseHandle(h)


def running_processes():
    """Returns [(pid, exe name, path or None)]."""
    import win32process
    out = []
    for pid in win32process.EnumProcesses():
        path = _process_path(pid)
        if path:
            out.append((pid, os.path.basename(path), path))
    return out


def detect_emulators(processes=None):
    """Running emulators in EMULATORS order: [{'name', 'pid', 'pids' (one per open instance), 'adb',
    'folder' (of the emulator exe), 'serials'}]."""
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
            pids = [p for p, e, _ in processes if e.lower() == exe.lower()]
            found.append({'name': name, 'pid': pid, 'pids': pids, 'adb': adb, 'folder': folder,
                          'serials': list(dict.fromkeys(extra + serials))})
            break
    return found


def port_open(serial, timeout=0.1):
    """A closed port makes Windows wait the whole `timeout` (an open localhost port answers in ~2 ms): keep it short."""
    host, _, port = serial.rpartition(':')
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def adb_address(serial):
    """Returns (IPv4, port) or None. 'emulator-N' is port N+1: 'emulator-5554' -> ('127.0.0.1', 5555)."""
    m = re.fullmatch(r'emulator-(\d{1,5})', serial or '')
    if m:
        return '127.0.0.1', int(m.group(1)) + 1
    m = re.fullmatch(r'(localhost|127\.\d{1,3}\.\d{1,3}\.\d{1,3}):(\d{1,5})', serial or '')
    if m:
        return ('127.0.0.1' if m.group(1) == 'localhost' else m.group(1)), int(m.group(2))
    return None


def twins(ready):
    """emulator-5554 and 127.0.0.1:5555 are the same device (console port and adb port)."""
    return {'127.0.0.1:%d' % (int(s.split('-')[1]) + 1) for s in ready if re.fullmatch(r'emulator-\d+', s)}


def port_owner(serial, table):
    """Windows routes to the most specific listener: an exact address beats 0.0.0.0 on the same port
    (BlueStacks on 127.0.0.1:5555 and LDPlayer on 0.0.0.0:5555: emulator-5554 is BlueStacks)."""
    address = adb_address(serial)
    if address is None:
        return None
    return table.get(address) or table.get(('0.0.0.0', address[1]))


def listening_pids():
    """Returns {(address, port): pid} of listening IPv4 TCP ports (no admin needed), {} if unreadable."""
    global _IPHLPAPI
    try:
        if _IPHLPAPI is None:
            _IPHLPAPI = ctypes.WinDLL('iphlpapi')
        get_table = _IPHLPAPI.GetExtendedTcpTable
        size = ctypes.c_ulong(0)
        for _ in range(5):
            buf = ctypes.create_string_buffer(max(size.value, 4))
            ret = get_table(buf, ctypes.byref(size), False, 2, 3, 0)
            if ret == 0:
                break
            if ret != 122:
                return {}
        else:
            return {}
        count = ctypes.c_ulong.from_buffer(buf).value
        rows = (ctypes.c_ulong * (6 * count)).from_buffer(buf, 4)
    except (OSError, AttributeError, ValueError):
        return {}
    found = {}
    for i in range(count):
        addr, port, pid = rows[6 * i + 1], rows[6 * i + 2], rows[6 * i + 5]
        found.setdefault((socket.inet_ntoa(addr.to_bytes(4, 'little')), socket.ntohs(port & 0xFFFF)), pid)
    return found


_REAL_LISTENING_PIDS = listening_pids


def list_devices(adb):
    lines = run_adb(adb, 'devices').splitlines()[1:]
    return [ln.split('\t')[0] for ln in lines if ln.endswith('\tdevice')]


class AdbGame:
    via_adb = True

    def __init__(self, base=(BASE_W, BASE_H), serial=None, adb=None):
        self.base = base
        self.wanted = serial
        self.serial, self.adb, self.emulator = None, adb, None
        self.size = (0, 0)
        self.devices = []
        self.owners = {}
        self.owner = None
        self.emulators = []
        self.info = {}
        self.count = 0
        self.hwnd = 0
        self.last_raw = None
        self.last_capture_ms = 0.0
        self.problem = None
        self.transport = None
        self.on_fallback = None
        self.last_fallback_reason = ''
        self.generation = 0
        self._shell = None
        self._out = queue.Queue()
        self._reset_methods()

    def _reset_methods(self):
        self.picked = False
        self.pick_tries = 0
        self.repicks = 0
        self.grabber = None
        self.fit = (None, False)
        self.fast_fails = 0
        self.checked_at = 0.0
        self.stale = 0
        self.last_key, self.same_since = None, None
        self.touch = None
        self.touch_tried = False
        self.methods = {}
        self.frame_width = 0
        self._checked_owner = (None, None, 0.0)
        self._fast_checked = False

    def find(self, emulators=None, require_known_owner=False) -> bool:
        """With `require_known_owner` (a verified port owner is required), connect only to the listed emulator kinds."""
        prev = self.serial
        self.close()
        self._reset_methods()
        self.devices, self.problem = [], None
        emulators = detect_emulators() if emulators is None else emulators
        allowed = {e['name'] for e in emulators}
        table = listening_pids()
        clients = [e['adb'] for e in emulators if e['adb']]
        server_pid = table.get(('127.0.0.1', ADB_PORT)) or table.get(('0.0.0.0', ADB_PORT))
        server_path = _process_path(server_pid) if server_pid else None
        server_client = next((path for path in clients if server_path and
                              os.path.normcase(path) == os.path.normcase(server_path)), None)
        adb = self.adb or server_client or next(iter(clients), None)
        if not adb:
            self.problem = 'adb_no_emulator' if not emulators else 'adb_not_found'
            self.count = 0
            return False
        self.adb = adb
        emulator_of = {}

        def owner_name(pid):
            if pid not in emulator_of:
                path = _process_path(pid) if pid else None
                exe = os.path.basename(path).lower() if path else None
                emulator_of[pid] = next((n for n, exes in PORT_OWNERS if exe in exes), None)
            return emulator_of[pid]
        wanted = [self.wanted] if self.wanted else [s for e in emulators for s in e['serials']]
        if not self.wanted:
            for s in list(wanted):
                address = adb_address(s)
                if address and address[0] == '127.0.0.1':
                    near, wide = table.get(address), table.get(('0.0.0.0', address[1]))
                    if near and wide and near != wide and owner_name(wide):
                        wanted.append('127.0.0.2:%d' % address[1])
            wanted = list(dict.fromkeys(wanted))
        try:
            ready = list_devices(adb)
        except AdbError:
            ready = []
        same = twins(ready)
        tcp = [s for s in wanted if ':' in s and s not in ready and s not in same]
        probe = [s for s in tcp if not require_known_owner and s != self.wanted and not (table and adb_address(s))]
        listening = set()
        if probe:
            with ThreadPoolExecutor(max_workers=16) as pool:
                listening = {s for s, opened in zip(probe, pool.map(port_open, probe)) if opened}
        if require_known_owner:
            todo = [s for s in tcp if owner_name(port_owner(s, table)) in allowed]
        else:
            todo = [s for s in tcp if s == self.wanted or s in listening or port_owner(s, table)]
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
            same = twins(ready)
        ready = [s for s in ready if s not in same]
        owners = {s: port_owner(s, table) for s in ready}
        if require_known_owner:
            ready = [s for s in ready if owner_name(owners[s]) in allowed]
        rank = {s: i for i, s in enumerate(wanted)}
        first = {}
        for s in sorted(ready, key=lambda s: rank.get(s, len(rank))):
            if owners[s]:
                first.setdefault(owners[s], s)
        ready = [s for s in ready if not owners[s] or first[owners[s]] == s]
        names = {s: e['name'] for e in emulators for s in e['serials']}
        other = emulators[0]['name'] if len(emulators) == 1 else 'Android'
        self.devices = [(owner_name(owners[s]) or names.get(s, other), s) for s in ready
                        if not self.wanted or s == self.wanted]
        if len(self.devices) > 1:
            self.devices.sort(key=lambda d: not self.game_open(d[1]))
        self.owners = owners
        self.count = len(self.devices)
        if not self.devices:
            if any(e['name'] == 'BlueStacks' for e in emulators) and bluestacks_adb_enabled() is False:
                self.problem = 'adb_off_bluestacks'
            else:
                self.problem = 'adb_no_device'
            return False
        self.emulator, self.serial = next((d for d in self.devices if d[1] == prev), self.devices[0])
        self.owner = self.owners.get(self.serial)
        self.emulators = emulators
        self.info = next((e for e in emulators if e['name'] == self.emulator), {})
        try:
            if self.transport != 'exe' and 'shell' not in self.__dict__:
                try:
                    adb_exec(self.serial, 'echo arky', timeout=5)
                    self.transport = 'socket'
                except AdbServerDown:
                    self.transport = 'exe'
                    self.shell('echo arky', timeout=5)
                except AdbError:
                    self.shell('echo arky', timeout=5)
            else:
                self.shell('echo arky', timeout=5)
        except AdbError:
            self.problem = 'adb_off_bluestacks' if self.emulator == 'BlueStacks' else 'adb_refused'
            self.emulator = self.serial = None
            self.devices, self.count = [], 0
            return False
        self.hwnd = self._device_window()
        return True

    def select(self, serial):
        for name, s in self.devices:
            if s == serial:
                self.close()
                self._reset_methods()
                self.emulator, self.serial = name, s
                self.owner = self.owners.get(s)
                self.info = next((e for e in self.emulators if e['name'] == name), {})
                self.hwnd = self._device_window()
                return True
        return False

    def _device_window(self):
        """0 when the selected instance's window is unknown: never take another instance's window."""
        hwnd = self._main_window(self.owner) if self.owner else 0
        if hwnd:
            return hwnd
        pid = self.info.get('pid')
        if len(self.info.get('pids') or []) > 1:
            try:
                import emu_capture
                pid = emu_capture.player_pid(self.info, self.serial, self.owner)
            except Exception:
                pid = None
        return self._main_window(pid) if pid else 0

    def _check_device(self):
        """Raise AdbError if another program now owns the device's ADB port: the serial (e.g. emulator-5554) may point
        to another emulator, so taps / captures would hit the wrong device. Unknown owner (then or now): do not block."""
        if not self.owner:
            return
        now_t = time.monotonic()
        if (listening_pids is _REAL_LISTENING_PIDS
                and self._checked_owner[:2] == (self.serial, self.owner)
                and now_t - self._checked_owner[2] < 0.5):
            return
        now = port_owner(self.serial, listening_pids())
        if now and now != self.owner:
            raise AdbError('the ADB port of this device now belongs to another program (emulator closed or restarted?)')
        self._checked_owner = (self.serial, self.owner, now_t)

    @staticmethod
    def _main_window(pid):
        """MEmu opens several windows all titled 'MEmu': take the largest visible titled one (minimized: its restored
        size), not a dialog or ad on top of it. 0 if none."""
        import win32gui
        import win32process
        found = []

        def cb(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) \
                    and win32process.GetWindowThreadProcessId(h)[1] == pid:
                rect = win32gui.GetWindowPlacement(h)[4] if win32gui.IsIconic(h) else win32gui.GetWindowRect(h)
                found.append(((rect[2] - rect[0]) * (rect[3] - rect[1]), h))
        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            return 0
        return max(found, key=lambda f: f[0])[1] if found else 0

    def game_open(self, serial=None):
        target = serial or self.serial
        out = None
        if self.transport != 'exe' and run_adb is _REAL_RUN_ADB:
            try:
                out = adb_exec(target, 'dumpsys window', timeout=10).decode('utf-8', 'replace')
                self.transport = 'socket'
            except AdbServerDown:
                self.transport = 'exe'
            except AdbError:
                pass
        if out is None:
            try:
                out = run_adb(self.adb, '-s', target, 'shell', 'dumpsys', 'window', timeout=10)
            except AdbError:
                return False
        focus = [ln for ln in out.splitlines() if 'mCurrentFocus' in ln or 'mFocusedApp' in ln]
        return any(GAME_PACKAGE in ln for ln in focus)

    def alive(self) -> bool:
        return bool(self.serial)

    def minimized(self) -> bool:
        """True only when capture needs the emulator window and it is minimized; other capture methods still work then."""
        return self._needs_window() and self._iconic()

    def offscreen(self) -> bool:
        return False

    def restore_no_focus(self):
        import steam_window
        steam_window.restore_no_focus(self.hwnd)

    def _needs_window(self):
        if self.grabber is not None:
            return bool(getattr(self.grabber, 'needs_window', False))
        return not self.picked and self.info.get('name') in WINDOW_CAPTURE and bool(self.hwnd)

    def needs_admin(self):
        return False

    def capture_raw(self):
        """None for a pure white screencap (MEmu). Size: device resolution, or for window capture the size of the
        render surface (same aspect)."""
        if not self.serial:
            return None
        if not self.picked:
            return self.pick_capture()
        black = False
        if self.grabber and self._iconic():
            self.checked_at = 0.0
            if getattr(self.grabber, 'needs_window', False):
                return None
        elif self.grabber:
            img, black = self._fast_grab()
            if img is not None:
                if (not getattr(self.grabber, 'exact', True)
                        and not getattr(self.grabber, 'needs_window', False)
                        and sharp_width(img.shape[1], img.shape[0]) < self.base[0]):
                    img = None
                    self._close_quietly(self.grabber)
                    self.grabber = None
                    self.picked = False
                else:
                    res = self._fresh(img)
                    self._fast_checked = res is img
                    return res
        try:
            img = self._screencap()
        except AdbError:
            return None
        if no_picture(img):
            return None
        if black and self.grabber and img.max() >= 10:
            again, still_black = self._fast_grab()
            if again is None and still_black:
                self._fast_failed(reason='black')
        elif (self.grabber and not getattr(self.grabber, 'needs_window', False)
              and getattr(self.grabber, 'size', self.size) != self.size):
            self._close_quietly(self.grabber)
            self.grabber = None
            self.picked = False
        return img

    def capture_native(self):
        """Capture directly via ADB screencap at native Android resolution (ignores PC window render size)."""
        if not self.serial:
            return None
        try:
            img = self._screencap()
        except AdbError:
            return None
        return None if no_picture(img) else img

    def _iconic(self):
        if not self.hwnd:
            return False
        try:
            return bool(ctypes.windll.user32.IsIconic(self.hwnd))
        except Exception:
            return False

    def _fresh(self, img):
        """A fast method can freeze (emulator stops drawing for it): check it against a new screencap after FROZEN_SECS
        of identical frames or every VERIFY_EVERY s. A frozen one is dropped at once, other mismatches after
        FAST_FAILS in a row. A scene that changes between the two fast pictures taken around the screencap proves
        nothing and does not count. Returns the image to use."""
        now = time.monotonic()
        key = self._key(img)
        if key != self.last_key:
            self.last_key, self.same_since = key, now
        was_still = now - self.same_since >= FROZEN_SECS
        if not was_still and now - self.checked_at < VERIFY_EVERY:
            return img
        self.checked_at = now
        try:
            shot = self._screencap()
        except AdbError:
            return img
        if no_picture(shot):
            self.same_since = now
            return img
        if self._same_picture(img, shot):
            self.same_since, self.stale = time.monotonic(), 0
            return shot
        again, _ = self._fast_grab()
        if again is None:
            return shot
        if self._same_picture(again, shot):
            self.last_key, self.same_since, self.stale = self._key(again), time.monotonic(), 0
            return again
        if not self._same_picture(img, again):
            return shot
        frozen = was_still and self._key(again) == key
        self.stale = FAST_FAILS if frozen else self.stale + 1
        if self.stale >= FAST_FAILS:
            self.fast_fails = FAST_FAILS - 1
            self._fast_failed(repick=False, reason='frozen' if frozen else 'mismatch')
        return shot

    @staticmethod
    def _key(img):
        return img[::32, ::32].tobytes()

    @staticmethod
    def _eighth(img, ref):
        return cv2.resize(img, (max(1, ref.shape[1] // 8), max(1, ref.shape[0] // 8)), interpolation=cv2.INTER_AREA)

    @staticmethod
    def _same_picture(img, ref):
        if img.ndim != 3 or not same_aspect(img.shape, ref.shape):
            return False
        a, b = AdbGame._eighth(ref, ref).astype(np.int16), AdbGame._eighth(img, ref).astype(np.int16)
        return float(np.abs(a - b).mean()) <= FIT_DIFF

    def _screencap(self):
        self._check_device()
        if self.transport != 'exe':
            try:
                img = parse_screencap(adb_exec(self.serial, 'screencap'))
                self.transport = 'socket'
                self.size = (img.shape[1], img.shape[0])
                return img
            except AdbServerDown:
                self.transport = 'exe'
        img = parse_screencap(run_adb(self.adb, '-s', self.serial, 'exec-out', 'screencap', binary=True))
        self.size = (img.shape[1], img.shape[0])
        return img

    def pick_capture(self):
        """A nearly single-colour (loading) screen cannot be compared: retry on later captures, up to PICK_TRIES.
        Window-capture emulators (MEmu): while minimized capture nothing and do not count a try; if screencap stays
        white, use window capture unverified (_fresh checks it later)."""
        if self._needs_window() and self._iconic():
            return None
        t0 = time.perf_counter()
        generation = self.generation
        try:
            ref = self._screencap()
        except AdbError:
            return None
        shown = None if no_picture(ref) else ref
        if generation != self.generation:
            return shown
        shot_ms = (time.perf_counter() - t0) * 1000
        self.pick_tries += 1
        last = self.pick_tries >= PICK_TRIES
        if shown is None:
            ref = self._picture_shot(PICTURE_TRIES - 1)
        if ref is not None:
            small = self._eighth(ref, ref)
            if small.std() < 8 and not last:
                return ref
        self.picked = True
        best, best_ms, fit, frame = None, shot_ms, (None, False), None
        try:
            import emu_capture
            candidates = emu_capture.open_all(self.info, self.serial, self.size, owner=self.owner, hwnd=self.hwnd)
        except Exception:
            candidates = []
        for cand in candidates:
            window = bool(getattr(cand, 'needs_window', False))
            try:
                if ref is not None:
                    got = self._fit(cand.grab(), ref, getattr(cand, 'exact', True))
                else:
                    got = (None, False) if window and cand.grab() is not None else None
                if got is not None:
                    times = []
                    for _ in range(3):
                        t1 = time.perf_counter()
                        img = cand.grab()
                        times.append((time.perf_counter() - t1) * 1000)
                    ms = sorted(times)[1]
                    sharp = window or getattr(cand, 'exact', True) or sharp_width(img.shape[1], img.shape[0]) >= self.base[0]
                    if sharp and (ms < best_ms or window):
                        best, best_ms, fit, frame = cand, ms, got, img
                        continue
            except Exception:
                pass
            self._close_quietly(cand)
        for cand in candidates:
            if cand is not best:
                self._close_quietly(cand)
        if generation != self.generation:
            if best is not None:
                self._close_quietly(best)
            return ref
        if best is None and self.info.get('name') in WINDOW_CAPTURE and self.hwnd and not last:
            self.picked = False
            return ref
        self.grabber, self.fit, self.fast_fails = best, fit, 0
        self.checked_at = time.monotonic()
        old = self.methods.get('capture')
        self.methods.update(capture=best.name if best else 'screencap', capture_ms=round(best_ms),
                            screencap_ms=round(shot_ms))
        if best is None and self.repicks and old not in (None, 'screencap') and self.on_fallback:
            if not self.last_fallback_reason:
                self.last_fallback_reason = 'repick failed'
            self.on_fallback(old, 'screencap')
        if ref is None and best is not None:
            return self._fitted(frame)
        return ref

    def _picture_shot(self, tries):
        for _ in range(tries):
            try:
                img = self._screencap()
            except AdbError:
                return None
            if not no_picture(img):
                return img
        return None

    def _fitted(self, img):
        flip, swap = self.fit
        if flip is not None:
            img = cv2.flip(img, flip)
        if swap:
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        return img

    @staticmethod
    def _fit(img, ref, exact=True):
        """Returns (cv2.flip code or None, swap R/B), or None if no match or the orientation is unsure (near-symmetric).
        `exact`=False (window capture): same aspect is enough. Compared at 1/8 size because the screen may change
        slightly between the two captures (shop background light streaks)."""
        if img is None or img.ndim != 3 or (img.shape != ref.shape if exact else not same_aspect(img.shape, ref.shape)):
            return None
        a, b = AdbGame._eighth(ref, ref).astype(np.int16), AdbGame._eighth(img, ref)
        scores = {}
        for flip in (None, 0, 1, -1):
            f = b if flip is None else cv2.flip(b, flip)
            for swap in (False, True):
                g = f[..., ::-1] if swap else f
                scores[flip, swap] = float(np.abs(g.astype(np.int16) - a).mean())
        flip, swap = min(scores, key=scores.get)
        best = scores[flip, swap]
        other = min(v for (fl, _), v in scores.items() if fl != flip)
        if best > FIT_DIFF or other - best < FIT_MARGIN:
            return None
        if swap and scores[flip, False] - best < 2:
            swap = False
        return flip, swap

    def _fast_grab(self):
        """Returns (image, False); (None, True) for a black frame (capture_raw checks by screencap if it really is);
        (None, False) on error / wrong size (already counted as one failure)."""
        err = None
        try:
            img = self.grabber.grab()
        except Exception as e:
            img, err = None, e
        want = (self.size[1], self.size[0])
        if img is None or img.ndim != 3 or (img.shape[:2] != want if getattr(self.grabber, 'exact', True)
                                             else not same_aspect(img.shape, want)):
            self._fast_failed(reason=f'error: {err}' if err is not None else 'bad size')
            return None, False
        img = self._fitted(img)
        if img.max() < 10:
            return None, True
        self.fast_fails = self.repicks = 0
        return img, False

    def _fast_failed(self, repick=True, reason=''):
        """A window capture failing by error / black frame is picked again (MEmu screencap is usually white, no
        fallback), up to WINDOW_REPICKS times without any frame, then screencap. `repick`=False (frozen / wrong
        screen): drop it for good."""
        if reason:
            self.last_fallback_reason = reason
        self.fast_fails += 1
        grabber, generation = self.grabber, self.generation
        if self.fast_fails < FAST_FAILS or grabber is None:
            return
        name = grabber.name
        self._close_quietly(grabber)
        self.grabber, self.fast_fails = None, 0
        repickable = getattr(grabber, 'repickable', getattr(grabber, 'needs_window', False))
        if repick and repickable and self.repicks < WINDOW_REPICKS and generation == self.generation:
            self.repicks += 1
            self.picked, self.pick_tries = False, 0
            self.stale, self.last_key, self.same_since = 0, None, None
            return
        if not self.last_fallback_reason:
            self.last_fallback_reason = 'failed'
        self.methods['capture'] = 'screencap'
        self.methods['capture_ms'] = self.methods.get('screencap_ms')
        if self.on_fallback:
            self.on_fallback(name, 'screencap')

    @staticmethod
    def _close_quietly(thing):
        try:
            thing.close()
        except Exception:
            pass

    def prepare(self):
        """Runs in the bot thread. Returns {'capture', 'capture_ms', 'screencap_ms', 'touch'}, or None if not picked yet."""
        for _ in range(PICK_TRIES):
            if self.picked or self.minimized():
                break
            if self.capture_raw() is None:
                break
            if not self.picked:
                time.sleep(0.3)
        self._start_touch()
        if not self.picked:
            return None
        return dict(self.methods)

    def _start_touch(self):
        if self.touch_tried or not self.serial:
            return
        self.touch_tried = True
        self.methods['touch'] = 'input'
        if self.transport != 'socket' or not self.size[0]:
            return
        generation = self.generation
        try:
            from maatouch import MaaTouch
            touch = MaaTouch.start(self.serial, self.adb, self.size)
        except Exception:
            return
        if generation != self.generation:
            self._close_quietly(touch)
            return
        self.touch = touch
        self.methods['touch'] = 'MaaTouch'

    def _drop_touch(self, reason='touch error'):
        if self.touch is not None:
            self._close_quietly(self.touch)
            self.touch = None
            self.methods['touch'] = 'input'
            self.last_fallback_reason = reason
            if self.on_fallback:
                self.on_fallback('MaaTouch', 'input')

    def _input(self, args, timeout=10, before_send=None):
        """Via the adb server, the stream closing means the command ran. An error after sending is raised, never resent."""
        self._check_device()
        if self.transport != 'exe':
            try:
                adb_exec(self.serial, 'input ' + args, timeout, before_send)
                return
            except AdbServerDown:
                self.transport = 'exe'
        self.shell('input ' + args, before_send=before_send)

    def read_size(self):
        """Reads only the first 12 bytes of screencap (~50 ms vs ~280 ms for a full 1920x1080 frame).
        Returns None on failure: keep the old size."""
        if not self.serial:
            return None
        if self.transport != 'exe':
            try:
                sock = adb_open(self.serial, 'exec:screencap', timeout=5)
                try:
                    head = read_exactly(sock, 12)
                finally:
                    sock.close()
                self.transport = 'socket'
            except AdbServerDown:
                self.transport = 'exe'
            except (AdbError, OSError):
                return None
            else:
                w, h = screencap_size(head)
                if not w or not h:
                    return None
                self.size = (w, h)
                return self.size
        try:
            proc = subprocess.Popen([self.adb, '-s', self.serial, 'exec-out', 'screencap'], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except OSError:
            return None
        timer = threading.Timer(5, proc.kill)
        timer.start()
        try:
            head = proc.stdout.read(12)
        finally:
            timer.cancel()
            proc.kill()
            proc.wait()
        w, h = screencap_size(head)
        if len(head) < 12 or not w or not h:
            return None
        self.size = (w, h)
        return self.size

    def capture(self):
        t0 = time.perf_counter()
        self._fast_checked = False
        img = self.capture_raw()
        checked = self._fast_checked
        self._fast_checked = False
        if img is None or (not checked and img.max() < 10):
            return None
        self.last_raw = img
        self.frame_width = sharp_width(img.shape[1], img.shape[0])
        out = self._scale(img)
        self.last_capture_ms = (time.perf_counter() - t0) * 1000.0
        return out

    def _scale(self, img):
        interp = cv2.INTER_AREA if img.shape[1] > self.base[0] else cv2.INTER_LINEAR
        return cv2.resize(img, self.base, interpolation=interp)

    def content_width(self):
        """sharp_width of the picture. With window capture, of the window's render surface even if the last frame was a
        (wider) screencap, so a too-small window is reported consistently, as on Steam."""
        if self._needs_window():
            width = sharp_width(*(getattr(self.grabber, 'native', None) or (0, 0))) or self._window_width()
            if width:
                return width
        return self.frame_width or sharp_width(*self.size)

    def _window_width(self):
        try:
            import emu_capture
            child = emu_capture.render_window(self.hwnd, self.size)
            if not child:
                return 0
            w, h = emu_capture.client_size(child)
            rect = emu_capture.content_rect(w, h, self.size)
            return sharp_width(*rect[2:4]) if rect else 0
        except Exception:
            return 0

    def _to_device(self, bx, by):
        w, h = self.size
        if not w:
            self.capture_raw()
            w, h = self.size
        if not w:
            raise AdbError('no screen size')
        return int(round(bx * w / self.base[0])), int(round(by * h / self.base[1]))

    def click(self, bx, by, hold=0.0, before_down=None):
        """Once anything was sent, never tap again (it may have reached the game): the bot rechecks the screen first,
        and the refresh Confirm is tapped only once. `before_down()` runs right before the touch goes out, after a lost
        connection was replaced (about 1 s); if it raises, nothing was sent. It runs again if adb shell has to be reopened."""
        x, y = self._to_device(bx, by)
        self._start_touch()
        if self.touch is not None:
            refused = None

            def last_check():
                nonlocal refused
                try:
                    before_down()
                except Exception as e:
                    refused = e
                    raise
            try:
                self.touch.tap(x, y, hold or TAP_HOLD, before_down and last_check)
                return
            except TouchNotSent as e:
                self._drop_touch(reason=f'TouchNotSent: {e}')
            except Exception as e:
                if e is refused:
                    raise
                self._drop_touch(reason=f'{type(e).__name__}: {e}')
                return
        self._input(f'tap {x} {y}', before_send=before_down)

    def press(self, bx, by, secs, done, before_down=None):
        """Finger down for `secs` or until `done()` (plain adb: always `secs`). Once anything was sent, never again."""
        x, y = self._to_device(bx, by)
        self._start_touch()
        if self.touch is not None:
            try:
                self.touch.press(x, y, secs, done, before_down)
                return
            except TouchNotSent as e:
                self._drop_touch(reason=f'TouchNotSent: {e}')
            except AdbError as e:
                self._drop_touch(reason=f'{type(e).__name__}: {e}')
                return
        self._input(f'swipe {x} {y} {x} {y} {round(secs * 1000)}', before_send=before_down)

    def wheel(self, bx, by, notches: int):
        """notches > 0: scroll up (swipe down), < 0: scroll down."""
        step = 60 * max(1, min(abs(notches), 5))
        by1 = by + step if notches > 0 else by - step
        full_scroll = abs(notches) >= 5
        duration_ms = LDPLAYER_SCROLL_MS if self.emulator == 'LDPlayer' and full_scroll else SWIPE_MS
        touch_ms = FAST_TOUCH_SCROLL_MS if self.emulator in ('MuMu', 'BlueStacks', 'MEmu') and full_scroll else duration_ms
        self.drag(bx, by, max(0, min(self.base[1] - 1, by1)), duration_ms=duration_ms, touch_ms=touch_ms)

    def drag(self, bx, by0, by1, steps=15, *, duration_ms=SWIPE_MS, touch_ms=None):
        x, y0 = self._to_device(bx, by0)
        _, y1 = self._to_device(bx, by1)
        self._start_touch()
        if self.touch is not None:
            try:
                self.touch.swipe(x, y0, x, y1, duration_ms if touch_ms is None else touch_ms)
                return
            except Exception as e:
                self._drop_touch(reason=f'{type(e).__name__}: {e}')
        self._input(f'swipe {x} {y0} {x} {y1} {duration_ms}')

    def cursor_on_game(self):
        import steam_window
        return steam_window.cursor_on_window(self.hwnd)

    def is_topmost(self):
        import steam_window
        return steam_window.is_topmost(self.hwnd)

    def set_topmost(self, on):
        import steam_window
        return steam_window.set_topmost(self.hwnd, on, check=False)

    def shell(self, command, timeout=10, before_send=None):
        """Resend only if nothing was sent (session closed). Sent but not confirmed done: raise, it may have run, and
        a refresh Confirm tapped twice is two refreshes."""
        for attempt in (1, 2):
            if self._shell is None or self._shell.poll() is not None:
                self._open_shell()
            mark = f'__done_{time.monotonic_ns()}__'
            if before_send:
                before_send()
            try:
                self._shell.stdin.write(f'{command}; echo {mark}\n'.encode())
                self._shell.stdin.flush()
            except OSError:
                self._close_shell()
                continue
            deadline = time.time() + timeout
            while time.time() < deadline:
                try:
                    line = self._out.get(timeout=max(0.01, deadline - time.time()))
                except queue.Empty:
                    break
                if line is None:
                    break
                if mark in line:
                    return
            self._close_shell()
            break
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
        """Afterwards only screencap and `input` are used and nothing reopens, so a thread still using this object
        opens nothing that nobody would close. find() / select() allow a new pick."""
        self.generation += 1
        touch, grabber = self.touch, self.grabber
        self.touch = self.grabber = None
        self.picked = self.touch_tried = True
        self.methods = {}
        if touch is not None:
            self._close_quietly(touch)
        if grabber is not None:
            self._close_quietly(grabber)
        self._close_shell()

    def _close_shell(self):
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


def restore_emulator(win, on_restored=None):
    """The final 0.5 s is not a duplicate wait: once the window is back, the emulator still has to redraw its frame."""
    win.restore_no_focus()
    if on_restored:
        on_restored()
    end = time.time() + 2.0
    while win.minimized() and time.time() < end:
        time.sleep(0.1)
    time.sleep(0.5)
