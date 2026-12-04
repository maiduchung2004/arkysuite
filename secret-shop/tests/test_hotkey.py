"""Phím tắt dừng: đọc tổ hợp phím từ Tk, kiểm tra hợp lệ, hiển thị."""
import sys

from _common import report
import app

CTRL, ALT, SHIFT = 0x4, 0x20000, 0x1
EVENTS = [(('s', CTRL | ALT), 'ctrl+alt+s'), (('S', CTRL | SHIFT), 'ctrl+shift+s'), (('F8', 0), 'f8'),
          (('Pause', 0), 'pause'), (('Scroll_Lock', 0), 'scroll lock'), (('grave', ALT), 'alt+`'),
          (('Control_L', CTRL), None), (('Alt_L', ALT), None), (('semicolon', CTRL), ''), (('s', CTRL | 0x8), 'ctrl+s')]
VALID = {'ctrl+alt+s': True, 'f8': True, 'pause': False, 'ctrl+pause': True, 'scroll lock': True, 'alt+`': True, 's': False,
         'shift+s': False, 'space': False, 'f24': True}
TEXT = {'ctrl+alt+s': 'Ctrl+Alt+S', 'f8': 'F8', 'scroll lock': 'Scroll Lock', 'alt+`': 'Alt+`'}


def main():
    results = [(f'{k} + {s:#x} -> {want!r}', app.hotkey_from_event(k, s) == want, repr(app.hotkey_from_event(k, s)))
               for (k, s), want in EVENTS]
    results += [(f'hợp lệ({name}) = {want}', app.hotkey_ok(name) == want, '') for name, want in VALID.items()]
    results += [(f'hiển thị {name} -> {want}', app.hotkey_text(name) == want, app.hotkey_text(name))
                for name, want in TEXT.items()]
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
