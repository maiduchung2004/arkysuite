"""Support Arkysuite dialog with dynamic VietQR and leaderboard link.

Standard library and tkinter only: the hub has no cv2 / numpy / PIL.
Only released builds (sys.frozen) or ARKYSUITE_FEEDBACK_URL call the server; source runs keep the static QR image.
"""
import json
import os
import re
import threading
import tkinter as tk
import urllib.error
import urllib.request

import report
import support

HTTP_TIMEOUT = 15
POLL_MS = 5000
POLL_MAX = 120
CODE_RE = re.compile(r'^[0-9A-HJKMNP-TV-Z]{6}$')

TEXTS = {
    'title': {'en': 'Support Arkysuite', 'vi': 'Ủng hộ Arkysuite'},
    'nickname': {'en': 'Nickname on leaderboard (optional)', 'vi': 'Biệt danh trên BXH (không bắt buộc)'},
    'amount': {'en': 'Amount (VND)', 'vi': 'Số tiền (VND)'},
    'custom': {'en': 'Custom', 'vi': 'Tuỳ chọn'},
    'custom_hint': {'en': 'Enter whole VND amount (1,000 – 500,000,000)', 'vi': 'Nhập số tiền nguyên từ 1.000 đến 500.000.000'},
    'make_qr': {'en': 'Generate QR', 'vi': 'Tạo mã QR'},
    'making': {'en': 'Generating QR…', 'vi': 'Đang tạo mã QR…'},
    'memo': {'en': 'Transfer memo: {note}', 'vi': 'Nội dung CK: {note}'},
    'copy_memo': {'en': 'Copy memo', 'vi': 'Chép nội dung'},
    'copied': {'en': 'Copied', 'vi': 'Đã chép'},
    'waiting': {'en': 'Waiting for transfer (auto-checks every 5s)…', 'vi': 'Đang chờ nhận chuyển khoản (tự kiểm tra 5s/lần)…'},
    'paid': {'en': 'Received {amt}! Thank you for supporting Arkysuite.', 'vi': 'Đã nhận {amt}! Cảm ơn bạn đã ủng hộ Arkysuite.'},
    'offline': {'en': 'Could not create a dynamic QR right now. You can scan the static QR above.',
                'vi': 'Chưa tạo được mã QR động lúc này. Bạn có thể quét mã QR tĩnh ở trên.'},
    'static_hint': {'en': 'Scan with a Vietnamese banking app or MoMo.\nEnter a nickname and press Generate QR to appear on the leaderboard automatically.',
                    'vi': 'Quét bằng app ngân hàng hoặc MoMo.\nNhập biệt danh và bấm Tạo mã QR để tự động lên bảng xếp hạng.'},
    'leaderboard': {'en': 'Leaderboard', 'vi': 'Bảng xếp hạng'},
    'close': {'en': 'Close', 'vi': 'Đóng'},
}


def text(key, lang, **kw):
    out = TEXTS[key].get(lang, TEXTS[key]['en'])
    return out.format(**kw) if kw else out


def _fmt_vnd(n):
    return f'{int(round(n)):,}'.replace(',', '.') + 'đ'


# --- Pure-Python ISO 18004 QR encoder (Byte mode, ECC Level M, Versions 1..10) ---
_QR_VERSIONS_M = (
    None,
    (16, 10, 1, 16, 0, 0, ()),
    (28, 16, 1, 28, 0, 0, (6, 18)),
    (44, 26, 1, 44, 0, 0, (6, 22)),
    (64, 18, 2, 32, 0, 0, (6, 26)),
    (86, 24, 2, 43, 0, 0, (6, 30)),
    (108, 16, 4, 27, 0, 0, (6, 34)),
    (124, 18, 4, 31, 0, 0, (6, 22, 38)),
    (154, 22, 2, 38, 2, 39, (6, 24, 42)),
    (182, 22, 3, 36, 2, 37, (6, 26, 46)),
    (216, 26, 4, 43, 1, 44, (6, 28, 50)),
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
    ver = next((v for v in range(1, len(_QR_VERSIONS_M)) if len(raw) + (3 if v >= 10 else 2) <= _QR_VERSIONS_M[v][0]), 0)
    if not ver:
        raise ValueError('QR payload too long')
    tot, ec, g1b, g1d, g2b, g2d, align = _QR_VERSIONS_M[ver]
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
        fmt = _bch(m & 7, 10, 0x537) ^ 0x5412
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


class DonateWindow:
    AMOUNTS = (20000, 50000, 100000, 200000, 0)

    def __init__(self, widget, colors, lang):
        from rounded import CONTROL_RADIUS, RoundBox, RoundButton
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
        self.poll_count = 0
        self.intent = None
        self.picked_amount = 50000

        self.qr_label = tk.Label(self.win, bg=colors['bg'], bd=0)
        self.qr_label.pack(pady=(0, self.px(8)))
        self._show_static_qr()

        self.status_lbl = tk.Label(self.win, text=text('static_hint', lang), bg=colors['bg'], fg=colors['muted'],
                                   font=(report.FONT, 9), justify='center', wraplength=self.px(320))
        self.status_lbl.pack(pady=(0, self.px(8)))

        self.memo_row = tk.Frame(self.win, bg=colors['bg'])
        self.memo_lbl = tk.Label(self.memo_row, text='', bg=colors['bg'], fg=colors['fg'], font=('Consolas', 10, 'bold'))
        self.memo_lbl.pack(side='left', padx=(0, self.px(8)))
        self.copy_btn = RoundButton(self.memo_row, text('copy_memo', lang), (report.FONT, 9), self.copy_memo,
                                    self.px, behind=colors['bg'], fill=colors['panel'], fore=colors['fg'],
                                    edge=colors['border'], hot=colors['hover'], ring=colors['accent'])
        self.copy_btn.pack(side='left')

        tk.Label(self.win, text=text('nickname', lang), bg=colors['bg'], fg=colors['fg'],
                 font=(report.FONT, 9), anchor='w').pack(fill='x', pady=(self.px(4), self.px(2)))
        nick_box = RoundBox(self.win, colors['bg'], colors['panel'], colors['border'], self.px, CONTROL_RADIUS)
        nick_box.pack(fill='x')
        self.nick_var = tk.StringVar(self.win, report.load_nickname())
        self.nick_var.trace_add('write', lambda *a: len(self.nick_var.get()) > report.MAX_NICKNAME
                                and self.nick_var.set(self.nick_var.get()[:report.MAX_NICKNAME]))
        self.nick_entry = tk.Entry(nick_box, textvariable=self.nick_var, font=(report.FONT, 10),
                                   bg=colors['panel'], fg=colors['fg'], relief='flat', bd=0,
                                   highlightthickness=0, insertbackground=colors['fg'])
        self.nick_entry.pack(fill='x', padx=self.px(8) + 1, pady=self.px(5) + 1)

        tk.Label(self.win, text=text('amount', lang), bg=colors['bg'], fg=colors['fg'],
                 font=(report.FONT, 9), anchor='w').pack(fill='x', pady=(self.px(8), self.px(2)))
        chips = tk.Frame(self.win, bg=colors['bg'])
        chips.pack(fill='x')
        self.chip_btns = {}
        for amt in self.AMOUNTS:
            lbl = _fmt_vnd(amt).replace('000đ', 'k') if amt else text('custom', lang)
            b = RoundButton(chips, lbl, (report.FONT, 9), lambda a=amt: self.pick_amount(a), self.px,
                            behind=colors['bg'], fill=colors['panel'], fore=colors['fg'],
                            edge=colors['border'], hot=colors['hover'], ring=colors['accent'])
            b.pack(side='left', padx=(0, self.px(4)))
            self.chip_btns[amt] = b

        self.custom_box = RoundBox(self.win, colors['bg'], colors['panel'], colors['border'], self.px, CONTROL_RADIUS)
        self.custom_var = tk.StringVar(self.win, '')
        self.custom_entry = tk.Entry(self.custom_box, textvariable=self.custom_var, font=(report.FONT, 10),
                                     bg=colors['panel'], fg=colors['fg'], relief='flat', bd=0,
                                     highlightthickness=0, insertbackground=colors['fg'])
        self.custom_entry.pack(fill='x', padx=self.px(8) + 1, pady=self.px(5) + 1)
        self._paint_chips()

        actions = tk.Frame(self.win, bg=colors['bg'])
        actions.pack(fill='x', pady=(self.px(12), 0))
        self.gen_btn = RoundButton(actions, text('make_qr', lang), (report.FONT, 10), self.generate, self.px,
                                   behind=colors['bg'], fill=colors['gold'], fore=colors['gold_fg'],
                                   hot=colors['gold_hover'], off=(colors['panel'], colors['border'], colors['muted']))
        self.gen_btn.pack(side='left')
        RoundButton(actions, text('leaderboard', lang), (report.FONT, 10),
                    lambda: support.open_leaderboard(self.win, self.lang), self.px,
                    behind=colors['bg'], fill=colors['panel'], fore=colors['fg'],
                    edge=colors['border'], hot=colors['hover'], ring=colors['accent']).pack(side='left', padx=(self.px(6), 0))
        RoundButton(actions, text('close', lang), (report.FONT, 10), self.close, self.px,
                    behind=colors['bg'], fill=colors['panel'], fore=colors['fg'],
                    edge=colors['border'], hot=colors['hover'], ring=colors['accent']).pack(side='right')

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

    def _show_static_qr(self):
        if os.path.isfile(support.QR_FILE):
            image = tk.PhotoImage(master=self.win, file=support.QR_FILE)
            while image.width() > 260:
                image = image.subsample(2)
            self.qr_label.image = image
            self.qr_label.configure(image=image)

    def _paint_chips(self):
        c = self.c
        for amt, btn in self.chip_btns.items():
            active = amt == self.picked_amount
            btn.recolor(
                behind=c['bg'],
                fill=c['accent'] if active else c['panel'],
                fore=c['accent_fg'] if active else c['fg'],
                edge=c['accent'] if active else c['border'],
                hot=c.get('accent_hover') if active else c['hover'],
                ring=c['accent'],
            )

    def pick_amount(self, amt):
        self.picked_amount = amt
        self._paint_chips()
        if amt == 0:
            self.custom_box.pack(fill='x', pady=(self.px(6), 0), after=list(self.chip_btns.values())[0].master)
            self.custom_entry.focus_set()
        else:
            self.custom_box.pack_forget()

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
        if nick:
            report.save_nickname(nick)
        amt = self._amount()
        if amt is None:
            self.status_lbl.configure(text=text('custom_hint', self.lang), fg=self.c['bad'])
            return
        base = report.feedback_url()
        if not base:
            self.status_lbl.configure(text=text('offline', self.lang), fg=self.c['muted'])
            return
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
        img = qr_photo(self.win, data['qr_payload'], self.px(240))
        self.qr_label.image = img
        self.qr_label.configure(image=img)
        self.memo_lbl.configure(text=text('memo', self.lang, note=data['transfer_note']))
        self.memo_row.pack(pady=(0, self.px(6)), after=self.status_lbl)
        self.status_lbl.configure(text=text('waiting', self.lang), fg=self.c['muted'])
        self._cancel_poll()
        self.poll_count = 0
        self.poll_job = self.win.after(POLL_MS, self._poll, base, data['code'])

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
            self.status_lbl.configure(text=text('paid', self.lang, amt=_fmt_vnd(d.get('amount_vnd', 0))),
                                      fg=self.c.get('ok', self.c['accent']))
            return
        self.poll_job = self.win.after(POLL_MS, self._poll, base, code)

    def copy_memo(self):
        if self.intent:
            report.copy_text(self.win, self.intent['transfer_note'])
            self.copy_btn.configure(text=text('copied', self.lang))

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
