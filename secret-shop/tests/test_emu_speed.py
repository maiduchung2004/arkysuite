import os
import sys
import time
from unittest.mock import Mock

from _common import CALIB, FakeWindow, shop, load_frame, report, temp_logs
from build_assets import GAME_COMMON_CALIB

CAPTURE = 0.2
LOADING = os.path.join(GAME_COMMON_CALIB, 'connection_loading_960x540.png')
PICKED = {'capture': 'ldopengl', 'capture_ms': 9, 'screencap_ms': 214, 'touch': 'MaaTouch'}


class CountingWindow(FakeWindow):
    def __init__(self, top='epic_seven_1.0.1053/shop_top_fp_960x540.png', bottom='epic_seven_1.0.1053/shop_bottom_960x540.png', start='top', delay=0.017):
        super().__init__(top, bottom, start)
        self.delay, self.captures = delay, 0

    def capture(self):
        self.captures += 1
        time.sleep(self.delay)
        return self.frames[self.pos].copy()


class FakeAdbWindow(CountingWindow):
    via_adb = True

    def __init__(self, top='epic_seven_1.0.1053/shop_top_fp_960x540.png', bottom='epic_seven_1.0.1053/shop_bottom_960x540.png', start='top', delay=CAPTURE):
        super().__init__(top, bottom, start, delay)


def make_bot(win, logs=None):
    temp_logs()
    sink = [] if logs is None else logs
    return shop.ShopBot(win, shop.Limits(), {'friendship': True}, log=lambda m, level='info': sink.append((m, level)))


def popup_settle_frames():
    popup = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/popup_refresh_960x540.png'))
    moving = popup // 2
    bot = shop.ShopBot.__new__(shop.ShopBot)
    bot.limits = shop.Limits()
    bot.nap = lambda interval: None
    used = []
    for seed in (None, popup, moving):
        bot.grab = Mock(side_effect=[popup] * 4)
        bot.wait_settled(shop.REFRESH_CONFIRM, first_frame=seed)
        used.append(bot.grab.call_count)
    return used == [4, 3, 4], f'không có ảnh / ảnh ổn định / ảnh còn chuyển động: {used}'


def check(name, fn):
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, repr(e)
    return name, ok, detail


def ready_grabs():
    adb, steam = FakeAdbWindow(), CountingWindow()
    for win in (adb, steam):
        make_bot(win).ready(lambda im: True)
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
    except shop.ShopWasAway:
        stopped = True
    ok = adb.captures == 0 and steam.captures == 1 and moved.captures == 1 and len(seen) == 1 and stopped
    return ok, (f'không chờ chuột: giả lập chụp {adb.captures} lần, Steam {steam.captures}; đã chờ chuột: chụp '
                f'{moved.captures} lần, kiểm tra {len(seen)} lần, {"không bấm" if stopped else "vẫn bấm"}')


def nap_secs(win, interval):
    bot = make_bot(win)
    bot.grab()
    t0 = time.perf_counter()
    bot.nap(interval)
    return time.perf_counter() - t0


def naps():
    adb = [nap_secs(FakeAdbWindow(), s) for s in (0.05, 0.3)]
    steam = [nap_secs(CountingWindow(delay=CAPTURE), s) for s in (0.05, 0.3)]
    ok = adb[0] < 0.02 and 0.05 < adb[1] < 0.2 and steam[0] > 0.04 and steam[1] > 0.25
    return ok, 'giả lập nap(0.05) / nap(0.3): {:.2f} / {:.2f}s, Steam: {:.2f} / {:.2f}s'.format(*adb, *steam)


class SleepSpy:
    def __init__(self):
        self.calls = []

    def sleep(self, secs):
        self.calls.append(round(secs, 3))
        time.sleep(secs)

    def __getattr__(self, name):
        return getattr(time, name)


def loops_no_sleep():
    win = FakeAdbWindow(delay=0.1)
    for name in ('epic_seven_1.0.1053/shop_bottom_960x540.png', 'epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png', 'epic_seven_1.0.1053/popup_buy_friendship_960x540.png', LOADING):
        win.frames[name] = load_frame(os.path.join(CALIB, name))
    bot = make_bot(win)
    bot.click_until = lambda point, cond, **k: win.frames['epic_seven_1.0.1053/popup_buy_friendship_960x540.png']
    bot.close_popup = lambda *a, **k: (True, None)
    before = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png'))

    def wrong_item():
        try:
            bot.buy('mystic', 231, 0.98, 'top')
        except shop.BotError:
            pass

    def covered(wait):
        try:
            wait()
        except shop.BotError:
            pass
    bot.click = lambda *a, **k: True
    steps = [
        ('wait_for', 'top', lambda: bot.wait_for(lambda im: False, timeout=0.15)),
        ('wait_stable', 'top', bot.wait_stable),
        ('wait_settled', 'top', lambda: bot.wait_settled(shop.REFRESH_CONFIRM)),
        ('wait_result', 'top', lambda: bot.wait_result(1, None, lambda im: True, timeout=2.0)),
        ('wait_back', LOADING, lambda: covered(lambda: bot.need_shop(win.frames[LOADING]))),
        ('tap_until', LOADING, lambda: bot.tap_until(shop.REFRESH_BTN, lambda im: False, bot.vision.is_shop, None, None, 'open')),
        ('available_rows', 'epic_seven_1.0.1053/shop_bottom_960x540.png',
         lambda: bot.available_rows(win.frames['epic_seven_1.0.1053/shop_bottom_960x540.png'], 'friendship')),
        ('wait_restored', 'epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png',
         lambda: bot.wait_restored(before, win.frames['epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png'], 300, timeout=0.3)),
        ('buy', 'epic_seven_1.0.1053/popup_buy_friendship_960x540.png', wrong_item),
    ]
    spy, slept = SleepSpy(), {}
    real = shop.time, shop.COVERED_WAIT, shop.POPUP_RECHECK
    shop.time, shop.COVERED_WAIT, shop.POPUP_RECHECK = spy, 0.35, 0.3
    try:
        for name, frame, step in steps:
            win.pos = frame
            n = len(spy.calls)
            step()
            slept[name] = spy.calls[n:]
    finally:
        shop.time, shop.COVERED_WAIT, shop.POPUP_RECHECK = real
    extra = {k: v for k, v in slept.items() if v}
    return not extra, (f'nghỉ thêm: {extra}' if extra else f'{len(steps)} vòng chờ, {win.captures} lần chụp')


def prepared(result):
    def prepare():
        if isinstance(result, Exception):
            raise result
        return dict(result)
    return prepare


def run_until_shop(win):
    """Returns (log [(line, kind)], whether it reached the shop-screen step)."""
    logs, reached = [], []
    bot = make_bot(win, logs)

    def ensure_shop(timeout=10.0):
        reached.append(True)
        raise shop.StopRequested()
    bot.ensure_shop = ensure_shop
    bot._run()
    return logs, bool(reached)


def methods_log():
    head = shop.t('log_emu_methods', capture='|', ms='', touch='').split('|')[0]
    found = {}
    for name, result in (('picked', PICKED), ('empty', {}), ('error', RuntimeError('emu_capture failed'))):
        win = FakeAdbWindow()
        win.prepare, win.on_fallback = prepared(result), None
        logs, reached = run_until_shop(win)
        found[name] = ([m for m, _ in logs if head in m], reached)
    steam = CountingWindow()
    logs, steam_reached = run_until_shop(steam)
    want = {'picked': [shop.t('log_emu_methods', capture='ldopengl', ms=9, touch='MaaTouch')],
            'empty': [shop.t('log_emu_methods', capture='screencap', ms='?', touch='input')],
            'error': []}
    ok = (all(reached and len(lines) == len(want[k]) and all(m.endswith(w) for m, w in zip(lines, want[k]))
              for k, (lines, reached) in found.items())
          and steam_reached and not any(head in m for m, _ in logs) and not hasattr(steam, 'on_fallback'))
    return ok, '; '.join(f'{k}: {lines}' for k, (lines, _) in found.items())


def restore_before_prepare():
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
        bot = shop.ShopBot(win, shop.Limits(), {'friendship': True}, auto_restore=auto,
                            log=lambda m, level='info': sink.append((m, level)))
        bot.ensure_shop = lambda timeout=10.0: (_ for _ in ()).throw(shop.StopRequested())
        bot._run()
        warned = [m for m, level in sink if level == 'warn' and m.endswith(shop.t('log_restored'))]
        out[auto] = (state['restored'], state['prepared_min'], len(warned))
    return out == {True: (1, False, 1), False: (0, True, 0)}, str(out)


def fallback_log():
    win = FakeAdbWindow()
    win.prepare, win.on_fallback, win.last_fallback_reason = prepared(PICKED), None, 'frozen'
    logs, _ = run_until_shop(win)
    n = len(logs)
    win.on_fallback('ldopengl', 'screencap')
    win.on_fallback('MaaTouch', 'input')
    want = [shop.t('log_emu_fallback', old='ldopengl', new='screencap'),
            shop.t('log_emu_fallback', old='MaaTouch', new='input')]
    new = logs[n:]
    ok = len(new) == 2 and all(m.endswith(w) and level == 'warn' for (m, level), w in zip(new, want))
    traces = []
    from bot_base import prepare_emulator
    prepare_emulator(win, False, lambda m, level='info': None, lambda k, **kw: k, lambda *a: None, 'r',
                     trace_fn=lambda fn: traces.append(fn()))
    win.on_fallback('PrintWindow', 'screencap')
    ok = ok and traces == ['emulator fallback: PrintWindow -> screencap (frozen)']
    return ok, ' | '.join(m for m, _ in new) + f' | trace={traces}'


def scroll_settle():
    slept = {}
    for name, win in (('adb', FakeAdbWindow()), ('steam', CountingWindow())):
        bot = make_bot(win)
        bot.sleep = slept.setdefault(name, []).append
        bot.scroll_list(True)
    return slept['adb'] == [] and slept['steam'] == [shop.SCROLL_SETTLE], f'bot.sleep: {slept}'


def recording(win):
    """'false_top': list off by exactly one row, looks identical to the top; swiping up reaches the real top."""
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
    """mouse: real pointer positions over the game during the refresh wait (None: outside). scan(win) returns True
    if it scrolled. Returns (scan rounds [[events]], bot); events: ('wheel', x, y, notches) /
    ('drag', x, y0, y1) / ('sleep', seconds) / ('arrive', position)."""
    bot = make_bot(win)
    events, cuts = win.events, []
    bot.sleep = lambda secs: events.append(('sleep', secs))

    def scan_and_buy(img, list_end, bought_in_round=None):
        events.append(('arrive', win.pos))
        if scan is not None and scan(win):
            img = win.capture()
        return img, None
    bot.scan_and_buy = Mock(side_effect=scan_and_buy)
    bot.baseline = Mock(wraps=bot.baseline)

    def click_until(point, cond, **k):
        if point != shop.REFRESH_BTN:
            events.append(('click', point))
            raise shop.StopRequested()
        cuts.append(len(events))
        if len(cuts) == 2:
            raise shop.StopRequested()
        return win.capture()
    bot.click_until = click_until
    bot.wait_settled = lambda point, **k: None
    bot.close_popup = lambda point, is_popup, **k: (True, None)

    def wait_result(which, expected, settled_ok, **k):
        win.pos = 'top'
        for where in mouse:
            win.cursor = where
            bot.grab()
        return 'ok', bot.grab(), expected
    bot.wait_result = wait_result
    bot._run()
    return [events[a:b] for a, b in zip([0] + cuts, cuts)], bot


def moves(events):
    """Returns ('swipe', side the list moves to) / ('arrive', real position) / ('click', point)."""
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
    """which: 0 = at run start, 1 = right after refresh. hwnd: emulator window (0: not found yet, bot cannot see the
    real mouse; None: not set)."""
    win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', start, delay=0.005))
    if hwnd is not None:
        win.hwnd = hwnd
    cycles, bot = run_cycles(win, mouse, scan)
    got = [moves(c) for c in cycles]
    return len(got) == 2 and got[which] == want and not bot.failed, f'các vòng quét: {got}'


def after_refresh():
    return adb_cycle(1, [('arrive', 'top'), ('swipe', 'bottom'), ('arrive', 'bottom')])


def run_start():
    return adb_cycle(0)


def false_top():
    return adb_cycle(0, start='false_top')


def mouse_after_refresh():
    return adb_cycle(1, mouse=[(500, 400), (530, 420), None])


def unwatched_after_refresh():
    blind, blind_detail = adb_cycle(1, hwnd=0)
    seen, seen_detail = adb_cycle(1, [('arrive', 'top'), ('swipe', 'bottom'), ('arrive', 'bottom')], hwnd=0x1234)
    return blind and seen, f'hwnd 0: {blind_detail} | hwnd 0x1234: {seen_detail}'


def moved_while_buying():
    tops = []

    def scroll_away(win):
        if win.pos != 'top':
            return False
        tops.append(True)
        if len(tops) != 2:
            return False
        win.pos = 'bottom'
        return True
    return adb_cycle(1, [('arrive', 'top'), ('swipe', 'top'), ('arrive', 'top'), ('swipe', 'bottom'),
                         ('arrive', 'bottom')], scan=scroll_away)


def mouse_while_swiping():
    out = []
    for to_top, start in ((True, 'bottom'), (False, 'top')):
        win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', start, delay=0.005))
        spots = iter(range(1 << 30))
        win.cursor_on_game = lambda spots=spots: (500 + next(spots), 400)
        bot = make_bot(win)
        bot.wait_pointer = lambda: False
        arrived = []
        try:
            bot.scroll_list(to_top, on_arrive=lambda im, win=win: arrived.append(win.pos) or im)
            err = None
        except shop.BotError as e:
            err = str(e)
        want = 'top' if to_top else 'bottom'
        out.append((moves(win.events) == [('swipe', want)] and arrived == [want] and err is None,
                    f'{want}: {moves(win.events)}, quét ở {arrived}, lỗi: {err}'))
    return all(ok for ok, _ in out), ' | '.join(d for _, d in out)


def steam_cycles():
    cycles, bot = run_cycles(recording(CountingWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')))
    x, y = shop.LIST_POINT
    s = ('sleep', shop.SCROLL_SETTLE)
    first = [('arrive', 'top'), ('wheel', x, y, 3), s, ('wheel', x, y, -6), s,
             ('arrive', 'bottom'), ('wheel', x, y, -3), s]
    after = [('arrive', 'top'), ('wheel', x, y, -6), s,
             ('arrive', 'bottom'), ('wheel', x, y, -3), s]
    frames = [call.args[1] for call in bot.baseline.call_args_list if len(call.args) == 2 and call.args[0] == 1]
    reused = len(frames) == 2 and all(img is not None and bot.vision.list_position(img) == 'bottom' for img in frames)
    return cycles == [first, after] and not bot.failed and reused, f'các vòng quét: {cycles}; dùng lại ảnh: {reused}'


def bought_in_round_skips_recheck():
    win = CountingWindow(delay=0.005)
    bot = make_bot(win)
    bot.vision.find_item = Mock(return_value=[(0.98, 286, False)])
    frame = win.frames['top']
    rows, _ = bot.available_rows(frame, 'friendship', bought_rows=(), bought_in_round={'friendship'})
    skipped = rows == [] and win.captures == 0
    return skipped, f'rows={rows}, captures={win.captures}'


def scan_once_swipes():
    logs = temp_logs()
    win = recording(FakeAdbWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', delay=0.005))
    shop.scan_once(win)
    shots = [os.path.exists(os.path.join(logs, f'scan_{half}.png')) for half in ('top', 'bottom')]
    got = moves(win.events)
    return got == [('swipe', 'top'), ('swipe', 'bottom')] and all(shots), f'{got}, ảnh hai nửa: {shots}'


def slow_capture_settle():
    popup = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/popup_refresh_960x540.png'))
    win = FakeAdbWindow(delay=0.2)
    bot = make_bot(win)
    bot.wait_stable()
    stable_grabs = win.captures

    win2 = FakeAdbWindow('epic_seven_1.0.1053/popup_refresh_960x540.png', 'epic_seven_1.0.1053/popup_refresh_960x540.png', delay=0.2)
    bot2 = make_bot(win2)
    t0 = time.time()
    not_before = t0 + 0.3
    bot2.wait_settled(shop.REFRESH_CONFIRM, first_frame=popup, not_before=not_before)
    elapsed = time.time() - t0
    settle_grabs = win2.captures
    ok = stable_grabs == 2 and settle_grabs == 2 and elapsed >= 0.3
    return ok, f'wait_stable={stable_grabs} grabs, wait_settled={settle_grabs} grabs in {elapsed:.2f}s'


def adb_scroll_bounce_wait():
    class FakeClock:
        def __init__(self):
            self.t = 100.0
        def time(self):
            return self.t

    def run_case(bounce_after):
        clk = FakeClock()
        win = FakeAdbWindow(delay=0.0)
        win.pos = 'top'
        win.frames['middle'] = win.frames['top']
        swipes = []
        bounce_at = [None]

        orig_capture = win.capture
        def fake_capture():
            if bounce_at[0] is not None and clk.t >= bounce_at[0]:
                win.pos = 'bottom'
            return orig_capture()
        win.capture = fake_capture

        def fake_wheel(x, y, notches):
            swipes.append(notches)
            win.pos = 'middle'
            bounce_at[0] = clk.t + bounce_after if bounce_after is not None else None
        def fake_drag(x, y0, y1):
            swipes.append(('drag', y0, y1))
            win.pos = 'middle'
            bounce_at[0] = clk.t + bounce_after if bounce_after is not None else None
        win.wheel, win.drag = fake_wheel, fake_drag

        bot = make_bot(win)
        bot.sleep = lambda secs: setattr(clk, 't', clk.t + secs)
        bot.nap = lambda secs: setattr(clk, 't', clk.t + secs)
        bot.vision.list_position = lambda im: win.pos
        from unittest.mock import patch
        with patch.object(shop.time, 'time', clk.time):
            try:
                bot.scroll_list(False, img=win.frames['top'])
                err = None
            except shop.BotError as e:
                err = str(e)
        return len(swipes), err

    ok_swipes, ok_err = run_case(0.6)
    fail_swipes, fail_err = run_case(None)
    ok = (ok_swipes == 1 and ok_err is None
          and fail_swipes == shop.SCROLL_TRIES and fail_err is not None)
    return ok, f'bounce=0.6s: {ok_swipes} swipes err={ok_err} | stuck: {fail_swipes} swipes err={fail_err}'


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
        check('cửa sổ Steam: cuộn xác nhận ở đầu lượt, sau refresh bỏ cuộn xác nhận thừa ở đỉnh trên, dùng lại ảnh nửa dưới đọc Skystone', steam_cycles),
        check('món đã mua trong vòng: bỏ chờ SOLD_RECHECK khi thấy xám ở nửa kia', bought_in_round_skips_recheck),
        check('quét thử trên giả lập: vuốt lên một lần, xuống một lần, đủ ảnh hai nửa', scan_once_swipes),
        check('giả lập chụp chậm: wait_stable và wait_settled kết thúc theo thời gian đứng yên thực tế', slow_capture_settle),
        check('giả lập: chờ bật hồi đàn hồi tới SCROLL_BOUNCE_WAIT (1.25s) mới vuốt lại', adb_scroll_bounce_wait),
    ])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
