"""The run log (specs/LOGS.md) on fake frames: the fake clock and the fake game come from test_waits."""
import os
import re
import sys

from _common import FakeWindow, e7bot, report, temp_logs
import i18n
import test_waits as waits

LINE = re.compile(r'\d\d:\d\d:\d\d\.\d{3} \[(INFO|BUY|WARN|ERROR|DONE|STEP|TRACE)\] (\S.*)')
SHOP = 'epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'


def lines(bot):
    with open(bot.logfile, encoding='utf-8') as f:
        return [LINE.fullmatch(line).groups() for line in f.read().splitlines()]


def texts(bot, start):
    return [text for _, text in lines(bot) if text.startswith(start)]


def keeping_pictures(action):
    def act(bot):
        del bot._remember
        action(bot)
    return act


def whole_run(prepare=lambda bot, win: None, limits=None):
    temp_logs()
    win, shown = FakeWindow(*SHOP), []
    bot = e7bot.ShopBot(win, limits or e7bot.Limits(), {'friendship': True}, log=lambda line, level='info': shown.append((line, level)))
    prepare(bot, win)
    bot._run()
    return bot, lines(bot), shown


def raises(error):
    def fail(*a, **k):
        raise error
    return fail


def main():
    results = []
    i18n.set_language('en')
    waits.load_frames()

    r = waits.Run(keeping_pictures(waits.refresh), 'old', ignored={'Confirm refresh': 99})
    taps, silent = texts(r.bot, 'tap Confirm'), texts(r.bot, 'no answer')
    results.append(('game bỏ qua Confirm: mỗi lần bấm một dòng, mỗi lần không trả lời một dòng kèm ảnh đứng yên bao lâu',
                    len(taps) == len(silent) == 3
                    and all(re.fullmatch(rf'tap Confirm refresh \(560, 345\) try {n}/3 picture=\d+ ms: sent', tap)
                            for n, tap in enumerate(taps, 1))
                    and all(re.fullmatch(rf'no answer to Confirm refresh in \d\.\d s, try {n}/3, too few pictures kept to tell if it moves', text)
                            for n, text in enumerate(silent, 1)), str(taps + silent)))
    results.append(('dòng TRACE không hiện trong tab Nhật ký', not r.logs, str(r.logs)))

    r = waits.Run(waits.buy, 'shop', answers={'Buy': [(0.1, 'row_grey')]})
    results.append(('dòng hàng hết ngay khi bấm Buy: ghi một lần vì sao không bấm lại',
                    len(texts(r.bot, 'tap Buy (')) == 1
                    and texts(r.bot, 'tap Buy held') == ['tap Buy held back: the row is no longer for sale'], str(lines(r.bot))))

    def buy_from_shop(bot):
        bot._screen = 'shop'
        waits.buy(bot)
    r = waits.Run(buy_from_shop, 'shop')
    screens = texts(r.bot, 'screen ')
    results.append(('mua bình thường: mỗi lần bấm một dòng và một dòng màn hình, một dòng kết quả',
                    [re.sub(r'\d+ ms', 'N ms', text) for text in screens]
                    == ['screen buy_popup N ms after Buy', 'screen shop N ms after Confirm buy']
                    and len(texts(r.bot, 'tap ')) == 2
                    and re.search(r'^status=ok gold before=\d+ after=\d+ expected=\d+ proof=(number|sold row) taps=1 ms=\d+$',
                                  texts(r.bot, 'buy_friendship: ')[0].split(': ')[1]), str(lines(r.bot))))

    r = waits.Run(waits.buy, 'shop', answers={'Confirm buy': [(0.2, 'dark')]})
    results.append(('Confirm rồi bị che mãi: có dòng màn hình covered, dòng bỏ cuộc, kết quả chưa chứng minh được',
                    len(texts(r.bot, 'screen covered ')) == 1 and len(texts(r.bot, 'gave up after 15')) == 1
                    and 'status=timeout' in texts(r.bot, 'buy_friendship: ')[0]
                    and 'proof=not proven taps=1' in texts(r.bot, 'buy_friendship: ')[0], str(lines(r.bot))))

    bot, log, shown = whole_run(lambda bot, win: setattr(bot, 'refresh', None) or setattr(
        bot, 'buy', raises(e7bot.failure('err_no_targets'))))
    results.append(('dừng do lỗi: dòng ERROR, rồi nơi dừng trong code, dòng cuối có mã ổn định',
                    [level for level, _ in log[-3:]] == ['ERROR', 'TRACE', 'TRACE'] and log[-2][1].startswith('stop at ')
                    and log[-1][1].startswith('end: result=failed code=err_no_targets after=')
                    and any(text.startswith('[diag] last_picture frame=960x540 shop=') for _, text in log)
                    and [level for _, level in shown][-1] == 'error', str(log[-4:])))
    bot, log, _ = whole_run(lambda bot, win: setattr(bot, 'buy', raises(KeyError('row'))))
    results.append(('lỗi bất ngờ: ghi vết lỗi, mã là loại lỗi',
                    log[-2][1].startswith("stack KeyError: 'row' | test_log.py:")
                    and log[-1][1].startswith('end: result=failed code=KeyError '), str(log[-3:])))
    bot, log, _ = whole_run(lambda bot, win: bot.stop())
    results.append(('bấm Dừng: dòng cuối ghi stopped', log[-1][1].startswith('end: result=stopped code=stop_user '), str(log[-2:])))
    i18n.set_language('vi')
    price = e7bot.ITEMS['friendship']['price']
    bot, log, _ = whole_run(lambda bot, win: setattr(bot, 'baseline', lambda which, img=None: setattr(bot.stats, 'gold', price - 1)))
    results.append(('hết vàng, tiếng Việt: dòng cuối vẫn là mã tiếng Anh',
                    log[-1][1].startswith('end: result=done code=buy_gold_short '), str(log[-2:])))
    i18n.set_language('en')

    temp_logs()
    win = FakeWindow(*SHOP)
    real, left = win.capture, [None, None]
    win.capture = lambda: left.pop() if left else real()
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None)
    bot.grab()
    log = [text for _, text in lines(bot)]
    results.append(('mất ảnh: một dòng lúc bắt đầu, một dòng lúc có lại',
                    len(log) == 2 and log[0] == 'no picture: captured=False width=960 minimized=False offscreen=False'
                    and re.fullmatch(r'picture back after \d\.\d s', log[1]), str(log)))

    folder = temp_logs()
    e7bot.scan_once(FakeWindow(*SHOP))
    results.append(('Quét thử không để lại file log của lần chạy', not [n for n in os.listdir(folder) if n.endswith('.log')],
                    str(os.listdir(folder))))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
