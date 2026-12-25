"""UI numbers in EN and VI follow the game: 35,382 and 4.2% (no space before %). Vietnamese README prose uses
Vietnamese number style; quoted UI text is copied as shown."""
import re

UNITS = (('B', 10 ** 9), ('M', 10 ** 6), ('K', 10 ** 3))
NO_DATA = '—'


def number(n):
    return f'{round(n):,}'


def grouped(text):
    """A number saved as text in a history file, '128456' -> '128,456'; anything else unchanged."""
    return number(int(text)) if text.isdecimal() else text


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
    """0% and 100% mean certain only, decided on the rounded text: p > 0 rounding to 0 shows '<1%' ('<0.1%'),
    p < 1 rounding to 100 shows '>99%' ('>99.9%'). So 0.005, rounded to '0%', shows '<1%'."""
    text = f'{p:.{digits}%}'
    step = 10 ** -digits
    if p > 0 and float(text[:-1]) == 0:
        return f'<{step:g}%'
    if p < 1 and float(text[:-1]) == 100:
        return f'>{100 - step:.{digits}f}%'
    return text


def rate(p):
    return f'{p * 100:.2f}'.rstrip('0').rstrip('.') + '%'


def parse_number(text, units=True):
    """'' -> 0 (no limit); '1000' / '1,000' / '1.000' / '1 000' -> 1000; with `units`, K / M / B, where '.' or ','
    is a decimal (max 3 digits): '500k', '1.5M' / '1,5M'. Anything else ('1.5', '1,00') -> None (invalid)."""
    s = text.strip()
    if not s:
        return 0
    if re.fullmatch(r'\d+|\d{1,3}([,. ]\d{3})+', s):
        return int(re.sub(r'[,. ]', '', s))
    m = re.fullmatch(r'(\d+(?:[.,]\d{1,3})?)\s*([kmbKMB])', s) if units else None
    if m:
        return int(round(float(m.group(1).replace(',', '.')) * dict(UNITS)[m.group(2).upper()]))
    return None
