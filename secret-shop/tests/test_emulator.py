import io
import os
import queue
import sys
import threading
import time
import types

import cv2
import numpy as np

from _common import FakeWindow, pump, report, scratch, temp_logs, ui_data
import app  # noqa: I001
import adb_game
import i18n
from _adb_fake import FakeAdbServer, fail, okay
from adb_game import (AdbGame, bluestacks_adb_enabled, bluestacks_ports, detect_emulators, enable_bluestacks_adb,
                      parse_screencap)
from base_frame import BASE_H, BASE_W

CX, CY = BASE_W // 2, BASE_H // 2
DX, DY = round(CX * 1920 / BASE_W), round(CY * 1080 / BASE_H)


def raw_image(w, h, head):
    """Fake raw screencap: 12-byte (old Android) or 16-byte (Android 9+) header, RGBA pixels."""
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2], rgba[..., 3] = 200, 100, 50, 255
    header = w.to_bytes(4, 'little') + h.to_bytes(4, 'little') + (1).to_bytes(4, 'little')
    return header + (b'\0\0\0\0' if head == 16 else b'') + rgba.tobytes()


class FakeAdb:
    def __init__(self, ready, size=(1920, 1080), listening=(), e7=None):
        self.ready, self.size, self.calls = ready, size, []
        self.listening = set(listening)
        self.e7 = e7

    def __call__(self, adb, *args, timeout=10, binary=False):
        self.calls.append(args)
        if args[0] == 'connect':
            if args[1] not in self.listening:
                raise adb_game.AdbError(f'cannot connect to {args[1]}')
            self.ready = self.ready + [args[1]] * (args[1] not in self.ready)
            return f'connected to {args[1]}'
        if args[0] == 'devices':
            return 'List of devices attached\n' + ''.join(f'{s}\tdevice\n' for s in self.ready)
        if 'screencap' in args:
            return raw_image(*self.size, 16)
        if 'dumpsys' in args:
            if self.e7 is not None and args[1] not in self.e7:
                return '  mCurrentFocus=Window{1 u0 com.other.game/com.other.game.MainActivity}\n'
            return '  mCurrentFocus=Window{1 u0 com.stove.epic7.google/kr.supercreative.epic7.AppActivity}\n'
        raise adb_game.AdbError('unexpected ' + ' '.join(args))


def picture(h=180, w=320):
    rng = np.random.default_rng(7)
    img = np.full((h, w, 3), (30, 60, 90), np.uint8)
    cv2.rectangle(img, (10, 10), (120, 60), (200, 40, 40), -1)
    cv2.rectangle(img, (200, 100), (300, 170), (40, 200, 240), -1)
    cv2.putText(img, 'SHOP', (130, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
    return cv2.add(img, rng.integers(0, 20, img.shape, dtype=np.uint8))


class FastCap:
    def __init__(self, name, frame, delay=0.0):
        self.name, self.frame, self.delay = name, frame, delay
        self.fail, self.closed, self.grabs = False, 0, 0
        self.queue = []

    def grab(self):
        self.grabs += 1
        time.sleep(self.delay)
        if self.fail:
            raise RuntimeError('capture failed')
        return (self.queue.pop(0) if self.queue else self.frame).copy()

    def close(self):
        self.closed += 1


class FakeTouch:
    """`fail` 'tap' / 'swipe': fails after sending; 'notsent': fails before anything is sent (TouchNotSent).
    `during_start` runs while it is opening."""
    refuse, started, during_start, last = False, [], None, None

    def __init__(self):
        self.taps, self.swipes, self.closed, self.fail = [], [], 0, None

    @classmethod
    def start(cls, serial, adb, size):
        if cls.refuse:
            raise ValueError('MaaTouch screen size differs')
        touch = cls.last = cls()
        cls.started.append((serial, size))
        if cls.during_start:
            cls.during_start()
        return touch

    def tap(self, x, y, hold, before_down=None):
        if self.fail == 'notsent':
            raise adb_game.TouchNotSent('stream closed')
        if before_down:
            before_down()
        if self.fail == 'tap':
            raise adb_game.AdbError('stream closed')
        self.taps.append((x, y, hold))

    def swipe(self, x0, y0, x1, y1, ms):
        if self.fail == 'swipe':
            raise adb_game.AdbError('stream closed')
        if self.fail == 'notsent':
            raise adb_game.TouchNotSent('stream closed')
        self.swipes.append((x0, y0, x1, y1, ms))

    def close(self):
        self.closed += 1


class FakeShell:
    def __init__(self, answer=True, fail_write=False):
        self.answer, self.fail_write, self.writes = answer, fail_write, []
        self.lines = queue.Queue()
        self.stdin = self.stdout = self

    def write(self, data):
        if self.fail_write:
            raise OSError('broken pipe')
        text = data.decode()
        self.writes.append(text)
        if self.answer:
            self.lines.put(text.rsplit('echo ', 1)[1].strip().encode() + b'\n')

    def flush(self):
        pass

    def close(self):
        self.lines.put(b'')

    def readline(self):
        return self.lines.get()

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.lines.put(b'')


def with_modules(**fakes):
    old = {k: sys.modules.get(k) for k in fakes}
    sys.modules.update(fakes)

    def restore():
        for k, v in old.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return restore


def adb_layer():
    results = []
    frame = raw_image(64, 36, 16)

    def handler(service, conn):
        if service == 'exec:screencap':
            okay(conn)
            conn.sendall(frame)
        elif service.startswith('exec:input '):
            okay(conn)
        else:
            fail(conn, 'closed')
    real_port, real_run = adb_game.ADB_PORT, adb_game.run_adb
    spawned = []

    def no_exe(*args, **kw):
        spawned.append(args)
        raise adb_game.AdbError('adb.exe must not run here')
    try:
        with FakeAdbServer(handler) as srv:
            adb_game.ADB_PORT, adb_game.adb_open, adb_game.run_adb = srv.port, adb_game.real_adb_open, no_exe
            g = AdbGame(base=(BASE_W, BASE_H))
            g.serial, g.adb, g.touch_tried = 'emulator-5554', 'adb.exe', True
            img = g.capture()
            g.click(CX, CY)
            size = g.read_size()
            try:
                adb_game.adb_exec('emulator-5554', 'boom')
                refused = None
            except adb_game.AdbError as e:
                refused = str(e)
            try:
                adb_game.adb_exec('emulator-9999', 'screencap')
                missing = None
            except adb_game.AdbError as e:
                missing = str(e)
            reqs = list(srv.requests)
        results.append(('socket: chụp / bấm / đọc độ phân giải qua adb server, không mở adb.exe; FAIL -> lỗi kèm lý do',
                        img is not None and img.shape == (BASE_H, BASE_W, 3) and g.transport == 'socket' and not spawned
                        and 'exec:input tap 32 18' in reqs and reqs.count('host:transport:emulator-5554') >= 3
                        and size == (64, 36) and refused == 'closed' and missing == "device 'emulator-9999' not found",
                        f'{reqs} {refused} {missing}'))
        probe = socketless = None
        with FakeAdbServer(handler) as srv:
            pass
        adb_game.ADB_PORT, adb_game.run_adb = srv.port, FakeAdb(['emulator-5554'], size=(64, 36))
        g2 = AdbGame()
        g2.serial, g2.adb, g2.touch_tried = 'emulator-5554', 'adb.exe', True
        t0 = time.perf_counter()
        probe = g2.capture()
        socketless = g2.capture()
        spent = time.perf_counter() - t0
        results.append(('không có adb server -> chụp bằng adb.exe, chỉ thử socket một lần', probe is not None
                        and socketless is not None and g2.transport == 'exe' and spent < 3, f'{g2.transport} {spent:.2f}s'))
    finally:
        adb_game.ADB_PORT, adb_game.run_adb = real_port, real_run
        adb_game.adb_open = sys.modules['_common']._no_adb_server

    ref = picture()

    def game(cands, shots=None):
        g = AdbGame(base=(160, 90))
        g.serial, g.info = 'emulator-5554', {'name': 'LDPlayer'}
        g.screencaps = 0
        frames = shots if shots is not None else []

        def shot():
            time.sleep(0.02)
            g.screencaps += 1
            img = frames.pop(0) if frames else ref
            g.size = (img.shape[1], img.shape[0])
            return img.copy()
        g._screencap = shot
        restore = with_modules(emu_capture=types.SimpleNamespace(open_all=lambda info, serial, size, owner=None, hwnd=0: list(cands)))
        return g, restore

    flipped = FastCap('ldopengl', cv2.flip(ref, 0))
    g, restore = game([flipped])
    try:
        first = g.capture_raw()
        later = g.capture_raw()
    finally:
        restore()
    results.append(('cách chụp nhanh cho ảnh lộn ngược -> tự lật lại, dùng nó (ảnh y như screencap)',
                    g.grabber is flipped and g.fit == (0, False) and np.array_equal(first, ref)
                    and np.array_equal(later, ref) and g.methods.get('capture') == 'ldopengl' and not flipped.closed,
                    f'{g.fit} {g.methods}'))
    rgb, other = FastCap('nemu_ipc', ref[..., ::-1].copy()), FastCap('x', np.roll(ref, 100, axis=1))
    slow = FastCap('slow', ref.copy(), delay=0.06)
    g, restore = game([other, slow, rgb])
    try:
        g.capture_raw()
        later = g.capture_raw()
    finally:
        restore()
    results.append(('ảnh khác màn hình / chậm hơn screencap -> bỏ và đóng; đảo R-B -> đổi lại màu',
                    g.grabber is rgb and g.fit == (None, True) and np.array_equal(later, ref) and other.closed
                    and slow.closed and not rgb.closed, f'{g.fit} {g.methods} closed={other.closed},{slow.closed}'))
    blank = np.full_like(ref, 40)
    early = FastCap('ldopengl', ref.copy())
    g, restore = game([early], shots=[blank, blank])
    try:
        g.capture_raw()
        waiting = (g.picked, early.grabs)
        g.capture_raw()
        g.capture_raw()
    finally:
        restore()
    results.append(('màn hình một màu (đang tải) -> chưa chọn, lần chụp sau mới so', waiting == (False, 0)
                    and g.picked and g.grabber is early, f'{waiting} {g.picked}'))

    for kind in ('error', 'black'):
        cap = FastCap('ldopengl', ref.copy())
        g, restore = game([cap])
        notes = []
        g.on_fallback = lambda old, new: notes.append((old, new))
        try:
            g.capture_raw()
            if kind == 'error':
                cap.fail = True
            else:
                cap.frame = np.zeros_like(ref)
            got = [g.capture_raw() for _ in range(adb_game.FAST_FAILS + 1)]
        finally:
            restore()
        results.append((f'cách chụp nhanh hỏng ({kind}) -> vẫn có ảnh (screencap), {adb_game.FAST_FAILS} lần thì bỏ hẳn',
                        all(x is not None and np.array_equal(x, ref) for x in got) and g.grabber is None and cap.closed
                        and notes == [('ldopengl', 'screencap')] and g.methods['capture'] == 'screencap', f'{notes}'))
    dark = FastCap('ldopengl', ref.copy())
    g, restore = game([dark], shots=[ref] + [np.zeros_like(ref)] * 5)
    try:
        g.capture_raw()
        dark.frame = np.zeros_like(ref)
        for _ in range(4):
            g.capture_raw()
    finally:
        restore()
    results.append(('màn hình thật sự đen (screencap cũng đen) -> không tính là hỏng', g.grabber is dark
                    and g.fast_fails == 0, str(g.fast_fails)))

    popup = ref.copy()
    cv2.rectangle(popup, (60, 40), (260, 140), (240, 240, 240), -1)

    def started(shots, cap):
        g, restore = game([cap], shots=shots)
        g.on_fallback = lambda old, new: g.notes.append((old, new))
        g.notes = []
        g.capture_raw()
        g.capture_raw()
        return g, restore

    frozen = FastCap('ldopengl', ref.copy())
    g, restore = started([ref, popup, popup], frozen)
    try:
        g.same_since -= adb_game.FROZEN_SECS + 1
        got = g.capture_raw()
        after = g.capture_raw()
    finally:
        restore()
    results.append(('ảnh nhanh đứng hình mà màn hình đã đổi -> dùng ảnh screencap, bỏ cách chụp nhanh, báo một lần',
                    np.array_equal(got, popup) and np.array_equal(after, popup) and g.grabber is None and frozen.closed
                    and g.notes == [('ldopengl', 'screencap')], f'{g.notes} {g.grabber}'))
    still = FastCap('ldopengl', ref.copy())
    g, restore = started([ref], still)
    try:
        g.same_since -= adb_game.FROZEN_SECS + 1
        before = g.screencaps
        got = g.capture_raw()
        checks = g.screencaps - before
        g.capture_raw()
        quiet = g.screencaps - before
    finally:
        restore()
    results.append(('màn hình thật cũng đứng yên -> so một lần, giữ cách chụp nhanh, FROZEN_SECS nữa mới so lại',
                    np.array_equal(got, ref) and g.grabber is still and checks == 1 and quiet == 1 and not g.notes,
                    f'{checks} {quiet} {g.notes}'))
    moving = FastCap('ldopengl', ref.copy())
    g, restore = started([ref, popup], moving)
    try:
        g.same_since -= adb_game.FROZEN_SECS + 1
        moving.queue = [ref.copy(), popup.copy()]
        got = g.capture_raw()
    finally:
        restore()
    results.append(('màn hình vừa đổi giữa hai lần chụp (ảnh nhanh sau đó khớp screencap) -> giữ cách chụp nhanh',
                    np.array_equal(got, popup) and g.grabber is moving and g.stale == 0 and not g.notes, f'{g.notes}'))
    sliding = FastCap('ldopengl', ref.copy())
    g, restore = started([ref] + [popup] * 6, sliding)
    try:
        kept = []
        for k in range(adb_game.FAST_FAILS):
            g.checked_at -= adb_game.VERIFY_EVERY + 1
            sliding.queue = [np.roll(ref, 2 * k + 1, axis=1), np.roll(ref, 2 * k + 2, axis=1)]
            g.capture_raw()
            kept.append(g.grabber is sliding)
    finally:
        restore()
    results.append((f'so định kỳ: ảnh nhanh không khớp screencap {adb_game.FAST_FAILS} lần liền -> bỏ (một lần thì chưa)',
                    kept == [True] * (adb_game.FAST_FAILS - 1) + [False] and g.notes == [('ldopengl', 'screencap')],
                    f'{kept} {g.notes}'))
    rushing = FastCap('PrintWindow', ref.copy())
    rushing.needs_window, rushing.repickable, rushing.exact = False, True, False
    between = np.roll(ref, ref.shape[1] // 3, axis=1)
    g, restore = started([ref] + [between] * 8, rushing)
    try:
        for _ in range(2 * adb_game.FAST_FAILS):
            g.checked_at -= adb_game.VERIFY_EVERY + 1
            rushing.queue = [ref.copy(), popup.copy()]
            g.capture_raw()
        rushed = (g.grabber is rushing, g.stale, list(g.notes), g._same_picture(ref, between), g._same_picture(popup, between))
    finally:
        restore()
    results.append(('so định kỳ khi cảnh đổi nhanh hơn khoảng cách hai lần chụp -> không kết luận, giữ cách chụp nhanh',
                    rushed == (True, 0, [], False, False), str(rushed)))
    lag = FastCap('PrintWindow', ref.copy())
    lag.needs_window, lag.repickable, lag.exact = False, True, False
    g, restore = started([ref, popup, popup], lag)
    try:
        g.checked_at -= adb_game.VERIFY_EVERY + 1
        lag.queue = [ref.copy()]
        g.capture_raw()
        after_lag = (g.grabber is lag, g.stale, list(g.notes))
        g.checked_at -= adb_game.VERIFY_EVERY + 1
        lag.queue = [popup.copy()]
        g.capture_raw()
        recovered = (g.grabber is lag, g.stale, list(g.notes))
    finally:
        restore()
    results.append(('so định kỳ trên màn đang động: lệch 1 nhịp -> giữ PrintWindow, lần sau khớp thì reset stale',
                    after_lag == (True, 1, []) and recovered == (True, 0, []), f'{after_lag} {recovered}'))
    flash = FastCap('PrintWindow', ref.copy())
    flash.needs_window, flash.repickable, flash.exact = False, True, False
    g, restore = game([flash], shots=[ref, ref, ref])
    notes = []
    g.on_fallback = lambda old, new: notes.append((old, new))
    try:
        g.capture_raw()
        flash.queue = [np.zeros_like(ref), ref.copy()]
        g.capture_raw()
        kept_flash = (g.grabber is flash, g.fast_fails, list(notes))
    finally:
        restore()
    results.append(('PrintWindow trúng 1 khung đen lúc chuyển cảnh rồi sáng lại -> không tính lỗi',
                    kept_flash == (True, 0, []), str(kept_flash)))
    opt_pw = FastCap('PrintWindow', ref.copy())
    opt_pw.needs_window, opt_pw.repickable, opt_pw.exact = False, True, False
    g, restore = game([opt_pw], shots=[ref] * 20)
    notes = []
    g.on_fallback = lambda old, new: notes.append((old, new))
    try:
        g.capture_raw()
        opt_pw.fail = True
        for _ in range(adb_game.FAST_FAILS):
            g.capture_raw()
        repicked_opt = (g.grabber is None, g.picked, g.repicks, list(notes))
        opt_pw.fail = False
        g.capture_raw()
        g.capture_raw()
        recovered_opt = (g.grabber is opt_pw, g.picked, g.repicks, list(notes))
        for _ in range(adb_game.WINDOW_REPICKS + 1):
            opt_pw.fail = True
            for _ in range(adb_game.FAST_FAILS):
                g.capture_raw()
        dropped_opt = (g.grabber is None, g.methods.get('capture'), list(notes), bool(g.last_fallback_reason))
    finally:
        restore()
    results.append(('BlueStacks PrintWindow (needs_window=False, repickable=True): lỗi tạm -> chọn lại rồi hồi phục, lỗi liền -> về screencap kèm lý do',
                    repicked_opt == (True, False, 1, []) and recovered_opt == (True, True, 0, [])
                    and dropped_opt == (True, 'screencap', [('PrintWindow', 'screencap')], True),
                    f'{repicked_opt} {recovered_opt} {dropped_opt}'))
    hidden = FastCap('ldopengl', ref.copy())
    g, restore = started([ref, popup, popup], hidden)
    try:
        grabs, before = hidden.grabs, g.screencaps
        g._iconic = lambda: True
        got = g.capture_raw()
        iconic = (hidden.grabs - grabs, g.screencaps - before, g.checked_at)
        g._iconic = lambda: False
        g.capture_raw()
        reopened = g.screencaps - before
    finally:
        restore()
    results.append(('cửa sổ giả lập thu nhỏ -> chụp bằng screencap; mở lại -> so ảnh nhanh đầu tiên với screencap',
                    np.array_equal(got, popup) and iconic == (0, 1, 0.0) and reopened == 2, f'{iconic} {reopened}'))
    blank2 = np.full_like(ref, 40)
    ready = FastCap('ldopengl', ref.copy())
    g, restore = game([ready], shots=[blank2, blank2])
    try:
        t0 = time.perf_counter()
        chosen = g.prepare()
        spent = time.perf_counter() - t0
    finally:
        restore()
    results.append(('prepare(): màn hình đang tải -> chụp lại tới khi chọn xong, nhật ký nói đúng cách đã chọn',
                    chosen.get('capture') == 'ldopengl' and chosen.get('touch') == 'input' and g.grabber is ready
                    and spent < 3, f'{chosen} {spent:.2f}s'))
    raced = FastCap('ldopengl', ref.copy())
    g, restore = game([])
    try:
        sys.modules['emu_capture'] = types.SimpleNamespace(
            open_all=lambda info, serial, size, owner=None, hwnd=0: (g.close(), [raced])[1])
        got = g.capture_raw()
        g.capture_raw()
    finally:
        restore()
    results.append(('đóng (Tìm lại) trong lúc đang thử cách chụp -> đóng cách vừa mở, không giữ lại, không thử lại',
                    np.array_equal(got, ref) and g.grabber is None and raced.closed == 1 and g.picked, str(raced.closed)))
    late = FastCap('ldopengl', ref.copy())
    g, restore = game([late])
    first_shot = g._screencap

    def closing_shot():
        img = first_shot()
        g.close()
        return img
    g._screencap = closing_shot
    try:
        got = g.capture_raw()
    finally:
        restore()
    results.append(('đóng (Tìm lại) trong lúc chụp ảnh đầu để chọn cách chụp -> không mở cách chụp nhanh nào',
                    np.array_equal(got, ref) and g.grabber is None and late.grabs == 0 and not late.closed and g.picked,
                    f'grabs={late.grabs} closed={late.closed}'))

    results.extend(window_capture(game, ref))
    return results + touch_and_shell() + stop_while_the_touch_is_delayed()


class WindowCap(FastCap):
    exact, needs_window, native = False, True, (0, 0)

    def grab(self):
        img = super().grab()
        self.native = (img.shape[1], img.shape[0])
        return img


def window_capture(game, ref):
    results = []
    white = np.full_like(ref, 255)
    small = cv2.resize(ref, (240, 135), interpolation=cv2.INTER_AREA)

    def memu(cands, shots=None):
        g, restore = game(cands, shots)
        g.state = {'iconic': False}
        g.info, g.hwnd, g._iconic = {'name': 'MEmu'}, 1, lambda: g.state['iconic']
        return g, restore

    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white] * 30)
    try:
        first = g.capture_raw()
        shown = g.capture()
        width = g.content_width()
        shots = g.screencaps
    finally:
        restore()
    results.append(('MEmu: screencap trắng tinh mọi lần -> chụp qua cửa sổ, không so (cửa sổ của chính máy đó); ảnh cỡ '
                    'khung vẽ, content_width = độ rộng khung vẽ; nhật ký PrintWindow',
                    g.grabber is win and np.array_equal(first, small) and shown.shape == (90, 160, 3) and width == 240
                    and shots == adb_game.PICTURE_TRIES and g.methods['capture'] == 'PrintWindow',
                    f'{g.methods} shots={shots} width={width}'))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white, white, ref])
    try:
        first = g.capture()
        width = g.content_width()
    finally:
        restore()
    results.append(('MEmu: ảnh screencap có hình sau vài ảnh trắng -> so ảnh qua cửa sổ với nó (khác cỡ, cùng tỉ lệ) rồi dùng; '
                    'content_width = độ rộng khung vẽ ngay từ ảnh đầu (cửa sổ nhỏ thì bot báo một lần, không chập chờn)',
                    g.grabber is win and g.fit == (None, False) and first is not None and g.screencaps == 3
                    and width == 240, f'{g.fit} {g.screencaps} width={width}'))
    wrong = WindowCap('PrintWindow', cv2.resize(np.roll(ref, 100, axis=1), (240, 135)))
    g, restore = memu([wrong])
    try:
        picked = []
        for _ in range(adb_game.PICK_TRIES):
            g.capture_raw()
            picked.append(g.picked)
    finally:
        restore()
    results.append(('MEmu: ảnh qua cửa sổ khác ảnh screencap -> chưa chọn, lần chụp sau thử lại; tới lần thứ PICK_TRIES mới '
                    'về screencap', picked == [False] * (adb_game.PICK_TRIES - 1) + [True] and g.grabber is None
                    and wrong.closed >= adb_game.PICK_TRIES, f'{picked} closed={wrong.closed}'))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white] * 3 + [ref] * 20)
    try:
        g.state['iconic'] = True
        waiting = [g.capture_raw() for _ in range(adb_game.PICK_TRIES + 2)]
        before = (g.minimized(), g.picked, g.pick_tries, win.grabs, all(w is None for w in waiting), g.screencaps)
        deferred = g.prepare()
        g.state['iconic'] = False
        g.capture_raw()
        picked = (g.picked, g.grabber is win, g.minimized())
        g.state['iconic'] = True
        hidden = (g.capture_raw(), g.minimized(), win.grabs)
        g.state['iconic'] = False
        back = g.capture_raw()
    finally:
        restore()
    results.append(('MEmu: cửa sổ thu nhỏ -> không chụp gì, không có ảnh (bot chờ một lần, không chập chờn), chưa chọn cách '
                    'chụp, không tính lần thử, minimized() = True (bot mở lại), prepare() = None; mở lại -> chọn chụp qua '
                    'cửa sổ; thu nhỏ khi đang chạy -> không có ảnh (không lấy screencap trắng)',
                    before == (True, False, 0, 0, True, 0) and deferred is None and picked == (True, True, False)
                    and hidden[0] is None and hidden[1] and back is not None,
                    f'{before} prepare={deferred} {picked} {hidden[1:]}'))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white] * 200)
    notes = []
    try:
        g.on_fallback = lambda old, new: notes.append((old, new))
        g.capture_raw()
        g.stale = 2
        win.fail = True
        for _ in range(adb_game.FAST_FAILS):
            g.capture_raw()
        dropped = (g.grabber is None, g.picked, g.repicks, len(notes), g.stale)
        win.fail = False
        again = g.capture_raw()
        repicked = (g.grabber is win, g.picked, again is not None)
        g.capture_raw()
        reset = g.repicks
    finally:
        restore()
    results.append(('MEmu: chụp qua cửa sổ hỏng FAST_FAILS lần liền -> chọn lại ở lần chụp sau, không về screencap (trắng '
                    'tinh), không báo; ảnh tốt -> đếm lại', dropped == (True, False, 1, 0, 0)
                    and repicked == (True, True, True) and reset == 0 and not notes,
                    f'{dropped} {repicked} reset={reset} {notes}'))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white] * 400)
    notes = []
    try:
        g.on_fallback = lambda old, new: notes.append((old, new))
        for _ in range(adb_game.WINDOW_REPICKS + 1):
            win.fail = False
            g.capture_raw()
            win.fail = True
            for _ in range(adb_game.FAST_FAILS):
                g.capture_raw()
        gave_up = (g.grabber is None, g.picked, g.methods.get('capture'), notes)
    finally:
        restore()
    results.append(('MEmu: chọn lại WINDOW_REPICKS lần liền mà lần nào cũng hỏng ngay -> về screencap, báo một lần',
                    gave_up == (True, True, 'screencap', [('PrintWindow', 'screencap')]), str(gave_up)))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white] * 200)
    notes = []
    try:
        g.on_fallback = lambda old, new: notes.append((old, new))
        g.capture_raw()
        win.fail = True
        for _ in range(adb_game.FAST_FAILS + adb_game.PICK_TRIES):
            g.capture_raw()
        lost = (g.grabber is None, g.picked, g.methods.get('capture'), notes)
    finally:
        restore()
    results.append(('MEmu: chọn lại mà không mở được cách chụp qua cửa sổ (thử đủ PICK_TRIES lần) -> về screencap, báo một lần',
                    lost == (True, True, 'screencap', [('PrintWindow', 'screencap')]), str(lost)))
    win = WindowCap('PrintWindow', small)
    moved = np.roll(ref, 100, axis=1)
    g, restore = memu([win], shots=[ref, moved, moved, moved])
    notes = []
    try:
        g.on_fallback = lambda old, new: notes.append((old, new))
        g.capture_raw()
        g.capture_raw()
        g.same_since -= adb_game.FROZEN_SECS + 1
        g.capture_raw()
        frozen = (g.grabber is None, g.picked, g.repicks, g.methods.get('capture'), notes)
    finally:
        restore()
    results.append(('MEmu: ảnh qua cửa sổ đứng hình (screencap có hình đã khác) -> bỏ hẳn, về screencap, báo một lần; không '
                    'chọn lại (có thể lấy lại đúng cách chụp đứng hình đó)',
                    frozen == (True, True, 0, 'screencap', [('PrintWindow', 'screencap')]), str(frozen)))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[white] * 13 + [ref] + [white] * 50)
    try:
        sys.modules['emu_capture'].render_window = lambda top, size: 7
        sys.modules['emu_capture'].client_size = lambda hwnd: (240, 135)
        sys.modules['emu_capture'].content_rect = lambda w, h, size: (0, 0, w, h)
        g.capture_raw()
        win.fail = True
        for _ in range(adb_game.FAST_FAILS):
            g.capture_raw()
        gap = g.capture()
        gap_width = (gap is not None, g.frame_width, g.content_width(), g.picked)
    finally:
        restore()
    results.append(('MEmu đang chờ chọn lại cách chụp qua cửa sổ: content_width = độ rộng khung vẽ đo thẳng (240), không '
                    'phải của ảnh screencap (320): cửa sổ nhỏ không lọt qua kiểm tra cỡ', gap_width == (True, 320, 240, False),
                    str(gap_width)))
    win = WindowCap('PrintWindow', small)
    win.fail = True
    g, restore = memu([win], shots=[white] * 30)
    try:
        none_yet = (g.prepare(), g.picked)
    finally:
        restore()
    results.append(('prepare(): chưa chọn được cách chụp -> None (nhật ký không ghi "screencap")', none_yet == (None, False),
                    str(none_yet)))
    win = WindowCap('PrintWindow', small)
    g, restore = memu([win], shots=[ref] + [white] * 10)
    try:
        g.capture_raw()
        g.capture_raw()
        g.same_since -= adb_game.FROZEN_SECS + 1
        before = g.screencaps
        frozen = g.capture_raw()
        waited = g.capture_raw()
        checks = g.screencaps - before
        win.frame = np.zeros_like(small)
        dark = g.capture_raw()
    finally:
        restore()
    results.append(('MEmu đang chụp qua cửa sổ: screencap trắng tinh khi so -> giữ ảnh qua cửa sổ, không tính hỏng; ảnh '
                    'đen mà screencap trắng -> không có ảnh, không tính hỏng', np.array_equal(frozen, small)
                    and np.array_equal(waited, small) and checks == 1 and dark is None and g.grabber is win
                    and g.fast_fails == 0 and g.stale == 0, f'checks={checks} fails={g.fast_fails} stale={g.stale}'))
    g, restore = game([], shots=[ref, white, ref])
    try:
        g.capture_raw()
        none = g.capture_raw()
        pic = g.capture_raw()
    finally:
        restore()
    results.append(('chỉ có screencap: ảnh trắng tinh -> None; ảnh có hình -> dùng', none is None and pic is not None
                    and adb_game.no_picture(white) and not adb_game.no_picture(ref), ''))
    g, restore = memu([])
    try:
        g.hwnd = 0
        g.state['iconic'] = True
        no_window = (g.minimized(), g.capture_raw() is not None, g.picked)
    finally:
        restore()
    results.append(('MEmu không biết cửa sổ của máy -> minimized() = False, chọn screencap ngay (không thử lại)', no_window == (False, True, True),
                    str(no_window)))
    return results


def touch_and_shell():
    results = []
    ref = picture()

    restore = with_modules(maatouch=types.SimpleNamespace(MaaTouch=FakeTouch))
    try:
        def touch_game(transport='socket'):
            g = AdbGame(base=(BASE_W, BASE_H))
            g.serial, g.transport, g.size, g.picked = 'emulator-5554', transport, (1920, 1080), True
            g.sent = []
            g._input = lambda args, **_k: g.sent.append(args)
            return g
        FakeTouch.started.clear()
        g = touch_game()
        notes = []
        g.on_fallback = lambda old, new: notes.append((old, new))
        g.click(CX, CY)
        g.click(CX, CY, hold=0.12)
        g.drag(600, 300, 400)
        touch = g.touch
        ok_normal = (touch.taps == [(DX, DY, adb_game.TAP_HOLD), (DX, DY, 0.12)] and not g.sent
                     and touch.swipes == [(*g._to_device(600, 300), g._to_device(600, 300)[0], g._to_device(600, 400)[1],
                                           600)] and FakeTouch.started == [('emulator-5554', (1920, 1080))]
                     and g.methods['touch'] == 'MaaTouch')
        touch.fail = 'tap'
        g.click(CX, CY)
        lost = list(g.sent)
        g.click(CX, CY)
        results.append(('MaaTouch: bấm / vuốt đúng toạ độ máy; hỏng giữa chừng -> không bấm lại lần đó bằng input, báo '
                        'một lần, lần sau dùng input', ok_normal and lost == [] and g.sent == [f'tap {DX} {DY}']
                        and notes == [('MaaTouch', 'input')] and touch.closed == 1 and g.touch is None
                        and len(FakeTouch.started) == 1 and g.methods['touch'] == 'input',
                        f'{touch.taps} {g.sent} {notes}'))
        g = touch_game()
        notes = []
        g.on_fallback = lambda old, new: notes.append((old, new))
        g.click(CX, CY)
        dead = g.touch
        dead.fail = 'notsent'
        g.click(CX, CY)
        results.append(('MaaTouch đã đóng trước khi gửi (TouchNotSent) -> bấm lần đó bằng input, báo một lần',
                        g.sent == [f'tap {DX} {DY}'] and dead.taps == [(DX, DY, adb_game.TAP_HOLD)] and g.touch is None
                        and dead.closed == 1 and notes == [('MaaTouch', 'input')], f'{g.sent} {notes}'))
        g = touch_game()
        g.click(CX, CY)
        g.touch.fail = 'swipe'
        g.drag(600, 300, 400)
        results.append(('MaaTouch vuốt lỗi -> vuốt lại bằng input (cuộn thêm không sao)', len(g.sent) == 1
                        and g.sent[0].startswith('swipe ') and g.sent[0].endswith(' 600'), str(g.sent)))
        g = touch_game()
        g.emulator = 'LDPlayer'
        g.wheel(640, 300, -6)
        fast_touch = g.touch
        fast_touch.fail = 'swipe'
        g.wheel(640, 300, 6)
        g.drag(640, 480, 150)
        results.append(('LDPlayer: vuốt hết danh sách 250 ms qua MaaTouch hoặc input, kéo dự phòng 600 ms',
                        [swipe[-1] for swipe in fast_touch.swipes] == [250]
                        and [command.split()[-1] for command in g.sent] == ['250', '600'],
                        f'{fast_touch.swipes} {g.sent}'))
        for emulator in ('MuMu', 'BlueStacks', 'MEmu'):
            g = touch_game()
            g.emulator = emulator
            g.wheel(640, 300, -6)
            fast_touch = g.touch
            g.wheel(640, 300, 3)
            fast_touch.fail = 'swipe'
            g.wheel(640, 300, 6)
            results.append((f'{emulator}: vuốt dài 250 ms với MaaTouch, vuốt ngắn và ADB giữ 600 ms',
                            [swipe[-1] for swipe in fast_touch.swipes] == [250, 600]
                            and [command.split()[-1] for command in g.sent] == ['600'],
                            f'{fast_touch.swipes} {g.sent}'))
        FakeTouch.refuse = True
        g = touch_game()
        g.click(CX, CY)
        FakeTouch.refuse = False
        g_exe = touch_game('exe')
        FakeTouch.started.clear()
        g_exe.click(CX, CY)
        results.append(('MaaTouch không chạy được / không có adb server -> lệnh input', g.sent == [f'tap {DX} {DY}']
                        and g.methods['touch'] == 'input' and g_exe.sent == [f'tap {DX} {DY}'] and not FakeTouch.started,
                        f'{g.sent} {g_exe.sent}'))
        cap = FastCap('ldopengl', ref.copy())
        g = touch_game()
        g.click(CX, CY)
        touch, g.grabber = g.touch, cap
        g.close()
        FakeTouch.started.clear()
        g.click(CX, CY)
        closed_state = (g.touch is None and g.grabber is None and g.picked and g.touch_tried and not FakeTouch.started
                        and g.sent == [f'tap {DX} {DY}'])
        g.devices = [('LDPlayer', 'emulator-5554')]
        g.select('emulator-5554')
        results.append(('đóng -> dừng MaaTouch, đóng cách chụp nhanh, không tự mở lại; chọn máy (select / find) -> chọn lại',
                        touch.closed == 1 and cap.closed == 1 and closed_state and not g.picked and not g.touch_tried
                        and g.methods == {}, f'{touch.closed} {cap.closed} {closed_state} {g.methods}'))
        g = touch_game()
        FakeTouch.during_start = g.close
        g.click(CX, CY)
        FakeTouch.during_start = None
        raced = FakeTouch.last
        results.append(('đóng trong lúc đang mở MaaTouch -> đóng MaaTouch vừa mở, không giữ lại; lần bấm đó dùng input',
                        raced.closed == 1 and g.touch is None and g.sent == [f'tap {DX} {DY}'], f'{raced.closed} {g.sent}'))
    finally:
        restore()
        FakeTouch.refuse = False
        FakeTouch.during_start = None

    real_popen = adb_game.subprocess.Popen
    try:
        shells = [FakeShell(answer=False)]
        adb_game.subprocess.Popen = lambda *a, **k: shells.pop(0)
        g = AdbGame()
        g.serial, g.adb = 'emulator-5554', 'adb.exe'
        first = shells[0]
        try:
            g.shell('input tap 1 2', timeout=0.3)
            raised = False
        except adb_game.AdbError:
            raised = True
        shells = [FakeShell(fail_write=True), FakeShell()]
        broken, good = shells
        g2 = AdbGame()
        g2.serial, g2.adb = 'emulator-5554', 'adb.exe'
        g2.shell('input tap 1 2', timeout=2)
    finally:
        adb_game.subprocess.Popen = real_popen
    results.append(('adb shell: đã gửi mà không thấy xong -> lỗi, không gửi lại (Xác nhận refresh không bị bấm hai lần); '
                    'phiên đóng trước khi gửi -> mở phiên mới, gửi một lần', raised and len(first.writes) == 1
                    and not broken.writes and len(good.writes) == 1, f'{first.writes} {good.writes}'))
    return results


def stop_while_the_touch_is_delayed():
    """Every route: `before_down` is asked after the slow step (`slow`), right before the touch goes out."""
    class Stopped(Exception):
        pass

    def handler(service, conn):
        okay(conn) if service.startswith('exec:input ') else fail(conn, 'closed')
    results = []
    real = adb_game.ADB_PORT, adb_game.adb_open, adb_game._okay, adb_game.subprocess.Popen
    for route in ('MaaTouch', 'MaaTouch closed', 'adb server', 'adb.exe', 'adb.exe, shell closed'):
        for stops in (False, True):
            stop, asked, shells = [], [], [FakeShell(fail_write=True)] * (route == 'adb.exe, shell closed') + [FakeShell()]
            last_shell = shells[-1]

            def slow():
                stop.append(True) if stops else None

            def before_down():
                asked.append(bool(stop))
                if stop:
                    raise Stopped

            def popen(*_a, **_k):
                if len(shells) == 1:
                    slow()
                return shells.pop(0)

            def okay_reply(sock):
                real[2](sock)
                slow()
            g = AdbGame(base=(BASE_W, BASE_H))
            g.serial, g.adb, g.size, g.picked, g.touch_tried = 'emulator-5554', 'adb.exe', (1920, 1080), True, True
            touch = None
            if route.startswith('MaaTouch'):
                touch = g.touch = FakeTouch()
            if route == 'MaaTouch':
                slow()
            elif route == 'MaaTouch closed':
                touch.fail, touch.close = 'notsent', slow
            try:
                with FakeAdbServer(handler) as srv:
                    adb_game.ADB_PORT, adb_game.subprocess.Popen = srv.port, popen
                    if not route.startswith('adb.exe'):
                        adb_game.adb_open = adb_game.real_adb_open
                    if route == 'adb server':
                        adb_game._okay = okay_reply
                    try:
                        g.click(CX, CY, before_down=before_down)
                        raised = False
                    except Stopped:
                        raised = True
                    sent = (len(touch.taps) if touch else 0) + srv.requests.count(f'exec:input tap {DX} {DY}') + len(last_shell.writes)
            finally:
                adb_game.ADB_PORT, adb_game.adb_open, adb_game._okay, adb_game.subprocess.Popen = real
            ok = raised == stops and sent == (not stops) and asked[-1:] == [stops] and (route == 'adb.exe, shell closed' or len(asked) == 1)
            if route == 'MaaTouch':
                ok = ok and g.touch is touch and not touch.closed
            results.append((f'{route}: Stop pressed just before the touch goes out ({stops}) -> {"nothing" if stops else "one touch"} sent',
                            ok, f'raised {raised}, sent {sent}, asked {asked}'))
    return results


def main():
    results = []
    i18n.set_language('vi')

    ok = True
    for head in (12, 16):
        img = parse_screencap(raw_image(8, 4, head))
        ok = ok and img.shape == (4, 8, 3) and tuple(img[0, 0]) == (50, 100, 200)
    try:
        parse_screencap(b'\1\0\0\0' * 3 + b'xx')
        bad = False
    except adb_game.AdbError:
        bad = True
    results.append(('screencap thô (đầu 12 / 16 byte) -> ảnh BGR, dữ liệu hỏng -> báo lỗi', ok and bad, ''))

    tmp = scratch()
    conf = os.path.join(tmp, 'bluestacks.conf')
    with open(conf, 'w', encoding='utf-8') as f:
        f.write('bst.enable_adb_access="0"\nbst.instance.Pie64.status.adb_port="5555"\n'
                'bst.instance.Pie64_1.status.adb_port="5617"\n')
    results.append(('bluestacks.conf -> cổng từng máy, ADB đang tắt',
                    bluestacks_ports(conf) == ['127.0.0.1:5555', '127.0.0.1:5617']
                    and bluestacks_adb_enabled(conf) is False, str(bluestacks_ports(conf))))
    with open(conf, 'wb') as f:
        f.write(b'bst.a="1"\r\nbst.enable_adb_access="0"\r\nbst.enable_adb_access_x="0"\r\n')
    enable_bluestacks_adb(conf)
    with open(conf, 'rb') as f, open(conf + '.arkysuite.bak', 'rb') as g:
        now, old = f.read(), g.read()
    gone = os.path.join(tmp, 'no_key.conf')
    with open(gone, 'wb') as f:
        f.write(b'bst.a="1"')
    enable_bluestacks_adb(gone)
    with open(gone, 'rb') as f:
        added = f.read()
    results.append(('Bật ADB giúp tôi: đổi đúng một dòng thành "1" (giữ CRLF, giữ bản cũ ở .arkysuite.bak); thiếu dòng '
                    '-> thêm vào', now == b'bst.a="1"\r\nbst.enable_adb_access="1"\r\nbst.enable_adb_access_x="0"\r\n'
                    and old.count(b'access="0"') == 1 and bluestacks_adb_enabled(conf) is True
                    and added == b'bst.a="1"\nbst.enable_adb_access="1"\n', repr(now)))

    ld = os.path.join(tmp, 'LDPlayer')
    os.makedirs(ld)
    open(os.path.join(ld, 'adb.exe'), 'w').close()
    procs = [(10, 'explorer.exe', r'C:\Windows\explorer.exe'), (42, 'dnplayer.exe', os.path.join(ld, 'dnplayer.exe'))]
    found = detect_emulators(procs)
    results.append(('tiến trình dnplayer.exe -> LDPlayer, adb.exe cùng thư mục, emulator-5554 đầu danh sách',
                    len(found) == 1 and found[0]['name'] == 'LDPlayer' and found[0]['adb'] == os.path.join(ld, 'adb.exe')
                    and found[0]['serials'][0] == 'emulator-5554', str(found)[:120]))

    real_run, real_port = adb_game.run_adb, adb_game.port_open
    real = {k: getattr(AdbGame, k) for k in ('capture_raw', 'read_size', 'game_open')}
    AdbGame.find = getattr(AdbGame, 'real_find', AdbGame.find)
    fake = FakeAdb(['emulator-5554'], listening={'127.0.0.1:5555', '127.0.0.1:5565'})
    adb_game.run_adb = fake
    asked = []
    adb_game.port_open = lambda s, timeout=0.1: asked.append(s) or s in fake.listening
    try:
        emus = [{'name': 'BlueStacks', 'pid': 0, 'adb': 'adb.exe',
                 'serials': ['127.0.0.1:5555', '127.0.0.1:5565', '127.0.0.1:5575']}]
        g = AdbGame(base=(BASE_W, BASE_H))
        g._main_window = lambda pid: 0
        g.shell = lambda cmd, **_k: None
        ok = g.find(emus)
        connected = [c[1] for c in fake.calls if c[0] == 'connect']
        results.append(('tìm: chỉ connect cổng TCP đang mở và chưa có máy (5555 = emulator-5554, 5575 đóng), đặt tên theo '
                        'giả lập', ok and connected == ['127.0.0.1:5565'] and sorted(asked) == ['127.0.0.1:5565', '127.0.0.1:5575']
                        and g.devices == [('BlueStacks', 'emulator-5554'), ('BlueStacks', '127.0.0.1:5565')]
                        and g.serial == 'emulator-5554', f'{connected} {g.devices}'))
        two = [{'name': 'BlueStacks', 'pid': 0, 'adb': 'adb.exe', 'serials': ['127.0.0.1:5555']},
               {'name': 'LDPlayer', 'pid': 0, 'adb': 'adb.exe', 'serials': ['emulator-5554', '127.0.0.1:5555']}]
        real_path, real_listen = adb_game._process_path, adb_game.listening_pids
        labels = []
        try:
            adb_game.run_adb = FakeAdb(['emulator-5554'])
            for table, exe in (({('127.0.0.1', 5555): 111}, r'C:\Program Files\BlueStacks_nxt\HD-Player.exe'),
                               ({('0.0.0.0', 5555): 222}, r'C:\Program Files\ldplayer9box\Ld9BoxHeadless.exe'), ({}, None)):
                adb_game.listening_pids = lambda table=table: table
                adb_game._process_path = lambda pid, exe=exe: exe
                gx = AdbGame()
                gx.shell = lambda cmd, **_k: None
                gx.find(two)
                labels.append((gx.devices, gx.owner, gx.info.get('name')))
        finally:
            adb_game.run_adb, adb_game._process_path, adb_game.listening_pids = fake, real_path, real_listen
        results.append(('hai giả lập cùng chạy: tên máy theo chương trình nghe cổng ADB (HD-Player giữ 5555 -> BlueStacks), '
                        'không biết chủ cổng -> theo địa chỉ như cũ', labels == [
                            ([('BlueStacks', 'emulator-5554')], 111, 'BlueStacks'),
                            ([('LDPlayer', 'emulator-5554')], 222, 'LDPlayer'),
                            ([('LDPlayer', 'emulator-5554')], None, 'LDPlayer')], str(labels)))
        import socket
        with socket.socket() as srv:
            srv.bind(('127.0.0.1', 0))
            srv.listen()
            mine = adb_game.real_listening_pids().get(('127.0.0.1', srv.getsockname()[1]))
        table = {('127.0.0.1', 5555): 111, ('0.0.0.0', 5555): 222, ('0.0.0.0', 5557): 333}
        owners = [adb_game.port_owner(s, table) for s in ('emulator-5554', '127.0.0.1:5555', '127.0.0.2:5555',
                                                         'localhost:5557', 'emulator-5556', '192.168.1.5:5555')]
        results.append(('bảng cổng đang nghe (GetExtendedTcpTable) -> đúng pid; chủ cổng: nghe đúng địa chỉ trước, 0.0.0.0 sau',
                        mine == os.getpid() and owners == [111, 111, 222, 333, 333, None]
                        and [(adb_game.adb_address(s) or (None, None))[1] for s in ('127.0.0.1:5555', 'emulator-5554', 'localhost:16384',
                                                            '192.168.1.5:5555')] == [5555, 5555, 16384, None],
                        f'{mine} {os.getpid()} {owners}'))
        both = FakeAdb(['emulator-5554'], listening={'127.0.0.2:5555'}, e7={'127.0.0.2:5555'})
        ld_adb = r'C:\LDPlayer\LDPlayer9\adb.exe'
        pids = {111: r'C:\Program Files\BlueStacks_nxt\HD-Player.exe',
                222: r'C:\Program Files\ldplayer9box\Ld9BoxHeadless.exe', 333: ld_adb}
        real_open = adb_game.port_open
        probed = []
        try:
            adb_game.run_adb = both
            adb_game.listening_pids = lambda: {('127.0.0.1', 5555): 111, ('0.0.0.0', 5555): 222,
                                              ('127.0.0.1', adb_game.ADB_PORT): 333}
            adb_game._process_path = lambda pid: pids.get(pid)
            adb_game.port_open = lambda s, timeout=0.1: probed.append(s) or s in both.listening
            gb = AdbGame()
            gb.shell = lambda cmd, **_k: None
            found_both = gb.find([two[0], dict(two[1], adb=ld_adb)])
        finally:
            adb_game.run_adb, adb_game._process_path, adb_game.listening_pids = fake, real_path, real_listen
            adb_game.port_open = real_open
        results.append(('LDPlayer bị BlueStacks che cổng 5555 -> tìm thêm 127.0.0.2:5555, đúng tên; máy mở Epic Seven lên đầu',
                        found_both and gb.devices == [('LDPlayer', '127.0.0.2:5555'), ('BlueStacks', 'emulator-5554')]
                        and gb.serial == '127.0.0.2:5555' and gb.owner == 222 and gb.info.get('name') == 'LDPlayer'
                        and [c[1] for c in both.calls if c[0] == 'connect'] == ['127.0.0.2:5555'] and not probed,
                        f'{gb.devices} {gb.owner} {[c for c in both.calls if c[0] == "connect"]}'))
        results.append(('hai giả lập dùng chung ADB server -> dùng bộ ADB đang chạy', gb.adb == ld_adb, str(gb.adb)))
        mumu = [{'name': 'MuMu', 'pid': 0, 'adb': 'adb.exe',
                 'serials': ['127.0.0.1:%d' % (16384 + 32 * i) for i in range(8)] + ['127.0.0.1:7555']}]
        mumu_exe = r'C:\Program Files\Netease\MuMuPlayer\nx_device\15.0\shell\MuMuNxDevice.exe'
        listed = []
        try:
            adb_game.run_adb = FakeAdb(['127.0.0.1:7555', '127.0.0.1:16384'])
            adb_game._process_path = lambda pid: mumu_exe if pid == 24600 else None
            adb_game.port_open = lambda s, timeout=0.1: False
            for table in ({('127.0.0.1', 16384): 24600, ('127.0.0.1', 7555): 24600}, {}):
                adb_game.listening_pids = lambda table=table: table
                gm = AdbGame()
                gm.shell = lambda cmd, **_k: None
                gm.find(mumu)
                listed.append((gm.devices, gm.serial, gm.owner))
        finally:
            adb_game.run_adb, adb_game._process_path, adb_game.listening_pids = fake, real_path, real_listen
            adb_game.port_open = real_open
        results.append(('một máy nghe hai cổng ADB (MuMu 6: 16384 và 7555) -> một dòng, cổng 16384; không biết chủ cổng -> '
                        'cả hai như cũ', listed == [
                            ([('MuMu', '127.0.0.1:16384')], '127.0.0.1:16384', 24600),
                            ([('MuMu', '127.0.0.1:7555'), ('MuMu', '127.0.0.1:16384')], '127.0.0.1:7555', None)],
                        str(listed)))
        sent_b, blocked = [], []
        gb.transport, gb.touch_tried, gb.size = 'exe', True, (1920, 1080)
        gb.shell = lambda cmd, **_k: sent_b.append(cmd)
        try:
            adb_game.run_adb = both
            for table in ({('127.0.0.1', 5555): 111, ('0.0.0.0', 5555): 333}, {('127.0.0.1', 5555): 111,
                                                                                ('0.0.0.0', 5555): 222}, {}):
                adb_game.listening_pids = lambda table=table: table
                before = len(both.calls)
                for act in (lambda: gb.click(CX, CY), gb._screencap):
                    try:
                        act()
                        blocked.append(False)
                    except adb_game.AdbError:
                        blocked.append(True)
                blocked.append(len(both.calls) - before)
        finally:
            adb_game.run_adb, adb_game.listening_pids = fake, real_listen
        results.append(('cổng ADB của máy đang chọn đổi chủ -> báo lỗi, không bấm, không chụp; chủ cũ / không biết chủ -> như cũ',
                        blocked == [True, True, 0, False, False, 1, False, False, 1]
                        and sent_b == [f'input tap {DX} {DY}', f'input tap {DX} {DY}'], f'{blocked} {sent_b}'))
        gb.emulators = [dict(two[0], pid=111), dict(two[1], pid=444)]
        gb._main_window = lambda pid: {111: 1001, 444: 1004}.get(pid, 0)
        windows = []
        for s in ('emulator-5554', '127.0.0.2:5555'):
            gb.select(s)
            windows.append((gb.emulator, gb.owner, gb.hwnd))
        results.append(('đổi máy -> cửa sổ theo máy vừa chọn (BlueStacks: HD-Player nhận cổng; LDPlayer: cửa sổ giả lập)',
                        windows == [('BlueStacks', 111, 1001), ('LDPlayer', 222, 1004)], str(windows)))
        gb.emulators = [dict(two[0], pid=111), dict(two[1], pid=444, pids=[444, 445])]
        gb._main_window = lambda pid: {111: 1001, 444: 1004, 445: 1005}.get(pid, 0)
        asked_pid, multi = [], []
        for answer in (445, None):
            restore = with_modules(emu_capture=types.SimpleNamespace(
                player_pid=lambda info, serial, owner, answer=answer: asked_pid.append((serial, owner)) or answer))
            try:
                gb.select('127.0.0.2:5555')
                multi.append(gb.hwnd)
            finally:
                restore()
        results.append(('giả lập chạy nhiều máy -> cửa sổ của đúng máy đang chọn; không biết máy nào -> không lấy cửa sổ máy khác',
                        multi == [1005, 0] and asked_pid == [('127.0.0.2:5555', 222)] * 2, f'{multi} {asked_pid}'))
        kept = []
        try:
            adb_game.run_adb = both
            adb_game.listening_pids = lambda: {('127.0.0.1', 5555): 111, ('0.0.0.0', 5555): 222}
            adb_game._process_path = lambda pid: pids.get(pid)
            adb_game.port_open = lambda s, timeout=0.1: s in both.listening
            gb.shell = lambda cmd, **_k: None
            gb.select('emulator-5554')
            for g_ in (gb, AdbGame()):
                g_.shell = lambda cmd, **_k: None
                g_._main_window = lambda pid: 0
                g_.find(two)
                kept.append((g_.serial, g_.owner))
        finally:
            adb_game.run_adb, adb_game._process_path, adb_game.listening_pids = fake, real_path, real_listen
            adb_game.port_open = real_open
        results.append(('Bắt đầu / Quét thử tìm lại -> vẫn máy đã chọn (BlueStacks); lần tìm mới -> máy đang mở Epic Seven',
                        kept == [('emulator-5554', 111), ('127.0.0.2:5555', 222)], str(kept)))
        fake.calls.clear()
        g6 = AdbGame(serial='192.168.1.5:5555')
        g6.shell = lambda cmd, **_k: None
        found6 = g6.find([dict(emus[0], name='LDPlayer')])
        results.append(('địa chỉ ADB tự nhập -> connect luôn, không thử cổng trước; không kết nối được -> adb_no_device',
                        not found6 and [c[1] for c in fake.calls if c[0] == 'connect'] == ['192.168.1.5:5555']
                        and '192.168.1.5:5555' not in asked and g6.problem == 'adb_no_device', str(g6.problem)))

        sent = []
        g.shell = lambda cmd, **_k: sent.append(cmd)
        img = g.capture()
        g.click(CX, CY)
        g.wheel(600, 300, 6)
        g.wheel(600, 300, -6)
        y = [int(c.split()[3]) for c in sent[1:]], [int(c.split()[5]) for c in sent[1:]]
        results.append((f'chụp -> {BASE_W}x{BASE_H}; click ({CX}, {CY}) -> input tap {DX} {DY}; cuộn lên = vuốt xuống, cuộn xuống = vuốt lên',
                        img.shape == (BASE_H, BASE_W, 3) and g.size == (1920, 1080) and sent[0] == f'input tap {DX} {DY}'
                        and y[1][0] > y[0][0] and y[1][1] < y[0][1]
                        and all(c.endswith(' 600') for c in sent[1:]), str(sent)))
        results.append(('Epic Seven đang mở (dumpsys window có epic7)', g.game_open(), ''))

        real_popen, killed = adb_game.subprocess.Popen, []

        class Screencap:
            def __init__(self, data):
                self.stdout = io.BytesIO(data)

            def kill(self):
                killed.append(self.stdout.tell())

            def wait(self, timeout=None):
                return 0
        try:
            adb_game.subprocess.Popen = lambda *a, **k: Screencap(raw_image(1280, 720, 16))
            g7 = AdbGame(serial='emulator-5554')
            g7.serial, g7.adb = 'emulator-5554', 'adb.exe'
            got = g7.read_size()
            adb_game.subprocess.Popen = lambda *a, **k: Screencap(b'')
            lost = g7.read_size()
        finally:
            adb_game.subprocess.Popen = real_popen
        results.append(('độ phân giải: đọc 12 byte đầu rồi dừng adb (không tải cả ảnh); không đọc được -> giữ cỡ cũ',
                        got == (1280, 720) and killed[0] == 12 and lost is None and g7.size == (1280, 720), f'{got} {killed}'))

        def refuse(cmd, **_k):
            raise adb_game.AdbError('adb shell: ' + cmd)
        g4 = AdbGame()
        g4.shell = refuse
        ok_bs = g4.find(emus)
        g5 = AdbGame()
        g5.shell = refuse
        ok_ld = g5.find([dict(emus[0], name='LDPlayer')])
        results.append(('máy chặn lệnh ADB -> không tìm thấy; BlueStacks: adb_off_bluestacks, giả lập khác: adb_refused',
                        not ok_bs and g4.problem == 'adb_off_bluestacks' and g4.serial is None and not g4.devices
                        and not ok_ld and g5.problem == 'adb_refused', f'{g4.problem} {g5.problem}'))

        fake.ready = []
        real_enabled = adb_game.bluestacks_adb_enabled
        adb_game.bluestacks_adb_enabled = lambda conf=None: False
        g2 = AdbGame()
        ok = g2.find(emus)
        adb_game.bluestacks_adb_enabled = real_enabled
        results.append(('BlueStacks tắt ADB -> không thấy máy, lý do adb_off_bluestacks', not ok
                        and g2.problem == 'adb_off_bluestacks', str(g2.problem)))
        g3 = AdbGame()
        results.append(('không có giả lập nào chạy -> adb_no_emulator', not g3.find([])
                        and g3.problem == 'adb_no_emulator', str(g3.problem)))
    finally:
        adb_game.run_adb, adb_game.port_open = real_run, real_port

    state = {'found': True}

    def fake_find(self, emulators=None):
        self.devices = state.get('devices', [('BlueStacks', 'emulator-5554'), ('LDPlayer', 'emulator-5556')]) if state['found'] else []
        self.problem = None if state['found'] else state.get('problem', 'adb_off_bluestacks')
        self.count = len(self.devices)
        if self.devices:
            self.emulator, self.serial = self.devices[0]
        return bool(self.devices)

    ui_data({'language': 'vi', 'source': 'emulator', 'limits': {'max_refreshes': 10}})
    AdbGame.find = fake_find
    AdbGame.read_size = lambda self: setattr(self, 'size', (1600, 900))
    AdbGame.game_open = lambda self: True
    errors = []
    real_error, real_steam = app.messagebox.showerror, app.GameWindow.find
    app.GameWindow.find = lambda self: False
    app.messagebox.showerror = lambda title, msg, **k: errors.append(msg)
    try:
        a = app.App()
        pump(a.root)
        results.append(('đã lưu Giả lập -> bot dùng ADB, trạng thái ghi tên + độ phân giải, có ô chọn máy (2 máy)',
                        a.window is a.emu_window and a.win_label.cget('text') == '● BlueStacks (1600 × 900)'
                        and a.device_box.winfo_manager() == 'pack' and not a.fix_row.winfo_manager(),
                        a.win_label.cget('text')))
        results.append(('Nâng cao (Giả lập): có Địa chỉ ADB, không có Kích thước / Tự mở lại game',
                        a.emu_adv.winfo_manager() == 'pack' and not a.steam_adv.winfo_manager(), ''))
        a.device_box.current(2)
        a.select_device()
        results.append(('chọn máy thứ hai -> bot điều khiển máy đó', a.emu_window.serial == 'emulator-5556'
                        and 'LDPlayer' in a.win_label.cget('text'), a.win_label.cget('text')))
        a.find_game()
        pump(a.root)
        results.append(('Tìm lại giữ máy đã chọn và lưu lựa chọn vào cài đặt',
                        a.emu_window.serial == 'emulator-5556'
                        and a.load_settings().get('emulator_choice') == ['LDPlayer', 'emulator-5556'],
                        str(a.emulator_choice)))
        a.scanning = True
        a.device_box.current(1)
        a.select_device()
        a.scanning = False
        results.append(('đang quét thử -> không đổi máy, ô chọn quay về máy đang quét', a.emu_window.serial == 'emulator-5556'
                        and a.device_box.current() == 2, f'{a.emu_window.serial} {a.device_box.current()}'))
        a.scanning = True
        sid, same = a.search_id, a.emu_window
        a.find_game()
        a.scanning = False
        results.append(('đang quét thử -> Tìm lại không thay / đóng máy đang quét', a.search_id == sid and a.emu_window is same
                        and not a.searching, f'{a.search_id - sid} {a.searching}'))
        pins, real_pin = [], a.pin_game
        a.pin_game = lambda on: pins.append((on, a.emu_window.serial))
        a.pin_var.set(True)
        a.device_box.current(1)
        a.select_device()
        a.pin_var.set(False)
        a.pin_game = real_pin
        results.append(('ghim cửa sổ game + đổi máy -> bỏ ghim cửa sổ máy cũ, ghim cửa sổ máy mới',
                        pins == [(False, 'emulator-5556'), (True, 'emulator-5554')], str(pins)))
        a.device_box.current(2)
        a.select_device()
        results.append(('16:9 + game đang mở -> sẵn sàng chạy', a.ready_window() and not errors, str(errors)))
        scans, real_scan = [], app.scan_once
        app.scan_once = lambda win, **kw: scans.append((win, kw)) or 'ok'
        try:
            for on in (True, False):
                a.restore_var.set(on)
                a.scan()
                pump(a.root, 0.4)
        finally:
            app.scan_once = real_scan
            a.restore_var.set(True)
        results.append(('Quét thử trên giả lập: truyền "Tự mở lại" + nhật ký xuống scan_once (MEmu thu nhỏ: mở lại rồi mới chụp)',
                        [kw.get('auto_restore') for _, kw in scans] == [True, False]
                        and all(win is a.emu_window and callable(kw.get('log')) for win, kw in scans) and not a.scanning,
                        str([kw.get('auto_restore') for _, kw in scans])))
        go, real_scan = threading.Event(), app.scan_once
        app.scan_once = lambda win, **kw: go.wait(5) and 'ok'
        segs = {s.cget('value'): s for s, _ in a._settings_widgets if s.winfo_class() == 'TRadiobutton'}
        title, window = a.root.title(), a.window
        try:
            a.scan()
            pump(a.root, 0.1)
            locked = [s.instate(['disabled']) for s in segs.values()]
            segs['steam'].invoke()
            clicked = (a.source_var.get(), a.window is window, a.root.title() == title)
            a.source_var.set('steam')
            a.change_source()
            direct = (a.source_var.get(), a.window is window, a.root.title() == title)
            go.set()
            pump(a.root, 0.4)
            unlocked = [s.instate(['!disabled']) for s in segs.values()]
        finally:
            app.scan_once = real_scan
            go.set()
            a.source_var.set('emulator')
        results.append(('đang quét thử -> nút Steam / Giả lập bị khoá; đổi nguồn giữa chừng -> nút quay về Giả lập, '
                        'cửa sổ bot dùng + tên cửa sổ giữ nguyên; quét xong -> mở lại hai nút',
                        len(segs) == 2 and all(locked) and clicked == ('emulator', True, True)
                        and direct == ('emulator', True, True) and all(unlocked) and not a.scanning,
                        f'khoá {locked}, bấm {clicked}, gọi {direct}, sau {unlocked}'))
        results.append(('tên cửa sổ theo nguồn: Giả lập', a.root.title() == 'Secret Shop - ' + i18n.t('src_emulator'),
                        a.root.title()))
        hidden_before = a.emu_restore.winfo_manager()
        state['devices'] = [('MEmu', '127.0.0.1:21503')]
        a.find_window()
        results.append(('máy đã chọn mất kết nối -> giữ ô chọn, Bắt đầu báo chọn lại',
                        a.device_box.get() == i18n.t('emu_choice_offline', name='LDPlayer')
                        and not a.ready_window() and errors[-1] == i18n.t('err_emu_preferred_missing'),
                        a.device_box.get()))
        a.device_box.current(0)
        a.select_device()
        pump(a.root)
        shown = a.emu_restore.winfo_manager()
        results.append(('chỉ có một giả lập -> mục Chọn giả lập vẫn hiện',
                        a.device_box.master is a.win_row and a.device_box.winfo_manager() == 'pack'
                        and a.win_label.pack_info()['in'] is a.emu.status_header
                        and len(a.device_box.cget('values')) == 2, str(a.device_box.cget('values'))))
        del state['devices']
        a.find_window()
        results.append(('Nâng cao (Giả lập): công tắc "Tự mở lại game" chỉ hiện với giả lập chụp qua cửa sổ (MEmu), cùng cài đặt '
                        'với Steam', not hidden_before and shown == 'pack' and not a.emu_restore.winfo_manager(),
                        f'{hidden_before!r} {shown!r} {a.emu_restore.winfo_manager()!r}'))
        AdbGame.read_size = lambda self: setattr(self, 'size', (900, 1600))
        results.append(('màn hình dọc -> không chạy, báo chọn độ phân giải nằm ngang', not a.ready_window()
                        and errors and '900 × 1600' in errors[-1], errors[-1][:60] if errors else ''))
        told = len(errors)
        AdbGame.read_size = lambda self: setattr(self, 'size', (1600, 1200))
        results.append(('màn hình 4:3 -> chạy được, không báo lỗi', a.ready_window() and len(errors) == told,
                        str(errors[told:])))
        AdbGame.read_size = lambda self: setattr(self, 'size', (1600, 900))

        state['found'] = False
        a.find_window()
        pump(a.root)
        results.append(('BlueStacks tắt ADB -> hiện trợ giúp và giữ ô chọn máy ở trạng thái khoá',
                        a.win_label.cget('text') == '● ' + i18n.t('emu_adb_off') and a.help_link.winfo_manager() == 'pack'
                        and a.enable_btn.winfo_manager() == 'pack' and a.fix_row.winfo_manager() == 'pack'
                        and a.device_box.winfo_manager() == 'pack' and a.device_box.instate(['disabled']),
                        a.win_label.cget('text')))
        results.append(('BlueStacks tắt ADB -> Bắt đầu báo bấm "Bật ADB giúp tôi"', not a.ready_window()
                        and errors[-1] == i18n.t('err_emu_adb_off'), errors[-1][:60]))

        asked, wrote, running = [], [], {'on': True}
        real_ask, real_enable, real_detect = app.messagebox.askokcancel, app.enable_bluestacks_adb, app.detect_emulators
        app.messagebox.askokcancel = lambda title, msg, **k: asked.append(msg) or True
        app.enable_bluestacks_adb = lambda: wrote.append(1)
        app.detect_emulators = lambda: [{'name': 'BlueStacks'}] if running['on'] else []
        try:
            a.enable_btn.invoke()
            pump(a.root, 1.3)
            waiting = a.win_label.cget('text')
            results.append(('bấm "Bật ADB giúp tôi" -> hỏi trước; BlueStacks còn mở -> chờ, chưa ghi',
                            asked == [i18n.t('msg_enable_adb')] and not wrote and waiting == '● ' + i18n.t('emu_wait_close')
                            and not a.fix_row.winfo_manager(), waiting))
            running['on'] = False
            state['problem'] = 'adb_no_emulator'
            pump(a.root, 1.3)
            log = a.log_box.get('1.0', 'end')
            results.append(('BlueStacks đóng -> ghi cài đặt một lần, báo mở lại BlueStacks, nhật ký có hướng dẫn',
                            wrote == [1] and a.win_label.cget('text') == '● ' + i18n.t('emu_adb_on')
                            and '.arkysuite.bak' in log, a.win_label.cget('text')))
            state['found'] = True
            a.find_window()
            results.append(('mở lại BlueStacks, Tìm lại -> kết nối, trạng thái như thường',
                            a.win_label.cget('text') == '● BlueStacks (1600 × 900)' and not a.adb_turned_on,
                            a.win_label.cget('text')))
            state['found'], state['problem'] = False, 'adb_off_bluestacks'
            a.find_window()
        finally:
            app.messagebox.askokcancel, app.enable_bluestacks_adb = real_ask, real_enable
            app.detect_emulators = real_detect

        a.source_var.set('steam')
        a.change_source()
        pump(a.root)
        results.append(('chuyển sang Steam -> tìm cửa sổ Steam, Nâng cao có Kích thước / Tự mở lại, ẩn Địa chỉ ADB',
                        a.window is a.steam_window and a.steam_adv.winfo_manager() == 'pack'
                        and not a.emu_adv.winfo_manager() and not a.fix_row.winfo_manager()
                        and a.win_label.cget('text') == '● ' + i18n.t('win_not_found'), a.win_label.cget('text')))
        results.append(('tên cửa sổ theo nguồn: Steam', a.root.title() == 'Secret Shop - Steam / STOVE', a.root.title()))
        state['found'] = True

        def slow_find(self, emulators=None):
            time.sleep(0.4)
            return fake_find(self, emulators)
        AdbGame.find = slow_find
        a.source_var.set('emulator')
        t0 = time.perf_counter()
        a.change_source()
        spent = time.perf_counter() - t0
        searching = (a.win_label.cget('text'), str(a.start_btn.cget('state')))
        a.show_window_status()
        redrawn = a.win_label.cget('text')
        pump(a.root, 0.9)
        results.append(('chuyển sang Giả lập -> báo đang tìm ngay (cả khi vẽ lại), khoá Bắt đầu, giao diện không đứng; tìm xong hiện máy',
                        spent < 0.1 and searching == ('● ' + i18n.t('emu_searching'), 'disabled') and redrawn == searching[0]
                        and a.window is a.emu_window
                        and a.win_label.cget('text') == '● BlueStacks (1600 × 900)' and str(a.start_btn.cget('state')) == 'normal',
                        f'{spent:.3f}s {searching} {a.win_label.cget("text")}'))
        a.source_var.set('steam')
        a.change_source()
        a.source_var.set('emulator')
        a.change_source()
        a.source_var.set('steam')
        a.change_source()
        unlocked = (str(a.scan_btn.cget('state')), str(a.start_btn.cget('state')))
        pump(a.root, 0.9)
        results.append(('đổi ý về Steam khi đang tìm giả lập -> bỏ kết quả cũ, vẫn ở Steam, mở lại Quét thử / Bắt đầu',
                        a.window is a.steam_window and a.win_label.cget('text') == '● ' + i18n.t('win_not_found')
                        and unlocked == ('normal', 'normal') and str(a.start_btn.cget('state')) == 'normal',
                        f"{a.win_label.cget('text')} {unlocked}"))
        AdbGame.find = fake_find
        a.lock_settings(True)
        segs = [w for w, _ in a._settings_widgets if w.winfo_class() == 'TRadiobutton']
        results.append(('đang chạy -> nút chuyển bị khoá', len(segs) == 2
                        and all(s.instate(['disabled']) for s in segs), ''))
        a.lock_settings(False)
        a.adb_var.set('127.0.0.1:5617')
        a.apply_adb_address()
        a.save_settings()
        saved = a.load_settings()
        results.append(('lưu cài đặt: nguồn + địa chỉ ADB', saved.get('source') == 'steam'
                        and saved.get('adb_serial') == '127.0.0.1:5617' and a.emu_window.wanted == '127.0.0.1:5617',
                        str({k: saved.get(k) for k in ('source', 'adb_serial')})))
        a.root.destroy()

        ui_data({'language': 'vi'})
        AdbGame.find = fake_find
        app.detect_emulators = lambda: [{'name': 'MuMu'}]
        b = app.App()
        pump(b.root)
        first = b.source_var.get()
        b.root.destroy()
        results.append(('lần đầu: không thấy Steam, có giả lập -> chọn Giả lập', first == 'emulator', first))
    finally:
        app.messagebox.showerror, app.GameWindow.find = real_error, real_steam
        for k, v in real.items():
            setattr(AdbGame, k, v)
    results += scan_restore()
    results += scan_minimized_midway()
    results += scan_window_problems()
    results += minimized_after_capture()
    results += adb_layer()
    return report(results)


def scan_restore():
    import shop

    class Win:
        def __init__(self, emulator=True):
            self.iconic, self.events = True, []
            if emulator:
                self.prepare = dict

        def alive(self):
            return True

        def offscreen(self):
            return False

        def minimized(self):
            return self.iconic

        def restore_no_focus(self):
            self.events.append('restore')
            self.iconic = False

        def capture(self):
            self.events.append('capture-iconic' if self.iconic else 'capture')
            return None

    out, logs = [], []
    w = Win()
    got = shop.scan_once(w, auto_restore=True, log=lambda m, level='info': logs.append((m, level)))
    out.append(('Quét thử, MEmu thu nhỏ + Tự mở lại -> mở lại (không lấy focus) rồi mới chụp, nhật ký báo đã mở lại',
                w.events == ['restore', 'capture'] and logs == [(i18n.t('log_restored'), 'warn')]
                and got == i18n.t('scan_no_capture'), f'{w.events} {logs}'))
    w = Win()
    got = shop.scan_once(w, auto_restore=False)
    out.append(('Quét thử, MEmu thu nhỏ, tắt Tự mở lại -> không mở, báo không chụp được (cửa sổ bị thu nhỏ?)',
                w.events == ['capture-iconic'] and got == i18n.t('scan_no_capture'), str(w.events)))
    w = Win(emulator=False)
    shop.scan_once(w, auto_restore=True)
    out.append(('Quét thử, cửa sổ Steam -> scan_once không tự mở lại (ensure_game_size của app lo)',
                w.events == ['capture-iconic'], str(w.events)))
    return out


def scan_minimized_midway():
    import shop
    temp_logs()

    class Win(FakeWindow):
        def __init__(self):
            super().__init__('epic_seven_1.0.1057/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1057/shop_bottom_960x540.png', start='top')
            self.iconic, self.shots, self.restores = False, 0, 0
            self.prepare = dict

        def minimized(self):
            return self.iconic

        def restore_no_focus(self):
            self.restores += 1
            self.iconic = False

        def capture(self):
            if not self.iconic:
                self.shots += 1
                self.iconic = self.shots == 2
            return None if self.iconic else super().capture()

    out = []
    for on in (True, False):
        w, logs = Win(), []
        t0 = time.time()
        got = shop.scan_once(w, auto_restore=on, log=lambda m, level='info': logs.append((m, level)))
        secs = time.time() - t0
        notes = [m for m, level in logs if m.endswith(i18n.t('log_restored')) and level == 'warn']
        if on:
            out.append(('Quét thử, MEmu thu nhỏ giữa chừng + bật Tự mở lại -> bot của lần quét mở lại, nhật ký ghi một '
                        'dòng, quét tiếp hết hai nửa', w.restores == 1 and len(notes) == 1
                        and i18n.t('scan_bottom_half') in got, f'{w.restores} lần mở, {logs}, {got[:80]!r}'))
        else:
            out.append(('Quét thử, MEmu thu nhỏ giữa chừng + tắt Tự mở lại -> không mở, không chờ (không có nút Dừng), '
                        'báo cửa sổ đang bị thu nhỏ - mở lại rồi quét lại', w.restores == 0 and not notes and secs < 5
                        and got.splitlines()[-1] == i18n.t('scan_minimized'),
                        f'{w.restores} lần mở, {secs:.1f}s, {got[:80]!r}'))
    return out


def scan_window_problems():
    import shop
    temp_logs()

    class Win(FakeWindow):
        """`problem` ('minimized' / 'offscreen' / 'small') starts at `when` and stays: 'read' = after the first frame,
        'top' / 'bottom' = first / second scroll."""

        def __init__(self, problem, when):
            super().__init__('epic_seven_1.0.1057/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1057/shop_bottom_960x540.png', start='top')
            self.problem, self.when, self.shots, self.wheels, self.bad = problem, when, 0, 0, False

        def wheel(self, x, y, notches):
            super().wheel(x, y, notches)
            self.wheels += 1
            self.bad = self.bad or self.wheels == {'top': 1, 'bottom': 2}.get(self.when)

        def minimized(self):
            return self.bad and self.problem == 'minimized'

        def offscreen(self):
            return self.bad and self.problem == 'offscreen'

        def content_width(self):
            return 600 if self.bad and self.problem == 'small' else super().content_width()

        def capture(self):
            self.shots += 1
            self.bad = self.bad or (self.when == 'read' and self.shots == 2)
            return None if self.bad and self.problem != 'small' else super().capture()

    texts = {'minimized': i18n.t('scan_minimized'), 'offscreen': i18n.t('scan_offscreen'),
             'small': i18n.t('scan_small', min=shop.MIN_CONTENT_W, min_h=shop.MIN_CONTENT_H)}
    names = {'minimized': 'bị thu nhỏ', 'offscreen': 'tràn màn hình', 'small': 'quá nhỏ'}
    top, bottom = i18n.t('scan_top_half'), i18n.t('scan_bottom_half')
    marked = i18n.t('scan_marked', path=os.path.join(shop.LOGS, 'scan_top.png'))
    out = []
    for problem, text in texts.items():
        got = shop.scan_once(Win(problem, 'read'), auto_restore=False)
        out.append((f'Quét thử, cửa sổ game {names[problem]} lúc đọc vàng / Skystone -> chữ của quét thử (nói cách sửa '
                    'rồi quét lại)', got.splitlines()[-1] == text, repr(got[-90:])))
        lines = shop.scan_once(Win(problem, 'top'), auto_restore=False).splitlines()
        out.append((f'Quét thử, cửa sổ game {names[problem]} lúc cuộn nửa trên -> dòng của cả hai nửa cùng chữ của '
                    'quét thử; không nửa nào lưu ảnh -> không có dòng "Ảnh đánh dấu"',
                    f'{top}: {text}' in lines and f'{bottom}: {text}' in lines and marked not in lines,
                    repr(lines[-3:])))
    lines = shop.scan_once(Win('minimized', 'bottom'), auto_restore=False).splitlines()
    out.append(('Quét thử, cửa sổ game bị thu nhỏ lúc cuộn nửa dưới -> nửa trên vẫn quét xong, đã lưu ảnh nên vẫn có '
                'dòng "Ảnh đánh dấu"', f'{bottom}: {texts["minimized"]}' in lines and lines[-1] == marked
                and any(line.startswith(f'{top}: ') and line != f'{top}: {texts["minimized"]}' for line in lines),
                repr(lines[-3:])))
    return out


def minimized_after_capture():
    import shop
    temp_logs()

    class Win(FakeWindow):
        def __init__(self, at, user=False):
            super().__init__('epic_seven_1.0.1057/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1057/shop_bottom_960x540.png', start='top')
            self.at, self.user, self.shots, self.iconic, self.restores = at, user, 0, False, 0

        def minimized(self):
            return self.iconic

        def restore_no_focus(self):
            self.restores += 1
            self.iconic = False

        def content_width(self):
            return 0 if self.iconic else super().content_width()

        def capture(self):
            if self.iconic:
                self.iconic = not self.user
                return None
            self.shots += 1
            img = super().capture()
            self.iconic = self.shots == self.at
            return img

    small = i18n.t('wait_small', min=shop.MIN_CONTENT_W, min_h=shop.MIN_CONTENT_H)
    out = []
    got = shop.scan_once(Win(1), auto_restore=False)
    out.append(('Quét thử, game Steam bị thu nhỏ ngay sau khung hình đầu (bề rộng đọc ra 0) -> báo bị thu nhỏ, không '
                'báo quá nhỏ', got == i18n.t('scan_minimized'), repr(got)))
    got = shop.scan_once(Win(2), auto_restore=False)
    out.append(('Quét thử, game Steam bị thu nhỏ ngay sau khi chụp lúc đọc vàng / Skystone (bề rộng đọc ra 0) -> báo '
                'bị thu nhỏ, không báo quá nhỏ', got.splitlines()[-1] == i18n.t('scan_minimized'),
                repr(got[-90:])))
    for restore in (True, False):
        w, logs, seen = Win(1, user=not restore), [], []
        bot = shop.ShopBot(w, shop.Limits(), {'friendship': True}, auto_restore=restore,
                            log=lambda m, level='info': logs.append(m), on_stats=lambda s: seen.append(s.status))
        img = bot.grab()
        wrong = [m for m in logs if m.endswith(small)]
        if restore:
            out.append(('Bắt đầu, bật Tự mở lại, game Steam bị thu nhỏ ngay sau khi chụp -> tự mở lại (nhật ký ghi '
                        'một dòng), không báo quá nhỏ', img is not None and w.restores == 1 and not wrong
                        and len(logs) == 1 and logs[0].endswith(i18n.t('log_restored')),
                        f'{w.restores} lần mở, {logs}'))
        else:
            out.append(('Bắt đầu, tắt Tự mở lại, game Steam bị thu nhỏ ngay sau khi chụp -> "Đang chờ: game bị thu '
                        'nhỏ", mở lại -> chạy tiếp; không báo quá nhỏ', img is not None and not wrong
                        and seen == ['wait_minimized', None], f'{seen} {logs}'))
    return out


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
