import os
import sys
import time

import numpy as np

from _common import CALIB, shop, load_frame, report

IMG = np.zeros((shop.BASE_H, shop.BASE_W, 3), np.uint8)


def fake_bot(stop_when=None, adb=False):
    """`stop_when`: 'before' (already stopped), 'popup' (as it opens), 'settle' (close_popup waiting for Confirm),
    'tap_delay' (real click(), fake window: Stop in TAP_DELAY before Confirm), 'confirm' (server wait), 'time' /
    'time_buy' (time up before Confirm is tapped), 'time_buy_after' (at buy Confirm; popup closes > ANSWER_WAIT)"""
    bot = shop.ShopBot.__new__(shop.ShopBot)
    bot.limits = shop.Limits()
    bot._number_errors_logged = set()
    bot.adb = adb
    bot.win = None
    bot._stop = __import__('threading').Event()
    state = {'popup': False, 'closes': None}

    class Vision:
        def is_shop(self, img):
            return True

        def is_connection_error(self, img):
            return False

        def is_refresh_popup(self, img):
            return state['popup']

        def is_buy_popup(self, img):
            return state['popup'] and (state['closes'] is None or time.time() < state['closes'])

        is_refresh_popup_clear, is_buy_popup_clear = is_refresh_popup, is_buy_popup

        def popup_item_score(self, img, key):
            return 0.95

        def buy_available(self, img, by):
            return False

        def list_position(self, img):
            return 'top'

        def row_icons(self, img):
            return {}

    bot.vision = Vision()
    bot.stats = shop.Stats()
    bot.stats.skystone, bot.stats.gold = 100, 10_000_000
    bot.expected = {0: None, 1: None}
    bot.diagnostics = False
    bot._on_stats = lambda s: None
    bot.logs = []
    bot.log = lambda m, level='info': bot.logs.append(m)
    bot.grab = lambda timeout=15.0: IMG
    bot._tap_img = IMG
    bot.save_debug = lambda im, tag: 'x.png'
    bot.settled = []

    def wait_settled(point, **k):
        bot.settled.append(point)
        bot.settle_first_frame = k.get('first_frame')
        if stop_when == 'settle' and point == shop.REFRESH_CONFIRM:
            bot.stop()
        if (stop_when, point) in (('time', shop.REFRESH_CONFIRM), ('time_buy', shop.BUY_CONFIRM)):
            time_up()
        return IMG
    bot.wait_settled = wait_settled

    def time_up():
        bot.limits.max_minutes = 1
        bot.stats.start -= 60
    clicks = []

    def click(x, y, check=None, before_tap=None, fresh=False, stop_blocks=False):
        if before_tap is not None and not before_tap():
            return False
        clicks.append((x, y))
        if (x, y) in (shop.REFRESH_BTN, (shop.BUY_BTN_X, 300)):
            state['popup'] = True
            if stop_when == 'popup':
                bot.stop()
        elif stop_when == 'time_buy_after' and (x, y) == shop.BUY_CONFIRM:
            time_up()
            state['closes'] = time.time() + shop.ANSWER_WAIT + 0.5
        elif (x, y) in (shop.REFRESH_CANCEL, shop.REFRESH_CONFIRM, shop.BUY_CANCEL, shop.BUY_CONFIRM):
            state['popup'] = False
        return True
    if stop_when == 'tap_delay':
        bot.win = type('W', (), {'click': lambda self, x, y, hold=None: click(x, y)})()
        bot.tap_delay, bot.tap_offset = True, False
        bot.wait_pointer = lambda: False
    else:
        bot.click = click

    def wait_result(which, expected, ok, **k):
        bot.result_first_frame = k.get('first_frame')
        if stop_when == 'confirm':
            bot.stop()
            raise shop.StopRequested()
        return 'ok', IMG, expected
    bot.wait_result = wait_result
    if stop_when == 'before':
        bot.stop()
    return bot, clicks


class StopInTapDelay:
    def __init__(self, bot):
        self.bot = bot

    def wait(self, secs):
        if shop.TAP_DELAY[0] <= secs <= shop.TAP_DELAY[1] and self.bot.vision.is_refresh_popup(IMG):
            self.bot.stop()
        return self.bot._stop.is_set()


def run(action, stop_when, adb=False):
    bot, clicks = fake_bot(stop_when, adb=adb)
    if stop_when == 'tap_delay':
        stop_ev = bot._stop
        hook = StopInTapDelay(bot)
        real_wait = stop_ev.wait
        stop_ev.wait = lambda secs=None: hook.wait(secs) if secs is not None else real_wait()
    try:
        if action == 'refresh':
            bot.refresh({'top': IMG})
        else:
            bot.buy('covenant', 300, 0.95, 'top')
        out = 'done'
    except shop.ShopTimeUp:
        out = 'time'
    except shop.StopRequested:
        out = 'stopped'
    return out, clicks, bot


def main():
    results = []
    out, clicks, bot = run('refresh', 'time')
    results.append(('Hết giờ giữa popup refresh -> hủy, không tiêu Skystone',
                    out == 'time' and shop.REFRESH_CANCEL in clicks and shop.REFRESH_CONFIRM not in clicks
                    and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    price = shop.ITEMS['covenant']['price']
    out, clicks, bot = run('buy', 'time_buy')
    results.append(('Hết giờ trước lần bấm Confirm mua -> bấm Cancel, dừng vì hết giờ, không tính món nào',
                    out == 'time' and shop.BUY_CANCEL in clicks and shop.BUY_CONFIRM not in clicks
                    and bot.stats.bought['covenant'] == 0 and bot.stats.gold_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('buy', 'time_buy_after')
    results.append(('Hết giờ sau lần bấm Confirm mua, popup đóng chậm -> không bấm lại Confirm, không lỗi, tính 1 món',
                    out == 'done' and clicks.count(shop.BUY_CONFIRM) == 1 and shop.BUY_CANCEL not in clicks
                    and bot.stats.bought['covenant'] == 1 and bot.stats.gold_spent == price,
                    f'{out}, {clicks}, bought={bot.stats.bought["covenant"]}'))
    out, clicks, bot = run('refresh', 'before')
    results.append(('Dừng trước khi refresh -> không bấm gì, không tốn Skystone',
                    out == 'stopped' and not clicks and bot.stats.refreshes == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'popup')
    results.append(('Dừng khi popup refresh vừa mở -> bấm Cancel, không bấm Confirm, không tính refresh',
                    out == 'stopped' and shop.REFRESH_CANCEL in clicks and shop.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'settle')
    results.append(('Dừng trong lúc close_popup chờ nút Confirm đứng yên -> bấm Cancel, không bấm Confirm, không tính '
                    'refresh',
                    out == 'stopped' and shop.REFRESH_CANCEL in clicks and shop.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'tap_delay')
    results.append(('Dừng trong lúc click() nghỉ TAP_DELAY ngay trước khi bấm Confirm (nhịp click ngẫu nhiên) -> bấm '
                    'Cancel, không bấm Confirm, không tính refresh',
                    out == 'stopped' and shop.REFRESH_CANCEL in clicks and shop.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', None)
    results.append(('Steam: dùng ảnh popup cho cả hai bước, chờ và bấm Confirm một lần',
                    out == 'done' and clicks.count(shop.REFRESH_CONFIRM) == 1 and bot.stats.refreshes == 1
                    and bot.settled == [shop.REFRESH_CONFIRM]
                    and bot.settle_first_frame is IMG and bot.result_first_frame is IMG,
                    f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', None, adb=True)
    results.append(('giả lập: chỉ chờ nút Confirm một lượt, rồi bấm Confirm một lần',
                    out == 'done' and bot.settled == [shop.REFRESH_CONFIRM]
                    and clicks.count(shop.REFRESH_CONFIRM) == 1 and bot.stats.refreshes == 1
                    and bot.settle_first_frame is IMG and bot.result_first_frame is IMG,
                    f'{out}, chờ {bot.settled}, bấm {clicks}'))
    for stop_when in ('popup', 'settle', 'tap_delay'):
        out, clicks, bot = run('refresh', stop_when, adb=True)
        results.append((f'giả lập: Dừng trước Confirm ({stop_when}) -> chỉ bấm Cancel trong popup',
                        out == 'stopped' and clicks == [shop.REFRESH_BTN, shop.REFRESH_CANCEL]
                        and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'confirm')
    results.append(('Dừng khi đang chờ server sau Confirm refresh -> vẫn tính 1 refresh / 3 Skystone',
                    out == 'stopped' and bot.stats.refreshes == 1 and bot.stats.skystone_spent == shop.REFRESH_COST,
                    f'{out}, refreshes={bot.stats.refreshes}, sky={bot.stats.skystone_spent}'))
    out, clicks, bot = run('buy', 'confirm')
    results.append(('Dừng khi đang chờ server sau Confirm mua -> vẫn tính 1 món và tiền vàng',
                    out == 'stopped' and bot.stats.bought['covenant'] == 1 and bot.stats.gold_spent == price,
                    f'{out}, bought={bot.stats.bought["covenant"]}, gold={bot.stats.gold_spent}'))

    bot, _ = fake_bot()
    bot.wait_result = lambda which, exp, ok, **k: ('ok', IMG, 1_000_000)
    bot.confirm('buy', 0, None, None, lambda im: True, 'buy_covenant', name='Covenant Bookmarks')
    bot.read_steady = lambda which, img=None, timeout=4.0: 816_000
    try:
        bot.baseline(0)
        error = None
    except shop.BotError as e:
        error = str(e)
    results.append(('không biết số trước khi mua -> số đọc sau đó không bị so với số chưa kiểm chứng',
                    error is None and bot.expected[0] is None and bot.stats.gold == 816_000, str(error)))
    bot, _ = fake_bot()
    bot.wait_result = lambda which, exp, ok, **k: ('ok', IMG, exp)
    bot.confirm('buy', 0, 1_184_000, 1_000_000, lambda im: True, 'buy_covenant', name='Covenant Bookmarks')
    results.append(('biết số trước khi mua -> vẫn giữ mức dự kiến để phát hiện bị trừ thêm',
                    bot.expected[0] == 1_000_000, str(bot.expected)))

    import app
    results.append(('đóng tool chờ được hết popup refresh + chờ server',
                    app.CLOSE_WAIT > 2 * shop.SERVER_TIMEOUT + shop.COVERED_WAIT + shop.CONNECTION_WAIT, f'{app.CLOSE_WAIT:g}s'))
    a = app.App.__new__(app.App)
    calls = []
    a.save_settings = lambda: None
    a.log = lambda m, level='info': None
    a.bot = type('B', (), {'thread': type('T', (), {'is_alive': lambda self: True})(), 'stop': lambda self: None})()
    a.root = type('R', (), {'after': lambda self, ms, f: calls.append('after'),
                            'destroy': lambda self: calls.append('destroy')})()
    a.window = type('W', (), {'alive': lambda self: False})()
    for waited in (40, 80, app.CLOSE_WAIT + 1):
        a.closing_since = time.time() - waited
        calls.clear()
        a.on_close()
        want = 'destroy' if waited > app.CLOSE_WAIT else 'after'
        results.append((f'đóng tool, bot vẫn chạy sau {waited:g}s -> {"đóng" if want == "destroy" else "chờ tiếp"}',
                        calls == [want], str(calls)))

    pop = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1057/popup_refresh_960x540.png'))
    cx, cy, w, h = shop.BUTTON_BOXES[shop.REFRESH_CANCEL]
    corners = [(cx + sx * w * shop.TAP_BOX / 2, cy + sy * h * shop.TAP_BOX / 2) for sx in (-1, 1) for sy in (-1, 1)]
    brown = [any(int(r) > int(b) + 10 for b, g, r in pop[int(y) - 2:int(y) + 3, int(x) - 2:int(x) + 3].reshape(-1, 3))
             for x, y in corners]
    results.append(('Cancel (popup refresh): 4 góc ô bấm trên ảnh thật đều thuộc nút nâu', all(brown),
                    str([(round(x), round(y)) for x, y in corners])))

    import test_limits_ui
    real_find, real_run, found = app.GameWindow.find, test_limits_ui.run, []

    def probe(self):
        found.append(1)
        return False
    app.GameWindow.find = probe
    test_limits_ui.run = lambda: app.GameWindow.find(app.GameWindow()) is False
    try:
        ok = test_limits_ui.main()
        restored = app.GameWindow.find is probe
    finally:
        app.GameWindow.find, test_limits_ui.run = real_find, real_run
    results.append(('test_limits_ui không tìm cửa sổ game thật, xong trả lại hàm tìm cũ',
                    ok and not found and restored, f'gọi hàm tìm thật {len(found)} lần'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
