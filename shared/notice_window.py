"""Hộp chi tiết của một thông báo, mở từ bong bóng của Arky trong cửa sổ chung (specs/services/NOTICES.md)."""
import tkinter as tk

import notices
import report
from report import FONT, mix


class NoticeWindow:
    WIDTH = 440

    def __init__(self, parent, notice, colors, lang, hide):
        self.owner, self.notice, self.hide = parent.winfo_toplevel(), notice, hide
        self.scale = parent.winfo_fpixels('1i') / 96
        self.body, self.widgets = None, {}
        self.win = tk.Toplevel(self.owner)
        self.win.withdraw()
        self.win.title('Arkysuite')
        self.win.resizable(False, False)
        self.win.transient(self.owner)
        self.win.bind('<Escape>', lambda _event: self.close())
        self.render(colors, lang)
        self.center()
        self.win.deiconify()
        self.widgets['close'].focus_set()

    def px(self, n):
        return max(1, round(n * self.scale))

    def is_open(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        if self.is_open():
            self.win.destroy()

    def render(self, colors, lang):
        if self.body:
            self.body.destroy()
        c, px, warning = colors, self.px, self.notice['level'] == 'warning'
        self.win.configure(bg=c['bg'])
        self.body = tk.Frame(self.win, bg=c['bg'], padx=px(20), pady=px(16))
        self.body.pack(fill='both', expand=True)
        for name, value, color, font, gap in (
                ('level', notices.text('level_' + self.notice['level'], lang), c['warn'] if warning else c['muted'],
                 (FONT + ' Semibold', 9), 0),
                ('title', self.notice['title'][lang], c['fg'], (FONT + ' Semibold', 12), 4),
                ('text', self.notice['text'][lang], c['fg'], (FONT, 10), 8)):
            label = tk.Label(self.body, text=value, bg=c['bg'], fg=color, font=font, justify='left', anchor='w', bd=0, padx=0,
                             pady=0, wraplength=px(self.WIDTH - 40))
            label.pack(fill='x', pady=(px(gap), 0))
            self.widgets[name] = label
        row = tk.Frame(self.body, bg=c['bg'])
        row.pack(fill='x', pady=(px(20), 0))
        tk.Frame(self.body, bg=c['bg'], width=px(self.WIDTH - 40), height=1).pack()
        hide = self.button(row, 'hide', notices.text('hide_this_notice', lang), lambda: self.hide(self.notice), c['hover'], c['fg'], c)
        close = self.button(row, 'close', notices.text('close', lang), self.close, c['gold'], c['gold_fg'], c)
        close.pack(side='right')
        hide.pack(side='right', padx=(0, px(8)))
        report.title_bar(self.win, c)

    def button(self, parent, name, label, command, fill, fg, colors):
        hot = mix(fill, colors['fg'], 0.12)
        button = tk.Button(parent, text=label, command=command, font=(FONT, 10), bg=fill, fg=fg, activebackground=hot,
                           activeforeground=fg, relief='flat', overrelief='flat', bd=0, highlightthickness=self.px(2),
                           highlightbackground=fill, highlightcolor=fg, padx=self.px(12), pady=self.px(3), cursor='hand2')
        button.bind('<Enter>', lambda _event: button.configure(bg=hot, highlightbackground=hot))
        button.bind('<Leave>', lambda _event: button.configure(bg=fill, highlightbackground=fill))
        button.bind('<Return>', lambda _event: button.invoke())
        self.widgets[name] = button
        return button

    def center(self):
        self.win.update_idletasks()
        left, top, right, bottom = report.ReportWindow.work_area(self.owner)
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = self.owner.winfo_rootx() + (self.owner.winfo_width() - w) // 2
        y = self.owner.winfo_rooty() + (self.owner.winfo_height() - h) // 3
        self.win.geometry(f'+{max(left, min(x, right - w))}+{max(top, min(y, bottom - h - self.px(40)))}')
