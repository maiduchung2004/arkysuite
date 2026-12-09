"""Học từ data/matches.db và ghi data/model.npz, data/gear.json cho advisor.py, data/speed.json cho tab Speed.

Bốn phần, đều là mô hình tuyến tính nhỏ nên giải thích được từng gợi ý:
- pick:     tướng nào người chơi hạng cao chọn ở lượt này, biết đồng đội, đối thủ đã pick, 4 pre-ban, hạng của bên đang pick
            và luật Warfare của trận (softmax)
- value:    tướng / cặp đồng đội / cặp khắc chế làm tăng hay giảm khả năng thắng (logistic, co về 0 khi ít trận); hạng và
            luật Warfare chỉ có trong pick, xem VALUE_L2
- ban:      thẻ nào của đối thủ bị ban sau draft (softmax trên 4 thẻ ban được)
- preban:   tần suất pre-ban theo bên pick trước / sau
gear.json chỉ là số đếm: set đồ, artifact, thanh lượt đầu trận của từng tướng trong GEAR_DAYS ngày gần nhất.
speed.json (tab Speed, speed.save_table): với mọi cặp tướng cùng ra trận, trên các trận có thanh lượt trong speed.SPEED_DAYS
ngày gần nhất, tướng nào có thanh lượt đầu trận cao hơn; ghi cả ngày đầu và ngày cuối của các trận đó.

    python train.py              # học trên mọi trận, ghi data/model.npz, data/gear.json, data/speed.json
    python train.py --evaluate   # học trên trận trước ngày TEST_FROM, chấm trên trận từ ngày đó; không ghi model
    python train.py --evaluate-rules   # luật Warfare: chấm trên một nửa số trận có luật, học trên mọi trận còn lại
"""
import argparse
import json
import os
import sqlite3
import sys
import tempfile
import time
from collections import defaultdict

import numpy as np

import speed
import stove

DATA = stove.DATA      # thư mục dữ liệu: định nghĩa một chỗ ở stove.py
MIN_MATCHES = 10000       # ít trận hơn thì không học lại: kết quả sẽ kém hơn model đang có
DB = os.path.join(DATA, 'data', 'matches.db')
MODEL = os.path.join(DATA, 'data', 'model.npz')
GEAR = os.path.join(DATA, 'data', 'gear.json')
HEROES = os.path.join(DATA, 'assets', 'heroes.json')
TEST_FROM = '2026-11-29'

# 10 lượt pick: (bên, thẻ); bên 0 = pick trước, 1 = pick sau
ORDER = ((0, 0), (1, 0), (1, 1), (0, 1), (0, 2), (1, 2), (1, 3), (0, 3), (0, 4), (1, 4))
BANNABLE = (0, 1, 3, 4)
GEAR_DAYS, GEAR_TOP = 30, 6
PICK_DAYS, WIN_DAYS = 5.0, 30.0      # trận cũ hơn chừng này ngày chỉ nặng một nửa; thói quen pick đổi nhanh hơn sức mạnh tướng
PICK_L2, PICK_EPOCHS = 3e-5, 3
# rule 0 = không học: trên một nửa số trận có luật để riêng (--evaluate-rules), phần tướng theo luật làm đoán thắng kém đi
# (logloss 0,6557 so với 0,6545), còn trong mô hình pick thì luật có ích (top 5: 63,6 % so với 62,4 %).
# grade 0 = không học: hàng hạng chủ yếu học chênh trình độ giữa hai hạng, không phải tướng; trừ mức chung của mỗi hạng thì đoán
# thắng kém đi (--evaluate, 5v5: 61,8 % so với 62,4 %). Hạng chỉ dùng trong mô hình pick (top 5: 59,9 % so với 59,8 %).
VALUE_L2 = {'hero': 30.0, 'ally': 200.0, 'enemy': 30.0, 'player': 50.0, 'grade': 0, 'rule': 0}
BAN_L2, BAN_EPOCHS = 5e-5, 12
# thứ tự gợi ý = log(tỉ lệ người chơi hạng cao chọn) + hệ số * log(khả năng thắng ước tính)
PICK_WIN_WEIGHT, BAN_WIN_WEIGHT = 3.0, 6.0
MIN_SHARE = 0.005         # không gợi ý tướng mà dưới 0,5 % người chơi hạng cao chọn ở thế này
# hạng (grade_code của lịch sử đấu chính thức), cao xuống thấp; Silver, Bronze gộp vào Gold vì quá ít trận
GRADES = ('legend', 'emperor', 'warlord', 'champion', 'challenger', 'master', 'gold')
GRADE_OF = {**{g: i for i, g in enumerate(GRADES)}, 'silver': 6, 'bronze': 6}
GRADE_DROP = 0.25         # học pick: bỏ hạng ở chừng này lượt để mô hình cũng đoán được khi người dùng không chọn hạng
MIN_RULE = 200            # luật Warfare có ít trận hơn chừng này thì coi như trận không có luật


# ---------------------------------------------------------------- dữ liệu
class Data:
    """Các trận dạng mảng số. picks (N, 2, 5), prebans (N, 2, 2), banned (N, 2) = vị trí thẻ bị ban, fp_win (N,),
    grade (N, 2) = chỉ số trong GRADES (-1 = không rõ), rule (N,) = chỉ số trong rules (-1 = không có luật).
    rows: (ngày, picks bên 1, picks bên 2, pre-ban bên 1, bên 2, tướng bị ban bên 1, bên 2, bên 1 thắng, người chơi 1, 2
    [, hạng bên 1, hạng bên 2, luật]); rules: các luật Warfare được học."""

    def __init__(self, codes, rows, rules=()):
        self.codes, self.rules = codes, list(rules)
        rule_ix = {r: i for i, r in enumerate(self.rules)}
        ix = {c: i for i, c in enumerate(codes)}
        enc = lambda s: [ix[c] for c in s.split()]
        self.picks = np.array([[enc(r[1]), enc(r[2])] for r in rows], np.int32).reshape(-1, 2, 5)
        self.prebans = np.array([[enc(r[3]), enc(r[4])] for r in rows], np.int32).reshape(-1, 2, 2)
        self.banned = np.array([[r[1].split().index(r[5]), r[2].split().index(r[6])] for r in rows], np.int32).reshape(-1, 2)
        self.fp_win = np.array([r[7] for r in rows], np.float32)
        self.day = np.array([r[0] for r in rows], 'datetime64[D]')
        self.players = np.array([[r[8], r[9]] for r in rows], np.int64).reshape(-1, 2)
        self.grade = np.array([[GRADE_OF.get(g, -1) for g in r[10:12]] if len(r) > 10 else [-1, -1] for r in rows],
                              np.int32).reshape(-1, 2)
        self.rule = np.array([rule_ix.get(r[12], -1) if len(r) > 12 else -1 for r in rows], np.int32)

    def take(self, keep):
        out = Data.__new__(Data)
        out.codes, out.rules = self.codes, self.rules
        for k in ('picks', 'prebans', 'banned', 'fp_win', 'day', 'players', 'grade', 'rule'):
            setattr(out, k, getattr(self, k)[keep])
        return out

    def __len__(self):
        return len(self.fp_win)

    def weight(self, half_life):
        age = (self.day.max() - self.day).astype(np.float32)
        return 0.5 ** (age / half_life)


def load(path=DB):
    with open(HEROES, encoding='utf-8') as f:
        codes = set(json.load(f))
    db = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    rows = db.execute('SELECT day, fp_picks, sp_picks, fp_prebans, sp_prebans, fp_banned, sp_banned, fp_win, fp_no, sp_no, '
                      'fp_grade, sp_grade, rule FROM matches ORDER BY day, seq').fetchall()
    db.close()
    rows = [(r[0][:10], *r[1:]) for r in rows
            if all(c[0] == 'c' for s in r[1:5] for c in s.split())            # bỏ trận mang quái 3 sao
            and all(len(s.split()) == 2 for s in r[3:5])
            and r[1].split().index(r[5]) != 2 and r[2].split().index(r[6]) != 2]
    for r in rows:
        codes.update(c for s in r[1:5] for c in s.split())
    seen = defaultdict(int)
    for r in rows:
        seen[r[12]] += 1
    return Data(sorted(codes), rows, sorted(r for r, n in seen.items() if r and n >= MIN_RULE))


# ---------------------------------------------------------------- pick
def pick_width(n_hero, n_rule):
    """Số hàng của ma trận pick: 10 lượt, đồng đội, đối thủ, pre-ban (mỗi loại n_hero), hạng, luật Warfare."""
    return 10 + 3 * n_hero + len(GRADES) + n_rule


def pick_inputs(d, step, n_hero):
    """Đầu vào của lượt `step` (0-9) cho mọi trận: chỉ số đặc trưng (N, k), tướng đã được chọn, tướng không còn chọn được.
    Cột 1 là hạng của bên đang pick, cột 2 là luật Warfare; không rõ / không có thì trỏ vào hàng bỏ đi (pick_width)."""
    side, slot = ORDER[step]
    before = ORDER[:step]
    ally = [d.picks[:, side, j] for s, j in before if s == side]
    enemy = [d.picks[:, 1 - side, j] for s, j in before if s != side]
    pre = d.prebans.reshape(-1, 4)
    skip, grades = pick_width(n_hero, len(d.rules)), 10 + 3 * n_hero
    cols = [np.full(len(d), step), np.where(d.grade[:, side] >= 0, grades + d.grade[:, side], skip),
            np.where(d.rule >= 0, grades + len(GRADES) + d.rule, skip)] + [10 + a for a in ally] + [10 + n_hero + e for e in enemy]
    cols += [10 + 2 * n_hero + pre[:, j] for j in range(4)]
    gone = np.stack(ally + enemy + list(pre.T), 1)
    return np.stack(cols, 1), d.picks[:, side, slot], gone


def _padded_pick_set(d, n_hero):
    xs, ys, gones = [], [], []
    for step in range(10):
        x, y, gone = pick_inputs(d, step, n_hero)
        pad = 16 - x.shape[1]
        xs.append(np.pad(x, ((0, 0), (0, pad)), constant_values=pick_width(n_hero, len(d.rules))))     # cột thừa trỏ vào hàng bỏ đi
        gones.append(np.pad(gone, ((0, 0), (0, 13 - gone.shape[1])), constant_values=n_hero))
        ys.append(y)
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(gones)


def _design(x, width):
    m = np.zeros((len(x), width + 1), np.float32)
    m[np.arange(len(x))[:, None], x] = 1                 # hai bên cùng pre-ban một tướng thì chỉ tính một lần
    return m[:, :width]


def _mask_gone(logits, gone):
    full = np.zeros((len(logits), logits.shape[1] + 1), bool)
    full[np.arange(len(gone))[:, None], gone] = True
    logits[full[:, :-1]] = -1e9


def _softmax(z):
    """Softmax theo trục cuối (mảng 1 chiều hay 2 chiều); advisor.py cũng dùng."""
    z = np.exp(z - z.max(-1, keepdims=True))
    return z / z.sum(-1, keepdims=True)


class Adam:
    def __init__(self, shape, lr):
        self.m, self.v, self.lr, self.t = np.zeros(shape, np.float32), np.zeros(shape, np.float32), lr, 0

    def step(self, w, g, lr=None):
        self.t += 1
        self.m += 0.1 * (g - self.m)
        self.v += 0.001 * (g * g - self.v)
        w -= (lr or self.lr) * (self.m / (1 - 0.9 ** self.t)) / (np.sqrt(self.v / (1 - 0.999 ** self.t)) + 1e-8)


def fit_pick(d, l2=PICK_L2, epochs=PICK_EPOCHS, days=PICK_DAYS, batch=2048, lr=0.02, seed=0):
    n_hero = len(d.codes)
    width = pick_width(n_hero, len(d.rules))
    x, y, gone = _padded_pick_set(d, n_hero)
    sw = np.tile(d.weight(days), 10)
    sw = sw / sw.mean()
    w = np.zeros((width, n_hero), np.float32)
    opt, rng = Adam(w.shape, lr), np.random.default_rng(seed)
    x[rng.random(len(x)) < GRADE_DROP, 1] = width                      # lượt không biết hạng: như khi người dùng không chọn
    total = epochs * int(np.ceil(len(y) / batch))
    for _ in range(epochs):
        perm = rng.permutation(len(y))
        for i in range(0, len(y), batch):
            b = perm[i:i + batch]
            m = _design(x[b], width)
            z = m @ w
            _mask_gone(z, gone[b])
            p = _softmax(z)
            p[np.arange(len(b)), y[b]] -= 1
            p *= sw[b][:, None] / len(b)
            opt.step(w, m.T @ p + l2 * w, lr * (1 - opt.t / total) + 1e-5)
    return w


def pick_logits(w, d, step):
    x, y, gone = pick_inputs(d, step, len(d.codes))
    z = _design(x, len(w)) @ w
    _mask_gone(z, gone)
    return z, y


# ---------------------------------------------------------------- value
ALLY5 = [(a, b) for a in range(5) for b in range(a)]


def _value_terms(d, after_ban):
    """Chỉ số tham số và dấu của mỗi trận. Cặp đồng đội gộp đối xứng, cặp đối thủ phản đối xứng."""
    n = len(d.codes)
    alive = np.ones((len(d), 2, 5), np.float32)
    if after_ban:
        alive[np.arange(len(d))[:, None], [[0, 1]], d.banned] = 0
    hero = [(d.picks[:, s, i], (1 - 2 * s) * alive[:, s, i]) for s in (0, 1) for i in range(5)]
    # tướng ở từng hạng (của bên có tướng đó) và ở từng luật Warfare: chỉ phần lệch so với hero, không rõ / không có thì bỏ
    grade = [(np.maximum(d.grade[:, s], 0) * n + d.picks[:, s, i], (1 - 2 * s) * alive[:, s, i] * (d.grade[:, s] >= 0))
             for s in (0, 1) for i in range(5)]
    rule = [(np.maximum(d.rule, 0) * n + d.picks[:, s, i], (1 - 2 * s) * alive[:, s, i] * (d.rule >= 0))
            for s in (0, 1) for i in range(5)]
    ally, enemy = [], []
    for s in (0, 1):
        for a, b in ALLY5:
            p, q = d.picks[:, s, a], d.picks[:, s, b]
            ally.append((np.minimum(p, q) * n + np.maximum(p, q), (1 - 2 * s) * alive[:, s, a] * alive[:, s, b]))
    for a in range(5):
        for b in range(5):
            p, q = d.picks[:, 0, a], d.picks[:, 1, b]
            enemy.append((np.minimum(p, q) * n + np.maximum(p, q), np.where(p < q, 1, -1) * alive[:, 0, a] * alive[:, 1, b]))
    return {k: (np.stack([t[0] for t in v], 1), np.stack([t[1] for t in v], 1).astype(np.float32))
            for k, v in (('hero', hero), ('ally', ally), ('enemy', enemy), ('grade', grade), ('rule', rule))}


def fit_value(d, after_ban, l2=VALUE_L2, days=WIN_DAYS, steps=250, lr=0.03):
    """Trả về dict: bias, hero (H,), ally (H, H) đối xứng, enemy (H, H) phản đối xứng: enemy[h, e] > 0 là h có lợi trước e,
    grade (len(GRADES), H) và rule (len(d.rules), H): tướng mạnh / yếu hơn bao nhiêu ở hạng đó, luật đó; toàn 0 khi l2 của
    chúng bằng 0 (VALUE_L2)."""
    n = len(d.codes)
    terms = _value_terms(d, after_ban)
    _, pl = np.unique(d.players, return_inverse=True)
    pl = pl.reshape(-1, 2)
    terms['player'] = (pl, np.tile(np.float32([1, -1]), (len(d), 1)))          # trình độ người chơi: học để trừ ra, không dùng khi gợi ý
    size = {'hero': n, 'ally': n * n, 'enemy': n * n, 'player': pl.max() + 1, 'grade': len(GRADES) * n, 'rule': len(d.rules) * n}
    w = {k: np.zeros(size[k], np.float32) for k in terms if l2.get(k) and size[k]}
    opt = {k: Adam(v.shape, lr) for k, v in w.items()}
    bias, bopt = np.zeros(1, np.float32), Adam(1, lr)
    sw = d.weight(days)
    for it in range(steps):
        z = bias[0] + sum((w[k][terms[k][0]] * terms[k][1]).sum(1) for k in w)
        g = (1 / (1 + np.exp(-z)) - d.fp_win) * sw
        rate = lr * (1 - it / steps) + 1e-5
        bopt.step(bias, np.array([g.sum() / len(d)], np.float32), rate)
        for k in w:
            idx, sign = terms[k]
            grad = np.bincount(idx.ravel(), (g[:, None] * sign).ravel(), size[k]).astype(np.float32)
            opt[k].step(w[k], (grad + l2[k] * w[k]) / len(d), rate)
    out = {'bias': bias[0], 'hero': w['hero'], 'ally': np.zeros((n, n), np.float32), 'enemy': np.zeros((n, n), np.float32),
           'grade': w.get('grade', np.zeros(len(GRADES) * n, np.float32)).reshape(len(GRADES), n),
           'grade_any': np.zeros(n, np.float32),          # khi không rõ hạng: trung bình các hạng theo số lần gặp
           'rule': w.get('rule', np.zeros(len(d.rules) * n, np.float32)).reshape(len(d.rules), n)}
    if 'ally' in w:
        a = w['ally'].reshape(n, n)
        out['ally'] = a + a.T
    if 'enemy' in w:
        e = w['enemy'].reshape(n, n)
        out['enemy'] = e - e.T
    seen = np.bincount(d.grade[d.grade >= 0], minlength=len(GRADES)).astype(np.float32)
    if seen.sum():
        out['grade_any'] = (seen / seen.sum()) @ out['grade']
    return out


def value_logit(v, d, after_ban):
    alive = np.ones((len(d), 2, 5), np.float32)
    if after_ban:
        alive[np.arange(len(d))[:, None], [[0, 1]], d.banned] = 0
    z = np.full(len(d), v['bias'], np.float32)
    for s, sign in ((0, 1), (1, -1)):
        p, a = d.picks[:, s], alive[:, s]
        z += sign * (v['hero'][p] * a).sum(1)
        if 'grade' in v:
            known = (d.grade[:, s] >= 0)[:, None]
            z += sign * (np.where(known, v['grade'][np.maximum(d.grade[:, s], 0)[:, None], p], v['grade_any'][p]) * a).sum(1)
        if 'rule' in v and len(v['rule']):
            z += sign * (v['rule'][np.maximum(d.rule, 0)[:, None], p] * a).sum(1) * (d.rule >= 0)
        for i, j in ALLY5:
            z += sign * v['ally'][p[:, i], p[:, j]] * a[:, i] * a[:, j]
    for i in range(5):
        for j in range(5):
            z += v['enemy'][d.picks[:, 0, i], d.picks[:, 1, j]] * alive[:, 0, i] * alive[:, 1, j]
    return z


# ---------------------------------------------------------------- ban sau draft
def ban_features(d, side):
    """Bên `side` bị ban: (N, 4) tướng ban được, (N, 5) đội mình của tướng đó, (N, 5) đội ra tay ban, (N,) đáp án 0-3."""
    team, other = d.picks[:, side], d.picks[:, 1 - side]
    y = np.searchsorted(BANNABLE, d.banned[:, side])
    return team[:, BANNABLE], team, other, y


def ban_logits(m, side, cand, team, other):
    z = m['hero'][cand] + m['slot'][side]
    for j in range(5):
        z = z + m['team'][cand, team[:, j:j + 1]] * (cand != team[:, j:j + 1]) + m['other'][cand, other[:, j:j + 1]]
    return z


def fit_ban(d, l2=BAN_L2, epochs=BAN_EPOCHS, days=WIN_DAYS, batch=2048, lr=0.02, seed=0):
    n = len(d.codes)
    m = {'hero': np.zeros(n, np.float32), 'slot': np.zeros((2, 4), np.float32),
         'team': np.zeros((n, n), np.float32), 'other': np.zeros((n, n), np.float32)}
    opt = {k: Adam(v.shape, lr) for k, v in m.items()}
    sides = [ban_features(d, s) for s in (0, 1)]
    cand, team, other, y = (np.concatenate([s[k] for s in sides]) for k in range(4))
    role = np.repeat([0, 1], len(d))
    sw = np.tile(d.weight(days), 2)
    sw = sw / sw.mean()
    rng = np.random.default_rng(seed)
    total = epochs * int(np.ceil(len(y) / batch))
    for _ in range(epochs):
        perm = rng.permutation(len(y))
        for i in range(0, len(y), batch):
            b = perm[i:i + batch]
            c, t, o = cand[b], team[b], other[b]
            z = m['hero'][c] + m['slot'][role[b]]
            own = (c[:, :, None] != t[:, None, :])
            z = z + (m['team'][c[:, :, None], t[:, None, :]] * own).sum(2) + m['other'][c[:, :, None], o[:, None, :]].sum(2)
            p = _softmax(z)
            p[np.arange(len(b)), y[b]] -= 1
            p *= sw[b][:, None] / len(b)
            g = {'hero': np.bincount(c.ravel(), p.ravel(), n),
                 'slot': np.stack([p[role[b] == r].sum(0) for r in (0, 1)]),
                 'team': np.bincount((c[:, :, None] * n + t[:, None, :]).ravel(), (p[:, :, None] * own).ravel(), n * n).reshape(n, n),
                 'other': np.bincount((c[:, :, None] * n + o[:, None, :]).ravel(), np.repeat(p.ravel(), 5), n * n).reshape(n, n)}
            rate = lr * (1 - opt['hero'].t / total) + 1e-5
            for k in m:
                opt[k].step(m[k], g[k].astype(np.float32) + l2 * m[k], rate)
    return m


# ---------------------------------------------------------------- pre-ban và số trận
def preban_rates(d):
    """(2, H): tỉ lệ trận mà bên pick trước / sau pre-ban tướng đó (trận mới nặng hơn)."""
    sw = d.weight(PICK_DAYS)
    return np.stack([np.bincount(d.prebans[:, s].ravel(), np.repeat(sw, 2), len(d.codes)) / sw.sum() for s in (0, 1)]).astype(np.float32)


def counts(d):
    """Số trận và số thắng thô để in kèm gợi ý: hero (2, H), ally (2, H, H), enemy (2, H, H) với enemy[:, h, e]."""
    n = len(d.codes)
    hero, ally, enemy = (np.zeros((2, *s), np.int64) for s in ((n,), (n, n), (n, n)))
    for s in (0, 1):
        win = d.fp_win if s == 0 else 1 - d.fp_win
        p, q = d.picks[:, s], d.picks[:, 1 - s]
        for i in range(5):
            hero[0] += np.bincount(p[:, i], minlength=n)
            hero[1] += np.bincount(p[:, i], win, n).astype(np.int64)
            for j in range(5):
                for table, r in ((ally, p), (enemy, q)):
                    if table is ally and i == j:
                        continue
                    key = p[:, i] * n + r[:, j]
                    table[0] += np.bincount(key, minlength=n * n).reshape(n, n)
                    table[1] += np.bincount(key, win, n * n).astype(np.int64).reshape(n, n)
    return hero.astype(np.int32), ally.astype(np.int32), enemy.astype(np.int32)


def ban_counts(d):
    """Số lần mỗi tướng nằm ở thẻ ban được, và số lần bị ban sau draft."""
    n = len(d.codes)
    shown, banned = np.zeros(n, np.int32), np.zeros(n, np.int32)
    for s in (0, 1):
        cand, _, _, y = ban_features(d, s)
        shown += np.bincount(cand.ravel(), minlength=n).astype(np.int32)
        banned += np.bincount(cand[np.arange(len(y)), y], minlength=n).astype(np.int32)
    return shown, banned


def step_counts(d):
    """(10, H): số lần mỗi tướng được chọn ở từng số thứ tự pick."""
    return np.stack([np.bincount(d.picks[:, s, j], minlength=len(d.codes)) for s, j in ORDER]).astype(np.int32)


def gear_stats(path=DB, days=GEAR_DAYS):
    """{tướng: n, won, first (số trận có thanh lượt đầu trận cao nhất), sets, artifacts}; sets và artifacts: [[mã, n, won]]."""
    db = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    rows = db.execute('SELECT m.day, m.fp_picks, m.sp_picks, m.fp_win, b.fp, b.sp FROM matches m JOIN builds b USING(seq) '
                      "WHERE m.day >= (SELECT date(max(day), ?) FROM matches)", (f'-{days} days',)).fetchall()
    db.close()
    parts = {text for *_, a, b in rows for side in (a, b) for text in (x.split(':')[1] for x in side.split())}
    small = {s for text in parts if text.count('+') == 2 for s in text.split('+')}        # có 3 set cùng lúc: cả ba là set 2 món
    named = {text: '+'.join(sorted(text.split('+'), key=lambda s: (s in small, s))) for text in parts}     # set 4 món đứng trước
    total = defaultdict(lambda: [0, 0, 0])
    used = {'sets': defaultdict(lambda: defaultdict(lambda: [0, 0])), 'artifacts': defaultdict(lambda: defaultdict(lambda: [0, 0]))}
    for _, fp, sp, fp_win, *gear in rows:
        for picks, text, won in ((fp, gear[0], fp_win), (sp, gear[1], 1 - fp_win)):
            for hero, item in zip(picks.split(), text.split()):
                artifact, sets, bar = item.split(':')
                if item == '::':                  # tướng bị ban, không ra trận
                    continue
                t = total[hero]
                t[0], t[1], t[2] = t[0] + 1, t[1] + won, t[2] + (bar == '100')
                for kind, code in (('sets', named[sets]), ('artifacts', artifact)):
                    if code:
                        c = used[kind][hero][code]
                        c[0], c[1] = c[0] + 1, c[1] + won
    top = lambda table: [[code, *c] for code, c in sorted(table.items(), key=lambda x: -x[1][0])[:GEAR_TOP]]
    return {'matches': len(rows), 'days': [min(r[0] for r in rows)[:10], max(r[0] for r in rows)[:10]] if rows else [],
            'heroes': {h: {'n': t[0], 'won': t[1], 'first': t[2], 'sets': top(used['sets'][h]), 'artifacts': top(used['artifacts'][h])}
                       for h, t in sorted(total.items())}}


def save_gear(path=GEAR, db=DB):
    out = gear_stats(db)
    with open(path + '.part', 'w', encoding='utf-8') as f:
        json.dump(out, f)
    os.replace(path + '.part', path)
    return out['matches']


# ---------------------------------------------------------------- thứ tự gợi ý
def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def pick_order(share, gain):
    """share: xác suất được chọn; gain: điểm thắng (logit) của từng tướng. Trả về (điểm xếp hạng, gain so với trung bình)."""
    gain = gain - (share * gain).sum(-1, keepdims=True)
    score = np.log(np.maximum(share, 1e-12)) + PICK_WIN_WEIGHT * np.log(sigmoid(gain))
    return np.where(share >= MIN_SHARE, score, -np.inf), gain


def pair_order(joint, gain):
    """Như pick_order, cho ma trận (tướng, tướng) của lượt chọn hai tướng."""
    half = np.triu(np.ones(joint.shape, bool), 1)
    gain = gain - (joint * gain)[half].sum() / joint[half].sum()
    return np.where(half, np.log(np.maximum(joint, 1e-12)) + PICK_WIN_WEIGHT * np.log(sigmoid(gain)), -np.inf), gain


def ban_order(share, win):
    return np.log(np.maximum(share, 1e-12)) + BAN_WIN_WEIGHT * np.log(win)


# ---------------------------------------------------------------- đánh giá
def hit_rates(logits, y, ks):
    rank = (logits > logits[np.arange(len(y)), y][:, None]).sum(1)
    return [float((rank < k).mean()) for k in ks]


def auc(z, y):
    order = np.argsort(z, kind='stable')
    rank = np.empty(len(z))
    rank[order] = np.arange(1, len(z) + 1)
    pos = y > 0.5
    return float((rank[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum()))


def eval_pick(w, v, test, ks=(1, 3, 5, 10)):
    """Đúng thứ tự người dùng thấy. Trả về tỉ lệ trúng theo lượt, và tỉ lệ thắng khi pick thật là gợi ý số 1 / ngoài top 5."""
    rows, first, outside = [], [], []
    for step in range(10):
        side = ORDER[step][0]
        z, y = pick_logits(w, test, step)
        gain = np.tile(v['hero'], (len(test), 1))
        if 'grade' in v:
            gain += np.where((test.grade[:, side] >= 0)[:, None], v['grade'][np.maximum(test.grade[:, side], 0)], v['grade_any'])
        if 'rule' in v and len(v['rule']):
            gain += v['rule'][np.maximum(test.rule, 0)] * (test.rule >= 0)[:, None]
        for s, j in ORDER[:step]:
            gain += v['ally'][test.picks[:, s, j]] if s == side else -v['enemy'][test.picks[:, s, j]]
        score, _ = pick_order(_softmax(z), gain)
        rows.append(hit_rates(score, y, ks))
        rank = (score > score[np.arange(len(y)), y][:, None]).sum(1)
        win = test.fp_win if side == 0 else 1 - test.fp_win
        first.append(win[rank == 0])
        outside.append(win[rank >= 5])
    return np.array(rows), [float(np.concatenate(x).mean()) for x in (first, outside)]


def popularity_logits(train, test, step):
    """Mốc so: tướng hay được chọn nhất ở đúng số thứ tự pick này, bỏ tướng không còn chọn được."""
    _, y0, _ = pick_inputs(train, step, len(train.codes))
    _, y, gone = pick_inputs(test, step, len(test.codes))
    z = np.tile(np.bincount(y0, train.weight(PICK_DAYS), len(train.codes)), (len(test), 1)).astype(np.float32)
    _mask_gone(z, gone)
    return z, y


def exact_state_logits(train, test, step, least=20):
    """Mốc so kiểu lọc chính xác: các trận cũ có đúng những tướng đã pick của hai bên; dưới `least` trận thì dùng độ phổ biến."""
    side, slot = ORDER[step]
    key = lambda d: [(frozenset(d.picks[i, side, j] for s, j in ORDER[:step] if s == side),
                      frozenset(d.picks[i, 1 - side, j] for s, j in ORDER[:step] if s != side)) for i in range(len(d))]
    table = {}
    for k, h in zip(key(train), train.picks[:, side, slot]):
        table.setdefault(k, []).append(h)
    z, y = popularity_logits(train, test, step)
    used = 0
    for i, k in enumerate(key(test)):
        got = table.get(k, ())
        if len(got) >= least:
            used += 1
            z[i] = np.where(z[i] < -1e8, z[i], z[i] * 1e-9 + np.bincount(got, minlength=z.shape[1]))
    return z, y, used / len(test)


def eval_value(v, d, after_ban):
    z = value_logit(v, d, after_ban)
    p = 1 / (1 + np.exp(-z))
    y = d.fp_win
    return {'accuracy': float(((p > 0.5) == (y > 0.5)).mean()), 'auc': auc(z, y),
            'logloss': float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))}


def eval_ban_order(m, v, test):
    """Thứ tự gợi ý ban: tỉ lệ trùng với thẻ bị ban thật, và tỉ lệ thắng của bên ra tay khi trùng / không trùng."""
    share = [_softmax(ban_logits(m, s, *ban_features(test, s)[:3])) for s in (0, 1)]
    answer = [ban_features(test, s)[3] for s in (0, 1)]
    win = np.zeros((2, len(test), 4))
    for i, a in enumerate(BANNABLE):
        for j, b in enumerate(BANNABLE):
            d = test.take(slice(None))
            d.banned = np.tile(np.array([a, b], np.int32), (len(test), 1))
            p = sigmoid(value_logit(v, d, True))
            win[0, :, i] += share[1][:, j] * (1 - p)
            win[1, :, j] += share[0][:, i] * p
    same = np.concatenate([ban_order(share[s], win[s]).argmax(1) == answer[s] for s in (0, 1)])
    won = np.concatenate([1 - test.fp_win, test.fp_win])
    return {'first_suggestion_was_the_real_ban': float(same.mean()), 'win_rate_when_same': float(won[same].mean()),
            'win_rate_when_different': float(won[~same].mean())}


def eval_ban(m, train, test):
    """Tỉ lệ đoán trúng thẻ bị ban trong 4 thẻ. Mốc so: thẻ hay bị ban nhất theo vị trí; tướng có tỉ lệ bị ban cao nhất."""
    shown, banned = ban_counts(train)
    rate = (banned + 5) / (shown + 20)
    out = {}
    for s, name in ((0, 'first_pick_team_banned'), (1, 'second_pick_team_banned')):
        cand, team, other, y = ban_features(test, s)
        slot = np.bincount(ban_features(train, s)[3], minlength=4).argmax()
        z = ban_logits(m, s, cand, team, other)
        out[name] = {'model_top1': hit_rates(z, y, (1,))[0], 'model_top2': hit_rates(z, y, (2,))[0],
                     'hero_rate_top1': hit_rates(rate[cand], y, (1,))[0], 'slot_top1': float((y == slot).mean())}
    return out


def eval_preban(rates, test, k=4):
    top = np.argsort(-rates, axis=1)[:, :k]
    return {name: float(np.isin(test.prebans[:, s], top[s]).mean()) for s, name in ((0, 'first_pick'), (1, 'second_pick'))}


def eval_pairs(train, test):
    """Cặp tướng thật của lượt 2 tướng có trong 3 cặp gợi ý không. Mốc so: 3 cặp ghép từ 3 gợi ý đơn đầu bảng."""
    from advisor import PAIR_TURNS, Advisor
    with tempfile.TemporaryDirectory() as folder:
        save_model(train, os.path.join(folder, 'model.npz'))
        a = Advisor(os.path.join(folder, 'model.npz'))
    code = lambda ids: [train.codes[i] for i in ids]
    hits = {'suggested_pairs': [], 'from_single_suggestions': []}
    for i in range(len(test)):
        pre = code(test.prebans[i].ravel())
        for role, slot in PAIR_TURNS:
            step = ORDER.index((role, slot))
            theirs = code(test.picks[i, 1 - role, j] for s, j in ORDER[:step] if s != role)
            state = role, code(test.picks[i, role, :slot]), theirs, pre
            real = set(code(test.picks[i, role, slot:slot + 2]))
            single = [r['hero'] for r in a.picks(*state, k=3, only_owned=False)]
            hits['suggested_pairs'].append(real in [set(p['heroes']) for p in a.pairs(*state, only_owned=False)])
            hits['from_single_suggestions'].append(real <= set(single))
    turn = ['{}/{}'.format(n + 1, n + 2) for n in (ORDER.index(t) for t in PAIR_TURNS)]
    return {name: {'all': round(float(np.mean(h)), 4),
                   **{t: round(float(np.mean(h[n::len(turn)])), 4) for n, t in enumerate(turn)}} for name, h in hits.items()}


def evaluate(train, test, log=print):
    res = {'train_matches': len(train), 'test_matches': len(test), 'test_days': [str(test.day.min()), str(test.day.max())]}
    w = fit_pick(train)
    ks = (1, 3, 5, 10)
    v5, v4 = fit_value(train, False), fit_value(train, True)
    model, followed = eval_pick(w, v5, test, ks)
    pop = np.array([hit_rates(*popularity_logits(train, test, s), ks) for s in range(10)])
    exact, used = [], []
    for s in range(10):
        z, y, share = exact_state_logits(train, test, s)
        exact.append(hit_rates(z, y, ks))
        used.append(share)
    exact = np.array(exact)
    res['pick'] = {name: {f'top{k}': round(float(a[:, i].mean()), 4) for i, k in enumerate(ks)}
                   for name, a in (('model', model), ('popularity', pop), ('exact_state', exact))}
    res['pick_top5_by_number'] = {str(s + 1): {'model': round(model[s, 2], 4), 'popularity': round(pop[s, 2], 4),
                                               'exact_state': round(exact[s, 2], 4), 'exact_state_used': round(used[s], 4)}
                                  for s in range(10)}
    res['pick_win_rate'] = {'real_pick_was_first_suggestion': followed[0], 'real_pick_outside_top5': followed[1]}
    new = test.take(~np.isin(test.players, train.players).all(1))         # có người chơi chưa gặp trong phần học
    res['matches_with_a_new_player'] = len(new)
    res['pick_top5_with_a_new_player'] = round(float(eval_pick(w, v5, new)[0][:, 2].mean()), 4)
    for name, after, v in (('value_5v5', False, v5), ('value_4v4', True, v4)):
        res[name] = eval_value(v, test, after)
        res[name + '_with_a_new_player'] = eval_value(v, new, after)
        res[name + '_heroes_only'] = eval_value(fit_value(train, after, {**VALUE_L2, 'ally': 0, 'enemy': 0, 'grade': 0, 'rule': 0}),
                                                test, after)
    res['first_pick_win_rate'] = float(test.fp_win.mean())
    unknown = test.take(slice(None))                                    # người dùng không chọn hạng
    unknown.grade = np.full_like(test.grade, -1)
    res['pick_without_grades'] = {f'top{k}': round(float(eval_pick(w, v5, unknown, ks)[0][:, i].mean()), 4) for i, k in enumerate(ks)}
    res['value_5v5_without_grades'] = eval_value(v5, unknown, False)
    res['pick_top5_by_grade'] = {}
    for g, name in enumerate(GRADES):                                   # hạng của bên pick trước
        part = test.take(test.grade[:, 0] == g)
        if len(part) >= 300:
            res['pick_top5_by_grade'][name] = {'matches': len(part), 'model': round(float(eval_pick(w, v5, part)[0][:, 2].mean()), 4),
                                               'without_grades': round(float(eval_pick(w, v5, unknown.take(test.grade[:, 0] == g))[0][:, 2].mean()), 4)}
    ban = fit_ban(train)
    res['final_ban'] = {**eval_ban(ban, train, test), **eval_ban_order(ban, v4, test)}
    res['preban_in_top4'] = eval_preban(preban_rates(train), test)
    res['real_pair_in_3_pairs'] = eval_pairs(train, test)
    log(json.dumps(res, indent=1))
    return res


def evaluate_rules(data, log=print):
    """Luật Warfare: chấm trên một nửa số trận có luật (xen kẽ theo thứ tự trận), học trên mọi trận còn lại; so với cùng
    mô hình không biết luật (rules rỗng). Các trận có luật dồn vào vài ngày đầu tháng 11 (cuối mùa ss21), nên không chia
    theo ngày như --evaluate được: phần học sẽ chỉ còn vài nghìn trận. Ghi tỉ lệ trúng top 5 và độ chính xác đoán thắng."""
    cut = np.zeros(len(data), bool)
    cut[np.flatnonzero(data.rule >= 0)[1::2]] = True
    train, test = data.take(~cut), data.take(cut)
    res = {'train_matches': len(train), 'test_matches': len(test), 'rules': {r: int((test.rule == i).sum()) for i, r in enumerate(data.rules)}}
    for name, tr, te in (('with_rules', train, test), ('without_rules', _without_rules(train), _without_rules(test))):
        w, v5 = fit_pick(tr), fit_value(tr, False)
        res[name] = {'pick_top5': round(float(eval_pick(w, v5, te)[0][:, 2].mean()), 4), 'value_5v5': eval_value(v5, te, False)}
    log(json.dumps(res, indent=1))
    return res


def _without_rules(d):
    out = d.take(slice(None))
    out.rules, out.rule = [], np.full_like(d.rule, -1)
    return out


def save_model(d, path=MODEL):
    out = {'codes': np.array(d.codes), 'matches': len(d), 'days': np.array([str(d.day.min()), str(d.day.max())]),
           'grades': np.array(GRADES), 'rules': np.array(d.rules, dtype='U64'),
           'pick': fit_pick(d).astype(np.float16), 'preban': preban_rates(d)}
    for name, after in (('v5', False), ('v4', True)):
        for k, v in fit_value(d, after).items():
            out[f'{name}_{k}'] = v
    for k, v in fit_ban(d).items():
        out[f'ban_{k}'] = v
    out['n_hero'], out['n_ally'], out['n_enemy'] = counts(d)
    out['n_bannable'], out['n_banned'] = ban_counts(d)
    out['n_step'] = step_counts(d)
    with open(path + '.part', 'wb') as f:
        np.savez_compressed(f, **out)
    os.replace(path + '.part', path)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument('--evaluate', action='store_true')
    ap.add_argument('--evaluate-rules', action='store_true')
    a = ap.parse_args()
    start, data = time.time(), load()
    if len(data) < MIN_MATCHES:
        sys.exit(f'Only {len(data)} matches, at least {MIN_MATCHES} are needed. The current data is kept.')
    print(f'{len(data)} matches, {data.day.min()} to {data.day.max()}')
    if a.evaluate_rules:
        evaluate_rules(data)
    elif a.evaluate:
        cut = data.day >= np.datetime64(TEST_FROM)
        result = evaluate(data.take(~cut), data.take(cut))
        with open(os.path.join(DATA, 'data', 'evaluation.json'), 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=1)
    else:
        save_model(data)
        print(f'saved {os.path.relpath(MODEL, DATA)}, gear of {save_gear()} matches')
        print(f'saved {os.path.relpath(speed.SPEED, DATA)}, {speed.save_table(DB)} hero pairs')
    print(f'{time.time() - start:.0f} s')
