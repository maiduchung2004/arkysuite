"""Ước tính tiến độ / thời gian còn lại theo giới hạn sẽ chạm trước."""
import sys
import time

from _common import e7bot, report

L = e7bot.Limits


def stats(refreshes=0, elapsed=0.0, skystone=None):
    s = e7bot.Stats(refreshes=refreshes, skystone=skystone)
    s.start = time.time() - elapsed
    return s


def close(a, b):
    return a is not None and abs(a - b) < 0.5


def main():
    cases = []
    f, eta, total = e7bot.run_estimate(stats(4, 40), L(max_refreshes=10))
    cases.append(('Refresh tối đa 10, xong 4 trong 40s -> 40%, còn ~60s', close(f * 100, 40) and close(eta, 60)
                  and total == 10, f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(0, 5, skystone=9), L(max_refreshes=10))
    cases.append(('Refresh tối đa 10 nhưng Skystone chỉ đủ 3 lần -> 3 lần, chưa refresh -> chưa ước tính được giờ',
                  total == 3 and f == 0 and eta is None, f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(2, 20, skystone=15), L())
    cases.append(('Skystone còn 15 -> thêm 5 lần (tổng 7)', total == 7 and close(eta, 50), f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(3, 30), L())
    cases.append(('Không giới hạn -> không ước tính', (f, eta, total) == (None, None, None), f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(0, 1, skystone=2), L())
    cases.append(('Skystone < 3 -> 0 lần, xong 100%', total == 0 and f == 1.0, f'{f} {eta} {total}'))
    # Dừng sau (phút): cùng đồng hồ với time_up() (s.elapsed()), chạm trước thì quyết định phần xong và giờ còn lại
    f, eta, total = e7bot.run_estimate(stats(50, 300), L(max_refreshes=1000, max_minutes=10))
    cases.append(('Refresh 1000 + Dừng sau 10 phút, 5 phút xong 50 -> 50%, còn ~300s (giờ chạm trước)',
                  close(f * 100, 50) and close(eta, 300) and total == 1000, f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(8, 80), L(max_refreshes=10, max_minutes=10))
    cases.append(('Refresh 10 + Dừng sau 10 phút, xong 8 trong 80s -> 80%, còn ~20s (refresh chạm trước)',
                  close(f * 100, 80) and close(eta, 20) and total == 10, f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(0, 120), L(max_minutes=10))
    cases.append(('Chỉ Dừng sau 10 phút, 2 phút chưa refresh -> 20%, còn ~480s, không có tổng refresh',
                  close(f * 100, 20) and close(eta, 480) and total is None, f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(3, 700), L(max_minutes=10))
    cases.append(('Quá giờ -> 100%, còn 0s', f == 1.0 and eta == 0.0, f'{f} {eta} {total}'))
    s = stats(0, 400)
    s.paused_secs = 280.0
    f, eta, total = e7bot.run_estimate(s, L(max_minutes=10))
    cases.append(('Tạm dừng không tính: 400s trôi qua, dừng 280s -> 20%, còn ~480s',
                  close(f * 100, 20) and close(eta, 480), f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(3, 30), L(max_minutes=0))
    cases.append(('Dừng sau 0 (tắt) -> như không giới hạn', (f, eta, total) == (None, None, None),
                  f'{f} {eta} {total}'))
    return report(cases)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
