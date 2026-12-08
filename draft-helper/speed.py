"""Tốc độ và lượt đi đầu trận (tab Speed). Không dùng Tk.

Thanh lượt (combat readiness, CR) đầu trận trong Epic Seven ≈ 100 × tốc độ / tốc độ của tướng nhanh nhất, cộng thêm một phần
ngẫu nhiên nhỏ. Vì vậy trong cùng một trận, tỉ lệ thanh lượt của hai tướng là tỉ lệ tốc độ, và thanh 100 = đi trước.
first_chance và sure_first không tính kỹ năng, artifact hay trang bị độc quyền cộng thanh lượt lúc vào trận (giao diện có ghi);
số liệu trận thật thì có tính, vì đếm thẳng thanh lượt đầu trận.

    first_chance(300, [282, 250])       # khả năng tướng tốc độ 300 đi trước cả hai tướng kia
    sure_first([282, 250])              # tốc độ nhỏ nhất chắc chắn đi trước, dù phần ngẫu nhiên ra sao
    head_to_head(load_table(), 'c1001', 'c2002')    # trong trận thật, tướng nào thường có thanh lượt cao hơn

Số liệu trận thật nằm sẵn trong data/speed.json (train.py dựng bằng pair_stats từ các trận SPEED_DAYS ngày gần nhất của
data/matches.db, đi kèm bản phát hành), nên tab Speed không cần data/matches.db.
"""
import datetime
import json
import math
import os
import sqlite3
from array import array

import numpy as np

RANDOM_CR = 5.0         # số điểm phần trăm thanh lượt ngẫu nhiên cộng thêm lúc vào trận, đều trong 0..RANDOM_CR
MIN_PAIR = 30           # cặp tướng có ít trận chung hơn chừng này thì không ghi vào speed.json, không kết luận
SPEED_DAYS = 30         # speed.json chỉ đếm trận trong chừng này ngày, tính lùi từ trận mới nhất (như gear.json): bản cân bằng
                        # đổi tốc độ hay thanh lượt đầu trận của tướng thì số liệu cũ không còn đúng
SPEED = os.path.join(os.environ.get('ARKYSUITE_DATA') or os.path.dirname(os.path.abspath(__file__)), 'data', 'speed.json')


def _bars(speeds, rng, size=None):
    """Thanh lượt đầu trận; size = số lần thử (mỗi dòng một lần) hoặc None = một lần."""
    s = np.asarray(speeds, dtype=float)
    if s.size == 0 or s.min() <= 0:
        raise ValueError('speeds must be positive')
    shape = s.shape if size is None else (size, s.size)
    return 100 * s / s.max() + rng.uniform(0, RANDOM_CR, shape)


def start_bars(speeds, rng):
    """[thanh lượt đầu trận của từng tướng] cho một lần vào trận. rng: numpy Generator."""
    return _bars(speeds, rng).tolist()


def first_chance(mine, others):
    """Xác suất tướng tốc độ `mine` có thanh lượt đầu trận cao nhất trong mọi tướng (mình và `others`), tính đúng.

    Hai trường hợp tính thẳng: phần cố định của mình hơn mọi tướng khác ít nhất RANDOM_CR thì phần ngẫu nhiên không đảo được
    -> 1; có tướng hơn mình ít nhất RANDOM_CR -> 0. Còn lại kết quả nằm hẳn giữa 0 và 1, để giao diện chỉ ghi 0% / 100% khi
    chắc chắn (thử ngẫu nhiên như trước có thể ra đúng 1 hay 0 cho trận chưa chắc chắn, và lệch vài phần nghìn).

    Cách tính: u = phần ngẫu nhiên của mình (đều trong 0..R, R = RANDOM_CR), d_j = phần cố định của mình trừ của tướng j.
    Tướng j thấp hơn mình với xác suất clip((d_j + u) / R, 0, 1), nên xác suất cần tìm = (1/R) × tích phân theo u từ 0 tới R
    của tích các xác suất đó. Chia 0..R tại các điểm gãy -d_j và R - d_j: trên mỗi đoạn, mỗi thừa số là 0, 1 hoặc (a + v) / R
    với v = u - đầu đoạn, a >= 0. Tích là đa thức hệ số không âm theo v, tích phân đúng từng đoạn, không bị trừ triệt tiêu
    nên khả năng rất nhỏ (cỡ 1e-25) vẫn ra số dương."""
    if not others:
        return 1.0
    speeds = [mine, *others]
    top = max(speeds)
    base = [100 * s / top for s in speeds]
    gaps = [base[0] - b for b in base[1:]]
    if all(d >= RANDOM_CR for d in gaps):
        return 1.0
    if any(d <= -RANDOM_CR for d in gaps):
        return 0.0
    r = RANDOM_CR
    cuts = sorted({0.0, r, *(x for d in gaps for x in (-d, r - d) if 0 < x < r)})
    total = 0.0
    for lo, hi in zip(cuts, cuts[1:]):
        mid = (lo + hi) / 2
        if any(d + mid <= 0 for d in gaps):     # có tướng chắc chắn cao hơn mình trên đoạn này
            continue
        coef = [1.0]                            # hệ số bậc 0, 1, 2... theo v của tích các (a + v)
        for d in gaps:
            if d + mid < r:                     # tướng này chưa chắc thấp hơn mình: nhân (a + v)
                a = max(0.0, d + lo)
                coef = [x * a + y for x, y in zip(coef + [0.0], [0.0] + coef)]
        w = hi - lo
        total += sum(c * w ** (k + 1) / (k + 1) for k, c in enumerate(coef)) / r ** (len(coef) - 1)
    return total / r


def sure_first(others):
    """Tốc độ nguyên nhỏ nhất đi trước mọi tướng trong `others` dù phần ngẫu nhiên ra sao.

    Nhanh hơn mọi tướng thì thanh lượt cố định của mình là 100, của tướng nhanh nhất kia là 100 × o / s (o = max(others)).
    Trường hợp xấu nhất: mình được cộng 0, nó được cộng đủ RANDOM_CR. Muốn vẫn hơn: 100 >= 100 × o / s + RANDOM_CR,
    tức s >= o × 100 / (100 - RANDOM_CR); làm tròn lên. Ví dụ o = 282, RANDOM_CR = 5: 282 × 100 / 95 = 296,8 -> 297."""
    o = max(others)
    return math.ceil(o * 100 / (100 - RANDOM_CR) - 1e-9)


# ---------------------------------------------------------------- trận thật
def pair_stats(db_path, min_n=MIN_PAIR, days=SPEED_DAYS):
    """Một lượt qua các trận có thanh lượt (bảng builds) trong `days` ngày gần nhất (tính lùi từ trận mới nhất, như gear.json
    của train.py), đếm cho mọi cặp tướng cùng ra trận (cùng đội hay khác đội, không bị ban, có thanh lượt). Trả về dạng gọn
    của speed.json: {'matches': số trận, 'days': [ngày đầu, ngày cuối] ([] nếu không có trận), 'heroes': [mã], 'pairs': [[i, j,
    n, i cao hơn, j cao hơn, trung vị thanh j / thanh i (làm tròn 3 số, None nếu không tính được)]]}; i < j là chỉ số trong
    heroes, chỉ giữ cặp có ít nhất min_n trận."""
    db = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=30)
    try:
        rows = db.execute('SELECT m.day, m.fp_picks, m.sp_picks, b.fp, b.sp FROM matches m JOIN builds b USING(seq) '
                          'WHERE m.day >= (SELECT date(max(day), ?) FROM matches)', (f'-{days} days',)).fetchall()
    finally:
        db.close()
    ids, keys = {}, []
    pid, order, ratio = array('i'), array('b'), array('f')      # mỗi lần một cặp gặp nhau: mã cặp, ai cao hơn (1 = i, 2 = j, 0 = bằng), j / i
    for _, fp, sp, fp_gear, sp_gear in rows:
        bars = {}
        for picks, gear in ((fp, fp_gear), (sp, sp_gear)):
            for hero, item in zip(picks.split(), gear.split()):
                bar = item.rsplit(':', 1)[-1]
                if item != '::' and bar.isdigit():              # '::' = bị ban, không ra trận
                    bars[hero] = int(bar)
        fought = sorted(bars.items())
        for k, (a, x) in enumerate(fought):
            for b, y in fought[k + 1:]:
                key = ids.get((a, b))
                if key is None:
                    key = ids[(a, b)] = len(keys)
                    keys.append((a, b))
                pid.append(key)
                order.append(1 if x > y else 2 if y > x else 0)
                ratio.append(y / x if x else np.nan)
    pid, order, ratio = np.frombuffer(pid, np.int32), np.frombuffer(order, np.int8), np.frombuffer(ratio, np.float32)
    n = np.bincount(pid, minlength=len(keys))
    ahead = [np.bincount(pid[order == side], minlength=len(keys)) for side in (1, 2)]
    sort = np.lexsort((ratio, pid))                             # theo cặp, trong cặp theo tỉ lệ; nan xếp cuối
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    valid = np.bincount(pid[~np.isnan(ratio)], minlength=len(keys))
    heroes = sorted({h for pair in keys for h in pair})
    index = {h: i for i, h in enumerate(heroes)}
    pairs = []
    for key, (a, b) in enumerate(keys):
        if n[key] < min_n:
            continue
        c, first = valid[key], start[key]
        median = None if not c else round(float(ratio[sort[first + (c - 1) // 2]] + ratio[sort[first + c // 2]]) / 2, 3)
        pairs.append([index[a], index[b], int(n[key]), int(ahead[0][key]), int(ahead[1][key]), median])
    return {'matches': len(rows), 'days': [min(r[0] for r in rows)[:10], max(r[0] for r in rows)[:10]] if rows else [],
            'heroes': heroes, 'pairs': sorted(pairs)}


def save_table(db_path, path=SPEED, min_n=MIN_PAIR):
    """Ghi speed.json (ghi ra file .part rồi đổi tên). Trả về số cặp."""
    table = pair_stats(db_path, min_n)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(table, f, separators=(',', ':'))
    os.replace(path + '.part', path)
    return len(table['pairs'])


def load_table(path=SPEED):
    """speed.json -> {'matches': số trận, 'days': [ngày đầu, ngày cuối] dạng 'YYYY-MM-DD' ([] với speed.json cũ, chưa ghi
    ngày), 'pairs': {(a, b): (n, a cao hơn, b cao hơn, thanh b / thanh a)}} với a < b. Ngày hỏng: ValueError như file hỏng."""
    with open(path, encoding='utf-8') as f:
        got = json.load(f)
    heroes = got['heroes']
    days = [datetime.date.fromisoformat(day).isoformat() for day in got.get('days') or []]
    return {'matches': got['matches'], 'days': days,
            'pairs': {(heroes[i], heroes[j]): (n, x, y, r) for i, j, n, x, y, r in got['pairs']}}


def head_to_head(table, a, b):
    """So thanh lượt đầu trận của tướng a và b trong các trận cả hai cùng ra trận (table: load_table()).

    Trả về {'n': số trận, 'a_ahead', 'b_ahead', 'ties': số trận a cao hơn / b cao hơn / bằng nhau,
    'ratio': trung vị của thanh b / thanh a (tốc độ của b so với a), None nếu không tính được}. Cặp có ít hơn MIN_PAIR trận
    không có trong bảng: n = 0."""
    got = table['pairs'].get((a, b))
    if got:
        n, x, y, r = got
    elif (b, a) in table['pairs']:
        n, y, x, r = table['pairs'][(b, a)]
        r = 1 / r if r else None                # trung vị của nghịch đảo = nghịch đảo của trung vị (đúng khi n lẻ, gần đúng khi chẵn)
    else:
        return {'n': 0, 'a_ahead': 0, 'b_ahead': 0, 'ties': 0, 'ratio': None}
    return {'n': n, 'a_ahead': x, 'b_ahead': y, 'ties': n - x - y, 'ratio': r}
