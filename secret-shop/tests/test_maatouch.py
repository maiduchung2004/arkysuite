"""MaaTouch (shared/maatouch.py): file đi kèm, đẩy file qua dịch vụ sync:, đọc dòng đầu, lệnh bấm / vuốt, luồng hỏng, đóng.
adb server giả (_adb_fake) đóng vai máy + MaaTouch: không chạy adb.exe (run_adb giả), không kết nối adb server hay giả lập
thật (_common chặn adb_open; chỉ trong on_device mới trỏ adb_open thật vào cổng của server giả)."""
import hashlib
import os
import select
import socket
import stat
import struct
import sys
import tempfile
import threading
import time
import zipfile

from _common import report      # trước mọi thứ có thể chạm adb: _common thay adb_game.adb_open bằng hàm báo không có server
import adb_game  # noqa: I001
import maatouch
from _adb_fake import FakeAdbServer, fail, okay

SERIAL = 'emulator-5554'
PID = 4321
GREETING = b'^ 10 1920 1080 255\n$ 255\n'          # như MaaTouch 1.1.0 (App.getGreeting): '$ 255' không phải pid
# Lệnh dừng MaaTouch mà close() gửi, viết nguyên văn (không lấy từ maatouch.py): chỉ kill khi pid vẫn là MaaTouch
KILL = "tr '\\0' ' ' </proc/%d/cmdline | grep -q com.shxyke.MaaTouch && kill %d" % (PID, PID)


def recv_exactly(conn, n):
    buf = b''
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise OSError('closed')
        buf += chunk
    return buf


def wait_until(cond, secs=1.0):
    end = time.monotonic() + secs
    while not cond() and time.monotonic() < end:
        time.sleep(0.005)
    return cond()


class FakeDevice:
    """Máy giả sau adb server giả: nhận file qua sync: (trả OKAY, hoặc FAIL nếu `sync_fail`), chạy MaaTouch giả (gửi `parts`
    như shell + MaaTouch in ra, ghi lại từng dòng lệnh kèm thời điểm nhận), ghi lại nguyên văn mọi lệnh exec: khác (kills:
    lệnh dừng MaaTouch)."""

    def __init__(self, parts=(b'pid %d\n' % PID, GREETING), sync_fail=False, reset=False):
        self.parts, self.sync_fail, self.reset = parts, sync_fail, reset
        self.files, self.packets, self.mtime, self.quit = {}, [], None, False
        self.lines, self.raw, self.kills, self.starts = [], b'', [], 0
        self.hangup = threading.Event()         # đặt -> MaaTouch giả "chết": đóng luồng (reset: đóng kiểu reset, RST)
        self.ended = threading.Event()          # luồng MaaTouch đã đóng (bên gọi đóng, hoặc hangup)

    def __call__(self, service, conn):
        if service == 'sync:':
            okay(conn)
            self.sync(conn)
        elif service == 'exec:' + maatouch.COMMAND:
            okay(conn)
            self.run(conn)
        elif service.startswith('exec:'):
            okay(conn)
            self.kills.append(service[len('exec:'):])
        else:
            fail(conn, 'unexpected service')

    def sync(self, conn):
        def packet():
            head = recv_exactly(conn, 8)
            return head[:4], struct.unpack('<I', head[4:])[0]
        kind, n = packet()
        path, mode = recv_exactly(conn, n).decode().rsplit(',', 1)
        data = b''
        while True:
            kind, n = packet()
            if kind != b'DATA':
                break
            self.packets.append(n)
            data += recv_exactly(conn, n)
        self.mtime = n if kind == b'DONE' else None
        if self.sync_fail:
            msg = b"couldn't create file: Read-only file system"
            conn.sendall(b'FAIL' + struct.pack('<I', len(msg)) + msg)
            return
        self.files[path] = (data, int(mode))
        conn.sendall(b'OKAY' + struct.pack('<I', 0))
        self.quit = packet() == (b'QUIT', 0)

    def run(self, conn):
        self.starts += 1
        buf = b''
        try:
            for i, part in enumerate(self.parts):       # gửi từng mảnh: dòng đầu có thể tới làm nhiều lần
                if i:
                    time.sleep(0.01)
                conn.sendall(part)
            conn.settimeout(0.02)                       # sau mảnh cuối đọc ngay: thời điểm nhận lệnh đầu không bị trễ
            while not self.hangup.is_set():
                try:
                    data = conn.recv(4096)
                except socket.timeout:
                    continue
                if not data:
                    return
                now = time.perf_counter()
                self.raw += data
                buf += data
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    self.lines.append((now, line.decode()))
            if self.reset:                              # đóng kiểu reset (Windows: linger bật, 0 giây -> RST thay vì FIN)
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('HH', 1, 0))
        finally:
            self.ended.set()


def on_device(device, fn):
    """fn(srv) với adb server giả đóng vai `device`: chỉ trong lúc này adb_open thật trỏ vào cổng của server giả. Sau đó (kể
    cả khi lỗi) trả lại hàm chặn của _common trước, rồi mới trả lại cổng cũ."""
    with FakeAdbServer(device) as srv:
        old_open, old_port = adb_game.adb_open, adb_game.ADB_PORT
        adb_game.ADB_PORT = srv.port
        adb_game.adb_open = adb_game.real_adb_open
        try:
            return fn(srv)
        finally:
            adb_game.adb_open = old_open
            adb_game.ADB_PORT = old_port


def start(timeout=5.0):
    return maatouch.MaaTouch.start(SERIAL, None, (1920, 1080), timeout=timeout)


def attempts(touch):
    """Một lần bấm rồi một lần vuốt: mỗi lần 'sent' hoặc '<tên lỗi>: <lỗi>' (TouchNotSent, AdbError...)."""
    out = []
    for act in (lambda: touch.tap(20, 20), lambda: touch.swipe(1, 1, 2, 2, 50)):
        try:
            act()
            out.append('sent')
        except adb_game.AdbError as e:
            out.append(f'{type(e).__name__}: {e}')
    return out


def died(reset=False, then=None):
    """MaaTouch giả chết ngay sau khi mở (luồng đóng: FIN; reset: luồng bị reset, RST), rồi then(touch) nếu có, rồi close().
    Trả về (kết quả then, các yêu cầu exec: adb server giả nhận được, máy giả)."""
    dev = FakeDevice(reset=reset)

    def run(srv):
        touch = start()
        try:
            dev.hangup.set()
            dev.ended.wait(1)
            time.sleep(0.05)                        # FIN / RST tới nơi
            out = then(touch) if then else None
        finally:
            touch.close()
        return out, [r for r in srv.requests if r.startswith('exec:')]
    out, execs = on_device(dev, run)
    return out, execs, dev


class BrokenWrites:
    """Socket thật của MaaTouch nhưng lần ghi nào cũng lỗi (luồng bị reset đúng lúc ghi): lúc kiểm tra trước lần bấm, luồng
    vẫn tốt (không có gì để đọc)."""

    def __init__(self, sock):
        self.sock = sock

    def sendall(self, data):
        raise ConnectionResetError(10054, 'reset while writing')

    def __getattr__(self, name):
        return getattr(self.sock, name)


def main():
    if adb_game.adb_open is adb_game.real_adb_open:
        print('  FAIL  adb_open is not blocked: stop (never talk to the real adb server)')
        return False
    results, pushes, state = [], [], {'fail': False}

    def fake_run_adb(adb, *args, timeout=10, binary=False):        # không bao giờ chạy adb.exe thật
        pushes.append((adb, *args))
        if state['fail']:
            raise adb_game.AdbError('adb push failed')
        return ''
    real_run = adb_game.run_adb
    adb_game.run_adb = fake_run_adb
    try:
        # 1. file đi kèm: zip có classes.dex chứa lớp khởi chạy, giấy phép Apache 2.0, README ghi đúng SHA-256
        folder = os.path.dirname(maatouch.LOCAL)
        with open(maatouch.LOCAL, 'rb') as f:
            bundled = f.read()
        with zipfile.ZipFile(maatouch.LOCAL) as z:
            dex = z.read('classes.dex')
        with open(os.path.join(folder, 'LICENSE'), encoding='utf-8') as f:
            lic = f.read()
        with open(os.path.join(folder, 'README.md'), encoding='utf-8') as f:
            readme = f.read()
        digest = hashlib.sha256(bundled).hexdigest()
        results.append(('file đi kèm: zip có classes.dex chứa com.shxyke.MaaTouch.App (lớp trong COMMAND), LICENSE Apache 2.0, '
                        'README ghi đúng SHA-256', dex.startswith(b'dex\n') and b'Lcom/shxyke/MaaTouch/App;' in dex
                        and maatouch.COMMAND.endswith(' app_process / com.shxyke.MaaTouch.App')
                        and 'Apache License' in lic and 'Version 2.0, January 2004' in lic and digest in readme,
                        f'{len(bundled)} byte, {digest[:16]}'))

        # 2. mở: đẩy file qua sync: (đúng từng byte), chạy MaaTouch, dòng đầu tới làm nhiều mảnh, có 'v 1' / dòng lạ trước
        dev = FakeDevice(parts=(b'pid %d\nv 1\nWARNING: linker: unused DT entry\n^ 10 19' % PID, b'20 1080 255\n$ 2', b'55\n'))

        def run(srv):
            touch = start()
            try:
                return touch.pid, touch.size, list(srv.requests)
            finally:
                touch.close()
        pid, size, reqs = on_device(dev, run)
        data, mode = dev.files.get(maatouch.REMOTE, (b'', 0))
        results.append(('mở: đẩy đúng từng byte file đi kèm vào /data/local/tmp/arkysuite-maatouch (DATA <= 64 KiB, DONE = '
                        'mtime, QUIT), rồi mới chạy MaaTouch', data == bundled and stat.S_ISREG(mode)
                        and mode & 0o444 == 0o444 and dev.quit and all(n <= 65536 for n in dev.packets)
                        and dev.mtime == int(os.path.getmtime(maatouch.LOCAL))
                        and reqs[:4] == ['host:transport:' + SERIAL, 'sync:', 'host:transport:' + SERIAL,
                                         'exec:' + maatouch.COMMAND], f'{len(data)} byte, mode {oct(mode)}'))
        results.append(("dòng đầu tới làm nhiều mảnh, có 'v 1' / dòng lạ trước -> cỡ 1920x1080, pid của shell (không lấy "
                        "'$ 255' của MaaTouch)", pid == PID and size == (1920, 1080) and dev.kills == [KILL],
                        f'pid {pid}, size {size}, kills {dev.kills}'))

        # 3. file lớn: gói DATA tối đa 64 KiB, ghép lại đúng
        blob = os.urandom(200_000)
        dev = FakeDevice()
        with tempfile.TemporaryDirectory() as tmp:
            big = os.path.join(tmp, 'big.bin')
            with open(big, 'wb') as f:
                f.write(blob)
            on_device(dev, lambda srv: maatouch.push(SERIAL, None, local=big, remote='/data/local/tmp/big'))
        results.append(('đẩy file 200 KB: ba gói DATA 64 KiB + phần còn lại, ghép lại đúng',
                        dev.packets == [65536, 65536, 65536, 200_000 - 3 * 65536]
                        and dev.files.get('/data/local/tmp/big', (b'',))[0] == blob, str(dev.packets)))

        # 4. sync: bị từ chối -> adb push (adb.exe giả); không có adb -> AdbError; adb push cũng lỗi -> không chạy MaaTouch
        dev = FakeDevice(sync_fail=True)

        def run(srv):
            maatouch.push(SERIAL, 'no-such-adb.exe')
            try:
                maatouch.push(SERIAL, None)
                no_adb = 'pushed'
            except adb_game.AdbError as e:
                no_adb = str(e)
            state['fail'] = True
            try:
                maatouch.MaaTouch.start(SERIAL, 'no-such-adb.exe', (1920, 1080)).close()
                started = 'started'
            except adb_game.AdbError as e:
                started = str(e)
            finally:
                state['fail'] = False
            return no_adb, started
        no_adb, started = on_device(dev, run)
        results.append(('sync: bị từ chối -> adb -s <máy> push <file> <đích>; không có adb -> AdbError kèm lý do; adb push '
                        'cũng lỗi -> AdbError, không chạy MaaTouch',
                        pushes[:1] == [('no-such-adb.exe', '-s', SERIAL, 'push', maatouch.LOCAL, maatouch.REMOTE)]
                        and len(pushes) == 2 and 'Read-only file system' in no_adb and started == 'adb push failed'
                        and dev.starts == 0, f'{no_adb} / {started}'))

        # 4b. không có adb server (hàm chặn của _common) -> AdbServerDown, không mở adb.exe để đẩy file (MaaTouch cũng cần
        #     server), nên lớp chặn của test đủ giữ máy thật an toàn
        pushes.clear()
        down = []
        for act in (lambda: maatouch.push(SERIAL, 'no-such-adb.exe'),
                    lambda: maatouch.MaaTouch.start(SERIAL, 'no-such-adb.exe', (1920, 1080)).close()):
            try:
                act()
                down.append('ran')
            except adb_game.AdbServerDown:
                down.append('down')
        results.append(('không có adb server -> đẩy file / mở MaaTouch báo AdbServerDown, không chạy adb push',
                        down == ['down', 'down'] and pushes == [], f'{down} {pushes}'))

        # 5. MaaTouch báo cỡ màn hình khác cỡ ảnh chụp -> ValueError, đóng luồng, dừng MaaTouch
        dev = FakeDevice(parts=(b'pid %d\n^ 10 1080 1920 255\n$ 255\n' % PID,))

        def run(srv):
            try:
                start().close()
                return 'started'
            except ValueError as e:
                return str(e)
        got = on_device(dev, run)
        results.append(('MaaTouch báo 1080x1920, ảnh chụp 1920x1080 -> ValueError, đóng luồng, kill <pid của shell>',
                        got.startswith('MaaTouch: screen 1080x1920') and dev.ended.wait(1) and dev.kills == [KILL],
                        f'{got}; kills {dev.kills}'))

        # 6. không có dòng đầu trong thời hạn -> AdbError, đóng luồng, dừng MaaTouch; luồng đóng trước dòng đầu -> AdbError
        #    kèm dòng máy in ra, không kill (chưa biết pid)
        dev = FakeDevice(parts=(b'pid %d\nv 1\n' % PID,))

        def run(srv):
            t0 = time.perf_counter()
            try:
                start(timeout=0.3).close()
                return 'started', 0
            except adb_game.AdbError as e:
                return str(e), time.perf_counter() - t0
        late, spent = on_device(dev, run)
        dead = FakeDevice(parts=(b'Aborted\n',))
        dead.hangup.set()

        def run(srv):
            try:
                start().close()
                return 'started'
            except adb_game.AdbError as e:
                return str(e)
        aborted = on_device(dead, run)
        results.append(('không có dòng đầu trong 0,3 giây -> AdbError, đóng luồng, kill; luồng đóng trước dòng đầu -> AdbError '
                        'kèm dòng cuối ("Aborted"), không kill', late.startswith('MaaTouch: no header')
                        and 0.25 < spent < 1.5 and dev.ended.wait(1) and dev.kills == [KILL]
                        and aborted == 'MaaTouch: stream closed (Aborted)' and dead.kills == [],
                        f'{late} ({spent:.2f}s); {aborted}'))

        # 7. bấm: đúng từng byte, giữ đúng thời gian, kẹp trong màn hình, trả về khi đã gửi lệnh nhả
        dev = FakeDevice()

        def run(srv):
            touch = start()
            try:
                touch.tap(960, 540)
                wait_until(lambda: len(dev.lines) >= 4)
                first = dev.raw
                t0 = time.perf_counter()
                touch.tap(5000, -20, hold=0.12)
                t1 = time.perf_counter()
                wait_until(lambda: len(dev.lines) >= 8)
                return first, t0, t1
            finally:
                touch.close()
        first, t0, t1 = on_device(dev, run)
        times, lines = [t for t, _ in dev.lines], [ln for _, ln in dev.lines]
        holds = (times[2] - times[0], times[6] - times[4]) if len(times) >= 8 else (0, 0)
        results.append(("bấm (960, 540) -> đúng 'd 0 960 540 255\\nc\\nu 0\\nc\\n' (lực 255: MaaTouch chia nguyên cho 255, "
                        "50 thành 0), giữ ~30 ms", first == b'd 0 960 540 255\nc\nu 0\nc\n' and 0.025 <= holds[0] <= 0.1,
                        f'{holds[0] * 1000:.1f} ms'))
        results.append(('bấm (5000, -20) giữ 0,12 giây -> kẹp vào (1919, 0), giữ ~120 ms, trả về ngay sau khi gửi lệnh nhả',
                        lines[4:] == ['d 0 1919 0 255', 'c', 'u 0', 'c'] and 0.115 <= holds[1] <= 0.2
                        and t1 - t0 >= 0.12 and times[0 if len(times) < 8 else 6] <= t1 + 0.05,
                        f'{holds[1] * 1000:.1f} ms, tap() {(t1 - t0) * 1000:.0f} ms'))

        # 8. vuốt: chạm điểm đầu, di theo thời gian thật (~10 ms một lần, toạ độ đi một chiều), lần di cuối đúng điểm cuối,
        #    nhả ngay; tổng ~ms. ms = 0 -> chạm, di tới điểm cuối, nhả
        dev = FakeDevice()

        def run(srv):
            touch = start()
            try:
                t0 = time.perf_counter()
                touch.swipe(100, 900, 100, 300, 300)
                spent = time.perf_counter() - t0
                wait_until(lambda: ['u 0', 'c'] == [ln for _, ln in dev.lines[-2:]])
                lines = list(dev.lines)
                dev.lines.clear()
                touch.swipe(10, 10, 50, 50, 0)
                wait_until(lambda: len(dev.lines) >= 6)
                return spent, lines, [ln for _, ln in dev.lines]
            finally:
                touch.close()
        spent, lines, quick = on_device(dev, run)
        texts = [ln for _, ln in lines]
        cmds = [(t, ln) for t, ln in lines if ln != 'c']
        moves = [(t, ln.split()) for t, ln in cmds[1:-2] if ln.startswith('m ')]
        ys = [int(p[3]) for _, p in moves]
        gaps = sorted(b[0] - a[0] for a, b in zip(moves, moves[1:]))
        total = cmds[-1][0] - cmds[0][0] if cmds else 0
        results.append(('vuốt (100, 900) -> (100, 300) trong 300 ms: chạm đầu, di ~10 ms một lần đi một chiều, di cuối đúng '
                        'điểm cuối, nhả ngay, mỗi lệnh có c', len(cmds) >= 4 and cmds[0][1] == 'd 0 100 900 255'
                        and cmds[-2][1] == 'm 0 100 300 255' and cmds[-1][1] == 'u 0' and len(moves) == len(cmds) - 3
                        and len(moves) >= 10 and all(p[2] == '100' and p[4] == '255' for _, p in moves)
                        and all(900 >= a >= b >= 300 for a, b in zip(ys, ys[1:])) and ys[0] < 900
                        and 0.007 <= gaps[len(gaps) // 2] <= 0.025 and cmds[-1][0] - cmds[-2][0] < 0.01
                        and texts[1::2] == ['c'] * (len(texts) // 2) and len(texts) % 2 == 0,
                        f'{len(moves)} lần di, cách nhau ~{gaps[len(gaps) // 2] * 1000:.1f} ms' if gaps else str(texts[:6])))
        results.append(('vuốt 300 ms: từ lúc chạm tới lúc nhả ~300 ms, swipe() trả về khi đã gửi lệnh nhả',
                        0.29 <= total <= 0.4 and 0.29 <= spent <= 0.4, f'{total * 1000:.0f} ms, swipe() {spent * 1000:.0f} ms'))
        results.append(('vuốt 0 ms -> chạm, di tới điểm cuối, nhả', quick == ['d 0 10 10 255', 'c', 'm 0 50 50 255', 'c',
                                                                       'u 0', 'c'], str(quick)))

        # 8b. kéo có giữ (Idle Forge kéo ngang danh sách thẻ): di tới điểm cuối, giữ yên `hold` giây rồi mới nhả
        dev = FakeDevice()

        def run(srv):
            touch = start()
            try:
                t0 = time.perf_counter()
                touch.swipe(700, 250, 300, 250, 100, hold=0.15)
                spent = time.perf_counter() - t0
                wait_until(lambda: ['u 0', 'c'] == [ln for _, ln in dev.lines[-2:]])
                return spent, list(dev.lines)
            finally:
                touch.close()
        spent, lines = on_device(dev, run)
        cmds = [(t, ln) for t, ln in lines if ln != 'c']
        texts = [ln for _, ln in lines]
        results.append(('kéo có giữ 0,15 s: di cuối đúng điểm cuối, nhả sau >= 150 ms, mỗi lệnh có c, swipe() trả về sau '
                        'khi nhả', len(cmds) >= 3 and cmds[0][1] == 'd 0 700 250 255' and cmds[-2][1] == 'm 0 300 250 255'
                        and cmds[-1][1] == 'u 0' and cmds[-1][0] - cmds[-2][0] >= 0.14     # giờ nhận ở máy giả: lệch ~ms
                        and texts[1::2] == ['c'] * (len(texts) // 2) and 0.25 <= spent <= 0.4,
                        f'giữ {(cmds[-1][0] - cmds[-2][0]) * 1000:.0f} ms, swipe() {spent * 1000:.0f} ms' if len(cmds) >= 2
                        else str(texts[:6])))

        # 9. hai luồng cùng bấm: mỗi lần bấm liền một khối (chạm, c, nhả, c), không xen lệnh của nhau
        dev = FakeDevice()

        def run(srv):
            touch = start()
            try:
                def taps(x):
                    for _ in range(15):
                        touch.tap(x, x, hold=0.002)
                threads = [threading.Thread(target=taps, args=(x,)) for x in (100, 200)]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join()
                wait_until(lambda: len(dev.lines) >= 120)
                return [ln for _, ln in dev.lines]
            finally:
                touch.close()
        got = on_device(dev, run)
        blocks = [got[i:i + 4] for i in range(0, len(got), 4)]
        results.append(('hai luồng cùng bấm 15 lần -> 30 khối chạm/c/nhả/c liền nhau, không xen nhau', len(got) == 120
                        and blocks.count(['d 0 100 100 255', 'c', 'u 0', 'c']) == 15
                        and blocks.count(['d 0 200 200 255', 'c', 'u 0', 'c']) == 15, f'{len(got)} dòng'))

        # 10. MaaTouch chết / luồng đóng giữa chừng -> lần bấm / vuốt sau báo AdbError, không mở lại, không gửi lại
        dev = FakeDevice()

        def run(srv):
            touch = start()
            try:
                touch.tap(10, 10)
                wait_until(lambda: len(dev.lines) >= 4)
                dev.hangup.set()
                dev.ended.wait(1)
                time.sleep(0.05)
                errors = []
                for act in (lambda: touch.tap(20, 20), lambda: touch.tap(30, 30), lambda: touch.swipe(1, 1, 2, 2, 50)):
                    try:
                        act()
                        errors.append(None)
                    except adb_game.AdbError as e:
                        errors.append(str(e))
                return errors, list(srv.requests)
            finally:
                touch.close()
        errors, reqs = on_device(dev, run)
        results.append(('luồng MaaTouch đóng giữa chừng -> mọi lần bấm / vuốt sau báo AdbError, không mở lại MaaTouch, '
                        'không đẩy lại file', all(errors) and reqs.count('exec:' + maatouch.COMMAND) == 1
                        and reqs.count('sync:') == 1 and [ln for _, ln in dev.lines] == ['d 0 10 10 255', 'c', 'u 0', 'c'],
                        str(errors)))

        # 11. đóng: hai lần không lỗi, đóng luồng, kill <pid> đúng một lần; bấm sau khi đóng -> AdbError. adb server đã tắt
        #     lúc đóng (kill không tới được) -> vẫn không lỗi
        dev = FakeDevice()

        def run(srv):
            touch = start()
            touch.close()
            touch.close()
            try:
                touch.tap(1, 1)
                after = 'tapped'
            except adb_game.AdbError as e:
                after = str(e)
            return after, list(srv.requests)
        after, reqs = on_device(dev, run)
        dev2 = FakeDevice()
        touch = on_device(dev2, lambda srv: start())
        try:
            touch.close()               # adb_open lúc này là hàm chặn của _common: kill báo AdbServerDown, bỏ qua
            quiet = dev2.ended.wait(1) and dev2.kills == []
        except Exception as e:
            quiet = repr(e)
        results.append(('đóng hai lần: không lỗi, đóng luồng, kill <pid> đúng một lần; bấm sau khi đóng -> AdbError; adb server '
                        'đã tắt lúc đóng -> vẫn không lỗi', dev.ended.wait(1) and dev.kills == [KILL]
                        and reqs.count('exec:' + KILL) == 1 and after == 'MaaTouch: closed' and quiet is True,
                        f'kills {dev.kills}, {after}, {quiet}'))

        # 12. đóng khi luồng khác đang vuốt -> lần vuốt dừng ngay (AdbError), đóng không phải chờ hết lần vuốt
        dev = FakeDevice()

        def run(srv):
            touch = start()
            out = {}

            def slow():
                try:
                    touch.swipe(100, 100, 100, 1000, 3000)
                    out['swipe'] = 'done'
                except adb_game.AdbError as e:
                    out['swipe'] = str(e)
                out['end'] = time.perf_counter()
            th = threading.Thread(target=slow)
            th.start()
            time.sleep(0.2)
            t0 = time.perf_counter()
            touch.close()
            spent = time.perf_counter() - t0
            th.join(5)
            return out, spent, out.get('end', t0 + 99) - t0
        out, spent, stop = on_device(dev, run)
        results.append(('đóng khi luồng khác đang vuốt 3 giây -> lần vuốt dừng ngay bằng AdbError, đóng xong < 0,5 giây, có kill',
                        out.get('swipe', '').startswith('MaaTouch:') and spent < 0.5 and stop < 0.5
                        and dev.kills == [KILL], f'{out.get("swipe")}; close {spent * 1000:.0f} ms'))

        # 13. hỏng trước khi gửi được gì của lần bấm / vuốt -> TouchNotSent (bấm bằng input thay thế là an toàn): đối tượng
        #     đã đóng; luồng đã đóng (MaaTouch thoát: FIN) / bị reset (RST) trước lần bấm. Không gì của lần đó tới máy
        dev = FakeDevice()

        def run(srv):
            touch = start()
            touch.close()
            return attempts(touch)
        closed = on_device(dev, run)
        fin, _, fin_dev = died(then=attempts)
        rst, _, rst_dev = died(reset=True, then=attempts)
        results.append(('hỏng trước khi gửi được gì -> TouchNotSent cho cả bấm lẫn vuốt: đối tượng đã đóng; luồng đã đóng '
                        '(FIN) / bị reset (RST) trước lần bấm; không gì tới máy',
                        closed == ['TouchNotSent: MaaTouch: closed'] * 2
                        and fin == ['TouchNotSent: MaaTouch: stream closed'] * 2
                        and len(rst) == 2 and all(a.startswith('TouchNotSent: MaaTouch: ') for a in rst)
                        and dev.lines == fin_dev.lines == rst_dev.lines == [], f'{closed[0]} / {fin[0]} / {rst[0]}'))

        # 14. hỏng từ lần ghi đầu trở đi (lúc kiểm tra luồng vẫn tốt) -> AdbError thường, không phải TouchNotSent: lần bấm có
        #     thể đã tới game, không được bấm lại bằng input. Lần ghi đầu lỗi; đóng lúc đang giữ ngón (đã gửi lệnh chạm)
        dev = FakeDevice()

        def run(srv):
            touch = start()
            out = {}
            try:
                real = touch._sock
                touch._sock = BrokenWrites(real)
                first = attempts(touch)
                touch._sock = real

                def hold():
                    try:
                        touch.tap(10, 10, hold=0.4)
                        out['tap'] = 'sent'
                    except adb_game.AdbError as e:
                        out['tap'] = f'{type(e).__name__}: {e}'
                th = threading.Thread(target=hold)
                th.start()
                wait_until(lambda: len(dev.lines) >= 2)
                touch.close()
                th.join(2)
                return first, out.get('tap', '')
            finally:
                touch.close()
        first, mid = on_device(dev, run)
        results.append(('lần ghi đầu lỗi / đóng lúc đang giữ ngón (đã gửi lệnh chạm) -> AdbError thường, không phải '
                        'TouchNotSent (lần bấm có thể đã tới game)', len(first) == 2
                        and all(a.startswith('AdbError: MaaTouch: ') for a in first)
                        and mid.startswith('AdbError: MaaTouch: ') and [ln for _, ln in dev.lines] == ['d 0 10 10 255', 'c'],
                        f'{first[0]} / {mid}'))

        # 15. đóng khi luồng đã chết (MaaTouch đã thoát: FIN; luồng bị reset: RST) -> không gửi lệnh dừng nào: pid của
        #     MaaTouch đã thoát có thể đã thuộc tiến trình khác (system_server, game...)
        _, fin_execs, fin_dev = died()
        _, rst_execs, rst_dev = died(reset=True)
        results.append(('đóng khi luồng đã chết (FIN / RST) -> không gửi lệnh dừng nào (pid có thể thuộc tiến trình khác)',
                        fin_execs == rst_execs == ['exec:' + maatouch.COMMAND] and fin_dev.kills == rst_dev.kills == [],
                        f'{fin_execs[1:]} {rst_execs[1:]}'))

        # 16. đóng khi luồng còn sống (không có gì để đọc; MaaTouch in thêm một dòng chưa đọc) -> đúng một lệnh dừng, đúng
        #     nguyên văn: kill chỉ khi cmdline của pid (NUL đổi thành dấu cách) có com.shxyke.MaaTouch
        dev = FakeDevice()

        def run(srv):
            start().close()
            return [r for r in srv.requests if r.startswith('exec:')]
        idle = on_device(dev, run)
        chatty = FakeDevice(parts=(b'pid %d\n' % PID, GREETING, b'W: printed after the header\n'))

        def run(srv):
            touch = start()
            unread = wait_until(lambda: select.select([touch._sock], [], [], 0)[0] != [])
            touch.close()
            return unread, [r for r in srv.requests if r.startswith('exec:')]
        unread, loud = on_device(chatty, run)
        results.append(('đóng khi luồng còn sống (không có gì để đọc / còn một dòng chưa đọc) -> đúng một lệnh dừng, đúng '
                        'nguyên văn: tr NUL thành dấu cách trong /proc/<pid>/cmdline, có com.shxyke.MaaTouch thì kill <pid>',
                        idle == loud == ['exec:' + maatouch.COMMAND, 'exec:' + KILL] and unread
                        and dev.kills == chatty.kills == [KILL], idle[-1] if idle else ''))
    finally:
        adb_game.run_adb = real_run
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
