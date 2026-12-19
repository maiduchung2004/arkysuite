"""Exercise Auto Labyrinth's entry gates with synthetic frame metadata only.

The first release only runs Tirel Castle in Chaos, Area 1 (Hall of Silence): Settings always load as labyrinth 'tirel'
with Follow guide on, and the tool sends no input unless OCR reads that Labyrinth and Area on the frame right before
each entry tap. No game, no ADB (adb_game blocked before laby imports it), settings and logs in a temporary folder."""

from itertools import count
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, mock_open, patch

sys.path.insert(0, str(Path(__file__).absolute().parent))
import _common  # noqa: E402,F401  (temporary data, adb blocked, before laby)
import laby  # noqa: E402


PICK = 'tirel'
OTHER = 'nixied'
_KEYS = {}


def _key(text):
    """OCR crop key of a text: same text = same array, another text differs far above laby.TITLE_KEY_DIFF."""
    if text not in _KEYS:
        _KEYS[text] = laby.np.full((2, 2), 40 * len(_KEYS), laby.np.int16)
    return _KEYS[text]


def frame(screen, title=PICK, area=True):
    return SimpleNamespace(screen=screen, title=title, title_key=_key(title) if title else None,
                           area=area, area_key=_key(('area', area)))


def checked(method, image, screen):
    """`method` was called on this very frame object and screen (frames hold arrays: compare by identity)."""
    return any(c.args[0] is image and c.args[1:] == (screen,) for c in method.call_args_list)


class LabyrinthPreferenceTests(unittest.TestCase):
    def load(self, data):
        with patch.object(laby, 'open', mock_open(read_data=data), create=True):
            return laby.Settings.load()

    def test_release_forces_tirel_follow_guide(self):
        cfg = laby.Settings(labyrinth_id='great_farche', follow_guide=False)
        self.assertEqual((cfg.labyrinth_id, cfg.follow_guide), (PICK, True))
        self.assertEqual((cfg.source, cfg.adb_serial, cfg.emulator_choice), ('', '', None))

    def test_old_settings_stay_readable(self):
        for old in ('{"camp_morale": -17}', '{"labyrinth_id": "", "camp_morale": -17}',
                    '{"labyrinth_id": "auto", "follow_guide": false, "camp_morale": -17, "gone_field": 1}',
                    '{"labyrinth_id": 5, "follow_guide": "yes", "camp_morale": -17}'):
            with self.subTest(legacy=old):
                cfg = self.load(old)
                self.assertEqual((cfg.labyrinth_id, cfg.follow_guide, cfg.camp_morale), (PICK, True, -17))
        for broken in ('', 'not json', '[1, 2]', 'null'):
            with self.subTest(broken=broken):
                self.assertEqual(self.load(broken), laby.Settings())

    def test_all_five_explicit_choices_load_as_the_release_labyrinth(self):
        modes = ('tirel', 'great_farche', 'nixied', 'malicus', 'royal_azmakalis')
        self.assertEqual(tuple(laby.LABYRINTH_CHOICES), modes)
        for choice in modes:
            with self.subTest(mode=choice):
                self.assertEqual(self.load('{"labyrinth_id": "' + choice + '"}').labyrinth_id, PICK)

    def test_source_adb_and_emulator_choice_round_trip(self):
        data = ('{"source": "emulator", "adb_serial": "127.0.0.1:5555", '
                '"emulator_choice": ["BlueStacks", "127.0.0.1:5555"], "camp": false}')
        cfg = self.load(data)
        self.assertEqual((cfg.source, cfg.adb_serial, cfg.emulator_choice, cfg.camp),
                         ('emulator', '127.0.0.1:5555', ['BlueStacks', '127.0.0.1:5555'], False))
        cfg.save()
        again = laby.Settings.load()
        self.assertEqual((again.source, again.adb_serial, again.emulator_choice, again.camp),
                         (cfg.source, cfg.adb_serial, cfg.emulator_choice, cfg.camp))
        # laby is imported once per process: DATA is the temporary folder of whichever test module imported it first
        self.assertTrue(os.path.abspath(laby.SETTINGS).startswith(os.path.abspath(tempfile.gettempdir())), laby.SETTINGS)


class EntryGateTests(unittest.TestCase):
    def setUp(self):
        bot = self.bot = laby.LabyrinthBot(Mock(), laby.Settings(tap_delay=False, tap_offset=False), vision=Mock())
        bot.vision.screen.side_effect = lambda image: image.screen
        bot.vision.labyrinth_id.side_effect = lambda image, screen: image.title if screen == image.screen else None
        bot.vision.area_ok.side_effect = lambda image, screen: bool(image.area) and screen == image.screen
        bot.vision.labyrinth_title_key.side_effect = (
            lambda image, screen: image.title_key if screen == image.screen else None)
        bot.vision.area_key.side_effect = lambda image, screen: image.area_key if screen == image.screen else None
        bot.win = Mock()
        bot._stop = Event()
        bot.log = Mock()
        bot.trace = Mock()
        bot.wait_pointer = Mock()
        bot.pause = Mock()
        bot.entry_auto_on = Mock()
        bot.wait_for = Mock(return_value=None)
        bot.gone = Mock(return_value=True)
        bot.save_debug = Mock(return_value='fake-path')
        bot._small = Mock(return_value=laby.np.zeros((1, 1), dtype=laby.np.uint8))

    def run_frames(self, *images):
        self.bot.grab = Mock(side_effect=[*images, laby.StopRequested()])
        with patch.object(laby.time, 'sleep'), \
             patch.object(laby, 'point', side_effect=lambda img, spec: spec[0]):    # frames are not images
            self.bot._loop()

    def test_wrong_or_unknown_initial_screen_sends_no_input(self):
        for screen in (None, 'explore', 'map', 'battle', 'popup'):
            with self.subTest(screen=screen), self.assertRaises(laby.BotError):
                self.run_frames(frame(screen))
            self.assertEqual(self.bot.win.mock_calls, [])

    def test_wrong_or_unreadable_initial_title_sends_no_input(self):
        for screen in ('area_select', 'team'):
            for title in (OTHER, None):
                with self.subTest(screen=screen, title=title), self.assertRaises(laby.BotError), \
                        patch.object(laby, 'TITLE_REREAD', 0.0):
                    self.run_frames(frame(screen, title), frame(screen, title))
                self.assertEqual(self.bot.win.mock_calls, [])

    def test_initial_title_hidden_for_a_moment_is_read_again(self):
        # BlueStacks 19/12: a summon banner covered the title on the first Area frame; read again, then Select Team
        area = frame('area_select')
        with self.assertRaises(laby.BotError):
            self.run_frames(frame('area_select', None), area, area, area, frame('team', OTHER))
        self.bot.win.click.assert_called_once_with(*laby.SELECT_TEAM[0])

    def test_initial_title_hidden_then_screen_changes_sends_no_input(self):
        with self.assertRaises(laby.BotError):
            self.run_frames(frame('area_select', None), frame('map'))
        self.assertEqual(self.bot.win.mock_calls, [])

    def test_select_team_rechecks_fresh_title_and_sends_no_input_on_change(self):
        ready, changed = frame('area_select'), frame('area_select', OTHER)
        with self.assertRaises(laby.BotError):
            self.run_frames(ready, ready, changed)
        self.assertTrue(checked(self.bot.vision.labyrinth_title_key, changed, 'area_select'))
        self.assertEqual(self.bot.win.mock_calls, [])

    def test_team_start_sends_no_input_if_fresh_screen_changes(self):
        team, changed = frame('team'), frame('map')
        with self.assertRaises(laby.BotError):
            self.run_frames(team, team, changed)
        self.assertEqual(self.bot.win.mock_calls, [])
        self.assertFalse(self.bot.entered)

    def test_team_start_independently_rechecks_after_successful_select_team(self):
        area, team, changed = frame('area_select'), frame('team'), frame('team', OTHER)
        with self.assertRaises(laby.BotError):
            self.run_frames(area, area, area, team, changed)
        self.assertTrue(checked(self.bot.vision.labyrinth_title_key, changed, 'team'))
        self.bot.win.click.assert_called_once_with(*laby.SELECT_TEAM[0])
        self.assertFalse(self.bot.entered)

    def test_recognized_area_title_does_not_authorize_different_title_on_team(self):
        area, changed = frame('area_select'), frame('team', OTHER)
        with self.assertRaises(laby.BotError):
            self.run_frames(area, area, area, changed)
        self.assertTrue(checked(self.bot.vision.labyrinth_id, changed, 'team'))
        self.bot.win.click.assert_called_once_with(*laby.SELECT_TEAM[0])
        self.assertFalse(self.bot.entered)

    def test_validated_area_then_validated_team_sends_only_the_two_expected_inputs(self):
        area, team = frame('area_select'), frame('team')
        with self.assertRaises(laby.StopRequested):
            self.run_frames(area, area, area, team, team, frame('explore'), frame('explore'))
        self.assertEqual(self.bot.win.mock_calls, [call.click(*laby.SELECT_TEAM[0]), call.click(*laby.TEAM_START[0])])
        self.assertTrue(self.bot.entered)

    def test_team_title_hidden_for_a_moment_is_read_again(self):
        # a chat banner covers the title on the first Team frame: read again on fresh frames, then Start
        area, team = frame('area_select'), frame('team')
        with self.assertRaises(laby.StopRequested):
            self.run_frames(area, area, area, frame('team', None), team, team, frame('explore'), frame('explore'))
        self.assertEqual(self.bot.win.mock_calls, [call.click(*laby.SELECT_TEAM[0]), call.click(*laby.TEAM_START[0])])

    def test_team_title_hidden_then_screen_changes_stops_without_start(self):
        area = frame('area_select')
        with self.assertRaises(laby.BotError):
            self.run_frames(area, area, area, frame('team', None), frame('map'))
        self.bot.win.click.assert_called_once_with(*laby.SELECT_TEAM[0])
        self.assertFalse(self.bot.entered)

    def test_wrong_or_unread_area_name_sends_no_input(self):
        for screen in ('area_select', 'team'):
            with self.subTest(screen=screen), self.assertRaises(laby.BotError), \
                    patch.object(laby, 'TITLE_REREAD', 0.0):
                self.run_frames(frame(screen, area=False), frame(screen, area=False))
            self.assertEqual(self.bot.win.mock_calls, [])

    def test_start_watches_loading_through_dim_team_without_a_second_click(self):
        # Actual failure order: an unclassified loading frame, a dimmed
        # frame still classified as Team, then the confirmed labyrinth HUD.
        bot = self.bot
        team, dim = frame('team'), frame('team')
        dim.title_key = _key('not-the-same-luminance')
        loading, entered = frame(None, None), frame('explore', None)
        with self.assertRaises(laby.StopRequested):
            self.run_frames(team, team, team, loading, dim, entered, entered)
        self.assertEqual(bot.win.mock_calls, [call.click(*laby.TEAM_START[0])])
        self.assertFalse(checked(bot.vision.labyrinth_title_key, dim, 'team'))
        bot.log.assert_any_call(laby.t('log_entered'))
        bot.gone.assert_not_called()

    def test_start_wait_is_bounded_and_does_not_retry_or_confirm_entry(self):
        for uncertain_screen in ('team', 'popup', None):
            with self.subTest(uncertain_screen=uncertain_screen):
                self.setUp()
                bot = self.bot
                team, uncertain = frame('team'), frame(uncertain_screen, None)
                timeout = laby.t('err_team_entry_timeout', secs=f'{laby.TEAM_ENTRY_TIMEOUT:g}')
                with patch.object(laby.time, 'monotonic', side_effect=count(0, 2)), \
                     self.assertRaises(laby.BotError) as failed:
                    self.run_frames(team, team, team, *[uncertain] * 30)
                self.assertEqual(str(failed.exception), timeout)
                self.assertEqual(bot.win.mock_calls, [call.click(*laby.TEAM_START[0])])
                self.assertNotIn(call(laby.t('log_entered')), bot.log.call_args_list)
                bot.gone.assert_not_called()

    def test_start_does_not_treat_one_transient_hud_as_confirmed_entry(self):
        team, flicker, dim = frame('team'), frame('explore', None), frame('team', None)
        with self.assertRaises(laby.StopRequested):
            self.run_frames(team, team, team, flicker, dim, flicker)
        self.assertEqual(self.bot.win.mock_calls, [call.click(*laby.TEAM_START[0])])
        self.assertNotIn(call(laby.t('log_entered')), self.bot.log.call_args_list)


if __name__ == '__main__':
    unittest.main()
