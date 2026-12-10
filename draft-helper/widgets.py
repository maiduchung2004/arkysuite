"""Các phần vẽ riêng của giao diện: ảnh tướng, bàn draft, bảng gợi ý, bảng và thẻ chi tiết tướng, lưới chọn tướng.

Chữ trên giao diện là tiếng Anh.
"""
import functools
import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import cv2
import numpy as np

import advisor
import art
from i18n import t
from tracker import GUARD, SIDES
from ui_style import _rounded_mask, hex_rgb, mix, png_data, rounded_rect

FONT = 'Segoe UI'
SIDE_COLOR = {'me': '#3f7be0', 'opp': '#d0483e'}
BANNED_FG, BANNED_RED = '#c8cbd0', '#ff8a80'         # thẻ bị ban luôn tối, kể cả trên nền sáng
CARD_W, CARD_H, CARD_GAP, MID_W = 198, 46, 5, 104       # bàn draft và bảng gợi ý nằm cạnh nhau, vừa cỡ chung của tool
BOARD_W = 2 * CARD_W + MID_W
DETAILS_W = 568                                          # cửa sổ chi tiết tướng
ROW_H, ROWS = 46, 6
PAIR_H, PAIR_HEAD, PAIR_ROWS = 38, 24, 4                # PAIR_ROWS: số tướng khi bảng gợi ý vẽ cả ba cặp (cửa sổ thu gọn)
ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'icons')     # biểu tượng hệ và class, xem SOURCE.md
FILTERS = (('element', tuple(advisor.ELEMENTS)), ('role', tuple(advisor.ROLES)))        # hàng nút lọc của ô tìm tướng, theo thứ tự trong game


def _read(kind, code):
    try:
        return cv2.imdecode(np.fromfile(os.path.join(art.ART, kind, code + '.png'), np.uint8), cv2.IMREAD_UNCHANGED)
    except (OSError, cv2.error):
        return None


def _resize(bgra, w, h):
    """Thu nhỏ ảnh có nền trong suốt mà không bị viền đen. Trả về RGB và alpha (0..1), float."""
    if bgra.ndim != 3 or bgra.shape[2] != 4:
        bgra = cv2.cvtColor(bgra, cv2.COLOR_GRAY2BGRA if bgra.ndim == 2 else cv2.COLOR_BGR2BGRA)
    a = bgra[..., 3:].astype(np.float32) / 255
    out = cv2.resize(np.dstack([bgra[..., 2::-1] * a, a]), (w, h), interpolation=cv2.INTER_AREA)
    return out[..., :3] / np.maximum(out[..., 3:], 1e-3), out[..., 3:]


@functools.lru_cache(maxsize=64)
def _card_back(w, h, r, fill, border):
    """Nền bo góc của thẻ pick (vẽ ở 4 lần độ phân giải: 3-6 ms). Thẻ cùng màu dùng chung; chép ra trước khi vẽ lên."""
    return rounded_rect(w, h, r, fill, border, 1.6 if border else 1.0)


class Pictures:
    """Ảnh tướng cho Tk, dựng khi cần và giữ lại."""

    def __init__(self, root):
        self.root, self.cache = root, {}

    def _keep(self, key, make):
        if key not in self.cache:
            self.cache[key] = tk.PhotoImage(master=self.root, data=png_data(make()))
        return self.cache[key]

    def icon(self, code, size, dim=False, back=None):
        """Icon tròn; dim = xám tối (chưa có / bị ban); back = màu đĩa tròn nằm dưới tướng."""
        def make():
            src = _read('round', code) if code else None
            if src is None or back:
                disc = rounded_rect(size, size, size / 2, back or '#453c80', mix(back, '#0b3a70', 0.35) if back else '#7671a2')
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
        return self._keep(('icon', code, size, dim, back), make)

    def item(self, kind, code, size):
        """Hình set đồ / artifact, vừa trong ô vuông."""
        def make():
            src, out = _read(kind, code), np.zeros((size, size, 4), np.float32)
            if src is None:
                return rounded_rect(size, size, size / 4, '#453c80')
            k = size / max(src.shape[:2])
            w, h = max(1, round(src.shape[1] * k)), max(1, round(src.shape[0] * k))
            rgb, a = _resize(src, w, h)
            x, y = (size - w) // 2, (size - h) // 2
            out[y:y + h, x:x + w] = np.dstack([rgb, a * 255])
            return out
        return self._keep((kind, code, size), make)

    def badge(self, name, size, light=False, dim=False):
        """Biểu tượng hệ / class (assets/icons). light: nền sáng, class (trắng viền tối) đảo màu thành tối viền sáng;
        dim: mờ đi (nút lọc chưa chọn khi cùng nhóm đã có nút được chọn)."""
        def make():
            src = cv2.imdecode(np.fromfile(os.path.join(ICONS, name + '.png'), np.uint8), cv2.IMREAD_UNCHANGED)
            if src is None:
                return np.zeros((size, size, 4), np.float32)
            rgb, a = _resize(src, size, size)
            if light and name in advisor.ROLES:
                rgb = 255 - rgb
            return np.dstack([rgb, a * (110 if dim else 255)])
        return self._keep(('badge', name, size, light, dim), make)

    def tile(self, w, h, r, fill, border=None):
        """Ô bo góc khử răng cưa (nền nút lọc, nền tướng dưới chuột)."""
        return self._keep(('tile', w, h, r, fill, border), lambda: rounded_rect(w, h, r, fill, border, 1.5))

    def bar(self, w, h, split, left, right):
        """Thanh bo tròn hai màu (khả năng thắng): `left` tới cột split, `right` sau đó, khe 2 điểm ảnh ở giữa."""
        def make():
            out = rounded_rect(w, h, h / 2, right).copy()
            out[:, :split] = rounded_rect(w, h, h / 2, left)[:, :split]
            if 0 < split < w:
                out[:, max(0, split - 1):split + 1] = 0
            return out
        return self._keep(('bar', w, h, split, left, right), make)

    def card(self, code, side, w, h, r, base, border, state):
        """Thẻ pick: nền màu của bên, ảnh dọc sát mép ngoài và mờ dần vào trong. state: '' | 'banned' | 'held'."""
        def make():
            color = SIDE_COLOR[side]
            light = sum(hex_rgb(base)) > 600
            fill = mix('#292a2d' if state == 'banned' else base, color, 0.30 if code else 0.10 if light else 0.07)
            edge = border or (mix(base, color, 0.25) if light and not code else None)    # ô trống trên nền sáng: viền nhạt
            out = _card_back(w, h, r, fill, edge).copy()
            src = _read('wide', code) if code else None
            if src is not None:
                pw = min(round(w * 0.5), round(src.shape[1] * h / src.shape[0]))
                rgb, a = _resize(src, round(src.shape[1] * h / src.shape[0]), h)
                rgb, a = rgb[:, -pw:], a[:, -pw:]                   # mặt nằm ở bên phải ảnh gốc
                fade = np.clip(np.linspace(0, 2.2, pw), 0, 1)[None, :, None]
                if side == 'me':
                    rgb, a, fade = rgb[:, ::-1], a[:, ::-1], fade[:, ::-1]
                x = 0 if side == 'me' else w - pw
                a = a * fade
                if state == 'held':
                    a = a * 0.55
                out[:, x:x + pw, :3] = out[:, x:x + pw, :3] * (1 - a) + rgb * a
                if border:                                          # ảnh không đè lên viền
                    edge = cv2.resize(cv2.subtract(_rounded_mask(w, h, r), _rounded_mask(w, h, r, 1.6)), (w, h),
                                      interpolation=cv2.INTER_AREA)[..., None] / 255
                    out[..., :3] = out[..., :3] * (1 - edge) + np.array(hex_rgb(border)) * edge
            if state == 'banned':
                out[..., :3] = out[..., :3].mean(2, keepdims=True) * 0.45
            return out
        return self._keep(('card', code, side, w, h, base, border, state), make)


class Tip:
    """Chú thích nhỏ khi rê chuột vào một widget, hoặc vào các hình mang nhãn `tag` của một canvas (hiện cạnh chuột)."""

    def __init__(self, widget, text, tag=None):
        self.widget, self.text, self.tag, self.win, self.job = widget, text, tag, None, None
        bind = functools.partial(widget.tag_bind, tag) if tag else widget.bind
        bind('<Enter>', lambda e: self._later(), add='+')
        bind('<Leave>', lambda e: self._hide(), add='+')
        bind('<ButtonPress>', lambda e: self._hide(), add='+')
        widget.bind('<Destroy>', lambda e: e.widget is widget and self._hide(), add='+')     # cửa sổ đóng khi chú thích đang chờ hiện

    def _later(self):
        self._hide()
        self.job = self.widget.after(500, self._show)

    def _show(self):
        self.job = None
        self.win = tk.Toplevel(self.widget)
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        tk.Label(self.win, text=self.text, bg='#362e6c', fg='#f0f0fc', font=(FONT, 8), padx=6, pady=2).pack()
        self.win.update_idletasks()
        if self.tag:
            self.win.geometry(f'+{self.widget.winfo_pointerx() + 12}+{self.widget.winfo_pointery() + 18}')
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() - self.win.winfo_reqwidth()
        self.win.geometry(f'+{x}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 4}')

    def _hide(self):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None


class Board(tk.Canvas):
    """Bàn draft: 5 thẻ mỗi bên và 4 pre-ban. on_click(khoá), on_info(khoá): khoá như tracker.Draft.correct."""

    def __init__(self, parent, pictures, px, names, on_click, on_info):
        self.pictures, self.px, self.names, self.on_click = pictures, px, names, on_click
        super().__init__(parent, width=px(BOARD_W), height=5 * px(CARD_H) + 4 * px(CARD_GAP), highlightthickness=0)
        for side in SIDES:                          # gắn theo nhãn một lần; nhãn còn nguyên sau mỗi lần vẽ lại
            for key in [('pick', side, i) for i in range(5)] + [('preban', side, i) for i in range(2)]:
                tag = ''.join(map(str, key))
                self.tag_bind(tag, '<Button-1>', lambda e, key=key: self.on_click(key))
                self.tag_bind(tag, '<Button-3>', lambda e, key=key: on_info(key))
                self.tag_bind(tag, '<Enter>', lambda e: self.configure(cursor='hand2'))
                self.tag_bind(tag, '<Leave>', lambda e: self.configure(cursor=''))
        self.tips = {'win': Tip(self, '', 'win'), 'first': Tip(self, '', 'first')}

    def render(self, d, colors, active, win=None, first=None):
        """active: (bên, thẻ) của lượt đang đi, hoặc None. win: khả năng thắng của mình (0-1) hoặc None; first: {tướng đối
        thủ: tỉ lệ trận tướng đó đi trước}, tướng thiếu số liệu thì không có."""
        px, c = self.px, colors
        for tip in self.tips.values():              # hình dưới chuột bị xoá thì Tk không báo <Leave>: chú thích sẽ kẹt lại
            tip._hide()
        self.delete('all')
        self.configure(bg=c['card'])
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
                border = c['accent'] if active == (side, i) else None
                tag = f'pick{side}{i}'
                img = self.pictures.card(hero or held, side, w, h, px(6), c['card'], border,
                                         'banned' if banned else 'held' if held else '')
                self.create_image(x, y, image=img, anchor='nw', tags=tag)
                no = d.pick_no(side, i)
                inner = x + w - px(8) if mine else x + px(8)
                if no:
                    self.create_text(inner, y + px(4), text=f'#{no}', anchor='ne' if mine else 'nw', tags=tag,
                                     fill=BANNED_FG if banned else c['accent'] if border else c['muted'],
                                     font=(FONT + ' Semibold', 8))
                if hero or held:
                    text = self.names.get(hero or held, hero or held)
                    color = BANNED_FG if banned else c['muted'] if held else c['fg']
                    self.create_text(x + w - px(8) if mine else x + px(8), y + h / 2 + px(5), text=text, width=px(100),
                                     anchor='e' if mine else 'w', justify='right' if mine else 'left', tags=tag,
                                     fill=color, font=(FONT, 8))
                elif i == GUARD:
                    self.create_text(x + w / 2, y + h / 2, text=t('cannot_be_banned'), fill=c['muted'], font=(FONT, 8), tags=tag)
                if banned:
                    bx = x + px(44) if mine else x + w - px(44)
                    self.create_text(bx, y + h / 2, text=t('banned'), fill=BANNED_RED, font=(FONT + ' Semibold', 9), tags=tag)
                elif not mine and (first or {}).get(hero) is not None:
                    rate = first[hero]
                    self.create_text(x + px(30), y + px(4), text=t('first_rate', pct=f'{rate:.0%}'), anchor='nw', tags=(tag, 'first'),
                                     fill=c['warn'] if rate >= 0.5 else c['muted'], font=(FONT + ' Semibold', 8))
        mid, size = px(BOARD_W) / 2, px(40)
        self._win(mid, win, c)
        self.tips['win'].text, self.tips['first'].text = t('tip_win'), t('tip_first_rate')
        top = (int(self['height']) - 2 * size - px(30)) / 2
        self.create_text(mid, top, text=t('prebans'), fill=c['muted'], font=(FONT + ' Semibold', 8))
        for s, side in enumerate(SIDES):
            x = mid + (px(24) if s else -px(24))
            self.create_text(x, top + px(16), text=t('side_opp' if s else 'side_me'), fill=c['bad'] if s else c['accent'],
                             font=(FONT + ' Semibold', 8))
            for i in range(2):
                y, tag = top + px(46) + i * (size + px(4)), f'preban{side}{i}'
                self.create_image(x, y, image=self.pictures.icon(d.prebans[side][i], size, back=c['slot']), tags=tag)
                if d.prebans[side][i] is None:
                    cx, cy, arm = round(x), round(y), max(4, px(5))
                    plus_color, plus_w = c['accent'] if c['slot'] else c['muted'], max(1, round(px(1.5)))
                    self.create_line(cx - arm, cy, cx + arm + 1, cy, fill=plus_color, width=plus_w, tags=tag)
                    self.create_line(cx, cy - arm, cx, cy + arm + 1, fill=plus_color, width=plus_w, tags=tag)

    def _win(self, mid, win, c):
        """Thanh khả năng thắng ở đầu cột giữa: phần của mình bên trái, của đối thủ bên phải, cùng màu với số bên dưới."""
        px, half = self.px, self.px(46)
        self.create_text(mid, px(8), text=t('win_chance'), fill=c['muted'], font=(FONT + ' Semibold', 8), tags='win')
        top, height = px(17), px(10)
        if win is None:                                 # chưa có tướng: rãnh nhạt, hai gạch ở chỗ hai con số
            track = mix(c['card'], c['border'], 0.45)
            self.create_image(mid - half, top, anchor='nw', tags='win', image=self.pictures.bar(2 * half, height, 0, track, track))
            for x, anchor in ((mid - half, 'w'), (mid + half, 'e')):
                self.create_text(x, px(37), text='-', anchor=anchor, fill=c['disabled'], font=(FONT + ' Semibold', 9), tags='win')
            return
        split = round(2 * half * win)
        self.create_image(mid - half, top, anchor='nw', tags='win', image=self.pictures.bar(
            2 * half, height, split, mix(c['card'], c['accent'], 0.85), mix(c['card'], c['bad'], 0.85)))
        mine = round(win * 100)
        for x, anchor, side, pct in ((mid - half, 'w', 'me', mine), (mid + half, 'e', 'opp', 100 - mine)):
            self.create_text(x, px(37), text=f'{pct}%', anchor=anchor, fill=c['accent'] if side == 'me' else c['bad'],
                             font=(FONT + ' Semibold', 9), tags='win')


class HeroCanvas(tk.Canvas):
    """Canvas có các vùng tướng bấm được: chuột trái gọi on_click(các tướng của dòng, tướng), chuột phải gọi on_info(tướng)."""

    def __init__(self, parent, pictures, px, on_click, on_info, **kw):
        super().__init__(parent, highlightthickness=0, **kw)
        self.pictures, self.px, self.colors = pictures, px, None
        self.small = tkfont.Font(root=parent, family=FONT, size=8)
        self.areas, self.hot = [], None             # vùng: (x0, y0, x1, y1, hình nền, các tướng của dòng, tướng)
        self.bind('<Motion>', lambda e: self._light(self._at(e)))
        self.bind('<Leave>', lambda e: self._light(None))
        self.bind('<Button-1>', lambda e: (a := self._at(e)) and on_click(a[5], a[6]))
        self.bind('<Button-3>', lambda e: (a := self._at(e)) and on_info(a[6]))

    def _at(self, e):
        x, y = self.canvasx(e.x), self.canvasy(e.y)
        return next((a for a in self.areas if a[0] <= x < a[2] and a[1] <= y < a[3]), None)

    def _light(self, area):
        bg = area and area[4]
        if bg == self.hot:
            return
        for item, color in ((self.hot, 'card'), (bg, 'hover')):
            if item:
                self.itemconfigure(item, fill=self.colors[color])
        self.hot = bg
        self.configure(cursor='hand2' if bg else '')

    def clear(self, colors):
        self.delete('all')
        self.colors, self.areas, self.hot = colors, [], None
        self.configure(bg=colors['card'], cursor='')

    def row(self, x0, y0, x1, y1, heroes):
        """Nền của một dòng; vùng bấm chia đều cho các tướng của dòng theo chiều ngang."""
        bg = self.create_rectangle(x0, y0, x1, y1, fill=self.colors['card'], outline='')
        w = (x1 - x0) / len(heroes)
        self.areas += [(x0 + n * w, y0, x0 + (n + 1) * w, y1, bg, heroes, h) for n, h in enumerate(heroes)]

    def label(self, x, y, text, color='fg', size=8, bold=False, anchor='w', width=None):
        """Một dòng chữ; width: cắt bớt cho vừa."""
        if width:
            text = self._fit(text, width)
        self.create_text(x, y, text=text, anchor=anchor, fill=self.colors.get(color, color),
                         font=(FONT + ' Semibold' if bold else FONT, size))

    def _fit(self, text, width):
        if self.small.measure(text) <= width:
            return text
        while text and self.small.measure(text + '…') > width:
            text = text[:-1]
        return text.rstrip(' ·') + '…'


def tone(v):
    """Màu của một thay đổi khả năng thắng."""
    return 'ok' if v >= 0.01 else 'bad' if v <= -0.01 else 'fg'


class Suggestions(HeroCanvas):
    """Bảng gợi ý của advisor.view(). rows: các tướng của từng dòng đang hiện (dòng cặp có 2 tướng)."""
    COLUMNS = {'pick': (('picked', 52), ('win', 52), ('ban_risk', 66), ('matches', 56)),         # khoá chữ col_<tên> trong i18n
               'preban': (('first', 80), ('second', 90)), 'ban': (('banned', 60), ('win', 60))}

    def __init__(self, parent, pictures, px, adviser, on_click, on_info):
        super().__init__(parent, pictures, px, on_click, on_info, width=px(BOARD_W),
                         height=px(44) + PAIR_ROWS * px(ROW_H) + px(PAIR_HEAD) + 3 * px(PAIR_H))
        self.adviser, self.rows = adviser, []

    def _cells(self, kind, row):
        if kind == 'preban':
            return [(f"{row['first']:.0%}", 'fg'), (f"{row['second']:.0%}", 'fg')]
        win = (f"{row['win_change'] * 100:+.1f}", tone(row['win_change']))
        if kind == 'ban':
            return [(f"{row['share']:.0%}", 'fg'), win]
        return [(f"{row['share']:.0%}", 'fg'), win, (f"{row['ban_rate']:.0%}", 'fg'), (advisor.count_text(row['matches']), 'muted')]

    def render(self, v, colors, pairs=True):
        """pairs: vẽ cả ba cặp của lượt chọn hai tướng ở cuối bảng; không thì bảng Pairs dưới bàn draft vẽ chúng."""
        px, width = self.px, int(self['width'])
        self.clear(colors)
        pairs = v.get('pairs', ()) if pairs else ()
        rows = v['rows'][:PAIR_ROWS if pairs else ROWS]
        self.rows = [(r['hero'],) for r in rows] + [p['heroes'] for p in pairs]
        if v['note']:
            self.create_text(0, 0, text=v['note'], anchor='nw', width=width, fill=colors['muted'], font=(FONT, 8))
        if not v['rows']:
            return
        kind = 'pick' if v['kind'] == 'opp_pick' else v['kind']
        top = px(44) if v['note'] else px(20)      # không có ghi chú: bảng nằm sát tiêu đề, không chừa dòng trống
        columns, x = [], width - px(4)
        for name, w in reversed(self.COLUMNS[kind]):
            columns.insert(0, (name, x))
            x -= px(w)
        for name, right in columns:
            self.label(right, top - px(8), t('col_' + name), 'muted', anchor='e')
        for n, row in enumerate(rows):
            y = top + n * px(ROW_H)
            self.row(0, y, width, y + px(ROW_H), (row['hero'],))
            if n:
                self._line(y)
            self.create_image(px(22), y + px(ROW_H) / 2, image=self.pictures.icon(row['hero'], px(38)))
            why = advisor.reason_text(self.adviser, row) if kind == 'pick' else ''
            line = y + (px(14) if why else px(ROW_H) / 2)
            self.label(px(50), line, self.adviser.name(row['hero']), size=10, bold=True)
            for (_, right), (text, color) in zip(columns, self._cells(kind, row)):
                self.label(right, line, text, color, 10, True, 'e')
            if why:
                self.label(px(50), y + px(33), why, 'muted', width=width - px(54))
        y = top + len(rows) * px(ROW_H)
        if pairs:
            head = y + px(PAIR_HEAD) - px(10)
            self.label(0, head, t('card_pairs'), 'muted')
            for (_, right), name in zip(columns[-2:], (t('col_picked'), t('col_win'))):  # hai cột ngoài cùng: tên tướng của cặp có chỗ rộng hơn
                self.label(right, head, name, 'muted', anchor='e')
            self._pairs(pairs, y + px(PAIR_HEAD), columns[-2:])
        if v.get('risk'):
            self.label(0, y + px(16), t('risk_title'), 'muted')
            for i, row in enumerate(v['risk']):
                x = px(22) + i * width / 4
                self.create_image(x, y + px(48), image=self.pictures.icon(row['hero'], px(38)))
                self.label(x + px(26), y + px(48), f"{row['risk']:.0%}", size=10, bold=True)

    def _line(self, y):
        self.create_line(0, y, int(self['width']), y, fill=mix(self.colors['card'], self.colors['border'], 0.4))

    def _pairs(self, pairs, top, columns):
        px, half = self.px, (columns[0][1] - self.px(52)) / 2
        for n, p in enumerate(pairs):
            y = top + n * px(PAIR_H)
            self.row(0, y, int(self['width']), y + px(PAIR_H), p['heroes'])
            if n:
                self._line(y)
            for i, hero in enumerate(p['heroes']):
                x, guard = i * half, hero == p['guard']
                self.create_image(x + px(18), y + px(PAIR_H) / 2, image=self.pictures.icon(hero, px(30)))
                self.label(x + px(38), y + (px(12) if guard else px(PAIR_H) / 2), self.adviser.name(hero), width=half - px(42))
                if guard:
                    self.label(x + px(38), y + px(26), t('on_guard'), 'muted', 7)
            for (_, right), (text, color) in zip(columns, ((f"{p['share']:.1%}", 'fg'),
                                                           (f"{p['win_change'] * 100:+.1f}", tone(p['win_change'])))):
                self.label(right, y + px(PAIR_H) / 2, text, color, 10, True, 'e')


class Pairs(Suggestions):
    """Ba cặp tướng của lượt chọn hai tướng (advisor.view()['pairs']), trong khung riêng dưới bàn draft."""

    def __init__(self, parent, pictures, px, adviser, on_click, on_info):
        super().__init__(parent, pictures, px, adviser, on_click, on_info)
        self.configure(height=px(20) + 3 * px(PAIR_H))
        self.last = None
        # khung giãn theo cửa sổ: lời nhắc nằm giữa phần trống, vẽ lại khi khung đổi cỡ
        self.bind('<Configure>', lambda e: self.last and not self.rows and self.render(*self.last), add='+')

    def render(self, v, colors):
        px, width = self.px, int(self['width'])
        self.last = v, colors
        self.clear(colors)
        pairs = v.get('pairs') or []
        self.rows = [p['heroes'] for p in pairs]
        if not pairs:
            height = self.winfo_height() if self.winfo_height() > 1 else int(self['height'])
            self.create_text(width / 2, height / 2, text=t('pairs_hint'), anchor='center', justify='center',
                             width=min(width - px(40), px(360)), fill=colors['muted'], font=(FONT, 9))
            return
        columns = [(t('col_picked'), width - px(60)), (t('col_win'), width - px(4))]     # cùng chỗ với hai cột ngoài cùng của bảng gợi ý
        for name, right in columns:
            self.label(right, px(12), name, 'muted', anchor='e')
        self._pairs(pairs, px(20), columns)


class HeroTable(ttk.Frame):
    """Bảng tướng cuộn được. columns: [(tên, bề rộng)], tên là khoá chữ col_<tên> trong i18n; render(rows): [(tướng, [(chữ, màu)])]."""

    def __init__(self, parent, pictures, px, names, on_info, columns, width, height):
        super().__init__(parent, style='CardInner.TFrame')
        self.names, self.columns, self.px = names, columns, px
        self.canvas = HeroCanvas(self, pictures, px, lambda heroes, hero: on_info(hero), on_info, width=px(width) - px(14),
                                 height=px(height))
        self.canvas.pack(side='left', fill='both', expand=True)
        self.scroll = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrolled, yscrollincrement=1)
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(-e.delta // 120 * px(40), 'units'))

    def _scrolled(self, first, last):
        """Thanh cuộn chỉ hiện khi bảng dài hơn chỗ (bảng trống không còn thanh xám dọc cả thẻ); cột chữ không dịch vì bảng
        vẽ theo bề rộng đã đặt của canvas."""
        need = float(first) > 0 or float(last) < 1
        if need and not self.scroll.winfo_manager():
            self.scroll.pack(side='right', fill='y')
        elif not need and self.scroll.winfo_manager():
            self.scroll.pack_forget()
        self.scroll.set(first, last)

    def render(self, title, rows, colors, empty=''):
        c, px, width, h = self.canvas, self.px, int(self.canvas['width']), self.px(30)
        c.clear(colors)
        right, x = [], width - px(4)
        for name, w in reversed(self.columns):
            right.insert(0, x)
            c.label(x, px(10), t('col_' + name), 'muted', anchor='e')
            x -= px(w)
        c.label(0, px(10), title, bold=True, size=9)
        for n, (hero, cells) in enumerate(rows):
            y = px(22) + n * h
            c.row(0, y, width, y + h, (hero,))
            c.create_image(px(14), y + h / 2, image=c.pictures.icon(hero, px(24)))
            c.label(px(32), y + h / 2, self.names.get(hero, hero), width=x - px(34))
            for at, (text, color) in zip(right, cells):
                c.label(at, y + h / 2, text, color, 9, True, 'e')
        if not rows and empty:
            c.create_text(0, px(28), text=empty, anchor='nw', width=width, fill=colors['muted'], font=(FONT, 8))
        c.configure(scrollregion=(0, 0, width, px(22) + len(rows) * h))
        c.yview_moveto(0)


class HeroDetails(HeroCanvas):
    """Mọi điều đã biết về một tướng (advisor.Advisor.details). on_info(tướng) khi bấm vào tướng trong danh sách."""
    COL = 276

    def __init__(self, parent, pictures, px, on_info):
        super().__init__(parent, pictures, px, lambda heroes, hero: on_info(hero), on_info, width=px(DETAILS_W), height=px(578))

    def render(self, hero, name, d, names, items, colors):
        """d: kết quả details(), None nếu tướng chưa có trận nào."""
        px = self.px
        self.clear(colors)
        self.create_image(px(28), px(28), image=self.pictures.icon(hero, px(54)))
        self.label(px(66), px(18), name, size=13, bold=True)
        if d is None:
            self.label(px(66), px(40), t('no_hero_matches'), 'muted', 9)
            return
        self.label(px(66), px(40), f"{d['element']} {d['role']}".strip(), 'muted', 9)
        stats = (('matches', advisor.count_text(d['matches'])), ('picked_in', f"{d['pick_rate']:.0%}"),
                 ('win_rate', f"{d['win_rate']:.0%}"), ('ban_risk', f"{d['ban_rate']:.0%}"), ('prebanned', f"{max(d['preban']):.0%}"))
        for n, (title, value) in enumerate(stats):
            x = px(n * DETAILS_W / len(stats))
            self.label(x, px(72), t('stat_' + title), 'muted')
            self.label(x, px(90), value, size=12, bold=True)
        self._steps(d['steps'], px(112))
        y = px(204)
        gear = d['gear']
        if gear:
            end = self._items(0, y, t('gear_sets'), 'sets', gear['sets'], items)
            end = self._items(0, end + px(8), t('artifacts'), 'artifacts', gear['artifacts'], items)
            self.create_text(0, end + px(8), anchor='nw', width=px(self.COL - 12), fill=colors['muted'], font=(FONT, 8),
                             text=t('gear_from', matches=advisor.count_text(gear['matches']), first=f"{gear['first']:.0%}"))
        else:
            self.create_text(0, y, anchor='nw', width=px(self.COL - 12), fill=colors['muted'], font=(FONT, 8),
                             text=t('no_gear'))
        for title, key in (('good_with', 'with'), ('strong_against', 'good'), ('weak_against', 'bad')):
            y = self._partners(px(DETAILS_W - self.COL), y, t(title), d[key], names) + px(8)

    def _steps(self, shares, y):
        """Cột: tướng này hay được chọn ở số thứ tự nào."""
        px, w, top = self.px, self.px(DETAILS_W) / 10, max(shares)
        self.label(0, y + px(4), t('pick_number'), 'muted')
        base, high = y + px(64), px(34)
        for n, v in enumerate(shares):
            x, h = n * w, max(1, round(high * v / top))
            fill = self.colors['accent'] if v == top else mix(self.colors['card'], self.colors['accent'], 0.45)   # chỉ cột cao nhất đậm
            self.create_rectangle(x + px(8), base - h, x + w - px(8), base, fill=fill, outline='')
            self.label(x + w / 2, base - h - px(7), f'{v:.0%}', size=7, anchor='center')
            self.label(x + w / 2, base + px(9), f'#{n + 1}', 'muted', 7, anchor='center')

    def _head(self, x, y, title, columns):
        px = self.px
        self.label(x, y + px(8), title, size=9, bold=True)
        for right, name in columns:
            self.label(x + px(right), y + px(8), name, 'muted', anchor='e')
        return y + px(20)

    def _items(self, x, y, title, kind, rows, items):
        px = self.px
        y = self._head(x, y, title, ((216, t('col_used')), (268, t('col_item_win'))))
        for r in rows[:5]:
            codes = sorted(set(r['code'].split('+')), key=r['code'].index)
            at = x
            for code in codes:
                self.create_image(at + px(11), y + px(13), image=self.pictures.item(kind, code, px(22)))
                at += px(18 if kind == 'sets' else 24)
            count = lambda c: f" x{r['code'].count(c)}" if r['code'].count(c) > 1 else ''
            self.label(at + px(8), y + px(13), ' + '.join(items[kind].get(c, c) + count(c) for c in codes), width=x + px(184) - at - px(8))
            self.label(x + px(216), y + px(13), f"{r['share']:.0%}", size=9, bold=True, anchor='e')
            self.label(x + px(268), y + px(13), f"{r['win_rate']:.0%}", size=9, bold=True, anchor='e')
            y += px(26)
        return y

    def _partners(self, x, y, title, rows, names):
        px = self.px
        y = self._head(x, y, title, ((206, t('col_win')), (274, t('col_win_rate'))))
        if not rows:
            self.label(x, y + px(13), t('not_enough'), 'muted')
            return y + px(26)
        for r in rows[:4]:
            self.row(x, y, x + px(self.COL), y + px(24), (r['hero'],))
            self.create_image(x + px(12), y + px(12), image=self.pictures.icon(r['hero'], px(21)))
            self.label(x + px(28), y + px(12), names.get(r['hero'], r['hero']), width=px(136))
            self.label(x + px(206), y + px(12), f"{r['win_change'] * 100:+.1f}", tone(r['win_change']), 9, True, 'e')
            self.label(x + px(274), y + px(12), t('rate_of', rate=f"{r['win_rate']:.0%}", count=advisor.count_text(r['matches'])), 'muted', anchor='e')
            y += px(24)
        return y


class HeroGrid(ttk.Frame):
    """Ô tìm + hàng nút lọc hệ / class + lưới tướng. heroes: [(code, tên)]; on_click(code); on_info(code) khi bấm chuột phải;
    is_on(code) -> False thì vẽ xám; info: {code: {'element', 'role'}} (art.hero_info) cho nút lọc.
    lazy: đang nằm ở tab ẩn thì chưa vẽ, đợi tới khi tab được mở."""
    CELL_W, CELL_H, ICON = 78, 84, 48
    BADGE, CHIP, CHIP_STEP, CHIP_GAP = 22, 30, 34, 17   # nút lọc: cỡ biểu tượng, cỡ ô, khoảng cách, chỗ cho vạch giữa nhóm hệ và class

    def __init__(self, parent, pictures, px, heroes, on_click, on_info, is_on=lambda code: True, rows=5, columns=7,
                 lazy=False, info=None):
        super().__init__(parent, style='CardInner.TFrame')
        self.pictures, self.px, self.on_click, self.is_on, self.columns = pictures, px, on_click, is_on, columns
        self.heroes, self.shown, self.colors = heroes, [], None
        self.info, self.picked = info if info is not None else {}, {kind: set() for kind, _ in FILTERS}
        self.lazy, self.late = lazy, False
        self.query = tk.StringVar(self)
        self.bar = ttk.Frame(self, style='CardInner.TFrame')
        self.bar.pack(fill='x', pady=(0, px(6)))
        self.search_label = ttk.Label(self.bar, text=t('search'), style='Card.TLabel')
        self.search_label.pack(side='left', padx=(0, px(6)))
        self.entry = ttk.Entry(self.bar, textvariable=self.query, width=24)
        self.entry.pack(side='left')
        row = ttk.Frame(self, style='CardInner.TFrame')
        row.pack(fill='x', pady=(0, px(8)))
        self.filters = tk.Canvas(row, height=px(self.CHIP), highlightthickness=0,
                                 width=px(self.CHIP_STEP) * sum(len(keys) for _, keys in FILTERS) + px(self.CHIP_GAP))
        self.filters.pack(side='left')
        self.found = ttk.Label(row, style='CardMuted.TLabel')       # số tướng khớp, chỉ khi đang tìm hoặc lọc
        self.found.pack(side='right', padx=(0, px(4)))
        for kind, keys in FILTERS:
            for key in keys:
                self.filters.tag_bind('f' + key, '<Button-1>', lambda e, kind=kind, key=key: self.toggle(kind, key))
                Tip(self.filters, (advisor.ELEMENTS if kind == 'element' else advisor.ROLES)[key], 'f' + key)
                for event, on in (('<Enter>', True), ('<Leave>', False)):
                    self.filters.tag_bind('f' + key, event, lambda e, key=key, on=on: self._chip_hover(key, on), add='+')
        self.chips = {}                             # nút lọc -> (nền thường, nền khi rê chuột), dựng ở _draw_filters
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
        self.hot = None                             # tướng đang có nền nổi dưới chuột
        self.query.trace_add('write', lambda *_: self.draw())
        self.entry.bind('<Return>', lambda e: self.shown and on_click(self.shown[0]))

    def set_heroes(self, heroes):
        self.heroes = heroes
        self.draw()

    def toggle(self, kind, key):
        """Bấm một nút lọc: bật / tắt. Trong một nhóm bật nhiều nút = tướng thuộc một trong các nút; không bật nút nào = mọi tướng."""
        self.picked[kind] ^= {key}
        self._draw_filters(self.colors)
        self.draw()

    def matches(self):
        words = self.query.get().lower().split()
        return [c for c, name in self.heroes if all(w in name.lower() for w in words)
                and all(not on or self.info.get(c, {}).get(kind) in on for kind, on in self.picked.items())]

    def _draw_filters(self, c):
        """Mỗi nút là một ô bo góc: đang chọn thì nền ngả màu nhấn và có viền màu nhấn; nhóm đã có nút được chọn thì các nút
        còn lại của nhóm mờ đi. Giữa nhóm hệ và nhóm class có một vạch."""
        px, f = self.px, self.filters
        f.delete('all')
        f.configure(bg=c['card'])
        light, size, chip, x = sum(hex_rgb(c['card'])) > 384, px(self.BADGE), px(self.CHIP), px(self.CHIP_STEP) / 2
        y = chip / 2
        rest, chosen = (self.pictures.tile(chip, chip, px(7), mix(c['card'], c['border'], 0.22)),
                        self.pictures.tile(chip, chip, px(7), mix(c['card'], c['accent'], 0.28), c['accent']))
        hover = {rest: self.pictures.tile(chip, chip, px(7), mix(c['card'], c['border'], 0.45)),
                 chosen: self.pictures.tile(chip, chip, px(7), mix(c['card'], c['accent'], 0.40), c['accent'])}
        for n, (kind, keys) in enumerate(FILTERS):
            if n:
                line = x - px(self.CHIP_STEP) / 2 + px(self.CHIP_GAP) / 2
                f.create_line(line, px(6), line, chip - px(6), fill=c['border'])
                x += px(self.CHIP_GAP)
            for key in keys:
                on = key in self.picked[kind]
                back = chosen if on else rest
                self.chips[key] = back, hover[back]
                f.create_image(x, y, image=back, tags=('f' + key, 'b' + key))
                f.create_image(x, y, image=self.pictures.badge(key, size, light, bool(self.picked[kind]) and not on), tags='f' + key)
                x += px(self.CHIP_STEP)

    def _chip_hover(self, key, on):
        """Rê chuột vào nút lọc: nền đậm hơn một chút và con trỏ bàn tay (chỉ trên nút, không trên khe giữa các nút)."""
        if key in self.chips:
            self.filters.itemconfigure('b' + key, image=self.chips[key][on])
        self.filters.configure(cursor='hand2' if on else '')

    def _hover(self, e):
        """Nền nổi bo góc dưới tướng đang trỏ chuột."""
        code, c = e and self._at(e), self.colors
        if code == self.hot:
            return
        self.hot = code
        self.canvas.delete('hover')
        if not code or not c:
            return
        px, n = self.px, self.shown.index(code)
        w, h = px(self.CELL_W) - px(4), px(self.CELL_H) - px(2)
        x, y = n % self.columns * px(self.CELL_W) + px(2), n // self.columns * px(self.CELL_H)
        self.canvas.create_image(x, y, image=self.pictures.tile(w, h, px(8), c['hover']), anchor='nw', tags='hover')
        self.canvas.tag_lower('hover')

    def draw(self, colors=None):
        self.colors = colors or self.colors
        if not self.colors:
            return
        c, px, names = self.colors, self.px, dict(self.heroes)
        if colors:                                  # nút lọc chỉ đổi khi bấm hoặc đổi màu nền, không vẽ lại mỗi lần gõ
            self._draw_filters(c)
        self.canvas.delete('all')
        self.hot = None
        self.canvas.configure(bg=c['card'])
        self.shown = self.matches()
        searching = self.query.get().strip() or any(self.picked.values())
        self.found.configure(text=t('heroes_found', n=len(self.shown)) if searching and self.shown else '')
        self.late = self.lazy and not self.canvas.winfo_viewable()
        if self.late:
            return
        if self.query.get().strip() and self.shown:     # đang gõ: Enter sẽ chọn tướng đầu tiên, viền màu nhấn cho biết đó là ai
            self.canvas.create_image(px(2), 0, anchor='nw', image=self.pictures.tile(
                px(self.CELL_W) - px(4), px(self.CELL_H) - px(2), px(8), mix(c['card'], c['accent'], 0.18), c['accent']))
        for n, code in enumerate(self.shown):
            x = (n % self.columns + 0.5) * px(self.CELL_W)
            y = n // self.columns * px(self.CELL_H)
            on = self.is_on(code)
            self.canvas.create_image(x, y + px(4), image=self.pictures.icon(code, px(self.ICON), not on), anchor='n', tags='i' + code)
            self.canvas.create_text(x, y + px(54), text=names[code], width=px(self.CELL_W - 4), anchor='n', justify='center',
                                    fill=c['fg'] if on else c['muted'], font=(FONT, 7), tags='t' + code)
        if not self.shown:
            self.canvas.create_text(px(8), px(8), text=t('no_such_hero'), anchor='nw', fill=c['muted'], font=(FONT, 9))
        rows = -(-len(self.shown) // self.columns)
        self.canvas.configure(scrollregion=(0, 0, px(self.CELL_W) * self.columns, max(1, rows * px(self.CELL_H))))
        self.canvas.yview_moveto(0)

    def refresh(self, code):
        """Vẽ lại sáng / xám của một tướng."""
        on = self.is_on(code)
        self.canvas.itemconfigure('i' + code, image=self.pictures.icon(code, self.px(self.ICON), not on))
        self.canvas.itemconfigure('t' + code, fill=self.colors['fg'] if on else self.colors['muted'])

    def _at(self, e):
        col = int(e.x // self.px(self.CELL_W))
        n = int(self.canvas.canvasy(e.y) // self.px(self.CELL_H)) * self.columns + col
        if col < self.columns and 0 <= n < len(self.shown):
            return self.shown[n]
