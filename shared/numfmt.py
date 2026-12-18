"""Cách ghi số và phần trăm trên giao diện của mọi tool, cả tiếng Anh lẫn tiếng Việt: theo kiểu của game,
35,382 và 4.2%, không có dấu cách trước % (Đại ca 07/12: thống nhất một kiểu cho cả bộ tool).
README tiếng Việt vẫn viết số kiểu Việt trong câu văn; chỉ chỗ trích chữ trên giao diện thì chép đúng như giao diện.
Đọc số người dùng gõ vào ô nhập (parse_number) cũng ở đây, chung cho Secret Shop (app.py và planner.py)."""
import re

UNITS = (('B', 10 ** 9), ('M', 10 ** 6), ('K', 10 ** 3))      # đơn vị rút gọn, lớn trước
NO_DATA = '—'       # thẻ số / ô điểm chưa có dữ liệu (trước khi chạy), một kiểu cho mọi tool; số 0 thật vẫn ghi "0"


def number(n):
    """35382 -> '35,382' (làm tròn tới số nguyên)."""
    return f'{round(n):,}'


def compact_number(n):
    """Return a short non-negative integer display and whether it was rounded.
    Round first; if the rounded value reaches 1000 of the unit and a larger unit exists, use the larger unit
    (999,950,000 -> '1B', not '1000M'). Android core.text.NumFmt.compactNumber does the same."""
    if n < 1_000_000:
        return number(n), False
    for i, (suffix, unit) in enumerate(UNITS):
        if n >= unit:
            tenths = (n * 10 + unit // 2) // unit
            if tenths >= 10_000 and i > 0:
                suffix, unit = UNITS[i - 1]
                tenths = (n * 10 + unit // 2) // unit
            whole, fraction = divmod(tenths, 10)
            decimal = f'.{fraction}' if fraction else ''
            return f'{whole}{decimal}{suffix}', tenths * unit != n * 10


def percent(p, digits=0):
    """Xác suất p (0..1) -> '73%' (digits=1: '73.5%'). 0% và 100% chỉ có nghĩa là chắc chắn: p > 0 mà làm tròn ra 0
    thì ghi '<1%' ('<0.1%'), p < 1 mà làm tròn ra 100 thì ghi '>99%' ('>99.9%'). Quyết định theo chữ đã làm tròn,
    nên 0.005 (làm tròn thành '0%') cũng ra '<1%'."""
    text = f'{p:.{digits}%}'
    step = 10 ** -digits
    if p > 0 and float(text[:-1]) == 0:
        return f'<{step:g}%'
    if p < 1 and float(text[:-1]) == 100:
        return f'>{100 - step:.{digits}f}%'
    return text


def rate(p):
    """Tỉ lệ nhỏ, tối đa 2 chữ số thập phân: 0.042 -> '4.2%', 0.0074 -> '0.74%', 0.48 -> '48%'."""
    return f'{p * 100:.2f}'.rstrip('0').rstrip('.') + '%'


def parse_number(text, units=True):
    """'' -> 0 (không giới hạn); '1000' / '1,000' / '1.000' / '1 000' -> 1000;
    có đơn vị K / M / B (chỉ khi `units`; dấu . hoặc , trước đơn vị là phần thập phân, tối đa 3 chữ số):
    '500k' -> 500000, '1.5M' / '1,5M' -> 1500000, '1.234M' -> 1234000;
    còn lại (chữ, số lẻ không đơn vị như '1.5', nhóm sai như '1,00') -> None (không hợp lệ)."""
    s = text.strip()
    if not s:
        return 0
    if re.fullmatch(r'\d+|\d{1,3}([,. ]\d{3})+', s):
        return int(re.sub(r'[,. ]', '', s))
    m = re.fullmatch(r'(\d+(?:[.,]\d{1,3})?)\s*([kmbKMB])', s) if units else None
    if m:
        return int(round(float(m.group(1).replace(',', '.')) * dict(UNITS)[m.group(2).upper()]))
    return None
