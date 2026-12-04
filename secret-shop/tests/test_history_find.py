"""Review 30/11 mục 4 và 5: history.csv bị Excel lưu lại kiểu ANSI / đang mở (bị khoá ghi) vẫn không mất dòng nào;
nút Tìm cửa sổ bị khoá khi bot đang chạy và không đổi cửa sổ bot đang điều khiển."""
import os
import sys

import win32con
import win32file

from _common import e7bot, report, temp_logs, ui_data

HEADER = ['Bắt đầu', 'Phút', 'Refresh', 'Skystone', 'Vàng', 'Covenant', 'Mystic', 'Friendship', 'Lý do dừng']


def bot_with(reason_logs, refreshes):
    bot = e7bot.ShopBot.__new__(e7bot.ShopBot)
    bot.stats = e7bot.Stats()
    bot.stats.refreshes = refreshes
    bot.log = lambda m, level='info': reason_logs.append(m)
    return bot


def lock(path):
    """Mở file như Excel: người khác chỉ được đọc, không được ghi / thay thế."""
    return win32file.CreateFile(path, win32con.GENERIC_READ, win32file.FILE_SHARE_READ, None,
                                win32con.OPEN_EXISTING, 0, None)


def main():
    results = []
    logs = temp_logs()
    path = os.path.join(logs, 'history.csv')
    pending = os.path.join(logs, e7bot.HISTORY_PENDING)

    # Excel lưu lại kiểu ANSI (tiếng Việt không có dấu thì cp1252 vẫn lưu được; chữ có dấu thành ?)
    with open(path, 'w', newline='', encoding='cp1252', errors='replace') as f:
        f.write(','.join(HEADER) + '\r\n2026-11-19 01:05:41,31.8,293,879,8092000,20,2,214,Café stop\r\n')
    msgs = []
    try:
        bot_with(msgs, 30).write_history('Reached 30 refreshes.')
        error = None
    except Exception as e:      # noqa: BLE001 - test ghi lại mọi lỗi
        error = repr(e)
    raw = open(path, 'rb').read()
    try:
        raw.decode('utf-8-sig')
        utf8 = True
    except UnicodeDecodeError:
        utf8 = False
    rows = e7bot.read_history()
    results.append(('history.csv bị Excel lưu kiểu ANSI -> vẫn ghi được, cả file thành UTF-8, giữ dòng cũ',
                    error is None and utf8 and raw.startswith(b'\xef\xbb\xbf') and len(rows) == 2
                    and rows[1][8] == 'Café stop' and rows[0][2] == '30', f'{error}, {rows}'))
    results.append(('ghi lại cả file qua file tạm, không để lại .tmp', not os.path.exists(path + '.tmp'), ''))

    # dòng cuối không có xuống dòng -> dòng mới không bị dính vào
    with open(path, 'rb+') as f:
        f.seek(-2, os.SEEK_END)
        f.truncate()
    bot_with(msgs, 31).write_history('ok')
    rows = e7bot.read_history()
    results.append(('dòng cuối thiếu xuống dòng -> dòng mới vẫn là một dòng riêng',
                    len(rows) == 3 and rows[0][2] == '31', str([r[2] for r in rows])))

    # file đang mở trong Excel (bị khoá ghi) -> lưu tạm, đọc lịch sử vẫn thấy, lần sau chép vào history.csv
    h = lock(path)
    try:
        msgs.clear()
        bot_with(msgs, 32).write_history('locked 1')
        bot_with(msgs, 33).write_history('locked 2')
        rows = e7bot.read_history()
        results.append(('history.csv đang bị khoá -> 2 lần chạy lưu tạm, có báo trong log, tab Lịch sử vẫn thấy',
                        os.path.exists(pending) and len(msgs) == 2 and e7bot.HISTORY_PENDING in msgs[0]
                        and [r[2] for r in rows[:2]] == ['33', '32'], f'{msgs[:1]}, {[r[2] for r in rows]}'))
    finally:
        h.Close()
    bot_with(msgs, 34).write_history('unlocked')
    rows = e7bot.read_history()
    results.append(('hết khoá -> lần sau chép các dòng tạm vào history.csv theo đúng thứ tự, xoá file tạm',
                    not os.path.exists(pending) and [r[2] for r in rows] == ['34', '33', '32', '31', '30', '293'],
                    str([r[2] for r in rows])))

    # file mới tinh
    os.remove(path)
    bot_with(msgs, 1).write_history('first')
    rows = e7bot.read_history()
    results.append(('chưa có history.csv -> tạo mới có dòng tiêu đề', len(rows) == 1 and rows[0][2] == '1', ''))

    # nút Tìm cửa sổ khi bot đang chạy
    import app
    ui_data()
    real_find = app.GameWindow.find
    calls = []
    app.GameWindow.find = lambda self: calls.append(1) or False      # không tìm cửa sổ game thật
    try:
        a = app.App()
        btns = [w for w, _ in a._settings_widgets if getattr(w, 'cget', None) and w.cget('text') == app.t('btn_find')]
        a.lock_settings(True)
        locked = bool(btns) and str(btns[0].cget('state')) == 'disabled'
        a.lock_settings(False)
        unlocked = bool(btns) and str(btns[0].cget('state')) == 'normal'
        results.append(('nút Tìm cửa sổ bị khoá khi đang chạy, mở lại khi dừng', locked and unlocked, str(len(btns))))
        calls.clear()
        a.bot = object()                # bot đang chạy
        a.window_found = True
        found = a.find_window()
        results.append(('đang chạy -> find_window không tìm lại cửa sổ', found is True and not calls, str(calls)))
        a.bot = None
        a.find_window()
        results.append(('đã dừng -> find_window tìm như cũ', calls == [1], str(calls)))
        a.root.destroy()
    finally:
        app.GameWindow.find = real_find
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
