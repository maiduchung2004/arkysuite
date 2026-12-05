"""Chữ nút Dừng khi phím tắt dừng (F8) không đăng ký được: chỉ ghi Dừng, cả sau khi đổi ngôn ngữ và trên thanh theo dõi.
Phím tắt giả (không đăng ký phím thật), dữ liệu tạm, không đụng tới game."""
import os
import sys
import tempfile
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import app  # noqa: E402
import rbsc  # noqa: E402
from hotkey import HotkeyTaken  # noqa: E402

TMP = tempfile.mkdtemp()
rbsc.SETTINGS, app.LOGS = os.path.join(TMP, 'settings.json'), os.path.join(TMP, 'logs')
rbsc.HISTORY = os.path.join(app.LOGS, 'history.csv')
rbsc.GameWindow.find = lambda self: False     # không bao giờ tìm cửa sổ game thật


def taken(name, callback):
    raise HotkeyTaken('this key is already used by another program')


def open_app(key):
    app.Hotkey = key
    root = tk.Tk()
    root.attributes('-alpha', 0.01)
    a = app.App(root)
    root.update()
    return a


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
    for name, ok, detail in results:
        print(f'{"OK  " if ok else "FAIL"} {name}  ({detail})')
    return all(ok for _, ok, _ in results)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
