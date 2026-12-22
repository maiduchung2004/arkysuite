"""Ghép các lần đọc màn hình (vision.DraftVision.read) thành một trận draft.

Thứ tự pick của World Arena: 1-2-2-2-2-1 (bên pick trước đi lượt 1, 3, 5). Vị trí thẻ cho biết lượt, nên chỉ cần biết
bên nào pick trước là ra số thứ tự pick 1-10. Thẻ thứ 3 mỗi bên không thể bị ban.
"""
from collections import Counter

TURNS = (('first', 1), ('second', 2), ('first', 2), ('second', 2), ('first', 2), ('second', 1))
PICK_NO = {'first': (1, 4, 5, 8, 9), 'second': (2, 3, 6, 7, 10)}
GUARD = 2
SIDES = ('me', 'opp')

CONFIRM = 2
REPLACE = 4
TURN_SETTLE = 0.75
END_AFTER = 12.0


def other(side):
    return 'opp' if side == 'me' else 'me'


def first_picker(turn, n_me, n_opp):
    """Bên pick trước suy từ lượt đang đi và số thẻ đã chốt; None nếu cả hai khả năng đều hợp lý."""
    ok = []
    for first in SIDES:
        n = {'first': n_me if first == 'me' else n_opp, 'second': n_opp if first == 'me' else n_me}
        done = {'first': 0, 'second': 0}
        for role, size in TURNS:
            owner = first if role == 'first' else other(first)
            rest = 'second' if role == 'first' else 'first'
            if owner == turn and n[rest] == done[rest] and done[role] <= n[role] <= done[role] + size:
                ok.append(first)
                break
            done[role] += size
    return ok[0] if len(ok) == 1 else None


class Draft:
    def __init__(self, t):
        self.start = self.last = t
        self.picks = {s: [None] * 5 for s in SIDES}
        self.held = {s: [None] * 5 for s in SIDES}
        self.banned = dict.fromkeys(SIDES)
        self.stage = None
        self.changed = t
        self.folder = None
        self.fixed = {}
        self._run = {}
        self._wait = None
        self._first = Counter()
        self._first_confirmed = None
        self._empty_first = None
        self._first_seen = set()
        self._prebans = [Counter() for _ in range(4)]

    @property
    def first_pick(self):
        if manual := self.fixed.get('first_pick'):
            return manual
        if self._first_confirmed:
            return self._first_confirmed
        top = self._first.most_common(2)
        if not top or (len(top) > 1 and top[0][1] == top[1][1]):
            return None
        return top[0][0]

    @property
    def read_prebans(self):
        return [c.most_common(1)[0][0] if c else None for c in self._prebans]

    @property
    def prebans(self):
        got = [self.fixed.get(('preban', SIDES[i // 2], i % 2), hero) for i, hero in enumerate(self.read_prebans)]
        return {'me': got[:2], 'opp': got[2:]}

    def correct(self, key, value):
        """Sửa tay một ô; value None = bỏ sửa và để máy đọc lại.

        key: ('pick', bên, thẻ) | ('preban', bên, 0-1) | ('banned', bên) | 'first_pick'.
        """
        if value is None:
            self.fixed.pop(key, None)
        else:
            self.fixed[key] = value
        if key[0] == 'pick':
            _, side, i = key
            self.picks[side][i] = value
            self._run.pop(('card', side, i), None)
            if value is None and self.banned[side] == i:
                self.correct(('banned', side), None)
        elif key[0] == 'banned':
            self.banned[key[1]] = value
            self._run.pop(('ban', key[1], 0), None)

    def count(self, side):
        return sum(h is not None for h in self.picks[side])

    def complete(self):
        return all(self.count(s) == 5 and self.banned[s] is not None for s in SIDES) and self.first_pick is not None

    def pick_no(self, side, i):
        """Số thứ tự pick 1-10 của thẻ i, None nếu chưa biết bên nào pick trước."""
        if self.first_pick is None:
            return None
        return PICK_NO['first' if side == self.first_pick else 'second'][i]

    def to_dict(self):
        order = {}
        for s in SIDES:
            for i, hero in enumerate(self.picks[s]):
                no = self.pick_no(s, i)
                if hero and no:
                    order[no] = {'no': no, 'side': s, 'hero': hero}
        return {'first_pick': self.first_pick, 'prebans': self.prebans, 'picks': {s: list(self.picks[s]) for s in SIDES},
                'order': [order[n] for n in sorted(order)],
                'banned': {s: self.picks[s][i] if (i := self.banned[s]) is not None else None for s in SIDES},
                'corrected': sorted(k if isinstance(k, str) else '.'.join(map(str, k)) for k in self.fixed),
                'complete': self.complete()}


class Tracker:
    """update(t, reading) sau mỗi lần đọc; trả về danh sách sự kiện [(tên, dữ liệu)].

    `known` là các tướng đã nhận, đưa vào lần đọc kế tiếp: vision.read(img, tracker.known).
    """

    def __init__(self):
        self.draft = None
        self._changed = 0
        self._seen = 0

    def update(self, t, reading):
        events = []
        d = self.draft
        if d and t - d.last > END_AFTER:
            events.append(('end', d))
            d = self.draft = None
        drafting = reading and (reading['stage'] in ('my_turn', 'opp_turn') or any(c['hero'] for s in SIDES for c in reading[s]))
        self._seen = self._seen + 1 if drafting else 0
        if reading is None or (d is None and self._seen < CONFIRM):
            if d is not None:
                d._run.pop(('first',), None)
            return events
        stage = reading['stage']
        if d and self._restarted(d, reading):
            events.append(('end', d))
            d = self.draft = None
        if d is None:
            d = self.draft = Draft(t)
            self._changed = 0
            events.append(('start', d))
        d.last = t
        for side in SIDES:
            for i, card in enumerate(reading[side]):
                self._card(d, side, i, card, events)
        waiting = False
        if self._opp_settling(d, stage):
            if not d._wait or d._wait[0] != stage:
                d._wait = (stage, t)
            waiting = t - d._wait[1] < TURN_SETTLE
        else:
            d._wait = None
        if not waiting and stage != d.stage:
            d._wait = None
            d.stage = stage
            events.append(('stage', stage))
        reading_turn = not waiting and stage in ('my_turn', 'opp_turn')
        if not reading_turn:
            d._run.pop(('first',), None)
        if reading_turn:
            self._update_first_pick(d, stage, reading)
            for i, p in enumerate(reading['prebans'] or ()):
                if p['hero']:
                    d._prebans[i][p['hero']] += 1
        elif stage == 'ready':
            for side in SIDES:
                cards = reading[side]
                dark = [i for i, c in enumerate(cards) if (c['dimmed'] or c['state'] == 'dark') and i != GUARD]
                value = dark[0] if len(dark) == 1 else None
                seen = self._same(d, ('ban', side, 0), value)
                if seen >= CONFIRM and value is not None and d.banned[side] != value and ('banned', side) not in d.fixed:
                    d.banned[side] = value
                    d.picks[side][value] = d.picks[side][value] or cards[value]['hero']
                    events.append(('banned', (side, d.picks[side][value])))
        return events

    @property
    def known(self):
        return self.draft.picks if self.draft else None

    def _restarted(self, d, reading):
        """Pre-ban khác hẳn trận đang theo dõi thì là trận mới. Không dựa vào thẻ trống: bảng lọc tướng che cả 10 thẻ."""
        differ = sum(p['hero'] is not None and k is not None and p['hero'] != k
                     for p, k in zip(reading['prebans'] or (), d.read_prebans))
        self._changed = self._changed + 1 if differ >= 2 else 0
        return self._changed >= REPLACE

    @staticmethod
    def _opp_settling(d, stage):
        """Đang từ lượt đối thủ chuyển sang lượt mình hoặc lúc ban, nhưng thẻ đối thủ vừa chọn chưa kịp chốt."""
        if d.stage != 'opp_turn':
            return False
        return (stage == 'my_turn' and d.count('opp') <= d.count('me')) or (stage == 'ban' and d.count('opp') < 5)

    def _update_first_pick(self, d, stage, reading):
        if d._first_confirmed is not None:
            return
        n = {s: d.count(s) for s in SIDES}
        eligible = (
            all(all(d.picks[s][:n[s]]) for s in SIDES)
            and all((c['state'] == 'locked') == (h is not None) for s in SIDES for c, h in zip(reading[s], d.picks[s]))
        )
        if not eligible:
            d._run.pop(('first',), None)
            return
        opening = d._empty_first
        if opening and n[opening] == 1 and n[other(opening)] == 0:
            d._first_confirmed = opening
            return
        turn = 'me' if stage == 'my_turn' else 'opp'
        key = (turn, n['me'], n['opp'])
        if self._same(d, ('first',), key) < CONFIRM or key in d._first_seen:
            return
        if not any(n.values()):
            if opening:
                return
            d._empty_first = turn
        d._first_seen.add(key)
        if first := first_picker(*key):
            d._first[first] += 1

    @staticmethod
    def _same(d, key, value):
        old, n = d._run.get(key, (None, 0))
        d._run[key] = (value, n + 1 if old == value else 1)
        return d._run[key][1]

    def _card(self, d, side, i, card, events):
        d.held[side][i] = card['hero'] if card['state'] == 'held' else None
        hero = card['hero'] if card['state'] == 'locked' else None
        n = self._same(d, ('card', side, i), hero)
        now = d.picks[side][i]
        if hero is None or hero == now or n < (CONFIRM if now is None else REPLACE) or ('pick', side, i) in d.fixed:
            return
        d.picks[side][i] = hero
        d.changed = d.last
        events.append(('pick', (side, i, hero)))
