"""The waits all tools share (shared/run_waits.py), on a fake clock."""
import os
import sys
import threading
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import run_waits  # noqa: E402
import steam_window  # noqa: E402

START = 1_000_000.0
GAME_COMMON = os.path.join(ROOT, 'calib', 'game_common', 'epic_seven_1.0.1057')


def picture(name):
    img = cv2.imdecode(np.fromfile(os.path.join(GAME_COMMON, name), np.uint8), cv2.IMREAD_COLOR)
    return cv2.resize(img, (960, 540), interpolation=cv2.INTER_AREA)


class Failed(Exception):
    def __init__(self, text, code):
        super().__init__(text)
        self.code = code


class Stopped(Exception):
    pass


class Clock:
    def __init__(self):
        self.now = START

    def time(self):
        return self.now

    monotonic = perf_counter = time

    def sleep(self, secs):
        self.now += secs


class Window:
    """`shows(now)`: a picture, None or 'minimized'."""

    def __init__(self, clock, shows):
        self.clock, self.shows = clock, shows

    def alive(self):
        return True

    def minimized(self):
        return isinstance(self.shows(self.clock.now - START), str)

    def content_width(self):
        return 960

    def capture(self):
        self.clock.now += 0.05
        got = self.shows(self.clock.now - START)
        return None if isinstance(got, str) else got


class Bot(run_waits.RunWaits):
    BotError, StopRequested = Failed, Stopped

    def __init__(self, clock, shows):
        self.win, self.cfg = Window(clock, shows), SimpleNamespace(auto_restore=False)
        self.lines, self.states = [], []
        self._stop = SimpleNamespace(wait=clock.sleep, is_set=lambda: False)
        self._pause = threading.Event()
        self._diag_buf = SimpleNamespace(remember=lambda img: None)
        self.started = datetime.fromtimestamp(clock.now)

    def t(self, key, **_):
        return key

    def on_update(self, bot):
        self.states.append((bot.paused, bot.waiting))

    def log(self, line, level='info'):
        self.lines.append(line)

    def trace(self, text):
        self.lines.append(text() if callable(text) else text)

    def save_debug(self, img, tag):
        return tag


class RunWaitsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spinner = picture('connection_loading_960x540.png')
        cls.game = np.full((540, 960, 3), 90, np.uint8)
        cls.dark = np.full((540, 960, 3), 9, np.uint8)

    def run_bot(self, shows, body):
        clock = Clock()
        bot = Bot(clock, shows)
        with mock.patch.object(run_waits, 'time', clock):
            return bot, clock, body(bot)

    def test_the_saved_spinners_are_seen_and_other_pictures_are_not(self):
        names = os.listdir(GAME_COMMON)
        spinners = [name for name in names if name.startswith('connection_loading')]
        self.assertGreaterEqual(len(spinners), 2)
        for name in names:
            if name.endswith('.png') and name.startswith('connection_'):
                img = picture(name)
                with self.subTest(name=name):
                    self.assertEqual(steam_window.connection_loading(img, 960), name in spinners)

    def test_a_spinner_stops_every_limit_but_not_the_run_time(self):
        def body(bot):
            before = bot.game_time()
            img = bot.grab()
            return img, bot.game_time() - before, bot.elapsed()
        for secs in (0.3, 30.0, 59.0):
            with self.subTest(secs=secs):
                _, clock, (img, limit, elapsed) = self.run_bot(lambda now: self.spinner if now < secs else self.game, body)
                self.assertIs(img, self.game)
                self.assertLess(limit, 0.2)
                self.assertGreaterEqual(elapsed, secs)

    def test_a_spinner_for_60_seconds_ends_the_run_as_a_lost_connection(self):
        def body(bot):
            with self.assertRaises(Failed) as failed:
                bot.grab()
            return failed.exception
        _, clock, error = self.run_bot(lambda now: self.spinner, body)
        self.assertEqual(error.code, 'err_connection')
        self.assertAlmostEqual(clock.now - START, run_waits.CONNECTION_WAIT, delta=1.0)

    def test_the_spinner_belongs_to_the_60_seconds_of_an_open_loss(self):
        def body(bot):
            bot.loss_since = bot.loss_time() - 40.0
            before = bot.game_time()
            with self.assertRaises(Failed) as failed:
                bot.grab()
            return failed.exception.code, bot.game_time() - before
        _, clock, (code, limit) = self.run_bot(lambda now: self.spinner, body)
        self.assertEqual(code, 'err_connection')
        self.assertAlmostEqual(clock.now - START, 20.0, delta=1.0)
        self.assertLess(limit, 0.2)

    def test_a_first_stop_is_not_held_back_by_the_spinner(self):
        def body(bot):
            bot._stop = SimpleNamespace(wait=bot._stop.wait, is_set=lambda: False)
            with mock.patch.object(Bot, 'stopping', property(lambda _: clock_now(bot) >= 5.0)):
                return bot.grab()

        def clock_now(bot):
            return bot.win.clock.now - START
        _, clock, img = self.run_bot(lambda now: self.spinner, body)
        self.assertIs(img, self.spinner)
        self.assertLess(clock.now - START, 6.0)

    def test_an_answer_wait_starts_again_after_the_spinner(self):
        _, clock, img = self.run_bot(lambda now: self.spinner if 2.0 <= now < 10.0 else self.game,
                                     lambda bot: bot.wait_for(lambda _: False, run_waits.ANSWER_WAIT))
        self.assertIsNone(img)
        self.assertAlmostEqual(clock.now - START, 10.0 + run_waits.ANSWER_WAIT, delta=0.5)

    def test_the_last_button_is_tapped_again_only_after_a_whole_wait_in_sight(self):
        for spinner, dark, name, at in ((10.0, 0.0, 'Buy', 12.5), (10.0, 3.0, 'Buy', 15.5), (10.0, 3.0, 'Close', 10.0), (0.0, 0.0, 'Buy', 0.0)):
            with self.subTest(spinner=spinner, dark=dark, name=name):
                def body(bot):
                    def in_sight(img):
                        return name != 'Buy' or img is self.game
                    bot.tapped_button('Buy')
                    while not in_sight(bot.picture_for_tap(name, in_sight)):
                        pass    # a tool asks again for a tap that was held back
                _, clock, _ = self.run_bot(lambda now: self.spinner if now < spinner else self.dark if now < spinner + dark
                                           else self.game, body)
                self.assertGreaterEqual(clock.now - START, at - 0.1)
                self.assertLess(clock.now - START, at + 0.8)

    def test_a_spinner_long_ago_does_not_end_the_run_at_the_next_tap_on_the_same_button(self):
        def body(bot):
            bot.tapped_button('Buy')
            bot.grab()
            bot._stop_event.wait(90.0)
            bot.picture_for_tap('Buy', lambda _: True)
        _, clock, _ = self.run_bot(lambda now: self.spinner if now < 2.0 else self.game, body)
        self.assertLess(clock.now - START, 96.0)

    def test_a_blinking_spinner_keeps_a_tap_waiting_for_60_seconds_at_most(self):
        def body(bot):
            before = bot.game_time()
            with self.assertRaises(Failed) as failed:
                bot.wait_for(lambda _: False, run_waits.ANSWER_WAIT)
            return failed.exception.code, bot.game_time() - before
        _, _, (code, limit) = self.run_bot(lambda now: self.spinner if now % 2 < 1 else self.game, body)
        self.assertEqual(code, 'err_unknown_screen')
        self.assertAlmostEqual(limit, run_waits.UNKNOWN_WAIT, delta=2.0)

    def test_a_minimized_game_waits_without_a_limit_and_costs_no_time(self):
        def body(bot):
            before = bot.game_time()
            bot.grab()
            return bot.game_time() - before, bot.elapsed()
        bot, clock, (limit, elapsed) = self.run_bot(lambda now: 'minimized' if now < 3600.0 else self.game, body)
        self.assertGreater(clock.now - START, 3600.0)
        self.assertLess(limit, 1.5)
        self.assertLess(elapsed, 1.5)
        self.assertEqual(bot.states, [(False, True), (False, False)])

    def test_a_minimized_game_under_the_spinner_is_left_out_of_the_60_seconds(self):
        def shows(now):
            return 'minimized' if 30.0 <= now < 330.0 else self.spinner if now < 350.0 else self.game
        _, _, img = self.run_bot(shows, lambda bot: bot.grab())
        self.assertIs(img, self.game)

    def test_no_picture_stops_after_15_seconds(self):
        def body(bot):
            with self.assertRaises(Failed) as failed:
                bot.grab()
            return failed.exception
        _, clock, error = self.run_bot(lambda now: None, body)
        self.assertEqual(error.code, 'err_no_capture')
        self.assertAlmostEqual(clock.now - START, run_waits.PICTURE_WAIT, delta=1.0)


if __name__ == '__main__':
    unittest.main()
