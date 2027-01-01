"""Expected waits and tap counts come from specs/WAITS.md."""
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402,F401
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import laby  # noqa: E402
import routes  # noqa: E402
import run_waits  # noqa: E402
from base_layout import load_frame  # noqa: E402
from test_loop_fake import (AL_CALIB, AUTO_BOX, Clock, FakeVision, FakeWindow, Game, LEAVE_BOX, MAP_CLOSE_BOX,  # noqa: E402
                            MINIMAP_BOX, POPUP_CONFIRM_BOX, RETRY_BOX, RETRY_POP_CONFIRM_BOX, SIZES, inside, logged,
                            run_bot)

NEVER = 99
SLACK = 1.5
AUTO_LOOK = laby.AUTO_GAPS * laby.AUTO_GAP[1]  # the longest look at the Auto button
TENT_BOX = (95, 485, 135, 525)
ONE_BUTTON = {'area_select': 'Select Team', 'team': 'Start', 'tutorial': 'Skip Tutorial', 'skip': 'Skip',
              'story_skip': 'Skip question', 'tap_close': 'Tap to close', 'clear': 'CLEAR', 'mvp': 'Result',
              'connection': 'Reconnect'}
LOST = {'screen': 'connection'}
BATTLE = {'screen': 'battle', 'battle_auto_off': False}
DARK = {'screen': None}
WINDOW = {'screen': 'popup', 'kind': 'other'}
TEAM = {'screen': 'team'}
STORY = {'screen': 'skip'}
MAZE_AFTER_RETRY = {'screen': 'explore', 'compass': {'N', 'E', 'W', 'S'}, 'morale': 30}


def button(x, y, state, exiting):
    screen = state['screen']
    if screen in ONE_BUTTON:
        return ONE_BUTTON[screen]
    if screen == 'defeat':
        return 'Leave' if inside((x, y), LEAVE_BOX) else 'Retry' if inside((x, y), RETRY_BOX) else None
    if screen == 'retry_popup':
        return 'Confirm (Free)' if inside((x, y), RETRY_POP_CONFIRM_BOX) else 'Cancel (Retry)'
    if screen == 'popup':
        return f"{state['kind']} {'Confirm' if inside((x, y), POPUP_CONFIRM_BOX) else 'Cancel'}"
    if screen == 'map':
        return 'Close' if inside((x, y), MAP_CLOSE_BOX) else 'Pin'
    if screen == 'camp_scene':
        return 'Hero' if y > 60 else 'Leave the camp'
    if screen != 'explore':
        return screen
    for box, name in ((AUTO_BOX, 'Auto'), (TENT_BOX, 'Camp')):
        if inside((x, y), box):
            return name
    if exiting and inside((x, y), MINIMAP_BOX):
        return 'Minimap'
    if any(abs(x - cx) <= 22 and abs(y - cy) <= 22 for cx, cy in laby.COMPASS.values()):
        return 'Direction'
    return 'Clear Portal' if state.get('portal') else 'Talk'


class LagGame(Game):
    """`ignored`: button -> lost taps. `late`: button -> seconds until an accepted tap shows.
    `meanwhile`: (button, nth tap, state, seconds), a state covering the screen right after that tap.
    `after_cover`: the state shown after it (default: the one before the tap)."""

    def __init__(self, clock, ignored=None, late=None, meanwhile=None, after_cover=None, **kw):
        self.ignored, self.late, self.meanwhile = dict(ignored or {}), dict(late or {}), meanwhile
        self.after_cover = after_cover
        self.presses = []
        super().__init__(clock, **kw)

    def at(self, name):
        return [t for tapped, t in self.presses if tapped == name]

    def tap(self, x, y):
        name = button(x, y, self.state, self.exiting)
        self.presses.append((name, self.clock.now))
        nth, before = len(self.at(name)), self.state
        if name == 'Reconnect':
            return
        if self.meanwhile and self.meanwhile[:2] == (name, nth):
            _, _, cover, secs = self.meanwhile
            self.show(cover, secs, self.after_cover or before)
            return
        if nth <= self.ignored.get(name, 0):
            return
        super().tap(x, y)
        if name in self.late:
            then = self.then and (self.state, self.then[0] - self.clock.now, self.then[1])
            self.show(before, self.late[name], then or self.state)

    def tap_explore(self, x, y, st):
        if inside((x, y), TENT_BOX):
            self.show({'screen': 'popup', 'kind': 'camping'})
        else:
            super().tap_explore(x, y, st)

    def tap_popup(self, x, y, st):
        if st.get('kind') == 'camping':
            confirmed = inside((x, y), POPUP_CONFIRM_BOX)
            self.show({'screen': 'camp_dialog'}, 2.0, self.junction()) if confirmed else self.show(self.junction())
        else:
            super().tap_popup(x, y, st)

    def tap_tap_close(self, x, y, st):
        self.show(self.junction())


class BlinkGame(LagGame):
    """`blink`: (button, every, gap, change). From the first tap on the button until another screen shows, `change`
    replaces parts of the screen for the last `gap` s of every `every` s."""

    def __init__(self, clock, blink, **kw):
        self.blink, self.blinking, self.first_tap = blink, None, None
        super().__init__(clock, **kw)

    def tap(self, x, y):
        if self.first_tap is None and button(x, y, self.state, self.exiting) == self.blink[0]:
            self.blinking, self.first_tap = self.state, self.clock.now
        super().tap(x, y)

    def frame(self):
        img = super().frame()
        _, every, gap, change = self.blink
        if self.blinking is not None and self.state is self.blinking \
                and (self.clock.now - self.first_tap) % every >= every - gap:
            img.state.update(change)
        return img


class DeadGame(LagGame):
    def __init__(self, clock, name, shows, **kw):
        self.name, self.shows, self.dead = name, shows, None
        super().__init__(clock, ignored={name: NEVER}, **kw)

    def tap(self, x, y):
        name, before = button(x, y, self.state, self.exiting), self.state
        super().tap(x, y)
        if name == self.name and self.dead is None:
            self.dead = before
            self.show(before, 0.5, LOST)
        elif name == 'Reconnect':
            self.show(self.dead, self.shows, LOST)


class LastTapGame(LagGame):
    def __init__(self, clock, name, cover, secs, nth=laby.TAPS, **kw):
        self.name, self.cover, self.secs, self.nth = name, cover, secs, nth
        super().__init__(clock, **kw)

    def tap(self, x, y):
        name, before = button(x, y, self.state, self.exiting), self.state
        super().tap(x, y)
        if name == self.name and len(self.at(name)) == self.nth:
            answer = (self.state, self.then[0] - self.clock.now, self.then[1]) if self.then else self.state
            self.show(before, 0.5, (self.cover, self.secs, (before, laby.ANSWER_WAIT - 1.0, answer)))


class CampGame(BlinkGame):
    def __init__(self, clock, blink, **kw):
        super().__init__(clock, blink, entry=({'screen': 'battle'}, 1.0, {'screen': 'camp_scene'}), **kw)

    def tap_camp_scene(self, x, y, st):
        self.show({'screen': 'camp_topic'} if y > 60 else self.junction())

    def tap_camp_topic(self, x, y, st):
        self.show({'screen': 'camp_scene'})


SPENDING = {'Start', 'Confirm (Free)'}
LOSS = {'losses': ['free']}
PAID = {'losses': ['paid']}
CAMP = {'camp': True, 'camp_morale': 50}
SITES = {
    'Select Team': ({}, {}, 'err_stuck n=3 what=Select Team'),
    'Start': ({}, {}, 'err_team_entry_timeout'),
    'Skip Tutorial': ({'tutorial': True}, {}, 'err_stuck n=3 what=Skip Tutorial'),
    'Skip': ({}, {}, 'err_stuck n=3 what=Skip'),
    'Skip question': ({}, {}, 'err_stuck n=3 what=Confirm'),
    'Tap to close': ({'entry': {'screen': 'tap_close'}}, {}, 'err_popup_stuck'),
    'Direction': ({}, {}, 'err_stuck n=3 what=N'),
    'Clear Portal': ({}, {}, 'err_stuck n=3 what=Clear Portal'),
    'portal Confirm': ({}, {}, 'err_stuck n=3 what=Stop Exploring'),
    'CLEAR': ({}, {}, 'err_clear_stuck'),
    'Result': ({}, {}, 'err_stuck n=3 what=Confirm'),
    'Retry': (LOSS, {}, 'err_stuck n=3 what=Retry'),
    'Confirm (Free)': (LOSS, {}, 'err_stuck n=3 what=Confirm (Free)'),
    'Minimap': (LOSS, {}, 'err_stuck n=3 what=what_minimap'),
    'waypoint Confirm': (LOSS, {}, 'err_stuck n=3 what=Confirm'),
    'Leave': (PAID, {}, 'err_stuck n=3 what=Leave'),
    'camping Confirm': ({}, CAMP, 'err_stuck n=3 what=Confirm'),
}


def play(game_args=None, settings=None, window=None, **lag):
    game = LagGame(Clock(), **lag, **(game_args or {}))
    bot, logs = run_bot(game, window=window and window(game), **(settings or {}))
    return game, bot, logs, game.clock.now


class WaitCase(unittest.TestCase):
    def assert_apart(self, times, gap=laby.ANSWER_WAIT):
        for a, b in zip(times, times[1:]):
            self.assertGreaterEqual(b - a, gap - 0.01)
            self.assertLess(b - a, gap + SLACK)

    def assert_took(self, since, ended, limit):
        self.assertGreaterEqual(ended - since, limit)
        self.assertLess(ended - since, limit + SLACK)

    def assert_same_end(self, game, bot, normal):
        self.assertEqual((bot.outcome, bot.result), (normal.outcome, normal.result))
        self.assertEqual(game.forbidden, [])


class RepeatedTapTests(WaitCase):
    def test_an_ignored_tap_is_repeated_until_it_works(self):
        for name, (game_args, settings, _) in SITES.items():
            _, normal, _, _ = play(game_args, settings)
            for lost in (1, 2):
                with self.subTest(button=name, lost=lost):
                    game, bot, _, _ = play(game_args, settings, ignored={name: lost})
                    self.assert_same_end(game, bot, normal)
                    self.assert_apart(game.at(name)[:lost + 1])

    def test_three_ignored_taps_stop_with_the_known_reason(self):
        for name, (game_args, settings, reason) in SITES.items():
            with self.subTest(button=name):
                game, bot, _, ended = play(game_args, settings, ignored={name: NEVER})
                self.assertEqual(bot.outcome, 'failed')
                self.assertTrue(bot.result.startswith(reason), bot.result)
                taps = game.at(name)
                self.assertEqual(len(taps), laby.TAPS)
                self.assert_apart(taps + [ended])
                self.assertEqual(game.presses[-1][0], name)

    def test_a_screen_that_leaves_late_after_the_last_tap_is_a_success(self):
        for name, (game_args, settings, _) in SITES.items():
            _, normal, _, _ = play(game_args, settings)
            for late in (1.5, laby.ANSWER_WAIT - 0.3):
                with self.subTest(button=name, late=late):
                    game, bot, _, _ = play(game_args, settings, ignored={name: 2}, late={name: late})
                    self.assert_same_end(game, bot, normal)

    def test_a_slow_answer_within_the_wait_gets_no_second_tap(self):
        for name, (game_args, settings, _) in SITES.items():
            usual, _, _, _ = play(game_args, settings)
            with self.subTest(button=name):
                game, _, _, _ = play(game_args, settings, late={name: laby.ANSWER_WAIT - 0.6})
                self.assertEqual(game.forbidden, [])
                self.assertEqual(len(game.at(name)), len(usual.at(name)))

    def test_the_way_out_starts_at_once_when_the_maze_shows_after_the_free_confirm(self):
        game, bot, _, _ = play(LOSS)
        self.assertEqual(bot.outcome, 'stopped', bot.result)
        confirmed = game.at('Confirm (Free)')[0]
        self.assertLess(min(at for _, at in game.presses if at > confirmed) - confirmed, 1.2)

    def test_select_team_that_leaves_through_an_unknown_picture_is_a_success(self):
        for late in (1.9, laby.ANSWER_WAIT - 0.05):
            with self.subTest(late=late):
                game = LagGame(Clock())
                game.tap_area_select = lambda x, y, st: game.show(st, late, (DARK, 1.5, TEAM))
                bot, _ = run_bot(game)
                self.assertEqual(bot.outcome, 'done', bot.result)
                self.assertEqual(len(game.at('Select Team')), 1)

    def test_talk_is_tried_three_times_then_the_route_goes_on(self):
        for lost, talked in ((1, 2), (2, 3), (NEVER, 3)):
            with self.subTest(lost=lost):
                game, bot, logs, _ = play(ignored={'Talk': lost})
                self.assertEqual(bot.outcome, 'done', bot.result)
                talks = game.at('Talk')
                self.assertEqual(len(talks), talked)
                self.assertGreaterEqual(talks[1] - talks[0], laby.NPC_WAKE_WAIT)
                self.assertLess(talks[1] - talks[0], laby.ANSWER_WAIT)
                self.assertTrue(all(b - a >= laby.ANSWER_WAIT for a, b in zip(talks[1:], talks[2:])))
                self.assertEqual(logged(logs, 'log_npc_no_new_talk'), lost == NEVER)

    def test_camp_button_is_tapped_once_per_junction_three_times_in_all(self):
        for lost, tapped in ((1, 2), (2, 3), (NEVER, 3)):
            with self.subTest(lost=lost):
                game, bot, logs, _ = play({}, CAMP, ignored={'Camp': lost})
                self.assertEqual(bot.outcome, 'done', bot.result)
                self.assertEqual(len(game.at('Camp')), tapped)
                self.assertEqual(len(game.at('camping Confirm')), int(lost != NEVER))
                self.assertEqual(len([m for m in logs if m.startswith('log_tent_unavailable')]), min(lost, laby.TAPS))

    def test_exit_pin_is_tapped_three_times_with_a_look_for_the_portal_between(self):
        for lost, tapped in ((1, 2), (2, 3), (NEVER, 3)):
            with self.subTest(lost=lost):
                game, bot, logs, _ = play(LOSS, ignored={'Pin': lost})
                self.assertEqual(len(game.at('Pin')), tapped)
                self.assertTrue(bot.result.startswith('err_no_exit' if lost == NEVER else 'done_lost_left'), bot.result)
                self.assertEqual(len([m for m in logs if m.startswith('log_pin_no_popup')]), min(lost, laby.TAPS))

    def test_talk_tries_follow_the_common_number_of_taps(self):
        self.assertEqual(routes.TALK_TRIES, laby.TAPS)


class CoveredScreenTests(WaitCase):
    def test_nothing_is_tapped_while_a_window_covers_the_screen_and_the_run_goes_on(self):
        for name, (game_args, settings, _) in SITES.items():
            _, normal, _, _ = play(game_args, settings)
            with self.subTest(button=name):
                game, bot, _, _ = play(game_args, settings, meanwhile=(name, 1, WINDOW, 14.0))
                first = game.at(name)[0]
                self.assertEqual([tapped for tapped, at in game.presses if first < at < first + 14.0], [])
                self.assertEqual(game.forbidden, [])
                if name == 'Confirm (Free)':
                    self.assertTrue(bot.retried)
                    self.assertEqual(len(game.at(name)), 1)
                else:
                    self.assert_same_end(game, bot, normal)

    def test_an_unknown_window_stops_after_60_seconds(self):
        game, bot, _, ended = play(meanwhile=('Direction', 2, WINDOW, 500.0))
        self.assertTrue(bot.result.startswith('err_unknown_popup'), bot.result)
        self.assert_took(game.at('Direction')[1], ended, laby.UNKNOWN_WAIT)
        self.assertEqual(game.presses[-1][0], 'Direction')

    def test_an_unknown_picture_after_skip_tutorial_may_stay_for_30_seconds(self):
        game, bot, _, _ = play({'tutorial': True}, meanwhile=('Skip Tutorial', 1, DARK, 28.0),
                               after_cover={'screen': 'story_skip'})
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertEqual(len(game.at('Skip Tutorial')), 1)
        game, bot, _, ended = play({'tutorial': True}, meanwhile=('Skip Tutorial', 1, DARK, 500.0))
        self.assertTrue(bot.result.startswith('err_unknown_popup'), bot.result)
        self.assert_took(game.at('Skip Tutorial')[0], ended, laby.STILL_WAIT)

    def test_an_unknown_screen_stops_after_60_seconds_still_or_moving(self):
        for state, reason, limit in ((DARK, 'err_unknown_screen', laby.UNKNOWN_WAIT),
                                     (dict(DARK, animate=True), 'err_unknown_screen', laby.UNKNOWN_WAIT)):
            for secs in (limit - 3.0, 500.0):
                with self.subTest(reason=reason, secs=secs):
                    game, bot, _, ended = play(meanwhile=('Skip', 1, state, secs))
                    if secs < limit:
                        self.assertEqual(bot.outcome, 'done', bot.result)
                    else:
                        self.assertTrue(bot.result.startswith(f'{reason} secs={limit:.0f}'), bot.result)
                        self.assert_took(game.at('Skip')[0], ended, limit)

    def test_no_junction_stops_after_60_seconds(self):
        corridor = {'screen': 'explore', 'compass': set(), 'morale': 40}
        for secs in (55.0, 500.0):
            with self.subTest(secs=secs):
                game = LagGame(Clock())
                game.entry = corridor
                game.tap_team = lambda x, y, st: game.show(corridor, secs, game.junction())
                bot, _ = run_bot(game)
                if secs < laby.UNKNOWN_WAIT:
                    self.assertEqual(bot.outcome, 'done', bot.result)
                else:
                    self.assertTrue(bot.result.startswith(f'err_static secs={laby.UNKNOWN_WAIT:.0f}'), bot.result)

    def test_a_defeat_screen_with_nothing_to_tap_stops_after_60_seconds(self):
        game = LagGame(Clock(), losses=['paid'])
        with mock.patch.object(FakeVision, 'leave_ok', lambda self, img: False):
            bot, _ = run_bot(game)
        self.assertTrue(bot.result.startswith(f'err_static secs={laby.UNKNOWN_WAIT:.0f}'), bot.result)
        self.assertFalse(game.at('Retry') + game.at('Leave'))


HIDDEN_COMPASS, HIDDEN_LABEL = {'compass': set()}, {'portal': None}
ALL_SITES = {**SITES, 'Talk': ({}, {}, 'done_exit'), 'Camp': ({}, CAMP, 'done_exit'), 'Pin': (LOSS, {}, 'err_no_exit')}
SHORT_BLINKS = ((2.0, 0.2), (4.0, 0.2))
TOO_SHORT_TO_TAP = 0.08


def blink(name, every, gap, change, lost=NEVER):
    game_args, settings, reason = ALL_SITES[name]
    game = BlinkGame(Clock(), (name, every, gap, change), ignored={name: lost}, **game_args)
    bot, logs = run_bot(game, **settings)
    return game, bot, logs, reason


class BlinkingButtonTests(WaitCase):
    LATEST = 4.0

    def assert_one_wait_or_a_little_more(self, name, times):
        for nth, (a, b) in enumerate(zip(times, times[1:])):
            wait = laby.NPC_WAKE_WAIT if name == 'Talk' and nth == 0 else laby.ANSWER_WAIT
            self.assertGreaterEqual(b - a, wait - 0.01)
            self.assertLess(b - a, wait + self.LATEST + (AUTO_LOOK if name == 'Pin' else 0))

    def blinks(self):
        for name in ALL_SITES:
            for change in (DARK, WINDOW, LOST, HIDDEN_COMPASS, HIDDEN_LABEL):
                if change is HIDDEN_COMPASS and name != 'Direction' or change is HIDDEN_LABEL and name != 'Clear Portal':
                    continue
                for every, gap in SHORT_BLINKS:
                    if name != 'Talk' or every - gap > 2 * laby.JUNCTION_STABLE_SINGLE:
                        yield name, every, TOO_SHORT_TO_TAP if change is LOST else gap, change

    def test_a_button_that_vanishes_for_a_moment_gets_its_second_tap_one_wait_after_the_first(self):
        for name, every, gap, change in self.blinks():
            _, normal, _, _ = play(*ALL_SITES[name][:2])
            with self.subTest(button=name, every=every, change=change):
                game, bot, _, _ = blink(name, every, gap, change, lost=1)
                self.assert_same_end(game, bot, normal)
                self.assert_one_wait_or_a_little_more(name, game.at(name)[:2] if name != 'Camp' else [])

    def test_a_button_that_vanishes_for_a_moment_gets_three_taps_then_the_known_reason(self):
        for name, every, gap, change in self.blinks():
            with self.subTest(button=name, every=every, change=change):
                game, bot, _, reason = blink(name, every, gap, change)
                self.assertTrue(bot.result.startswith(reason), bot.result)
                self.assertEqual(game.forbidden, [])
                taps = game.at(name)
                self.assertEqual(len(taps), laby.TAPS)
                if name in SITES:
                    self.assert_one_wait_or_a_little_more(name, taps + [game.clock.now])

    def test_a_button_that_keeps_vanishing_for_longer_stops_after_60_seconds(self):
        still = f'err_static secs={laby.UNKNOWN_WAIT:.0f}'
        for name, change, reason in (
                ('Direction', DARK, f'err_junction_unsettled secs={laby.UNKNOWN_WAIT:.0f}'),
                ('Clear Portal', DARK, f'err_target_moving secs={laby.UNKNOWN_WAIT:.0f}'),
                ('Clear Portal', HIDDEN_LABEL, f'err_target_moving secs={laby.UNKNOWN_WAIT:.0f}'),
                ('CLEAR', DARK, 'err_clear_stuck'), ('Tap to close', DARK, 'err_popup_stuck'),
                ('Select Team', DARK, still), ('Skip', DARK, still), ('Skip question', DARK, still),
                ('portal Confirm', DARK, still), ('Result', DARK, still), ('Retry', DARK, still), ('Minimap', DARK, still),
                ('Leave', DARK, still)):
            with self.subTest(button=name, change=change):
                game, bot, _, _ = blink(name, 3.0, 1.0, change)
                self.assertTrue(bot.result.startswith(reason), bot.result)
                self.assertGreaterEqual(game.clock.now - game.first_tap, laby.UNKNOWN_WAIT - 3.0)
                self.assertLess(game.clock.now - game.first_tap, laby.UNKNOWN_WAIT + self.LATEST)
        for name, limit, reason in (('Start', laby.UNKNOWN_WAIT, 'err_team_entry_timeout'),
                                    ('Skip Tutorial', laby.STILL_WAIT, 'err_unknown_popup')):
            with self.subTest(button=name):
                game, bot, _, _ = blink(name, 3.0, 1.0, DARK)
                self.assertTrue(bot.result.startswith(reason), bot.result)
                self.assertLess(game.clock.now - game.first_tap, limit + self.LATEST)

    def test_the_back_button_of_the_camp_that_keeps_vanishing_stops_after_60_seconds(self):
        def one_hero(vision, img):
            return [(300, 195)] if img.state.get('screen') == 'camp_scene' else []

        for lost, reason in ((0, 'done_exit'), (NEVER, f'err_static secs={laby.UNKNOWN_WAIT:.0f}')):
            with self.subTest(lost=lost), mock.patch.object(FakeVision, 'camp_bubbles', one_hero):
                game = CampGame(Clock(), ('Leave the camp', 3.0, 1.0, DARK), ignored={'Leave the camp': lost})
                bot, _ = run_bot(game)
                self.assertTrue(bot.result.startswith(reason), bot.result)
                self.assertEqual(len(game.at('Hero')), 1)
                if lost:
                    self.assertLess(game.clock.now - game.first_tap, laby.UNKNOWN_WAIT + self.LATEST)

    def test_talk_camp_and_pin_go_on_after_60_seconds_of_a_button_that_keeps_vanishing(self):
        for name in ('Talk', 'Camp', 'Pin'):
            with self.subTest(button=name):
                game, bot, _, reason = blink(name, 5.0, 1.0, DARK)
                self.assertTrue(bot.result.startswith(reason), bot.result)
                taps = game.at(name)
                self.assertEqual(len(taps), laby.TAPS)
                self.assertLess(max(b - a for a, b in zip(taps, taps[1:])), laby.UNKNOWN_WAIT + 30.0)

    def test_an_unknown_window_that_lets_the_button_through_for_a_moment_ends(self):
        for name, reason in (('Direction', 'err_junction_unsettled'), ('Clear Portal', 'err_junction_unsettled'),
                             ('Skip', 'err_static'), ('CLEAR', 'err_clear_stuck')):
            with self.subTest(button=name):
                game, bot, _, _ = blink(name, 4.0, 3.8, WINDOW)
                self.assertTrue(bot.result.startswith(reason), bot.result)
                self.assertLessEqual(len(game.at(name)), laby.TAPS)
                self.assertLess(game.clock.now - game.first_tap, laby.UNKNOWN_WAIT + 30.0)

    def test_a_dark_screen_that_lets_the_button_through_for_a_moment_ends(self):
        for name in ('Direction', 'Clear Portal'):
            with self.subTest(button=name):
                game, bot, _, _ = blink(name, 4.0, 3.8, DARK)
                self.assertEqual(bot.outcome, 'failed')
                self.assertLess(game.clock.now - game.first_tap, laby.UNKNOWN_WAIT + 30.0)

    def test_a_corridor_with_dark_moments_still_stops_after_60_seconds(self):
        corridor = {'screen': 'explore', 'compass': set(), 'morale': 40}
        game = BlinkGame(Clock(), ('Auto', 2.0, 0.2, DARK), entry=corridor)
        bot, _ = run_bot(game)
        self.assertTrue(bot.result.startswith(f'err_static secs={laby.UNKNOWN_WAIT:.0f}'), bot.result)
        self.assertLess(game.clock.now - game.first_tap, laby.UNKNOWN_WAIT + self.LATEST)

    def test_a_tap_to_close_at_another_place_is_another_window_and_is_tapped_at_once(self):
        first, second = {'screen': 'tap_close', 'place': (479, 430)}, {'screen': 'tap_close', 'place': (479, 400)}
        for place, soon in ((second, True), (first, False)):
            with self.subTest(place=place['place']):
                game = LagGame(Clock(), entry=first, meanwhile=('Tap to close', 1, DARK, 0.4), after_cover=place)
                with mock.patch.object(FakeVision, 'tap_close_point', lambda self, img: img.state.get('place')):
                    bot, _ = run_bot(game)
                self.assertEqual(bot.outcome, 'done', bot.result)
                a, b = game.at('Tap to close')
                self.assertEqual(b - a < 1.5, soon)
                self.assertEqual(b - a >= laby.ANSWER_WAIT, not soon)


class SpinnerTests(WaitCase):
    """The spinner of the server right after a tap (tests/test_run_waits.py has the shared part)."""
    SPINNER = {'screen': None, 'spinner': True}

    def play(self, name, secs):
        with mock.patch.object(run_waits, 'connection_loading', lambda img, _: bool(img.state.get('spinner'))):
            game_args, settings, _ = SITES[name]
            return play(game_args, settings, meanwhile=(name, 1, self.SPINNER, secs))

    def test_a_spinner_of_40_seconds_costs_no_tap_and_no_limit(self):
        for name, (game_args, settings, _) in SITES.items():
            with self.subTest(button=name):
                normal, end, _, _ = play(game_args, settings)
                game, bot, logs, _ = self.play(name, 40.0)
                self.assert_same_end(game, bot, end)
                self.assertFalse([t for t in game.at(name)[1:] if t - game.at(name)[0] < 40.0 and len(normal.at(name)) == 1])

    def test_a_spinner_for_60_seconds_stops_as_a_lost_connection(self):
        for name in SITES:
            with self.subTest(button=name):
                game, bot, _, ended = self.play(name, 500.0)
                self.assertTrue(bot.result.startswith('err_connection'), bot.result)
                self.assert_took(game.at(name)[0], ended, laby.CONNECTION_WAIT)


class LateAnswerGame(LagGame):
    """The first tap on `name` works `answer` s later; `spins(secs since that tap)`: the spinner is in sight."""

    def __init__(self, clock, name, spins, answer, dark=0.0, **kw):
        self.name, self.spins, self.answer, self.waits, self.dark = name, spins, answer, None, dark
        super().__init__(clock, **kw)

    def tap(self, x, y):
        name = button(x, y, self.state, self.exiting)
        if name == self.name and (not self.at(name) or self.waits):
            self.presses.append((name, self.clock.now))
            self.waits = self.waits or (x, y)
        else:
            super().tap(x, y)

    def frame(self):
        since = self.clock.now - self.at(self.name)[0] if self.waits else -1.0
        if since >= self.answer:
            at, self.waits = self.waits, None
            Game.tap(self, *at)
        img = super().frame()
        if self.waits and self.spins(since):
            img.state.update(screen=None, spinner=True)
        elif self.waits and 10.0 <= since < 10.0 + self.dark:
            img.state.update(DARK)
        return img


class SpinnerBeforeARepeatedTapTests(WaitCase):
    def play(self, name, spins, answer, dark=0.0):
        game_args, settings, _ = SITES[name]
        with mock.patch.object(run_waits, 'connection_loading', lambda img, _: bool(img.state.get('spinner'))):
            game = LateAnswerGame(Clock(), name, spins, answer, dark, **game_args)
            return game, run_bot(game, tap_delay=True, **settings)[0]

    def test_an_answer_soon_after_the_spinner_gets_no_second_tap(self):
        for name, (game_args, settings, _) in SITES.items():
            _, normal, _, _ = play(game_args, settings)
            for start in (0.8, *(2.2 + i / 10 for i in range(8))):
                with self.subTest(button=name, start=start):
                    game, bot = self.play(name, lambda at: start <= at < 10.0, 12.2)
                    self.assert_same_end(game, bot, normal)
                    self.assertFalse([at for at in game.at(name) if start <= at - game.at(name)[0] < 12.2])

    def test_a_dark_screen_after_the_spinner_does_not_count(self):
        for name in SITES:
            with self.subTest(button=name):
                game, _ = self.play(name, lambda at: 1.0 <= at < 10.0, 15.2, 3.0)
                self.assertFalse([at for at in game.at(name)[1:] if at - game.at(name)[0] < 15.2])

    def test_a_blinking_spinner_ends_the_run_without_a_second_tap(self):
        for name in SITES:
            with self.subTest(button=name):
                game, bot = self.play(name, lambda at: at >= 0.5 and at % 2 < 1, 1e9)
                self.assertEqual((bot.outcome, len(game.at(name))), ('failed', 1))
                self.assertLess(game.clock.now - game.at(name)[0] - bot.spinner_secs, laby.UNKNOWN_WAIT + 5)


class LastTapTests(WaitCase):
    def test_the_third_tap_gets_its_whole_wait_after_a_short_message_or_a_long_cover(self):
        for name in ('Direction', 'Clear Portal'):
            game_args, settings, reason = SITES[name]
            _, normal, _, _ = play(game_args, settings)
            for cover, secs in ((LOST, TOO_SHORT_TO_TAP), (DARK, 16.0)):
                with self.subTest(button=name, secs=secs, lost=2):
                    game = LastTapGame(Clock(), name, cover, secs, ignored={name: 2}, **game_args)
                    bot, _ = run_bot(game, **settings)
                    self.assert_same_end(game, bot, normal)
                with self.subTest(button=name, secs=secs, lost=NEVER):
                    game = LastTapGame(Clock(), name, cover, secs, ignored={name: NEVER}, **game_args)
                    bot, _ = run_bot(game, **settings)
                    self.assertTrue(bot.result.startswith(reason), bot.result)
                    self.assertEqual(len(game.at(name)), laby.TAPS)
                    seen_for_one_wait = laby.ANSWER_WAIT + (secs + 0.5 if secs > laby.GONE_HOLD else 0.0)
                    self.assertGreaterEqual(game.clock.now - game.at(name)[-1], seen_for_one_wait)


class LostConnectionTests(WaitCase):
    def test_a_dead_connection_that_shows_the_game_after_every_tap_stops_after_60_seconds(self):
        for name in ('Clear Portal', 'Direction', 'CLEAR', 'Result'):
            for shows in (0.5, 2.0, 5.0, 8.0):
                with self.subTest(button=name, shows=shows):
                    game_args, settings, _ = SITES[name]
                    game = DeadGame(Clock(), name, shows, **game_args)
                    bot, _ = run_bot(game, **settings)
                    self.assertTrue(bot.result.startswith('err_connection'), bot.result)
                    took = game.clock.now - game.at('Reconnect')[0]
                    self.assertGreaterEqual(took, laby.CONNECTION_WAIT)
                    self.assertLess(took, laby.CONNECTION_WAIT + shows + 2 * SLACK)
                    self.assertGreaterEqual(min(b - a for a, b in zip(game.at('Reconnect'), game.at('Reconnect')[1:])),
                                            laby.CONNECTION_TAP_EVERY)

    def test_time_under_the_spinner_does_not_end_the_loss(self):
        corridor = {'screen': 'explore', 'compass': set(), 'morale': 40}
        game = LagGame(Clock())
        flapping = game.junction()
        for _ in range(8):
            flapping = (LOST, 2.0, (DARK, 8.0, (corridor, 10.0, flapping)))
        game.entry = (corridor, 2.0, flapping)
        bot, _ = run_bot(game)
        self.assertTrue(bot.result.startswith('err_connection'), bot.result)
        self.assertLess(game.clock.now - game.at('Reconnect')[0], laby.CONNECTION_WAIT + 20.0 + SLACK)

    def test_one_long_rest_counts_as_one_second_without_the_message(self):
        loss = laby.Loss(100.0, 100.0)
        loss.look(104.0, True)
        self.assertEqual(loss.clear, 1.0)

    def test_a_message_too_short_to_tap_restarts_no_limit(self):
        corridor = {'screen': 'explore', 'compass': set(), 'morale': 40}
        for picture, reason, limit in ((DARK, 'err_unknown_screen', laby.UNKNOWN_WAIT),
                                       (dict(DARK, animate=True), 'err_unknown_screen', laby.UNKNOWN_WAIT),
                                       (corridor, 'err_static', laby.UNKNOWN_WAIT)):
            with self.subTest(reason=reason, limit=limit):
                game = LagGame(Clock())
                flapping = game.junction()
                for _ in range(60):
                    flapping = (picture, 2.0, (LOST, TOO_SHORT_TO_TAP, flapping))
                game.entry = (corridor, 3.0, flapping)
                bot, logs = run_bot(game)
                self.assertTrue(bot.result.startswith(f'{reason} secs={limit:.0f}'), bot.result)
                self.assertLess(game.clock.now - game.at('Start')[0], limit + 4.0 + 2 * SLACK)
                self.assertEqual(game.at('Reconnect'), [])
                self.assertFalse(logged(logs, 'log_connection_lost'))

    def test_a_message_after_cancel_of_a_paid_retry_still_ends_with_that_reason(self):
        game, bot, _, _ = play(LOSS | {'retry_popup_free': False}, meanwhile=('Cancel (Retry)', 1, LOST, 20.0))
        self.assertTrue(bot.result.startswith('err_retry_not_free'), bot.result)
        self.assertEqual(game.at('Reconnect'), [])

    def test_the_message_is_tapped_every_5_seconds_and_the_run_goes_on(self):
        for name, (game_args, settings, _) in SITES.items():
            _, normal, _, _ = play(game_args, settings)
            with self.subTest(button=name):
                game, bot, logs, _ = play(game_args, settings, meanwhile=(name, 1, LOST, 48.0))
                self.assert_same_end(game, bot, normal)
                taps = game.at('Reconnect')
                self.assertEqual(len(taps), 10)
                self.assertLess(taps[0] - game.at(name)[0], 1.0)
                self.assert_apart(taps, laby.CONNECTION_TAP_EVERY)
                self.assertTrue(logged(logs, 'log_reconnected'))

    def test_a_connection_that_stays_lost_stops_after_60_seconds(self):
        for name, (game_args, settings, _) in SITES.items():
            with self.subTest(button=name):
                game, bot, _, ended = play(game_args, settings, meanwhile=(name, 1, LOST, 500.0))
                self.assertTrue(bot.result.startswith('err_connection'), bot.result)
                self.assert_took(game.at(name)[0], ended, laby.CONNECTION_WAIT)

    def test_a_message_that_keeps_coming_back_is_tapped_every_5_seconds_for_60_seconds(self):
        for away in (0.3, 0.5):
            with self.subTest(away=away):
                game = LagGame(Clock())
                maze = game.junction()
                flapping = maze
                for _ in range(60):
                    flapping = (LOST, 3.0, (maze, away, flapping))
                game.entry = flapping
                bot, _ = run_bot(game)
                self.assertTrue(bot.result.startswith('err_connection'), bot.result)
                taps = game.at('Reconnect')
                self.assertLess(game.clock.now - taps[0], laby.CONNECTION_WAIT + 2 * SLACK)
                self.assertGreaterEqual(min(b - a for a, b in zip(taps, taps[1:])), laby.ANSWER_WAIT)
                self.assertEqual(game.forbidden, [])

    def test_a_message_that_comes_back_within_15_seconds_is_the_same_loss(self):
        for away, result in ((14.0, 'err_connection'), (16.0, 'done_exit')):
            with self.subTest(away=away):
                game = LagGame(Clock())
                flapping = game.junction()
                for _ in range(6):
                    flapping = (LOST, 3.0, (BATTLE, away, flapping))
                game.entry = (BATTLE, 2.0, flapping)
                bot, _ = run_bot(game)
                self.assertTrue(bot.result.startswith(result), bot.result)
                taps = game.at('Reconnect')
                if result == 'err_connection':
                    self.assertTrue(0.0 <= game.clock.now - taps[0] - 4 * (away + 3.0) < 2 * SLACK)
                else:
                    self.assertEqual(len(taps), 6)

    def test_a_message_that_goes_away_before_the_tap_is_no_loss(self):
        game = LagGame(Clock())
        corridor = {'screen': 'explore', 'compass': set(), 'morale': 40}
        game.entry = (corridor, 2.0, (LOST, TOO_SHORT_TO_TAP, (corridor, 2.0, (LOST, 8.0, game.junction()))))
        bot, logs = run_bot(game)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertEqual(len([1 for line in logs if 'log_connection_lost' in str(line)]), 1)
        taps = game.at('Reconnect')
        self.assertEqual(len(taps), 2)
        self.assertLess(taps[0] - game.at('Start')[0], 2.0 + TOO_SHORT_TO_TAP + 2.0 + AUTO_LOOK + SLACK)
        self.assert_apart(taps, laby.CONNECTION_TAP_EVERY)

    def test_after_the_message_a_moving_battle_goes_on_and_a_still_one_stops_after_30_seconds(self):
        moving = dict(DARK, animate=True)
        for picture, secs, result in ((moving, 200.0, 'done_exit'), (moving, 900.0, 'err_battle_timeout'),
                                      (DARK, 28.0, 'done_exit'), (DARK, 900.0, 'err_connection')):
            with self.subTest(moves=picture is moving, secs=secs):
                game = LagGame(Clock())
                game.entry = (BATTLE, 5.0, (LOST, 4.0, (picture, secs, game.junction())))
                bot, logs = run_bot(game)
                self.assertTrue(bot.result.startswith(result), bot.result)
                self.assertEqual(logged(logs, 'log_reconnected'), result != 'err_connection')
                self.assertEqual(len(game.at('Reconnect')), 1)
                if result == 'err_connection':
                    self.assert_took(game.at('Reconnect')[0] + 3.5, game.clock.now, laby.STILL_WAIT)

    def test_taps_lost_before_the_message_do_not_count_after_it(self):
        for name in set(SITES) - SPENDING:
            game_args, settings, _ = SITES[name]
            _, normal, _, _ = play(game_args, settings)
            with self.subTest(button=name):
                game, bot, _, _ = play(game_args, settings, ignored={name: 2}, meanwhile=(name, 3, LOST, 20.0))
                self.assert_same_end(game, bot, normal)

    def test_a_tap_that_worked_before_the_message_is_not_sent_again(self):
        for name in ('Direction', 'Select Team'):
            game_args, settings, _ = SITES[name]
            usual, normal, _, _ = play(game_args, settings)
            with self.subTest(button=name):
                game = LastTapGame(Clock(), name, LOST, 8.0, nth=1, **game_args)
                bot, _ = run_bot(game, **settings)
                self.assert_same_end(game, bot, normal)
                self.assertGreater(len(game.at('Reconnect')), 0)
                if name == 'Direction':
                    self.assertEqual(len(game.at(name)), len(usual.at(name)))

    def test_a_battle_at_the_same_junction_after_the_message_is_no_step(self):
        for stands in (1.5, 3.0):
            with self.subTest(stands=stands):
                game = LagGame(Clock(), ignored={'Direction': 1})
                tap = game.tap

                def tapped(x, y, game=game, tap=tap, stands=stands):
                    junction = game.state
                    tap(x, y)
                    if game.presses[-1][0] == 'Direction' and len(game.at('Direction')) == 1:
                        game.show(LOST, 1.0, (junction, stands, (BATTLE, 5.0, junction)))
                game.tap = tapped
                bot, _ = run_bot(game)
                self.assertEqual(bot.outcome, 'done', bot.result)

    def test_a_team_setup_that_opens_while_the_names_are_read_again_is_no_failure(self):
        names = []

        class SlowTeam(LastTapGame):
            def frame(self):
                img = super().frame()
                if self.at('Reconnect') and img.state.get('screen') == 'area_select':
                    names.append(1)
                return img
        game_args, settings, _ = SITES['Select Team']
        _, normal, _, _ = play(game_args, settings)
        game = SlowTeam(Clock(), 'Select Team', LOST, 8.0, nth=1, **game_args)
        real = laby.LabyrinthBot._require_labyrinth

        def unread(bot, img, screen):
            if names and screen == 'area_select':
                raise laby.BotError('unread')
            return real(bot, img, screen)
        with mock.patch.object(laby.LabyrinthBot, '_require_labyrinth', unread):
            bot, _ = run_bot(game, **settings)
        self.assertTrue(names)
        self.assert_same_end(game, bot, normal)
        self.assertEqual(len(game.at('Select Team')), 1)

    def test_spending_taps_are_counted_across_the_message(self):
        for name in SPENDING:
            game_args, settings, reason = SITES[name]
            with self.subTest(button=name):
                game, bot, _, _ = play(game_args, settings, ignored={name: NEVER}, meanwhile=(name, 2, LOST, 20.0))
                self.assertTrue(bot.result.startswith(reason), bot.result)
                self.assertEqual(len(game.at(name)), laby.TAPS)

    def test_the_free_retry_counts_when_the_question_is_gone_after_the_message(self):
        game = LagGame(Clock(), losses=['free'], meanwhile=('Confirm (Free)', 1, LOST, 10.0), after_cover=MAZE_AFTER_RETRY)
        bot, logs = run_bot(game)
        self.assertTrue(bot.retried)
        self.assertEqual(len(game.at('Confirm (Free)')), 1)
        self.assertTrue(logged(logs, 'log_open_map'))


class LateQuestionTests(WaitCase):
    def test_a_question_that_closes_when_nobody_waits_any_more_still_uses_the_free_retry(self):
        question = {'screen': 'retry_popup', 'free': True}
        game = LagGame(Clock(), losses=['free'], meanwhile=('Confirm (Free)', 1, question, 4.0), after_cover=MAZE_AFTER_RETRY)
        with mock.patch.object(laby.LabyrinthBot, 'gone', lambda *a, **k: True):
            bot, logs = run_bot(game)
        self.assertTrue(bot.retried)
        self.assertTrue(logged(logs, 'log_open_map'))


class StartTests(WaitCase):
    def test_a_dim_team_setup_is_loading_and_never_tapped(self):
        dim = dict(TEAM, team_power=95)
        for secs, result in ((28.0, 'done_exit'), (500.0, 'err_team_entry_timeout')):
            with self.subTest(secs=secs):
                game, bot, _, ended = play(meanwhile=('Start', 1, dim, secs), after_cover=STORY)
                self.assertTrue(bot.result.startswith(result), bot.result)
                self.assertEqual(len(game.at('Start')), 1)
                if secs > laby.UNKNOWN_WAIT:
                    self.assert_took(game.at('Start')[0], ended, laby.UNKNOWN_WAIT)

    def test_another_team_is_never_started(self):
        game, bot, _, _ = play(meanwhile=('Start', 1, dict(TEAM, team_power=140), 500.0))
        self.assertTrue(bot.result.startswith('err_team_entry_timeout'), bot.result)
        self.assertEqual(len(game.at('Start')), 1)

    def test_a_bright_team_setup_that_loads_late_gets_one_tap(self):
        for secs in (0.5, 1.8, laby.ANSWER_WAIT - 0.3):
            with self.subTest(secs=secs):
                game, bot, _, _ = play(meanwhile=('Start', 1, TEAM, secs), after_cover=STORY)
                self.assertEqual(bot.outcome, 'done', bot.result)
                self.assertEqual(len(game.at('Start')), 1)

    def test_a_window_over_the_team_setup_stops_after_60_seconds(self):
        game, bot, _, ended = play(meanwhile=('Start', 1, WINDOW, 500.0))
        self.assertTrue(bot.result.startswith('err_team_entry_timeout'), bot.result)
        self.assertEqual(len(game.at('Start')), 1)
        self.assert_took(game.at('Start')[0], ended, laby.UNKNOWN_WAIT)

    def test_stop_during_the_wait_means_no_second_tap(self):
        class StopWindow(FakeWindow):
            def capture(self):
                taps = self.game.at(self.name)
                if taps and self.game.clock.now - taps[0] > laby.ANSWER_WAIT - 1.0:
                    self.game.bot._stop.set()
                return super().capture()

        def run(bot):
            bot.win.game.bot = bot
            real(bot)

        real = laby.LabyrinthBot._run
        for name in ('Start', 'Retry', 'Confirm (Free)', 'Clear Portal'):
            with self.subTest(button=name), mock.patch.object(laby.LabyrinthBot, '_run', run):
                game = LagGame(Clock(), ignored={name: NEVER}, **SITES[name][0])
                window = StopWindow(game)
                window.name = name
                bot, _ = run_bot(game, window=window)
                self.assertEqual(bot.outcome, 'stopped', bot.result)
                self.assertEqual(len(game.at(name)), 1)

    def test_stop_inside_a_click_means_no_tap(self):
        """Stop is pressed while click() takes its picture (`capture`), before or after it is recognised, or while the
        pointer moves to the button (`pointer_moves`)."""
        real = laby.LabyrinthBot.click

        def run(name, nth, when, tap_delay):
            calls = []

            def click(bot, at, check, what, *args, **kw):
                calls.append(what)
                if what != name or calls.count(name) != nth:
                    return real(bot, at, check, what, *args, **kw)
                if when == 'recognition':
                    return real(bot, at, lambda im: bot.stop() or check(im), what, *args, **kw)
                if when == 'recognised':
                    return real(bot, at, lambda im: (check(im), bot.stop())[0], what, *args, **kw)
                step = getattr(bot.win, when)
                setattr(bot.win, when, lambda: bot.stop() or step())
                try:
                    return real(bot, at, check, what, *args, **kw)
                finally:
                    setattr(bot.win, when, step)
            with mock.patch.object(laby.LabyrinthBot, 'click', click):
                return play(SITES[name][0], {'tap_delay': tap_delay}, ignored={name: NEVER})

        for name in ('Select Team', 'Start', 'Retry', 'Confirm (Free)', 'Clear Portal', 'Leave'):
            for nth in (1, 2):
                for when, tap_delay in (('capture', False), ('recognition', False), ('recognised', False),
                                        ('pointer_moves', False), ('pointer_moves', True)):
                    with self.subTest(button=name, nth=nth, when=when, tap_delay=tap_delay):
                        game, bot, _, _ = run(name, nth, when, tap_delay)
                        self.assertEqual(bot.outcome, 'stopped', bot.result)
                        self.assertEqual(len(game.at(name)), nth - 1)
                        if nth == 1:
                            self.assertEqual((bot.loading, bot.confirm_taps), (None, 0))

    def test_a_minimized_game_uses_up_no_wait(self):
        class HiddenWindow(FakeWindow):
            def minimized(self):
                taps = self.game.at('Start')
                return bool(taps) and 1.0 <= self.game.clock.now - taps[0] < 80.0

        game, bot, _, _ = play(window=HiddenWindow, meanwhile=('Start', 1, TEAM, 80.5), after_cover=STORY)
        self.assertEqual(bot.outcome, 'done', bot.result)
        self.assertEqual(len(game.at('Start')), 1)


TEAM_PICTURES = [AL_CALIB / f'team_setup_tirel_{size}.png' for size in SIZES]
VIDEO = AL_CALIB.parent / 'video_20261129_all'
SAME_TEAM_PICTURES = [VIDEO / f'{name}.jpg' for name in ('0007.0', '0007.5', '0008.5')]
LOADING_PICTURES = [VIDEO / f'{name}.jpg' for name in ('0008.0', '0009.0', '0009.5', '0010.0')]
NAMES_NOT_READABLE = {'1280x720', '1920x1080', '2520x1080'}


@unittest.skipUnless(all(p.is_file() for p in TEAM_PICTURES + SAME_TEAM_PICTURES + LOADING_PICTURES),
                     'calib frames (auto-labyrinth/calib) missing')
class StartPictureTests(unittest.TestCase):
    """Start may be tapped again only on a team setup that is as bright and shows the same names and team as before."""

    @classmethod
    def setUpClass(cls):
        cls.vision = laby.Vision()

    def offered(self, before, live):
        bot = laby.LabyrinthBot.__new__(laby.LabyrinthBot)
        bot.vision = self.vision
        bot.loading = laby.StartPressed(bot._entry_offer(before, 'team'), 0.0)
        return bot._start_offered(live)

    def test_the_same_bright_team_setup_may_be_tapped_again(self):
        for path in TEAM_PICTURES:
            if path.stem.rpartition('_')[2] not in NAMES_NOT_READABLE:
                with self.subTest(picture=path.name):
                    img = load_frame(str(path))
                    self.assertTrue(self.offered(img, img))
        before = load_frame(str(SAME_TEAM_PICTURES[0]))
        for path in SAME_TEAM_PICTURES:
            with self.subTest(picture=path.name):
                self.assertTrue(self.offered(before, load_frame(str(path))))

    def test_a_dimmed_team_setup_is_never_tapped_again(self):
        for path in TEAM_PICTURES + SAME_TEAM_PICTURES[:1]:
            img = load_frame(str(path))
            for bright in (0.97, 0.95, 0.9, 0.8, 0.7, 0.6, 0.5):
                with self.subTest(picture=path.name, bright=bright):
                    self.assertFalse(self.offered(img, cv2.convertScaleAbs(img, alpha=bright)))

    def test_real_pictures_after_a_tap_that_worked_are_never_tapped_again(self):
        before = load_frame(str(SAME_TEAM_PICTURES[0]))
        for path in LOADING_PICTURES:
            with self.subTest(picture=path.name):
                self.assertFalse(self.offered(before, load_frame(str(path))))

    def test_one_other_digit_of_the_team_power_is_another_team(self):
        for path in TEAM_PICTURES:
            img = load_frame(str(path))
            x0, y0, _, y1 = laby.region(img, laby.TEAM_POWER_REGION)
            first, second = slice(x0 + 2, x0 + 17), slice(x0 + 17, x0 + 32)
            other = img.copy()
            other[y0:y1, first] = img[y0:y1, second]
            with self.subTest(picture=path.name):
                self.assertFalse(np.array_equal(img, other))
                self.assertFalse(laby.same_key(self.vision.team_power_key(img), self.vision.team_power_key(other),
                                               laby.TEAM_POWER_DIFF))


class FrozenCaptureTests(unittest.TestCase):
    def _play_frozen(self, auto_restore, resume=False):
        woke, resets, frozen, resumed, seq = [], [], [None], [False], [0]

        class FrozenWindow(FakeWindow):
            CAN_FREEZE_CAPTURE = True

            def capture_blocked(self):
                return 'occluded'

            def reset_capture(self):
                resets.append(self.game.clock.now)

            def wake_no_focus(self):
                woke.append(self.game.clock.now)
                return True

            def capture(self):
                if self.game.at('Clear Portal') and not resumed[0]:
                    if resume and woke:
                        resumed[0] = True
                        self.game.show({'screen': 'popup', 'kind': 'clear_portal'})
                        frame = super().capture()
                        seq[0] += 1
                        frame[0, 0, 0] = (seq[0] % 250) + 1
                        return frame
                    self.game.clock.now += 0.05
                    return frozen[0]
                frame = super().capture()
                seq[0] += 1
                frame[0, 0, 0] = (seq[0] % 250) + 1
                frozen[0] = frame
                return frame

        game = LagGame(Clock(), ignored={'Clear Portal': NEVER}, **SITES['Clear Portal'][0])
        bot, _ = run_bot(game, window=FrozenWindow(game), auto_restore=auto_restore)
        return game, bot, woke, resets

    def test_frozen_after_tap_stops_with_err_picture_frozen_after_one_tap(self):
        game, bot, woke, resets = self._play_frozen(auto_restore=False)
        self.assertEqual(bot.outcome, 'failed')
        self.assertTrue(bot.result.startswith('err_picture_frozen'), bot.result)
        self.assertEqual(len(game.at('Clear Portal')), 1)
        self.assertTrue(resets)
        self.assertFalse(woke)

    def test_frozen_after_tap_wakes_and_resumes_when_auto_restore_is_on(self):
        game, bot, woke, _ = self._play_frozen(auto_restore=True, resume=True)
        self.assertEqual(len(game.at('Clear Portal')), 1)
        self.assertTrue(woke)
        self.assertNotEqual(bot.result.split()[0], 'err_picture_frozen')


if __name__ == '__main__':
    unittest.main()
