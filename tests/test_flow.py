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
    buy_row1 = (e7bot.BUY_BTN_X, 123)
    for lang, reserve_word in (('vi', 'giữ lại'), ('en', 'reserve')):
        i18n.set_language(lang)
        cases = [
            ('Friendship đã bán -> không bấm Buy, bấm Refresh',
             ('shop_1.png', 'shop_fp_sold.png', e7bot.Limits(), {'friendship': True}),
             lambda c, r: c == [e7bot.REFRESH_BTN]),
            ('Friendship còn hàng nhưng vướng mức giữ vàng -> dừng, không bấm gì',
             ('shop_friendship.png', 'shop_fp_sold.png', e7bot.Limits(gold_reserve=10 ** 12), {'friendship': True}),
             lambda c, r: c == [] and reserve_word in r),
            ('Friendship còn hàng -> bấm Buy dòng 1',
             ('shop_friendship.png', 'shop_fp_sold.png', e7bot.Limits(), {'friendship': True}),
             lambda c, r: c == [buy_row1]),
            ('Covenant còn hàng -> bấm Buy dòng 1',
             ('shop_covenant.png', 'shop_fp_sold.png', e7bot.Limits(), {'covenant': True}),
             lambda c, r: c == [buy_row1]),
        ]
        for name, args, check in cases:
            clicks, reason = run(*args)
            results.append((f'[{lang}] {name}', check(clicks, reason), f'clicks={clicks}'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
