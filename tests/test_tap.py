"""Nhịp / vị trí click ngẫu nhiên: tắt thì bấm đúng điểm, bật thì lệch trong giới hạn và nghỉ trong khoảng đã định."""
import sys
import time

from _common import FakeWindow, e7bot, report, temp_logs


def clicks(tap_delay, tap_offset, n):
    temp_logs()
    win = FakeWindow('shop_friendship.png', 'shop_fp_sold.png')
    out = []
    win.click = lambda x, y, hold=e7bot.CLICK_HOLD: out.append((x, y, hold, time.perf_counter()))
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda *a: None,
                        tap_delay=tap_delay, tap_offset=tap_offset)
    starts = []
    for _ in range(n):
        starts.append(time.perf_counter())
        bot.click(500, 300)
    return out, starts


def main():
    results = []
    out, _ = clicks(False, False, 20)
    results.append(('mặc định tắt -> bấm đúng điểm, giữ chuột cố định',
                    all((x, y, h) == (500, 300, e7bot.CLICK_HOLD) for x, y, h, _ in out), ''))

    out, _ = clicks(False, True, 300)
    dx = [x - 500 for x, _, _, _ in out]
    dy = [y - 300 for _, y, _, _ in out]
    ox, oy = e7bot.TAP_OFFSET
    results.append(('vị trí ngẫu nhiên -> luôn trong ±(10, 5)',
                    max(map(abs, dx)) <= ox and max(map(abs, dy)) <= oy, f'x {min(dx):.1f}..{max(dx):.1f}, '
                                                                         f'y {min(dy):.1f}..{max(dy):.1f}'))
    results.append(('vị trí ngẫu nhiên -> thật sự thay đổi', len({(round(x), round(y)) for x, y, _, _ in out}) > 20,
                    ''))

    out, starts = clicks(True, False, 15)
    waits = [c[3] - s for c, s in zip(out, starts)]
    holds = [h for _, _, h, _ in out]
    lo, hi = e7bot.TAP_DELAY
    # mỗi lần bấm còn tốn ~17ms chụp màn hình giả (FakeWindow.capture)
    results.append(('nhịp ngẫu nhiên -> nghỉ trong khoảng 0.10-0.30s trước mỗi click',
                    all(lo <= w <= hi + 0.1 for w in waits) and max(waits) - min(waits) > 0.03,
                    f'{min(waits):.2f}..{max(waits):.2f}s'))
    results.append(('nhịp ngẫu nhiên -> thời gian giữ chuột trong khoảng 0.09-0.16s',
                    all(e7bot.TAP_HOLD[0] <= h <= e7bot.TAP_HOLD[1] for h in holds), ''))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
