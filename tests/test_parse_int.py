"""Ô nhập giới hạn: số có dấu phân cách hàng nghìn, đơn vị K / M / B; số lẻ không đơn vị / chữ không hợp lệ.
Dạng rút gọn (compact) đọc lại phải ra đúng số cũ."""
import sys

from _common import report
from app import compact, parse_int

CASES = {'': 0, '100': 100, '1,000': 1000, '1.000': 1000, '1 000': 1000, '12,345,678': 12345678, ' 300 ': 300,
         '500k': 500_000, '500K': 500_000, '1.5M': 1_500_000, '1,5m': 1_500_000, '2.25m': 2_250_000,
         '1.234M': 1_234_000, '2b': 2_000_000_000, '3 M': 3_000_000,
         '1.5': None, '1,00': None, 'abc': None, '-5': None, '1,000.5': None, '1.2345M': None, 'k': None}
COMPACT = {0: '', 999: '999', 184_000: '184K', 1_500_000: '1.5M', 1_234_000: '1.234M', 1_234_567: '1,234,567',
           1_234_500: '1,234,500', 250_000_000: '250M', 1_000_000_000: '1B'}


def main():
    results = [(f'{text!r} -> {want}', parse_int(text) == want, f'được {parse_int(text)}')
               for text, want in CASES.items()]
    results += [(f'rút gọn {n:,} -> {want!r}', compact(n) == want and parse_int(compact(n)) == n,
                 f'được {compact(n)!r}') for n, want in COMPACT.items()]
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
