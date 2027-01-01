import _common  # noqa: F401
import copy
import itertools
import random
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import win32con

from arena import Action, ArenaRun, FRIENDSHIP, LIST_SETTLE, Observation, Options, POPUP_SETTLE, RESULT_SETTLE, SETTLE, SKYSTONE
from run_waits import ANSWER_WAIT, CONNECTION_WAIT, PICTURE_WAIT, UNKNOWN_WAIT
from runner import run_arena
from sources import BlueStacksArena, SteamArena


POINT = (500, 400)


class Board:
    """Stands in for vision.BoardPicture: the same name means the same three opponents."""

    def __init__(self, name):
        self.name = name

    def differs(self, other):
        return self.name != other.name


def look(test, run, seen):
    """One picture; if it opens a screen, one more after the wait before the first tap. Tests of the popups that spend
    Skystone or Gold show both pictures themselves."""
    action = run.advance(seen, test.now)
    wait = 0 if seen.screen in ('purchase_flags', 'popup_refresh_paid') else SETTLE.get(seen.screen, 0)
    if run.list_since == test.now:
        wait = LIST_SETTLE
    if wait and run.seen_at == test.now and not run.stop_reason:
        test.assertIsNone(action)
        test.now += wait + 0.001
        action = run.advance(seen, test.now)
    return action


class ArenaRunTest(unittest.TestCase):
    def setUp(self):
        self.run = ArenaRun(Options(1, 120), 0)
        self.now = 0

    def frame(self, screen, *buttons, seconds=0.5, **numbers):
        self.now += seconds
        return look(self, self.run, Observation(screen, dict.fromkeys(buttons, POINT), **numbers))

    def settled(self, *args, **numbers):
        self.assertIsNone(self.frame(*args, **numbers))
        self.assertIsNone(self.run.stop_reason)
        return self.frame(*args, seconds=0.7, **numbers)

    def test_first_tap_waits_until_a_result_or_popup_takes_taps(self):
        for screen, target, wait in (('victory', 'confirm_result', 1.5), ('defeat', 'confirm_result', 1.5),
                                     ('friendship_up', 'close_friendship', 0.6), ('rank_up', 'confirm_rank_up', 0.6),
                                     ('promotion_reward', 'close_promotion', 0.6)):
            with self.subTest(screen=screen):
                run = ArenaRun(Options(1, 120), 0)
                if screen in (*run.RESULTS, 'friendship_up'):
                    run.pending, run.sent_at, run.attempts = 'auto', 0, 1
                seen = Observation(screen, {target: POINT})
                self.assertIsNone(run.advance(seen, 1))
                self.assertIsNone(run.advance(seen, 1 + wait - 0.01))
                self.assertEqual(run.advance(seen, 1 + wait + 0.01), Action(target, POINT))

    def test_first_tap_on_a_list_waits_only_after_a_battle(self):
        for mode, screen, target in (('npc', 'npc_list', 'select_npc'), ('battle', 'opponents', 'slot_0')):
            with self.subTest(mode=mode):
                seen = Observation(screen, {target: POINT}, board=Board('A'))
                self.assertEqual(ArenaRun(Options(2, 120, mode=mode), 0, choose=min).advance(seen, 0), Action(target, POINT))
                run = ArenaRun(Options(2, 120, mode=mode), 0, choose=min)
                run.pending, run.sent_at, run.attempts = 'auto', 0, 1
                result = Observation('victory', {'confirm_result': POINT})
                run.advance(result, 1)
                self.assertEqual(run.advance(result, 3), Action('confirm_result', POINT))
                for now, name in ((5, screen), (5.3, 'covered'), (5.6, screen), (4.99 + LIST_SETTLE, screen)):
                    self.assertIsNone(run.advance(Observation(name, {target: POINT}, board=Board('B')), now))
                self.assertEqual(run.advance(Observation(screen, {target: POINT}, board=Board('B')), 5.01 + LIST_SETTLE),
                                 Action(target, POINT))

    def team(self):
        self.assertEqual(self.frame('npc_list', 'select_npc'), Action('select_npc', POINT))
        self.assertEqual(self.frame('npc_selected', 'select_npc', 'challenge', selected_slot=2),
                         Action('challenge', POINT))

    def test_npc_reselects_slot_3_when_other_slot_selected(self):
        self.assertEqual(
            self.frame('npc_selected', 'select_npc', 'challenge', selected_slot=0),
            Action('select_npc', POINT),
        )
        self.assertEqual(
            self.frame('npc_selected', 'select_npc', 'challenge', selected_slot=2),
            Action('challenge', POINT),
        )

    def test_npc_ignores_loss_limit_with_no_time_or_battle_cap(self):
        self.run = ArenaRun(Options(None, None, max_losses=1), 0)
        self.team()
        self.frame('npc_team_ready', 'start')
        self.frame('battle_auto_off', 'auto')
        self.frame('defeat', 'confirm_result')
        self.assertEqual(self.run.losses, 1)
        self.assertEqual(self.frame('npc_list', 'select_npc'), Action('select_npc', POINT))

    def test_normal_battle_auto_is_one_shot_and_win_counts_once(self):
        self.team()
        self.assertEqual(self.frame('npc_team_ready', 'start'), Action('start', POINT))
        self.assertIsNone(self.frame('npc_team_ready', 'start'))
        looks = [self.frame('battle_auto_off', 'auto', seconds=0.3) for _ in range(6)]
        self.assertEqual(looks, [None] * 4 + [Action('auto', POINT), None])
        self.assertTrue(self.run.activity)
        self.assertEqual(self.frame('victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertIsNone(self.frame('victory', 'confirm_result'))
        self.assertIsNone(self.frame('npc_list', 'select_npc'))
        self.assertEqual((self.run.battles, self.run.wins, self.run.stop_reason), (1, 1, 'BATTLE_LIMIT'))

    def into_battle(self):
        self.run = ArenaRun(Options(1, None), 0)
        self.team()
        self.frame('npc_team_ready', 'start')

    def test_auto_that_stays_off_gets_three_taps_and_then_ends_the_run(self):
        self.into_battle()
        at = []
        while not self.run.stop_reason:
            if self.frame('battle_auto_off', 'auto', seconds=0.3):
                at.append(self.now)
        self.assertEqual((len(at), self.run.stop_reason), (3, 'NO_ANSWER'))
        for earlier, later in zip(at, at[1:] + [self.now]):
            self.assertAlmostEqual(later - earlier, 2.7, delta=0.25)

    def test_turning_auto_button_is_never_tapped(self):
        self.into_battle()
        for looks in (1, 2, 3, 4) * 200:  # while AUTO is on, single pictures look off
            for screen in ['battle_auto_off'] * looks + ['unknown']:
                self.assertIsNone(self.frame(screen, 'auto', seconds=0.2))
        self.assertIsNone(self.run.stop_reason)
        self.assertEqual(self.frame('victory', 'confirm_result'), Action('confirm_result', POINT))

    def test_many_quick_looks_do_not_shorten_the_wait_for_auto(self):
        self.into_battle()
        looks = [self.frame('battle_auto_off', 'auto', seconds=0.05) for _ in range(12)]
        self.assertEqual(looks, [None] * 12)

    def test_quick_mode_waits_for_visual_confirmation(self):
        self.run = ArenaRun(Options(1, 120, quick_battle=True), 0)
        self.team()
        self.assertEqual(self.frame('npc_team_ready', 'quick_toggle'), Action('quick_toggle', POINT))
        self.assertIsNone(self.frame('npc_team_ready', 'quick_toggle'))
        self.assertEqual(self.frame('npc_team_quick', 'quick_match'), Action('quick_match', POINT))
        self.assertFalse(self.run.activity)
        self.assertEqual(self.frame('quick_victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertTrue(self.run.activity)

    def test_purchase_default_off(self):
        self.team()
        self.frame('npc_team_ready', 'start')
        self.assertIsNone(self.settled('purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=100))
        self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def test_purchase_is_counted_only_when_balance_and_flags_prove_it(self):
        self.run = ArenaRun(Options(2, 120, buy_flag_skystone=True, max_flag_skystone=1), 0)
        self.team()
        self.frame('npc_team_ready', 'start')
        self.assertEqual(self.settled('purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=100),
                         Action('buy_flags', POINT))
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=100, seconds=3))
        self.assertIsNone(self.frame('npc_team_ready', 'start', flags=0, skystone=100))
        self.assertEqual(self.run.purchases, 0)
        self.assertEqual(self.frame('npc_team_ready', 'start', flags=5, skystone=70), Action('start', POINT))
        self.assertEqual(self.run.purchases, 1)
        self.assertIsNone(self.settled('purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=70))
        self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def test_blank_purchase_limit_still_checks_opt_in_and_balance(self):
        for enabled, cap, balance in ((False, None, 100), (True, 0, 100), (True, None, 29), (True, None, 100)):
            self.run = ArenaRun(Options(2, 120, buy_flag_skystone=enabled, max_flag_skystone=cap), self.now)
            self.team()
            self.frame('npc_team_ready', 'start')
            popup = 'purchase_flags', 'buy_flags'
            self.assertIsNone(self.frame(*popup, price=30, currency=SKYSTONE, skystone=balance))
            action = self.frame(*popup, price=30, currency=SKYSTONE, skystone=balance, seconds=0.7)
            if enabled and cap is None and balance >= 30:
                self.assertEqual(action, Action('buy_flags', POINT))
                self.frame('npc_team_ready', 'start', flags=5, skystone=70)
                self.assertEqual(self.settled(*popup, price=30, currency=SKYSTONE, skystone=70), Action('buy_flags', POINT))
            else:
                self.assertIsNone(action)
                self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def buy_popup(self, *buttons, cap=1, **numbers):
        self.run = ArenaRun(Options(2, 120, buy_flag_skystone=True, max_flag_skystone=cap), self.now)
        self.team()
        self.frame('npc_team_ready', 'start')
        return self.frame('purchase_flags', *buttons, **numbers)

    def test_purchase_fails_closed_on_unproven_balance(self):
        for currency, price, flags, skystone in ((SKYSTONE, 30, 5, 69), (SKYSTONE, 30, 5, 100), (SKYSTONE, 30, 0, 70),
                                                 (SKYSTONE, 30, None, 70), (SKYSTONE, 30, 5, None),
                                                 (FRIENDSHIP, 100, 5, 70), (FRIENDSHIP, 100, 1, 100),
                                                 (FRIENDSHIP, 100, None, 100), (FRIENDSHIP, 100, 5, None)):
            with self.subTest(currency=currency, flags=flags, skystone=skystone):
                self.assertIsNone(self.buy_popup('buy_flags', price=price, currency=currency, skystone=100))
                self.assertEqual(self.frame('purchase_flags', 'buy_flags', price=price, currency=currency, skystone=100, seconds=0.7),
                                 Action('buy_flags', POINT))
                self.assertIsNone(self.frame('npc_team_ready', 'start', flags=flags, skystone=skystone, seconds=14))
                self.assertIsNone(self.run.stop_reason)
                self.assertIsNone(self.frame('npc_team_ready', 'start', flags=flags, skystone=skystone, seconds=1))
                self.assertEqual((self.run.stop_reason, self.run.purchases), ('PURCHASE_UNPROVEN', 0))

    def test_friendship_points_first_then_skystone_under_one_limit(self):
        # Too little Skystone does not matter while Friendship Points pay.
        self.assertIsNone(self.buy_popup('buy_flags', cap=2, price=100, currency=FRIENDSHIP, skystone=12))
        self.assertEqual(self.frame('purchase_flags', 'buy_flags', price=100, currency=FRIENDSHIP, skystone=12, seconds=0.7),
                         Action('buy_flags', POINT))
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', price=100, currency=FRIENDSHIP, skystone=12, seconds=3))
        self.assertIsNone(self.frame('npc_team_ready', 'start', flags=0, skystone=12))
        self.assertEqual(self.frame('npc_team_ready', 'start', flags=5, skystone=12), Action('start', POINT))
        self.assertEqual(self.settled('purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=100),
                         Action('buy_flags', POINT))
        self.assertEqual(self.frame('npc_team_ready', 'start', flags=5, skystone=70), Action('start', POINT))
        self.assertEqual(self.run.purchases, 2)
        self.assertIsNone(self.settled('purchase_flags', 'buy_flags', price=100, currency=FRIENDSHIP, skystone=70))
        self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def test_buy_waits_until_the_popup_is_open(self):
        numbers = dict(price=30, currency=SKYSTONE, skystone=100)
        self.assertIsNone(self.buy_popup('buy_flags', **numbers))
        # Not judged either while it opens.
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', seconds=0.3, price=30, currency=SKYSTONE, skystone=1))
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', seconds=0.29, **numbers))
        self.assertIsNone(self.run.stop_reason)
        self.assertEqual(self.frame('purchase_flags', 'buy_flags', seconds=0.02, **numbers), Action('buy_flags', POINT))

    def test_unclear_purchase_popup_is_never_tapped(self):
        for buttons, numbers in (((), dict(price=30, currency=SKYSTONE, skystone=100)),
                                 (('buy_flags',), dict(price=30, skystone=100)),
                                 (('buy_flags',), dict(currency=SKYSTONE, skystone=100)),
                                 (('buy_flags',), dict(price=100, currency=FRIENDSHIP))):
            with self.subTest(buttons=buttons, numbers=numbers):
                self.assertIsNone(self.buy_popup(*buttons, **numbers))
                self.assertIsNone(self.frame('purchase_flags', *buttons, seconds=2.9, **numbers))
                self.assertIsNone(self.run.stop_reason)
                self.assertIsNone(self.frame('purchase_flags', *buttons, seconds=0.1, **numbers))
                self.assertEqual(self.run.stop_reason, 'UNVERIFIED_CURRENCY')
        self.assertIsNone(self.buy_popup())
        self.assertEqual(self.frame('purchase_flags', 'buy_flags', price=100, currency=FRIENDSHIP, skystone=100, seconds=0.7),
                         Action('buy_flags', POINT))

    def test_stop_is_checked_before_dispatching_a_tap(self):
        self.team()
        self.assertIsNone(self.run.advance(Observation('npc_team_ready', {'start': POINT}), self.now,
                                           stopped=True))
        self.assertEqual(self.run.stop_reason, 'STOPPED')

    def test_connection_retry_uses_its_own_cadence_and_keeps_pending_action(self):
        self.team()
        self.assertEqual(self.frame('connection_lost', 'connection_retry'), Action('connection_retry', POINT))
        self.assertIsNone(self.frame('connection_lost', 'connection_retry', seconds=4))
        self.assertEqual(self.frame('connection_lost', 'connection_retry', seconds=1),
                         Action('connection_retry', POINT))
        self.assertEqual(self.run.pending, 'challenge')
        self.assertEqual(self.frame('npc_team_ready', 'start'), Action('start', POINT))


class DriverTest(unittest.TestCase):
    def test_dispatches_verified_plan_and_records_activity_once(self):
        class Clock:
            now = 0
            waits = []

            def wait(self, seconds):
                self.now += seconds
                self.waits.append(seconds)

            def is_set(self):
                return False

        class Source:
            def __init__(self):
                self.frames = iter((
                    ('npc_selected', 'challenge'),
                    ('npc_team_ready', 'start'),
                    *[('battle_auto_off', 'auto')] * 10,
                    *[('victory', 'confirm_result')] * 8,  # one spare: RESULT_SETTLE falls on the 7th, give or take float rounding
                    ('npc_list', 'select_npc'),
                ))
                self.taps = []

            def capture(self):
                return np.array(next(self.frames))

            def input_available(self):
                return True

            def click(self, *point, before_down=None):
                self.taps.append(point)

        class Vision:
            def inspect(self, frame):
                screen, action = frame
                return Observation(screen, {action: POINT}, selected_slot=2 if screen == 'npc_selected' else None)

        class Log:
            def trace(self, text):
                return text()

        clock = Clock()
        source = Source()
        activity = []
        run = run_arena(Vision(), source, Options(1, 120), clock, Log(),
                        lambda: activity.append(True), clock=lambda: clock.now)
        self.assertEqual(source.taps, [POINT] * 4)
        self.assertEqual(len(set(clock.waits[2:8])), 6)  # the looks at AUTO are not in step with its turning
        self.assertTrue(all(0.05 <= wait <= 0.4 for wait in clock.waits[2:8]), clock.waits)
        self.assertEqual(activity, [True])
        self.assertEqual(run.stop_reason, 'BATTLE_LIMIT')

    def test_runner_logs_compliant_tap_screen_and_no_answer(self):
        class Clock:
            now = 0.0

            def wait(self, seconds):
                self.now += seconds

            def is_set(self):
                return False

        class Source:
            def __init__(self):
                self.frames = iter([
                    ('npc_selected', {'challenge': POINT}),
                    *([('npc_selected', {'challenge': POINT})] * 40),
                ])

            def capture(self):
                return np.array(next(self.frames, ('npc_selected', {'challenge': POINT})), dtype=object)

            def input_available(self):
                return True

            def click(self, *_point, before_down=None):
                pass

        class Vision:
            def inspect(self, frame):
                screen, targets = frame
                return Observation(screen, targets, selected_slot=2)

        lines = []

        class Log:
            def trace(self, text):
                lines.append(text() if callable(text) else text)

        clock = Clock()
        run = run_arena(Vision(), Source(), Options(1, 120), clock, Log(), lambda: None, clock=lambda: clock.now)
        self.assertEqual(run.stop_reason, 'NO_ANSWER')
        self.assertTrue(any(line.startswith('screen npc_selected after ') for line in lines), lines)
        self.assertTrue(any('tap challenge ' in line and ' try 1/3 picture=' in line and line.endswith(': sent')
                            for line in lines), lines)
        self.assertTrue(any(line.startswith('no answer to challenge in ') and 'try 1/3' in line for line in lines),
                        lines)

    def test_a_tap_that_fails_after_it_went_out_leaves_a_log_line(self):
        class Broken(FakeArena):
            def click(self, x, y, before_down=None):
                super().click(x, y, before_down)
                if self.taps[-1][0] == 'confirm_refresh_paid':
                    raise OSError('stream closed')

        game = Broken([set(), {1}])
        options = Options(None, None, None, mode='battle', filter_heroes=('hero',), buy_refresh_gold=True, max_refresh_gold=None)
        with self.assertRaises(OSError):
            run_arena(game, game, options, game, game, lambda: None, clock=lambda: game.now, hero_filter=game)
        self.assertEqual(game.spent, 5000)
        line = [line for line in game.lines if line.startswith('tap ')][-1]
        self.assertTrue(line.startswith('tap confirm_refresh_paid ') and line.endswith(': failed, it may have been sent'), line)

    def test_runner_logs_no_picture_and_buy_flags(self):
        class Clock:
            now = 0.0

            def wait(self, seconds):
                self.now += seconds

            def is_set(self):
                return False

        class Source:
            def __init__(self):
                self.frames = iter([
                    None,
                    ('npc_selected', {'challenge': POINT}, None, None, None),
                    ('npc_team_ready', {'start': POINT}, None, None, None),
                    ('purchase_flags', {'buy_flags': POINT}, None, 100, (30, SKYSTONE)),
                    *[('purchase_flags', {'buy_flags': POINT}, None, 100, (30, SKYSTONE))] * 3,
                    ('npc_team_ready', {'start': POINT}, 5, 70, None),
                    *[('victory', {'confirm_result': POINT}, None, None, None)] * 7,
                    ('npc_list', {'select_npc': POINT}, None, None, None),
                ])

            def capture(self):
                item = next(self.frames)
                return None if item is None else np.array(item, dtype=object)

            def input_available(self):
                return True

            def click(self, *_point, before_down=None):
                pass

            def minimized(self):
                return False

        class Vision:
            def inspect(self, frame):
                if frame is None:
                    return Observation('unknown', {})
                screen, targets, flags, sky, paid = frame
                price, currency = paid or (None, None)
                return Observation(screen, targets, flags=flags, skystone=sky, price=price, currency=currency,
                                   selected_slot=2 if screen == 'npc_selected' else None)

        lines = []
        bought = []

        class Log:
            def trace(self, text):
                lines.append(text() if callable(text) else text)

        clock = Clock()
        run = run_arena(
            Vision(), Source(),
            Options(1, 120, buy_flag_skystone=True, max_flag_skystone=1),
            clock, Log(), lambda: None, clock=lambda: clock.now,
            on_buy_flags=lambda r, price, currency: bought.append((r.purchases, price, currency)),
        )
        self.assertEqual((run.purchases, run.unproven_purchase), (1, None))
        self.assertEqual(bought, [(1, 30, SKYSTONE)])
        self.assertTrue(any(line == 'no picture: minimized=False' for line in lines), lines)
        self.assertTrue(any(line.startswith('picture back after ') for line in lines), lines)
        self.assertTrue(any('buy_flags: status=ok price=30 Skystone skystone before=100 after=70 flags=5 proof=number'
                            in line for line in lines), lines)

    def test_a_counted_purchase_is_not_unproven_when_the_run_ends_on_its_proof(self):
        frames = iter((Observation('npc_selected', {'challenge': POINT}, selected_slot=2),
                       Observation('npc_team_ready', {'start': POINT}),
                       *[Observation('purchase_flags', {'buy_flags': POINT}, skystone=100, price=30, currency=SKYSTONE)] * 8,
                       Observation('npc_team_ready', {}, flags=5, skystone=70)))
        ticks = itertools.count(0, 0.06)
        game = SimpleNamespace(capture=lambda: np.array([next(frames)], dtype=object), inspect=lambda image: image[0],
                               input_available=lambda: True, click=lambda *_point, before_down=None: None,
                               trace=lambda _text: None, is_set=lambda: False, wait=lambda _seconds: None)
        run = run_arena(game, game, Options(1, 120, buy_flag_skystone=True, max_flag_skystone=1), game, game, lambda: None,
                        clock=lambda: next(ticks))
        self.assertEqual((run.stop_reason, run.purchases, run.unproven_purchase), ('UNVERIFIED_TARGET', 1, None))

    def test_unproven_flag_purchase_names_the_currency_that_was_tapped(self):
        for price, currency in ((100, FRIENDSHIP), (30, SKYSTONE)):
            with self.subTest(currency=currency):
                frames = itertools.chain((Observation('npc_selected', {'challenge': POINT}, selected_slot=2),
                                          Observation('npc_team_ready', {'start': POINT}),
                                          *[Observation('purchase_flags', {'buy_flags': POINT}, skystone=100, price=price,
                                                        currency=currency)] * 8),
                                         itertools.repeat(Observation('npc_team_ready', {'start': POINT}, flags=0, skystone=100)))
                ticks = itertools.count(0, 0.1)
                taps = []
                game = SimpleNamespace(capture=lambda: np.array([next(frames)], dtype=object), inspect=lambda image: image[0],
                                       input_available=lambda: True, click=lambda *_point, before_down=None: taps.append(1),
                                       trace=lambda _text: None, is_set=lambda: False, wait=lambda _seconds: None)
                run = run_arena(game, game, Options(1, 120, buy_flag_skystone=True, max_flag_skystone=1), game, game,
                                lambda: None, clock=lambda: next(ticks))
                self.assertEqual((run.stop_reason, run.purchases, run.unproven_purchase, len(taps)),
                                 ('PURCHASE_UNPROVEN', 0, ('buy_flags', price, currency), 3))

    def test_vision_diagnose_returns_scores(self):
        from vision import ArenaVision, BASE_H, BASE_W, ROOT

        vision = ArenaVision(ROOT / 'assets')
        self.assertEqual(vision.diagnose(None), 'no frame')
        diag = vision.diagnose(np.zeros((BASE_H, BASE_W, 3), dtype=np.uint8))
        tokens = diag.split()
        self.assertGreaterEqual(len(tokens), 5)
        self.assertTrue(all('=' in tok and '/b' in tok for tok in tokens), diag)


class BattleModeTest(unittest.TestCase):
    def setUp(self):
        self.now = 0

    def step(self, run, screen, *buttons, seconds=0.5, **kwargs):
        self.now += seconds
        if screen in ArenaRun.OPPONENTS:
            kwargs.setdefault('board', Board('A'))
        return look(self, run, Observation(screen, dict.fromkeys(buttons, POINT), **kwargs))

    def test_selects_eligible_slot_randomly_and_reselects_mismatch(self):
        seen = []

        def pick_first(slots):
            seen.append(list(slots))
            return slots[0]

        run = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(1, 2)), self.now, choose=pick_first)
        self.assertEqual(
            self.step(run, 'opponents_selected', 'slot_0', 'slot_1', 'slot_2', 'challenge', selected_slot=2),
            Action('slot_1', POINT),
        )
        self.assertEqual(seen, [[1, 2]])
        self.assertEqual(
            self.step(run, 'opponents_selected', 'slot_0', 'slot_1', 'slot_2', 'challenge', selected_slot=1),
            Action('challenge', POINT),
        )
        self.assertEqual(self.step(run, 'battle_team_ready', 'start'), Action('start', POINT))
        looks = [self.step(run, 'battle_auto_off', 'auto') for _ in range(5)]
        self.assertEqual(looks, [None] * 4 + [Action('auto', POINT)])
        self.assertEqual(self.step(run, 'victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', 'slot_1', 'slot_2'))
        self.assertEqual((run.battles, run.wins, run.stop_reason), (1, 1, 'BATTLE_LIMIT'))

        matching = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(1, 2)), self.now, choose=lambda slots: slots[-1])
        self.assertEqual(
            self.step(matching, 'opponents_selected', 'slot_0', 'slot_1', 'slot_2', 'challenge', selected_slot=2),
            Action('challenge', POINT),
        )

        rng = random.Random(0)
        picked = set()
        for _ in range(20):
            sample = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(0, 1, 2)), self.now, choose=rng.choice)
            action = self.step(sample, 'opponents', 'slot_0', 'slot_1', 'slot_2', lost_slots=frozenset({1}))
            self.assertIn(action.name, ('slot_0', 'slot_2'))
            picked.add(action.name)
        self.assertEqual(picked, {'slot_0', 'slot_2'})

    def test_rank_up_confirms_and_respects_battle_limit(self):
        run = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.step(run, 'opponents', 'slot_0')
        self.step(run, 'opponents_selected', 'slot_0', 'challenge', selected_slot=0)
        self.step(run, 'battle_team_ready', 'start')
        self.step(run, 'battle_auto_off', 'auto')
        self.assertEqual(self.step(run, 'victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertEqual(self.step(run, 'rank_up', 'confirm_rank_up'), Action('confirm_rank_up', POINT))
        self.assertIsNone(self.step(run, 'rank_up', 'confirm_rank_up', seconds=1))
        self.assertEqual(self.step(run, 'rank_up', 'confirm_rank_up', seconds=2), Action('confirm_rank_up', POINT))
        self.assertIsNone(self.step(run, 'opponents', 'slot_0'))
        self.assertEqual((run.battles, run.wins, run.stop_reason), (1, 1, 'BATTLE_LIMIT'))

        standalone = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertEqual(self.step(standalone, 'rank_up', 'confirm_rank_up'), Action('confirm_rank_up', POINT))
        self.assertEqual(self.step(standalone, 'opponents', 'slot_0'), Action('slot_0', POINT))

    def test_unexpected_quick_match_popup_stops_without_tap(self):
        run = ArenaRun(Options(2, 120, quick_battle=True), self.now)
        self.assertIsNone(self.step(run, 'purchase_quick_match', 'cancel_quick_match'))
        self.assertEqual(run.stop_reason, 'UNEXPECTED_POPUP')

    def test_quick_match_exhaustion_falls_back_and_counts_both_modes(self):
        for mode in ('npc', 'battle'):
            with self.subTest(mode=mode):
                self.now = 0
                run = ArenaRun(Options(3, 120, quick_battle=True, mode=mode, allowed_slots=(0,)), self.now)
                lobby = 'npc_list' if mode == 'npc' else 'opponents_selected'
                entry = ('select_npc',) if mode == 'npc' else ('slot_0', 'challenge')
                selected = {} if mode == 'npc' else {'selected_slot': 0}
                ready, quick = (f'{mode}_team_ready', f'{mode}_team_quick')
                for index in range(3):
                    self.step(run, lobby, *entry, **selected)
                    if mode == 'npc':
                        self.step(run, 'npc_selected', 'select_npc', 'challenge', selected_slot=2)
                    if index < 2:
                        self.assertEqual(self.step(run, quick, 'quick_match', 'quick_toggle'),
                                         Action('quick_match', POINT))
                    if index == 0:
                        self.step(run, 'quick_victory', 'confirm_result')
                        continue
                    if index == 1:
                        self.assertEqual(self.step(run, 'purchase_quick_match', 'cancel_quick_match'),
                                         Action('cancel_quick_match', POINT))
                        self.assertIsNone(self.step(run, 'purchase_quick_match', 'cancel_quick_match'))
                        if mode == 'npc':
                            self.assertEqual(self.step(run, quick, 'quick_match', 'quick_toggle'),
                                             Action('quick_toggle', POINT))
                    self.assertEqual(self.step(run, ready, 'start', 'quick_toggle'), Action('start', POINT))
                    self.step(run, 'battle_auto_off', 'auto')
                    self.step(run, 'victory', 'confirm_result')
                self.assertIsNone(self.step(run, lobby, *entry, **selected))
                self.assertEqual((run.battles, run.wins, run.stop_reason), (3, 3, 'BATTLE_LIMIT'))

    def test_quick_match_popup_without_verified_cancel_stops(self):
        run = ArenaRun(Options(2, 120, quick_battle=True), self.now)
        self.step(run, 'npc_list', 'select_npc')
        self.step(run, 'npc_selected', 'select_npc', 'challenge', selected_slot=2)
        self.step(run, 'npc_team_quick', 'quick_match')
        self.assertIsNone(self.step(run, 'purchase_quick_match'))
        self.assertEqual(run.stop_reason, 'UNVERIFIED_TARGET')

    def test_promotion_reward_closes_then_confirms_rank_up(self):
        run = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.step(run, 'opponents', 'slot_0')
        self.step(run, 'opponents_selected', 'slot_0', 'challenge', selected_slot=0)
        self.step(run, 'battle_team_ready', 'start')
        self.step(run, 'battle_auto_off', 'auto')
        self.assertEqual(self.step(run, 'victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertEqual(self.step(run, 'promotion_reward', 'close_promotion'), Action('close_promotion', POINT))
        self.assertEqual(self.step(run, 'rank_up', 'confirm_rank_up'), Action('confirm_rank_up', POINT))
        self.assertIsNone(self.step(run, 'opponents', 'slot_0'))
        self.assertEqual((run.battles, run.wins, run.stop_reason), (1, 1, 'BATTLE_LIMIT'))

        standalone = ArenaRun(Options(1, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertEqual(self.step(standalone, 'promotion_reward', 'close_promotion'), Action('close_promotion', POINT))
        self.assertEqual(self.step(standalone, 'rank_up', 'confirm_rank_up'), Action('confirm_rank_up', POINT))
        self.assertEqual(self.step(standalone, 'opponents', 'slot_0'), Action('slot_0', POINT))

    def fight(self, battles=1):
        run = ArenaRun(Options(battles, 600), self.now)
        self.step(run, 'npc_list', 'select_npc')
        self.step(run, 'npc_selected', 'challenge', selected_slot=2)
        self.step(run, 'npc_team_ready', 'start')
        self.step(run, 'battle_auto_off', 'auto')
        return run

    def test_friendship_popup_is_closed_and_the_result_confirmed_again(self):
        run = self.fight()
        close, confirm = Action('close_friendship', POINT), Action('confirm_result', POINT)
        self.assertEqual(self.step(run, 'victory', 'confirm_result'), confirm)
        self.assertIsNone(self.step(run, 'covered'))
        for _ in range(3):
            self.assertEqual(self.step(run, 'friendship_up', 'close_friendship'), close)
            self.assertIsNone(self.step(run, 'friendship_up', 'close_friendship', seconds=1))
            self.assertIsNone(self.step(run, 'covered'))
        self.assertEqual(self.step(run, 'friendship_up', 'close_friendship'), close)
        self.assertEqual(self.step(run, 'victory', 'confirm_result'), confirm)
        self.assertIsNone(self.step(run, 'npc_list', 'select_npc'))
        self.assertEqual((run.battles, run.wins, run.stop_reason), (1, 1, 'BATTLE_LIMIT'))

    def test_friendship_popup_seen_before_the_result_still_counts_the_battle(self):
        for result, wins in (('victory', 1), ('defeat', 0)):
            with self.subTest(result=result):
                run = self.fight()
                self.assertEqual(self.step(run, 'friendship_up', 'close_friendship'), Action('close_friendship', POINT))
                self.assertEqual(run.battles, 0)
                self.assertEqual(self.step(run, result, 'confirm_result'), Action('confirm_result', POINT))
                self.assertEqual((run.battles, run.wins), (1, wins))

    def test_friendship_popup_that_stays_gets_three_taps(self):
        run = self.fight()
        self.step(run, 'victory', 'confirm_result')
        taps = [self.step(run, 'friendship_up', 'close_friendship') for _ in range(20)]
        self.assertEqual([i for i, tap in enumerate(taps) if tap], [0, 5, 10])
        self.assertEqual((run.battles, run.stop_reason), (1, 'NO_ANSWER'))

    def test_blinking_friendship_popup_ends_the_run(self):
        run = self.fight()
        taps = 0
        for _ in range(300):
            for screen, button in (('victory', 'confirm_result'), ('friendship_up', 'close_friendship')):
                if not run.stop_reason:
                    tap = self.step(run, screen, button)
                    taps += tap is not None and tap.name == 'close_friendship'
        self.assertEqual((taps, run.battles), (4, 1))
        self.assertIsNotNone(run.stop_reason)

    def test_defeat_skips_lost_slot_and_victory_clears_lost_set(self):
        seen = []
        picks = iter((1, 0))

        def pick(slots):
            seen.append(list(slots))
            return next(picks)

        run = ArenaRun(Options(3, 120, max_losses=3, mode='battle', allowed_slots=(0, 1)), self.now, choose=pick)
        self.assertEqual(self.step(run, 'opponents', 'slot_0', 'slot_1', 'slot_2'), Action('slot_1', POINT))
        self.assertEqual(self.step(run, 'opponents_selected', 'slot_1', 'challenge', selected_slot=1),
                         Action('challenge', POINT))
        self.step(run, 'battle_team_ready', 'start')
        self.step(run, 'battle_auto_off', 'auto')
        self.assertEqual(self.step(run, 'defeat', 'confirm_result'), Action('confirm_result', POINT))
        self.assertEqual(self.step(run, 'opponents', 'slot_0', 'slot_1', 'slot_2'), Action('slot_0', POINT))
        self.assertEqual(run.lost_slots, {1})
        self.assertEqual(self.step(run, 'opponents_selected', 'slot_0', 'challenge', selected_slot=0),
                         Action('challenge', POINT))
        self.step(run, 'battle_team_ready', 'start')
        self.step(run, 'battle_auto_off', 'auto')
        self.step(run, 'victory', 'confirm_result')
        self.assertEqual(self.step(run, 'opponents', 'slot_0', 'slot_1', 'slot_2'), Action('slot_0', POINT))
        self.assertEqual(run.lost_slots, set())
        self.assertEqual(seen, [[0, 1], [0, 1]])

    def test_visual_red_slot_and_retry_are_never_challenged(self):
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0, 1)), self.now)
        self.assertEqual(
            self.step(run, 'opponents', 'slot_0', 'slot_1', lost_slots=frozenset({0})),
            Action('slot_1', POINT),
        )
        self.assertEqual(
            [self.step(run, 'opponents_retry', 'slot_0', 'slot_1', 'refresh_free',
                       lost_slots=frozenset({0}), selected_slot=1) for _ in range(2)],
            [None, Action('refresh_free', POINT)],
        )
        self.assertEqual(run.lost_slots, {1})

    def test_free_refresh_double_verified_and_clears_lost_slots(self):
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        run.target_slot = 0
        run._mark_lost(self.now)
        self.assertEqual(
            self.step(run, 'opponents', 'slot_0', 'refresh_free', lost_slots=frozenset({0})),
            Action('refresh_free', POINT),
        )
        self.assertEqual(self.step(run, 'popup_refresh_free', 'confirm_refresh'),
                         Action('confirm_refresh', POINT))
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', lost_slots=frozenset({0})))
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', board=Board('B')))
        self.assertEqual(run.refreshes, 0)
        self.assertEqual(self.step(run, 'opponents', 'slot_0', board=Board('B')), Action('slot_0', POINT))
        self.assertEqual(run.refreshes, 1)
        self.assertEqual(run.lost_slots, set())

    def test_paid_refresh_and_cooldown_rules(self):
        # Cooldown alone waits instead of stopping with NO_OPPONENT (§5.1).
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', 'refresh_paid',
                                    lost_slots=frozenset({0}), cooldown_minutes=5))
        self.assertIsNone(run.stop_reason)
        self.assertIsNotNone(run.waiting_cooldown_until)

        # Exhausted daily refreshes (0/30) stop cleanly with NO_OPPONENT.
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertIsNone(self.step(run, 'opponents', 'slot_0',
                                    lost_slots=frozenset({0}), refresh_exhausted=True))
        self.assertEqual(run.stop_reason, 'NO_OPPONENT')

        # Unrequested paid popup stops with UNEXPECTED_POPUP.
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertEqual(self.step(run, 'opponents', 'slot_0', 'refresh_free', lost_slots=frozenset({0})),
                         Action('refresh_free', POINT))
        self.assertIsNone(self.step(run, 'popup_refresh_paid'))
        self.assertEqual(run.stop_reason, 'UNEXPECTED_POPUP')
        self.assertEqual(run.refreshes, 0)

    def test_gold_refresh_one_shot_and_limits(self):
        # Enough Gold on the list, verified price -> Confirm once -> counted when the new board is seen twice.
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,),
                               buy_refresh_gold=True, max_refresh_gold=1), self.now)
        self.assertEqual(
            self.step(run, 'opponents', 'slot_0', 'refresh_paid',
                      lost_slots=frozenset({0}), gold=20000, cooldown_minutes=5),
            Action('refresh_paid', POINT),
        )
        popup = 'popup_refresh_paid', 'confirm_refresh_paid', 'cancel_refresh'
        self.assertIsNone(self.step(run, *popup, refresh_cost=5000, remaining_refreshes=10, gold=None))
        # Not judged either while it opens.
        self.assertIsNone(self.step(run, *popup, refresh_cost=None, remaining_refreshes=None, gold=None, seconds=0.3))
        self.assertIsNone(self.step(run, *popup, refresh_cost=5000, remaining_refreshes=10, gold=None, seconds=0.29))
        self.assertEqual(self.step(run, *popup, refresh_cost=5000, remaining_refreshes=10, gold=None, seconds=0.02),
                         Action('confirm_refresh_paid', POINT))
        # While the popup stays open, confirm_refresh_paid is never tapped again.
        self.now += 5
        self.assertIsNone(self.step(run, 'popup_refresh_paid', 'confirm_refresh_paid', 'cancel_refresh',
                                    refresh_cost=5000, remaining_refreshes=10))
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', gold=15000, board=Board('B')))
        self.assertEqual(run.gold_refreshes, 0)
        self.assertEqual(self.step(run, 'opponents', 'slot_0', gold=None, board=Board('B')), Action('slot_0', POINT))
        self.assertEqual((run.gold_refreshes, run.gold_spent, run.free_refreshes, run.refreshes), (1, 5000, 0, 1))

        # Limit reached -> wait for cooldown instead of tapping refresh_paid again.
        run.pending = None
        run.lost_slots.add(0)
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', 'refresh_paid',
                                    lost_slots=frozenset({0}), gold=15000, cooldown_minutes=4))
        self.assertIsNone(run.stop_reason)
        self.assertIsNotNone(run.waiting_cooldown_until)

        # Insufficient Gold or unknown currency -> Cancel and wait for cooldown.
        for obs_kw in ({'refresh_cost': 5000, 'remaining_refreshes': 10, 'gold': 1000},
                       {'refresh_cost': None, 'remaining_refreshes': 10, 'gold': 50000}):
            r2 = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,),
                                  buy_refresh_gold=True, max_refresh_gold=1), self.now)
            self.assertEqual(self.step(r2, 'opponents', 'slot_0', 'refresh_paid',
                                       lost_slots=frozenset({0}), gold=obs_kw['gold'], cooldown_minutes=4),
                             Action('refresh_paid', POINT))
            self.assertIsNone(self.step(r2, *popup, **obs_kw))
            self.assertEqual(self.step(r2, *popup, seconds=0.7, **obs_kw),
                             Action('cancel_refresh', POINT))
            self.assertIsNone(self.step(r2, 'opponents', 'slot_0', 'refresh_paid',
                                        lost_slots=frozenset({0}), gold=obs_kw['gold'], cooldown_minutes=4))
            self.assertIsNotNone(r2.waiting_cooldown_until)
            self.assertEqual(r2.gold_refreshes, 0)

    def test_keep_streak_cancels_and_bypasses_filter_once(self):
        empty_filter = SimpleNamespace(eligible_slots=frozenset(), has_unconfirmed=False)
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0, 1), filter_heroes=('hero',),
                               buy_refresh_gold=True, max_refresh_gold=1, keep_streak=True), self.now,
                       choose=lambda slots: slots[0])
        for expected in (None, Action('refresh_paid', POINT)):
            act = run.advance(Observation('opponents', {'slot_0': POINT, 'slot_1': POINT, 'refresh_paid': POINT},
                                          gold=50000, cooldown_minutes=5, board=Board('A')),
                              self.now, filter_result=empty_filter)
            self.assertEqual(act, expected)
        for wait, expected in ((0, None), (POPUP_SETTLE + 0.001, Action('cancel_refresh', POINT))):
            self.now += wait
            act = run.advance(Observation('popup_refresh_paid', {'confirm_refresh_paid': POINT, 'cancel_refresh': POINT},
                                          refresh_cost=5000, remaining_refreshes=1, break_streak=True),
                              self.now, filter_result=empty_filter)
            self.assertEqual(act, expected)
        act = run.advance(Observation('opponents', {'slot_0': POINT, 'slot_1': POINT, 'refresh_paid': POINT},
                                      gold=50000, cooldown_minutes=5, board=Board('A')),
                          self.now, filter_result=empty_filter)
        self.assertEqual(act, Action('slot_0', POINT))
        self.assertEqual(run.gold_refreshes, 0)

        # The exception covers Challenge on that list only: another list in the same place is judged.
        for board, expected in (('A', Action('challenge', POINT)), ('B', None)):
            with self.subTest(board=board):
                other = copy.deepcopy(run)
                act = other.advance(Observation('opponents_selected', {'slot_0': POINT, 'challenge': POINT},
                                                selected_slot=0, board=Board(board)), self.now, filter_result=empty_filter)
                self.assertEqual(act, expected)

    def test_challenge_goes_only_to_the_opponent_judged_on_its_own_picture(self):
        def judged(*slots):
            return SimpleNamespace(eligible_slots=frozenset(slots), has_unconfirmed=False)

        def look(board, *slots, selected=None, seconds=0.25):
            self.now += seconds
            screen, names = ('opponents', ()) if selected is None else ('opponents_selected', ('challenge',))
            action = run.advance(Observation(screen, dict.fromkeys(('slot_0', 'slot_1', 'slot_2', *names), POINT),
                                             selected_slot=selected, board=board and Board(board)), self.now,
                                 filter_result=judged(*slots))
            return action and action.name

        for path in ('challenge', '3 s re-tap', 'challenge re-tap'):
            with self.subTest(path=path):
                run = ArenaRun(Options(2, None, mode='battle', filter_heroes=('hero',)), self.now)
                self.assertEqual([look('A', 1), look('A', 1)], [None, 'slot_1'])
                if path == 'challenge re-tap':
                    self.assertEqual(look('A', 1, selected=1), 'challenge')
                selected = None if path == '3 s re-tap' else 1
                self.assertIsNone(look('B', 2, selected=selected, seconds=3.1))
                if selected is not None:
                    self.assertIsNone(look('B', 2, selected=selected))
                self.assertEqual(look('B', 2, selected=selected), 'slot_2')
                self.assertEqual(look('B', 2, selected=2), 'challenge')

        # The same row allowed on another list: one picture of it can be half drawn, with or without a board picture.
        run = ArenaRun(Options(2, None, mode='battle', filter_heroes=('hero',)), self.now)
        self.assertEqual([look(board, 1, selected=selected) for board, selected in
                          (('A', None), ('A', None), ('B', 1), ('B', 1), ('B', 1))], [None, 'slot_1', None, None, 'challenge'])
        run = ArenaRun(Options(2, None, mode='battle', filter_heroes=('hero',)), self.now)
        self.assertEqual([look(board, 1, selected=selected) for board, selected in
                          ((None, None), ('A', None), ('A', None), (None, 1), ('A', 1))], [None, None, 'slot_1', None, None])

        # The same target on the same list still gets its second tap.
        run = ArenaRun(Options(2, None, mode='battle', filter_heroes=('hero',)), self.now)
        self.assertEqual([look('A', 1), look('A', 1), look('A', 1), look('A', 1, seconds=3)],
                         [None, 'slot_1', None, 'slot_1'])
        self.assertEqual([look('A', 1, selected=1), look('A', 1, selected=1, seconds=3)], ['challenge'] * 2)

    def test_choosing_again_never_starts_the_three_taps_over(self):
        def taps(look, seconds=60, filtered=True):
            """look(picture number, selected row) gives board, allowed rows, selected row and more buttons."""
            run = ArenaRun(Options(None, None, None, mode='battle', filter_heroes=('hero',) if filtered else ()), 0,
                           choose=lambda slots: slots[0])
            sent, selected, now = [], None, 0
            for i in range(1, seconds * 4):
                now = i / 4
                board, allowed, shown, *more = look(i, selected)
                screen, names = ('opponents', more) if shown is None else ('opponents_selected', [*more, 'challenge'])
                action = run.advance(
                    Observation(screen, dict.fromkeys(('slot_0', 'slot_1', 'slot_2', *names), POINT), selected_slot=shown,
                                board=board and Board(board), cooldown_minutes=5), now,
                    filter_result=SimpleNamespace(eligible_slots=frozenset(allowed), has_unconfirmed=False))
                if action:
                    sent.append((now, action.name))
                    if action.name.startswith('slot_'):
                        selected = int(action.name[-1])
                if run.stop_reason:
                    break
            return run.stop_reason, now, sent

        def flicker(n, i, odd, normal):
            return odd if n and i % n == 0 else normal

        cases = [('free Refresh gone now and then', {'refresh_free': 3},
                  lambda i, _s: ('A', (), None, *flicker(13, i, (), ('refresh_free',)))),
                 ('two rows refused while selected', {'slot_0': 3, 'slot_1': 3}, lambda _i, s: ('A', {0, 1} - {s}, s)),
                 ('Challenge selects another row', {'slot_1': 3, 'challenge': 3},
                  lambda i, s, seen=[0, 0]: ('A', {1}, s if i % 13 else 2))]
        for n in (0, 3, 6, 11):
            cases += [(f'no row selected, no board every {n}', {'slot_1': 3}, lambda i, _s, n=n: (flicker(n, i, None, 'A'), {1}, None)),
                      (f'no row selected, refused every {n}', {'slot_1': 3}, lambda i, _s, n=n: ('A', flicker(n, i, (), {1}), None))]
        for n in (0, 4, 7, 11):
            cases += [(f'Challenge, no board every {n}', {'challenge': 3}, lambda i, _s, n=n: (flicker(n, i, None, 'A'), {1}, 1)),
                      (f'Challenge, refused every {n}', {'slot_1': 1, 'challenge': 3},
                       lambda i, s, n=n: ('A', flicker(n, i, {0}, {1}), s))]
        for case, limits, look in cases:
            with self.subTest(case=case):
                reason, now, sent = taps(look)
                self.assertEqual(reason, 'NO_ANSWER')
                self.assertLess(now, 20)
                for name, limit in limits.items():
                    times = [at for at, tap in sent if tap == name]
                    self.assertLessEqual(len(times), limit)
                    self.assertGreaterEqual(min([b - a for a, b in zip(times, times[1:])], default=ANSWER_WAIT), ANSWER_WAIT, sent)
                self.assertEqual({tap for _, tap in sent}, set(limits))
                self.assertIn(3, [sum(tap == name for _, tap in sent) for name in limits])

        # A list that never shows the same answer twice gets no tap and still ends, also after a slot tap.
        for since, ends in ((0, ('UNKNOWN_LIMIT', 30.25, [])), (3, ('NO_ANSWER', 9.5, [(0.5, 'slot_1')]))):
            for look in (lambda i, _s: (flicker(2 * (i >= since), i, None, 'A'), {1}, None),
                         lambda i, _s: ('A', flicker(2 * (i >= since), i, (), {1}), None)):
                self.assertEqual(taps(look), ends)

    def test_the_game_can_still_answer_after_an_odd_picture(self):
        def look(run, screen, *allowed, selected=None, seconds=0.25):
            self.now += seconds
            action = run.advance(
                Observation(screen, dict.fromkeys(('slot_1', 'slot_2', 'challenge', 'start'), POINT), selected_slot=selected,
                            board=Board('A')), self.now,
                filter_result=SimpleNamespace(eligible_slots=frozenset(allowed), has_unconfirmed=False))
            return action and action.name

        for odd in ((), (2,)):
            with self.subTest(odd=odd):
                run = ArenaRun(Options(None, None, None, mode='battle', filter_heroes=('hero',)), self.now)
                self.assertEqual([look(run, 'opponents', 1), look(run, 'opponents', 1)], [None, 'slot_1'])
                retry = copy.deepcopy(run)
                self.assertIsNone(look(retry, 'opponents', *odd))
                self.assertEqual([look(retry, 'opponents_retry', 1, selected=1) for _ in range(2)], [None, None])
                self.assertEqual(retry.lost_slots, {1})

                self.assertEqual(look(run, 'opponents_selected', 1, selected=1), 'challenge')
                self.assertIsNone(look(run, 'opponents_selected', *odd, selected=1, seconds=3))
                self.assertEqual(look(run, 'battle_team_ready'), 'start')

    def test_a_connection_loss_does_not_shorten_the_wait_before_a_row_is_tapped_again(self):
        run = ArenaRun(Options(None, None, None, mode='battle', filter_heroes=('hero',)), 0, choose=lambda slots: slots[0])

        def look(now, *allowed, selected=None, lost=False):
            screen = 'connection_lost' if lost else 'opponents' if selected is None else 'opponents_selected'
            names = ('connection_retry',) if lost else ('slot_0', 'slot_1', 'challenge')
            action = run.advance(Observation(screen, dict.fromkeys(names, POINT), selected_slot=selected, board=Board('A')), now,
                                 filter_result=SimpleNamespace(eligible_slots=frozenset(allowed), has_unconfirmed=False))
            return action and action.name

        self.assertEqual([look(at, 0) for at in (0, 0.25)], [None, 'slot_0'])
        self.assertEqual([look(at, lost=True) for at in (0.5, 1, 4.5)], ['connection_retry', None, None])
        self.assertEqual([look(at, 1, selected=0) for at in (4.75, 5, 5.25)], [None, None, 'slot_1'])
        self.assertEqual([look(at, 0, selected=1) for at in (5.5, 5.75, 6, 6.5, 7.25)], [None] * 4 + ['slot_0'])

    def test_a_win_blocks_the_gold_refresh_until_the_list_is_proven_new(self):
        nobody = SimpleNamespace(eligible_slots=frozenset(), has_unconfirmed=False)

        def look(board, *names):
            self.now += 0.3
            action = run.advance(Observation('opponents', dict.fromkeys(('slot_0', *names), POINT), gold=90000,
                                             cooldown_minutes=5, board=Board(board), lost_slots=frozenset({0})),
                                 self.now, filter_result=nobody)
            return action and action.name

        def won_run(board='A', heroes=('hero',)):
            run = ArenaRun(Options(None, None, None, mode='battle', allowed_slots=(0,), filter_heroes=heroes,
                                   buy_refresh_gold=True, max_refresh_gold=None), self.now)
            for screen, name in (('opponents', 'slot_0'), ('opponents', 'slot_0'), ('opponents_selected', 'challenge'),
                                 ('battle_team_ready', 'start'), ('battle_auto_off', 'auto'), ('victory', 'confirm_result')):
                self.now += 0.5
                action = run.advance(Observation(screen, {name: POINT}, selected_slot=0 if screen == 'opponents_selected' else None,
                                                 board=board and Board(board)), self.now,
                                     filter_result=SimpleNamespace(eligible_slots=frozenset({0}), has_unconfirmed=False))
                if name not in ('slot_0', 'auto', 'confirm_result'):
                    self.assertEqual(action.name, name)
            self.now += RESULT_SETTLE
            action = run.advance(Observation('victory', {'confirm_result': POINT}), self.now)
            self.assertEqual(action.name, 'confirm_result')
            run.list_due = False    # the wait before the first tap has its own test
            return run

        # The old list stays: no Gold is spent on it, its waiting and free path go on, and nothing stops.
        run = won_run()
        self.assertEqual({look('A', 'refresh_paid') for _ in range(40)}, {None})
        self.assertIsNone(run.stop_reason)
        self.assertIsNotNone(run.waiting_cooldown_until)
        self.assertEqual(sum('not proven new' in text for text in run.notes), 1, run.notes)
        self.assertEqual(look('A', 'refresh_free'), 'refresh_free')

        # One picture of another list can be a closing popup; the second equal one is the proof.
        for boards in (('A', 'A', 'ghost', 'B', 'B'), ('ghost', 'A', 'A', 'B', 'B')):
            run = won_run()
            self.assertEqual([look(board, 'refresh_paid') for board in boards], [None] * 4 + ['refresh_paid'], boards)
            self.assertEqual((run.gold_refreshes, run.stop_reason), (0, None))

        # After a free Refresh from the old list two lists are due: the first to show counts it, but is not the last.
        run = won_run()
        self.assertEqual([look('A', 'refresh_free') for _ in range(2)], [None, 'refresh_free'])
        action = run.advance(Observation('popup_refresh_free', {'confirm_refresh': POINT}), self.now)
        self.assertIsNone(action)
        self.now += POPUP_SETTLE + 0.001
        action = run.advance(Observation('popup_refresh_free', {'confirm_refresh': POINT}), self.now)
        self.assertEqual(action, Action('confirm_refresh', POINT))
        self.assertEqual({look('B', 'refresh_paid') for _ in range(20)}, {None})
        self.assertEqual(run.free_refreshes, 1)
        self.assertEqual({look('C', 'refresh_paid') for _ in range(30)}, {None})
        self.assertEqual({look('C', 'refresh_paid') for _ in range(2)} - {None}, {'refresh_paid'})

        # With no picture of the list that was fought, only a list that stands for 9 s is the new one.
        run = won_run(board=None, heroes=())
        since = self.now + 0.3
        self.assertEqual({look('B', 'refresh_paid') for _ in range(20)}, {None})
        while look('B', 'refresh_paid') is None:
            self.assertLess(self.now - since, 9.4)
        self.assertGreaterEqual(self.now - since, 9)

    def test_options_validation_extended(self):
        for kwargs in ({'max_refresh_gold': -1}, {'filter_mode': 'bad'},
                       {'filter_heroes': ('a', 'b', 'c', 'd', 'e')},
                       {'filter_heroes': ('a', 'a')},
                       {'filter_heroes': ('a', 'b'), 'filter_min': 3},
                       {'filter_heroes': ('a',), 'filter_min': 0}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    Options(1, 60, **kwargs)

    def test_battle_quick_mode_and_flag_purchase(self):
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,), quick_battle=True,
                               buy_flag_skystone=True, max_flag_skystone=1), self.now)
        self.step(run, 'opponents', 'slot_0')
        self.step(run, 'opponents_selected', 'slot_0', 'challenge', selected_slot=0)
        self.assertEqual(self.step(run, 'battle_team_ready', 'quick_toggle'), Action('quick_toggle', POINT))
        self.assertEqual(self.step(run, 'battle_team_quick', 'quick_match'), Action('quick_match', POINT))
        self.assertIsNone(self.step(run, 'purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=100))
        self.assertEqual(self.step(run, 'purchase_flags', 'buy_flags', price=30, currency=SKYSTONE, skystone=100, seconds=0.7),
                         Action('buy_flags', POINT))
        self.assertEqual(self.step(run, 'battle_team_quick', 'quick_match', flags=5, skystone=70),
                         Action('quick_match', POINT))
        self.assertEqual(run.purchases, 1)
        self.assertEqual(self.step(run, 'quick_victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertTrue(run.activity)

    def test_optional_battle_loss_limit(self):
        for limit in (1, None):
            run = ArenaRun(Options(None, None, limit, mode='battle'), self.now, choose=lambda slots: slots[0])
            self.step(run, 'opponents', 'slot_0')
            self.step(run, 'opponents_selected', 'slot_0', 'challenge', selected_slot=0)
            self.step(run, 'battle_team_ready', 'start')
            self.step(run, 'battle_auto_off', 'auto')
            self.step(run, 'defeat', 'confirm_result')
            action = self.step(run, 'opponents', 'slot_1')
            if limit:
                self.assertEqual(run.stop_reason, 'LOSS_LIMIT')
            else:
                self.assertEqual(action, Action('slot_1', POINT))

    def test_options_validation(self):
        for kwargs in ({'mode': 'invalid'}, {'allowed_slots': ()}, {'allowed_slots': (3,)}, {'allowed_slots': (0, 0)}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    Options(1, 60, **kwargs)


class FakeArena:
    """Game, vision, input, clock and hero filter for run_arena.

    boards: for each list in turn, the slots the filter allows. results: 'w' or 'l' per battle; one more challenge ends
    the run. After a confirmed refresh the old list stays for `lag` s, after a win for `win_lag` s, then rows without
    portraits for `blank` s. due: when each list on its way shows up. early: Gold refresh taps sent before that.
    keep_selected: the new list keeps the selected row.
    ghost: the closing popup still covers the rows on the first list picture after Confirm.
    odd: (kind, n), the n-th list picture has no board ('board'), an unsure filter ('unsure') or shows Retry on a
    selected row ('retry').
    deaf: this many Challenge taps get no answer."""

    ACTIONS = ('slot_0', 'slot_1', 'slot_2', 'challenge', 'start', 'auto', 'confirm_result', 'refresh_free',
               'confirm_refresh', 'refresh_paid', 'confirm_refresh_paid', 'cancel_refresh')
    POINTS = {name: (10 + i, 20 + i) for i, name in enumerate(ACTIONS)}
    DEFAULTS = dict(results='', free=False, free_after=False, free_popup=True, gold=50000, gold_read=lambda game: True,
                    prices=(5000,), remaining=10, effect='ok', lag=0.0, win_lag=0.0, keep_selected=False, blank=0.0,
                    ghost=False, break_streak=(), unconfirmed=(), retry=None, blank_until=None, end=60.0, odd=None, deaf=0)

    def __init__(self, boards, **setup):
        self.__dict__.update(self.DEFAULTS, **setup)
        self.boards = boards
        self.now = 0.0
        self.index = self.paid = self.spent = 0
        self.lost, self.selected, self.screen = set(), None, 'list'
        self.due = []
        self.ghost_until = 0.0
        self.pictures = 0
        self.taps, self.early, self.judged, self.lines = [], [], [], []

    def wait(self, seconds):
        self.now += seconds

    def is_set(self):
        return self.now >= self.end

    def trace(self, text):
        self.lines.append(text())

    def input_available(self):
        return True

    def next_board(self, lag):
        self.due.append(max([self.now + lag, *self.due]))

    def capture(self):
        while self.due and self.now >= self.due[0]:
            self.due.pop(0)
            self.index += 1
            self.lost, self.selected = set(), self.selected if self.keep_selected else None
            self.blank_until = self.now + self.blank
        return np.broadcast_to(np.uint8(0), (540, 960, 3))

    def drawn(self):
        return self.blank_until is None or self.now >= self.blank_until

    def price(self):
        return self.prices[min(self.paid, len(self.prices) - 1)]

    def evaluate_board(self, _image, allowed_slots, lost_slots):
        self.judged.append(self.index)
        sure = self.drawn() and self.odd != ('unsure', self.pictures)
        eligible = self.boards[self.index] & set(allowed_slots) - set(lost_slots) if sure else set()
        return SimpleNamespace(eligible_slots=frozenset(eligible), rows=(), log_lines=lambda: [],
                               has_unconfirmed=not sure or self.index in self.unconfirmed)

    def inspect(self, _image):
        def seen(screen, *names, **fields):
            return Observation(screen, {name: self.POINTS[name] for name in names}, **fields)

        if _image is None:
            return seen('unknown')
        if self.screen == 'list':
            self.pictures += 1
            names = ['slot_0', 'slot_1', 'slot_2', 'refresh_free' if self.free else 'refresh_paid']
            screen, lost = 'opponents', self.lost
            if self.selected is not None:
                screen = 'opponents_selected'
                if self.selected in lost or (self.index, self.selected) == self.retry or self.odd == ('retry', self.pictures):
                    screen, lost = 'opponents_retry', lost - {self.selected}
                else:
                    names.append('challenge')
            return seen(screen, *names, lost_slots=frozenset(lost), selected_slot=self.selected,
                        gold=self.gold if self.gold_read(self) else None, cooldown_minutes=None if self.free else 5,
                        board=None if not self.drawn() or self.odd == ('board', self.pictures) else
                        Board('ghost' if self.now < self.ghost_until else self.index))
        if self.screen == 'free popup':
            return seen('popup_refresh_free', 'confirm_refresh', 'cancel_refresh', remaining_refreshes=self.remaining,
                        break_streak=self.index in self.break_streak)
        if self.screen == 'paid popup':
            names = ('confirm_refresh_paid', 'cancel_refresh') if self.price() else ('cancel_refresh',)
            return seen('popup_refresh_paid', *names, refresh_cost=self.price(), remaining_refreshes=self.remaining,
                        break_streak=self.index in self.break_streak)
        return seen(*{'team': ('battle_team_ready', 'start'), 'auto': ('battle_auto_off', 'auto'),
                      'w': ('victory', 'confirm_result'), 'l': ('defeat', 'confirm_result')}[self.screen])

    def click(self, x, _y, before_down=None):
        if before_down:
            before_down()
        name = self.ACTIONS[x - 10]
        self.taps.append((name, self.index))
        if self.due and name in ('refresh_paid', 'confirm_refresh_paid'):
            self.early.append((name, self.index))
        if name.startswith('slot_'):
            self.selected = int(name[-1])
        elif name == 'challenge' and self.deaf:
            self.deaf -= 1
        elif name == 'challenge':
            self.fought = self.index, self.selected
            self.screen = 'team'
            if not self.results:
                self.end = self.now
        elif name in ('start', 'auto'):
            self.screen = 'auto' if name == 'start' else self.results[0]
        elif name == 'confirm_result':
            won, self.results = self.results[0] == 'w', self.results[1:]
            self.screen, self.selected = 'list', None
            if won:
                self.lost = set()
                self.next_board(self.win_lag)
            elif self.fought[0] == self.index:
                self.lost.add(self.fought[1])
        elif name == 'refresh_free':
            self.screen, self.free = ('free popup', True) if self.free_popup else ('list', False)
        elif name == 'refresh_paid':
            self.screen = 'paid popup'
        elif name == 'cancel_refresh':
            self.screen = 'list'
        elif self.effect != 'stuck':
            self.screen = 'list'
            self.ghost_until = self.now + 0.3 if self.ghost else 0.0
            if self.effect == 'ok':
                if name == 'confirm_refresh_paid':
                    self.gold -= self.price()
                    self.spent += self.price()
                    self.paid += 1
                self.free = self.free_after
                self.next_board(self.lag)

    def count(self, name):
        return sum(tap == name for tap, _ in self.taps)

    def fights(self):
        """(list, slot) of every challenge."""
        out, slot = [], None
        for name, index in self.taps:
            if name.startswith('slot_'):
                slot = int(name[-1])
            elif name == 'challenge':
                out.append((index, slot))
        return out


class SpinnerTest(unittest.TestCase):
    """The spinner of the server (`secs` s from `tap` on) taps nothing and stops every limit; it ends a run after 60 s."""

    def play(self, tap, secs, message=0.0, **setup):
        test = self

        class Game(FakeArena):
            since = None

            def click(self, x, y, before_down=None):
                if self.since is not None and self.now - self.since < message + secs:
                    test.fail(f'tap under the spinner at {self.now}')
                super().click(x, y, before_down)
                if self.since is None and self.taps[-1][0] == tap:
                    self.since = self.now

            def inspect(self, image):
                if self.since is not None and self.now - self.since < message + secs:
                    return Observation('connection_lost' if self.now - self.since < message else 'server_spinner', {})
                return super().inspect(image)

        game = Game([{1}, {2}], results='w', end=400.0, **setup)
        run = run_arena(game, game, Options(None, None, None, mode='battle', filter_heroes=('hero',)), game, game,
                        lambda: None, clock=lambda: game.now, hero_filter=game)
        return run, game

    def test_a_short_spinner_costs_neither_a_tap_nor_the_run(self):
        _, normal = self.play(None, 0.0)
        for tap in ('slot_1', 'challenge', 'start', 'auto', 'confirm_result'):
            for secs in (1.0, 20.0, CONNECTION_WAIT - 2.0):
                with self.subTest(tap=tap, secs=secs):
                    run, game = self.play(tap, secs)
                    self.assertEqual((game.taps, run.stop_reason), (normal.taps, 'STOPPED'))
                    self.assertTrue(any(line.startswith('spinner of the server gone after ') for line in game.lines))

    def test_a_spinner_for_60_seconds_is_a_lost_connection(self):
        for tap in ('challenge', 'auto'):
            with self.subTest(tap=tap):
                run, game = self.play(tap, 300.0)
                self.assertEqual(run.stop_reason, 'CONNECTION_LOST')
                self.assertAlmostEqual(game.now - game.since, CONNECTION_WAIT, delta=1.0)

    def play_late_answer(self, name, spins, answer, cover=0.0):
        """The first tap on `name` works `answer` s later; `spins(secs since that tap)`: the spinner is in sight. Then the
        screen is covered until `cover`."""
        class Game(FakeArena):
            waits = first = None

            def click(self, x, y, before_down=None):
                tapped = self.ACTIONS[x - 10]
                if tapped == name and (self.first is None or self.waits):
                    self.taps.append((tapped, self.index))
                    self.first, self.waits = self.first or self.now, (x, y)
                else:
                    super().click(x, y, before_down)

            def capture(self):
                if self.waits and self.now - self.first >= answer:
                    at, self.waits, taps = self.waits, None, len(self.taps)
                    super().click(*at)
                    del self.taps[taps:]
                return super().capture()

            def inspect(self, image):
                if self.waits and spins(self.now - self.first):
                    return Observation('server_spinner', {})
                if self.waits and 3.0 < self.now - self.first < cover:
                    return Observation('covered', {})
                return super().inspect(image)

        free = 'refresh' in name and 'paid' not in name
        boards = [set(), {2}, {2}] if 'refresh' in name else [{1}, {2}]
        game = Game(boards, results='w', end=600.0, free=free, break_streak=(0,) if name == 'cancel_refresh' else ())
        options = Options(None, None, None, mode='battle', filter_heroes=('hero',), buy_refresh_gold=not free,
                          keep_streak=name == 'cancel_refresh')
        run = run_arena(game, game, options, game, game, lambda: None, clock=lambda: game.now, hero_filter=game)
        return run, game

    def test_an_answer_soon_after_the_spinner_gets_no_second_tap(self):
        for name in FakeArena.ACTIONS[1:]:
            if name in ('slot_2', 'auto'):
                continue
            def taps(game):
                return [(tapped.rstrip('012'), index) for tapped, index in game.taps]
            _, normal = self.play_late_answer(name, lambda at: False, 0.0)
            self.assertIn(name, dict(normal.taps))
            for start in (0.8, 2.0, 2.4):
                for cover in (0.0, 11.0):
                    with self.subTest(tap=name, start=start, cover=cover):
                        run, game = self.play_late_answer(name, lambda at: start <= at < 10.0, max(10.0, cover) + 2.2, cover)
                        self.assertEqual((taps(game), run.stop_reason), (taps(normal), 'STOPPED'))
                        self.assertEqual((run.free_refreshes, run.gold_refreshes),
                                         (int(name in ('refresh_free', 'confirm_refresh')), int('paid' in name)))

    def test_a_covered_screen_before_the_spinner_costs_no_try(self):
        for name in ('slot_1', 'challenge', 'confirm_result'):
            with self.subTest(tap=name):
                run, game = self.play_late_answer(name, lambda at: 11.0 <= at < 16.0, 500.0, cover=11.0)
                self.assertEqual((game.count(name), run.stop_reason), (3, 'NO_ANSWER'))

    def test_a_blinking_spinner_ends_the_run_without_a_second_tap(self):
        for name in ('slot_1', 'challenge', 'confirm_result', 'refresh_free', 'confirm_refresh', 'refresh_paid', 'confirm_refresh_paid'):
            with self.subTest(tap=name):
                run, game = self.play_late_answer(name, lambda at: at >= 0.5 and at % 2 < 1, 1e9)
                self.assertEqual(game.count(name), 1, game.taps)
                self.assertIn(run.stop_reason, ('NO_ANSWER', 'PURCHASE_UNPROVEN'))
                self.assertLess(game.now, 2 * CONNECTION_WAIT)

    def play_away(self, minimized):
        class Game(FakeArena):
            def away(self):
                return 1.0 <= self.now < 301.0

            def minimized(self):
                return minimized and self.away()

            def capture(self):
                return None if self.away() else super().capture()

        game = Game([{1}, {2}], results='w', end=600.0)
        notices = []
        run = run_arena(game, game, Options(None, None, None, mode='battle', filter_heroes=('hero',)), game, game,
                        lambda: None, clock=lambda: game.now, hero_filter=game, on_minimized=lambda: notices.append(game.now))
        return run, game, notices

    def test_a_minimized_game_is_waited_for_without_a_limit(self):
        run, game, notices = self.play_away(True)
        self.assertEqual((run.stop_reason, len(notices)), ('STOPPED', 1))
        self.assertGreater(len(game.taps), len(self.play_away(False)[1].taps))

    def play_scenes(self, scenes, away=(0.0, 0.0)):
        """scenes: [(until, screen)], then the usual game."""
        class Game(FakeArena):
            def minimized(self):
                return away[0] <= self.now < away[1]

            def capture(self):
                return None if self.minimized() else super().capture()

            def inspect(self, image):
                shown = next((screen for until, screen in scenes if self.now < until), None)
                return Observation(shown, {'connection_retry': (0, 0)} if shown == 'connection_lost' else {}) \
                    if shown else super().inspect(image)

            def click(self, x, y, before_down=None):
                if x:
                    super().click(x, y, before_down)
                else:
                    self.retried.append(self.now)

        game = Game([{1}, {2}], results='w', end=900.0)
        game.retried = []
        run = run_arena(game, game, Options(None, None, None, mode='battle', filter_heroes=('hero',)), game, game,
                        lambda: None, clock=lambda: game.now, hero_filter=game)
        return run, game

    def test_minimized_time_is_no_spinner_time(self):
        for until in (303.0, 310.0):
            for message in (0.0, 3.0):
                with self.subTest(until=until, message=message):
                    run, _ = self.play_scenes([(message, 'connection_lost'), (until, 'server_spinner'), (until + 2, 'connection_lost')],
                                              away=(5.0, 303.0))
                    self.assertEqual(run.stop_reason, 'STOPPED')

    def test_the_spinner_counts_into_the_5_seconds_between_two_taps(self):
        _, game = self.play_scenes([(2.0, 'connection_lost'), (10.0, 'server_spinner'), (12.0, 'connection_lost')])
        self.assertEqual([round(at) for at in game.retried], [0, 10])

    def test_no_picture_for_15_seconds_stops(self):
        run, game, notices = self.play_away(False)
        self.assertEqual((run.stop_reason, notices), ('NO_PICTURE', []))
        self.assertAlmostEqual(game.now, 1.0 + PICTURE_WAIT, delta=1.0)

    def test_message_and_spinner_share_the_60_seconds(self):
        run, game = self.play('challenge', 300.0, message=30.0)
        self.assertEqual(run.stop_reason, 'CONNECTION_LOST')
        self.assertAlmostEqual(game.now - game.since, CONNECTION_WAIT, delta=1.0)

    def test_a_covered_screen_waits_60_seconds_then_the_tap_gets_its_whole_wait_again(self):
        for secs, reason in ((UNKNOWN_WAIT - 5.0, None), (UNKNOWN_WAIT + 5.0, 'COVERED_LIMIT')):
            with self.subTest(secs=secs):
                run = ArenaRun(Options(1, None), 0)
                self.assertEqual(run.advance(Observation('npc_list', {'select_npc': POINT}), 0.25), Action('select_npc', POINT))
                now = 0.25
                while now < secs and not run.stop_reason:
                    now += 0.25
                    self.assertIsNone(run.advance(Observation('covered', {}), now))
                self.assertEqual(run.stop_reason, reason)
                if not reason:
                    self.assertIsNone(run.advance(Observation('unknown', {}), now + 0.25))
                    self.assertIsNone(run.stop_reason)


class BoardChainTest(unittest.TestCase):
    def play(self, boards, *, filtered=True, options=None, **setup):
        game = FakeArena(boards, **setup)
        run = run_arena(game, game, Options(None, None, None, mode='battle', filter_heroes=('hero',) if filtered else (),
                                            **(options or {})),
                        game, game, lambda: None, clock=lambda: game.now, hero_filter=game if filtered else None)
        return run, game

    GOLD = {'buy_refresh_gold': True, 'max_refresh_gold': None}

    def test_every_board_is_filtered_before_a_slot_is_tapped(self):
        for path, boards, setup, fights in (
                ('win', [{1}, set()], {'results': 'w'}, [(0, 1)]),
                ('win to a good board', [{1}, {2}], {'results': 'w'}, [(0, 1), (1, 2)]),
                ('loss', [{1}], {'results': 'l'}, [(0, 1)]),
                ('free refresh', [set(), set()], {'free': True}, []),
                ('free refresh to a good board', [set(), {2}], {'free': True}, [(1, 2)]),
                ('gold refresh', [set(), set()], {'options': {'buy_refresh_gold': True}}, []),
                ('gold refresh to a good board', [set(), {0}], {'options': {'buy_refresh_gold': True}}, [(1, 0)]),
                ('cancelled refresh', [set()], {'gold': 1000, 'options': self.GOLD}, []),
                ('retry row', [{1}], {'retry': (0, 1)}, []),
                ('free button gone without a popup', [set()], {'free': True, 'free_popup': False}, [])):
            with self.subTest(path=path):
                run, game = self.play(boards, **setup)
                self.assertEqual(game.fights(), fights)
                self.assertEqual({index for name, index in game.taps if name.startswith('slot_')},
                                 {0} if path == 'retry row' else {index for index, _ in fights})
                self.assertEqual(set(game.judged), set(range(game.index + 1)))
                self.assertEqual(run.stop_reason, 'STOPPED')

    def test_a_late_list_after_a_win_is_judged_before_any_tap_on_it(self):
        for keep_selected in (True, False):
            for win_lag in (0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5, 2.5):
                with self.subTest(keep_selected=keep_selected, win_lag=win_lag):
                    _, game = self.play([{1}, set(), {1}], results='wl', win_lag=win_lag, keep_selected=keep_selected)
                    self.assertIn(1, game.judged)
                    self.assertEqual([tap for tap in game.taps if tap[1] == 1 and tap[0] not in ('start', 'auto', 'confirm_result')], [])

    def test_a_list_that_stays_after_a_win_is_fought_again(self):
        # Known limit: only the Gold refresh waits for the new list. The second fight costs a flag.
        for keep_selected in (True, False):
            with self.subTest(keep_selected=keep_selected):
                _, game = self.play([{1}, set(), {2}], results='wl', win_lag=2.5, keep_selected=keep_selected, options=self.GOLD)
                self.assertEqual(game.fights(), [(0, 1), (0, 1), (2, 2)])
                self.assertEqual(game.early, [])
                self.assertIn(1, game.judged)

    def test_a_row_lost_on_the_old_list_is_free_on_the_new_one(self):
        for win_lag in (2.5, 3, 4):
            for filtered in (True, False):
                with self.subTest(win_lag=win_lag, filtered=filtered):
                    _, game = self.play([{1}, {1}, {2}], results='wl', win_lag=win_lag, filtered=filtered,
                                        options={**self.GOLD, 'allowed_slots': (1,)})
                    self.assertEqual(game.fights(), [(0, 1), (0, 1), (1, 1)])
                    self.assertEqual(game.spent, 0)

    def test_a_loss_on_the_new_list_keeps_only_its_own_row(self):
        # The new list is fought on its first picture, before the proof that frees the row lost on the old one.
        for win_lag in (1.0, 1.5, 2.0, 2.1, 2.2, 2.3, 2.5):
            for blank in (0, 0.3, 0.6):
                with self.subTest(win_lag=win_lag, blank=blank):
                    _, game = self.play([{0, 1}] * 3, results='wlll', win_lag=win_lag, blank=blank, filtered=False,
                                        options={**self.GOLD, 'allowed_slots': (0, 1)})
                    paid = game.taps.index(('refresh_paid', 1))
                    self.assertEqual({fight for fight in game.fights() if fight[0] == 1}, {(1, 0), (1, 1)})
                    self.assertGreater(paid, max(i for i, tap in enumerate(game.taps) if tap == ('challenge', 1)))

        run = ArenaRun(Options(None, None, None, mode='battle', allowed_slots=(2,)), 0)
        run.lists_due, run.board_before = 1, Board('A')
        for slot, now in ((0, 0.5), (1, 1.0)):
            run.target_slot = slot
            run._mark_lost(now)
            run._note_list(Observation('opponents', {}, board=Board('B')), now + 0.25, None)
        self.assertEqual((run.lists_due, run.lost_slots), (0, {1}))

    def test_one_odd_retry_picture_after_a_real_retry_row_does_not_cost_the_next_row(self):
        for odd in range(1, 12):
            with self.subTest(odd=odd), patch.dict(ArenaRun.__init__.__kwdefaults__, choose=min):
                run, game = self.play([{0, 1}], retry=(0, 0), odd=('retry', odd), options={**self.GOLD, 'allowed_slots': (0, 1)})
                self.assertEqual((game.fights(), run.lost_slots - {0}, game.spent), ([(0, 1)], set(), 0))

    def test_waiting_for_the_free_refresh_is_reported_and_ends_with_it(self):
        waits = []
        game = FakeArena([set(), {1}], end=30)
        run_arena(game, game, Options(None, None, None, mode='battle', filter_heroes=('hero',)), game, game, lambda: None,
                  clock=lambda: game.now, hero_filter=game, on_wait=waits.append)
        self.assertEqual(waits, [True])
        waits.clear()
        game = FakeArena([{1}, {1}], results='w')
        run_arena(game, game, Options(1, None, None, mode='battle', filter_heroes=('hero',)), game, game, lambda: None,
                  clock=lambda: game.now, hero_filter=game, on_wait=waits.append)
        self.assertEqual(waits, [])

    def test_a_purchase_without_its_proof_is_reported_when_the_run_ends(self):
        for end, options, reported in ((1.6, {}, True), (60, {'max_seconds': 1.6}, True), (60, {}, False), (0.4, {}, False)):
            with self.subTest(end=end, options=options):
                game = FakeArena([set(), {1}], lag=1.0, end=end, prices=(100000,), gold=250000)
                run = run_arena(game, game, Options(None, options.get('max_seconds'), None, mode='battle', filter_heroes=('hero',),
                                                    **self.GOLD), game, game, lambda: None, clock=lambda: game.now, hero_filter=game)
                self.assertEqual(run.unproven_purchase, ('confirm_refresh_paid', 100000, 'Gold') if reported else None)
                self.assertEqual((run.gold_spent, game.spent), (0, 100000) if reported else (game.spent,) * 2)

        class StopAtConfirm(FakeArena):
            def click(self, x, y, before_down=None):
                if self.ACTIONS[x - 10] == 'confirm_refresh_paid':
                    self.end = self.now
                super().click(x, y, before_down)
        game = StopAtConfirm([set(), {1}])
        run = run_arena(game, game, Options(None, None, None, mode='battle', filter_heroes=('hero',), **self.GOLD),
                        game, game, lambda: None, clock=lambda: game.now, hero_filter=game)
        self.assertEqual((run.pending, run.unproven_purchase, game.spent), ('confirm_refresh_paid', None, 0))

    def test_a_row_lost_on_the_shown_list_stays_lost_when_that_list_is_proven_late(self):
        run = ArenaRun(Options(None, None, None, mode='battle', allowed_slots=(1,)), 0)
        run.lists_due = 1  # the list before is unknown, so this one counts as new only after 9 s
        now, taps = 0, []

        def look(screen, *names, seconds=0.25, **fields):
            nonlocal now
            now += seconds
            action = run.advance(Observation(screen, dict.fromkeys(names, POINT), **fields), now)
            taps.extend([action.name] if action else [])
        look('opponents', 'slot_1', board=Board('A'))
        look('opponents_selected', 'challenge', board=Board('A'), selected_slot=1)
        look('battle_team_ready', 'start')
        for _ in range(5):
            look('battle_auto_off', 'auto')
        look('defeat', 'confirm_result', seconds=5)
        look('defeat', 'confirm_result', seconds=RESULT_SETTLE)
        for _ in range(60):
            look('opponents', 'slot_1', board=Board('A'))
        self.assertEqual(taps, ['slot_1', 'challenge', 'start', 'auto', 'confirm_result'])
        self.assertEqual((run.lists_due, run.lost_slots), (0, {1}))

    def test_an_odd_picture_during_a_long_cooldown_neither_taps_nor_stops(self):
        for odd in ({'eligible_slots': frozenset({1})}, {'has_unconfirmed': True}):
            with self.subTest(odd=odd):
                run = ArenaRun(Options(None, None, None, mode='battle', filter_heroes=('hero',)), 0)
                for i in range(1, 800):
                    answer = {'eligible_slots': frozenset(), 'has_unconfirmed': False, **(odd if i % 130 == 0 else {})}
                    self.assertIsNone(run.advance(Observation('opponents', {'slot_1': POINT}, board=Board('A'), cooldown_minutes=5),
                                                  i / 4, filter_result=SimpleNamespace(**answer)))
                self.assertEqual((run.stop_reason, run.unverified_boards), (None, 0))

    def test_the_count_of_taps_starts_again_with_every_new_list_and_battle(self):
        _, game = self.play([{1}] * 6, results='wwwww', win_lag=0.2)
        self.assertEqual(game.fights(), [(i, 1) for i in range(6)])
        run, _ = self.play([set()] * 6 + [{1}], free=True, free_after=True)
        self.assertEqual(run.free_refreshes, 6)
        # Each Challenge needs two taps, also the one after a loss on the same list.
        _, game = self.play([{0, 1, 2}], results='ll', deaf=1, end=200)
        self.assertEqual(len(game.fights()), 4)
        self.assertEqual(len({slot for _, slot in game.fights()}), 3)

        # Taps on the old list do not count for the new one, which gets its own three.
        run = ArenaRun(Options(None, None, None, mode='battle', allowed_slots=(1,)), 0)
        run.lists_due, run.board_before = 1, Board('A')
        taps = []
        for i in range(1, 80):
            action = run.advance(Observation('opponents', {'slot_1': POINT}, board=Board('A' if i < 24 else 'B')), i / 4)
            taps += [i / 4] if action else []
        self.assertEqual((taps, run.stop_reason), ([0.25, 2.75, 5.25, 7.75, 10.25, 12.75], 'NO_ANSWER'))

        # A list with nothing to compare is proven new only after 9 s: the taps already made on it still count.
        run = ArenaRun(Options(None, None, None, mode='battle', allowed_slots=(1,)), 0)
        run.lists_due, taps = 1, []
        for i in range(1, 80):
            action = run.advance(Observation('opponents', {'slot_1': POINT}, board=Board('A')), i / 4)
            taps += [i / 4] if action else []
        self.assertEqual((taps, run.stop_reason), ([0.25, 2.75, 5.25], 'NO_ANSWER'))

    def test_one_odd_picture_never_chooses_again_or_refreshes(self):
        for rows in ({1}, {0, 1, 2}):
            for free, kind, n in itertools.product((False, True), ('unsure', 'board', 'retry'), range(1, 20)):
                with self.subTest(rows=rows, free=free, kind=kind, n=n):
                    run, game = self.play([rows, {2}], odd=(kind, n), deaf=1, free=free, options=self.GOLD)
                    self.assertEqual([name[:5] for name, _ in game.taps], ['slot_', 'chall', 'chall'])
                    self.assertEqual((run.gold_spent, run.unverified_boards), (0, 0))

    def test_random_runs_never_fight_against_the_filter(self):
        for seed in range(30):
            rng = random.Random(seed)
            boards = [{slot for slot in range(3) if rng.random() < 0.4} for _ in range(60)]
            _, game = self.play(boards, results=''.join(rng.choice('wwl') for _ in range(20)), free=True,
                                free_after=True, lag=rng.choice((0, 0.6)), blank=rng.choice((0, 0.6)), end=2000,
                                win_lag=rng.choice((0, 0.3, 0.6, 1.0)), keep_selected=rng.random() < 0.5)
            self.assertEqual([(index, slot) for index, slot in game.fights() if slot not in boards[index]], [], seed)
            self.assertGreater(len(game.fights()), 5)

    def test_keep_streak_ignores_the_filter_on_that_board_only(self):
        _, game = self.play([set(), set(), {2}], results='w', free=True, break_streak=(0,),
                            options={'keep_streak': True})
        self.assertEqual([index for index, _ in game.fights()], [0, 2])
        self.assertEqual([index for name, index in game.taps if name == 'confirm_refresh'], [1])

        # A defeat ends the streak, so the filter decides again on the same list.
        _, game = self.play([set()], results='l', free=True, break_streak=(0,), options={'keep_streak': True})
        self.assertEqual([name for name, _ in game.taps if not name.startswith('slot_')][:7],
                         ['refresh_free', 'cancel_refresh', 'challenge', 'start', 'auto', 'confirm_result', 'refresh_free'])

    def test_unverified_heroes_stops_on_later_boards(self):
        for path, boards, setup, count in (
                ('refreshed', [set()] * 5, {'free': True, 'free_after': True}, 0),
                ('won', [{0}] * 5, {'results': 'wwww'}, 2)):
            with self.subTest(path=path):
                run, game = self.play(boards, unconfirmed=range(5), **setup)
                self.assertEqual(run.stop_reason, 'UNVERIFIED_HEROES')
                self.assertEqual((game.index, len(game.fights())), (2, count))

    def test_gold_refresh_is_counted_once_at_the_price_of_its_own_popup(self):
        for filtered in (True, False):
            with self.subTest(filtered=filtered):
                boards = [set()] * 3 + [{0}] if filtered else [{0}, {0}]
                run, game = self.play(boards, filtered=filtered, prices=(5000, 7000, 12500), lag=0.6, blank=0.5,
                                      options={**self.GOLD, 'allowed_slots': (0,)}, results='' if filtered else 'l')
                count, spent = (3, 24500) if filtered else (1, 5000)
                self.assertEqual((run.gold_refreshes, run.gold_spent, run.free_refreshes), (count, spent, 0))
                self.assertEqual((game.paid, game.spent), (count, spent))
                self.assertEqual(sum('refresh_gold: status=ok' in line for line in game.lines), count)
                self.assertEqual(game.fights()[-1], (count, 0))

    def test_gold_refresh_is_counted_when_gold_is_unread_and_the_free_button_is_back(self):
        run, game = self.play([set(), {1}], free_after=True, gold_read=lambda game: game.index == 0,
                              options={'buy_refresh_gold': True})
        self.assertEqual((run.gold_refreshes, run.gold_spent, game.count('confirm_refresh_paid')), (1, 5000, 1))

    def test_unchanged_board_stops_without_count_or_second_confirm(self):
        for free, effect, reason in ((False, 'none', 'PURCHASE_UNPROVEN'), (False, 'stuck', 'PURCHASE_UNPROVEN'),
                                     (True, 'none', 'NO_ANSWER')):
            for filtered, ghost in ((True, False), (True, True), (False, False), (False, True)):
                with self.subTest(free=free, effect=effect, filtered=filtered, ghost=ghost):
                    run, game = self.play([set() if filtered else {0}], free=free, effect=effect, filtered=filtered,
                                          ghost=ghost, results='' if filtered else 'l',
                                          options={**self.GOLD, 'allowed_slots': (0,)})
                    self.assertEqual(run.stop_reason, reason)
                    self.assertEqual(game.count('confirm_refresh') + game.count('confirm_refresh_paid'), 1)
                    self.assertEqual((run.gold_refreshes, run.gold_spent, run.free_refreshes), (0, 0, 0))

    def test_no_gold_refresh_while_another_list_is_on_its_way(self):
        # A list kept for the win streak has nobody the filter allows, so after the win its old picture asks for a refresh.
        for win_lag in (0, 0.3, 0.6, 1.0, 1.6):
            with self.subTest(win_lag=win_lag):
                run, game = self.play([set()] * 6 + [{0}], results='w', break_streak=(0,), win_lag=win_lag, lag=1.2, gold=10 ** 6,
                                      options={**self.GOLD, 'keep_streak': True, 'allowed_slots': (0,)}, end=900)
                self.assertEqual(game.early, [])
                self.assertEqual((run.gold_refreshes, game.fights()), (5, [(0, 0), (6, 0)]))

    def test_one_board_never_pays_for_two_refreshes(self):
        paid = 0
        for seed in range(60):
            rng = random.Random(seed)
            boards = [{slot for slot in range(3) if rng.random() < 0.15} for _ in range(80)]
            run, game = self.play(boards, lag=rng.choice((0, 0.2, 0.6, 3, 12)), blank=rng.choice((0, 0.3, 2)),
                                  ghost=rng.random() < 0.5, gold=10 ** 7, gold_read=lambda _game, rng=rng: rng.random() < 0.7,
                                  results='w' * 9, prices=(5000, 6000, 9000, 15000), options=self.GOLD, end=400,
                                  win_lag=rng.choice((0, 0.3, 0.6, 1.0, 1.6, 2.5)), keep_selected=rng.random() < 0.5,
                                  free=rng.random() < 0.5)
            confirmed = [index for name, index in game.taps if name == 'confirm_refresh_paid']
            self.assertEqual(len(confirmed), len(set(confirmed)), seed)
            self.assertEqual(game.early, [], seed)
            proven = run.gold_refreshes
            self.assertEqual(run.gold_spent, sum(game.prices[min(i, 3)] for i in range(proven)), seed)
            self.assertEqual(len(confirmed) - proven, run.stop_reason == 'PURCHASE_UNPROVEN', seed)
            paid += proven
        self.assertGreater(paid, 60)

    def test_unread_gold_on_the_list_blocks_the_tap_and_is_logged_once(self):
        run, game = self.play([set()], gold_read=lambda game: False, options=self.GOLD)
        self.assertEqual(game.taps, [])
        self.assertGreater(len(game.judged), 4)
        self.assertEqual(sum('Gold not read' in line for line in game.lines), 1, game.lines)

        run, game = self.play([set(), {1}], gold_read=lambda game: game.now > 20, options=self.GOLD)
        self.assertEqual((run.gold_refreshes, game.count('confirm_refresh_paid')), (1, 1))

    def test_an_older_gold_number_never_authorises_a_refresh(self):
        def gold_read(game):
            game.gold = 20000 if game.now == 0 else 1000
            return game.now == 0

        _, game = self.play([{0}], filtered=False, results='l', gold_read=gold_read,
                            options={**self.GOLD, 'allowed_slots': (0,)})
        self.assertEqual(game.fights(), [(0, 0)])
        self.assertEqual((game.count('refresh_paid'), game.count('confirm_refresh_paid')), (0, 0))

    def test_paid_popup_is_cancelled_unless_everything_is_verified(self):
        for why, setup in (('price 12000 is above the 11999 Gold on the list', {'gold': 11999, 'prices': (12000,)}),
                           ('price not read', {'prices': (None,)}),
                           ('remaining refreshes not read', {'remaining': None}),
                           ('no refreshes left', {'remaining': 0}),
                           ('it would end the win streak', {'break_streak': (0,), 'results': 'l'})):
            with self.subTest(why=why):
                streak = 'break_streak' in setup
                run, game = self.play([set()], options={**self.GOLD, 'keep_streak': streak}, **setup)
                self.assertEqual([name for name, _ in game.taps][:2], ['refresh_paid', 'cancel_refresh'])
                self.assertEqual(game.count('confirm_refresh_paid'), 0)
                self.assertEqual(run.stop_reason, 'NO_OPPONENT' if setup.get('remaining') == 0 else 'STOPPED')
                self.assertEqual({line for line in game.lines if 'cancelled' in line}, {f'popup_refresh_paid: cancelled, {why}'})
        run = ArenaRun(Options(None, None, mode='battle', buy_refresh_gold=True, max_refresh_gold=1), 0)
        run.pending, run.gold_before, run.gold_refreshes = 'refresh_paid', 50000, 1
        for now in (1, 1.001 + POPUP_SETTLE):
            run.advance(Observation('popup_refresh_paid', {'confirm_refresh_paid': POINT, 'cancel_refresh': POINT},
                                    refresh_cost=5000, remaining_refreshes=9), now)
        self.assertEqual((run.pending, run.notes), ('cancel_refresh', ['popup_refresh_paid: cancelled, limit of 1 reached']))
        for options in ({**self.GOLD, 'max_refresh_gold': 0}, {'buy_refresh_gold': False}):
            self.assertEqual(self.play([set()], options=options)[1].taps, [])

    def test_rows_without_portraits_wait_and_stop_in_the_end(self):
        run, game = self.play([set(), {1}], free=True, blank_until=5)
        self.assertEqual((game.count('refresh_free'), run.free_refreshes, game.fights()), (1, 1, [(1, 1)]))

        run, game = self.play([set()], free=True, blank_until=1000)
        self.assertEqual((run.stop_reason, game.taps), ('UNKNOWN_LIMIT', []))
        self.assertLess(game.now, 32)


class Script:
    """Game, vision and log for run_arena: each picture stays until its button is tapped."""

    def __init__(self, steps):
        self.steps = [(screen, dict.fromkeys(names, (10 + i, 20 + i)), fields) for i, (screen, names, fields) in enumerate(steps)]
        self.now, self.taps, self.lines = 0.0, [], []

    def capture(self):
        return np.array([len(self.taps)])

    def inspect(self, image):
        screen, targets, fields = self.steps[image[0]]
        return Observation(screen, targets, **fields)

    def wait(self, seconds):
        self.now += seconds

    def is_set(self):
        return len(self.taps) == len(self.steps)

    def trace(self, text):
        self.lines.append(text())

    def click(self, _x, _y):
        self.taps.append((next(iter(self.steps[len(self.taps)][1])), 0))


class LateStop:
    """The tap of a real source class over a fake game. Stop is pressed just before the button of tap `stop_at` goes down."""

    def __init__(self, game, stop_at):
        self.game, self.stop_at, self.stopped = game, stop_at, False
        self.capture = game.capture

    def input_available(self):
        return True

    def is_set(self):
        return self.stopped or self.game.is_set()

    def wait(self, seconds):
        self.game.wait(seconds)

    def before_button(self):
        self.stopped = self.stopped or len(self.game.taps) == self.stop_at


class LateStopSteam(LateStop, SteamArena):
    CLICK_MOVE_DELAY = CLICK_HOLD = 0

    def _to_client(self, x, y):
        return x, y

    def _post(self, message, buttons, point):
        if message == win32con.WM_MOUSEMOVE and not buttons:
            self.before_button()
        elif message == win32con.WM_LBUTTONDOWN:
            self.game.click(point & 0xFFFF, point >> 16)


class LateStopEmulator(LateStop, BlueStacksArena):
    @property
    def touch(self):
        return SimpleNamespace(tap=lambda x, y, _hold, before_down: (before_down(), self.game.click(x, y)))

    def _to_device(self, x, y):
        return x, y

    def _start_touch(self):
        self.before_button()


class StopBeforeTheButtonTest(unittest.TestCase):
    def test_a_tap_never_goes_out_after_stop(self):
        npc = {'selected_slot': 2}
        script = [('npc_list', ['select_npc'], {}), ('npc_selected', ['challenge'], npc), ('npc_team_ready', ['quick_toggle'], {}),
                  ('npc_team_quick', ['quick_match'], {}), ('purchase_flags', ['buy_flags'], {'price': 30, 'currency': SKYSTONE, 'skystone': 100}),
                  ('npc_team_quick', ['quick_match'], {'flags': 5, 'skystone': 70}), ('purchase_quick_match', ['cancel_quick_match'], {}),
                  ('npc_team_ready', ['start'], {}), ('battle_auto_off', ['auto'], {}), ('victory', ['confirm_result'], {}),
                  ('friendship_up', ['close_friendship'], {}), ('promotion_reward', ['close_promotion'], {}), ('rank_up', ['confirm_rank_up'], {}),
                  ('connection_lost', ['connection_retry'], {})]
        battle = {'mode': 'battle', 'buy_refresh_gold': True, 'max_refresh_gold': None}
        games = ((lambda: Script(script), {'quick_battle': True, 'buy_flag_skystone': True}),
                 (lambda: FakeArena([set(), {1}], end=8), battle),
                 (lambda: FakeArena([set()], end=8, gold=1000), battle),
                 (lambda: FakeArena([set(), {1}], end=8, free=True), battle))
        names = set()
        for source_class in (LateStopSteam, LateStopEmulator):
            for make, options in games:
                def play(stop_at):
                    game = make()
                    source = source_class(game, stop_at)
                    filtered = isinstance(game, FakeArena)
                    run = run_arena(game, source, Options(None, None, None, filter_heroes=('hero',) if filtered else (), **options),
                                    source, game, lambda: None, clock=lambda: game.now, hero_filter=game if filtered else None)
                    return run, [name for name, _ in game.taps], game.lines

                _, taps, _ = play(None)
                names.update(taps)
                for i, name in enumerate(taps):
                    with self.subTest(source=source_class.__name__, tap=name):
                        run, sent, lines = play(i)
                        self.assertEqual((sent, run.stop_reason), (taps[:i], 'STOPPED'))
                        self.assertEqual([line.split()[1] for line in lines if line.endswith(': sent')], taps[:i])
                        self.assertEqual([line for line in lines if 'held back' in line], [f'tap {name} held back: Stop was pressed'])
                        self.assertEqual((run.purchases, run.gold_refreshes),
                                         (int('buy_flags' in taps[:i]), int('confirm_refresh_paid' in taps[:i])))
        self.assertEqual(names, {'select_npc', 'quick_toggle', 'quick_match', 'buy_flags', 'cancel_quick_match', 'close_promotion',
                                 'close_friendship', 'confirm_rank_up', 'connection_retry', 'slot_1', *FakeArena.ACTIONS[3:]})


if __name__ == '__main__':
    unittest.main()
