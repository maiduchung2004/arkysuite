"""Nhóm A: giữ máy không ngủ khi chạy, phát hiện nhiều cửa sổ game, Tạm dừng / Chạy tiếp, thống kê tích luỹ,
dòng tổng kết khi kết thúc. Không đụng tới game thật."""
import ctypes
import sys
import time
import tkinter as tk

from _common import FakeWindow, e7bot, report, temp_logs
import i18n


def main():
    results = []
    i18n.set_language('en')

    # ---- giữ máy không ngủ: bật khi bắt đầu chạy, tắt khi xong
    calls = []
    kernel32 = ctypes.windll.kernel32
    real = kernel32.SetThreadExecutionState
    kernel32.SetThreadExecutionState = lambda flags: calls.append(flags) or 1
    try:
        temp_logs()
        bot = e7bot.ShopBot(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'), e7bot.Limits(), {}, log=lambda *a: None)
        bot._run()                      # không có vật phẩm nào -> dừng ngay
    finally:
        kernel32.SetThreadExecutionState = real
    results.append(('chạy: bật chống ngủ (ES_CONTINUOUS|SYSTEM|DISPLAY), xong: tắt (ES_CONTINUOUS)',
                    calls == [0x80000003, 0x80000000], [hex(c) for c in calls]))

    # ---- nhiều cửa sổ game: đếm đúng số cửa sổ cùng tên
    root = tk.Tk()
    root.withdraw()
    wins = [tk.Toplevel(root) for _ in range(2)]
    for w in wins:
        w.title('E7 multi-window test')
        w.geometry('200x100+30000+30000')
    root.update()
    finder = e7bot.GameWindow(title='E7 multi-window test')
    finder.find()
    two = finder.count
    wins[1].destroy()
    root.update()
    finder.find()
    results.append(('2 cửa sổ cùng tên -> count 2; đóng 1 -> count 1', (two, finder.count) == (2, 1),
                    f'{two} -> {finder.count}'))
    root.destroy()

    # ---- Tạm dừng / Chạy tiếp: dừng ở điểm an toàn, không tính thời gian tạm dừng, đọc lại số sau khi chạy tiếp
    temp_logs()
    win = FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png')
    logs = []
    out = {}
    bot = e7bot.ShopBot(win, e7bot.Limits(), {'friendship': True}, log=lambda m, level='info': logs.append(m),
                        on_finish=lambda r: out.setdefault('reason', r))
    bot.pause()
    bot.start()
    deadline = time.time() + 5
    while bot.stats.status != 'paused' and time.time() < deadline:
        time.sleep(0.05)
    paused_ok = bot.stats.status == 'paused' and not win.clicks
    time.sleep(1.5)
    elapsed_paused = bot.stats.elapsed()
    bot.expected = {0: 1, 1: 1}         # giả sử người dùng đã tiêu tài nguyên lúc tạm dừng
    bot.resume()
    bot.thread.join(15)                 # chạy tiếp -> quét -> bấm Refresh -> FakeWindow dừng (Done)
    resumed = any('Resumed' in m for m in logs)
    results.append(('bấm Tạm dừng -> dừng ở đầu vòng quét, không bấm gì', paused_ok, str(bot.stats.status)))
    results.append(('thời gian tạm dừng không tính vào thời gian chạy', elapsed_paused < 1.2,
                    f'elapsed {elapsed_paused:.1f}s sau 1.5s tạm dừng'))
    results.append(('chạy tiếp -> đọc lại vàng / Skystone (không báo "bị trừ thêm"), chạy tới lúc bấm Refresh',
                    resumed and win.clicks == [e7bot.REFRESH_BTN] and 'lower than the expected' not in out['reason'],
                    out.get('reason', '')[:80]))

    temp_logs()
    out = {}
    bot = e7bot.ShopBot(FakeWindow('epic_seven_1.0.1053/shop_top_after_refresh_1920x1080.png', 'epic_seven_1.0.1053/shop_bottom_960x540.png'), e7bot.Limits(), {'friendship': True},
                        log=lambda *a: None, on_finish=lambda r: out.setdefault('reason', r))
    bot.pause()
    bot.start()
    time.sleep(1.0)
    bot.stop()
    bot.thread.join(5)
    results.append(('bấm Dừng khi đang tạm dừng -> dừng theo yêu cầu, không phải lỗi',
                    out.get('reason') == i18n.t('stop_user') and not bot.failed, out.get('reason')))

    # ---- dòng tổng kết khi kết thúc
    results.append(('kết thúc -> có dòng tổng kết (refresh, Skystone, vàng, từng món, thời gian)',
                    any(m.split('] ', 1)[-1].startswith('Summary: 0 refreshes · 0 Skystone · 0 gold · Covenant 0')
                        for m in logs), next((m for m in logs if 'Summary' in m), '')))

    # ---- thống kê tích luỹ
    rows = [['2026-11-14 10:00:00', '1.0', '10', '30', '18000', '0', '0', '1', 'x'],
            ['2026-11-14 11:00:00', '5.1', '69', '207', '464000', '1', '1', '0', 'y'],
            ['2026-11-13 09:00:00', '0.4', '3', '9', '', '1', '0', '', 'cũ']]
    T = e7bot.history_totals(rows)
    results.append(('tổng lịch sử (ô trống tính 0)', T == {'runs': 3, 'refresh': 82, 'sky': 246, 'gold': 482000,
                                                         'covenant': 2, 'mystic': 1, 'friendship': 1}, str(T)))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
