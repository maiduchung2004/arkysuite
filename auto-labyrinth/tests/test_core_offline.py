"""adb_game must be blocked before laby imports it."""
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402,F401
sys.path.append(str(Path(_common.TOOL).parent / 'tests'))
import build_assets  # noqa: E402
import laby  # noqa: E402
from fakes import crash_callback_checks  # noqa: E402


class SteamBindingTests(unittest.TestCase):
    def test_recognizes_custom_steam_library(self):
        self.assertTrue(laby._is_steam_image(r'D:\Library\steamapps\common\Epic Seven\EpicSeven_Steam.exe'))
        self.assertFalse(laby._is_steam_image(r'D:\Unrelated\EpicSeven_Steam.exe'))
        self.assertFalse(laby._is_steam_image(r'D:\steamapps\common\Epic Seven\Other.exe'))
        self.assertFalse(laby._is_steam_image(None))

    def test_find_filters_process_and_tracks_owner(self):
        win = laby.GameWindow()
        steam = r'D:\Library\steamapps\common\Epic Seven\EpicSeven_Steam.exe'
        with patch.object(laby.win32gui, 'EnumWindows', side_effect=lambda cb, _: [cb(h, None) for h in (1, 2, 3)]), \
             patch.object(laby.win32gui, 'IsWindowVisible', return_value=True), \
             patch.object(laby.win32gui, 'GetWindowText', return_value='Epic Seven'), \
             patch.object(laby.win32gui, 'GetClassName', side_effect=lambda h: 'GLFW30' if h != 3 else 'Other'), \
             patch.object(laby.win32gui, 'IsWindow', return_value=True), \
             patch.object(laby.win32gui, 'PostMessage') as post, \
             patch.object(laby.win32process, 'GetWindowThreadProcessId', side_effect=lambda h: (0, h)) as owner, \
             patch.object(laby, '_process_image', side_effect=lambda pid: steam if pid == 1 else None):
            self.assertTrue(_common.REAL_FIND(win))
            self.assertEqual(win.hwnd, 1)
            self.assertTrue(win.alive())
            owner.side_effect = None
            owner.return_value = (0, 99)
            self.assertFalse(win.alive())
            with self.assertRaises(laby.BotError):
                win._post(0, 0, 0)
            post.assert_not_called()

    def test_failed_click_releases_fake_held_input(self):
        win = laby.GameWindow()
        win._content_rect = Mock(return_value=(0, 0, laby.BASE_W, laby.BASE_H, laby.BASE_W, laby.BASE_H))
        calls = []

        def post(message, *_):
            calls.append(message)
            if len(calls) == 4:
                raise RuntimeError('fake move failure')

        win._post = post
        with patch.object(laby.time, 'sleep'), self.assertRaises(RuntimeError):
            win.click(10, 20)
        self.assertEqual(calls[-1], laby.win32con.WM_LBUTTONUP)
        self.assertIsNone(win._held)

    def test_a_tap_refused_while_the_pointer_moves_presses_nothing(self):
        win = laby.GameWindow()
        win._content_rect = Mock(return_value=(0, 0, laby.BASE_W, laby.BASE_H, laby.BASE_W, laby.BASE_H))
        calls = []
        win._post = lambda message, *_: calls.append(message)
        move, down, up = laby.win32con.WM_MOUSEMOVE, laby.win32con.WM_LBUTTONDOWN, laby.win32con.WM_LBUTTONUP
        with patch.object(laby.time, 'sleep'):
            with self.assertRaises(laby.StopRequested):
                win.click(10, 20, before_down=Mock(side_effect=laby.StopRequested))
            win.release()
            self.assertEqual(calls, [move, move])
            calls.clear()
            win.click(10, 20, before_down=lambda: calls.append('check'))
            self.assertEqual(calls, [move, move, 'check', down, move, up])
            calls.clear()
            win.click(10, 20)
            self.assertEqual(calls, [move, move, down, move, up])

    def test_a_drag_rests_at_its_end_and_always_lets_go(self):
        win = laby.GameWindow()
        win._content_rect = Mock(return_value=(0, 0, 2 * laby.BASE_W, 2 * laby.BASE_H, 2 * laby.BASE_W, 2 * laby.BASE_H))
        calls, rests = [], []
        move, down, up = laby.win32con.WM_MOUSEMOVE, laby.win32con.WM_LBUTTONDOWN, laby.win32con.WM_LBUTTONUP
        spot = lambda lp: (laby.win32api.LOWORD(lp), laby.win32api.HIWORD(lp))
        win._post = lambda message, _, lp: calls.append((message, spot(lp)))
        with patch.object(laby.time, 'sleep', rests.append):
            win.drag(100, 300, 160, 180)
            self.assertEqual([calls[0], calls[1]], [(move, (200, 600)), (down, (200, 600))])
            self.assertEqual(calls[-2:], [(move, (320, 360)), (up, (320, 360))])
            self.assertEqual(rests[-1], laby.DRAG_HOLD)
            self.assertTrue(all(message == move for message, _ in calls[2:-1]))
            calls.clear()
            with self.assertRaises(laby.StopRequested):
                win.drag(100, 300, 160, 180, before_down=Mock(side_effect=laby.StopRequested))
            self.assertEqual([message for message, _ in calls], [move])
            calls.clear()
            rests.clear()

            def broken(message, _, lp):
                calls.append((message, spot(lp)))
                if len(calls) == 5:
                    raise RuntimeError('fake move failure')
            win._post = broken
            with self.assertRaises(RuntimeError):
                win.drag(100, 300, 160, 180)
        self.assertEqual(calls[-1][0], up)
        self.assertIsNone(win._held)


class RetryTests(unittest.TestCase):
    """Frames are (screen, "Free" shows) tuples; tap points are the 960x540 points of the (point, anchor) constants."""

    def setUp(self):
        self.bot = laby.LabyrinthBot.__new__(laby.LabyrinthBot)
        self.bot.vision = Mock()
        self.bot.vision.screen.side_effect = lambda img: img[0]
        self.bot.vision.retry_free.side_effect = lambda img: img[0] == 'defeat' and img[1]
        self.bot.vision.retry_pop_free.side_effect = lambda img: img[0] == 'retry_popup' and img[1]
        self.bot.vision.leave_ok.side_effect = lambda img: img[0] == 'defeat'
        self.bot.save_debug = Mock(return_value='fake-path')
        self.bot.pause = Mock()
        self.bot.log = Mock()
        self.bot.trace = Mock()
        self.bot.wait_pointer = Mock()
        self.bot.wait_for = Mock(return_value=('explore', False))
        self.bot.cfg = laby.Settings()
        self.bot.win = Mock()
        self.bot._stop = threading.Event()
        self.bot.gone = Mock(return_value=True)
        self.bot.paused_secs = 0.0
        self.bot.exiting = self.bot.leaving = self.bot.retried = False
        self.bot.retry_tapped, self.bot.confirm_taps = False, 0
        self.bot.defeat_since = None
        for name, fake in (('point', lambda img, spec: spec[0]), ('t', lambda key, **kw: key)):
            patcher = patch.object(laby, name, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_defeat_does_not_retry_if_fresh_frame_is_no_longer_free(self):
        self.bot.grab = Mock(return_value=('defeat', False))
        self.bot.handle_defeat(('defeat', True))
        self.bot.win.click.assert_not_called()
        self.assertFalse(self.bot.retry_tapped)

    def test_free_defeat_taps_retry_once(self):
        self.bot.grab = Mock(return_value=('defeat', True))
        self.bot.handle_defeat(('defeat', True))
        self.bot.win.click.assert_called_once_with(*laby.RETRY[0], before_down=self.bot.check_stop)
        self.assertTrue(self.bot.retry_tapped)

    def test_paid_defeat_taps_leave_only(self):
        self.bot.grab = Mock(return_value=('defeat', False))
        self.bot.handle_defeat(('defeat', False))
        self.bot.win.click.assert_called_once_with(*laby.LEAVE[0], before_down=self.bot.check_stop)
        self.assertTrue(self.bot.leaving)
        self.bot.log.assert_called_once_with('log_leave_no_free_retry', 'warn')
        self.bot.handle_defeat(('defeat', False))
        self.bot.save_debug.assert_called_once_with(('defeat', False), 'retry_not_free')

    def test_popup_does_not_confirm_if_fresh_frame_is_no_longer_free(self):
        self.bot.retry_tapped = True
        self.bot.grab = Mock(return_value=('retry_popup', False))
        self.bot.handle_retry_popup(('retry_popup', True))
        self.bot.win.click.assert_not_called()
        self.assertFalse(self.bot.retried)

    def test_paid_popup_only_cancels(self):
        self.bot.retry_tapped = True
        self.bot.grab = Mock(return_value=('retry_popup', False))
        with self.assertRaises(laby.BotError):
            self.bot.handle_retry_popup(('retry_popup', False))
        self.bot.win.click.assert_called_once_with(*laby.RETRY_POP_CANCEL[0], before_down=self.bot.check_stop)

    def test_popup_not_opened_by_the_tool_only_cancels(self):
        self.bot.grab = Mock(return_value=('retry_popup', True))
        with self.assertRaises(laby.BotError):
            self.bot.handle_retry_popup(('retry_popup', True))
        self.bot.win.click.assert_called_once_with(*laby.RETRY_POP_CANCEL[0], before_down=self.bot.check_stop)

    def test_free_popup_can_confirm(self):
        self.bot.retry_tapped = True
        self.bot.grab = Mock(return_value=('retry_popup', True))
        self.bot.handle_retry_popup(('retry_popup', True))
        self.bot.win.click.assert_called_once_with(*laby.RETRY_POP_CONFIRM[0], before_down=self.bot.check_stop)
        self.assertTrue(self.bot.retried and self.bot.exiting)


class OfflineResourceTests(unittest.TestCase):
    def test_only_required_assets_and_recorder_data(self):
        expected = {name + '.png' for name in (*laby.Vision.NAMES, 'digits')}
        shipped = {p.name for p in Path(laby.ASSETS).iterdir() if p.is_file()}
        self.assertEqual(expected, shipped)
        self.assertEqual(set(laby.Vision.NAMES), set(build_assets.CROPS))
        self.assertEqual(len(laby.Vision.NAMES), len(set(laby.Vision.NAMES)))
        self.assertEqual(len(laby.Vision().t), len(laby.Vision.NAMES))
        self.assertEqual(Path(laby.SETTINGS).parent, Path(laby.DATA))
        self.assertEqual(Path(laby.Recorder(Mock()).folder).parent, Path(laby.CAPTURES))
        self.assertEqual(Path(laby.CAPTURES).parent, Path(laby.DATA))
        self.assertEqual(laby.Settings().stop_hotkey, 'f10')
        self.assertNotEqual(Path(laby.DATA), Path(laby.ROOT))

    def test_crash_is_told_after_the_log_and_known_stops_are_not(self):
        for name, ok, detail in crash_callback_checks(
                lambda on_crash, on_log: laby.LabyrinthBot(Mock(prepare=None), laby.Settings(), on_log=on_log, vision=Mock(),
                                                           on_crash=on_crash),
                '_loop', laby.BotError('known problem')):
            self.assertTrue(ok, f'{name}: {detail}')

    def test_base_frame_and_match_regions(self):
        self.assertEqual((laby.BASE_W, laby.BASE_H), (960, 540))
        self.assertEqual(laby.HUD_POTION_REGION, ((0, 455, 100, laby.BASE_H), 'L'))
        self.assertEqual(laby.SKIP_CORNER_REGION[0][2], laby.BASE_W)
        regions = {'hud_potion': laby.HUD_POTION_REGION, 'battle_glass': laby.BATTLE_GLASS_REGION,
                   'camp_back': laby.CAMP_BACK_REGION, 'camp_left': laby.CAMP_LEFT_REGION,
                   'dialog_mark': laby.DIALOG_MARK_REGION, 'pop_confirm': laby.POP_CONFIRM_REGION,
                   'pop_waypoint': laby.POPUP_TITLE_REGION, 'map_area2_label': laby.MAP_LABEL_REGION}
        for name, ((rx0, ry0, rx1, ry1), anchor) in regions.items():
            x0, y0, x1, y1 = build_assets.CROPS[name][1]
            with self.subTest(template=name):
                self.assertIn(anchor, laby.ANCHORS)
                self.assertTrue(rx0 <= x0 and ry0 <= y0 and x1 <= rx1 and y1 <= ry1, (name, (x0, y0, x1, y1)))


if __name__ == '__main__':
    unittest.main()
