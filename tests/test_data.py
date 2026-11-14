"""Thư mục dữ liệu: chép settings.json + logs/ của bản cũ sang chỗ mới một lần, không ghi đè, không xoá bản cũ;
đọc lịch sử (kể cả file cũ chưa có cột Friendship)."""
import csv
import os
import sys
import tempfile

from _common import e7bot, report


def main():
    results = []
    old, new = tempfile.mkdtemp(), os.path.join(tempfile.mkdtemp(), 'E7SecretShop')
    with open(os.path.join(old, 'settings.json'), 'w') as f:
        f.write('{"theme": "dark"}')
    os.makedirs(os.path.join(old, 'logs'))
    with open(os.path.join(old, 'logs', 'history.csv'), 'w') as f:
        f.write('x\n')
    copied = e7bot.migrate_data(old, new)
    results.append(('chép settings.json + logs/ sang chỗ mới', copied == ['settings.json', 'logs']
                    and open(os.path.join(new, 'settings.json')).read() == '{"theme": "dark"}'
                    and os.path.isfile(os.path.join(new, 'logs', 'history.csv')), str(copied)))
    results.append(('bản cũ vẫn còn nguyên', os.path.isfile(os.path.join(old, 'settings.json')), ''))

    with open(os.path.join(old, 'settings.json'), 'w') as f:
        f.write('{"theme": "light"}')
    copied = e7bot.migrate_data(old, new)
    results.append(('chạy lại -> không ghi đè cài đặt mới', copied == []
                    and open(os.path.join(new, 'settings.json')).read() == '{"theme": "dark"}', str(copied)))
    results.append(('cùng một thư mục -> không làm gì', e7bot.migrate_data(old, old) == [], ''))
    results.append(('mặc định dùng %LOCALAPPDATA%\\E7SecretShop',
                    e7bot.DATA == os.path.join(os.environ['LOCALAPPDATA'], 'E7SecretShop'), e7bot.DATA))

    logs = tempfile.mkdtemp()
    e7bot.LOGS = logs
    results.append(('chưa có lịch sử -> danh sách rỗng', e7bot.read_history() == [], ''))
    with open(os.path.join(logs, 'history.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['Bắt đầu', 'Phút', 'Refresh', 'Sky', 'Vàng', 'Covenant', 'Mystic', 'Lý do'])     # file cũ: 8 cột
        w.writerow(['2026-11-13 10:00:00', '1.0', '5', '15', '0', '0', '0', 'cũ'])
        w.writerow(['2026-11-14 10:00:00', '2.0', '10', '30', '18000', '0', '0', '1', 'mới'])
    rows = e7bot.read_history()
    results.append(('đọc lịch sử: mới nhất trước, file cũ thêm cột Friendship trống',
                    [r[-1] for r in rows] == ['mới', 'cũ'] and rows[1][7] == '' and len(rows[1]) == 9, str(rows)))
    with open(os.path.join(logs, 'history.csv'), 'w', newline='', encoding='cp1252') as f:   # Excel lưu lại kiểu ANSI
        w = csv.writer(f)
        w.writerow(['h'] * 9)
        w.writerow(['2026-11-14 10:00:00', '2.0', '10', '30', '18000', '0', '0', '1', 'Lý do: café'])
    try:
        rows = e7bot.read_history()
        outcome = f'{len(rows)} dòng'
    except Exception as e:
        rows, outcome = None, repr(e)
    results.append(('history.csv không phải UTF-8 -> vẫn đọc được, không lỗi', rows is not None and len(rows) == 1,
                    outcome))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
