"""Shared hero icon renderer, searchable/filterable HeroGrid, and picker dialog."""
from __future__ import annotations

import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import cv2
import numpy as np

from flat_menu import EDGE, clamp, round_popup, work_area
import hero_art
from theme import CORNERS, PALETTES
from ui_style import (ICON_TINT, ICON_TINT_HOVER, Tip, _rounded_mask, bar_icon, dark_title_bar, hex_rgb, mix,
                      png_data, rounded_rect)

FONT = 'Segoe UI'
TEXT, STRONG = 12, 14
EMPTY_FILL, EMPTY_EDGE, EMPTY_INK = PALETTES['dark']['hover'], PALETTES['dark']['disabled'], PALETTES['dark']['bg']

DEFAULT_TEXTS = {
    'search': {'en': 'Search', 'vi': 'Tìm'},
    'filter': {'en': 'Filter', 'vi': 'Lọc'},
    'filter_all': {'en': 'All', 'vi': 'All'},
    'tip_stars': {'en': 'Base stars: {n}', 'vi': 'Sao ban đầu: {n}'},
    'no_such_hero': {'en': 'No hero matches.', 'vi': 'Không có tướng nào khớp.'},
    'heroes_found': {'en': '{n} found', 'vi': 'Có {n} tướng'},
    'guess_first': {'en': 'Closest guesses first', 'vi': 'Tướng đoán gần đúng nhất ở đầu'},
    'btn_clear': {'en': 'Clear', 'vi': 'Xoá'},
}


def face(px, size=TEXT, bold=False):
    return FONT + ' Semibold' if bold else FONT, -px(size)


def default_translator(lang='en'):
    def _tr(key, **kw):
        entry = DEFAULT_TEXTS.get(key)
        text = entry.get(lang, entry['en']) if isinstance(entry, dict) else key
        return text.format(**kw) if kw else text
    return _tr


def read_art(folder, kind, code):
    try:
        return cv2.imdecode(np.fromfile(os.path.join(folder, kind, code + '.png'), np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error):
        return None


def resize_bgra(bgra, w, h):
    """Returns RGB and alpha (0..1) as float; resizing avoids black edges on transparent images."""
    if bgra.ndim != 3 or bgra.shape[2] != 4:
        bgra = cv2.cvtColor(bgra, cv2.COLOR_GRAY2BGRA if bgra.ndim == 2 else cv2.COLOR_BGR2BGRA)
    a = bgra[..., 3:].astype(np.float32) / 255
    out = cv2.resize(np.dstack([bgra[..., 2::-1] * a, a]), (w, h), interpolation=cv2.INTER_AREA)
    return out[..., :3] / np.maximum(out[..., 3:], 1e-3), out[..., 3:]


class HeroPictures:
    """PhotoImage cache for circular hero icons, filter badges, funnel icon, and rounded tiles."""

    def __init__(self, root, art_dir=None, icons_dir=None):
        self.root = root
        self.cache = {}
        self._art_dir = art_dir
        self._icons_dir = icons_dir

    def _get_art_dir(self):
        return self._art_dir() if callable(self._art_dir) else (self._art_dir or hero_art.art_dir())

    def _get_icons_dir(self):
        return self._icons_dir() if callable(self._icons_dir) else (self._icons_dir or hero_art.badge_icons_dir())

    def _keep(self, key, make):
        if key not in self.cache:
            self.cache[key] = tk.PhotoImage(master=self.root, data=png_data(make()))
        return self.cache[key]

    def icon(self, code, size, dim=False, back=None, edge=None):
        def make():
            src = read_art(self._get_art_dir(), 'round', code) if code else None
            if src is None or back:
                disc = rounded_rect(size, size, size / 2, back or EMPTY_FILL,
                                    edge or (mix(back, EMPTY_INK, 0.35) if back else EMPTY_EDGE), 1.8 if edge else 1.0)
                if src is None:
                    return disc
            rgb, a = resize_bgra(src, size, size)
            circle = cv2.resize(_rounded_mask(size, size, size / 2), (size, size), interpolation=cv2.INTER_AREA)
            a = a * circle[..., None] / 255
            if dim:
                rgb = rgb.mean(2, keepdims=True).repeat(3, 2) * 0.55
                a = a * 0.6
            if back:
                return np.dstack([disc[..., :3] * (1 - a) + rgb * a, disc[..., 3:]])
            return np.dstack([rgb, a * 255])
        return self._keep(('icon', code, size, dim, back, edge), make)

    def badge(self, name, size, light=False, dim=False):
        def make():
            src = cv2.imdecode(np.fromfile(os.path.join(self._get_icons_dir(), name + '.png'), np.uint8),
                               cv2.IMREAD_UNCHANGED)
            if src is None:
                return np.zeros((size, size, 4), np.float32)
            rgb, a = resize_bgra(src, size, size)
            if light and name in hero_art.ROLES:
                rgb = 255 - rgb
            return np.dstack([rgb, a * (110 if dim else 255)])
        return self._keep(('badge', name, size, light, dim), make)

    def funnel(self, size, color):
        return self._keep(('funnel', size, color), lambda: bar_icon('filter', size, color))

    def tile(self, w, h, r, fill, border=None):
        return self._keep(('tile', w, h, r, fill, border), lambda: rounded_rect(w, h, r, fill, border, 1.5))


class HeroGrid(ttk.Frame):
    """info: {code: {'element', 'role', 'stars'}} from hero_art.hero_info. lazy: draw only once opened.
    guesses: leading `heroes` that are near-match guesses. searching: a search or filter is active."""
    CELL_W, CELL_H, ICON = 92, 104, 48
    BADGE, CHIP, CHIP_STEP = 22, 30, 34
    STAR_CHIP, STAR_STEP, FUNNEL = 40, 44, 15

    def __init__(self, parent, pictures, px, heroes, on_click, on_info=lambda code: None,
                 is_on=lambda code: True, rows=5, columns=7, lazy=False, info=None, guesses=(),
                 on_filter=lambda: None, tr=None, filters=None, elements=None, roles=None):
        super().__init__(parent, style='CardInner.TFrame')
        self._tr = tr or default_translator('en')
        self._filters = filters or hero_art.FILTERS
        self._elements = elements or hero_art.ELEMENTS
        self._roles = roles or hero_art.ROLES
        self.guesses, self.on_filter, self.searching = guesses, on_filter, False
        self.pictures, self.px, self.on_click, self.is_on, self.columns = pictures, px, on_click, is_on, columns
        self.heroes, self.shown, self.colors = heroes, [], None
        self.info = info if info is not None else {}
        self.picked = {kind: set() for kind, _, _ in self._filters}
        self.lazy, self.late = lazy, False
        self.query = tk.StringVar(self)
        self.bar = ttk.Frame(self, style='CardInner.TFrame')
        self.bar.pack(fill='x', pady=(0, px(8)))
        self.search_label = ttk.Label(self.bar, text=self._tr('search'), style='Card.TLabel')
        self.search_label.pack(side='left', padx=(0, px(6)))
        self.entry = ttk.Entry(self.bar, textvariable=self.query, width=24)
        self.entry.pack(side='left', fill='y')
        self.filter_btn = tk.Canvas(self.bar, highlightthickness=0, cursor='hand2')
        self.filter_btn.pack(side='left', padx=(px(6), 0))
        self.filter_btn.bind('<Button-1>', lambda e: self.toggle_filter_popup())
        self.filter_btn.bind('<Enter>', lambda e: self._filter_btn_hover(True))
        self.filter_btn.bind('<Leave>', lambda e: self._filter_btn_hover(False))
        self.filter_tip = Tip(self.filter_btn, self._tr('filter'))
        self.found = ttk.Label(self.bar, style='CardMuted.TLabel')
        self.found.pack(side='left', padx=(px(10), 0))
        self._btn_looks, self._btn_hot, self._fonts = None, False, {}
        self._popup = self._popup_box = self._popup_canvas = None
        self._popup_tips, self._popup_star_tips, self.chips = [], {}, {}
        self.bind('<Destroy>', lambda e: e.widget is self and self.close_filter_popup(), add='+')
        body = ttk.Frame(self, style='CardInner.TFrame')
        body.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(body, width=px(self.CELL_W) * columns, height=px(self.CELL_H) * rows,
                                highlightthickness=0)
        self.canvas.pack(side='left', fill='both', expand=True)
        scroll = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)
        scroll.pack(side='right', fill='y')
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(-e.delta // 120 * px(40), 'units'))
        self.canvas.configure(yscrollincrement=1)
        self.canvas.bind('<Map>', lambda e: self.late and self.draw())
        self.canvas.bind('<Button-1>', lambda e: (code := self._at(e)) and self.on_click(code))
        self.canvas.bind('<Button-3>', lambda e: (code := self._at(e)) and on_info(code))
        self.canvas.bind('<Motion>', self._hover)
        self.canvas.bind('<Leave>', lambda e: self._hover(None))
        self.hot = None
        self.query.trace_add('write', lambda *_: self.draw())
        self.entry.bind('<Return>', lambda e: self.shown and on_click(self.shown[0]))

    def set_heroes(self, heroes):
        self.heroes = heroes
        self.draw()

    def filter_count(self):
        return sum(len(v) for v in self.picked.values())

    def toggle(self, kind, key):
        self.picked[kind] ^= {key}
        self._update_filter_ui()
        self.draw()

    def clear_group(self, kind):
        if not self.picked[kind]:
            return
        self.picked[kind].clear()
        self._update_filter_ui()
        self.draw()

    def _update_filter_ui(self):
        if self.colors:
            self._draw_filter_btn(self.colors)
            if self._popup and self._popup.winfo_exists():
                self._draw_filter_popup(self.colors)

    def retranslate(self):
        self.search_label.configure(text=self._tr('search'))
        self.filter_tip.text = self._tr('filter')
        for key, tip in self._popup_star_tips.items():
            tip.text = self._tr('tip_stars', n=key)
        if self.colors and self._popup and self._popup.winfo_exists():
            self._draw_filter_popup(self.colors)
            self._popup.update_idletasks()
            self._place_filter_popup()
        self.draw()

    def matches(self):
        words = self.query.get().lower().split()
        return [c for c, name in self.heroes if all(w in name.lower() for w in words)
                and all(not on or (v := self.info.get(c, {}).get(kind)) is not None and str(v) in on
                        for kind, on in self.picked.items())]

    def _measure(self, text, bold=False):
        if bold not in self._fonts:
            self._fonts[bold] = tkfont.Font(root=self, font=face(self.px, bold=bold))
        return self._fonts[bold].measure(text)

    def _draw_filter_btn(self, c):
        px, b = self.px, self.filter_btn
        count = self.filter_count()
        h = max(self.entry.winfo_reqheight(), px(24))
        icon_size = px(self.FUNNEL)
        if count:
            text, gap, pad_x = str(count), px(4), px(8)
            tw = self._measure(text, bold=True)
            w = max(h, pad_x + icon_size + gap + tw + pad_x)
            fill, hover = mix(c['card'], c['accent'], ICON_TINT), mix(c['card'], c['accent'], ICON_TINT_HOVER)
            edge = ink = c['accent']
        else:
            w = h
            fill, hover = c['panel'], c['hover']
            edge, ink = mix(c['panel'], c['border'], 0.8), mix(c['fg'], c['muted'], 0.3)
        r = px(CORNERS['control'])
        self._btn_looks = (self.pictures.tile(w, h, r, fill, edge), self.pictures.tile(w, h, r, hover, edge))
        b.delete('all')
        b.configure(width=w, height=h, bg=c['card'])
        b.create_image(0, 0, anchor='nw', image=self._btn_looks[self._btn_hot], tags='bg')
        cy = h / 2
        if count:
            left = (w - (icon_size + gap + tw)) / 2
            b.create_image(left + icon_size / 2, cy, image=self.pictures.funnel(icon_size, ink))
            b.create_text(left + icon_size + gap, cy, anchor='w', text=text, fill=ink, font=face(px, bold=True))
        else:
            b.create_image(w / 2, cy, image=self.pictures.funnel(icon_size, ink))

    def _filter_btn_hover(self, on):
        self._btn_hot = on
        if self._btn_looks:
            self.filter_btn.itemconfigure('bg', image=self._btn_looks[on])

    def toggle_filter_popup(self):
        if self._popup and self._popup.winfo_exists():
            self.close_filter_popup()
        else:
            self.open_filter_popup()

    def close_filter_popup(self, _e=None):
        pop = self._popup
        self._popup = self._popup_box = self._popup_canvas = None
        self._popup_tips, self._popup_star_tips, self.chips = [], {}, {}
        if pop is not None:
            try:
                pop.destroy()
            except tk.TclError:
                pass

    def open_filter_popup(self):
        if not self.colors:
            return
        self.close_filter_popup()
        c = self.colors
        owner = self.winfo_toplevel()
        pop = tk.Toplevel(owner)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.attributes('-topmost', True)
        box = tk.Frame(pop, bg=c['card'], bd=0, highlightthickness=1,
                       highlightbackground=c['border'], highlightcolor=c['border'])
        box.pack(fill='both', expand=True)
        canvas = tk.Canvas(box, bg=c['card'], highlightthickness=0)
        canvas.pack()
        self._popup, self._popup_box, self._popup_canvas = pop, box, canvas
        for kind, _, keys in self._filters:
            all_key = f'all_{kind}'
            canvas.tag_bind(all_key, '<Button-1>', lambda e, kind=kind: self.clear_group(kind))
            for event, on in (('<Enter>', True), ('<Leave>', False)):
                canvas.tag_bind(all_key, event, lambda e, k=all_key, on=on: self._chip_hover(k, on), add='+')
            for key in keys:
                canvas.tag_bind('f' + key, '<Button-1>', lambda e, kind=kind, key=key: self.toggle(kind, key))
                tip_text = (self._tr('tip_stars', n=key) if kind == 'stars'
                            else (self._elements if kind == 'element' else self._roles)[key])
                tip = Tip(canvas, tip_text, tag='f' + key)
                self._popup_tips.append(tip)
                if kind == 'stars':
                    self._popup_star_tips[key] = tip
                for event, on in (('<Enter>', True), ('<Leave>', False)):
                    canvas.tag_bind('f' + key, event, lambda e, key=key, on=on: self._chip_hover(key, on), add='+')
        self._draw_filter_popup(c)
        pop.update_idletasks()
        if round_popup(pop.winfo_id(), c['border']):
            box.configure(highlightbackground=c['card'], highlightcolor=c['card'])
        self._place_filter_popup()
        pop.deiconify()
        pop.focus_set()

        def check_focus():
            if self._popup is not pop:
                return
            try:
                foc = pop.focus_get()
            except tk.TclError:
                foc = None
            if foc is None or foc.winfo_toplevel() is not pop:
                self.close_filter_popup()

        pop.bind('<Escape>', self.close_filter_popup)
        pop.bind('<FocusOut>', lambda e: pop.after(60, check_focus))

    def _place_filter_popup(self):
        pop, px = self._popup, self.px
        if not (pop and pop.winfo_exists()):
            return
        owner = self.winfo_toplevel()
        pw, ph = pop.winfo_reqwidth(), pop.winfo_reqheight()
        bx = self.filter_btn.winfo_rootx() + self.filter_btn.winfo_width()
        by = self.filter_btn.winfo_rooty() + self.filter_btn.winfo_height()
        left, top, right, bottom = work_area(bx, by, pop)
        w_left, w_top = owner.winfo_rootx(), owner.winfo_rooty()
        w_right, w_bottom = w_left + owner.winfo_width(), w_top + owner.winfo_height()
        x_low = max(left + EDGE, w_left + px(4))
        x_high = min(right - pw - EDGE, w_right - pw - px(4))
        x = max(x_low, min(bx - pw, x_high)) if x_low <= x_high else clamp(bx - pw, pw, left, right)
        y = by + px(4)
        y_low = max(top + EDGE, w_top + px(4))
        y_high = min(bottom - ph - EDGE, w_bottom - ph - px(4))
        if y > y_high:
            above = self.filter_btn.winfo_rooty() - ph - px(4)
            y = above if above >= y_low else max(y_low, min(y, y_high)) if y_low <= y_high else clamp(y, ph, top, bottom)
        pop.geometry(f'+{int(x)}+{int(y)}')

    def _draw_filter_popup(self, c, theme_changed=False):
        px, f = self.px, self._popup_canvas
        if not f:
            return
        f.delete('all')
        f.configure(bg=c['card'])
        self.chips = {}
        if theme_changed and self._popup and self._popup.winfo_exists():
            self._popup_box.configure(bg=c['card'])
            edge = c['card'] if round_popup(self._popup.winfo_id(), c['border']) else c['border']
            self._popup_box.configure(highlightbackground=edge, highlightcolor=edge)
        light, size, chip = sum(hex_rgb(c['card'])) > 384, px(self.BADGE), px(self.CHIP)
        pad, gap, head_h, group_gap, r = px(12), px(4), px(20), px(10), px(CORNERS['control'])
        all_label = self._tr('filter_all')
        all_w = max(px(40), self._measure(all_label, bold=True) + px(16))
        y, max_x = pad, 0
        for n, (kind, heading, keys) in enumerate(self._filters):
            if n:
                y += group_gap
            f.create_text(pad, y, text=heading, anchor='nw', fill=c['muted'], font=face(px, bold=True))
            y += head_h
            cy, x = y + chip / 2, pad
            all_rest = self.pictures.tile(all_w, chip, r, mix(c['card'], c['border'], 0.22))
            all_chosen = self.pictures.tile(all_w, chip, r, mix(c['card'], c['accent'], 0.28), c['accent'])
            all_hover = {all_rest: self.pictures.tile(all_w, chip, r, mix(c['card'], c['border'], 0.45)),
                         all_chosen: self.pictures.tile(all_w, chip, r, mix(c['card'], c['accent'], 0.40), c['accent'])}
            all_on = not self.picked[kind]
            all_key = f'all_{kind}'
            all_back = all_chosen if all_on else all_rest
            self.chips[all_key] = all_back, all_hover[all_back]
            f.create_image(x + all_w / 2, cy, image=all_back, tags=(all_key, 'b' + all_key))
            f.create_text(x + all_w / 2, cy, text=all_label, fill=c['fg'] if all_on else c['muted'],
                          font=face(px, bold=all_on), tags=all_key)
            x += all_w + gap
            w = px(self.STAR_CHIP if kind == 'stars' else self.CHIP)
            step = px(self.STAR_STEP if kind == 'stars' else self.CHIP_STEP)
            rest, chosen = (self.pictures.tile(w, chip, r, mix(c['card'], c['border'], 0.22)),
                            self.pictures.tile(w, chip, r, mix(c['card'], c['accent'], 0.28), c['accent']))
            hover = {rest: self.pictures.tile(w, chip, r, mix(c['card'], c['border'], 0.45)),
                     chosen: self.pictures.tile(w, chip, r, mix(c['card'], c['accent'], 0.40), c['accent'])}
            for key in keys:
                cx, on = x + w / 2, key in self.picked[kind]
                dim = bool(self.picked[kind]) and not on
                back = chosen if on else rest
                self.chips[key] = back, hover[back]
                f.create_image(cx, cy, image=back, tags=('f' + key, 'b' + key))
                if kind == 'stars':
                    f.create_text(cx - px(9), cy, text=key, fill=c['muted'] if dim else c['fg'],
                                  font=face(px, bold=True), tags='f' + key)
                    f.create_text(cx + px(6), cy, text='★', fill=mix(c['card'], c['warn'], 0.55) if dim else c['warn'],
                                  font=('Segoe UI Symbol', -px(STRONG)), tags='f' + key)
                else:
                    f.create_image(cx, cy, image=self.pictures.badge(key, size, light, dim), tags='f' + key)
                x += step
            max_x = max(max_x, x - gap + pad)
            y += chip
        f.configure(width=max_x, height=y + pad)

    def _chip_hover(self, key, on):
        if self._popup_canvas and key in self.chips:
            self._popup_canvas.itemconfigure('b' + key, image=self.chips[key][on])
            self._popup_canvas.configure(cursor='hand2' if on else '')

    def _hover(self, e):
        code, c = e and self._at(e), self.colors
        if code == self.hot:
            return
        self.hot = code
        self.canvas.delete('hover')
        if not code or not c:
            return
        px, n = self.px, self.shown.index(code)
        x, y = n % self.columns * px(self.CELL_W) + px(2), n // self.columns * px(self.CELL_H)
        self.canvas.create_image(x, y, image=self._hover_tile(), anchor='nw', tags='hover')
        self.canvas.tag_lower('hover')

    def _hover_tile(self):
        px = self.px
        return self.pictures.tile(px(self.CELL_W) - px(4), px(self.CELL_H) - px(2),
                                  px(CORNERS['control']), self.colors['hover'])

    def draw(self, colors=None):
        self.colors = colors or self.colors
        if not self.colors:
            return
        c, px, names = self.colors, self.px, dict(self.heroes)
        if colors:
            self._draw_filter_btn(c)
            if self._popup and self._popup.winfo_exists():
                self._draw_filter_popup(c, theme_changed=True)
            self._hover_tile()
        self.canvas.delete('all')
        self.hot = None
        self.canvas.configure(bg=c['card'])
        self.shown = self.matches()
        self.searching = bool(self.query.get().strip() or any(self.picked.values()))
        self.found.configure(text=self._tr('heroes_found', n=len(self.shown)) if self.searching and self.shown
                             else self._tr('guess_first') if self.guesses and not self.searching else '')
        self.on_filter()
        self.late = self.lazy and not self.canvas.winfo_viewable()
        if self.late:
            return
        for n in range(min(1, len(self.shown)) if self.query.get().strip() else 0 if self.searching else len(self.guesses)):
            self.canvas.create_image(n * px(self.CELL_W) + px(2), 0, anchor='nw', image=self.pictures.tile(
                px(self.CELL_W) - px(4), px(self.CELL_H) - px(2), px(CORNERS['control']),
                mix(c['card'], c['accent'], 0.18), c['accent']))
        for n, code in enumerate(self.shown):
            x = (n % self.columns + 0.5) * px(self.CELL_W)
            y = n // self.columns * px(self.CELL_H)
            on = self.is_on(code)
            self.canvas.create_image(x, y + px(4), image=self.pictures.icon(code, px(self.ICON), not on),
                                     anchor='n', tags='i' + code)
            self.canvas.create_text(x, y + px(54), text=names[code], width=px(self.CELL_W - 4), anchor='n',
                                    justify='center', fill=c['fg'] if on else c['muted'], font=face(px), tags='t' + code)
        if not self.shown:
            self.canvas.create_text(px(8), px(8), text=self._tr('no_such_hero'), anchor='nw',
                                    fill=c['muted'], font=face(px))
        rows = -(-len(self.shown) // self.columns)
        self.canvas.configure(scrollregion=(0, 0, px(self.CELL_W) * self.columns, max(1, rows * px(self.CELL_H))))
        self.canvas.yview_moveto(0)

    def refresh(self, code):
        on = self.is_on(code)
        self.canvas.itemconfigure('i' + code, image=self.pictures.icon(code, self.px(self.ICON), not on))
        self.canvas.itemconfigure('t' + code, fill=self.colors['fg'] if on else self.colors['muted'])

    def _at(self, e):
        col = int(e.x // self.px(self.CELL_W))
        n = int(self.canvas.canvasy(e.y) // self.px(self.CELL_H)) * self.columns + col
        if col < self.columns and 0 <= n < len(self.shown):
            return self.shown[n]


class HeroPickerDialog(tk.Toplevel):
    """Modal/transient hero picker reusing HeroGrid with search and element/role/grade filters."""

    def __init__(self, parent, pictures, px, colors, title, heroes, info, choose,
                 *, dark=False, can_clear=False, disabled_codes=(), tr=None, columns=6, rows=4):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.choose = choose
        self.disabled = frozenset(disabled_codes)
        translate = tr or default_translator('en')
        box = ttk.Frame(self, style='CardInner.TFrame', padding=px(10))
        box.pack(fill='both', expand=True)
        self.grid_ = HeroGrid(box, pictures, px, heroes, self._pick,
                              is_on=lambda code: code not in self.disabled,
                              columns=columns, rows=rows, info=info, tr=translate)
        self.grid_.pack(fill='both', expand=True)
        if can_clear:
            ttk.Button(self.grid_.bar, text=translate('btn_clear'), style='Card.TButton',
                       command=lambda: self._done(None)).pack(side='right')
        self.grid_.draw(colors)
        self.configure(bg=colors['card'])
        self.bind('<Escape>', lambda _e: self.destroy())
        self.update_idletasks()
        pw, ph = self.winfo_reqwidth(), self.winfo_reqheight()
        rx = parent.winfo_rootx() + max(0, (parent.winfo_width() - pw) // 2)
        ry = parent.winfo_rooty() + max(0, (parent.winfo_height() - ph) // 2)
        self.geometry(f'+{rx}+{ry}')
        dark_title_bar(self, dark)
        self.deiconify()
        self.grid_.entry.focus_force()

    def _pick(self, code):
        if code in self.disabled:
            return
        self._done(code)

    def _done(self, value):
        self.destroy()
        self.choose(value)
