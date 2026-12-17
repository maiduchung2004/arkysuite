"""Bot nhanh hơn trên giả lập (07/12). Giả lập không có cửa sổ để thu nhỏ / kéo ra ngoài màn hình, và một lần chụp
(screencap ~0,2 giây) đã là quãng chờ, nên: chưa phải chờ chuột thật thì bấm luôn, không chụp trước; giữa hai lần chụp
chỉ nghỉ phần còn thiếu (nap); không nghỉ SCROLL_SETTLE sau khi vuốt; không vuốt xác nhận khi đã chắc danh sách nằm ở
tận cùng (sau refresh, sau lần vuốt của chính bot). Nhật ký ghi cách chụp / bấm đã chọn và lúc một cách hỏng giữa chừng.
Game giả bằng ảnh trong calib/: không đụng tới giả lập hay adb thật."""
import os
import sys
import time
from unittest.mock import Mock

from _common import CALIB, FakeWindow, e7bot, load_frame, report, temp_logs     # _common trước tiên: chặn adb server thật
from build_assets import GAME_COMMON_CALIB

CAPTURE = 0.2           # một lần screencap qua ADB
LOADING = os.path.join(GAME_COMMON_CALIB, 'connection_loading_960x540.png')  # shop bị phủ tối (vòng xoay chờ server)
PICKED = {'capture': 'ldopengl', 'capture_ms': 9, 'screencap_ms': 214, 'touch': 'MaaTouch'}


class CountingWindow(FakeWindow):
    """Cửa sổ Steam giả (không có via_adb): ảnh calib/, đếm số lần chụp, mỗi lần chụp mất `delay` giây."""

    def __init__(self, top='epic_seven_1.0.1053/shop_top_fp_960x540.png', bottom='epic_seven_1.0.1053/shop_bottom_960x540.png', start='top', delay=0.017):
        super().__init__(top, bottom, start)
        self.delay, self.captures = delay, 0

    def capture(self):
        self.captures += 1
        time.sleep(self.delay)
        return self.frames[self.pos].copy()


class FakeAdbWindow(CountingWindow):
    """Game trong giả lập giả: via_adb = True như AdbGame, mỗi lần chụp mất CAPTURE giây như screencap."""
    via_adb = True

    def __init__(self, top='epic_seven_1.0.1053/shop_top_fp_960x540.png', bottom='epic_seven_1.0.1053/shop_bottom_960x540.png', start='top', delay=CAPTURE):
        super().__init__(top, bottom, start, delay)


def make_bot(win, logs=None):
    temp_logs()
    sink = [] if logs is None else logs
    return e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda m, level='info': sink.append((m, level)))


def popup_settle_frames():
    popup = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/popup_refresh_960x540.png'))
    moving = popup // 2
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.limits = e7bot.Limits()
    bot.nap = lambda interval: None
    used = []
    for seed in (None, popup, moving):
        bot.grab = Mock(side_effect=[popup] * 4)
        bot.wait_settled(e7bot.REFRESH_CONFIRM, first_frame=seed)
        used.append(bot.grab.call_count)
    return used == [4, 3, 4], f'không có ảnh / ảnh ổn định / ảnh còn chuyển động: {used}'


def check(name, fn):
    """(tên, đạt?, chi tiết) của một kiểm tra; lỗi bất ngờ (vd. code cũ chưa có nap) -> không đạt, các kiểm tra sau vẫn
    chạy."""
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, repr(e)
    return name, ok, detail


def ready_grabs():
    """ready() ngay trước một lần bấm: giả lập chỉ chụp (và kiểm tra lại màn hình) khi đã phải chờ chuột thật."""
    adb, steam = FakeAdbWindow(), CountingWindow()
    for win in (adb, steam):
        make_bot(win).ready(lambda im: True)
    # chuột thật di chuyển trên giả lập 0,4 giây rồi đứng yên; trong lúc chờ, màn hình đã đổi -> dừng, không bấm
    moved = FakeAdbWindow()
    t0 = time.time()
    moved.cursor_on_game = lambda: (500 + int(min(time.time() - t0, 0.4) * 1000) // 50, 400)
    bot = make_bot(moved)
    bot.watch_pointer()
    time.sleep(0.1)
    seen = []
    try:
        bot.ready(lambda im: seen.append(im) or False)
        stopped = False
    except e7bot.BotError:
        stopped = True
    ok = adb.captures == 0 and steam.captures == 1 and moved.captures == 1 and len(seen) == 1 and stopped
    return ok, (f'không chờ chuột: giả lập chụp {adb.captures} lần, Steam {steam.captures}; đã chờ chuột: chụp '
                f'{moved.captures} lần, kiểm tra {len(seen)} lần, {"dừng" if stopped else "không dừng"}')


def nap_secs(win, interval):
    """Thời gian bot.nap(interval) ngay sau một lần chụp."""
    bot = make_bot(win)
    bot.grab()
    t0 = time.perf_counter()
    bot.nap(interval)
    return time.perf_counter() - t0


def naps():
    """nap(): giả lập trừ thời gian lần chụp vừa rồi (0,2 giây); cửa sổ Steam chụp lâu như vậy vẫn nghỉ đủ."""
    adb = [nap_secs(FakeAdbWindow(), s) for s in (0.05, 0.3)]
    steam = [nap_secs(CountingWindow(delay=CAPTURE), s) for s in (0.05, 0.3)]
    ok = adb[0] < 0.02 and 0.05 < adb[1] < 0.2 and steam[0] > 0.04 and steam[1] > 0.25
    return ok, 'giả lập nap(0.05) / nap(0.3): {:.2f} / {:.2f}s, Steam: {:.2f} / {:.2f}s'.format(*adb, *steam)


class SleepSpy:
    """Đặt vào chỗ module time của e7bot: ghi lại mọi lần bot gọi time.sleep (các hàm khác của time giữ nguyên)."""

    def __init__(self):
        self.calls = []

    def sleep(self, secs):
        self.calls.append(round(secs, 3))
        time.sleep(secs)

    def __getattr__(self, name):
        return getattr(time, name)


def loops_no_sleep():
    """Giả lập, mỗi lần chụp 0,1 giây (lâu hơn quãng nghỉ 0,04-0,05 giây của các vòng chờ): ở mọi vòng chờ giữa hai lần
    chụp, bot không nghỉ thêm."""
    win = FakeAdbWindow(delay=0.1)
    for name in ('epic_seven_1.0.1053/shop_bottom_960x540.png', 'epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png', 'epic_seven_1.0.1053/popup_buy_friendship_960x540.png', LOADING):
        win.frames[name] = load_frame(os.path.join(CALIB, name))
    bot = make_bot(win)
    bot.click_until = lambda point, cond, **k: win.frames['epic_seven_1.0.1053/popup_buy_friendship_960x540.png']     # popup mua của món khác (Friendship)
    bot.close_popup = lambda *a, **k: (True, None)                             # huỷ popup sai món, không bấm gì
    before = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png'))

    def wrong_item():
        try:
            bot.buy('mystic', 231, 0.98)
        except e7bot.BotError:      # không phải Mystic Medals: xem lại POPUP_RECHECK giây rồi báo "sai món"
            pass
    steps = [
        ('wait_for', 'top', lambda: bot.wait_for(lambda im: False, timeout=0.15)),
        ('wait_stable', 'top', bot.wait_stable),
        ('wait_settled', 'top', lambda: bot.wait_settled(e7bot.REFRESH_CONFIRM)),
        ('wait_result', 'top', lambda: bot.wait_result(1, None, lambda im: True, timeout=2.0)),
        ('wait_cover', LOADING, lambda: bot.wait_cover(lambda im: False)),
        ('available_rows', 'epic_seven_1.0.1053/shop_bottom_960x540.png',
         lambda: bot.available_rows(win.frames['epic_seven_1.0.1053/shop_bottom_960x540.png'], 'friendship')),
        ('wait_restored', 'epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png',
         lambda: bot.wait_restored(before, win.frames['epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png'], 300, timeout=0.3)),
        ('buy', 'epic_seven_1.0.1053/popup_buy_friendship_960x540.png', wrong_item),
    ]
    spy, slept = SleepSpy(), {}
    real = e7bot.time, e7bot.CONNECTION_WAIT, e7bot.POPUP_RECHECK
    e7bot.time, e7bot.CONNECTION_WAIT, e7bot.POPUP_RECHECK = spy, 0.35, 0.3
    try:
        for name, frame, step in steps:
            win.pos = frame
            n = len(spy.calls)
            step()
            slept[name] = spy.calls[n:]
    finally:
        e7bot.time, e7bot.CONNECTION_WAIT, e7bot.POPUP_RECHECK = real
    extra = {k: v for k, v in slept.items() if v}
    return not extra, (f'nghỉ thêm: {extra}' if extra else f'{len(steps)} vòng chờ, {win.captures} lần chụp')


def prepared(result):
    """prepare() giả của AdbGame: trả về bản sao `result`, hoặc ném `result` nếu là lỗi."""
    def prepare():
        if isinstance(result, Exception):
            raise result
        return dict(result)
    return prepare


def run_until_shop(win):
    """_run tới bước tìm màn hình shop rồi dừng ở đó (như bấm Dừng). Trả về (nhật ký [(dòng, loại)], đã tới bước
    đó?)."""
    logs, reached = [], []
    bot = make_bot(win, logs)

    def ensure_shop(timeout=10.0):
        reached.append(True)
        raise e7bot.StopRequested()
    bot.ensure_shop = ensure_shop
    bot._run()
    return logs, bool(reached)


def methods_log():
    """Bắt đầu chạy trên giả lập: một dòng nhật ký nói cách chụp / bấm prepare() đã chọn. prepare() lỗi: không ghi, vẫn
    chạy; cửa sổ Steam (không có prepare): không ghi gì, không gắn on_fallback."""
    head = e7bot.t('log_emu_methods', capture='|', ms='', touch='').split('|')[0]      # phần chữ trước {capture}
    found = {}
    for name, result in (('picked', PICKED), ('empty', {}), ('error', RuntimeError('emu_capture failed'))):
        win = FakeAdbWindow()
        win.prepare, win.on_fallback = prepared(result), None
        logs, reached = run_until_shop(win)
        found[name] = ([m for m, _ in logs if head in m], reached)
    steam = CountingWindow()
    logs, steam_reached = run_until_shop(steam)
    want = {'picked': [e7bot.t('log_emu_methods', capture='ldopengl', ms=9, touch='MaaTouch')],
            'empty': [e7bot.t('log_emu_methods', capture='screencap', ms='?', touch='input')],
            'error': []}
    ok = (all(reached and len(lines) == len(want[k]) and all(m.endswith(w) for m, w in zip(lines, want[k]))
              for k, (lines, reached) in found.items())
          and steam_reached and not any(head in m for m, _ in logs) and not hasattr(steam, 'on_fallback'))
    return ok, '; '.join(f'{k}: {lines}' for k, (lines, _) in found.items())


def restore_before_prepare():
    """Giả lập chụp qua cửa sổ (MEmu) mà cửa sổ đang thu nhỏ lúc bấm Bắt đầu: bot mở lại cửa sổ (auto_restore, ghi nhật ký
    như bản Steam) rồi mới chọn cách chụp (prepare); tắt auto_restore thì không mở, prepare vẫn chạy (bot chờ người dùng ở
    lần chụp đầu)."""
    out = {}
    for auto in (True, False):
        win = FakeAdbWindow()
        state = {'min': True, 'restored': 0, 'prepared_min': None}
        win.minimized = lambda: state['min']
        win.restore_no_focus = lambda: state.update(min=False, restored=state['restored'] + 1)

        def prepare():
            state['prepared_min'] = state['min']
            return dict(PICKED)
        win.prepare, win.on_fallback = prepare, None
        sink = []
        temp_logs()
        bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, auto_restore=auto,
                            log=lambda m, level='info': sink.append((m, level)))
        bot.ensure_shop = lambda timeout=10.0: (_ for _ in ()).throw(e7bot.StopRequested())
        bot._run()
        warned = [m for m, level in sink if level == 'warn' and m.endswith(e7bot.t('log_restored'))]
        out[auto] = (state['restored'], state['prepared_min'], len(warned))
    return out == {True: (1, False, 1), False: (0, True, 0)}, str(out)


def fallback_log():
    """Cách chụp / bấm nhanh hỏng giữa chừng (AdbGame gọi on_fallback): một dòng cảnh báo trong nhật ký."""
    win = FakeAdbWindow()
    win.prepare, win.on_fallback = prepared(PICKED), None
    logs, _ = run_until_shop(win)
    n = len(logs)
    win.on_fallback('ldopengl', 'screencap')        # như AdbGame._fast_failed
    win.on_fallback('MaaTouch', 'input')            # như AdbGame._drop_touch
    want = [e7bot.t('log_emu_fallback', old='ldopengl', new='screencap'),
            e7bot.t('log_emu_fallback', old='MaaTouch', new='input')]
    new = logs[n:]
    ok = len(new) == 2 and all(m.endswith(w) and level == 'warn' for (m, level), w in zip(new, want))
    return ok, ' | '.join(m for m, _ in new)


def scroll_settle():
    """Cuộn danh sách: cửa sổ Steam nghỉ SCROLL_SETTLE sau lần cuộn; giả lập thì không (lệnh vuốt trả về khi đã nhấc
    ngón tay)."""
    slept = {}
    for name, win in (('adb', FakeAdbWindow()), ('steam', CountingWindow())):
        bot = make_bot(win)
        bot.sleep = slept.setdefault(name, []).append
        bot.scroll_list(True)
    return slept['adb'] == [] and slept['steam'] == [e7bot.SCROLL_SETTLE], f'bot.sleep: {slept}'


def recording(win):
    """Ghi lại mọi lần cuộn / kéo của bot vào win.events; game giả vẫn cuộn như cũ (kéo cũng đưa danh sách tới tận
    cùng). Vị trí 'false_top': danh sách lệch đúng một dòng (dòng 2 ở chỗ dòng 1), ảnh y như đầu danh sách; vuốt lên thì
    tới đầu thật."""
    win.events, win.cursor = [], None
    win.frames['false_top'] = win.frames['top']
    win.cursor_on_game = lambda: win.cursor
    wheel = win.wheel

    def rec_wheel(x, y, notches):
        win.events.append(('wheel', x, y, notches))
        wheel(x, y, notches)

    def rec_drag(x, y0, y1):
        win.events.append(('drag', x, y0, y1))
        win.pos = 'top' if y1 > y0 else 'bottom'
    win.wheel, win.drag = rec_wheel, rec_drag
    return win


def run_cycles(win, mouse=(), scan=None):
    """_run trên game giả `win` (đã qua recording) tới lần refresh thứ hai thì dừng (như bấm Dừng). Không bấm gì vào
    game: popup và kết quả refresh là giả, refresh xong game đưa danh sách mới về đầu; `mouse`: các vị trí chuột thật
    trên game (None: ngoài game) trong lúc chờ kết quả refresh. on_arrive không quét / mua thật, chỉ ghi lại vị trí thật
    của danh sách; `scan(win)` (nếu có) gọi ở mỗi lần quét, trả về True nếu đã cuộn danh sách đi (như người dùng cuộn
    trong lúc bot mua): on_arrive trả về ảnh mới nhất. Trả về (các vòng quét [[sự kiện]], bot); sự kiện: ('wheel', x, y,
    nấc) / ('drag', x, y0, y1) / ('sleep', giây) / ('arrive', vị trí)."""
    bot = make_bot(win)
    events, cuts = win.events, []
    bot.sleep = lambda secs: events.append(('sleep', secs))

    def scan_and_buy(img):
        events.append(('arrive', win.pos))
        if scan is not None and scan(win):
            img = win.capture()
        return img, None
    bot.scan_and_buy = Mock(side_effect=scan_and_buy)
    bot.baseline = Mock(wraps=bot.baseline)

    def click_until(point, cond, **k):
        if point != e7bot.REFRESH_BTN:                  # không mua gì: on_arrive giả không bấm Buy
            events.append(('click', point))
            raise e7bot.StopRequested()
        cuts.append(len(events))
        if len(cuts) == 2:                              # lần refresh thứ hai: dừng như bấm Dừng
            raise e7bot.StopRequested()
        return win.capture()                            # popup refresh giả (wait_settled / close_popup cũng giả)
    bot.click_until = click_until
    bot.wait_settled = lambda point, **k: None
    bot.close_popup = lambda point, is_popup, **k: (True, None)

    def wait_result(which, expected, settled_ok, **k):
        win.pos = 'top'                                 # danh sách mới, game đưa về đầu
        for where in mouse:
            win.cursor = where
            bot.grab()
        return 'ok', bot.grab(), expected
    bot.wait_result = wait_result
    bot._run()
    return [events[a:b] for a, b in zip([0] + cuts, cuts)], bot


def moves(events):
    """Gọn lại: ('swipe', phía danh sách chạy tới) / ('arrive', vị trí thật) / ('click', điểm)."""
    out = []
    for e in events:
        if e[0] == 'wheel':
            out.append(('swipe', 'top' if e[3] > 0 else 'bottom'))
        elif e[0] == 'drag':
            out.append(('swipe', 'top' if e[3] > e[2] else 'bottom'))
        elif e[0] in ('arrive', 'click'):
            out.append(e)
    return out


FULL_CYCLE = [('swipe', 'top'), ('arrive', 'top'), ('swipe', 'bottom'), ('arrive', 'bottom')]


def refresh_baseline_frame():
    win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', delay=0.005))
    _, bot = run_cycles(win)
    last_scan = bot.scan_and_buy.call_args.args[0]
    which, img = bot.baseline.call_args.args
    return not bot.failed and which == 1 and img is last_scan, f'dùng lại ảnh nửa dưới: {img is last_scan}'


def adb_cycle(which, want=FULL_CYCLE, start='top', mouse=(), scan=None, hwnd=None):
    """Giả lập: vòng quét thứ `which` (0: lúc bắt đầu chạy, 1: ngay sau refresh) đúng `want`? `hwnd`: cửa sổ giả lập
    (0: chưa tìm ra, bot không thấy chuột thật; None: không đặt)."""
    win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', start, delay=0.005))
    if hwnd is not None:
        win.hwnd = hwnd
    cycles, bot = run_cycles(win, mouse, scan)
    got = [moves(c) for c in cycles]
    return len(got) == 2 and got[which] == want and not bot.failed, f'các vòng quét: {got}'


def after_refresh():
    """Giả lập, ngay sau refresh (game đưa danh sách mới về đầu): quét nửa trên luôn, cả vòng chỉ vuốt một lần
    (xuống)."""
    return adb_cycle(1, [('arrive', 'top'), ('swipe', 'bottom'), ('arrive', 'bottom')])


def run_start():
    """Giả lập, lúc bắt đầu chạy (chưa biết danh sách nằm ở đâu, dù trông như đang ở đầu): vuốt lên rồi mới quét nửa
    trên, vuốt xuống rồi quét nửa dưới, không vuốt xác nhận."""
    return adb_cycle(0)


def false_top():
    """Giả lập, lúc bắt đầu chạy danh sách lệch đúng một dòng (list_position báo 'top'): không tin, vẫn vuốt lên rồi mới
    quét (không bỏ sót dòng 1)."""
    return adb_cycle(0, start='false_top')


def mouse_after_refresh():
    """Giả lập: trong lúc chờ kết quả refresh, chuột thật lướt qua game (người dùng có thể đã cuộn): vuốt lên lại."""
    return adb_cycle(1, mouse=[(500, 400), (530, 420), None])


def unwatched_after_refresh():
    """Giả lập chưa tìm ra cửa sổ (hwnd 0): bot không thấy chuột thật nên không biết người dùng có cuộn lúc chờ kết quả
    refresh không -> vẫn vuốt lên rồi mới quét. Đã có cửa sổ thì như after_refresh (không vuốt lên)."""
    blind, blind_detail = adb_cycle(1, hwnd=0)
    seen, seen_detail = adb_cycle(1, [('arrive', 'top'), ('swipe', 'bottom'), ('arrive', 'bottom')], hwnd=0x1234)
    return blind and seen, f'hwnd 0: {blind_detail} | hwnd 0x1234: {seen_detail}'


def moved_while_buying():
    """Giả lập, ngay sau refresh: trong lúc bot mua ở nửa trên, danh sách bị cuộn xuống (người dùng cuộn) -> vuốt lên
    lại rồi quét lại nửa trên (không bỏ sót dòng), xong mới xuống nửa dưới."""
    tops = []

    def scroll_away(win):
        if win.pos != 'top':
            return False
        tops.append(True)
        if len(tops) != 2:              # lần quét nửa trên thứ hai = lần đầu ngay sau refresh
            return False
        win.pos = 'bottom'
        return True
    return adb_cycle(1, [('arrive', 'top'), ('swipe', 'top'), ('arrive', 'top'), ('swipe', 'bottom'),
                         ('arrive', 'bottom')], scan=scroll_away)


def mouse_while_swiping():
    """Giả lập: chuột thật chốc chốc lại di chuyển trên game (lần chụp nào cũng thấy chuột ở chỗ khác, nhưng lúc bot
    vuốt thì chuột vừa đứng yên đủ lâu) -> tin lần vuốt của chính bot, quét luôn; không vuốt mãi tới khi báo lỗi không
    cuộn được. Cả hai phía."""
    out = []
    for to_top, start in ((True, 'bottom'), (False, 'top')):
        win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', start, delay=0.005))
        spots = iter(range(1 << 30))
        win.cursor_on_game = lambda spots=spots: (500 + next(spots), 400)
        bot = make_bot(win)
        bot.wait_pointer = lambda: False        # lúc bot vuốt: chuột đã đứng yên POINTER_STILL giây
        arrived = []
        try:
            bot.scroll_list(to_top, on_arrive=lambda im, win=win: arrived.append(win.pos) or im)
            err = None
        except e7bot.BotError as e:
            err = str(e)
        want = 'top' if to_top else 'bottom'
        out.append((moves(win.events) == [('swipe', want)] and arrived == [want] and err is None,
                    f'{want}: {moves(win.events)}, quét ở {arrived}, lỗi: {err}'))
    return all(ok for ok, _ in out), ' | '.join(d for _, d in out)


def steam_cycles():
    """Cửa sổ Steam: vẫn cuộn xác nhận như trước, lúc bắt đầu chạy cũng như sau refresh (cùng các lệnh cuộn, cùng lúc
    nghỉ SCROLL_SETTLE)."""
    cycles, bot = run_cycles(recording(CountingWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')))
    x, y = e7bot.LIST_POINT
    s = ('sleep', e7bot.SCROLL_SETTLE)
    old = [('arrive', 'top'), ('wheel', x, y, 3), s, ('wheel', x, y, -6), s,
           ('arrive', 'bottom'), ('wheel', x, y, -3), s]
    frames = [call.args[1] for call in bot.baseline.call_args_list if len(call.args) == 2 and call.args[0] == 1]
    reused = len(frames) == 2 and all(img is not None and bot.vision.list_position(img) == 'bottom' for img in frames)
    return cycles == [old, old] and not bot.failed and reused, f'các vòng quét: {cycles}; dùng lại ảnh: {reused}'


def scan_once_swipes():
    """Quét thử trên giả lập (không refresh, chưa biết danh sách nằm ở đâu): vuốt lên một lần, xuống một lần, vẫn chụp
    đủ hai nửa."""
    logs = temp_logs()
    win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', delay=0.005))
    e7bot.scan_once(win)
    shots = [os.path.exists(os.path.join(logs, f'scan_{half}.png')) for half in ('top', 'bottom')]
    got = moves(win.events)
    return got == [('swipe', 'top'), ('swipe', 'bottom')] and all(shots), f'{got}, ảnh hai nửa: {shots}'


def main():
    return report([
        check('giả lập: chưa phải chờ chuột -> bấm luôn, không chụp (Steam vẫn chụp); đã chờ chuột -> chụp, kiểm tra '
              'lại màn hình', ready_grabs),
        check('nap(): giả lập trừ thời gian lần chụp vừa rồi, cửa sổ Steam nghỉ đủ', naps),
        check('dùng ảnh popup vừa hiện làm mốc, vẫn chờ đủ ba lần so khớp', popup_settle_frames),
        check('giả lập: các vòng chờ giữa hai lần chụp không nghỉ thêm khi lần chụp đã lâu hơn quãng nghỉ',
              loops_no_sleep),
        check('nhật ký ghi cách chụp / bấm đã chọn (prepare lỗi / cửa sổ Steam: không ghi, vẫn chạy)', methods_log),
        check('cách chụp / bấm nhanh hỏng giữa chừng -> dòng cảnh báo trong nhật ký', fallback_log),
        check('MEmu: cửa sổ thu nhỏ lúc bắt đầu -> mở lại (auto_restore) rồi mới chọn cách chụp; tắt auto_restore -> không '
              'mở', restore_before_prepare),
        check('cuộn danh sách: giả lập không nghỉ SCROLL_SETTLE, cửa sổ Steam vẫn nghỉ', scroll_settle),
        check('giả lập: dùng lại ảnh quét nửa dưới để bắt đầu đọc Skystone trước refresh', refresh_baseline_frame),
        check('giả lập, sau refresh: cả vòng quét chỉ vuốt một lần (xuống), không vuốt lên', after_refresh),
        check('giả lập, bắt đầu chạy: vuốt về mỗi phía một lần rồi mới quét, không vuốt xác nhận', run_start),
        check('giả lập, bắt đầu chạy mà danh sách lệch một dòng (trông như đầu): vẫn vuốt lên rồi mới quét', false_top),
        check('giả lập, chuột thật lướt qua game lúc chờ refresh: vuốt lên lại rồi mới quét', mouse_after_refresh),
        check('giả lập chưa tìm ra cửa sổ (không thấy chuột thật): sau refresh vẫn vuốt lên rồi mới quét',
              unwatched_after_refresh),
        check('giả lập: danh sách bị cuộn đi trong lúc mua -> vuốt lại về đích, quét lại', moved_while_buying),
        check('giả lập: chuột thật chốc chốc di chuyển -> tin lần vuốt của bot, không vuốt mãi rồi báo lỗi',
              mouse_while_swiping),
        check('cửa sổ Steam: cuộn xác nhận rồi dùng lại ảnh nửa dưới để đọc Skystone', steam_cycles),
        check('quét thử trên giả lập: vuốt lên một lần, xuống một lần, đủ ảnh hai nửa', scan_once_swipes),
    ])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
