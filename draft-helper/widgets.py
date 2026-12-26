import functools
import os
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import cv2
import numpy as np

import advisor
import art
from flat_menu import EDGE, clamp, round_popup, work_area
from i18n import t
from numfmt import NO_DATA, percent
from theme import CORNERS
from tracker import GUARD, SIDES
from ui_style import (ICON_TINT, ICON_TINT_HOVER, PALETTES, Tip, _rounded_mask, animations_enabled, bar_icon, hex_rgb, mix,
                      png_data, rounded_rect, stretch)

FONT = 'Segoe UI'
TEXT, STRONG, LARGE = 12, 14, 20
EMPTY_FILL, EMPTY_EDGE, EMPTY_INK = PALETTES['dark']['hover'], PALETTES['dark']['disabled'], PALETTES['dark']['bg']
CARD_W, CARD_H, CARD_GAP, MID_W, NAME_W = 192, 58, 4, 104, 106
BOARD_W = 2 * CARD_W + MID_W
WIN_W, STRIP_H, STRIP_UNREAD = 92, 52, 3
DETAILS_W = 568
LEAD_H, BEST_H, HEAD_H, ROW_H = 24, 92, 22, 46
PAIR_H, PAIR_HEAD, MATES_H, RISK_H = 38, 24, 62, 76
BAN_HEAD, BAN_H = 26, 106
ROWS_WITH_PAIRS = 3
MINE_H, PREPARE_H, ORDER_W, FIRST_W = 30, 80, 74, 52
FULL_H, COMPACT_H = 500, 432
COLUMN_GAP, TIP_W = 12, 340
FRAME_MS, GLOW_MS, LOCK_MS, SLIDE_MS = 16, 180, 150, 200
ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'icons')
FILTERS = (('element', 'Element', tuple(advisor.ELEMENTS)), ('role', 'Class', tuple(advisor.ROLES)),
           ('stars', 'Grade', tuple(reversed(advisor.STARS))))


def face(px, size=TEXT, bold=False):
    return FONT + ' Semibold' if bold else FONT, -px(size)


class Motion:
    """step(k) gets k from 0 to 1, easing out. When Windows animations are off, step(1) is called at once."""

    def __init__(self, widget):
        self.widget, self.jobs = widget, {}

    def run(self, name, ms, step):
        self.cancel(name)
        if not animations_enabled():
            step(1.0)
            return
        start = time.perf_counter()

        def frame():
            part = min(1.0, (time.perf_counter() - start) * 1000 / ms)
            if part < 1:
                self.jobs[name] = self.widget.after(FRAME_MS, frame)
            else:
                self.jobs.pop(name, None)
            step(1 - (1 - part) ** 3)
        frame()

    def cancel(self, name=None):
        for key in [name] if name else list(self.jobs):
            if job := self.jobs.pop(key, None):
                self.widget.after_cancel(job)


class Glow:
    LEVELS, RISE = 4, 0.35

    def __init__(self, card, skin):
        self.card, self.skin, self.motion, self.images, self.drawn = card, skin, Motion(card), {}, {}

    def prepare(self, kind):
        if not animations_enabled():
            return
        c, px, style = self.skin.colors, self.skin.px, self.skin.style
        look = c['card'], c['border'], c[kind]
        if self.drawn.get(kind) == look:
            return
        self.drawn[kind] = look
        r, plain = px(CORNERS['card']), mix(c['card'], c['border'], 0.55)
        size, edge = 2 * r + px(8), r + px(2)
        for level in range(1, self.LEVELS + 1):
            k, name = level / self.LEVELS, f'{kind}{level}.Glow'
            data = png_data(stretch(rounded_rect(size, size, r, c['card'], mix(plain, c[kind], k), 1 + k), edge, edge, px(360), px(240)))
            if name in self.images:
                self.images[name].configure(data=data)
                continue
            self.images[name] = tk.PhotoImage(master=self.card, data=data)
            style.element_create(name, 'image', self.images[name], border=edge, padding=0, width=0, height=0, sticky='nsew')
            style.layout(f'{name}.Card.TFrame', [(name, {'sticky': 'nsew'})])

    def flash(self, kind):
        self.prepare(kind)

        def step(k):
            strength = k / self.RISE if k < self.RISE else (1 - k) / (1 - self.RISE)
            level = round(strength * self.LEVELS)
            self.card.configure(style=f'{kind}{level}.Glow.Card.TFrame' if level else 'Card.TFrame')
        self.motion.run('glow', GLOW_MS, step)


def _read(kind, code):
    try:
        return cv2.imdecode(np.fromfile(os.path.join(art.ART, kind, code + '.png'), np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error):
        return None


def _resize(bgra, w, h):
    """Returns RGB and alpha (0..1) as float; resizing avoids black edges on transparent images."""
    if bgra.ndim != 3 or bgra.shape[2] != 4:
        bgra = cv2.cvtColor(bgra, cv2.COLOR_GRAY2BGRA if bgra.ndim == 2 else cv2.COLOR_BGR2BGRA)
    a = bgra[..., 3:].astype(np.float32) / 255
    out = cv2.resize(np.dstack([bgra[..., 2::-1] * a, a]), (w, h), interpolation=cv2.INTER_AREA)
    return out[..., :3] / np.maximum(out[..., 3:], 1e-3), out[..., 3:]


@functools.lru_cache(maxsize=64)
def _card_back(w, h, r, fill, border):
    """Shared by cards of the same colour (drawing takes 3-6 ms): copy before drawing on it."""
    return rounded_rect(w, h, r, fill, border, 1.6 if border else 1.0)


def _card_pixels(code, side, w, h, r, base, border, state, color, banned_bg):
    """state: '' | 'banned' | 'held'."""
    light = sum(hex_rgb(base)) > 600
    tint = 0.15 if state == 'held' else 0.30 if code else 0.10 if light else 0.07
    fill = mix(banned_bg if state == 'banned' else base, color, tint)
    edge = border or (None if code else mix(base, color, 0.25 if light else 0.40))
    out = _card_back(w, h, r, fill, edge).copy()
    src = _read('wide', code) if code else None
    if src is not None:
        pw = min(round(w * 0.5), round(src.shape[1] * h / src.shape[0]))
        rgb, a = _resize(src, round(src.shape[1] * h / src.shape[0]), h)
        rgb, a = rgb[:, -pw:], a[:, -pw:]
        fade = np.clip(np.linspace(0, 2.2, pw), 0, 1)[None, :, None]
        if side == 'me':
            rgb, a, fade = rgb[:, ::-1], a[:, ::-1], fade[:, ::-1]
        x = 0 if side == 'me' else w - pw
        a = a * fade
        if state == 'held':
            a = a * 0.55
        out[:, x:x + pw, :3] = out[:, x:x + pw, :3] * (1 - a) + rgb * a
        if border:
            edge = cv2.resize(cv2.subtract(_rounded_mask(w, h, r), _rounded_mask(w, h, r, 1.6)), (w, h),
                              interpolation=cv2.INTER_AREA)[..., None] / 255
            out[..., :3] = out[..., :3] * (1 - edge) + np.array(hex_rgb(border)) * edge
    if state == 'banned':
        out[..., :3] = out[..., :3].mean(2, keepdims=True) * 0.45
    return out


class Pictures:
    def __init__(self, root):
        self.root, self.cache = root, {}

    def _keep(self, key, make):
        if key not in self.cache:
            self.cache[key] = tk.PhotoImage(master=self.root, data=png_data(make()))
        return self.cache[key]

    def icon(self, code, size, dim=False, back=None, edge=None):
        def make():
            src = _read('round', code) if code else None
            if src is None or back:
                disc = rounded_rect(size, size, size / 2, back or EMPTY_FILL,
                                    edge or (mix(back, EMPTY_INK, 0.35) if back else EMPTY_EDGE), 1.8 if edge else 1.0)
                if src is None:
                    return disc
            rgb, a = _resize(src, size, size)
            circle = cv2.resize(_rounded_mask(size, size, size / 2), (size, size), interpolation=cv2.INTER_AREA)
            a = a * circle[..., None] / 255
            if dim:
                rgb = rgb.mean(2, keepdims=True).repeat(3, 2) * 0.55
                a = a * 0.6
            if back:
                return np.dstack([disc[..., :3] * (1 - a) + rgb * a, disc[..., 3:]])
            return np.dstack([rgb, a * 255])
        return self._keep(('icon', code, size, dim, back, edge), make)

    def item(self, kind, code, size):
        def make():
            src, out = _read(kind, code), np.zeros((size, size, 4), np.float32)
            if src is None:
                return rounded_rect(size, size, size / 4, EMPTY_FILL)
            k = size / max(src.shape[:2])
            w, h = max(1, round(src.shape[1] * k)), max(1, round(src.shape[0] * k))
            rgb, a = _resize(src, w, h)
            x, y = (size - w) // 2, (size - h) // 2
            out[y:y + h, x:x + w] = np.dstack([rgb, a * 255])
            return out
        return self._keep((kind, code, size), make)

    def badge(self, name, size, light=False, dim=False):
        def make():
            src = cv2.imdecode(np.fromfile(os.path.join(ICONS, name + '.png'), np.uint8), cv2.IMREAD_UNCHANGED)
            if src is None:
                return np.zeros((size, size, 4), np.float32)
            rgb, a = _resize(src, size, size)
            if light and name in advisor.ROLES:
                rgb = 255 - rgb
            return np.dstack([rgb, a * (110 if dim else 255)])
        return self._keep(('badge', name, size, light, dim), make)

    def funnel(self, size, color):
        return self._keep(('funnel', size, color), lambda: bar_icon('filter', size, color))

    def tile(self, w, h, r, fill, border=None):
        return self._keep(('tile', w, h, r, fill, border), lambda: rounded_rect(w, h, r, fill, border, 1.5))

    def bar(self, w, h, split, left, right):
        def make():
            out = rounded_rect(w, h, h / 2, right).copy()
            out[:, :split] = rounded_rect(w, h, h / 2, left)[:, :split]
            if 0 < split < w:
                out[:, max(0, split - 1):split + 1] = 0
            return out
        return self._keep(('bar', w, h, split, left, right), make)

    def card(self, code, side, w, h, r, base, border, state, color, banned_bg):
        return self._keep(('card', code, side, w, h, base, border, state, color, banned_bg),
                          lambda: _card_pixels(code, side, w, h, r, base, border, state, color, banned_bg))


class DraftCanvas(tk.Canvas):
    def __init__(self, parent, pictures, px, on_click, on_info, **kw):
        super().__init__(parent, highlightthickness=0, **kw)
        self.pictures, self.px, self.on_click, self.on_info = pictures, px, on_click, on_info
        self.tips = {name: Tip(self, '', wrap=px(TIP_W), tag=name) for name in ('win', 'preban_miss', 'first', 'unread')}
        self.motion, self.draft, self.split = Motion(self), None, None

    def _bind_key(self, key):
        tag = ''.join(map(str, key))
        self.tag_bind(tag, '<Button-1>', lambda e: self.on_click(key))
        self.tag_bind(tag, '<Button-3>', lambda e: self.on_info(key))
        self._bind_hand(tag)

    def _bind_hand(self, tag):
        self.tag_bind(tag, '<Enter>', lambda e: self.configure(cursor='hand2'), add='+')
        self.tag_bind(tag, '<Leave>', lambda e: self.configure(cursor=''), add='+')

    def _start(self, d, c):
        self.motion.cancel()
        same, self.draft = d is self.draft, d
        if not same:
            self.split = None
        for name, tip in self.tips.items():
            tip._hide()
            tip.text = t({'win': 'tip_win', 'preban_miss': 'tip_preban_missing', 'first': 'tip_first_rate',
                          'unread': 'tip_unread'}[name])
        self.delete('all')
        self.configure(bg=c['card'], cursor='')
        return same

    def _preban(self, d, side, i, x, y, size, c):
        px, hero, tag = self.px, d.prebans[side][i], f'preban{side}{i}'
        miss = hero is None and (d.stage in ('my_turn', 'opp_turn') or any(d.count(s) for s in SIDES))
        back = mix(c['card'], c['warn'], 0.16) if miss else c['slot']
        tags = (tag, 'preban_miss') if miss else tag
        self.create_image(x, y, image=self.pictures.icon(hero, size, back=back, edge=c['warn'] if miss else None), tags=tags)
        if hero is None:
            cx, cy, arm = round(x), round(y), max(4, px(5))
            plus_color = c['warn'] if miss else (c['accent'] if c['slot'] else c['muted'])
            plus_w = max(1, round(px(1.5)))
            self.create_line(cx - arm, cy, cx + arm + 1, cy, fill=plus_color, width=plus_w, tags=tags)
            self.create_line(cx, cy - arm, cx, cy + arm + 1, fill=plus_color, width=plus_w, tags=tags)

    def _win(self, mid, win, c):
        px, half = self.px, self.px(WIN_W) // 2
        self.create_text(mid, px(8), text=t('win_chance'), fill=c['muted'], font=face(px), tags='win')
        top, height = px(19), px(10)
        if win is None:
            self.split = None
            track = mix(c['card'], c['border'], 0.45)
            self.create_image(mid - half, top, anchor='nw', tags='win', image=self.pictures.bar(2 * half, height, 0, track, track))
            for x, anchor in ((mid - half, 'w'), (mid + half, 'e')):
                self.create_text(x, px(40), text=NO_DATA, anchor=anchor, fill=c['muted'], font=face(px, bold=True), tags='win')
            return
        split, colors = round(2 * half * win), (mix(c['card'], c['accent'], 0.85), mix(c['card'], c['opp'], 0.85))
        start = split if self.split is None else self.split
        bar = self.create_image(mid - half, top, anchor='nw', tags='win', image=self.pictures.bar(2 * half, height, split, *colors))

        def slide(k):
            self.split = round(start + (split - start) * k)
            self.itemconfigure(bar, image=self.pictures.bar(2 * half, height, self.split, *colors))
        if start == split:
            self.split = split
        else:
            self.motion.run('win', SLIDE_MS, slide)
        mine = round(win * 100)
        for x, anchor, color, pct in ((mid - half, 'w', 'accent', mine), (mid + half, 'e', 'opp', 100 - mine)):
            self.create_text(x, px(40), text=f'{pct}%', anchor=anchor, fill=c[color], font=face(px, bold=True), tags='win')


class Board(DraftCanvas):
    def __init__(self, parent, pictures, px, names, on_click, on_info):
        super().__init__(parent, pictures, px, on_click, on_info, width=px(BOARD_W), height=5 * px(CARD_H) + 4 * px(CARD_GAP))
        self.names, self.looks, self.fading = names, {}, []
        for side in SIDES:
            for key in [('pick', side, i) for i in range(5)] + [('preban', side, i) for i in range(2)]:
                self._bind_key(key)

    def render(self, d, colors, active, win=None, first=None):
        """active: (side, card) or None; win: own win chance 0-1 or None.
        first: {opponent hero: share of matches it goes first}, heroes without data are absent."""
        px, c = self.px, colors
        looks, before, locked = {}, self.looks if self._start(d, c) else {}, []
        w, h = px(CARD_W), px(CARD_H)
        for side in SIDES:
            mine = side == 'me'
            x = 0 if mine else px(BOARD_W) - w
            for i in range(5):
                y = i * (h + px(CARD_GAP))
                hero, held = d.picks[side][i], None
                if hero is None and d.stage:
                    held = d.held[side][i]
                banned = d.banned[side] == i
                border = c['accent' if mine else 'opp'] if active == (side, i) else None
                tag = f'pick{side}{i}'
                look = (hero or held, side, w, h, px(CORNERS['control']), c['card'], border,
                        'banned' if banned else 'held' if held else '', c['accent' if mine else 'opp'], c['banned_bg'])
                card = self.create_image(x, y, image=self.pictures.card(*look), anchor='nw', tags=tag)
                looks[side, i] = hero, look
                old_hero, old_look = before.get((side, i), (hero, look))
                if hero and not old_hero:
                    locked.append((card, old_look, look))
                no = d.pick_no(side, i)
                inner = x + w - px(8) if mine else x + px(8)
                main, second = ('banned_fg', 'banned_fg') if banned else ('fg', 'fg') if hero else ('muted', 'muted')
                if no:
                    self.create_text(inner, y + px(4), text=f'#{no}', anchor='ne' if mine else 'nw', tags=tag, fill=c[second],
                                     font=face(px, bold=True))
                if hero or held:
                    text = self.names.get(hero or held, hero or held)
                    self.create_text(inner, y + h / 2 + px(9), text=text, width=px(NAME_W), anchor='e' if mine else 'w',
                                     justify='right' if mine else 'left', tags=tag, fill=c[main], font=face(px))
                elif i == GUARD:
                    self.create_text(x + w / 2, y + h / 2, text=t('cannot_be_banned'), fill=c['muted'], font=face(px), tags=tag)
                if banned:
                    bx = x + px(44) if mine else x + w - px(44)
                    word = self.create_text(bx, y + h / 2, text=t('banned'), fill=c['banned'], font=face(px, bold=True), tags=tag)
                    x0, _, x1, _ = self.bbox(word)
                    plate = self.pictures.tile(x1 - x0 + px(12), px(20), px(CORNERS['control']), c['banned_bg'])
                    self.tag_lower(self.create_image(bx, y + h / 2, image=plate, tags=(tag, 'plate')), word)
                elif not mine and (first or {}).get(hero) is not None:
                    rate = first[hero]
                    self.create_text(x + px(36), y + px(4), text=t('first_rate', pct=f'{rate:.0%}'), anchor='nw', tags=(tag, 'first'),
                                     fill=c['warn' if rate >= 0.5 else 'fg'], font=face(px))
        self.looks, self.fading = looks, []
        if locked and animations_enabled():
            self._fade(locked)
        mid, size = px(BOARD_W) / 2, px(40)
        self._win(mid, win, c)
        top = (int(self['height']) - 2 * size - px(30)) / 2
        self.create_text(mid, top, text=t('prebans'), fill=c['muted'], font=face(px))
        for s, side in enumerate(SIDES):
            x = mid + (px(24) if s else -px(24))
            self.create_text(x, top + px(18), text=t('side_opp' if s else 'side_me'), fill=c['opp' if s else 'accent'],
                             font=face(px, bold=True))
            for i in range(2):
                self._preban(d, side, i, x, top + px(50) + i * (size + px(4)), size, c)


    def _fade(self, locked):
        """locked: [(canvas item, card before, card now)], cards as Pictures.card arguments."""
        self.fading = [(card, _card_pixels(*old), _card_pixels(*new), tk.PhotoImage(master=self), self.itemcget(card, 'image'))
                       for card, old, new in locked]

        def step(k):
            for card, old, new, photo, final in self.fading:
                if k < 1:
                    photo.configure(data=png_data(old + (new - old) * k))
                self.itemconfigure(card, image=photo if k < 1 else final)
        self.motion.run('lock', LOCK_MS, step)


class Strip(DraftCanvas):
    def __init__(self, parent, pictures, px, on_click, on_info):
        super().__init__(parent, pictures, px, on_click, on_info, width=px(BOARD_W), height=px(STRIP_H))
        for side in SIDES:
            for i in range(2):
                self._bind_key(('preban', side, i))
        self.missing = []
        for n in range(STRIP_UNREAD):
            tag = f'unread{n}'
            self.tag_bind(tag, '<Button-1>', lambda e, n=n: self.on_click(self.missing[n]))
            self._bind_hand(tag)

    def render(self, d, colors, win, unread):
        """unread: advisor.unread(d)."""
        px, c = self.px, colors
        self._start(d, c)
        self.create_text(0, px(8), text=t('prebans'), anchor='w', fill=c['muted'], font=face(px))
        size, y, x = px(32), px(34), 0
        for side, color in (('me', 'accent'), ('opp', 'opp')):
            item = self.create_text(x, y, text=t('side_' + side), anchor='w', fill=c[color], font=face(px, bold=True))
            x = self.bbox(item)[2] + px(6) + size / 2
            for i in range(2):
                self._preban(d, side, i, x, y, size, c)
                x += size + px(4)
            x += px(12) - size / 2
        self._win(px(BOARD_W) * 0.62, win, c)
        self.missing = [('pick', side, slot) for side, slot, _ in unread[:STRIP_UNREAD]]
        if not unread:
            return
        w, h, gap = px(34), px(26), px(6)
        left = px(BOARD_W) - STRIP_UNREAD * w - (STRIP_UNREAD - 1) * gap
        self.create_text(left, px(8), text=t('unread'), anchor='w', fill=c['warn'], font=face(px))
        chip = self.pictures.tile(w, h, px(CORNERS['control']), mix(c['card'], c['warn'], 0.16), c['warn'])
        for n, (_, _, no) in enumerate(unread[:STRIP_UNREAD]):
            more = len(unread) - STRIP_UNREAD + 1
            text = f'+{more}' if n == STRIP_UNREAD - 1 and more > 1 else f'#{no}'
            x, tags = left + n * (w + gap), (f'unread{n}', 'unread')
            self.create_image(x, y - h // 2, image=chip, anchor='nw', tags=tags)
            self.create_text(x + w / 2, y, text=text, fill=c['fg'], font=face(px, bold=True), tags=tags)


class HeroCanvas(tk.Canvas):
    def __init__(self, parent, pictures, px, on_click, on_info, **kw):
        super().__init__(parent, highlightthickness=0, **kw)
        self.pictures, self.px, self.colors, self.fonts = pictures, px, None, {}
        self.on_click = on_click
        self.areas, self.looks, self.hot = [], {}, None
        self.bind('<Motion>', lambda e: self._light(self._at(e)))
        self.bind('<Leave>', lambda e: self._light(None))
        self.bind('<Button-1>', lambda e: (a := self._at(e)) and self._press(a))
        self.bind('<Button-3>', lambda e: (a := self._at(e)) and on_info(a[6]))

    def _press(self, area):
        self.on_click(area[5], area[6])

    def _at(self, e):
        x, y = self.canvasx(e.x), self.canvasy(e.y)
        return next((a for a in self.areas if a[0] <= x < a[2] and a[1] <= y < a[3]), None)

    def _light(self, area):
        bg = area and area[4]
        if bg == self.hot:
            return
        for item, on in ((self.hot, False), (bg, True)):
            if item:
                self.itemconfigure(item, **self.looks[item][on])
        self.hot = bg
        self.configure(cursor='hand2' if bg else '')

    def clear(self, colors):
        self.delete('all')
        self.colors, self.areas, self.looks, self.hot = colors, [], {}, None
        self.configure(bg=colors['card'], cursor='')

    def row(self, x0, y0, x1, y1, heroes, splits=()):
        bg = self.back(x0, y0, x1, y1)
        self.areas += [(left, y0, right, y1, bg, heroes, h) for left, right, h in zip((x0, *splits), (*splits, x1), heroes)]

    def back(self, x0, y0, x1, y1):
        bg = self.create_rectangle(x0, y0, x1, y1, fill=self.colors['card'], outline='')
        self.looks[bg] = {'fill': self.colors['card']}, {'fill': self.colors['hover']}
        return bg

    def measure(self, text, size=TEXT, bold=False):
        if (size, bold) not in self.fonts:
            self.fonts[size, bold] = tkfont.Font(root=self, font=face(self.px, size, bold))
        return self.fonts[size, bold].measure(text)

    def label(self, x, y, text, color='fg', size=TEXT, bold=False, anchor='w', width=None, tags=()):
        if width:
            text = self._fit(text, width, size, bold)
        return self.create_text(x, y, text=text, anchor=anchor, fill=self.colors.get(color, color), font=face(self.px, size, bold),
                                tags=tags)

    def segments(self, x, y, parts, right):
        """parts: [(text, colour, item tag)]."""
        for n, (text, color, tags) in enumerate(parts):
            if n:
                self.label(x, y, ' · ', 'muted')
                x += self.measure(' · ')
            if x >= right:
                return
            text = self._fit(text, right - x)
            self.label(x, y, text, color, tags=tags)
            x += self.measure(text)

    def _fit(self, text, width, size=TEXT, bold=False):
        if self.measure(text, size, bold) <= width:
            return text
        while text and self.measure(text + '…', size, bold) > width:
            text = text[:-1]
        return text.rstrip(' ·') + '…'


def item_codes(code):
    return list(dict.fromkeys(code.split('+')))


def item_name(code, names):
    parts = code.split('+')
    return ' + '.join(names.get(c, c) + (f' x{parts.count(c)}' if parts.count(c) > 1 else '') for c in item_codes(code))


def tone(v):
    return 'ok' if v >= 0.01 else 'bad' if v <= -0.01 else 'fg'


THREAT_TONE = {'threat_high': 'bad', 'threat_medium': 'warn', 'threat_low': 'fg'}


class Suggestions(HeroCanvas):
    """rows: heroes of each row shown (a pair row has 2). Fixed frame size per mode keeps suggestions still
    when the note line toggles."""
    COLUMNS = {'pick': (('picked', 56), ('win', 56), ('ban_risk', 70)), 'preban': (('first', 84), ('second', 94)),
               'opp_pick': (('picked', 56), ('threat', 76), ('ban_risk', 70)), 'ban': (('banned', 50), ('win_after', 100))}

    def __init__(self, parent, pictures, px, adviser, on_click, on_info, items=None, on_ban=None):
        super().__init__(parent, pictures, px, on_click, on_info, width=px(BOARD_W), height=px(FULL_H))
        self.adviser, self.rows, self.items = adviser, [], items or {'sets': {}, 'artifacts': {}}
        self.on_ban, self.ban_cells = on_ban, {}
        self.tips = {name: Tip(self, '', wrap=px(TIP_W), tag='head_' + name)
                     for name in ('picked', 'banned', 'win', 'ban_risk', 'first', 'second', 'first_rate', 'threat', 'win_after', 'replies',
                                  'order')}

    def set_compact(self, compact):
        self.configure(height=self.px(COMPACT_H if compact else FULL_H))

    def _press(self, area):
        if area[4] in self.ban_cells:
            self.on_ban(*self.ban_cells[area[4]])
        else:
            super()._press(area)

    def clear(self, colors):
        super().clear(colors)
        self.ban_cells = {}
        for name, tip in self.tips.items():
            tip._hide()
            tip.text = t('tip_first_rate' if name == 'first_rate' else 'tip_col_' + name)

    def _cells(self, kind, row):
        if kind == 'preban':
            return [(f"{row['first']:.0%}", 'fg'), (f"{row['second']:.0%}", 'fg')]
        if advisor.sample_key(row['matches']) == 'sample_none':
            return [(NO_DATA, 'muted')] * len(self.COLUMNS[kind])
        share = f"{row['share']:.0%}", 'fg'
        if kind == 'ban':
            return [share, (f"{row['win']:.0%}", 'ok' if row['win_change'] >= advisor.WORTH else 'fg')]
        return [share, self._effect(kind, row), (f"{row['ban_rate']:.0%}", 'fg')]

    @staticmethod
    def _effect(kind, row):
        if kind != 'opp_pick':
            return f"{row['win_change'] * 100:+.1f}", tone(row['win_change'])
        key = advisor.threat_key(row['win_change'])
        return t(key), THREAT_TONE[key]

    @staticmethod
    def _sample(row):
        key = advisor.sample_key(row['matches'])
        return [(t(key), 'warn', ())] if key else []

    def render(self, v, colors, compact=False):
        """compact: also draw the three pairs at the bottom and drop two suggestions; otherwise the Pairs frame below
        the draft board draws them."""
        px, width = self.px, int(self['width'])
        self.clear(colors)
        pairs, kind = v.get('pairs', ()) if compact else (), v['kind']
        rows = v['rows'][:ROWS_WITH_PAIRS if pairs else None]
        warn = 'warn' if v.get('warn_prebans') else 'muted'
        if not rows:
            self.rows = []
            self._note(0, v['note'], warn)
            if v.get('bans'):
                self._ask_bans(v['bans'], self.bbox('all')[3] + px(12))
            return
        self.label(0, px(8), v['lead'], 'muted', width=width)
        y, rest = px(LEAD_H), rows
        if kind == 'prepare':
            self._prepare(rows, v['mine'], y)
            y, rest = y + px(MINE_H) + len(rows) * px(PREPARE_H), []
        if kind == 'pick':
            self._best(rows[0], y, colors)
            y, rest = y + px(BEST_H) + px(4), rows[1:]
        self.rows = [(r['hero'],) for r in rows] + [p['heroes'] for p in pairs]
        if rest:
            columns = self._columns(kind)
            self._heads(y + px(11), [(t('col_' + name), right, name) for name, right in columns])
            y += px(HEAD_H)
        for n, row in enumerate(rest):
            self._row(kind, row, y, columns, line=n > 0)
            y += px(ROW_H)
        if pairs:
            self.label(0, y + px(PAIR_HEAD) - px(10), t('card_pairs'), 'muted')
            self._pairs(kind, pairs, y + px(PAIR_HEAD), y + px(PAIR_HEAD) - px(10))
            y += px(PAIR_HEAD) + len(pairs) * px(PAIR_H)
        elif v.get('mates'):
            left = None if len(v['mates'][0]) == 1 else rows[0]['hero']
            self._strip(v['mates_title'], [(heroes, next(h for h in heroes if h != left)) for heroes in v['mates']], y)
            y += px(MATES_H)
        if v.get('replies'):
            self._strip(t('replies_title'), [((), r['hero']) for r in v['replies']], y, 'head_replies')
            y += px(MATES_H)
        if v.get('risk'):
            self.label(0, y + px(18), t('risk_title'), 'muted')
            for i, row in enumerate(v['risk']):
                x = px(22) + i * width / 4
                self.create_image(x, y + px(52), image=self.pictures.icon(row['hero'], px(38)))
                known = advisor.sample_key(row['matches']) != 'sample_none'
                self.label(x + px(26), y + px(52), f"{row['risk']:.0%}" if known else NO_DATA, 'fg' if known else 'muted', STRONG, True)
            y += px(RISK_H)
        self._note(y + px(8), v['note'], warn)

    def _columns(self, kind):
        out, x = [], int(self['width']) - self.px(8)
        for name, w in reversed(self.COLUMNS[kind]):
            out.insert(0, (name, x))
            x -= self.px(w)
        return out

    def _heads(self, y, columns):
        """columns: [(text, right edge, name)]; hovering shows the tip_col_<name> text."""
        for text, right, name in columns:
            self.label(right, y, text, 'muted', anchor='e', tags='head_' + name)

    def _best(self, row, y, c):
        px, width, hero = self.px, int(self['width']), row['hero']
        h, mid = px(BEST_H), y + px(BEST_H) / 2
        looks = [self.pictures.tile(width, h, px(CORNERS['control']), mix(c['card'], c['accent'], k), c['accent']) for k in (0.10, 0.18)]
        bg = self.create_image(0, y, image=looks[0], anchor='nw')
        self.looks[bg] = {'image': looks[0]}, {'image': looks[1]}
        self.areas.append((0, y, width, y + h, bg, (hero,), hero))
        self.create_image(px(46), mid, image=self.pictures.icon(hero, px(68)))
        cells, left, right = self._cells('pick', row), px(90), width - px(12)
        value = max(self.measure(text, LARGE, True) for text, _ in cells[:2])
        for (text, color), name, at in zip(cells, ('picked', 'win'), (mid - px(24), mid + px(3))):
            self.label(right, at, text, color, LARGE, True, 'e')
            self.label(right - value - px(8), at + px(2), t('col_' + name), 'muted', anchor='e', tags='head_' + name)
        end = right - value - px(16) - max(self.measure(t('col_' + name)) for name in ('picked', 'win'))
        name = self.adviser.name(hero)
        size = LARGE if self.measure(name, LARGE, True) <= end - left else STRONG
        self.label(left, mid - px(24), name, size=size, bold=True, width=end - left)
        self.label(left, mid + px(4), advisor.top_reason(self.adviser, row), 'fg', width=end - left)
        facts = self._sample(row)
        if cells[2][0] != NO_DATA:
            facts.append((t('banned_rate', pct=cells[2][0]), 'muted', 'head_ban_risk'))
        first = self.adviser.first_rate(hero)
        if first is not None:
            facts.append((t('first_rate', pct=f'{first:.0%}'), 'muted', 'head_first_rate'))
        if row['own']:
            facts.append((t('own_rate', won=row['own'][0], n=row['own'][1]), 'fg', ()))
        self.segments(left, mid + px(27), facts, right)

    def _row(self, kind, row, y, columns, line):
        px, width = self.px, int(self['width'])
        self.row(0, y, width, y + px(ROW_H), (row['hero'],))
        if line:
            self._line(y)
        self.create_image(px(22), y + px(ROW_H) / 2, image=self.pictures.icon(row['hero'], px(38)))
        if kind == 'preban':
            why = [(t('lost_to', won=row['lost_to'][0], n=row['lost_to'][1]), 'bad', ())] if row['lost_to'] else []
        else:
            reason = (advisor.ban_reason if kind == 'ban' else advisor.top_reason)(self.adviser, row)
            why = self._sample(row) + ([(reason, 'muted', ())] if reason else [])
        at = y + (px(14) if why else px(ROW_H) / 2)
        end = columns[0][1] - px(self.COLUMNS[kind][0][1])
        self.label(px(50), at, self.adviser.name(row['hero']), size=STRONG, bold=True, width=end - px(50))
        for (_, right), (text, color) in zip(columns, self._cells(kind, row)):
            self.label(right, at, text, color, STRONG, True, 'e')
        self.segments(px(50), y + px(33), why, width - px(8))

    def _strip(self, title, cells, y, tags=()):
        """cells: [(heroes placed on the board on click, hero shown)]; () = click only opens details."""
        px, w = self.px, int(self['width']) / advisor.MATES
        self._line(y)
        self.label(0, y + px(14), title, 'muted', width=int(self['width']), tags=tags)
        for n, (heroes, hero) in enumerate(cells):
            x, top = n * w, y + px(26)
            self.areas.append((x, top, x + w, top + px(34), self.back(x, top, x + w, top + px(34)), heroes, hero))
            self.create_image(x + px(18), top + px(17), image=self.pictures.icon(hero, px(28)))
            self.create_text(x + px(38), top + px(17), text=self.adviser.name(hero), width=w - px(42), anchor='w',
                             fill=self.colors['fg'], font=face(px))

    def _ask_bans(self, groups, y):
        """A side already known keeps its space so the other side does not jump under the cursor."""
        px, w = self.px, int(self['width']) / 4
        for side, banned, cards in groups:
            self._line(y)
            self.label(0, y + px(15), t('which_banned_' + side), 'accent' if side == 'me' else 'opp', bold=True)
            y += px(BAN_HEAD)
            for n, (card, hero) in enumerate(cards):
                x, middle = n * w, (n + 0.5) * w
                cell = self.back(x, y, x + w, y + px(BAN_H))
                self.ban_cells[cell] = side, card
                self.areas.append((x, y, x + w, y + px(BAN_H), cell, (), hero))
                name = self.adviser.name(hero) if hero else t('card_' + side, n=card + 1)
                self.create_image(middle, y + px(26), image=self.pictures.icon(hero, px(40), dim=card == banned,
                                                                               back=None if hero else self.colors['slot']))
                self.create_text(middle, y + px(50), text=f"{t('banned')}\n{name}" if card == banned else name, width=w - px(8),
                                 anchor='n', justify='center', fill=self.colors['bad' if card == banned else 'fg'], font=face(px))
            y += px(BAN_H + 8)

    def _prepare(self, rows, mine, y):
        px, width, w, h = self.px, int(self['width']), self.px(ORDER_W), self.px(PREPARE_H)
        left = width - 4 * w
        first = left - px(FIRST_W) / 2
        self.label(first, y + px(14), t('col_moves_first'), 'muted', anchor='center', tags='head_first_rate')
        for n, hero in enumerate(mine):
            x = left + n * w
            self.areas.append((x, y, x + w, y + px(28), self.back(x, y, x + w, y + px(28)), (), hero))
            self.create_image(x + w / 2, y + px(14), image=self.pictures.icon(hero, px(26)), tags='head_order')
        y += px(MINE_H)
        for n, row in enumerate(rows):
            top = y + n * h
            self.row(0, top, width, top + h, (row['hero'],))
            self._line(top)
            self.create_image(px(22), top + px(22), image=self.pictures.icon(row['hero'], px(38)))
            self.create_text(px(50), top + px(21), text=self.adviser.name(row['hero']), width=left - px(FIRST_W + 52), anchor='w',
                             fill=self.colors['fg'], font=face(px, bold=True))
            rate = row['first']
            self.label(first, top + px(21), NO_DATA if rate is None else f'{rate:.0%}',
                       'muted' if rate is None else 'warn' if rate >= advisor.OFTEN_FIRST else 'fg', bold=True, anchor='center')
            if any(row['order']):
                for i, got in enumerate(row['order']):
                    self._order(got, left + (i + 0.5) * w, top + px(21))
            else:
                self.label(left + 2 * w, top + px(21), t('sample_none'), 'warn', anchor='center')
            if row['sets'] or row['artifacts']:
                self._used('sets', row['sets'], top + px(51), self._sample(row))
                self._used('artifacts', row['artifacts'], top + px(69), ())
            else:
                self.label(px(50), top + px(51), t('gear_short'), 'muted')

    def _order(self, got, x, y):
        px = self.px
        if got is None:
            self.create_text(x, y, text=t('sample_none'), width=px(ORDER_W - 4), justify='center', fill=self.colors['muted'], font=face(px))
            return
        key, share, n = got
        few = advisor.sample_key(n)
        self.label(x, y - (px(8) if few else 0), t(key) + (f' {percent(share)}' if share else ''),
                   {'moves_before': 'bad', 'moves_after': 'ok'}.get(key, 'fg'), anchor='center')
        if few:
            self.label(x, y + px(8), t(few), 'warn', anchor='center')

    def _used(self, kind, rows, y, notes):
        px, x, right = self.px, self.px(50), int(self['width']) - self.px(8)
        for text, color, tags in notes:
            self.label(x, y, text, color, tags=tags)
            x += self.measure(text) + px(12)
        for n, row in enumerate(rows):
            codes, text = item_codes(row['code']), f"{item_name(row['code'], self.items[kind])} {row['share']:.0%}"
            start = x + len(codes) * px(18) + px(4)
            if n and start + self.measure(text) > right:
                return
            for i, code in enumerate(codes):
                self.create_image(x + px(8) + i * px(18), y, image=self.pictures.item(kind, code, px(17)))
            self.label(start, y, text, 'fg' if n == 0 else 'muted', width=right - start)
            x = start + self.measure(text) + px(14)

    def _note(self, y, text, color):
        item = self.create_text(0, y, text=text, anchor='nw', width=int(self['width']), fill=self.colors[color], font=face(self.px))
        while ' ' in text and self.bbox(item)[3] > int(self['height']):
            text = text.rsplit(' ', 1)[0]
            self.itemconfigure(item, text=text + '…')

    def _line(self, y):
        self.create_line(0, y, int(self['width']), y, fill=mix(self.colors['card'], self.colors['border'], 0.4))

    def _pairs(self, kind, pairs, top, head):
        px, right, effect = self.px, int(self['width']) - self.px(4), 'threat' if kind == 'opp_pick' else 'win'
        columns = right - px(72 if kind == 'opp_pick' else 56), right
        self._heads(head, [(t('col_' + name), at, name) for name, at in zip(('picked', effect), columns)])
        room = columns[0] - px(44)
        for n, p in enumerate(pairs):
            y, half = top + n * px(PAIR_H), room / 2
            if p['guard']:
                need = max(half, self.measure(self.adviser.name(p['guard'])) + px(42))
                half = need if p['heroes'][0] == p['guard'] else room - need
            self.row(0, y, int(self['width']), y + px(PAIR_H), p['heroes'], (half,))
            if n:
                self._line(y)
            for i, hero in enumerate(p['heroes']):
                x, w, guard = i * half, (room - half if i else half) - px(42), hero == p['guard']
                self.create_image(x + px(18), y + px(PAIR_H) / 2, image=self.pictures.icon(hero, px(30)))
                self.create_text(x + px(38), y + (px(11) if guard else px(PAIR_H) / 2), text=self.adviser.name(hero), anchor='w',
                                 width=w, fill=self.colors['fg'], font=face(px))
                if guard:
                    self.label(x + px(38), y + px(27), t('on_guard'), 'muted', width=w)
            for at, (text, color) in zip(columns, ((f"{p['share']:.1%}", 'fg'), self._effect(kind, p))):
                self.label(at, y + px(PAIR_H) / 2, text, color, STRONG, True, 'e')


class Pairs(Suggestions):
    def __init__(self, parent, pictures, px, adviser, on_click, on_info):
        super().__init__(parent, pictures, px, adviser, on_click, on_info)
        self.configure(height=px(20) + 3 * px(PAIR_H))

    def render(self, v, colors):
        self.clear(colors)
        pairs = v.get('pairs') or []
        self.rows = [p['heroes'] for p in pairs]
        self._pairs(v['kind'], pairs, self.px(20), self.px(10))


class HeroTable(ttk.Frame):
    """columns: [(name, width)], name is the col_<name> i18n key; rows: [(hero, [(text, colour)])]."""

    def __init__(self, parent, pictures, px, names, on_info, columns, width, height):
        super().__init__(parent, style='CardInner.TFrame')
        self.names, self.columns, self.px = names, columns, px
        self.canvas = HeroCanvas(self, pictures, px, lambda heroes, hero: on_info(hero), on_info, width=px(width) - px(14),
                                 height=px(height))
        self.canvas.pack(side='left', fill='both', expand=True)
        scroll = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        scroll.pack(side='right', fill='y')
        self.canvas.configure(yscrollcommand=scroll.set, yscrollincrement=1)
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(-e.delta // 120 * px(40), 'units'))

    def render(self, title, rows, colors, empty=''):
        c, px, width, h = self.canvas, self.px, int(self.canvas['width']), self.px(30)
        c.clear(colors)
        right, x = [], width - px(4)
        for name, w in reversed(self.columns):
            right.insert(0, x)
            c.label(x, px(10), t('col_' + name), 'muted', anchor='e')
            x -= max(px(w), c.measure(t('col_' + name)) + px(COLUMN_GAP))
        c.label(0, px(10), title, bold=True, width=x)
        for n, (hero, cells) in enumerate(rows):
            y = px(22) + n * h
            c.row(0, y, width, y + h, (hero,))
            c.create_image(px(14), y + h / 2, image=c.pictures.icon(hero, px(24)))
            c.label(px(32), y + h / 2, self.names.get(hero, hero), width=x - px(34))
            for at, (text, color) in zip(right, cells):
                c.label(at, y + h / 2, text, color, bold=True, anchor='e')
        if not rows and empty:
            c.create_text(0, px(28), text=empty, anchor='nw', width=width, fill=colors['muted'], font=face(px))
        c.configure(scrollregion=(0, 0, width, px(22) + len(rows) * h))
        c.yview_moveto(0)


class HeroDetails(HeroCanvas):
    COL, HEIGHT, WHY_H = 276, 588, 44

    def __init__(self, parent, pictures, px, on_info):
        super().__init__(parent, pictures, px, lambda heroes, hero: on_info(hero), on_info, width=px(DETAILS_W), height=px(self.HEIGHT))

    def render(self, hero, name, d, names, items, colors, why=''):
        px = self.px
        self.clear(colors)
        self.configure(height=px(self.HEIGHT + (self.WHY_H if why else 0)))
        self.create_image(px(28), px(28), image=self.pictures.icon(hero, px(54)))
        self.label(px(66), px(16), name, size=LARGE, bold=True)
        if d is None:
            self.label(px(66), px(42), t('no_hero_matches'), 'muted')
            return
        kind = f"{d['element']} {d['role']}".strip()
        own = t('own_with', won=d['own'][0], n=d['own'][1]) if d['own'] else ''
        self.label(px(66), px(42), ' · '.join(x for x in (kind, own) if x), 'muted')
        y = 0
        if why:
            self.label(0, px(72), t('why_suggested'), bold=True)
            self.label(0, px(92), why, 'muted', width=px(DETAILS_W))
            y = px(self.WHY_H)
        stats = (('matches', advisor.count_text(d['matches'])), ('picked_in', f"{d['pick_rate']:.0%}"),
                 ('win_rate', f"{d['win_rate']:.0%}"), ('ban_risk', f"{d['ban_rate']:.0%}"), ('prebanned', f"{max(d['preban']):.0%}"))
        for n, (title, value) in enumerate(stats):
            x = px(n * DETAILS_W / len(stats))
            self.label(x, y + px(72), t('stat_' + title), 'muted')
            self.label(x, y + px(92), value, size=LARGE, bold=True)
        self._steps(d['steps'], y + px(116))
        y += px(206)
        gear = d['gear']
        if gear:
            end = self._items(0, y, t('gear_sets'), 'sets', gear['sets'], items)
            end = self._items(0, end + px(8), t('artifacts'), 'artifacts', gear['artifacts'], items)
            self.create_text(0, end + px(8), anchor='nw', width=px(self.COL - 12), fill=colors['muted'], font=face(px),
                             text=t('gear_from', matches=advisor.count_text(gear['matches']), first=f"{gear['first']:.0%}"))
        else:
            self.create_text(0, y, anchor='nw', width=px(self.COL - 12), fill=colors['muted'], font=face(px),
                             text=t('no_gear'))
        for title, key in (('good_with', 'with'), ('strong_against', 'good'), ('weak_against', 'bad')):
            y = self._partners(px(DETAILS_W - self.COL), y, t(title), d[key], names) + px(5)
        self.configure(height=max(int(self['height']), self.bbox('all')[3]))

    def _steps(self, shares, y):
        px, w, top = self.px, self.px(DETAILS_W) / 10, max(shares)
        self.label(0, y + px(4), t('pick_number'), 'muted')
        base, high = y + px(64), px(34)
        for n, v in enumerate(shares):
            x, h = n * w, max(1, round(high * v / top))
            fill = self.colors['accent'] if v == top else mix(self.colors['card'], self.colors['accent'], 0.45)
            self.create_rectangle(x + px(8), base - h, x + w - px(8), base, fill=fill, outline='')
            self.label(x + w / 2, base - h - px(8), f'{v:.0%}', anchor='center')
            self.label(x + w / 2, base + px(9), f'#{n + 1}', 'muted', anchor='center')

    def _head(self, x, y, title, columns):
        px = self.px
        self.label(x, y + px(8), title, bold=True)
        for right, name in columns:
            self.label(x + px(right), y + px(8), name, 'muted', anchor='e')
        return y + px(20)

    def _items(self, x, y, title, kind, rows, items):
        px = self.px
        y = self._head(x, y, title, ((204, t('col_used')), (268, t('col_item_win'))))
        for r in rows[:5]:
            codes = item_codes(r['code'])
            at = x + len(codes) * px(18 if kind == 'sets' else 24) + px(8)
            h = self._wrapped(at, y, item_name(r['code'], items[kind]), x + px(168) - at, px(24))
            for n, code in enumerate(codes):
                self.create_image(x + px(11) + n * px(18 if kind == 'sets' else 24), y + h / 2, image=self.pictures.item(kind, code, px(22)))
            self.label(x + px(204), y + h / 2, f"{r['share']:.0%}", bold=True, anchor='e')
            self.label(x + px(268), y + h / 2, f"{r['win_rate']:.0%}", bold=True, anchor='e')
            y += h
        return y

    def _wrapped(self, x, y, text, width, least):
        item = self.create_text(x, y, text=text, anchor='w', width=width, fill=self.colors['fg'], font=face(self.px))
        _, above, _, below = self.bbox(item)
        h = max(least, below - above)
        self.move(item, 0, h / 2)
        return h

    def _partners(self, x, y, title, rows, names):
        px = self.px
        y = self._head(x, y, title, ((196, t('col_win')), (274, t('col_win_rate'))))
        if not rows:
            self.label(x, y + px(13), t('not_enough'), 'muted')
            return y + px(26)
        for r in rows[:4]:
            h = self._wrapped(x + px(28), y, names.get(r['hero'], r['hero']), px(130), px(22))
            self.row(x, y, x + px(self.COL), y + h, (r['hero'],))
            self.tag_lower(self.areas[-1][4])
            self.create_image(x + px(12), y + h / 2, image=self.pictures.icon(r['hero'], px(21)))
            self.label(x + px(196), y + h / 2, f"{r['win_change'] * 100:+.1f}", tone(r['win_change']), bold=True, anchor='e')
            self.label(x + px(274), y + h / 2, t('rate_of', rate=f"{r['win_rate']:.0%}", count=advisor.count_text(r['matches'])), 'muted', anchor='e')
            y += h
        return y


class HeroGrid(ttk.Frame):
    """info: {code: {'element', 'role', 'stars'}} from art.hero_info. lazy: draw only once its hidden tab is opened.
    guesses: leading `heroes` that are near-match guesses. searching: a search or filter is active."""
    CELL_W, CELL_H, ICON = 92, 104, 48
    BADGE, CHIP, CHIP_STEP = 22, 30, 34
    STAR_CHIP, STAR_STEP, FUNNEL = 40, 44, 15

    def __init__(self, parent, pictures, px, heroes, on_click, on_info, is_on=lambda code: True, rows=5, columns=7,
                 lazy=False, info=None, guesses=(), on_filter=lambda: None):
        super().__init__(parent, style='CardInner.TFrame')
        self.guesses, self.on_filter, self.searching = guesses, on_filter, False
        self.pictures, self.px, self.on_click, self.is_on, self.columns = pictures, px, on_click, is_on, columns
        self.heroes, self.shown, self.colors = heroes, [], None
        self.info, self.picked = info if info is not None else {}, {kind: set() for kind, _, _ in FILTERS}
        self.lazy, self.late = lazy, False
        self.query = tk.StringVar(self)
        self.bar = ttk.Frame(self, style='CardInner.TFrame')
        self.bar.pack(fill='x', pady=(0, px(8)))
        self.search_label = ttk.Label(self.bar, text=t('search'), style='Card.TLabel')
        self.search_label.pack(side='left', padx=(0, px(6)))
        self.entry = ttk.Entry(self.bar, textvariable=self.query, width=24)
        self.entry.pack(side='left')
        self.filter_btn = tk.Canvas(self.bar, highlightthickness=0, cursor='hand2')
        self.filter_btn.pack(side='left', padx=(px(6), 0))
        self.filter_btn.bind('<Button-1>', lambda e: self.toggle_filter_popup())
        self.filter_btn.bind('<Enter>', lambda e: self._filter_btn_hover(True))
        self.filter_btn.bind('<Leave>', lambda e: self._filter_btn_hover(False))
        self.filter_tip = Tip(self.filter_btn, t('filter'))
        self.found = ttk.Label(self.bar, style='CardMuted.TLabel')
        self.found.pack(side='left', padx=(px(10), 0))
        self._btn_looks, self._btn_hot, self._fonts = None, False, {}
        self._popup = self._popup_box = self._popup_canvas = None
        self._popup_tips, self._popup_star_tips, self.chips = [], {}, {}
        self.bind('<Destroy>', lambda e: e.widget is self and self.close_filter_popup(), add='+')
        body = ttk.Frame(self, style='CardInner.TFrame')
        body.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(body, width=px(self.CELL_W) * columns, height=px(self.CELL_H) * rows, highlightthickness=0)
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
        self.search_label.configure(text=t('search'))
        self.filter_tip.text = t('filter')
        for key, tip in self._popup_star_tips.items():
            tip.text = t('tip_stars', n=key)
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
        icon_size, pad_x = px(self.FUNNEL), px(10)
        if count:
            text, gap = str(count), px(4)
            tw = self._measure(text, bold=True)
            w = max(h, pad_x + icon_size + gap + tw + pad_x)
            fill, hover = mix(c['card'], c['accent'], ICON_TINT), mix(c['card'], c['accent'], ICON_TINT_HOVER)
            edge = ink = c['accent']
        else:
            w = max(h + px(8), icon_size + 2 * pad_x)
            fill, hover = c['panel'], c['hover']
            edge, ink = mix(c['panel'], c['border'], 0.8), mix(c['fg'], c['muted'], 0.3)
        r = h / 2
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
        box = tk.Frame(pop, bg=c['card'], bd=0, highlightthickness=1, highlightbackground=c['border'], highlightcolor=c['border'])
        box.pack(fill='both', expand=True)
        canvas = tk.Canvas(box, bg=c['card'], highlightthickness=0)
        canvas.pack()
        self._popup, self._popup_box, self._popup_canvas = pop, box, canvas
        for kind, _, keys in FILTERS:
            all_key = f'all_{kind}'
            canvas.tag_bind(all_key, '<Button-1>', lambda e, kind=kind: self.clear_group(kind))
            for event, on in (('<Enter>', True), ('<Leave>', False)):
                canvas.tag_bind(all_key, event, lambda e, k=all_key, on=on: self._chip_hover(k, on), add='+')
            for key in keys:
                canvas.tag_bind('f' + key, '<Button-1>', lambda e, kind=kind, key=key: self.toggle(kind, key))
                tip_text = t('tip_stars', n=key) if kind == 'stars' else (advisor.ELEMENTS if kind == 'element' else advisor.ROLES)[key]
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
        all_label = t('filter_all')
        all_w = max(px(40), self._measure(all_label, bold=True) + px(16))
        y, max_x = pad, 0
        for n, (kind, heading, keys) in enumerate(FILTERS):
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
                    f.create_text(cx - px(9), cy, text=key, fill=c['muted'] if dim else c['fg'], font=face(px, bold=True), tags='f' + key)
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
        return self.pictures.tile(px(self.CELL_W) - px(4), px(self.CELL_H) - px(2), px(CORNERS['control']), self.colors['hover'])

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
        self.found.configure(text=t('heroes_found', n=len(self.shown)) if self.searching and self.shown
                             else t('guess_first') if self.guesses and not self.searching else '')
        self.on_filter()
        self.late = self.lazy and not self.canvas.winfo_viewable()
        if self.late:
            return
        for n in range(min(1, len(self.shown)) if self.query.get().strip() else 0 if self.searching else len(self.guesses)):
            self.canvas.create_image(n * px(self.CELL_W) + px(2), 0, anchor='nw', image=self.pictures.tile(
                px(self.CELL_W) - px(4), px(self.CELL_H) - px(2), px(CORNERS['control']), mix(c['card'], c['accent'], 0.18), c['accent']))
        for n, code in enumerate(self.shown):
            x = (n % self.columns + 0.5) * px(self.CELL_W)
            y = n // self.columns * px(self.CELL_H)
            on = self.is_on(code)
            self.canvas.create_image(x, y + px(4), image=self.pictures.icon(code, px(self.ICON), not on), anchor='n', tags='i' + code)
            self.canvas.create_text(x, y + px(54), text=names[code], width=px(self.CELL_W - 4), anchor='n', justify='center',
                                    fill=c['fg'] if on else c['muted'], font=face(px), tags='t' + code)
        if not self.shown:
            self.canvas.create_text(px(8), px(8), text=t('no_such_hero'), anchor='nw', fill=c['muted'], font=face(px))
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
