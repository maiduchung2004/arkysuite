"""Review 30/11 mục 7 và 8: thời gian chạy đọc từ luồng giao diện trong lúc bot tạm dừng / chạy tiếp không lỗi, không
giật lùi; settings.json sai kiểu không làm tool không mở được; ghi settings.json hỏng giữa chừng không mất file cũ."""
import json
import os
import sys
import threading
import time

from _common import e7bot, report, ui_data


def main():
    results = []

    # 7. luồng bot bật / tắt tạm dừng liên tục, luồng giao diện đọc elapsed() liên tục
    s = e7bot.Stats()
    stop = threading.Event()

    def toggler():
        while not stop.is_set():
            s.begin_pause()
            s.end_pause()
    th = threading.Thread(target=toggler)
    th.start()
    errors, back, last, n = [], 0, s.elapsed(), 0
    end = time.time() + 1.5
    while time.time() < end:
        try:
            v = s.elapsed()
        except Exception as e:      # noqa: BLE001 - test ghi lại mọi lỗi
            errors.append(repr(e))
            continue
        if v < last - 1e-6:
            back += 1
        last, n = max(last, v), n + 1
    stop.set()
    th.join()
    results.append(('đọc thời gian chạy trong lúc tạm dừng / chạy tiếp liên tục -> không lỗi, không giật lùi',
                    not errors and back == 0 and n > 1000, f'{n} lần đọc, lỗi {errors[:1]}, giật lùi {back}'))
    s = e7bot.Stats()
    s.begin_pause()
    time.sleep(0.4)
    paused_view = s.elapsed()
    s.end_pause()
    results.append(('thời gian tạm dừng không tính vào thời gian chạy',
                    paused_view < 0.1 and s.elapsed() < 0.15 and s.pause_start is None,
                    f'{paused_view:.2f}s / {s.elapsed():.2f}s'))

    # 8. settings.json sai kiểu
    import app
    bad = {'limits': {'max_refreshes': '100', 'skystone_budget': 300, 'gold_budget': 2.5, 'max_mystic': -1},
           'targets': {'covenant': 'yes', 'mystic': False}, 'app_pos': [10], 'window_size': 'big',
           'tracker_pos': None, 'sound': 'on', 'tap_offset': True, 'hotkey': 5, 'theme': 'dark', 'limit_master': 7}
    clean = app.clean_settings(bad)
    want = {'limits': {'skystone_budget': 300}, 'targets': {'mystic': False}, 'tap_offset': True, 'theme': 'dark'}
    results.append(('giá trị sai kiểu bị bỏ (dùng mặc định), giá trị đúng giữ nguyên', clean == want, str(clean)))
    results.append(('settings.json không phải object -> coi như trống',
                    app.clean_settings([1, 2]) == {} and app.clean_settings(None) == {}, ''))

    real_find = app.GameWindow.find
    app.GameWindow.find = lambda self: False        # không tìm cửa sổ game thật
    try:
        data = ui_data(bad)
        try:
            a = app.App()
            a.root.update()
            opened = None
        except Exception as e:      # noqa: BLE001
            opened, a = repr(e), None
        results.append(('settings.json sai kiểu -> tool vẫn mở được', opened is None, str(opened)))

        # ghi hỏng giữa chừng: file cũ còn nguyên, không lẫn nửa file mới
        with open(app.SETTINGS, 'w', encoding='utf-8') as f:
            json.dump({'theme': 'dark', 'limits': {'max_refreshes': 7}}, f)
        before = open(app.SETTINGS, 'rb').read()
        real_dump = app.json.dump

        def broken(obj, f, **k):
            f.write('{"targets": {"cov')
            raise OSError(28, 'No space left on device')
        app.json.dump = broken
        try:
            a.save_settings()
        finally:
            app.json.dump = real_dump
        results.append(('ghi settings.json lỗi giữa chừng -> file cũ còn nguyên',
                        open(app.SETTINGS, 'rb').read() == before, ''))
        a.save_settings()
        saved = json.load(open(app.SETTINGS, encoding='utf-8'))
        results.append(('ghi bình thường -> file mới đầy đủ, không để lại file tạm',
                        isinstance(saved.get('limits'), dict) and not os.path.exists(app.SETTINGS + '.tmp')
                        and os.listdir(data).count('settings.json') == 1, str(sorted(saved)[:4])))
        a.root.destroy()
    finally:
        app.GameWindow.find = real_find
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
