"""Cách chụp nhanh của giả lập (shared/emu_capture.py): LDPlayer ldopengl, MuMu nemu_ipc. Chỉ có DLL giả (hàm C viết bằng
Python qua ctypes, ảnh là mảng numpy của test) và chương trình giả: không nạp DLL thật của giả lập, không chạy ldconsole.exe /
MuMuManager.exe / adb, không chạm giả lập đang chạy trên máy."""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

from _common import report  # noqa: I001  (trước mọi thứ: chặn adb server thật, thêm thư mục shared vào sys.path)
import emu_capture
from emu_capture import CaptureError

W, H = 16, 8                    # màn hình máy giả: nhỏ cho nhanh, không vuông
ME = os.getpid()                # "tiến trình của máy giả lập" luôn còn chạy: chính tiến trình test
VBOX = 4343                     # vboxpid của máy LDPlayer giả = chương trình nghe cổng ADB của máy (owner); chỉ để so
BLOCKED = []                    # lần định nạp DLL thật / chạy chương trình thật của giả lập (phải rỗng)


def no_dll(path):
    BLOCKED.append(('dll', path))
    raise OSError('tests never load a real emulator DLL')


def no_program(args, timeout):
    BLOCKED.append(('program', list(args)))
    raise CaptureError('tests never run a real emulator program')


# LDPlayer có thể đang chạy trên máy chạy test: không test nào nạp DLL thật hay chạy chương trình thật của giả lập. Mỗi test
# đặt DLL / chương trình giả trong khối `with Fakes(...)`, ra khỏi khối thì chặn lại như cũ
REAL_RUN = emu_capture.run_console      # hàm thật: chỉ thử với python gốc (vô hại), không bao giờ với chương trình của giả lập
emu_capture.load_library, emu_capture.run_console = no_dll, no_program


class Fakes:
    """Trong khối with: load_library trả DLL giả `dll`, run_console trả `out`; ghi lại các lần gọi."""

    def __init__(self, dll=None, out=b'', load_error=None, run_error=None, block=None):
        self.dll, self.out, self.load_error, self.run_error, self.block = dll, out, load_error, run_error, block
        self.loads, self.runs = [], []

    def __enter__(self):
        emu_capture.load_library, emu_capture.run_console = self.load, self.run
        return self

    def __exit__(self, *exc):
        emu_capture.load_library, emu_capture.run_console = no_dll, no_program

    def load(self, path):
        self.loads.append(path)
        if self.block is not None:
            self.block.wait(10)             # nạp DLL treo tới khi test nhả
        if self.load_error is not None:
            raise self.load_error
        return self.dll

    def run(self, args, timeout):
        self.runs.append((list(args), timeout))
        if self.run_error is not None:
            raise self.run_error
        return self.out


PROTO_THIS = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)                    # void *f(this)
PROTO_RELEASE = ctypes.WINFUNCTYPE(None, ctypes.c_void_p)                           # void release(this)
PROTO_CREATE = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint)    # CreateScreenShotInstance
PROTO_CONNECT = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_wchar_p, ctypes.c_int)
PROTO_DISCONNECT = ctypes.WINFUNCTYPE(None, ctypes.c_int)
PROTO_CAPTURE = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_int),
                                   ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ubyte))


class FakeLdDll:
    """ldopengl64.dll giả: CreateScreenShotInstance trả con trỏ tới một đối tượng C++ giả (con trỏ bảng hàm ảo: [hàm khác,
    cap, release]); cap() trả địa chỉ mảng numpy của test, ảnh BGR lộn ngược như DLL thật."""

    def __init__(self, image, null=False):
        self.frame = np.ascontiguousarray(image[::-1])
        self.null, self.cap_null, self.hang = null, False, None
        self.created, self.this = [], []
        self.caps = self.released = self.wrong = 0
        self._fns = (PROTO_THIS(self._wrong), PROTO_THIS(self._cap), PROTO_RELEASE(self._release))    # giữ hàm C sống
        self.vtable = (ctypes.c_void_p * 3)(*(ctypes.cast(f, ctypes.c_void_p).value for f in self._fns))
        self.obj = (ctypes.c_void_p * 1)(ctypes.addressof(self.vtable))     # đối tượng C++: trước hết là con trỏ bảng hàm ảo
        self.CreateScreenShotInstance = PROTO_CREATE(self._create)

    def _create(self, index, pid):
        self.created.append((index, pid))
        return None if self.null else ctypes.addressof(self.obj)

    def _wrong(self, this):
        self.wrong += 1
        return None

    def _cap(self, this):
        self.this.append(this)
        self.caps += 1
        if self.hang is not None:
            self.hang.wait(10)              # treo tới khi test nhả
        return None if self.cap_null else self.frame.ctypes.data

    def _release(self, this):
        self.this.append(this)
        self.released += 1


class FakeNemuDll:
    """external_renderer_ipc.dll giả: ảnh RGBA lộn ngược như DLL thật; không ghi quá cỡ vùng nhớ người gọi khai."""

    def __init__(self, image, handle=7):
        self.set_image(image)
        self.handle, self.connects, self.disconnects, self.calls, self.overflow = handle, [], [], [], False
        self.nemu_connect = PROTO_CONNECT(self._connect)
        self.nemu_disconnect = PROTO_DISCONNECT(self._disconnect)
        self.nemu_capture_display = PROTO_CAPTURE(self._capture)

    def set_image(self, image):
        alpha = np.full(image.shape[:2], 255, np.uint8)
        self.frame = np.ascontiguousarray(np.dstack([image[..., 2], image[..., 1], image[..., 0], alpha])[::-1])

    def _connect(self, root, index):
        self.connects.append((root, index))
        return self.handle

    def _disconnect(self, handle):
        self.disconnects.append(handle)

    def _capture(self, handle, display, size, width, height, pixels):
        h, w = self.frame.shape[:2]
        self.calls.append((handle, display, size, bool(pixels)))
        width[0], height[0] = w, h
        if not pixels:
            return 0
        if size < w * h * 4:                # DLL thật không ghi quá vùng nhớ: báo lỗi
            self.overflow = True
            return 1
        ctypes.memmove(pixels, self.frame.ctypes.data, w * h * 4)
        return 0


def pattern():
    """Ảnh BGR xuôi chiều, mỗi điểm một màu: lật hay đổi kênh màu đều thấy."""
    y, x = np.mgrid[0:H, 0:W]
    return np.dstack([y * 30 + 5, x * 15 + 3, 250 - y * 20 - x * 7]).astype(np.uint8)


def touch(*parts):
    """File rỗng (lỡ bị nạp / chạy thật cũng chỉ báo lỗi)."""
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').close()
    return path


def list2(*rows):
    """Đầu ra giả của `ldconsole list2`; mỗi máy: (số thứ tự, tên, sysboot, playerpid, rộng, cao[, vboxpid: mặc định -1])."""
    return ''.join(f'{i},{name},0,0,{boot},{pid},{vbox[0] if vbox else -1},{w},{h},240\r\n'
                   for i, name, boot, pid, w, h, *vbox in rows).encode()


def grab_error(cap):
    """(CaptureError hoặc None, số giây) của một lần chụp."""
    t0 = time.perf_counter()
    try:
        cap.grab()
        err = None
    except CaptureError as e:
        err = e
    return err, time.perf_counter() - t0


def close_all(caps):
    for cap in caps:
        cap.close()


def wait_until(check, secs=3.0):
    end = time.time() + secs
    while not check() and time.time() < end:
        time.sleep(0.02)
    return check()


def workers():
    """Luồng riêng của các cách chụp do test này mở mà còn chạy (không tính luồng của test khác chạy trước trong run_tests)."""
    return [t.name for t in threading.enumerate() if t.name.startswith('emu_capture') and t not in BEFORE]


BEFORE = set()


def main():
    results = []
    BEFORE.update(threading.enumerate())
    tmp = tempfile.mkdtemp()
    try:
        run(results, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return report(results)


def run(results, tmp):
    img = pattern()

    # 1. địa chỉ ADB -> cổng, số thứ tự máy MuMu
    port_want = {'emulator-5554': 5555, 'emulator-5556': 5557, '127.0.0.1:5555': 5555, 'localhost:5557': 5557,
                 '127.0.0.1:16384': 16384, '192.168.1.5:5555': None, 'abc': None, '': None}
    mumu_want = {'127.0.0.1:16384': 0, '127.0.0.1:16416': 1, '127.0.0.1:16418': 1, '127.0.0.1:16414': 1,
                 '127.0.0.1:16382': 0, '127.0.0.1:16413': None, '127.0.0.1:16400': None, '127.0.0.1:16350': None,
                 '127.0.0.1:7555': None, 'emulator-5554': None, '192.168.1.5:16384': None}
    bad = [s for s, p in port_want.items() if emu_capture.serial_port(s) != p]
    bad += [s for s, i in mumu_want.items() if emu_capture.mumu_index(s) != i]
    results.append(('địa chỉ ADB -> cổng trên máy này (emulator-N -> N + 1), số thứ tự máy MuMu 16384 + 32i (lệch <= 2); '
                    'địa chỉ khác -> không đoán', not bad, f'sai: {bad}'))

    # 2. ldconsole list2: tên máy không phải UTF-8 / có dấu phẩy
    out = (b'0,' + '雷电模拟器'.encode('gbk') + b',1442604,2032850,1,4242,4343,1280,720,240\r\n'
           b'1,LDPlayer-1,0,0,0,-1,-1,1920,1080,280\r\n'
           b'2,Shop, alt,0,0,1,555,556,1600,900,240\r\n'
           b'\r\nerror: unknown command\r\n3,short,1,2\r\n')
    rows = emu_capture.parse_list2(out)
    results.append(('ldconsole list2: tên máy không phải UTF-8 (GBK) hay có dấu phẩy vẫn đọc đúng các số (cả vboxpid); '
                    'dòng lạ bỏ qua', rows == {0: (1, 4242, 4343, 1280, 720), 1: (0, -1, -1, 1920, 1080),
                                               2: (1, 555, 556, 1600, 900)}, str(rows)))

    # 3. LDPlayer mở được: chụp qua bảng hàm ảo, ảnh lộn ngược -> xuôi
    ld_dir = os.path.join(tmp, 'LDPlayer9')
    for name in ('dnplayer.exe', 'ldconsole.exe', 'ldopengl64.dll'):
        touch(ld_dir, name)
    ld_dll, ld_console = os.path.join(ld_dir, 'ldopengl64.dll'), os.path.join(ld_dir, 'ldconsole.exe')
    info = {'name': 'LDPlayer', 'pid': ME, 'adb': os.path.join(ld_dir, 'adb.exe'), 'folder': ld_dir,
            'serials': ['emulator-5554']}
    running = (0, 'LDPlayer', 1, ME, W, H, VBOX)
    fake, shot = FakeLdDll(img), None
    with Fakes(fake, list2(running, (1, 'LDPlayer-1', 0, -1, W, H))) as f:
        caps = emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX)
    try:
        if caps:
            shot = caps[0].grab()
            fake.frame[:] = 0               # DLL ghi khung hình mới vào vùng nhớ cũ: ảnh đã chụp không đổi
    finally:
        close_all(caps)
    results.append(('LDPlayer: list2 -> máy 0 có vboxpid = chương trình nghe cổng ADB (owner), đang chạy, đúng cỡ -> mở '
                    'ldopengl (DLL trong thư mục LDPlayer, CreateScreenShotInstance(0, playerpid)); ldconsole chờ tối đa '
                    '3 giây',
                    len(caps) == 1 and caps[0].name == 'ldopengl' and f.loads == [ld_dll] and len(f.runs) == 1
                    and f.runs[0][0] == [ld_console, 'list2'] and 0 < f.runs[0][1] <= emu_capture.OPEN_BUDGET
                    and fake.created == [(0, ME)], f'{caps} {f.loads} {f.runs} {fake.created}'))
    results.append(('ldopengl: cap() qua bảng hàm ảo (hàm thứ 1, đúng con trỏ this) -> ảnh BGR lộn ngược thành xuôi chiều, '
                    'uint8 (cao, rộng, 3), liền bộ nhớ, bản sao riêng',
                    shot is not None and shot.dtype == np.uint8 and shot.shape == (H, W, 3)
                    and shot.flags['C_CONTIGUOUS'] and np.array_equal(shot, img) and fake.wrong == 0
                    and set(fake.this) == {ctypes.addressof(fake.obj)},
                    'không chụp được' if shot is None else f'{shot.shape} {shot.dtype} slot 0: {fake.wrong}'))
    err = secs = again = None
    if caps:
        t0 = time.perf_counter()
        caps[0].close()                     # lần hai: không làm gì
        again = time.perf_counter() - t0
        err, secs = grab_error(caps[0])
    results.append(('close() gọi lại được (release một lần, không chờ); chụp sau khi đóng -> CaptureError ngay',
                    fake.released == 1 and again is not None and again < 0.05 and isinstance(err, CaptureError)
                    and secs < 0.05, f'release {fake.released}, {err}'))

    # 4. LDPlayer: chỉ mở máy có vboxpid là chương trình nghe cổng ADB của máy (owner), không đoán theo địa chỉ
    def ld_open(rows, serial='emulator-5554', size=(W, H), folder=ld_dir, null=False, owner=VBOX):
        """open_all cho LDPlayer với list2 giả; đóng ngay những gì mở được. Trả về (các cách mở được, Fakes, DLL giả)."""
        dll = FakeLdDll(img, null=null)
        with Fakes(dll, list2(*rows)) as fk:
            got = emu_capture.open_all(dict(info, folder=folder), serial, size, owner=owner)
        close_all(got)
        return got, fk, dll

    other_size = ld_open([(0, 'LDPlayer', 1, ME, 1280, 720, VBOX)])
    turned = ld_open([(0, 'LDPlayer', 1, ME, H, W, VBOX)])
    results.append(('LDPlayer: cỡ máy trong list2 khác cỡ screencap (cả khi xoay ngang / dọc) -> không mở, không nạp DLL',
                    not other_size[0] and not other_size[1].loads and not turned[0] and not turned[1].loads, ''))
    booting = ld_open([(0, 'LDPlayer', 0, ME, W, H, VBOX)])            # máy ảo đã chạy, Android chưa khởi động xong
    no_pid = ld_open([(0, 'LDPlayer', 1, -1, W, H, VBOX)])
    results.append(('LDPlayer: máy khớp owner chưa khởi động xong (sysboot 0) hoặc không có playerpid -> không mở',
                    not any(got or fk.loads for got, fk, _ in (booting, no_pid)), ''))
    taken = ld_open([running, (1, 'LDPlayer-1', 0, -1, W, H)], owner=7777)     # 7777: HD-Player.exe của BlueStacks
    unknown = ld_open([running], owner=None)
    results.append(('LDPlayer: chương trình nghe cổng ADB không phải máy ảo của máy nào trong list2 (07/12: BlueStacks giữ '
                    'cổng 5555 = emulator-5554 khi LDPlayer chạy máy 0) -> không mở; không biết chương trình nghe cổng -> '
                    'không mở, không chạy ldconsole', not taken[0] and len(taken[1].runs) == 1 and not taken[1].loads
                    and not taken[2].created and not unknown[0] and not unknown[1].runs and not unknown[1].loads,
                    f'{taken[2].created} {unknown[1].runs}'))
    old = os.path.join(tmp, 'LDPlayer9_old')
    touch(old, 'dnplayer.exe')
    touch(old, 'ldconsole.exe')
    got, fk, _ = ld_open([running], folder=old)
    results.append(('LDPlayer cũ không có ldopengl64.dll -> không mở, không chạy ldconsole',
                    not got and not fk.runs and not fk.loads, str(fk.runs)))
    got, fk, dll = ld_open([running], null=True)
    results.append(('CreateScreenShotInstance trả NULL -> không mở, không gọi cap / release',
                    not got and dll.created == [(0, ME)] and dll.caps == 0 and dll.released == 0, str(dll.created)))
    ld_pair = [running, (1, 'LDPlayer-1', 1, ME, W, H, VBOX + 1)]
    got1, _, dll = ld_open(ld_pair, owner=VBOX + 1)
    got0, _, dll2 = ld_open(ld_pair, serial='127.0.0.1:5556')
    results.append(('list2 hai máy đang chạy -> mở máy có vboxpid = owner, kể cả khi địa chỉ theo quy ước là máy khác '
                    '(emulator-5554) hay không theo quy ước (127.0.0.1:5556)', len(got1) == 1 and dll.created == [(1, ME)]
                    and len(got0) == 1 and dll2.created == [(0, ME)], f'{dll.created} {dll2.created}'))

    # 5. cap() trả NULL: lần này lỗi, lần sau vẫn chụp được
    fake = FakeLdDll(img)
    with Fakes(fake, list2(running)):
        caps = emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX)
    err = again = None
    try:
        if caps:
            fake.cap_null = True
            err, _ = grab_error(caps[0])
            fake.cap_null = False
            again = caps[0].grab()
    finally:
        close_all(caps)
    results.append(('cap() trả NULL -> CaptureError, lần chụp sau vẫn được',
                    isinstance(err, CaptureError) and again is not None and np.array_equal(again, img), str(err)))

    # 6. máy giả lập đóng: không gọi vào DLL nữa
    base = getattr(sys, '_base_executable', '') or sys.executable     # python gốc: một tiến trình (python của .venv mở thêm một)
    child = subprocess.Popen([base, '-I', '-c', 'import time; time.sleep(60)'], creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        fake = FakeLdDll(img)
        with Fakes(fake, list2((0, 'LDPlayer', 1, child.pid, W, H, VBOX))):
            caps = emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX)
        first = err = err2 = None
        secs2 = closing = 9.0
        calls = -1
        try:
            if caps:
                first = caps[0].grab()
                child.kill()
                child.wait(5)
                err, _ = grab_error(caps[0])
                calls = fake.caps
                err2, secs2 = grab_error(caps[0])
                t0 = time.perf_counter()
                caps[0].close()
                closing = time.perf_counter() - t0
        finally:
            close_all(caps)
        wait_until(lambda: not workers(), 2)
        results.append(('máy đóng sau khi mở -> lần chụp sau báo lỗi, không gọi vào DLL; các lần sau lỗi ngay; close() '
                        'không chờ, không gọi release', first is not None and isinstance(err, CaptureError)
                        and 'closed' in str(err) and calls == 1 and isinstance(err2, CaptureError) and secs2 < 0.05
                        and closing < 0.1 and fake.released == 0, f'{err} / cap {calls} lần, release {fake.released}'))
        dead = FakeLdDll(img)
        with Fakes(dead, list2((0, 'LDPlayer', 1, child.pid, W, H, VBOX))):
            late = emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX)
        close_all(late)
        results.append(('máy đã đóng lúc mở -> không mở, không gọi CreateScreenShotInstance', not late and not dead.created,
                        str(dead.created)))
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(5)
    results.append(('tiến trình con của test đã dừng', child.poll() is not None, str(child.poll())))

    # 7. lệnh chụp treo: CaptureError sau ~1 giây, cách chụp hỏng hẳn
    fake = FakeLdDll(img)
    with Fakes(fake, list2(running)):
        caps = emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX)
    fake.hang = threading.Event()
    err = err2 = None
    secs = secs2 = closing = 9.0
    stuck_release = -1
    try:
        if caps:
            err, secs = grab_error(caps[0])
            err2, secs2 = grab_error(caps[0])
            t0 = time.perf_counter()
            close_all(caps)
            close_all(caps)
            closing = time.perf_counter() - t0
            stuck_release = fake.released
    finally:
        fake.hang.set()                     # nhả lần chụp đang treo: luồng riêng chạy nốt, giải phóng rồi dừng
        close_all(caps)
    late = wait_until(lambda: fake.released == 1 and not workers(), 3)
    results.append(('lệnh chụp treo -> CaptureError sau ~1 giây; các lần sau lỗi ngay; close() không chờ luồng đang kẹt',
                    isinstance(err, CaptureError) and 0.9 <= secs <= 1.6 and isinstance(err2, CaptureError)
                    and secs2 < 0.05 and closing < 0.1 and stuck_release == 0,
                    f'{secs:.2f}s / {secs2:.3f}s, close {closing:.3f}s'))
    results.append(('lệnh treo trả về sau đó -> luồng riêng giải phóng (máy còn chạy) rồi dừng', late,
                    f'release {fake.released}, {workers()}'))

    # 8. MuMu: thư mục cài và DLL
    mumu = os.path.join(tmp, 'MuMuPlayer-12.0')
    shell_dll = touch(mumu, 'shell', 'sdk', 'external_renderer_ipc.dll')
    touch(mumu, 'nx_main', 'sdk', 'external_renderer_ipc.dll')
    touch(mumu, 'shell', 'MuMuPlayer.exe')
    deep = os.path.join(mumu, 'nx_device', '12.0', 'shell')
    os.makedirs(deep)
    other = os.path.join(tmp, 'MuMuNx')
    touch(other, 'nx_main', 'sdk', 'external_renderer_ipc.dll')
    nx_dll = touch(other, 'nx_device', '12.0', 'shell', 'sdk', 'external_renderer_ipc.dll')
    found = [emu_capture.mumu_sdk(p) for p in (os.path.join(mumu, 'shell'), deep, os.path.join(deep, 'x'),
                                                os.path.join(other, 'nx_main'), '')]
    results.append(('MuMu: thư mục cài = đi ngược lên từ thư mục exe tối đa 3 cấp; DLL ở thư mục sdk đầu tiên có (theo thứ tự)',
                    found == [(mumu, shell_dll), (mumu, shell_dll), (None, None), (other, nx_dll), (None, None)],
                    str(found)))

    # 9. MuMu mở được theo cổng: RGBA lộn ngược -> BGR xuôi
    mumu_info = {'name': 'MuMu', 'pid': ME, 'pids': [ME], 'adb': os.path.join(mumu, 'shell', 'adb.exe'),
                 'folder': os.path.join(mumu, 'shell'), 'serials': []}
    nemu = FakeNemuDll(img)
    shot = black = changed = None
    with Fakes(nemu) as f:
        caps = emu_capture.open_all(mumu_info, '127.0.0.1:16416', (W, H))
    try:
        if caps:
            shot = caps[0].grab()
            nemu.set_image(np.zeros_like(img))
            black = caps[0].grab()          # vùng nhớ dùng lại: ảnh chụp trước không đổi
            nemu.set_image(np.zeros((H * 2, W * 2, 3), np.uint8))       # máy đổi độ phân giải
            changed, _ = grab_error(caps[0])
    finally:
        close_all(caps)
        close_all(caps)
    results.append(('MuMu chưa có MuMuManager, một tiến trình MuMu: cổng 16416 -> máy 1: nemu_connect(thư mục cài, 1), DLL '
                    'trong shell\\sdk', len(caps) == 1 and caps[0].name == 'nemu_ipc' and f.loads == [shell_dll]
                    and not f.runs and nemu.connects == [(mumu, 1)], f'{f.loads} {nemu.connects}'))
    results.append(('nemu_ipc: hỏi cỡ (vùng nhớ rỗng) rồi chụp vào vùng nhớ đúng rộng x cao x 4 -> RGBA lộn ngược thành BGR '
                    'xuôi chiều, liền bộ nhớ, bản sao riêng',
                    shot is not None and shot.dtype == np.uint8 and shot.shape == (H, W, 3)
                    and shot.flags['C_CONTIGUOUS'] and np.array_equal(shot, img) and black is not None
                    and black.max() == 0 and (7, 0, 0, False) in nemu.calls and (7, 0, W * H * 4, True) in nemu.calls,
                    str(nemu.calls[:2])))
    results.append(('nemu_ipc: máy đổi độ phân giải -> CaptureError, không ghi quá vùng nhớ; close() 2 lần -> '
                    'nemu_disconnect một lần', isinstance(changed, CaptureError) and not nemu.overflow
                    and nemu.disconnects == [7], f'{changed} {nemu.disconnects}'))
    nemu = FakeNemuDll(img)
    with Fakes(nemu) as f:
        got = emu_capture.open_all(dict(mumu_info, pids=[ME, ME + 1]), '127.0.0.1:16416', (W, H))
    close_all(got)
    results.append(('MuMu chưa có MuMuManager, hai tiến trình MuMu (hai máy đang chạy): không biết tiến trình nào là của máy '
                    'đang điều khiển -> không mở, không nạp DLL', not got and not f.loads and not nemu.connects,
                    f'{f.loads} {nemu.connects}'))

    # 10. MuMu: cổng không theo quy ước -> MuMuManager
    manager = touch(mumu, 'shell', 'MuMuManager.exe')
    vms = {'0': {'index': '0', 'adb_host_ip': '127.0.0.1', 'adb_port': 16384, 'pid': 1, 'name': 'MuMu模拟器12'},
           '1': {'index': '1', 'adb_host_ip': '127.0.0.1', 'adb_port': 7555, 'pid': ME, 'name': 'MuMu模拟器12-1'}}
    nemu = FakeNemuDll(img)
    with Fakes(nemu, json.dumps(vms, ensure_ascii=False).encode('utf-8')) as f:
        caps = emu_capture.open_all(dict(mumu_info, pid=0), '127.0.0.1:7555', (W, H))
    close_all(caps)
    results.append(('MuMu: cổng 7555 -> MuMuManager info --vmindex all -> máy có cổng 7555 (số thứ tự, pid của máy đó)',
                    len(caps) == 1 and len(f.runs) == 1 and f.runs[0][0] == [manager, 'info', '--vmindex', 'all']
                    and f.runs[0][1] <= emu_capture.OPEN_BUDGET and nemu.connects == [(mumu, 1)],
                    f'{f.runs} {nemu.connects}'))
    single = json.dumps({'index': '2', 'adb_host_ip': '127.0.0.1', 'adb_port': 16448, 'pid': 9,
                         'headless_pid': 10}).encode()
    twins = json.dumps({'0': vms['0'], '1': dict(vms['0'], index='1')}).encode()
    parsed = [emu_capture.parse_mumu_info(b'note\r\n' + single + b'\r\n', 16448),
              emu_capture.parse_mumu_info(json.dumps(vms).encode(), 16384),
              emu_capture.parse_mumu_info(json.dumps(vms).encode(), 5555),
              emu_capture.parse_mumu_info(twins, 16384), emu_capture.parse_mumu_info(b'error: not running', 16384)]
    results.append(('MuMuManager: một máy (một đối tượng) / nhiều máy -> (số thứ tự, pid, pid máy ảo hoặc 0); không có máy '
                    'nào / hai máy cùng cổng / không phải JSON -> None', parsed == [(2, 9, 10), (0, 1, 0), None, None, None],
                    str(parsed)))
    nemu = FakeNemuDll(img)
    with Fakes(nemu, json.dumps(vms).encode()) as f:
        got = emu_capture.open_all(dict(mumu_info, folder=os.path.join(other, 'nx_main'), adb=None), '127.0.0.1:7555',
                                   (W, H))
    close_all(got)
    results.append(('không có MuMuManager.exe -> không mở, không chạy gì', not got and not f.runs and not f.loads, ''))

    # 10a. MuMu nhiều máy: máy có cổng ADB đó theo MuMuManager; MuMuManager cho pid máy ảo (headless_pid) thì đó phải là
    # chương trình nghe cổng ADB của máy (owner)
    pair = {'0': {'index': '0', 'adb_port': 16384, 'pid': ME, 'headless_pid': 5100},
            '1': {'index': '1', 'adb_port': 16416, 'pid': ME, 'headless_pid': 5101}}
    opened = []
    for owner in (5101, None, 7777):
        nemu = FakeNemuDll(img)
        with Fakes(nemu, json.dumps(pair).encode()) as f:
            got = emu_capture.open_all(dict(mumu_info, pids=[ME, ME + 1]), '127.0.0.1:16416', (W, H), owner=owner)
        close_all(got)
        opened.append((len(got), nemu.connects, len(f.loads)))
    results.append(('MuMu nhiều máy: máy có cổng ADB theo MuMuManager; pid máy ảo = chương trình nghe cổng -> mở; không biết '
                    'chương trình nghe cổng -> theo cổng; chương trình khác giữ cổng -> không mở, không nạp DLL',
                    opened == [(1, [(mumu, 1)], 1), (1, [(mumu, 1)], 1), (0, [], 0)], str(opened)))

    # 10c. giả lập chạy nhiều máy: tiến trình có cửa sổ của đúng máy (adb_game ghim / theo dõi cửa sổ đó): LDPlayer theo
    # vboxpid = owner, MuMu theo MuMuManager (pid máy ảo phải trùng owner); không biết / lỗi -> None
    found = []
    with Fakes(None, list2(running, (1, 'LDPlayer-1', 1, 2222, W, H, VBOX + 1))) as fk:
        found += [emu_capture.player_pid(info, s, o) for s, o in (('emulator-5556', VBOX + 1), ('emulator-5554', 7777),
                                                                     ('emulator-5554', None))]
    ld_runs = len(fk.runs)
    with Fakes(None, json.dumps({'0': pair['0'], '1': dict(pair['1'], pid=3333)}).encode()):
        found += [emu_capture.player_pid(mumu_info, s, o) for s, o in (('127.0.0.1:16416', 5101), ('127.0.0.1:16416', None),
                                                                          ('127.0.0.1:16416', 7777), ('127.0.0.1:16999', None))]
    with Fakes(None, run_error=CaptureError('no answer')):
        found.append(emu_capture.player_pid(info, 'emulator-5556', VBOX + 1))
    results.append(('nhiều máy cùng giả lập -> tiến trình có cửa sổ của đúng máy: LDPlayer theo vboxpid = owner, MuMu theo '
                    'MuMuManager; không biết owner / chương trình khác giữ cổng / không có máy / lỗi -> None',
                    found == [2222, None, None, 3333, 3333, None, None, None] and ld_runs == 2, f'{found} runs={ld_runs}'))

    # 10b. MuMu hai máy: theo dõi tiến trình của chính máy đang điều khiển, không phải tiến trình MuMu thấy đầu tiên
    # (info['pid']): máy kia đóng thì vẫn chụp; máy này đóng thì không gọi vào DLL nữa
    players = [subprocess.Popen([base, '-I', '-c', 'import time; time.sleep(60)'],
                                creationflags=subprocess.CREATE_NO_WINDOW) for _ in range(2)]
    try:
        pids = [p.pid for p in players]     # máy 0 (thấy đầu tiên), máy 1 (máy đang điều khiển, 127.0.0.1:16416)
        both = {'0': dict(pair['0'], pid=pids[0]), '1': dict(pair['1'], pid=pids[1])}
        nemu = FakeNemuDll(img)
        with Fakes(nemu, json.dumps(both).encode()):
            caps = emu_capture.open_all(dict(mumu_info, pid=pids[0], pids=pids), '127.0.0.1:16416', (W, H), owner=5101)
        other_err = mine_err = None
        calls = -1
        try:
            if caps:
                caps[0].grab()
                players[0].kill()
                players[0].wait(5)
                other_err, _ = grab_error(caps[0])
                players[1].kill()
                players[1].wait(5)
                calls = len(nemu.calls)
                mine_err, _ = grab_error(caps[0])
        finally:
            close_all(caps)
        results.append(('MuMu hai máy: theo dõi tiến trình của máy đang điều khiển (pid theo MuMuManager), không phải tiến '
                        'trình MuMu thấy đầu tiên: máy kia đóng -> vẫn chụp được; máy này đóng -> CaptureError, không gọi '
                        'vào DLL nữa', len(caps) == 1 and nemu.connects == [(mumu, 1)] and other_err is None
                        and isinstance(mine_err, CaptureError) and 'closed' in str(mine_err) and len(nemu.calls) == calls,
                        f'{other_err} / {mine_err}'))
    finally:
        for p in players:
            if p.poll() is None:
                p.kill()
            p.wait(5)
    results.append(('tiến trình con của test (hai máy MuMu giả) đã dừng', all(p.poll() is not None for p in players), ''))

    # 11. MuMu: không kết nối được / khác cỡ screencap
    refused = FakeNemuDll(img, handle=0)
    with Fakes(refused):
        got = emu_capture.open_all(mumu_info, '127.0.0.1:16384', (W, H))
    close_all(got)
    bigger = FakeNemuDll(img)
    with Fakes(bigger):
        got2 = emu_capture.open_all(mumu_info, '127.0.0.1:16384', (W * 2, H * 2))
    close_all(got2)
    results.append(('nemu_connect trả 0 -> không mở; cỡ màn hình khác screencap -> không mở, ngắt kết nối đã mở',
                    not got and refused.connects == [(mumu, 0)] and not refused.disconnects and not got2
                    and bigger.disconnects == [7], f'{refused.connects} {bigger.disconnects}'))
    gone = FakeNemuDll(img)
    with Fakes(gone):
        got = emu_capture.open_all(dict(mumu_info, pid=child.pid, pids=[child.pid]), '127.0.0.1:16384', (W, H))
    close_all(got)
    results.append(('MuMu: tiến trình của máy đã đóng -> không mở, không gọi nemu_connect', not got and not gone.connects,
                    str(gone.connects)))

    # 12. open_all không bao giờ báo lỗi
    weird = [({}, 'emulator-5554', (W, H)), (None, 'emulator-5554', (W, H)), ('garbage', 'emulator-5554', (W, H)),
             ({'name': 'BlueStacks', 'folder': ld_dir, 'pid': ME}, 'emulator-5554', (W, H)),
             ({'name': 'Nox', 'folder': ld_dir, 'pid': ME}, '127.0.0.1:62001', (W, H)),
             ({'name': 'LDPlayer'}, 'emulator-5554', (W, H)), ({'name': 'MuMu', 'folder': 5}, '127.0.0.1:16384', (W, H)),
             (info, None, (W, H)), (info, 'emulator-5554', (0, 0)), (info, 'emulator-5554', None),
             (mumu_info, '127.0.0.1:16384', 'big')]
    outcomes = []
    with Fakes(FakeLdDll(img), list2(running)) as f:
        for args in weird:
            try:
                outcomes.append(emu_capture.open_all(*args, owner=VBOX))
            except Exception as e:
                outcomes.append(e)
    results.append(('open_all không báo lỗi: info {} / None / lạ, giả lập khác (BlueStacks, Nox), thiếu thư mục, địa chỉ / '
                    'cỡ hỏng -> []', all(o == [] for o in outcomes) and not f.loads, str(outcomes)))
    outcomes = []
    for kw in ({'load_error': OSError('bad image')}, {'load_error': RuntimeError('odd')},
               {'run_error': CaptureError('no ldconsole')}, {'run_error': RuntimeError('odd')}):
        with Fakes(FakeLdDll(img), list2(running), **kw):
            try:
                outcomes.append(emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX))
            except Exception as e:
                outcomes.append(e)
    with Fakes(FakeNemuDll(img), load_error=OSError('bad image')):
        try:
            outcomes.append(emu_capture.open_all(mumu_info, '127.0.0.1:16384', (W, H)))
        except Exception as e:
            outcomes.append(e)
    results.append(('nạp DLL lỗi / chương trình của giả lập lỗi -> [] (không báo lỗi), luồng riêng đã dừng',
                    all(o == [] for o in outcomes) and wait_until(lambda: not workers(), 2), f'{outcomes} {workers()}'))

    # 13. open_all không chờ quá ~3 giây
    block = threading.Event()
    fake = FakeLdDll(img)
    with Fakes(fake, list2(running), block=block):
        t0 = time.perf_counter()
        caps = emu_capture.open_all(info, 'emulator-5554', (W, H), owner=VBOX)
        spent = time.perf_counter() - t0
    block.set()                             # nhả DLL đang nạp: luồng riêng tạo xong, giải phóng rồi dừng
    close_all(caps)
    late = wait_until(lambda: fake.released == 1 and not workers(), 3)
    results.append(('nạp DLL treo -> open_all trả [] sau ~3 giây; DLL nạp xong sau đó -> luồng riêng giải phóng rồi dừng',
                    caps == [] and 2.8 <= spent <= 3.6 and late and fake.created == [(0, ME)],
                    f'{spent:.2f}s, release {fake.released}'))

    # 14. run_console thật, với python gốc thay cho ldconsole: trả stdout; quá giờ -> dừng chương trình, CaptureError
    printed = REAL_RUN([base, '-I', '-c', "print('0,LDPlayer')"], 10)
    pid_file = os.path.join(tmp, 'hung.pid')
    hung = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(30)"
    t0 = time.perf_counter()
    try:
        REAL_RUN([base, '-I', '-c', hung, pid_file], 1.0)
        timed_out = None
    except CaptureError as e:
        timed_out = e
    spent = time.perf_counter() - t0
    try:
        with open(pid_file, encoding='utf-8') as fh:
            hung_pid = int(fh.read() or 0)
    except OSError:
        hung_pid = 0
    try:
        proc = emu_capture._Process(hung_pid)
        stopped = not proc.alive()
        proc.close()
    except CaptureError:                    # tiến trình đã mất hẳn
        stopped = True
    results.append(('run_console: trả stdout (bytes); chương trình treo -> CaptureError sau thời hạn, chương trình đã dừng',
                    printed.strip() == b'0,LDPlayer' and isinstance(timed_out, CaptureError) and spent < 2.5
                    and hung_pid > 0 and stopped, f'{printed!r} {timed_out} {spent:.2f}s pid {hung_pid}'))

    results.append(('không nạp DLL thật, không chạy chương trình thật của giả lập; mọi luồng riêng đã dừng',
                    not BLOCKED and wait_until(lambda: not workers(), 3), f'{BLOCKED} {workers()}'))


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
