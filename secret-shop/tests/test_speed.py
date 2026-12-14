"""Thời gian từ lúc bắt đầu cuộn (danh sách đã ở đầu, có Friendship Points) tới lúc bấm Buy."""
import statistics
import sys
import time

from _common import Done, FakeWindow, e7bot, report, temp_logs

LIMIT = 0.5      # giây (đo 14/11/2026: 0.25 s)


def once():
    temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_fp_960x540.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png', start='top')
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None)
    marks = {}
    orig = bot.scroll_list

    def timed(*a, **k):
        marks.setdefault('start', time.perf_counter())
        return orig(*a, **k)
    bot.scroll_list = timed

    def click(x, y):
        marks['click'] = time.perf_counter()
        raise Done()
    win.click = click
    bot._run()
    return marks['click'] - marks['start']


def main():
    median = statistics.median(once() for _ in range(5))
    return report([(f'tới lúc bấm Buy < {LIMIT}s', median < LIMIT, f'trung vị {median:.2f}s')])


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
