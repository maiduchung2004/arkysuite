import os
import sys
import time
import types

import numpy as np

from _common import FakeWindow, e7bot, report, temp_logs
import app
import i18n

IMG = np.zeros((e7bot.BASE_H, e7bot.BASE_W, 3), np.uint8)


def new_bot():
    temp_logs()
    lines = []
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    win = types.SimpleNamespace(last_raw=None)
    e7bot.ShopBot.__init__(bot, win, e7bot.Limits(), {'covenant': True}, log=lambda line, level='info': lines.append((line, level)))
    bot.grab = lambda timeout=15.0: IMG
    bot.saved = []
    bot.save_debug = lambda img, tag: bot.saved.append(tag)
    return bot, lines


def errors(lines):
    return [line for line, level in lines if level == 'warn']


def main():
    results = []
    i18n.set_language('en')

    bot, lines = new_bot()
    waits = []
    bot.read_steady = lambda which, img=None, timeout=e7bot.READ_WAIT: waits.append(timeout)
    first = bot.baseline(0)
    bot.expected[0] = 5000
    second = bot.baseline(0)
    results.append(('không đọc được: không dừng, dùng số tự tính, ghi lỗi và lưu ảnh một lần, lần sau chờ ngắn',
                    (first, second, bot.stats.gold, bot.stats.number_errors) == (None, 5000, 5000, 2) and len(errors(lines)) == 1
                    and bot.saved == ['number_unread'] and waits == [e7bot.READ_WAIT, e7bot.READ_WAIT_AGAIN],
                    f'{first} {second} {lines} {bot.saved} {waits}'))

    bot, lines = new_bot()
    bot.expected[1] = 24444
    bot.read_steady = lambda which, img=None, timeout=0: 2444
    got = bot.baseline(1)
    results.append(('đọc thấp hơn số tự tính: không dừng, giữ số tự tính', got == bot.stats.skystone == 24444
                    and bot.saved == ['number_differs'] and '2,444' in errors(lines)[0] and '24,444' in errors(lines)[0],
                    f'{got} {lines}'))
    bot.read_steady = lambda which, img=None, timeout=0: 24444
    results.append(('đọc đúng lại: không tính thêm lỗi', bot.baseline(1) == 24444 and bot.stats.number_errors == 1,
                    str(bot.stats.number_errors)))

    bot, lines = new_bot()
    bot.vision = types.SimpleNamespace(is_shop=lambda im: im is IMG)
    bot.expected, bot.keep_waiting = {0: 5_000_000, 1: 900}, lambda away, im: True
    try:
        bot.need_shop(np.ones_like(IMG))
        away = False
    except e7bot.ShopWasAway:
        away = True
    bot.read_steady = lambda which, img=None, timeout=0: 100_000
    results.append(('rời shop rồi quay lại: tin số đọc mới dù thấp hơn số tự tính trước đó',
                    away and bot.baseline(0) == 100_000 and bot.stats.number_errors == 0, str(lines)))

    for status, seen in (('mismatch', 9_999_000), ('unread', None)):
        bot, lines = new_bot()
        bot.wait_result = lambda *a, **k: (status, IMG, seen)
        bot.confirm('buy', 0, 10_000_000, 9_816_000, lambda im: True, 'buy_covenant', name='Covenant')
        results.append((f'mua xong, dòng đã bán, số vàng {status}: chạy tiếp với 9,816,000',
                        bot.stats.gold == bot.expected[0] == 9_816_000 and bot.stats.number_errors == 1, str(lines)))
    for status in ('timeout', 'connection'):
        bot, lines = new_bot()
        bot.wait_result = lambda *a, **k: (status, IMG, None)
        try:
            bot.confirm('buy', 0, 10_000_000, 9_816_000, lambda im: True, 'buy_covenant', name='Covenant')
            stopped = False
        except e7bot.BotError:
            stopped = True
        results.append((f'không thấy dòng đã bán ({status}): vẫn dừng', stopped, str(lines)))

    for end, wanted in (('bottom', ('timeout', 'timeout', 'ok', 'timeout')), ('top', ('mismatch', 'unread', 'ok', 'ok'))):
        got = []
        for expected, seen in ((9_816_000, 10_000_000), (9_816_000, None), (9_816_000, 9_816_000), (None, None)):
            bot, lines = new_bot()
            bot.vision = types.SimpleNamespace(is_shop=lambda im: True, is_shop_covered=lambda im: False, list_position=lambda im: 'top',
                                               read_resource=lambda im, which, accept=None: seen)
            got.append(bot.wait_result(0, expected, lambda im: True, timeout=3.0, before=10_000_000,
                                       proven=lambda im: bot.vision.list_position(im) == end)[0])
        results.append((f'mua ở {end}, shop hiện lại ở top: số không khớp chỉ được bỏ qua khi còn đúng đầu danh sách',
                        tuple(got) == wanted, str(got)))

    temp_logs()
    out = {}
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None,
                        on_finish=lambda reason: out.setdefault('reason', reason))
    bot.vision.read_resource = lambda img, which, expected=None: None
    waits = e7bot.READ_WAIT, e7bot.READ_WAIT_AGAIN
    e7bot.READ_WAIT = e7bot.READ_WAIT_AGAIN = 0.1
    try:
        started = time.time()
        bot._run()
    finally:
        e7bot.READ_WAIT, e7bot.READ_WAIT_AGAIN = waits
    results.append(('cả lượt không đọc được số nào: vẫn bấm Buy dòng còn hàng', win.clicks[:1] == [(e7bot.BUY_BTN_X, 231)]
                    and bot.stats.number_errors >= 2, f'{win.clicks} {out} {time.time() - started:.1f}s'))

    runs = app.report_runs()
    clean = os.path.join(e7bot.LOGS, 'run_20200101_000000.log')
    with open(clean, 'w', encoding='utf-8') as f:
        f.write('Gold: number-error\n')
    old = os.path.join(e7bot.LOGS, 'run_20200102_000000.log')
    with open(old, 'w', encoding='utf-8') as f:
        f.write('[05:12:33] (trace) number-error which=0 seen=None expected=5\n')
    results.append(('đọc được dòng lỗi số của log cũ', app.has_number_errors(old), ''))
    results.append(('lượt có lỗi số được chọn để báo lỗi', bool(runs) and runs[0].failed and app.has_number_errors(bot.logfile)
                    and not app.has_number_errors(clean) and not app.has_number_errors(None), str([vars(r) for r in runs])))

    asked = []
    keep = app.report.ask_after_error
    app.report.ask_after_error = lambda *a: asked.append(a[-1])
    try:
        for n, failed in ((0, False), (3, False), (3, True)):
            fake = Finished(e7bot.Stats(number_errors=n), failed)
            app.App.finish(fake)
    finally:
        app.report.ask_after_error = keep
    results.append(('chạy xong: chỉ mời báo lỗi khi có lỗi số; lượt lỗi thì hỏi về lỗi đó',
                    asked == [i18n.t('ask_number_errors', n=3), 'stopped'], str(asked)))
    return report(results)


class Quiet:
    def __getattr__(self, name):
        return lambda *a, **k: None


class Finished:
    run_state = 'running'
    root = skin = report_ctx = hub = None
    start_btn = scan_btn = stop_btn = pause_btn = Quiet()

    def __init__(self, stats, failed):
        self.bot = types.SimpleNamespace(stats=stats, failed=failed)
        self.sound_var = types.SimpleNamespace(get=lambda: False)
        self.skin = types.SimpleNamespace(colors={})
        self.root = types.SimpleNamespace(winfo_id=lambda: 0)

    def reason_text(self):
        return 'stopped'

    def __getattr__(self, name):
        return lambda *a, **k: None


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
