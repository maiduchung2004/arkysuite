"""World Arena pick order is 1-2-2-2-2-1 and each side's third card cannot be banned.
The turn clock (time_left) counts from the start of the turn; on-screen digits are not read."""
import math
from collections import Counter

TURNS = (('first', 1), ('second', 2), ('first', 2), ('second', 2), ('first', 2), ('second', 1))
PICK_NO = {'first': (1, 4, 5, 8, 9), 'second': (2, 3, 6, 7, 10)}
GUARD = 2
SIDES = ('me', 'opp')

CONFIRM = 2
REPLACE = 4
GUESS_SCORE, GUESS_GAIN = 0.5, 0.3
TURN_SETTLE = 0.75
END_AFTER = 12.0
RESUME_WITHIN = 360.0
MISREAD = 3.5
START_GAP, CLOCK_GAP = 2.0, 3.0
TURN_TIME, LOW_TIME = 30, 10


def other(side):
    return 'opp' if side == 'me' else 'me'


def first_picker(turn, n_me, n_opp):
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


class Turn:
    """stage: text on the game clock; start: None when unsure; seen, waiting: last time this text was read and
    waiting_cards then; called, lit, warned: UI already announced the turn, lit the panel, warned of time."""

    def __init__(self, stage, start, cards):
        self.stage, self.start, self.cards = stage, start, cards
        self.seen = self.waiting = None
        self.called = self.lit = self.warned = False


class Draft:
    """label_first: first picker per the pre-match label, used until the turns tell.
    upcoming: empty board of the coming draft, not yet a match."""

    def __init__(self, t):
        self.start = self.last = t
        self.picks = {s: [None] * 5 for s in SIDES}
        self.held = {s: [None] * 5 for s in SIDES}
        self.banned = dict.fromkeys(SIDES)
        self.seen = {s: [None] * 5 for s in SIDES}
        self.seen_banned = dict.fromkeys(SIDES)
        self.stage = None
        self.changed = self.stage_since = t
        self.turn = None
        self._turns = {}
        self.folder = None
        self.fixed = {}
        self._run = {}
        self._wait = None
        self._first = Counter()
        self._first_confirmed = None
        self._empty_first = None
        self._first_seen = set()
        self._prebans = [Counter() for _ in range(4)]
        self._guesses = {}
        self.label_first = self.rank = None
        self.upcoming = False

    @property
    def first_pick(self):
        return self.fixed.get('first_pick') or self.read_first_pick

    @property
    def read_first_pick(self):
        if self._first_confirmed:
            return self._first_confirmed
        top = self._first.most_common(2)
        if not top or (len(top) > 1 and top[0][1] == top[1][1]):
            return self.label_first
        return top[0][0]

    @property
    def read_prebans(self):
        return [c.most_common(1)[0][0] if c else None for c in self._prebans]

    @property
    def prebans(self):
        got = [self.fixed.get(('preban', SIDES[i // 2], i % 2), hero) for i, hero in enumerate(self.read_prebans)]
        return {'me': got[:2], 'opp': got[2:]}

    def correct(self, key, value):
        """value None removes the manual fix. key: ('pick', side, card) | ('preban', side, 0-1) | ('banned', side)
        | ('not_banned', side, card) | 'first_pick'. ('not_banned', ...) = True stops the machine marking that card
        again, but it still detects a ban on another card."""
        if value is None:
            self.fixed.pop(key, None)
        else:
            self.fixed[key] = value
        if key[0] == 'pick':
            _, side, i = key
            self.picks[side][i] = value
            self._run.pop(('card', side, i), None)
            if value is None:
                self.fixed.pop(('not_banned', side, i), None)
                if self.banned[side] == i:
                    self.correct(('banned', side), None)
        elif key[0] == 'banned':
            self.banned[key[1]] = value
            self.fixed.pop(('not_banned', key[1], value), None)
            self._run.pop(('ban', key[1], 0), None)
        elif key[0] == 'not_banned' and self.banned[key[1]] == key[2]:
            self.correct(('banned', key[1]), None)

    def guess(self, key, cell):
        """An empty slot also yields a closest hero, but its gain is near 0."""
        if cell.get('guess') and cell['score'] >= GUESS_SCORE and cell['gain'] >= GUESS_GAIN:
            self._guesses.setdefault(key, Counter())[cell['guess']] += cell['score']

    def guesses(self, key):
        return [hero for hero, _ in self._guesses.get(key, Counter()).most_common(3)]

    def count(self, side):
        return sum(h is not None for h in self.picks[side])

    def reached(self, side):
        return max((i + 1 for i, h in enumerate(self.picks[side]) if h), default=0)

    def complete(self):
        return all(self.count(s) == 5 and self.banned[s] is not None for s in SIDES) and self.first_pick is not None

    def pick_no(self, side, i):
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
                'read': {'first_pick': self.read_first_pick, 'prebans': self.read_prebans, 'picks': self.seen,
                         'banned': self.seen_banned},
                'complete': self.complete()}


def turn_cards(d):
    """Returns (side, cards 0-4) to pick this turn; None outside a pick turn or when the board fits no turn."""
    side = {'my_turn': 'me', 'opp_turn': 'opp'}.get(d.turn and d.turn.stage)
    if side is None or d.first_pick is None:
        return None
    role, rest = ('first', 'second') if side == d.first_pick else ('second', 'first')
    done = {'first': 0, 'second': 0}
    for owner, size in TURNS:
        if owner == role and done[role] == d.turn.cards:
            return (side, range(done[role], done[role] + size)) if d.reached(other(side)) <= done[rest] else None
        done[owner] += size
    return None


def time_left(d, now):
    """now: same time base as Tracker.update. None when unsure: turn start unseen, turn unknown, or the screen
    unread for more than CLOCK_GAP seconds."""
    turn = d.turn
    if turn is None or turn.start is None or now - d.last > CLOCK_GAP:
        return None
    limit = TURN_TIME
    if turn.stage in ('my_turn', 'opp_turn'):
        cards = turn_cards(d)
        if cards is None:
            return None
        limit *= len(cards[1])
    left = math.ceil(limit - (now - turn.start))
    return min(left, limit) if left >= 0 else None


def time_low(d, left):
    if left is None or left > LOW_TIME or d.turn.stage != 'my_turn':
        return False
    side, cards = turn_cards(d)
    return any(d.picks[side][i] is None for i in cards)


def waiting_cards(d, stage):
    """Must increase between two turns of the same side. None outside pick turns: final ban and formation happen
    once per match."""
    side = {'my_turn': 'opp', 'opp_turn': 'me'}.get(stage)
    return side and d.reached(side)


def same_turn(old, new):
    """Both Drafts must be of the same match (same_match)."""
    if not (old.turn and new.turn and old.turn.stage == new.turn.stage):
        return False
    return waiting_cards(old, old.turn.stage) == waiting_cards(new, new.turn.stage)


def same_match(old, new):
    """Returns True, False or None (not enough read yet). Own two pre-bans are usually identical across matches,
    so they are not enough proof; hand-corrected cells are not compared.
    RESUME_WITHIN: first pick to end of formation never takes longer."""
    if new.start - old.last > RESUME_WITHIN or (all(old.count(s) == 5 for s in SIDES) and new.stage in ('my_turn', 'opp_turn')):
        return False
    prebans = [a == b if a and b else None for a, b in zip(old.read_prebans, new.read_prebans)]
    if prebans.count(False) >= 2:
        return False
    picks = [(old.picks[s][i], new.picks[s][i]) for s in SIDES for i in range(5)
             if old.picks[s][i] and not {('pick', s, i)} & {*old.fixed, *new.fixed}]
    if any(now and now != before for before, now in picks):
        return False
    read = all(now for _, now in picks) if picks else True in prebans[2:]
    return True if read and False not in prebans else None


class Tracker:
    """update(t, reading) returns events [(name, data)].
    Pass `known` (heroes already recognised) into the next read: vision.read(img, tracker.known)."""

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
        seen, d.last = d.last, t
        for side in SIDES:
            for i, card in enumerate(reading[side]):
                self._card(d, side, i, card, events)
        if stage == d.stage:
            d._wait = None
        elif not d._wait or d._wait[0] != stage:
            d._wait = (stage, t, (seen + t) / 2 if d.stage and t - seen <= START_GAP else None)
        waiting = self._opp_settling(d, stage) and t - d._wait[1] < TURN_SETTLE
        if not waiting and stage != d.stage:
            self._next_turn(d, stage, d._wait[2], d._wait[1])
            d._wait = None
            d.stage, d.stage_since = stage, t
            events.append(('stage', stage))
        if stage == d.stage:
            d.turn.seen, d.turn.waiting = t, waiting_cards(d, stage)
        reading_turn = not waiting and stage in ('my_turn', 'opp_turn')
        if not reading_turn:
            d._run.pop(('first',), None)
        if reading_turn:
            self._update_first_pick(d, stage, reading)
            for i, p in enumerate(reading['prebans'] or ()):
                if p['hero']:
                    d._prebans[i][p['hero']] += 1
                elif not d._prebans[i]:
                    d.guess(('preban', SIDES[i // 2], i % 2), p)
        elif stage == 'ready':
            for side in SIDES:
                cards = reading[side]
                dark = [i for i, c in enumerate(cards) if (c['dimmed'] or c['state'] == 'dark') and i != GUARD]
                self._see_ban(d, side, dark, cards)
                dark = [i for i in dark if ('not_banned', side, i) not in d.fixed]
                value = dark[0] if len(dark) == 1 else None
                seen = self._same(d, ('ban', side, 0), value)
                if seen >= CONFIRM and value is not None and d.banned[side] != value and ('banned', side) not in d.fixed:
                    d.banned[side] = value
                    d.picks[side][value] = d.picks[side][value] or cards[value]['hero']
                    events.append(('banned', (side, d.picks[side][value])))
        return events

    @staticmethod
    def _next_turn(d, stage, start, first_read):
        """If this text disappeared at most MISREAD seconds ago and the waiting side added no card, it is still the
        old turn: the reads in between were misreads."""
        if d.turn:
            d._turns[d.turn.stage] = d.turn
        d.turn = last = d._turns.get(stage)
        if not last or first_read - last.seen > MISREAD or last.waiting != waiting_cards(d, stage):
            d.turn = Turn(stage, start, d.reached('opp' if stage == 'opp_turn' else 'me'))

    @property
    def known(self):
        return self.draft.picks if self.draft else None

    def _restarted(self, d, reading):
        """Do not rely on empty cards here: the hero filter panel covers all 10 cards."""
        differ = sum(p['hero'] is not None and k is not None and p['hero'] != k
                     for p, k in zip(reading['prebans'] or (), d.read_prebans))
        self._changed = self._changed + 1 if differ >= 2 else 0
        return self._changed >= REPLACE

    @staticmethod
    def _opp_settling(d, stage):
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

    def _see_ban(self, d, side, dark, cards):
        value = dark[0] if len(dark) == 1 else None
        if self._same(d, ('seen_ban', side), value) >= CONFIRM and value is not None:
            d.seen_banned[side] = value
            d.seen[side][value] = d.seen[side][value] or cards[value]['hero']

    def _card(self, d, side, i, card, events):
        d.held[side][i] = card['hero'] if card['state'] == 'held' else None
        hero = card['hero'] if card['state'] == 'locked' else None
        n = self._same(d, ('card', side, i), hero)
        now, seen = d.picks[side][i], d.seen[side][i]
        if hero is not None and hero != seen and n >= (CONFIRM if seen is None else REPLACE):
            d.seen[side][i] = hero
        if card['hero'] is None and now is None:
            d.guess(('pick', side, i), card)
        if hero is None or hero == now or n < (CONFIRM if now is None else REPLACE) or ('pick', side, i) in d.fixed:
            return
        d.picks[side][i] = hero
        d.changed = d.last
        events.append(('pick', (side, i, hero)))
