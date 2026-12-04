"""Dừng an toàn (review 30/11): Dừng trước / trong popup refresh không tốn Skystone; dừng khi đang chờ server vẫn tính
thao tác đã bấm Confirm; số đọc khi chưa biết số trước thao tác không thành mức dự kiến; đóng tool chờ đủ lâu; test ô
giới hạn không tìm cửa sổ game thật."""
import os
import sys
import time

import numpy as np

from _common import CALIB, e7bot, report

IMG = np.zeros((e7bot.BASE_H, e7bot.BASE_W, 3), np.uint8)


def fake_bot(stop_when=None):
    """Bot không có game: popup refresh luôn mở được, ghi lại các điểm bấm. `stop_when`: 'before' (đã bấm Dừng từ
    trước), 'popup' (bấm Dừng ngay khi popup mở), 'confirm' (Dừng trong lúc chờ server sau khi bấm Confirm)."""
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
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
    bot.wait_settled = lambda point, **k: None
    clicks = []

    def click(x, y, check=None):
        clicks.append((x, y))
        if (x, y) in (e7bot.REFRESH_BTN, (e7bot.BUY_BTN_X, 300)):
            state['popup'] = True
            if stop_when == 'popup':
                bot.stop()
        elif (x, y) in (e7bot.REFRESH_CANCEL, e7bot.REFRESH_CONFIRM, e7bot.BUY_CONFIRM):
            state['popup'] = False
    bot.click = click

    def wait_result(which, expected, ok, **k):
        if stop_when == 'confirm':
            bot.stop()
            raise e7bot.StopRequested()
        return 'ok', IMG, expected
    bot.wait_result = wait_result
    if stop_when == 'before':
        bot.stop()
    return bot, clicks


def run(action, stop_when):
    bot, clicks = fake_bot(stop_when)
    try:
        if action == 'refresh':
            bot.refresh({'top': IMG})
        else:
            bot.buy('covenant', 300, 0.95)
        out = 'done'
    except e7bot.StopRequested:
        out = 'stopped'
    return out, clicks, bot


def main():
    results = []
    out, clicks, bot = run('refresh', 'before')
    results.append(('Dừng trước khi refresh -> không bấm gì, không tốn Skystone',
                    out == 'stopped' and not clicks and bot.stats.refreshes == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'popup')
    results.append(('Dừng khi popup refresh vừa mở -> bấm Cancel, không bấm Confirm, không tính refresh',
                    out == 'stopped' and e7bot.REFRESH_CANCEL in clicks and e7bot.REFRESH_CONFIRM not in clicks
                    and bot.stats.refreshes == 0 and bot.stats.skystone_spent == 0, f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', None)
    results.append(('không Dừng -> refresh bình thường (Confirm 1 lần)',
                    out == 'done' and clicks.count(e7bot.REFRESH_CONFIRM) == 1 and bot.stats.refreshes == 1,
                    f'{out}, {clicks}'))
    out, clicks, bot = run('refresh', 'confirm')
    results.append(('Dừng khi đang chờ server sau Confirm refresh -> vẫn tính 1 refresh / 3 Skystone',
                    out == 'stopped' and bot.stats.refreshes == 1 and bot.stats.skystone_spent == e7bot.REFRESH_COST,
                    f'{out}, refreshes={bot.stats.refreshes}, sky={bot.stats.skystone_spent}'))
    out, clicks, bot = run('buy', 'confirm')
    price = e7bot.ITEMS['covenant']['price']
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
    pop = e7bot.imread(os.path.join(CALIB, 'popup_refresh.png'))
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
