import os
import webbrowser

import message_box as messagebox
from flat_menu import FlatMenu, mix_color

REPO_URL = 'https://github.com/maiduchung2004/arkysuite'
KOFI_URL = 'https://ko-fi.com/arkysuite'
SPONSOR_URL = 'https://github.com/sponsors/maiduchung2004'
QR_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'donate_qr.png')

TEXTS = {
    'tip_github': {'en': 'Arkysuite on GitHub\ngithub.com/maiduchung2004/arkysuite',
                   'vi': 'Arkysuite trên GitHub\ngithub.com/maiduchung2004/arkysuite'},
    'tip_report': {'en': 'Report a problem or send feedback', 'vi': 'Báo lỗi hoặc góp ý'},
    'menu_report': {'en': 'Report a problem…', 'vi': 'Báo lỗi…'},
    'menu_feedback': {'en': 'Send feedback…', 'vi': 'Góp ý…'},
    'menu_check_report': {'en': 'Check a report…', 'vi': 'Tra cứu báo cáo…'},
    'tip_sponsor': {'en': 'Support Arkysuite', 'vi': 'Ủng hộ Arkysuite'},
    'menu_kofi': {'en': 'Ko-fi / PayPal', 'vi': 'Ko-fi / PayPal'},
    'menu_sponsors': {'en': 'GitHub Sponsors', 'vi': 'GitHub Sponsors'},
    'menu_qr': {'en': 'Bank transfer QR (Vietnam)', 'vi': 'Chuyển khoản bằng mã QR'},
    'menu_leaderboard': {'en': 'Contributor leaderboard', 'vi': 'Bảng xếp hạng đóng góp'},
    'soon': {'en': ' (coming soon)', 'vi': ' (sắp có)'},
    'qr_title': {'en': 'Support Arkysuite', 'vi': 'Ủng hộ Arkysuite'},
    'qr_hint': {'en': 'Scan with a Vietnamese banking app or MoMo.\nThank you for supporting Arkysuite!',
                'vi': 'Quét bằng app ngân hàng hoặc MoMo.\nCảm ơn bạn đã ủng hộ Arkysuite!'},
    'close': {'en': 'Close', 'vi': 'Đóng'},
    'tip_info': {'en': 'Show explanation', 'vi': 'Xem giải thích'},
}


def text(key, lang):
    return TEXTS[key].get(lang, TEXTS[key]['en'])


def open_repo():
    webbrowser.open(REPO_URL)


def popup_menu(button, colors):
    c = colors
    return FlatMenu(button, tearoff=0, bd=0, bg=c['card'], fg=c['fg'], activebackground=c['hover'], activeforeground=c['fg'],
                    disabledforeground=c['disabled'], border=mix_color(c['card'], c['fg'], 0.28))


def show_menu(menu, button):
    menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())


def check_report(widget, lang):
    import report
    if not report.open_status_page(widget):
        messagebox.showwarning('Arkysuite', report.text('no_browser_link_copied', lang), parent=widget)


def report_menu(button, colors, lang, report):
    menu = popup_menu(button, colors)
    menu.add_command(label=text('menu_report', lang), command=lambda: report('bug'))
    menu.add_command(label=text('menu_feedback', lang), command=lambda: report('idea'))
    menu.add_command(label=text('menu_check_report', lang), command=lambda: check_report(button, lang))
    show_menu(menu, button)
    return menu


def support_menu(button, colors, lang):
    menu = popup_menu(button, colors)
    has_qr = os.path.isfile(QR_FILE)
    menu.add_command(label=text('menu_qr', lang) + ('' if has_qr else text('soon', lang)),
                     command=lambda: show_qr(button, colors, lang), state='normal' if has_qr else 'disabled')
    menu.add_command(label=text('menu_leaderboard', lang),
                     command=lambda: open_leaderboard(button, lang))
    menu.add_command(label=text('menu_kofi', lang), command=lambda: webbrowser.open(KOFI_URL))
    menu.add_command(label=text('menu_sponsors', lang), command=lambda: webbrowser.open(SPONSOR_URL))
    show_menu(menu, button)


def open_leaderboard(widget, lang):
    import report
    if not report.open_leaderboard(widget):
        messagebox.showwarning('Arkysuite', report.text('no_browser_link_copied', lang), parent=widget)


def show_qr(widget, colors, lang):
    import donate
    return donate.open_donate(widget, colors, lang)
