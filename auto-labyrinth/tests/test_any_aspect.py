"""Screens wider and narrower than 16:9 on an emulator: the lost-connection message, and where taps and drags land."""
import glob
import os
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import _common  # noqa: F401
import laby
import maze_map
from base_layout import layout, load_frame, to_base

TOOL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CALIB = os.path.join(TOOL, 'calib', 'epic_seven_1.0.1057')
COMMON = os.path.join(os.path.dirname(TOOL), 'calib', 'game_common', 'epic_seven_1.0.1057')
SIZES = ('960x540', '1280x720', '1440x810', '1600x900', '1920x1080', '1440x1080', '1512x1080', '1620x1080', '1726x1080',
         '1728x1080', '1800x1080', '2160x1080', '2340x1080', '2400x1080', '2520x1080')
LOST = ('connection_error_countdown2', 'connection_error_countdown3', 'connection_error_fadein')
BUTTONS = {
    'area_select_tirel': (laby.SELECT_TEAM,), 'team_setup_tirel': (laby.TEAM_START,),
    'failed_retry_free': (laby.RETRY, laby.LEAVE), 'failed_retry_paid': (laby.LEAVE,),
    'popup_retry_free': (laby.RETRY_POP_CONFIRM, laby.RETRY_POP_CANCEL),
    'popup_clear_portal_tirel': (laby.POPUP_CANCEL, laby.POPUP_CONFIRM), 'popup_camping_tirel': (laby.POPUP_CANCEL, laby.POPUP_CONFIRM),
    'mvp_result_tirel': (laby.MVP_CONFIRM,), 'map_tirel_area1_start': (laby.MAP_CLOSE,),
    'junction_nesw_npc_tirel': (laby.TENT,), 'camp_choose_topic_tirel': (laby.CAMP_TOPIC_BACK,),
}


def raw_picture(path):
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)


def window(size):
    win = laby.EmuWindow.__new__(laby.EmuWindow)
    win.size = size
    return win


def button_at(raw, point):
    """What the device shows around `point`, at the scale of the base frame."""
    h, w = raw.shape[:2]
    scale = min(w / 960, h / 540)
    x, y = point
    rx, ry = round(24 * scale), round(10 * scale)
    return cv2.resize(raw[y - ry:y + ry, x - rx:x + rx], (48, 20), interpolation=cv2.INTER_AREA)


@unittest.skipUnless(os.path.isdir(CALIB) and os.path.isdir(COMMON), 'local calibration pictures missing')
class AnyAspectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vision = laby.Vision()

    def test_lost_connection_between_side_bars(self):
        """The countdown was saved at 16:9 only, so its middle goes on the real 21:9 picture of the Retry message: same band,
        real side bars. 32:9 has the same content with wider bars."""
        retry = load_frame(os.path.join(COMMON, 'connection_error_retry_2520x1080.png'))
        bar, mid, _ = layout(retry)
        self.assertGreater(bar, 20)
        for name in LOST:
            shown = load_frame(os.path.join(COMMON, f'{name}_960x540.png'))
            self.assertEqual(self.vision.screen(shown), 'connection', name)
            wide = retry.copy()
            wide[:, mid:mid + 960] = shown
            widest = cv2.copyMakeBorder(wide, 0, 0, 330, 330, cv2.BORDER_REPLICATE)
            self.assertEqual(layout(widest)[0], bar + 330)
            for img in (wide, widest):
                with self.subTest(name=name, width=img.shape[1]):
                    self.assertEqual(self.vision.screen(img), 'connection')
                    self.assertEqual(self.reconnect_tap(img), (laby.CONNECTION_TAP[0] + layout(img)[1], laby.CONNECTION_TAP[1]))

    def reconnect_tap(self, img):
        sent = []
        win = window((img.shape[1] * 2, 1080))
        win.click = lambda x, y, hold=0, before_down=None: sent.append((x, y))
        bot = laby.LabyrinthBot(win, laby.Settings(), vision=self.vision)
        with patch.object(bot, 'picture_for_tap', lambda *_: img), patch.object(laby, 'LOOP_SLEEP', 0.0):
            with self.assertRaises(laby.ConnectionLost):
                bot.watch_connection(img)
        self.assertEqual(len(sent), 1)
        return sent[0]

    def test_same_screen_as_the_16_9_twin_with_the_shipped_templates(self):
        for folder in (CALIB, COMMON):
            for path in sorted(glob.glob(os.path.join(folder, '*_1920x1080.png'))):
                stem = path[:-len('1920x1080.png')]
                if 'battle_auto_on_' in stem:  # the magnifier turns: read or not at any size, 16:9 too
                    continue
                want = self.vision.screen(load_frame(path))
                for size in SIZES:
                    if os.path.isfile(f'{stem}{size}.png'):
                        with self.subTest(name=os.path.basename(stem), size=size):
                            self.assertEqual(self.vision.screen(load_frame(f'{stem}{size}.png')), want)

    def test_no_other_picture_is_a_lost_connection(self):
        paths = [p for folder in (CALIB, COMMON) for p in glob.glob(os.path.join(folder, '*.png'))]
        self.assertGreater(len(paths), 300)
        seen = set()
        for path in paths:
            img = load_frame(path)
            name = os.path.basename(path).rsplit('_', 1)[0]
            for shown in (img, cv2.copyMakeBorder(img, 0, 0, 330, 330, cv2.BORDER_CONSTANT)) if img.shape[1] >= 1200 else (img,):
                if self.vision.is_connection_error(shown):
                    seen.add(name)
        self.assertEqual(seen, set(LOST))

    def test_taps_land_on_the_button_of_the_16_9_twin(self):
        checked = 0
        for name, points in BUTTONS.items():
            twin = raw_picture(os.path.join(CALIB, f'{name}_1920x1080.png'))
            for size in SIZES:
                path = os.path.join(CALIB, f'{name}_{size}.png')
                if not os.path.isfile(path):
                    continue
                raw = raw_picture(path)
                img = to_base(raw)
                for spec in points:
                    with self.subTest(name=name, size=size, tap=spec):
                        want = button_at(twin, window((1920, 1080))._to_device(*spec[0]))
                        got = button_at(raw, window(raw.shape[1::-1])._to_device(*laby.point(img, spec)))
                        self.assertGreater(cv2.matchTemplate(got, want, cv2.TM_CCOEFF_NORMED)[0, 0], 0.7)
                        checked += 1
        self.assertEqual(checked, len(SIZES) * sum(map(len, BUTTONS.values())))

    def test_the_direction_buttons_of_the_big_map(self):
        """N and W keep to the left edge. No wide picture shows E or S, so their place there is not proven."""
        for size in SIZES:
            img = load_frame(os.path.join(CALIB, f'map_junction_nw_tirel_{size}.png'))
            left = layout(img)[0]
            for name, (x, y, side) in zip('nw', maze_map.BUTTONS[:2]):
                self.assertEqual(side, 'L')
                x += left
                score, (px, py) = self.vision.best(img, self.vision.t[f'cmp_{name}'], (x - 40, y - 40, x + 40, y + 40))
                h, w = self.vision.t[f'cmp_{name}'].shape[:2]
                with self.subTest(size=size, button=name):
                    self.assertGreater(score, 0.8)
                    self.assertLessEqual(max(abs(px + w // 2 - x), abs(py + h // 2 - y)), 3)
                    self.assertFalse(maze_map.free(img, x, y, 12))


class DragTest(unittest.TestCase):
    def test_both_ends_of_a_drag_follow_the_screen_shape(self):
        for size, want in (((1440, 1080), (150, 435, 450, 585)), ((1728, 1080), (180, 414, 540, 594)),
                           ((2160, 1080), (200, 400, 600, 600)), ((2400, 1080), (200, 400, 600, 600)),
                           ((2520, 1080), (200, 400, 600, 600))):
            win, sent = window(size), []
            win.touch, win.touch_tried = None, True
            win._input = lambda command, before_send: sent.append(command)
            win.drag(100, 200, 300, 300)
            self.assertEqual(sent, [f'swipe {" ".join(map(str, want))} {laby.DRAG_MS}'], size)


if __name__ == '__main__':
    sys.exit(not unittest.main(exit=False).result.wasSuccessful())
