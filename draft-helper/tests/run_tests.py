"""python tests/run_tests.py"""
import copy
import datetime
import gc
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import types
import unittest
import urllib.error
import zipfile
from unittest import mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _common        # noqa: E402,F401
import adb_game       # noqa: E402
import gamewin        # noqa: E402
import advisor        # noqa: E402
import app            # noqa: E402
import art            # noqa: E402
import i18n           # noqa: E402
import record         # noqa: E402
import watch          # noqa: E402
import report         # noqa: E402
import support        # noqa: E402
import speed          # noqa: E402
import stove          # noqa: E402
import train          # noqa: E402
import verify         # noqa: E402
import vision         # noqa: E402
from tracker import END_AFTER, SIDES, Draft, Tracker, first_picker, other      # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tests'))
from fakes import sandbox_report    # noqa: E402

CACHE_DIR = tempfile.TemporaryDirectory()
vision.CACHE = os.path.join(CACHE_DIR.name, 'vision_cache.npz')


def fixture(name):
    path = os.path.join(HERE, 'fixtures', name)
    with (gzip.open(path, 'rt') if name.endswith('.gz') else open(path, encoding='utf-8')) as f:
        return json.load(f)


def image(name):
    return cv2.imdecode(np.fromfile(os.path.join(HERE, 'fixtures', name), np.uint8), cv2.IMREAD_COLOR)


def speed_db(path, rows):
    """Thêm trận vào một data/matches.db giả. rows: [(ngày, pick trước, pick sau, thanh lượt pick trước, thanh lượt pick sau)];
    thanh lượt: số, None = tướng bị ban ('::'), '' = trận không ghi thanh lượt của tướng đó."""
    gear = lambda bars: ' '.join('::' if bar is None else f'efa01:set_speed:{bar}' for bar in bars)
    store = stove.Store(path)
    first = store.db.execute('SELECT count(*) FROM matches').fetchone()[0] + 1
    for seq, (day, fp, sp, fp_bars, sp_bars) in enumerate(rows, first):
        store.db.execute('INSERT INTO matches(seq, day, fp_picks, sp_picks) VALUES(?,?,?,?)', (seq, day, fp, sp))
        store.db.execute('INSERT INTO builds VALUES(?,?,?)', (seq, gear(fp_bars), gear(sp_bars)))
    store.db.commit()
    store.db.close()


def real_python():
    """Bước sẽ bị stop() chạy bằng python thật, như trong bản exe. python.exe của venv chỉ là trình khởi chạy: nó mở python
    thật làm tiến trình con rồi mới gắn con vào job để con chết theo nó. stop() rơi đúng giữa hai việc đó thì con sống sót,
    giữ ống stdout và luồng Updater treo tới khi con xong (lỗi ngẫu nhiên khi máy bận)."""
    return mock.patch.object(sys, 'executable', getattr(sys, '_base_executable', sys.executable))


class FirstPicker(unittest.TestCase):
    def test_every_turn(self):
        counts = ((0, 0), (1, 0), (1, 2), (3, 2), (3, 4), (5, 4))
        for i, (a, b) in enumerate(counts):
            turn = 'me' if i % 2 == 0 else 'opp'
            self.assertEqual(first_picker(turn, a, b), 'me')
            self.assertEqual(first_picker('opp' if turn == 'me' else 'me', b, a), 'opp')

    def test_impossible(self):
        self.assertIsNone(first_picker('me', 4, 0))


class Tracking(unittest.TestCase):
    def test_recorded_video(self):
        """Hai trận thật, có đoạn bảng lọc che cả 10 thẻ và cửa sổ chọn pre-ban."""
        tracker, drafts = Tracker(), []
        for t, r in fixture('reads.json.gz'):
            drafts += [d for kind, d in tracker.update(t, r) if kind == 'end']
        drafts += [tracker.draft] if tracker.draft else []
        truth = fixture('reads_truth.json')
        self.assertEqual(len(drafts), 2)
        for d in drafts:
            got = d.to_dict()
            self.assertTrue(got['complete'])
            self.assertEqual([o['no'] for o in got['order']], list(range(1, 11)))
            self.assertEqual(min(len(verify.compare(got, w)[0]) for w in truth), 0)

    def test_one_stray_read_changes_nothing(self):
        reads = [(t, r) for t, r in fixture('reads.json.gz') if r and r['stage'] == 'ready' and 540 < t < 566]
        tracker = Tracker()
        for t, r in reads[:8]:
            tracker.update(t, r)
        before = copy.deepcopy(tracker.draft.picks)
        stray = copy.deepcopy(reads[8][1])
        stray['me'][0].update(hero='c1001', state='locked')
        tracker.update(reads[8][0], stray)
        self.assertEqual(tracker.draft.picks, before)

    @staticmethod
    def pick_frame(stage, me=(), opp=()):
        frame = {'stage': stage, 'prebans': None}
        for side, picks in (('me', me), ('opp', opp)):
            frame[side] = [{'hero': hero, 'state': 'locked' if hero else 'empty', 'dimmed': False}
                           for hero in (*picks, *([None] * (5 - len(picks))))]
        return frame

    def test_opening_pick_survives_conflicting_turn_readings(self):
        for first, start, next_turn in (('me', 'my_turn', 'opp_turn'), ('opp', 'opp_turn', 'my_turn')):
            with self.subTest(first=first):
                tracker = Tracker()
                for tick in range(4):
                    tracker.update(tick / 4, self.pick_frame(start))
                self.assertEqual(tracker.draft.first_pick, first)
                for tick in range(4, 8):
                    tracker.update(tick / 4, self.pick_frame(next_turn, **{first: ['c0001']}))
                self.assertEqual(tracker.draft.pick_no(first, 0), 1)
                frame = self.pick_frame(start, **{first: ['c0001'], other(first): ['c0002']})
                for tick in range(8, 48):
                    tracker.update(tick / 4, frame)
                self.assertEqual(tracker.draft.first_pick, first)

    def test_mid_draft_uses_distinct_confirmed_turn_evidence(self):
        tracker = Tracker()
        frames = (
            self.pick_frame('my_turn', opp=['c0001']),
            self.pick_frame('my_turn', me=['c0002', 'c0003'], opp=['c0001']),
            self.pick_frame('opp_turn', me=['c0002', 'c0003', 'c0006'], opp=['c0001', 'c0004', 'c0005']),
        )
        for i, frame in enumerate(frames):
            for tick in range(40 if i == 2 else 8):
                tracker.update(2 * i + tick / 4, frame)
        self.assertEqual(tracker.draft.first_pick, 'opp')

    def test_ends_after_a_gap(self):
        tracker, r = Tracker(), next(r for _, r in fixture('reads.json.gz') if r and r['stage'] == 'my_turn')
        tracker.update(0, r)
        tracker.update(0.25, r)
        self.assertEqual(tracker.update(END_AFTER, None), [])
        self.assertEqual(tracker.update(END_AFTER + 1, None)[0][0], 'end')

    def test_waits_for_opponent_card_on_turn_switch(self):
        """Chuyển opp_turn -> my_turn (hoặc ban): giữ tạm lượt đối thủ cho tới khi thẻ đối thủ chốt xong, hoặc quá TURN_SETTLE."""
        def frame(stage, me=(), opp=()):
            cards = lambda hs: [{'hero': h, 'state': 'locked' if h else 'empty', 'dimmed': False}
                                for h in [*hs, *([None] * (5 - len(hs)))]]
            return {'stage': stage, 'me': cards(me), 'opp': cards(opp), 'prebans': [{'hero': None}] * 4}

        tracker = Tracker()
        tracker.update(0.0, frame('opp_turn'))
        tracker.update(0.25, frame('opp_turn'))
        self.assertEqual(tracker.draft.stage, 'opp_turn')
        ev1 = tracker.update(10.0, frame('my_turn', opp=['c0001']))
        self.assertEqual((tracker.draft.stage, ev1), ('opp_turn', []))
        ev2 = tracker.update(10.25, frame('my_turn', opp=['c0001']))
        self.assertEqual((tracker.draft.stage, tracker.draft.picks['opp'][0]), ('my_turn', 'c0001'))
        self.assertEqual([k for k, _ in ev2], ['pick', 'stage'])

        tracker2 = Tracker()
        tracker2.update(0.0, frame('opp_turn'))
        tracker2.update(0.25, frame('opp_turn'))
        tracker2.update(10.0, frame('my_turn'))
        self.assertEqual(tracker2.draft.stage, 'opp_turn')
        tracker2.update(10.5, frame('my_turn'))
        self.assertEqual(tracker2.draft.stage, 'opp_turn')
        ev_timeout = tracker2.update(10.8, frame('my_turn'))
        self.assertEqual((tracker2.draft.stage, ev_timeout), ('my_turn', [('stage', 'my_turn')]))


class Corrections(unittest.TestCase):
    def reads(self):
        return [(t, r) for t, r in fixture('reads.json.gz') if r and r['stage'] == 'ready' and 540 < t < 566]

    def test_hand_correction_survives_reading(self):
        tracker, reads = Tracker(), self.reads()
        for t, r in reads[:8]:
            tracker.update(t, r)
        d = tracker.draft
        right = d.picks['me'][1]
        d.correct(('pick', 'me', 1), 'c1001')
        d.correct(('banned', 'opp'), 0)
        d.correct('first_pick', 'opp')
        for t, r in reads[8:30]:
            tracker.update(t, r)
        self.assertIs(tracker.draft, d)
        self.assertEqual((d.picks['me'][1], d.banned['opp'], d.first_pick), ('c1001', 0, 'opp'))
        self.assertEqual(d.to_dict()['corrected'], ['banned.opp', 'first_pick', 'pick.me.1'])
        d.correct(('pick', 'me', 1), None)
        for t, r in reads[30:45]:
            tracker.update(t, r)
        self.assertEqual(d.picks['me'][1], right)

    def test_corrected_prebans_do_not_start_a_new_draft(self):
        tracker = Tracker()
        reads = fixture('reads.json.gz')
        start = next(i for i, (_, r) in enumerate(reads) if r and r['stage'] == 'my_turn')
        reads = reads[start:start + 60]
        for t, r in reads[:10]:
            tracker.update(t, r)
        d = tracker.draft
        for side in SIDES:
            for i in range(2):
                d.correct(('preban', side, i), f'c000{i}')
        for t, r in reads[10:]:
            tracker.update(t, r)
        self.assertIs(tracker.draft, d)
        self.assertEqual(d.prebans, {'me': ['c0000', 'c0001'], 'opp': ['c0000', 'c0001']})


class Suggestions(unittest.TestCase):
    """Học trên 6000 trận giả có quy luật gài sẵn: bắt lỗi ngược dấu, ngược bên, gợi ý tướng không còn chọn được."""
    STRONG, KILLER, VICTIM, HATED = 'c0000', 'c0001', 'c0002', 'c0003'

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(3)
        codes = [f'c{i:04d}' for i in range(24)]
        rows = []
        for _ in range(6000):
            free = list(rng.permutation(24))
            pre = [free.pop() for _ in range(4)]
            team = [[], []]
            for side, _ in train.ORDER:
                want = 1 if 2 in team[1 - side] and 1 in free else free[-1]
                free.remove(want)
                team[side].append(want)
            z = 1.2 * ((0 in team[0]) - (0 in team[1]))
            z += 1.2 * ((1 in team[0] and 2 in team[1]) - (1 in team[1] and 2 in team[0]))
            banned = [3 if 3 in t and t.index(3) != 2 else t[rng.choice(train.BANNABLE)] for t in team]
            text = lambda ids: ' '.join(codes[i] for i in ids)
            rows.append(('2026-11-20', text(team[0]), text(team[1]), text(pre[:2]), text(pre[2:]), codes[banned[0]],
                         codes[banned[1]], int(rng.random() < 1 / (1 + np.exp(-z))), *rng.integers(0, 500, 2)))
        cls.data = train.Data(codes, rows)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'model.npz')
            train.save_model(cls.data, path)
            cls.a = advisor.Advisor(path)
            cls.few = advisor.Advisor(path, owned=['c0005', 'c0006'])

    def test_picks(self):
        for role, mine, theirs in ((advisor.SECOND, [], [self.VICTIM]), (advisor.FIRST, ['c0010'], [self.VICTIM, 'c0011'])):
            got = self.a.picks(role, mine, theirs, ['c0012', 'c0013', 'c0014', 'c0015'], k=24)
            self.assertEqual(got[0]['hero'], self.KILLER)
            self.assertGreater(got[0]['share'], 5 * got[1]['share'])
            self.assertEqual(got[0]['reasons'][0][:2], ('against', self.VICTIM))
            self.assertGreater(got[0]['reasons'][0][3], 0.6)
            self.assertFalse({s['hero'] for s in got} & {*mine, *theirs, 'c0012', 'c0013', 'c0014', 'c0015'})

    def test_strong_hero_helps_both_sides(self):
        for role, mine, theirs in ((advisor.FIRST, [], []), (advisor.SECOND, [], ['c0010'])):
            got = {s['hero']: s for s in self.a.picks(role, mine, theirs, ['c0012', 'c0013', 'c0014', 'c0015'], k=24)}
            self.assertEqual(max(got, key=lambda h: got[h]['win_change']), self.STRONG)
            self.assertGreater(got[self.STRONG]['win_change'], 0.1)

    def test_win_chance(self):
        """Khả năng thắng trên bàn: tướng mạnh làm tăng, hai bên cộng lại 100 %, tướng bị ban sau draft không còn được tính."""
        self.assertIsNone(self.a.win(advisor.FIRST, [None], []))
        base = self.a.win(advisor.FIRST, ['c0010'], ['c0011'])
        self.assertGreater(self.a.win(advisor.FIRST, [self.STRONG], ['c0011']), base + 0.1)
        mine, theirs = [self.STRONG, 'c0010', 'c0011', 'c0012', 'c0013'], ['c0014', 'c0015', 'c0016', 'c0017', 'c0018']
        for banned in ((None, None), (1, 3), (None, 3)):
            got = self.a.win(advisor.FIRST, mine, theirs, banned) + self.a.win(advisor.SECOND, theirs, mine, banned[::-1])
            self.assertAlmostEqual(got, 1, 5)
        self.assertLess(self.a.win(advisor.FIRST, mine, theirs, (0, 3)), self.a.win(advisor.FIRST, mine, theirs, (1, 3)) - 0.05)
        z = [np.log(p / (1 - p)) for p in (self.a.win(advisor.FIRST, [h], []) for h in self.a.codes)]
        self.assertAlmostEqual(np.average(z, weights=self.a.m['n_hero'][0]), float(self.a.m['v5_bias']), 4)

    def test_first_rate(self):
        """Tỉ lệ đi trước trên thẻ đối thủ: từ gear.json, tướng có ít hơn MIN_FIRST trận thì không ghi."""
        with mock.patch.object(self.a, 'gear', {'heroes': {'c0001': {'n': 40, 'first': 30}, 'c0002': {'n': 29, 'first': 29}}}):
            self.assertEqual([self.a.first_rate(h) for h in ('c0001', 'c0002', 'c0003')], [0.75, None, None])

    def test_only_owned(self):
        got = self.few.picks(advisor.SECOND, [], ['c0010'], ['c0012', 'c0013', 'c0014', 'c0005'], k=24)
        self.assertEqual([s['hero'] for s in got], ['c0006'])

    def test_pairs(self):
        pre = ['c0012', 'c0013', 'c0014', 'c0015']
        for role, slot in train.ORDER:
            mine, theirs = [f'c{i + 16:04d}' for i in range(slot)], [self.VICTIM, 'c0010', 'c0011']
            got = self.a.pairs(role, mine, theirs, pre)
            self.assertEqual(bool(got), (role, slot) in ((1, 0), (0, 1), (1, 2), (0, 3)))
            for p in got:
                self.assertIn(self.KILLER, p['heroes'])
                self.assertFalse(set(p['heroes']) & {*mine, *theirs, *pre})
                self.assertEqual(p['guard'], p['heroes'][2 - slot] if slot in (1, 2) else None)
            self.assertEqual(len({frozenset(p['heroes']) for p in got}), len(got))

    def test_pair_share_is_the_chance_of_both_picks(self):
        """Xác suất cặp = chọn a rồi b + chọn b rồi a, tính lại bằng hai lần hỏi từng tướng."""
        state = (advisor.FIRST, ['c0010'], ['c0011', 'c0016'], ['c0012', 'c0013', 'c0014', 'c0015'])
        p = self.a.pairs(*state)[0]
        share = lambda mine, hero: {r['hero']: r['share'] for r in self.a.picks(state[0], mine, *state[2:], k=24)}.get(hero, 0)
        a, b = p['heroes']
        self.assertAlmostEqual(p['share'], share(['c0010'], a) * share(['c0010', a], b) + share(['c0010'], b) * share(['c0010', b], a),
                               places=4)

    def test_pairs_of_owned_heroes(self):
        self.assertEqual([set(p['heroes']) for p in self.few.pairs(advisor.SECOND, [], ['c0010'], ['c0012', 'c0013', 'c0014', 'c0015'])],
                         [{'c0005', 'c0006'}])
        hated = advisor.Advisor.pairs(self.a, advisor.FIRST, ['c0010'], ['c0011', 'c0016'], ['c0012', 'c0013', 'c0014', 'c0015'], k=300)
        hated = [p for p in hated if self.HATED in p['heroes']]
        self.assertTrue(hated)
        self.assertEqual({p['guard'] for p in hated}, {self.HATED})

    def test_details(self):
        d = self.a.details(self.KILLER)
        self.assertEqual(d['good'][0]['hero'], self.VICTIM)
        self.assertGreater(d['good'][0]['win_change'], 0.05)
        self.assertEqual(self.a.details(self.VICTIM)['bad'][0]['hero'], self.KILLER)
        self.assertAlmostEqual(sum(d['steps']), 1, places=5)
        self.assertEqual(d['matches'], int((self.data.picks == 1).sum()))
        self.assertIsNone(d['gear'])

    def test_no_stats_note_all_stages_and_languages(self):
        """Tướng chưa có số liệu ở pick / pre-ban hai bên: hiện ghi chú ngắn đúng tiếng, tên tướng (rơi về mã),
        bỏ trùng, bỏ None, giữ nguyên cảnh báo khác và điểm số."""
        names = {**self.a.names, 'c9991': 'New Hero'}
        with mock.patch.object(self.a, 'names', names):
            d = Draft(0)
            d.correct(('preban', 'me', 0), 'c9991')
            d.correct(('preban', 'opp', 0), 'c9991')
            d.correct(('preban', 'opp', 1), 'c9992')
            d.correct('first_pick', 'opp')
            d.correct(('pick', 'opp', 0), self.VICTIM)
            d.stage = 'my_turn'
            v = advisor.view(self.a, d)
            self.assertEqual(v['kind'], 'pick')
            self.assertTrue(v['warn_prebans'])
            self.assertIn('Some pre-bans were not read', v['note'])
            self.assertIn('No stats for New Hero, c9992.', v['note'])
            self.assertEqual(v['note'].count('New Hero'), 1)
            self.assertEqual(v['rows'][0]['hero'], self.KILLER)

            d2 = Draft(0)
            d2.correct('first_pick', 'me')
            d2.correct(('pick', 'me', 0), 'c0010')
            d2.correct(('preban', 'me', 0), 'c0012')
            d2.correct(('preban', 'me', 1), 'c0013')
            d2.correct(('preban', 'opp', 0), 'c0014')
            d2.correct(('preban', 'opp', 1), 'c9991')
            i18n.set_language('vi')
            try:
                v2 = advisor.view(self.a, d2)
                self.assertEqual(v2['kind'], 'opp_pick')
                self.assertIn('Chưa có số liệu cho New Hero.', v2['note'])
            finally:
                i18n.set_language('en')

            d3 = Draft(0)
            d3.correct('first_pick', 'me')
            d3.correct(('preban', 'me', 0), 'c9991')
            for i in range(5):
                d3.correct(('pick', 'me', i), f'c{i + 4:04d}')
                d3.correct(('pick', 'opp', i), f'c{i + 10:04d}')
            v3 = advisor.view(self.a, d3)
            self.assertEqual(v3['kind'], 'ban')
            self.assertIn('No stats for New Hero.', v3['note'])

            d3.correct(('pick', 'opp', 4), 'c9992')
            v4 = advisor.view(self.a, d3)
            self.assertEqual(v4['kind'], 'wait')
            self.assertEqual(v4['note'], 'No stats for New Hero, c9992.')

            d4 = Draft(0)
            d4.correct(('preban', 'me', 0), 'c9991')
            v5 = advisor.view(self.a, d4)
            self.assertEqual(v5['kind'], 'wait')
            self.assertIn('No stats for New Hero.', v5['note'])
        self.assertIsNone(self.a.details('c9999'))

    def test_final_bans(self):
        plain, hated = ['c0010', 'c0011', 'c0012', 'c0013', 'c0014'], ['c0015', self.HATED, 'c0016', 'c0017', 'c0018']
        for role in (advisor.FIRST, advisor.SECOND):
            ban, risk = self.a.bans(role, plain, hated)
            self.assertEqual(ban[0]['hero'], self.HATED)
            self.assertGreater(ban[0]['share'], 0.7)
            ban, risk = self.a.bans(role, hated, plain)
            self.assertEqual(risk[0]['hero'], self.HATED)
            strong = [self.STRONG, *plain[1:]]
            self.assertEqual(max(self.a.bans(role, hated, strong)[0], key=lambda s: s['win_change'])['hero'], self.STRONG)
            self.assertNotIn(plain[2], [s['hero'] for s in self.a.bans(role, hated, plain)[0]])
        self.assertIsNone(self.a.bans(advisor.FIRST, plain, hated[:4]))

    def test_turns(self):
        for first in SIDES:
            d = Draft(0)
            self.assertIsNone(advisor.next_turn(d))
            d.correct('first_pick', first)
            for step, (role, slot) in enumerate(train.ORDER):
                side = first if role == 0 else other(first)
                self.assertEqual(advisor.next_turn(d), (side, slot, step + 1))
                d.correct(('pick', side, slot), f'c00{step + 4:02d}')
            self.assertIsNone(advisor.next_turn(d))

    def test_turn_when_an_opponent_card_is_not_read(self):
        """Màn hình báo lượt mình nhưng thẻ đối thủ chưa đọc được: tin màn hình sau 2 giây."""
        d = Draft(0)
        d.correct('first_pick', 'me')
        d.correct(('pick', 'me', 0), 'c0004')
        d.stage, d.changed, d.last = 'my_turn', 10, 10.5
        self.assertEqual(advisor.next_turn(d), ('opp', 0, 2))
        d.last = 13
        self.assertEqual(advisor.next_turn(d), ('me', 1, 4))
        self.assertIn('not known', advisor.view(self.a, d)['note'])

    def test_view(self):
        d = Draft(0)
        d.correct('first_pick', 'opp')
        self.assertEqual(advisor.view(self.a, None)['kind'], 'preban')
        self.assertEqual(advisor.view(self.a, d)['kind'], 'preban')
        for n, key in enumerate((s, i) for s in SIDES for i in range(2)):
            d.correct(('preban', *key), f'c00{n + 12}')
        seen = []
        for step, (role, slot) in enumerate(train.ORDER):
            v = advisor.view(self.few, d)
            self.assertTrue(advisor.lines(self.few, v))
            self.assertFalse(v['warn_prebans'])
            seen.append(v['kind'])
            if v['kind'] == 'pick':
                self.assertLessEqual({r['hero'] for r in v['rows']}, {'c0005', 'c0006'})
                self.assertEqual('cannot be banned' in v['note'], slot == 2)
            d.correct(('pick', 'opp' if role == 0 else 'me', slot), f'c00{step:02d}' if step < 10 else None)
        self.assertEqual(seen, ['opp_pick' if role == 0 else 'pick' for role, _ in train.ORDER])
        v = advisor.view(self.few, d)
        self.assertEqual((v['kind'], len(v['rows']), len(v['risk'])), ('ban', 4, 4))
        self.assertTrue(advisor.lines(self.few, v))

    def test_missing_preban_warning(self):
        for prebans in ([('me', 0, 'c0012'), ('opp', 0, 'c0013')],
                        [('me', 0, 'c0012'), ('me', 1, 'c0014'), ('opp', 0, 'c0013')]):
            for stage in ('my_turn', None):
                d = Draft(0)
                d.correct('first_pick', 'me')
                d.stage = stage
                for side, i, hero in prebans:
                    d.correct(('preban', side, i), hero)
                d.correct(('pick', 'me', 0), 'c0005')
                v = advisor.view(self.few, d)
                self.assertTrue(v['warn_prebans'], (prebans, stage))
                want = i18n.t('note_prebans_missing' if stage else 'note_prebans')
                self.assertIn(want, v['note'])
        d = Draft(0)
        d.correct('first_pick', 'me')
        d.stage = 'my_turn'
        for n, key in enumerate((s, i) for s in SIDES for i in range(2)):
            d.correct(('preban', *key), f'c00{n + 12}')
        d.correct(('pick', 'me', 0), 'c0005')
        v = advisor.view(self.few, d)
        self.assertFalse(v['warn_prebans'])
        self.assertNotIn(i18n.t('note_prebans_missing'), v['note'])

    def test_model_matches_training_formula(self):
        """Điểm trong advisor phải bằng điểm train.py đã học."""
        d, m = self.data.take(slice(0, 50)), self.a.m
        z, _ = train.pick_logits(m['pick'].astype(np.float32), d, 5)
        v = train.value_logit({k: m['v4_' + k] for k in ('bias', 'hero', 'ally', 'enemy')}, d, True)
        ban = {k: m['ban_' + k] for k in ('hero', 'slot', 'team', 'other')}
        for i in range(len(d)):
            fp, sp = (list(map(int, d.picks[i, s])) for s in (0, 1))
            p = self.a._shares(1, sp[:2], fp[:3], list(map(int, d.prebans[i].ravel())), 2)
            q = np.exp(z[i] - z[i].max())
            np.testing.assert_allclose(p, q / q.sum(), atol=1e-5)
            win = self.a._win4(0, fp, sp, d.banned[i, 1], d.banned[i, 0])
            self.assertAlmostEqual(win, 1 / (1 + np.exp(-v[i])), places=4)
            self.assertAlmostEqual(self.a._win4(1, sp, fp, d.banned[i, 0], d.banned[i, 1]), 1 - win, places=4)
            cand, team, other, _ = train.ban_features(d.take(slice(i, i + 1)), 1)
            b = train.ban_logits(ban, 1, cand, team, other)[0]
            np.testing.assert_allclose(self.a._ban_share(1, sp, fp), np.exp(b) / np.exp(b).sum(), atol=1e-4)

    def test_names(self):
        names = {'c1': 'Vildred', 'c2': 'Arbiter Vildred', 'c3': 'Belian'}
        self.assertEqual(advisor.find_codes(['vildred', ' beli '], names), ['c1', 'c3'])
        for bad in ('vild', 'Nobody'):
            self.assertRaises(ValueError, advisor.find_codes, [bad], names)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'owned.txt')
            self.assertIsNone(advisor.read_owned(names, path))
            advisor.write_owned({'c2', 'c1'}, names, path)
            self.assertEqual(sorted(advisor.read_owned(names, path)), ['c1', 'c2'])
        self.few.set_owned([])
        self.assertTrue(self.few.owned.all())
        self.few.set_owned(['c0005', 'c0006'])


class GradesAndRules(unittest.TestCase):
    """Hạng và luật Warfare, trên 5000 trận giả: ở hạng Legend bên pick trước hay lấy LEGEND đầu tiên, khi có luật RULE thì
    hay lấy RULED; bên có STRONG thắng nhiều hơn chỉ khi bên đó ở hạng Master. Mỗi bên có hạng riêng."""
    LEGEND, RULED, STRONG, RULE = 'c0020', 'c0021', 'c0022', 'rta_cs_dodge_down_desc'

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(5)
        codes = [f'c{i:04d}' for i in range(24)]
        rows = []
        for _ in range(5000):
            grade, rule = rng.choice(['legend', 'master'], 2), rng.choice(['', cls.RULE], p=[0.7, 0.3])
            favourite = {'legend': 20} if grade[train.ORDER[0][0]] == 'legend' else {}
            if rule:
                favourite = {'rule': 21}
            free = list(rng.permutation(24))
            pre = [free.pop() for _ in range(4)]
            team = [[], []]
            for n, (side, _) in enumerate(train.ORDER):
                want = next(iter(favourite.values())) if n == 0 and favourite and rng.random() < 0.8 else free[-1]
                want = want if want in free else free[-1]
                free.remove(want)
                team[side].append(want)
            z = 1.5 * ((22 in team[0]) * (grade[0] == 'master') - (22 in team[1]) * (grade[1] == 'master'))
            banned = [t[rng.choice(train.BANNABLE)] for t in team]
            text = lambda ids: ' '.join(codes[i] for i in ids)
            rows.append(('2026-11-20', text(team[0]), text(team[1]), text(pre[:2]), text(pre[2:]), codes[banned[0]],
                         codes[banned[1]], int(rng.random() < 1 / (1 + np.exp(-z))), *rng.integers(0, 500, 2), *grade, rule))
        cls.data = train.Data(codes, rows, [cls.RULE])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'model.npz')
            train.save_model(cls.data, path)
            cls.a = advisor.Advisor(path)

    def tearDown(self):
        self.a.set_context()

    def share(self, hero, **context):
        """Tỉ lệ chọn `hero` ở lượt đầu của bên pick trước, với hạng của mình / luật trong context."""
        self.a.set_context(**context)
        grade = self.a.grade['me']
        rows = self.a.picks(advisor.FIRST, [], [], ['c0010', 'c0011', 'c0012', 'c0013'], k=24, only_owned=False, grade=grade)
        return next(r['share'] for r in rows if r['hero'] == hero)

    def test_suggestions_follow_rank_and_rule(self):
        self.assertEqual((self.a.grades, self.a.rules), (list(train.GRADES), [self.RULE]))
        self.assertGreater(self.share(self.LEGEND, me='legend'), 1.5 * self.share(self.LEGEND, me='master'))
        self.assertGreater(self.share(self.RULED, me='master', rule=self.RULE), 1.5 * self.share(self.RULED, me='master'))
        self.assertEqual(self.a.grade, {'me': self.a.grades.index('master'), 'opp': None})
        self.a.set_context(me='diamond', rule='rta_cs_unknown_desc')
        self.assertEqual((self.a.grade['me'], self.a.rule), (None, None))

    def test_win_chance_ignores_rank(self):
        """Khả năng thắng chỉ tính theo tướng (train.VALUE_L2: hạng và luật không học), dù STRONG mạnh hơn ở Master."""
        others = ['c0001', 'c0002', 'c0003', 'c0004']
        mine, theirs = [self.STRONG, *others], ['c0005', 'c0006', 'c0007', 'c0008', 'c0009']
        master, legend = (self.a.grades.index(g) for g in ('master', 'legend'))
        base = self.a.win(advisor.FIRST, mine, theirs)
        for grades in ((master, master), (legend, legend), (master, legend)):
            self.assertAlmostEqual(self.a.win(advisor.FIRST, mine, theirs, grades=grades), base, places=6)

    def test_model_matches_training_formula(self):
        """Hàng hạng và hàng luật trong advisor trùng với cột hạng và cột luật của train.pick_inputs."""
        d, m = self.data.take(slice(0, 40)), self.a.m
        z, _ = train.pick_logits(m['pick'].astype(np.float32), d, 5)
        for i in range(len(d)):
            fp, sp = (list(map(int, d.picks[i, s])) for s in (0, 1))
            self.a.grade = {'me': None, 'opp': None}
            self.a.rule = int(d.rule[i]) if d.rule[i] >= 0 else None
            p = self.a._shares(1, sp[:2], fp[:3], list(map(int, d.prebans[i].ravel())), 2, int(d.grade[i, 1]))
            q = np.exp(z[i] - z[i].max())
            np.testing.assert_allclose(p, q / q.sum(), atol=1e-5)


class Vision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = vision.DraftVision()
        cls.truth = fixture('match.json')

    def test_canon_preserves_aspect_ratio_at_shared_height(self):
        for width, height, expected_width in ((1920, 1080, 960), (2400, 1080, 1200)):
            frame = np.zeros((height, width, 3), np.uint8)
            self.assertEqual(self.v.canon(frame).shape, (540, expected_width, 3))

    def test_faint_empty_slot_does_not_look_banned(self):
        frame = self.v.canon(image('09_pick.jpg'))
        result = ('c3157', 0.802, 0.060, 0.07, None)
        with mock.patch.object(self.v.cards['opp', False], 'match', return_value=result):
            card = self.v.card(frame, 'opp', 4)
        self.assertEqual((card['hero'], card['state']), (None, 'empty'))

    def test_real_screens(self):
        for size in ((1280, 720), (1224, 689), (2560, 1440)):
            for name, stage in (('09_pick.jpg', 'opp_turn'), ('16_stage.jpg', 'ban'), ('20_banned.jpg', 'ready')):
                r = self.v.read(cv2.resize(image(name), size, interpolation=cv2.INTER_AREA))
                self.assertEqual(r['stage'], stage, (name, size))
                for side in ('me', 'opp'):
                    for card, hero in zip(r[side], self.truth['picks'][side]):
                        self.assertIn(card['hero'], (None, hero), (name, size, side))
                if stage == 'ban':
                    card = r['opp'][3]
                    self.assertEqual((card['hero'], card['state']),
                                     (self.truth['picks']['opp'][3], 'locked'), size)
                if r['prebans']:
                    got = [p['hero'] for p in r['prebans']]
                    self.assertEqual([set(got[:2]), set(got[2:])],
                                     [set(self.truth['prebans'][side]) for side in ('me', 'opp')], (name, size))

    def test_cache_matches_rebuild(self):
        """Mẫu đọc từ cache giống hệt từng bit mẫu vừa dựng (setUpClass dựng và ghi cache), và đọc ảnh ra cùng kết quả."""
        self.assertTrue(os.path.exists(vision.CACHE))
        with mock.patch.object(art, 'load_kind', side_effect=AssertionError('cache not used')):
            cached = vision.DraftVision()
        pairs = [(self.v.cards[k], cached.cards[k]) for k in vision.PATCH] + [(self.v.prebans, cached.prebans)]
        for built, loaded in pairs:
            self.assertEqual((built.size, built.reach), (loaded.size, loaded.reach))
            for field in ('codes', 'mask', 'tmpl', 'norm2', 'n'):
                a, b = getattr(built, field), getattr(loaded, field)
                self.assertEqual(a.dtype, b.dtype, field)
                self.assertTrue(np.array_equal(a, b), field)
        for name in ('04_pick.jpg', '09_pick.jpg', '16_stage.jpg', '20_banned.jpg'):
            img = cv2.resize(image(name), (1224, 689), interpolation=cv2.INTER_AREA)
            self.assertEqual(self.v.read(img), cached.read(img), name)

    def test_cache_rebuilds_when_stale(self):
        """Ảnh tướng đổi, file cache hỏng hoặc code dựng mẫu đổi: dựng lại và ghi lại cache."""
        with tempfile.TemporaryDirectory() as tmp:
            for kind in ('wide', 'round'):
                os.makedirs(os.path.join(tmp, 'art', kind))
                for name in sorted(os.listdir(os.path.join(art.ART, kind)))[:12]:
                    shutil.copy2(os.path.join(art.ART, kind, name), os.path.join(tmp, 'art', kind, name))
            cache = os.path.join(tmp, 'data', 'vision_cache.npz')
            builds = mock.Mock(wraps=art.load_kind)
            with mock.patch.object(art, 'ART', os.path.join(tmp, 'art')), mock.patch.object(vision, 'CACHE', cache), \
                    mock.patch.object(art, 'load_kind', builds):
                def opened(rebuilt):
                    builds.reset_mock()
                    vision.DraftVision()
                    self.assertEqual(builds.called, rebuilt)
                    self.assertTrue(os.path.exists(cache))
                    self.assertFalse(os.path.exists(cache + '.tmp'))
                opened(True)
                opened(False)
                first = os.path.join(tmp, 'art', 'round', sorted(os.listdir(os.path.join(tmp, 'art', 'round')))[0])
                os.utime(first, ns=(os.stat(first).st_atime_ns, os.stat(first).st_mtime_ns + 10 ** 9))
                opened(True)
                opened(False)
                with open(cache, 'wb') as f:
                    f.write(b'not a zip')
                opened(True)
                opened(False)
                with mock.patch.object(vision, 'CACHE_FORMAT', vision.CACHE_FORMAT + 1):
                    opened(True)
                opened(True)

    def test_wider_window(self):
        """Cửa sổ rộng hơn 16:9: thẻ đối thủ neo mép phải, đồng hồ và pre-ban neo giữa."""
        img = cv2.resize(image('20_banned.jpg'), (1902, 1070))
        wide = np.zeros((1070, 2000, 3), np.uint8)
        wide[:, 98:] = img
        wide[:, :560] = img[:, :560]
        r = self.v.read(wide)
        self.assertEqual([c['hero'] for c in r['opp'][:4]], self.truth['picks']['opp'][:4])
        self.assertEqual([c['hero'] for c in r['me'][:3]], self.truth['picks']['me'][:3])

    def test_not_a_draft(self):
        rng = np.random.default_rng(1)
        self.assertIsNone(self.v.read(np.zeros((689, 1224, 3), np.uint8)))
        self.assertIsNone(self.v.read(rng.integers(0, 255, (689, 1224, 3), dtype=np.uint8)))
        self.assertIsNone(self.v.read(np.full((689, 900, 3), 90, np.uint8)))

    def test_preban_rejects_ambiguous_matches(self):
        frame = self.v.canon(image('09_pick.jpg'))
        for score, gap in ((0.94, 0.07), (0.99, 0.05)):
            with self.subTest(score=score, gap=gap):
                with mock.patch.object(self.v.prebans, 'match', return_value=('c4143', score, gap, 0.95, None)):
                    self.assertIsNone(self.v.preban(frame, 0)['hero'])

    def test_every_round_icon_in_all_preban_slots(self):
        """Ghép ảnh tròn gốc vào bốn ô, sau đó chuẩn hóa và đọc mã tướng."""
        icons = art.load_kind('round')
        self.assertTrue(icons)
        ref_height = vision.REF_H
        for width, height in ((1280, 720), (2400, 1080)):
            scale = height / ref_height
            size = round(vision.PREBAN_D * scale)
            canvas = np.full((height, width, 3), (34, 29, 45), np.uint8)
            y = round(vision.PREBAN_Y * scale - size / 2)
            slots = [round(width / 2 + (x - vision.REF_W / 2) * scale - size / 2) for x in vision.PREBAN_X]
            blank = self.v.canon(canvas)
            self.assertEqual([self.v.preban(blank, i)['hero'] for i in range(len(slots))], [None] * len(slots))
            tiles = []
            for code, source in icons:
                icon = cv2.resize(source, (size, size), interpolation=cv2.INTER_AREA)
                alpha = icon[..., 3:] / 255
                tile = np.rint(icon[..., :3] * alpha + canvas[0, 0] * (1 - alpha)).astype(np.uint8)
                tiles.append((code, tile))
            for start in range(len(tiles)):
                expected = []
                for slot, x in enumerate(slots):
                    code, tile = tiles[(start + slot) % len(tiles)]
                    canvas[y:y + size, x:x + size] = tile
                    expected.append(code)
                canon = self.v.canon(canvas)
                for slot, code in enumerate(expected):
                    got = self.v.preban(canon, slot)
                    with self.subTest(size=(width, height), slot=slot + 1, expected=code):
                        self.assertEqual(got['hero'], code, got)

    def test_every_portrait_is_told_apart(self):
        """Dán từng ảnh mẫu (kể cả skin) lên thẻ giả ở cỡ cửa sổ 1224x689 rồi đọc lại."""
        rng = np.random.default_rng(0)
        for side, back in (('me', (150, 70, 20)), ('opp', (30, 20, 150))):
            for i in (1, vision.GUARD):
                for code, img in art.load_kind('wide'):
                    w = round(img.shape[1] * vision.ART_H / img.shape[0])
                    a = cv2.resize(img, (w, vision.ART_H), interpolation=cv2.INTER_CUBIC).astype(np.float32)
                    a, x = (a[:, ::-1], vision.ART_LEFT) if side == 'me' else (a, 1902 - 2000 + vision.ART_RIGHT - w)
                    screen = np.zeros((1070, 1902, 3), np.float32) + np.float32(back)
                    al, y = np.clip(a[..., 3:] / 255, 0, 1), vision.CARD_TOP[i]
                    box = screen[y:y + vision.ART_H, x:x + w]
                    box[:] = box * (1 - al) + a[..., :3] * al
                    screen = cv2.resize(screen, (1224, 689), interpolation=cv2.INTER_AREA)
                    screen = np.clip(screen + rng.normal(0, 4, screen.shape), 0, 255).astype(np.uint8)
                    self.assertEqual(self.v.card(self.v.canon(screen), side, i)['hero'], code, (side, i))


class Emulator(unittest.TestCase):
    def test_discovery_only_probes_owned_bluestacks(self):
        detected = [{'name': 'BlueStacks', 'adb': 'HD-Adb.exe', 'pid': 42,
                     'serials': ['127.0.0.1:5555', '127.0.0.1:5575']}]
        owners = {('127.0.0.1', 5555): 42, ('127.0.0.1', 5575): 99}
        others = ['PHONE_USB', '192.168.1.2:5555', '127.0.0.1:5575', '127.0.0.1:5585']
        with (mock.patch.object(adb_game, 'listening_pids', return_value=owners),
              mock.patch.object(adb_game, '_process_path', side_effect={42: 'HD-Player.exe', 99: 'dnplayer.exe'}.get),
              mock.patch.object(adb_game, 'list_devices', return_value=['127.0.0.1:5555', *others]),
              mock.patch.object(adb_game, 'adb_exec', return_value=b'arky') as shell,
              mock.patch.object(adb_game.AdbGame, '_device_window', return_value=0)):
            backend = adb_game.AdbGame()
            self.assertTrue(backend.find(detected, require_known_owner=True))
            self.assertEqual(backend.devices, [('BlueStacks', '127.0.0.1:5555')])
            shell.assert_called_once_with('127.0.0.1:5555', 'echo arky', timeout=5)
            backend.close()

    def test_no_bluestacks_and_adb_off(self):
        with mock.patch.object(adb_game, 'AdbGame', autospec=True) as factory:
            source = gamewin.BlueStacksWindow()
            self.assertFalse(source.find())
            factory.assert_not_called()
            factory.return_value.find.return_value = False
            factory.return_value.problem = 'adb_off_bluestacks'
            with mock.patch.object(adb_game, 'detect_emulators', return_value=[{'name': 'BlueStacks'}]):
                self.assertFalse(source.find())
            self.assertEqual(source.problem, 'adb_off_bluestacks')
            self.assertFalse(source.alive())
            source.close()

    def test_watch_reads_16_9_and_20_9_and_reconnects(self):
        names = ('09_pick.jpg', '16_stage.jpg', '20_banned.jpg')
        frames = [cv2.resize(image(name), (1920, 1080), interpolation=cv2.INTER_AREA) for name in names]
        wide = []
        for frame in frames:
            expanded = np.zeros((1080, 2400, 3), np.uint8)
            expanded[:, :480] = frame[:, :480]
            expanded[:, 720:1520] = frame[:, 480:1280]
            expanded[:, 1760:] = frame[:, 1280:]
            wide.append(expanded)

        reader = vision.DraftVision()
        reads = []
        statuses = []
        rec = mock.Mock()
        def feed(_, img):
            reads.append(reader.read(img) if img is not None else None)
            return reads[-1] is not None
        rec.feed.side_effect = feed
        stop = mock.Mock()
        stop.is_set.side_effect = lambda: len(reads) == 7
        devices = [{'name': 'BlueStacks'}, {'name': 'LDPlayer'}]
        with (mock.patch.object(adb_game, 'detect_emulators', return_value=devices),
              mock.patch.object(adb_game, 'AdbGame', autospec=True) as factory,
              mock.patch.object(gamewin, 'GameWindow') as steam):
            backend = factory.return_value
            backend.minimized.return_value = False
            backend.capture_raw.side_effect = [*frames, None, *wide]
            watch.watch_game(rec, lambda code, detail: statuses.append((code, detail)), stop, 'emulator')
        steam.assert_not_called()
        self.assertEqual(backend.find.call_args_list, [mock.call(emulators=devices[:1], require_known_owner=True)] * 2)
        self.assertEqual(backend.close.call_count, 2)
        self.assertEqual(statuses, [('ok', (1920, 1080)), ('emu_wait', None), ('ok', (2400, 1080))])
        self.assertEqual([r['stage'] if r else None for r in reads],
                         ['opp_turn', 'ban', 'ready', None, 'opp_turn', 'ban', 'ready'])
        truth = fixture('match.json')
        for r in (reads[0], reads[4]):
            got = [slot['hero'] for slot in r['prebans']]
            self.assertEqual([set(got[:2]), set(got[2:])], [set(truth['prebans'][s]) for s in SIDES])
        for side in SIDES:
            reference = [card['hero'] for card in reads[1][side]]
            self.assertGreaterEqual(sum(hero is not None for hero in reference), 3)
            self.assertEqual([card['hero'] for card in reads[5][side]], reference)
            for got, want in zip(reference, truth['picks'][side]):
                self.assertIn(got, (None, want))


class Stove(unittest.TestCase):
    def test_parse_battle_same_from_both_sides(self):
        b = fixture('battle.json')
        row = stove.parse_battle(b)
        self.assertEqual(len(row), 19)
        flip = dict(b, my_deck=b['enemy_deck'], enemy_deck=b['my_deck'], iswin=3 - b['iswin'],
                    nicknameno=b['matchPlayerNicknameno'], matchPlayerNicknameno=b['nicknameno'],
                    worldCode=b['enemy_world_code'], enemy_world_code=b['worldCode'],
                    grade_code=b['enemy_grade_code'], enemy_grade_code=b['grade_code'])
        self.assertEqual(stove.parse_battle(flip), row)

    def test_incomplete_battle_is_skipped(self):
        b = fixture('battle.json')
        b['my_deck']['hero_list'].pop()
        self.assertIsNone(stove.parse_battle(b))


    def test_gear(self):
        b = fixture('battle.json')
        got = stove.parse_builds(b)
        row = stove.parse_battle(b)
        self.assertEqual(got[0], row[0])
        for picks, banned, text in ((row[11], row[15], got[1]), (row[12], row[16], got[2])):
            items = dict(zip(picks.split(), text.split()))
            self.assertEqual([h for h, x in items.items() if x == '::'], [banned])
            for item in items.values():
                artifact, sets, bar = item.split(':')
                self.assertTrue(item == '::' or (artifact.startswith('ef') and sets.startswith('set_') and 0 <= int(bar) <= 100))
        self.assertEqual(sum(x.endswith(':100') for t in got[1:] for x in t.split()), 1)
        self.assertIsNone(stove.parse_builds(dict(b, teamBettleInfo='"MY_TEAM":[]')))

    def test_gear_statistics(self):
        with tempfile.TemporaryDirectory() as folder:
            db = os.path.join(folder, 'm.db')
            store = stove.Store(db)
            b = fixture('battle.json')
            self.assertEqual(store.add_matches([b]), (1, 1))
            self.assertEqual(store.add_matches([b]), (1, 0))
            store.db.close()
            g = train.gear_stats(db)
            self.assertEqual((g['matches'], len(g['heroes'])), (1, 8))
            row = stove.parse_battle(b)
            for hero, h in g['heroes'].items():
                self.assertEqual((h['n'], h['won']), (1, int((hero in row[11].split()) == bool(row[10]))))
                self.assertEqual([x[1:] for x in h['artifacts']], [[1, h['won']]])

    def test_collecting_again_continues(self):
        """Bị ngắt giữa chừng rồi chạy lại với cùng mốc: chỉ lấy nốt số người còn thiếu, không ai bị lấy hai lần."""
        asked = []

        def call(method, **q):
            if method == 'getBattleList':
                asked.append(q['nick_no'])
                if len(asked) == 3:
                    raise KeyboardInterrupt
                return {'value': {'result_body': {'battle_list': []}}}
            body = [{'season_code': 's'}] if method == 'getSeasonList' else \
                [{'nick_no': i, 'world_code': 'world_eu', 'season_rank': i} for i in range(1, 9)] if q['current_page'] == 1 else []
            return {'value': {'result_body': body}}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(stove, 'call', call):
            run = lambda since: stove.collect(('world_eu',), 5, since, log=lambda text: None, path=os.path.join(folder, 'm.db'))
            self.assertRaises(KeyboardInterrupt, run, stove.recent())
            run(stove.recent())
            self.assertEqual(asked, [1, 2, 3, 3, 4, 5])
            run(stove.recent())
            self.assertEqual(len(asked), 6)
            run('2999-01-01T00:00:00')
            self.assertEqual(asked[6:7], [1])
            gc.collect()

    def test_my_record(self):
        b = fixture('battle.json')
        me = b['nicknameno'], b['worldCode']
        lost = dict(b, battle_seq=str(int(b['battle_seq']) + 1), iswin=3 - b['iswin'])
        answers = {'getUserInfo': {'nickname': 'Someone', 'season_code': 's1', 'season_name': 'Test Season'},
                   'getBattleList': {'battle_list': [b, lost]}, 'getUserInfoSeason': {'battle_info': {'win_score': 7, 'lose_score': 3}}}
        with tempfile.TemporaryDirectory() as folder:
            db = os.path.join(folder, 'my.db')
            self.assertIsNone(record.summary(*me, db))
            with mock.patch.object(stove, 'call', lambda method, **q: {'value': {'result_body': answers[method]}}):
                got = record.load(*me, db)
                record.load(*me, db)
            self.assertEqual(got, {'no': me[0], 'world': me[1], 'name': 'Someone', 'season': {'name': 'Test Season', 'won': 7, 'lost': 3}})
            s = record.summary(*me, db)
            self.assertEqual((s['games'], s['won'], s['first'][0] + s['second'][0]), (2, 1, 2))
            deck = b['my_deck']['hero_list']
            banned = next(h['hero_code'] for h in deck if h['ban'])
            heroes = {h['hero']: h for h in s['heroes']}
            self.assertEqual(set(heroes), {h['hero_code'] for h in deck})
            for code, h in heroes.items():
                self.assertEqual((h['picked'], h['fought'], h['won']), (2, 0, 0) if code == banned else (2, 2, 1))
            self.assertEqual(s['opponents'], [])
            self.assertIsNone(record.summary(1, me[1], db))
            answers['getUserInfo'] = None
            with mock.patch.object(stove, 'call', lambda method, **q: {'value': {'result_body': answers[method]}}):
                self.assertRaises(record.AccountError, record.load, *me, db)

    def test_find_account(self):
        self.assertEqual(record.parse_account(' https://epic7.onstove.com/en/gg/battlerecord/world_steam/123 '), (123, 'world_steam'))
        self.assertEqual(record.parse_account('123'), (123, None))
        self.assertEqual(record.parse_account(' Some One '), ('Some One', None))
        users = {'users': [{'nick_no': '5', 'nick_nm': 'abc'}, {'nick_no': '6', 'nick_nm': 'Abc'}]}
        with tempfile.TemporaryDirectory() as cache, mock.patch.object(record, 'LIST_CACHE', cache):
            with mock.patch.object(art, 'fetch', lambda url, *a: json.dumps(users)):
                self.assertEqual([record.find_player(n, 'world_eu') for n in ('abc', 'Abc')], [5, 6])
                self.assertRaises(record.AccountError, record.find_player, 'nobody', 'world_eu')
        self.assertEqual([record.verdict(*x) for x in ((1, 2, 0.5), (45, 50, 0.5), (5, 50, 0.5), (0, 5, 0.0))], [0, 1, -1, 0])

    def test_find_player_large_list_cache_and_errors(self):
        payload = json.dumps({'users': [{'nick_no': '42', 'nick_nm': 'Hero'}]}).encode('utf-8')
        with tempfile.TemporaryDirectory() as cache, mock.patch.object(record, 'LIST_CACHE', cache):
            calls = []

            def fake_urlopen(req, timeout=60):
                calls.append(req.full_url)
                return io.BytesIO(payload)
            with mock.patch.object(art, 'MAX_BYTES', 10), mock.patch.object(record, 'LIST_MAX_BYTES', len(payload) + 100), \
                    mock.patch('urllib.request.urlopen', fake_urlopen):
                self.assertEqual(record.find_player('Hero', 'world_steam'), 42)
                self.assertEqual(record.find_player('hero', 'world_steam'), 42)
            self.assertEqual(len(calls), 1, 'lần tìm thứ hai phải dùng bản lưu tạm')
            payload2 = json.dumps({'users': [{'nick_no': '42', 'nick_nm': 'Hero'}, {'nick_no': '99', 'nick_nm': 'Newbie'}]}).encode('utf-8')
            with mock.patch('urllib.request.urlopen', lambda req, timeout=60: (calls.append(req.full_url), io.BytesIO(payload2))[1]):
                self.assertEqual(record.find_player('Newbie', 'world_steam'), 99)
            self.assertEqual(len(calls), 2)
            with open(os.path.join(cache, 'world_steam.json'), 'wb') as f:
                f.write(b'{broken')
            with mock.patch('urllib.request.urlopen', lambda req, timeout=60: (calls.append(req.full_url), io.BytesIO(payload))[1]):
                self.assertEqual(record.find_player('Hero', 'world_steam'), 42)
            self.assertEqual(len(calls), 3)
            old_lang = i18n.get_language()
            try:
                for lang, phrase in (('en', 'account number'), ('vi', 'mã số tài khoản')):
                    i18n.set_language(lang)
                    with mock.patch.object(record, 'LIST_MAX_BYTES', 10), \
                            mock.patch('urllib.request.urlopen', lambda *a, **k: io.BytesIO(payload)):
                        with self.assertRaises(record.AccountError) as cm:
                            record.find_player('Hero', 'world_global')
                        self.assertIn(phrase, str(cm.exception))
            finally:
                i18n.set_language(old_lang)
            with mock.patch.object(art, 'fetch', side_effect=urllib.error.URLError('offline')):
                with self.assertRaises(record.AccountError) as cm:
                    record.find_player('Hero', 'world_asia')
                self.assertEqual(str(cm.exception), i18n.t('err_list_failed', server='Asia'))


class Speed(unittest.TestCase):
    R = speed.RANDOM_CR

    def test_start_bars(self):
        bars = speed.start_bars([300, 150], np.random.default_rng(1))
        self.assertTrue(100 <= bars[0] <= 100 + self.R and 50 <= bars[1] <= 50 + self.R, bars)
        self.assertRaises(ValueError, speed.start_bars, [0, 100], np.random.default_rng(1))

    def test_first_chance(self):
        self.assertEqual(speed.first_chance(250, [250]), 0.5)
        self.assertAlmostEqual(speed.first_chance(250, [250, 250, 250]), 0.25, places=12)
        self.assertEqual((speed.first_chance(400, [250, 300]), speed.first_chance(200, [300, 100])), (1.0, 0.0))
        for mine in (270, 276, 280, 282, 285, 290, 296):
            top = max(mine, 282)
            d = 100 * (mine - 282) / top
            exact = 1 - (self.R - d) ** 2 / (2 * self.R ** 2) if d >= 0 else max(0, self.R + d) ** 2 / (2 * self.R ** 2)
            self.assertAlmostEqual(speed.first_chance(mine, [282]), exact, places=12, msg=mine)
        rng = np.random.default_rng(3)
        for mine, others in ((300, [295, 296, 290, 299, 300]), (277, [282, 270]), (290, [282, 300, 287])):
            bars = speed._bars([mine, *others], rng, 1_000_000)
            rolled = float((bars[:, 0] > bars[:, 1:].max(1)).mean())
            self.assertAlmostEqual(speed.first_chance(mine, others), rolled, delta=0.002, msg=(mine, others))

    def test_only_a_sure_result_shows_0_or_100(self):
        """0% và 100% chỉ khi chắc chắn. Cách thử ngẫu nhiên cũ ghi 241 với 229 là 100% trong khi tốc độ chắc chắn đi trước
        là 242, và 134 với 141 là 0% dù vẫn có thể đi trước."""
        def check(mine, others):
            text, top = app.percent(speed.first_chance(mine, others)), max(mine, *others)
            if text == '100%':
                self.assertGreaterEqual(mine, speed.sure_first(others), (mine, others))
            elif text == '0%':
                self.assertTrue(any(100 * (o - mine) / top >= self.R for o in others), (mine, others))
        for mine in range(100, 451):
            for enemy in range(100, 401):
                check(mine, [enemy])
        rng = np.random.default_rng(7)
        for _ in range(20_000):
            mine = int(rng.integers(100, 400))
            check(mine, [int(s) for s in rng.integers(int(mine * 0.9), int(mine * 1.1) + 1, rng.integers(1, 6))])
        self.assertEqual([app.percent(speed.first_chance(*x)) for x in ((241, [229]), (134, [141]), (317, [332]), (9500, [9999]))],
                         ['>99%', '<1%', '<1%', '<1%'])
        self.assertGreater(speed.first_chance(9500, [9999] * 5), 0)

    def test_exact_shortcuts_agree_with_rolling(self):
        """1 và 0 tính thẳng: thử thật nhiều lần cũng không lần nào ra khác."""
        rng = np.random.default_rng(5)
        for mine, others, sure in ((297, [282, 250], True), (250, [282, 270], False)):
            bars = speed._bars([mine, *others], rng, 50_000)
            ahead = bars[:, 0] > bars[:, 1:].max(1)
            self.assertTrue(ahead.all() if sure else not ahead.any())
            self.assertEqual(speed.first_chance(mine, others), 1.0 if sure else 0.0)

    def test_sure_first(self):
        s = speed.sure_first([282, 250])
        self.assertEqual(s, 297)
        self.assertEqual(speed.first_chance(s, [282, 250]), 1.0)
        self.assertLess(speed.first_chance(s - 2, [282, 250]), 1.0)
        for o in range(100, 400):
            s = speed.sure_first([o])
            self.assertLessEqual(100 * o / s + self.R, 100 + 1e-9)
            self.assertGreater(100 * o / (s - 1) + self.R, 100)

    def test_percent(self):
        self.assertEqual([app.percent(p) for p in (0, 0.001, 0.005, 0.734, 0.996, 1)], ['0%', '<1%', '<1%', '73%', '>99%', '100%'])

    def test_head_to_head(self):
        a, b, x = 'c1001', 'c1002', 'c1003'
        rows = [('2026-11-20', f'{a} {b} {x} c2001 c2002', 'c3001 c3002 c3003 c3004 c3005', [100, 90, 80, 70, 60], [50] * 5),
                ('2026-11-21', f'{a} c2001 c2002 c2003 c2004', f'c3001 {b} c3002 c3003 c3004', [80, 1, 1, 1, 1], [1, 100, 1, 1, 1]),
                ('2026-11-22', f'{a} c2001 c2002 c2003 c2004', f'c3001 c3002 c3003 c3004 {b}', [90] * 5, [90] * 5),
                ('2026-11-22', f'{a} c2001 c2002 c2003 c2004', f'c3001 c3002 c3003 c3004 {b}', [None, 1, 1, 1, 1], [9] * 5),
                ('2026-11-22', f'{a} c2001 c2002 c2003 c2004', f'c3001 c3002 c3003 c3004 {b}', [70] * 5, [''] * 5),
                ('2026-11-22', f'{a} c2001 c2002 c2003 c2004', 'c3001 c3002 c3003 c3004 c3005', [70] * 5, [70] * 5),
                ('2026-10-23', f'{b} {a} c2001 c2002 c2003', 'c3001 c3002 c3003 c3004 c3005', [100, 50, 1, 1, 1], [1] * 5),
                ('2026-10-22', f'{b} {a} c2001 c2002 c2003', 'c3001 c3002 c3003 c3004 c3005', [50, 100, 1, 1, 1], [1] * 5)]
        none = {'n': 0, 'a_ahead': 0, 'b_ahead': 0, 'ties': 0, 'ratio': None}
        self.assertEqual(speed.SPEED_DAYS, 30)
        with tempfile.TemporaryDirectory() as folder:
            db, path = os.path.join(folder, 'matches.db'), os.path.join(folder, 'speed.json')
            speed_db(db, rows)
            got = speed.pair_stats(db, min_n=1)
            self.assertEqual((got['matches'], got['days']), (7, ['2026-10-23', '2026-11-22']))
            self.assertIn([got['heroes'].index(a), got['heroes'].index(b), 4, 1, 2, 1.125], got['pairs'])
            self.assertEqual(speed.pair_stats(db, min_n=1, days=60)['matches'], 8)
            self.assertEqual(speed.save_table(db, path), len(speed.pair_stats(db)['pairs']))
            self.assertEqual(speed.save_table(db, path), 0)
            self.assertEqual((speed.load_table(path)['matches'], speed.head_to_head(speed.load_table(path), a, b)), (7, none))
            speed.save_table(db, path, min_n=1)
            table = speed.load_table(path)
            self.assertEqual(table['days'], ['2026-10-23', '2026-11-22'])
            self.assertEqual(speed.head_to_head(table, a, b), {'n': 4, 'a_ahead': 1, 'b_ahead': 2, 'ties': 1, 'ratio': 1.125})
            self.assertEqual(speed.head_to_head(table, b, a), {'n': 4, 'a_ahead': 2, 'b_ahead': 1, 'ties': 1, 'ratio': 1 / 1.125})
            self.assertEqual(speed.head_to_head(table, a, x), {'n': 1, 'a_ahead': 1, 'b_ahead': 0, 'ties': 0, 'ratio': 0.8})
            self.assertEqual((speed.head_to_head(table, a, 'c9999'), speed.head_to_head(table, a, a)), (none, none))
            with open(path, encoding='utf-8') as f:
                saved = json.load(f)
            del saved['days']
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(saved, f)
            self.assertEqual((speed.load_table(path)['days'], speed.load_table(path)['pairs']), ([], table['pairs']))
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({**saved, 'days': ['2026-13-01', '2026-11-22']}, f)
            self.assertRaises(ValueError, speed.load_table, path)


class Docs(unittest.TestCase):
    """README tiếng Anh (README.md) và tiếng Việt (docs/README.vi.md)."""
    ROOT = os.path.dirname(HERE)

    def readmes(self):
        out = []
        for name in ('README.md', os.path.join('docs', 'README.vi.md')):
            with open(os.path.join(self.ROOT, name), encoding='utf-8') as f:
                out.append((name, f.read()))
        return out

    def test_developer_table_lists_every_file(self):
        files = sorted(f for f in os.listdir(self.ROOT) if f.endswith('.py'))
        self.assertIn('speed.py', files)
        for name, text in self.readmes():
            rows = [line for line in text.splitlines() if line.startswith('| `')]
            for file in files:
                self.assertTrue(any(f'`{file}`' in row for row in rows), (name, file))
            self.assertIn('data/speed.json', next(row for row in rows if '`train.py`' in row), name)


class Interface(unittest.TestCase):
    """Giao diện thật (cửa sổ gần như trong suốt), dữ liệu và file cài đặt để ở thư mục tạm."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = lambda *p: os.path.join(self.tmp.name, *p)
        self.errors, self.sounds = [], []
        detect = mock.patch.object(i18n, 'detect', lambda: 'en')
        detect.start()
        self.addCleanup(detect.stop)
        self.addCleanup(i18n.set_language, 'en')

    def open(self, scaling=None, **kw):
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        if scaling:
            root.tk.call('tk', 'scaling', scaling)
        root.report_callback_exception = lambda *e: self.errors.append(e[1])
        a = app.App(root, settings=self.path('settings.json'), owned=self.path('owned.txt'), out=self.path('drafts'),
                    record_db=self.path('my.db'), update_state=self.path('update.json'), **kw)
        a.chime = lambda path=app.TURN_SOUND: self.sounds.append(a.live.stage if a.live else None)
        root.update()
        return a

    def wait(self, a, ready, seconds=60):
        end = time.time() + seconds
        while not ready():
            self.assertLess(time.time(), end, 'timeout')
            a.root.update()
            time.sleep(0.01)

    def hero(self, a, name):
        return advisor.find_codes([name], a.names)[0]

    def reporting(self):
        """Báo lỗi / Góp ý (report.py) trong test: không mở trình duyệt (report.open_link, webbrowser.open chỉ ghi lại), không
        đụng clipboard, Explorer hay %LOCALAPPDATA% thật (latest_known đọc thư mục tạm); log lỗi và file cài đặt tạm của báo
        lỗi nằm trong thư mục tạm; hỏi / trả lời có báo lỗi không bằng hàm giả; cửa sổ báo lỗi gần như trong suốt. Trả về nơi
        ghi lại: opened (đường dẫn mở trình duyệt), copied, asked (câu hỏi), boxes (hộp thoại báo lỗi cũ), answer."""
        rec = types.SimpleNamespace(opened=[], copied=[], browser=[], asked=[], boxes=[], answer=False)
        real = tk.Toplevel.__init__

        def faint(top, *args, **kw):
            real(top, *args, **kw)
            top.attributes('-alpha', 0.01)
        patches = [*sandbox_report(rec),
                   mock.patch.object(app.messagebox, 'showerror', lambda title, message, **k: rec.boxes.append((title, message))),
                   mock.patch.dict(os.environ, {'LOCALAPPDATA': self.path('local')}),
                   mock.patch.object(tempfile, 'tempdir', self.path()),
                   mock.patch.object(app, 'LOGS', self.path('logs')),
                   mock.patch.object(app, '_last_error', '', create=True),
                   mock.patch.object(tk.Toplevel, '__init__', faint)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        report._prompts.pop('draft-helper', None)
        self.addCleanup(report._prompts.pop, 'draft-helper', None)
        self.addCleanup(lambda: [win.report.close() for win in list(report._windows.values())])
        return rec

    def test_fill_the_board_by_hand(self):
        a = self.open(start=False)
        self.assertEqual(a.advice_title['text'], 'Pre-ban suggestions')
        a.edit(('preban', 'me', 0))
        a.picker.grid_.query.set('lisette')
        a.picker.grid_.on_click(a.picker.grid_.shown[0])
        self.assertEqual(a.board_draft.prebans['me'][0], self.hero(a, 'Lisette'))
        for n in range(10):
            self.assertIn(f'pick #{n + 1}', a.advice_title['text'])
            a.take(a.advice.rows[0], a.advice.rows[0][0])
        self.assertEqual(len({h for s in SIDES for h in a.board_draft.picks[s]}), 10)
        self.assertEqual(a.advice_title['text'], 'Final ban')
        a.edit(('pick', 'opp', 4))
        self.assertFalse({h for h, _ in a.picker.grid_.heroes} & set(a.board_draft.picks['me']))
        a.picker._done('ban')
        self.assertEqual(a.board_draft.banned['opp'], 4)
        a.swap_first()
        self.assertEqual((a.board_draft.first_pick, a.first_btn['text']), ('opp', 'Opponent picks first'))
        a.clear_board()
        self.assertEqual(a.advice_title['text'], 'Pre-ban suggestions')
        a.close()
        self.assertEqual(self.errors, [])

    def test_hero_pictures_are_ready_before_they_are_needed(self):
        a = self.open(start=False)
        grid, made = a.hero_grid, []
        self.assertEqual((grid.canvas.find_all(), len(grid.shown)), ((), len(a.heroes())))
        a.warm_icons()
        self.wait(a, lambda: a.warm_job is None)
        real = app.Pictures._keep
        hero_items = lambda c: len([i for i in c.find_all() if 'hover' not in c.gettags(i)])

        def keep(pictures, key, make):
            made.extend([key] if key not in pictures.cache else [])
            return real(pictures, key, make)
        with mock.patch.object(app.Pictures, '_keep', keep):
            a.toggle_theme()
            made.clear()
            a.tabs.select(a.tab_heroes)
            a.root.update()
            grid.canvas.event_generate('<Motion>', x=10, y=10)
            self.assertEqual(len(grid.canvas.find_withtag('hover')), 1)
            self.assertEqual(hero_items(grid.canvas), 2 * len(a.heroes()))
            self.assertEqual(grid.canvas['bg'], a.palette()['card'])
            a.edit(('pick', 'me', 0))
            self.assertEqual(hero_items(a.picker.grid_.canvas), 2 * len(a.heroes()))
        self.assertEqual(made, [])
        a.close()
        self.assertEqual(self.errors, [])

    def test_hero_filters_and_board_numbers(self):
        """Nút lọc hệ / class của ô tìm tướng; thanh khả năng thắng và tỉ lệ đi trước trên bàn draft."""
        a = self.open(start=False)
        board = a.board
        texts = lambda tag: [board.itemcget(i, 'text') for i in board.find_withtag(tag) if board.type(i) == 'text']
        self.assertEqual(texts('win'), ['Win chance', '—', '—'])
        zio = self.hero(a, 'Zio')
        a.correct(('pick', 'opp', 0), zio)
        win = advisor.win_chance(a.adviser, a.board_draft)
        self.assertEqual(texts('win'), ['Win chance', f'{round(win * 100)}%', f'{100 - round(win * 100)}%'])
        self.assertEqual(texts('first'), [f'{a.adviser.first_rate(zio):.0%} first'])
        a.correct(('pick', 'me', 0), zio)
        a.correct(('pick', 'opp', 0), None)
        self.assertEqual(texts('first'), [])
        a.edit(('pick', 'opp', 0))
        grid = a.picker.grid_
        everyone = len(grid.shown)
        self.assertTrue(grid.filters.tag_bind('ffire', '<Button-1>'))
        grid.toggle('element', 'fire')
        self.assertEqual(grid.picked['element'], {'fire'})
        self.assertTrue(0 < len(grid.shown) < everyone)
        self.assertEqual({a.info[c]['element'] for c in grid.shown}, {'fire'})
        grid.toggle('element', 'ice')
        grid.toggle('role', 'mage')
        self.assertEqual({(a.info[c]['element'], a.info[c]['role']) for c in grid.shown}, {('fire', 'mage'), ('ice', 'mage')})
        self.assertEqual(grid.found['text'], f'{len(grid.shown)} found')
        grid._hover(types.SimpleNamespace(x=a.skin.px(grid.CELL_W) * 1.5, y=a.skin.px(10)))
        self.assertEqual((grid.hot, len(grid.canvas.find_withtag('hover'))), (grid.shown[1], 1))
        grid._hover(None)
        self.assertEqual(grid.canvas.find_withtag('hover'), ())
        grid.query.set('qqqq')
        self.assertEqual([grid.canvas.itemcget(i, 'text') for i in grid.canvas.find_all()], ['No hero matches.'])
        a.picker.destroy()
        a.tabs.select(a.tab_heroes)
        a.hero_grid.toggle('role', 'knight')
        a.own_all(True)
        self.assertEqual({a.info[c]['role'] for c in a.owned}, {'knight'})
        a.toggle_theme()
        self.assertIn(('badge', 'knight', a.skin.px(app.HeroGrid.BADGE), True, False), a.pictures.cache)
        a.close()
        self.assertEqual(self.errors, [])

    def test_rank_and_warfare_rule(self):
        """Ba ô hạng / luật Warfare trên tab Draft: lưu vào cài đặt, đưa vào advisor, đổi chữ theo ngôn ngữ."""
        a = self.open(start=False)
        boxes = a.context_boxes
        self.assertEqual(boxes['my_grade']['values'][:2], ('Not set', 'Legend'))
        self.assertEqual(len(boxes['opp_grade']['values']), 1 + len(advisor.GRADES))
        self.assertEqual(boxes['rule']['values'][0], 'No rule')
        self.assertEqual(len(boxes['rule']['values']), 1 + len(a.adviser.rules))
        for key, n in (('my_grade', 1), ('opp_grade', 4)):
            boxes[key].current(n)
            a.context_chosen(key)
        self.assertEqual((a.cfg['my_grade'], a.cfg['opp_grade']), ('legend', 'champion'))
        known = lambda g: a.adviser.grades.index(g) if g in a.adviser.grades else None
        self.assertEqual(a.adviser.grade, {'me': known('legend'), 'opp': known('champion')})
        a.cfg['rule'] = 'rta_cs_dodge_down_desc'
        self.assertEqual(a.rule_now(), 'rta_cs_dodge_down_desc')
        boxes['opp_grade'].current(1 + advisor.GRADES.index('master'))
        a.context_chosen('opp_grade')
        self.assertEqual((a.rule_now(), a.cfg['rule'], boxes['rule'].current()), (None, 'rta_cs_dodge_down_desc', 0))
        self.assertIn('disabled', boxes['rule'].state())
        a.cfg['rule'] = None
        a.show_context()
        self.assertIn('disabled', boxes['rule'].state())
        a.cfg['rule'] = 'rta_cs_dodge_down_desc'
        boxes['opp_grade'].current(4)
        a.context_chosen('opp_grade')
        self.assertEqual(app.rule_text('rta_cs_dodge_down_desc'), 'Evasion down')
        self.assertEqual(app.rule_text('rta_cs_soul_gain_10_desc'), 'Soul gain 10')
        a.set_language('vi')
        self.assertEqual((boxes['my_grade'].get(), boxes['rule']['values'][0]), ('Legend', 'Không có luật'))
        a.close()
        b = self.open(start=False)
        self.assertEqual((b.cfg['my_grade'], b.context_boxes['opp_grade'].get()), ('legend', 'Champion'))
        b.close()
        self.assertEqual(self.errors, [])

    def test_mouse_on_a_pair(self):
        a = self.open(start=False)
        a.correct(('pick', 'me', 0), self.hero(a, 'Estelle'))
        self.assertEqual((len(a.advice.rows), len(a.pairs.rows)), (6, 3))
        a.toggle_compact()
        self.assertEqual([len(r) for r in a.advice.rows], [1] * 4 + [2] * 3)
        a.toggle_compact()
        self.assertEqual((len(a.advice.rows), len(a.pairs.rows)), (6, 3))
        pair = a.pairs.rows[-1]
        self.assertEqual(len(pair), 2)
        x0, y0, x1, y1, *_ = a.pairs.areas[-1]
        a.pairs.event_generate('<Button-3>', x=int(x0 + x1) // 2, y=int(y0 + y1) // 2)
        self.assertEqual(a.hero_win.hero, pair[1])
        self.assertEqual(a.hero_win.title(), a.names[pair[1]])
        a.pairs.event_generate('<Button-1>', x=int(x0 + x1) // 2, y=int(y0 + y1) // 2)
        self.assertEqual(tuple(a.board_draft.picks['opp'][:2]), pair)
        self.assertIn('pick #4', a.advice_title['text'])
        a.close()
        self.assertEqual(self.errors, [])

    def test_sound(self):
        """Phát lại hai trận thật: mỗi trận kêu ở 3 lượt pick của mình và lúc ban, không lặp."""
        a, tracker = self.open(start=False), Tracker()
        with mock.patch.object(app.App, 'live', property(lambda self: tracker.draft)):
            for t, reading in fixture('reads.json.gz'):
                tracker.update(t, reading)
                a.alert()
            self.assertEqual(self.sounds, ['my_turn', 'my_turn', 'my_turn', 'ban'] * 2)
            a.toggle_sound()
            a.heard = None
            a.alert()
            self.assertEqual(len(self.sounds), 8)
        a.close()
        self.assertFalse(app.load_settings(self.path('settings.json'))['sound'])

    def test_turn_ban_and_update_sounds(self):
        """Tới lượt pick: turn.wav, tới lúc ban: ban.wav; cập nhật dữ liệu xong: done, lỗi: error, tự bấm Dừng: im."""
        a, files, results = self.open(start=False), [], []
        del a.chime
        a.use_new_data = lambda: None
        draft = types.SimpleNamespace(stage=None)
        with mock.patch.object(app, 'play_file', lambda path: files.append(os.path.basename(path)) or True),                 mock.patch.object(app, 'play_sound', results.append),                 mock.patch.object(app.App, 'live', property(lambda self: draft)):
            for stage in ('my_turn', 'my_turn', 'opp_turn', 'ban', 'ban'):
                draft.stage = stage
                a.alert()
            self.assertEqual(files, ['turn.wav', 'ban.wav'])
            a.toggle_sound()
            a.toggle_sound()
            self.assertEqual(files, ['turn.wav', 'ban.wav', 'turn.wav'])
            a.update_finished(True, 'done')
            a.update_finished(False, i18n.t('update_stopped'))
            a.update_finished(False, 'boom')
            self.assertEqual(results, [True, False])
            a.cfg['sound'] = False
            a.update_finished(True, 'done')
            self.assertEqual(results, [True, False])
        a.close()
        self.assertEqual(self.errors, [])

    def test_tab_labels_do_not_jump(self):
        """Tab đang chọn và tab khác cùng lề: chữ tab không nhảy khi đổi tab (theme clam tự đổi lề tab đang chọn)."""
        a = self.open(start=False)
        for _ in range(2):
            look = lambda *state: a.style.lookup('TNotebook.Tab', 'padding', state)
            self.assertEqual(look('selected'), look())
            a.toggle_theme()
        a.close()
        self.assertEqual(self.errors, [])

    def test_corner_buttons_say_what_a_click_does(self):
        """4 nút góc trên: chú thích nói việc nút sẽ làm nếu bấm lúc này; âm báo, ghim đang bật thì cả nút tô màu nhấn."""
        a = self.open(start=False)
        bar = a.icons

        def look():
            return [(bar.tips[key].text, bar.buttons[key]['style']) for key in bar.ORDER]

        def toggle_all():
            for toggle in (a.toggle_sound, a.toggle_topmost, a.toggle_compact, a.toggle_theme):
                toggle()
        self.assertEqual(look(), [('Turn off the sound when it is your turn', 'On.Icon.TButton'),
                                  ('Stop keeping this window above the game', 'On.Icon.TButton'),
                                  ('Show only the suggestions', 'Icon.TButton'), ('Switch to the light theme', 'Icon.TButton')])
        self.assertEqual(bar.buttons['pin']['image'][0], 'skin_icon_pin_on')
        self.assertEqual(bar.buttons['sound']['image'][0], 'skin_icon_bell_on')
        toggle_all()
        self.assertEqual(look(), [('Turn on the sound when it is your turn', 'Icon.TButton'),
                                  ('Keep this window above the game', 'Icon.TButton'),
                                  ('Show everything', 'Icon.TButton'), ('Switch to the dark theme', 'Icon.TButton')])
        self.assertEqual(bar.buttons['pin']['image'][0], 'skin_icon_pin_off_off')
        self.assertEqual(bar.buttons['sound']['image'][0], 'skin_icon_bell_off_off')
        a.set_language('vi')
        self.assertEqual([text for text, _ in look()],
                         ['Bật âm báo khi tới lượt bạn', 'Giữ cửa sổ này trên game', 'Hiện đầy đủ', 'Chuyển sang nền tối'])
        toggle_all()
        self.assertEqual(look(), [('Tắt âm báo khi tới lượt bạn', 'On.Icon.TButton'), ('Thôi giữ cửa sổ này trên game', 'On.Icon.TButton'),
                                  ('Chỉ hiện gợi ý', 'Icon.TButton'), ('Chuyển sang nền sáng', 'Icon.TButton')])
        a.close()
        self.assertEqual(self.errors, [])

    def test_report_button_menu(self):
        """Báo lỗi / Góp ý gộp thành một nút (con bọ) ở góc trên, như bản Android: giữa GitHub và Ủng hộ, chú thích tiếng Anh /
        tiếng Việt khi rê chuột; bấm thì mở menu Báo lỗi… / Góp ý…, chọn một mục thì mở cửa sổ báo lỗi chung (report.py) của
        Draft Helper theo ngôn ngữ và màu nền đang dùng, với các dòng riêng của tool và ô tích ảnh lượt draft (cảnh báo tên hai
        người chơi) tắt sẵn."""
        rec = self.reporting()
        menus = []
        show = mock.patch.object(support, 'show_menu', lambda menu, button: menus.append((menu, button)))
        show.start()
        self.addCleanup(show.stop)
        a = self.open(start=False)
        bar = a.icons
        self.assertEqual([next(k for k, w in bar.buttons.items() if w is shown) for shown in bar.frame.pack_slaves()],
                         [*bar.ORDER, 'github', 'report', 'sponsor'])
        self.assertEqual((bar.links, 'feedback' in bar.buttons), (['github', 'report', 'sponsor'], False))
        self.assertEqual(str(bar.buttons['report']['image'][0]), 'skin_icon_bug')

        def tip(key):
            """Chữ chú thích sau khi rê chuột vào nút (rời chuột ngay: không mở cửa sổ chú thích)."""
            bar.buttons[key].event_generate('<Enter>')
            text = bar.link_tips[key].text
            bar.buttons[key].event_generate('<Leave>')
            return text

        def pick(index):
            """Bấm nút con bọ rồi chọn mục `index` của menu; trả về chữ các mục."""
            bar.buttons['report'].invoke()
            menu, button = menus[-1]
            self.assertIs(button, bar.buttons['report'])
            labels = [menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)]
            menu.invoke(index)
            menu.destroy()
            return labels
        self.assertEqual(tip('report'), 'Report a problem or send feedback')
        bar.buttons['report'].invoke()
        menu = menus[-1][0]
        self.assertEqual([menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)], ['Report a problem…', 'Send feedback…'])
        menu.destroy()
        a.set_language('vi')
        self.assertEqual(tip('report'), 'Báo lỗi hoặc góp ý')
        self.assertEqual(pick(0), ['Báo lỗi…', 'Góp ý…'])
        rw = report.window('draft-helper').report
        self.assertEqual((rw.kind, rw.lang, rw.win.title(), rw.c), ('bug', 'vi', 'Báo lỗi', app.PALETTES['dark']))
        details = rw.widgets['details_box'].get('1.0', 'end-1c')
        self.assertEqual(details, report.details_text(a.report_ctx, 'vi'))
        self.assertIn(' · Draft Helper · language vi\n', details)
        for line in ('Compact: off', 'Automatic update: on', 'Account: not set', 'Game window: loading', 'Last error: none'):
            self.assertIn('\n' + line, details)
        self.assertRegex(details, r'\nMatch data: \d{1,3}(,\d{3})* matches, \d{4}-\d\d-\d\d to \d{4}-\d\d-\d\d, learned \d{4}-\d\d-\d\d \d\d:\d\d\n')
        toggle, box = rw.widgets['details_toggle'], rw.widgets['details_box'].master
        self.assertEqual((toggle['text'], box.winfo_manager()), ('Xem ▸', ''))
        rw.win.update()
        toggle.event_generate('<Button-1>')
        self.assertEqual((toggle['text'], box.winfo_manager()), ('Ẩn ▾', 'pack'))
        toggle.event_generate('<Button-1>')
        self.assertEqual((toggle['text'], box.winfo_manager()), ('Xem ▸', ''))
        self.assertEqual((rw.widgets['summary_label']['text'], rw.widgets['github']['text']),
                         ('Tóm tắt', 'Báo công khai trên GitHub'))
        check = rw.widgets['file_pictures'].check
        self.assertEqual((check.label['text'], rw.pictures.get()), (report.text('file_drafts', 'vi'), False))
        self.assertEqual(check.frame.winfo_manager(), 'pack')
        rw.github()
        for _ in range(100):
            a.root.update()
            if rw.file and rw.file_job is None:
                break
            time.sleep(0.05)
        self.assertTrue(rw.file and os.path.isfile(rw.file) and rw.file.startswith(self.path('reports')))
        self.assertEqual(rec.revealed, [rw.file])
        self.assertEqual(rec.opened, [rw.url])
        self.assertTrue(rw.url.startswith(report.ISSUE_URL + '?template=bug.yml&title=%5BDraft%20Helper%5D%20&tool=Draft%20Helper&'))
        self.assertEqual(rec.copied, [report.full_text(a.report_ctx, 'vi')])
        rw.close()
        a.toggle_theme()
        self.assertEqual(pick(1), ['Báo lỗi…', 'Góp ý…'])
        rw = report.window('draft-helper').report
        self.assertEqual((rw.kind, rw.win.title(), rw.c), ('idea', 'Góp ý', app.PALETTES['light']))
        rw.github()
        self.assertTrue(rec.opened[-1].startswith(report.ISSUE_URL + '?template=idea.yml&title=%5BFeedback%5D%20&tool=Draft%20Helper&'))
        rw.close()
        a.close()
        self.assertEqual((len(menus), rec.browser, self.errors), (3, [], []))

    def test_offer_to_report_after_an_error(self):
        """Lỗi bất ngờ trong giao diện (report_error, như main() gắn với cửa sổ): ghi vào logs/app_error.log như cũ; lần đầu
        trong lần chạy hỏi có muốn báo lỗi không (Có: cửa sổ Báo lỗi kèm lỗi đó), các lần sau là hộp thoại cũ. Đang đọc một
        lượt draft trong game thì không hỏi (hộp thoại cũ) và chưa tính là đã hỏi."""
        rec = self.reporting()
        a = self.open(start=False)

        def fail(n):
            try:
                raise ValueError(f'broken {n}')
            except ValueError as e:
                app.report_error(ValueError, e, e.__traceback__, a)
        with mock.patch.object(app.App, 'live', property(lambda self: Draft(0))):
            fail(0)
        self.assertEqual((rec.asked, rec.boxes), ([], [('Draft Helper', "ValueError('broken 0')\nDetails: logs/app_error.log")]))
        rec.answer = True
        fail(1)
        self.assertEqual(rec.asked, [('Draft Helper', report.text('ask_error', 'en', error='ValueError: broken 1'), 'error')])
        rw = report.window('draft-helper').report
        self.assertEqual((rw.kind, rw.lang), ('bug', 'en'))
        self.assertIn('\nLast error: ValueError: broken 1\n  File "', rw.details)
        rw.close()
        fail(2)
        self.assertEqual((len(rec.asked), len(rec.boxes)), (2, 1))
        if report.window('draft-helper'):
            report.window('draft-helper').report.close()
        with open(self.path('logs', 'app_error.log'), encoding='utf-8') as f:
            log = f.read()
        self.assertEqual([n for n in range(3) if f'ValueError: broken {n}' in log], [0, 1, 2])
        a.close()
        self.assertEqual((rec.browser, self.errors), ([], []))

    def test_report_never_names_the_account(self):
        """Tài khoản ở tab My record (tên trong game, mã số) không bao giờ có trong báo lỗi: phần thông tin kỹ thuật chỉ ghi
        'set (server: Global)'; chỗ khác có nhắc tới (lỗi, log) thì bị che thành <player>, kể cả tài khoản đang gõ chưa tải.
        File báo lỗi: cuối app_error.log, các cài đặt đã chọn (không có tài khoản, vị trí); ảnh lượt draft chỉ khi tích."""
        rec = self.reporting()
        name, no, typed = 'Nguyễn Bình', 987654321, 123456789
        with open(self.path('settings.json'), 'w', encoding='utf-8') as f:
            json.dump({'account': {'no': no, 'name': name, 'world': 'world_global'}, 'theme': 'light', 'pos': [10, 20]}, f)
        folder = self.path('drafts', '20261208_201500_123')
        os.makedirs(folder)
        jpg = cv2.imencode('.jpg', np.zeros((16, 16, 3), np.uint8))[1].tobytes()
        for file, data in (('01_pick.jpg', jpg), ('draft.json', b'{"picks": {"me": [], "opp": []}}')):
            with open(os.path.join(folder, file), 'wb') as f:
                f.write(data)
        a = self.open(start=False)
        self.assertEqual(a.account_box.get(), name)
        try:
            raise RuntimeError(f'getBattleList nick_no={no} failed for {name}')
        except RuntimeError:
            app.log_error(traceback.format_exc())
        a.note(f'record: {name} ({no})')
        a.account_box.delete(0, 'end')
        a.account_box.insert(0, f'https://epic7.onstove.com/en/gg/battlerecord/world_global/{typed}')
        app.log_error(f'HTTP Error 500 for getUserInfo nick_no={typed}')
        details, full = report.details_text(a.report_ctx, 'en'), report.full_text(a.report_ctx, 'en')
        self.assertIn('\nAccount: set (server: Global)\n', details)
        self.assertIn('\nLast error: HTTP Error 500 for getUserInfo nick_no=<player>', details)
        self.assertIn('record: <player> (<player>)', full)
        with zipfile.ZipFile(report.make_zip(a.report_ctx, False)) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'logs/app_error.log', 'settings.txt'])
            texts = [z.read(n).decode('utf-8') for n in z.namelist()]
            self.assertIn('nick_no=<player> failed for <player>', z.read('logs/app_error.log').decode('utf-8'))
            self.assertEqual(z.read('settings.txt').decode('utf-8').splitlines(),
                             ['theme: light', 'topmost: true', 'compact: false', 'sound: true', 'auto_update: true', 'players: 1000',
                              'language: (not set)'])
        with zipfile.ZipFile(report.make_zip(a.report_ctx, True)) as z:
            self.assertEqual(sorted(z.namelist()), ['details.txt', 'drafts/20261208_201500_123/01_pick.jpg',
                                                    'drafts/20261208_201500_123/draft.json', 'logs/app_error.log', 'settings.txt'])
            texts += [z.read(n).decode('utf-8') for n in z.namelist() if not n.endswith('.jpg')]
        for text in [details, full, *texts]:
            for secret in (name, str(no), str(typed)):
                self.assertNotIn(secret, text)
        a.close()
        self.assertEqual((rec.browser, self.errors), ([], []))

    def test_report_names_survive_odd_digits(self):
        """Ô tài khoản có chữ số mà isdigit() nhận nhưng int() không đổi được ('²', '٣²'): report_names không được lỗi (lỗi
        thì báo lỗi bỏ hết tên, không che gì), vẫn trả về tên, mã số đã lưu và điều đang gõ."""
        rec = self.reporting()
        name, no = 'Kise', 987654321
        with open(self.path('settings.json'), 'w', encoding='utf-8') as f:
            json.dump({'account': {'no': no, 'name': name, 'world': 'world_global'}}, f)
        a = self.open(start=False)
        app.log_error(f'getBattleList nick_no={no} failed for {name}')
        for typed in ('²', '٣²'):
            a.account_box.delete(0, 'end')
            a.account_box.insert(0, typed)
            self.assertEqual(a.report_names(), [name, str(no), typed])
            details = report.details_text(a.report_ctx, 'en')
            self.assertIn('\nLast error: getBattleList nick_no=<player> failed for <player>', details)
            for secret in (name, str(no)):
                self.assertNotIn(secret, details)
        a.close()
        self.assertEqual((rec.browser, self.errors), ([], []))

    def test_link_buttons_hidden_when_compact(self):
        """Thu gọn (chỉ hiện gợi ý): ẩn cả nhóm nút liên kết (GitHub, Báo lỗi / Góp ý, Ủng hộ). Có thêm nút Báo lỗi / Góp ý thì
        dòng trạng thái rộng hơn phần gợi ý, nên cửa sổ thu gọn rộng ra (đo được 552 -> 595 px ở 100 %, 825 -> 830 px ở 150 %,
        game đang mở, lúc Báo lỗi và Góp ý còn là hai nút). Ở 100 % và 150 %, hai thứ tiếng, cả khi đổi ngôn ngữ lúc đang thu gọn; hiện đầy đủ thì nhóm nút hiện lại."""
        links = ['github', 'report', 'sponsor']
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            bar, head = a.icons, a.icons.frame.master
            shown = lambda: [next(k for k, w in bar.buttons.items() if w is s) for s in bar.frame.pack_slaves()]
            self.assertEqual(shown(), [*bar.ORDER, *links])
            a.status = ('ok', (1920, 1080))
            a.toggle_compact()
            for lang in ('en', 'vi'):
                a.set_language(lang)
                a.root.update_idletasks()
                self.assertEqual(shown(), list(bar.ORDER), (scaling, lang))
                self.assertLessEqual(head.winfo_reqwidth(), a.tabs.winfo_reqwidth(), (scaling, lang))
            a.toggle_compact()
            self.assertEqual(shown(), [*bar.ORDER, *links])
            a.close()
        self.assertEqual(self.errors, [])

    def test_my_record_tab(self):
        b = fixture('battle.json')
        got = {'no': b['nicknameno'], 'world': b['worldCode'], 'name': 'Someone', 'season': None}
        asked = []

        def load(account, world, path):
            asked.append((account, world))
            if account == 'nobody':
                raise record.AccountError('No player called nobody on Foundry.')
            store = stove.Store(path)
            store.add_matches([b])
            store.db.close()
            return got
        with mock.patch.object(record, 'load', load):
            a = self.open(start=False)
            a.tabs.select(a.tab_record)
            a.root.update()
            self.assertEqual(asked, [])
            a.account_box.insert(0, 'nobody')
            a.load_record()
            self.wait(a, lambda: not a.record_busy)
            self.assertEqual((a.record_label['text'], a.cfg['account']), ('No player called nobody on Foundry.', None))
            a.account_box.delete(0, 'end')
            a.account_box.insert(0, 'Someone')
            a.load_record()
            self.wait(a, lambda: not a.record_busy)
            self.assertIn('1 of 1' if b['iswin'] == 1 else '0 of 1', a.record_stats['all']['text'])
            self.assertEqual(len(a.my_table.canvas.areas), 5)
            a.close()
            a = self.open(start=False)
            self.assertEqual(a.account_box.get(), 'Someone')
            a.tabs.select(a.tab_record)
            a.root.update()
            self.assertEqual(len(a.my_table.canvas.areas), 5)
            self.wait(a, lambda: a.record_fresh)
            a.close()
        self.assertEqual(asked, [('nobody', 'world_steam'), ('Someone', 'world_steam'), (got['no'], got['world'])])
        self.assertEqual(self.errors, [])

    def test_vietnamese(self):
        a = self.open(start=False)
        self.assertEqual(a.lang_box.winfo_manager(), 'grid')
        a.lang_box.current(1)
        a.lang_box.event_generate('<<ComboboxSelected>>')
        a.root.update()
        self.assertEqual((a.cfg['language'], a.advice_title['text'], a.tabs.tab(a.tab_data, 'text')), ('vi', 'Gợi ý pre-ban', 'Dữ liệu'))
        self.assertEqual((a.first_btn['text'], a.players_box.get(), a.data_more.label['text']),
                         ('Bạn pick trước', '1,000 người chơi, khoảng 40 phút', 'Nâng cao'))
        a.correct(('preban', 'me', 0), self.hero(a, 'Lisette'))
        a.correct(('preban', 'opp', 0), self.hero(a, 'Notos'))
        self.assertEqual(a.advice_title['text'], 'Pick #1 của bạn')
        a.show_hero(self.hero(a, 'Lisette'))
        self.assertEqual(a.pill['text'], '● Đang tải')
        a.close()
        b = self.open(start=False)
        self.assertEqual((b.cfg['language'], b.tabs.tab(b.tab_heroes, 'text')), ('vi', 'Tướng của tôi'))
        b.set_language('en')
        self.assertEqual((b.advice_title['text'], b.tabs.tab(b.tab_heroes, 'text'), b.lang_box.get()),
                         ('Pre-ban suggestions', 'My heroes', 'English'))
        b.close()
        self.assertEqual(self.errors, [])

    def test_owned_heroes_and_settings_are_kept(self):
        a = self.open(start=False)
        a.hero_grid.query.set('vildred')
        a.own_all(True)
        picked = set(a.owned)
        self.assertGreater(len(picked), 1)
        a.toggle_theme()
        a.toggle_compact()
        a.close()
        b = self.open(start=False)
        self.assertEqual((b.owned, b.cfg['theme'], b.cfg['compact']), (picked, 'light', True))
        self.assertEqual(int(b.adviser.owned.sum()), len(picked & set(b.adviser.codes)))
        b.close()
        with open(self.path('settings.json'), 'w') as f:
            f.write('{"theme": "pink", "players": "x", "pos": [1], "compact": 3}')
        self.assertEqual(app.load_settings(self.path('settings.json')), app.DEFAULTS)
        self.assertEqual(self.errors, [])

    def test_settings_of_the_wrong_type(self):
        """settings.json sửa tay: giá trị sai kiểu thì dùng mặc định, không làm hỏng tool lúc mở. Trước đây list / dict ở
        theme, language, players làm phép `in` báo lỗi (unhashable), còn 1000.0 lọt qua rồi thành --players 1000.0."""
        path = self.path('settings.json')
        good = {'theme': 'light', 'topmost': False, 'compact': True, 'sound': False, 'auto_update': False, 'players': 2000,
                'pos': [10, 20], 'account': {'no': 7, 'name': 'Someone', 'world': 'world_global'}, 'language': 'vi',
                'my_grade': 'legend', 'opp_grade': 'gold', 'rule': 'rta_cs_dodge_down_desc', 'source': 'emulator'}
        bad = {'theme': ['light'], 'topmost': 1, 'compact': 'yes', 'sound': None, 'auto_update': 1.0, 'players': 2000.0,
               'pos': [10.5, 20], 'account': {'no': 2 ** 70, 'name': 'Someone', 'world': 'world_global'}, 'language': {'vi': 1},
               'my_grade': ['legend'], 'opp_grade': 'diamond', 'rule': 5, 'source': ['emulator']}
        others = [('theme', 2.5), ('theme', {}), ('players', [2000]), ('players', True), ('language', ['vi']), ('language', 1.0),
                  ('account', {'no': 7.0, 'name': 'Someone', 'world': 'world_global'}),
                  ('account', {'no': 7, 'name': ['Someone'], 'world': 'world_global'}),
                  ('account', {'no': 7, 'name': 'Someone', 'world': ['world_global']}), ('account', {'no': 0, 'name': 'x', 'world': 'world_global'}),
                  ('rule', ''), ('rule', 'x' * 81), ('my_grade', 3)]
        for key, value in [*bad.items(), *others]:
            with open(path, 'w') as f:
                json.dump({**good, key: value}, f)
            self.assertEqual(app.load_settings(path), {**good, key: app.DEFAULTS[key]}, (key, value))
        with open(path, 'w') as f:
            json.dump(bad, f)
        self.assertEqual(app.load_settings(path), app.DEFAULTS)
        a = self.open(start=False)
        self.assertEqual((a.cfg['theme'], a.cfg['players'], type(a.cfg['players']), a.players_box.get(), i18n.get_language()),
                         ('dark', 1000, int, '1,000 players, about 40 minutes', 'en'))
        a.close()
        self.assertEqual(self.errors, [])

    def test_game_source_switch_and_language(self):
        a = self.open(start=False)
        self.assertEqual(a.cfg['source'], 'steam')
        self.assertEqual(a.source_buttons[1]['text'], 'Emulator')
        a.source_buttons[1].invoke()
        self.assertEqual((a.cfg['source'], a.status), ('emulator', ('emu_wait', None)))
        a.set_language('vi')
        self.assertEqual(a.source_buttons[1]['text'], 'Giả lập')
        a.close()
        self.assertEqual(app.load_settings(self.path('settings.json'))['source'], 'emulator')

    def test_source_change_waits_for_old_capture(self):
        a = self.open(start=False)
        old = mock.Mock(draft=None, rec=None)
        old.stopping.is_set.return_value = True
        old.is_alive.side_effect = [True, False, False]
        new = mock.Mock(draft=None, rec=None)
        a.watcher = old
        a.make_watcher = mock.Mock(return_value=new)
        a.source_buttons[1].invoke()
        old.stopping.set.assert_called_once()
        new.start.assert_not_called()
        a.post('watch_status', (old, 'ok', (1920, 1080)))
        a.root.after_cancel(a.poll_job)
        a.poll()
        new.start.assert_called_once()
        self.assertEqual(a.status, ('loading', None))
        a.close()

    def test_follows_a_draft(self):
        """Video ghép từ 4 ảnh của một trận thật: bàn chạy theo game, sửa tay được, file ghi lại cả phần sửa."""
        video = cv2.VideoWriter(self.path('v.avi'), cv2.VideoWriter_fourcc(*'MJPG'), 8, (1280, 720))
        for name, seconds in (('04_pick.jpg', 3), ('09_pick.jpg', 3), ('16_stage.jpg', 3), ('20_banned.jpg', 3)):
            for _ in range(8 * seconds):
                video.write(image(name))
        video.release()
        truth = fixture('match.json')
        a = self.open(video=self.path('v.avi'), speed=2.0)
        self.wait(a, lambda: a.live is not None)
        folder = a.live.folder
        self.wait(a, lambda: a.advice_title['text'] == 'Final ban')
        board = copy.deepcopy(a.live.picks)
        a.take(a.advice.rows[0], a.advice.rows[0][0])
        self.assertEqual((a.live.picks, a.hero_win.hero), (board, a.advice.rows[0][0]))
        self.assertIn('disabled', a.clear_btn.state())
        a.correct(('pick', 'opp', 0), 'c1001')
        self.wait(a, lambda: a.status[0] == 'ended')
        self.wait(a, lambda: a.live is None)
        d = a.board_draft
        self.assertEqual(d.picks['me'], truth['picks']['me'])
        self.assertEqual(d.picks['opp'], ['c1001', *truth['picks']['opp'][1:]])
        self.assertEqual(self.sounds, ['ban'])
        a.correct(('pick', 'opp', 0), truth['picks']['opp'][0])
        with open(os.path.join(folder, 'draft.json'), encoding='utf-8') as f:
            saved = json.load(f)
        self.assertEqual((saved['picks'], saved['corrected']), (truth['picks'], ['pick.opp.0']))
        a.close()
        self.assertEqual(self.errors, [])

    def test_update_runs_the_steps(self):
        posts = []
        u = app.Updater(lambda kind, data: posts.append((kind, data)), 300, datetime.datetime(2026, 12, 1))
        self.assertIn('2026-12-01T00:00:00', u.steps[1][1])
        self.assertEqual(u.progress('150 players, 9000 matches, 8 min', 0, 100), 50)
        self.assertIsNone(u.progress('done: 9000 matches', 0, 100))
        u.steps = [('One', ['-c', 'print("150 players, 9 matches, 1 min")'], 0, 50), ('Two', ['-c', 'raise SystemExit(3)'], 50, 100),
                   ('Three', ['-c', 'print("never")'], 100, 100)]
        u.run()
        self.assertIn(('update', (25.0, '150 players, 9 matches, 1 min')), posts)
        self.assertEqual((posts[-1][0], posts[-1][1][0]), ('updated', False))
        self.assertNotIn('never', str(posts))
        u = app.Updater(lambda kind, data: posts.append((kind, data)), 300, datetime.datetime(2026, 12, 1))
        u.steps = [('Long', ['-c', 'import time; time.sleep(60)'], 0, 100)]
        with real_python():
            u.start()
            while u.proc is None:
                time.sleep(0.01)
        u.stop()
        u.join(10)
        self.assertFalse(u.is_alive())
        self.assertIsNotNone(u.proc.poll())
        self.assertIn('continues', posts[-1][1][1])

    def test_when_to_update(self):
        now, day = datetime.datetime(2026, 12, 10, 12), lambda n: datetime.datetime(2026, 12, 10, 12) - datetime.timedelta(days=n)
        self.assertTrue(app.update_due({'since': None, 'finished': None}, now))
        self.assertFalse(app.update_due({'since': None, 'finished': day(2.9)}, now))
        self.assertTrue(app.update_due({'since': None, 'finished': day(3.1)}, now))
        self.assertEqual(app.update_since({'since': day(2), 'finished': day(6)}, now), day(2))
        for since in (None, day(8)):
            self.assertEqual(app.update_since({'since': since, 'finished': day(9)}, now), now - datetime.timedelta(hours=20))
        self.assertEqual(app.load_update(self.path('none.json')), {'since': None, 'finished': None, 'art': None})
        self.assertTrue(app.art_due({'since': None, 'finished': None, 'art': None}, now))
        self.assertFalse(app.art_due({'since': None, 'finished': day(0.5), 'art': None}, now))
        self.assertTrue(app.art_due({'since': None, 'finished': day(1.5), 'art': None}, now))
        self.assertFalse(app.art_due({'since': None, 'finished': day(2.0), 'art': day(0.5)}, now))
        self.assertTrue(app.art_due({'since': None, 'finished': day(2.0), 'art': day(1.1)}, now))

    def test_updates_by_itself(self):
        """Quá hạn thì tự chạy; đóng tool giữa chừng không hỏi và lần sau làm tiếp từ cùng mốc; xong rồi thì thôi."""
        state, steps = self.path('update.json'), [('Long', ['-c', 'import time; time.sleep(60)'], 0, 100)]
        app.save_update({'since': None, 'finished': datetime.datetime.now() - datetime.timedelta(days=4)}, state)
        real, made = app.Updater, []

        def updater(post, players, since, auto=False):
            made.append(real(post, players, since, auto))
            made[-1].steps = steps
            return made[-1]
        with mock.patch.object(app, 'Updater', updater), mock.patch.object(app.messagebox, 'askyesno') as ask:
            a = self.open(start=False)
            self.assertTrue(a.cfg['auto_update'])
            with real_python():
                a.auto_check()
                self.wait(a, lambda: made and made[0].proc)
            self.assertEqual((made[0].auto, a.tabs.tab(a.tab_data, 'text')), (True, 'Data (updating)'))
            a.close()
            made[0].join(10)
            self.assertIsNotNone(made[0].proc.poll())
            self.assertFalse(ask.called)
            since = app.load_update(state)['since']
            self.assertIsNotNone(since)
            steps[:] = [('Short', ['-c', 'print(1)'], 0, 100)]
            a = self.open(start=False)
            a.auto_check()
            self.assertEqual(app.load_update(state)['since'], since)
            with mock.patch.object(a, 'start_watcher'):
                self.wait(a, lambda: a.updater is None)
            self.assertIsNone(app.load_update(state)['since'])
            a.auto_check()
            self.assertEqual(len(made), 2)
            app.save_update({'since': None, 'finished': None}, state)
            a.auto_var.set(False)
            a.toggle_auto()
            with mock.patch.object(art, 'update', return_value=0) as art_update:
                a.auto_check()
                self.wait(a, lambda: not a.art_busy)
            self.assertEqual(len(made), 2)
            self.assertEqual(art_update.call_count, 1)
            a.close()
        self.assertFalse(app.load_settings(self.path('settings.json'))['auto_update'])
        self.assertEqual(self.errors, [])

    def test_auto_update_switch_slides(self):
        """Công tắc tự cập nhật: núm trượt qua các khung 'A<i>.Switch.TCheckbutton' rồi về 'Switch.TCheckbutton'; bấm lại giữa
        chừng thì huỷ lượt trượt cũ (ui_style.slide_switch)."""
        ui_style = sys.modules['ui_style']
        with mock.patch.object(ui_style, 'animations_on', lambda: True):
            a = self.open(start=False)
            sw = a.auto_switch
            a.auto_var.set(False)
            a.toggle_auto()
            self.assertEqual(str(sw.cget('style')), f'A{app.Skin.SWITCH_FRAMES}.Switch.TCheckbutton')
            first = sw._slide_job
            self.assertIsNotNone(first)
            a.auto_var.set(True)
            a.toggle_auto()
            self.assertNotEqual(sw._slide_job, first)
            self.assertNotIn(first, a.root.tk.call('after', 'info'))
            self.assertEqual(str(sw.cget('style')), 'A1.Switch.TCheckbutton')
            self.wait(a, lambda: sw._slide_job is None, 5)
            self.assertEqual(str(sw.cget('style')), 'Switch.TCheckbutton')
            self.assertTrue(a.cfg['auto_update'])
            a.close()
        self.assertEqual(self.errors, [])

    def test_art_checks_daily_between_full_updates(self):
        """Giữa hai đợt cập nhật dữ liệu 3 ngày, mỗi ngày tự chạy nhanh art.py một lần và nạp lại khi có ảnh mới."""
        state = self.path('update.json')
        app.save_update({'since': None, 'finished': datetime.datetime.now() - datetime.timedelta(days=2), 'art': None}, state)
        calls, reloaded = [], []
        a = self.open(start=False)
        with mock.patch.object(art, 'update', side_effect=lambda log=print: (calls.append(1), 2)[1]), \
                mock.patch.object(a, 'use_new_art', side_effect=lambda: reloaded.append(1)):
            a.auto_check()
            self.wait(a, lambda: not a.art_busy and len(reloaded) == 1)
            self.assertEqual((len(calls), len(reloaded)), (1, 1))
            self.assertIsNotNone(app.load_update(state)['art'])
            a.auto_check()
            self.assertEqual((len(calls), a.art_busy), (1, False))
        a.close()
        self.assertEqual(self.errors, [])

    def test_art_checks_daily_with_auto_update_off(self):
        """Tắt tự cập nhật dữ liệu trận vẫn kiểm ảnh tướng mới mỗi ngày (live 20/12: thiếu ảnh Psyche nên pre-ban thứ hai
        không nhận ra), và không chạy đợt cập nhật dữ liệu dù đã quá hạn."""
        state = self.path('update.json')
        app.save_update({'since': None, 'finished': datetime.datetime.now() - datetime.timedelta(days=12), 'art': None}, state)
        calls = []
        with mock.patch.object(app, 'Updater', side_effect=AssertionError('no full update when auto update is off')):
            a = self.open(start=False)
            a.auto_var.set(False)
            a.toggle_auto()
            with mock.patch.object(art, 'update', side_effect=lambda log=print: (calls.append(1), 0)[1]):
                a.auto_check()
                self.wait(a, lambda: not a.art_busy and app.load_update(state)['art'] is not None)
                self.assertEqual(len(calls), 1)
                a.auto_check()
                self.assertEqual(len(calls), 1)
            a.close()
        self.assertEqual(self.errors, [])

    def test_speed_tab(self):
        db, table = self.path('matches.db'), self.path('speed.json')
        a = self.open(start=False, speed_file=table)
        self.assertEqual([a.tabs.tab(tab, 'text') for tab in a.tabs.tabs()], ['Draft', 'My heroes', 'Speed', 'My record', 'Data'])
        a.tabs.select(a.tab_speed)
        a.root.update()
        look = lambda: (a.speed_result['text'], a.speed_sure['text'])
        note = next(widget for widget, key, _ in a._texts if key == 'speed_note')
        self.assertEqual(note['text'], 'Battles start with a small random push (up to 5%), so with close speeds either one may move first. '
                                       'Skills, artifacts or exclusive equipment that add combat readiness at the start are not counted.')
        self.assertEqual(look(), ('Type your speed and at least one enemy speed.', ''))
        for text in ('3x0', '3²', '①'):
            a.speed_boxes[0].insert(0, text)
            self.assertEqual(a.speed_boxes[0].get(), '')
        a.speed_boxes[0].insert(0, '300')
        self.assertEqual(look(), ('Type your speed and at least one enemy speed.', ''))
        a.speed_boxes[2].insert(0, '282')
        self.assertEqual(look(), ('You move first: 100%', 'Speed for a sure first turn: 297'))
        a.speed_boxes[0].delete(0, 'end')
        a.speed_boxes[0].insert(0, '282')
        self.assertEqual(look(), ('You move first: 50%', 'Speed for a sure first turn: 297'))
        a.speed_boxes[3].insert(0, '400')
        self.assertEqual(look(), ('You move first: 0%', 'Speed for a sure first turn: 422'))
        a.speed_boxes[3].delete(0, 'end')
        for box, value in ((0, '241'), (2, '229')):
            a.speed_boxes[box].delete(0, 'end')
            a.speed_boxes[box].insert(0, value)
        self.assertEqual(look(), ('You move first: >99%', 'Speed for a sure first turn: 242'))
        for box in (0, 2):
            a.speed_boxes[box].delete(0, 'end')
            a.speed_boxes[box].insert(0, '282')
        self.assertEqual(a.h2h_head['text'], 'Choose two heroes to see which one usually starts with more combat readiness.')
        for side, name in (('a', 'Arbiter Vildred'), ('b', 'Lone Crescent Bellona')):
            a.choose_h2h(side)
            self.assertEqual(a.picker.title(), 'Choose a hero')
            a.picker.grid_.query.set(name.lower())
            a.picker.grid_.on_click(a.picker.grid_.shown[0])
            self.assertEqual(a.h2h_btns[side]['text'], name)
        self.wait(a, lambda: not a.h2h['busy'])
        self.assertEqual(a.h2h_head['text'], 'No match data yet. Press Update data.')
        x, y = self.hero(a, 'Arbiter Vildred'), self.hero(a, 'Lone Crescent Bellona')
        row = lambda day, bar_x, bar_y: (day, f'{x} c2001 c2002 c2003 c2004', f'c3001 {y} c3002 c3003 c3004', [bar_x] * 5, [bar_y] * 5)
        speed_db(db, [row('2026-11-20', 100, 95)] * 10)
        speed.save_table(db, table)
        a.start_h2h()
        self.assertEqual(a.h2h_head['text'], 'Looking through the matches...')
        self.wait(a, lambda: not a.h2h['busy'])
        self.assertEqual(a.h2h_head['text'], 'Not enough matches with both heroes (fewer than 30)')
        speed_db(db, [row('2026-11-21', 90, 100)] * 30 + [row('2026-11-21', 90, 90)] * 10)
        speed.save_table(db, table)
        a.start_h2h()
        self.wait(a, lambda: not a.h2h['busy'])
        texts = lambda: (a.h2h_head['text'], a.h2h_line['text'], a.h2h_source['text'])
        self.assertEqual(texts(), ('Lone Crescent Bellona starts ahead of Arbiter Vildred in 60% of 50 matches, Arbiter Vildred in 20%',
                                   'In 20% both start with equal combat readiness, so they may move in either order\n'
                                   'Lone Crescent Bellona usually starts with about 11% more combat readiness than Arbiter Vildred',
                                   'From 50 World Arena matches with gear data, 20 Nov 2026 to 21 Nov 2026'))
        self.assertEqual(a.h2h_head['style'], 'Big.TLabel')
        a.h2h_loaded(x, y, {'n': 277, 'a_ahead': 111, 'b_ahead': 120, 'ties': 46, 'ratio': 1.03}, 35382, ['2026-11-01', '2026-11-29'],
                     None)
        self.assertEqual(texts(), ('Lone Crescent Bellona starts ahead of Arbiter Vildred in 43% of 277 matches, Arbiter Vildred in 40%',
                                   'In 17% both start with equal combat readiness, so they may move in either order\n'
                                   'Lone Crescent Bellona usually starts with about 3% more combat readiness than Arbiter Vildred',
                                   'From 35,382 World Arena matches with gear data, 1 Nov 2026 to 29 Nov 2026'))
        a.h2h_loaded(x, y, {'n': 1200, 'a_ahead': 600, 'b_ahead': 600, 'ties': 0, 'ratio': 1.001}, 1200, [], None)
        self.assertEqual(texts(), ('Lone Crescent Bellona starts ahead of Arbiter Vildred in 50% of 1,200 matches, Arbiter Vildred in 50%',
                                   'Lone Crescent Bellona usually starts with about the same combat readiness as Arbiter Vildred',
                                   'From 1,200 World Arena matches with gear data'))
        a.h2h_loaded(x, y, {'n': 300, 'a_ahead': 30, 'b_ahead': 270, 'ties': 0, 'ratio': 2.07}, 300, [], None)
        self.assertEqual(a.h2h_line['text'],
                         'Lone Crescent Bellona usually starts with about 2.1 times as much combat readiness as Arbiter Vildred')
        a.h2h_loaded(x, y, {'n': 300, 'a_ahead': 270, 'b_ahead': 30, 'ties': 0, 'ratio': 1 / 2.07}, 300, [], None)
        self.assertEqual(a.h2h_line['text'], 'Lone Crescent Bellona usually starts with about 52% less combat readiness than Arbiter Vildred')
        with open(table, 'w') as f:
            f.write('{"matches": 5')
        with mock.patch.object(app, 'LOGS', self.path('logs')):
            a.start_h2h()
            self.wait(a, lambda: not a.h2h['busy'])
        self.assertEqual(texts(), ('The match data could not be read. Details: logs/app_error.log', '', ''))
        self.assertTrue(os.path.exists(self.path('logs', 'app_error.log')))
        speed.save_table(db, table)
        a.start_h2h()
        self.wait(a, lambda: not a.h2h['busy'])
        a.set_language('vi')
        self.assertEqual(a.tabs.tab(a.tab_speed, 'text'), 'Tốc độ')
        self.assertEqual(look(), ('Bạn đi trước: 50%', 'Tốc độ để chắc chắn đi trước: 297'))
        self.assertEqual(note['text'], 'Lúc vào trận, thanh lượt được cộng thêm một chút ngẫu nhiên (tới 5%), nên tốc độ sát nhau thì ai '
                                       'cũng có thể đi trước. Không tính kỹ năng, artifact hay trang bị độc quyền cộng thanh lượt lúc vào trận.')
        self.assertEqual(texts(), ('Lone Crescent Bellona vào trận với thanh lượt cao hơn Arbiter Vildred ở 60% trong số 50 trận, '
                                   'Arbiter Vildred cao hơn ở 20%',
                                   'Ở 20% số trận đó, hai tướng vào trận với thanh lượt bằng nhau, nên tướng nào cũng có thể đi trước tướng kia\n'
                                   'Lone Crescent Bellona thường vào trận với thanh lượt cao hơn Arbiter Vildred khoảng 11%',
                                   'Từ 50 trận World Arena có dữ liệu trang bị, trong khoảng 20/11/2026 tới 21/11/2026'))
        a.toggle_theme()
        a.toggle_compact()
        self.assertEqual(a.tabs.select(), str(a.tab_draft))
        a.toggle_compact()
        a.close()
        self.assertEqual(self.errors, [])

    def test_tie_line_fits_one_line(self):
        """Dòng bằng thanh lượt (h2h_ties) tiếng Anh nằm gọn trên một dòng của ô Trong trận thật ở 100-175%, còn chừa ít nhất
        5% bề rộng (464/470 px là quá sát). Dài hơn thì ttk xuống dòng, để lại một mẩu ngắn ngay trên dòng 'usually starts...'."""
        a = self.open(start=False)
        font = tkfont.Font(root=a.root, font=a.style.lookup('Card.TLabel', 'font'))
        wrap = a.root.winfo_pixels(a.h2h_line['wraplength']) / a.skin.scale
        for scale in (1, 1.25, 1.5, 1.75):
            sized = tkfont.Font(root=a.root, family=font.actual('family'), size=-round(font.actual('size') * 96 / 72 * scale))
            for pct in ('100%', '>99%'):
                width = sized.measure(i18n.STRINGS['h2h_ties']['en'].format(pct=pct))
                self.assertLessEqual(width, 0.95 * round(wrap * scale), (scale, pct))
        a.close()
        self.assertEqual(self.errors, [])

    def test_missing_preban_highlight_and_art_check(self):
        a = self.open(start=False)
        try:
            d0 = app.Draft(0)
            a.board.render(d0, a.palette(), None)
            self.assertEqual(a.board.find_withtag('preban_miss'), ())
            d = app.Draft(10.0)
            d.last = 13.5
            d.stage = 'my_turn'
            d.correct('first_pick', 'me')
            d.correct(('preban', 'me', 0), 'c0001')
            d.correct(('preban', 'opp', 0), 'c0002')
            d.correct(('pick', 'me', 0), 'c0003')
            a.watcher = types.SimpleNamespace(draft=d, rec=None, stopping=types.SimpleNamespace(set=lambda: None))
            a.shown = None
            with mock.patch.object(a, 'start_art_update') as art_check:
                a.render()
                self.assertTrue(a.board.find_withtag('preban_miss'))
                self.assertEqual(art_check.call_count, 1)
                a.shown = None
                a.render()
                self.assertEqual(art_check.call_count, 1, 'only once per draft')
            d.correct(('preban', 'me', 1), 'c0004')
            d.correct(('preban', 'opp', 1), 'c0005')
            a.shown = None
            with mock.patch.object(a, 'start_art_update') as art_check:
                a.render()
                self.assertEqual(a.board.find_withtag('preban_miss'), ())
                self.assertEqual(art_check.call_count, 0)
        finally:
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def test_unreadable_hero_list_is_kept(self):
        with open(self.path('owned.txt'), 'w') as f:
            f.write('Vildred\nNobody At All\n')
        with mock.patch.object(app.messagebox, 'showwarning') as warn:
            a = self.open(start=False)
        self.assertTrue(warn.called)
        self.assertEqual(a.owned, set())
        self.assertTrue(os.path.exists(self.path('owned_unreadable.txt')))
        a.close()

    def test_stale_model_notice_and_no_overlap(self):
        """Mô hình quá 7 ngày VÀ tắt tự cập nhật: hiện nhắc ngắn ở cả 2 thứ tiếng, chế độ thu gọn,
        đổi lúc bật/tắt tự cập nhật, khi nạp lại dữ liệu, không đọc đĩa mỗi frame và không đè tiêu đề cột."""
        a = self.open(start=False)
        texts = lambda: [a.advice.itemcget(i, 'text') for i in a.advice.find_all() if a.advice.type(i) == 'text']
        try:
            a.model_time = datetime.datetime.now() - datetime.timedelta(days=6, hours=23)
            a.auto_var.set(False)
            a.toggle_auto()
            self.assertFalse(any('days old' in x for x in texts()))

            a.model_time = datetime.datetime.now() - datetime.timedelta(days=8)
            with mock.patch.object(os.path, 'getmtime', side_effect=AssertionError('no disk IO per frame')):
                a.shown = None
                a.render()
                self.assertTrue(any('Data is 8 days old.' in x for x in texts()))

                a.toggle_compact()
                note_items = [i for i in a.advice.find_all() if a.advice.type(i) == 'text' and 'Data is 8 days old.' in a.advice.itemcget(i, 'text')]
                header_items = [i for i in a.advice.find_all() if a.advice.type(i) == 'text' and a.advice.itemcget(i, 'text') == 'Picking first']
                self.assertTrue(note_items and header_items)
                self.assertLess(a.advice.bbox(note_items[0])[3], a.advice.bbox(header_items[0])[1])
                a.toggle_compact()

                a.set_language('vi')
                self.assertTrue(any('Dữ liệu đã cũ (8 ngày).' in x for x in texts()))
                a.set_language('en')

                a.auto_var.set(True)
                a.toggle_auto()
                self.assertFalse(any('days old' in x for x in texts()))

                a.auto_var.set(False)
                a.toggle_auto()
                self.assertTrue(any('days old' in x for x in texts()))

            with mock.patch.object(art, 'hero_names', return_value={'c9999': 'New Hero'}):
                a.use_new_art()
                self.assertEqual(a.adviser.name('c9999'), 'New Hero')

            with (mock.patch.object(os.path, 'getmtime', return_value=time.time()),
                  mock.patch.object(a, 'start_h2h'), mock.patch.object(a, 'start_watcher')):
                a.use_new_data()
            self.assertFalse(any('days old' in x for x in texts()))
        finally:
            a.close()
        self.assertEqual(self.errors, [])

    def test_set_active_pauses_and_resumes_watcher(self):
        created = []

        class FakeWatcher:
            def __init__(self):
                self.stopping = app.threading.Event()
                self.draft = None
                self.rec = None
                self.started = False

            def start(self):
                self.started = True

            def is_alive(self):
                return self.started and not self.stopping.is_set()

        a = self.open(start=False)
        try:
            a.make_watcher = lambda: (created.append(FakeWatcher()) or created[-1])
            a.start_watcher()
            w1 = created[-1]
            self.assertIs(a.watcher, w1)
            self.assertTrue(w1.started)

            a.set_active(False)
            self.assertIsNone(a.watcher)
            self.assertTrue(w1.stopping.is_set())
            self.assertEqual(a.status, ('idle', None))
            self.assertEqual(a.pill['text'], '● Ready')
            a.set_language('vi')
            self.assertEqual(a.pill['text'], '● Sẵn sàng')
            a.set_language('en')

            a.set_active(True)
            w2 = created[-1]
            self.assertIs(a.watcher, w2)
            self.assertEqual(len(created), 2)
            self.assertTrue(w2.started)

            w2.draft = Draft(10.0)
            w2.draft.stage = 'my_turn'
            a.set_active(False)
            self.assertIs(a.watcher, w2)
            self.assertFalse(w2.stopping.is_set())
            self.assertTrue(w2.is_alive())
        finally:
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def test_correction_is_saved_without_a_ready_watcher(self):
        a = self.open(start=False)
        try:
            d = Draft(10.0)
            d.folder = self.path('drafts/20261222_200000_000')
            os.makedirs(d.folder)
            a.board_draft = d
            for watcher, name in ((None, 'Estelle'), (types.SimpleNamespace(draft=None, rec=None), 'Lisette')):
                with self.subTest(watcher=watcher):
                    a.watcher, hero = watcher, self.hero(a, name)
                    a.correct(('pick', 'me', 0), hero)
                    with open(os.path.join(d.folder, 'draft.json'), encoding='utf-8') as f:
                        saved = json.load(f)
                    self.assertEqual((saved['picks']['me'][0], saved['names']), (hero, {hero: name}))
        finally:
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])


class DownloadTest(unittest.TestCase):
    """Dữ liệu tải về không được tin: mã lạ không thành tên file, nội dung không phải ảnh không được ghi."""

    def test_bad_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = cv2.imencode('.png', np.zeros((4, 4, 3), np.uint8))[1].tobytes()
            rows = [{'code': c, 'name': c} for c in ('efa01', 'efa02', '../../evil', 'C:/evil', 'a\\b', '')]

            def fetch(url, timeout=60):
                return json.dumps({'en': rows}).encode() if url.endswith('.json') else b'<html>' if 'efa02' in url else good
            with mock.patch.object(art, 'fetch', fetch), mock.patch.object(art, 'ART', os.path.join(tmp, 'a', 'b', 'art')), \
                    mock.patch.object(art, 'ITEMS', os.path.join(tmp, 'items.json')):
                art.update_items(log=lambda text: None)
                self.assertEqual(sorted(art.item_names()['artifacts']), ['efa01', 'efa02'])
            files = sorted(f for _, _, names in os.walk(tmp) for f in names)
            self.assertEqual(files, ['efa01.png', 'efa01.png', 'items.json'])

    def test_too_large(self):
        with mock.patch.object(art, 'MAX_BYTES', 10), mock.patch('urllib.request.urlopen', lambda *a, **k: io.BytesIO(b'x' * 11)):
            with self.assertRaises(ValueError):
                art.fetch('https://example.com')


class RecorderTest(unittest.TestCase):
    def test_single_image_per_feed_and_resize(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs = []
            rec = watch.Recorder(out=tmp, log=logs.append)
            folder = os.path.join(tmp, '20261220_120000_000')
            os.makedirs(folder)
            d = Draft(1.0)
            d.folder = folder
            rec.tracker.draft = d
            img_1440 = np.zeros((1440, 2560, 3), dtype=np.uint8)
            with mock.patch.object(rec.vision, 'read', return_value={}), \
                    mock.patch.object(rec.tracker, 'update', return_value=[
                        ('pick', ('me', 0, 'c0001')), ('stage', 'opp_turn')]):
                rec.feed(2.0, img_1440)
            jpgs = sorted(f for f in os.listdir(folder) if f.endswith('.jpg'))
            self.assertEqual(len(jpgs), 1)
            self.assertTrue(any('pick' in line for line in logs))
            self.assertTrue(any("opponent's turn" in line for line in logs))
            saved_big = cv2.imdecode(np.fromfile(os.path.join(folder, jpgs[0]), np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(saved_big.shape[:2], (1080, 1920))
            img_720 = np.zeros((720, 1280, 3), dtype=np.uint8)
            rec._save(img_720, 'pick')
            jpgs = sorted(f for f in os.listdir(folder) if f.endswith('.jpg'))
            saved_small = cv2.imdecode(np.fromfile(os.path.join(folder, jpgs[1]), np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(saved_small.shape[:2], (720, 1280))

    def test_prune_drafts_count_bytes_active_and_foreign(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = [f'20261220_10000{i}_000' for i in range(5)]
            for name in names:
                p = os.path.join(tmp, name)
                os.makedirs(p)
                with open(os.path.join(p, 'a.jpg'), 'wb') as f:
                    f.write(b'x' * 100)
            os.makedirs(os.path.join(tmp, 'notes'))
            with open(os.path.join(tmp, 'keep.txt'), 'w') as f:
                f.write('stay')
            active = os.path.join(tmp, names[0])
            watch.prune_drafts(tmp, keep=2, max_bytes=10_000, active=active)
            left = set(os.listdir(tmp))
            self.assertEqual(left, {names[0], names[3], names[4], 'notes', 'keep.txt'})
            watch.prune_drafts(tmp, keep=10, max_bytes=150, active=active)
            left = set(os.listdir(tmp))
            self.assertEqual(left, {names[0], names[4], 'notes', 'keep.txt'})

    def test_prepare_shots_and_report_zip(self):
        """prepare_shots: ưu tiên theo trận mới nhất và mốc (đầu, cuối, giữa) trước ảnh phụ, sắp theo số khung,
        thu nhỏ tối đa rộng 1280 (không phóng to), JPEG 80, bỏ ảnh hỏng/thiếu, tôn trọng MAX_ZIP và giữ nguyên file gốc."""
        with tempfile.TemporaryDirectory() as tmp:
            drafts = os.path.join(tmp, 'drafts')
            data_dir = os.path.join(tmp, 'data')
            os.makedirs(data_dir)
            big = np.full((1440, 2560, 3), 120, np.uint8)
            small = np.full((480, 640, 3), 80, np.uint8)
            big_jpg = cv2.imencode('.jpg', big, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()
            small_jpg = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()

            match_names = [f'20261220_10000{i}_000' for i in range(6)]
            for idx, mname in enumerate(match_names):
                mdir = os.path.join(drafts, mname)
                os.makedirs(mdir)
                with open(os.path.join(mdir, 'draft.json'), 'w', encoding='utf-8') as f:
                    json.dump({'player': 'SecretPlayer', 'idx': idx}, f)
                for fname, payload in (('1_preban.jpg', big_jpg), ('2_pick.jpg', small_jpg),
                                       ('10_ban.jpg', small_jpg), ('corrupt.jpg', b'not-a-jpg')):
                    with open(os.path.join(mdir, fname), 'wb') as f:
                        f.write(payload)
            orig_size = os.path.getsize(os.path.join(drafts, match_names[5], '1_preban.jpg'))

            instance = types.SimpleNamespace(cfg=app.DEFAULTS, drafts=drafts)

            def make_file(pictures):
                with mock.patch.object(app, 'LOGS', tmp), mock.patch.object(tempfile, 'gettempdir', return_value=tmp):
                    return app.App.report_files(instance, pictures)

            called = []

            def spy_prepare(shots):
                called.append(len(shots))
                yield from watch.prepare_shots(shots)

            ctx = {'tool': 'Draft Helper', 'key': 'draft-helper', 'version': '1.0', 'data': data_dir,
                   'details': lambda: [], 'last_error': lambda: '', 'log_tail': lambda: '',
                   'make_file': make_file, 'prepare_shots': spy_prepare, 'names': lambda: ['SecretPlayer']}

            z0 = report.make_zip(ctx, False)
            self.assertEqual(called, [])
            with zipfile.ZipFile(z0) as z:
                self.assertEqual(z.namelist(), ['details.txt', 'settings.txt'])

            z1 = report.make_zip(ctx, True)
            self.assertEqual(len(called), 1)
            with zipfile.ZipFile(z1) as z:
                names = z.namelist()
                self.assertFalse(any(match_names[0] in n for n in names))
                self.assertFalse(any('corrupt.jpg' in n for n in names))
                self.assertIn(f'drafts/{match_names[5]}/draft.json', names)
                self.assertNotIn('SecretPlayer', z.read(f'drafts/{match_names[5]}/draft.json').decode('utf-8'))
                self.assertIn('<player>', z.read(f'drafts/{match_names[5]}/draft.json').decode('utf-8'))
                json_pos = max(i for i, n in enumerate(names) if n.endswith('.json'))
                jpg_pos = min(i for i, n in enumerate(names) if n.endswith('.jpg'))
                self.assertLess(json_pos, jpg_pos)
                img_big = cv2.imdecode(np.frombuffer(z.read(f'drafts/{match_names[5]}/1_preban.jpg'), np.uint8), cv2.IMREAD_COLOR)
                img_small = cv2.imdecode(np.frombuffer(z.read(f'drafts/{match_names[5]}/2_pick.jpg'), np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(img_big.shape[:2], (720, 1280))
                self.assertEqual(img_small.shape[:2], (480, 640))
            self.assertEqual(os.path.getsize(os.path.join(drafts, match_names[5], '1_preban.jpg')), orig_size)

            self.assertEqual([n for n in names if n.endswith('.jpg')],
                             [f'drafts/{m}/{fn}' for fn in ('1_preban.jpg', '10_ban.jpg', '2_pick.jpg')
                              for m in reversed(match_names[1:])])
            src = os.path.join(drafts, match_names[-1], '2_pick.jpg')
            frames = [(f'm/{i}_pick.jpg', src) for i in (10, 3, 1, 4, 2)]
            frames += [('older/01_stage.jpg', src + '.missing'), ('other/01_stage.jpg', os.path.join(drafts, match_names[-1], 'corrupt.jpg'))]
            self.assertEqual([arc for arc, _ in watch.prepare_shots(frames)],
                             [f'm/{i}_pick.jpg' for i in (1, 10, 3, 2, 4)])

            decoded = []

            def counted_shots(shots):
                for arc, data in watch.prepare_shots(shots):
                    decoded.append(arc)
                    yield arc, data

            ctx_lim = {**ctx, 'prepare_shots': counted_shots}
            with mock.patch.object(report, 'MAX_ZIP', 12_000):
                z2 = report.make_zip(ctx_lim, True)
            self.assertLessEqual(os.path.getsize(z2), 12_000)
            self.assertLess(len(decoded), len(make_file(True)))

            self.assertEqual(len(decoded), 1)


if __name__ == '__main__':
    unittest.main()
