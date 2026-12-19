"""The templates in assets/ must be exactly what build_assets.py cuts from the native captures: rebuild them into a
temporary folder and compare every PNG byte for byte (a mismatch means someone changed build_assets.py or a capture
without rebuilding, or edited a template by hand). Each template must also be found at its own place in its source
state at every captured size, after the capture is brought to the base frame like the tool does. Skipped when the
captures are missing (calib/ is never published). No game, no ADB: adb_game is blocked before anything imports it."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

import cv2

TOOL = Path(__file__).resolve().parents[1]
SHARED = TOOL.parent / 'shared'
sys.path.insert(0, str(TOOL))
if str(SHARED) not in sys.path:
    sys.path.append(str(SHARED))

import adb_game  # noqa: E402  (blocked first: base_layout imports it)


def _no_adb_server(serial, service, timeout=10.0):
    raise adb_game.AdbServerDown('tests never talk to the real adb server')


adb_game.adb_open = _no_adb_server
adb_game.listening_pids = lambda: {}
adb_game.port_open = lambda serial, timeout=0.1: False

import build_assets  # noqa: E402
from base_layout import layout, load_frame  # noqa: E402

MATCH = 0.75          # laby.SCREEN_THRESHOLD; lowest score on the 19/12 captures: npc_bubble 0.80
SLACK = 20            # px around the cut box (after the anchor shift); the Clear Portal label floats ~15 px


def _missing():
    return [src for src, _ in build_assets.CROPS.values()
            if not os.path.isfile(os.path.join(build_assets.CALIB, src))]


@unittest.skipIf(_missing(), 'calibration captures missing')
class AssetsBuildTests(unittest.TestCase):
    def test_assets_equal_a_fresh_build(self):
        with tempfile.TemporaryDirectory(prefix='al_assets_') as out:
            build_assets.build(out, log=lambda line: None)
            made = sorted(os.listdir(out))
            self.assertEqual(made, sorted(f'{name}.png' for name in build_assets.CROPS))
            for name in made:
                with self.subTest(template=name):
                    shipped = os.path.join(build_assets.ASSETS, name)
                    self.assertTrue(os.path.isfile(shipped), f'{name} missing in assets/')
                    self.assertEqual(Path(out, name).read_bytes(), Path(shipped).read_bytes(),
                                     f'{name}: run build_assets.py again')

    def test_cut_from_native_base_frames(self):
        for name, (src, (x0, y0, x1, y1)) in build_assets.CROPS.items():
            with self.subTest(template=name):
                self.assertTrue(src.endswith(f'_{build_assets.BASE}.png'))
                self.assertTrue(0 <= x0 < x1 <= 960 and 0 <= y0 < y1 <= 540)

    def test_each_template_found_in_its_source_at_every_size(self):
        cache = {}
        for name, (src, (x0, y0, x1, y1)) in build_assets.CROPS.items():
            tmpl = build_assets.read_png(os.path.join(build_assets.ASSETS, f'{name}.png'))
            state = os.path.basename(src)[:-len(f'_{build_assets.BASE}.png')]
            sizes = [s for s in build_assets.ALL_NATIVE_SIZES
                     if os.path.isfile(build_assets.native_frame(f'{state}_{s}.png'))]
            self.assertIn(build_assets.BASE, sizes, name)
            for size in sizes:
                path = build_assets.native_frame(f'{state}_{size}.png')
                img = cache.get(path)
                if img is None:
                    img = cache[path] = load_frame(path)
                best = -1.0
                for dx in set(layout(img)):         # left / centre / right anchor shift on wide frames
                    a, b = max(0, x0 + dx - SLACK), max(0, y0 - SLACK)
                    c, d = min(img.shape[1], x1 + dx + SLACK), min(img.shape[0], y1 + SLACK)
                    if c - a >= tmpl.shape[1] and d - b >= tmpl.shape[0]:
                        res = cv2.matchTemplate(img[b:d, a:c], tmpl, cv2.TM_CCOEFF_NORMED)
                        best = max(best, float(res.max()))
                with self.subTest(template=name, size=size):
                    self.assertGreaterEqual(best, MATCH, f'{name} in {state}_{size}: {best:.3f}')


if __name__ == '__main__':
    unittest.main()
