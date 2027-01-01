"""Pure tests with prebuilt numpy pictures and a fake AdbGame: no adb calls, no real screen capture.
Run: python -m unittest tests.test_base_layout (from arkysuite); tests/run_tests.py also runs it."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import adb_game  # noqa: E402
import base_layout as bl  # noqa: E402
from base_frame import BASE_H, BASE_W  # noqa: E402

SIZES = {
    '16:9': ((1920, 1080), (BASE_W, BASE_H)),
    '16:9 960': ((960, 540), (BASE_W, BASE_H)),
    '4:3': ((1024, 768), (BASE_W, BASE_H)),
    '16:10': ((1920, 1200), (BASE_W, BASE_H)),
    '20:9': ((2400, 1080), (1200, BASE_H)),
    '21:9': ((2520, 1080), (1260, BASE_H)),
    '32:9': ((1920, 540), (1920, BASE_H)),
    '5:4': ((1280, 1024), (BASE_W, BASE_H)),
    '1:1': ((1080, 1080), (BASE_W, BASE_H)),
}


def blank(w, h):
    return np.zeros((h, w, 3), np.uint8)


class FakeEmu(bl.BaseEmuWindow):
    """Skips AdbGame.__init__, so adb is never opened; capture_raw returns a prebuilt picture."""

    def __init__(self, w, h, img=None):           # noqa
        self.size = (w, h)
        self.frame_width = 0
        self._img = img
        self.raw_calls = 0

    def _needs_window(self):
        return False

    def capture_raw(self):
        self.raw_calls += 1
        if self._img is not None:
            self.size = (self._img.shape[1], self._img.shape[0])
        return self._img


class ToBaseTest(unittest.TestCase):
    def test_sizes(self):
        for name, ((w, h), want) in SIZES.items():
            with self.subTest(name):
                self.assertEqual(bl.to_base(blank(w, h)).shape[1::-1], want)

    def test_native_kept(self):
        img = blank(BASE_W, BASE_H)
        self.assertIs(bl.to_base(img), img)

    def test_tablet_crops_centre_band(self):
        img = blank(1024, 768)
        img[:96] = 255
        img[672:] = 255
        out = bl.to_base(img)
        self.assertEqual(out.shape[:2], (BASE_H, BASE_W))
        self.assertEqual(int(out.max()), 0)


class LayoutTest(unittest.TestCase):
    def test_offsets(self):
        want = {'16:9': (0, 0, 0), '4:3': (0, 0, 0), '16:10': (0, 0, 0),
                '20:9': (8, 120, 232), '21:9': (38, 150, 262), '32:9': (368, 480, 592), '1:1': (0, 0, 0)}
        for name, offsets in want.items():
            with self.subTest(name):
                self.assertEqual(bl.layout(bl.to_base(blank(*SIZES[name][0]))), offsets)

    def test_wide_content_capped(self):
        for name in ('20:9', '21:9', '32:9'):
            dx_l, _, dx_r = bl.layout(bl.to_base(blank(*SIZES[name][0])))
            self.assertLessEqual(BASE_W + dx_r - dx_l, bl.MAX_CONTENT_W)

    def test_shift(self):
        self.assertEqual(bl.shift_pt((845, 495), 240), (1085, 495))
        self.assertEqual(bl.shift_reg((775, 462, 920, 528), 240, 1200), (1015, 462, 1160, 528))
        self.assertEqual(bl.shift_reg((824, 462, BASE_W, 533), 262, 1200), (1086, 462, 1200, 533))
        self.assertEqual(bl.shift_reg((0, 0, 140, 60), -10, BASE_W), (0, 0, 130, 60))


class ToDeviceTest(unittest.TestCase):
    POINTS = [(0, 0), (480, 270), (845, 495), (95, 495), (BASE_W - 1, BASE_H - 1)]

    def round_trip(self, w, h, bx, by):
        dx, dy = FakeEmu(w, h)._to_device(bx, by)
        self.assertTrue(0 <= dx <= w and 0 <= dy <= h, (w, h, bx, by, dx, dy))
        img = blank(w, h)
        img[max(0, dy - 3):dy + 4, max(0, dx - 3):dx + 4] = 255
        base = bl.to_base(img)
        ys, xs = np.nonzero(base[..., 0] > 60)
        return float(xs.mean()), float(ys.mean())

    def test_round_trip(self):
        for name, ((w, h), (bw, _)) in SIZES.items():
            for bx, by in self.POINTS:
                bx = min(bx, bw - 1)
                with self.subTest(name, point=(bx, by)):
                    gx, gy = self.round_trip(w, h, bx, by)
                    self.assertLessEqual(abs(gx - bx), 2.5)
                    self.assertLessEqual(abs(gy - by), 2.5)

    def test_exact_mapping(self):
        self.assertEqual(FakeEmu(1920, 1080)._to_device(845, 495), (1690, 990))
        self.assertEqual(FakeEmu(1024, 768)._to_device(480, 0), (512, 96))
        self.assertEqual(FakeEmu(1024, 768)._to_device(480, BASE_H), (512, 672))
        self.assertEqual(FakeEmu(2400, 1080)._to_device(1085, 495), (2170, 990))
        self.assertEqual(FakeEmu(2520, 1080)._to_device(1260, 540), (2520, 1080))

    def test_size_unknown_captures_first(self):
        emu = FakeEmu(0, 0, blank(1280, 720))
        self.assertEqual(emu._to_device(480, 270), (640, 360))
        self.assertEqual(emu.raw_calls, 1)

    def test_no_size_raises(self):
        with self.assertRaises(adb_game.AdbError):
            FakeEmu(0, 0)._to_device(10, 10)


class CaptureTest(unittest.TestCase):
    def test_capture_to_base(self):
        img = blank(2400, 1080)
        img[:] = 50
        emu = FakeEmu(0, 0, img)
        out = emu.capture()
        self.assertEqual(out.shape[1::-1], (1200, BASE_H))
        self.assertEqual(emu.frame_width, BASE_W * 2)
        self.assertIs(emu.last_raw, img)

    def test_too_low_wide_screen_counts_as_small(self):
        for (w, h), want in {(1920, 1080): 1920, (720, 405): 720, (960, 432): 768, (1067, 480): 853, (1080, 1080): 1080}.items():
            emu = FakeEmu(0, 0, np.full((h, w, 3), 50, np.uint8))
            emu.capture()
            self.assertEqual(emu.content_width(), want, (w, h))

    def test_window_capture_shares_the_device_width(self):
        for dw, dh in ((2400, 1080), (2520, 1080), (2340, 1080), (1600, 720), (1440, 1080), (1728, 1080), (1920, 1080)):
            want = bl.to_base(blank(dw, dh)).shape
            for w in range(960, 1900, 37):
                for off in (-1, 0, 1):
                    self.assertEqual(bl.to_base(blank(w, round(w * dh / dw) + off), (dw, dh)).shape, want, (dw, dh, w, off))

    def test_black_or_missing_is_none(self):
        self.assertIsNone(FakeEmu(0, 0, blank(1920, 1080)).capture())
        self.assertIsNone(FakeEmu(0, 0, None).capture())


class LoadFrameTest(unittest.TestCase):
    def test_missing_file(self):
        self.assertIsNone(bl.load_frame(os.path.join(HERE, 'không có ảnh này.png')))


if __name__ == '__main__':
    unittest.main()
