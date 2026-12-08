"""Quyền admin: Windows chặn click (game chạy bằng quyền admin) -> báo rõ; tool hỏi mở lại bằng quyền admin."""
import ctypes
import os
import sys
import tkinter as tk

import pywintypes
import win32gui

from _common import e7bot, report, ui_data
import app
import i18n


def main():
    results = []
    default_root = tk._default_root     # cửa sổ Tk mặc định lúc bắt đầu (chạy riêng: None), so lại ở cuối main()
    i18n.set_language('en')
    win = e7bot.GameWindow()
    win.hwnd = 1
    win._to_client = lambda bx, by: (int(bx), int(by))
    real_post = win32gui.PostMessage

    def denied(*a):
        raise pywintypes.error(5, 'PostMessage', 'Access is denied.')
    win32gui.PostMessage = denied
    try:
        try:
            win.click(10, 10)
            error = None
        except e7bot.BotError as e:
            error = str(e)
    finally:
        win32gui.PostMessage = real_post
    results.append(('PostMessage bị chặn -> lỗi rõ ràng về quyền admin',
                    error == i18n.t('err_need_admin'), error))

    own = e7bot.process_elevated(os.getpid())
    results.append(('tiến trình test (quyền thường) -> không phải admin', own == e7bot.self_elevated(), str(own)))
    system = e7bot.process_elevated(4)
    results.append(('tiến trình System -> admin (hoặc không rõ)', system in (True, None), str(system)))

    real = e7bot.process_elevated, e7bot.self_elevated
    try:
        e7bot.process_elevated = lambda pid: True
        e7bot.self_elevated = lambda: False
        results.append(('game admin + tool thường -> cần quyền admin', win_needs(), ''))
        e7bot.self_elevated = lambda: True
        results.append(('game admin + tool admin -> không cần', not win_needs(), ''))
        e7bot.process_elevated = lambda pid: None
        e7bot.self_elevated = lambda: False
        results.append(('không rõ quyền của game -> không hỏi', not win_needs(), ''))
    finally:
        e7bot.process_elevated, e7bot.self_elevated = real

    # Giao diện: game cần quyền admin, người dùng chọn "Không" -> không chạy, ghi cảnh báo.
    # Cửa sổ game giả (Toplevel của Tk): không tìm / đụng tới game thật (19/11: dùng game thật -> kết quả tuỳ lúc). Có
    # master riêng, test tự đóng: tk.Toplevel() không có master tự tạo một cửa sổ Tk mặc định không ai đóng, còn sống
    # suốt các module chạy sau trong cùng tiến trình run_tests.py (đã làm hỏng một test của planner)
    ui_data()
    owner = tk.Tk()
    owner.withdraw()                    # chỉ làm master, không cần hiện
    game = tk.Toplevel(owner)
    game.geometry('1280x720+40+40')
    game.update()
    hwnd = ctypes.windll.user32.GetParent(game.winfo_id())
    real = app.GameWindow.find, app.ShopBot.start, app.messagebox.askyesno, app.messagebox.showerror
    app.GameWindow.find = lambda self: setattr(self, 'hwnd', hwnd) or setattr(self, 'count', 1) or True
    asked, started, errors = [], [], []
    app.messagebox.askyesno = lambda *x, **k: asked.append(x[0]) or False
    app.messagebox.showerror = lambda *x, **k: errors.append(x[1])
    app.ShopBot.start = lambda self: started.append(1)
    try:
        a = app.App()
        a.window.alive = lambda: True
        a.window.needs_admin = lambda: True
        a.limit_vars['max_refreshes'].set('1')
        a.start()
        log = a.log_box.get('1.0', 'end')
        a.root.destroy()
    finally:
        app.GameWindow.find, app.ShopBot.start, app.messagebox.askyesno, app.messagebox.showerror = real
        owner.destroy()                 # đóng cả cửa sổ game giả
    results.append(('giao diện: hỏi mở lại bằng quyền admin, chọn Không -> không chạy',
                    asked == [i18n.t('title_admin')] and not started and a.bot is None
                    and i18n.t('warn_admin') in log and not errors, f'hỏi={asked} chạy={bool(started)} lỗi={errors}'))
    results.append(('không để lại cửa sổ Tk mặc định thừa cho các module chạy sau (cùng tiến trình run_tests.py)',
                    tk._default_root is default_root, repr(tk._default_root)))
    return report(results)


def win_needs():
    w = e7bot.GameWindow()
    w.hwnd = win32gui.GetDesktopWindow()
    return w.needs_admin()


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
