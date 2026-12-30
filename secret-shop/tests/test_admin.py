import ctypes
import os
import sys
import tkinter as tk

import pywintypes
import win32gui

from _common import shop, report, ui_data
import app
import i18n
import steam_window


def main():
    results = []
    default_root = tk._default_root
    i18n.set_language('en')
    win = shop.GameWindow()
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
        except shop.BotError as e:
            error = str(e)
    finally:
        win32gui.PostMessage = real_post
    results.append(('PostMessage bị chặn -> lỗi rõ ràng về quyền admin',
                    error == i18n.t('err_need_admin'), error))

    own = steam_window.process_elevated(os.getpid())
    results.append(('tiến trình test (quyền thường) -> không phải admin', own == steam_window.is_elevated(), str(own)))
    system = steam_window.process_elevated(4)
    results.append(('tiến trình System -> admin (hoặc không rõ)', system in (True, None), str(system)))

    real = steam_window.process_elevated, steam_window.is_elevated
    try:
        steam_window.process_elevated = lambda pid: True
        steam_window.is_elevated = lambda: False
        results.append(('game admin + tool thường -> cần quyền admin', win_needs(), ''))
        steam_window.is_elevated = lambda: True
        results.append(('game admin + tool admin -> không cần', not win_needs(), ''))
        steam_window.process_elevated = lambda pid: None
        steam_window.is_elevated = lambda: False
        results.append(('không rõ quyền của game -> không hỏi', not win_needs(), ''))
    finally:
        steam_window.process_elevated, steam_window.is_elevated = real

    ui_data()
    owner = tk.Tk()
    owner.withdraw()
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
        owner.destroy()
    results.append(('giao diện: hỏi mở lại bằng quyền admin, chọn Không -> không chạy',
                    asked == [i18n.t('title_admin')] and not started and a.bot is None
                    and i18n.t('warn_admin') in log and not errors, f'hỏi={asked} chạy={bool(started)} lỗi={errors}'))

    hub_calls = []

    class FakeHub:
        def request_admin_relaunch(self):
            hub_calls.append('relaunch')

    fake_win = type('W', (), {'alive': lambda self: True, 'needs_admin': lambda self: True})()
    standalone_calls = []
    ok = steam_window.check_admin(
        None, fake_win, 'en', hub=FakeHub(),
        ask=lambda *a, **kw: True,
        relaunch=lambda: standalone_calls.append(1) or True,
    )
    results.append(('trong Hub: chọn Có -> gửi relaunch_admin cho Hub thay vì tách cửa sổ rời',
                    ok is False and hub_calls == ['relaunch'] and not standalone_calls,
                    f'ok={ok} hub={hub_calls} standalone={standalone_calls}'))
    results.append(('không để lại cửa sổ Tk mặc định thừa cho các module chạy sau (cùng tiến trình run_tests.py)',
                    tk._default_root is default_root, repr(tk._default_root)))
    return report(results)


def win_needs():
    w = shop.GameWindow()
    w.hwnd = win32gui.GetDesktopWindow()
    return w.needs_admin()


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
