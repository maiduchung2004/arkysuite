"""Popup refresh còn hiện sau khi bấm Confirm (server chậm): phải bấm Confirm đúng 1 lần."""
import sys
import threading
import time

import numpy as np

from _common import e7bot, report


def run(linger):
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.limits = e7bot.Limits()
    bot._stop = threading.Event()
    state = {'until': None}

    class Vision:
        def is_refresh_popup(self, img):
            return state['until'] is None or time.time() < state['until']

        def list_position(self, img):
            return 'top'

        def row_icons(self, img):
            return {}

    img = np.zeros((e7bot.BASE_H, e7bot.BASE_W, 3), np.uint8)
    bot.vision = Vision()
    bot.stats = e7bot.Stats()
    bot.stats.skystone = 100
    bot.expected = {0: None, 1: None}
    bot._on_stats = lambda s: None
    bot.grab = lambda timeout=15.0: img
    bot.save_debug = lambda im, tag: 'x.png'
    bot.click_until = lambda p, cond, **k: img            # popup refresh đã mở
    bot.wait_result = lambda which, exp, ok, **k: ('ok', img, exp)
    clicks = []

    def click(x, y, check=None, before_tap=None):
        clicks.append((x, y))
        if state['until'] is None:
            state['until'] = time.time() + linger
    bot.click = click
    try:
        bot.refresh({'top': img})
        error = False
    except e7bot.BotError:
        error = True
    return sum(1 for c in clicks if c == e7bot.REFRESH_CONFIRM), error


def main():
    results = []
    for linger, want_error in ((0.3, False), (4.0, False), (30.0, True)):
        n, error = run(linger)
        results.append((f'popup đóng sau {linger}s', n == 1 and error == want_error,
                        f'bấm Confirm {n} lần, dừng vì lỗi={error}'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
