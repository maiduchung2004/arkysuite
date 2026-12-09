"""Chữ nút Dừng khi phím tắt dừng (F8) không đăng ký được: chỉ ghi Dừng, cả sau khi đổi ngôn ngữ và trên thanh theo dõi.
Phím tắt giả (không đăng ký phím thật), dữ liệu tạm, không đụng tới game."""
import sys

import _common      # trước app / rbsc: dữ liệu tạm, không tìm game, phím tắt giả
from _common import report
from hotkey import HotkeyTaken  # noqa: E402


def taken(name, callback):
    raise HotkeyTaken('this key is already used by another program')


def open_app(key):
    return _common.open_app(hotkey=key)


def main():
    results = []
    a = open_app(lambda name, callback: None)
    results.append(('phím đăng ký được -> nút ghi Stop (F8)', a.stop_btn.cget('text') == 'Stop (F8)', a.stop_btn.cget('text')))
    a.root.destroy()

    a = open_app(taken)
    log = a.log_box.get('1.0', 'end')
    results.append(('phím bị chương trình khác giữ -> nút chỉ ghi Stop, nhật ký báo lý do',
                    a.stop_btn.cget('text') == 'Stop' and 'already used by another program' in log, a.stop_btn.cget('text')))
    a.set_language('vi')
    a.root.update()
    results.append(('đổi sang tiếng Việt -> nút chỉ ghi Dừng', a.stop_btn.cget('text') == 'Dừng', a.stop_btn.cget('text')))
    a.state = 'running'                     # thanh theo dõi chỉ hiện khi đang chạy
    a.show_tracker()
    a.root.update()
    results.append(('thanh theo dõi nhỏ ghi giống nút Dừng', a.tr_stop.cget('text') == 'Dừng', a.tr_stop.cget('text')))
    a.root.destroy()
    return report(results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
