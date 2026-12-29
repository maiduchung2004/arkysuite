import ctypes
import math
import os
import tkinter as tk
from ctypes import wintypes

from theme import CORNERS as RADIUS

_ORIG_TK_POPUP = tk.Menu.tk_popup
_ACTIVE = None
_ACTIVE_OWNER = None
MONITOR_DEFAULTTONEAREST = 2
EDGE = 4
CORNERS, BORDER_COLOR = 33, 34
ROUND, ROUND_SMALL = 2, 3
GA_ROOT = 2
MOUSE_KEYS = (1, 2, 4)
WATCH_MS = 30


def work_area(x, y, widget):
    """Returns (left, top, right, bottom); may be negative for a monitor left of / above the primary one."""
    class Info(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    try:
        user32 = ctypes.WinDLL('user32')
        user32.MonitorFromPoint.restype = ctypes.c_void_p
        monitor = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), MONITOR_DEFAULTTONEAREST)
        info = Info(ctypes.sizeof(Info))
        if monitor and user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info)):
            return info.work.left, info.work.top, info.work.right, info.work.bottom
    except Exception:
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


def clamp(pos, size, low, high):
    return max(low + EDGE, min(pos, high - size - EDGE))


def mix_color(a, b, t):
    ra, ga, ba = (int(a.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    rb, gb, bb = (int(b.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
    return f'#{round(ra + (rb - ra) * t):02x}{round(ga + (gb - ga) * t):02x}{round(ba + (bb - ba) * t):02x}'


def _close_active():
    global _ACTIVE, _ACTIVE_OWNER
    win = _ACTIVE
    _ACTIVE = None
    _ACTIVE_OWNER = None
    if win is not None:
        try:
            if win.timer:
                win._root().after_cancel(win.timer)
            win.destroy()
        except tk.TclError:
            pass


def attach_popup(pop, owner, owner_key=None):
    global _ACTIVE, _ACTIVE_OWNER
    _ACTIVE = pop
    _ACTIVE_OWNER = owner_key
    pop.focus_set()
    _watch(pop, owner, pop.sub_win)


def is_active_owner(owner_key):
    return owner_key is not None and _ACTIVE is not None and _ACTIVE_OWNER == owner_key


def _buttons_down():
    return any(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000 for key in MOUSE_KEYS)


def _window_state(owner):
    """(shown, rect, other) of the window that holds `owner`: the hub window when the tool is embedded in it.
    `other` is the foreground window when it is another program's, else None."""
    user32 = ctypes.WinDLL('user32')
    user32.GetAncestor.restype = user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = wintypes.HWND(owner.winfo_id())
    root = wintypes.HWND(user32.GetAncestor(hwnd, GA_ROOT))
    rect, pid = wintypes.RECT(), wintypes.DWORD()
    user32.GetWindowRect(root, ctypes.byref(rect))
    front = user32.GetForegroundWindow()
    if front:
        user32.GetWindowThreadProcessId(wintypes.HWND(front), ctypes.byref(pid))
    shown = bool(user32.IsWindowVisible(hwnd)) and not user32.IsIconic(root)
    ours = not front or front == root.value or pid.value == os.getpid()
    return shown, (rect.left, rect.top, rect.right, rect.bottom), None if ours else front


def _watch(pop, owner, sub_win):
    """Close the menu on a click outside it, or when its window hides, moves or gives way to another program.
    FocusOut misses these: a click on a plain part of the window moves no focus, and an embedded tool's menu
    gets no event from the hub around it."""
    start, was_down = _window_state(owner), _buttons_down()
    root = pop._root()  # an `after` of the popup itself would be left calling a deleted command

    def tick():
        nonlocal was_down
        if _ACTIVE is not pop:
            return
        try:
            down = _buttons_down()
            under = pop.winfo_containing(*pop.winfo_pointerxy()) if down and not was_down else pop
            shown, rect, other = _window_state(owner)
            if (under is None or under.winfo_toplevel() not in (pop, sub_win[0]) or (shown, rect) != start[:2]
                    or other not in (None, start[2])):
                _close_active()
                return
            was_down = down
            pop.timer = root.after(WATCH_MS, tick)
        except (tk.TclError, KeyError):
            _close_active()

    pop.timer = root.after(WATCH_MS, tick)


def round_popup(window_id, border, small=False):
    try:
        hwnd = wintypes.HWND(ctypes.windll.user32.GetParent(window_id))
        red, green, blue = (int(border.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
        done = [ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, key, ctypes.byref(ctypes.c_int(value)), 4)
                for key, value in ((CORNERS, ROUND_SMALL if small else ROUND), (BORDER_COLOR, red | green << 8 | blue << 16))]
        return done == [0, 0]
    except (OSError, AttributeError):
        return False


class FlatMenu(tk.Menu):
    """Standard tk.Menu API with a custom 1 px popup (the Win32 one has a thick white border).
    Tests that mock tk.Menu.tk_popup still match."""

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

    def tk_popup(self, x, y, entry='', above=False, owner_key=None, width=None):
        if tk.Menu.tk_popup is not _ORIG_TK_POPUP:
            return tk.Menu.tk_popup(self, x, y)
        global _ACTIVE, _ACTIVE_OWNER
        if owner_key is not None and _ACTIVE is not None and _ACTIVE_OWNER == owner_key:
            _close_active()
            return
        _close_active()
        pop = self._build_popup(x, y, parent_win=None, above=above, width=width)
        _ACTIVE = pop
        _ACTIVE_OWNER = owner_key
        pop.focus_set()
        _watch(pop, self.master.winfo_toplevel(), pop.sub_win)

    def _build_popup(self, x, y, parent_win, area=None, above=False, width=None):
        from rounded import rounded_image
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
        sub_win = pop.sub_win = [None]
        pop.timer = None
        sub_owner = [None]
        active_row = [None]
        active_paint = [None]

        def close_sub():
            sub_owner[0] = None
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
        radius = max(1, round(RADIUS['control'] * pop.winfo_fpixels('1i') / 96))
        # The words have square backgrounds: closer to the row's edge than this they cover its round corners.
        inset = max(2, math.ceil(radius * 0.293 - 0.5))
        pad = max(0, 4 - inset)
        rows = []
        for idx, (kind, opts) in enumerate(self._items):
            if kind == 'separator':
                tk.Frame(box, height=1, bg=sep_color).pack(fill='x', padx=8, pady=4)
                continue
            disabled = opts.get('state') == 'disabled'
            text_fg = dis_fg if disabled else fg
            row = tk.Frame(box, bg=bg, cursor='' if disabled else 'hand2')
            row.pack(fill='x', padx=3, pady=1)
            back = tk.Label(row, bg=bg, bd=0)
            back.place(relwidth=1, relheight=1)
            widgets = [row, back]

            if has_mark:
                mark_txt = ('\u2713' if kind == 'checkbutton' else '\u2022') if self._item_active(kind, opts) else ''
                mark = tk.Label(row, text=mark_txt, width=2, anchor='center', bg=bg, fg=text_fg, font=font, bd=0)
                mark.pack(side='left', padx=(max(4, inset), 0), pady=inset)
                widgets.append(mark)

            lbl = tk.Label(row, text=opts.get('label', ''), anchor='w', bg=bg, fg=text_fg, font=font, bd=0,
                           padx=max(0, (6 if has_mark else 10) - inset), pady=pad)
            lbl.pack(side='left', fill='x', expand=True, padx=inset, pady=inset)
            widgets.append(lbl)

            if has_sub:
                arr = tk.Label(row, text='\u25b8' if kind == 'cascade' else '', width=2, anchor='center',
                               bg=bg, fg=text_fg, font=font, bd=0)
                arr.pack(side='right', padx=(4, inset), pady=inset)
                widgets.append(arr)

            rows.append((row, widgets, disabled))

            def paint(active, r=row, b=back, words=widgets[2:], dis=disabled):
                if dis:
                    return
                b.face = rounded_image(pop, r.winfo_width(), r.winfo_height(), radius, bg, hover) if active else ''
                b.configure(image=b.face)
                for w in words:
                    w.configure(bg=hover if active else bg, fg=hover_fg if active else fg)

            def set_active(r=row, p=paint):
                if active_row[0] is r:
                    return
                if active_paint[0] is not None:
                    active_paint[0](False)
                active_row[0] = r
                active_paint[0] = p
                p(True)

            def open_cascade(r=row, sub=opts.get('menu')):
                if sub_owner[0] is r and sub_win[0] is not None:
                    return
                close_sub()
                if isinstance(sub, FlatMenu):
                    sx = pop.winfo_rootx() + pop.winfo_width() - 1
                    sy = r.winfo_rooty() - 1
                    left, top, right, bottom = here = work_area(r.winfo_rootx(), r.winfo_rooty(), pop)
                    sw = sub._build_popup(sx, sy, parent_win=pop, area=here)
                    if sx + sw.winfo_reqwidth() > right - EDGE:
                        nx = max(left + EDGE, pop.winfo_rootx() - sw.winfo_reqwidth() + 1)
                        sw.geometry(f'+{nx}+{clamp(sy, sw.winfo_reqheight(), top, bottom)}')
                    sub_win[0] = sw
                    sub_owner[0] = r

            def inside(widget, target):
                if widget is None or target is None:
                    return False
                w_str, t_str = str(widget), str(target)
                return w_str == t_str or w_str.startswith(t_str + '.')

            def on_enter(_e, r=row, k=kind, o=opts, sa=set_active, oc=open_cascade):
                sa(r)
                if k == 'cascade':
                    oc(r, o.get('menu'))
                else:
                    close_sub()

            def on_leave(e, r=row, p=paint):
                try:
                    under = pop.winfo_containing(e.x_root, e.y_root)
                except tk.TclError:
                    under = None
                if inside(under, r):
                    return
                if sub_owner[0] is r and sub_win[0] is not None and inside(under, sub_win[0]):
                    return
                if active_row[0] is r:
                    p(False)
                    active_row[0] = None
                    active_paint[0] = None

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
        if round_popup(pop.winfo_id(), border, small=bool(width)):
            if width:
                box.configure(highlightthickness=0)
                pop.update_idletasks()
            else:
                box.configure(highlightbackground=bg, highlightcolor=bg)
        left, top, right, bottom = area or work_area(x, y, pop)
        popup_h = pop.winfo_reqheight()
        py = y - popup_h if above else y
        if width and width > 0:
            popup_w = int(width)
            pop.geometry(f'{popup_w}x{popup_h}+{clamp(x, popup_w, left, right)}+{clamp(py, popup_h, top, bottom)}')
        else:
            pop.geometry(f'+{clamp(x, pop.winfo_reqwidth(), left, right)}+{clamp(py, popup_h, top, bottom)}')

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
