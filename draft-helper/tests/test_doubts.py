"""python tests/test_doubts.py"""
import copy
import gzip
import importlib.util
import itertools
import json
import os
import sys
import tempfile
import types
import unittest
import unittest.mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import _common        # noqa: E402,F401
import doubts         # noqa: E402
import vision         # noqa: E402
import watch          # noqa: E402
from tracker import GUARD, SIDES, TURNS as TURN_ORDER, Draft, Tracker      # noqa: E402

HAS_MASK = all(importlib.util.find_spec(name) for name in ('mask', 'screens'))
HEROES = {side: [f'c{n}{i}00' for i in range(1, 6)] for n, side in enumerate(SIDES, 1)}
PREBANS = ('c5001', 'c5002', 'c5003', 'c5004')
STEP = 0.25


def fixture(name):
    with gzip.open(os.path.join(HERE, 'fixtures', name), 'rt') as f:
        return json.load(f)


def picture(name):
    return cv2.imdecode(np.fromfile(os.path.join(HERE, 'fixtures', name), np.uint8), cv2.IMREAD_COLOR)


def jpg(img):
    return cv2.imencode('.jpg', img)[1].tobytes()


class StubMasker:
    """Che được mọi ảnh, trừ khi `refuse`; hạng đối thủ luôn đọc được."""

    def __init__(self):
        self.vision = vision.DraftVision
        self.reader = types.SimpleNamespace(header_rank=lambda canon: 'silver')
        self.refuse = False

    def rank_window(self, canon, side):
        return None

    def mask(self, img):
        return types.SimpleNamespace(image=None if self.refuse else img, ranks={'me': False, 'opp': True})


class Match:
    """Phát lại các lần đọc qua Tracker và Collector đúng thứ tự Recorder.feed gọi, ghi ảnh thật vào `out`."""
    numbers = itertools.count()

    def __init__(self, out, masker=None, enabled=True, img=None):
        self.out, self.tracker, self.img = out, Tracker(), img
        self.shot = jpg(np.full((540, 960, 3), 40, np.uint8) if img is None else img)
        self.looks = os.path.join(out, 'doubt_looks.json')
        masker = masker or StubMasker()
        self.canon = None if img is None else masker.vision.canon(img)
        self.rank = None if img is None else masker.reader.header_rank(self.canon)
        self.collector = doubts.Collector(masker, self.looks, '1.2.3', enabled)
        self.drafts, self.counts, self.frames, self.now = [], [], 0, 0.0

    @property
    def draft(self):
        return self.tracker.draft

    def feed(self, t, reading):
        self.now = t
        saved = False
        for kind, data in self.tracker.update(t, reading):
            if kind == 'end':
                self.finish(data)
            elif kind == 'start':
                n = next(self.numbers)
                data.folder = os.path.join(self.out, f'20260101_{n // 3600 % 24:02d}{n // 60 % 60:02d}{n % 60:02d}_000')
                os.makedirs(data.folder)
                self.frames, saved = 0, False
                self.collector.start(data)
            elif not saved:
                self.save(kind, reading)
                saved = True
        if self.collector.feed(t, reading, self.img, self.canon, self.rank):
            self.save('final', reading)

    def save(self, kind, reading):
        self.frames += 1
        name = f'{self.frames:02d}_{kind}.jpg'
        with open(os.path.join(self.draft.folder, name), 'wb') as f:
            f.write(self.shot)
        self.collector.saved(name, reading)

    def finish(self, d):
        self.drafts.append(d)
        self.counts.append(self.collector.finish(d))

    def play(self, reads):
        for t, reading in reads:
            self.feed(t, reading)
        return self

    def hold(self, reading, seconds):
        for _ in range(round(seconds / STEP)):
            self.feed(self.now + STEP, reading)

    def correct(self, key, value):
        self.draft.correct(key, value)
        self.collector.corrected(self.draft, key)

    def close(self):
        if self.draft:
            self.finish(self.draft)
            self.tracker.draft = None
        return self

    def marks(self, n=-1):
        data = doubts.read(self.drafts[n].folder)
        return data['marks'] if data else []


def card(hero=None, state='locked', score=0.95, gap=0.4, gain=1.0):
    if hero is None:
        return {'hero': None, 'state': 'empty', 'guess': 'c9999', 'score': 0.4, 'gap': 0.01, 'gain': 0.05, 'dimmed': False}
    return {'hero': hero, 'state': state, 'guess': hero, 'score': score, 'gap': gap, 'gain': gain, 'dimmed': state == 'dark'}


def board(stage, me=0, opp=0, prebans=PREBANS, changes=None):
    """Một lần đọc: me / opp thẻ đầu đã chốt; changes thay từng ô, như {('pick', 'me', 0): card(...)}."""
    changes = changes or {}
    got = {'stage': stage, 'stage_score': 0.95}
    for side, n in (('me', me), ('opp', opp)):
        got[side] = [changes.get(('pick', side, i), card(HEROES[side][i] if i < n else None)) for i in range(5)]
    got['prebans'] = [changes.get(('preban', SIDES[i // 2], i % 2), card(hero)) for i, hero in enumerate(prebans)] if stage in doubts.TURNS else None
    return got


def whole_draft(match, changes=None, first='me', ban=3.0, ready=6.0, dark=(3, 3), until='ready', during=None):
    """Một trận đủ 10 pick với readings dựng sẵn. during: {số pick đã xong: hàm(match)} gọi giữa lượt."""
    count = {'me': 0, 'opp': 0}
    changes = changes or {}
    for role, size in TURN_ORDER:
        side = first if role == 'first' else SIDES[first == 'me']
        for step in range(size + 1):
            match.hold(board('my_turn' if side == 'me' else 'opp_turn', **count, changes=changes), 3)
            if step == 0 and during and sum(count.values()) in during:
                during[sum(count.values())](match)
            if step < size:
                count[side] += 1
    if until == 'turns':
        return match
    match.hold(board('ban', 5, 5, changes=changes), ban)
    if until == 'ban':
        return match
    if during and 'ban' in during:
        during['ban'](match)
    darkened = {**changes, **{('pick', side, i): card(HEROES[side][i], 'dark', gain=0.2) for side, i in zip(SIDES, dark) if i is not None}}
    match.hold(board('ready', 5, 5, changes=darkened), ready)
    return match


def without(reads, hero):
    reads = copy.deepcopy(reads)
    for _, reading in reads:
        for cell in (*reading['me'], *reading['opp'], *(reading['prebans'] or ())) if reading else ():
            if cell['hero'] == hero:
                cell.update(hero=None, **({'state': 'empty'} if 'state' in cell else {}))
    return reads


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reads = fixture('reads.json.gz')

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.runs = folder.name, itertools.count()

    def match(self, out=None, **options):
        if out is None:
            out = os.path.join(self.root, str(next(self.runs)))
            os.makedirs(out)
        return Match(out, **options)

    def why(self, match, n=-1):
        return {mark['cell']: mark['why'] for mark in match.marks(n)}


class Recorded(Case):
    def test_clean_matches_have_no_marks(self):
        match = self.match().play(self.reads).close()
        self.assertEqual(match.counts, [0, 0])
        for d in match.drafts:
            self.assertFalse(os.path.exists(os.path.join(d.folder, doubts.FILE_NAME)))
            self.assertTrue(d.complete())
            self.assertEqual((d.seen, d.seen_banned, d.read_first_pick), (d.picks, d.banned, d.first_pick))
        self.assertFalse(os.path.exists(match.looks))

    def test_each_hero_without_a_sample_picture_is_marked(self):
        base = self.match().play(self.reads).close()
        cells = {}
        for n, d in enumerate(base.drafts):
            for cell in doubts.PICK_CELLS + doubts.PREBAN_CELLS:
                cells.setdefault(doubts.shown_value(d, cell), []).append((n, doubts.cell_name(cell)))
        self.assertEqual(sum(len({n for n, _ in where}) for where in cells.values()), 27)
        for hero, where in cells.items():
            with self.subTest(hero=hero):
                match = self.match().play(without(self.reads, hero)).close()
                self.assertEqual(len(match.drafts), 2)
                for n in range(2):
                    want = {cell for draft, cell in where if draft == n}
                    marks = match.marks(n)
                    self.assertEqual({mark['cell'] for mark in marks if mark['why'] == 'unread'}, want)
                    self.assertLessEqual({mark['cell'] for mark in marks} - want, {'first_pick'})
                    self.assertEqual(len({mark['file'] for mark in marks if mark['why'] == 'unread'}), bool(want))
                    self.assertEqual(match.counts[n], len({mark['file'] for mark in marks}))

    def test_cut_short_or_interrupted_matches_have_no_marks(self):
        starts = [d.start for d in self.match().play(self.reads).close().drafts]
        for start in starts:
            for cut in range(0, 260, 5):
                near = [x for x in self.reads if start - 5 <= x[0] < start + 330]
                gap = lambda seconds: [(t, None if start + cut <= t < start + cut + seconds else r) for t, r in near]
                for kind, reads in (('late', [x for x in near if x[0] >= start + cut]), ('early', [x for x in near if x[0] < start + cut]),
                                    ('gap 5 s', gap(5)), ('gap 20 s', gap(20))):
                    with self.subTest(kind=kind, start=start, cut=cut):
                        match = self.match().play(reads).close()
                        self.assertEqual([self.why(match, n) for n, d in enumerate(match.drafts)], [{}] * len(match.drafts))

    def test_reading_that_stops_as_the_final_ban_begins_has_no_marks(self):
        for d in self.match().play(self.reads).close().drafts:
            near = [x for x in self.reads if d.start - 5 <= x[0] < d.start + 330]
            ban = next(t for t, r in near if t > d.start and r and r['stage'] == 'ban')
            for step in range(-4, 9):
                cut = ban + step * STEP
                for kind, reads in (('stop', [x for x in near if x[0] < cut]),
                                    ('gap 13 s', [(t, None if cut <= t < cut + 13 else r) for t, r in near])):
                    with self.subTest(kind=kind, start=d.start, step=step):
                        match = self.match().play(reads).close()
                        self.assertEqual([self.why(match, n) for n in range(len(match.drafts))], [{}] * len(match.drafts))

    def test_last_card_is_due_after_a_settled_ban_or_the_formation_screen(self):
        mine, theirs = ('pick', 'me', 4), ('pick', 'opp', 4)
        for cell, ban, ready, marked in ((mine, 1.0, 0, False), (mine, 1.25, 0, True), (mine, 0.5, 3.5, False), (mine, 0.5, 6, True),
                                         (mine, 0, 6, False), (theirs, 1.75, 0, False), (theirs, 2.0, 0, True)):
            with self.subTest(cell=cell, ban=ban, ready=ready):
                match = whole_draft(self.match(), {cell: card()}, until='turns')
                match.hold(board('ban', 5, 5, changes={cell: card()}), ban)
                darkened = {('pick', side, 3): card(HEROES[side][3], 'dark', gain=0.2) for side in SIDES}
                match.hold(board('ready', 5, 5, changes={cell: card(), **darkened}), ready)
                self.assertEqual(self.why(match.close()), {doubts.cell_name(cell): 'unread'} if marked else {})

    def test_one_stray_read_is_not_marked(self):
        reads = copy.deepcopy(self.reads)
        turns = [r for _, r in reads if r and r['stage'] in doubts.TURNS and r['me'][0]['state'] == 'locked']
        turns[40]['me'][0].update(hero='c1001', score=0.81, gap=0.06)
        turns[60]['prebans'][2].update(hero='c1001', score=0.81, gap=0.09)
        self.assertEqual(self.match().play(reads).close().counts, [0, 0])


class Rules(Case):
    def test_look_alike_is_marked_only_when_both_numbers_are_low(self):
        for cell in (('pick', 'opp', 1), ('preban', 'me', 1)):
            for score, gap, marked in ((0.849, 0.109, True), (0.836, 0.28, False), (0.942, 0.093, False)):
                with self.subTest(cell=cell, score=score):
                    changes = {cell: card('c1117', score=score, gap=gap, gain=0.87)}
                    match = self.match()
                    count = {'pick': 4, 'preban': 0}[cell[0]]
                    match.hold(board('my_turn', count, count, changes=changes), 5)
                    match.close()
                    self.assertEqual(self.why(match), {doubts.cell_name(cell): 'weak'} if marked else {})
                    if marked:
                        mark = match.marks()[0]
                        self.assertEqual((mark['read'], mark['score'], mark['gap'], mark['gain']), ('c1117', score, gap, 0.87))

    def test_replaced_hero_points_to_the_picture_of_the_wrong_one(self):
        match = self.match()
        match.hold(board('my_turn'), 2)
        match.hold(board('my_turn', 1, changes={('pick', 'me', 0): card('c1117')}), 2)
        match.hold(board('my_turn', 1), 2)
        match.hold(board('opp_turn', 1), 2)
        match.close()
        mark, = match.marks()
        self.assertEqual((mark['cell'], mark['why'], mark['read'], mark['later'], mark['file']),
                         ('pick.me.0', 'replaced', 'c1117', HEROES['me'][0], '02_pick.jpg'))

    def test_second_hero_in_a_preban_slot(self):
        for reads, marked in ((7, False), (8, True)):
            match = self.match()
            match.hold(board('my_turn'), 5)
            match.hold(board('my_turn', changes={('preban', 'opp', 0): card('c1117')}), reads * STEP)
            match.close()
            self.assertEqual(self.why(match), {'preban.opp.0': 'conflict'} if marked else {})

    def test_final_ban_not_seen(self):
        for ready, marked in ((3.5, False), (6, True)):
            match = whole_draft(self.match(), dark=(1, None), ready=ready).close()
            self.assertEqual(self.why(match), {'banned.opp': 'unread'} if marked else {})
        self.assertRegex(match.marks()[0]['file'], '_banned.jpg$')

    def test_first_pick_side_not_known(self):
        match = whole_draft(self.match())
        match.draft._first.clear()
        match.draft._first_confirmed = None
        match.close()
        mark, = match.marks()
        self.assertEqual((mark['cell'], mark['why'], mark['file']), ('first_pick', 'first', '01_stage.jpg'))

    def test_warfare_rule_chosen_during_the_draft(self):
        out = os.path.join(self.root, 'rules')
        os.makedirs(out)

        def played(*rules):
            match = whole_draft(self.match(out), during={3: lambda m: [m.collector.rule_chosen(rule) for rule in rules]}).close()
            return [(mark['cell'], mark['why'], mark['set']) for mark in match.marks()]
        self.assertEqual(played('fire', None), [])
        self.assertEqual(played('fire'), [('rule', 'rule', 'fire')])
        self.assertEqual(played('fire'), [])
        self.assertEqual(played('ice'), [('rule', 'rule', 'ice')])
        doubts.set_state(doubts.waiting(out), 'sent')
        self.assertEqual(played('fire'), [('rule', 'rule', 'fire')])


class Corrections(Case):
    def correct_during(self, *steps, changes=None, at=5, **options):
        def edit(match):
            for key, value in steps:
                match.correct(key, value)
        match = whole_draft(self.match(), changes, during={at: edit}, **options).close()
        return match, [(mark['cell'], mark['why'], mark['read'], mark['set']) for mark in match.marks()]

    def test_a_different_value_is_marked(self):
        mine = HEROES['me'][0]
        for key, value, want in ((('pick', 'me', 0), 'c2001', ('pick.me.0', 'corrected', mine, 'c2001')),
                                 (('preban', 'opp', 1), 'c2001', ('preban.opp.1', 'corrected', PREBANS[3], 'c2001')),
                                 ('first_pick', 'opp', ('first_pick', 'corrected', 'me', 'opp'))):
            with self.subTest(key=key):
                self.assertEqual(self.correct_during((key, value))[1], [want])

    def test_the_same_value_or_an_undone_change_is_not_marked(self):
        mine = HEROES['me'][0]
        for steps in ([(('pick', 'me', 0), mine)], [(('pick', 'me', 0), 'c2001'), (('pick', 'me', 0), None)],
                      [(('preban', 'opp', 1), 'c2001'), (('preban', 'opp', 1), PREBANS[3])],
                      [('first_pick', 'opp'), ('first_pick', 'me')], [('first_pick', 'opp'), ('first_pick', None)],
                      [(('pick', 'opp', 4), HEROES['opp'][4])]):
            with self.subTest(steps=steps):
                match, marks = self.correct_during(*steps)
                self.assertEqual(marks, [])
                self.assertEqual(match.drafts[0].seen, HEROES)

    def test_a_cell_filled_before_the_tool_read_it(self):
        cell = 'pick', 'opp', 4
        self.assertEqual(self.correct_during((cell, 'c2001'))[1], [('pick.opp.4', 'corrected', HEROES['opp'][4], 'c2001')])
        self.assertEqual(self.correct_during((cell, 'c2001'), changes={cell: card()})[1], [('pick.opp.4', 'corrected', None, 'c2001')])
        self.assertEqual(self.correct_during((cell, 'c2001'), changes={cell: card()}, until='turns')[1], [])

    def test_final_ban(self):
        def edit(key, value):
            def later(match):
                match.hold(board('ready', 5, 5, changes={('pick', side, 1): card(HEROES[side][1], 'dark', gain=0.2) for side in SIDES}), 2)
                match.correct(key, value)
            match = whole_draft(self.match(), during={'ban': later}, dark=(1, 1)).close()
            return [(mark['cell'], mark['why'], mark['read'], mark['set']) for mark in match.marks()], match.drafts[0]
        read = HEROES['me'][1]
        marks, d = edit(('banned', 'me'), 3)
        self.assertEqual(marks, [('banned.me', 'corrected', read, HEROES['me'][3])])
        self.assertEqual((d.banned['me'], d.seen_banned), (3, {'me': 1, 'opp': 1}))
        marks, d = edit(('not_banned', 'me', 1), True)
        self.assertEqual(marks, [('banned.me', 'corrected', read, None)])
        self.assertIsNone(d.banned['me'])
        self.assertEqual(edit(('banned', 'me'), 1)[0], [])

    def test_changes_not_reported_as_live_are_ignored(self):
        match = whole_draft(self.match(), during={5: lambda m: m.draft.correct(('pick', 'me', 0), 'c2001')}).close()
        self.assertEqual(match.counts, [0])

    def test_board_filled_by_hand_has_nothing(self):
        collector = doubts.Collector(StubMasker(), os.path.join(self.root, 'looks.json'))
        d = Draft(0.0)
        d.correct(('pick', 'me', 0), 'c2001')
        collector.corrected(d, ('pick', 'me', 0))
        self.assertEqual(collector.finish(d), 0)
        self.assertEqual(os.listdir(self.root), [])

    def test_changes_after_the_end(self):
        cell = 'pick', 'opp', 1
        match = whole_draft(self.match(), {cell: card()}).close()
        d, path = match.drafts[0], os.path.join(match.drafts[0].folder, doubts.FILE_NAME)

        def content():
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        before = content()
        self.assertEqual([(m['cell'], m['why'], m['set']) for m in before['marks']], [('pick.opp.1', 'unread', None)])
        d.correct(('pick', 'me', 0), 'c2001')
        match.collector.corrected(d, ('pick', 'me', 0))
        self.assertEqual(content(), before)
        d.correct(cell, 'c2001')
        match.collector.corrected(d, cell)
        after = content()
        self.assertEqual(after['marks'][0].pop('set'), 'c2001')
        before['marks'][0].pop('set')
        self.assertEqual(after, before)


class Pictures(Case):
    def test_final_picture_is_asked_once_from_one_second(self):
        match = self.match()
        whole_draft(match, until='turns')
        ban, asked = board('ban', 5, 5), []
        for _ in range(20):
            before = match.frames
            match.feed(match.now + STEP, ban)
            if match.frames > before and match.collector.final_file:
                asked.append(match.now - match.draft.stage_since)
                break
        match.hold(ban, 5)
        match.hold(board('my_turn', 5, 5), 1)
        match.hold(ban, 5)
        folder = match.draft.folder
        self.assertEqual(asked, [1.0])
        self.assertEqual(len([name for name in os.listdir(folder) if name.endswith('_final.jpg')]), 1)

    def test_picture_of_each_cell(self):
        def file_of(match, cell):
            return next(mark['file'] for mark in match.marks() if mark['cell'] == doubts.cell_name(cell))
        blank = {cell: card() for cell in (('pick', 'me', 1), ('pick', 'opp', GUARD), ('pick', 'opp', 4), ('preban', 'me', 0))}
        for ban, last_card in ((3.0, '_final.jpg'), (1.5, '_stage.jpg')):
            match = whole_draft(self.match(), blank, ban=ban).close()
            stages = {mark['file']: mark['stage'] for mark in match.marks()}
            turn = file_of(match, ('pick', 'me', 1))
            self.assertIn(stages[turn], doubts.TURNS)
            self.assertEqual({file_of(match, cell) for cell in blank if cell != ('pick', 'opp', 4)}, {turn})
            self.assertTrue(file_of(match, ('pick', 'opp', 4)).endswith(last_card))
            self.assertEqual(stages[file_of(match, ('pick', 'opp', 4))], 'ban')
            self.assertEqual(match.counts, [2])
        collector = doubts.Collector(StubMasker(), '')
        collector.files = [('01_stage.jpg', 'my_turn'), ('02_pick.jpg', 'opp_turn')]
        self.assertEqual([collector._file_for(cell) for cell in (('pick', 'opp', 4), 'first_pick', 'rank', 'rule', ('banned', 'me'))],
                         ['02_pick.jpg', '01_stage.jpg', '02_pick.jpg', '02_pick.jpg', None])

    def test_no_more_than_three_pictures_by_priority(self):
        def edits(match):
            match.correct('first_pick', 'opp')
            match.collector.rule_chosen('fire')
        wrong = {('pick', 'me', 0): card('c1117')}
        blank = {('pick', 'opp', 4): card()}
        match = self.match()
        match.hold(board('my_turn'), 2)
        match.hold(board('my_turn', 1, changes=wrong), 2)
        whole_draft(match, blank, during={5: edits}, dark=(1, None)).close()
        self.assertEqual([mark['why'] for mark in match.marks()], ['corrected', 'replaced', 'unread'])
        self.assertEqual([mark['cell'] for mark in match.marks()], ['first_pick', 'pick.me.0', 'pick.opp.4'])
        self.assertEqual((match.counts, len(doubts.read(match.drafts[0].folder)['files'])), ([3], 3))

    def test_marks_on_a_kept_picture_stay_when_the_limit_is_reached(self):
        match = self.match()
        d = whole_draft(match).draft
        names = [name for name, _ in match.collector.files[:4]]
        found = [(('banned', 'me'), {'cell': f'x{n}', 'why': 'unread', 'file': name, 'read': None, 'set': None})
                 for n, name in enumerate([*names, names[0]])]
        marks, files, _ = match.collector._keep(found)
        self.assertEqual([mark['cell'] for mark in marks], ['x0', 'x1', 'x2', 'x4'])
        self.assertEqual(files, dict.fromkeys(names[:3], 'new'))
        self.assertIsNotNone(d.folder)

    def test_picture_that_cannot_be_masked_is_never_offered_or_remembered(self):
        masker = StubMasker()
        masker.refuse = True
        match = whole_draft(self.match(masker=masker), {('pick', 'opp', 1): card()}).close()
        self.assertEqual(match.counts, [0])
        self.assertEqual(set(doubts.read(match.drafts[0].folder)['files'].values()), {'hidden'})
        self.assertEqual(doubts.waiting(match.out), [])
        self.assertFalse(os.path.exists(match.looks))

    def test_stored_file(self):
        match = whole_draft(self.match(img=picture('09_pick.jpg')), {('pick', 'opp', 1): card()}).close()
        data = doubts.read(match.drafts[0].folder)
        self.assertEqual((data['version'], data['window']), ('1.2.3', [match.img.shape[1], match.img.shape[0]]))
        mark, = data['marks']
        self.assertEqual({key: mark[key] for key in ('cell', 'why', 'read', 'set', 'score', 'gap', 'gain')},
                         {'cell': 'pick.opp.1', 'why': 'unread', 'read': None, 'set': None, 'score': 0.4, 'gap': 0.01, 'gain': 0.05})
        self.assertEqual(data['files'], {mark['file']: 'new'})
        self.assertEqual(doubts.unpack_look(mark['look']).shape, (16, 16))


class Looks(Case):
    def play(self, out, img, cell=('pick', 'opp', 1)):
        return whole_draft(self.match(out, img=img), {cell: card()}).close().counts[0]

    def test_the_same_hero_is_kept_once(self):
        out = os.path.join(self.root, 'looks')
        os.makedirs(out)
        first, later = picture('04_pick.jpg'), picture('09_pick.jpg')
        noisy = cv2.GaussianBlur(later, (3, 3), 0)
        self.assertEqual(self.play(out, later), 1)
        self.assertEqual(self.play(out, later), 0)
        self.assertEqual(self.play(out, noisy), 0)
        self.assertEqual(self.play(out, later, ('pick', 'opp', 0)), 1)
        self.assertEqual(self.play(out, later, ('pick', 'me', 1)), 1)
        self.assertEqual(self.play(out, first, ('pick', 'opp', 4)), 1)
        self.assertEqual(len(doubts.read_looks(os.path.join(out, 'doubt_looks.json'))), 4)

    def test_only_the_newest_200_are_remembered(self):
        out = os.path.join(self.root, 'many')
        os.makedirs(out)
        path = os.path.join(out, 'doubt_looks.json')
        noise = np.random.default_rng(1).integers(0, 256, (200, 16, 16), np.uint8)
        doubts._save_looks(path, [['me', doubts.pack_look(look)] for look in noise])
        self.assertEqual(self.play(out, picture('09_pick.jpg')), 1)
        looks = doubts.read_looks(path)
        self.assertEqual(len(looks), 200)
        self.assertEqual((looks[0][1], looks[-1][0]), (doubts.pack_look(noise[1]), 'opp'))

    def test_broken_list_is_ignored(self):
        path = os.path.join(self.root, 'bad.json')
        for text in ('', '{', '7', '[1]', '[["me", "%%"]]', '[["me", "AAAA"]]', '[["me", 5]]'):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            self.assertEqual(doubts.read_looks(path), [], text)


class Files(Case):
    def test_new_art_drops_what_was_not_read(self):
        blank = {('preban', 'me', 0): card(), ('pick', 'opp', 1): card()}

        def played(match, during=None):
            return whole_draft(match, blank, during=during)
        match = played(self.match())
        match.collector.new_art(match.draft)
        self.assertEqual(match.close().counts, [0])
        self.assertEqual(match.marks(), [])

        match = played(self.match(), {3: lambda m: m.correct(('preban', 'opp', 0), 'c2001')}).close()
        self.assertEqual(sorted(self.why(match).values()), ['corrected', 'unread', 'unread'])
        match.collector.new_art(match.drafts[0])
        self.assertEqual(self.why(match), {'preban.opp.0': 'corrected'})

        match = played(self.match()).close()
        self.assertEqual(match.counts, [1])
        match.collector.new_art(match.drafts[0])
        self.assertFalse(os.path.exists(os.path.join(match.drafts[0].folder, doubts.FILE_NAME)))
        self.assertEqual(doubts.read_looks(match.looks), [])
        self.assertEqual(played(match).close().counts, [1, 1])

    def test_marks_go_with_the_folder_and_a_broken_file_is_ignored(self):
        out = os.path.join(self.root, 'kept')
        os.makedirs(out)
        for hero in range(3):
            whole_draft(self.match(out, img=picture('09_pick.jpg')), {('pick', 'opp', hero): card()}).close()
        waiting = doubts.waiting(out)
        self.assertEqual(len(waiting), 3)
        self.assertEqual([p.folder for p in waiting], sorted((p.folder for p in waiting), reverse=True))
        watch.prune_drafts(out, keep=2)
        self.assertEqual(doubts.waiting(out), waiting[:2])
        path = os.path.join(waiting[0].folder, doubts.FILE_NAME)
        with open(path, encoding='utf-8') as f:
            good = json.load(f)
        outside = {**good, 'marks': [{**good['marks'][0], 'file': '../01_stage.jpg'}], 'files': {'../01_stage.jpg': 'new'}}
        for text in ('', '{"marks"', '[]', 'null', '{"marks": [1], "files": {}}', '{"marks": [], "files": []}', json.dumps(outside)):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            self.assertIsNone(doubts.read(waiting[0].folder), text)
            self.assertEqual(doubts.waiting(out), waiting[1:2])
        doubts.set_state(waiting[:1], 'sent')
        self.assertEqual(self.play_again(out), [1])

    def play_again(self, out):
        return whole_draft(self.match(out), {('pick', 'opp', 1): card()}).close().counts

    def test_states(self):
        match = whole_draft(self.match(), {('pick', 'opp', 1): card(), ('pick', 'opp', 4): card()}).close()
        self.assertEqual(match.counts, [2])
        both = doubts.waiting(match.out)
        self.assertEqual([p.state for p in both], ['new', 'new'])
        doubts.set_state(both, 'offered')
        self.assertEqual([p.state for p in doubts.waiting(match.out)], ['offered', 'offered'])
        doubts.set_state(both[:1], 'removed')
        self.assertEqual([p.file for p in doubts.waiting(match.out)], [both[1].file])
        doubts.set_state(both[1:], 'sent')
        self.assertEqual(doubts.waiting(match.out), [])
        self.assertEqual(set(doubts.read(both[0].folder)['files'].values()), {'removed', 'sent'})

    def recorded_files(self, out):
        return [p.file for p in doubts.recorded(out)]

    def test_removed_picture_without_marks_stays_removed(self):
        for old in (True, False):
            with self.subTest(old=old):
                match = whole_draft(self.match(), {} if old else {('pick', 'opp', 1): card()}).close()
                folder = match.drafts[0].folder
                self.assertEqual(os.path.exists(os.path.join(folder, doubts.FILE_NAME)), not old)
                marked = [p.file for p in doubts.waiting(match.out)]
                plain = [name for name in self.recorded_files(match.out) if name not in marked]
                doubts.set_state([(folder, plain[1])], 'sent')
                doubts.set_state([(folder, plain[0]), (folder, 'strange.txt')], 'removed')
                doubts.set_state([(folder, plain[2])], 'removed')
                left = set(marked + plain) - {plain[0], plain[2]}
                self.assertEqual(set(self.recorded_files(match.out)), left)
                self.assertEqual([p.file for p in doubts.waiting(match.out)], marked)
                self.assertNotIn(plain[0], ''.join(text for _, text in doubts.zip_texts(folder, [plain[1], *marked])))
                match.collector.new_art(match.drafts[0])
                self.assertEqual(set(self.recorded_files(match.out)), left)
                self.assertIsNone(doubts.read(folder))

    def test_removed_picture_stays_removed_when_its_marks_go(self):
        match = whole_draft(self.match(), {('pick', 'opp', 1): card()}).close()
        gone = doubts.waiting(match.out)
        doubts.set_state(gone, 'removed')
        match.collector.new_art(match.drafts[0])
        self.assertIsNone(doubts.read(match.drafts[0].folder))
        self.assertNotIn(gone[0].file, self.recorded_files(match.out))

    def test_picture_removed_before_the_match_ends(self):
        match = whole_draft(self.match(), {('pick', 'opp', 1): card(), ('pick', 'opp', 4): card()})
        folder = match.draft.folder
        final = [name for name in self.recorded_files(match.out) if name.endswith('_final.jpg')]
        doubts.set_state([(folder, name) for name in [*final, '01_stage.jpg']], 'removed')
        match.close()
        self.assertEqual(match.counts, [1])
        self.assertEqual(doubts.read(folder)['files'][final[0]], 'removed')
        self.assertEqual({*final, '01_stage.jpg'} & set(self.recorded_files(match.out)), set())

    def test_no_more_than_six_pictures_are_offered(self):
        out = os.path.join(self.root, 'six')
        os.makedirs(out)
        for n in range(4):
            match = self.match(out)
            match.looks = match.collector.looks_path = os.path.join(out, f'looks{n}.json')
            whole_draft(match, {('pick', 'opp', 1): card(), ('pick', 'opp', 4): card()}).close()
        got = doubts.waiting(out)
        self.assertEqual(len(got), 6)
        self.assertNotIn(min(doubts.draft_folders(out)), {p.folder for p in got})

    def test_switched_off(self):
        match = whole_draft(self.match(enabled=False), {('pick', 'opp', 1): card()}).close()
        self.assertEqual(match.counts, [0])
        names = os.listdir(match.drafts[0].folder)
        self.assertEqual([name for name in names if name == doubts.FILE_NAME or name.endswith('_final.jpg')], [])
        self.assertFalse(os.path.exists(match.looks))


@unittest.skipUnless(HAS_MASK, 'mask.py and screens.py are not in this copy')
class RankWord(Case):
    WORD_RIGHT, WORD_Y = 671, 27

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import mask
        import screens
        cls.cache = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.cache.cleanup)
        with unittest.mock.patch.object(vision, 'CACHE', os.path.join(cls.cache.name, 'vision_cache.npz')):
            cls.vision = vision.DraftVision()
        cls.reader = screens.ScreenReader()
        cls.masker = mask.Masker(cls.vision, cls.reader)
        cls.board = cv2.resize(picture('09_pick.jpg'), (960, 540), interpolation=cv2.INTER_AREA)

    def header(self, name, word, warm=(0.5, 0.78, 1.0)):
        """Bảng draft với tên và chữ hạng của đối thủ do test vẽ."""
        img = self.board.copy()
        img[26:48, 482:self.WORD_RIGHT] = 4
        h, w = word.shape
        left = self.WORD_RIGHT - w
        img[self.WORD_Y:self.WORD_Y + h, left:self.WORD_RIGHT] = (word[..., None] * np.float32(warm)).astype(np.uint8)
        width = cv2.getTextSize(name, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)[0][0]
        cv2.putText(img, name, (left - 8 - width, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (235, 235, 235), 1, cv2.LINE_AA)
        return img

    def short_word(self):
        """Chữ hạng ngắn không có mẫu: cắt từ một mẫu dài hơn."""
        word = self.reader.templates['rank_master']
        ink = np.flatnonzero(word.max(axis=0) > 60)
        gaps = [int(a) + 1 for a, b in zip(ink, ink[1:]) if b - a > 1]
        cut = next(gap for gap in gaps if gap - ink[0] >= 28)
        return word[:, ink[0]:cut + 1]

    def test_look_does_not_depend_on_the_name(self):
        word = self.short_word()
        looks = [doubts.rank_look(self.masker, self.header(name, word)) for name in ('Mirabel', 'XxHUNTERxX 77')]
        self.assertTrue(all(look is not None for look in looks))
        np.testing.assert_array_equal(*looks)
        other = doubts.rank_look(self.masker, self.header('Mirabel', self.reader.templates['rank_silver']))
        self.assertLess(doubts.likeness(looks[0], other), doubts.SAME_RANK)

    def test_unknown_rank_is_marked_once(self):
        out = os.path.join(self.root, 'ranks')
        os.makedirs(out)
        word = self.short_word()
        for name, img, want in (('unknown', self.header('Mirabel', word), {'rank': 'rank'}),
                                ('again', self.header('XxHUNTERxX 77', word), {}),
                                ('known', self.header('Mirabel', self.reader.templates['rank_silver']), {}),
                                ('no word', self.header('Mirabel', np.zeros((19, 40), np.uint8)), {})):
            with self.subTest(name=name):
                match = whole_draft(self.match(out, masker=self.masker, img=img)).close()
                self.assertEqual(self.why(match), want)
                if want:
                    mark, = match.marks()
                    self.assertIn(mark['stage'], doubts.TURNS)

    def test_rank_the_mask_covers_is_not_marked(self):
        match = whole_draft(self.match(masker=self.masker, img=self.header('Mirabel', self.short_word())))
        with unittest.mock.patch.object(self.masker, 'mask', return_value=types.SimpleNamespace(image=match.img, ranks={'me': True, 'opp': False})):
            match.close()
        self.assertEqual(match.counts, [0])


if __name__ == '__main__':
    unittest.main()
