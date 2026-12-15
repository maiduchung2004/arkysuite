"""Chấm điểm trang bị Epic Seven như Equipment Score trong game, đoán số lần roll của từng chỉ số phụ, cộng thêm khi reforge
và giả lập các lần cường hoá còn lại. Không dùng Tk: chỉ có hàm thuần, test được riêng.

Equipment Score: game không công bố cách tính. Công thức ở đây dò từ 208 món đồ cấp 85, 88, 90 trong ảnh chụp túi đồ (08/12,
tests/fixtures/game_scores.json): phần nguyên của tổng (giá trị × hệ số) của các chỉ số phụ và của chỉ số chính, chỉ số chính
lấy giá trị thật (game hiện số đã làm tròn). Bộ hệ số SUB_WEIGHTS / MAIN_WEIGHTS ra đúng điểm của cả 208 món.
Các con số khác (giá trị của một lần roll và khả năng của từng giá trị, bảng reforge, lúc chỉ số phụ mới xuất hiện, chỉ số chính
ở +15) lấy từ mã nguồn của Fribbels Epic 7 Optimizer (github.com/fribbels/Fribbels-Epic-7-Optimizer, app/js/lib/itemSimulator.js
và reforge.js). Kho đó không ghi giấy phép cho phần mã này: chỉ lấy số liệu của game, mã ở đây tự viết.
Chỉ số phụ: danh sách (khoá chỉ số, giá trị) như [('spd', 18), ('cc', 4)]; khoá chỉ số là một phần tử của STATS.
"""
import functools
import itertools
import math

import numpy as np

STATS = ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res', 'spd', 'cc', 'cd', 'atk', 'def', 'hp')
NAMES = {'atk_pct': 'Attack %', 'def_pct': 'Defense %', 'hp_pct': 'Health %', 'eff': 'Effectiveness',
         'res': 'Effect Resistance', 'spd': 'Speed', 'cc': 'Critical Hit Chance', 'cd': 'Critical Hit Damage',
         'atk': 'Attack', 'def': 'Defense', 'hp': 'Health'}           # tên như trong game (người chơi dùng tên tiếng Anh)
PERCENT = ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res', 'cc', 'cd')      # giá trị hiện kèm dấu %
FLAT = ('atk', 'def', 'hp')
# Equipment Score trong game, hệ số của chỉ số phụ: chỉ số % ×1, Speed ×2, Crit Chance ×1.6, Crit Damage ×8/7 (như gear
# score của Fribbels); chỉ số cố định khác Fribbels: Attack 0.095, Defense 2/15, Health 0.02
SUB_WEIGHTS = {'atk_pct': 1, 'def_pct': 1, 'hp_pct': 1, 'eff': 1, 'res': 1, 'spd': 2, 'cc': 1.6, 'cd': 8 / 7,
               'atk': 0.095, 'def': 2 / 15, 'hp': 0.02}
# hệ số của chỉ số chính: 26 / giá trị ở +15 của đồ cấp 90 với chỉ số %, Crit Chance, Crit Damage và Defense. Attack, Health và
# Speed không theo quy tắc đó: lấy giữa khoảng mà 208 món cho phép (Attack 0.04968..0.05, Health 0.009242..0.009312, Speed
# 0.5854..0.5873, hẹp lại nhờ 15 đôi giày Speed +15 cấp 85, 88, 90 thêm vào ngày 08/12).
MAIN_WEIGHTS = {'atk_pct': 0.4, 'def_pct': 0.4, 'hp_pct': 0.4, 'eff': 0.4, 'res': 0.4, 'cc': 26 / 60, 'cd': 26 / 70,
                'def': 26 / 310, 'atk': 0.0498, 'hp': 0.00928, 'spd': 0.586}
# gear score của Fribbels Optimizer, chỉ tính chỉ số phụ: một dòng nhỏ để so với Fribbels. Chỉ số cố định quy đổi theo giá trị
# trung bình của tướng (Attack 3.46/39, Defense 4.99/31, Health 3.09/174)
FRIBBELS = {'atk_pct': 1, 'def_pct': 1, 'hp_pct': 1, 'eff': 1, 'res': 1, 'spd': 2, 'cc': 1.6, 'cd': 8 / 7,
            'atk': 3.46 / 39, 'def': 4.99 / 31, 'hp': 3.09 / 174}

RARITIES = ('Epic', 'Heroic', 'Rare', 'Good', 'Normal')
START_SUBS = {'Normal': 0, 'Good': 1, 'Rare': 2, 'Heroic': 3, 'Epic': 4}       # số chỉ số phụ lúc +0
TABLE_OF = {'Epic': 'Epic', 'Heroic': 'Heroic', 'Rare': 'Rare', 'Good': 'Rare', 'Normal': 'Rare'}   # bảng roll theo độ hiếm
LEVELS = (85, 88, 90)
REFORGE_LEVEL, REFORGED_LEVEL = 85, 90      # chỉ đồ cấp 85 ở +15 reforge được (thành cấp 90)
MAX_ENHANCE, ROLL_EVERY = 15, 3             # mỗi +3 là một lần roll: +3, +6, +9, +12, +15
# Ô Cường hoá chỉ có các mốc chỉ số phụ đổi. Chỉ số chính thì tăng ở mọi +1 (MAIN_GROWTH): món đồ ở giữa hai mốc (vd. +4, +10:
# 2 trong 208 món của fixture) nhập ở mốc ngay dưới thì số roll, phần giả lập và lời khuyên vẫn đúng, còn chỉ số chính và điểm
# hiện tại là của mốc đó, thấp hơn số game hiện tối đa 4 điểm (cấp 88 Speed: +14 so với +12 kém 3.43)
ENHANCE_STEPS = tuple(range(0, MAX_ENHANCE + 1, ROLL_EVERY))
MAX_SUBS, MAX_ROLLS = 4, 6                  # một chỉ số phụ có nhiều nhất 6 lần roll (xuất hiện + 5 lần nâng)
# Chỉ số chính ở +15 theo cấp trang bị, như nhau ở mọi độ hiếm (ảnh chụp đồ Heroic, Rare); cấp 90 = đồ cấp 85 +15 đã reforge
# (Fribbels reforge.js). Ở +n: giá trị ở +0 (= giá trị ở +15 / 5) nhân MAIN_GROWTH[n]; game hiện số đã làm tròn (main_shown).
MAIN_AT_15 = {85: {'pct': 60, 'cc': 55, 'cd': 65, 'spd': 40, 'atk': 500, 'hp': 2700, 'def': 300},
              88: {'pct': 65, 'cc': 60, 'cd': 70, 'spd': 45, 'atk': 515, 'hp': 2765, 'def': 310},
              90: {'pct': 65, 'cc': 60, 'cd': 70, 'spd': 45, 'atk': 525, 'hp': 2835, 'def': 310}}
MAIN_GROWTH = (1, 1.2, 1.4, 1.6, 1.8, 2, 2.2, 2.4, 2.6, 2.8, 3, 3.3, 3.6, 3.9, 4.25, 5)      # +0 .. +15

# Giá trị của MỘT lần roll theo cấp trang bị, độ hiếm và nhóm chỉ số (kind): {giá trị: khả năng}, hoặc (nhỏ nhất, lớn nhất)
# với chỉ số cố định (mọi giá trị trong khoảng như nhau). Số lấy nguyên từ Fribbels itemSimulator.js: percentProbabilitiesByTier
# và flatRollsByTier (khoảng cố định = floor(khoảng gốc × hệ số × độ hiếm) của reforge.js). Fribbels không có bảng cho Good
# và Normal: dùng bảng Rare như Fribbels (TABLE_OF). Chỉ có nguồn này, chưa đối chiếu được với nguồn thứ hai.
ROLLS = {
    85: {
        'Epic': {'pct': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'cc': {3: .33333, 4: .33333, 5: .33333},
                 'cd': {4: .25, 5: .25, 6: .25, 7: .25}, 'spd': {2: .33223, 3: .33223, 4: .33223, 5: .00332},
                 'atk': (33, 46), 'def': (28, 35), 'hp': (157, 202)},
        'Heroic': {'pct': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'cc': {3: .33333, 4: .33333, 5: .33333},
                   'cd': {4: .25, 5: .25, 6: .25, 7: .25}, 'spd': {1: .03833, 2: .34843, 3: .34843, 4: .26481},
                   'atk': (31, 44), 'def': (26, 33), 'hp': (149, 192)},
        'Rare': {'pct': {4: .2, 5: .4, 6: .2, 7: .2}, 'cc': {3: .33333, 4: .33333, 5: .33333},
                 'cd': {4: .25, 5: .5, 6: .25}, 'spd': {1: .07721, 2: .36765, 3: .36765, 4: .1875},
                 'atk': (29, 42), 'def': (25, 31), 'hp': (141, 182)},
    },
    88: {
        'Epic': {'pct': {5: .2, 6: .2, 7: .2, 8: .2, 9: .2}, 'cc': {3: .25, 4: .25, 5: .25, 6: .25},
                 'cd': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'spd': {3: .49751, 4: .49751, 5: .00498},
                 'atk': (37, 53), 'def': (32, 40), 'hp': (178, 229)},
        'Heroic': {'pct': {5: .2, 6: .2, 7: .2, 8: .2, 9: .2}, 'cc': {3: .25, 4: .25, 5: .25, 6: .25},
                   'cd': {4: .2, 5: .2, 6: .2, 7: .2, 8: .2}, 'spd': {2: .08333, 3: .52083, 4: .39583},
                   'atk': (36, 50), 'def': (30, 38), 'hp': (169, 218)},
        'Rare': {'pct': {5: .4, 6: .2, 7: .2, 8: .2}, 'cc': {3: .25, 4: .25, 5: .5},
                 'cd': {4: .2, 5: .4, 6: .2, 7: .2}, 'spd': {3: .17033, 4: .54945, 5: .28022},
                 'atk': (34, 48), 'def': (28, 36), 'hp': (160, 206)},
    },
}
# Reforge cộng thêm theo số lần roll (1..6) của chỉ số phụ; chỉ số cố định cộng theo mỗi lần roll
REFORGE = {'pct': (1, 3, 4, 5, 7, 8), 'cd': (1, 2, 3, 4, 6, 7), 'cc': (1, 2, 3, 4, 5, 6), 'spd': (0, 1, 2, 3, 4, 4)}
REFORGE_PER_ROLL = {'atk': 11, 'def': 9, 'hp': 56}

KEEP, MAYBE, STOP = 'keep', 'maybe', 'stop'
# khả năng đạt điểm mục tiêu, tính bằng số % nguyên đang hiện trên cửa sổ: từ 50% nên cường hoá tiếp, từ 20% tuỳ người chơi
KEEP_AT, MAYBE_AT = 50, 20


def kind(stat):
    """Nhóm của chỉ số trong ROLLS / REFORGE: 5 chỉ số % chung một nhóm 'pct', còn lại là chính nó."""
    return 'pct' if stat in ('atk_pct', 'def_pct', 'hp_pct', 'eff', 'res') else stat


@functools.lru_cache(maxsize=None)
def roll_table(stat, level, rarity='Epic'):
    """Giá trị của MỘT lần roll và khả năng của từng giá trị: (tuple giá trị tăng dần, tuple khả năng, tổng bằng 1).
    Cấp 90 là đồ cấp 85 đã reforge, không roll thêm: dùng bảng cấp 85."""
    table = ROLLS[REFORGE_LEVEL if level == REFORGED_LEVEL else level][TABLE_OF[rarity]][kind(stat)]
    if isinstance(table, tuple):            # chỉ số cố định: mọi giá trị trong khoảng như nhau
        table = dict.fromkeys(range(table[0], table[1] + 1), 1)
    values, total = sorted(table), sum(table.values())
    return tuple(values), tuple(table[v] / total for v in values)


def roll_range(stat, level, rarity='Epic'):
    """(nhỏ nhất, lớn nhất) của một lần roll (theo roll_table)."""
    values, _ = roll_table(stat, level, rarity)
    return values[0], values[-1]


def reforge_bonus(stat, rolls):
    """Giá trị reforge cộng thêm cho chỉ số phụ có `rolls` lần roll (1..6)."""
    rolls = min(max(rolls, 1), MAX_ROLLS)
    if stat in FLAT:
        return REFORGE_PER_ROLL[stat] * rolls
    return REFORGE[kind(stat)][rolls - 1]


def value_range(stat, rolls, level, rarity='Epic'):
    """(nhỏ nhất, lớn nhất) của chỉ số phụ có `rolls` lần roll. Cấp 90: các lần roll của cấp 85 cộng phần reforge."""
    lo, hi = roll_range(stat, level, rarity)
    add = reforge_bonus(stat, rolls) if level == REFORGED_LEVEL else 0
    return rolls * lo + add, rolls * hi + add


@functools.lru_cache(maxsize=None)
def sum_table(stat, rolls, level, rarity='Epic'):
    """Khả năng của tổng `rolls` lần roll: (tổng nhỏ nhất, tuple khả năng của từng tổng từ đó trở lên)."""
    values, probs = roll_table(stat, level, rarity)
    one = np.zeros(values[-1] - values[0] + 1)
    one[np.array(values) - values[0]] = probs
    dist = np.ones(1)
    for _ in range(rolls):
        dist = np.convolve(dist, one)
    return rolls * values[0], tuple(dist)


def likelihood(stat, value, rolls, level, rarity='Epic'):
    """Khả năng chỉ số phụ có `rolls` lần roll ra đúng `value` (cấp 90: `value` đã gồm phần reforge)."""
    low, dist = sum_table(stat, rolls, level, rarity)
    i = value - low - (reforge_bonus(stat, rolls) if level == REFORGED_LEVEL else 0)
    return dist[i] if 0 <= i < len(dist) else 0.0


def main_value(main, level, enhance):
    """Giá trị thật của chỉ số chính `main` ở cấp `level`, +`enhance` (đồ cấp 90 luôn ở +15)."""
    if level == REFORGED_LEVEL:
        return MAIN_AT_15[level][kind(main)]
    return MAIN_AT_15[level][kind(main)] // 5 * MAIN_GROWTH[enhance]


def main_shown(main, level, enhance):
    """Chỉ số chính như game hiện: chỉ số % làm tròn, Speed và chỉ số cố định bỏ phần lẻ (Speed 8 ở +6 = 17.6, hiện 17)."""
    value = round(main_value(main, level, enhance), 6)
    return math.floor(value + 0.5) if main in PERCENT else math.floor(value)


def game_score(main, subs, level, enhance):
    """Equipment Score như trong game: phần nguyên của tổng chỉ số phụ × SUB_WEIGHTS cộng chỉ số chính (giá trị thật,
    main_value) × MAIN_WEIGHTS. `main` None: chỉ tính chỉ số phụ."""
    total = sum(SUB_WEIGHTS[stat] * value for stat, value in subs)
    if main:
        total += MAIN_WEIGHTS[main] * main_value(main, level, enhance)
    return math.floor(round(total, 6))      # round: lỗi làm tròn của số thực (…25.9999999) không làm mất 1 điểm


def fribbels_score(subs):
    """Gear score của Fribbels Optimizer: chỉ số phụ × FRIBBELS, làm tròn nửa lên; chỉ số chính không tính."""
    return math.floor(sum(FRIBBELS[stat] * value for stat, value in subs) + 0.5)


def rolls_done(enhance):
    return min(enhance, MAX_ENHANCE) // ROLL_EVERY


def expected_subs(rarity, enhance):
    """Số chỉ số phụ của trang bị độ hiếm `rarity` ở +`enhance`. Chỉ số phụ còn thiếu đến ở các lần roll CUỐI: Heroic thêm
    cái thứ 4 ở +12; Rare thêm cái thứ 3 ở +9 và thứ 4 ở +12; Good thêm ở +6, +9, +12; Normal ở +3, +6, +9, +12 (Fribbels
    reforge.js getItemReforgedStats, itemSimulator.js). Các lần roll trước đó nâng chỉ số phụ đã có."""
    return max(START_SUBS[rarity], min(MAX_SUBS, rolls_done(enhance)))


def upgrades_done(rarity, enhance):
    """Số lần roll đã dùng để nâng chỉ số phụ có sẵn (không tính các lần thêm chỉ số mới)."""
    return rolls_done(enhance) - (expected_subs(rarity, enhance) - START_SUBS[rarity])


def infer_rolls(subs, rarity, enhance, level):
    """Số lần roll của từng chỉ số phụ (1 = mới xuất hiện, chưa được nâng) và cờ `odd`.
    Mỗi chỉ số có n lần roll (1..6) khi giá trị nằm trong value_range (nhỏ nhất, lớn nhất của bảng roll); tổng số lần nâng
    (n - 1) phải bằng upgrades_done. Trong các cách chọn hợp lệ lấy cách làm các giá trị đã nhập dễ xảy ra nhất (tích khả
    năng của từng chỉ số theo bảng ROLLS). Không có cách hợp lệ: lấy cách ít sai nhất và odd = True (giá trị không khớp
    với trang bị cấp `level`, độ hiếm `rarity` ở +`enhance`). Trả về (danh sách số lần roll, odd)."""
    if not subs:
        return [], False
    total = upgrades_done(rarity, MAX_ENHANCE if level == REFORGED_LEVEL else enhance)     # đồ cấp 90 luôn ở +15
    if total == 0 and all(value_range(s, 1, level, rarity)[0] <= v <= value_range(s, 1, level, rarity)[1] for s, v in subs):
        return [1] * len(subs), False
    options = []                    # mỗi chỉ số: [(n, hợp lệ, lệch ra ngoài khoảng, -log khả năng)] cho n = 1..6
    for stat, value in subs:
        values, probs = roll_table(stat, level, rarity)
        mean = sum(v * p for v, p in zip(values, probs))
        row = []
        for n in range(1, MAX_ROLLS + 1):
            lo, hi = value_range(stat, n, level, rarity)
            p = likelihood(stat, value, n, level, rarity)
            row.append((n, lo <= value <= hi, max(lo - value, value - hi, 0) / mean, -math.log(p) if p > 0 else 0.0))
        options.append(row)
    best = None
    for combo in itertools.product(*options):
        miss = abs(sum(n - 1 for n, _, _, _ in combo) - total)
        bad = sum(not ok for _, ok, _, _ in combo)
        key = (miss > 0 or bad > 0, miss, bad, sum(c[2] for c in combo), sum(c[3] for c in combo))
        if best is None or key < best[0]:
            best = key, [n for n, _, _, _ in combo]
    return best[1], best[0][0]


def misfits(subs, rarity, enhance, level):
    """Vị trí (trong `subs`) của các chỉ số phụ có giá trị không khớp với số lần roll nào có thể có (1 tới 1 + số lần
    nâng). Rỗng mà infer_rolls vẫn báo odd: từng giá trị đều có thể có, nhưng cả bộ không khớp với mức cường hoá."""
    most = 1 + upgrades_done(rarity, MAX_ENHANCE if level == REFORGED_LEVEL else enhance)
    return [i for i, (stat, value) in enumerate(subs)
            if not any(lo <= value <= hi for lo, hi in (value_range(stat, n, level, rarity) for n in range(1, most + 1)))]


def reforge(subs, rolls):
    """Chỉ số phụ sau khi reforge (cấp 85 +15 -> cấp 90)."""
    return [(stat, value + reforge_bonus(stat, n)) for (stat, value), n in zip(subs, rolls)]


def final_score(main, subs, rolls, level, enhance):
    """Điểm khi đã xong: đồ cấp 85 ở +15 tính sau reforge (chỉ số phụ cộng phần reforge, chỉ số chính thành của cấp 90)."""
    if level == REFORGE_LEVEL and enhance >= MAX_ENHANCE:
        return game_score(main, reforge(subs, rolls), REFORGED_LEVEL, MAX_ENHANCE)
    return game_score(main, subs, level, enhance)


_ROLL_ARRAYS = {}
_REFORGE_TABLE = np.array([[reforge_bonus(s, n) for n in range(0, MAX_ROLLS + 1)] for s in STATS])
_SUB_WEIGHT_ARR = np.array([SUB_WEIGHTS[s] for s in STATS])


def _roll_arrays(stat, level, rarity):
    key = (stat, level, rarity)
    cached = _ROLL_ARRAYS.get(key)
    if cached is None:
        vals, probs = roll_table(stat, level, rarity)
        cached = (np.asarray(vals), np.asarray(probs))
        _ROLL_ARRAYS[key] = cached
    return cached


def roll_out(main, subs, rarity, enhance, level, trials=5000, seed=0, rolls=None):
    """Giả lập `trials` lần cường hoá từ +`enhance` tới +15, chưa tính reforge. Trả về 3 mảng (trials × 4): chỉ số (vị trí
    trong STATS, -1 = chưa có), giá trị, số lần roll.
    Lần roll thứ r (ở +3r): trang bị có ít hơn min(r, 4) chỉ số phụ thì thêm một chỉ số mới (ngẫu nhiên trong các chỉ số khác
    chỉ số chính và chưa có; bản % và bản cố định của cùng một chỉ số là hai chỉ số khác nhau), không thì nâng một chỉ số phụ
    đang có, khả năng như nhau. Vậy chỉ số còn thiếu đến ở các lần roll cuối (expected_subs). Giá trị mỗi lần roll rút theo
    khả năng trong ROLLS (rng.choice). rolls: số lần roll của từng chỉ số phụ nếu đã có (infer_rolls), để khỏi tính lại."""
    if rolls is None:
        rolls, _ = infer_rolls(subs, rarity, enhance, level)
    rng = np.random.default_rng(seed)
    every = np.arange(trials)
    stat = np.full((trials, MAX_SUBS), -1)
    value = np.zeros((trials, MAX_SUBS))
    count = np.zeros((trials, MAX_SUBS), int)
    for i, ((s, v), n) in enumerate(zip(subs[:MAX_SUBS], rolls)):
        stat[:, i], value[:, i], count[:, i] = STATS.index(s), v, n
    tables = [_roll_arrays(s, level, rarity) for s in STATS]

    def draw(picked):                       # một lần roll cho mỗi lượt; picked: vị trí trong STATS của chỉ số được roll
        got = np.zeros(trials)
        for k in np.unique(picked):
            where = picked == k
            got[where] = rng.choice(tables[k][0], size=int(where.sum()), p=tables[k][1])
        return got

    have = min(len(subs), MAX_SUBS)
    for r in range(rolls_done(enhance) + 1, rolls_done(MAX_ENHANCE) + 1):
        if have < min(r, MAX_SUBS):         # thêm chỉ số mới: như nhau ở mọi lượt giả lập
            allowed = np.ones((trials, len(STATS)), bool)
            if main in STATS:
                allowed[:, STATS.index(main)] = False
            if have:
                allowed[every[:, None], stat[:, :have]] = False
            pick = np.argmax(rng.random((trials, len(STATS))) * allowed, axis=1)
            stat[:, have], value[:, have], count[:, have] = pick, draw(pick), 1
            have += 1
        else:                               # nâng một chỉ số phụ đang có
            slot = rng.integers(0, have, trials)
            value[every, slot] += draw(stat[every, slot])
            count[every, slot] += 1
    return stat, value, count


def simulate(main, subs, rarity, enhance, level, trials=5000, seed=0, rolls=None):
    """Equipment Score ở +15 của `trials` lần cường hoá giả lập từ +`enhance` (roll_out; đồ cấp 85: tính cả reforge, chỉ số
    chính của cấp 90). Trả về mảng điểm đã sắp xếp. Đã ở +15 (hoặc cấp 90) thì chỉ có một giá trị. rolls: như roll_out."""
    if rolls is None:
        rolls, _ = infer_rolls(subs, rarity, enhance, level)
    if level == REFORGED_LEVEL or enhance >= MAX_ENHANCE:
        return np.array([final_score(main, subs, rolls, level, MAX_ENHANCE)], float)
    stat, value, count = roll_out(main, subs, rarity, enhance, level, trials, seed, rolls)
    used = stat >= 0
    safe = np.where(used, stat, 0)
    end = level
    if level == REFORGE_LEVEL:
        value = value + np.where(used, _REFORGE_TABLE[safe, np.clip(count, 0, MAX_ROLLS)], 0)
        end = REFORGED_LEVEL
    base = MAIN_WEIGHTS[main] * main_value(main, end, MAX_ENHANCE) if main in MAIN_WEIGHTS else 0.0
    return np.sort(np.floor(np.round((value * _SUB_WEIGHT_ARR[safe] * used).sum(axis=1) + base, 6)))


def percentile(scores, q):
    """Điểm ở phân vị q (0..100) của kết quả giả lập, làm tròn."""
    return int(round(float(np.percentile(scores, q))))


def chance(scores, target):
    """Tỉ lệ lượt giả lập đạt ít nhất `target` điểm (scores đã sắp xếp): (n - k) / n, nên đúng 1000 trên 5000 là 0.2."""
    n = len(scores)
    return (n - int(np.searchsorted(scores, target, side='left'))) / n


def advise(shown):
    """KEEP (nên cường hoá tiếp) / MAYBE (tuỳ bạn) / STOP (nên dừng) theo khả năng đạt điểm mục tiêu, tính bằng số phần trăm
    nguyên ĐANG HIỆN trên cửa sổ (0..100, làm tròn như numfmt.percent): cửa sổ hiện '20%' thì không bao giờ là STOP,
    hiện '50%' thì là KEEP, khớp với ghi chú dưới lời khuyên."""
    return KEEP if shown >= KEEP_AT else MAYBE if shown >= MAYBE_AT else STOP
