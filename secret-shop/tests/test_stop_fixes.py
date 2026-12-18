"""Dừng an toàn (review 30/11): Dừng trước / trong popup refresh không tốn Skystone; dừng khi đang chờ server vẫn tính
thao tác đã bấm Confirm; số đọc khi chưa biết số trước thao tác không thành mức dự kiến; đóng tool chờ đủ lâu; test ô
giới hạn không tìm cửa sổ game thật."""
import os
import sys
import time

import numpy as np

from _common import CALIB, e7bot, load_frame, report

IMG = np.zeros((e7bot.BASE_H, e7bot.BASE_W, 3), np.uint8)


def fake_bot(stop_when=None, adb=False):
    """Bot không có game: popup refresh luôn mở được, ghi lại các điểm bấm. `stop_when`: 'before' (đã bấm Dừng từ
    trước), 'popup' (bấm Dừng ngay khi popup mở), 'settle' (bấm Dừng trong lúc close_popup chờ nút Confirm đứng yên,
    sau lần xét Dừng của refresh), 'tap_delay' (nhịp click ngẫu nhiên bật, click() thật bấm vào cửa sổ giả; bấm Dừng
    trong lúc click() nghỉ TAP_DELAY ngay trước khi bấm Confirm, xem run()), 'confirm' (Dừng trong lúc chờ server sau
    khi bấm Confirm), 'time' (Dừng sau hết giờ trong lúc chờ nút Confirm refresh đứng yên), 'time_buy' (hết giờ trong
    lúc chờ nút Confirm mua đứng yên, chưa bấm), 'time_buy_after' (bấm Confirm mua lần đầu thì hết giờ, popup đóng chậm:
    lần bấm đầu chưa đóng được popup, lần bấm lại mới đóng)."""
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.limits = e7bot.Limits()
    bot.adb = adb
    bot.win = None
    bot._stop = __import__('threading').Event()
    state = {'popup': False}

    class Vision:
        def is_shop(self, img):
            return True

        def is_refresh_popup(self, img):
            return state['popup']

        def is_buy_popup(self, img):
            return state['popup']

        def popup_item_score(self, img, key):
            return 0.95

        def buy_available(self, img, by):
            return False

        def list_position(self, img):
            return 'top'

        def row_icons(self, img):
            return {}

    bot.vision = Vision()
    bot.stats = e7bot.Stats()
    bot.stats.skystone, bot.stats.gold = 100, 10_000_000
    bot.expected = {0: None, 1: None}
    bot.diagnostics = False
    bot._on_stats = lambda s: None
    bot.logs = []
    bot.log = lambda m, level='info': bot.logs.append(m)
    bot.grab = lambda timeout=15.0: IMG
    bot.save_debug = lambda im, tag: 'x.png'
    bot.settled = []

    def wait_settled(point, **k):
        bot.settled.append(point)
        bot.settle_first_frame = k.get('first_frame')
        if stop_when == 'settle' and point == e7bot.REFRESH_CONFIRM:
            bot.stop()
        if (stop_when, point) in (('time', e7bot.REFRESH_CONFIRM), ('time_buy', e7bot.BUY_CONFIRM)):
            time_up()
    bot.wait_settled = wait_settled

    def time_up():
        bot.limits.max_minutes = 1
        bot.stats.start -= 60
    clicks = []

    def click(x, y, check=None, before_tap=None):
        if before_tap is not None and not before_tap():
            return False
        clicks.append((x, y))
        if (x, y) in (e7bot.REFRESH_BTN, (e7bot.BUY_BTN_X, 300)):
            state['popup'] = True
            if stop_when == 'popup':
                bot.stop()
        elif stop_when == 'time_buy_after' and (x, y) == e7bot.BUY_CONFIRM and clicks.count((x, y)) == 1:
            time_up()               # lần bấm Confirm đầu: server chậm, popup còn mở; hết giờ ngay sau đó
        elif (x, y) in (e7bot.REFRESH_CANCEL, e7bot.REFRESH_CONFIRM, e7bot.BUY_CANCEL, e7bot.BUY_CONFIRM):
            state['popup'] = False
        return True
    if stop_when == 'tap_delay':        # click() thật: nghỉ TAP_DELAY, ready(), rồi bấm vào cửa sổ giả
        bot.win = type('W', (), {'click': lambda self, x, y, hold=None: click(x, y)})()
        bot.tap_delay, bot.tap_offset = True, False
        bot.wait_pointer = lambda: False
    else:
        bot.click = click

    def wait_result(which, expected, ok, **k):
        bot.result_first_frame = k.get('first_frame')
        if stop_when == 'confirm':
            bot.stop()
            raise e7bot.StopRequested()
        return 'ok', IMG, expected
    bot.wait_result = wait_result
    bot.wait_for = lambda cond, timeout=3.0, interval=0.05: IMG if cond(IMG) else None    # không chờ thật 2,5 s
    if stop_when == 'before':
        bot.stop()
    return bot, clicks


class StopInTapDelay:
    """Đặt vào chỗ module time của e7bot: người dùng bấm Dừng đúng lúc click() đang nghỉ TAP_DELAY trong khi popup
    refresh đang mở (ngay trước khi bấm Confirm). Các hàm khác của time giữ nguyên."""

    def __init__(self, bot):
        self.bot = bot

    def sleep(self, secs):
        if e7bot.TAP_DELAY[0] <= secs <= e7bot.TAP_DELAY[1] and self.bot.vision.is_refresh_popup(IMG):
            self.bot.stop()
        time.sleep(secs)

    def __getattr__(self, name):
        return getattr(time, name)


def run(action, stop_when, adb=False):
    bot, clicks = fake_bot(stop_when, adb=adb)
    real_time = e7bot.time
    if stop_when == 'tap_delay':
        e7bot.time = StopInTapDelay(bot)
    try:
        if action == 'refresh':
            bot.refresh({'top': IMG})
        else:
            bot.buy('covenant', 300, 0.95)
        out = 'done'
    except e7bot.ShopTimeUp:
        out = 'time'
    except e7bot.StopRequested:
        out = 'stopped'
    finally:
        e7bot.time = real_time
    return out, clicks, bot


def main():
    results = []
    out, clicks, bot = run('refresh', 'time')
    results.append(('Hết giờ giữa popup refresh -> hủy, không tiêu Skystone',
                    out == 'time' and e7bot.REFRESH_CANCEL in clicks and e7bot.REFRESH_CONFIRM not in clicks
                    and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    price = e7bot.ITEMS['covenant']['price']
    out, clicks, bot = run('buy', 'time_buy')
    results.append(('Hết giờ trước lần bấm Confirm mua -> bấm Cancel, dừng vì hết giờ, không tính món nào',
                    out == 'time' and e7bot.BUY_CANCEL in clicks and e7bot.BUY_CONFIRM not in clicks
                    and bot.stats.bought['covenant'] == 0 and bot.stats.gold_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('buy', 'time_buy_after')
    results.append(('Hết giờ sau lần bấm Confirm mua đầu, popup đóng chậm -> vẫn bấm lại Confirm, không lỗi, tính 1 món',
                    out == 'done' and clicks.count(e7bot.BUY_CONFIRM) == 2 and e7bot.BUY_CANCEL not in clicks
                    and bot.stats.bought['covenant'] == 1 and bot.stats.gold_spent == price,
                    f'{out}, {clicks}, bought={bot.stats.bought["covenant"]}'))
    out, clicks, bot = run('refresh', 'before')
    results.append(('Dừng trước khi refresh -> không bấm gì, không tốn Skystone',
                    out == 'stopped' and not clicks and bot.stats.refreshes == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'popup')
    results.append(('Dừng khi popup refresh vừa mở -> bấm Cancel, không bấm Confirm, không tính refresh',
                    out == 'stopped' and e7bot.REFRESH_CANCEL in clicks and e7bot.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'settle')
    results.append(('Dừng trong lúc close_popup chờ nút Confirm đứng yên -> bấm Cancel, không bấm Confirm, không tính '
                    'refresh',
                    out == 'stopped' and e7bot.REFRESH_CANCEL in clicks and e7bot.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'tap_delay')
    results.append(('Dừng trong lúc click() nghỉ TAP_DELAY ngay trước khi bấm Confirm (nhịp click ngẫu nhiên) -> bấm '
                    'Cancel, không bấm Confirm, không tính refresh',
                    out == 'stopped' and e7bot.REFRESH_CANCEL in clicks and e7bot.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', None)
    results.append(('Steam: dùng ảnh popup cho cả hai bước, chờ và bấm Confirm một lần',
                    out == 'done' and clicks.count(e7bot.REFRESH_CONFIRM) == 1 and bot.stats.refreshes == 1
                    and bot.settled == [e7bot.REFRESH_CONFIRM]
                    and bot.settle_first_frame is IMG and bot.result_first_frame is IMG,
                    f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', None, adb=True)
    results.append(('giả lập: chỉ chờ nút Confirm một lượt, rồi bấm Confirm một lần',
                    out == 'done' and bot.settled == [e7bot.REFRESH_CONFIRM]
                    and clicks.count(e7bot.REFRESH_CONFIRM) == 1 and bot.stats.refreshes == 1
                    and bot.settle_first_frame is IMG and bot.result_first_frame is IMG,
                    f'{out}, chờ {bot.settled}, bấm {clicks}'))
    for stop_when in ('popup', 'settle', 'tap_delay'):
        out, clicks, bot = run('refresh', stop_when, adb=True)
        results.append((f'giả lập: Dừng trước Confirm ({stop_when}) -> chỉ bấm Cancel trong popup',
                        out == 'stopped' and clicks == [e7bot.REFRESH_BTN, e7bot.REFRESH_CANCEL]
                        and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'confirm')
    results.append(('Dừng khi đang chờ server sau Confirm refresh -> vẫn tính 1 refresh / 3 Skystone',
                    out == 'stopped' and bot.stats.refreshes == 1 and bot.stats.skystone_spent == e7bot.REFRESH_COST,
                    f'{out}, refreshes={bot.stats.refreshes}, sky={bot.stats.skystone_spent}'))
    out, clicks, bot = run('buy', 'confirm')
    results.append(('Dừng khi đang chờ server sau Confirm mua -> vẫn tính 1 món và tiền vàng',
                    out == 'stopped' and bot.stats.bought['covenant'] == 1 and bot.stats.gold_spent == price,
                    f'{out}, bought={bot.stats.bought["covenant"]}, gold={bot.stats.gold_spent}'))

    # số đọc khi chưa biết số trước thao tác: không thành mức dự kiến -> lần đọc sau thấp hơn không bị coi là lỗi
    bot, _ = fake_bot()
    bot.wait_result = lambda which, exp, ok, **k: ('ok', IMG, 1_000_000)     # số cũ, game chưa trừ xong
    bot.confirm('buy', 0, None, None, lambda im: True, 'buy_covenant', name='Covenant Bookmarks')
    bot.read_steady = lambda which, img=None, timeout=4.0: 816_000
    try:
        bot.baseline(0)
        error = None
    except e7bot.BotError as e:
        error = str(e)
    results.append(('không biết số trước khi mua -> số đọc sau đó không bị so với số chưa kiểm chứng',
                    error is None and bot.expected[0] is None and bot.stats.gold == 816_000, str(error)))
    bot, _ = fake_bot()
    bot.wait_result = lambda which, exp, ok, **k: ('ok', IMG, exp)
    bot.confirm('buy', 0, 1_184_000, 1_000_000, lambda im: True, 'buy_covenant', name='Covenant Bookmarks')
    results.append(('biết số trước khi mua -> vẫn giữ mức dự kiến để phát hiện bị trừ thêm',
                    bot.expected[0] == 1_000_000, str(bot.expected)))

    # đóng tool khi bot đang chạy: chờ đủ một lần chờ popup + chờ server dài nhất
    import app
    results.append(('đóng tool chờ được hết popup refresh + chờ server',
                    app.CLOSE_WAIT > e7bot.SERVER_TIMEOUT + e7bot.CONNECTION_WAIT, f'{app.CLOSE_WAIT:g}s'))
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

    # nút Cancel của popup refresh: 4 góc ô bấm 80% nằm trên nút nâu (popup nền xanh)
    pop = load_frame(os.path.join(CALIB, 'epic_seven_1.0.1053/popup_refresh_960x540.png'))
    cx, cy, w, h = e7bot.BUTTON_BOXES[e7bot.REFRESH_CANCEL]
    corners = [(cx + sx * w * e7bot.TAP_BOX / 2, cy + sy * h * e7bot.TAP_BOX / 2) for sx in (-1, 1) for sy in (-1, 1)]
    brown = [any(int(r) > int(b) + 10 for b, g, r in pop[int(y) - 2:int(y) + 3, int(x) - 2:int(x) + 3].reshape(-1, 3))
             for x, y in corners]
    results.append(('Cancel (popup refresh): 4 góc ô bấm trên ảnh thật đều thuộc nút nâu', all(brown),
                    str([(round(x), round(y)) for x, y in corners])))

    # test ô giới hạn mở giao diện thật: trong lúc chạy không được tìm cửa sổ game thật, xong thì trả lại hàm tìm như cũ
    import test_limits_ui
    real_find, real_run, found = app.GameWindow.find, test_limits_ui.run, []

    def probe(self):
        found.append(1)
        return False
    app.GameWindow.find = probe
    test_limits_ui.run = lambda: app.GameWindow.find(app.GameWindow()) is False   # thay giao diện bằng một lần tìm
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
