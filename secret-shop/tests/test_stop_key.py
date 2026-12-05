"""Phím tắt dừng mặc định Ctrl+Alt+End (Ctrl+Alt+S cũ trùng phím chụp màn hình của Zalo PC) và chữ nút Dừng khi phím
không đăng ký được. Phím tắt giả (không đăng ký phím thật), không đụng tới game."""
import sys

from _common import pump, report, ui_data
import app
import i18n
from hotkey import HotkeyTaken

class FreeKey:
    """Phím đăng ký được."""
    def __init__(self, name, callback):
        self.name = name

    def remove(self):
        pass


class TakenKey:
    """Chương trình khác đã giữ phím này."""
    def __init__(self, name, callback):
        raise HotkeyTaken('this key is already used by another program')


def open_app(settings, key):
    ui_data({'language': 'en', **settings})
    app.App.setup_hotkey = app.App.real_setup_hotkey     # ui_data tắt hàm này; ở đây cần hàm thật với phím giả
    app.Hotkey = key
    a = app.App()
    pump(a.root)
    a.show_actions(True)                       # nút Dừng chỉ hiện khi đang chạy
    return a


def main():
    results = []
    real_find, real_hotkey = app.GameWindow.find, app.Hotkey
    app.GameWindow.find = lambda self: False   # không bao giờ tìm cửa sổ game thật
    try:
        return check(results)
    finally:
        app.GameWindow.find, app.Hotkey = real_find, real_hotkey


def check(results):
    for saved, want in (({'hotkey': 'ctrl+alt+s'}, 'ctrl+alt+end'), ({}, 'ctrl+alt+end'), ({'hotkey': 'f9'}, 'f9')):
        a = open_app(saved, FreeKey)
        results.append((f'cài đặt {saved or "trống"} -> phím {want}, nút ghi phím', a.hotkey == want
                        and a.stop_btn.cget('text') == f'Stop ({app.hotkey_text(want)})', f'{a.hotkey} | {a.stop_btn.cget("text")}'))
        a.root.destroy()

    a = open_app({}, TakenKey)
    log = a.log_box.get('1.0', 'end')
    results.append(('phím bị chương trình khác giữ -> nút chỉ ghi Stop, nhật ký báo lý do',
                    a.stop_btn.cget('text') == 'Stop' and 'already used by another program' in log, a.stop_btn.cget('text')))
    a.lang_var.set('vi')
    a.change_language()
    pump(a.root)
    results.append(('đổi sang tiếng Việt -> nút chỉ ghi Dừng', a.stop_btn.cget('text') == i18n.t('btn_stop') == 'Dừng',
                    a.stop_btn.cget('text')))
    app.Hotkey = FreeKey
    a.capture_hotkey()

    class Ev:
        def __init__(self, keysym, state):
            self.keysym, self.state = keysym, state
    a.on_hotkey_key(Ev('F9', 0))
    results.append(('chọn phím khác đăng ký được -> nút ghi phím mới', a.stop_btn.cget('text') == 'Dừng (F9)',
                    a.stop_btn.cget('text')))
    a.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
