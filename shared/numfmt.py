"""Cách ghi số và phần trăm trên giao diện của mọi tool, cả tiếng Anh lẫn tiếng Việt: theo kiểu của game,
35,382 và 4.2%, không có dấu cách trước % (Đại ca 07/12: thống nhất một kiểu cho cả bộ tool).
README tiếng Việt vẫn viết số kiểu Việt trong câu văn; chỉ chỗ trích chữ trên giao diện thì chép đúng như giao diện."""


def number(n):
    """35382 -> '35,382' (làm tròn tới số nguyên)."""
    return f'{round(n):,}'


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
