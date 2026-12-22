"""Chữ nút Dừng khi phím tắt dừng (F8) không đăng ký được: chỉ ghi Dừng, cả sau khi đổi ngôn ngữ và trên thanh theo dõi.
Phím tắt giả (không đăng ký phím thật), dữ liệu tạm, không đụng tới game."""
import sys

import _common
from _common import report
from fakes import stop_key_checks  # noqa: E402
from hotkey import HotkeyTaken  # noqa: E402


def taken(name, callback):
    raise HotkeyTaken('this key is already used by another program')


def open_app(key):
    return _common.open_app(hotkey=key)


def main():
    results = []
    a = open_app(lambda name, callback: type('H', (), {'remove': lambda self: None})())
    results.append(('phím đăng ký được -> nút ghi Stop (F8)', a.stop_btn.cget('text') == 'Stop (F8)', a.stop_btn.cget('text')))
    a.root.destroy()

    a = open_app(taken)
    log = a.log_box.get('1.0', 'end')
    results.append(('phím bị chương trình khác giữ -> nút chỉ ghi Stop, nhật ký báo lý do',
                    a.stop_btn.cget('text') == 'Stop' and 'already used by another program' in log, a.stop_btn.cget('text')))
    a.set_language('vi')
    a.root.update()
    results.append(('đổi sang tiếng Việt -> nút chỉ ghi Dừng', a.stop_btn.cget('text') == 'Dừng', a.stop_btn.cget('text')))
    a.state = 'running'
    a.show_tracker()
    a.root.update()
    results.append(('thanh theo dõi nhỏ ghi giống nút Dừng', a.tr_stop.cget('text') == 'Dừng', a.tr_stop.cget('text')))
    a.root.destroy()

    a = _common.open_app({'language': 'en'}, hotkey=lambda name, callback: type('H', (), {'remove': lambda self: None})())
    a.capture_hotkey()
    class E:
        keysym = 'F9'
        state = 0
    a.on_hotkey_key(E())
    results.append(('đổi phím tắt qua nút Phím tắt dừng -> cập nhật cfg và nút Dừng',
                    a.cfg.stop_hotkey == 'f9' and a.stop_btn.cget('text') == 'Stop (F9)'
                    and a.hotkey_btn.cget('text') == 'F9',
                    f'{a.cfg.stop_hotkey} | {a.stop_btn.cget("text")}'))
    a.root.destroy()
    results += stop_key_checks(lambda keys: _common.open_app({'language': 'en'}, hotkey=keys), 'f8', ('F8', 0), 'f9',
                               lambda a: a.set_state('running'))
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
