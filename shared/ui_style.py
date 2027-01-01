"""Transparent parts of the images show the style's `background`: each surface only needs the right one."""
import base64
import ctypes
import hashlib
import json
import os
import sys
import tempfile
import tkinter as tk
import types
import winsound
from tkinter import font as tkfont
from tkinter import ttk

cv2 = None
np = None


def _ensure_draw():
    global cv2, np
    if cv2 is None:
        import cv2 as _cv2
        import numpy as _np
        cv2, np = _cv2, _np

import flat_menu
import support
from flat_menu import round_popup
from numfmt import NO_DATA
from theme import CORNERS, PALETTES, PRESSED

SS = 4
THEME_ICON = {'light': 'moon', 'dark': 'sun'}
BAR_ICONS = ('bell', 'bell_off', 'pin', 'pin_off', 'shrink', 'expand', 'sun', 'moon', 'pause', 'play', 'github', 'heart', 'bug')
MASK_ICONS = ('github', 'heart', 'bug')
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')
FONT = 'Segoe UI'
FONT_BODY = (FONT, -12)
FONT_STRONG = (FONT + ' Semibold', -14)
FONT_HEADING = ('Be Vietnam Pro SemiBold', -15)
FONT_FILES = ('BeVietnamPro-SemiBold.ttf',)
_fonts_loaded = False
FONT_VALUE = (FONT + ' Semibold', -20)
MARGIN = (16, 8, 16, 8)
CARD_PAD = (16, 6, 16, 6)
CARD_GAP = 4
FIELD_GAP = 4
BTN_GAP = 8
BAR_GAP = 4
TITLE_GAP = 8
TILE_PAD = (12, 8, 12, 8)
INSET = 12
PANE_PAD = 4
SEG_PAD = 2
SEG_TOTAL_PAD = 3
BUTTON_PAD, MAIN_PAD, BIG_PAD, ICON_PAD = (7, 1, 7, 2), (15, 1), (5, 4), (5, 4)
ENTRY_PAD, COMBO_PAD = (4, 2, 4, 3), (6, 2, 6, 3)
BAR_ICON, INFO_ICON, INFO_PAD, INFO_DROP, PICTURE_ICON = 18, 14, 4, 2, 28
# INFO_DROP shifts the ⓘ icon and its focus ring down to match Be Vietnam Pro's Windows GDI top leading.
ICON_TINT = 0.18
ICON_TINT_HOVER = 0.28
ICON_TINT_PRESSED = 0.38
LEFT_COL = 296
COL_GAP = 16
ADV_FIELD_W = 120
LINK_GAP = 12
STATUS_DOT = '● '
FOCUS_CLASSES = ('TButton', 'TCheckbutton', 'TRadiobutton')


def font_px(spec, scale):
    """A negative font size means pixels at 100 %."""
    return (spec[0], -max(1, round(-spec[1] * scale))) + tuple(spec[2:])


def tight(value, scale):
    """A padding in raw pixels: as it is from 100% up, smaller below, so a small window keeps its 16:9 shape.
    Tk rounds the screen width to millimetres, so 100% can read as 0.999."""
    if scale > 0.99:
        return value
    return tuple(int(n * scale) for n in value) if isinstance(value, tuple) else int(value * scale)


def status_text(text):
    return STATUS_DOT + text


def track_keyboard_focus(root):
    """Keyboard focus sets state 'user1'; Skin's Round.focus draws the ring only then, not after a mouse click."""
    by = {'key': False}

    def mark(widget):
        try:
            if widget.winfo_class() in FOCUS_CLASSES:
                widget.state(['user1' if by['key'] else '!user1'])
        except (AttributeError, tk.TclError):
            pass

    def focus_in(event):
        try:
            root.after_idle(mark, event.widget)
        except tk.TclError:
            pass
    for virtual in ('<<NextWindow>>', '<<PrevWindow>>'):
        root.bind_all(virtual, lambda e: by.update(key=True), add='+')
    root.bind_all('<ButtonPress>', lambda e: by.update(key=False), add='+')
    root.bind_all('<FocusIn>', focus_in, add='+')


def dark_title_bar(window, dark):
    import report
    report.title_bar(window, PALETTES['dark' if dark else 'light'])


def load_fonts():
    global _fonts_loaded
    if not _fonts_loaded:
        _fonts_loaded = True
        for name in FONT_FILES:
            ctypes.windll.gdi32.AddFontResourceExW(os.path.join(ASSETS, name), 0x10, 0)


def apply_base_styles(style, c, font=FONT):
    """Call after theme_use('clam') and Skin.apply. Tools add their own styles afterwards but must not redefine
    Section.TLabel or Info.TButton."""
    s = style
    scale = s.master.winfo_fpixels('1i') / 96

    def fnt(spec):
        return font_px(spec, scale)
    button_pad, main_pad, big_pad, icon_pad, entry_pad, combo_pad = (
        tight(pad, scale) for pad in (BUTTON_PAD, MAIN_PAD, BIG_PAD, ICON_PAD, ENTRY_PAD, COMBO_PAD))
    s.configure('.', background=c['bg'], foreground=c['fg'], fieldbackground=c['panel'], bordercolor=c['border'],
                lightcolor=c['bg'], darkcolor=c['bg'], troughcolor=c['hover'], insertcolor=c['fg'],
                selectbackground=c['accent'], selectforeground=c['accent_fg'],
                font=fnt((font,) + FONT_BODY[1:]))
    s.map('.', foreground=[('disabled', c['disabled'])])
    for name in ('.', 'TButton', 'TEntry', 'TCombobox', 'TNotebook.Tab'):
        s.map(name, background=[])
    s.map('Treeview', bordercolor=[])
    s.configure('TLabel', background=c['bg'], foreground=c['fg'])
    s.configure('Card.TFrame', background=c['bg'])
    s.configure('Pane.TFrame', background=c['bg'])
    s.configure('Card.Pane.TFrame', background=c['card'])
    s.configure('TNotebook', background=c['bg'], tabmargins=0)
    s.configure('CardInner.TFrame', background=c['card'])
    s.configure('Card.TLabel', background=c['card'], foreground=c['fg'])
    s.configure('CardMuted.TLabel', background=c['card'], foreground=c['muted'])
    s.configure('TScrollbar', background=c['panel'], troughcolor=c['panel'], bordercolor=c['panel'],
                lightcolor=c['panel'], darkcolor=c['panel'])
    load_fonts()
    heading = FONT_HEADING if FONT_HEADING[0] in tkfont.families(s.master) else FONT_STRONG
    s.configure('Section.TLabel', background=c['card'], foreground=c['accent'], font=fnt(heading), borderwidth=0,
                padding=(0, -round(scale), 0, 0))
    s.configure('TitleNote.TLabel', background=c['card'], foreground=c['muted'], borderwidth=0, padding=0)
    s.configure('NoData.CardValue.TLabel', foreground=c['muted'])
    s.configure('Log.TFrame', background=c['panel'])
    s.configure('Log.Muted.TLabel', background=c['panel'], foreground=c['muted'])
    s.configure('PaneLine.TFrame', background=c['card_line'])
    for key in Skin.PILLS:
        s.configure(f'{key}.Pill.TLabel', background=c['bg'], foreground=c[key], padding=0,
                    font=fnt((font + ' Semibold', -12)))
    s.configure('TButton', background=c['bg'], foreground=c['fg'], padding=button_pad, width=0)
    s.configure('Big.TButton', padding=big_pad)
    for kind, color in (('Accent', 'gold_fg'), ('Danger', 'accent_fg')):
        s.configure(f'{kind}.TButton', foreground=c[color], padding=main_pad, font=fnt(FONT_STRONG))
        s.map(f'{kind}.TButton', foreground=[('disabled', c['disabled'])])
        s.configure(f'Big.{kind}.TButton', padding=big_pad)
    s.map('TButton', foreground=[('disabled', c['disabled'])])
    for name in ('Card.TButton', 'Card.Picture.TButton'):
        s.configure(name, background=c['card'])
    s.configure('Log.TButton', background=c['panel'])
    s.configure('Ghost.Log.TButton', background=c['panel'], foreground=c['fg'], padding=button_pad)
    s.map('Ghost.Log.TButton', foreground=[('disabled', c['disabled'])])
    s.configure('Ghost.Card.TButton', background=c['card'], foreground=c['muted'], padding=button_pad)
    s.map('Ghost.Card.TButton', foreground=[('disabled', c['disabled']), ('active', c['fg']), ('pressed', c['fg'])])
    s.configure('DangerGhost.Log.TButton', background=c['panel'], foreground=c['bad'], padding=button_pad)
    s.map('DangerGhost.Log.TButton', foreground=[('disabled', c['disabled'])])
    s.configure('Icon.TButton', padding=icon_pad)
    s.layout('Info.TButton', [('Button.background', {'sticky': 'nswe', 'children': [('Button.padding', {
        'sticky': 'nswe', 'children': [('Info.focus', {'sticky': 'nswe', 'children': [
            ('Button.label', {'sticky': 'nswe'})]})]})]})])
    drop = max(1, round(INFO_DROP * scale))
    s.configure('Info.TButton', background=c['card'], padding=(drop, 2 * drop, drop, 0))
    s.configure('TEntry', background=c['card'], foreground=c['fg'], insertcolor=c['fg'], padding=entry_pad)
    s.configure('TCombobox', padding=combo_pad)
    s.configure('Card.TCombobox', background=c['card'])
    s.configure('TCheckbutton', background=c['card'], foreground=c['fg'], padding=tight((0, 2, 0, 1), scale))
    s.map('TCheckbutton', background=[('active', c['card'])], foreground=[('disabled', c['disabled'])])


def apply_settings_control_height(style, px):
    extra, scale = px(1), px(1000) / 1000
    for name, (left, top, right, bottom) in (
        ('TEntry', tight(ENTRY_PAD, scale)),
        ('TCombobox', tight(COMBO_PAD, scale)),
        ('Card.TButton', tight(BUTTON_PAD, scale)),
    ):
        style.configure(name, padding=(left, top + extra, right, bottom + extra))
    style.configure('Seg.TRadiobutton', padding=(px(11), extra, px(11), 2 * extra))


def title_note_bottom_pad(head):
    """Align body text with the baseline of a section heading."""
    load_fonts()
    scale = head.winfo_fpixels('1i') / 96
    heading = FONT_HEADING if FONT_HEADING[0] in tkfont.families(head) else FONT_STRONG

    def descent(spec):
        return tkfont.Font(root=head, font=font_px(spec, scale)).metrics('descent')
    return max(0, descent(heading) - descent(FONT_BODY))


def title_note(head):
    label = ttk.Label(head, style='TitleNote.TLabel')
    label.pack(side='right', anchor='s', pady=(0, title_note_bottom_pad(head)))
    return label


def show_value(label, text):
    label.configure(text=text, style='NoData.CardValue.TLabel' if text == NO_DATA else 'CardValue.TLabel')


def _open_dropdown(box):
    flat_menu._close_active()
    postcmd = box.cget('postcommand')
    if postcmd:
        box.tk.call(postcmd)
    values = list(box['values'] or ())
    if not values:
        return
    c = box._dropdown_colors
    bg, fg = c['panel'], c['fg']
    sel_bg, sel_fg = c['accent'], c['accent_fg']
    border = mix(c['card'], c['muted'], 0.75) if ('card' in c and 'muted' in c) else c['border']
    scale = box.winfo_fpixels('1i') / 96.0
    px = lambda n: max(1, round(n * scale))
    style_name = str(box.cget('style') or 'TCombobox')
    s = ttk.Style(box)
    item_font = str(box.cget('font') or '') or s.lookup(style_name, 'font') or s.lookup('TCombobox', 'font') or FONT_BODY
    owner = box.winfo_toplevel()
    pop = tk.Toplevel(owner)
    pop.overrideredirect(True)
    pop.attributes('-topmost', True)
    pop.configure(bg=bg)
    pop.sub_win = [None]
    pop.timer = None
    frame = tk.Frame(pop, bg=bg, bd=0, highlightthickness=1, highlightbackground=border, highlightcolor=border)
    frame.pack(fill='both', expand=True)
    cap = px(4)
    max_rows = max(1, int(box.cget('height') or 10))
    scrollable = len(values) > max_rows
    tk.Frame(frame, height=cap, bg=bg, bd=0).pack(fill='x')
    canvas = None
    sb = None
    if scrollable:
        body = tk.Frame(frame, bg=bg, bd=0)
        body.pack(fill='both', expand=True)
        canvas = tk.Canvas(body, bg=bg, bd=0, highlightthickness=0)
        sb_w = max(6, px(8))
        sb = tk.Canvas(body, width=sb_w, height=1, bg=bg, bd=0, highlightthickness=0)
        thumb_col = mix(bg, c['muted'], 0.55) if 'muted' in c else c['border']
        thumb_hot = mix(bg, c['muted'], 0.85) if 'muted' in c else c['fg']
        sb_state = {'first': 0.0, 'last': 1.0, 'hot': False, 'drag': None}

        def sb_geom():
            h = sb.winfo_height()
            if h <= 2 or sb_state['last'] - sb_state['first'] >= 0.999:
                return None
            bar_w = max(3, px(4))
            min_len = max(px(18), bar_w * 2)
            span = max(min_len, (sb_state['last'] - sb_state['first']) * h)
            y0 = max(0.0, min(h - span, sb_state['first'] * h))
            return h, bar_w, y0, span

        def draw_sb():
            sb.delete('all')
            g = sb_geom()
            if g is None:
                return
            _, bar_w, y0, span = g
            w = sb.winfo_width() or sb_w
            r = bar_w / 2.0
            sb.create_line(w / 2.0, y0 + r, w / 2.0, y0 + span - r, width=bar_w, capstyle='round',
                           fill=thumb_hot if sb_state['hot'] else thumb_col)

        def set_sb(first, last):
            sb_state['first'], sb_state['last'] = float(first), float(last)
            draw_sb()

        def sb_press(e):
            g = sb_geom()
            if g is None:
                return 'break'
            h, _, y0, span = g
            if y0 <= e.y <= y0 + span:
                sb_state['drag'] = (e.y, sb_state['first'])
            else:
                frac = sb_state['last'] - sb_state['first']
                canvas.yview_moveto(max(0.0, min(1.0 - frac, (e.y / h) - frac / 2.0)))
            return 'break'

        def sb_drag(e):
            if sb_state['drag'] is None:
                return 'break'
            start_y, start_first = sb_state['drag']
            h = max(1, sb.winfo_height())
            frac = sb_state['last'] - sb_state['first']
            canvas.yview_moveto(max(0.0, min(1.0 - frac, start_first + (e.y - start_y) / h)))
            return 'break'

        canvas.configure(yscrollcommand=set_sb)
        sb.bind('<Configure>', lambda _e: draw_sb())
        sb.bind('<Enter>', lambda _e: (sb_state.__setitem__('hot', True), draw_sb()))
        sb.bind('<Leave>', lambda _e: (sb_state.__setitem__('hot', False), draw_sb()))
        sb.bind('<Button-1>', sb_press)
        sb.bind('<B1-Motion>', sb_drag)
        sb.bind('<ButtonRelease-1>', lambda _e: sb_state.__setitem__('drag', None))
        sb.pack(side='right', fill='y', padx=(0, px(1)))
        canvas.pack(side='left', fill='both', expand=True)
        list_frame = tk.Frame(canvas, bg=bg, bd=0)
        win_id = canvas.create_window((0, 0), window=list_frame, anchor='nw')
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win_id, width=e.width))
    else:
        list_frame = tk.Frame(frame, bg=bg, bd=0)
        list_frame.pack(fill='both', expand=True)
    tk.Frame(frame, height=cap, bg=bg, bd=0).pack(fill='x')

    rows = []
    cur = box.current()
    active = [cur if 0 <= cur < len(values) else 0]

    def set_active(idx):
        if not rows:
            return
        idx = max(0, min(len(rows) - 1, idx))
        old = active[0]
        if 0 <= old < len(rows):
            rows[old].configure(bg=bg, fg=fg)
        active[0] = idx
        rows[idx].configure(bg=sel_bg, fg=sel_fg)
        if canvas is not None:
            total = len(rows)
            top_frac, bot_frac = canvas.yview()
            lo, hi = idx / total, (idx + 1) / total
            if lo < top_frac:
                canvas.yview_moveto(lo)
            elif hi > bot_frac:
                canvas.yview_moveto(max(0.0, hi - (bot_frac - top_frac)))

    def close_and_focus():
        flat_menu._close_active()
        try:
            box.focus_set()
        except tk.TclError:
            pass

    def pick(idx):
        flat_menu._close_active()
        box.current(idx)
        box.selection_clear()
        try:
            box.focus_set()
        except tk.TclError:
            pass
        box.event_generate('<<ComboboxSelected>>')

    def on_wheel(e):
        if canvas is not None and e.delta:
            canvas.yview_scroll(-1 if e.delta > 0 else 1, 'units')
        return 'break'

    pad_x, pad_y = px(8), px(3)
    for i, val in enumerate(values):
        lbl = tk.Label(list_frame, text=val, anchor='w', bg=bg, fg=fg, font=item_font, bd=0,
                       padx=pad_x, pady=pad_y, cursor='hand2')
        lbl.pack(fill='x', padx=0, pady=0)
        lbl.bind('<Enter>', lambda _e, idx=i: set_active(idx))
        lbl.bind('<Button-1>', lambda _e, idx=i: (pick(idx), 'break')[1])
        if scrollable:
            lbl.bind('<MouseWheel>', on_wheel)
        rows.append(lbl)

    pop.bind('<Escape>', lambda _e: (close_and_focus(), 'break')[1])
    pop.bind('<Up>', lambda _e: (set_active(active[0] - 1), 'break')[1])
    pop.bind('<Down>', lambda _e: (set_active(active[0] + 1), 'break')[1])
    pop.bind('<Return>', lambda _e: (pick(active[0]), 'break')[1])
    pop.bind('<space>', lambda _e: (pick(active[0]), 'break')[1])
    if scrollable:
        pop.bind('<MouseWheel>', on_wheel)
        canvas.bind('<MouseWheel>', on_wheel)
        sb.bind('<MouseWheel>', on_wheel)

    def on_focus_out(_e):
        pop.after(60, check_focus)

    def check_focus():
        if not flat_menu.is_active_owner(box):
            return
        try:
            foc = pop.focus_get()
        except tk.TclError:
            foc = None
        if foc is None or foc.winfo_toplevel() is not pop:
            flat_menu._close_active()

    pop.bind('<FocusOut>', on_focus_out)

    pop.update_idletasks()
    popup_w = max(box.winfo_width(), px(40))
    row_h = rows[0].winfo_reqheight()
    if scrollable:
        canvas.configure(height=row_h * max_rows, scrollregion=(0, 0, popup_w, row_h * len(rows)))
        pop.update_idletasks()
    popup_h = pop.winfo_reqheight()
    if round_popup(pop.winfo_id(), border, small=True):
        frame.configure(highlightthickness=0)
        pop.update_idletasks()
        popup_h = pop.winfo_reqheight()
    bx = box.winfo_rootx()
    by_below = box.winfo_rooty() + box.winfo_height() + px(2)
    left, top, right, bottom = flat_menu.work_area(bx, by_below, box)
    py = by_below if by_below + popup_h <= bottom - 4 else max(top + 4, box.winfo_rooty() - popup_h - px(2))
    pop.geometry(f'{popup_w}x{popup_h}+{flat_menu.clamp(bx, popup_w, left, right)}+{flat_menu.clamp(py, popup_h, top, bottom)}')
    flat_menu.attach_popup(pop, owner, owner_key=box)
    set_active(active[0])


def color_dropdown(box, c):
    """Replace ttk's raw PopdownWindow with a custom popup matching field corners, border and full-width rows."""
    box._dropdown_colors = dict(c)
    if flat_menu.is_active_owner(box):
        flat_menu._close_active()
    if getattr(box, '_custom_dropdown', False):
        return
    box._custom_dropdown = True

    def on_click(_e):
        if 'disabled' in box.state():
            return 'break'
        if 'readonly' in box.state():
            if flat_menu.is_active_owner(box):
                flat_menu._close_active()
            else:
                box.focus_set()
                _open_dropdown(box)
            return 'break'
        return None

    def on_key(_e):
        if 'disabled' in box.state():
            return 'break'
        if 'readonly' in box.state():
            _open_dropdown(box)
            return 'break'
        return None

    box.bind('<Button-1>', on_click)
    for key in ('<Down>', '<Up>', '<space>', '<Return>', '<F4>'):
        box.bind(key, on_key)


def flash_taskbar(hwnd, count=0):
    """count=0: flash until the user opens the window; count>0: flash exactly that many times."""
    class FLASHWINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
    flags = 0x3 if count else 0x3 | 0xC
    try:
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, flags, count, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except (OSError, AttributeError):
        pass


def attention(hwnd, sound=True):
    flash_taskbar(hwnd, count=3)
    if sound:
        play_file(os.path.join(ASSETS, 'attention.wav'))


def animations_on():
    flag = ctypes.c_int(1)
    try:
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(flag), 0):
            return bool(flag.value)
    except (OSError, AttributeError):
        pass
    return True


SWITCH_DELAYS = (16, 20, 28, 36)


def slide_switch(widget, on):
    job = getattr(widget, '_slide_job', None)
    if job:
        try:
            widget.after_cancel(job)
        except tk.TclError:
            pass
    widget._slide_job = None
    frames = Skin.SWITCH_FRAMES

    def step(i):
        try:
            if i >= frames:
                widget._slide_job = None
                widget.config(style='Switch.TCheckbutton')
                return
            widget.config(style=f'A{i + 1 if on else frames - i}.Switch.TCheckbutton')
            widget._slide_job = widget.after(SWITCH_DELAYS[i], step, i + 1)
        except tk.TclError:
            pass
    step(frames if not animations_on() else 0)


def play_file(path):
    """SND_NODEFAULT: a missing file must not play the Windows default sound. Returns False if it cannot play."""
    try:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except RuntimeError:
        return False


def play_sound(ok):
    """Own WAVs, not Windows sounds: on some PCs the error sound is empty or the same as the done sound."""
    if not play_file(os.path.join(ASSETS, 'done.wav' if ok else 'error.wav')):
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK if ok else winsound.MB_ICONHAND)
        except RuntimeError:
            pass


def on_screen(pos):
    if not (isinstance(pos, (list, tuple)) and len(pos) == 2):
        return False
    left, top, width, height = (ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
    return left <= pos[0] < left + width - 100 and top <= pos[1] < top + height - 100


def hex_rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ra, rb = hex_rgb(a), hex_rgb(b)
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(ra, rb))


def _rounded_mask(w, h, r, inset=0.0):
    """Returns a 0..1 mask at SS times the resolution."""
    _ensure_draw()
    W, H = w * SS, h * SS
    i, R = int(round(inset * SS)), max(0, int(round((r - inset) * SS)))
    m = np.zeros((H, W), np.uint8)
    x0, y0, x1, y1 = i, i, W - 1 - i, H - 1 - i
    if x1 <= x0 or y1 <= y0:
        return m
    R = min(R, (x1 - x0) // 2, (y1 - y0) // 2)
    cv2.rectangle(m, (x0 + R, y0), (x1 - R, y1), 255, -1)
    cv2.rectangle(m, (x0, y0 + R), (x1, y1 - R), 255, -1)
    for cx, cy in ((x0 + R, y0 + R), (x1 - R, y0 + R), (x0 + R, y1 - R), (x1 - R, y1 - R)):
        cv2.circle(m, (cx, cy), R, 255, -1, cv2.LINE_AA)
    return m


def _compose(w, h, layers):
    """layers: [(mask at SS resolution, colour)] painted in order -> RGBA w x h image."""
    _ensure_draw()
    rgb = np.zeros((h * SS, w * SS, 3), np.float32)
    alpha = np.zeros((h * SS, w * SS), np.float32)
    for mask, color in layers:
        a = mask.astype(np.float32) / 255
        rgb = rgb * (1 - a[..., None]) + np.array(hex_rgb(color), np.float32) * a[..., None]
        alpha = alpha + a * (1 - alpha)
    small = cv2.resize(np.dstack([rgb, alpha * 255]), (w, h), interpolation=cv2.INTER_AREA)
    a = small[..., 3:] / 255
    small[..., :3] = np.where(a > 0, small[..., :3] / np.maximum(a, 1e-6), 0)
    return small


def rounded_rect(w, h, r, fill, border=None, bw=1.0):
    _ensure_draw()
    outer = _rounded_mask(w, h, r)
    if not border:
        return _compose(w, h, [(outer, fill)])
    return _compose(w, h, [(outer, border), (_rounded_mask(w, h, r, bw), fill)])


def rounded_ring(w, h, r, color):
    _ensure_draw()
    return _compose(w, h, [(cv2.subtract(_rounded_mask(w, h, r), _rounded_mask(w, h, r, 1.0)), color)])


def stretch(img, bx, by, W=None, H=None):
    """Keep the stretched middle large: Tk tiles it, and a few-pixel middle means thousands of draws per frame
    (measured: theme change 1.1 s, opening a tool 2.3 s)."""
    _ensure_draw()
    h, w = img.shape[:2]
    if W and W > w:
        img = np.concatenate([img[:, :bx], np.repeat(img[:, bx:bx + 1], W - 2 * bx, axis=1), img[:, w - bx:]], axis=1)
    if H and H > h:
        img = np.concatenate([img[:by], np.repeat(img[by:by + 1], H - 2 * by, axis=0), img[h - by:]], axis=0)
    return img


def switch(w, h, pos, track, knob, border=None, gap=0):
    """pos: 0 = off .. 1 = on, fractions are slide frames. gap: transparent space on the right."""
    _ensure_draw()
    layers = [(_rounded_mask(w, h, h / 2), border or track)]
    if border:
        layers.append((_rounded_mask(w, h, h / 2, 1.0), track))
    knob_mask = np.zeros((h * SS, w * SS), np.uint8)
    rad = (h / 2 - max(2.0, h * 0.18)) * SS
    cx = (h / 2 + (w - h) * pos) * SS
    cv2.circle(knob_mask, (int(cx), int(h / 2 * SS)), int(rad), 255, -1, cv2.LINE_AA)
    layers.append((knob_mask, knob))
    img = _compose(w, h, layers)
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def checkbox(size, on, fill, border, mark, gap=0):
    _ensure_draw()
    r = size * CORNERS['check'] / 16
    if on:
        layers = [(_rounded_mask(size, size, r), fill)]
        m = np.zeros((size * SS, size * SS), np.uint8)
        pts = np.array([[0.25, 0.52], [0.43, 0.70], [0.76, 0.33]]) * size * SS
        cv2.polylines(m, [pts.astype(np.int32)], False, 255, max(1, int(size * 0.13 * SS)), cv2.LINE_AA)
        layers.append((m, mark))
    else:
        layers = [(_rounded_mask(size, size, r), border), (_rounded_mask(size, size, r, 1.0), fill)]
    img = _compose(size, size, layers)
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def chevron(w, h, color, gap=0, thick=1.4):
    _ensure_draw()
    m = np.zeros((h * SS, w * SS), np.uint8)
    pts = np.array([[0.15, 0.3], [0.5, 0.72], [0.85, 0.3]]) * [w * SS, h * SS]
    cv2.polylines(m, [pts.astype(np.int32)], False, 255, max(1, int(thick * SS)), cv2.LINE_AA)
    img = _compose(w, h, [(m, color)])
    return np.pad(img, ((0, 0), (0, gap), (0, 0))) if gap else img


def info_icon(size, color, ring=1.0):
    _ensure_draw()
    S = size * SS
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    c = (S - 1) / 2.0
    dx = xx - c
    half_ring = ring * SS / 2.0
    r_mid = c - half_ring
    ring_d = np.abs(np.hypot(dx, yy - c) - r_mid) - half_ring
    ring_a = np.clip(0.5 - ring_d, 0.0, 1.0)
    stem_r = max(0.5, size * 0.042 * SS)
    dot_r = max(0.6, size * 0.048 * SS)
    dot_y = c - size * 0.215 * SS
    dot_d = np.hypot(dx, yy - dot_y) - dot_r
    stem_y0 = c - size * 0.03 * SS
    stem_y1 = c + size * 0.23 * SS
    stem_d = np.hypot(dx, yy - np.clip(yy, stem_y0, stem_y1)) - stem_r
    glyph_a = np.clip(0.5 - np.minimum(dot_d, stem_d), 0.0, 1.0)
    mask = np.clip(np.maximum(ring_a, glyph_a) * 255.0, 0, 255).astype(np.uint8)
    return _compose(size, size, [(mask, color)])


def _slash(m, p, stroke, S):
    slash = max(1, int(round(0.07 * S)))
    cv2.line(m, p(0.1, 0.1), p(0.9, 0.9), 0, slash + 2 * int(round(0.10 * S)), cv2.LINE_AA)
    stroke([(0.13, 0.13), (0.87, 0.87)], slash)


_MASK_PNG_CACHE = {}
_BAR_MASK_CACHE = {}


def _tint_mask(alpha, color):
    h, w = alpha.shape
    out = np.zeros((h, w, 4), np.float32)
    a = alpha.astype(np.float32)
    nz = a > 0
    out[nz, :3] = hex_rgb(color)
    out[:, :, 3] = a
    return out


def _bar_mask(kind, size):
    _ensure_draw()
    key = (kind, size)
    cached = _BAR_MASK_CACHE.get(key)
    if cached is not None:
        return cached
    if kind in MASK_ICONS:
        raw = _MASK_PNG_CACHE.get(kind)
        if raw is None:
            raw = cv2.imdecode(np.fromfile(os.path.join(ASSETS, f'icon_{kind}.png'), np.uint8), cv2.IMREAD_UNCHANGED)[..., 3]
            _MASK_PNG_CACHE[kind] = raw
        res = cv2.resize(raw, (size, size), interpolation=cv2.INTER_AREA)
        _BAR_MASK_CACHE[key] = res
        return res
    S = size * SS
    m = np.zeros((S, S), np.uint8)
    lw = max(1, int(round(0.11 * S)))

    def p(x, y):
        return int(round(x * S)), int(round(y * S))

    def stroke(points, width=lw):
        pts = [p(*q) for q in points]
        cv2.polylines(m, [np.array(pts, np.int32)], False, 255, width, cv2.LINE_AA)
        for q in pts:
            cv2.circle(m, q, width // 2, 255, -1, cv2.LINE_AA)

    if kind in ('bell', 'bell_off'):
        dome = cv2.ellipse2Poly(p(0.5, 0.47), (int(0.25 * S), int(0.30 * S)), 0, 180, 360, 5)
        body = np.vstack([[p(0.15, 0.77)], [p(0.25, 0.63)], dome, [p(0.75, 0.63)], [p(0.85, 0.77)]]).astype(np.int32)
        cv2.fillPoly(m, [body], 255, cv2.LINE_AA)
        cv2.circle(m, p(0.5, 0.86), int(0.08 * S), 255, -1, cv2.LINE_AA)
        cv2.circle(m, p(0.5, 0.15), int(0.055 * S), 255, -1, cv2.LINE_AA)
        if kind == 'bell_off':
            _slash(m, p, stroke, S)
    elif kind in ('pin', 'pin_off'):
        cv2.fillPoly(m, [np.array([p(0.31, 0.10), p(0.69, 0.10), p(0.69, 0.21), p(0.31, 0.21)], np.int32)], 255,
                     cv2.LINE_AA)
        cv2.fillPoly(m, [np.array([p(0.39, 0.21), p(0.61, 0.21), p(0.63, 0.46), p(0.37, 0.46)], np.int32)], 255,
                     cv2.LINE_AA)
        cv2.fillPoly(m, [np.array([p(0.37, 0.46), p(0.63, 0.46), p(0.79, 0.59), p(0.21, 0.59)], np.int32)], 255,
                     cv2.LINE_AA)
        stroke([(0.5, 0.59), (0.5, 0.93)], max(1, int(round(0.075 * S))))
        if kind == 'pin_off':
            _slash(m, p, stroke, S)
    elif kind == 'shrink':
        a, b = 0.16, 0.38
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            def f(x, y):
                return (x if sx > 0 else 1 - x), (y if sy > 0 else 1 - y)
            stroke([f(a, b), f(b, b), f(b, a)])
    elif kind == 'expand':
        stroke([(0.40, 0.30), (0.16, 0.30), (0.16, 0.84), (0.70, 0.84), (0.70, 0.60)])
        stroke([(0.44, 0.56), (0.84, 0.16)])
        stroke([(0.58, 0.16), (0.84, 0.16), (0.84, 0.42)])
    elif kind == 'pause':
        for x in (0.34, 0.66):
            stroke([(x, 0.22), (x, 0.78)], max(1, int(round(0.16 * S))))
    elif kind == 'play':
        tri = [(0.32, 0.2), (0.8, 0.5), (0.32, 0.8)]
        cv2.fillPoly(m, [np.array([p(*q) for q in tri], np.int32)], 255, cv2.LINE_AA)
        stroke(tri + [tri[0]])
    elif kind == 'sun':
        cv2.circle(m, p(0.5, 0.5), int(0.19 * S), 255, -1, cv2.LINE_AA)
        for i in range(8):
            ang = i * np.pi / 4
            c, s = np.cos(ang), np.sin(ang)
            stroke([(0.5 + 0.32 * c, 0.5 + 0.32 * s), (0.5 + 0.43 * c, 0.5 + 0.43 * s)],
                   max(1, int(round(0.09 * S))))
    elif kind == 'moon':
        cv2.circle(m, p(0.46, 0.54), int(0.37 * S), 255, -1, cv2.LINE_AA)
        cv2.circle(m, p(0.66, 0.36), int(0.31 * S), 0, -1, cv2.LINE_AA)
    elif kind == 'filter':
        stroke([(0.13, 0.21), (0.87, 0.21), (0.58, 0.54), (0.58, 0.79), (0.42, 0.87), (0.42, 0.54), (0.13, 0.21)],
               max(1, int(round(0.085 * S))))
    res = cv2.resize(m, (size, size), interpolation=cv2.INTER_AREA)
    _BAR_MASK_CACHE[key] = res
    return res


def bar_icon(kind, size, color):
    """'github' and 'heart' come from Octicons (MIT); 'bug' comes from Material Symbols (Apache 2.0),
    pre-rendered as 256 px masks in assets/icon_<kind>.png."""
    return _tint_mask(_bar_mask(kind, size), color)


def arrow_icon(size, color, down):
    _ensure_draw()
    S = size * SS
    m = np.zeros((S, S), np.uint8)
    pts = ([(0.22, 0.36), (0.50, 0.64), (0.78, 0.36)] if down
           else [(0.36, 0.22), (0.64, 0.50), (0.36, 0.78)])
    pts_arr = np.array([(x * S, y * S) for x, y in pts], np.float32)
    thick = max(1, int(round(1.5 * SS * (size / 12))))
    for (x1, y1), (x2, y2) in zip(pts_arr, pts_arr[1:]):
        cv2.line(m, (int(round(x1)), int(round(y1))), (int(round(x2)), int(round(y2))), 255, thick, cv2.LINE_AA)
    return _compose(size, size, [(m, color)])


def thumb(w, h, bar, color):
    _ensure_draw()
    img = rounded_rect(bar, h, bar / 2, color)
    left = (w - bar) // 2
    return np.pad(img, ((0, 0), (left, w - bar - left), (0, 0)))


def underline(w, h, line, color):
    _ensure_draw()
    img = np.zeros((h, w, 4), np.float32)
    img[h - line:, :, :3] = hex_rgb(color)
    img[h - line:, :, 3] = 255
    return img


def png_data(rgba):
    _ensure_draw()
    bgra = np.clip(rgba, 0, 255).astype(np.uint8)[..., [2, 1, 0, 3]]
    return base64.b64encode(cv2.imencode('.png', bgra, [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes())


def _file_sig(path):
    try:
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _skin_cache_path(scale, palette):
    icons = []
    for kind in MASK_ICONS:
        icons.append((kind, _file_sig(os.path.join(ASSETS, f'icon_{kind}.png'))))
    key = json.dumps({'v': 1, 'scale': round(scale, 4), 'palette': palette,
                      'src': _file_sig(__file__), 'icons': icons}, sort_keys=True)
    digest = hashlib.sha256(key.encode('utf-8')).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), f'arkysuite-skin-v1-{digest}.json')


def _load_skin_cache(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict) and data and all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
            return {k: v.encode('ascii') for k, v in data.items()}
    except (OSError, ValueError):
        pass
    return None


def _save_skin_cache(path, drawing):
    tmp = f'{path}.{os.getpid()}.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({k: v.decode('ascii') for k, v in drawing.items()}, f, separators=(',', ':'))
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass


class Skin:
    BUTTONS = ('', 'Accent.', 'Danger.', 'Big.', 'Big.Accent.', 'Big.Danger.', 'Picture.')
    PILLS = ('muted', 'accent', 'ok', 'warn', 'bad')
    SWITCH_FRAMES = 4
    ITEM_ICON_SIZES = (16, 20, 24, 32, 40, 48)

    def __init__(self, root, style):
        self.root, self.style = root, style
        self.scale = getattr(root, 'ui_scale', None) or root.winfo_fpixels('1i') / 96
        self.images = {}
        self.colors = None
        self.created, self.radii = False, None
        self._drawn = {}
        self._item_icons = {}
        track_keyboard_focus(root)

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def pad(self, values):
        return tuple(self.px(n) for n in values)

    def tight(self, value):
        return tight(value, self.scale)

    def pane(self, parent, style='Pane.TFrame'):
        return ttk.Frame(parent, style=style, padding=self.px(PANE_PAD))

    def segments(self, parent):
        """Track of a joined choice (Seg.TRadiobutton). A smaller padding lets the halves cover its round corners."""
        return ttk.Frame(parent, style='SegTrack.TFrame', padding=self.px(SEG_PAD))

    def font(self, spec):
        return font_px(spec, self.scale)

    @staticmethod
    def button_fills(c):
        """Button fills per kind: {kind: (normal, hover, pressed)}."""
        return {'': (c['panel'], c['hover'], c['border']),
                'Accent.': (c['gold'], c['gold_hover'], mix(c['gold_hover'], c['gold_fg'], PRESSED)),
                'Danger.': (c['bad'], mix(c['bad'], c['fg'], 0.15), mix(c['bad'], c['fg'], 0.25)),
                'Ghost.': (c['panel'], c['hover'], c['border']),
                'DangerGhost.': (c['panel'], mix(c['panel'], c['bad'], 0.10), mix(c['panel'], c['bad'], 0.18)),
                'IconOn.': tuple(mix(c['bg'], c['accent'], tint) for tint in (ICON_TINT, ICON_TINT_HOVER, ICON_TINT_PRESSED))}

    def button_radii(self):
        """Corner of each button style. An image smaller than its two borders makes Tk loop forever."""
        return {name: self.px(CORNERS['action' if name.startswith('Big.') else 'control'])
                for name in (*self.BUTTONS, 'Icon.')}

    def bar_image(self, kind):
        return self.images[f'icon_{kind}'], 'disabled', self.images[f'icon_{kind}_dis']

    def item_icon(self, assets, name, size, gap=0, box=None, lead=0):
        key = (assets, name, size, gap, box, lead)
        if key not in self._item_icons:
            want = size * self.scale
            px = round(want) if want < 14.5 else min(self.ITEM_ICON_SIZES, key=lambda n: abs(n - want))
            try:
                img = (self._small_icon(assets, name, px) if px < 15 else
                       tk.PhotoImage(master=self.root, file=os.path.join(assets, 'ui', f'{name}_{px}.png')))
                if gap or box or lead:
                    width = max(img.width(), round(box * px / size)) if box else img.width()
                    left = round(lead * self.scale)
                    padded = tk.PhotoImage(master=self.root, width=left + width + round(gap * self.scale), height=img.height())
                    padded.tk.call(padded, 'copy', img, '-to', left + (width - img.width()) // 2, 0)
                    img = padded
            except tk.TclError:
                img = ''
            self._item_icons[key] = img
        return self._item_icons[key]

    def _small_icon(self, assets, name, px):
        import cv2
        import numpy as np
        big = os.path.join(assets, 'ui', f'{name}_{self.ITEM_ICON_SIZES[-1]}.png')
        if not os.path.isfile(big):
            return ''
        img = cv2.imdecode(np.fromfile(big, np.uint8), cv2.IMREAD_UNCHANGED).astype(np.float32)
        k = px / self.ITEM_ICON_SIZES[-1]
        img[..., :3] *= img[..., 3:] / 255
        img = cv2.resize(img, (max(1, round(img.shape[1] * k)), max(1, round(img.shape[0] * k))), interpolation=cv2.INTER_AREA)
        img[..., :3] *= 255 / np.maximum(img[..., 3:], 1)
        data = cv2.imencode('.png', np.clip(np.rint(img), 0, 255).astype(np.uint8))[1]
        return tk.PhotoImage(master=self.root, data=base64.b64encode(data))

    def _put_data(self, name, data):
        self._drawing[name] = data
        if name in self.images:
            self.images[name].configure(data=data)
        else:
            self.images[name] = tk.PhotoImage(master=self.root, name=f'skin_{name}', data=data)
        return self.images[name]

    def _put(self, name, rgba):
        return self._put_data(name, png_data(rgba))

    def apply(self, c):
        Tip.colors = c
        if c == self.colors:
            return
        self.colors, px = c, self.px
        self._styles(c)
        palette = tuple(sorted(c.items()))
        if palette in self._drawn:
            for name, data in self._drawn[palette].items():
                self.images[name].configure(data=data)
            return
        radii = self.radii = self.radii or self.button_radii()
        lr = px(CORNERS['check'])
        fpad = max(1, px(INFO_PAD - 1))
        ir = px(INFO_ICON) // 2 + fpad
        cr = px(CORNERS['card'])
        fr = px(CORNERS['control'])
        sr = fr - px(SEG_PAD)
        ph = px(22)
        cache_path = _skin_cache_path(self.scale, palette)
        cached = _load_skin_cache(cache_path)
        if cached is not None:
            self._drawing = {}
            for name, data in cached.items():
                self._put_data(name, data)
            self._drawn[palette] = self._drawing
            if not self.created:
                self._create(radii, lr, ir, cr, fr, sr, ph)
                self.created = True
            return
        _ensure_draw()
        self._drawing = {}
        edge = mix(c['panel'], c['border'], 0.8)

        def button(r, fill, border=None):
            size = 2 * r + px(8)
            return stretch(rounded_rect(size, size, r, fill, border), r + px(2), 0, px(320))

        def ring(r, color):
            size = 2 * r + px(8)
            return stretch(rounded_ring(size, size, r, color), r + px(2), 0, px(320))
        fills = self.button_fills(c)
        rings = {'': c['accent'], 'Accent.': c['gold_fg'], 'Danger.': c['accent_fg']}
        disabled = {}
        for name in self.BUTTONS:
            kind, r = name.removeprefix('Big.').removeprefix('Picture.'), radii[name]
            border = None if kind else edge
            for state, fill in zip(('', '_hover', '_pressed'), fills[kind]):
                self._put(f'{name}btn{state}', button(r, fill, border))
            if r not in disabled:
                disabled[r] = png_data(button(r, mix(c['bg'], c['panel'], 0.5), mix(c['bg'], c['border'], 0.5)))
            self._put_data(f'{name}btn_disabled', disabled[r])
            self._put(f'{name}ring', ring(r - px(2), rings[kind]))
        r = radii['Icon.']
        for state, fill in zip(('_hover', '_pressed'), fills[''][1:]):
            self._put(f'Icon.btn{state}', button(r, fill, edge))
        for state, fill, border in zip(('', '_hover', '_pressed'), fills['IconOn.'], (None, c['accent'], c['accent'])):
            self._put(f'IconOn.btn{state}', button(r, fill, border))
        r = radii['']
        for prefix in ('Ghost.', 'DangerGhost.'):
            for state, fill in zip(('_hover', '_pressed'), fills[prefix][1:]):
                self._put(f'{prefix}btn{state}', button(r, fill))
        lr = px(CORNERS['check'])
        self._put('label_ring', ring(lr, c['accent']))
        fpad = max(1, px(INFO_PAD - 1))
        ir = px(INFO_ICON) // 2 + fpad
        self._put('info_ring', ring(ir, c['accent']))
        self._put('none', np.zeros((px(64), px(64), 4), np.float32))
        cr = px(CORNERS['card'])
        csize = 2 * cr + px(8)
        cb_ = cr + px(2)
        self._put('card', stretch(rounded_rect(csize, csize, cr, c['card'], c['card_line']),
                                  cb_, cb_, px(720), px(300)))
        self._put('pane', stretch(rounded_rect(csize, csize, cr, c['panel'], c['card_line']),
                                  cb_, cb_, px(720), px(300)))
        sw, sh, gap = px(30), px(16), px(7)
        off_track = mix(c['card'], c['border'], 0.25)
        field_border = mix(c['card'], c['muted'], 0.75)
        self._put('sw_on', switch(sw, sh, True, c['accent'], c['accent_fg'], gap=gap))
        for i in range(1, self.SWITCH_FRAMES + 1):
            t = i / (self.SWITCH_FRAMES + 1)
            track, knob, edge = (mix(a, b, t) for a, b in ((off_track, c['accent']), (c['muted'], c['accent_fg']),
                                                           (field_border, c['accent'])))
            self._put(f'sw_anim{i}', switch(sw, sh, t, track, knob, edge, gap=gap))
        self._put('sw_on_hover', switch(sw, sh, True, c['accent_hover'], c['accent_fg'], gap=gap))
        self._put('sw_off', switch(sw, sh, False, off_track, c['muted'], field_border, gap=gap))
        self._put('sw_off_hover', switch(sw, sh, False, mix(off_track, c['border'], 0.5), c['fg'], c['fg'], gap=gap))
        self._put('sw_on_disabled', switch(sw, sh, True, c['disabled'], c['card'], gap=gap))
        self._put('sw_off_disabled', switch(sw, sh, False, c['card'], c['disabled'], c['disabled'], gap=gap))
        cb, gap = px(16), px(6)
        self._put('cb_on', checkbox(cb, True, c['accent'], c['accent'], c['accent_fg'], gap))
        self._put('cb_on_hover', checkbox(cb, True, c['accent_hover'], c['accent_hover'], c['accent_fg'], gap))
        self._put('cb_off', checkbox(cb, False, c['card'], field_border, None, gap))
        self._put('cb_off_hover', checkbox(cb, False, c['hover'], c['fg'], None, gap))
        self._put('cb_on_disabled', checkbox(cb, True, c['disabled'], c['disabled'], c['card'], gap))
        self._put('cb_off_disabled', checkbox(cb, False, c['card'], c['disabled'], None, gap))
        fr = px(CORNERS['control'])
        fb = fr + px(2)
        fsize = 2 * fr + px(8)

        def field(fill, border, bw=1.0):
            return stretch(rounded_rect(fsize, fsize, fr, fill, border, bw), fb, fb, px(240), px(48))
        self._put('field', field(c['panel'], field_border))
        self._put('field_hover', field(c['panel'], mix(field_border, c['fg'], 0.3)))
        self._put('field_focus', field(c['panel'], c['accent'], 1.6))
        self._put('field_disabled', field(mix(c['bg'], c['card'], 0.5), mix(c['card'], c['border'], 0.4)))
        self._put('field_bad', field(c['panel'], c['bad'], 1.6))
        self._put('chevron', chevron(px(10), px(6), c['muted'], gap=px(7)))
        sr = fr - px(SEG_PAD)
        ssize = 2 * fr + px(8)
        track = mix(c['card'], c['bg'], 0.6)

        def seg(fill, border=None, r=sr):
            return stretch(rounded_rect(ssize, ssize, r, fill, border), fb, fb, px(240), px(48))
        self._put('seg_track', seg(track, c['card_line'], fr))
        self._put('seg_on', seg(c['panel'], c['accent']))
        self._put('seg_off', seg(track))
        self._put('seg_off_hover', seg(mix(track, c['panel'], 0.45)))
        self._put('seg_on_disabled', seg(mix(track, c['panel'], 0.4), mix(track, c['accent'], 0.5)))
        self._put('chevron_disabled', chevron(px(10), px(6), c['disabled'], gap=px(7)))
        self._put('info', info_icon(px(INFO_ICON), c['muted']))
        self._put('info_hover', info_icon(px(INFO_ICON), c['accent']))
        tones = {'': mix(c['fg'], c['muted'], 0.3), '_on': c['accent'], '_off': c['muted'], '_dis': c['disabled']}
        for kind in BAR_ICONS:
            for suffix, color in tones.items():
                self._put(f'icon_{kind}{suffix}', bar_icon(kind, px(BAR_ICON), color))
        self._put('icon_github', bar_icon('github', px(BAR_ICON), c['fg']))
        self._put('arrow_right', arrow_icon(px(12), c['muted'], False))
        self._put('arrow_down', arrow_icon(px(12), c['muted'], True))
        tb = px(6)
        self._put('thumb', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.7)), 0, tb, None,
                                   px(400)))
        self._put('thumb_hover', stretch(thumb(px(12), px(24), px(6), mix(c['panel'], c['muted'], 0.9)), 0, tb, None,
                                         px(400)))
        self._put('thumb_none', np.zeros((px(24), px(12), 4), np.float32))
        self._put('tab', stretch(underline(px(12), px(12), px(2), c['bg']), px(4), 0, px(160)))
        self._put('tab_hover', stretch(underline(px(12), px(12), px(2), c['border']), px(4), 0, px(160)))
        self._put('tab_selected', stretch(underline(px(12), px(12), px(2), c['accent']), px(4), 0, px(160)))
        bh = px(6)
        self._put('pbar_trough', stretch(rounded_rect(px(24), bh, bh / 2, c['hover']), px(3), 0, px(400)))
        self._put('pbar', stretch(rounded_rect(px(24), bh, bh / 2, c['accent']), px(3), 0, px(400)))
        ph = px(22)
        for key in self.PILLS:
            self._put(f'pill_{key}', stretch(rounded_rect(ph + px(8), ph, ph / 2, mix(c['bg'], c[key], 0.12)),
                                             ph // 2, 0, px(240)))
        self._drawn[palette] = self._drawing
        _save_skin_cache(cache_path, self._drawing)
        if not self.created:
            self._create(radii, lr, ir, cr, fr, sr, ph)
            self.created = True

    def _styles(self, c):
        px = self.px
        self.style.configure('Seg.TRadiobutton', foreground=c['muted'], background=mix(c['card'], c['bg'], 0.6),
                             font=self.font(FONT_BODY), anchor='center',
                             padding=(px(11), 0, px(11), max(1, round(self.scale))))
        self.style.configure('SegTrack.TFrame', background=c['card'])
        self.style.map('Seg.TRadiobutton', foreground=[('disabled', c['disabled']), ('selected', c['fg']),
                                                       ('active', c['fg'])])
        self.style.configure('Hint.TLabel', background=c['panel'], foreground=c['hint'], font=self.font(FONT_BODY),
                             borderwidth=0, padding=0)
        self.style.configure('HintOff.TLabel', background=mix(c['bg'], c['card'], 0.5), foreground=c['disabled'],
                             font=self.font(FONT_BODY), borderwidth=0, padding=0)
        self.style.configure('Link.TLabel', background=c['card'], foreground=c['muted'], font=self.font(FONT_BODY))

    def _create(self, radii, lr, ir, cr, fr, sr, ph):
        s, im, px = self.style, self.images, self.px
        for prefix, normal, focus in (('', 'field', 'field_focus'), ('Bad.', 'field_bad', 'field_bad')):
            s.element_create(f'{prefix}Round.field', 'image', im[normal], ('disabled', im['field_disabled']),
                             ('focus', im[focus]), ('hover', im['field_hover'] if not prefix else im[normal]),
                             border=fr, padding=px(2), width=0, height=0, sticky='nsew')
            s.layout(f'{prefix}TEntry', [(f'{prefix}Round.field', {'sticky': 'nswe', 'children': [
                ('Entry.padding', {'sticky': 'nswe', 'children': [('Entry.textarea', {'sticky': 'nswe'})]})]})])
        s.element_create('Chevron.arrow', 'image', im['chevron'], ('disabled', im['chevron_disabled']), sticky='')
        s.layout('TCombobox', [('Round.field', {'sticky': 'nswe', 'children': [
            ('Chevron.arrow', {'side': 'right', 'sticky': ''}),
            ('Combobox.padding', {'sticky': 'nswe', 'children': [('Combobox.textarea', {'sticky': 'nswe'})]})]})])
        s.element_create('Thin.thumb', 'image', im['thumb'], ('disabled', im['thumb_none']),
                         ('pressed', im['thumb_hover']), ('active', im['thumb_hover']), border=(0, px(6), 0, px(6)),
                         height=0, sticky='ns')
        s.layout('Vertical.TScrollbar', [('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
            ('Thin.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
        s.element_create('Run.trough', 'image', im['pbar_trough'], border=(px(3), 0), sticky='ew')
        s.element_create('Run.pbar', 'image', im['pbar'], border=(px(3), 0), sticky='nswe')
        s.layout('Run.Horizontal.TProgressbar', [('Run.trough', {'sticky': 'ew', 'children': [
            ('Run.pbar', {'side': 'left', 'sticky': 'ns'})]})])
        s.element_create('Underline.tab', 'image', im['tab'], ('selected', im['tab_selected']),
                         ('active', im['tab_hover']), border=(px(4), px(2), px(4), px(4)), width=0, height=0,
                         sticky='nsew')
        s.layout('TNotebook', [])
        s.layout('TNotebook.Tab', [('Underline.tab', {'sticky': 'nswe', 'children': [
            ('Notebook.padding', {'side': 'top', 'sticky': 'nswe', 'children': [
                ('Notebook.label', {'side': 'top', 'sticky': ''})]})]})])
        for key in self.PILLS:
            s.element_create(f'{key}.pill', 'image', im[f'pill_{key}'], border=(ph // 2, ph // 2 - 1),
                             padding=(px(10), px(2)), width=0, sticky='nsew')
            s.layout(f'{key}.Pill.TLabel', [(f'{key}.pill', {'sticky': 'nswe', 'children': [
                ('Label.padding', {'sticky': 'nswe', 'children': [('Label.label', {'sticky': 'nswe'})]})]})])

        def ring(name, image, border, pad=1):
            s.element_create(name, 'image', im['none'], ('focus', 'user1', '!disabled', im[image]), border=border, padding=pad,
                             width=0, height=0, sticky='nsew')
        ring('Round.focus', 'label_ring', lr)
        ring('Info.focus', 'info_ring', ir, pad=max(1, px(INFO_PAD - 1)))

        def label(focus=''):
            node = ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})
            return [(focus, {'sticky': 'nsew', 'children': [node]})] if focus else [node]
        for name in self.BUTTONS:
            s.element_create(f'{name}Pill.button', 'image', im[f'{name}btn'],
                             ('disabled', im[f'{name}btn_disabled']), ('pressed', im[f'{name}btn_pressed']),
                             ('active', im[f'{name}btn_hover']), border=radii[name], padding=px(2), width=0,
                             height=0, sticky='nsew')
            ring(f'{name}Pill.focus', f'{name}ring', radii[name] - px(2))
            s.layout(f'{name}TButton', [(f'{name}Pill.button', {
                'sticky': 'nsew', 'children': label(f'{name}Pill.focus')})])
        s.element_create('Icon.button', 'image', im['none'], ('disabled', im['none']), ('pressed', im['Icon.btn_pressed']),
                         ('active', im['Icon.btn_hover']), border=radii['Icon.'], padding=px(2), width=0, height=0,
                         sticky='nsew')
        s.layout('Icon.TButton', [('Icon.button', {'sticky': 'nsew', 'children': label()})])
        s.element_create('IconOn.button', 'image', im['IconOn.btn'], ('disabled', im['none']),
                         ('pressed', im['IconOn.btn_pressed']), ('active', im['IconOn.btn_hover']), border=radii['Icon.'],
                         padding=px(2), width=0, height=0, sticky='nsew')
        s.layout('On.Icon.TButton', [('IconOn.button', {'sticky': 'nsew', 'children': label()})])
        for prefix in ('Ghost.', 'DangerGhost.'):
            s.element_create(f'{prefix}button', 'image', im['none'], ('disabled', im['none']),
                             ('pressed', im[f'{prefix}btn_pressed']), ('active', im[f'{prefix}btn_hover']),
                             border=radii[''], padding=px(2), width=0, height=0, sticky='nsew')
            s.layout(f'{prefix}Log.TButton', [(f'{prefix}button', {
                'sticky': 'nsew', 'children': label('Pill.focus')})])
        s.layout('Ghost.Card.TButton', [('Ghost.button', {
            'sticky': 'nsew', 'children': label('Pill.focus')})])
        s.element_create('Seg.track', 'image', im['seg_track'], border=fr, padding=px(2), width=0, height=0,
                         sticky='nsew')
        s.layout('SegTrack.TFrame', [('Seg.track', {'sticky': 'nsew'})])
        s.element_create('Seg.button', 'image', im['seg_off'], ('disabled', 'selected', im['seg_on_disabled']),
                         ('disabled', im['seg_off']), ('selected', im['seg_on']), ('active', im['seg_off_hover']),
                         border=sr, padding=px(SEG_TOTAL_PAD) - px(SEG_PAD), width=0, height=0, sticky='nsew')
        s.layout('Seg.TRadiobutton', [('Seg.button', {'sticky': 'nsew', 'children': [
            ('Radiobutton.padding', {'sticky': 'nsew', 'children': [('Round.focus', {'sticky': '', 'children': [
                ('Radiobutton.label', {'sticky': ''})]})]})]})])
        s.element_create('Round.card', 'image', im['card'], border=cr + self.px(2), padding=0, width=0, height=0,
                         sticky='nsew')
        s.layout('Card.TFrame', [('Round.card', {'sticky': 'nsew'})])
        s.element_create('Round.pane', 'image', im['pane'], border=cr + self.px(2), padding=0, width=0, height=0,
                         sticky='nsew')
        s.layout('Pane.TFrame', [('Round.pane', {'sticky': 'nsew'})])
        for name, prefix in (('Switch', 'sw'), ('Check', 'cb')):
            s.element_create(f'{name}.indicator', 'image', im[f'{prefix}_off'],
                             ('disabled', 'selected', im[f'{prefix}_on_disabled']),
                             ('disabled', im[f'{prefix}_off_disabled']),
                             ('active', 'selected', im[f'{prefix}_on_hover']), ('selected', im[f'{prefix}_on']),
                             ('active', im[f'{prefix}_off_hover']), sticky='')
        switches = [('Switch.TCheckbutton', 'Switch.indicator')]
        for i in range(1, self.SWITCH_FRAMES + 1):
            s.element_create(f'SwitchA{i}.indicator', 'image', im[f'sw_anim{i}'], sticky='')
            switches.append((f'A{i}.Switch.TCheckbutton', f'SwitchA{i}.indicator'))
        for style, ind in switches + [('TCheckbutton', 'Check.indicator')]:
            s.layout(style, [('Checkbutton.padding', {'sticky': 'nsew', 'children': [
                (ind, {'side': 'left', 'sticky': ''}),
                ('Round.focus', {'side': 'left', 'sticky': 'w', 'children': [
                    ('Checkbutton.label', {'sticky': 'nsew'})]})]})])


def confirm(widget, colors, title, message, action, cancel, danger=True):
    """Cancel is preselected; Esc and closing the window also cancel. Returns True only for the main button."""
    return _dialog(widget, colors, title, message, colors['muted'], 360,
                   [(cancel, 'plain'), (action, 'danger' if danger else 'main')]) == action


def show_help(widget, colors, title, message, lang):
    from report import text
    _dialog(widget, colors, title, message, colors['fg'], 440, [(text('close', lang), 'plain')])


def _dialog(widget, colors, title, message, message_color, wrap, buttons):
    """Waits, then returns the label pressed, or None after Esc or closing the window."""
    win, answer = open_dialog(widget, colors, title, message, message_color, wrap, buttons)
    wait_dialog(win)
    return answer[0] if answer else None


def open_dialog(widget, colors, title, message, message_color, wrap, buttons, alert=False):
    """buttons: [(label, 'main' | 'danger' | 'plain')], right to left; the first one is preselected.
    alert: a box that can open during a run. It plays the Windows sound and, like a Windows message box, blocks only its
    owner window (the Hub for an embedded tool), so Stop on the tracker still works.
    Returns (window, list that gets the label pressed)."""
    from report import ReportWindow, _round_button
    c, owner = colors, widget.winfo_toplevel()
    scale = owner.winfo_fpixels('1i') / 96

    def px(n):
        return max(1, round(n * scale))
    try:
        before = owner.grab_current()
    except (KeyError, tk.TclError):  # an open dropdown list has no Python widget
        before = None
    win = tk.Toplevel(owner, bg=c['bg'], padx=px(20), pady=px(16))
    try:
        win.withdraw()
        win.title(title)
        win.resizable(False, False)
        win.grab_before, win.blocked = before, None
        user32, outer = ctypes.windll.user32, _outer_window(owner)
        shown = user32.IsWindowVisible(owner.winfo_id()) and not user32.IsIconic(outer)  # Tk does not see a hidden Hub
        if shown:
            win.transient(owner)
        else:  # Windows hides a transient window together with its hidden or minimized owner
            win.attributes('-topmost', True)
        answer = []

        def close():
            _unblock(win)  # before the box goes, or Windows brings another program to the front
            win.destroy()

        def choose(label):
            answer.append(label)
            close()
        tk.Label(win, text=title, bg=c['bg'], fg=c['fg'], font=font_px(FONT_STRONG, scale), anchor='w',
                 justify='left', wraplength=px(wrap)).pack(fill='x')
        tk.Label(win, text=message, bg=c['bg'], fg=message_color, font=font_px(FONT_BODY, scale), wraplength=px(wrap),
                 anchor='w', justify='left').pack(fill='x', pady=(px(8), px(16)))
        row = tk.Frame(win, bg=c['bg'])
        row.pack(fill='x')
        look, made = types.SimpleNamespace(c=c, px=px, widgets={}), []
        for label, kind in buttons:
            button = _round_button(look, row, label, label, lambda label=label: choose(label), kind == 'main', chars=8,
                                   danger=kind == 'danger')
            button.pack(side='right', padx=(0, px(8) if made else 0))
            for key in ('<Return>', '<KP_Enter>'):
                button.bind(key, lambda e, b=button: b.invoke())
            made.append(button)
        win.bind('<Escape>', lambda e: close())
        win.protocol('WM_DELETE_WINDOW', close)
        dark_title_bar(win, c['bg'] == PALETTES['dark']['bg'])
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        left, top, right, bottom = ReportWindow.work_area(owner)
        if shown:
            x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
            y = owner.winfo_rooty() + (owner.winfo_height() - h) // 3
        else:
            x, y = (left + right - w) // 2, (top + bottom - h) // 3
        x, y = max(left, min(x, right - w)), max(top, min(y, bottom - h - px(40)))
        win.geometry(f'+{x}+{y}')
        win.deiconify()
        if alert:
            winsound.MessageBeep()
        made[0].focus_set()
        if alert and user32.IsWindowEnabled(outer):
            win.blocked = outer
            user32.EnableWindow(outer, False)
        if not alert or before is not None:
            win.grab_set()
    except Exception:
        _unblock(win)
        win.destroy()
        raise
    return win, answer


def _outer_window(widget):
    return ctypes.windll.user32.GetAncestor(widget.winfo_id(), 2)


def _unblock(win):
    outer, win.blocked = getattr(win, 'blocked', None), None
    if outer:
        ctypes.windll.user32.EnableWindow(outer, True)


def wait_dialog(win):
    """Gives the grab back to the window that had it. The tool may close while the dialog is open."""
    try:
        win.wait_window()
        if win.grab_before is not None and win.grab_before.winfo_viewable():
            win.grab_before.grab_set()
    except tk.TclError:
        pass
    finally:
        _unblock(win)


class Tip:
    """wrap: width in px for several lines. left: align with the widget's left edge. tag: tooltip of a canvas tag."""
    colors = PALETTES['light']

    def __init__(self, widget, text, wrap=0, left=False, tag=None):
        self.widget, self.text, self.win, self.job = widget, text, None, None
        self.wrap, self.left, self.tag = wrap, left, tag
        if tag:
            widget.tag_bind(tag, '<Enter>', lambda e: self._later(), '+')
            widget.tag_bind(tag, '<Leave>', lambda e: self._hide(), '+')
            widget.tag_bind(tag, '<ButtonPress>', lambda e: self._hide(), '+')
        else:
            for target in getattr(widget, 'tip_widgets', (widget,)):
                target.bind('<Enter>', lambda e: self._later(), '+')
                target.bind('<Leave>', lambda e: self._hide(), '+')
                target.bind('<ButtonPress>', lambda e: self._hide(), '+')
        widget.bind('<Destroy>', lambda e: e.widget is widget and self._hide(), add='+')

    def _later(self):
        self._hide()
        self.job = self.widget.after(500, self._show)

    def _show(self):
        self.job = None
        if not self.text:
            return
        scale = self.widget.winfo_fpixels('1i') / 96

        def px(n):
            return max(1, round(n * scale))
        self.win = tk.Toplevel(self.widget)
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        back, edge = self.colors['tip_bg'], mix(self.colors['tip_bg'], self.colors['tip_fg'], 0.28)
        label = tk.Label(self.win, text=self.text, bg=back, fg=self.colors['tip_fg'],
                         font=font_px(FONT_BODY, scale), padx=px(8), pady=px(4), wraplength=self.wrap,
                         justify='left', highlightthickness=1, highlightbackground=edge)
        label.pack()
        self.win.update_idletasks()
        if round_popup(self.win.winfo_id(), edge, small=True):
            label.configure(highlightbackground=back)
        if self.tag:
            self.win.geometry(f'+{self.widget.winfo_pointerx() + px(12)}+{self.widget.winfo_pointery() + px(18)}')
            return
        x = self.widget.winfo_rootx()
        if not self.left:
            x += self.widget.winfo_width() - self.win.winfo_reqwidth()
        self.win.geometry(f'+{x}+{self.widget.winfo_rooty() + self.widget.winfo_height() + px(4)}')

    def _hide(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None


INFO_GAP = 1


def animations_enabled():
    if 'unittest' in sys.modules or os.environ.get('ARKYSUITE_NO_ANIM') == '1':
        return False
    try:
        import ctypes
        val = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(val), 0)
        return bool(val.value)
    except Exception:
        return False


def _capture_client_snapshot(root):
    """Capture root's client area (excluding invisible DWM borders) via PrintWindow+GetDIBits as a PPM PhotoImage."""
    if sys.platform != 'win32':
        return None
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        user32.GetAncestor.restype = wintypes.HANDLE
        user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
        user32.GetWindowDC.restype = wintypes.HDC
        user32.GetWindowDC.argtypes = (wintypes.HWND,)
        user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
        user32.PrintWindow.argtypes = (wintypes.HWND, wintypes.HDC, wintypes.UINT)
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
        gdi32.DeleteDC.argtypes = (wintypes.HDC,)
        gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        gdi32.CreateCompatibleBitmap.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
        gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
        gdi32.GetDIBits.argtypes = (wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                    ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
        user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        top = user32.GetAncestor(wintypes.HWND(root.winfo_id()), 2) or wintypes.HWND(root.winfo_id())
        rc = wintypes.RECT()
        if not user32.GetWindowRect(top, ctypes.byref(rc)):
            return None
        win_w, win_h = rc.right - rc.left, rc.bottom - rc.top
        cx, cy = root.winfo_rootx(), root.winfo_rooty()
        cw, ch = root.winfo_width(), root.winfo_height()
        ox, oy = cx - rc.left, cy - rc.top
        if win_w <= 0 or win_h <= 0 or cw <= 0 or ch <= 0:
            return None
        if ox < 0 or oy < 0 or ox + cw > win_w or oy + ch > win_h:
            return None

        class _BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
                        ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                        ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG),
                        ('biYPelsPerMeter', wintypes.LONG), ('biClrUsed', wintypes.DWORD),
                        ('biClrImportant', wintypes.DWORD)]

        hdc = user32.GetWindowDC(top)
        if not hdc:
            return None
        mem = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, win_w, win_h)
        old = gdi32.SelectObject(mem, bmp) if (mem and bmp) else None
        try:
            if not (mem and bmp and user32.PrintWindow(top, mem, 2)):
                return None
            bmi = _BITMAPINFOHEADER(biSize=ctypes.sizeof(_BITMAPINFOHEADER), biWidth=win_w, biHeight=-win_h,
                                    biPlanes=1, biBitCount=32)
            buf = bytearray(win_w * win_h * 4)
            lines = gdi32.GetDIBits(mem, bmp, 0, win_h, (ctypes.c_char * len(buf)).from_buffer(buf),
                                    ctypes.byref(bmi), 0)
            if lines != win_h:
                return None
        finally:
            if old:
                gdi32.SelectObject(mem, old)
            if bmp:
                gdi32.DeleteObject(bmp)
            if mem:
                gdi32.DeleteDC(mem)
            user32.ReleaseDC(top, hdc)
        rgb = bytearray(cw * ch * 3)
        row_dst = cw * 3
        row_src = win_w * 4
        if ox == 0 and cw == win_w and oy == 0 and ch == win_h:
            rgb[0::3] = buf[2::4]
            rgb[1::3] = buf[1::4]
            rgb[2::3] = buf[0::4]
        else:
            for y in range(ch):
                s0 = (oy + y) * row_src + ox * 4
                s1 = s0 + cw * 4
                d0 = y * row_dst
                d1 = d0 + row_dst
                row = buf[s0:s1]
                rgb[d0:d1:3] = row[2::4]
                rgb[d0 + 1:d1:3] = row[1::4]
                rgb[d0 + 2:d1:3] = row[0::4]
        ppm = f'P6\n{cw} {ch}\n255\n'.encode('ascii') + bytes(rgb)
        return ppm, cx, cy, cw, ch
    except Exception:
        return None


def _cancel_theme_jobs(root):
    for job in getattr(root, '_theme_fade_jobs', ()):
        try:
            root.after_cancel(job)
        except tk.TclError:
            pass
    root._theme_fade_jobs = ()


def _unbind_theme_overlay(root):
    for seq, fid in getattr(root, '_theme_fade_binds', ()):
        try:
            root.unbind(seq, fid)
        except tk.TclError:
            pass
    root._theme_fade_binds = ()


def cancel_theme_fade(root):
    _cancel_theme_jobs(root)
    _unbind_theme_overlay(root)
    overlay = getattr(root, '_theme_overlay', None)
    root._theme_overlay = None
    root._theme_overlay_img = None
    root._theme_overlay_pos = None
    if overlay is not None:
        try:
            overlay.destroy()
        except tk.TclError:
            pass


def begin_theme_fade(root):
    """Cover root's client area with a click-through snapshot while colors repaint underneath."""
    if not animations_enabled():
        cancel_theme_fade(root)
        return False
    try:
        if root.state() != 'normal' or not root.winfo_ismapped():
            cancel_theme_fade(root)
            return False
    except tk.TclError:
        cancel_theme_fade(root)
        return False
    existing = getattr(root, '_theme_overlay', None)
    if existing is not None:
        try:
            if existing.winfo_exists() and float(existing.attributes('-alpha')) >= 0.99:
                _cancel_theme_jobs(root)
                return True
        except (tk.TclError, ValueError):
            pass
    cancel_theme_fade(root)
    snap = _capture_client_snapshot(root)
    if snap is None:
        return False
    ppm, cx, cy, cw, ch = snap
    try:
        overlay = tk.Toplevel(root)
        overlay.withdraw()
        overlay.overrideredirect(True)
        overlay.transient(root)
        overlay.configure(bd=0, highlightthickness=0)
        try:
            if root.attributes('-topmost'):
                overlay.attributes('-topmost', True)
        except tk.TclError:
            pass
        img = tk.PhotoImage(master=overlay, data=ppm)
        lbl = tk.Label(overlay, image=img, bd=0, highlightthickness=0, padx=0, pady=0)
        lbl.pack(fill='both', expand=True)
        overlay.geometry(f'{cw}x{ch}+{cx}+{cy}')
        overlay.attributes('-alpha', 1.0)
        overlay.deiconify()
        overlay.update_idletasks()
        if sys.platform == 'win32':
            hwnd = ctypes.windll.user32.GetParent(overlay.winfo_id()) or overlay.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            # WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x00080000 | 0x00000020 | 0x08000000)
        overlay.lift()
        overlay.update()
        root._theme_overlay = overlay
        root._theme_overlay_img = img
        root._theme_overlay_pos = (cx, cy, cw, ch)

        def on_unmap(_event=None):
            cancel_theme_fade(root)

        def on_configure(_event=None):
            pos = getattr(root, '_theme_overlay_pos', None)
            if pos is None:
                return
            try:
                now = (root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height())
            except tk.TclError:
                cancel_theme_fade(root)
                return
            if now != pos:
                cancel_theme_fade(root)

        root._theme_fade_binds = (
            ('<Unmap>', root.bind('<Unmap>', on_unmap, add='+')),
            ('<Configure>', root.bind('<Configure>', on_configure, add='+')),
            ('<Destroy>', root.bind('<Destroy>', on_unmap, add='+')),
        )
        return True
    except tk.TclError:
        cancel_theme_fade(root)
        return False


def finish_theme_fade(root, duration_ms=160):
    """Fade the active snapshot overlay from 1.0 -> 0.0 using standard cubic ease-out."""
    overlay = getattr(root, '_theme_overlay', None)
    if overlay is None:
        return
    try:
        if not overlay.winfo_exists():
            cancel_theme_fade(root)
            return
    except tk.TclError:
        cancel_theme_fade(root)
        return
    _cancel_theme_jobs(root)
    steps = max(1, duration_ms // 16)
    jobs = []
    root._theme_fade_jobs = jobs

    def set_alpha(a):
        try:
            overlay.attributes('-alpha', a)
        except tk.TclError:
            cancel_theme_fade(root)

    for i in range(1, steps):
        t = i / steps
        eased = 1.0 - (1.0 - t) ** 3
        a = max(0.0, 1.0 - eased)
        jobs.append(root.after(int(duration_ms * t), lambda v=a: set_alpha(v)))
    jobs.append(root.after(duration_ms, lambda: cancel_theme_fade(root)))


def theme_transition(root, apply_fn, duration_ms=160):
    shown = begin_theme_fade(root)
    try:
        apply_fn()
        if shown:
            root.update_idletasks()
    except Exception:
        cancel_theme_fade(root)
        raise
    if shown:
        finish_theme_fade(root, duration_ms)


def info_button(parent, skin, command, lang):
    """`lang`: function returning the language. The caller packs or grids the button (gap: px(INFO_GAP))."""
    im = skin.images
    button = ttk.Button(parent, image=(im['info'], 'active', im['info_hover']), style='Info.TButton', cursor='hand2',
                        command=command)
    tip = Tip(button, '')
    button.bind('<Enter>', lambda e: setattr(tip, 'text', support.text('tip_info', lang())), add='+')
    return button


class IconBar:
    """`commands`, `tips`: dicts keyed by ORDER. `lang`: function returning the current language.
    `report`: report(kind) opens the tool's 'bug' / 'idea' window; None means no bug button."""
    ORDER = ('sound', 'pin', 'size', 'theme')

    def __init__(self, parent, skin, commands, tips, lang=lambda: 'en', report=None):
        self.skin, self.buttons, self.tips, self.lang = skin, {}, {}, lang
        self.frame = ttk.Frame(parent)
        for key in self.ORDER:
            button = ttk.Button(self.frame, style='Icon.TButton', command=commands[key], takefocus=False)
            button.pack(side='left', padx=(skin.px(BAR_GAP) if self.buttons else 0, 0))
            self.buttons[key], self.tips[key] = button, Tip(button, tips[key])
        self.link_tips = {}
        links = [('github', 'github', support.open_repo)]
        self.report = report
        if report:
            links.append(('report', 'bug', self.report_menu))
        self.links = [key for key, _, _ in links + [('sponsor', None, None)]]
        for key, icon, command in links + [('sponsor', 'heart', self.support)]:
            button = ttk.Button(self.frame, style='Icon.TButton', command=command, takefocus=False)
            button.pack(side='left', padx=(self.link_gap(key), 0))
            tip = self.link_tips[key] = Tip(button, '')
            button.bind('<Enter>', lambda e, k=key, w=tip: setattr(w, 'text', support.text('tip_' + k, self.lang())), add='+')
            self.buttons[key] = button
            self.show(key, icon)

    def link_gap(self, key):
        return self.skin.px(LINK_GAP if key == 'github' else BAR_GAP)

    def show_links(self, visible):
        for key in self.links:
            self.buttons[key].pack_forget()
            if visible:
                self.buttons[key].pack(side='left', padx=(self.link_gap(key), 0))

    def support(self):
        support.support_menu(self.buttons['sponsor'], self.skin.colors, self.lang())

    def report_menu(self):
        return support.report_menu(self.buttons['report'], self.skin.colors, self.lang(), self.report)

    def show(self, key, icon, on=None, enabled=True, tip=None):
        """on: True = active (accent icon on tinted fill), False = off (grey icon), None = action button."""
        im, button = self.skin.images, self.buttons[key]
        tone = '' if on is None else '_on' if on else '_off'
        button.configure(style='On.Icon.TButton' if on else 'Icon.TButton',
                         image=(im[f'icon_{icon}{tone}'], 'disabled', im[f'icon_{icon}_dis']))
        button.state(['!disabled' if enabled else 'disabled'])
        if tip is not None:
            self.tips[key].text = tip


class Expander:
    def __init__(self, parent, skin, opened=False, on_toggle=None, inner='CardInner.TFrame'):
        self.skin, self.opened, self.on_toggle = skin, opened, on_toggle
        self.head = ttk.Frame(parent, style=inner, cursor='hand2')
        self.head.pack(fill='x', pady=(skin.px(8), 0))
        self.arrow = ttk.Label(self.head, style='Link.TLabel')
        self.arrow.pack(side='left')
        self.label = ttk.Label(self.head, style='Link.TLabel')
        self.label.pack(side='left', padx=(skin.px(4), 0))
        self.body = ttk.Frame(parent, style=inner)
        for widget in (self.head, self.arrow, self.label):
            widget.bind('<Button-1>', lambda e: self.toggle())
        self.show()

    def toggle(self):
        self.opened = not self.opened
        self.show()
        if self.on_toggle:
            self.on_toggle(self.opened)

    def show(self):
        self.arrow.configure(image=self.skin.images['arrow_down' if self.opened else 'arrow_right'])
        if self.opened:
            indent = self.arrow.winfo_reqwidth() + self.skin.px(4)
            self.body.pack(fill='x', after=self.head, pady=(self.skin.px(4), 0), padx=(indent, 0))
        else:
            self.body.pack_forget()


class CollapsibleSection:
    def __init__(self, parent, skin, opened=False, on_toggle=None):
        self.skin, self.opened, self.on_toggle = skin, opened, on_toggle
        self.frame = ttk.Frame(parent, style='Card.TFrame', padding=skin.pad(CARD_PAD))
        self.frame.pack(fill='x', pady=(0, skin.px(CARD_GAP)))
        self.head = ttk.Frame(self.frame, style='CardInner.TFrame', cursor='hand2')
        self.head.pack(fill='x')
        self.label = ttk.Label(self.head, style='Section.TLabel', cursor='hand2')
        self.label.pack(side='left')
        self.arrow = ttk.Label(self.head, style='Card.TLabel', cursor='hand2')
        self.arrow.pack(side='right')
        self.body = ttk.Frame(self.frame, style='CardInner.TFrame')
        for widget in (self.head, self.label, self.arrow):
            widget.bind('<Button-1>', lambda e: self.toggle())
        self.show()

    def toggle(self):
        self.opened = not self.opened
        self.show()
        if self.on_toggle:
            self.on_toggle(self.opened)

    def show(self):
        self.arrow.configure(image=self.skin.images['arrow_down' if self.opened else 'arrow_right'])
        if self.opened:
            self.body.pack(fill='x', after=self.head, pady=(self.skin.px(TITLE_GAP), 0))
        else:
            self.body.pack_forget()


class Placeholder:
    """Call refresh() after disabling / enabling the field (the text background follows it).
    `off`: returns True when the field is disabled by its own option, so the hint is hidden; a field locked only
    during a run keeps the hint."""

    def __init__(self, entry, var, text='', off=None):
        self.entry, self.var, self.off = entry, var, off
        self.edge = round(2 * entry.winfo_fpixels('1i') / 96)
        self.hint = ttk.Label(entry, text=text, style='Hint.TLabel', cursor='xterm')
        self.hint.bind('<Button-1>', lambda e: entry.instate(['disabled']) or entry.focus_set())
        var.trace_add('write', lambda *a: self.refresh())
        entry.bind('<FocusIn>', lambda e: self.refresh(), add='+')
        entry.bind('<FocusOut>', lambda e: self.refresh(), add='+')
        self.refresh()

    def refresh(self):
        try:
            typing = self.entry.focus_get() is self.entry
        except (KeyError, tk.TclError):
            typing = False
        if self.var.get() or typing or (self.off and self.off()):
            self.hint.place_forget()
            return
        self.hint.configure(style='HintOff.TLabel' if self.entry.instate(['disabled']) else 'Hint.TLabel')
        self.hint.place(relx=1.0, x=-4 - self.edge, y=self.edge, relheight=1.0, height=-2 * self.edge, anchor='ne')


class EstimateLabel(ttk.Frame):
    """Icon + compact number beside a limit input, raising leading '≈' to the digit midline on Segoe UI."""

    def __init__(self, parent, skin, text_style='Card.TLabel', image='', gap=4):
        super().__init__(parent, style='CardInner.TFrame')
        self._text = ''
        self._image = ''
        self._gap = skin.px(gap)
        self._shift = skin.px(2)
        body_font = tkfont.Font(root=self.winfo_toplevel(), font=skin.font(FONT_BODY))
        self._approx_w = body_font.measure('≈')
        self._value = ttk.Label(self, style=text_style, borderwidth=0, padding=0)
        self._approx_box = ttk.Frame(self, style='CardInner.TFrame', width=self._approx_w, height=1)
        self._approx_box.pack_propagate(False)
        self._approx = ttk.Label(self._approx_box, style=text_style, text='≈', borderwidth=0, padding=0)
        self._approx.place(relx=0.5, y=-self._shift, anchor='n')
        self._icon = ttk.Label(self, style=text_style, borderwidth=0, padding=0)
        if image:
            self.configure(image=image)

    def _layout(self):
        for w in (self._value, self._approx_box, self._icon):
            w.pack_forget()
        has_approx = self._text.startswith('≈')
        body = self._text[1:] if has_approx else self._text
        if body:
            self._value.configure(text=body)
            self._value.pack(side='right')
        if has_approx:
            self._approx_box.pack(side='right', fill='y')
        if self._image:
            self._icon.configure(image=self._image)
            self._icon.pack(side='right', padx=(0, self._gap if self._text else 0))

    def configure(self, cnf=None, **kw):
        opts = dict(cnf or {}, **kw)
        changed = False
        if 'text' in opts:
            self._text = '' if opts['text'] is None else str(opts.pop('text'))
            changed = True
        if 'image' in opts:
            self._image = opts.pop('image') or ''
            changed = True
        opts.pop('compound', None)
        if opts:
            super().configure(**opts)
        if changed:
            self._layout()

    config = configure

    def cget(self, key):
        if key == 'text':
            return self._text
        if key == 'image':
            return self._image
        if key == 'compound':
            return 'left'
        return super().cget(key)

    __getitem__ = cget

    def state(self, statespec=None):
        res = super().state(statespec)
        if statespec is not None:
            for w in (self._icon, self._approx, self._value):
                w.state(statespec)
        return res

    @property
    def tip_widgets(self):
        return (self, self._icon, self._approx_box, self._approx, self._value)
