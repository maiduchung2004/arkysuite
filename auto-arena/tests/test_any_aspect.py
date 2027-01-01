"""Every tap at every saved screen shape (4:3 to 21:9) lands on the button it lands on at 16:9; a screen too small stops."""

import _common

from pathlib import Path
import threading
import unittest

import cv2
import numpy as np

from arena import Observation, Options
from base_layout import BaseEmuWindow
from build_assets import build
from i18n import REASONS, translate
from runner import run_arena
from vision import BASE_H, ROOT, ArenaVision, read_image

VERSION = 'epic_seven_1.0.1057'
CALIB = ROOT / 'calib' / VERSION
COMMON = ROOT.parent / 'calib' / 'game_common' / VERSION
TWIN = '1920x1080'
SPENDS = {'popup_refresh_paid': 'confirm_refresh_paid', 'popup_refresh_paid_break_streak': 'confirm_refresh_paid',
          'popup_purchase_flags_skystone': 'buy_flags'}


def pictures(capture):
    """Every saved size of one capture."""
    return [path for path in sorted(CALIB.glob(f'{capture}_*.png')) if path.stem.rsplit('_', 1)[0] == capture]


def on_device(size, point):
    emu = BaseEmuWindow.__new__(BaseEmuWindow)
    emu.size = size
    return emu._to_device(*point)


def button_at(raw, point):
    """What the device shows around `point`, at the scale of the base frame."""
    h, w = raw.shape[:2]
    scale = min(w / 960, h / BASE_H)
    x, y = point
    rx, ry = round(26 * scale), round(10 * scale)
    return cv2.resize(raw[y - ry:y + ry, x - rx:x + rx], (52, 20), interpolation=cv2.INTER_AREA)


@unittest.skipUnless(CALIB.is_dir() and COMMON.is_dir(), 'local calibration captures unavailable')
class AnyAspectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assets = Path(_common.temp.name) / 'assets_any'
        build(CALIB, COMMON, assets)
        cls.vision = ArenaVision(assets)

    def test_taps_land_on_the_button_of_the_16_9_twin(self):
        spent = {name: set() for name in SPENDS}
        for twin_path in sorted(CALIB.glob(f'*_{TWIN}.png')):
            capture = twin_path.stem.rsplit('_', 1)[0]
            twin_raw = read_image(twin_path)
            twin = self.vision.inspect(twin_raw)
            for path in pictures(capture):
                raw = read_image(path)
                size = raw.shape[1], raw.shape[0]
                seen = self.vision.inspect(raw)
                with self.subTest(capture=path.name):
                    self.assertEqual((seen.screen, set(seen.targets), seen.price, seen.currency, seen.refresh_cost,
                                      seen.lost_slots, seen.selected_slot),
                                     (twin.screen, set(twin.targets), twin.price, twin.currency, twin.refresh_cost,
                                      twin.lost_slots, twin.selected_slot))
                    for name, point in seen.targets.items():
                        want = button_at(twin_raw, on_device((1920, 1080), twin.targets[name]))
                        got = button_at(raw, on_device(size, point))
                        score = cv2.matchTemplate(got, want, cv2.TM_CCOEFF_NORMED)[0, 0]
                        self.assertGreater(score, 0.7, name)
                if capture in SPENDS and SPENDS[capture] in seen.targets:
                    spent[capture].add(size)
        for capture, sizes in spent.items():
            self.assertEqual(len(sizes), 15, capture)

    def test_content_between_side_bars_at_32_9(self):
        """Made from the 21:9 picture: the game draws the same content in the middle and black beside it."""
        for capture, name in SPENDS.items():
            raw = read_image(CALIB / f'{capture}_2520x1080.png')
            wide = cv2.copyMakeBorder(raw, 0, 0, 660, 660, cv2.BORDER_CONSTANT)
            want, got = self.vision.inspect(raw), self.vision.inspect(wide)
            with self.subTest(capture=capture):
                self.assertEqual((got.screen, got.price, got.refresh_cost), (want.screen, want.price, want.refresh_cost))
                x, y = on_device((2520, 1080), want.targets[name])
                self.assertEqual(on_device((3840, 1080), got.targets[name]), (x + 660, y))

    def test_a_low_wide_screen_counts_as_small(self):
        raw = read_image(CALIB / 'popup_purchase_flags_skystone_2520x1080.png')
        for size, screen in (((1260, 540), 'purchase_flags'), ((1120, 480), 'unknown')):
            picture = cv2.resize(raw, size, interpolation=cv2.INTER_AREA)
            self.assertEqual(self.vision.is_screen(picture), screen, size)


class SmallScreenTest(unittest.TestCase):
    def test_stops_at_once_and_says_so(self):
        for (w, h), small in {(800, 600): True, (1120, 480): True, (960, 540): False, (960, 720): False, (1200, 540): False}.items():
            with self.subTest(size=(w, h)):
                stop, lines = threading.Event(), []

                class Source:
                    def capture(self):
                        if lines:
                            stop.set()
                        lines.append('picture')
                        return np.zeros((h, w, 3), np.uint8)

                class Log:
                    def trace(self, line):
                        lines.append(line() if callable(line) else line)

                class Vision:
                    def inspect(self, _raw):
                        return Observation('unknown', {})

                run = run_arena(Vision(), Source(), Options(1, None), stop, Log(), lambda: None)
                self.assertEqual(run.stop_reason, 'SMALL_SCREEN' if small else 'STOPPED')
                self.assertEqual(any('game too small' in line for line in lines), small)
        text = REASONS['SMALL_SCREEN']
        self.assertIn('960 × 540', text)
        self.assertNotEqual(translate('vi', text), text)


if __name__ == '__main__':
    unittest.main()
