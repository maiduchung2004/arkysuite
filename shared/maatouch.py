"""MaaTouch (github.com/MaaAssistantArknights/MaaTouch, Apache-2.0; file và giấy phép trong thư mục maatouch/): chương trình
Java nhỏ chạy trong máy bằng app_process, nhận lệnh chạm kiểu minitouch qua stdin và tạo sự kiện chạm ngay trong máy. Mỗi
lần bấm chỉ là vài byte trên một luồng mở sẵn, không phải mở một tiến trình `input` mới trong máy như lệnh input tap.
- Đẩy file đi kèm vào /data/local/tmp/arkysuite-maatouch (tên riêng: không ghi đè bản của tool khác) qua dịch vụ sync: của
  adb server (AOSP packages/modules/adb/docs/dev/sync.md); không được thì `adb push`.
- Chạy trên một luồng exec: mở suốt. MaaTouch in '^ <số ngón> <rộng> <cao> <lực>' (rộng x cao: màn hình theo chiều xoay lúc
  mở) rồi '$ 255': bản 1.1.0 in số 255 cố định, không phải pid (App.getGreeting), nên pid lấy từ shell (xem COMMAND).
- Lệnh, mỗi lệnh một dòng: 'd <ngón> <x> <y> <lực>' chạm, 'm ...' di, 'u <ngón>' nhả, 'c' thực hiện các lệnh đã gửi.
  MaaTouch chia nguyên lực cho 255 (InputThread), nên lực dưới 255 thành 0."""
import os
import select
import socket
import stat
import struct
import threading
import time

import adb_game

LOCAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'maatouch', 'maatouch')
REMOTE = '/data/local/tmp/arkysuite-maatouch'
COMMAND = f'echo pid $$; export CLASSPATH={REMOTE}; exec app_process / com.shxyke.MaaTouch.App'
KILL = r"tr '\0' ' ' </proc/{pid}/cmdline | grep -q com.shxyke.MaaTouch && kill {pid}"
PRESSURE = 255
MOVE_EVERY = 0.01
SYNC_CHUNK = 64 * 1024
DRAIN_READS = 16


def push(serial, adb, local=LOCAL, remote=REMOTE, timeout=5.0):
    """Đẩy file `local` vào máy ở `remote` qua dịch vụ sync: của adb server; máy / server từ chối thì `adb -s <serial> push`
    (khi có `adb`). Không có adb server -> AdbServerDown, không mở adb.exe. Lỗi -> AdbError / OSError."""
    with open(local, 'rb') as f:
        data = f.read()
    try:
        _sync_send(serial, data, remote, int(os.path.getmtime(local)) & 0xFFFFFFFF, timeout)
    except adb_game.AdbServerDown:
        raise
    except (adb_game.AdbError, OSError):
        if not adb:
            raise
        adb_game.run_adb(adb, '-s', serial, 'push', local, remote)


def _sync_send(serial, data, remote, mtime, timeout):
    """SEND '<đường dẫn>,<mode>', các gói DATA, DONE <mtime>; máy trả OKAY (hoặc FAIL + lý do) rồi QUIT. Mỗi gói là 4 byte
    tên + 4 byte độ dài (little-endian), rồi nội dung."""
    sock = adb_game.adb_open(serial, 'sync:', timeout)
    try:
        spec = f'{remote},{stat.S_IFREG | 0o644}'.encode('utf-8')
        packets = [b'SEND' + struct.pack('<I', len(spec)) + spec]
        for i in range(0, len(data), SYNC_CHUNK):
            chunk = data[i:i + SYNC_CHUNK]
            packets.append(b'DATA' + struct.pack('<I', len(chunk)) + chunk)
        packets.append(b'DONE' + struct.pack('<I', mtime))
        sock.sendall(b''.join(packets))
        reply = adb_game.read_exactly(sock, 8)
        if reply[:4] == b'FAIL':
            reason = adb_game.read_exactly(sock, struct.unpack('<I', reply[4:])[0]).decode('utf-8', 'replace')
            raise adb_game.AdbError('adb sync: ' + reason)
        if reply[:4] != b'OKAY':
            raise adb_game.AdbError(f'adb sync: unexpected reply {reply[:4]!r}')
        sock.sendall(b'QUIT' + struct.pack('<I', 0))
    finally:
        sock.close()


class MaaTouch:
    """MaaTouch đang chạy trong máy `serial`: bấm / vuốt theo điểm ảnh của máy. Hỏng trước khi gửi được gì của lần bấm / vuốt
    (đã đóng, luồng đã đóng / bị reset) -> TouchNotSent; hỏng từ lần ghi đầu trở đi -> AdbError, không bao giờ tự gửi lại
    (lần bấm có thể đã tới game): bên gọi tự quyết. pid: tiến trình MaaTouch trong máy, size: (rộng, cao) màn hình."""

    def __init__(self, serial, sock, size):
        self.serial, self.size, self.pid = serial, size, None
        self._sock = sock
        self._lock = threading.Lock()
        self._closing = threading.Lock()
        self._closed = False

    @classmethod
    def start(cls, serial, adb, size, timeout=5.0):
        """Đẩy file MaaTouch vào máy, chạy nó trên một luồng exec: mở suốt và đọc dòng đầu trong `timeout` giây. Cỡ màn hình
        MaaTouch báo phải đúng bằng `size` (cỡ ảnh screencap), không thì ValueError. Lỗi -> AdbError / OSError / ValueError,
        không để lại kết nối nào, cũng không để MaaTouch chạy trong máy."""
        push(serial, adb, timeout=timeout)
        sock = adb_game.adb_open(serial, 'exec:' + COMMAND, timeout)
        touch = cls(serial, sock, tuple(size))
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            w, h = touch._read_header(timeout)
            if (w, h) != touch.size:
                raise ValueError(f'MaaTouch: screen {w}x{h}, screenshot {touch.size[0]}x{touch.size[1]}')
            sock.settimeout(timeout)
        except BaseException:
            touch.close()
            raise
        return touch

    def _read_header(self, timeout):
        """Đọc tới khi có pid (dòng 'pid <số>' của shell), '^ <số ngón> <rộng> <cao> <lực>' và '$ ...' của MaaTouch, bỏ qua
        dòng lạ ('v 1'...). Trả về (rộng, cao). Quá `timeout` giây / luồng đóng trước -> AdbError."""
        deadline = time.monotonic() + timeout
        buf, size, done, other = b'', None, False, []
        while True:
            while b'\n' in buf:
                line, buf = buf.split(b'\n', 1)
                parts = line.decode('utf-8', 'replace').split()
                if parts[:1] == ['pid'] and len(parts) == 2 and self.pid is None:
                    self.pid = int(parts[1])
                elif parts[:1] == ['^'] and len(parts) >= 4:
                    size = int(parts[2]), int(parts[3])
                elif parts[:1] == ['$']:
                    done = True
                elif parts:
                    other.append(' '.join(parts))
            if self.pid is not None and size and done:
                return size
            left = deadline - time.monotonic()
            if left <= 0:
                raise adb_game.AdbError(f'MaaTouch: no header in {timeout} s')
            self._sock.settimeout(left)
            try:
                chunk = self._sock.recv(4096)
            except socket.timeout:
                raise adb_game.AdbError(f'MaaTouch: no header in {timeout} s') from None
            if not chunk:
                raise adb_game.AdbError('MaaTouch: stream closed' + (f' ({other[-1][:200]})' if other else ''))
            buf += chunk

    def _check(self):
        """Trước mỗi lần bấm / vuốt: đã đóng / luồng đã đóng / bị reset (MaaTouch thoát, adb server tắt...) -> TouchNotSent,
        chưa gửi gì. Đọc bỏ những gì MaaTouch in ra (lỗi Java...) để ống ra của nó không đầy."""
        if self._closed:
            raise adb_game.TouchNotSent('MaaTouch: closed')
        try:
            for _ in range(DRAIN_READS):
                if not select.select([self._sock], [], [], 0)[0]:
                    return
                if not self._sock.recv(1 << 16):
                    raise adb_game.TouchNotSent('MaaTouch: stream closed')
        except OSError as e:
            raise adb_game.TouchNotSent(f'MaaTouch: {e}') from None

    def _send(self, data):
        try:
            self._sock.sendall(data)
        except OSError as e:
            raise adb_game.AdbError(f'MaaTouch: {e}') from None

    def _clamp(self, x, y):
        w, h = self.size
        return min(max(int(round(x)), 0), w - 1), min(max(int(round(y)), 0), h - 1)

    def tap(self, x, y, hold=0.03):
        """Bấm (x, y) (điểm ảnh của máy, kẹp trong màn hình): chạm, giữ `hold` giây rồi nhả. Trả về khi đã gửi lệnh nhả."""
        x, y = self._clamp(x, y)
        with self._lock:
            self._check()
            self._send(b'd 0 %d %d %d\nc\n' % (x, y, PRESSURE))
            time.sleep(max(0.0, hold))
            self._send(b'u 0\nc\n')

    def swipe(self, x0, y0, x1, y1, ms=600, hold=0.0):
        """Vuốt như lệnh `input swipe`: chạm ở điểm đầu, di theo đường thẳng (mỗi ~10 ms, vị trí theo thời gian thật), lần di
        cuối đúng điểm cuối rồi nhả ngay, hoặc giữ yên ở điểm cuối `hold` giây rồi mới nhả (kéo mà không bị trôi tiếp: danh
        sách dừng đúng chỗ thả tay). Trả về khi đã gửi lệnh nhả."""
        x0, y0 = self._clamp(x0, y0)
        x1, y1 = self._clamp(x1, y1)
        duration = max(0, ms) / 1000
        with self._lock:
            self._check()
            self._send(b'd 0 %d %d %d\nc\n' % (x0, y0, PRESSURE))
            t0 = time.perf_counter()
            while True:
                left = t0 + duration - time.perf_counter()
                if left <= 0:
                    break
                time.sleep(min(MOVE_EVERY, left))
                a = (time.perf_counter() - t0) / duration
                if a >= 1:
                    break
                self._send(b'm 0 %d %d %d\nc\n' % (round(x0 + (x1 - x0) * a), round(y0 + (y1 - y0) * a), PRESSURE))
            if hold > 0:
                self._send(b'm 0 %d %d %d\nc\n' % (x1, y1, PRESSURE))
                time.sleep(hold)
                self._send(b'u 0\nc\n')
            else:
                self._send(b'm 0 %d %d %d\nc\nu 0\nc\n' % (x1, y1, PRESSURE))

    def _alive(self):
        """Luồng MaaTouch còn sống không, không chờ: chưa có gì để đọc / có dữ liệu -> còn; đọc thử (MSG_PEEK: không lấy dữ
        liệu ra) được b'' (MaaTouch đã thoát) / lỗi (luồng bị reset) -> đã chết. Chỉ đọc thử khi giữ được khoá ngay: lần bấm
        ở luồng khác có thể vừa đọc bỏ hết (_check), recv lúc đó chờ tới hết thời hạn của socket. Không đọc thử được -> coi
        như đã chết (không kill: MaaTouch tự thoát khi luồng đóng)."""
        locked = self._lock.acquire(blocking=False)
        try:
            if not select.select([self._sock], [], [], 0)[0]:
                return True
            return locked and self._sock.recv(1, socket.MSG_PEEK) != b''
        except OSError:
            return False
        finally:
            if locked:
                self._lock.release()

    def close(self):
        """Đóng luồng (MaaTouch đọc hết stdin thì tự thoát), rồi dừng MaaTouch cho chắc (KILL) nếu lúc bắt đầu đóng luồng còn
        sống: luồng đã chết thì MaaTouch đã thoát từ trước, pid có thể đã thuộc tiến trình khác. Gọi nhiều lần được, không
        bao giờ báo lỗi. Lần bấm / vuốt đang dở ở luồng khác dừng ở lần ghi kế tiếp (AdbError)."""
        with self._closing:
            if self._closed:
                return
            self._closed = True
        alive = self._alive()
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        with self._lock:
            try:
                self._sock.close()
            except OSError:
                pass
        if alive and self.pid is not None:
            try:
                adb_game.adb_exec(self.serial, KILL.format(pid=self.pid), timeout=2)
            except Exception:
                pass
