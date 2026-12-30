import _common  # noqa: F401
import random
import unittest

import numpy as np

from arena import Action, ArenaRun, Observation, Options
from runner import run_arena


POINT = (500, 400)


class ArenaRunTest(unittest.TestCase):
    def setUp(self):
        self.run = ArenaRun(Options(1, 120), 0)
        self.now = 0

    def frame(self, screen, *buttons, seconds=0.5, **numbers):
        self.now += seconds
        return self.run.advance(Observation(screen, dict.fromkeys(buttons, POINT), **numbers), self.now)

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
        self.assertEqual(self.frame('battle_auto_off', 'auto'), Action('auto', POINT))
        self.assertTrue(self.run.activity)
        self.assertIsNone(self.frame('battle_auto_off', 'auto'))
        self.assertEqual(self.frame('victory', 'confirm_result'), Action('confirm_result', POINT))
        self.assertIsNone(self.frame('victory', 'confirm_result'))
        self.assertIsNone(self.frame('npc_list', 'select_npc'))
        self.assertEqual((self.run.battles, self.run.wins, self.run.stop_reason), (1, 1, 'BATTLE_LIMIT'))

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
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', price=30, skystone=100))
        self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def test_purchase_is_counted_only_when_balance_and_flags_prove_it(self):
        self.run = ArenaRun(Options(2, 120, buy_flag_skystone=True, max_flag_skystone=1), 0)
        self.team()
        self.frame('npc_team_ready', 'start')
        self.assertEqual(self.frame('purchase_flags', 'buy_flags', price=30, skystone=100),
                         Action('buy_flags', POINT))
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', price=30, skystone=100, seconds=3))
        self.assertIsNone(self.frame('npc_team_ready', 'start', flags=0, skystone=100))
        self.assertEqual(self.run.purchases, 0)
        self.assertEqual(self.frame('npc_team_ready', 'start', flags=5, skystone=70), Action('start', POINT))
        self.assertEqual(self.run.purchases, 1)
        self.assertIsNone(self.frame('purchase_flags', 'buy_flags', price=30, skystone=70))
        self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def test_blank_purchase_limit_still_checks_opt_in_and_balance(self):
        for enabled, cap, balance in ((False, None, 100), (True, 0, 100), (True, None, 29), (True, None, 100)):
            self.run = ArenaRun(Options(2, 120, buy_flag_skystone=enabled, max_flag_skystone=cap), self.now)
            self.team()
            self.frame('npc_team_ready', 'start')
            action = self.frame('purchase_flags', 'buy_flags', price=30, skystone=balance)
            if enabled and cap is None and balance >= 30:
                self.assertEqual(action, Action('buy_flags', POINT))
                self.frame('npc_team_ready', 'start', flags=5, skystone=70)
                self.assertEqual(self.frame('purchase_flags', 'buy_flags', price=30, skystone=70),
                                 Action('buy_flags', POINT))
            else:
                self.assertIsNone(action)
                self.assertEqual(self.run.stop_reason, 'OUT_OF_FLAGS')

    def test_purchase_fails_closed_on_wrong_currency_or_unproven_balance(self):
        for buttons, reason in (((), 'UNVERIFIED_CURRENCY'), (('buy_flags',), 'PURCHASE_UNPROVEN')):
            with self.subTest(reason=reason):
                self.run = ArenaRun(Options(2, 120, buy_flag_skystone=True, max_flag_skystone=1), self.now)
                self.team()
                self.frame('npc_team_ready', 'start')
                self.frame('purchase_flags', *buttons, price=30, skystone=100)
                self.assertIsNone(self.frame('npc_team_ready', 'start', flags=5, skystone=69, seconds=15))
                self.assertEqual(self.run.stop_reason, reason)
                self.assertEqual(self.run.purchases, 0)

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

            def wait(self, seconds):
                self.now += seconds

            def is_set(self):
                return False

        class Source:
            def __init__(self):
                self.frames = iter((
                    ('npc_selected', 'challenge'),
                    ('npc_team_ready', 'start'),
                    ('battle_auto_off', 'auto'),
                    ('battle_auto_off', 'auto'),
                    ('victory', 'confirm_result'),
                    ('npc_list', 'select_npc'),
                ))
                self.taps = []

            def capture(self):
                return np.array(next(self.frames))

            def input_available(self):
                return True

            def click(self, *point):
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

            def click(self, *_point):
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
                    ('purchase_flags', {'buy_flags': POINT}, None, 100, 30),
                    ('npc_team_ready', {'start': POINT}, 5, 70, None),
                    ('victory', {'confirm_result': POINT}, None, None, None),
                    ('npc_list', {'select_npc': POINT}, None, None, None),
                ])

            def capture(self):
                item = next(self.frames)
                return None if item is None else np.array(item, dtype=object)

            def input_available(self):
                return True

            def click(self, *_point):
                pass

            def minimized(self):
                return True

        class Vision:
            def inspect(self, frame):
                if frame is None:
                    return Observation('unknown', {})
                screen, targets, flags, sky, price = frame
                return Observation(screen, targets, flags=flags, skystone=sky, price=price,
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
            on_buy_flags=lambda r: bought.append(r.purchases),
        )
        self.assertEqual(run.purchases, 1)
        self.assertEqual(bought, [1])
        self.assertTrue(any(line == 'no picture: minimized=True' for line in lines), lines)
        self.assertTrue(any(line.startswith('picture back after ') for line in lines), lines)
        self.assertTrue(any('buy_flags: status=ok skystone before=100 after=70 expected=70 flags=5 proof=number'
                            in line for line in lines), lines)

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
        return run.advance(Observation(screen, dict.fromkeys(buttons, POINT), **kwargs), self.now)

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
        self.assertEqual(self.step(run, 'battle_auto_off', 'auto'), Action('auto', POINT))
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
            self.step(run, 'opponents_retry', 'slot_0', 'slot_1', 'refresh_free',
                      lost_slots=frozenset({0}), selected_slot=1),
            Action('refresh_free', POINT),
        )
        self.assertEqual(run.lost_slots, {1})

    def test_free_refresh_double_verified_and_clears_lost_slots(self):
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        run.lost_slots.add(0)
        self.assertEqual(
            self.step(run, 'opponents', 'slot_0', 'refresh_free', lost_slots=frozenset({0})),
            Action('refresh_free', POINT),
        )
        self.assertEqual(self.step(run, 'popup_refresh_free', 'confirm_refresh'),
                         Action('confirm_refresh', POINT))
        self.assertEqual(self.step(run, 'opponents', 'slot_0'), Action('slot_0', POINT))
        self.assertEqual(run.refreshes, 1)
        self.assertEqual(run.lost_slots, set())

    def test_paid_refresh_stops_without_tapping(self):
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertIsNone(self.step(run, 'opponents', 'slot_0', lost_slots=frozenset({0})))
        self.assertEqual(run.stop_reason, 'NO_OPPONENT')

        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,)), self.now)
        self.assertEqual(self.step(run, 'opponents', 'slot_0', 'refresh_free', lost_slots=frozenset({0})),
                         Action('refresh_free', POINT))
        self.assertIsNone(self.step(run, 'popup_refresh_paid'))
        self.assertEqual(run.stop_reason, 'NO_OPPONENT')
        self.assertEqual(run.refreshes, 0)

    def test_battle_quick_mode_and_flag_purchase(self):
        run = ArenaRun(Options(2, 120, mode='battle', allowed_slots=(0,), quick_battle=True,
                               buy_flag_skystone=True, max_flag_skystone=1), self.now)
        self.step(run, 'opponents', 'slot_0')
        self.step(run, 'opponents_selected', 'slot_0', 'challenge', selected_slot=0)
        self.assertEqual(self.step(run, 'battle_team_ready', 'quick_toggle'), Action('quick_toggle', POINT))
        self.assertEqual(self.step(run, 'battle_team_quick', 'quick_match'), Action('quick_match', POINT))
        self.assertEqual(self.step(run, 'purchase_flags', 'buy_flags', price=30, skystone=100),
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


if __name__ == '__main__':
    unittest.main()
