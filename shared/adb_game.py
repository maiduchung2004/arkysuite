"""Epic Seven chạy trong giả lập Android (BlueStacks, MuMu, LDPlayer, Nox, MEmu), điều khiển qua ADB.
Cùng các hàm với cửa sổ game bản Steam (find / capture / click / wheel / drag...), nên bot dùng được cả hai.
- Nói thẳng với adb server (127.0.0.1:5037) qua socket như adb.exe vẫn làm, không mở adb.exe cho mỗi lệnh (mỗi lần mở
  adb.exe tốn 50-110 ms); không nói được với server thì dùng adb.exe.
- Chụp màn hình: cách chụp nhanh của giả lập nếu có (LDPlayer: ldopengl, MuMu: nemu_ipc; xem emu_capture), chỉ dùng khi ảnh
  của nó khớp ảnh screencap; không thì `screencap` thô (không mã hoá PNG nên nhanh hơn). MEmu: screencap thường ra ảnh
  trắng tinh, nên chụp khung vẽ trong cửa sổ của giả lập (PrintWindow); screencap chỉ để so khi nó có hình.
- Click / vuốt: MaaTouch (maatouch.py, chạy sẵn trong máy: vài ms mỗi lần bấm); không chạy được thì lệnh `input`.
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

from base_frame import BASE_H, BASE_W

NO_WINDOW = subprocess.CREATE_NO_WINDOW  # adb.exe không bật cửa sổ console khi tool chạy từ exe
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
# Chương trình nghe cổng ADB của máy (exe chính hoặc exe máy ảo của giả lập, chữ thường): biết chắc địa chỉ nào là của giả
# lập nào. Địa chỉ theo quy ước thì trùng nhau: 07/12 BlueStacks giữ cổng 5555 (emulator-5554) mà tool tưởng là LDPlayer
PORT_OWNERS = (
    ('BlueStacks', ('hd-player.exe',)),
    ('MuMu', ('mumuvmmheadless.exe', 'nemuheadless.exe', 'mumuplayer.exe', 'mumunxdevice.exe')),
    ('LDPlayer', ('ld9boxheadless.exe', 'ldboxheadless.exe', 'ldvboxheadless.exe', 'dnplayer.exe')),
    ('Nox', ('noxvmhandle.exe', 'nox.exe')),
    ('MEmu', ('memuheadless.exe', 'memu.exe')),
)
BLUESTACKS_CONF = os.path.join(os.environ.get('PROGRAMDATA', r'C:\ProgramData'), 'BlueStacks_nxt', 'bluestacks.conf')
FIT_DIFF = 12           # ảnh của cách chụp nhanh khớp ảnh screencap: chênh trung bình (0-255, ảnh thu nhỏ 1/8) tối đa
FIT_MARGIN = 6          # ... và kém hẳn mọi cách lật khác ít nhất chừng này (ảnh gần như đối xứng thì không chọn được)
PICK_TRIES = 5          # màn hình gần như một màu (đang tải) thì chưa so được: thử lại ở chừng này lần chụp đầu
FAST_FAILS = 3          # cách chụp nhanh lỗi / ra ảnh đen (mà màn hình không đen) chừng này lần liền -> về screencap
TAP_HOLD = 0.03         # MaaTouch: giữ ngón tay 30 ms rồi nhả (lệnh input tap nhả ngay, game vẫn nhận)
SWIPE_MS = 600          # thời gian vuốt mặc định và kéo dự phòng
LDPLAYER_SCROLL_MS = 240
FAST_TOUCH_SCROLL_MS = 240  # MuMu / BlueStacks / MEmu: chỉ rút ngắn vuốt dài qua MaaTouch
FROZEN_SECS = 1.0       # cách chụp nhanh ra đúng một ảnh y hệt chừng này giây (shop luôn có vệt sáng chạy): so với screencap
VERIFY_EVERY = 10.0     # ... và dù sao cũng so một lần mỗi chừng này giây
PICTURE_TRIES = 10      # chọn cách chụp mà screencap ra ảnh trắng tinh (MEmu: 16/19 ảnh, ảnh có hình thì đúng màn hình
                        # lúc đó): chụp tối đa chừng này lần (~2,5 giây) để có ảnh so
WINDOW_CAPTURE = ('MEmu',)  # giả lập chụp qua cửa sổ (emu_capture.WINDOW_EMULATORS): cần cửa sổ không thu nhỏ
WINDOW_REPICKS = 3      # chụp qua cửa sổ hỏng FAST_FAILS lần liền: chọn lại từ đầu, tối đa chừng này lần liền không ra ảnh
                        # nào (screencap của giả lập đó thường trắng tinh, không thay được), rồi mới về screencap


def no_picture(img):
    """True nếu ảnh screencap trắng tinh từ mép này sang mép kia: MEmu 9.5.9 trả ảnh như vậy thay cho màn hình (đo 07/12 trong
    Secret Shop đứng yên: 16/20 ảnh liền nhau, cả screencap -p). Màn hình game thật không như vậy (chớp trắng chuyển cảnh
    thì ảnh sau đã khác)."""
    return img is not None and img.size > 0 and int(img[::4, ::4].min()) >= 250


def same_aspect(shape, ref):
    """Hai ảnh (shape của numpy) cùng tỉ lệ rộng / cao (lệch tối đa 2%): ảnh chụp qua cửa sổ nhỏ hơn màn hình máy."""
    a, b = shape[1] / max(1, shape[0]), ref[1] / max(1, ref[0])
    return abs(a - b) <= 0.02 * b


def _server_port():
    """Cổng của adb server: biến ANDROID_ADB_SERVER_PORT (adb.exe cũng đọc biến này), mặc định 5037."""
    try:
        return int(os.environ.get('ANDROID_ADB_SERVER_PORT') or 5037)
    except ValueError:
        return 5037


ADB_PORT = _server_port()


class AdbError(Exception):
    """Không nói chuyện được với giả lập qua ADB."""


class AdbServerDown(AdbError):
    """Không mở được kết nối tới adb server (chưa chạy / nghe cổng khác). Chưa gửi gì: dùng adb.exe thay thế."""


class TouchNotSent(AdbError):
    """MaaTouch hỏng trước khi gửi được gì của lần bấm / vuốt này (luồng đã đóng): bấm bằng lệnh input thay thế là an toàn.
    Lỗi sau khi đã gửi thì là AdbError thường: lần bấm có thể đã tới game, không bấm lại."""


def run_adb(adb, *args, timeout=10, binary=False):
    """Chạy adb.exe một lần, trả về stdout (bytes nếu binary). Lỗi / quá giờ -> AdbError."""
    try:
        res = subprocess.run([adb, *args], capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AdbError(str(e)) from None
    if res.returncode != 0:
        raise AdbError((res.stderr or res.stdout).decode('utf-8', 'replace').strip())
    return res.stdout if binary else res.stdout.decode('utf-8', 'replace')


_REAL_RUN_ADB = run_adb
_IPHLPAPI = None


# ---------------------------------------------------------- adb server qua socket
# Giao thức của adb server (AOSP packages/modules/adb/docs/dev/overview.md, services.md): mỗi yêu cầu là 4 chữ số hex độ
# dài rồi nội dung; server trả OKAY, hoặc FAIL + 4 chữ số hex độ dài + lý do. "host:transport:<serial>" gắn kết nối với
# một máy, rồi một dịch vụ trên cùng kết nối: "exec:<lệnh>" chạy lệnh không qua terminal (dữ liệu thô, như adb exec-out);
# từ đó kết nối là luồng dữ liệu của lệnh (đọc stdout, ghi stdin), luồng đóng khi lệnh chạy xong.
def _request(sock, text):
    data = text.encode('utf-8')
    sock.sendall(b'%04x' % len(data) + data)


def read_exactly(sock, n):
    """Đọc đúng n byte; luồng đóng trước khi đủ -> AdbError."""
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


def adb_open(serial, service, timeout=10.0):
    """Mở dịch vụ `service` ('exec:screencap', 'exec:<lệnh>', 'sync:'...) của máy `serial` qua adb server. Trả về socket đã
    qua bước bắt tay: từ đây là luồng dữ liệu của dịch vụ. `timeout`: thời hạn mỗi lần chờ dữ liệu.
    Không kết nối được server -> AdbServerDown (chưa gửi gì); server / máy từ chối -> AdbError (kèm lý do của server)."""
    try:
        # server đang nghe ở localhost trả lời ~1 ms; không có server thì Windows chờ hết thời hạn (xem port_open)
        sock = socket.create_connection(('127.0.0.1', ADB_PORT), timeout=1.0)
    except OSError as e:
        raise AdbServerDown(str(e)) from None
    try:
        sock.settimeout(timeout)
        _request(sock, 'host:transport:' + serial)
        _okay(sock)
        _request(sock, service)
        _okay(sock)
    except AdbError:
        sock.close()
        raise
    except OSError as e:
        sock.close()
        raise AdbError(str(e)) from None
    return sock


def read_all(sock, limit=256 << 20):
    """Đọc tới khi luồng đóng (lệnh trong máy đã chạy xong). Khối 1 MB: ảnh màn hình thô nặng 3,7-8,3 MB."""
    chunks, total = [], 0
    while True:
        chunk = sock.recv(1 << 20)
        if not chunk:
            return b''.join(chunks)
        chunks.append(chunk)
        total += len(chunk)
        if total > limit:
            raise AdbError('adb: output too large')


def adb_exec(serial, command, timeout=10.0):
    """Như `adb -s <serial> exec-out <command>`, không mở adb.exe: đầu ra thô của lệnh, trả về khi lệnh đã chạy xong.
    Quá `timeout` giây không có dữ liệu -> AdbError (lệnh có thể đã chạy: không tự gửi lại)."""
    sock = adb_open(serial, 'exec:' + command, timeout)
    try:
        return read_all(sock)
    except OSError as e:
        raise AdbError(str(e)) from None
    finally:
        sock.close()


def screencap_size(head):
    """(rộng, cao) trong đầu ảnh thô của `screencap` (8 byte đầu)."""
    return int.from_bytes(head[0:4], 'little'), int.from_bytes(head[4:8], 'little')


def parse_screencap(data):
    """Ảnh thô của `screencap` -> ảnh BGR. Đầu ảnh: rộng, cao, định dạng (+ không gian màu từ Android 9) rồi tới
    rộng x cao x 4 byte RGBA."""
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
    """Chữ của bluestacks.conf, None nếu không đọc được."""
    try:
        with open(conf, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return None


def bluestacks_ports(conf=BLUESTACKS_CONF):
    """Cổng ADB đang dùng của các máy BlueStacks (bản Hyper-V đổi cổng mỗi lần mở)."""
    text = _read_conf(conf)
    if text is None:
        return []
    return ['127.0.0.1:' + p for p in re.findall(r'^bst\.instance\.[^.]+\.status\.adb_port="(\d+)"', text, re.M)]


def bluestacks_adb_enabled(conf=BLUESTACKS_CONF):
    """False nếu BlueStacks đang tắt Android Debug Bridge (Settings > Advanced), None nếu không rõ."""
    text = _read_conf(conf)
    if text is None:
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
    """Giả lập đang chạy: [{'name', 'pid', 'pids' (mọi tiến trình exe đó: một mỗi máy đang mở), 'adb', 'folder' (thư mục
    chứa exe của giả lập), 'serials'}] theo thứ tự trong EMULATORS."""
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
    """True nếu có chương trình đang nghe ở địa chỉ host:cổng (thử mở kết nối TCP, đóng ngay). Cổng mở ở localhost trả lời
    trong ~2 ms; cổng đóng thì Windows chờ hết `timeout` (đo 06/12), nên thời hạn ngắn là đủ."""
    host, _, port = serial.rpartition(':')
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def adb_address(serial):
    """(địa chỉ IPv4, cổng) trên máy này mà adb server nối tới cho `serial`: 'emulator-5554' -> ('127.0.0.1', 5555) (adb tự
    thấy máy nghe cổng N+1 và đặt tên emulator-N), '127.0.0.2:5555' -> ('127.0.0.2', 5555), 'localhost:P' -> ('127.0.0.1', P).
    Địa chỉ khác -> None."""
    m = re.fullmatch(r'emulator-(\d{1,5})', serial or '')
    if m:
        return '127.0.0.1', int(m.group(1)) + 1
    m = re.fullmatch(r'(localhost|127\.\d{1,3}\.\d{1,3}\.\d{1,3}):(\d{1,5})', serial or '')
    if m:
        return ('127.0.0.1' if m.group(1) == 'localhost' else m.group(1)), int(m.group(2))
    return None


def twins(ready):
    """Địa chỉ TCP trùng máy với các máy 'emulator-N' trong `ready`: emulator-5554 và 127.0.0.1:5555 là cùng một máy (cổng
    điều khiển và cổng adb)."""
    return {'127.0.0.1:%d' % (int(s.split('-')[1]) + 1) for s in ready if re.fullmatch(r'emulator-\d+', s)}


def port_owner(serial, table):
    """pid của chương trình nhận kết nối adb server mở tới `serial` (theo `table` của listening_pids()): chương trình nghe
    đúng địa chỉ đó, không có thì chương trình nghe 0.0.0.0 cùng cổng. Windows đưa kết nối tới chỗ nghe cụ thể nhất: 07/12
    BlueStacks nghe 127.0.0.1:5555 cùng lúc LDPlayer nghe 0.0.0.0:5555, emulator-5554 là BlueStacks. None nếu không biết."""
    address = adb_address(serial)
    if address is None:
        return None
    return table.get(address) or table.get(('0.0.0.0', address[1]))


def listening_pids():
    """{(địa chỉ, cổng): pid} của các cổng TCP (IPv4) đang nghe trên máy này (GetExtendedTcpTable, không cần quyền admin),
    {} nếu không đọc được."""
    global _IPHLPAPI
    try:
        if _IPHLPAPI is None:
            _IPHLPAPI = ctypes.WinDLL('iphlpapi')
        get_table = _IPHLPAPI.GetExtendedTcpTable
        size = ctypes.c_ulong(0)
        for _ in range(5):                  # bảng có thể lớn lên giữa hai lần gọi
            buf = ctypes.create_string_buffer(max(size.value, 4))
            ret = get_table(buf, ctypes.byref(size), False, 2, 3, 0)  # AF_INET, TCP_TABLE_OWNER_PID_LISTENER
            if ret == 0:
                break
            if ret != 122:                  # khác ERROR_INSUFFICIENT_BUFFER (size đã được sửa đúng cỡ, gọi lại)
                return {}
        else:
            return {}
        count = ctypes.c_ulong.from_buffer(buf).value
        rows = (ctypes.c_ulong * (6 * count)).from_buffer(buf, 4)   # MIB_TCPROW_OWNER_PID: 6 DWORD mỗi dòng
    except (OSError, AttributeError, ValueError):
        return {}
    found = {}
    for i in range(count):                  # địa chỉ và cổng theo thứ tự byte mạng
        addr, port, pid = rows[6 * i + 1], rows[6 * i + 2], rows[6 * i + 5]
        found.setdefault((socket.inet_ntoa(addr.to_bytes(4, 'little')), socket.ntohs(port & 0xFFFF)), pid)
    return found


_REAL_LISTENING_PIDS = listening_pids


def list_devices(adb):
    """Thiết bị adb đang sẵn sàng: [serial]."""
    lines = run_adb(adb, 'devices').splitlines()[1:]
    return [ln.split('\t')[0] for ln in lines if ln.endswith('\tdevice')]


class AdbGame:
    """Game trong giả lập. Toạ độ của bot tính trên khung chuẩn base (bản Steam), đổi sang độ phân giải của máy."""

    # Cho bot (e7bot): giả lập không thu nhỏ / tràn màn hình được như cửa sổ Steam, nên trước mỗi lần bấm không cần chụp
    # để kiểm tra cửa sổ; và thời gian chụp (screencap ~0,2 giây) đã là quãng chờ giữa hai lần chụp
    via_adb = True

    def __init__(self, base=(BASE_W, BASE_H), serial=None, adb=None):
        self.base = base
        self.wanted = serial                # địa chỉ người dùng tự nhập (trống: tự dò)
        self.serial, self.adb, self.emulator = None, adb, None
        self.size = (0, 0)                  # độ phân giải màn hình máy (ngang x dọc) ở lần chụp gần nhất
        self.devices = []                   # [(tên giả lập, serial)] dò được ở lần find() gần nhất
        self.owners = {}                    # {serial: pid của chương trình nghe cổng ADB của máy, hoặc None}
        self.owner = None                   # ... của máy đang chọn: cách chụp nhanh chỉ mở khi đúng là máy này
        self.emulators = []                 # detect_emulators() ở lần find() gần nhất
        self.info = {}                      # mục của self.emulators ứng với máy đang chọn (tên, thư mục cài, pid)
        self.count = 0
        self.hwnd = 0                       # cửa sổ của giả lập (để ghim / biết chuột thật có nằm trên game)
        self.last_raw = None
        self.last_capture_ms = 0.0
        self.problem = None                 # mã lỗi (i18n) khi find() không thấy: 'adb_off_bluestacks', 'adb_none'...
        self.transport = None               # 'socket': nói thẳng với adb server; 'exe': adb.exe mỗi lệnh (server không nghe)
        self.on_fallback = None             # bot đặt: hàm(cách cũ, cách mới) khi cách chụp / bấm nhanh hỏng giữa chừng
        self.generation = 0                 # tăng mỗi lần close(): thứ mở dở lúc close() chạy thì đóng luôn, không giữ lại
        self._shell = None
        self._out = queue.Queue()
        self._reset_methods()

    def _reset_methods(self):
        """Cách chụp / bấm của máy đang chọn: chọn lại ở lần chụp đầu sau khi tìm / đổi máy."""
        self.picked = False                 # đã chọn cách chụp chưa (pick_capture)
        self.pick_tries = 0
        self.repicks = 0                    # số lần liền chọn lại vì chụp qua cửa sổ hỏng (_fast_failed, WINDOW_REPICKS)
        self.grabber = None                 # cách chụp nhanh đang dùng (emu_capture), None = screencap
        self.fit = (None, False)            # (mã cv2.flip hoặc None, đổi R/B) để ảnh của nó khớp ảnh screencap
        self.fast_fails = 0
        self.checked_at = 0.0               # lần cuối so ảnh của cách chụp nhanh với screencap (time.monotonic)
        self.stale = 0                      # số lần so liền không khớp (ảnh nhanh có đổi nhưng không giống screencap)
        self.last_key, self.same_since = None, None     # ảnh nhanh gần nhất (mẫu thưa) và lúc nó bắt đầu không đổi
        self.touch = None                   # MaaTouch đang chạy, None = lệnh input
        self.touch_tried = False
        self.methods = {}                   # cho nhật ký: {'capture', 'capture_ms', 'screencap_ms', 'touch'}
        self.frame_width = 0                # độ rộng thật của ảnh vừa chụp (content_width)
        self._checked_owner = (None, None, 0.0)
        self._fast_checked = False

    # ---------------------------------------------------------- tìm giả lập
    def find(self, emulators=None) -> bool:
        prev = self.serial                  # máy đã chọn (select): tìm lại lúc Bắt đầu / Quét thử vẫn giữ máy đó
        self.close()
        self._reset_methods()
        self.devices, self.problem = [], None
        emulators = detect_emulators() if emulators is None else emulators
        table = listening_pids()
        clients = [e['adb'] for e in emulators if e['adb']]
        server_pid = table.get(('127.0.0.1', ADB_PORT)) or table.get(('0.0.0.0', ADB_PORT))
        server_path = _process_path(server_pid) if server_pid else None
        server_client = next((path for path in clients if server_path and
                              os.path.normcase(path) == os.path.normcase(server_path)), None)
        # Dùng cùng bộ ADB với server đang chạy để giữ kết nối sẵn có khi mở nhiều giả lập.
        adb = self.adb or server_client or next(iter(clients), None)
        if not adb:
            self.problem = 'adb_no_emulator' if not emulators else 'adb_not_found'
            self.count = 0
            return False
        self.adb = adb
        emulator_of = {}

        def owner_name(pid):
            """Tên giả lập (PORT_OWNERS) của chương trình `pid`, hoặc None."""
            if pid not in emulator_of:
                path = _process_path(pid) if pid else None
                exe = os.path.basename(path).lower() if path else None
                emulator_of[pid] = next((n for n, exes in PORT_OWNERS if exe in exes), None)
            return emulator_of[pid]
        wanted = [self.wanted] if self.wanted else [s for e in emulators for s in e['serials']]
        if not self.wanted:
            # Giả lập nghe 0.0.0.0:P bị chương trình khác nghe 127.0.0.1:P che (07/12: BlueStacks 127.0.0.1:5555, LDPlayer
            # 0.0.0.0:5555), adb nối 127.0.0.1 thì tới chương trình kia: thử thêm 127.0.0.2:P, kết nối tới đó vào 0.0.0.0:P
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
        # emulator-5554 và 127.0.0.1:5555 là cùng một máy (cổng điều khiển và cổng adb): chỉ giữ một
        same = twins(ready)
        # ADB tự thấy emulator-5554. Với cổng TCP tự dò, dùng bảng cổng đang nghe để tránh thử cổng localhost đã đóng.
        # Nếu không đọc được bảng, thử các cổng song song. Địa chỉ tự nhập luôn được connect.
        tcp = [s for s in wanted if ':' in s and s not in ready and s not in same]
        probe = [s for s in tcp if s != self.wanted and not (table and adb_address(s))]
        listening = set()
        if probe:
            with ThreadPoolExecutor(max_workers=16) as pool:
                listening = {s for s, opened in zip(probe, pool.map(port_open, probe)) if opened}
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
        owners = {s: port_owner(s, table) for s in ready}   # chương trình nhận kết nối ADB cho biết chắc máy của giả lập nào
        # Một máy nghe hai cổng ADB thì hiện hai dòng (07/12: MuMu 6 nghe 16384 và 7555, cùng một MuMuNxDevice.exe). Mỗi máy
        # ảo là một tiến trình riêng: mỗi chương trình nghe cổng chỉ giữ một địa chỉ, địa chỉ đứng trước trong danh sách của
        # giả lập (16384 + 32 i: MuMuManager và nemu_ipc tìm máy theo cổng này). Không biết chủ cổng -> giữ như cũ
        rank = {s: i for i, s in enumerate(wanted)}
        first = {}
        for s in sorted(ready, key=lambda s: rank.get(s, len(rank))):
            if owners[s]:
                first.setdefault(owners[s], s)
        ready = [s for s in ready if not owners[s] or first[owners[s]] == s]
        names = {s: e['name'] for e in emulators for s in e['serials']}
        other = emulators[0]['name'] if len(emulators) == 1 else 'Android'   # vd. BlueStacks còn hiện emulator-5554
        self.devices = [(owner_name(owners[s]) or names.get(s, other), s) for s in ready
                        if not self.wanted or s == self.wanted]
        if len(self.devices) > 1:           # nhiều máy: máy đang mở Epic Seven lên đầu (vd. BlueStacks đang chơi game khác)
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
                except AdbServerDown:       # server không nghe: cả phiên dùng adb.exe
                    self.transport = 'exe'
                    self.shell('echo arky', timeout=5)
                except AdbError:            # server / máy từ chối lần này: thử phiên adb shell, giữ nguyên cách nối
                    self.shell('echo arky', timeout=5)
            else:
                self.shell('echo arky', timeout=5)
        except AdbError:        # BlueStacks tắt ADB: vẫn chụp được màn hình nhưng chặn lệnh bấm / vuốt (và cả echo)
            self.problem = 'adb_off_bluestacks' if self.emulator == 'BlueStacks' else 'adb_refused'
            self.emulator = self.serial = None
            self.devices, self.count = [], 0
            return False
        self.hwnd = self._device_window()
        return True

    def select(self, serial):
        """Chọn một máy khác trong danh sách đã dò."""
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
        """Cửa sổ của máy đang chọn (ghim, biết chuột thật có nằm trên game, biết đang thu nhỏ): cửa sổ của chương trình
        nhận cổng ADB nếu nó có (BlueStacks: mỗi máy một HD-Player vừa nhận cổng vừa hiện màn hình), không thì cửa sổ chính
        của giả lập (LDPlayer, MuMu...: cổng do máy ảo chạy ngầm nhận). Giả lập đó đang chạy nhiều máy thì cửa sổ của đúng
        máy đang chọn (emu_capture.player_pid); không biết máy nào thì 0, không lấy nhầm cửa sổ máy khác."""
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
        """Báo AdbError nếu cổng ADB của máy đang chọn giờ do chương trình khác nhận (giả lập đóng / mở lại, adb server khởi
        động lại khi hai giả lập cùng chạy): tên máy (vd. emulator-5554) khi đó có thể đã trỏ sang giả lập khác, bấm / chụp
        sẽ tới nhầm máy. Không biết chủ cổng (lúc tìm hay lúc này) thì không chặn."""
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
        """Cửa sổ lớn nhất (thu nhỏ thì tính cỡ lúc mở) trong các cửa sổ đang hiện, có tiêu đề, của tiến trình `pid` (không
        phải hộp thoại / quảng cáo của giả lập đang nằm trên: MEmu mở nhiều cửa sổ cùng tên 'MEmu'); không có -> 0."""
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
        """True nếu Epic Seven đang ở trên cùng trong máy `serial` (mặc định máy đang chọn)."""
        target = serial or self.serial
        out = None
        if self.transport != 'exe' and run_adb is _REAL_RUN_ADB:
            try:
                out = adb_exec(target, 'dumpsys window', timeout=10).decode('utf-8', 'replace')
                self.transport = 'socket'
            except AdbServerDown:   # server không nghe: cả phiên dùng adb.exe
                self.transport = 'exe'
            except AdbError:        # máy này từ chối / quá giờ: chỉ lần này qua adb.exe (máy khác vẫn nối socket)
                pass
        if out is None:
            try:
                out = run_adb(self.adb, '-s', target, 'shell', 'dumpsys', 'window', timeout=10)
            except AdbError:
                return False
        focus = [ln for ln in out.splitlines() if 'mCurrentFocus' in ln or 'mFocusedApp' in ln]
        return any(GAME_PACKAGE in ln for ln in focus)

    # ---------------------------------------------------------- cùng các hàm với cửa sổ game bản Steam
    def alive(self) -> bool:
        return bool(self.serial)

    def minimized(self) -> bool:
        """True khi cần cửa sổ giả lập để chụp (chụp qua cửa sổ, kể cả lúc chưa chọn cách chụp của giả lập đó) mà cửa sổ
        đang thu nhỏ: bot mở lại (auto_restore) hoặc chờ người dùng mở. Cách chụp khác vẫn chụp / bấm được khi thu nhỏ."""
        return self._needs_window() and self._iconic()

    def offscreen(self) -> bool:
        return False

    def restore_no_focus(self):
        """Mở lại cửa sổ giả lập đang thu nhỏ, không lấy focus (như cửa sổ game bản Steam)."""
        import steam_window
        steam_window.restore_no_focus(self.hwnd)

    def _needs_window(self):
        """Cách chụp đang dùng cần cửa sổ giả lập (PrintWindow), hoặc chưa chọn cách chụp mà giả lập này chụp qua cửa sổ."""
        if self.grabber is not None:
            return bool(getattr(self.grabber, 'needs_window', False))
        return not self.picked and self.info.get('name') in WINDOW_CAPTURE and bool(self.hwnd)

    def needs_admin(self):
        return False

    def capture_raw(self):
        """Ảnh màn hình máy, hoặc None. Cỡ: độ phân giải thật của máy; chụp qua cửa sổ thì cỡ khung vẽ trong cửa sổ (cùng
        tỉ lệ). Lần chụp đầu sau khi kết nối chọn cách chụp (pick_capture). screencap trắng tinh (MEmu) -> None."""
        if not self.serial:
            return None
        if not self.picked:
            return self.pick_capture()
        black = False
        if self.grabber and self._iconic():             # thu nhỏ: ảnh của cách chụp nhanh có thể dừng ở lúc thu nhỏ
            self.checked_at = 0.0                       # mở lại cửa sổ: ảnh nhanh đầu tiên được so với screencap
            if getattr(self.grabber, 'needs_window', False):
                return None                             # chụp qua cửa sổ: bot mở lại cửa sổ (minimized) hoặc chờ
        elif self.grabber:
            img, black = self._fast_grab()
            if img is not None:
                if (not getattr(self.grabber, 'exact', True)
                        and not getattr(self.grabber, 'needs_window', False)
                        and img.shape[1] < self.base[0]):
                    # cửa sổ tùy chọn hẹp hơn base -> screencap giữ độ nét chuẩn; bỏ cách chụp này để các ảnh sau không
                    # tốn thêm một lần PrintWindow (lần sau chọn lại: cửa sổ vẫn hẹp thì chỉ dùng screencap)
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
        if no_picture(img):             # screencap không cho hình: không có ảnh, cũng không biết cách chụp nhanh có hỏng
            return None
        if black and self.grabber and img.max() >= 10:      # cách chụp nhanh ra ảnh đen mà màn hình không đen
            self._fast_failed()
        elif (self.grabber and not getattr(self.grabber, 'needs_window', False)
              and getattr(self.grabber, 'size', self.size) != self.size):
            self._close_quietly(self.grabber)
            self.grabber = None
            self.picked = False         # độ phân giải máy đổi (wm size): lần sau chọn lại PrintWindow cỡ mới
        return img

    def _iconic(self):
        """True nếu cửa sổ giả lập đang thu nhỏ (khi đó chụp bằng screencap: Android vẫn vẽ màn hình của nó)."""
        if not self.hwnd:
            return False
        try:
            return bool(ctypes.windll.user32.IsIconic(self.hwnd))
        except Exception:
            return False

    def _fresh(self, img):
        """Ảnh của cách chụp nhanh có còn là màn hình hiện tại không. Khi nó ra đúng một ảnh y hệt FROZEN_SECS giây, hoặc đã
        VERIFY_EVERY giây chưa so, thì so với một ảnh screencap chụp ngay sau:
        - khớp: dùng tiếp;
        - không khớp: chụp nhanh lại một ảnh. Ảnh mới khớp screencap thì màn hình chỉ vừa đổi giữa hai lần chụp. Ảnh mới vẫn
          y hệt ảnh cũ trong khi màn hình đã khác thì cách chụp nhanh đứng hình (giả lập ngừng vẽ cho nó): bỏ ngay. Ảnh có
          đổi mà vẫn không khớp (đang chuyển cảnh?) thì tính một lần; FAST_FAILS lần so liền như vậy thì bỏ.
        Trả về ảnh nên dùng (ảnh mới nhất nếu vừa so)."""
        now = time.monotonic()
        key = self._key(img)
        if key != self.last_key:
            self.last_key, self.same_since = key, now
        if now - self.same_since < FROZEN_SECS and now - self.checked_at < VERIFY_EVERY:
            return img
        self.checked_at = now
        try:
            shot = self._screencap()
        except AdbError:
            return img
        if no_picture(shot):            # screencap không cho hình (MEmu): chưa so được, FROZEN_SECS nữa thử lại
            self.same_since = now
            return img
        if self._same_picture(img, shot):
            self.same_since, self.stale = time.monotonic(), 0   # màn hình thật cũng đứng yên: FROZEN_SECS nữa mới so lại
            return shot
        again, _ = self._fast_grab()
        if again is None:                           # lỗi / ảnh đen (đã tính một lần hỏng)
            return shot
        if self._same_picture(again, shot):
            self.last_key, self.same_since, self.stale = self._key(again), time.monotonic(), 0
            return again
        self.stale = FAST_FAILS if self._key(again) == key else self.stale + 1
        if self.stale >= FAST_FAILS:
            self.fast_fails = FAST_FAILS - 1
            self._fast_failed(repick=False)     # ảnh cũ / sai: bỏ hẳn, kể cả chụp qua cửa sổ (chọn lại có thể lấy lại nó)
        return shot

    @staticmethod
    def _key(img):
        """Mẫu thưa của ảnh: hai ảnh có cùng mẫu là (gần như chắc) cùng một ảnh."""
        return img[::32, ::32].tobytes()

    @staticmethod
    def _eighth(img, ref):
        """Ảnh `img` thu nhỏ (INTER_AREA) về 1/8 cỡ của `ref`, chưa đổi kiểu số: để so hai ảnh trên ảnh nhỏ."""
        return cv2.resize(img, (max(1, ref.shape[1] // 8), max(1, ref.shape[0] // 8)), interpolation=cv2.INTER_AREA)

    @staticmethod
    def _same_picture(img, ref):
        """Hai ảnh (cùng chiều, cùng màu) cho thấy cùng một màn hình: cùng tỉ lệ (ảnh chụp qua cửa sổ nhỏ hơn), chênh trung
        bình trên ảnh thu nhỏ 1/8 của `ref` không quá FIT_DIFF."""
        if img.ndim != 3 or not same_aspect(img.shape, ref.shape):
            return False
        a, b = AdbGame._eighth(ref, ref).astype(np.int16), AdbGame._eighth(img, ref).astype(np.int16)
        return float(np.abs(a - b).mean()) <= FIT_DIFF

    def _screencap(self):
        """Ảnh `screencap` thô: qua adb server nếu được, không thì adb.exe. Lỗi -> AdbError."""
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
        """Lần chụp đầu sau khi kết nối: chụp bằng screencap (đo thời gian), rồi thử các cách chụp nhanh của giả lập
        (emu_capture.open_all). Cách nào cho ảnh khớp ảnh screencap vừa chụp (cùng cỡ / chụp qua cửa sổ thì cùng tỉ lệ, đúng
        chiều, đúng màu; xem _fit) thì đo tốc độ; giữ cách nhanh nhất, không có thì screencap. Màn hình gần như một màu
        (đang tải) thì chưa so được: thử lại ở lần chụp sau (tối đa PICK_TRIES lần).
        Giả lập chụp qua cửa sổ (MEmu, screencap thường trắng tinh):
        - cửa sổ đang thu nhỏ: không chụp gì, chưa chọn, không tính vào PICK_TRIES, trả về None (bot mở lại cửa sổ hoặc chờ
          một lần như cửa sổ Steam: minimized());
        - screencap trắng tinh: chụp lại tối đa PICTURE_TRIES lần để có ảnh so; vẫn không có thì dùng cách chụp qua cửa sổ
          mà không so (cửa sổ của chính máy đó; _fresh so sau, khi screencap có hình);
        - ảnh qua cửa sổ không khớp ảnh so: thử lại ở lần chụp sau, tới lần thứ PICK_TRIES mới về screencap.
        Trả về ảnh screencap (ảnh qua cửa sổ khi screencap không có hình), hoặc None nếu chưa có ảnh."""
        if self._needs_window() and self._iconic():
            return None                     # không đưa ảnh screencap lúc có lúc không: bot sẽ báo / chờ chập chờn
        t0 = time.perf_counter()
        generation = self.generation
        try:
            ref = self._screencap()
        except AdbError:
            return None
        shown = None if no_picture(ref) else ref    # ảnh trả về cho bot: screencap trắng tinh thì không có ảnh
        if generation != self.generation:   # close() chạy trong lúc chụp: không chọn, không mở gì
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
        except Exception:                   # thiếu thư viện / lỗi lạ khi dò: dùng screencap
            candidates = []
        for cand in candidates:
            window = bool(getattr(cand, 'needs_window', False))
            try:
                if ref is not None:
                    got = self._fit(cand.grab(), ref, getattr(cand, 'exact', True))
                else:                       # screencap không có hình: chỉ dùng được cách chụp qua cửa sổ, không so
                    got = (None, False) if window and cand.grab() is not None else None
                if got is not None:
                    times = []
                    for _ in range(3):
                        t1 = time.perf_counter()
                        img = cand.grab()
                        times.append((time.perf_counter() - t1) * 1000)
                    ms = sorted(times)[1]
                    sharp = window or getattr(cand, 'exact', True) or img.shape[1] >= self.base[0]
                    if sharp and (ms < best_ms or window):      # chụp qua cửa sổ bắt buộc: screencap hỏng
                        best, best_ms, fit, frame = cand, ms, got, img
                        continue
            except Exception:               # cách chụp lỗi khi thử: bỏ qua
                pass
            self._close_quietly(cand)
        for cand in candidates:             # chỉ giữ cách nhanh nhất
            if cand is not best:
                self._close_quietly(cand)
        if generation != self.generation:   # close() chạy trong lúc đang thử (vd. Tìm lại khi đang quét thử): không giữ lại
            if best is not None:
                self._close_quietly(best)
            return ref
        if best is None and self.info.get('name') in WINDOW_CAPTURE and self.hwnd and not last:
            self.picked = False             # chụp qua cửa sổ chưa được (cửa sổ vừa mở lại chưa vẽ...): lần chụp sau thử lại
            return ref
        self.grabber, self.fit, self.fast_fails = best, fit, 0
        self.checked_at = time.monotonic()
        old = self.methods.get('capture')
        self.methods.update(capture=best.name if best else 'screencap', capture_ms=round(best_ms),
                            screencap_ms=round(shot_ms))
        if best is None and self.repicks and old not in (None, 'screencap') and self.on_fallback:
            self.on_fallback(old, 'screencap')      # chọn lại sau khi chụp qua cửa sổ hỏng mà không được: báo người dùng
        if ref is None and best is not None:
            return self._fitted(frame)
        return ref

    def _picture_shot(self, tries):
        """Ảnh screencap có hình (không trắng tinh), chụp tối đa `tries` lần; không có -> None."""
        for _ in range(tries):
            try:
                img = self._screencap()
            except AdbError:
                return None
            if not no_picture(img):
                return img
        return None

    def _fitted(self, img):
        """Ảnh của cách chụp nhanh đã lật / đổi kênh màu theo self.fit (cho khớp ảnh screencap)."""
        flip, swap = self.fit
        if flip is not None:
            img = cv2.flip(img, flip)
        if swap:
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        return img

    @staticmethod
    def _fit(img, ref, exact=True):
        """Cách lật / đổi kênh màu để ảnh `img` của một cách chụp nhanh khớp ảnh screencap `ref` vừa chụp: (mã cv2.flip
        hoặc None, có đổi R/B không), hoặc None nếu không khớp (khác cỡ, chênh nhiều, ảnh gần như đối xứng nên không chắc
        chiều). `exact` = False: ảnh chụp qua cửa sổ, chỉ cần cùng tỉ lệ. So trên ảnh thu nhỏ 1/8 của `ref` vì màn hình có
        thể đã đổi chút giữa hai lần chụp (vệt sáng nền shop)."""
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
        if swap and scores[flip, False] - best < 2:       # ảnh gần như không màu: không đủ chắc để đổi kênh màu
            swap = False
        return flip, swap

    def _fast_grab(self):
        """(ảnh, False) từ cách chụp nhanh; (None, True) nếu nó ra ảnh đen (capture_raw so với screencap để biết màn hình có
        thật đen không); (None, False) nếu lỗi / sai cỡ (đã tính một lần hỏng)."""
        try:
            img = self.grabber.grab()
        except Exception:
            img = None
        want = (self.size[1], self.size[0])
        if img is None or img.ndim != 3 or (img.shape[:2] != want if getattr(self.grabber, 'exact', True)
                                             else not same_aspect(img.shape, want)):
            self._fast_failed()
            return None, False
        img = self._fitted(img)
        if img.max() < 10:
            return None, True
        self.fast_fails = self.repicks = 0
        return img, False

    def _fast_failed(self, repick=True):
        """Cách chụp nhanh hỏng FAST_FAILS lần liền (giả lập vừa đổi độ phân giải / đóng...): bỏ nó, dùng screencap. Chụp
        qua cửa sổ mà hỏng vì lỗi / ảnh đen (MEmu: screencap thường trắng tinh, không thay được; khung vẽ có thể vừa được
        dựng lại khi đổi cỡ / mở lại cửa sổ): chọn lại từ đầu ở lần chụp sau, tối đa WINDOW_REPICKS lần liền không ra ảnh
        nào, rồi mới về screencap. `repick` = False (ảnh đứng hình / sai màn hình, _fresh): bỏ hẳn."""
        self.fast_fails += 1
        grabber, generation = self.grabber, self.generation
        if self.fast_fails < FAST_FAILS or grabber is None:
            return
        name = grabber.name
        self._close_quietly(grabber)
        self.grabber, self.fast_fails = None, 0
        if (repick and getattr(grabber, 'needs_window', False) and self.repicks < WINDOW_REPICKS
                and generation == self.generation):     # (close() vừa chạy thì không: sau close() không mở lại gì)
            self.repicks += 1
            self.picked, self.pick_tries = False, 0
            self.stale, self.last_key, self.same_since = 0, None, None    # cách chụp mới bắt đầu đếm lại
            return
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
        """Ngay trước khi bot chạy (trong luồng của bot): chọn cách chụp và mở MaaTouch (lần đầu ~1 giây) để lần bấm đầu
        tiên không phải chờ. Màn hình đang tải (một màu) thì chụp lại vài lần cho tới khi chọn xong (tối đa PICK_TRIES lần),
        để dòng nhật ký nói đúng cách đã chọn. Trả về cách đã chọn: {'capture', 'capture_ms', 'screencap_ms', 'touch'}; None
        nếu chưa chọn được (cửa sổ giả lập cần để chụp đang thu nhỏ, chưa chụp được...: chọn sau, ở lần chụp của bot)."""
        for _ in range(PICK_TRIES):
            if self.picked or self.minimized():     # cửa sổ cần để chụp đang thu nhỏ: bot mở lại / chờ rồi mới chọn
                break
            if self.capture_raw() is None:      # chưa chụp được: bot tự chờ / báo lỗi ở lần chụp của nó
                break
            if not self.picked:
                time.sleep(0.3)
        self._start_touch()
        if not self.picked:                 # đừng để nhật ký ghi "screencap" khi chưa chọn gì
            return None
        return dict(self.methods)

    def _start_touch(self):
        """Mở MaaTouch một lần cho máy đang chọn. Cần adb server (một luồng mở suốt) và cỡ màn hình đã biết; không được thì
        dùng lệnh input."""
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
        except Exception:                   # thiếu file, máy chặn app_process, MaaTouch báo cỡ màn hình khác...: dùng input
            return
        if generation != self.generation:   # close() chạy trong lúc đang mở: không giữ lại
            self._close_quietly(touch)
            return
        self.touch = touch
        self.methods['touch'] = 'MaaTouch'

    def _drop_touch(self):
        """MaaTouch hỏng giữa chừng (adb server khởi động lại, máy đóng...): từ giờ dùng lệnh input."""
        if self.touch is not None:
            self._close_quietly(self.touch)
            self.touch = None
            self.methods['touch'] = 'input'
            if self.on_fallback:
                self.on_fallback('MaaTouch', 'input')

    def _input(self, args, timeout=10):
        """Lệnh `input ...` (khi không có MaaTouch). Qua adb server: luồng đóng tức là lệnh đã chạy xong (đã bấm); lỗi sau
        khi đã gửi thì báo lỗi, không gửi lại."""
        self._check_device()
        if self.transport != 'exe':
            try:
                adb_exec(self.serial, 'input ' + args, timeout)
                return
            except AdbServerDown:           # chưa gửi gì: dùng phiên adb shell
                self.transport = 'exe'
        self.shell('input ' + args)

    def read_size(self):
        """Độ phân giải màn hình máy, chỉ đọc 12 byte đầu của screencap (rộng, cao, định dạng) rồi dừng: ~50 ms thay vì
        ~280 ms tải cả khung hình 1920 x 1080 (đo 06/12). Không đọc được -> None, giữ size cũ."""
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
        timer = threading.Timer(5, proc.kill)       # máy treo: không chờ mãi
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
        """Ảnh BGR đã chuẩn hoá về khung base, hoặc None nếu không chụp được."""
        t0 = time.perf_counter()
        self._fast_checked = False
        img = self.capture_raw()
        checked = self._fast_checked
        self._fast_checked = False
        if img is None or (not checked and img.max() < 10):
            return None
        self.last_raw = img
        w = self.frame_width = img.shape[1]
        interp = cv2.INTER_AREA if w > self.base[0] else cv2.INTER_LINEAR
        out = cv2.resize(img, self.base, interpolation=interp)
        self.last_capture_ms = (time.perf_counter() - t0) * 1000.0
        return out

    def content_width(self):
        """Độ rộng thật của ảnh bot thấy. Chụp qua cửa sổ (đang dùng, hoặc chưa chọn / đang chọn lại mà giả lập này chụp qua
        cửa sổ): độ rộng khung vẽ trong cửa sổ giả lập, cả khi ảnh vừa rồi là ảnh screencap (rộng hơn): cửa sổ nhỏ thì bot báo
        quá nhỏ một lần, như bản Steam, không lúc báo lúc không. Không thì độ rộng ảnh vừa chụp, chưa chụp thì độ phân giải
        ngang của máy."""
        if self._needs_window():
            width = getattr(self.grabber, 'native', (0, 0))[0] or self._window_width()
            if width:
                return width
        return self.frame_width or self.size[0]

    def _window_width(self):
        """Độ rộng khung vẽ trong cửa sổ giả lập, đo thẳng (chưa có cách chụp qua cửa sổ nào đang chạy); không đo được -> 0."""
        try:
            import emu_capture
            child = emu_capture.render_window(self.hwnd, self.size)
            return emu_capture.client_size(child)[0] if child else 0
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

    def click(self, bx, by, hold=0.0):
        """Bấm một lần. MaaTouch hỏng trước khi gửi được gì (TouchNotSent) thì bấm bằng input. Hỏng sau khi đã gửi thì không
        bấm lại (lần bấm có thể đã tới game): bot luôn xem lại màn hình trước khi bấm lại, và lần bấm Xác nhận refresh chỉ
        được bấm một lần."""
        x, y = self._to_device(bx, by)
        self._start_touch()
        if self.touch is not None:
            try:
                self.touch.tap(x, y, hold or TAP_HOLD)
                return
            except TouchNotSent:            # chưa gửi gì: bấm bằng input
                self._drop_touch()
            except Exception:
                self._drop_touch()
                return
        self._input(f'tap {x} {y}')

    def wheel(self, bx, by, notches: int):
        """notches > 0: cuộn lên (vuốt xuống), < 0: cuộn xuống. Trên điện thoại cuộn bằng vuốt."""
        step = 60 * max(1, min(abs(notches), 5))
        by1 = by + step if notches > 0 else by - step
        full_scroll = abs(notches) >= 5
        duration_ms = LDPLAYER_SCROLL_MS if self.emulator == 'LDPlayer' and full_scroll else SWIPE_MS
        touch_ms = FAST_TOUCH_SCROLL_MS if self.emulator in ('MuMu', 'BlueStacks', 'MEmu') and full_scroll else duration_ms
        self.drag(bx, by, max(0, min(self.base[1] - 1, by1)), duration_ms=duration_ms, touch_ms=touch_ms)

    def drag(self, bx, by0, by1, steps=15, *, duration_ms=SWIPE_MS, touch_ms=None):
        """Vuốt dọc theo thời gian chỉ định, mặc định 600 ms."""
        x, y0 = self._to_device(bx, by0)
        _, y1 = self._to_device(bx, by1)
        self._start_touch()
        if self.touch is not None:
            try:
                self.touch.swipe(x, y0, x, y1, duration_ms if touch_ms is None else touch_ms)
                return
            except Exception:               # vuốt lại không sao: bot xem vị trí danh sách sau mỗi lần cuộn
                self._drop_touch()
        self._input(f'swipe {x} {y0} {x} {y1} {duration_ms}')

    def drag_h(self, bx0, bx1, by, steps=20, *, move_ms=400, hold_ms=150):
        """Kéo ngang trên khung chuẩn từ bx0 tới bx1 ở độ cao by trong `move_ms`, giữ yên `hold_ms` rồi mới nhả để danh
        sách không trôi quá đà (cùng tên và nhịp với GameWindow.drag_h bản Steam của Idle Forge; `steps` chỉ để cùng chữ
        ký). Giống click(): MaaTouch hỏng trước khi gửi được gì (TouchNotSent) thì kéo bằng input (không giữ được trước
        khi nhả, có thể trôi xa hơn); hỏng sau khi đã gửi thì không kéo lại (kéo ngang 2 lần làm bỏ qua thẻ)."""
        x0, y = self._to_device(bx0, by)
        x1, _ = self._to_device(bx1, by)
        self._start_touch()
        if self.touch is not None:
            try:
                self.touch.swipe(x0, y, x1, y, move_ms, hold=hold_ms / 1000)
                return
            except TouchNotSent:            # chưa gửi gì: kéo bằng input
                self._drop_touch()
            except Exception:
                self._drop_touch()
                return
        self._input(f'swipe {x0} {y} {x1} {y} {move_ms + hold_ms}')

    def cursor_on_game(self):
        """Vị trí chuột thật nếu nó đang nằm trên cửa sổ giả lập, ngược lại None."""
        import steam_window
        return steam_window.cursor_on_window(self.hwnd)

    def is_topmost(self):
        import steam_window
        return steam_window.is_topmost(self.hwnd)

    def set_topmost(self, on):
        import steam_window
        return steam_window.set_topmost(self.hwnd, on, check=False)

    # ---------------------------------------------------------- phiên adb shell mở sẵn
    def shell(self, command, timeout=10):
        """Chạy một lệnh trong phiên adb shell mở sẵn và chờ nó xong. Chỉ gửi lại khi chưa gửi được (phiên đã đóng). Đã gửi
        mà không thấy báo xong thì báo lỗi, không gửi lần hai: lệnh có thể đã chạy, và một lần bấm Xác nhận refresh gửi hai
        lần là hai lần refresh."""
        for attempt in (1, 2):
            if self._shell is None or self._shell.poll() is not None:
                self._open_shell()
            mark = f'__done_{time.monotonic_ns()}__'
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
                if line is None:            # phiên shell đã đóng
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
        """Đóng mọi thứ đã mở cho máy đang chọn: MaaTouch (dừng cả tiến trình trong máy), cách chụp nhanh, phiên adb shell.
        Sau đó đối tượng chỉ còn chụp bằng screencap và bấm bằng input, không tự mở lại gì: một luồng còn dùng nó (vd. Quét
        thử khi bấm Tìm lại) không mở thêm thứ mà không ai đóng. find() / select() mới cho chọn lại cách chụp / bấm."""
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
    """Giả lập chụp qua cửa sổ (MEmu) đang thu nhỏ: mở lại không lấy focus, chờ tối đa 2 giây cho cửa sổ hiện lại,
    rồi chờ thêm cho giả lập vẽ lại khung hình (cửa sổ thu nhỏ thì không chụp được)."""
    win.restore_no_focus()
    if on_restored:
        on_restored()
    end = time.time() + 2.0
    while win.minimized() and time.time() < end:
        time.sleep(0.1)
    time.sleep(0.5)
