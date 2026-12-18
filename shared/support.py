"""Nhóm nút liên kết cố định ở cuối thanh biểu tượng của mọi tool: GitHub (trang mã nguồn), Báo lỗi / Góp ý (một nút, menu
chọn Báo lỗi hoặc Góp ý, mở cửa sổ của report.py; chỉ có khi tool truyền report= cho IconBar) và Ủng hộ (GitHub Sponsors /
mã QR chuyển khoản trong nước).
Chữ song ngữ ở đây vì cả 4 tool dùng chung."""
import os
import tkinter as tk
import webbrowser
from tkinter import ttk

from flat_menu import FlatMenu, mix_color

REPO_URL = 'https://github.com/maiduchung2004/arkysuite'
SPONSOR_URL = ''     # https://github.com/sponsors/maiduchung2004 khi GitHub duyệt xong (07/12 vẫn chờ); để trống: "coming soon"
QR_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'donate_qr.png')

TEXTS = {
    'tip_github': {'en': 'Arkysuite on GitHub\ngithub.com/maiduchung2004/arkysuite',
                   'vi': 'Arkysuite trên GitHub\ngithub.com/maiduchung2004/arkysuite'},
    'tip_report': {'en': 'Report a problem or send feedback', 'vi': 'Báo lỗi hoặc góp ý'},
    'menu_report': {'en': 'Report a problem…', 'vi': 'Báo lỗi…'},
    'menu_feedback': {'en': 'Send feedback…', 'vi': 'Góp ý…'},
    'tip_sponsor': {'en': 'Support Arkysuite', 'vi': 'Ủng hộ Arkysuite'},
    'menu_sponsors': {'en': 'GitHub Sponsors', 'vi': 'GitHub Sponsors'},
    'menu_qr': {'en': 'Bank transfer QR (Vietnam)', 'vi': 'Chuyển khoản bằng mã QR'},
    'soon': {'en': ' (coming soon)', 'vi': ' (sắp có)'},
    'qr_title': {'en': 'Support Arkysuite', 'vi': 'Ủng hộ Arkysuite'},
    'qr_hint': {'en': 'Scan with a Vietnamese banking app or MoMo.\nThank you for supporting Arkysuite!',
                'vi': 'Quét bằng app ngân hàng hoặc MoMo.\nCảm ơn bạn đã ủng hộ Arkysuite!'},
    'close': {'en': 'Close', 'vi': 'Đóng'},
    'tip_info': {'en': 'Show explanation', 'vi': 'Xem giải thích'},       # nút ⓘ (ui_style.info_button)
}


def text(key, lang):
    return TEXTS[key].get(lang, TEXTS[key]['en'])


def open_repo():
    webbrowser.open(REPO_URL)


def popup_menu(button, colors):
    """Menu nhỏ ngay dưới nút, cùng màu với menu dưới Arky; mục mờ dùng màu 'disabled'."""
    c = colors
    return FlatMenu(button, tearoff=0, bd=0, bg=c['card'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                    disabledforeground=c['disabled'], border=mix_color(c['card'], c['fg'], 0.28))


def show_menu(menu, button):
    menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())


def report_menu(button, colors, lang, report):
    """Menu của nút Báo lỗi / Góp ý (như bản Android: một nút, hai lựa chọn): report('bug') hoặc report('idea')."""
    menu = popup_menu(button, colors)
    menu.add_command(label=text('menu_report', lang), command=lambda: report('bug'))
    menu.add_command(label=text('menu_feedback', lang), command=lambda: report('idea'))
    show_menu(menu, button)
    return menu


def support_menu(button, colors, lang):
    """Menu nhỏ ngay dưới nút Ủng hộ, cùng màu với menu dưới Arky. Mục nào chưa có liên kết / ảnh QR thì mờ đi."""
    menu = popup_menu(button, colors)
    has_qr = os.path.isfile(QR_FILE)
    menu.add_command(label=text('menu_sponsors', lang) + ('' if SPONSOR_URL else text('soon', lang)),
                     command=lambda: webbrowser.open(SPONSOR_URL), state='normal' if SPONSOR_URL else 'disabled')
    menu.add_command(label=text('menu_qr', lang) + ('' if has_qr else text('soon', lang)),
                     command=lambda: show_qr(button, colors, lang), state='normal' if has_qr else 'disabled')
    show_menu(menu, button)


def show_qr(widget, colors, lang):
    """Cửa sổ nhỏ có mã QR chuyển khoản, nằm giữa cửa sổ tool."""
    c, owner = colors, widget.winfo_toplevel()
    win = tk.Toplevel(owner, bg=c['bg'], padx=16, pady=14)
    win.title(text('qr_title', lang))
    win.resizable(False, False)
    win.transient(owner)
    image = tk.PhotoImage(master=win, file=QR_FILE)
    while image.width() > 300:                      # ảnh QR to: thu nhỏ nguyên lần cho nét
        image = image.subsample(2)
    label = tk.Label(win, image=image, bg=c['bg'], bd=0)
    label.image = image
    label.pack()
    tk.Label(win, text=text('qr_hint', lang), bg=c['bg'], fg=c['muted'], font=('Segoe UI', 9),
             justify='center').pack(pady=(10, 10))
    ttk.Button(win, text=text('close', lang), command=win.destroy).pack()
    win.bind('<Escape>', lambda e: win.destroy())
    from ui_style import PALETTES, dark_title_bar     # ui_style nạp support khi khởi động: nạp ngược lúc dùng
    dark_title_bar(win, c['bg'] == PALETTES['dark']['bg'])
    win.update_idletasks()
    x = owner.winfo_rootx() + (owner.winfo_width() - win.winfo_reqwidth()) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - win.winfo_reqheight()) // 3
    win.geometry(f'+{max(0, x)}+{max(0, y)}')
    win.focus_set()
    return win
