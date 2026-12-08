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
    results.append(('mặc định dùng %LOCALAPPDATA%\\Arkysuite\\secret-shop',
                    e7bot.DATA == os.path.join(os.environ['LOCALAPPDATA'], 'Arkysuite', 'secret-shop')
                    and e7bot.OLD_DATA == os.path.join(os.environ['LOCALAPPDATA'], 'E7SecretShop'), e7bot.DATA))

    # %LOCALAPPDATA%\E7SecretShop (đến 2.3.0) -> DATA: dời cả thư mục, xoá thư mục cũ đã trống
    def make_old(theme):
        old = os.path.join(tempfile.mkdtemp(), 'E7SecretShop')
        os.makedirs(os.path.join(old, 'logs'))
        os.makedirs(os.path.join(old, 'reports'))
        with open(os.path.join(old, 'settings.json'), 'w') as f:
            f.write('{"theme": "%s"}' % theme)
        with open(os.path.join(old, 'logs', 'history.csv'), 'w') as f:
            f.write('x\n')
        with open(os.path.join(old, 'reports', 'r.zip'), 'w') as f:
            f.write('z')
        return old

    old, new = make_old('dark'), os.path.join(tempfile.mkdtemp(), 'Arkysuite', 'secret-shop')
    moved = e7bot.move_old_data(old, new)
    results.append(('E7SecretShop -> chỗ mới: dời hết, xoá thư mục cũ', moved and not os.path.exists(old)
                    and open(os.path.join(new, 'settings.json')).read() == '{"theme": "dark"}'
                    and os.path.isfile(os.path.join(new, 'logs', 'history.csv'))
                    and os.path.isfile(os.path.join(new, 'reports', 'r.zip')), str(sorted(os.listdir(new)))))
    results.append(('không còn thư mục cũ -> không làm gì', e7bot.move_old_data(old, new) is False, ''))

    old = make_old('light')
    os.remove(os.path.join(new, 'logs', 'history.csv'))
    os.rmdir(os.path.join(new, 'logs'))
    moved = e7bot.move_old_data(old, new)
    results.append(('chỗ mới đã có cài đặt -> không ghi đè, chỉ dời mục còn thiếu, giữ bản cũ',
                    moved and open(os.path.join(new, 'settings.json')).read() == '{"theme": "dark"}'
                    and os.path.isfile(os.path.join(new, 'logs', 'history.csv'))
                    and os.path.isfile(os.path.join(old, 'settings.json')), str(sorted(os.listdir(old)))))

    old, new = make_old('dark'), os.path.join(tempfile.mkdtemp(), 'secret-shop')
    real_rename = os.rename

    def busy(src, dst):                     # file đang mở: không đổi tên được ra khỏi thư mục cũ
        if os.path.normcase(os.path.abspath(src)).startswith(os.path.normcase(os.path.abspath(old))):
            raise PermissionError(32, 'in use')
        return real_rename(src, dst)
    os.rename = busy
    try:
        moved = e7bot.move_old_data(old, new)
    finally:
        os.rename = real_rename
    results.append(('không dời được (file đang mở) -> chép sang, giữ bản cũ, không để lại .part',
                    moved and open(os.path.join(new, 'settings.json')).read() == '{"theme": "dark"}'
                    and os.path.isfile(os.path.join(new, 'logs', 'history.csv'))
                    and os.path.isfile(os.path.join(old, 'settings.json'))
                    and not [n for n in os.listdir(new) if n.endswith('.part')], str(sorted(os.listdir(new)))))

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
