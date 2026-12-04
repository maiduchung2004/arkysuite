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
from tracker import GUARD, SIDES, Draft, other
from train import BANNABLE, MODEL, ORDER, ban_order, pair_order, pick_order, sigmoid

OWNED = os.path.join(os.environ.get('ARKYSUITE_DATA') or os.path.dirname(os.path.abspath(__file__)), 'owned.txt')
FIRST, SECOND = 0, 1
MIN_PAIR = 30              # số trận tối thiểu để nêu một cặp tướng làm lý do
MIN_DETAIL = 100           # và để vào danh sách hợp / khắc chế ở thẻ chi tiết
PAIR_POOL, PAIR_MATES = 12, 4      # gợi ý cặp: xét chừng này tướng đầu, mỗi tướng thêm chừng này bạn ghép
ELEMENTS = {'fire': 'Fire', 'ice': 'Ice', 'wind': 'Earth', 'light': 'Light', 'dark': 'Dark'}
ROLES = {'knight': 'Knight', 'warrior': 'Warrior', 'assassin': 'Thief', 'ranger': 'Ranger', 'mage': 'Mage', 'manauser': 'Soul Weaver'}
PAIR_TURNS = [(role, slot) for (role, slot), (after, _) in zip(ORDER, ORDER[1:]) if role == after]      # thẻ đầu của lượt 2 tướng
MIN_PAIR_SHARE = 0.001     # không nêu cặp mà dưới 0,1 % người chơi hạng cao chọn
STALE = 2.0                # giây: sau pick gần nhất chừng này thì tin chữ báo lượt trên màn hình hơn số thẻ đọc được


class Advisor:
    def __init__(self, path=MODEL, owned=None):
        with np.load(path) as f:
            self.m = {k: f[k] for k in f.files}
        self.codes = [str(c) for c in self.m['codes']]
        self.ix = {c: i for i, c in enumerate(self.codes)}
        self.info = art.hero_info()
        self.names = {c: h['name'] for c, h in self.info.items()}
        self.n = len(self.codes)
        self.w = self.m['pick'].astype(np.float32)
        self.ban_rate = (self.m['n_banned'] + 5) / (self.m['n_bannable'] + 20)
        self.set_owned(owned)
        try:
            with open(os.path.join(os.path.dirname(path), 'gear.json'), encoding='utf-8') as f:
                self.gear = json.load(f)
        except (OSError, ValueError):
            self.gear = {'matches': 0, 'days': [], 'heroes': {}}

    def set_owned(self, codes):
        """Tướng mình có; None hoặc rỗng = mọi tướng."""
        self.owned = np.full(self.n, not codes)
        self.owned[self._ids(codes or ())] = True

    def name(self, code):
        return self.names.get(code, code)

    def _ids(self, codes):
        """Bỏ ô trống và tướng mới chưa có trong dữ liệu."""
        return [self.ix[c] for c in codes if c in self.ix]

    # ------------------------------------------------------------ pick
    def _logits(self, role, mine, theirs, prebans, n_mine):
        step = ORDER.index((role, n_mine))
        rows = [step] + [10 + a for a in mine] + [10 + self.n + e for e in theirs] + [10 + 2 * self.n + p for p in set(prebans)]
        z = self.w[rows].sum(0)
        z[mine + theirs + prebans] = -np.inf
        return z

    def _shares(self, role, mine, theirs, prebans, n_mine):
        return _softmax(self._logits(role, mine, theirs, prebans, n_mine))

    def _strength(self, mine, theirs):
        """Điểm thắng (logit) của từng tướng khi đi cùng `mine` và gặp `theirs`."""
        return self.m['v5_hero'] + self.m['v5_ally'][:, mine].sum(1) + self.m['v5_enemy'][:, theirs].sum(1)

    def picks(self, role, mine, theirs, prebans=(), k=6, only_owned=True):
        """Gợi ý cho thẻ kế tiếp của bên `role`. mine, theirs theo thứ tự pick, None = thẻ chưa đọc được.
        Mỗi mục: hero, share, win_change, ban_rate, matches, reasons."""
        n_mine = len(mine)
        if n_mine >= 5:
            return []
        mine, theirs, prebans = self._ids(mine), self._ids(theirs), self._ids(prebans)
        share = self._shares(role, mine, theirs, prebans, n_mine)
        # gain so với lựa chọn trung bình của người chơi hạng cao ở thế này
        score, gain = pick_order(share, self._strength(mine, theirs))
        if only_owned:
            score = np.where(self.owned, score, -np.inf)
        out = []
        for h in np.argsort(-score)[:k]:
            if score[h] == -np.inf:
                break
            out.append({'hero': self.codes[h], 'share': float(share[h]), 'win_change': float(sigmoid(gain[h]) - 0.5),
                        'ban_rate': float(self.ban_rate[h]),
                        'matches': int(self.m['n_hero'][0, h]), 'reasons': self._reasons(h, share, mine, theirs)})
        return out

    def pairs(self, role, mine, theirs, prebans=(), k=3, only_owned=True):
        """Gợi ý cặp cho hai thẻ kế tiếp của bên `role`; [] nếu lượt này chỉ chọn một tướng hoặc đang ở tướng thứ hai.
        Mỗi mục: heroes theo thứ tự thẻ, share, win_change, guard = tướng ở thẻ 3 (không bị ban được) hoặc None."""
        n_mine = len(mine)
        if n_mine >= 5 or (role, n_mine) not in PAIR_TURNS:
            return []
        mine, theirs, prebans = self._ids(mine), self._ids(theirs), self._ids(prebans)
        z1, strength = self._logits(role, mine, theirs, prebans, n_mine), self._strength(mine, theirs)
        z2 = self._logits(role, mine, theirs, prebans, n_mine + 1)
        first, (score, _) = _softmax(z1), pick_order(_softmax(z1), strength)

        def second(heroes):
            """Xác suất chọn tướng thứ hai (cột) khi tướng thứ nhất là `heroes` (dòng)."""
            z = z2 + self.w[10 + heroes]
            z[np.arange(len(heroes)), heroes] = -np.inf
            return _softmax(z)
        allowed = self.owned if only_owned else np.ones(self.n, bool)
        pool = [np.argsort(-score)[:PAIR_POOL]]
        pool.append(np.argsort(-np.where(allowed, score, -np.inf))[:PAIR_POOL])
        pool = [h[score[h] > -np.inf] for h in pool]
        mates = [np.argsort(-np.where(ok, second(h), 0), 1)[:, :PAIR_MATES].ravel() for h, ok in zip(pool, (True, allowed))]
        c = np.unique(np.concatenate(pool + mates))
        c = c[z1[c] > -np.inf]
        joint = first[c][:, None] * second(c)[:, c]
        score, gain = pair_order(joint + joint.T, strength[c][:, None] + strength[c] + self.m['v5_ally'][np.ix_(c, c)])
        joint = joint + joint.T
        score[~allowed[c]] = score[:, ~allowed[c]] = -np.inf
        out, slots = [], (n_mine, n_mine + 1)
        for flat in np.argsort(-score, axis=None)[:k]:
            i, j = np.unravel_index(flat, score.shape)
            if score[i, j] == -np.inf or joint[i, j] < MIN_PAIR_SHARE:
                break
            a, b = sorted((c[i], c[j]), key=lambda h: -(self.ban_rate[h] if GUARD in slots else first[h]))
            if slots[1] == GUARD:
                a, b = b, a                       # tướng hay bị ban hơn vào thẻ 3
            guard = {slots[0]: a, slots[1]: b}.get(GUARD)
            out.append({'heroes': (self.codes[a], self.codes[b]), 'share': float(joint[i, j]),
                        'win_change': float(sigmoid(gain[i, j]) - 0.5), 'guard': None if guard is None else self.codes[guard]})
        return out

    def _reasons(self, h, share, mine, theirs):
        """Tối đa 2 cặp đẩy tướng này lên nhiều nhất: (with|against, tướng kia, số trận, tỉ lệ thắng)."""
        found = []
        for kind, others, base, table in (('with', mine, 10, 'n_ally'), ('against', theirs, 10 + self.n, 'n_enemy')):
            for o in others:
                push = self.w[base + o, h] - (share * self.w[base + o]).sum()
                n, won = (int(x) for x in self.m[table][:, h, o])
                if push > 0.1 and n >= MIN_PAIR:
                    found.append((float(push), kind, self.codes[o], n, won / n))
        return [f[1:] for f in sorted(found, reverse=True)[:2]]

    # ------------------------------------------------------------ ban sau draft
    def _ban_share(self, side, team, other):
        """Xác suất từng thẻ ban được của đội `team` (bên `side`) bị đối phương ban."""
        z = np.array([self.m['ban_hero'][team[i]] + self.m['ban_slot'][side][j]
                      + sum(self.m['ban_team'][team[i], t] for t in team if t != team[i])
                      + self.m['ban_other'][team[i], other].sum() for j, i in enumerate(BANNABLE)])
        p = np.exp(z - z.max())
        return p / p.sum()

    def bans(self, role, mine, theirs):
        """Đủ 10 tướng: (gợi ý ban thẻ đối thủ, nguy cơ từng thẻ của mình bị ban). None nếu thiếu tướng."""
        a, b = self._ids(mine), self._ids(theirs)
        if len(a) != 5 or len(b) != 5:
            return None
        share, risk = self._ban_share(1 - role, b, a), self._ban_share(role, a, b)
        win = np.array([sum(r * self._win4(role, a, b, i, j) for j, r in zip(BANNABLE, risk)) for i in BANNABLE])
        order = np.argsort(-ban_order(share, win))
        return ([{'hero': theirs[BANNABLE[i]], 'share': float(share[i]), 'win_change': float(win[i] - (share * win).sum())}
                 for i in order],
                [{'hero': mine[BANNABLE[i]], 'risk': float(risk[i])} for i in np.argsort(-risk)])

    def _win4(self, role, a, b, ban_b, ban_a):
        a, b = [h for i, h in enumerate(a) if i != ban_a], [h for i, h in enumerate(b) if i != ban_b]
        m = self.m
        z = m['v4_hero'][a].sum() - m['v4_hero'][b].sum() + m['v4_enemy'][np.ix_(a, b)].sum()
        z += (m['v4_ally'][np.ix_(a, a)].sum() - m['v4_ally'][np.ix_(b, b)].sum()) / 2
        return sigmoid(z + (m['v4_bias'] if role == FIRST else -m['v4_bias']))

    # ------------------------------------------------------------ pre-ban
    def prebans(self, k=6):
        """Tướng người chơi hạng cao hay pre-ban nhất: hero, first / second = tỉ lệ khi pick trước / sau."""
        rate = self.m['preban']
        return [{'hero': self.codes[h], 'first': float(rate[FIRST][h]), 'second': float(rate[SECOND][h])}
                for h in np.argsort(-rate.max(0))[:k]]


    # ------------------------------------------------------------ thẻ chi tiết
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
        g = self.gear['heroes'].get(code)
        gear = {'matches': g['n'], 'first': g['first'] / g['n'], **{
            kind: [{'code': x, 'share': c / g['n'], 'win_rate': w / c} for x, c, w in g[kind] if c >= 0.01 * g['n']]
            for kind in ('sets', 'artifacts')}} if g else None
        return {'hero': code, 'element': ELEMENTS.get(info.get('element'), ''), 'role': ROLES.get(info.get('role'), ''),
                'matches': n, 'pick_rate': n / int(m['matches']), 'win_rate': won / n, 'ban_rate': float(self.ban_rate[h]),
                'preban': [float(x) for x in m['preban'][:, h]], 'steps': [float(x) for x in steps / steps.sum()], 'gear': gear,
                'with': partners(m['v5_ally'][h], 'n_ally', 1), 'good': partners(m['v5_enemy'][h], 'n_enemy', 1),
                'bad': partners(m['v5_enemy'][h], 'n_enemy', -1)}


def _softmax(z):
    p = np.exp(z - z.max(-1, keepdims=True))
    return p / p.sum(-1, keepdims=True)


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
    if now and turns[0][0] != now and d.last - d.changed > STALE:        # có thẻ bên kia chưa đọc được
        return next((t for t in turns if t[0] == now), turns[0])
    return turns[0]


def view(adviser, d):
    """Nên hiện gì cho trận `d` (tracker.Draft hoặc None): dict kind, title, note, rows; kind 'ban' có thêm risk, hai kind
    pick có thêm pairs (rỗng nếu lượt này chỉ chọn một tướng).

    kind: 'preban' | 'pick' (lượt mình) | 'opp_pick' (lượt đối thủ) | 'ban' | 'wait'.
    """
    prebans = [h for s in SIDES for h in d.prebans[s] if h] if d else []
    n_picks = sum(d.count(s) for s in SIDES) if d else 0
    if not prebans and not n_picks:
        if d is None or d.stage is None:
            return {'kind': 'preban', 'title': 'Pre-ban suggestions', 'rows': adviser.prebans(),
                    'note': 'How often strong players pre-ban each hero.'}
    if d.first_pick is None:
        return {'kind': 'wait', 'title': 'Reading the draft...', 'note': '', 'rows': []}
    role = FIRST if d.first_pick == 'me' else SECOND
    turn = next_turn(d)
    if turn is None:
        got = adviser.bans(role, d.picks['me'], d.picks['opp']) if n_picks == 10 else None
        if got is None:
            return {'kind': 'wait', 'title': 'Final ban', 'rows': [],
                    'note': 'Some cards are not known. Click them to fill them in.'}
        return {'kind': 'ban', 'title': 'Final ban', 'note': 'Opponent heroes, best ban first.', 'rows': got[0], 'risk': got[1]}
    side, slot, no = turn
    cards = {s: d.picks[s][:max((i + 1 for i, h in enumerate(d.picks[s]) if h), default=0)] for s in SIDES}
    mine = side == 'me'
    state = (role if mine else 1 - role, cards[side], cards[other(side)], prebans)
    pairs = adviser.pairs(*state, only_owned=mine)
    rows = adviser.picks(*state, k=4 if pairs else 6, only_owned=mine)
    notes = []
    if None in cards['me'] + cards['opp'] or (d.stage and sum(len(c) for c in cards.values()) < no - 1):
        notes.append('Some cards are not known. Click them to fill them in.')
    if len(prebans) < 2:
        notes.append('Add the pre-bans, the suggestions depend on them.')
    if slot == GUARD and mine:
        notes.append('This card cannot be banned: good for a hero with a high ban risk.')
    if not rows:
        notes.append('None of your heroes fits here. Tick more in My heroes.' if mine else 'No data for this position.')
    return {'kind': 'pick' if mine else 'opp_pick', 'title': f'Your pick #{no}' if mine else f"Opponent's pick #{no}",
            'note': ' '.join(notes) if notes or mine else 'What strong players pick in their place.', 'rows': rows, 'pairs': pairs}


def count_text(n):
    return f'{n / 1000:.0f}k' if n >= 10000 else f'{n / 1000:.1f}k' if n >= 1000 else str(n)


def reason_text(adviser, row):
    return ' · '.join(f"{'with' if kind == 'with' else 'vs'} {adviser.name(o)} {won:.0%} of {count_text(n)}"
                      for kind, o, n, won in row['reasons'])


def lines(adviser, v):
    """Nội dung của view() dạng chữ, cho console."""
    out = [' - '.join(x for x in (v['title'], v['note']) if x)]
    for r in v['rows']:
        name = f"  {adviser.name(r['hero']):<28}"
        if v['kind'] == 'preban':
            out.append(f"{name} picking first {r['first']:4.0%}  second {r['second']:4.0%}")
        elif v['kind'] == 'ban':
            out.append(f"{name} banned {r['share']:4.0%}  win {r['win_change'] * 100:+5.1f}")
        else:
            why = reason_text(adviser, r)
            out.append(f"{name} picked {r['share']:4.0%}  win {r['win_change'] * 100:+5.1f}  ban risk {r['ban_rate']:3.0%}  "
                       f"{count_text(r['matches'])} matches" + (f'  ({why})' if why else ''))
    for p in v.get('pairs', ()):
        a, b = (adviser.name(h) + (' (card 3)' if h == p['guard'] else '') for h in p['heroes'])
        out.append(f"  pair: {a} + {b}  picked {p['share']:.1%}  win {p['win_change'] * 100:+.1f}")
    if v.get('risk'):
        out.append('  Your heroes at risk: ' + ', '.join(f"{adviser.name(r['hero'])} {r['risk']:.0%}" for r in v['risk']))
    return out


# ---------------------------------------------------------------- tên tướng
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
