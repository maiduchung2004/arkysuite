"""Luồng mua / refresh trên cửa sổ game giả lập (ảnh thật trong calib/), ở cả hai ngôn ngữ."""
import sys

from _common import FakeWindow, e7bot, report, temp_logs
import i18n


def run(top, bottom, limits, targets):
    temp_logs()
    win = FakeWindow(top, bottom)
    out = {}
    bot = e7bot.ShopBot(win, limits, targets, log=lambda *a: None, on_finish=lambda r: out.setdefault('reason', r))
    bot._run()
    return win.clicks, out['reason']


def main():
    results = []
    buy_row2 = (e7bot.BUY_BTN_X, 231)          # đồng vàng dòng 2 (y=180) + COIN_TO_BUY
    buy_row4 = (e7bot.BUY_BTN_X, 449)          # đồng vàng dòng 4 (y=398) + COIN_TO_BUY
    for lang in ('vi', 'en'):
        i18n.set_language(lang)
        cases = [
            ('Friendship đã bán -> không bấm Buy, bấm Refresh',
             ('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', e7bot.Limits(), {'friendship': True}),
             lambda c, r: c == [e7bot.REFRESH_BTN]),
            ('Friendship còn hàng -> bấm Buy dòng 2',
             ('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', e7bot.Limits(), {'friendship': True}),
             lambda c, r: c == [buy_row2]),
            ('Covenant còn hàng -> bấm Buy dòng 4',
             ('epic_seven_1.0.1053/shop_top_fp_covenant_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', e7bot.Limits(), {'covenant': True}),
             lambda c, r: c == [buy_row4]),
        ]
        for name, args, check in cases:
            clicks, reason = run(*args)
            results.append((f'[{lang}] {name}', check(clicks, reason), f'clicks={clicks}'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
