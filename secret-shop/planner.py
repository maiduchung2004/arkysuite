"""Summon Planner. Calculation only: never reads history, never touches the game / emulator / adb.
Does not import shop (heavy: cv2, win32). shared/ must already be in sys.path."""
import math
import re
import tkinter as tk
from tkinter import ttk

import numpy as np

import i18n
import numfmt
from hub_link import TOOL_SIZE
from numfmt import UNITS
from ui_style import COL_GAP, LEFT_COL, MARGIN, TITLE_GAP, tight

BOOKMARKS_PER_PULL = 5
MEDALS_PER_PULL = 50
LIMITED_GUARANTEE_PULLS = 121
MYSTIC_GUARANTEE_PULLS = 201

REFRESH_SKYSTONE = 3
COVENANT_ITEM = (5, 184_000)
MYSTIC_ITEM = (50, 280_000)
FRIENDSHIP_GOLD = 18_000
ITEM_NAMES = {'covenant': 'Covenant Bookmarks', 'mystic': 'Mystic Medals'}

SHOP_LEVEL = 13
SHOP_SLOTS = 6
GAME_TABLE = {'friendship': 19.1772874, 'covenant': 0.6602509, 'mystic': 0.1700646, 'hero': (0.1997159, 150),
              'equipment': 0.5496043}
GAME_RATES = {'covenant': 0.042808, 'mystic': 0.011174, 'friendship': 0.725463}

TRIALS = 4000
SEED = 20261207
CAP = 200_000
DEBOUNCE_MS = 250

MAX_AMOUNT = 10 ** 10
MAX_CHARS = 14

FIELDS = (('covenant_owned', 0, 0), ('covenant_wanted', 1, 0), ('mystic_owned', 0, 1), ('mystic_wanted', 1, 1),
          ('skystone_owned', 0, 2), ('gold_owned', 0, 3))
ROW_NAMES = (ITEM_NAMES['covenant'], ITEM_NAMES['mystic'], 'Skystone', None)
PER_PULL = {'covenant_wanted': BOOKMARKS_PER_PULL, 'mystic_wanted': MEDALS_PER_PULL}

TAB_W = TOOL_SIZE[0] - MARGIN[0] - MARGIN[2] - LEFT_COL - COL_GAP - 2 - 10
PAD = 8
CARD_PAD = (8, 8, 8, 10)
TEXT_W = (TAB_W - PAD) // 2 - CARD_PAD[0] - CARD_PAD[2]
PULLS_W = 72
PULLS_PAD = 4

STRINGS = {
    'tab_planner': {'en': 'Summon Planner', 'vi': 'Kế hoạch triệu hồi'},
    'sec_inputs': {'en': 'What you have / What you want', 'vi': 'Bạn có / Bạn muốn'},
    'sec_plan': {'en': 'Plan', 'vi': 'Kế hoạch'},
    'col_have': {'en': 'Have', 'vi': 'Đang có'},
    'col_want': {'en': 'Want', 'vi': 'Muốn có'},
    'gold': {'en': 'Gold', 'vi': 'Vàng'},
    'want_pulls': {'en': '= {n} pulls', 'vi': '= {n} lượt'},
    'want_pull': {'en': '= {n} pull', 'vi': '= {n} lượt'},
    'btn_clear': {'en': 'Clear', 'vi': 'Xoá'},
    'presets': {'en': 'Goal presets', 'vi': 'Mục tiêu có sẵn'},
    'preset_limited': {'en': 'Limited guarantee ({pulls} pulls)', 'vi': 'Chắc chắn ra tướng giới hạn ({pulls} lượt)'},
    'preset_mystic': {'en': 'Mystic guarantee ({pulls} pulls)', 'vi': 'Chắc chắn ra tướng Mystic ({pulls} lượt)'},
    'preset_cov10': {'en': '10 Covenant pulls', 'vi': '10 lượt Covenant'},
    'preset_mys10': {'en': '10 Mystic pulls', 'vi': '10 lượt Mystic'},
    'res_about': {'en': 'About {n} refreshes', 'vi': 'Khoảng {n} lần refresh'},
    'res_beyond': {'en': 'More than {n} refreshes', 'vi': 'Hơn {n} lần refresh'},
    'res_done': {'en': 'Goal already reached', 'vi': 'Đã đủ mục tiêu'},
    'res_empty': {'en': 'Enter what you want', 'vi': 'Nhập số bạn muốn có'},
    'res_bad': {'en': 'Check the numbers', 'vi': 'Kiểm tra lại các số'},
    'bad_hint': {'en': 'Digits only, up to {max}; Gold also takes K\u00a0/\u00a0M\u00a0/\u00a0B, for example 25M.',
                 'vi': 'Chỉ nhập chữ số, tối đa {max}; ô vàng nhận thêm K\u00a0/\u00a0M\u00a0/\u00a0B, ví dụ 25M.'},
    'res_impossible': {'en': "Can't plan: {item} never shows up", 'vi': 'Không tính được: chưa từng thấy {item}'},
    'empty_hint': {'en': 'Fill in the Want column, or pick a goal preset.',
                   'vi': 'Điền cột Muốn có, hoặc chọn một mục tiêu có sẵn.'},
    'p90': {'en': '9 in 10 cases: {n} refreshes or fewer',
            'vi': '9 trên 10 trường hợp: không quá {n} lần refresh'},
    'p90_beyond': {'en': 'To be 90% sure: more than {n} refreshes', 'vi': 'Để chắc 9/10: hơn {n} lần refresh'},
    'sky': {'en': 'Skystone: about {n} (up to {p90} in 9 of 10 cases)',
            'vi': 'Skystone: khoảng {n} (tối đa {p90} trong 9/10 trường hợp)'},
    'sky_p90_beyond': {'en': 'Skystone: about {n} (more than {p90} to be 90% sure)',
                       'vi': 'Skystone: khoảng {n} (hơn {p90} để chắc 9/10)'},
    'sky_beyond': {'en': 'Skystone: more than {n}', 'vi': 'Skystone: hơn {n}'},
    'sky_enough': {'en': 'Enough Skystone in {pct} of cases', 'vi': 'Đủ Skystone trong {pct} trường hợp'},
    'gold_line': {'en': 'Gold: {gold} for {cov} Covenant + {mys} Mystic buys',
                  'vi': 'Vàng: {gold} để mua {cov} Covenant + {mys} Mystic'},
    'gold_line_fr': {'en': 'Gold: {gold} for {cov} Covenant + {mys} Mystic + about {fr} Friendship buys',
                     'vi': 'Vàng: {gold} để mua {cov} Covenant + {mys} Mystic + khoảng {fr} Friendship'},
    'gold_no_fr': {'en': 'Gold: {gold} for {cov} Covenant + {mys} Mystic buys, not counting Friendship',
                   'vi': 'Vàng: {gold} để mua {cov} Covenant + {mys} Mystic, chưa tính Friendship'},
    'gold_ok': {'en': 'enough gold', 'vi': 'đủ vàng'},
    'gold_short': {'en': 'short of {n} gold', 'vi': 'thiếu {n} vàng'},
    'unticked': {'en': 'Not selected under {box}: {items}. The tool buys only selected items.',
                 'vi': 'Chưa chọn ở mục {box}: {items}. Tool chỉ mua các món đã chọn.'},
    'rates': {'en': 'Rates: Covenant {c}, Mystic {m} per refresh, from the Secret Shop Lv.{lv} rate table in the game',
              'vi': 'Tỉ\u00a0lệ: Covenant {c}, Mystic {m} mỗi lần refresh, theo bảng tỉ\u00a0lệ Secret Shop Lv.{lv} '
                    'trong game'},
}


def pt(key, **kw):
    entry = STRINGS[key]
    text = entry.get(i18n.get_language(), entry['en'])
    return text.format(**kw) if kw else text


def needed(owned, wanted):
    return max(0, wanted - owned)


def buys_needed(need, per_buy):
    return -(-max(0, need) // per_buy)


def simulate(cov_buys, mys_buys, p_cov, p_mys, trials=TRIALS, seed=SEED):
    """Refreshes until k buys = k + NegBin(k, p); a run needs the max of the two items, not the sum.
    Each item has its own random stream ([seed, 0], [seed, 1]) so adding a goal never lowers the estimate.
    Returns None if a needed item has probability 0."""
    total = np.zeros(trials, dtype=np.int64)
    for stream, (k, p) in enumerate(((cov_buys, p_cov), (mys_buys, p_mys))):
        if k <= 0:
            continue
        if p <= 0:
            return None
        rng = np.random.default_rng([seed, stream])
        total = np.maximum(total, k + rng.negative_binomial(k, min(1.0, p), trials))
    return total


def plan(have, want, rates, trials=TRIALS, seed=SEED, cap=CAP, friendship=False):
    """Input keys: have covenant / mystic / skystone / gold; want covenant / mystic; rates also friendship.
    status: 'empty' (no goal) / 'done' / 'ok' / 'beyond' (median > cap) / 'impossible' (rate 0).
    None: every refresh_* / skystone_* / sky_chance (0..1) if beyond / impossible, *_p90 also if p90 > cap,
    fr_buys if friendship is on without a refresh count."""
    cov_buys = buys_needed(needed(have.get('covenant', 0), want.get('covenant', 0)), COVENANT_ITEM[0])
    mys_buys = buys_needed(needed(have.get('mystic', 0), want.get('mystic', 0)), MYSTIC_ITEM[0])
    gold = cov_buys * COVENANT_ITEM[1] + mys_buys * MYSTIC_ITEM[1]
    out = {'status': 'ok', 'cov_buys': cov_buys, 'mys_buys': mys_buys, 'friendship': friendship, 'fr_buys': 0,
           'gold': gold, 'gold_short': max(0, gold - have.get('gold', 0)), 'refresh_median': 0, 'refresh_p90': 0,
           'skystone_median': 0, 'skystone_p90': 0, 'sky_chance': 1.0, 'impossible': None}
    if not want.get('covenant') and not want.get('mystic'):
        out['status'] = 'empty'
        return out
    if not cov_buys and not mys_buys:
        out['status'] = 'done'
        return out
    unknown = dict(refresh_median=None, refresh_p90=None, skystone_median=None, skystone_p90=None, sky_chance=None,
                   fr_buys=None if friendship else 0)
    for item, k in (('covenant', cov_buys), ('mystic', mys_buys)):
        if k and rates[item] <= 0:
            out.update(status='impossible', impossible=item, **unknown)
            return out
    expected = max(k / rates[item] for item, k in (('covenant', cov_buys), ('mystic', mys_buys)) if k)
    if expected > 2 * cap:
        out.update(status='beyond', **unknown)
        return out
    runs = simulate(cov_buys, mys_buys, rates['covenant'], rates['mystic'], trials, seed)
    median = int(math.ceil(np.quantile(runs, 0.5)))
    p90 = int(math.ceil(np.quantile(runs, 0.9)))
    if median > cap:
        out.update(status='beyond', **unknown)
        return out
    sky = have.get('skystone', 0)
    if sky < max(cov_buys, mys_buys) * REFRESH_SKYSTONE:
        chance = 0.0
    else:
        hits = int(np.count_nonzero(runs * REFRESH_SKYSTONE <= sky))
        chance = min(max(hits, 1), trials - 1) / trials
    fr_rate = rates.get('friendship', GAME_RATES['friendship'])
    fr_buys = int(round(fr_rate * median)) if friendship else 0
    gold += fr_buys * FRIENDSHIP_GOLD
    out.update(refresh_median=median, skystone_median=median * REFRESH_SKYSTONE, sky_chance=chance,
               refresh_p90=p90 if p90 <= cap else None, skystone_p90=p90 * REFRESH_SKYSTONE if p90 <= cap else None,
               fr_buys=fr_buys, gold=gold, gold_short=max(0, gold - have.get('gold', 0)))
    return out


def parse_amount(text, units=True):
    """'' -> 0; thousands separators , . space; K / M / B only if `units` (gold field); invalid -> None.
    Over MAX_CHARS or MAX_AMOUNT -> None, so huge strings are never converted or overflow."""
    s = text.strip()
    if not s:
        return 0
    if len(s) > MAX_CHARS:
        return None
    n = numfmt.parse_number(s, units)
    return n if n is not None and n <= MAX_AMOUNT else None


def amount_text(n):
    """Saved number -> field text ('' for 0). Commas are dropped if they push it past MAX_CHARS, so it still parses."""
    if not n:
        return ''
    text = numfmt.number(n)
    return text if len(text) <= MAX_CHARS else str(n)


def fmt_gold(n):
    for unit, size in UNITS:
        if n >= size:
            return f'{n / size:.2f}'.rstrip('0').rstrip('.') + unit
    return numfmt.number(n)


class PlannerTab(ttk.Frame):
    """`skin_px` scales pixels, `t` is the app's text function, `settings`: last inputs (values() returns them).
    `ticked()` returns {'covenant', 'mystic', 'friendship': bool} (None: all ticked).
    The app calls schedule() whenever a tick box changes."""

    def __init__(self, parent, skin_px=None, t=None, settings=None, ticked=None, skin=None, assets=None):
        super().__init__(parent)
        self.px = skin_px or (lambda n: n)
        self.tight = lambda value: tight(value, self.px(1000) / 1000)
        self.t = t
        self.skin = skin
        self.assets = assets
        self._sky_tone = None
        self.ticked = ticked or (lambda: {'covenant': True, 'mystic': True, 'friendship': True})
        saved = settings if isinstance(settings, dict) else {}
        keys = {key for key, _, _ in FIELDS}
        self._saved = {key: v for key, v in saved.items()
                       if key in keys and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_AMOUNT}
        self._texts = []
        self._job = None
        self._ticks = {}
        self.rates = dict(GAME_RATES)
        self.result = None
        self.vars, self.entries, self.pull_labels = {}, {}, {}

        self.columnconfigure(0, weight=1, uniform='card')
        self.columnconfigure(1, weight=1, uniform='card')
        self.rowconfigure(0, weight=1)
        card, head, sec = self._card(0, 'sec_inputs')
        card.grid(padx=self.tight((0, PAD // 2)))
        self._build_inputs(head, sec)
        card, _, sec = self._card(1, 'sec_plan')
        card.grid(padx=self.tight((PAD - PAD // 2, 0)))
        self._build_plan(sec)
        self.recalculate()

    def _icon(self, name):
        if self.skin and self.assets:
            return self.skin.item_icon(self.assets, name, 16, gap=4, box=16)
        return ''

    def _tr(self, widget, key, **kw):
        self._texts.append((widget, key, kw))
        widget.config(text=pt(key, **kw))
        return widget

    def _card(self, column, key):
        frame = ttk.Frame(self, style='Card.TFrame', padding=self.tight(CARD_PAD))
        frame.grid(row=0, column=column, sticky='nsew')
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key).pack(side='left')
        content = ttk.Frame(frame, style='CardInner.TFrame')
        content.pack(fill='both', expand=True, pady=self.tight((TITLE_GAP, 0)))
        return frame, head, content

    def _build_inputs(self, head, sec):
        self.clear_btn = self._tr(ttk.Button(head, style='Ghost.Card.TButton' if self.skin else 'Card.TButton',
                                             command=self.clear_inputs), 'btn_clear')
        self.clear_btn.pack(side='right')
        sec.columnconfigure(0, weight=1)
        # Below 100% the font shrinks less than the boxes do, so this column gives up 2 px.
        pulls_w = self.px(PULLS_W) - (2 if self.px(1000) < 990 else 0)
        sec.columnconfigure(3, minsize=pulls_w + self.tight(2 * 2 + PULLS_PAD))
        for col, key in ((1, 'col_have'), (2, 'col_want')):
            self._tr(ttk.Label(sec, style='CardMuted.TLabel'), key).grid(row=0, column=col, sticky='e',
                                                                         padx=self.tight((4, 0)))
        for row, (name, icon_name) in enumerate(zip(ROW_NAMES, ('covenant', 'mystic', 'skystone', 'gold'))):
            icon = self._icon(icon_name)
            label = ttk.Label(sec, style='Card.TLabel', **({'image': icon, 'compound': 'left'} if icon else {}))
            if name:
                label.config(text=name)
            else:
                self._tr(label, 'gold')
            label.grid(row=row + 1, column=0, sticky='w', pady=self.px(3))
        digits = sec.register(lambda text: re.fullmatch(r'[\d,. ]*', text) is not None)
        amounts = sec.register(lambda text: re.fullmatch(r'[\d,. kKmMbB]*', text) is not None)
        for key, col, row in FIELDS:
            var = tk.StringVar(sec, value=amount_text(self._saved.get(key, 0)))
            entry = ttk.Entry(sec, textvariable=var, width=8 if col == 0 else 7, justify='right', validate='key',
                              validatecommand=(amounts if key == 'gold_owned' else digits, '%P'))
            entry.grid(row=row + 1, column=col + 1, padx=self.tight((4, 0)), pady=self.px(3))
            var.trace_add('write', lambda *a, e=entry: (e.config(style='TEntry'), self.schedule()))
            self.vars[key], self.entries[key] = var, entry
            if key in PER_PULL:
                pulls = ttk.Label(sec, style='CardMuted.TLabel', wraplength=pulls_w)
                pulls.grid(row=row + 1, column=col + 2, sticky='w', padx=self.tight((PULLS_PAD, 0)))
                self.pull_labels[key] = pulls

        ttk.Frame(sec, style='PaneLine.TFrame', height=1).grid(row=5, column=0, columnspan=4, sticky='ew',
                                                               pady=(self.px(10), self.px(8)))
        self._tr(ttk.Label(sec, style='CardMuted.TLabel'), 'presets').grid(row=6, column=0, columnspan=4, sticky='w',
                                                                           pady=(0, self.px(4)))
        presets = ttk.Frame(sec, style='CardInner.TFrame')
        presets.grid(row=7, column=0, columnspan=4, sticky='ew')
        presets.columnconfigure(0, weight=1, uniform='preset')
        presets.columnconfigure(1, weight=1, uniform='preset')
        self.preset_buttons = {}
        for key, field, amount, icon_name, grid in (
                ('preset_limited', 'covenant_wanted', LIMITED_GUARANTEE_PULLS * BOOKMARKS_PER_PULL, 'covenant',
                 dict(row=0, column=0, columnspan=2)),
                ('preset_mystic', 'mystic_wanted', MYSTIC_GUARANTEE_PULLS * MEDALS_PER_PULL, 'mystic',
                 dict(row=1, column=0, columnspan=2)),
                ('preset_cov10', 'covenant_wanted', 10 * BOOKMARKS_PER_PULL, 'covenant', dict(row=2, column=0)),
                ('preset_mys10', 'mystic_wanted', 10 * MEDALS_PER_PULL, 'mystic', dict(row=2, column=1))):
            kw = {'preset_limited': {'pulls': LIMITED_GUARANTEE_PULLS},
                  'preset_mystic': {'pulls': MYSTIC_GUARANTEE_PULLS}}.get(key, {})
            icon = self._icon(icon_name)
            btn = self._tr(ttk.Button(presets, style='Card.TButton',
                                      **({'image': icon, 'compound': 'left'} if icon else {}),
                                      command=lambda f=field, n=amount: self.apply_preset(f, n)), key, **kw)
            btn.grid(sticky='ew', pady=(0, self.px(5)), padx=(0 if grid['column'] == 0 else self.px(5), 0), **grid)
            self.preset_buttons[key] = btn

    def _build_plan(self, sec):
        wrap = self.px(TEXT_W)
        wrap_inner = self.px(TEXT_W - 24) if self.skin else wrap
        wrap_icon = self.px(TEXT_W - 44) if self.skin else wrap
        use_tiles = self.skin is not None
        self.lines, self._pady = {}, {}
        if use_tiles:
            hero_pane = self.skin.pane(sec, 'Card.Pane.TFrame')
            hero_pane.pack(fill='x')
            hero_body = ttk.Frame(hero_pane, style='Log.TFrame', padding=(self.px(10), self.px(8)))
            hero_body.pack(fill='both', expand=True)
            self.big = ttk.Label(hero_body, style='TileValue.TLabel', text='', wraplength=wrap_inner)
            self.big.pack(anchor='w')
            self.lines['p90'] = ttk.Label(hero_body, style='Log.Muted.TLabel', text='', justify='left', wraplength=wrap_inner)
            self._pady['p90'] = (self.px(3), 0)
            self.lines['p90'].pack(anchor='w', fill='x', pady=self._pady['p90'])
        else:
            self.big = ttk.Label(sec, style='CardValue.TLabel', text='', wraplength=wrap)
            self.big.pack(anchor='w')
            self.lines['p90'] = ttk.Label(sec, style='CardMuted.TLabel', text='', justify='left', wraplength=wrap)
            self._pady['p90'] = (0, self.px(6))
            self.lines['p90'].pack(anchor='w', fill='x', pady=self._pady['p90'])
        self.lines['warn'] = ttk.Label(sec, style='Card.TLabel', text='', justify='left', wraplength=wrap)
        self._pady['warn'] = (self.px(8), 0) if use_tiles else (0, self.px(6))
        self.lines['warn'].bind('<<ThemeChanged>>', self._paint_warning)

        if use_tiles:
            self.res_pane = self.skin.pane(sec, 'Card.Pane.TFrame')
            res_body = ttk.Frame(self.res_pane, style='Log.TFrame', padding=(self.px(10), self.px(8)))
            res_body.pack(fill='both', expand=True)
            sky_icon, gold_icon = self._icon('skystone'), self._icon('gold')
            self.lines['sky'] = ttk.Label(res_body, style='Tile.TLabel', text='', justify='left', wraplength=wrap_icon,
                                          **({'image': sky_icon, 'compound': 'left'} if sky_icon else {}))
            self.lines['sky_enough'] = ttk.Label(res_body, style='Tile.TLabel', text='', justify='left', wraplength=wrap_inner)
            self.sky_bar = ttk.Progressbar(res_body, style='Run.Horizontal.TProgressbar', maximum=100)
            self.res_sep = ttk.Frame(res_body, style='PaneLine.TFrame', height=1)
            self.lines['gold'] = ttk.Label(res_body, style='Tile.TLabel', text='', justify='left', wraplength=wrap_icon,
                                           **({'image': gold_icon, 'compound': 'left'} if gold_icon else {}))
        else:
            self.res_pane = self.sky_bar = self.res_sep = None
            for key in ('sky', 'sky_enough', 'gold'):
                self.lines[key] = ttk.Label(sec, style='Card.TLabel', text='', justify='left', wraplength=wrap)
        for key in ('sky', 'sky_enough', 'gold'):
            self._pady[key] = 0

        footer = ttk.Frame(sec, style='CardInner.TFrame')
        footer.pack(side='bottom', fill='x', pady=(self.px(8), 0))
        ttk.Frame(footer, style='PaneLine.TFrame', height=1).pack(fill='x', pady=(0, self.px(6)))
        self.lines['rates'] = ttk.Label(footer, style='CardMuted.TLabel', text='', justify='left', wraplength=wrap)
        self._pady['rates'] = 0
        self.lines['rates'].pack(anchor='w', fill='x')
        sec.bind('<Configure>', self._wrap)

    def _wrap(self, event):
        outer = max(self.px(120), event.width - self.px(12))
        inner = max(self.px(120), event.width - self.px(36)) if self.skin else outer
        icon_w = max(self.px(120), event.width - self.px(56)) if self.skin else outer
        self.big.config(wraplength=inner)
        for key, label in self.lines.items():
            label.config(wraplength=outer if key in ('warn', 'rates') else icon_w if key in ('sky', 'gold') else inner)

    def _paint_warning(self, event=None):
        """A theme switch sends <<ThemeChanged>> after the app restyles, so the colour is read again here."""
        try:
            style = ttk.Style(self)
            self.lines['warn'].config(foreground=style.lookup('warn.Pill.TLabel', 'foreground') or '')
            if self._sky_tone:
                self.lines['sky_enough'].config(foreground=style.lookup(f'{self._sky_tone}.Pill.TLabel', 'foreground') or '')
            else:
                self.lines['sky_enough'].config(foreground='')
        except tk.TclError:
            pass

    def clear_inputs(self):
        for var in self.vars.values():
            var.set('')
        self.recalculate()

    def values(self):
        out = dict(self._saved)
        for key, var in self.vars.items():
            n = parse_amount(var.get(), units=key == 'gold_owned')
            if n is not None:
                out[key] = n
        return out

    def apply_preset(self, field, amount):
        self.vars[field].set(amount_text(amount))
        self.recalculate()

    def schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(DEBOUNCE_MS, self.recalculate)

    def ticks(self):
        try:
            return {item: bool(on) for item, on in dict(self.ticked()).items()}
        except Exception:
            return {}

    def recalculate(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        nums, bad = {}, []
        for key, var in self.vars.items():
            nums[key] = parse_amount(var.get(), units=key == 'gold_owned')
            if nums[key] is None:
                bad.append(key)
        for key, entry in self.entries.items():
            entry.config(style='Bad.TEntry' if key in bad else 'TEntry')
        self.show_pulls(nums)
        empty = all(not v.get().strip() for v in self.vars.values())
        self.clear_btn.state(['disabled' if empty else '!disabled'])
        self._ticks = self.ticks()
        self.result = None
        if not bad:
            self._saved.update(nums)
            have = {'covenant': nums['covenant_owned'], 'mystic': nums['mystic_owned'],
                    'skystone': nums['skystone_owned'], 'gold': nums['gold_owned']}
            want = {'covenant': nums['covenant_wanted'], 'mystic': nums['mystic_wanted']}
            try:
                self.result = plan(have, want, self.rates, friendship=self._ticks.get('friendship', True))
            except Exception:
                self.result = None
        self.render(bad=self.result is None)

    def show_pulls(self, nums):
        for key, label in self.pull_labels.items():
            n = nums.get(key)
            if not n:
                label.config(text='')
                continue
            pulls = n // PER_PULL[key]
            label.config(text=pt('want_pull' if pulls == 1 else 'want_pulls', n=numfmt.number(pulls)))

    def render(self, bad=False):
        lines = dict.fromkeys(self.lines, '')
        lines['rates'] = self.rates_text()
        r = self.result
        if bad:
            big = pt('res_bad')
            lines['p90'] = pt('bad_hint', max=numfmt.number(MAX_AMOUNT))
        elif r['status'] == 'empty':
            big = pt('res_empty')
            lines['p90'] = pt('empty_hint')
        elif r['status'] == 'done':
            big = pt('res_done')
        elif r['status'] == 'impossible':
            big = pt('res_impossible', item=ITEM_NAMES[r['impossible']])
        elif r['status'] == 'beyond':
            big = pt('res_beyond', n=numfmt.number(CAP))
            lines['sky'] = pt('sky_beyond', n=numfmt.number(CAP * REFRESH_SKYSTONE))
        else:
            big = pt('res_about', n=numfmt.number(r['refresh_median']))
            if r['refresh_p90'] is None:
                lines['p90'] = pt('p90_beyond', n=numfmt.number(CAP))
                lines['sky'] = pt('sky_p90_beyond', n=numfmt.number(r['skystone_median']),
                                  p90=numfmt.number(CAP * REFRESH_SKYSTONE))
            else:
                lines['p90'] = pt('p90', n=numfmt.number(r['refresh_p90']))
                lines['sky'] = pt('sky', n=numfmt.number(r['skystone_median']), p90=numfmt.number(r['skystone_p90']))
            lines['sky_enough'] = pt('sky_enough', pct=numfmt.percent(r['sky_chance']))
        if not bad and r['status'] in ('ok', 'beyond', 'impossible'):
            lines['gold'] = self.gold_text(r)
            lines['warn'] = self.unticked_text(r)
        self.big.config(text=big)
        self._sky_tone = None
        if not bad and r['status'] == 'ok' and r['sky_chance'] is not None:
            sc = r['sky_chance']
            self._sky_tone = 'ok' if sc >= 0.8 else 'warn' if sc >= 0.4 else 'bad'
        for key, label in self.lines.items():
            label.config(text=lines[key])
            if key != 'rates':
                label.pack_forget()
        if lines['p90']:
            self.lines['p90'].pack(anchor='w', fill='x', pady=self._pady['p90'])
        if lines['warn']:
            self.lines['warn'].pack(anchor='w', fill='x', pady=self._pady['warn'])
        if self.res_pane is not None:
            self.res_pane.pack_forget()
            self.sky_bar.pack_forget()
            self.res_sep.pack_forget()
            if lines['sky'] or lines['gold']:
                self.res_pane.pack(fill='x', pady=(self.px(8), 0))
                if lines['sky']:
                    self.lines['sky'].pack(anchor='w', fill='x')
                if lines['sky_enough']:
                    self.lines['sky_enough'].pack(anchor='w', fill='x', pady=(self.px(3), 0))
                    if not bad and r['status'] == 'ok' and r['sky_chance'] is not None:
                        self.sky_bar.configure(value=round(r['sky_chance'] * 100))
                        self.sky_bar.pack(fill='x', pady=(self.px(4), 0))
                if lines['sky'] and lines['gold']:
                    self.res_sep.pack(fill='x', pady=(self.px(8), self.px(8)))
                if lines['gold']:
                    self.lines['gold'].pack(anchor='w', fill='x')
        else:
            for key in ('sky', 'sky_enough', 'gold'):
                if lines[key]:
                    self.lines[key].pack(anchor='w', fill='x', pady=self._pady[key])
        self._paint_warning()

    def gold_text(self, r):
        kw = dict(gold=fmt_gold(r['gold']), cov=numfmt.number(r['cov_buys']), mys=numfmt.number(r['mys_buys']))
        if r['friendship'] and r['fr_buys'] is None:
            return pt('gold_no_fr', **kw)
        text = pt('gold_line_fr', fr=numfmt.number(r['fr_buys']), **kw) if r['friendship'] else pt('gold_line', **kw)
        return text + ' · ' + (pt('gold_short', n=fmt_gold(r['gold_short'])) if r['gold_short'] else pt('gold_ok'))

    def unticked_text(self, r):
        names = [ITEM_NAMES[item] for item, k in (('covenant', r['cov_buys']), ('mystic', r['mys_buys']))
                 if k and not self._ticks.get(item, True)]
        if not names:
            return ''
        return pt('unticked', box=(self.t or i18n.t)('box_items'), items=', '.join(names))

    def rates_text(self):
        return pt('rates', c=numfmt.rate(self.rates['covenant']), m=numfmt.rate(self.rates['mystic']), lv=SHOP_LEVEL)

    def retranslate(self):
        for widget, key, kw in self._texts:
            widget.config(text=pt(key, **kw))
        self.recalculate()
