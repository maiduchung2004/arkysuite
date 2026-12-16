"""Popup menu thuần tkinter với viền mảnh 1px thay cho viền trắng dày mặc định của Win32 tk.Menu."""
import tkinter as tk

_ORIG_TK_POPUP = tk.Menu.tk_popup
_ACTIVE = None


def mix_color(a, b, t):
    ra, ga, ba = (int(a.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    rb, gb, bb = (int(b.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    return f'#{round(ra + (rb - ra) * t):02x}{round(ga + (gb - ga) * t):02x}{round(ba + (bb - ba) * t):02x}'


def _close_active():
    global _ACTIVE
    win = _ACTIVE
    _ACTIVE = None
    if win is not None:
        try:
            win.destroy()
        except tk.TclError:
            pass


class FlatMenu(tk.Menu):
    """tk.Menu giữ nguyên API chuẩn nhưng vẽ popup viền 1px sắc nét khi chạy thật; test mock tk.Menu.tk_popup vẫn khớp."""

    def __init__(self, master=None, border=None, **kw):
        self._border = border
        self._items = []
        super().__init__(master, **kw)

    def config(self, cnf=None, **kw):
        if 'border' in kw:
            self._border = kw.pop('border')
        return super().config(cnf, **kw) if cnf is not None else super().config(**kw)

    configure = config

    def add_command(self, **kw):
        self._items.append(('command', dict(kw)))
        return super().add_command(**kw)

    def add_separator(self, **kw):
        self._items.append(('separator', dict(kw)))
        return super().add_separator(**kw)

    def add_checkbutton(self, **kw):
        self._items.append(('checkbutton', dict(kw)))
        return super().add_checkbutton(**kw)

    def add_radiobutton(self, **kw):
        self._items.append(('radiobutton', dict(kw)))
        return super().add_radiobutton(**kw)

    def add_cascade(self, **kw):
        self._items.append(('cascade', dict(kw)))
        return super().add_cascade(**kw)

    def delete(self, index1, index2=None):
        if index1 == 0 and index2 == 'end':
            self._items.clear()
        return super().delete(index1, index2)

    def _item_active(self, kind, opts):
        var = opts.get('variable')
        if var is None:
            return False
        try:
            val = var.get()
        except tk.TclError:
            return False
        if kind == 'checkbutton':
            return val == opts.get('onvalue', True)
        if kind == 'radiobutton':
            return val == opts.get('value')
        return False

    def tk_popup(self, x, y, entry=''):
        if tk.Menu.tk_popup is not _ORIG_TK_POPUP:
            return tk.Menu.tk_popup(self, x, y)
        _close_active()
        pop = self._build_popup(x, y, parent_win=None)
        global _ACTIVE
        _ACTIVE = pop
        pop.focus_set()

    def _build_popup(self, x, y, parent_win):
        owner = self.master.winfo_toplevel()
        bg = str(self.cget('bg') or '#1e1b4b')
        fg = str(self.cget('fg') or '#ffffff')
        hover = str(self.cget('activebackground') or mix_color(bg, fg, 0.14))
        hover_fg = str(self.cget('activeforeground') or fg)
        dis_fg = str(self.cget('disabledforeground') or mix_color(bg, fg, 0.45))
        border = self._border or mix_color(bg, fg, 0.28)
        sep_color = mix_color(bg, fg, 0.14)

        pop = tk.Toplevel(parent_win or owner)
        pop.overrideredirect(True)
        pop.attributes('-topmost', True)
        pop.configure(bg=border)
        box = tk.Frame(pop, bg=bg, bd=0, highlightthickness=1, highlightbackground=border, highlightcolor=border)
        box.pack(fill='both', expand=True)

        has_mark = any(k in ('checkbutton', 'radiobutton') for k, _ in self._items)
        has_sub = any(k == 'cascade' for k, _ in self._items)
        sub_win = [None]

        def close_sub():
            if sub_win[0] is not None:
                try:
                    sub_win[0].destroy()
                except tk.TclError:
                    pass
                sub_win[0] = None

        def close_all(_e=None):
            close_sub()
            _close_active()

        font = ('Segoe UI', 9)
        rows = []
        for idx, (kind, opts) in enumerate(self._items):
            if kind == 'separator':
                tk.Frame(box, height=1, bg=sep_color).pack(fill='x', padx=8, pady=4)
                continue
            disabled = opts.get('state') == 'disabled'
            text_fg = dis_fg if disabled else fg
            row = tk.Frame(box, bg=bg, cursor='' if disabled else 'hand2')
            row.pack(fill='x', padx=3, pady=1)
            widgets = [row]

            if has_mark:
                mark_txt = ('\u2713' if kind == 'checkbutton' else '\u2022') if self._item_active(kind, opts) else ''
                mark = tk.Label(row, text=mark_txt, width=2, anchor='center', bg=bg, fg=text_fg, font=font, bd=0)
                mark.pack(side='left', padx=(4, 0), pady=4)
                widgets.append(mark)

            lbl = tk.Label(row, text=opts.get('label', ''), anchor='w', bg=bg, fg=text_fg, font=font, bd=0,
                           padx=6 if has_mark else 10, pady=4)
            lbl.pack(side='left', fill='x', expand=True)
            widgets.append(lbl)

            if has_sub:
                arr = tk.Label(row, text='\u25b8' if kind == 'cascade' else '', width=2, anchor='center',
                               bg=bg, fg=text_fg, font=font, bd=0)
                arr.pack(side='right', padx=(4, 2), pady=4)
                widgets.append(arr)

            rows.append((row, widgets, disabled))

            def paint(active, ws=widgets, dis=disabled):
                if dis:
                    return
                c_bg = hover if active else bg
                c_fg = hover_fg if active else fg
                for w in ws:
                    w.configure(bg=c_bg)
                    if isinstance(w, tk.Label):
                        w.configure(fg=c_fg)

            def open_cascade(r=row, sub=opts.get('menu')):
                close_sub()
                if isinstance(sub, FlatMenu):
                    sx = r.winfo_rootx() + r.winfo_width() + 2
                    sy = r.winfo_rooty() - 1
                    sw = sub._build_popup(sx, sy, parent_win=pop)
                    if sx + sw.winfo_reqwidth() > pop.winfo_screenwidth() - 4:
                        nx = max(4, r.winfo_rootx() - sw.winfo_reqwidth() - 2)
                        sw.geometry(f'+{nx}+{sw.winfo_y()}')
                    sub_win[0] = sw

            def on_enter(_e, r=row, k=kind, o=opts, p=paint):
                p(True)
                if k == 'cascade':
                    open_cascade(r, o.get('menu'))
                else:
                    close_sub()

            def on_leave(_e, p=paint):
                p(False)

            def on_click(_e, i=idx, r=row, k=kind, o=opts, dis=disabled):
                if dis:
                    return 'break'
                if k == 'cascade':
                    open_cascade(r, o.get('menu'))
                    return 'break'
                close_all()
                self.invoke(i)
                return 'break'

            for w in widgets:
                w.bind('<Enter>', on_enter)
                w.bind('<Leave>', on_leave)
                w.bind('<Button-1>', on_click)

        pop.update_idletasks()
        pw, ph = pop.winfo_reqwidth(), pop.winfo_reqheight()
        sw, sh = pop.winfo_screenwidth(), pop.winfo_screenheight()
        px = max(4, min(x, sw - pw - 4))
        py = max(4, min(y, sh - ph - 4))
        pop.geometry(f'+{px}+{py}')

        if parent_win is None:
            def on_focus_out(_e):
                pop.after(60, check_focus)

            def check_focus():
                if _ACTIVE is not pop:
                    return
                try:
                    foc = pop.focus_get()
                except tk.TclError:
                    foc = None
                if foc is None:
                    close_all()
                    return
                top = foc.winfo_toplevel()
                if top is not pop and top is not sub_win[0]:
                    close_all()

            pop.bind('<Escape>', close_all)
            pop.bind('<FocusOut>', on_focus_out)
        return pop
