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
    f, eta, total = e7bot.run_estimate(stats(0, 5), L(skystone_budget=30))
    cases.append(('Skystone tối đa 30 -> 10 lần, chưa refresh -> chưa ước tính được giờ', total == 10 and f == 0
                  and eta is None, f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(2, 20, skystone=20), L(skystone_reserve=5))
    cases.append(('Skystone còn 20, giữ lại 5 -> thêm 5 lần (tổng 7)', total == 7 and close(eta, 50),
                  f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(0, 30), L(max_minutes=1))
    cases.append(('Chạy tối đa 1 phút, đã 30s -> 50%, còn 30s', close(f * 100, 50) and close(eta, 30),
                  f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(1, 30), L(max_refreshes=10, max_minutes=1))
    cases.append(('Hết giờ trước hết lượt -> theo thời gian', close(eta, 30) and close(f * 100, 50),
                  f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(3, 30), L())
    cases.append(('Không giới hạn -> không ước tính', (f, eta, total) == (None, None, None), f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(0, 5), L(max_refreshes=10, max_minutes=60))
    cases.append(('Có cả 2 giới hạn, chưa refresh -> chưa ước tính (không lấy 60 phút)', eta is None and f == 0,
                  f'{f} {eta} {total}'))
    f, eta, total = e7bot.run_estimate(stats(0, 1), L(skystone_budget=2))
    cases.append(('Ngân sách < 3 Skystone -> 0 lần, xong 100%', total == 0 and f == 1.0, f'{f} {eta} {total}'))
    return report(cases)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
