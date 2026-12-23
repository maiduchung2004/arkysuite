"""Gợi ý pick, pre-ban và ban sau draft từ data/model.npz (train.py tạo ra).

Gợi ý là thống kê từ trận của người chơi hạng cao, không phải dự báo thắng thua. Mỗi gợi ý kèm số trận để biết tin tới đâu.

    python advisor.py --first --me "Frieren" --opp "Rinak, Amiki" --prebans "Lisette, Notos"     # mình pick trước
    python advisor.py --second --opp "Frieren" --prebans "Lisette, Notos"  # mình pick sau
    python advisor.py --first --me "5 tướng" --opp "5 tướng"               # đủ 10 tướng: gợi ý ban sau draft

Chỉ gợi ý tướng có trong owned.txt (mỗi dòng một tên tiếng Anh; giao diện tự ghi file này). Không có file hoặc file rỗng
thì gợi ý mọi tướng.
"""
import argparse
import json
import os
import sys

import numpy as np

import art
import record
import stove
from i18n import t
from speed import head_to_head
from tracker import GUARD, SIDES, Draft, other
from train import BANNABLE, GRADES as GRADES, MIN_SHARE, MODEL, ORDER, _softmax, ban_order, pair_order, pick_order, sigmoid

OWNED = os.path.join(stove.DATA, 'owned.txt')
FIRST, SECOND = 0, 1
MIN_PAIR = 30
MIN_DETAIL = 100
MIN_FIRST = 30
SUGGESTIONS, MATES = 5, 3
WORTH, HIGH_THREAT, OFTEN_FIRST = 0.01, 0.05, 0.5
REPLY_POOL = 30
PAIR_POOL, PAIR_MATES = 12, 4
ELEMENTS = {'fire': 'Fire', 'ice': 'Ice', 'wind': 'Earth', 'light': 'Light', 'dark': 'Dark'}
ROLES = {'knight': 'Knight', 'warrior': 'Warrior', 'assassin': 'Thief', 'ranger': 'Ranger', 'mage': 'Mage', 'manauser': 'Soul Weaver'}
PAIR_TURNS = [(role, slot) for (role, slot), (after, _) in zip(ORDER, ORDER[1:]) if role == after]
MIN_PAIR_SHARE = 0.001
STALE = 2.0
BAN_SETTLE = 3.0


class Advisor:
    def __init__(self, path=MODEL, owned=None):
        with np.load(path) as f:
            self.m = {k: f[k] for k in f.files}
        self.codes = [str(c) for c in self.m['codes']]
        self.ix = {c: i for i, c in enumerate(self.codes)}
        self.info = art.hero_info()
        self.names = {c: h['name'] for c, h in self.info.items()}
        self.n = len(self.codes)
        self.w = np.asarray(self.m['pick'], dtype=np.float32)
        self.grades = [str(g) for g in self.m.get('grades', ())]
        self.rules = [str(r) for r in self.m.get('rules', ())]
        self.grade, self.rule = {'me': None, 'opp': None}, None
        self.ban_rate = (self.m['n_banned'] + 5) / (self.m['n_bannable'] + 20)
        self.set_owned(owned)
        n, pairs = self.m['n_hero'][0].astype(np.float64), self.m['n_ally'][0].astype(np.float64)
        self._mean_value = {k: (n / max(n.sum(), 1), float((self.m[k + 'ally'] * pairs).sum() / max(pairs.sum(), 1)))
                            for k in ('v5_', 'v4_')}
        self._win_level = {k: float((self.m[k + 'hero'] + self.m.get(k + 'grade_any', 0)) @ self._mean_value[k][0])
                           for k in ('v5_', 'v4_')}
        try:
            with open(os.path.join(os.path.dirname(path), 'gear.json'), encoding='utf-8') as f:
                self.gear = json.load(f)
        except (OSError, ValueError):
            self.gear = {'matches': 0, 'days': [], 'heroes': {}}
        self.set_record(None)
        self.set_speeds(None)

    def set_record(self, summary):
        """Thành tích của chính người chơi (record.summary, None khi chưa nạp), mỗi tướng một cặp (số trận thắng, số trận ra sân).
        mine: tướng của mình; hard: tướng đối thủ mình hay thua, tức thua quá nửa và kém mức chung như màu đỏ ở tab Thành tích."""
        s = summary or {'heroes': [], 'opponents': []}
        self.mine = {h['hero']: (h['won'], h['fought']) for h in s['heroes'] if h['fought']}
        self.hard = {h['hero']: (h['won'], h['fought']) for h in s['opponents']
                     if 2 * h['won'] < h['fought'] and record.verdict(h['won'], h['fought'], s['won'] / s['games']) < 0}

    def set_speeds(self, table):
        """Bảng so thanh lượt đầu trận (speed.load_table); None khi chưa nạp hoặc chưa có dữ liệu."""
        self.speeds = table or {'pairs': {}}

    def set_owned(self, codes):
        """Tướng mình có; None hoặc rỗng = mọi tướng."""
        self.owned = np.full(self.n, not codes)
        self.owned[self._ids(codes or ())] = True

    def set_context(self, me=None, opp=None, rule=None):
        """Hạng của mình, của đối thủ (train.GRADES) và luật Warfare của trận (mã luật); None, hoặc giá trị mô hình chưa học,
        = không rõ / không có luật."""
        self.grade = {side: self.grades.index(g) if g in self.grades else None for side, g in (('me', me), ('opp', opp))}
        self.rule = self.rules.index(rule) if rule in self.rules else None

    def _hero_value(self, k, grade):
        """Giá trị thắng (logit) của từng tướng trong mô hình k ('v5_' / 'v4_'), ở hạng `grade` và luật đang chọn."""
        v = self.m[k + 'hero']
        if grade is not None and k + 'grade' in self.m:
            v = v + self.m[k + 'grade'][grade]
        elif k + 'grade_any' in self.m:
            v = v + self.m[k + 'grade_any']
        if self.rule is not None and k + 'rule' in self.m:
            v = v + self.m[k + 'rule'][self.rule]
        return v

    def name(self, code):
        return self.names.get(code, code)

    def _ids(self, codes):
        """Bỏ ô trống và tướng mới chưa có trong dữ liệu."""
        return [self.ix[c] for c in codes if c in self.ix]

    def _logits(self, role, mine, theirs, prebans, n_mine, grade=None):
        step, extra = ORDER.index((role, n_mine)), 10 + 3 * self.n
        rows = [step] + [10 + a for a in mine] + [10 + self.n + e for e in theirs] + [10 + 2 * self.n + p for p in set(prebans)]
        if grade is not None and len(self.w) > extra:
            rows.append(extra + grade)
        if self.rule is not None and len(self.w) > extra + len(self.grades):
            rows.append(extra + len(self.grades) + self.rule)
        z = self.w[rows].sum(0)
        z[mine + theirs + prebans] = -np.inf
        return z

    def _shares(self, role, mine, theirs, prebans, n_mine, grade=None):
        return _softmax(self._logits(role, mine, theirs, prebans, n_mine, grade))

    def _strength(self, mine, theirs, grade=None):
        """Điểm thắng (logit) của từng tướng khi đi cùng `mine` và gặp `theirs`, ở hạng `grade` của bên chọn."""
        return self._hero_value('v5_', grade) + self.m['v5_ally'][:, mine].sum(1) + self.m['v5_enemy'][:, theirs].sum(1)

    def picks(self, role, mine, theirs, prebans=(), k=SUGGESTIONS, only_owned=True, grade=None, _pre=None):
        """Gợi ý cho thẻ kế tiếp của bên `role` (hạng `grade`: chỉ số trong self.grades hoặc None). mine, theirs theo thứ tự
        pick, None = thẻ chưa đọc được. Mỗi mục: hero, share, win_change, ban_rate, matches, reasons."""
        n_mine = len(mine)
        if n_mine >= 5:
            return []
        if _pre is None:
            mine, theirs, prebans = self._ids(mine), self._ids(theirs), self._ids(prebans)
            share = self._shares(role, mine, theirs, prebans, n_mine, grade)
            strength = self._strength(mine, theirs, grade)
            score, gain = pick_order(share, strength)
        else:
            mine, theirs, share, score, gain = _pre
        if only_owned:
            score = np.where(self.owned, score, -np.inf)
        means = {base + o: float((share * self.w[base + o]).sum())
                 for others, base in ((mine, 10), (theirs, 10 + self.n)) for o in others}
        out = []
        for h in np.argsort(-score)[:k]:
            if score[h] == -np.inf:
                break
            out.append({'hero': self.codes[h], 'share': float(share[h]), 'win_change': float(sigmoid(gain[h]) - 0.5),
                        'ban_rate': float(self.ban_rate[h]),
                        'matches': int(self.m['n_hero'][0, h]), 'own': self.mine.get(self.codes[h]),
                        'reasons': self._reasons(h, share, mine, theirs, means)})
        return out

    def replies(self, role, mine, theirs, prebans=(), k=3, only_owned=True, grade=None, opp_grade=None):
        """Đang lượt đối thủ: tướng mà người chơi giỏi ở bên `role` hay pick tiếp theo, tính trung bình trên các thẻ đối thủ có thể
        chọn trước đó (một hoặc hai thẻ, mỗi khả năng nặng theo xác suất của nó). Ước tính theo lựa chọn, không phải khả năng thắng.
        Mỗi mục: hero, share (trên mọi tướng, không riêng tướng mình có). [] khi đối thủ không còn thẻ nào trước lượt kế của mình."""
        n_mine, n_theirs = len(mine), len(theirs)
        if n_mine >= 5:
            return []
        unknown = sum(side != role and slot >= n_theirs for side, slot in ORDER[:ORDER.index((role, n_mine))])
        if not unknown:
            return []
        mine, theirs, prebans = self._ids(mine), self._ids(theirs), self._ids(prebans)
        first = self._shares(1 - role, theirs, mine, prebans, n_theirs, opp_grade)
        likely = np.argsort(-first)[:REPLY_POOL]
        if unknown == 1:
            turns, weight = likely[:, None], first[likely]
        else:
            z = self._logits(1 - role, theirs, mine, prebans, n_theirs + 1, opp_grade) + self.w[10 + likely]
            z[np.arange(len(likely)), likely] = -np.inf
            joint = first[likely][:, None] * _softmax(z)[:, likely]
            a, b = np.triu_indices(len(likely), 1)
            turns, weight = np.stack([likely[a], likely[b]], 1), (joint + joint.T)[a, b]
        z = self._logits(role, mine, theirs, prebans, n_mine, grade) + self.w[10 + self.n + turns].sum(1)
        z[np.arange(len(turns))[:, None], turns] = -np.inf
        share = weight @ _softmax(z) / weight.sum()
        order = np.argsort(-np.where(self.owned, share, 0) if only_owned else -share)[:k]
        return [{'hero': self.codes[h], 'share': float(share[h])} for h in order
                if share[h] >= MIN_SHARE and (self.owned[h] or not only_owned)]

    def partners(self, hero, gone, k=MATES):
        """Tướng mình có làm tăng khả năng thắng nhiều nhất khi đi cùng `hero` (ít nhất WORTH, từ MIN_PAIR trận đi cùng); gone: các
        tướng không còn chọn được."""
        if hero not in self.ix:
            return []
        h = self.ix[hero]
        lift = sigmoid(self.m['v5_ally'][:, h]) - 0.5
        fits = self.owned & (self.m['n_ally'][0, :, h] >= MIN_PAIR) & (lift >= WORTH)
        fits[self._ids(gone)] = fits[h] = False
        return [self.codes[o] for o in np.argsort(-np.where(fits, lift, -1))[:k] if fits[o]]

    def pairs(self, role, mine, theirs, prebans=(), k=3, only_owned=True, grade=None, _pre=None):
        """Gợi ý cặp cho hai thẻ kế tiếp của bên `role`; [] nếu lượt này chỉ chọn một tướng hoặc đang ở tướng thứ hai.
        Mỗi mục: heroes theo thứ tự thẻ, share, win_change, guard = tướng ở thẻ 3 (không bị ban được) hoặc None."""
        table = self._pair_table(role, mine, theirs, prebans, only_owned, grade, _pre)
        return self._top_pairs(table, k) if table else []

    def _pair_table(self, role, mine, theirs, prebans, only_owned, grade, _pre):
        """Điểm của mọi cặp đáng xét cho _top_pairs; None nếu lượt này không chọn hai tướng."""
        n_mine = len(mine)
        if n_mine >= 5 or (role, n_mine) not in PAIR_TURNS:
            return None
        if _pre is None:
            mine, theirs, prebans = self._ids(mine), self._ids(theirs), self._ids(prebans)
            z1, strength = self._logits(role, mine, theirs, prebans, n_mine, grade), self._strength(mine, theirs, grade)
            first = _softmax(z1)
            score, _ = pick_order(first, strength)
        else:
            mine, theirs, prebans, z1, strength, first, score = _pre
        z2 = self._logits(role, mine, theirs, prebans, n_mine + 1, grade)

        def second(heroes):
            """Xác suất chọn tướng thứ hai (cột) khi tướng thứ nhất là `heroes` (dòng)."""
            z = z2 + self.w[10 + heroes]
            z[np.arange(len(heroes)), heroes] = -np.inf
            return _softmax(z)
        restricted = only_owned and not bool(self.owned.all())
        allowed = self.owned if restricted else np.ones(self.n, bool)
        p0 = np.argsort(-score)[:PAIR_POOL]
        p0 = p0[score[p0] > -np.inf]
        if restricted:
            p1 = np.argsort(-np.where(allowed, score, -np.inf))[:PAIR_POOL]
            p1 = p1[score[p1] > -np.inf]
            mates = [np.argsort(-second(p0), 1)[:, :PAIR_MATES].ravel(),
                     np.argsort(-np.where(allowed, second(p1), 0), 1)[:, :PAIR_MATES].ravel()]
            c = np.unique(np.concatenate([p0, p1, *mates]))
        else:
            mates = np.argsort(-second(p0), 1)[:, :PAIR_MATES].ravel()
            c = np.unique(np.concatenate([p0, mates]))
        c = c[z1[c] > -np.inf]
        joint = first[c][:, None] * second(c)[:, c]
        joint = joint + joint.T
        score, gain = pair_order(joint, strength[c][:, None] + strength[c] + self.m['v5_ally'][np.ix_(c, c)])
        if restricted:
            score[~allowed[c]] = score[:, ~allowed[c]] = -np.inf
        return c, joint, score, gain, first, n_mine

    def _top_pairs(self, table, k, with_hero=None):
        """k cặp đứng đầu của _pair_table; with_hero: chỉ xét các cặp có tướng này."""
        c, joint, score, gain, first, n_mine = table
        if with_hero is not None:
            has = c == self.ix[with_hero]
            score = np.where(has | has[:, None], score, -np.inf)
        out, slots = [], (n_mine, n_mine + 1)
        for flat in np.argsort(-score, axis=None)[:k]:
            i, j = np.unravel_index(flat, score.shape)
            if score[i, j] == -np.inf or joint[i, j] < MIN_PAIR_SHARE:
                break
            a, b = sorted((c[i], c[j]), key=lambda h: -(self.ban_rate[h] if GUARD in slots else first[h]))
            if slots[1] == GUARD:
                a, b = b, a
            guard = {slots[0]: a, slots[1]: b}.get(GUARD)
            out.append({'heroes': (self.codes[a], self.codes[b]), 'share': float(joint[i, j]),
                        'win_change': float(sigmoid(gain[i, j]) - 0.5), 'guard': None if guard is None else self.codes[guard]})
        return out

    def _reasons(self, h, share, mine, theirs, means=None):
        """Tối đa 2 cặp đẩy tướng này lên nhiều nhất: (with|against, tướng kia, số trận, tỉ lệ thắng)."""
        found = []
        for kind, others, base, table in (('with', mine, 10, 'n_ally'), ('against', theirs, 10 + self.n, 'n_enemy')):
            for o in others:
                mean = means[base + o] if means is not None else float((share * self.w[base + o]).sum())
                push = self.w[base + o, h] - mean
                n, won = (int(x) for x in self.m[table][:, h, o])
                if push > 0.1 and n >= MIN_PAIR:
                    found.append((float(push), kind, self.codes[o], n, won / n))
        return [f[1:] for f in sorted(found, reverse=True)[:2]]

    def _ban_share(self, side, team, other):
        """Xác suất từng thẻ ban được của đội `team` (bên `side`) bị đối phương ban."""
        z = np.array([self.m['ban_hero'][team[i]] + self.m['ban_slot'][side][j]
                      + sum(self.m['ban_team'][team[i], t] for t in team if t != team[i])
                      + self.m['ban_other'][team[i], other].sum() for j, i in enumerate(BANNABLE)])
        p = np.exp(z - z.max())
        return p / p.sum()

    def _ban_odds(self, role, a, b):
        """(xác suất từng thẻ ban được của đối thủ bị ban, của mình bị ban, khả năng thắng 4 đấu 4 của từng cặp lựa chọn đó)."""
        return (self._ban_share(1 - role, b, a), self._ban_share(role, a, b),
                np.array([[self._win4(role, a, b, i, j) for j in BANNABLE] for i in BANNABLE]))

    def bans(self, role, mine, theirs):
        """Đủ 10 tướng: (gợi ý ban thẻ đối thủ, nguy cơ từng thẻ của mình bị ban). None nếu thiếu tướng."""
        a, b = self._ids(mine), self._ids(theirs)
        if len(a) != 5 or len(b) != 5:
            return None
        share, risk, table = self._ban_odds(role, a, b)
        win = table @ risk
        order = np.argsort(-ban_order(share, win))
        return ([{'hero': theirs[BANNABLE[i]], 'share': float(share[i]), 'win_change': float(win[i] - (share * win).sum()),
                  'win': float(win[i]), 'matches': int(self.m['n_hero'][0, b[BANNABLE[i]]]),
                  'reason': self._ban_reason(b[BANNABLE[i]], a)} for i in order],
                [{'hero': mine[BANNABLE[i]], 'risk': float(risk[i]), 'matches': int(self.m['n_hero'][0, a[BANNABLE[i]]])}
                 for i in np.argsort(-risk)])

    def win_before_bans(self, role, mine, theirs, banned=(None, None)):
        """Khả năng thắng 4 đấu 4 khi đủ 10 tướng mà chưa biết hết hai thẻ bị ban (banned như ở win()): trung bình theo khả năng bị ban
        của từng thẻ, nên khớp với số của từng lựa chọn trong bans(). None nếu thiếu tướng."""
        a, b = self._ids(mine), self._ids(theirs)
        if len(a) != 5 or len(b) != 5:
            return None
        share, risk, table = self._ban_odds(role, a, b)
        risk, share = (odds if card is None else np.equal(BANNABLE, card).astype(float) for odds, card in zip((risk, share), banned))
        return float(share @ table @ risk)

    def _ban_reason(self, h, mine):
        """Một lý do ngắn để ban tướng đối thủ `h`: ('counters', tướng của mình bị khắc nặng nhất) hoặc ('first', tỉ lệ đi trước);
        None nếu không có gì nổi bật."""
        harm, victim = max(((float(sigmoid(self.m['v4_enemy'][h, o]) - 0.5), o) for o in mine if self.m['n_enemy'][0, h, o] >= MIN_PAIR),
                           default=(0.0, None))
        first = self.first_rate(self.codes[h])
        if harm < 2 * WORTH and first is not None and first >= OFTEN_FIRST:
            return 'first', first
        return ('counters', self.codes[victim]) if harm >= WORTH else None

    def _win4(self, role, a, b, ban_b, ban_a):
        a, b = [h for i, h in enumerate(a) if i != ban_a], [h for i, h in enumerate(b) if i != ban_b]
        m = self.m
        z = m['v4_hero'][a].sum() - m['v4_hero'][b].sum() + m['v4_enemy'][np.ix_(a, b)].sum()
        z += (m['v4_ally'][np.ix_(a, a)].sum() - m['v4_ally'][np.ix_(b, b)].sum()) / 2
        return sigmoid(z + (m['v4_bias'] if role == FIRST else -m['v4_bias']))

    def win(self, role, mine, theirs, banned=(None, None), grades=(None, None)):
        """Khả năng thắng (0-1) của bên `role` theo các tướng đã có trên bàn, theo thứ tự thẻ (None = thẻ chưa đọc được); chỉ
        tính tướng, không tính trình độ người chơi hay trang bị. banned = (thẻ bị ban của bên role, của bên kia): đủ 10 tướng
        và biết cả hai thẻ bị ban thì tính 4 đấu 4. grades = (hạng của bên role, của bên kia), chỉ số hoặc None; luật Warfare
        theo set_context. None nếu chưa có tướng nào trong dữ liệu.

        Mô hình chỉ học trên bàn đủ tướng, nơi một hằng số cộng vào mọi tướng (hay mọi cặp đồng đội) tự triệt tiêu, nên mức
        chung của chúng không được học: tướng hay được chọn có giá trị trung bình khoảng +0,11. Trừ đi trung bình theo số lần
        được chọn để bên đang có nhiều tướng hơn không được cộng sẵn (như điền thẻ trống bằng một tướng trung bình); bàn đủ
        tướng không đổi."""
        four = None not in banned and len(mine) == len(theirs) == 5 and None not in [*mine, *theirs]
        if four:
            mine = [h for i, h in enumerate(mine) if i != banned[0]]
            theirs = [h for i, h in enumerate(theirs) if i != banned[1]]
        a, b = (np.array(self._ids(h for h in team if h), int) for team in (mine, theirs))
        if not len(a) and not len(b):
            return None
        m, k = self.m, 'v4_' if four else 'v5_'
        _, ally = self._mean_value[k]
        level = self._win_level[k]
        z = m[k + 'enemy'][np.ix_(a, b)].sum() - level * (len(a) - len(b))
        for team, grade, sign in ((a, grades[0], 1), (b, grades[1], -1)):
            z += sign * self._hero_value(k, grade)[team].sum()
        z += (m[k + 'ally'][np.ix_(a, a)].sum() - m[k + 'ally'][np.ix_(b, b)].sum()) / 2
        z -= ally * (len(a) * (len(a) - 1) - len(b) * (len(b) - 1)) / 2
        return float(sigmoid(z + (m[k + 'bias'] if role == FIRST else -m[k + 'bias'])))

    def first_rate(self, code):
        """Tỉ lệ trận tướng này có thanh lượt đầu trận cao nhất (đi trước) trong dữ liệu trang bị (gear.json, 30 ngày gần
        nhất); None nếu ít hơn MIN_FIRST trận."""
        g = self.gear['heroes'].get(code)
        return g['first'] / g['n'] if g and g['n'] >= MIN_FIRST else None

    def prebans(self, k=6, side=None):
        """Tướng người chơi hạng cao hay pre-ban nhất: hero, first / second = tỉ lệ khi pick trước / sau, lost_to = (số trận thắng,
        số trận gặp) nếu là tướng mình hay thua. side: bên pick trước nếu đã biết; khi đó chỉ xếp theo tỉ lệ của phía mình."""
        rate = self.m['preban']
        order = rate.max(0) if side is None else rate[FIRST if side == 'me' else SECOND]
        return [{'hero': self.codes[h], 'first': float(rate[FIRST][h]), 'second': float(rate[SECOND][h]),
                 'lost_to': self.hard.get(self.codes[h])} for h in np.argsort(-order)[:k]]

    def order(self, theirs, mine):
        """Tướng đối thủ thường đi trước hay sau tướng của mình: (khoá chữ, tỉ lệ trận hoặc None, số trận). None nếu chưa đủ MIN_PAIR
        trận có cả hai."""
        got = head_to_head(self.speeds, mine, theirs)
        n = got['n']
        if n < MIN_PAIR:
            return None
        for key, ahead in (('moves_before', got['b_ahead']), ('moves_after', got['a_ahead'])):
            if 2 * ahead > n:
                return key, ahead / n, n
        return 'moves_even', None, n

    def gear_of(self, code):
        """Trang bị hay dùng của một tướng: matches, first (tỉ lệ đi trước), sets, artifacts; None nếu chưa có dữ liệu."""
        g = self.gear['heroes'].get(code)
        return {'matches': g['n'], 'first': g['first'] / g['n'], **{
            kind: [{'code': x, 'share': c / g['n'], 'win_rate': w / c} for x, c, w in g[kind] if c >= 0.01 * g['n']]
            for kind in ('sets', 'artifacts')}} if g else None

    def opponent(self, code, mine):
        """Điều cần biết về một tướng đối thủ còn lại trước khi vào trận. order: theo thứ tự của `mine`. sets, artifacts: rỗng khi có ít
        hơn MIN_PAIR trận."""
        gear = self.gear_of(code)
        known = gear and gear['matches'] >= MIN_PAIR
        return {'hero': code, 'matches': gear['matches'] if gear else 0, 'first': self.first_rate(code),
                'order': [self.order(code, hero) for hero in mine],
                **{kind: gear[kind][:2] if known else [] for kind in ('sets', 'artifacts')}}

    def details(self, code):
        """Mọi điều đã biết về một tướng, cho cửa sổ chi tiết. None nếu tướng chưa có trong dữ liệu."""
        if code not in self.ix or not self.m['n_hero'][0, self.ix[code]]:
            return None
        h, m, info = self.ix[code], self.m, self.info.get(code, {})
        n, won = (int(x) for x in m['n_hero'][:, h])
        steps = m['n_step'][:, h]

        def partners(effect, table, sign):
            games, wins = m[table][:, h]
            order = [o for o in np.argsort(-sign * effect) if games[o] >= MIN_DETAIL and sign * effect[o] > 0][:5]
            return [{'hero': self.codes[o], 'win_change': float(sigmoid(effect[o]) - 0.5), 'matches': int(games[o]),
                     'win_rate': float(wins[o] / games[o])} for o in order]
        return {'hero': code, 'element': ELEMENTS.get(info.get('element'), ''), 'role': ROLES.get(info.get('role'), ''),
                'matches': n, 'pick_rate': n / int(m['matches']), 'win_rate': won / n, 'ban_rate': float(self.ban_rate[h]),
                'preban': [float(x) for x in m['preban'][:, h]], 'steps': [float(x) for x in steps / steps.sum()],
                'gear': self.gear_of(code), 'own': self.mine.get(code),
                'with': partners(m['v5_ally'][h], 'n_ally', 1), 'good': partners(m['v5_enemy'][h], 'n_enemy', 1),
                'bad': partners(m['v5_enemy'][h], 'n_enemy', -1)}


def next_turn(d):
    """(bên, thẻ 0-4, số thứ tự pick 1-10) của lượt kế tiếp; None khi đủ 10 thẻ hoặc chưa biết bên nào pick trước."""
    if d.first_pick is None:
        return None
    sides = (d.first_pick, other(d.first_pick))
    used = {s: max((i + 1 for i, h in enumerate(d.picks[s]) if h), default=0) for s in SIDES}
    turns = [(sides[role], slot, no) for no, (role, slot) in enumerate(ORDER, 1) if used[sides[role]] <= slot]
    if not turns:
        return None
    now = {'my_turn': 'me', 'opp_turn': 'opp'}.get(d.stage)
    if now and turns[0][0] != now and d.last - d.changed > STALE:
        return next((t for t in turns if t[0] == now), turns[0])
    return turns[0]


def win_chance(adviser, d):
    """Khả năng thắng của mình theo bàn `d`; None khi chưa biết ai pick trước hoặc chưa có tướng nào."""
    if d.first_pick is None:
        return None
    board = FIRST if d.first_pick == 'me' else SECOND, d.picks['me'], d.picks['opp'], (d.banned['me'], d.banned['opp'])
    expected = adviser.win_before_bans(*board) if None in board[3] else None
    return adviser.win(*board, (adviser.grade['me'], adviser.grade['opp'])) if expected is None else expected


def unread(d):
    """Các thẻ pick đáng lẽ đã có tướng mà chưa biết là ai: [(bên, thẻ, số thứ tự pick)] theo thứ tự pick."""
    if d.first_pick is None:
        return []
    turn, sides = next_turn(d), (d.first_pick, other(d.first_pick))
    cards = [(sides[role], slot, no) for no, (role, slot) in enumerate(ORDER, 1)]
    known = [no for side, slot, no in cards if d.picks[side][slot]]
    done = 10 if turn is None or d.stage in ('ban', 'ready') else max([turn[2] - 1, *known])
    return [(side, slot, no) for side, slot, no in cards[:done] if d.picks[side][slot] is None]


def finished(d):
    """Draft đã qua phần ban: game đang ở màn xếp đội hình, hoặc bàn đủ tướng và biết cả hai tướng bị ban."""
    return d.stage == 'ready' or (None not in d.banned.values() and all(d.picks[s][4] for s in SIDES))


def _prepare(adviser, d):
    """view() của màn Chuẩn bị vào trận; chưa biết đủ hai tướng bị ban thì chỉ có lời nhắc và các thẻ để đánh dấu. Game mất khoảng 1 giây
    mới làm mờ hai tướng bị ban, nên BAN_SETTLE giây đầu của màn xếp đội hình chưa hỏi."""
    v = {'kind': 'prepare', 'title': t('prepare_title'), 'lead': '', 'note': t('reading'), 'rows': [], 'mine': []}
    if None in d.banned.values():
        if d.last - d.stage_since < BAN_SETTLE:
            return v
        return {**v, 'note': t('note_ban_unread'), 'bans': [(s, d.banned[s], [(i, d.picks[s][i]) for i in BANNABLE]) for s in SIDES]}
    left = {s: [h for i, h in enumerate(d.picks[s]) if i != d.banned[s]] for s in SIDES}
    mine = [h for h in left['me'] if h]
    rows = sorted((adviser.opponent(h, mine) for h in left['opp'] if h), key=lambda r: -(r['first'] or 0))
    return {**v, 'lead': t('prepare_lead'), 'note': t('note_unknown') if None in left['me'] + left['opp'] else '', 'rows': rows, 'mine': mine}


def view(adviser, d):
    """Nên hiện gì cho trận `d` (tracker.Draft hoặc None): dict kind, title, lead (một câu nói cách đọc bảng, có thể rỗng), note
    (điều cần chú ý của lượt này), rows; kind 'ban' có thêm risk; 'prepare' có thêm mine = các tướng của mình ra trận, hoặc
    bans = [(bên, thẻ bị ban hoặc None, [(thẻ ban được, tướng hoặc None)])] khi chưa biết đủ hai tướng bị ban và chưa có rows; hai kind pick
    có thêm pairs (rỗng nếu lượt này chỉ chọn một tướng) và mates = các tướng nên pick cùng nhau, tiêu đề mates_title: ở tướng đầu
    của lượt mình pick hai tướng là các cặp hợp nhất có gợi ý số 1 (theo thứ tự thẻ), ở tướng thứ hai là các tướng hợp nhất với
    tướng vừa pick; 'opp_pick' có thêm replies (Advisor.replies).

    kind: 'preban' | 'pick' (lượt mình) | 'opp_pick' (lượt đối thủ) | 'ban' | 'prepare' (draft xong) | 'wait'.
    """
    prebans = [h for s in SIDES for h in d.prebans[s] if h] if d else []
    n_picks = sum(d.count(s) for s in SIDES) if d else 0
    upcoming = d is not None and d.upcoming
    if upcoming or (not n_picks and not prebans and (d is None or d.stage is None)):
        side = d.first_pick if upcoming else None
        lead = t('preban_note' if side is None else 'preban_note_first' if side == 'me' else 'preban_note_second')
        return {'kind': 'preban', 'title': t('preban_title'), 'rows': adviser.prebans(side=side), 'lead': lead, 'note': ''}
    unknown = dict.fromkeys(h for s in SIDES for h in (*d.prebans[s], *d.picks[s]) if h and h not in adviser.ix)
    no_stats = t('note_no_stats', names=', '.join(adviser.name(h) for h in unknown)) if unknown else ''
    if n_picks and finished(d):
        return _prepare(adviser, d)
    if d.first_pick is None:
        return {'kind': 'wait', 'title': t('reading'), 'lead': '', 'note': no_stats, 'rows': []}
    role = FIRST if d.first_pick == 'me' else SECOND
    turn = next_turn(d)
    if turn is None:
        got = adviser.bans(role, d.picks['me'], d.picks['opp']) if n_picks == 10 else None
        if got is None:
            note = no_stats if n_picks == 10 else (t('note_unknown') + ' ' + no_stats).strip()
            return {'kind': 'wait', 'title': t('final_ban'), 'rows': [], 'lead': '', 'note': note}
        return {'kind': 'ban', 'title': t('final_ban'), 'lead': t('note_ban'), 'note': no_stats,
                'rows': got[0], 'risk': got[1]}
    side, slot, no = turn
    cards = {s: d.picks[s][:max((i + 1 for i, h in enumerate(d.picks[s]) if h), default=0)] for s in SIDES}
    mine = side == 'me'
    r, m_cards, o_cards, g_side = (role if mine else 1 - role), cards[side], cards[other(side)], adviser.grade[side]
    mates, mates_title = [], ''
    if len(m_cards) < 5:
        m_id, o_id, p_id = adviser._ids(m_cards), adviser._ids(o_cards), adviser._ids(prebans)
        z1 = adviser._logits(r, m_id, o_id, p_id, len(m_cards), g_side)
        strength = adviser._strength(m_id, o_id, g_side)
        share = _softmax(z1)
        score, gain = pick_order(share, strength)
        rows = adviser.picks(r, m_cards, o_cards, prebans, only_owned=mine, grade=g_side, _pre=(m_id, o_id, share, score, gain))
        table = adviser._pair_table(r, m_cards, o_cards, prebans, mine, g_side, (m_id, o_id, p_id, z1, strength, share, score))
        pairs = adviser._top_pairs(table, 3) if table else []
        if mine and table and rows:
            mates = [p['heroes'] for p in adviser._top_pairs(table, MATES, rows[0]['hero'])]
            mates_title = t('mates_of', name=adviser.name(rows[0]['hero']))
        elif mine and len(m_cards) == slot and (r, slot - 1) in PAIR_TURNS:
            mates = [(hero,) for hero in adviser.partners(m_cards[-1], [*m_cards, *o_cards, *prebans])]
            mates_title = t('best_with', name=adviser.name(m_cards[-1]))
    else:
        pairs, rows = [], []
    replies = [] if mine else adviser.replies(role, cards['me'], cards['opp'], prebans, grade=adviser.grade['me'], opp_grade=adviser.grade['opp'])
    notes = []
    missing_prebans = any(h is None for s in SIDES for h in d.prebans[s])
    if None in cards['me'] + cards['opp'] or (d.stage and sum(len(c) for c in cards.values()) < no - 1):
        notes.append(t('note_unknown'))
    if missing_prebans:
        notes.append(t('note_prebans_missing' if d.stage in ('my_turn', 'opp_turn') else 'note_prebans'))
    if slot == GUARD and mine:
        notes.append(t('note_guard'))
    if not rows:
        notes.append(t('note_none_mine') if mine else t('note_no_data'))
    if no_stats:
        notes.append(no_stats)
    who = 'me' if mine else 'opp'
    title = t(f'turn_{who}_two', no=no, after=no + 1) if (r, slot) in PAIR_TURNS else t(f'turn_{who}_one', no=no)
    lead = (t('order_line') if mine else t('note_opp')) if rows else ''
    return {'kind': 'pick' if mine else 'opp_pick', 'title': title, 'lead': lead, 'note': ' '.join(notes), 'rows': rows,
            'pairs': pairs, 'mates': mates, 'mates_title': mates_title, 'replies': replies, 'warn_prebans': bool(missing_prebans)}


def sample_key(matches):
    """Khoá chữ của nhãn độ tin cậy cho một tướng có `matches` trận; '' khi đủ trận để không phải ghi gì."""
    return 'sample_none' if matches < MIN_PAIR else 'sample_low' if matches < MIN_DETAIL else ''


def threat_key(win_change):
    """Khoá chữ: một tướng đối thủ có thể pick đáng ngại tới mức nào, theo phần khả năng thắng đối thủ được thêm so với lựa chọn trung
    bình của họ ở lượt này (đã tính các tướng trên bàn của mình)."""
    return 'threat_high' if win_change >= HIGH_THREAT else 'threat_medium' if win_change >= WORTH else 'threat_low'


def ban_reason(adviser, row):
    """Lý do ngắn của một gợi ý ban; '' nếu không có."""
    if not row['reason']:
        return ''
    kind, value = row['reason']
    return t('counters', name=adviser.name(value)) if kind == 'counters' else t('often_first')


def count_text(n):
    return f'{n / 1000:.0f}k' if n >= 10000 else f'{n / 1000:.1f}k' if n >= 1000 else str(n)


def reason_text(adviser, row):
    return ' · '.join(t('reason_with' if kind == 'with' else 'reason_vs', name=adviser.name(o), rate=f'{won:.0%}', count=count_text(n))
                      for kind, o, n, won in row['reasons'])


def top_reason(adviser, row):
    """Lý do mạnh nhất của một gợi ý, gọn cho một dòng của bảng; '' nếu không có."""
    if not row['reasons']:
        return ''
    kind, o, _, _ = row['reasons'][0]
    return t('fits_with' if kind == 'with' else 'fits_against', name=adviser.name(o))


def lines(adviser, v):
    """Nội dung của view() dạng chữ, cho console."""
    out = [' - '.join(x for x in (v['title'], v['lead'], v['note']) if x)]
    for r in v['rows']:
        name = f"  {adviser.name(r['hero']):<28}"
        if v['kind'] == 'preban':
            out.append(f"{name} picking first {r['first']:4.0%}  second {r['second']:4.0%}")
        elif v['kind'] == 'ban':
            why = ban_reason(adviser, r)
            out.append(f"{name} banned {r['share']:4.0%}  win chance after it {r['win']:4.0%}" + (f'  ({why})' if why else ''))
        elif v['kind'] == 'prepare':
            order = [f"{t(got[0])} {adviser.name(mine)}" + (f' {got[1]:.0%}' if got[1] else '')
                     for mine, got in zip(v['mine'], r['order']) if got]
            gear = [f"{x['code']} {x['share']:.0%}" for kind in ('sets', 'artifacts') for x in r[kind]]
            out.append(f"{name} {', '.join(order + gear) or t('sample_none')}")
        else:
            why = reason_text(adviser, r)
            effect = f"win {r['win_change'] * 100:+5.1f}" if v['kind'] == 'pick' else f"threat {t(threat_key(r['win_change']))}"
            out.append(f"{name} picked {r['share']:4.0%}  {effect}  ban risk {r['ban_rate']:3.0%}  "
                       f"{count_text(r['matches'])} matches" + (f'  ({why})' if why else ''))
    if v.get('replies'):
        out.append(f"  {t('replies_title')}: " + ', '.join(adviser.name(r['hero']) for r in v['replies']))
    for p in v.get('pairs', ()):
        a, b = (adviser.name(h) + (' (card 3)' if h == p['guard'] else '') for h in p['heroes'])
        out.append(f"  pair: {a} + {b}  picked {p['share']:.1%}  win {p['win_change'] * 100:+.1f}")
    if v.get('risk'):
        rates = ['(not enough matches)' if sample_key(r['matches']) == 'sample_none' else f"{r['risk']:.0%}" for r in v['risk']]
        out.append('  Your heroes at risk: ' + ', '.join(f"{adviser.name(r['hero'])} {rate}" for r, rate in zip(v['risk'], rates)))
    return out


def find_codes(texts, names):
    """Tên tiếng Anh (không phân biệt hoa thường, được viết thiếu nếu chỉ khớp một tướng) -> code."""
    low = {n.lower(): c for c, n in names.items()}
    out = []
    for text in texts:
        t = text.strip().lower()
        if not t:
            continue
        hits = [low[t]] if t in low else [c for n, c in low.items() if t in n]
        if len(hits) != 1:
            raise ValueError(f'{text.strip()!r}: ' + (', '.join(sorted(names[c] for c in hits)[:8]) if hits else 'no such hero'))
        out.append(hits[0])
    return out


def read_owned(names, path=OWNED):
    """Danh sách code trong owned.txt, None nếu chưa có file. Dòng không nhận ra thì báo lỗi, không bỏ qua lặng lẽ."""
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8-sig') as f:
        lines = [x.strip() for x in f if x.strip() and not x.startswith('#')]
    return find_codes(lines, names)


def write_owned(codes, names, path=OWNED):
    with open(path + '.part', 'w', encoding='utf-8') as f:
        f.write('# Heroes you own, one English name per line. An empty list means every hero is suggested.\n')
        f.writelines(n + '\n' for n in sorted({names[c] for c in codes}, key=str.lower))
    os.replace(path + '.part', path)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    who = ap.add_mutually_exclusive_group()
    who.add_argument('--first', action='store_true', help='you pick first (default)')
    who.add_argument('--second', action='store_true', help='you pick second')
    for x in ('me', 'opp', 'prebans'):
        ap.add_argument('--' + x, default='', help='hero names in pick order, separated by commas')
    args = ap.parse_args()
    hero_names = art.hero_names()
    try:
        me, opp, pre = (find_codes(getattr(args, x).split(','), hero_names) for x in ('me', 'opp', 'prebans'))
        adv = Advisor(owned=read_owned(hero_names))
    except ValueError as e:
        sys.exit(str(e))
    draft = Draft(0)
    draft.correct('first_pick', 'opp' if args.second else 'me')
    for team, codes in (('me', me), ('opp', opp)):
        for n, hero in enumerate(codes[:5]):
            draft.correct(('pick', team, n), hero)
    for n, hero in enumerate(pre[:4]):
        draft.correct(('preban', SIDES[n // 2], n % 2), hero)
    print(f"{int(adv.m['matches'])} matches, {adv.m['days'][0]} to {adv.m['days'][1]}")
    print('\n'.join(lines(adv, view(adv, draft))))
