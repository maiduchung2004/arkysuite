"""Support Arkysuite dialog with dynamic VietQR and leaderboard link.

Standard library and tkinter only: the hub has no cv2 / numpy / PIL.
Only released builds (sys.frozen) or ARKYSUITE_FEEDBACK_URL call the server; source runs keep the static QR image.
"""
import json
import math
import os
import random
import re
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request

import report
import support

HTTP_TIMEOUT = 15
POLL_MS = 5000
WAIT_SECS = 300
POLL_MAX = WAIT_SECS * 1000 // POLL_MS
QR_EMOTE_COUNT = 6
QR_EMOTE_MS = 100
CODE_RE = re.compile(r'^[0-9A-HJKMNP-TV-Z]{6}$')

TEXTS = {
    'title': {'en': 'Support Arkysuite', 'vi': 'Ủng hộ Arkysuite'},
    'nickname': {'en': 'Nickname on leaderboard (optional)', 'vi': 'Biệt danh trên BXH (không bắt buộc)'},
    'custom': {'en': 'Custom', 'vi': 'Tuỳ chọn'},
    'custom_ph': {'en': 'Enter amount', 'vi': 'Nhập số tiền'},
    'unit': {'en': 'VND', 'vi': 'VNĐ'},
    'custom_hint': {'en': 'Enter whole VND amount (1,000 – 500,000,000)', 'vi': 'Nhập số tiền nguyên từ 1.000 đến 500.000.000'},
    'make_qr': {'en': 'Generate QR', 'vi': 'Tạo mã QR'},
    'making': {'en': 'Generating QR…', 'vi': 'Đang tạo mã QR…'},
    'copy_memo': {'en': 'Copy memo', 'vi': 'Chép nội dung'},
    'waiting': {'en': 'Waiting for transfer…', 'vi': 'Đang chờ nhận chuyển khoản…'},
    'paid': {'en': 'Received {amt}! Thank you for supporting Arkysuite.', 'vi': 'Đã nhận {amt}! Cảm ơn bạn đã ủng hộ Arkysuite.'},
    'offline': {'en': 'Could not create a dynamic QR right now. You can scan the static QR above.',
                'vi': 'Chưa tạo được mã QR động lúc này. Bạn có thể quét mã QR tĩnh ở trên.'},
    'static_hint': {'en': 'Scan with a Vietnamese banking app or MoMo.',
                    'vi': 'Quét bằng app ngân hàng hoặc MoMo.'},
}


def text(key, lang, **kw):
    out = TEXTS[key].get(lang, TEXTS[key]['en'])
    return out.format(**kw) if kw else out


def _fmt_vnd(n):
    return f'{int(round(n)):,}'.replace(',', '.') + 'đ'


def fmt_countdown(secs):
    s = max(0, int(secs))
    return f'{s // 60:02d}:{s % 60:02d}'


def _waiting_text(lang, secs):
    return f"{text('waiting', lang)} ({fmt_countdown(secs)})"


def format_vnd_input(raw):
    digits = ''.join(ch for ch in str(raw or '') if '0' <= ch <= '9').lstrip('0')[:9]
    return f'{int(digits):,}' if digits else ''


# --- Pure-Python ISO 18004 QR encoder (Byte mode, ECC Level H, Versions 1..14) ---
_QR_VERSIONS_H = (
    None,
    (9, 17, 1, 9, 0, 0, ()),
    (16, 28, 1, 16, 0, 0, (6, 18)),
    (26, 22, 2, 13, 0, 0, (6, 22)),
    (36, 16, 4, 9, 0, 0, (6, 26)),
    (46, 22, 2, 11, 2, 12, (6, 30)),
    (60, 28, 4, 15, 0, 0, (6, 34)),
    (66, 26, 4, 13, 1, 14, (6, 22, 38)),
    (86, 26, 4, 14, 2, 15, (6, 24, 42)),
    (100, 24, 4, 12, 4, 13, (6, 26, 46)),
    (122, 28, 6, 15, 2, 16, (6, 28, 50)),
    (140, 24, 3, 12, 8, 13, (6, 30, 54)),
    (158, 28, 7, 14, 4, 15, (6, 32, 58)),
    (180, 22, 12, 11, 4, 12, (6, 34, 62)),
    (197, 24, 11, 12, 5, 13, (6, 26, 46, 66)),
)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]] if (a and b) else 0


def _rs_rem(data, ec_len):
    poly = [1]
    for i in range(ec_len):
        nxt = [0] * (len(poly) + 1)
        f = _GF_EXP[i]
        for j, p in enumerate(poly):
            nxt[j] ^= p
            nxt[j + 1] ^= _gf_mul(p, f)
        poly = nxt
    rem = [0] * ec_len
    for b in data:
        f = b ^ rem[0]
        rem = rem[1:] + [0]
        for j in range(ec_len):
            rem[j] ^= _gf_mul(poly[j + 1], f)
    return rem


def _bch(val, bits, poly):
    d = val << bits
    for i in range(bits + 5, bits - 1, -1):
        if d & (1 << i):
            d ^= poly << (i - bits)
    return (val << bits) | d


def encode_qr_matrix(payload):
    raw = payload.encode('utf-8')
    ver = next((v for v in range(1, len(_QR_VERSIONS_H)) if len(raw) + (3 if v >= 10 else 2) <= _QR_VERSIONS_H[v][0]), 0)
    if not ver:
        raise ValueError('QR payload too long')
    tot, ec, g1b, g1d, g2b, g2d, align = _QR_VERSIONS_H[ver]
    bits = []

    def push(val, length):
        for i in range(length - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(4, 4)
    push(len(raw), 16 if ver >= 10 else 8)
    for b in raw:
        push(b, 8)
    push(0, min(4, tot * 8 - len(bits)))
    while len(bits) & 7:
        bits.append(0)
    data = [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(data) < tot:
        data.append(pad)
        pad = 0x11 if pad == 0xEC else 0xEC
    blocks, off = [], 0
    for count, size in ((g1b, g1d), (g2b, g2d)):
        for _ in range(count):
            sl = data[off:off + size]
            blocks.append((sl, _rs_rem(sl, ec)))
            off += size
    cw = [d[i] for i in range(max(g1d, g2d)) for d, _ in blocks if i < len(d)]
    cw += [e[i] for i in range(ec) for _, e in blocks]

    size = ver * 4 + 17
    base = [-1] * (size * size)

    def put(r, c, v):
        if 0 <= r < size and 0 <= c < size:
            base[r * size + c] = 1 if v else 0

    for tr, tc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                inside = 0 <= r <= 6 and 0 <= c <= 6
                put(tr + r, tc + c, inside and (r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)))
    for ar in align:
        for ac in align:
            if (ar == 6 and ac == 6) or (ar == 6 and ac == align[-1]) or (ar == align[-1] and ac == 6):
                continue
            for r in range(-2, 3):
                for c in range(-2, 3):
                    put(ar + r, ac + c, max(abs(r), abs(c)) != 1)
    for i in range(8, size - 8):
        put(6, i, (i & 1) == 0)
        put(i, 6, (i & 1) == 0)
    put(size - 8, 8, 1)
    for i in range(9):
        if base[8 * size + i] == -1:
            base[8 * size + i] = 0
        if base[i * size + 8] == -1:
            base[i * size + 8] = 0
    for i in range(8):
        base[8 * size + (size - 1 - i)] = 0
        if i < 7:
            base[(size - 1 - i) * size + 8] = 0
    if ver >= 7:
        vi = _bch(ver, 12, 0x1F25)
        for i in range(18):
            b = (vi >> i) & 1
            a, c = size - 11 + (i % 3), i // 3
            put(c, a, b)
            put(a, c, b)

    data_bits = [(x >> b) & 1 for x in cw for b in range(7, -1, -1)]
    pos, up, col = [], True, size - 1
    while col > 0:
        if col == 6:
            col -= 1
        for st in range(size):
            r = size - 1 - st if up else st
            for dx in (0, 1):
                c = col - dx
                if base[r * size + c] == -1:
                    pos.append((r, c))
        up = not up
        col -= 2

    masks = (
        lambda r, c: ((r + c) & 1) == 0,
        lambda r, c: (r & 1) == 0,
        lambda r, c: c % 3 == 0,
        lambda r, c: (r + c) % 3 == 0,
        lambda r, c: (((r >> 1) + c // 3) & 1) == 0,
        lambda r, c: ((r * c) % 2 + (r * c) % 3) == 0,
        lambda r, c: (((r * c) % 2 + (r * c) % 3) & 1) == 0,
        lambda r, c: (((r + c) % 2 + (r * c) % 3) & 1) == 0,
    )
    best_sc, best_grid = float('inf'), None
    for m, mf in enumerate(masks):
        g = [1 if v == 1 else 0 for v in base]
        for idx, (r, c) in enumerate(pos):
            bit = data_bits[idx] if idx < len(data_bits) else 0
            g[r * size + c] = bit ^ 1 if mf(r, c) else bit
        fmt = _bch(16 | (m & 7), 10, 0x537) ^ 0x5412
        for i in range(15):
            bit = (fmt >> i) & 1
            vr = i if i < 6 else (i + 1 if i < 8 else size - 15 + i)
            hc = size - 1 - i if i < 8 else (15 - i if i < 9 else 14 - i)
            g[vr * size + 8] = bit
            g[8 * size + hc] = bit
        g[(size - 8) * size + 8] = 1
        sc = 0
        for r in range(size):
            run = 1
            for c in range(1, size):
                if g[r * size + c] == g[r * size + c - 1]:
                    run += 1
                    sc += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if g[r * size + c] == g[(r - 1) * size + c]:
                    run += 1
                    sc += 3 if run == 5 else (1 if run > 5 else 0)
                else:
                    run = 1
        for r in range(size - 1):
            for c in range(size - 1):
                v = g[r * size + c]
                if v == g[r * size + c + 1] == g[(r + 1) * size + c] == g[(r + 1) * size + c + 1]:
                    sc += 3
        dk = sum(g)
        sc += int(abs(dk * 100 / len(g) - 50) // 5) * 10
        if sc < best_sc:
            best_sc, best_grid = sc, g
    return size, [v == 1 for v in best_grid]


def qr_photo(master, payload, target_px=240):
    size, modules = encode_qr_matrix(payload)
    qz = 4
    total = size + qz * 2
    scale = max(2, target_px // total)
    dim = total * scale
    img = tk.PhotoImage(master=master, width=dim, height=dim)
    img.put('#FFFFFF', to=(0, 0, dim, dim))
    for r in range(size):
        y0 = (r + qz) * scale
        for c in range(size):
            if modules[r * size + c]:
                x0 = (c + qz) * scale
                img.put('#111111', to=(x0, y0, x0 + scale, y0 + scale))
    return img


def _http_json(url, method='GET', body=None):
    data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
    headers = {'User-Agent': 'Arkysuite-PC'}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.build_opener(report._NoRedirect).open(req, timeout=HTTP_TIMEOUT) as resp:
        return resp.status, json.loads(resp.read(16384).decode('utf-8'))


def create_intent(base, nickname='', amount_vnd=0, platform='pc'):
    url = base.rstrip('/') + '/v1/donate/intent'
    code, body = _http_json(url, 'POST', {
        'nickname': report.clean_nickname(nickname),
        'amount_vnd': int(amount_vnd),
        'platform': platform,
    })
    if code != 201 or not isinstance(body, dict) or not CODE_RE.fullmatch(str(body.get('code', ''))):
        raise ValueError(f'bad intent response: {code}')
    return body


def poll_intent(base, code):
    url = base.rstrip('/') + '/v1/donate/intent/' + str(code)
    status, body = _http_json(url, 'GET')
    if status != 200 or not isinstance(body, dict):
        raise ValueError(f'bad poll response: {status}')
    return body


class _MemoCopyButton(tk.Canvas):
    def __init__(self, parent, colors, px, height, command):
        super().__init__(parent, width=1, height=height, bg=colors['bg'], bd=0, highlightthickness=0, cursor='hand2')
        self.c, self.px, self._h, self._cmd = colors, px, height, command
        self.text = ''
        self._copied = False
        self._hot = False
        self._bg_img = None
        self._last_key = None
        self.bind('<Configure>', lambda e: self._draw())
        self.bind('<Enter>', lambda e: self._set_hot(True))
        self.bind('<Leave>', lambda e: self._set_hot(False))
        self.bind('<ButtonRelease-1>', lambda e: self._cmd())

    def set_text(self, value):
        self.text = value
        self._draw()

    def set_copied(self, copied):
        self._copied = copied
        self._draw()

    def _set_hot(self, hot):
        self._hot = hot
        self._draw()

    def _draw(self):
        from rounded import CONTROL_RADIUS, rounded_image
        w = self.winfo_width()
        h = self.winfo_height() or self._h
        if w < 10 or h < 10:
            return
        c = self.c
        ok_col = c.get('ok', c['accent'])
        fill = c['hover'] if self._hot else c['panel']
        edge = ok_col if self._copied else (c['accent'] if self._hot else c['border'])
        key = (w, h, fill, edge)
        if key != self._last_key:
            self._bg_img = rounded_image(self, w, h, self.px(CONTROL_RADIUS), c['bg'], fill, edge)
            self._last_key = key
        self.delete('all')
        self.create_image(0, 0, anchor='nw', image=self._bg_img)
        icon_s = self.px(14)
        gap = self.px(6)
        from tkinter import font as tkfont
        fnt = (f'{report.FONT} Semibold', 9)
        fobj = tkfont.Font(root=self, font=fnt)
        tw = fobj.measure(self.text) if self.text else 0
        total_w = icon_s + (gap + tw if tw else 0)
        x0 = max(self.px(8), (w - total_w) // 2)
        iy = (h - icon_s) // 2
        if self._copied:
            self.create_line(x0 + icon_s * 0.12, iy + icon_s * 0.54,
                             x0 + icon_s * 0.38, iy + icon_s * 0.80,
                             x0 + icon_s * 0.90, iy + icon_s * 0.22,
                             fill=ok_col, width=max(2, self.px(2)), capstyle='round', joinstyle='round')
        else:
            icol = c['fg'] if self._hot else c['muted']
            sw = max(1, self.px(1.4))
            self.create_line(x0 + icon_s * 0.28, iy + icon_s * 0.24,
                             x0 + icon_s * 0.28, iy + icon_s * 0.10,
                             x0 + icon_s * 0.88, iy + icon_s * 0.10,
                             x0 + icon_s * 0.88, iy + icon_s * 0.72,
                             x0 + icon_s * 0.72, iy + icon_s * 0.72,
                             fill=icol, width=sw, capstyle='round', joinstyle='round')
            self.create_rectangle(x0 + icon_s * 0.10, iy + icon_s * 0.28,
                                  x0 + icon_s * 0.70, iy + icon_s * 0.90,
                                  outline=icol, width=sw)
        if self.text:
            self.create_text(x0 + icon_s + gap, h // 2, anchor='w', text=self.text,
                             fill=c['fg'], font=fnt)


class DonateWindow:
    AMOUNTS = (10000, 20000, 50000, 100000, 0)

    def __init__(self, widget, colors, lang):
        from rounded import CONTROL_RADIUS, RoundBox, RoundButton
        from theme import CORNERS
        self.c, self.lang = colors, lang
        self.owner = widget.winfo_toplevel()
        self.scale = widget.winfo_fpixels('1i') / 96
        self.win = tk.Toplevel(self.owner, bg=colors['bg'], padx=self.px(18), pady=self.px(14))
        self.win.withdraw()
        self.win.title(text('title', lang))
        self.win.resizable(False, False)
        self.win.transient(self.owner)
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self.win.bind('<Escape>', lambda e: self.close())
        self.closed = False
        self.poll_job = None
        self.countdown_job = None
        self.wait_deadline = 0.0
        self.copy_job = None
        self.emote_job = None
        self._emote_frames = []
        self._emote_idx = 0
        self._last_emote = 0
        self.poll_count = 0
        self.intent = None
        self.picked_amount = 50000

        self.qr_label = tk.Label(self.win, bg=colors['bg'], bd=0)
        self.qr_label.pack(pady=(0, self.px(6)))
        self.emote_box = tk.Frame(self.qr_label, bg='#FFFFFF', bd=0, padx=self.px(3), pady=self.px(3))
        self.emote_lbl = tk.Label(self.emote_box, bg='#FFFFFF', bd=0)
        self.emote_lbl.pack()
        self._show_static_qr()

        self.bank_lbl = tk.Label(self.win, text='', bg=colors['bg'], fg=colors['fg'],
                                 font=(f'{report.FONT} Semibold', 9), justify='center')

        self.status_lbl = tk.Label(self.win, text=text('static_hint', lang), bg=colors['bg'], fg=colors['muted'],
                                   font=(report.FONT, 9), justify='center', wraplength=self.px(320))
        self.status_lbl.pack(pady=(0, self.px(8)))

        self._copied = False

        nick_box = RoundBox(self.win, colors['bg'], colors['panel'], colors['border'], self.px, CONTROL_RADIUS)
        nick_box.pack(fill='x', pady=(self.px(2), 0))
        self.nick_var = tk.StringVar(self.win, report.load_nickname())
        self.nick_var.trace_add('write', lambda *a: len(self.nick_var.get()) > report.MAX_NICKNAME
                                and self.nick_var.set(self.nick_var.get()[:report.MAX_NICKNAME]))
        self.nick_entry = tk.Entry(nick_box, textvariable=self.nick_var, font=(report.FONT, 10),
                                   bg=colors['panel'], fg=colors['fg'], relief='flat', bd=0,
                                   highlightthickness=0, insertbackground=colors['fg'])
        self.nick_entry.pack(fill='x', padx=self.px(8) + 1, pady=self.px(5) + 1)
        self.nick_entry.bind('<FocusIn>', lambda e: nick_box.set_edge(colors['accent']), add='+')
        self.nick_entry.bind('<FocusOut>', lambda e: nick_box.set_edge(colors['border']), add='+')
        self.nick_hint = self._attach_hint(nick_box, self.nick_entry, self.nick_var, text('nickname', lang))

        self.chips_frame = tk.Frame(self.win, bg=colors['bg'])
        self.chips_frame.pack(fill='x', pady=(self.px(8), 0))
        self.chip_btns = {}
        for i, amt in enumerate(self.AMOUNTS):
            lbl = f'{amt // 1000}k' if amt else text('custom', lang)
            b = RoundButton(self.chips_frame, lbl, (report.FONT, 9), lambda a=amt: self.pick_amount(a), self.px,
                            pad=(10, 5), radius=CONTROL_RADIUS,
                            behind=colors['bg'], fill=colors['panel'], fore=colors['muted'],
                            edge=colors['border'], hot=colors['hover'], ring=colors['accent'])
            if amt != 0:
                self.chips_frame.columnconfigure(i, weight=1, uniform='amt')
                b.grid(row=0, column=i, sticky='ew', padx=(0, self.px(6)))
            else:
                self.chips_frame.columnconfigure(i, weight=0)
                b.grid(row=0, column=i, sticky='ew')
            self.chip_btns[amt] = b

        self.custom_box = RoundBox(self.win, colors['bg'], colors['panel'], colors['border'], self.px, CONTROL_RADIUS)
        self.custom_var = tk.StringVar(self.win, '')
        self._fmt_custom_lock = False
        self.custom_unit = tk.Label(self.custom_box, text=text('unit', lang), bg=colors['panel'], fg=colors['hint'],
                                    font=(report.FONT, 9), bd=0, padx=0, pady=0, cursor='xterm')
        self.custom_unit.pack(side='right', padx=(0, self.px(8) + 1))
        self.custom_entry = tk.Entry(self.custom_box, textvariable=self.custom_var, font=(report.FONT, 10),
                                     bg=colors['panel'], fg=colors['fg'], relief='flat', bd=0,
                                     highlightthickness=0, insertbackground=colors['fg'])
        self.custom_entry.pack(side='left', fill='x', expand=True, padx=(self.px(8) + 1, self.px(4)), pady=self.px(5) + 1)
        self.custom_unit.bind('<Button-1>', lambda e: self.custom_entry.focus_set())
        self.custom_entry.bind('<FocusIn>', lambda e: self.custom_box.set_edge(colors['accent']), add='+')
        self.custom_entry.bind('<FocusOut>', lambda e: self.custom_box.set_edge(colors['border']), add='+')
        self.custom_var.trace_add('write', self._on_custom_write)
        self.custom_hint = self._attach_hint(self.custom_box, self.custom_entry, self.custom_var, text('custom_ph', lang))
        self._paint_chips()

        self.action_row = tk.Frame(self.win, bg=colors['bg'])
        self.action_row.pack(fill='x', pady=(self.px(10), 0))
        self.gen_btn = RoundButton(self.action_row, text('make_qr', lang), (f'{report.FONT} Semibold', 10), self.generate,
                                   self.px, pad=(16, 8), radius=CORNERS['action'],
                                   behind=colors['bg'], fill=colors['gold'], fore=colors['gold_fg'],
                                   hot=colors['gold_hover'], off=(colors['panel'], colors['border'], colors['muted']))
        self.memo_btn = _MemoCopyButton(self.action_row, colors, self.px, self.gen_btn.winfo_reqheight(), self.copy_memo)
        self.action_row.columnconfigure(0, weight=1)
        self.gen_btn.grid(row=0, column=0, sticky='ew')

        report.title_bar(self.win, colors)
        self.win.update_idletasks()
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = self.owner.winfo_rootx() + (self.owner.winfo_width() - w) // 2
        y = self.owner.winfo_rooty() + (self.owner.winfo_height() - h) // 3
        x = max(0, min(x, sw - w))
        y = max(0, min(y, sh - h - self.px(40)))
        self.win.geometry(f'+{x}+{y}')
        self.win.deiconify()
        self.win.focus_set()

    def px(self, n):
        return max(1, int(round(n * self.scale)))

    def _attach_hint(self, box, entry, var, hint_text):
        tip = tk.Label(box, text=hint_text, bg=self.c['panel'], fg=self.c['hint'],
                       font=(report.FONT, 10), bd=0, padx=0, pady=0, cursor='xterm')
        tip.bind('<Button-1>', lambda e: entry.focus_set())

        def sync(*_args):
            if var.get():
                tip.place_forget()
            else:
                tip.place(in_=entry, relx=0, rely=0.5, anchor='w', x=1)

        var.trace_add('write', sync)
        sync()
        return tip

    def _show_static_qr(self):
        assets_dir = os.path.dirname(support.QR_FILE)
        preferred = os.path.join(assets_dir, 'donate_qr_pc_hi.png' if self.scale > 1.15 else 'donate_qr_pc.png')
        if os.path.isfile(preferred):
            image = tk.PhotoImage(master=self.win, file=preferred)
        elif os.path.isfile(support.QR_FILE):
            image = tk.PhotoImage(master=self.win, file=support.QR_FILE)
            while image.width() > 260:
                image = image.subsample(2)
        else:
            return
        self.qr_label.image = image
        self.qr_label.configure(image=image)

    def _paint_chips(self):
        c = self.c
        sel_fill = report.mix(c['panel'], c['accent'], 0.22)
        sel_hot = report.mix(c['panel'], c['accent'], 0.30)
        for amt, btn in self.chip_btns.items():
            active = amt == self.picked_amount
            btn.recolor(
                behind=c['bg'],
                fill=sel_fill if active else c['panel'],
                fore=c['fg'] if active else c['muted'],
                edge=c['accent'] if active else c['border'],
                hot=sel_hot if active else c['hover'],
                ring=c['accent'],
            )

    def pick_amount(self, amt):
        self.picked_amount = amt
        self._paint_chips()
        if amt == 0:
            self.custom_box.pack(fill='x', pady=(self.px(6), 0), after=self.chips_frame)
            self.custom_entry.focus_set()
        else:
            self.custom_box.pack_forget()

    def _on_custom_write(self, *_args):
        if self._fmt_custom_lock:
            return
        raw = self.custom_var.get()
        formatted = format_vnd_input(raw)
        if formatted == raw:
            return
        self._fmt_custom_lock = True
        try:
            try:
                pos = self.custom_entry.index(tk.INSERT)
            except tk.TclError:
                pos = len(raw)
            digits_before = sum(1 for ch in raw[:pos] if '0' <= ch <= '9')
            self.custom_var.set(formatted)
            nxt, seen = 0, 0
            while nxt < len(formatted) and seen < digits_before:
                if '0' <= formatted[nxt] <= '9':
                    seen += 1
                nxt += 1
            try:
                self.custom_entry.icursor(nxt)
            except tk.TclError:
                pass
        finally:
            self._fmt_custom_lock = False

    def _amount(self):
        if self.picked_amount != 0:
            return self.picked_amount
        raw = self.custom_var.get().strip().replace('.', '').replace(',', '')
        if not raw.isdigit():
            return None
        val = int(raw)
        return val if 1000 <= val <= 500_000_000 else None

    def generate(self):
        nick = report.clean_nickname(self.nick_var.get())
        report.save_nickname(nick)
        amt = self._amount()
        if amt is None:
            self.status_lbl.configure(text=text('custom_hint', self.lang), fg=self.c['bad'])
            return
        base = report.feedback_url()
        if not base:
            self.status_lbl.configure(text=text('offline', self.lang), fg=self.c['muted'])
            return
        self._cancel_poll()
        self._cancel_countdown()
        self.gen_btn.configure(state='disabled')
        self.status_lbl.configure(text=text('making', self.lang), fg=self.c['muted'])
        result = {}

        def work():
            try:
                result['data'] = create_intent(base, nick, amt, 'pc')
            except Exception as e:
                result['error'] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.win.after(80, self._wait_create, t, result, base)

    def _wait_create(self, thread, result, base):
        if self.closed:
            return
        if thread.is_alive():
            self.win.after(80, self._wait_create, thread, result, base)
            return
        self.gen_btn.configure(state='normal')
        data = result.get('data')
        if not data or not data.get('qr_payload'):
            self.status_lbl.configure(text=text('offline', self.lang), fg=self.c['muted'])
            return
        self.intent = data
        # A smaller QR does not scan under the emote.
        img = qr_photo(self.win, data['qr_payload'], max(276, self.px(276)))
        self.qr_label.image = img
        self.qr_label.configure(image=img)
        self._show_qr_emote()
        bank = data.get('bank') if isinstance(data.get('bank'), dict) else {}
        bank_parts = [p for p in (str(bank.get('name') or '').strip(), str(bank.get('account') or '').strip()) if p]
        if bank_parts:
            self.bank_lbl.configure(text=' · '.join(bank_parts))
            self.bank_lbl.pack(pady=(0, self.px(2)), after=self.qr_label)
        self.memo_btn.set_text(data['transfer_note'])
        self.memo_btn.set_copied(False)
        self.action_row.columnconfigure(0, weight=1, uniform='act')
        self.action_row.columnconfigure(1, weight=1, uniform='act')
        self.memo_btn.grid(row=0, column=0, sticky='nsew', padx=(0, self.px(8)))
        self.gen_btn.grid(row=0, column=1, sticky='ew')
        self._cancel_poll()
        self._cancel_countdown()
        self.wait_deadline = time.monotonic() + WAIT_SECS
        self.status_lbl.configure(text=_waiting_text(self.lang, WAIT_SECS), fg=self.c['muted'])
        self.poll_count = 0
        self.countdown_job = self.win.after(1000, self._tick_countdown)
        self.poll_job = self.win.after(POLL_MS, self._poll, base, data['code'])

    def _tick_countdown(self):
        self.countdown_job = None
        if self.closed or self.wait_deadline <= 0:
            return
        rem = max(0, math.ceil(self.wait_deadline - time.monotonic()))
        self.status_lbl.configure(text=_waiting_text(self.lang, rem), fg=self.c['muted'])
        if rem > 0:
            self.countdown_job = self.win.after(1000, self._tick_countdown)
        else:
            self._cancel_poll()

    def _cancel_countdown(self):
        if self.countdown_job is not None:
            try:
                self.win.after_cancel(self.countdown_job)
            except tk.TclError:
                pass
            self.countdown_job = None

    def _poll(self, base, code):
        self.poll_job = None
        if self.closed or self.poll_count >= POLL_MAX:
            return
        self.poll_count += 1
        result = {}

        def work():
            try:
                result['data'] = poll_intent(base, code)
            except Exception:
                pass

        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.win.after(100, self._wait_poll, t, result, base, code)

    def _wait_poll(self, thread, result, base, code):
        if self.closed:
            return
        if thread.is_alive():
            self.win.after(100, self._wait_poll, thread, result, base, code)
            return
        d = result.get('data')
        if d and d.get('status') == 'paid':
            self._cancel_countdown()
            self.status_lbl.configure(text=text('paid', self.lang, amt=_fmt_vnd(d.get('amount_vnd', 0))),
                                      fg=self.c.get('ok', self.c['accent']))
            return
        self.poll_job = self.win.after(POLL_MS, self._poll, base, code)

    def copy_memo(self):
        if self.intent:
            report.copy_text(self.win, self.intent['transfer_note'])
            self._copied = True
            self.memo_btn.set_copied(True)
            if self.copy_job is not None:
                try:
                    self.win.after_cancel(self.copy_job)
                except tk.TclError:
                    pass
            self.copy_job = self.win.after(1500, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.copy_job = None
        if not self.closed:
            self._copied = False
            self.memo_btn.set_copied(False)

    def _show_qr_emote(self):
        self._stop_emote()
        folder = os.path.join(os.path.dirname(support.QR_FILE), 'qr_emotes')
        choices = [i for i in range(1, QR_EMOTE_COUNT + 1) if i != self._last_emote] or list(range(1, QR_EMOTE_COUNT + 1))
        pick = random.choice(choices)
        path = os.path.join(folder, f'emote_{pick}.gif')
        if not os.path.isfile(path):
            return
        frames = []
        for idx in range(60):
            try:
                frames.append(tk.PhotoImage(master=self.win, file=path, format=f'gif -index {idx}'))
            except tk.TclError:
                break
        if not frames:
            return
        self._last_emote = pick
        self._emote_frames = frames
        self._emote_idx = 0
        self.emote_lbl.configure(image=frames[0])
        self.emote_box.place(relx=0.5, rely=0.5, anchor='center')
        if len(frames) > 1:
            self.emote_job = self.win.after(QR_EMOTE_MS, self._tick_emote)

    def _tick_emote(self):
        self.emote_job = None
        if self.closed or not self._emote_frames:
            return
        self._emote_idx = (self._emote_idx + 1) % len(self._emote_frames)
        self.emote_lbl.configure(image=self._emote_frames[self._emote_idx])
        self.emote_job = self.win.after(QR_EMOTE_MS, self._tick_emote)

    def _stop_emote(self):
        if self.emote_job is not None:
            try:
                self.win.after_cancel(self.emote_job)
            except tk.TclError:
                pass
            self.emote_job = None
        self.emote_box.place_forget()
        self._emote_frames = []
        self._emote_idx = 0

    def _cancel_poll(self):
        if self.poll_job is not None:
            try:
                self.win.after_cancel(self.poll_job)
            except tk.TclError:
                pass
            self.poll_job = None

    def close(self):
        if self.closed:
            return
        self.closed = True
        self._cancel_poll()
        self._cancel_countdown()
        self._stop_emote()
        if self.copy_job is not None:
            try:
                self.win.after_cancel(self.copy_job)
            except tk.TclError:
                pass
            self.copy_job = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass


def open_donate(widget, colors, lang):
    owner = widget.winfo_toplevel()
    old = getattr(owner, '_donate_win', None)
    if old is not None:
        try:
            if old.winfo_exists():
                old.deiconify()
                old.lift()
                old.focus_set()
                return old
        except tk.TclError:
            pass
    dw = DonateWindow(widget, colors, lang)
    owner._donate_win = dw.win
    return dw.win
