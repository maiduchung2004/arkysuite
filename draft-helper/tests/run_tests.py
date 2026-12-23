"""python tests/run_tests.py"""
import copy
import datetime
import gc
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import traceback
import types
import unittest
import urllib.error
import urllib.parse
import zipfile
from unittest import mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _common        # noqa: E402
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
import widgets        # noqa: E402
from tracker import (CLOCK_GAP, END_AFTER, MISREAD, RESUME_WITHIN, SIDES, TURNS, Draft, Tracker, Turn, first_picker,    # noqa: E402
                     other, same_match, time_left, time_low)

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tests'))
from fakes import sandbox_report    # noqa: E402
import doubts         # noqa: E402
import screens        # noqa: E402
import test_doubts    # noqa: E402
import test_iphone    # noqa: E402
import test_screens   # noqa: E402
from test_report_send import FakeFeedback     # noqa: E402


def load_tests(loader, tests, pattern):
    tests.addTests(loader.loadTestsFromModule(module) for module in (test_screens, test_doubts, test_iphone))
    return tests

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

    def test_same_match_after_a_break(self):
        """same_match: đọc lại đủ các pick cũ (hoặc pre-ban của đối thủ khi chưa có pick) thì là cùng trận; ô sửa tay không tính."""
        mine, theirs = ['c0001', 'c0002'], ['c0003', 'c0004']

        def draft(start, picks=(), prebans=(*mine, *theirs), stage='my_turn'):
            d = Draft(start)
            d.last, d.stage = start + 2, stage
            for i, hero in enumerate(picks):
                d.picks['me' if i > 4 else 'opp'][i % 5] = hero
            for counter, hero in zip(d._prebans, prebans):
                counter.update([hero] if hero else [])
            return d
        old, bare, ten = draft(0, ['c0010', 'c0011']), draft(0), [f'c00{n}' for n in range(10, 20)]
        for name, before, after, want in (
                ('same picks', old, draft(20, ['c0010', 'c0011']), True),
                ('one more pick', old, draft(20, ['c0010', 'c0011', 'c0012']), True),
                ('cards not read yet', old, draft(20), None),
                ('one card not read yet', old, draft(20, ['c0010']), None),
                ('no pre-bans on the final ban screen', old, draft(20, ['c0010', 'c0011'], ()), True),
                ('another pick', old, draft(20, ['c0012']), False),
                ('other pre-bans', old, draft(20, (), (*mine, 'c0005', 'c0006')), False),
                ('same picks, one opponent pre-ban differs', old, draft(20, ['c0010', 'c0011'], (*mine, 'c0003', 'c0006')), None),
                ('back on the formation screen', draft(0, ten), draft(20, ten, (), 'ready'), True),
                ('picking again after ten picks', draft(0, ten), draft(20, (), ()), False),
                ('no pick yet, same pre-bans', bare, draft(20), True),
                ('only my usual pre-bans', bare, draft(20, (), mine), None),
                ('one opponent pre-ban differs', bare, draft(20, (), (*mine, 'c0003', 'c0006')), None),
                ('nothing read', bare, draft(20, (), ()), None),
                ('too late', old, draft(3 + RESUME_WITHIN, ['c0010', 'c0011']), False)):
            self.assertIs(same_match(before, after), want, name)
        old.correct(('pick', 'opp', 0), 'c0020')
        self.assertIs(same_match(old, draft(20, ['c0010', 'c0011'])), True)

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


class TurnClock(unittest.TestCase):
    """time_left: đồng hồ tự tính của lượt. Đối thủ pick trước; board(n): bàn ngay khi lượt n + 1 bắt đầu."""

    @staticmethod
    def board(turns, extra=0):
        n = {side: sum(size for role, size in TURNS[:turns] if role == rank) for side, rank in (('me', 'second'), ('opp', 'first'))}
        mover = 'opp' if turns % 2 == 0 else 'me'
        n[mover] += extra
        return [f'c1{i:03}' for i in range(n['me'])], [f'c2{i:03}' for i in range(n['opp'])]

    def read(self, tracker, clock, seconds, stage, turns, extra=0, period=0.25):
        """Đọc lại cùng một màn hình trong `seconds` giây; trả về đồng hồ ở lần đọc cuối."""
        end = clock[0] + seconds
        while clock[0] + period <= end + 1e-6:
            clock[0] += period
            tracker.update(clock[0], stage and Tracking.pick_frame(stage, *self.board(turns, extra)))
        return tracker.draft and time_left(tracker.draft, clock[0])

    def test_counts_from_the_first_read_of_the_new_label(self):
        tracker, clock = Tracker(), [0.0]
        self.assertIsNone(self.read(tracker, clock, 10, 'opp_turn', 0))
        self.assertIsNone(self.read(tracker, clock, 0.5, 'my_turn', 0))
        self.assertEqual(tracker.draft.stage, 'opp_turn')
        self.assertEqual(self.read(tracker, clock, 9.5, 'my_turn', 1), 51)
        self.assertEqual(self.read(tracker, clock, 5, 'my_turn', 1, 1), 46)
        self.assertEqual(self.read(tracker, clock, 10, 'opp_turn', 2), 51)
        self.assertEqual(self.read(tracker, clock, 10, 'my_turn', 3), 51)
        self.assertEqual(self.read(tracker, clock, 70, 'opp_turn', 4), None)
        self.assertEqual(self.read(tracker, clock, 10, 'my_turn', 5), 21)
        self.assertEqual(self.read(tracker, clock, 10, 'ban', 6), 21)
        self.assertEqual(self.read(tracker, clock, 10, 'ready', 6), 21)
        self.assertEqual(self.read(tracker, clock, 20, 'ready', 6), 1)
        self.assertIsNone(self.read(tracker, clock, 5, 'ready', 6))

    def test_no_clock_when_it_would_be_a_guess(self):
        def turn(gap=0.0, before=0, stage='my_turn', turns=1):
            tracker, clock = Tracker(), [0.0]
            self.read(tracker, clock, 10, 'opp_turn', before)
            if gap:
                self.read(tracker, clock, gap, None, 0)
            return self.read(tracker, clock, 10, stage, turns), tracker, clock
        self.assertEqual(turn(gap=1.5)[0], 50)
        self.assertIsNone(turn(gap=2.5)[0])
        self.assertEqual(turn(before=2, turns=3)[0], 51)
        left, tracker, clock = turn()
        self.assertEqual(time_left(tracker.draft, clock[0] + CLOCK_GAP), left - CLOCK_GAP)
        self.assertIsNone(time_left(tracker.draft, clock[0] + CLOCK_GAP + 0.1))
        tracker.draft.turn.cards = 1
        self.assertIsNone(time_left(tracker.draft, clock[0]))
        tracker.draft.turn.cards = 0
        tracker.draft.correct('first_pick', 'me')
        self.assertIsNone(time_left(tracker.draft, clock[0]))
        tracker.draft.correct('first_pick', None)
        self.assertEqual(time_left(tracker.draft, clock[0]), left)
        with mock.patch.object(Draft, 'first_pick', None):
            self.assertIsNone(time_left(tracker.draft, clock[0]))

    def test_one_wrong_label_does_not_restart_the_turn(self):
        tracker, clock = Tracker(), [0.0]
        self.read(tracker, clock, 10, 'opp_turn', 0)
        self.assertEqual(self.read(tracker, clock, 10, 'my_turn', 1), 51)
        turn = tracker.draft.turn
        self.read(tracker, clock, 0.25, 'ready', 1)
        self.assertIsNot(tracker.draft.turn, turn)
        self.assertEqual(self.read(tracker, clock, 9.75, 'my_turn', 1), 41)
        self.assertIs(tracker.draft.turn, turn)

    def test_wrong_labels_do_not_restart_the_turn_at_any_reading_pace(self):
        for period in (0.25, 1.0):
            for extra in (0, 1):
                for wrong in (['opp_turn'], ['opp_turn'] * 2, ['ready'], ['ban', 'opp_turn'], ['opp_turn', 'my_turn', 'opp_turn']):
                    if period * (len(wrong) + 1) > MISREAD:
                        continue
                    with self.subTest(period=period, extra=extra, wrong=wrong):
                        tracker, clock = Tracker(), [0.0]
                        self.read(tracker, clock, 10, 'opp_turn', 0, period=period)
                        self.read(tracker, clock, 5, 'my_turn', 1, period=period)
                        left = self.read(tracker, clock, 5, 'my_turn', 1, extra, period)
                        self.assertIn(left, (50, 51))
                        turn, at = tracker.draft.turn, clock[0]
                        for stage in wrong:
                            self.read(tracker, clock, period, stage, 1, extra, period)
                        now = self.read(tracker, clock, 10, 'my_turn', 1, extra, period)
                        self.assertIs(tracker.draft.turn, turn)
                        self.assertAlmostEqual(left - now, clock[0] - at, delta=1)

    def test_a_short_look_at_the_opponent_turn_is_not_a_wrong_label(self):
        """Lượt đối thủ chỉ được đọc trong chốc lát (mất hình gần hết lượt đó) mà bàn đã thêm thẻ của họ thì lượt sau là lượt mới; thẻ của
        họ không đọc được thì dựa vào thời gian."""
        for period in (0.25, 1.0):
            for gap, seen, turns in ((10, 1, 3), (0, 2, 3), (0, 5, 2)):
                with self.subTest(period=period, gap=gap, seen=seen, turns=turns):
                    tracker, clock = Tracker(), [0.0]
                    self.read(tracker, clock, 10, 'opp_turn', 0, period=period)
                    self.read(tracker, clock, 10, 'my_turn', 2, period=period)
                    turn = tracker.draft.turn
                    self.read(tracker, clock, gap, None, 0, period=period)
                    self.read(tracker, clock, seen, 'opp_turn', turns, period=period)
                    left = self.read(tracker, clock, 10, 'my_turn', turns, period=period)
                    self.assertIsNot(tracker.draft.turn, turn)
                    self.assertEqual(tracker.draft.turn.stage, 'my_turn')
                    if turns == 3:
                        self.assertIn(left, (50, 51))

    def test_low_time_only_while_a_pick_is_missing(self):
        tracker, clock = Tracker(), [0.0]
        low = lambda *args, **kw: (time_low(tracker.draft, self.read(tracker, clock, *args, **kw)))
        self.read(tracker, clock, 10, 'opp_turn', 0)
        self.assertFalse(low(49, 'my_turn', 1))
        self.assertTrue(low(2, 'my_turn', 1))
        self.assertTrue(low(2, 'my_turn', 1, 1))
        self.assertFalse(low(1, 'my_turn', 2))
        self.assertFalse(low(55, 'opp_turn', 2))
        self.assertLess(time_left(tracker.draft, clock[0]), 10)

    def test_agrees_with_the_game_in_the_saved_drafts(self):
        """Mọi con số nhìn thấy trên ảnh của ba trận thật (giờ lưu ảnh, chữ trên đồng hồ, con số) lệch không quá 1 giây. Ảnh đầu của lượt
        mình lưu sau khi Tracker đã chờ thẻ của đối thủ, nên chữ mới được đọc từ trước đó: ít nhất TURN_SETTLE giây. period: thời gian
        giữa hai lần đọc của trận đó."""
        checked = 0
        for n, match in enumerate(fixture('clock.json')):
            period, frames, tracker, now, turns = match['period'], match['frames'], Tracker(), -5.0, 0
            wait = {0.28: 0.84, 1.0: 1.0}[period]
            for k, (at, stage, number) in enumerate(frames):
                before = frames[k - 1][1] if k else stage
                turns += before != stage and stage != 'ready'
                starts = at - (wait if before == 'opp_turn' != stage else 0)
                while now + period < starts - 0.01:
                    now += period
                    tracker.update(now, Tracking.pick_frame(before, *self.board(turns - (before != stage and stage != 'ready'))))
                now = starts - period if before != stage else now
                while now < at - 0.01:
                    now = min(now + period, at)
                    tracker.update(now, Tracking.pick_frame(stage, *self.board(turns)))
                left = time_left(tracker.draft, at)
                if turns == 0:
                    self.assertIsNone(left)
                elif number is not None:
                    self.assertIsNotNone(left, (n, k))
                    self.assertLessEqual(abs(left - number), 1, (n, k, stage, number, left))
                    checked += 1
        self.assertEqual(checked, 51)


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

    def test_a_wrong_ban_mark_does_not_come_back(self):
        """Không bị ban: bỏ dấu, giữ tướng; máy không đánh dấu lại thẻ đó dù vẫn đọc thấy tối, nhưng vẫn nhận ra thẻ khác bị ban."""
        frame = Tracking.pick_frame('ready', *([[f'c00{n + i:02d}' for i in range(5)] for n in (0, 10)]))
        tracker = Tracker()

        def read(*dark):
            for i, card in enumerate(frame['opp']):
                card['dimmed'] = i in dark
            for _ in range(8):
                clock[0] += 0.25
                tracker.update(clock[0], frame)
            return tracker.draft.banned['opp']
        clock = [0.0]
        self.assertEqual(read(1), 1)
        d, hero = tracker.draft, 'c0011'
        d.correct(('not_banned', 'opp', 1), True)
        self.assertEqual((d.banned['opp'], d.picks['opp'][1]), (None, hero))
        self.assertIn('not_banned.opp.1', json.loads(json.dumps(d.to_dict()))['corrected'])
        self.assertIsNone(read(1))
        self.assertEqual(read(1, 3), 3)
        d.correct(('banned', 'opp'), 1)
        self.assertEqual((read(3), ('not_banned', 'opp', 1) in d.fixed), (1, False))
        d.correct(('not_banned', 'opp', 1), True)
        d.correct(('pick', 'opp', 1), None)
        self.assertEqual((d.banned['opp'], ('not_banned', 'opp', 1) in d.fixed), (None, False))

    def test_closest_guesses_of_an_unread_card(self):
        """Chỉ ghi các lần đoán đủ gần của thẻ chưa đọc được; ô trống cũng ra một tướng giống nhất nhưng gain gần 0 nên không tính."""
        def card(guess, score, gain):
            return {'hero': None, 'state': 'locked', 'dimmed': False, 'guess': guess, 'score': score, 'gain': gain}
        tracker, frame = Tracker(), Tracking.pick_frame('my_turn', opp=['c0001'])
        for tick, (guess, score, gain) in enumerate(((None, 0.0, 0.0), ('c0005', 0.6, 0.4), ('c0006', 0.7, 0.4), ('c0005', 0.6, 0.4),
                                                     ('c0007', 0.8, 0.1), ('c0008', 0.4, 0.4))):
            frame['me'][0] = card(guess, score, gain)
            frame['prebans'] = [card(guess, score, gain) for _ in range(4)]
            tracker.update(tick / 4, frame)
        d = tracker.draft
        for key in (('pick', 'me', 0), ('preban', 'opp', 1)):
            self.assertEqual(d.guesses(key), ['c0005', 'c0006'])
        self.assertEqual((d.guesses(('pick', 'opp', 0)), d.guesses(('pick', 'me', 3))), ([], []))
        self.assertIsNone(d.picks['me'][0])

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

    def test_turn_titles_and_mates(self):
        """Tiêu đề nói rõ lượt ai, pick số mấy; tướng đầu của lượt mình pick hai tướng có các cặp với gợi ý số 1, theo thứ tự thẻ."""
        d = Draft(0)
        d.correct('first_pick', 'me')
        want = ['Your turn · pick #1', "Opponent's turn · pick #2 and #3", "Opponent's turn · pick #3", 'Your turn · pick #4 and #5',
                'Your turn · pick #5', "Opponent's turn · pick #6 and #7", "Opponent's turn · pick #7", 'Your turn · pick #8 and #9',
                'Your turn · pick #9', "Opponent's turn · pick #10"]
        for step, (role, slot) in enumerate(train.ORDER):
            d.stage = 'my_turn' if role == 0 else 'opp_turn'
            v = advisor.view(self.a, d)
            self.assertEqual(v['title'], want[step])
            self.assertEqual(len(v['rows']), advisor.SUGGESTIONS)
            self.assertEqual(v['lead'], i18n.t('order_line' if role == 0 else 'note_opp'))
            if step in (4, 8):
                gone = [*d.picks['me'], *d.picks['opp']]
                self.assertEqual(v['mates'], [(h,) for h in self.a.partners(d.picks['me'][slot - 1], [h for h in gone if h])], step)
                self.assertEqual(v['mates_title'], f"Goes best with {self.a.name(d.picks['me'][slot - 1])}")
                d.correct(('pick', 'me', slot), f'c00{step + 4:02d}')
                continue
            self.assertEqual(len(v['mates']), advisor.MATES if step in (3, 7) else 0, step)
            for heroes in v['mates']:
                self.assertIn(v['rows'][0]['hero'], heroes)
            if v['mates']:
                self.assertEqual(len({h for heroes in v['mates'] for h in heroes}), advisor.MATES + 1)
                everything = {p['heroes'] for p in self.a.pairs(role, d.picks['me'][:slot], d.picks['opp'][:slot + 1 if step == 7 else slot],
                                                                k=10 ** 4)}
                self.assertLessEqual(set(v['mates']), everything)
            d.correct(('pick', 'me' if role == 0 else 'opp', slot), f'c00{step + 4:02d}')

    def test_replies_to_the_picks_of_the_opponent(self):
        """Tướng để đáp trả: chỉ có khi đối thủ còn thẻ trước lượt kế của mình; đúng bằng trung bình lượt pick của mình trên từng thẻ
        đối thủ có thể chọn; chỉ tướng mình có, không trùng tướng đã lấy hay pre-ban."""
        a, prebans = self.a, ['c0020', 'c0021']
        self.assertEqual(a.replies(advisor.FIRST, [], [], prebans), [])
        self.assertEqual(a.replies(advisor.FIRST, ['c0004'], ['c0005', 'c0006'], prebans), [])
        self.assertEqual(a.replies(advisor.FIRST, [f'c00{n:02d}' for n in range(4, 9)], ['c0010'] * 4, prebans), [])
        with mock.patch.object(advisor, 'REPLY_POOL', a.n):
            got = a.replies(advisor.SECOND, ['c0004', 'c0005'], ['c0006', 'c0007'], prebans, k=a.n)
            mine, theirs, gone = a._ids(['c0004', 'c0005']), a._ids(['c0006', 'c0007']), a._ids(prebans)
            chance = a._shares(advisor.FIRST, theirs, mine, gone, 2)
            want = sum(chance[h] * a._shares(advisor.SECOND, mine, [*theirs, h], gone, 2) for h in np.flatnonzero(chance))
        for row in got:
            self.assertAlmostEqual(row['share'], float(want[a.ix[row['hero']]]), places=4)
        self.assertEqual([r['share'] for r in got], sorted((r['share'] for r in got), reverse=True))
        for mine, theirs in ((['c0004'], []), (['c0004'], ['c0005']), (['c0004', 'c0006', 'c0007'], ['c0005', 'c0008'])):
            got = [r['hero'] for r in a.replies(advisor.FIRST, mine, theirs, prebans)]
            self.assertEqual(len(got), 3)
            self.assertFalse(set(got) & {*mine, *theirs, *prebans})
        self.assertIn(self.KILLER, [r['hero'] for r in a.replies(advisor.FIRST, ['c0004'], [self.VICTIM], prebans)])
        self.assertLessEqual({r['hero'] for r in self.few.replies(advisor.FIRST, ['c0005'], [], prebans)}, {'c0006'})

    def test_replies_are_called_an_estimate(self):
        d = Draft(0)
        d.correct('first_pick', 'me')
        d.correct(('preban', 'me', 0), 'c0020')
        self.assertEqual((advisor.view(self.a, d)['kind'], advisor.view(self.a, d)['replies']), ('pick', []))
        d.correct(('pick', 'me', 0), 'c0004')
        v = advisor.view(self.a, d)
        self.assertEqual((v['kind'], len(v['replies'])), ('opp_pick', 3))
        self.assertIn(i18n.t('replies_title'), ' '.join(advisor.lines(self.a, v)))
        for lang, words in (('en', ('counter', 'beat', 'strong against')), ('vi', ('khắc', 'counter', 'thắng được'))):
            i18n.set_language(lang)
            self.addCleanup(i18n.set_language, 'en')
            said = i18n.t('replies_title').lower()
            self.assertIn({'en': 'estimate', 'vi': 'ước tính'}[lang], said)
            for word in words:
                self.assertNotIn(word, said)
                self.assertNotIn(word, i18n.t('tip_col_replies').lower())

    def test_heroes_that_go_best_with_the_first_card(self):
        a = copy.copy(self.a)
        a.m = {**self.a.m, 'v5_ally': np.zeros_like(self.a.m['v5_ally']), 'n_ally': np.full_like(self.a.m['n_ally'], 30)}
        for hero, lift in ((5, 0.4), (6, 0.8), (7, 0.02), (8, 0.6), (9, 1.0)):
            a.m['v5_ally'][hero, 4] = lift
        a.m['n_ally'][0, 9, 4] = 29
        self.assertEqual(a.partners('c0004', []), ['c0006', 'c0008', 'c0005'])
        self.assertEqual(a.partners('c0004', ['c0006']), ['c0008', 'c0005'])
        a.set_owned(['c0005', 'c0007', 'c0009'])
        self.assertEqual(a.partners('c0004', []), ['c0005'])
        self.assertEqual(a.partners('c9999', []), [])

    def test_threat_is_a_word(self):
        self.assertEqual([advisor.threat_key(x) for x in (0.2, 0.05, 0.049, 0.01, 0.009, -0.1)],
                         ['threat_high', 'threat_high', 'threat_medium', 'threat_medium', 'threat_low', 'threat_low'])

    def test_win_chance_after_each_ban(self):
        """Số của mỗi lựa chọn ban = khả năng thắng 4 đấu 4 trên bàn, trung bình theo nguy cơ từng tướng của mình bị ban."""
        mine, theirs = ['c0004', self.VICTIM, 'c0005', 'c0006', 'c0007'], ['c0010', self.KILLER, 'c0011', self.STRONG, 'c0012']
        for role in (advisor.FIRST, advisor.SECOND):
            ban, risk = self.a.bans(role, mine, theirs)
            for row in ban:
                want = sum(r['risk'] * self.a.win(role, mine, theirs, (mine.index(r['hero']), theirs.index(row['hero']))) for r in risk)
                self.assertAlmostEqual(row['win'], want, places=4)
            reasons = {row['hero']: row['reason'] for row in ban}
            self.assertEqual(reasons[self.KILLER], ('counters', self.VICTIM))
            self.assertEqual(advisor.ban_reason(self.a, ban[[r['hero'] for r in ban].index(self.KILLER)]),
                             f'counters {self.a.name(self.VICTIM)}')

    def test_board_agrees_with_the_ban_choices(self):
        """Đủ 10 tướng mà chưa biết tướng bị ban: số trên bàn = trung bình các lựa chọn ban theo khả năng bị ban, nên nằm giữa chúng; biết
        một tướng bị ban thì chỉ còn trung bình theo bên kia, biết cả hai thì là 4 đấu 4. Có tướng thiếu dữ liệu thì tính 5 đấu 5."""
        for first in SIDES:
            d = self.full_draft((None, None), 'ban')
            d.correct('first_pick', first)
            role, (mine, theirs) = advisor.FIRST if first == 'me' else advisor.SECOND, (d.picks['me'], d.picks['opp'])
            ban, risk = self.a.bans(role, mine, theirs)
            board = advisor.win_chance(self.a, d)
            self.assertAlmostEqual(board, sum(r['share'] * r['win'] for r in ban), places=5)
            self.assertTrue(min(r['win'] for r in ban) < board < max(r['win'] for r in ban))
            d.correct(('banned', 'opp'), theirs.index(ban[0]['hero']))
            self.assertAlmostEqual(advisor.win_chance(self.a, d), ban[0]['win'], places=5)
            d.correct(('banned', 'me'), mine.index(risk[0]['hero']))
            self.assertAlmostEqual(advisor.win_chance(self.a, d),
                                   self.a.win(role, mine, theirs, (d.banned['me'], d.banned['opp'])), places=5)
            d.correct(('banned', 'opp'), None)
            want = sum(r['share'] * self.a.win(role, mine, theirs, (d.banned['me'], theirs.index(r['hero']))) for r in ban)
            self.assertAlmostEqual(advisor.win_chance(self.a, d), want, places=4)
            d.correct(('pick', 'opp', 0), 'c9999')
            self.assertAlmostEqual(advisor.win_chance(self.a, d), self.a.win(role, mine, theirs), places=6)

    def test_ban_reason_moves_first(self):
        a, h = copy.copy(self.a), self.a.ix['c0010']
        a.m = {**self.a.m, 'v4_enemy': np.zeros_like(self.a.m['v4_enemy'])}
        self.assertIsNone(a._ban_reason(h, a._ids(['c0004', 'c0005'])))
        a.gear = {'heroes': {'c0010': {'n': 40, 'first': 20, 'sets': [], 'artifacts': []}}}
        self.assertEqual(a._ban_reason(h, a._ids(['c0004', 'c0005'])), ('first', 0.5))
        a.m['v4_enemy'][h, a.ix['c0005']] = 1.0
        self.assertEqual(a._ban_reason(h, a._ids(['c0004', 'c0005'])), ('counters', 'c0005'))

    @staticmethod
    def full_draft(banned=(3, 4), stage='ready'):
        d = Draft(0)
        d.correct('first_pick', 'me')
        for n, side in enumerate(SIDES):
            for i in range(5):
                d.correct(('pick', side, i), f'c00{10 * n + 4 + i:02d}')
        for side, card in zip(SIDES, banned):
            if card is not None:
                d.correct(('banned', side), card)
        d.stage, d.last = stage, advisor.BAN_SETTLE
        return d

    def test_before_the_battle(self):
        """Draft xong: 4 tướng đối thủ còn lại, hay đi trước nhất ở trên; trước / sau từng tướng còn lại của mình; dưới 30 trận thì
        không đoán. Chưa biết đủ hai tướng bị ban thì chỉ nhắc đánh dấu."""
        a = copy.copy(self.a)
        gear = lambda n, first: {'n': n, 'first': first, 'sets': [['set_speed+set_speed', n // 2, 1], ['set_acc', 1, 1]],
                                 'artifacts': [['efa01', n // 2, 1]]}
        a.gear = {'heroes': {'c0014': gear(200, 20), 'c0015': gear(200, 120), 'c0016': gear(29, 25)}}
        a.set_speeds({'pairs': {('c0004', 'c0014'): (30, 6, 24, 1.1), ('c0005', 'c0014'): (120, 90, 30, 0.9),
                                ('c0006', 'c0014'): (29, 0, 29, 1.2), ('c0008', 'c0014'): (100, 50, 50, 1.0)}})
        v = advisor.view(a, self.full_draft())
        self.assertEqual((v['kind'], v['title'], v['mine']), ('prepare', 'Before the battle', ['c0004', 'c0005', 'c0006', 'c0008']))
        self.assertEqual([r['hero'] for r in v['rows']], ['c0015', 'c0014', 'c0016', 'c0017'])
        rows = {r['hero']: r for r in v['rows']}
        self.assertEqual(rows['c0014']['order'], [('moves_before', 0.8, 30), ('moves_after', 0.75, 120), None, ('moves_even', None, 100)])
        self.assertEqual([x['code'] for x in rows['c0014']['sets']], ['set_speed+set_speed'])
        for few in ('c0016', 'c0017'):
            self.assertEqual((rows[few]['first'], rows[few]['sets'], rows[few]['artifacts'], rows[few]['order']), (None, [], [], [None] * 4))
        self.assertTrue(advisor.lines(a, v))
        for banned in ((None, 4), (3, None), (None, None)):
            v = advisor.view(a, self.full_draft(banned))
            self.assertEqual((v['kind'], v['rows'], v['note']), ('prepare', [], i18n.t('note_ban_unread')))
            self.assertEqual([(side, card) for side, card, _ in v['bans']], list(zip(SIDES, banned)))
        d = self.full_draft((None, None))
        d.stage_since = d.last - 1.0
        v = advisor.view(a, d)
        self.assertEqual((v['kind'], v['note'], 'bans' in v), ('prepare', i18n.t('reading'), False))
        self.assertEqual(advisor.view(a, self.full_draft((None, None), 'ban'))['kind'], 'ban')
        self.assertEqual(advisor.view(a, self.full_draft(stage=None))['kind'], 'prepare')

    def test_my_own_record(self):
        """Thành tích của mình: số trận thắng với tướng được gợi ý; pre-ban đánh dấu tướng hay thua (thua quá nửa và kém mức chung)."""
        a = copy.copy(self.a)
        top = [r['hero'] for r in a.prebans()]
        self.assertEqual({r['lost_to'] for r in a.prebans()}, {None})
        met = lambda hero, won, fought: {'hero': hero, 'won': won, 'fought': fought, 'picked': fought}
        a.set_record({'games': 200, 'won': 100, 'heroes': [met('c0004', 7, 10), met('c0005', 0, 0)],
                      'opponents': [met(top[0], 4, 20), met(top[1], 12, 20), met(top[2], 9, 20)]})
        self.assertEqual({r['hero']: r['lost_to'] for r in a.prebans()}, {**dict.fromkeys(top), top[0]: (4, 20)})
        self.assertEqual({r['hero']: r['own'] for r in a.picks(advisor.FIRST, [], [], k=24) if r['own']}, {'c0004': (7, 10)})
        self.assertEqual((a.details('c0004')['own'], a.details('c0005')['own']), ((7, 10), None))

    def test_sample_labels(self):
        self.assertEqual([advisor.sample_key(n) for n in (0, 29, 30, 99, 100, 5000)],
                         ['sample_none', 'sample_none', 'sample_low', 'sample_low', '', ''])
        ban, _ = self.a.bans(advisor.FIRST, [f'c{i:04d}' for i in range(4, 9)], [f'c{i:04d}' for i in range(10, 15)])
        self.assertEqual([r['matches'] for r in ban], [int(self.a.m['n_hero'][0, self.a.ix[r['hero']]]) for r in ban])

    def test_unread_cards(self):
        d = Draft(0)
        self.assertEqual(advisor.unread(d), [])
        d.correct('first_pick', 'opp')
        self.assertEqual(advisor.unread(d), [])
        d.correct(('pick', 'me', 0), 'c0004')
        d.correct(('pick', 'opp', 1), 'c0005')
        d.stage = 'my_turn'
        self.assertEqual(advisor.unread(d), [('opp', 0, 1), ('me', 1, 3)])
        d.stage = 'ban'
        self.assertEqual([no for _, _, no in advisor.unread(d)], [1, 3, 5, 6, 7, 8, 9, 10])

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


class Threads(unittest.TestCase):
    """Phần đọc màn hình dùng ít luồng, phần cập nhật dữ liệu dùng đủ. Chạy ở tiến trình mới: numpy chốt số luồng lúc được nạp."""

    COUNT = """
import ctypes, glob, os
import numpy
blas = ctypes.CDLL(glob.glob(os.path.join(os.path.dirname(numpy.__file__) + '.libs', 'libscipy_openblas*.dll'))[0])
print('numpy', blas.scipy_openblas_get_num_threads64_(), 'variable', os.environ.get('OPENBLAS_NUM_THREADS'))
"""
    IN_APP = """
import datetime
import app, cv2
print('cv2', cv2.getNumThreads())
""" + COUNT + """
updater = app.Updater(lambda kind, data: print('update', data), 300, datetime.datetime(2026, 12, 1))
updater.steps = [('Count', ['-c', """ + repr(COUNT) + """], 0, 100)]
updater.run()
"""

    def lines(self, code, variable=None):
        env = {k: v for k, v in os.environ.items() if k != 'OPENBLAS_NUM_THREADS'}
        if variable:
            env['OPENBLAS_NUM_THREADS'] = variable
        done = subprocess.run([sys.executable, '-c', code], cwd=os.path.dirname(HERE), env=env, capture_output=True, text=True,
                              encoding='utf-8', timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.split('\n')

    def test_app_reads_with_four_threads_and_updates_with_all(self):
        four, every_thread = min(4, os.cpu_count()), self.lines(self.COUNT)[0]
        out = self.lines(self.IN_APP)
        self.assertEqual(out[:2], [f'cv2 {four}', f'numpy {four} variable None'])
        self.assertIn(f"update (None, '{every_thread}')", out)

    def test_a_limit_set_by_the_user_still_reaches_the_update(self):
        out = self.lines(self.IN_APP, '3')
        self.assertEqual(out[1], f'numpy {min(4, os.cpu_count())} variable 3')
        self.assertIn(f"update (None, 'numpy {min(3, os.cpu_count())} variable 3')", out)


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
        wide = [_common.widened(frame) for frame in frames]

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
        self.errors, self.sounds, self.flashes = [], [], []
        detect = mock.patch.object(i18n, 'detect', lambda: 'en')
        detect.start()
        self.addCleanup(detect.stop)
        self.addCleanup(i18n.set_language, 'en')
        gc.collect()

    def open(self, scaling=None, **kw):
        root = tk.Tk()
        root.attributes('-alpha', 0.01)
        if scaling:
            root.tk.call('tk', 'scaling', scaling)
        root.report_callback_exception = lambda *e: self.errors.append(e[1])
        a = app.App(root, settings=self.path('settings.json'), owned=self.path('owned.txt'), out=self.path('drafts'),
                    record_db=self.path('my.db'), update_state=self.path('update.json'), **kw)
        a.chime = lambda path=app.TURN_SOUND: self.sounds.append(os.path.basename(path).removesuffix('.wav'))
        a.flash = lambda: self.flashes.append(a.live.stage)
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
        a.picker.destroy()
        for n in range(10):
            self.assertIn(f'pick #{n + 1}', a.advice_title['text'])
            a.take(a.advice.rows[0], a.advice.rows[0][0])
        self.assertEqual(len({h for s in SIDES for h in a.board_draft.picks[s]}), 10)
        self.assertEqual(a.advice_title['text'], 'Final ban')
        a.edit(('pick', 'opp', 4))
        self.assertFalse({h for h, _ in a.picker.grid_.heroes} & set(a.board_draft.picks['me']))
        a.picker._done('ban')
        self.assertEqual(a.board_draft.banned['opp'], 4)
        a.choose_first('opp')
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
        self.assertEqual(boxes['rule']['values'][0], 'Not set')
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
        self.assertEqual(boxes['rule'].get(), 'No rule')
        a.cfg['rule'] = None
        a.show_context()
        self.assertIn('disabled', boxes['rule'].state())
        a.cfg['rule'] = 'rta_cs_dodge_down_desc'
        boxes['opp_grade'].current(4)
        a.context_chosen('opp_grade')
        self.assertEqual(app.rule_text('rta_cs_dodge_down_desc'), 'Evasion down')
        self.assertEqual(app.rule_text('rta_cs_new_rule_7_desc'), 'New rule 7')
        for lang, soul, shield, unset in (('en', 'Start with 10 Soul', 'Start with a barrier for 2 turns', 'Not set'),
                                          ('vi', 'Đầu trận có 10 Soul', 'Đầu trận có lá chắn 2 lượt', 'Không chọn')):
            a.set_language(lang)
            self.assertEqual([app.rule_text(f'rta_cs_{code}_desc') for code in ('soul_gain_10', 'shield_lv_60')], [soul, shield])
            self.assertEqual((boxes['my_grade'].get(), boxes['rule']['values'][0]), ('Legend', unset))
            font = tkfont.Font(root=a.root, font=a.style.lookup('Card.TCombobox', 'font') or app.FONT_BODY)
            for code in app.RULE_TEXT:
                self.assertLess(font.measure(app.rule_text(code)), boxes['rule'].winfo_width() - a.skin.px(40), (lang, code))
        a.close()
        b = self.open(start=False)
        self.assertEqual((b.cfg['my_grade'], b.context_boxes['opp_grade'].get()), ('legend', 'Champion'))
        b.close()
        self.assertEqual(self.errors, [])

    def test_mouse_on_a_pair(self):
        a = self.open(start=False)
        a.correct(('pick', 'me', 0), self.hero(a, 'Estelle'))
        self.assertEqual((len(a.advice.rows), len(a.pairs.rows)), (5, 3))
        a.toggle_compact()
        self.assertEqual([len(r) for r in a.advice.rows], [1] * 3 + [2] * 3)
        a.toggle_compact()
        self.assertEqual((len(a.advice.rows), len(a.pairs.rows)), (5, 3))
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

    def replay(self, a, seen):
        """Phát lại hai trận thật; seen: tập các (chữ đồng hồ, sắp hết giờ) đã hiện."""
        tracker, clock = Tracker(), [0.0]
        with mock.patch.object(app.App, 'live', property(lambda self: tracker.draft)), \
                mock.patch.object(a, 'now', lambda: clock[0], create=True):
            for clock[0], reading in fixture('reads.json.gz'):
                tracker.update(clock[0], reading)
                a.alert()
                seen.add((a.time_label['text'], a.time_label['style']))

    def test_sound(self):
        """Hai trận thật: mỗi trận kêu ở 3 lượt pick của mình và lúc ban, không lặp; hai lượt của trận sau còn 10 giây mà chưa pick đủ
        thì mỗi lượt thêm đúng một tiếng. Tắt chuông: im hoàn toàn, vẫn nháy thanh tác vụ và vẫn hiện chữ."""
        a, seen = self.open(start=False), set()
        self.replay(a, seen)
        self.assertEqual(self.sounds, ['turn'] * 3 + ['ban', 'turn', 'turn', 'low_time', 'turn', 'low_time', 'ban'])
        self.assertEqual(self.flashes, ['my_turn', 'my_turn', 'my_turn', 'ban'] * 2)
        low = {text for text, style in seen if style == 'Low.Strong.TLabel'}
        self.assertEqual({'Time almost up · 0:10', 'Time almost up · 0:09'} - low, set())
        self.assertTrue(all(text.startswith('Time almost up · 0:') for text in low))
        self.assertIn(('0:41 left', 'Strong.TLabel'), seen)
        self.sounds.clear()
        a.toggle_sound()
        again = set()
        self.replay(a, again)
        self.assertEqual((self.sounds, len(self.flashes), again), ([], 16, seen))
        a.close()
        self.assertFalse(app.load_settings(self.path('settings.json'))['sound'])
        self.assertEqual(self.errors, [])

    def test_a_break_does_not_announce_the_same_turn_again(self):
        """Mất hình rồi đọc lại đúng trận đó, vẫn ở lượt cũ: không kêu lần nữa và đồng hồ chạy tiếp; sang lượt khác hay trận khác thì
        kêu như thường."""
        prebans = ('c0001', 'c0002', 'c0003', 'c0004')

        def feed(seconds, stage, me=(), opp=(), prebans=prebans):
            for _ in range(int(seconds * 4)):
                clock[0] += 0.25
                tracker.update(clock[0], stage and {**Tracking.pick_frame(stage, me, opp), 'prebans': [{'hero': h} for h in prebans]})
                self.follow(a, tracker.draft)
        a, tracker, clock = self.open(start=False), Tracker(), [0.0]
        a.start_art_update = lambda: None
        with mock.patch.object(a, 'now', lambda: clock[0], create=True):
            feed(5, 'opp_turn')
            feed(10, 'my_turn', opp=['c0010'])
            self.assertEqual((self.sounds, a.time_label['text']), (['turn'], '0:51 left'))
            feed(END_AFTER + 2, None)
            self.assertIsNone(a.live)
            self.assertEqual((a.time_shown, a.time_label.winfo_manager()), (('', False), ''))
            feed(6, 'my_turn', ['c0011'], ['c0010'])
            self.assertEqual((self.sounds, a.time_label['text']), (['turn'], '0:31 left'))
            feed(22, 'my_turn', ['c0011'], ['c0010'])
            self.assertEqual(self.sounds, ['turn', 'low_time'])
            feed(END_AFTER + 2, None)
            feed(3, 'my_turn', ['c0011', 'c0012'], ['c0010', 'c0013', 'c0014'])
            self.assertEqual(self.sounds, ['turn', 'low_time', 'turn'])
            self.assertEqual(a.time_shown, ('', False))
            feed(END_AFTER + 2, None)
            feed(3, 'my_turn', prebans=('c0005', 'c0006', 'c0007', 'c0008'))
            self.assertEqual(self.sounds, ['turn', 'low_time', 'turn', 'turn'])
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_wrong_labels_do_not_announce_the_turn_again(self):
        """Đọc nhầm chữ trên đồng hồ một hai lần giữa lượt mình: vẫn một tiếng báo lượt, một lần nháy, đồng hồ chạy tiếp và vẫn báo sắp
        hết giờ. Lượt đối thủ chỉ thấy được một giây thì lượt sau của mình vẫn được báo."""
        prebans = [{'hero': hero} for hero in ('c0001', 'c0002', 'c0003', 'c0004')]
        opening = [(5, 'opp_turn', 0, 0), (20, 'my_turn', 0, 1)]
        for period, plan, sounds, shown in (
                (1.0, [(5, 'my_turn', 1, 1), (1, 'opp_turn', 1, 1), (27, 'my_turn', 1, 1)], ['turn', 'low_time'], '0:08'),
                (1.0, [(5, 'my_turn', 0, 1), (2, 'opp_turn', 0, 1), (5, 'my_turn', 0, 1)], ['turn'], '0:29'),
                (0.25, [(0.5, 'my_turn', 2, 1), (10, None, 0, 0), (1, 'opp_turn', 2, 3), (10, 'my_turn', 2, 3)], ['turn'] * 2, None)):
            with self.subTest(period=period, plan=plan):
                self.sounds.clear()
                self.flashes.clear()
                a, tracker, clock = self.open(start=False), Tracker(), [0.0]
                a.start_art_update = lambda: None
                with mock.patch.object(a, 'now', lambda: clock[0], create=True):
                    for seconds, stage, me, opp in opening + plan:
                        for _ in range(int(seconds / period)):
                            clock[0] += period
                            frame = Tracking.pick_frame(stage, [f'c1{i:03}' for i in range(me)], [f'c2{i:03}' for i in range(opp)])
                            tracker.update(clock[0], stage and {**frame, 'prebans': prebans})
                            self.follow(a, tracker.draft)
                self.assertEqual((self.sounds, self.flashes), (sounds, ['my_turn'] * sounds.count('turn')))
                if shown:
                    self.assertIn(shown, a.time_label['text'])
                a.watcher = None
                a.close()
        self.assertEqual(self.errors, [])

    def test_taskbar_flash(self):
        """Nháy vài lần nút thanh tác vụ của cửa sổ ngoài cùng (cửa sổ Arkysuite khi tool nằm trong đó), trừ khi cửa sổ đó, hoặc cửa sổ
        phụ của nó, đang ở trước."""
        a, calls = self.open(start=False), []
        del a.flash
        user32 = app.ctypes.windll.user32
        window = user32.GetAncestor(a.root.winfo_id(), 2)
        a.show_help()
        a.root.update()
        with mock.patch.object(app, 'flash_taskbar', lambda hwnd, count=0: calls.append((hwnd, count))):
            for front, want in ((0, [(window, app.FLASHES)]), (window, []), (user32.GetAncestor(a.help_win.winfo_id(), 2), [])):
                with mock.patch.object(user32, 'GetForegroundWindow', lambda: front):
                    a.flash()
                self.assertEqual(calls, want)
                calls.clear()
        self.assertLessEqual(app.FLASHES, 3)
        a.close()
        self.assertEqual(self.errors, [])

    def test_effects(self):
        """Thẻ vừa khoá hiện dần, thanh khả năng thắng trượt, viền bảng gợi ý sáng lên: chạy một lần, vẽ lại giữa chừng thì dừng, và kết
        thúc đúng như khi Windows tắt hiệu ứng. Tắt thì không có khung hình nào ở giữa."""
        a = self.open(start=False)
        card = lambda: a.board.find_withtag('pickme2')[0]
        bar = lambda: next(i for i in a.board.find_withtag('win') if a.board.type(i) == 'image')
        pixels = lambda item: a.root.tk.call(a.board.itemcget(item, 'image'), 'data')
        look = lambda: (pixels(card()), pixels(bar()), str(a.advice_card['style']))
        jobs = lambda: [*a.board.motion.jobs, *a.glow.motion.jobs]
        styles, real = [], a.advice_card.configure
        a.advice_card.configure = lambda **kw: (styles.append(kw['style']), real(**kw))

        def lock_a_card():
            a.board.draft = None
            d = self.play(a, 5, 'my_turn')
            a.glow.flash('accent')
            side, i, name = self.PICKS[5]
            d.correct(('pick', side, i), self.hero(a, name))
            a.render()
        lock_a_card()
        self.assertEqual((jobs(), set(styles)), ([], {'Card.TFrame'}))
        still = look()
        self.assertFalse(a.glow.images)
        with mock.patch.object(widgets, 'animations_enabled', lambda: True):
            styles.clear()
            lock_a_card()
            self.assertEqual(set(jobs()), {'lock', 'win', 'glow'})
            self.assertNotEqual(look()[0], still[0])
            self.assertIn(a.names[self.hero(a, self.PICKS[5][2])], self.words(a.board, 'pickme2'))
            self.wait(a, lambda: not jobs(), 5)
            self.assertEqual(look(), still)
            self.assertTrue(any(s.startswith('accent') for s in styles))
            self.assertEqual(sum(b == 'Card.TFrame' != a_ for a_, b in zip(styles, styles[1:])), 1)
            lock_a_card()
            a.shown = None
            a.render()
            self.assertNotIn('lock', jobs())
            self.assertEqual(look()[0], still[0])
            a.glow.flash('warn')
            a.glow.flash('warn')
            self.assertEqual(jobs().count('glow'), 1)
            a.toggle_theme()
            self.wait(a, lambda: not jobs(), 5)
            self.assertEqual(a.advice_card['style'], 'Card.TFrame')
            lock_a_card()
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def test_ban_border_waits_for_the_ban_list(self):
        """Đồng hồ đã sang ban mà thẻ cuối chưa đọc xong: kêu và nháy ngay, viền chỉ sáng khi bảng đã hiện gợi ý ban, một lần."""
        a, lit = self.open(start=False), []
        a.glow.flash = lambda color: lit.append((color, a.kind))
        d = self.play(a, 9, 'my_turn')
        d.turn = Turn('my_turn', None, 4)
        self.play_on(a)
        d.stage, d.stage_since, d.turn = 'ban', d.last, Turn('ban', None, 4)
        self.play_on(a)
        self.assertEqual((a.kind, self.sounds, self.flashes, lit), ('pick', ['turn', 'ban'], ['my_turn', 'ban'], [('accent', 'pick')]))
        side, i, name = self.PICKS[9]
        d.correct(('pick', side, i), self.hero(a, name))
        for _ in range(2):
            self.play_on(a)
        self.assertEqual((self.sounds, lit), (['turn', 'ban'], [('accent', 'pick'), ('warn', 'ban')]))
        a.close()
        self.assertEqual(self.errors, [])

    def test_clock_does_not_redraw_the_suggestions(self):
        """Mỗi giây chỉ chữ đồng hồ đổi: bảng gợi ý và bàn draft không vẽ lại, và chỉ đổi chữ khi con số đổi."""
        a, clock = self.open(start=False), [30.0]
        with mock.patch.object(a, 'now', lambda: clock[0], create=True):
            d = self.play(a, 5, 'my_turn')
            d.turn = Turn('my_turn', 0.0, 2)
            d.last = 30.0
            self.play_on(a)
            self.assertEqual((a.time_label['text'], a.hint.winfo_manager()), ('0:30 left', ''))
            texts, real = [], a.time_label.configure
            a.time_label.configure = lambda **kw: (texts.append(kw['text']), real(**kw))
            with mock.patch.object(a.advice, 'render', side_effect=AssertionError('drawn again')), \
                    mock.patch.object(a.board, 'render', side_effect=AssertionError('drawn again')):
                for clock[0] in (30.4, 30.8, 31.2, 31.6, 32.2):
                    self.play_on(a)
            self.assertEqual(texts, ['0:29 left', '0:28 left'])
        self.follow(a, None)
        self.assertEqual((a.time_label.winfo_manager(), a.page_row.winfo_manager()), ('', 'pack'))
        a.close()
        self.assertEqual(self.errors, [])

    def test_turn_ban_and_update_sounds(self):
        """Tới lượt pick: turn.wav, tới lúc ban: ban.wav; cập nhật dữ liệu xong: done, lỗi: error, tự bấm Dừng: im. Lần tự cập nhật thì
        luôn im."""
        a, files, results = self.open(start=False), [], []
        del a.chime
        a.use_new_data = lambda: None
        draft = Draft(0)
        with mock.patch.object(app, 'play_file', lambda path: files.append(os.path.basename(path)) or True),                 mock.patch.object(app, 'play_sound', results.append),                 mock.patch.object(app.App, 'live', property(lambda self: draft)):
            for stage in ('my_turn', 'opp_turn', 'ban'):
                draft.turn = Turn(stage, None, 0)
                a.alert()
                a.alert()
            self.assertEqual(files, ['turn.wav', 'ban.wav'])
            a.toggle_sound()
            a.toggle_sound()
            self.assertEqual(files, ['turn.wav', 'ban.wav', 'turn.wav'])
            for auto in (True, False):
                for ok, text in ((True, 'done'), (False, 'boom')) if auto else ((True, 'done'),):
                    a.updater = types.SimpleNamespace(auto=auto)
                    a.update_finished(ok, text)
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
        """4 nút góc trên: chú thích nói việc nút sẽ làm nếu bấm lúc này; âm báo, ghim đang bật thì biểu tượng màu nhấn trên nền tím nhạt."""
        a = self.open(start=False)
        bar = a.icons

        def look():
            return [(bar.tips[key].text, bar.buttons[key]['style']) for key in bar.ORDER]

        def toggle_all():
            for toggle in (a.toggle_sound, a.toggle_topmost, a.toggle_compact, a.toggle_theme):
                toggle()
        self.assertEqual(look(), [('Turn off the sounds (your turn, final ban, time almost up)', 'On.Icon.TButton'),
                                  ('Stop keeping this window above the game', 'On.Icon.TButton'),
                                  ('Show only the suggestions', 'Icon.TButton'), ('Switch to the light theme', 'Icon.TButton')])
        self.assertEqual(bar.buttons['pin']['image'][0], 'skin_icon_pin_on')
        self.assertEqual(bar.buttons['sound']['image'][0], 'skin_icon_bell_on')
        toggle_all()
        self.assertEqual(look(), [('Turn on the sounds (your turn, final ban, time almost up)', 'Icon.TButton'),
                                  ('Keep this window above the game', 'Icon.TButton'),
                                  ('Show everything', 'Icon.TButton'), ('Switch to the dark theme', 'Icon.TButton')])
        self.assertEqual(bar.buttons['pin']['image'][0], 'skin_icon_pin_off_off')
        self.assertEqual(bar.buttons['sound']['image'][0], 'skin_icon_bell_off_off')
        a.set_language('vi')
        self.assertEqual([text for text, _ in look()],
                         ['Bật âm báo (tới lượt bạn, ban cuối, sắp hết giờ)', 'Giữ cửa sổ này trên game', 'Hiện đầy đủ', 'Chuyển sang nền tối'])
        toggle_all()
        self.assertEqual(look(), [('Tắt âm báo (tới lượt bạn, ban cuối, sắp hết giờ)', 'On.Icon.TButton'), ('Thôi giữ cửa sổ này trên game', 'On.Icon.TButton'),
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
        self.assertEqual([menu.entrycget(i, 'label') for i in range(menu.index('end') + 1)], ['Report a problem…', 'Send feedback…', 'Check a report…'])
        menu.destroy()
        a.set_language('vi')
        self.assertEqual(tip('report'), 'Báo lỗi hoặc góp ý')
        self.assertEqual(pick(0), ['Báo lỗi…', 'Góp ý…', 'Tra cứu báo cáo…'])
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
        self.assertEqual(pick(1), ['Báo lỗi…', 'Góp ý…', 'Tra cứu báo cáo…'])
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
                             ['theme: light', 'topmost: true', 'compact: false', 'auto_compact: false', 'sound: true', 'auto_update: true', 'players: 1000',
                              'language: (not set)', 'ask_pictures: true'])
        for ticked in (True, False):
            self.assertEqual([name for name, _, _ in a.report_files(ticked)], ['logs/app_error.log', 'settings.txt'])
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

    def lobby(self, a, lobby, rec=None):
        """Cho `a` thấy màn trước trận `lobby` (screens.Lobby; None = không có), chưa có draft nào."""
        event = types.SimpleNamespace(set=lambda: None, is_set=lambda: False)
        a.watcher = types.SimpleNamespace(draft=None, lobby=lobby, rec=rec, stopping=event, is_alive=lambda: True, join=lambda seconds: None)
        a.root.after_cancel(a.poll_job)
        a.poll()
        a.root.update()

    def test_preban_screen_shows_suggestions_at_once(self):
        """Vừa thấy màn VS / pre-ban: hết trang Trận vừa rồi, gợi ý pre-ban theo bên pick trước đọc được, cả khi thu gọn. Bên tự chọn
        ở đây đi theo vào trận; không có draft theo sau thì trở lại như cũ."""
        a = self.open(start=False)
        self.play(a, 10, 'ready')
        self.follow(a, None)
        self.assertEqual(a.page, 'last')
        size = a.root.winfo_width(), a.root.winfo_height()
        lobby = screens.Lobby(1.0, 'vs')
        self.lobby(a, lobby)
        self.assertEqual((a.page, a.advice_title['text'], a.view['lead']), (None, 'Pre-ban suggestions', i18n.t('preban_note')))
        self.assertEqual(a.pill['text'], '● Pre-ban')
        for side, key in (('me', 'preban_note_first'), ('opp', 'preban_note_second')):
            lobby.first_pick = side
            self.lobby(a, lobby)
            self.assertEqual((a.board_draft.first_pick, a.view['lead']), (side, i18n.t(key)))
            self.assertEqual(a.advice.rows, [(row['hero'],) for row in a.adviser.prebans(side=side)])
            self.assertNotIn('first_pick', a.board_draft.fixed)
            rates = [row['first' if side == 'me' else 'second'] for row in a.view['rows']]
            self.assertEqual(rates, sorted(rates, reverse=True))
        self.assertEqual((a.root.winfo_width(), a.root.winfo_height()), size)
        self.assertTrue(a.clear_btn.instate(['disabled']))
        rows = a.advice.rows
        a.toggle_compact()
        self.lobby(a, lobby)
        self.assertEqual((a.advice.rows, a.compact), (rows, True))
        for lang in ('vi', 'en'):
            a.set_language(lang)
            self.assertNotIn('…', a.advice_title['text'])
        a.toggle_compact()

        for side in (None, 'me'):
            lobby.first_pick = side
            self.lobby(a, lobby)
            for n, preban in enumerate([('me', 0), ('me', 1), ('opp', 0), ('opp', 1)]):
                a.correct(('preban', *preban), a.heroes()[n][0])
                with self.subTest(side=side, filled=n + 1):
                    self.assertEqual((a.view['kind'], a.advice_title['text']), ('preban', 'Pre-ban suggestions'))
                    self.assertEqual(a.advice.rows, [(row['hero'],) for row in a.adviser.prebans(side=side)])
            a.correct(('pick', 'me', 0), a.heroes()[8][0])
            self.assertEqual(a.view['kind'], 'preban')
            a.correct(('pick', 'me', 0), None)
            for preban in [('me', 0), ('me', 1), ('opp', 0), ('opp', 1)]:
                a.correct(('preban', *preban), None)

        self.lobby(a, None)
        self.assertEqual((a.page, a.live), ('next', None))

        self.lobby(a, screens.Lobby(100.0, 'preban'))
        a.choose_first('opp')
        d = Draft(101.0)
        d.label_first = 'me'
        self.follow(a, d)
        self.assertEqual((d.first_pick, a.board_draft), ('opp', d))
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_waits_for_the_match_that_is_about_to_start(self):
        """Đang ở màn trước trận thì không cập nhật dữ liệu, không nạp ảnh mới, không dừng đọc khi đổi sang tool khác."""
        a = self.open(start=False)
        self.lobby(a, screens.Lobby(1.0, 'vs'))
        a.auto_check()
        self.assertIsNone(a.updater)
        reader, adviser = a.watcher, a.adviser
        a.use_new_art()
        a.use_new_data()
        self.assertIs(a.watcher, reader)
        self.assertIs(a.adviser, adviser)
        stopped = []
        a.watcher.stopping = types.SimpleNamespace(set=lambda: stopped.append(1), is_set=lambda: False)
        a.set_active(False)
        a.root.after_cancel(a.poll_job)
        a.poll()
        self.assertEqual(stopped, [])
        a.set_active(True)
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_opponent_rank_read_by_the_tool(self):
        """Hạng đối thủ tool đọc: silver -> gold, master -> master, chưa có hạng thì để trống; không đọc được nữa thì giữ nguyên; người
        dùng chọn (cả Không chọn) luôn thắng; trận sau thì đọc lại từ đầu; không lưu lại khi đóng tool giữa màn trước trận."""
        shown = lambda: (a.cfg['opp_grade'], a.context_boxes['opp_grade'].current())
        index = lambda grade: 0 if grade is None else 1 + list(advisor.GRADES).index(grade)
        a = self.open(start=False)
        for rank, grade in (('placement', None), ('silver', 'gold'), ('master', 'master')):
            lobby = screens.Lobby(1.0, 'vs')
            self.lobby(a, lobby)
            self.assertEqual(shown(), (None, 0))
            lobby.rank = rank
            self.lobby(a, lobby)
            self.assertEqual(shown(), (grade, index(grade)))
            lobby.rank = None
            self.lobby(a, lobby)
            self.assertEqual(shown(), (grade, index(grade)))
            self.lobby(a, None)
            self.assertEqual(shown(), (None, 0))

        lobby = screens.Lobby(1.0, 'vs')
        lobby.rank = 'silver'
        self.lobby(a, lobby)
        d = Draft(2.0)
        d.rank = 'silver'
        self.follow(a, d)
        self.assertEqual(a.cfg['opp_grade'], 'gold')
        for choice in ('champion', None):
            a.context_boxes['opp_grade'].current(index(choice))
            a.context_chosen('opp_grade')
            self.play_on(a)
            self.assertEqual(a.cfg['opp_grade'], choice)
        self.follow(a, None)
        fresh = Draft(500.0)
        fresh.rank = 'master'
        self.follow(a, fresh)
        self.assertEqual(a.cfg['opp_grade'], 'master')
        self.follow(a, None)
        self.assertIsNone(a.cfg['opp_grade'])

        a.context_boxes['opp_grade'].current(index('champion'))
        a.context_chosen('opp_grade')
        self.lobby(a, lobby)
        self.assertEqual(a.cfg['opp_grade'], 'champion')
        a.context_boxes['opp_grade'].current(0)
        a.context_chosen('opp_grade')
        self.lobby(a, lobby)
        self.assertIsNone(a.cfg['opp_grade'])
        self.lobby(a, None)
        a.context_boxes['opp_grade'].current(0)
        a.context_chosen('opp_grade')
        for n, choice in enumerate(('champion', None), 1):
            lobby = screens.Lobby(700.0 + n, 'vs')
            lobby.rank = 'silver'
            self.lobby(a, lobby)
            self.assertEqual(a.cfg['opp_grade'], 'gold')
            for grade in ('champion', choice):
                a.context_boxes['opp_grade'].current(index(grade))
                a.context_chosen('opp_grade')
            d = Draft(700.0 + n)
            d.rank = 'silver'
            self.follow(a, d)
            self.play_on(a)
            self.assertEqual(a.cfg['opp_grade'], choice)
            self.follow(a, None)
            self.assertIsNone(a.cfg['opp_grade'])
        lobby = screens.Lobby(900.0, 'vs')
        lobby.rank = 'master'
        self.lobby(a, None)
        self.lobby(a, lobby)
        self.assertEqual(a.cfg['opp_grade'], 'master')
        a.close()
        self.assertIsNone(app.load_settings(self.path('settings.json'))['opp_grade'])
        self.assertEqual(self.errors, [])

    def test_rank_read_by_the_tool_is_not_saved(self):
        """Tool bị tắt ngang giữa trận: hạng tool đọc không nằm trong cài đặt nên lần mở sau vẫn đọc hạng đối thủ mới; hạng người dùng
        chọn thì vẫn được ghi, kể cả sau khi mất hình rồi đọc lại đúng trận đó."""
        path = self.path('settings.json')
        saved = lambda: app.load_settings(path)['opp_grade']
        a = self.open(start=False)
        lobby = screens.Lobby(1.0, 'vs')
        lobby.rank = 'silver'
        self.lobby(a, lobby)
        a.cfg['players'] = 2000
        a.save_cfg()
        d = Draft(2.0)
        d.rank = 'silver'
        self.follow(a, d)
        self.play_on(a)
        self.assertEqual((a.cfg['opp_grade'], saved(), app.load_settings(path)['players']), ('gold', None, 2000))
        for chosen, on_disk in ((False, None), (True, 'gold')):
            a.cfg['opp_grade'], a.grade_chosen, a.ended_chosen, a.ended_context = None, False, chosen, {'opp_grade': 'gold'}
            a.ended = d
            a.settle_match(True)
            self.assertEqual((a.cfg['opp_grade'], saved()), ('gold', on_disk))
        a.grade_chosen = False
        a.save_cfg()
        killed = self.path('killed.json')
        shutil.copy(path, killed)
        a.watcher = None
        a.close()

        shutil.copy(killed, path)
        b = self.open(start=False)
        self.assertEqual((b.cfg['opp_grade'], b.grade_chosen), (None, False))
        lobby = screens.Lobby(1.0, 'vs')
        lobby.rank = 'master'
        self.lobby(b, lobby)
        self.assertEqual(b.cfg['opp_grade'], 'master')
        b.context_boxes['opp_grade'].current(1 + list(advisor.GRADES).index('champion'))
        b.context_chosen('opp_grade')
        self.assertEqual(saved(), 'champion')
        b.watcher = None
        b.close()
        self.assertEqual(self.errors, [])

    MARKER = (255, 0, 255)

    def unsure(self, count, day=20, states=('new',), refused=False):
        """Một trận đã ghi có `count` ảnh tool đọc chưa chắc, vùng tên người chơi tô màu MARKER; refused: ảnh không che được."""
        folder = self.path('drafts', f'202612{day:02d}_201500_123')
        os.makedirs(folder)
        img = np.full((540, 960, 3), 90, np.uint8) if refused else image('09_pick.jpg')
        img = cv2.resize(img, (960, 540))
        for x0, x1 in ((140, 290), (482, 620)):
            img[27:46, x0:x1] = self.MARKER
        files = [f'{n:02d}_pick.jpg' for n in range(1, count + 1)]
        for file in files:
            cv2.imencode('.jpg', img)[1].tofile(os.path.join(folder, file))
        marks = [{'cell': f'pick.opp.{n % 5}', 'why': 'unread', 'file': file, 'read': None, 'set': None, 'look': 'AAAA'}
                 for n, file in enumerate(files)]
        with open(os.path.join(folder, doubts.FILE_NAME), 'w', encoding='utf-8') as f:
            json.dump({'version': '1.2.3', 'window': [960, 540], 'marks': marks,
                       'files': {file: states[n % len(states)] for n, file in enumerate(files)}}, f)
        with open(os.path.join(folder, 'draft.json'), 'w', encoding='utf-8') as f:
            json.dump({'first_pick': 'me', 'saved_at': '2026-12-20T20:16:00', 'picks': {'me': [], 'opp': []}}, f)
        return folder

    def marked(self, data):
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR).astype(int)
        return int((np.abs(img - np.array(self.MARKER)).max(2) < 60).sum())

    def offering(self, **over):
        """Tool đang mở, máy chủ báo lỗi giả, đồng hồ giả; clock[0] là time.monotonic của tool."""
        self.rec = self.reporting()
        self.server = FakeFeedback()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.clock = [1000.0]
        for target, name, value in ((report, 'feedback_url', lambda: self.server.url), (app.time, 'monotonic', lambda: self.clock[0])):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        a = self.open(start=False, **over)
        a.status = ('no_game', {})
        return a

    def idle(self, a, now, **rec):
        self.clock[0] = now
        rec = types.SimpleNamespace(**{'lock': threading.RLock(), 'board_seen': False, 'quiet_reads': 2, 'read_at': now, 'doubts': None, **rec})
        self.lobby(a, None, rec)

    shown_line = staticmethod(lambda a: a.offer_label['text'] if a.offer_card.winfo_manager() else None)

    def test_line_comes_once_360_seconds_after_the_match(self):
        a = self.offering()
        folder = self.unsure(2, states=('new', 'offered'))
        self.idle(a, 1000)
        self.assertIsNone(self.shown_line(a))
        a.post('doubts', (folder, 1, 1000.0))
        self.idle(a, 1001)
        self.assertIsNone(self.shown_line(a))
        self.idle(a, 1359.9)
        self.assertIsNone(self.shown_line(a))
        self.idle(a, 1360)
        self.assertEqual(self.shown_line(a), 'The tool was unsure about 2 pictures. Send them to the developer?')
        self.assertEqual(set(doubts.read(folder)['files'].values()), {'offered'})
        self.idle(a, 1400)
        self.assertIsNotNone(self.shown_line(a))
        a.toggle_compact()
        self.assertIsNone(self.shown_line(a))
        a.toggle_compact()
        a.set_language('vi')
        self.assertEqual(self.shown_line(a), 'Có 2 ảnh tool đọc chưa chắc. Gửi giúp tác giả?')
        self.idle(a, 1500, board_seen=True)
        self.assertIsNone(self.shown_line(a))
        self.idle(a, 1600)
        self.assertIsNone(self.shown_line(a))

        a.post('doubts', (folder, 0, 1600.0))
        self.idle(a, 2000)
        self.assertIsNone(self.shown_line(a), 'chỉ còn ảnh đã hỏi rồi')
        a.post('doubts', (self.unsure(1, day=21), 1, 2000.0))
        self.idle(a, 2400)
        self.assertEqual(self.shown_line(a), 'Có 3 ảnh tool đọc chưa chắc. Gửi giúp tác giả?')
        self.lobby(a, screens.Lobby(2400.0, 'vs'))
        self.assertIsNone(self.shown_line(a))
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_line_waits_again_after_the_next_draft(self):
        """Giờ của trận 1 hết trong lúc draft trận 2: không hiện khi trận 2 vừa hết mà tin của nó chưa tới; đợi đủ giờ từ trận 2."""
        a = self.offering()
        folder = self.unsure(2)
        a.post('doubts', (folder, 2, 1000.0))
        self.idle(a, 1001)
        self.clock[0] = 1300.0
        self.play(a, 5, 'my_turn')
        self.clock[0] = 1420.0
        self.play_on(a)
        self.assertIsNone(self.shown_line(a))
        self.idle(a, 1432)
        self.assertIsNone(self.shown_line(a))
        a.post('doubts', (folder, 0, 1420.0))
        self.idle(a, 1433)
        self.assertIsNone(self.shown_line(a))
        self.idle(a, 1779.9)
        self.assertIsNone(self.shown_line(a))
        self.idle(a, 1780)
        self.assertEqual(self.shown_line(a), 'The tool was unsure about 2 pictures. Send them to the developer?')
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_line_counts_only_pictures_that_can_still_be_sent(self):
        """Dòng hỏi đang hiện mà ảnh được gửi hoặc bỏ qua ô tích trong cửa sổ báo lỗi: đếm lại, hết ảnh thì ẩn; đóng tool cũng không lỗi."""
        def ticked(a):
            rw = report.open_report(a.root, 'bug', a.report_ctx, a.skin.colors, 'en').report
            rw.widgets['summary'].var.set('Wrong hero')
            rw.widgets['file_pictures'].check.toggle()
            self.wait(a, lambda: rw.load_job is None)
            return self.look_at_all(a)
        for state in ('sent', 'removed', 'closed'):
            a = self.offering()
            folder = self.unsure(2)
            a.post('doubts', (folder, 2, 1000.0))
            self.idle(a, 1400)
            self.lobby(a, None)
            if state != 'sent':
                rw = ticked(a)
                rw.widgets['shot_remove'].invoke()
                if state == 'closed':
                    a.watcher = None
                    a.close()
                    self.assertEqual(sorted(doubts.read(folder)['files'].values()), ['offered', 'removed'])
                    break
                rw.close()
                self.assertEqual(self.shown_line(a), 'The tool was unsure about 1 picture. Send it to the developer?')
                rw = ticked(a)
                rw.widgets['shot_remove'].invoke()
            else:
                rw = ticked(a)
                self.send(a, rw)
            rw.close()
            self.assertEqual((set(doubts.read(folder)['files'].values()), self.shown_line(a)), ({state}, None))
            a.watcher = None
            a.close()
            shutil.rmtree(folder)
        self.assertEqual(self.errors, [])

    def test_line_survives_a_new_watcher(self):
        """Trận xong rồi luồng đọc màn hình mới được thay (vừa có ảnh tướng mới): tin của luồng cũ vẫn tính."""
        a = self.offering()
        old = app.Watcher(a.drafts, a.post)
        folder = self.unsure(1)
        a.watcher = old
        self.idle(a, 1000)
        self.assertIsNot(a.watcher, old)
        old.post('doubts', (folder, 1, 1000.0))
        self.idle(a, 1001)
        self.assertEqual(a.offer_at, 1000.0 + app.OFFER_AFTER)
        self.idle(a, 1400)
        self.assertIsNotNone(self.shown_line(a))
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_line_waits_until_nothing_runs(self):
        """Không hiện khi chưa thấy chắc là không có trận nào, khi thu gọn, chạy video, chạy từ mã nguồn, đang mở báo lỗi hay đã tắt."""
        a = self.offering()
        a.post('doubts', (self.unsure(1), 1, 1000.0))
        quiet = lambda **rec: (self.idle(a, self.clock[0] + 1, **rec), self.shown_line(a))[1]
        self.clock[0] = 1500.0
        for status in ('loading', 'hidden', 'bad_size', 'ended'):
            a.status = (status, {})
            self.assertIsNone(quiet(), status)
        a.status = ('ok', {})
        self.assertIsNone(quiet(quiet_reads=1))
        self.assertIsNone(quiet(read_at=1000.0))
        self.lobby(a, screens.Lobby(1500.0, 'vs'))
        self.assertIsNone(self.shown_line(a))
        a.video = 'x.mp4'
        self.assertIsNone(quiet())
        a.video = None
        a.toggle_compact()
        self.assertIsNone(quiet())
        a.toggle_compact()
        with mock.patch.object(report, 'feedback_url', lambda: None):
            self.assertIsNone(quiet())
        report.open_report(a.root, 'bug', a.report_ctx, a.skin.colors, 'en')
        self.assertIsNone(quiet())
        report.window('draft-helper').report.close()
        a.cfg['ask_pictures'] = False
        self.assertIsNone(quiet())
        a.cfg['ask_pictures'] = True
        self.assertEqual(quiet(), 'The tool was unsure about 1 picture. Send it to the developer?')
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_line_disturbs_nothing(self):
        """Không kêu, không giành bàn phím, không đổi tab, không nhấp nháy, cửa sổ và bảng gợi ý giữ nguyên chỗ; đủ chỗ cho chữ."""
        for scaling in (96 / 72, 120 / 72, 144 / 72, 192 / 72):
            for lang in ('en', 'vi'):
                for count in (1, 6):
                    a = self.offering(scaling=scaling)
                    a.set_language(lang)
                    folder = self.unsure(count)
                    self.idle(a, 1000)
                    a.tabs.select(a.tab_speed)
                    a.root.update()
                    place = lambda: [(w.winfo_x(), w.winfo_y(), w.winfo_width()) for w in (a.advice_card, a.advice, a.draft_left, a.board)]
                    a.tabs.select(a.tab_draft)
                    a.root.update()
                    focus = lambda: str(a.root.tk.call('focus'))
                    before = a.root.geometry(), place(), focus(), a.root.attributes('-topmost')
                    a.post('doubts', (folder, count, 1000.0))
                    with mock.patch.object(tk.Misc, 'focus_force', side_effect=AssertionError), \
                            mock.patch.object(tk.Misc, 'focus_set', side_effect=AssertionError), \
                            mock.patch.object(tk.Misc, 'lift', side_effect=AssertionError), \
                            mock.patch.object(tk.Wm, 'deiconify', side_effect=AssertionError), \
                            mock.patch('winsound.PlaySound', side_effect=AssertionError), \
                            mock.patch('winsound.MessageBeep', side_effect=AssertionError), \
                            mock.patch('ui_style.flash_taskbar', side_effect=AssertionError):
                        self.idle(a, 1400)
                    self.assertIsNotNone(self.shown_line(a))
                    self.assertEqual((a.root.geometry(), place(), focus(), a.root.attributes('-topmost')), before, (scaling, lang, count))
                    self.assertEqual(a.tabs.select(), str(a.tab_draft))
                    self.assertLessEqual(a.tab_draft.winfo_reqheight(), a.tab_draft.winfo_height(), (scaling, lang, count))
                    self.assertGreaterEqual(a.advice.winfo_height(), a.advice.winfo_reqheight(), (scaling, lang, count))
                    self.assertLessEqual(a.root.winfo_reqheight(), a.root.winfo_height())
                    for w in (a.offer_label, a.offer_view, a.offer_never):
                        self.assertLessEqual(w.winfo_reqwidth(), w.winfo_width(), (scaling, lang, count, w))
                        self.assertLessEqual(w.winfo_reqheight(), w.winfo_height())
                    a.watcher = None
                    a.close()
                    shutil.rmtree(folder)
        self.assertEqual((self.errors, self.sounds), ([], []))

    def test_never_ask_again_and_the_switch(self):
        path = self.path('settings.json')
        a = self.offering()
        a.post('doubts', (self.unsure(1), 1, 1000.0))
        self.idle(a, 1400)
        collector = types.SimpleNamespace(enabled=True)
        a.watcher.rec.doubts = collector
        a.offer_never.invoke()
        self.assertEqual((app.load_settings(path)['ask_pictures'], collector.enabled, a.watcher.ask_pictures, a.ask_var.get(), self.shown_line(a)),
                         (False, False, False, False, None))
        a.watcher = None
        a.close()
        b = self.open(start=False)
        self.assertFalse(b.make_watcher().ask_pictures)
        self.assertFalse(b.ask_var.get())
        b.ask_switch.invoke()
        self.assertTrue(app.load_settings(path)['ask_pictures'])
        watcher = b.make_watcher()
        self.assertEqual((watcher.ask_pictures, watcher.looks), (True, self.path('data', 'doubt_looks.json')))
        b.close()
        self.assertFalse(app.Watcher('x', None, video='a.mp4').ask_pictures)
        self.assertEqual(self.errors, [])

    def view_offer(self, a):
        a.offer_view.invoke()
        self.assertEqual(self.shown_line(a), report.text('shots_preparing', i18n.get_language()))

        def ready():
            a.root.after_cancel(a.poll_job)
            a.poll()
            return a.offer_message != 'shots_preparing' or not a.offer
        self.wait(a, ready)

    def look_at_all(self, a):
        rw = report.window('draft-helper').report
        for _ in rw.viewer.shots:
            a.root.update()
            if 'shot_next' in rw.widgets:
                rw.widgets['shot_next'].invoke()
        a.root.update()
        return rw

    def send(self, a, rw):
        rw.widgets['send'].invoke()
        self.wait(a, lambda: rw.send_job is None and rw.file_job is None)
        a.root.update()
        with zipfile.ZipFile(io.BytesIO(next(reversed(self.server.files.values())))) as z:
            return {name: z.read(name) for name in z.namelist()}

    def test_look_at_the_pictures_then_send(self):
        """Xem ảnh: chỉ ảnh che được mới vào cửa sổ và zip; ảnh đã bỏ không để lại dấu vết nào; không file nào còn vùng tên gốc."""
        a = self.offering()
        folder, plain = self.unsure(3), self.unsure(1, day=21, refused=True)
        log = list(a.notes)
        a.post('doubts', (folder, 3, 1000.0))
        self.idle(a, 1400)
        self.lobby(a, None)
        self.assertEqual(list(a.notes), log, 'nhật ký có giờ và đi theo báo lỗi: không ghi lúc trận xong')
        self.view_offer(a)
        self.assertIsNone(self.shown_line(a))
        self.assertEqual(set(doubts.read(plain)['files'].values()), {'hidden'})
        rw = self.look_at_all(a)
        self.assertEqual([shot.arc for shot in rw.viewer.shots], ['drafts/1/03_pick.jpg', 'drafts/1/02_pick.jpg', 'drafts/1/01_pick.jpg'])
        self.assertEqual(rw.viewer.shots[0].label, "Could not read: Opponent's pick #6")
        rw.widgets['shot_next'].invoke()
        rw.widgets['shot_remove'].invoke()
        kept = {shot.arc: shot.data for shot in rw.viewer.shots if shot.arc != 'drafts/1/02_pick.jpg'}
        got = self.send(a, rw)
        pictures = {name: data for name, data in got.items() if name.endswith('.jpg')}
        self.assertEqual(pictures, kept)
        with open(os.path.join(folder, '01_pick.jpg'), 'rb') as f:
            self.assertGreater(self.marked(f.read()), 1000)
        self.assertEqual([self.marked(data) for data in pictures.values()], [0, 0])
        marks = json.loads(got['drafts/1/doubts.json'])['marks']
        self.assertEqual(sorted(mark['file'] for mark in marks), ['01_pick.jpg', '03_pick.jpg'])
        words = b'\n'.join([*(name.encode() for name in got), *(data for name, data in got.items() if name.endswith('.json'))])
        for trace in (b'look', b'saved_at', b'02_pick', b'202612', b'2026-12'):
            self.assertNotIn(trace, words)
        with zipfile.ZipFile(report.make_zip(a.report_ctx, True, public=True)) as z:
            public = z.read('details.txt').decode('utf-8')
        for details in (got['details.txt'].decode('utf-8'), public, report.full_text(a.report_ctx, 'en')):
            for trace in ('draft saved', 'unsure', '202612'):
                self.assertNotIn(trace, details)
        self.assertEqual(json.loads(got['drafts/1/draft.json'])['first_pick'], 'me')
        rw.close()
        self.assertEqual(doubts.read(folder)['files'], {'01_pick.jpg': 'sent', '02_pick.jpg': 'removed', '03_pick.jpg': 'sent'})
        self.assertEqual(doubts.waiting(a.drafts), [])
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_cancel_and_an_open_report_window(self):
        a = self.offering()
        folder = self.unsure(2)
        a.post('doubts', (folder, 2, 1000.0))
        self.idle(a, 1400)
        self.lobby(a, None)
        report.open_report(a.root, 'idea', a.report_ctx, a.skin.colors, 'en')
        other = report.window('draft-helper')
        a.offer_view.invoke()
        self.assertIs(report.window('draft-helper'), other)
        self.assertEqual(self.shown_line(a), 'The tool was unsure about 2 pictures. Send them to the developer?')
        other.report.close()
        self.view_offer(a)
        rw = report.window('draft-helper').report
        rw.widgets['shot_remove'].invoke()
        rw.close()
        self.assertEqual(doubts.read(folder)['files'], {'02_pick.jpg': 'removed', '01_pick.jpg': 'offered'})
        a.post('doubts', (folder, 0, 1400.0))
        self.idle(a, 2000)
        self.assertIsNone(self.shown_line(a))
        self.assertEqual(self.server.requests, [])
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_pictures_that_cannot_be_shown(self):
        for broken, key in ((False, 'shots_empty'), (True, 'shots_failed')):
            a = self.offering()
            folder = self.unsure(1, refused=True)
            a.post('doubts', (folder, 1, 1000.0))
            self.idle(a, 1400)
            self.lobby(a, None)
            with mock.patch.object(doubts, 'waiting', side_effect=OSError('x')) if broken else mock.patch.object(app, 'OFFER_ERROR_MS', 50):
                self.view_offer(a)
            self.assertIsNone(report.window('draft-helper'))
            if broken:
                self.assertEqual(self.shown_line(a), report.text(key, 'en'))
            else:
                self.assertEqual(a.offer_message, key)
                self.wait(a, lambda: self.shown_line(a) is None)
            a.watcher = None
            a.close()
            shutil.rmtree(folder)
        self.assertEqual(self.errors, [])

    def test_recorded_drafts_are_masked_before_they_are_sent(self):
        """Ô tích Kèm ảnh lượt draft đã lưu: tối đa 6 ảnh mới nhất, đã che tên, chỉ từ thư mục trận; GitHub không bao giờ có ảnh."""
        a = self.offering()
        old, new = self.unsure(4), self.unsure(3, day=22)
        os.remove(os.path.join(old, doubts.FILE_NAME))
        foreign = self.path('drafts', 'my pictures')
        shutil.copytree(new, foreign)
        self.unsure(2, day=23, refused=True)
        doubts.set_state([(new, '02_pick.jpg')], 'removed')
        shots = a.recorded_shots()
        self.assertEqual([shot.arc for shot in shots], ['drafts/1/03_pick.jpg', 'drafts/1/01_pick.jpg', *[f'drafts/2/0{n}_pick.jpg' for n in (4, 3, 2, 1)]])
        self.assertEqual(shots[2].label, 'Draft of 20 Dec 2026, 20:15: picture 4')
        rw = report.open_report(a.root, 'bug', a.report_ctx, a.skin.colors, 'en').report
        rw.widgets['summary'].var.set('Wrong hero')
        rw.widgets['file_pictures'].check.toggle()
        self.wait(a, lambda: rw.load_job is None)
        self.look_at_all(a)
        got = self.send(a, rw)
        pictures = [data for name, data in got.items() if name.endswith('.jpg')]
        self.assertEqual((len(pictures), {self.marked(data) for data in pictures}), (6, {0}))
        self.assertNotIn(b'2026-12-20T', b''.join(data for name, data in got.items() if name.startswith('drafts') and name.endswith('.json')))
        rw.close()
        for ticked in (False, True):
            with zipfile.ZipFile(report.make_zip(a.report_ctx, ticked)) as z:
                self.assertEqual([name for name in z.namelist() if name.startswith('drafts') or name.endswith('.jpg')], [])
        a.close()
        self.assertEqual(self.errors, [])

    def test_draft_folder_name_never_leaves_with_an_error(self):
        """Lỗi file trong thư mục của trận: tên thư mục (ngày giờ bắt đầu trận) không có trong báo lỗi nào."""
        a = self.offering()
        stamp = '20261220_213638_739'
        try:
            open(self.path('drafts', stamp, '03_pick.jpg'), 'wb')
        except OSError:
            app.log_error(traceback.format_exc())
        with open(self.path('logs', 'app_error.log'), encoding='utf-8') as f:
            self.assertIn(stamp, f.read())
        rw = report.open_report(a.root, 'bug', a.report_ctx, a.skin.colors, 'en').report
        rw.widgets['summary'].var.set('No picture')
        rw.github()
        self.wait(a, lambda: rw.file_job is None)
        with zipfile.ZipFile(rw.file) as z:
            public = {name: z.read(name).decode('utf-8') for name in z.namelist()}
        private = {name: data.decode('utf-8') for name, data in self.send(a, rw).items()}
        post, = self.server.posts()
        texts = {'post': json.loads(post['body'])['details'], 'link': urllib.parse.unquote(self.rec.opened[-1]), 'clipboard': self.rec.copied[-1],
                 'details.txt': private['details.txt'], 'log': private['logs/app_error.log'], 'public log': public['logs/app_error.log'],
                 'public details.txt': public['details.txt']}
        for name, text in texts.items():
            with self.subTest(name=name):
                self.assertNotIn(stamp[:15], text)
                self.assertIn('<draft>', text)
        rw.close()
        a.close()
        self.assertEqual(self.errors, [])

    def test_labels_of_the_pictures(self):
        folder = self.unsure(1)
        rule = 'rta_cs_dodge_down_desc'

        def label(*marks):
            return app.App.picture_label(doubts.Picture(folder, '01_pick.jpg', 'new', [{'set': None, 'read': None, **mark} for mark in marks]))
        for lang, want in (('en', ('You corrected: Your pick #1', "Not sure: Opponent's pre-ban 2", 'Could not read: First pick side',
                                   "Opponent's rank has no sample yet", "Read in two different ways: Opponent's banned hero (and 1 more)")),
                           ('vi', ('Bạn đã sửa: Pick #1 của bạn', 'Đọc chưa chắc: Pre-ban 2 của đối thủ', 'Không đọc được: Bên pick trước',
                                   'Hạng đối thủ chưa có mẫu', 'Đọc hai lần khác nhau: Tướng bị ban của đối thủ (và 1 ô khác)'))):
            i18n.set_language(lang)
            got = (label({'cell': 'pick.me.0', 'why': 'corrected'}), label({'cell': 'preban.opp.1', 'why': 'conflict'}),
                   label({'cell': 'first_pick', 'why': 'first'}), label({'cell': 'rank', 'why': 'rank'}),
                   label({'cell': 'banned.opp', 'why': 'replaced'}, {'cell': 'pick.me.1', 'why': 'weak'}))
            self.assertEqual(got, want)
            self.assertIn(app.rule_text(rule), label({'cell': 'rule', 'why': 'rule', 'set': rule}))
        with open(os.path.join(folder, 'draft.json'), 'w') as f:
            json.dump({'first_pick': None}, f)
        self.assertEqual(label({'cell': 'pick.opp.2', 'why': 'weak'}), 'Đọc chưa chắc: ' + i18n.t('card_opp', n=3))

    def test_corrections_reach_the_collector(self):
        """Sửa ô, chọn luật Warfare trong trận và ảnh tướng mới đều báo cho doubts; trận đã xong thì ghi thẳng vào file của nó."""
        calls = []
        rec = types.SimpleNamespace(lock=threading.RLock(), board_seen=True, quiet_reads=0, read_at=0.0, doubts=types.SimpleNamespace(
            corrected=lambda d, key: calls.append(('corrected', d, key)), rule_chosen=lambda rule: calls.append(('rule', rule)),
            new_art=lambda d: calls.append(('art', d))))
        a = self.open(start=False)
        d = self.play(a, 3, 'my_turn')
        a.watcher.rec = rec
        a.correct(('pick', 'me', 0), 'c1001')
        a.context_boxes['rule'].current(1)
        a.context_chosen('rule')
        a.art_checked_draft = d
        a.drop_unread()
        self.assertEqual(calls, [('corrected', d, ('pick', 'me', 0)), ('rule', a.rule_now()), ('art', d)])
        a.watcher = None
        a.art_checked_draft.folder = self.unsure(1)
        a.drop_unread()
        self.assertIsNone(doubts.read(d.folder))
        a.close()
        self.assertEqual(self.errors, [])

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
            a.toggle_compact()
            for lang in ('en', 'vi'):
                a.set_language(lang)
                for status in (('ok', (1920, 1080)), ('no_game', None), ('emu_wait', None), ('emu_adb_off', None), ('bad_size', (900, 720))):
                    a.status = status
                    a.render()
                    a.root.update_idletasks()
                    self.assertEqual(shown(), list(bar.ORDER), (scaling, lang))
                    self.assertLessEqual(head.winfo_reqwidth(), a.tabs.winfo_reqwidth(), (scaling, lang, status))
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
        self.assertEqual(a.advice_title['text'], 'Tới lượt bạn · Pick #1')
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
        good = {'theme': 'light', 'topmost': False, 'compact': True, 'auto_compact': True, 'sound': False, 'auto_update': False, 'players': 2000,
                'pos': [10, 20], 'account': {'no': 7, 'name': 'Someone', 'world': 'world_global'}, 'language': 'vi',
                'my_grade': 'legend', 'opp_grade': 'gold', 'rule': 'rta_cs_dodge_down_desc', 'source': 'emulator', 'ask_pictures': False}
        bad = {'theme': ['light'], 'topmost': 1, 'compact': 'yes', 'auto_compact': 1, 'sound': None, 'auto_update': 1.0, 'players': 2000.0,
               'pos': [10.5, 20], 'account': {'no': 2 ** 70, 'name': 'Someone', 'world': 'world_global'}, 'language': {'vi': 1},
               'my_grade': ['legend'], 'opp_grade': 'diamond', 'rule': 5, 'source': ['emulator'], 'ask_pictures': 0}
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
        old = mock.Mock(draft=None, lobby=None, rec=None)
        old.stopping.is_set.return_value = True
        old.is_alive.side_effect = [True, False, False]
        new = mock.Mock(draft=None, lobby=None, rec=None)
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
        self.wait(a, lambda: a.advice_title['text'] == 'Before the battle' and a.advice.rows)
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
        self.assertTrue(all(os.path.exists(path) for path in (app.TURN_SOUND, app.BAN_SOUND, app.LOW_SOUND)))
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
        self.assertEqual(a.h2h_head['style'], 'Strong.TLabel')
        self.assertEqual({str(box['justify']) for box in a.speed_boxes}, {'right'})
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

    PICKS = (('opp', 0, 'Kawerik'), ('me', 0, 'Lady of the Scales'), ('me', 1, 'Estelle'), ('opp', 1, 'Diene'), ('opp', 2, 'Aki'),
             ('me', 2, 'Uncharted Pioneer Politis'), ('me', 3, 'Monarch of the Sword Iseria'), ('opp', 3, 'Celine'),
             ('opp', 4, 'Yulha'), ('me', 4, 'Shepherd of the Dark Diene'))

    def play(self, a, picks, stage, prebans=4, skip=(), banned=None, read=()):
        """Cho `a` theo dõi một trận giả đã có `picks` pick đầu của PICKS (đối thủ pick trước). read: 4 pre-ban đọc từ màn hình."""
        d = Draft(10.0)
        for counter, hero in zip(d._prebans, read):
            counter[hero] += 1
        d.correct('first_pick', 'opp')
        for n, name in enumerate(('Lisette', 'Rhianna and Luciella', 'Notos', 'Psyche')[:prebans]):
            d.correct(('preban', SIDES[n // 2], n % 2), self.hero(a, name))
        for no, (side, i, name) in enumerate(self.PICKS[:picks], 1):
            if no not in skip:
                d.correct(('pick', side, i), self.hero(a, name))
        for side, i in (banned or {}).items():
            d.correct(('banned', side), i)
        d.stage, d.changed, d.last = stage, 11.0, 12.0
        d.stage_since = d.last - advisor.BAN_SETTLE
        a.art_checked_draft = d
        self.follow(a, d)
        return d

    def follow(self, a, d):
        event = types.SimpleNamespace(set=lambda: None, is_set=lambda: False)
        a.watcher = types.SimpleNamespace(draft=d, rec=None, stopping=event, is_alive=lambda: True, join=lambda seconds: None)
        a.root.after_cancel(a.poll_job)
        a.poll()
        a.root.update()

    def play_on(self, a):
        """Cùng trận đang theo dõi, đọc thêm một lần."""
        self.follow(a, a.live)

    @staticmethod
    def words(canvas, tag='all'):
        return [canvas.itemcget(i, 'text') for i in canvas.find_withtag(tag) if canvas.type(i) == 'text']

    def test_my_turn_shows_one_big_suggestion_and_four_rows(self):
        """Lượt mình: gợi ý số 1 là khối lớn (tên cỡ 20), 4 hàng gọn sau nó, mỗi hàng một lý do; lượt đối thủ chỉ có hàng. Chữ trên
        bàn và bảng gợi ý chỉ có ba cỡ 12 / 14 / 20 ở 100 % và 150 %."""
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            px = a.skin.px
            big = lambda: [a.advice.itemcget(i, 'text') for i in a.advice.find_all()
                           if a.advice.type(i) == 'text' and f'-{px(widgets.LARGE)}' in a.advice.itemcget(i, 'font')]
            self.play(a, 5, 'my_turn')
            rows = a.view['rows']
            self.assertEqual(a.advice.rows, [(r['hero'],) for r in rows])
            self.assertEqual(len(rows), 5)
            self.assertIn(a.names[rows[0]['hero']], big())
            self.assertEqual(len(big()), 3)
            heights = [round(area[3] - area[1]) for area in a.advice.areas[:5]]
            self.assertEqual(heights, [px(widgets.BEST_H)] + [px(widgets.ROW_H)] * 4)
            self.assertEqual(self.words(a.advice)[0], i18n.t('order_line'))
            for row in rows:
                if row['reasons']:
                    self.assertIn(advisor.top_reason(a.adviser, row), ' '.join(self.words(a.advice)))
            sizes = {canvas.itemcget(i, 'font').rsplit('-', 1)[1] for canvas in (a.advice, a.board, a.pairs)
                     for i in canvas.find_all() if canvas.type(i) == 'text'}
            self.assertEqual(sizes, {str(px(n)) for n in (12, 14, 20)})
            self.play(a, 7, 'opp_turn')
            self.assertEqual((len(a.advice.rows), big()), (5, []))
            self.assertEqual({round(area[3] - area[1]) for area in a.advice.areas[:5]}, {px(widgets.ROW_H)})
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def test_suggestions_stay_in_place(self):
        """Trạng thái không đổi thì không vẽ lại; lưu ý hiện thêm (thiếu pre-ban) không đẩy các gợi ý đi chỗ khác; chữ dài nhất
        vẫn nằm trong khung ở cửa sổ thu gọn, cả hai thứ tiếng."""
        a = self.open(start=False)
        self.play(a, 5, 'my_turn')
        with mock.patch.object(a.advice, 'render', side_effect=AssertionError('drawn again')):
            a.render()
        places = lambda: [area[:4] for area in a.advice.areas]
        for compact in (False, True):
            if a.compact != compact:
                a.toggle_compact()
            for lang in ('en', 'vi'):
                a.set_language(lang)
                self.play(a, 5, 'my_turn')
                before = places()
                size = a.root.winfo_reqwidth(), a.root.winfo_reqheight()
                self.play(a, 5, 'my_turn', prebans=2, skip=(1,))
                self.assertTrue(a.view['note'])
                self.assertEqual(places(), before)
                self.assertEqual((a.root.winfo_reqwidth(), a.root.winfo_reqheight()), size)
                for picks, stage in ((5, 'my_turn'), (7, 'opp_turn'), (9, 'my_turn'), (10, 'ban'), (0, None)):
                    self.play(a, picks, stage, prebans=2, skip=(1,) if picks < 10 else ())
                    self.assertLessEqual(a.advice.bbox('all')[3], int(a.advice['height']), (compact, lang, picks))
                    self.assertLessEqual(a.advice.bbox('all')[2], int(a.advice['width']) + 2, (compact, lang, picks))
                    self.assertNotIn('…', ' '.join(self.words(a.advice)[:1]), (compact, lang, picks))
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_low_sample_label(self):
        """Dưới 30 trận: ghi Chưa đủ trận và không hiện con số nào; 30-99 trận: ghi Ít trận; từ 100 trận: không ghi gì."""
        a = self.open(start=False)
        self.play(a, 5, 'my_turn')
        v = copy.deepcopy(a.view)
        for n, matches in enumerate((29, 30, 99, 100, 12)):
            v['rows'][n]['matches'] = matches
        for lang, none, low in (('en', 'Not enough matches', 'Few matches'), ('vi', 'Chưa đủ trận', 'Ít trận')):
            i18n.set_language(lang)
            a.advice.render(v, a.palette())
            words = self.words(a.advice)
            self.assertEqual((words.count(none), words.count(low), words.count('—')), (2, 2, 2 + 3))
        i18n.set_language('en')
        self.play(a, 10, 'ban')
        counts = {hero: int(a.adviser.m['n_hero'][0, a.adviser.ix[hero]]) for hero in a.live.picks['me']}
        self.assertEqual([r['matches'] for r in a.view['risk']], [counts[r['hero']] for r in a.view['risk']])
        v = copy.deepcopy(a.view)
        for row, matches in zip(v['risk'], (30, 29, 0, 100)):
            row['matches'] = matches
        for row in v['rows']:
            row['matches'] = 100
        a.advice.render(v, a.palette())
        words = self.words(a.advice)
        for row, shown in zip(v['risk'], (True, False, False, True)):
            self.assertEqual(f"{row['risk']:.0%}" in words[words.index(i18n.t('risk_title')):], shown)
        self.assertEqual(words.count('—'), 2)
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_longest_names_are_not_cut(self):
        """Tên dài nhất hiện đủ trong khối gợi ý số 1, trong dòng cặp (cả khi là tướng thẻ 3) và trong cửa sổ chi tiết, ở 100 % và
        150 %; bấm vào đúng tướng nào thì ra tướng đó."""
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            px = a.skin.px
            moro, schuri = self.hero(a, 'Bunny Girl Great Detective Moro'), self.hero(a, 'Westwind Executioner Schuri')
            self.play(a, 5, 'my_turn')
            v = copy.deepcopy(a.view)
            v['rows'][0]['hero'] = moro
            for lang in ('en', 'vi'):
                i18n.set_language(lang)
                a.advice.render(v, a.palette())
                self.assertIn(a.names[moro], self.words(a.advice))
                for heroes, guard in (((moro, schuri), None), ((moro, schuri), moro), ((schuri, moro), moro), ((moro, schuri), schuri),
                                      ((schuri, moro), schuri)):
                    for pair in v['pairs']:
                        pair.update(heroes=heroes, guard=guard)
                    a.pairs.render(v, a.palette())
                    self.assertNotIn('…', ' '.join(self.words(a.pairs)), (scaling, lang, heroes, guard))
                    boxes = [a.pairs.bbox(i) for i in a.pairs.find_all() if a.pairs.type(i) in ('text', 'image')]
                    for n, one in enumerate(boxes):
                        for two in boxes[n + 1:]:
                            wide = min(one[2], two[2]) - max(one[0], two[0])
                            self.assertFalse(wide > 1 and min(one[3], two[3]) - max(one[1], two[1]) > px(3), (scaling, lang, guard, one, two))
                    for i in a.pairs.find_all():
                        if a.pairs.type(i) == 'text' and (name := a.pairs.itemcget(i, 'text')) in (a.names[moro], a.names[schuri]):
                            x0, y0, x1, y1 = a.pairs.bbox(i)
                            for x in (x0 + 1, x1 - 1):
                                area = a.pairs._at(types.SimpleNamespace(x=x, y=(y0 + y1) // 2))
                                self.assertEqual(a.names[area[6]], name)
            i18n.set_language('en')
            a.show_hero(moro)
            details = a.hero_win.details
            for hero in a.adviser.codes:
                d = a.adviser.details(hero)
                if d:
                    details.render(hero, a.names[hero], d, a.names, a.items, a.palette(), 'why')
                    self.assertNotIn('…', ' '.join(self.words(details)), (scaling, a.names[hero]))
                    self.assertLessEqual(details.bbox('all')[3], int(details['height']), (scaling, a.names[hero]))
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    RECORD = {'games': 200, 'won': 100, 'first': [100, 50], 'second': [100, 50], 'days': ['2026-11-01', '2026-12-01']}

    def record_of(self, a, mine=(), theirs=()):
        """Thành tích giả cho `a`. mine, theirs: [(code, số trận thắng, số trận ra sân)]."""
        self.wait(a, lambda: a.speeds)
        rows = lambda heroes: [{'hero': h, 'won': won, 'fought': n, 'picked': n} for h, won, n in heroes]
        a.facts_loaded(a.cfg['account'], a.speeds, {**self.RECORD, 'heroes': rows(mine), 'opponents': rows(theirs)})
        a.render()

    def test_facts_are_read_off_the_ui_thread(self):
        """speed.json và thành tích đã lưu đọc ở luồng riêng, rồi có mặt ở advisor; đổi mô hình thì vẫn còn."""
        threads, table = [], {'pairs': {('c0001', 'c0002'): (40, 30, 10, 0.9)}}
        summary = {**self.RECORD, 'heroes': [{'hero': 'c0001', 'won': 3, 'fought': 5, 'picked': 5}], 'opponents': []}

        def reader(result):
            return lambda *args: threads.append(threading.current_thread()) or result
        with open(self.path('settings.json'), 'w', encoding='utf-8') as f:
            json.dump({'account': {'no': 7, 'world': 'world_global', 'name': 'Someone', 'season': None}}, f)
        with mock.patch.object(app, 'load_table', reader(table)), mock.patch.object(record, 'summary', reader(summary)):
            a = self.open(start=False)
            self.wait(a, lambda: a.speeds is table)
        self.assertEqual(len(threads), 2)
        self.assertNotIn(threading.main_thread(), threads)
        for adviser in (a.adviser, a.load_adviser()):
            self.assertEqual((adviser.speeds, adviser.mine), (table, {'c0001': (3, 5)}))
        a.facts_loaded({'no': 8}, table, None)
        self.assertIs(a.summary, summary)
        a.close()
        self.assertEqual(self.errors, [])

    def test_one_broken_file_keeps_the_other_facts(self):
        """speed.json hỏng thì vẫn còn thành tích đã lưu, và ngược lại; mỗi lỗi ghi vào nhật ký một lần."""
        a, account, posted, logged = self.open(start=False), {'no': 7, 'world': 'world_global'}, [], []
        self.wait(a, lambda: a.speeds)
        summary = {**self.RECORD, 'heroes': [], 'opponents': []}
        broken = self.path('speed.json')
        with open(broken, 'w', encoding='utf-8') as f:
            f.write('{bad')
        with mock.patch.object(app, 'log_error', logged.append), mock.patch.object(a, 'post', lambda *got: posted.append(got)):
            with mock.patch.object(record, 'summary', lambda *args: summary), mock.patch.object(a, 'speed_file', broken):
                a.fetch_facts(account)
            with mock.patch.object(record, 'summary', side_effect=ValueError('broken')):
                a.fetch_facts(account)
        self.assertEqual(posted[0], ('facts', (account, None, summary)))
        self.assertTrue(posted[1][1][1]['pairs'])
        self.assertIsNone(posted[1][1][2])
        self.assertEqual(len(logged), 2)
        a.close()
        self.assertEqual(self.errors, [])

    def test_own_record_on_the_draft_tab(self):
        a = self.open(start=False)
        self.record_of(a, theirs=[(a.view['rows'][1]['hero'], 4, 20)])
        for lang, words in (('en', 'you often lose to this hero: won 4 of 20'), ('vi', 'bạn hay thua tướng này: thắng 4 / 20')):
            a.set_language(lang)
            self.assertEqual(self.words(a.advice).count(words), 1)
        a.set_language('en')
        self.play(a, 5, 'my_turn')
        best = a.view['rows'][0]['hero']
        self.record_of(a, mine=[(best, 7, 10)])
        self.assertIn('you won 7 of 10', self.words(a.advice))
        a.show_hero(best)
        self.assertIn('You won 7 of 10 matches with it', ' '.join(self.words(a.hero_win.details)))
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_opponent_turn_and_final_ban_say_what_matters(self):
        """Lượt đối thủ: mức đáng ngại bằng chữ, không có số thắng; ba tướng để đáp trả, bấm vào chỉ mở chi tiết. Ban cuối: khả năng
        thắng sau mỗi lựa chọn và lý do."""
        a = self.open(start=False)
        self.play(a, 7, 'opp_turn')
        words = self.words(a.advice)
        self.assertEqual(len([w for w in words if w in ('High', 'Medium', 'Low')]), len(a.view['rows']))
        self.assertFalse([w for w in words if w[:1] in '+-' and w[1:2].isdigit()])
        replies = [r['hero'] for r in a.view['replies']]
        self.assertEqual([area[6] for area in a.advice.areas[-3:]], replies)
        self.assertIn('Your heroes to answer with (estimate)', words)
        board = copy.deepcopy(a.live.picks)
        a.take(*a.advice.areas[-3][5:7])
        self.assertEqual((a.live.picks, a.hero_win.hero), (board, replies[0]))
        a.watcher = None
        self.play(a, 10, 'ban')
        words = self.words(a.advice)
        for row in a.view['rows']:
            self.assertIn(f"{row['win']:.0%}", words)
            self.assertIn(advisor.ban_reason(a.adviser, row), ['', *words])
        self.assertTrue(any(row['reason'] for row in a.view['rows']))
        a.watcher = None
        a.close()
        b = self.open(start=False)
        b.correct(('preban', 'me', 0), self.hero(b, 'Lisette'))
        b.correct(('preban', 'opp', 0), self.hero(b, 'Notos'))
        b.correct(('pick', 'me', 0), self.hero(b, 'Kawerik'))
        self.assertEqual(b.view['kind'], 'opp_pick')
        b.take(*b.advice.areas[-1][5:7])
        self.assertEqual(b.board_draft.count('opp') + b.board_draft.count('me'), 1)
        b.close()
        self.assertEqual(self.errors, [])

    def test_wave_two_texts_fit(self):
        """Mọi giai đoạn, hai thứ tiếng, 100 % và 150 %, đầy đủ và thu gọn, có thành tích của mình: chữ nằm trong khung, không chồng
        nhau, cỡ cửa sổ không đổi; bảng Chuẩn bị vào trận chứa được mọi tên tướng."""
        longest = 'Bunny Girl Great Detective Moro'
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            canvas = a.advice
            known = [c for c in a.adviser.codes if c in a.names]
            self.record_of(a, [(h, 188, 299) for h in known], [(h, 88, 299) for h in known])
            for compact in (False, True):
                if a.compact != compact:
                    a.toggle_compact()
                sizes = set()
                for lang in ('en', 'vi'):
                    a.set_language(lang)
                    for picks, stage, banned, prebans in ((0, None, None, 0), (3, 'opp_turn', None, 3), (4, 'opp_turn', None, 3), (5, 'my_turn', None, 3), (6, 'my_turn', None, 3),
                                                          (7, 'opp_turn', None, 3), (8, 'opp_turn', None, 3), (9, 'my_turn', None, 3), (10, 'ban', None, 4),
                                                          (10, 'ready', None, 4), (10, 'ready', {'me': 3, 'opp': 4}, 4)):
                        case = (scaling, compact, lang, picks, stage, banned)
                        self.play(a, picks, stage, prebans=prebans, banned=banned)
                        sizes.add((a.root.winfo_width(), a.root.winfo_height()))
                        self.fits(canvas, case)
                        if a.view.get('pairs'):
                            self.fits(a.pairs, case)
                    v = a.view
                    self.assertEqual((v['kind'], len(v['rows'])), ('prepare', 4))
                    canvas.render({**v, 'rows': [], 'note': i18n.t('note_ban_unread'), 'bans': [
                        (side, card, [(i, None if i else self.hero(a, longest)) for i in (0, 1, 3, 4)]) for side, card in zip(SIDES, (0, 1))]},
                                  a.palette())
                    self.fits(canvas, (scaling, compact, lang, 'ban not read'))
                    names = [self.hero(a, longest)] if compact else known
                    for n in range(0, len(names), 4):
                        canvas.render({**v, 'mine': names[:4] if len(names) > 3 else v['mine'],
                                       'rows': [a.adviser.opponent(h, v['mine']) for h in names[n:n + 4]]}, a.palette())
                        self.fits(canvas, (scaling, compact, lang, names[n:n + 4]), cut=True)
                self.assertEqual(len(sizes), 1, (scaling, compact, sizes))
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def fits(self, canvas, case, cut=False):
        """Chữ trên `canvas` nằm trong khung và không đè lên chữ hay hình khác; cut: cho phép tên trang bị dài bị cắt bằng dấu …."""
        boxes = [(canvas.bbox(i), canvas.type(i), canvas.itemcget(i, 'text') if canvas.type(i) == 'text' else '')
                 for i in canvas.find_all() if canvas.type(i) == 'text' or (canvas.type(i) == 'image' and 'hover' not in canvas.gettags(i))]
        boxes = [b for b in boxes if b[0] and b[0][2] - b[0][0] < int(canvas['width']) * 0.95 or b[1] == 'text']
        for (x0, y0, x1, y1), kind, text in boxes:
            self.assertTrue(x0 >= -1 and x1 <= int(canvas['width']) + 2 and y1 <= int(canvas['height']), (case, text, (x0, y0, x1, y1)))
            if not cut:
                self.assertNotIn('…', text, (case, text))
        for n, (one, _, text) in enumerate(boxes):
            for two, _, other_text in boxes[n + 1:]:
                wide, high = min(one[2], two[2]) - max(one[0], two[0]), min(one[3], two[3]) - max(one[1], two[1])
                if text.strip(' ·') and other_text.strip(' ·'):
                    self.assertFalse(wide > 1 and high > 5, (case, text, other_text, one, two))

    def test_card_headers_have_room(self):
        """Hàng tiêu đề không cắt chữ nào, hai thứ tiếng, 100 % và 150 %: nút chuyển trang cạnh tiêu đề dài nhất (cả khi thu gọn), nút
        tích tướng đã dùng cạnh dòng giải thích với con số ba chữ số; lưu ý dài nhất vẫn trong khung."""
        longest = ['Bunny Girl Great Detective Moro', 'Westwind Executioner Schuri', 'Monarch of the Sword Iseria',
                   'Uncharted Pioneer Politis', 'Shepherd of the Dark Diene']

        def roomy(head, case):
            for w in head.winfo_children():
                if w.winfo_manager():
                    self.assertGreaterEqual(w.winfo_width(), w.winfo_reqwidth(), (case, w.winfo_class(), w.cget('text') if 'text' in w.keys() else ''))
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            codes = [c for c, _ in a.heroes()]
            for lang in ('en', 'vi'):
                a.set_language(lang)
                a.tabs.select(a.tab_record)
                a.owned = set()
                self.record_of(a, [(h, 1, 2) for h in codes[:150]])
                a.root.update()
                roomy(a.used_btn.master, (scaling, lang, 'empty'))
                a.tick_used()
                a.root.update()
                self.assertIn('150', a.used_label['text'])
                roomy(a.used_label.master, (scaling, lang, 'ticked'))
                a.tabs.select(a.tab_draft)
                for compact in (False, True):
                    if a.compact != compact:
                        a.toggle_compact()
                    self.play(a, 7, 'opp_turn')
                    self.follow(a, None)
                    self.assertEqual((a.page, a.view['kind']), ('last', 'opp_pick'))
                    roomy(a.page_row.master, (scaling, lang, compact))
                    size = a.root.winfo_reqwidth(), a.root.winfo_reqheight()
                    self.play(a, 7, 'opp_turn')
                    a.time_shown = '', False
                    a.show_time(50, False)
                    a.show_time(10, True)
                    a.root.update()
                    self.assertTrue(a.time_label.winfo_ismapped())
                    roomy(a.time_label.master, (scaling, lang, compact, 'clock'))
                    self.assertEqual((a.root.winfo_reqwidth(), a.root.winfo_reqheight()), size)
                    self.play(a, 10, 'ready', banned={'me': 3, 'opp': 4})
                    self.follow(a, None)
                    a.ticked, a.model_time = [self.hero(a, name) for name in longest], datetime.datetime(2026, 1, 1)
                    a.shown = None
                    a.render()
                    self.fits(a.advice, (scaling, lang, compact), cut=True)
                    self.assertFalse(self.words(a.advice)[-1].endswith('…'), (scaling, lang, compact))
                a.toggle_compact()
            a.close()
        self.assertEqual(self.errors, [])

    def test_words_that_judge_are_readable(self):
        """Màu của mức đáng ngại, trước / sau, hay thua: ít nhất 4,5:1 trên nền khung và trên dòng đang rê chuột, cả hai màu nền."""
        def light(color):
            v = [n / 12.92 if n <= 0.03928 else ((n + 0.055) / 1.055) ** 2.4 for n in (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))]
            return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
        a = self.open(start=False)
        for _ in range(2):
            c = a.palette()
            for color in {*widgets.THREAT_TONE.values(), 'bad', 'ok', 'warn', 'muted'}:
                for back in ('card', 'hover'):
                    lo, hi = sorted((light(c[color]), light(c[back])))
                    self.assertGreaterEqual((hi + 0.05) / (lo + 0.05), 4.5, (a.cfg['theme'], color, back))
            a.toggle_theme()
        a.close()
        self.assertEqual(self.errors, [])

    def test_after_the_draft(self):
        """Hết trận: xem lại Trận vừa rồi, 3 phút sau tự sang Pre-ban trận tới; đang mở cửa sổ chọn tướng thì đợi; người dùng đã tự
        chọn thì thôi tự chuyển; trận mới thì luôn hiện ngay."""
        clock = [1000.0]
        a = self.open(start=False)
        height = a.advice_title.master.winfo_height()
        with mock.patch.object(app.time, 'monotonic', lambda: clock[0]):
            self.assertEqual((a.page_row.winfo_manager(), a.hint.winfo_manager()), ('', 'pack'))
            d = self.play(a, 10, 'ready', banned={'me': 3, 'opp': 4})
            self.assertEqual(a.page_row.winfo_manager(), '')
            self.follow(a, None)
            self.assertEqual((a.board_draft, a.page, a.page_var.get(), a.view['kind']), (d, 'last', 'last', 'prepare'))
            self.assertEqual((a.page_row.winfo_manager(), a.hint.winfo_manager()), ('pack', ''))
            self.assertEqual(a.advice_title.master.winfo_height(), height)
            clock[0] += app.NEXT_AFTER - 1
            self.follow(a, None)
            self.assertEqual(a.page, 'last')
            a.edit(('pick', 'opp', 0))
            clock[0] += 2
            self.follow(a, None)
            self.assertEqual(a.page, 'last')
            a.picker.destroy()
            self.follow(a, None)
            self.assertEqual((a.page, a.page_var.get(), a.view['kind'], a.board_draft.count('me')), ('next', 'next', 'preban', 0))
            a.edit(('preban', 'me', 0))
            a.page_row.winfo_children()[0].invoke()
            self.assertFalse(a.picker.winfo_exists())
            self.assertEqual((a.board_draft, a.view['kind']), (d, 'prepare'))
            clock[0] += 10 * app.NEXT_AFTER
            self.follow(a, None)
            self.assertEqual(a.page, 'last')
            new = self.play(a, 1, 'my_turn')
            self.assertEqual((a.board_draft, a.page, a.page_row.winfo_manager()), (new, None, ''))
            self.follow(a, None)
            a.page_row.winfo_children()[1].invoke()
            a.correct(('preban', 'me', 0), self.hero(a, 'Lisette'))
            clock[0] += 10 * app.NEXT_AFTER
            self.follow(a, None)
            self.assertEqual((a.page, a.board_draft.prebans['me'][0]), ('next', self.hero(a, 'Lisette')))
            a.page_row.winfo_children()[0].invoke()
            self.assertIs(a.board_draft, new)
            a.clear_board()
            self.assertEqual((a.page, a.board_draft.prebans['me'][0], a.view['kind']), ('next', None, 'preban'))
        a.close()
        self.assertEqual(self.errors, [])

    def test_a_draft_without_picks_changes_nothing(self):
        """Trận bị huỷ trước pick đầu tiên: vẫn còn Trận vừa rồi, dòng tướng vừa tích và pre-ban đã điền cho trận tới."""
        a = self.open(start=False)
        lisette, notos = self.hero(a, 'Lisette'), self.hero(a, 'Notos')
        a.correct(('preban', 'me', 0), lisette)
        self.play(a, 0, 'my_turn', prebans=0)
        self.follow(a, None)
        self.assertEqual((a.page, a.page_row.winfo_manager(), a.board_draft.prebans['me'][0]), (None, '', lisette))
        a.toggle_owned(notos)
        d = self.play(a, 10, 'ready', banned={'me': 3, 'opp': 4})
        self.follow(a, None)
        ticked = a.ticked
        self.assertEqual((len(ticked), a.next_board.prebans['me'][0]), (5, None))
        a.page_row.winfo_children()[1].invoke()
        a.correct(('preban', 'me', 0), notos)
        self.play(a, 0, 'my_turn', prebans=0)
        self.assertIsNone(a.page)
        self.follow(a, None)
        self.assertEqual((a.page, a.page_row.winfo_manager(), a.board_draft.prebans['me'][0]), ('next', 'pack', notos))
        a.page_row.winfo_children()[0].invoke()
        self.assertEqual((a.board_draft, a.view['kind'], a.ticked), (d, 'prepare', ticked))
        a.close()
        self.assertEqual(self.errors, [])

    def test_mark_a_ban_that_was_not_read(self):
        """Draft xong mà chưa đọc được tướng bị ban: khung gợi ý hỏi từng bên, bấm vào tướng là đánh dấu, dùng được cả khi thu gọn; đánh
        dấu một bên thì bên kia đứng yên và còn sửa được. Thẻ 3 không có trong danh sách, thẻ chưa đọc được thì ghi tên thẻ."""
        ask = {'me': 'Which of your heroes was banned?', 'opp': 'Which opponent hero was banned?'}
        for compact in (False, True):
            a = self.open(start=False)
            if a.compact != compact:
                a.toggle_compact()

            def click(area, button=1):
                x, y = (area[0] + area[2]) // 2, (area[1] + area[3]) // 2
                a.advice.event_generate('<Motion>', x=x, y=y)
                a.advice.event_generate(f'<Button-{button}>', x=x, y=y)
                a.root.update()
            d = self.play(a, 10, 'ready', skip=(1,))
            for text in ask.values():
                self.assertIn(text, self.words(a.advice))
            self.assertIn("Opponent's card 1", self.words(a.advice))
            self.assertEqual([area[6] for area in a.advice.areas],
                             [d.picks[side][i] for side in SIDES for i in (0, 1, 3, 4)])
            click(a.advice.areas[5], button=3)
            self.assertEqual((a.hero_win.hero, d.banned), (d.picks['opp'][1], {'me': None, 'opp': None}))
            places = [area[:4] for area in a.advice.areas]
            click(a.advice.areas[1])
            self.assertEqual(d.banned, {'me': 1, 'opp': None})
            self.assertEqual([area[:4] for area in a.advice.areas], places)
            self.assertIn(f"Banned\n{a.adviser.name(d.picks['me'][1])}", self.words(a.advice))
            click(a.advice.areas[2])
            self.assertEqual(d.banned, {'me': 3, 'opp': None})
            click(a.advice.areas[4])
            self.assertEqual((d.banned, a.view['kind'], len(a.view['rows'])), ({'me': 3, 'opp': 0}, 'prepare', 4))
            click(a.advice.areas[0])
            self.assertEqual(d.banned, {'me': 3, 'opp': 0})
            d = self.play(a, 10, 'ready')
            d.stage_since = d.last - 0.5
            self.play_on(a)
            self.assertEqual((a.view['note'], len(a.advice.areas)), (i18n.t('reading'), 0))
            self.follow(a, None)
            self.assertEqual((a.page, a.view['note'], len(a.advice.areas)), ('last', i18n.t('note_ban_unread'), 8))
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def test_used_heroes_are_ticked_after_a_draft(self):
        """Hết trận thì các tướng mình đã pick được tích và có dòng nói rõ; danh sách trống, trận bị ngắt giữa chừng hay video chạy
        thử thì không đụng gì."""
        def finish(a, **kw):
            self.play(a, **kw)
            self.follow(a, None)
        full = {'picks': 10, 'stage': 'ready', 'banned': {'me': 3, 'opp': 4}}
        a = self.open(start=False)
        finish(a, **full)
        self.assertEqual((a.owned, a.ticked), (set(), []))
        kawerik, mine = self.hero(a, 'Kawerik'), {self.hero(a, name) for side, _, name in self.PICKS if side == 'me'}
        a.toggle_owned(kawerik)
        finish(a, picks=7, stage='opp_turn')
        self.assertEqual(a.owned, {kawerik})
        a.video = 'x.avi'
        finish(a, **full)
        self.assertEqual(a.owned, {kawerik})
        a.video = None
        finish(a, **full)
        self.assertEqual((a.owned, set(a.ticked)), ({kawerik, *mine}, mine))
        self.assertIn('Now ticked in My heroes', a.view['note'])
        for hero in mine:
            self.assertIn(a.names[hero], a.view['note'])
        self.assertEqual(int(a.adviser.owned.sum()), 6)
        finish(a, **full)
        self.assertEqual((a.ticked, a.view['note']), ([], ''))
        a.close()
        self.assertEqual(set(advisor.read_owned(a.names, self.path('owned.txt'))), {kawerik, *mine})
        self.assertEqual(self.errors, [])

    def test_tick_the_heroes_i_used(self):
        a = self.open(start=False)
        self.assertEqual(a.used_btn.winfo_manager(), '')
        used = [self.hero(a, name) for name in ('Kawerik', 'Lisette', 'Notos')]
        self.record_of(a, [(h, 1, 2) for h in used])
        self.assertEqual((a.used_btn['text'], a.used_btn.winfo_manager()), ('Tick the heroes you used (3 new)', 'pack'))
        self.assertIn('only these 3', a.used_label['text'])
        a.toggle_owned(used[0])
        self.assertEqual((a.used_btn['text'], a.used_label['text']), ('Tick the heroes you used (2 new)', ''))
        a.used_btn.invoke()
        self.assertEqual((a.owned, a.used_btn.winfo_manager()), (set(used), ''))
        self.assertIn('Only the 3 heroes', a.used_label['text'])
        a.set_language('vi')
        self.assertEqual(a.used_label['text'], 'Các tướng bạn đã dùng đều được tích.')
        a.close()
        self.assertEqual(self.errors, [])

    def test_who_picks_first_menu(self):
        """Bàn tự điền: hai bên; trận đọc từ game có thêm Tự động, chọn nó thì bỏ phần sửa tay."""
        shown = []

        def open_menu(a):
            a.first_btn.invoke()
            menu = shown.pop()
            return menu, [menu.entrycget(n, 'label') for n in range(menu.index('end') + 1)]
        with mock.patch.object(support, 'show_menu', lambda menu, button: shown.append(menu)):
            a = self.open(start=False)
            sides = ['You pick first', 'Opponent picks first']
            self.assertEqual(open_menu(a)[1], sides)
            d = self.play(a, 5, 'my_turn')
            menu, labels = open_menu(a)
            self.assertEqual((labels, a.first_var.get()), (['Automatic (read from the game)', *sides], 'opp'))
            menu.invoke(1)
            self.assertEqual((d.first_pick, d.fixed['first_pick']), ('me', 'me'))
            open_menu(a)[0].invoke(0)
            self.assertNotIn('first_pick', d.fixed)
            open_menu(a)
            self.assertEqual(a.first_var.get(), 'auto')
            self.follow(a, None)
            self.assertEqual(len(open_menu(a)[1]), 3)
            a.page_row.winfo_children()[1].invoke()
            self.assertEqual(open_menu(a)[1], sides)
        a.close()
        self.assertEqual(self.errors, [])

    def test_filling_in_the_prebans(self):
        """Điền một ô pre-ban trống thì mở ô trống kế tiếp, hết ô thì thôi; sửa ô đã có tướng thì không mở thêm."""
        a, titles = self.open(start=False), []
        a.edit(('preban', 'me', 1))
        for name in ('Lisette', 'Notos', 'Psyche', 'Kawerik'):
            self.assertTrue(a.picker.winfo_exists())
            titles.append(a.picker.title())
            a.picker._done(self.hero(a, name))
        self.assertEqual(titles, ['Your pre-ban 2', "Opponent's pre-ban 1", "Opponent's pre-ban 2", 'Your pre-ban 1'])
        self.assertFalse(a.picker.winfo_exists())
        a.clear_board()
        a.edit(('preban', 'me', 0))
        a.picker._done(self.hero(a, 'Lisette'))
        a.picker.destroy()
        a.edit(('preban', 'me', 0))
        a.picker._done(self.hero(a, 'Notos'))
        self.assertFalse(a.picker.winfo_exists())
        a.close()
        self.assertEqual(self.errors, [])

    def test_picker_puts_the_closest_guesses_first(self):
        a = self.open(start=False)
        d = self.play(a, 5, 'my_turn', skip=(4,))
        yulha, celine, taken = (self.hero(a, name) for name in ('Yulha', 'Celine', 'Kawerik'))
        for hero, times in ((taken, 5), (celine, 3), (yulha, 2)):
            for _ in range(times):
                d.guess(('pick', 'opp', 1), {'guess': hero, 'score': 0.7, 'gain': 0.5})
        a.edit(('pick', 'opp', 1))
        grid = a.picker.grid_
        self.assertEqual((grid.shown[:2], grid.found['text']), ([celine, yulha], 'Closest guesses first'))
        self.assertEqual(grid.shown[2:], [code for code, _ in a.heroes() if code in grid.shown[2:]])
        self.assertNotIn(taken, grid.shown)
        grid.query.set('no')
        self.assertNotIn('Closest', grid.found['text'])
        a.picker._done(yulha)
        self.assertEqual(d.picks['opp'][1], yulha)
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_not_banned_button(self):
        a = self.open(start=False)
        d = self.play(a, 10, 'ready', banned={'me': 3, 'opp': 4})
        a.edit(('pick', 'opp', 4))
        buttons = {w['text']: w for w in a.picker.grid_.bar.winfo_children() if w.winfo_class() == 'TButton'}
        self.assertNotIn('Mark as banned', buttons)
        buttons['Not banned'].invoke()
        self.assertEqual((d.banned['opp'], d.picks['opp'][4]), (None, self.hero(a, 'Yulha')))
        self.assertEqual(a.view['note'], i18n.t('note_ban_unread'))
        a.edit(('pick', 'opp', 4))
        self.assertIn('Mark as banned', [w['text'] for w in a.picker.grid_.bar.winfo_children() if w.winfo_class() == 'TButton'])
        a.picker.destroy()
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_tick_buttons_name_what_they_change(self):
        a = self.open(start=False)
        a.tabs.select(a.tab_heroes)
        look = lambda: (a.tick_btns['tick']['text'], a.tick_btns['untick']['text'])
        for lang, everyone, shown in (('en', ('Tick all', 'Untick all'), ('Tick the heroes shown', 'Untick the heroes shown')),
                                      ('vi', ('Tích tất cả', 'Bỏ tích tất cả'), ('Tích các tướng đang hiện', 'Bỏ tích các tướng đang hiện'))):
            a.set_language(lang)
            self.assertEqual(look(), everyone)
            a.hero_grid.toggle('role', 'knight')
            self.assertEqual(look(), shown)
            a.hero_grid.toggle('role', 'knight')
            a.hero_grid.query.set('lis')
            self.assertEqual(look(), shown)
            a.hero_grid.query.set('')
        a.close()
        self.assertEqual(self.errors, [])

    def test_ctrl_tab(self):
        a = self.open(start=False)
        names = lambda: a.tabs.index('current')
        for step, want in ((1, 1), (1, 2), (-1, 1), (-1, 0), (-1, len(app.TABS) - 1), (1, 0)):
            self.assertEqual((a.turn_tab(step), names()), ('break', want))
        for widget in (a.root, a.tabs):
            self.assertTrue(widget.bind('<Control-Tab>') and widget.bind('<Control-Shift-Tab>'))
        a.root.focus_force()
        for widget in (a.root, a.tabs, a.account_box):
            a.tabs.select(a.tab_record)
            a.root.update()
            widget.event_generate('<Control-Tab>')
            a.root.update()
            self.assertEqual(names(), a.tabs.index(a.tab_record) + 1, widget)
        a.tabs.select(a.tab_draft)
        a.toggle_compact()
        a.turn_tab(1)
        self.assertEqual(names(), 0)
        a.close()
        self.assertEqual(self.errors, [])

    def test_turn_colours_come_with_words(self):
        a = self.open(start=False)
        for picks, stage, text, role in ((5, 'my_turn', 'Your turn', 'accent'), (7, 'opp_turn', "Opponent's turn", 'opp'),
                                         (10, 'ban', 'Final ban', 'warn')):
            self.play(a, picks, stage)
            for _ in range(2):
                self.assertTrue(a.advice_title['text'].startswith(text))
                self.assertEqual(str(a.style.lookup(a.advice_title['style'], 'foreground')), a.palette()[role])
                a.toggle_theme()
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_board_text_contrast(self):
        """Chữ trên thẻ của bàn draft đạt ít nhất 4,5:1 so với nền thẻ ngay dưới chữ (đo trên ảnh thẻ, mép trong của thẻ), ở cả hai
        màu nền: thẻ đã khoá, thẻ đang giữ, thẻ trống, thẻ đang tới lượt, thẻ bị ban. Thẻ trống có viền khác màu thẻ."""
        def light(rgb):
            v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in (n / 255 for n in rgb)]
            return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

        def contrast(a, b):
            lo, hi = sorted((light(a), light(b)))
            return (hi + 0.05) / (lo + 0.05)
        rgb = lambda color: tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        a = self.open(start=False)
        board, px = a.board, a.skin.px
        for _ in range(2):
            c = a.palette()
            for picks, stage, banned in ((5, 'my_turn', None), (7, 'opp_turn', None), (10, 'ready', {'me': 3, 'opp': 4})):
                d = self.play(a, picks, stage, banned=banned)
                if picks == 5:
                    d.held['me'][2] = self.hero(a, 'Uncharted Pioneer Politis')
                    a.shown = None
                    a.render()
                for side in SIDES:
                    for i in range(5):
                        items = board.find_withtag(f'pick{side}{i}')
                        image = next(n for n in items if board.type(n) == 'image')
                        plates = [board.bbox(n) for n in items if 'plate' in board.gettags(n)]
                        words = [n for n in items if board.type(n) == 'text' and board.itemcget(n, 'text') == 'Banned']
                        self.assertEqual((len(plates), len(words)), (1, 1) if d.banned[side] == i else (0, 0))
                        for plate, word in zip(plates, words):
                            box = board.bbox(word)
                            self.assertTrue(plate[0] <= box[0] and box[2] <= plate[2] and plate[1] <= box[1] and box[3] <= plate[3])
                            self.assertGreaterEqual(contrast(rgb(board.itemcget(word, 'fill')), rgb(c['banned_bg'])), 4.5)
                        photo = board.itemcget(image, 'image')
                        w, h = px(widgets.CARD_W), px(widgets.CARD_H)
                        at = lambda x, y: a.root.tk.call(photo, 'get', int(x), int(y))
                        back = at(w - px(4) if side == 'me' else px(4), h // 2)
                        back = tuple(int(n) for n in (back.split() if isinstance(back, str) else back))
                        for item in items:
                            if board.type(item) == 'text' and board.itemcget(item, 'text') != 'Banned':
                                self.assertGreaterEqual(contrast(rgb(board.itemcget(item, 'fill')), back), 4.5,
                                                        (a.cfg['theme'], stage, side, i, board.itemcget(item, 'text')))
                        if not d.picks[side][i] and not d.held[side][i]:
                            edge = a.root.tk.call(photo, 'get', w // 2, 0)
                            edge = tuple(int(n) for n in (edge.split() if isinstance(edge, str) else edge))
                            self.assertGreaterEqual(contrast(edge, rgb(c['card'])), 1.35, (a.cfg['theme'], side, i))
            a.toggle_theme()
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_pairs_card_only_on_two_pick_turns(self):
        """Khung cặp tướng chỉ hiện ở tướng đầu của lượt pick hai tướng; cửa sổ không đổi cỡ và vừa cỡ chung của Arkysuite."""
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            px, sizes = a.skin.px, set()
            for picks, stage, pairs in ((0, None, False), (5, 'my_turn', True), (6, 'my_turn', False), (7, 'opp_turn', True),
                                        (9, 'my_turn', False), (10, 'ban', False)):
                self.play(a, picks, stage)
                self.assertEqual(bool(a.pairs_card.winfo_manager()), pairs, picks)
                for lang in ('vi', 'en') if pairs else ():
                    a.set_language(lang)
                    self.assertNotIn('…', ' '.join(self.words(a.pairs)), (scaling, lang, picks))
                sizes.add((a.root.winfo_width(), a.root.winfo_height()))
                self.assertLessEqual(a.tab_draft.winfo_reqheight(), a.tabs.winfo_height(), (scaling, picks))
                self.assertLessEqual(a.root.winfo_reqheight(), px(app.TOOL_SIZE[1]), (scaling, picks))
            self.assertEqual(sizes, {tuple(px(n) for n in app.TOOL_SIZE)})
            a.watcher = None
            a.close()
        self.assertEqual(self.errors, [])

    def test_compact_strip(self):
        """Cửa sổ thu gọn: có dải 4 pre-ban, khả năng thắng, thẻ chưa đọc được (bấm vào thì sửa đúng ô); ẩn hàng Steam / Giả lập."""
        a = self.open(start=False)
        self.assertEqual((a.options_row.winfo_manager(), a.strip.winfo_manager()), ('pack', ''))
        a.toggle_compact()
        self.assertEqual((a.options_row.winfo_manager(), a.strip.winfo_manager()), ('', 'pack'))
        self.play(a, 5, 'my_turn', prebans=3, skip=(1, 4))
        win = advisor.win_chance(a.adviser, a.live)
        self.assertEqual(self.words(a.strip, 'win'), ['Win chance', f'{round(win * 100)}%', f'{100 - round(win * 100)}%'])
        self.assertIn('Not read', self.words(a.strip))
        self.assertEqual(self.words(a.strip, 'unread'), ['#1', '#4'])
        self.assertEqual(len(a.strip.find_withtag('prebanopp1')), 3)

        def click(tag):
            x0, y0, x1, y1 = a.strip.bbox(tag)
            a.strip.event_generate('<Motion>', x=(x0 + x1) // 2, y=(y0 + y1) // 2)
            a.strip.event_generate('<Button-1>', x=(x0 + x1) // 2, y=(y0 + y1) // 2)
            title = a.picker.title()
            a.picker._done(self.hero(a, {'prebanopp1': 'Psyche', 'unread1': 'Diene'}[tag]))
            return title
        self.assertEqual(click('prebanopp1'), "Opponent's pre-ban 2")
        self.assertEqual(a.live.prebans['opp'][1], self.hero(a, 'Psyche'))
        self.assertEqual(click('unread1'), "Opponent's pick #4")
        self.assertEqual(a.live.picks['opp'][1], self.hero(a, 'Diene'))
        self.assertEqual(self.words(a.strip, 'unread'), ['#1'])
        self.play(a, 9, 'my_turn', skip=(1, 2, 3, 4, 5))
        self.assertEqual(self.words(a.strip, 'unread'), ['#1', '#2', '+3'])
        self.play(a, 5, 'my_turn')
        self.assertEqual(self.words(a.strip, 'unread'), [])
        for scaling in (96 / 72, 144 / 72):
            b = self.open(start=False, scaling=scaling)
            b.toggle_compact()
            for lang in ('en', 'vi'):
                b.set_language(lang)
                self.play(b, 9, 'my_turn', skip=(1, 2, 3, 4, 5))
                boxes = [b.strip.bbox(i) for i in b.strip.find_all() if b.strip.type(i) == 'text']
                self.assertLessEqual(max(box[2] for box in boxes), int(b.strip['width']) + 1, (scaling, lang))
                for n, one in enumerate(boxes):
                    for other_box in boxes[n + 1:]:
                        apart = one[2] <= other_box[0] or other_box[2] <= one[0] or one[3] <= other_box[1] + 2 or other_box[3] <= one[1] + 2
                        self.assertTrue(apart, (scaling, lang, one, other_box))
            b.watcher = None
            b.close()
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_auto_compact(self):
        """Tự thu gọn khi vào draft (tắt sẵn): trả lại cỡ và tab cũ khi xong; người dùng tự đổi cỡ giữa trận thì tool thôi can
        thiệp; cỡ do tool tự đổi không ghi vào cài đặt."""
        saved = lambda: app.load_settings(self.path('settings.json'))
        a = self.open(start=False)
        self.play(a, 2, 'my_turn')
        self.assertFalse(a.compact)
        self.follow(a, None)
        a.auto_compact_switch.invoke()
        self.assertTrue(saved()['auto_compact'])
        a.tabs.select(a.tab_speed)
        self.play(a, 2, 'my_turn')
        self.assertEqual((a.compact, a.cfg['compact'], saved()['compact']), (True, False, False))
        self.play(a, 3, 'opp_turn')
        self.assertTrue(a.compact)
        self.follow(a, None)
        self.assertEqual((a.compact, a.tabs.select()), (False, str(a.tab_speed)))

        self.play(a, 2, 'my_turn')
        a.toggle_compact()
        d = a.live
        self.assertFalse(a.compact)
        self.follow(a, d)
        self.assertFalse(a.compact)
        a.toggle_compact()
        self.follow(a, None)
        self.assertEqual((a.compact, saved()['compact']), (True, True))

        self.play(a, 2, 'my_turn', read=('c0001', 'c0002', 'c0003', 'c0004'))
        self.follow(a, None)
        self.assertTrue(a.compact)
        a.toggle_compact()
        self.play(a, 2, 'my_turn', read=('c0001', 'c0002', 'c0005', 'c0006'))
        self.assertTrue(a.compact)
        self.play(a, 10, 'ready')
        self.follow(a, None)
        a.toggle_compact()
        a.toggle_compact()
        self.assertFalse(a.compact)
        self.play(a, 0, 'my_turn', prebans=0)
        self.assertTrue(a.compact)
        a.close()
        self.assertFalse(saved()['compact'])
        b = self.open(start=False)
        self.assertEqual((b.compact, b.auto_compact_var.get()), (False, True))
        b.close()
        self.assertEqual(self.errors, [])

    def test_opponent_rank_and_rule_last_one_draft(self):
        """Hạng đối thủ và luật Warfare về Không chọn khi draft kết thúc, cả khi trận mới nối ngay sau trận cũ hay tool đóng giữa trận;
        hạng của mình giữ nguyên."""
        rule = 'rta_cs_dodge_down_desc'

        def choose():
            a.cfg.update(my_grade='legend', opp_grade='champion', rule=rule)
            a.use_context()
            a.render()
        look = lambda: tuple(app.load_settings(self.path('settings.json'))[k] for k in ('my_grade', 'opp_grade', 'rule'))
        a = self.open(start=False)
        ends = (('draft over', lambda: self.follow(a, None)), ('next draft at once', lambda: self.play(a, 1, 'my_turn')),
                ('tool closed', a.close))
        for name, end in ends:
            self.follow(a, None)
            choose()
            self.play(a, 2, 'my_turn')
            self.play_on(a)
            self.assertEqual(look(), ('legend', 'champion', rule), name)
            self.assertIsNotNone(a.adviser.rule, name)
            end()
            self.assertEqual(look(), ('legend', None, None), name)
            self.assertEqual((a.cfg['opp_grade'], a.cfg['rule']), (None, None), name)
            if end != a.close:
                self.assertIsNone(a.adviser.rule, name)
        self.assertEqual(self.errors, [])

    def test_break_in_the_middle_of_a_draft(self):
        """Mất hình quá END_AFTER giữa trận rồi đọc lại đúng trận đó: hạng đối thủ và luật Warfare trở lại, cỡ người dùng đã tự chọn
        thì giữ nguyên. Trận khác thì không trả lại gì và tự thu gọn như thường."""
        rule, prebans = 'rta_cs_dodge_down_desc', ('c0001', 'c0002', 'c0003', 'c0004')

        def frame(picks, prebans=prebans):
            return {**Tracking.pick_frame('my_turn', me=picks), 'prebans': [{'hero': hero} for hero in prebans]}

        def feed(reading, seconds):
            for _ in range(int(seconds * 4)):
                clock[0] += 0.25
                tracker.update(clock[0], reading)
                if tracker.draft is not (a.live if a.watcher else None):
                    self.follow(a, tracker.draft)
                elif a.watcher:
                    self.play_on(a)

        def start(resize):
            a.cfg.update(my_grade='legend', opp_grade='champion', rule=rule)
            a.use_context()
            feed(frame(['c0010']), 2)
            self.assertTrue(a.compact)
            if resize:
                a.toggle_compact()
            feed(None, END_AFTER + 1)
            self.assertIsNone(a.live)
            self.assertEqual((a.compact, *look()), (False, None, None))
        look = lambda: tuple(app.load_settings(self.path('settings.json'))[k] for k in ('opp_grade', 'rule'))
        a, tracker, clock = self.open(start=False), Tracker(), [0.0]
        a.auto_compact_switch.invoke()

        start(resize=True)
        feed(frame(['c0010']), 3)
        self.assertEqual((a.compact, a.cfg['compact'], *look()), (False, False, 'champion', rule))
        self.assertIsNotNone(a.adviser.rule)
        feed(None, END_AFTER + 1)
        self.assertEqual(look(), (None, None))
        feed(frame(['c0010']), 3)
        self.assertEqual((a.compact, *look()), (False, 'champion', rule))
        feed(None, END_AFTER + 1)
        feed(frame([], ('c0001', 'c0002', 'c0005', 'c0006')), 1)
        self.assertEqual((a.compact, *look()), (True, None, None))
        feed(None, END_AFTER + 1)

        start(resize=False)
        a.context_boxes['opp_grade'].current(0)
        a.context_chosen('opp_grade')
        feed(frame(['c0010']), 3)
        self.assertEqual((a.compact, *look()), (True, None, rule))
        a.toggle_compact()
        feed(frame(['c0010']), 1)
        self.assertFalse(a.compact)
        feed(None, END_AFTER + 1)
        a.toggle_compact()
        a.toggle_compact()
        feed(frame(['c0010']), 3)
        self.assertFalse(a.compact)
        feed(None, END_AFTER + 1)

        a.close()
        self.assertEqual(look(), (None, None))
        self.assertEqual(self.errors, [])

    def test_settings_are_saved_right_after_a_change(self):
        """Mỗi lần đổi một cài đặt là ghi file ngay, không đợi đóng tool; gõ chữ, đổi tab, dời cửa sổ thì không ghi. Không ghi được
        thì tool vẫn chạy và lần đổi sau ghi lại."""
        path = self.path('settings.json')
        saved = lambda key: app.load_settings(path)[key]
        a = self.open(start=False)
        self.assertFalse(os.path.exists(path))
        writes, real = [], app.save_settings
        with mock.patch.object(app, 'save_settings', lambda cfg, to: (writes.append(1), real(cfg, to))):
            a.hero_grid.query.set('vil')
            a.speed_boxes[0].insert(0, '250')
            a.account_box.insert(0, 'Someone')
            a.tabs.select(a.tab_speed)
            a.root.geometry('+60+60')
            a.root.update()
            self.assertEqual(writes, [])
            a.toggle_theme()
            self.assertEqual(saved('theme'), 'light')
            a.toggle_topmost()
            self.assertFalse(saved('topmost'))
            a.toggle_sound()
            self.assertFalse(saved('sound'))
            a.toggle_compact()
            self.assertTrue(saved('compact'))
            a.toggle_compact()
            a.ask_switch.invoke()
            self.assertFalse(saved('ask_pictures'))
            a.set_language('vi')
            self.assertEqual(saved('language'), 'vi')
            a.set_language('en')
            a.source_buttons[1].invoke()
            self.assertEqual(saved('source'), 'emulator')
            a.players_box.current(0)
            a.players_chosen()
            self.assertEqual(saved('players'), 300)
            a.auto_switch.invoke()
            self.assertFalse(saved('auto_update'))
            a.context_boxes['my_grade'].current(1)
            a.context_chosen('my_grade')
            self.assertEqual(saved('my_grade'), 'legend')
            a.record_loaded({'no': 7, 'world': 'world_global', 'name': 'Someone', 'season': None}, None)
            self.assertEqual(saved('account')['no'], 7)
            count = len(writes)
            a.context_chosen('my_grade')
            self.assertEqual(len(writes), count)
        with mock.patch.object(app, 'save_settings', side_effect=PermissionError('locked')), \
                mock.patch.object(app, 'LOGS', self.path('logs')):
            a.toggle_topmost()
        self.assertFalse(saved('topmost'))
        a.toggle_sound()
        self.assertTrue(saved('topmost') and saved('sound'))
        a.close()
        self.assertEqual(self.errors, [])

    def test_help_window_and_column_tips(self):
        """Nút giải thích mở cửa sổ theo màu của app, không chặn thao tác, đổi theo màu nền và ngôn ngữ; mỗi tiêu đề cột có chú
        thích riêng, cùng chữ với cửa sổ này."""
        a = self.open(start=False)
        with mock.patch.object(app.messagebox, 'showinfo', side_effect=AssertionError('blocking dialog')):
            a.help_btn.invoke()
        win = a.help_win
        self.assertIsNone(a.root.grab_current())
        texts = lambda: [label['text'] for label, _ in win.labels]
        self.assertEqual((win.title(), win['bg'], len(texts())), ('What the numbers mean', a.palette()['card'], 2 * len(app.HELP)))
        for lang in ('vi', 'en'):
            a.set_language(lang)
            win.update_idletasks()
            self.assertLess(win.winfo_reqheight(), a.skin.px(app.TOOL_SIZE[1]), lang)
        a.toggle_theme()
        self.assertEqual(win['bg'], a.palette()['card'])
        a.set_language('vi')
        self.assertEqual((win.title(), texts()[0]), ('Ý nghĩa các con số', 'Pick'))
        self.assertIn('Dưới 30 trận', ' '.join(texts()))
        a.help_btn.invoke()
        self.assertIs(a.help_win, win)
        self.play(a, 5, 'my_turn')
        self.assertEqual({name for name in a.advice.tips if a.advice.find_withtag('head_' + name)},
                         {'picked', 'win', 'ban_risk', 'first_rate'})
        self.assertEqual(a.advice.tips['win'].text, i18n.t('tip_col_win'))
        self.assertIn(a.advice.tips['win'].text, texts())
        self.play(a, 10, 'ban')
        self.assertEqual({name for name in a.advice.tips if a.advice.find_withtag('head_' + name)}, {'banned', 'win_after'})
        self.assertEqual(a.advice.tips['win_after'].text, i18n.t('tip_col_win_after'))
        self.play(a, 7, 'opp_turn')
        self.assertEqual({name for name in a.advice.tips if a.advice.find_withtag('head_' + name)},
                         {'picked', 'threat', 'ban_risk', 'replies'})
        win.destroy()
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_hero_window_gives_every_reason(self):
        a = self.open(start=False)
        self.play(a, 5, 'my_turn')
        row = next(r for r in a.view['rows'] if len(r['reasons']) == 2)
        a.show_hero(row['hero'])
        words = self.words(a.hero_win.details)
        self.assertIn('Suggested now', words)
        self.assertIn(advisor.reason_text(a.adviser, row), words)
        a.hero_win.details.update_idletasks()
        self.assertLessEqual(a.hero_win.details.bbox('all')[3], int(a.hero_win.details['height']))
        a.show_hero(self.hero(a, 'Kawerik'))
        self.assertNotIn('Suggested now', self.words(a.hero_win.details))
        a.watcher = None
        a.close()
        self.assertEqual(self.errors, [])

    def test_table_headings_keep_their_distance(self):
        """Tab Thành tích và bảng pre-ban: các tiêu đề cột (và tiêu đề bảng) cách nhau ít nhất 12 px, cả hai thứ tiếng, ở 100 % và 150 %."""
        for scaling in (96 / 72, 144 / 72):
            a = self.open(start=False, scaling=scaling)
            a.tabs.select(a.tab_record)
            for lang in ('en', 'vi'):
                a.set_language(lang)
                a.root.update()
                for table in (a.my_table, a.opp_table):
                    canvas = table.canvas
                    heads = sorted(canvas.bbox(i) for i in canvas.find_all() if canvas.type(i) == 'text' and canvas.bbox(i)[1] < a.skin.px(10))
                    self.assertEqual(len(heads), 1 + len(table.columns))
                    for left, right in zip(heads, heads[1:]):
                        self.assertGreaterEqual(right[0] - left[2], a.skin.px(12) - 2, (scaling, lang))
                    self.assertNotIn('…', ' '.join(self.words(canvas)))
                first, second = (a.advice.bbox('head_' + name) for name in ('first', 'second'))
                self.assertGreaterEqual(second[0] - first[2], a.skin.px(12) - 2, (scaling, lang))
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
                self.assertGreaterEqual(a.advice.bbox(note_items[0])[1], a.advice.areas[-1][3])
                self.assertLess(a.advice.bbox(header_items[0])[3], a.advice.areas[0][1] + 2)
                self.assertLessEqual(a.advice.bbox(note_items[0])[3], int(a.advice['height']))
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

    def test_iphone_drafts_stay_apart_and_are_not_counted(self):
        with mock.patch.object(app, 'SOURCES', ('steam', 'emulator', 'iphone')):
            a, d = self.open(start=False), Draft(10.0)
            d.stage = 'my_turn'
            d.correct('first_pick', 'me')
            try:
                for source, folder, counted in (('steam', 'drafts', True), ('emulator', 'drafts', True), ('iphone', 'drafts-iphone', False)):
                    with (self.subTest(source=source), mock.patch.object(app.usage_stats, 'record') as record,
                          mock.patch.object(app.App, 'live', property(lambda self: d))):
                        a.cfg['source'], a.shown = source, None
                        self.assertEqual(a.make_watcher().out, self.path(folder))
                        a.render()
                        self.assertEqual(record.called, counted)
            finally:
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


class BeforeTheDraft(test_screens.Case):
    """Màn VS, chọn pre-ban và bàn còn trống đi qua Recorder (ảnh tổng hợp)."""

    def recorder(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.logs = []
        return watch.Recorder(folder.name, self.logs.append, looks=os.path.join(folder.name, 'looks.json'))

    def feed(self, rec, img, start, seconds):
        for n in range(round(seconds * 4)):
            fast = rec.feed(start + n / 4, img)
        return fast

    def test_each_picture_is_prepared_once(self):
        """Một lần đọc: canon và label chạy một lần, cả lúc nghỉ lẫn ở màn trước trận; ảnh không phải màn draft thì không đọc nhanh."""
        rec = self.recorder()
        lobby = np.full((540, 960, 3), 30, np.uint8)
        for img, fast in ((lobby, False), (self.vs_screen(), True), (self.preban_screen(), True), (self.empty_board(), True),
                          (self.fixtures['09_pick.jpg'], True)):
            with mock.patch.object(rec.vision, 'canon', wraps=rec.vision.canon) as canon, \
                    mock.patch.object(rec.vision, 'label', wraps=rec.vision.label) as label:
                self.assertEqual(rec.feed(1.0, img), fast)
            self.assertEqual((canon.call_count, label.call_count), (1, 1))
        for n in range(1, 13):
            with mock.patch.object(rec.vision, 'canon', wraps=rec.vision.canon) as canon, \
                    mock.patch.object(rec.reader, 'header_rank', wraps=rec.reader.header_rank) as rank:
                rec.feed(1 + n / 4, self.fixtures['09_pick.jpg'])
            self.assertEqual((canon.call_count, rank.call_count), (1, 1))
        self.assertIsNotNone(rec.tracker.draft)
        self.assertTrue(rec.doubts.rank_settled)

    def test_screens_before_a_draft_never_create_one(self):
        rec = self.recorder()
        self.assertTrue(self.feed(rec, self.vs_screen(), 0, 5))
        self.assertEqual((rec.lobby.first_pick, rec.lobby.rank), ('me', 'silver'))
        lobby = rec.lobby
        self.feed(rec, self.preban_screen(), 5, 15)
        self.feed(rec, self.empty_board(), 20, 5)
        self.assertIs(rec.lobby, lobby)
        self.assertIsNone(rec.tracker.draft)
        self.assertEqual((self.logs, [name for name in os.listdir(rec.out)]), ([], []))

    def test_label_follows_into_the_draft_and_is_forgotten_without_one(self):
        rec = self.recorder()
        self.feed(rec, self.vs_screen(), 0, 0.25)
        self.assertEqual((rec.lobby.first_pick, rec.lobby.rank), (None, None))
        self.feed(rec, self.vs_screen(rank='master'), 0.25, 1)
        self.feed(rec, self.fixtures['04_pick.jpg'], 10, 2)
        d = rec.tracker.draft
        self.assertEqual((d.label_first, d.rank, rec.lobby), ('me', 'master', None))

        rec = self.recorder()
        self.feed(rec, self.vs_screen(rank='silver'), 0, 2)
        self.assertEqual(rec.lobby.rank, 'silver')
        self.feed(rec, self.fixtures['04_pick.jpg'], 10, 2)
        self.assertEqual(rec.tracker.draft.rank, 'master', 'hai lần đọc giống nhau trên bàn draft thay hạng đã đọc ở màn VS')

        rec = self.recorder()
        self.feed(rec, self.vs_screen(), 0, 2)
        idle = np.full((540, 960, 3), 30, np.uint8)
        self.feed(rec, idle, 2, screens.LOBBY_KEPT - 1)
        self.assertIsNotNone(rec.lobby)
        self.assertFalse(self.feed(rec, idle, 2 + screens.LOBBY_KEPT, 1))
        self.assertIsNone(rec.lobby)
        self.feed(rec, self.fixtures['04_pick.jpg'], 60, 2)
        self.assertIsNone(rec.tracker.draft.label_first)

        rec = self.recorder()
        self.feed(rec, self.vs_screen(), 0, 2)
        self.feed(rec, self.preban_screen(pill=False), 2, 2)
        self.assertEqual(rec.lobby.first_pick, 'me')
        self.feed(rec, self.vs_screen(pills=(), rank=None), 5, 2)
        self.assertEqual((rec.lobby.first_pick, rec.lobby.rank), (None, None))

    def test_a_second_vs_screen_is_another_match(self):
        for away, same in ((0.25, True), (15, False)):
            rec = self.recorder()
            self.feed(rec, self.vs_screen(), 0, 3)
            lobby = rec.lobby
            self.feed(rec, np.full((540, 960, 3), 30, np.uint8), 3, away)
            self.feed(rec, self.vs_screen(pills=(), rank=None), 3 + away, 2)
            self.assertEqual(rec.lobby is lobby, same)
            self.assertEqual((rec.lobby.first_pick, rec.lobby.rank), ('me', 'silver') if same else (None, None))

    def test_turns_win_over_the_label_and_a_hand_choice_over_both(self):
        """Nhãn First Pick chỉ là tạm: các lượt đọc được thắng nó, điều người dùng chọn thắng cả hai; không có nhãn thì kết quả như cũ."""
        reads = fixture('reads.json.gz')

        def played(label, by_hand=None):
            tracker, seen, sides = Tracker(), [], []
            for now, reading in reads:
                for kind, d in tracker.update(now, reading):
                    if kind == 'start':
                        d.label_first = label
                        if by_hand:
                            d.correct('first_pick', by_hand)
                        seen.append(d)
                        sides.append(d.first_pick)
            return [d.to_dict() for d in seen], sides, seen
        plain, _, _ = played(None)
        for label in SIDES:
            got, sides, drafts = played(label)
            self.assertEqual(got, plain)
            self.assertEqual(sides, [label] * 2)
            self.assertTrue(all('first_pick' not in d.fixed for d in drafts))
        self.assertEqual({row['first_pick'] for row in played('me', 'opp')[0]}, {'opp'})

    def test_rank_is_read_during_the_draft_too(self):
        rec = self.recorder()
        self.feed(rec, self.fixtures['04_pick.jpg'], 0, 2)
        d = rec.tracker.draft
        want = self.read(self.fixtures['04_pick.jpg'])['rank']
        self.assertEqual(d.rank, want)
        d.rank, rec.before._rank = None, screens.Steady()
        seen = lambda rank: mock.patch.object(rec.reader, 'read', return_value={**screens.NOTHING, 'rank': rank})
        for rank, after in (('master', None), (None, None), ('master', None), ('master', 'master'), (None, 'master'), (None, 'master')):
            with seen(rank):
                rec.feed(rec.read_at + 0.25, self.fixtures['04_pick.jpg'])
            self.assertEqual(d.rank, after)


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

    def test_final_picture_and_marks_reach_the_window(self):
        """Recorder.finish báo cho giao diện: thư mục, số ảnh có thể hỏi gửi, lần đọc cuối của trận."""
        got = []
        with tempfile.TemporaryDirectory() as tmp:
            rec = watch.Recorder(tmp, lambda text: None, looks=os.path.join(tmp, 'looks.json'), version='1.2.3', kept=lambda *data: got.append(data))
            match = test_doubts.Match(tmp)
            test_doubts.whole_draft(match, {('pick', 'opp', 1): test_doubts.card()})
            rec.doubts, d = match.collector, match.draft
            rec.finish(d)
            self.assertEqual(got, [(d.folder, 1, d.last)])
            with open(os.path.join(d.folder, 'draft.json'), encoding='utf-8') as f:
                self.assertEqual(json.load(f)['picks']['opp'][1], None)


if __name__ == '__main__':
    unittest.main()
