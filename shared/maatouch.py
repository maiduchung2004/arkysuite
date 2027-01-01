"""MaaTouch (github.com/MaaAssistantArknights/MaaTouch, Apache-2.0; file and licence in maatouch/). Lines:
'd <id> <x> <y> <pressure>', 'm ...', 'u <id>', 'c' = commit. It integer-divides pressure by 255 (<255 is 0).
Version 1.1.0 prints a fixed 255 after '$', not the pid: take the pid from the shell."""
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
PRESS_POLL = 0.05
SYNC_CHUNK = 64 * 1024
DRAIN_READS = 16


def push(serial, adb, local=LOCAL, remote=REMOTE, timeout=5.0):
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
    """Failing before anything of a tap / swipe is sent -> TouchNotSent; from the first write on -> AdbError, never
    resent (it may have reached the game). Coordinates are device pixels; size is (width, height)."""

    def __init__(self, serial, sock, size):
        self.serial, self.size, self.pid = serial, size, None
        self._sock = sock
        self._lock = threading.Lock()
        self._closing = threading.Lock()
        self._closed = False

    @classmethod
    def start(cls, serial, adb, size, timeout=5.0):
        """The reported screen size must equal `size` (of the screencap), else ValueError.
        On failure leave no connection open and no MaaTouch running on the device."""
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
        """Also drains MaaTouch's output (Java errors) so its pipe does not fill up."""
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

    def tap(self, x, y, hold=0.03, before_down=None):
        """`before_down()` runs right before the first write; if it raises, nothing was sent."""
        x, y = self._clamp(x, y)
        with self._lock:
            self._check()
            if before_down:
                before_down()
            self._send(b'd 0 %d %d %d\nc\n' % (x, y, PRESSURE))
            time.sleep(max(0.0, hold))
            self._send(b'u 0\nc\n')

    def press(self, x, y, secs, done, before_down=None):
        """Finger down for `secs` or until `done()`; it always goes up, also when `done()` raises."""
        x, y = self._clamp(x, y)
        with self._lock:
            self._check()
            if before_down:
                before_down()
            deadline = time.monotonic() + secs
            try:
                self._send(b'd 0 %d %d %d\nc\n' % (x, y, PRESSURE))
                while time.monotonic() < deadline and not done():
                    time.sleep(PRESS_POLL)
            finally:
                self._send(b'u 0\nc\n')

    def swipe(self, x0, y0, x1, y1, ms=600):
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
            self._send(b'm 0 %d %d %d\nc\nu 0\nc\n' % (x1, y1, PRESSURE))

    def _alive(self):
        """Non-blocking MSG_PEEK probe, only if the lock is free at once: another thread's _check may have just drained
        the data, and recv would block for the socket timeout. If it cannot probe, treat as dead (no kill)."""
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
        """KILL only if the stream was alive when closing began: if dead, MaaTouch already exited and its pid may now
        belong to another process. Safe to call repeatedly, never raises."""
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
