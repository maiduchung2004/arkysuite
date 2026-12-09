"""Kế hoạch triệu hồi (Summon Planner) của Secret Shop: người chơi nhập số Covenant Bookmarks / Mystic Medals / Skystone /
vàng đang có và số bookmark / medal muốn có; tool ước tính cần bao nhiêu lần refresh, bao nhiêu Skystone và vàng, theo bảng
tỉ lệ Secret Shop Lv.13 mà game công bố (GAME_RATES).

Chỉ tính toán: không đọc lịch sử, không bao giờ đụng tới game / giả lập / adb. Không cần e7bot (nặng: cv2, win32). Cần thư
mục shared/ trong sys.path (numfmt, hub_link) - app.py đã thêm trước khi import planner.

Gắn vào app.py (bản tab của Secret Shop) - các dòng cần dán:

    # đầu file, cạnh các import khác
    import planner

    # __init__, ngay sau khối tạo tab Lịch sử (sau self.history.bind('<<TreeviewSelect>>', ...)):
    self.planner = planner.PlannerTab(self.tabs, self.skin.px, t, self.settings.get('planner', {}),
                                      ticked=lambda: {k: v.get() for k, v in self.target_vars.items()})
    self.tabs.add(self.planner)

    # mỗi khi một ô tích vật phẩm đổi (món nào được mua đổi -> cảnh báo và vàng cần đổi):
    self.planner.schedule()

    # change_language(), cạnh self.tabs.tab(1, text=t('tab_history')):
    self.tabs.tab(2, text=planner.pt('tab_planner'))
    self.planner.retranslate()

    # save_settings(), trong dict data:
    'planner': self.planner.values(),

    # clean_settings(), trong checks (tuỳ chọn; PlannerTab tự bỏ giá trị sai kiểu / quá lớn):
    'planner': lambda v: isinstance(v, dict),
"""
import math
import re
import tkinter as tk
from tkinter import ttk

import numpy as np

import i18n
import numfmt
from hub_link import TOOL_SIZE

# ---------------------------------------------------------------- Số liệu game
# Đã kiểm tra (07/12): mỗi lượt triệu hồi 5 Covenant Bookmarks / 50 Mystic Medals. Banner giới hạn: thông báo chính thức
# (bản 8.7, 19/11/2026) "If a player does not receive the featured Hero after 120 summons, then the following summon is
# 100% guaranteed" -> chắc chắn ra ở lượt thứ 121 (tính riêng từng banner). Banner Mystic: hướng dẫn tiền tệ của epic7db
# ghi "a 5★ pity of 201 summons" -> chắc chắn ra tướng 5★ ở lượt thứ 201 (cộng dồn qua các banner Mystic)
BOOKMARKS_PER_PULL = 5
MEDALS_PER_PULL = 50
LIMITED_GUARANTEE_PULLS = 121
MYSTIC_GUARANTEE_PULLS = 201

# Secret Shop: mỗi refresh 3 Skystone; mỗi món (số lượng, giá vàng) - khớp e7bot.REFRESH_COST / e7bot.ITEMS
REFRESH_SKYSTONE = 3
COVENANT_ITEM = (5, 184_000)    # 5 Covenant Bookmarks, 184,000 vàng
MYSTIC_ITEM = (50, 280_000)     # 50 Mystic Medals, 280,000 vàng
FRIENDSHIP_GOLD = 18_000        # Friendship Points, 18,000 vàng
ITEM_NAMES = {'covenant': 'Covenant Bookmarks', 'mystic': 'Mystic Medals'}     # = e7bot.ITEMS[...]['name'] (ô Vật phẩm)

# Bảng tỉ lệ Secret Shop Lv.13 trong game (08/12/2026): tỉ lệ của từng món trong bảng, cả bảng cộng lại 100% - Friendship
# Points 19.1772874%, Covenant Bookmarks 0.6602509%, Mystic Medals 0.1700646%, 150 tướng x 0.1997159%, phần còn lại là
# trang bị (0.5496043% mỗi món). Mỗi lần refresh shop bày SHOP_SLOTS món khác nhau, bốc lần lượt theo tỉ lệ đó (bốc không
# hoàn lại), nên xác suất một lần refresh có món đó lớn hơn tỉ lệ trong bảng. GAME_RATES = xác suất đó, tính chính xác bằng
# tích phân (thứ tự bốc không hoàn lại theo trọng số = thứ tự reo của các đồng hồ mũ độc lập), khớp mô phỏng 2 triệu lần
# refresh; tests/test_planner.py tính lại từ GAME_TABLE
SHOP_LEVEL = 13
SHOP_SLOTS = 6
GAME_TABLE = {'friendship': 19.1772874, 'covenant': 0.6602509, 'mystic': 0.1700646, 'hero': (0.1997159, 150),
              'equipment': 0.5496043}         # % trong bảng; 'equipment': mỗi món, chiếm hết phần còn lại tới 100%
GAME_RATES = {'covenant': 0.042808, 'mystic': 0.011174, 'friendship': 0.725463}

# Mô phỏng Monte Carlo: số lần thử, hạt giống (cùng đầu vào -> cùng kết quả), trần số lần refresh
TRIALS = 4000
SEED = 20261207
CAP = 200_000
DEBOUNCE_MS = 250               # gõ xong ngần ấy ms mới tính lại

# Ô nhập: số lớn hơn MAX_AMOUNT hoặc dài hơn MAX_CHARS ký tự là sai (không đổi chuỗi khổng lồ ra số, không tràn số khi tính).
# MAX_CHARS 14 = độ dài của MAX_AMOUNT có dấu phẩy ('10,000,000,000', số ghi trong chữ nhắc ô sai): gõ đúng như chữ nhắc
# thì ô vẫn nhận
MAX_AMOUNT = 10 ** 10
MAX_CHARS = 14

UNITS = (('B', 10 ** 9), ('M', 10 ** 6), ('K', 10 ** 3))

# Ô nhập: (khoá trong settings, cột 'have' / 'want', hàng)
FIELDS = (('covenant_owned', 0, 0), ('covenant_wanted', 1, 0), ('mystic_owned', 0, 1), ('mystic_wanted', 1, 1),
          ('skystone_owned', 0, 2), ('gold_owned', 0, 3))
ROW_NAMES = (ITEM_NAMES['covenant'], ITEM_NAMES['mystic'], 'Skystone', None)       # None: chữ dịch 'gold'
PER_PULL = {'covenant_wanted': BOOKMARKS_PER_PULL, 'mystic_wanted': MEDALS_PER_PULL}   # ô Muốn có -> số lượt

# Bề ngang (px ở 100%, nhân độ phóng màn hình khi dùng). Tab nằm trong cửa sổ cỡ TOOL_SIZE, bên phải cột cài đặt của
# app.py; notebook xin chỗ theo tab rộng nhất kể cả tab chưa mở, nên chữ kết quả phải xuống dòng theo bề ngang cố định
# ngay từ đầu thì tab Kế hoạch mới không bao giờ làm cửa sổ rộng ra
LEFT_COLUMN_W = 272     # cột cài đặt bên trái của app.py (đo trên ảnh chụp, cả hai ngôn ngữ)
TAB_W = TOOL_SIZE[0] - 2 * 14 - LEFT_COLUMN_W - (2 * 14 + 2) - 2 - 10  # trừ lề cửa sổ, vạch ngăn, viền notebook; dư 10
PAD = 8                 # lề quanh hai thẻ và khoảng giữa hai thẻ
CARD_PAD = (12, 8, 12, 10)
TEXT_W = (TAB_W - 3 * PAD) // 2 - CARD_PAD[0] - CARD_PAD[2]     # bề ngang chữ trong mỗi thẻ
# Chữ "= 121 lượt" cạnh ô Muốn có xuống dòng ở bề ngang PULLS_W ("= 1,000 pulls" vừa một dòng), cách ô PULLS_PAD. Cột
# của nó giữ sẵn chỗ cho chữ rộng nhất ngay từ đầu: chữ hiện ra / dài ra khi gõ không đẩy các ô nhập sang ngang
PULLS_W = 72
PULLS_PAD = 4

# ---------------------------------------------------------------- Chữ hiển thị (riêng của planner, không thêm vào i18n)
# Số và phần trăm theo kiểu của game ở cả hai ngôn ngữ (numfmt): 35,382 và 4.2%, không có dấu cách trước %.
# \u00a0 = dấu cách không ngắt dòng: Tk không xuống dòng ở đó, nên 'tỉ lệ' và 'K / M / B' không bị tách ra hai dòng
STRINGS = {
    'tab_planner': {'en': 'Summon Planner', 'vi': 'Kế hoạch triệu hồi'},
    'sec_inputs': {'en': 'What you have / What you want', 'vi': 'Bạn có / Bạn muốn'},
    'sec_plan': {'en': 'Plan', 'vi': 'Kế hoạch'},
    'col_have': {'en': 'Have', 'vi': 'Đang có'},
    'col_want': {'en': 'Want', 'vi': 'Muốn có'},
    'gold': {'en': 'Gold', 'vi': 'Vàng'},
    'want_pulls': {'en': '= {n} pulls', 'vi': '= {n} lượt'},
    'want_pull': {'en': '= {n} pull', 'vi': '= {n} lượt'},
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
    """Chữ của planner theo ngôn ngữ đang chọn trong i18n (không có thì tiếng Anh)."""
    entry = STRINGS[key]
    text = entry.get(i18n.get_language(), entry['en'])
    return text.format(**kw) if kw else text


# ---------------------------------------------------------------- Tính toán
def needed(owned, wanted):
    """Số còn thiếu (không âm)."""
    return max(0, wanted - owned)


def buys_needed(need, per_buy):
    """Số lần mua để có thêm ít nhất `need` (mỗi lần mua được `per_buy`)."""
    return -(-max(0, need) // per_buy)


def simulate(cov_buys, mys_buys, p_cov, p_mys, trials=TRIALS, seed=SEED):
    """Số lần refresh tới khi mua đủ cả hai món, `trials` lần thử (mảng numpy, có hạt giống nên luôn ra như nhau).

    Mỗi lần refresh, món Covenant xuất hiện với xác suất p_cov và món Mystic với xác suất p_mys, độc lập nhau. Số lần
    refresh tới khi gặp đủ k món Covenant = k + (số lần trượt trước lần gặp thứ k) ~ k + NegBin(k, p): bốc thẳng từ
    phân phối đó, kết quả y như giả lập từng lần refresh mà nhanh hơn nhiều (vài ms với bao nhiêu refresh cũng vậy).
    Hai món đến từ cùng những lần refresh -> số lần cần là max của hai số (không phải tổng, cũng không phải max kỳ vọng).
    Mỗi món một dãy số ngẫu nhiên riêng ([seed, 0] Covenant, [seed, 1] Mystic): thêm / đổi mục tiêu món này không đổi
    các lần thử của món kia, nên muốn thêm một món không bao giờ ra ít lần refresh hơn.
    None nếu cần một món có xác suất 0 (không bao giờ đủ)."""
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
    """Kế hoạch cho đầu vào `have` {'covenant', 'mystic', 'skystone', 'gold'}, `want` {'covenant', 'mystic'} và tỉ lệ
    `rates` {'covenant', 'mystic', 'friendship'} (GAME_RATES; thiếu 'friendship' thì dùng GAME_RATES['friendship']).
    friendship: app đang chọn mua Friendship Points -> bot mua cả món đó trong những lần refresh này, vàng cần có thêm số
    lần mua Friendship dự tính (tỉ lệ x số lần refresh trung vị) x FRIENDSHIP_GOLD.
    Trả về dict:
      status: 'empty' (chưa nhập mục tiêu) / 'done' (đã đủ) / 'ok' / 'beyond' (trung vị > cap) / 'impossible' (tỉ lệ 0)
      cov_buys, mys_buys, friendship, fr_buys (số lần mua Friendship dự tính; None nếu có chọn mà không tính được vì
      không có số lần refresh), gold (vàng cần), gold_short (vàng còn thiếu), refresh_median, refresh_p90 (None nếu > cap),
      skystone_median, skystone_p90, sky_chance (xác suất đủ Skystone, 0..1; None khi 'beyond' / 'impossible'),
      impossible (tên món tỉ lệ 0)."""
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
    # Mục tiêu quá lớn: kỳ vọng đã vượt xa trần thì khỏi mô phỏng (và tránh số khổng lồ cho numpy)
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
    # Đủ Skystone: ít hơn số lần refresh tối thiểu (mỗi lần refresh mua được nhiều nhất một món mỗi loại) là chắc chắn
    # thiếu (0); còn lại theo các lần thử, nhưng mô phỏng không bao giờ chắc chắn: không lần nào đủ / lần nào cũng đủ thì
    # vẫn ghi '<1%' / '>99%' (numfmt.percent), không ghi 0% / 100%
    sky = have.get('skystone', 0)
    if sky < max(cov_buys, mys_buys) * REFRESH_SKYSTONE:
        chance = 0.0
    else:
        hits = int(np.count_nonzero(runs * REFRESH_SKYSTONE <= sky))
        chance = min(max(hits, 1), trials - 1) / trials
    # Friendship: món hay gặp nhất (72.5% số lần refresh theo bảng của game), bot mua mỗi lần thấy khi món đó được chọn
    fr_rate = rates.get('friendship', GAME_RATES['friendship'])
    fr_buys = int(round(fr_rate * median)) if friendship else 0
    gold += fr_buys * FRIENDSHIP_GOLD
    out.update(refresh_median=median, skystone_median=median * REFRESH_SKYSTONE, sky_chance=chance,
               refresh_p90=p90 if p90 <= cap else None, skystone_p90=p90 * REFRESH_SKYSTONE if p90 <= cap else None,
               fr_buys=fr_buys, gold=gold, gold_short=max(0, gold - have.get('gold', 0)))
    return out


# ---------------------------------------------------------------- Định dạng số
def parse_amount(text, units=True):
    """'' -> 0; '1000' / '1,000' / '1.000' / '1 000' -> 1000; có đơn vị K / M / B (chỉ khi `units`, tức ô vàng):
    '25M' -> 25000000, '1.5M' / '1,5M' -> 1500000; còn lại -> None (không hợp lệ). Như parse_int của app.py.
    Dài hơn MAX_CHARS ký tự hoặc lớn hơn MAX_AMOUNT -> None (không đổi chuỗi khổng lồ ra số, không tràn số khi tính)."""
    s = text.strip()
    if not s:
        return 0
    if len(s) > MAX_CHARS:
        return None
    n = None
    if re.fullmatch(r'\d+|\d{1,3}([,. ]\d{3})+', s):
        n = int(re.sub(r'[,. ]', '', s))
    elif units:
        m = re.fullmatch(r'(\d+(?:[.,]\d{1,3})?)\s*([kmbKMB])', s)
        if m:
            n = int(round(float(m.group(1).replace(',', '.')) * dict(UNITS)[m.group(2).upper()]))
    return n if n is not None and n <= MAX_AMOUNT else None


def amount_text(n):
    """Số đã lưu -> chữ trong ô nhập ('' nếu 0): 35382 -> '35,382', MAX_AMOUNT -> '10,000,000,000'; phòng khi đổi
    MAX_AMOUNT / MAX_CHARS: chữ có dấu phẩy dài hơn MAX_CHARS thì bỏ dấu phẩy, để đọc lại vẫn hợp lệ."""
    if not n:
        return ''
    text = numfmt.number(n)
    return text if len(text) <= MAX_CHARS else str(n)


def fmt_gold(n):
    """Vàng gọn: 22,080,000 -> '22.08M', 184,000 -> '184K', nhỏ hơn 1,000 thì giữ nguyên."""
    for unit, size in UNITS:
        if n >= size:
            return f'{n / size:.2f}'.rstrip('0').rstrip('.') + unit
    return numfmt.number(n)


# ---------------------------------------------------------------- Giao diện
class PlannerTab(ttk.Frame):
    """Tab Kế hoạch triệu hồi: thẻ "Bạn có / Bạn muốn" (ô nhập + mục tiêu có sẵn) và thẻ "Kế hoạch" (kết quả), cùng
    style với app.py (Card.TFrame, Section.TLabel, Card.TLabel, CardMuted.TLabel, CardValue.TLabel, Card.TButton,
    Bad.TEntry: ô nhập sai).

    skin_px: hàm đổi điểm ảnh theo độ phóng màn hình (Skin.px); t: hàm chữ của app (tên mục Vật phẩm cần mua trong cảnh
    báo; chữ riêng của planner lấy bằng pt); settings: dict các số đã nhập lần trước (values() trả về dict để lưu lại);
    ticked: hàm trả về {'covenant', 'mystic', 'friendship': bool} - món nào đang được chọn mua trong app (None: coi như
    chọn cả ba). App gọi schedule() mỗi khi một ô tích thay đổi."""

    def __init__(self, parent, skin_px=None, t=None, settings=None, ticked=None):
        super().__init__(parent, padding=PAD)       # lề cả bốn phía: thẻ bo góc không dính viền khung notebook
        self.px = skin_px or (lambda n: n)
        self.t = t
        self.ticked = ticked or (lambda: {'covenant': True, 'mystic': True, 'friendship': True})
        saved = settings if isinstance(settings, dict) else {}
        keys = {key for key, _, _ in FIELDS}
        self._saved = {key: v for key, v in saved.items()       # bỏ giá trị sai kiểu / âm / quá lớn
                       if key in keys and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_AMOUNT}
        self._texts = []        # (widget, khoá, tham số, viết hoa): đổi chữ khi đổi ngôn ngữ
        self._job = None
        self._ticks = {}
        self.rates = dict(GAME_RATES)       # test đổi được (vd. Mystic thấp hơn để thử chữ "hơn 200,000 lần refresh")
        self.result = None
        self.vars, self.entries, self.pull_labels = {}, {}, {}

        self.columnconfigure(0, weight=1, uniform='card')
        self.columnconfigure(1, weight=1, uniform='card')
        self.rowconfigure(0, weight=1)
        # Khoảng PAD giữa hai thẻ chia đôi cho hai cột: cột uniform nên khoảng đặt cả bên thẻ trái sẽ bị tính hai lần (tab
        # rộng hơn TAB_W một PAD, cửa sổ chỉ còn dư 2 px ở 100%) và thẻ phải rộng hơn thẻ trái
        card, sec = self._card(0, 'sec_inputs')
        card.grid(padx=(0, PAD // 2))
        self._build_inputs(sec)
        card, sec = self._card(1, 'sec_plan')
        card.grid(padx=(PAD - PAD // 2, 0))
        self._build_plan(sec)
        self.recalculate()

    # ------------------------------------------------------------ dựng giao diện
    def _tr(self, widget, key, upper=False, **kw):
        self._texts.append((widget, key, kw, upper))
        text = pt(key, **kw)
        widget.config(text=text.upper() if upper else text)
        return widget

    def _card(self, column, key):
        """Thẻ bo góc như app.section(): tiêu đề chữ hoa nhỏ màu xám + khung nội dung. Trả về (thẻ, khung nội dung)."""
        frame = ttk.Frame(self, style='Card.TFrame', padding=CARD_PAD)
        frame.grid(row=0, column=column, sticky='nsew')
        head = ttk.Frame(frame, style='CardInner.TFrame')
        head.pack(fill='x')
        self._tr(ttk.Label(head, style='Section.TLabel'), key, upper=True).pack(side='left')
        content = ttk.Frame(frame, style='CardInner.TFrame')
        content.pack(fill='both', expand=True, pady=(4, 0))
        return frame, content

    def _build_inputs(self, sec):
        sec.columnconfigure(0, weight=1)
        # cột chữ số lượt (PULLS_W): không dòng nào rộng hơn bề ngang xuống dòng, cộng viền nhãn ttk (2 px mỗi bên) và
        # PULLS_PAD - giữ đủ chỗ đó từ đầu, ở mọi số và cả hai ngôn ngữ, thì các ô nhập không bao giờ dịch sang ngang
        sec.columnconfigure(3, minsize=self.px(PULLS_W) + 2 * 2 + PULLS_PAD)
        for col, key in ((1, 'col_have'), (2, 'col_want')):
            self._tr(ttk.Label(sec, style='CardMuted.TLabel'), key).grid(row=0, column=col, sticky='e',
                                                                         padx=(6, 0))
        for row, name in enumerate(ROW_NAMES):
            label = ttk.Label(sec, style='Card.TLabel')
            if name:
                label.config(text=name)
            else:
                self._tr(label, 'gold')
            label.grid(row=row + 1, column=0, sticky='w', pady=1)
        # chữ đơn vị K / M / B chỉ gõ được ở ô vàng; các ô khác chỉ chữ số + dấu ngăn cách (như ô giới hạn của app)
        digits = sec.register(lambda text: re.fullmatch(r'[\d,. ]*', text) is not None)
        amounts = sec.register(lambda text: re.fullmatch(r'[\d,. kKmMbB]*', text) is not None)
        for key, col, row in FIELDS:
            # biến thuộc cửa sổ Tk chứa ô (master=sec): không có master thì tkinter đặt biến vào cửa sổ Tk mặc định, có
            # thể là một cửa sổ Tk khác còn sống (vd. cửa sổ Tk thừa, không bị đóng, mà tk.Toplevel() không có master tự
            # tạo) -> gõ vào ô không tới self.vars, đặt self.vars không hiện trong ô
            var = tk.StringVar(sec, value=amount_text(self._saved.get(key, 0)))
            entry = ttk.Entry(sec, textvariable=var, width=9, justify='right', validate='key',
                              validatecommand=(amounts if key == 'gold_owned' else digits, '%P'))
            entry.grid(row=row + 1, column=col + 1, padx=(6, 0), pady=1)
            # sửa ô bị tô đỏ -> hết đỏ ngay; tính lại sau khi gõ xong
            var.trace_add('write', lambda *a, e=entry: (e.config(style='TEntry'), self.schedule()))
            self.vars[key], self.entries[key] = var, entry
            if key in PER_PULL:         # "= 121 lượt": số lượt của ô Muốn có (người chơi hay tính mục tiêu theo lượt)
                pulls = ttk.Label(sec, style='CardMuted.TLabel', wraplength=self.px(PULLS_W))
                pulls.grid(row=row + 1, column=col + 2, sticky='w', padx=(PULLS_PAD, 0))
                self.pull_labels[key] = pulls

        self._tr(ttk.Label(sec, style='CardMuted.TLabel'), 'presets').grid(row=5, column=0, columnspan=4, sticky='w',
                                                                           pady=(8, 2))
        presets = ttk.Frame(sec, style='CardInner.TFrame')
        presets.grid(row=6, column=0, columnspan=4, sticky='ew')
        presets.columnconfigure(0, weight=1, uniform='preset')
        presets.columnconfigure(1, weight=1, uniform='preset')
        self.preset_buttons = {}
        for key, field, amount, grid in (
                ('preset_limited', 'covenant_wanted', LIMITED_GUARANTEE_PULLS * BOOKMARKS_PER_PULL,
                 dict(row=0, column=0, columnspan=2)),
                ('preset_mystic', 'mystic_wanted', MYSTIC_GUARANTEE_PULLS * MEDALS_PER_PULL,
                 dict(row=1, column=0, columnspan=2)),
                ('preset_cov10', 'covenant_wanted', 10 * BOOKMARKS_PER_PULL, dict(row=2, column=0)),
                ('preset_mys10', 'mystic_wanted', 10 * MEDALS_PER_PULL, dict(row=2, column=1))):
            kw = {'preset_limited': {'pulls': LIMITED_GUARANTEE_PULLS},
                  'preset_mystic': {'pulls': MYSTIC_GUARANTEE_PULLS}}.get(key, {})
            btn = self._tr(ttk.Button(presets, style='Card.TButton',
                                      command=lambda f=field, n=amount: self.apply_preset(f, n)), key, **kw)
            btn.grid(sticky='ew', pady=(0, 4), padx=(0 if grid['column'] == 0 else 4, 0), **grid)
            self.preset_buttons[key] = btn

    def _build_plan(self, sec):
        # Mọi dòng xuống dòng theo bề ngang cố định ngay từ đầu (TEXT_W): chưa mở tab thì <Configure> chưa chạy, mà
        # notebook vẫn xin chỗ theo tab rộng nhất; _wrap chỉnh lại theo bề ngang thật khi tab hiện ra
        wrap = self.px(TEXT_W)
        self.big = ttk.Label(sec, style='CardValue.TLabel', text='', wraplength=wrap)
        self.big.pack(anchor='w')
        self.lines = {}
        self._pady = {}                 # khoảng cách gốc của từng dòng: render xếp lại đúng thứ tự, đúng khoảng cách
        for key, style, pady in (('p90', 'CardMuted.TLabel', (0, 6)), ('warn', 'Card.TLabel', (0, 6)),
                                 ('sky', 'Card.TLabel', 0), ('sky_enough', 'Card.TLabel', 0),
                                 ('gold', 'Card.TLabel', 0), ('rates', 'CardMuted.TLabel', (8, 0))):
            label = ttk.Label(sec, style=style, text='', justify='left', wraplength=wrap)
            label.pack(anchor='w', fill='x', pady=pady)
            self.lines[key] = label
            self._pady[key] = pady
        self.lines['warn'].pack_forget()        # chỉ hiện khi có món muốn mua mà chưa chọn (render)
        self.lines['warn'].bind('<<ThemeChanged>>', self._paint_warning)
        sec.bind('<Configure>', self._wrap)

    def _wrap(self, event):
        # chừa 12 px (không phải 4): chữ xuống dòng theo đúng bề rộng ô thì ô lại xin đúng bề rộng đó, cửa sổ hết chỗ dư (đường
        # chia cột mỏng đi 1 px đã đủ làm dòng "Tỉ lệ" thêm một chữ, cửa sổ chỉ còn dư 5 px)
        width = max(self.px(120), event.width - self.px(12))
        for label in (self.big, *self.lines.values()):
            label.config(wraplength=width)

    def _paint_warning(self, event=None):
        """Dòng cảnh báo màu 'warn' của bảng màu đang dùng (style warn.Pill.TLabel của app). Đổi nền Sáng / Tối thì ttk gửi
        <<ThemeChanged>> sau khi app tô lại style, nên lấy lại màu ở đây. Chưa có style đó (test) thì màu chữ thường."""
        try:
            self.lines['warn'].config(foreground=ttk.Style(self).lookup('warn.Pill.TLabel', 'foreground') or '')
        except tk.TclError:             # cửa sổ đã đóng
            pass

    # ------------------------------------------------------------ dữ liệu
    def values(self):
        """Các số hợp lệ đang nhập (để app lưu vào settings.json['planner'])."""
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
        """Gõ số / đổi ô tích trong app: tính lại sau DEBOUNCE_MS (gõ liên tục thì chỉ tính một lần)."""
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(DEBOUNCE_MS, self.recalculate)

    def ticks(self):
        """Món nào đang được chọn mua trong app ({'covenant', 'mystic', 'friendship': bool}); hỏi app lỗi thì coi như chọn."""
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
        for key, entry in self.entries.items():         # ô sai viền đỏ, như ô giới hạn của app (Bad.TEntry)
            entry.config(style='Bad.TEntry' if key in bad else 'TEntry')
        self.show_pulls(nums)
        self._ticks = self.ticks()
        self.result = None
        if not bad:
            self._saved.update(nums)
            have = {'covenant': nums['covenant_owned'], 'mystic': nums['mystic_owned'],
                    'skystone': nums['skystone_owned'], 'gold': nums['gold_owned']}
            want = {'covenant': nums['covenant_wanted'], 'mystic': nums['mystic_wanted']}
            try:
                self.result = plan(have, want, self.rates, friendship=self._ticks.get('friendship', True))
            except Exception:       # số lạ ngoài dự tính: báo "Kiểm tra lại các số" thay vì làm hỏng tab / app
                self.result = None
        self.render(bad=self.result is None)

    # ------------------------------------------------------------ hiển thị
    def show_pulls(self, nums):
        """Cạnh ô Muốn có: số lượt triệu hồi tương ứng ('= 121 lượt'); ô trống / sai thì không ghi gì."""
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
        elif r['status'] == 'beyond':           # không có số lần refresh: không ghi khả năng đủ Skystone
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
        # dòng trống ẩn hẳn (không để dòng '' chiếm chỗ làm dòng "Tỉ lệ: ..." trôi giữa khung): bỏ hết rồi xếp lại các dòng
        # có chữ theo thứ tự cố định
        for key, label in self.lines.items():
            label.config(text=lines[key])
            label.pack_forget()
        for key, label in self.lines.items():
            if lines[key]:
                label.pack(anchor='w', fill='x', pady=self._pady[key])
        if lines['warn']:
            self._paint_warning()

    def gold_text(self, r):
        """Dòng vàng: vàng cần cho số lần mua Covenant + Mystic (+ Friendship dự tính khi app có chọn Friendship) và đủ /
        thiếu. Có chọn Friendship mà không có số lần refresh (mục tiêu quá lớn) thì không phán đủ / thiếu."""
        kw = dict(gold=fmt_gold(r['gold']), cov=numfmt.number(r['cov_buys']), mys=numfmt.number(r['mys_buys']))
        if r['friendship'] and r['fr_buys'] is None:
            return pt('gold_no_fr', **kw)
        text = pt('gold_line_fr', fr=numfmt.number(r['fr_buys']), **kw) if r['friendship'] else pt('gold_line', **kw)
        return text + ' · ' + (pt('gold_short', n=fmt_gold(r['gold_short'])) if r['gold_short'] else pt('gold_ok'))

    def unticked_text(self, r):
        """Cảnh báo khi muốn có thêm Covenant / Mystic mà món đó chưa được chọn ở mục Vật phẩm cần mua (bot không mua)."""
        names = [ITEM_NAMES[item] for item, k in (('covenant', r['cov_buys']), ('mystic', r['mys_buys']))
                 if k and not self._ticks.get(item, True)]
        if not names:
            return ''
        return pt('unticked', box=(self.t or i18n.t)('box_items'), items=', '.join(names))

    def rates_text(self):
        """Dòng tỉ lệ dùng để tính và nguồn của nó: bảng tỉ lệ Secret Shop Lv.13 trong game."""
        return pt('rates', c=numfmt.rate(self.rates['covenant']), m=numfmt.rate(self.rates['mystic']), lv=SHOP_LEVEL)

    def retranslate(self):
        """Đổi ngôn ngữ: chữ cố định + kết quả (cả chữ số lượt, cảnh báo, dòng tỉ lệ: đều dựng lại trong recalculate)."""
        for widget, key, kw, upper in self._texts:
            text = pt(key, **kw)
            widget.config(text=text.upper() if upper else text)
        self.recalculate()
